"""Integration tests: run on a site with `bench --site test_site run-tests --app help_center`."""

import frappe
from frappe.utils import add_days, add_to_date, flt, get_datetime, now_datetime

try:
	from frappe.tests import IntegrationTestCase as TestCase
except ImportError:  # Frappe 14 and 15
	from frappe.tests.utils import FrappeTestCase as TestCase

from help_center.utils import csat, kb, sla, tickets
from help_center.utils.settings import SETTINGS, clear_cache

AGENTS = ("hc.agent1@example.com", "hc.agent2@example.com")


def make_user(email, role="Help Agent", user_type="System User"):
	if not frappe.db.exists("User", email):
		frappe.get_doc(
			{
				"doctype": "User",
				"email": email,
				"first_name": email.split("@")[0],
				"send_welcome_email": 0,
				"user_type": user_type,
			}
		).insert(ignore_permissions=True)
	frappe.get_doc("User", email).add_roles(role)
	return email


def ticket(subject="Printer is broken", sender="ann@acme-test.example", channel="Portal", **extra):
	doc = frappe.get_doc(
		{
			"doctype": "Help Ticket",
			"subject": subject,
			"raised_by": sender,
			"channel": channel,
			"description": "<p>help</p>",
			**extra,
		}
	)
	doc.insert(ignore_permissions=True)
	return frappe.get_doc("Help Ticket", doc.name)


def communication(doc, sent_or_received, content="<p>hello</p>", subject=None):
	return frappe.get_doc(
		{
			"doctype": "Communication",
			"communication_type": "Communication",
			"communication_medium": "Email",
			"sent_or_received": sent_or_received,
			"subject": subject or f"Re: [#{doc.name}] {doc.subject}",
			"content": content,
			"sender": doc.raised_by if sent_or_received == "Received" else "Administrator",
			"reference_doctype": "Help Ticket",
			"reference_name": doc.name,
			"communication_date": now_datetime(),
		}
	).insert(ignore_permissions=True)


class HelpTestCase(TestCase):
	def setUp(self):
		frappe.set_user("Administrator")
		for email in AGENTS:
			make_user(email)
		team = frappe.get_doc("Help Team", "Support")
		team.assignment_method = "Round Robin"
		team.set("members", [{"user": u} for u in AGENTS])
		team.save(ignore_permissions=True)
		if not frappe.db.exists("Help Organisation", "Acme Test"):
			frappe.get_doc(
				{
					"doctype": "Help Organisation",
					"organisation_name": "Acme Test",
					"domains": "acme-test.example",
				}
			).insert(ignore_permissions=True)
		settings = frappe.get_doc(SETTINGS)
		settings.update(
			{
				"default_team": "Support",
				"default_sla_policy": "Standard",
				"wait_after_reply": 1,
				"reopen_days": 14,
				"duplicate_window_hours": 24,
			}
		)
		settings.save(ignore_permissions=True)
		clear_cache()
		self.addCleanup(clear_cache)


class TestNewTickets(HelpTestCase):
	def test_customer_organisation_sla_and_assignment(self):
		doc = ticket()
		self.assertEqual(doc.customer, "ann@acme-test.example")
		self.assertEqual(doc.organisation, "Acme Test")
		self.assertEqual(doc.team, "Support")
		self.assertEqual(doc.sla_policy, "Standard")
		self.assertTrue(doc.first_response_due and doc.resolution_due)
		self.assertIn(doc.agent, AGENTS)
		second = ticket("Another thing entirely", "bob@acme-test.example")
		self.assertIn(second.agent, AGENTS)
		self.assertNotEqual(second.agent, doc.agent)  # round robin

	def test_routing_rule_and_duplicates(self):
		if not frappe.db.exists("Help Team", "Billing Test"):
			frappe.get_doc(
				{"doctype": "Help Team", "team_name": "Billing Test", "assignment_method": "Manual"}
			).insert(ignore_permissions=True)
		if not frappe.db.exists("Help Routing Rule", "Refunds Test"):
			frappe.get_doc(
				{
					"doctype": "Help Routing Rule",
					"rule_name": "Refunds Test",
					"keywords": "refund",
					"set_team": "Billing Test",
					"set_priority": "High",
				}
			).insert(ignore_permissions=True)
		doc = ticket("Please refund my order", "cara@acme-test.example")
		self.assertEqual((doc.team, doc.priority), ("Billing Test", "High"))
		again = ticket("RE: please refund my order", "cara@acme-test.example")
		self.assertEqual(again.duplicate_of, doc.name)


class TestClock(HelpTestCase):
	def test_waiting_pauses_the_clock(self):
		doc = ticket()
		due = get_datetime(doc.resolution_due)
		doc.status = "Waiting on Customer"
		doc.save(ignore_permissions=True)
		self.assertTrue(doc.paused_since)
		# pretend it waited for two days
		doc.db_set("paused_since", add_days(now_datetime(), -2))
		doc.reload()
		doc.status = "Open"
		doc.save(ignore_permissions=True)
		self.assertFalse(doc.paused_since)
		self.assertGreater(flt(doc.paused_minutes), 0)
		self.assertGreater(get_datetime(doc.resolution_due), due)

	def test_resolution_stamps_and_reopen_counts(self):
		doc = ticket()
		doc.status = "Resolved"
		doc.save(ignore_permissions=True)
		self.assertTrue(doc.resolved_on)
		self.assertEqual(doc.sla_status, "Met")
		doc.status = "Open"
		doc.save(ignore_permissions=True)
		self.assertFalse(doc.resolved_on)
		self.assertEqual(doc.reopened_count, 1)


class TestEmail(HelpTestCase):
	def test_agent_reply_then_customer_reply(self):
		doc = ticket(channel="Email")
		communication(doc, "Received")  # the first mail
		communication(doc, "Sent")
		doc.reload()
		self.assertTrue(doc.first_responded_on)
		self.assertEqual(doc.status, "Waiting on Customer")
		communication(doc, "Received")
		doc.reload()
		self.assertEqual(doc.status, "Open")
		self.assertTrue(doc.last_customer_reply)

	def test_reply_to_an_old_closed_ticket_opens_a_follow_up(self):
		doc = ticket(channel="Email")
		communication(doc, "Received")
		doc.reload()
		doc.status = "Closed"
		doc.save(ignore_permissions=True)
		doc.db_set("closed_on", add_days(now_datetime(), -60))
		reply = communication(doc, "Received", subject="Re: it broke again")
		follow_up = frappe.db.get_value("Communication", reply.name, "reference_name")
		self.assertNotEqual(follow_up, doc.name)
		self.assertEqual(frappe.db.get_value("Help Ticket", follow_up, "duplicate_of"), doc.name)

	def test_merge_moves_emails(self):
		a, b = ticket("First", "dan@acme-test.example"), ticket("Second one", "dan@acme-test.example")
		communication(b, "Received")
		tickets.merge(b, a)
		self.assertEqual(frappe.db.get_value("Help Ticket", b.name, "status"), "Closed")
		self.assertTrue(
			frappe.db.exists("Communication", {"reference_name": a.name, "sent_or_received": "Received"})
		)


class TestFeedback(HelpTestCase):
	def test_rating_with_the_key_only(self):
		doc = ticket()
		doc.status = "Resolved"
		doc.save(ignore_permissions=True)
		with self.assertRaises(frappe.PermissionError):
			csat.record(doc.name, "wrong", 5)
		csat.record(doc.name, doc.access_key, 4, "good")
		csat.record(doc.name, doc.access_key, 2)
		self.assertEqual(frappe.db.count("Help CSAT Response", {"ticket": doc.name}), 1)
		self.assertEqual(frappe.db.get_value("Help Ticket", doc.name, "csat_rating"), 2)

	def test_expired_rating_link(self):
		doc = ticket()
		doc.status = "Resolved"
		doc.save(ignore_permissions=True)
		doc.db_set("resolved_on", add_days(now_datetime(), -60))
		with self.assertRaises(frappe.ValidationError):
			csat.record(doc.name, doc.access_key, 5)


class TestKnowledgeBase(HelpTestCase):
	def test_publish_search_and_votes(self):
		if not frappe.db.exists("Help KB Category", "Test Category"):
			frappe.get_doc({"doctype": "Help KB Category", "category_name": "Test Category"}).insert(
				ignore_permissions=True
			)
		article = frappe.get_doc(
			{
				"doctype": "Help KB Article",
				"title": "Reset a zebra password",
				"category": "Test Category",
				"status": "Published",
				"content": "<p>Click forgot.</p>",
			}
		).insert(ignore_permissions=True)
		self.assertEqual(article.route, "reset-a-zebra-password")
		self.assertEqual(kb.search("zebra")[0]["name"], article.name)
		kb.record_feedback(article.name, 1, None, "s1")
		kb.record_feedback(article.name, 0, "unclear", "s2")
		kb.record_feedback(article.name, 1, None, "s2")  # s2 changes their mind
		self.assertEqual(flt(frappe.db.get_value("Help KB Article", article.name, "helpful_percent")), 100)

	def test_empty_article_cannot_be_published(self):
		if not frappe.db.exists("Help KB Category", "Test Category"):
			frappe.get_doc({"doctype": "Help KB Category", "category_name": "Test Category"}).insert(
				ignore_permissions=True
			)
		with self.assertRaises(frappe.ValidationError):
			frappe.get_doc(
				{
					"doctype": "Help KB Article",
					"title": "Empty",
					"category": "Test Category",
					"status": "Published",
					"content": "<p> </p>",
				}
			).insert(ignore_permissions=True)


class TestAccess(HelpTestCase):
	def test_customer_sees_only_their_tickets(self):
		mine = ticket("Mine", "eve@acme-test.example")
		theirs = ticket("Theirs", "fay@acme-test.example")
		user = make_user("eve@acme-test.example", role="Help Customer", user_type="Website User")
		frappe.db.set_value("Help Customer", "eve@acme-test.example", "user", user)
		frappe.set_user(user)
		try:
			names = frappe.get_list("Help Ticket", pluck="name")
			self.assertIn(mine.name, names)
			self.assertNotIn(theirs.name, names)
		finally:
			frappe.set_user("Administrator")

	def test_canned_response_placeholders_are_checked(self):
		with self.assertRaises(frappe.ValidationError):
			frappe.get_doc(
				{
					"doctype": "Help Canned Response",
					"title": "Bad placeholder",
					"response": "Hi {{ frappe.session }}",
				}
			).insert(ignore_permissions=True)


class TestScheduler(HelpTestCase):
	def test_breach_raises_priority_once(self):
		from help_center.tasks import refresh_sla

		doc = ticket(priority="Low")
		doc.db_set("first_response_due", add_to_date(now_datetime(), hours=-1))
		refresh_sla()
		doc.reload()
		self.assertEqual(doc.sla_status, "Breached")
		self.assertEqual(doc.priority, "Medium")
		refresh_sla()
		self.assertEqual(frappe.db.get_value("Help Ticket", doc.name, "priority"), "Medium")
		self.assertEqual(sla.refresh(doc), "Breached")
