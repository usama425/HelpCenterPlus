"""Pure-logic tests: no database needed."""

from datetime import date, datetime, time, timedelta
from typing import ClassVar

try:
	from frappe.tests import UnitTestCase
except ImportError:  # Frappe 14 and 15
	from frappe.tests.utils import FrappeTestCase as UnitTestCase

from help_center.utils import calculations as calc

# Mon-Fri 09:00-13:00 and 14:00-18:00 (a lunch break), Saturday 10:00-14:00; 2026-12-25 (a Friday) off
HOURS = [
	*({"weekday": d, "start_time": "09:00", "end_time": "13:00"} for d in calc.WEEKDAYS[:5]),
	*({"weekday": d, "start_time": "14:00:00", "end_time": "18:00:00"} for d in calc.WEEKDAYS[:5]),
	{"weekday": "Saturday", "start_time": time(10, 0), "end_time": timedelta(hours=14)},
]
SCHEDULE = calc.make_schedule(HOURS, [date(2026, 12, 25)])


class TestSchedule(UnitTestCase):
	def test_to_minutes(self):
		self.assertEqual(calc.to_minutes("09:30"), 570)
		self.assertEqual(calc.to_minutes("9"), 540)
		self.assertEqual(calc.to_minutes(time(8, 15)), 495)
		self.assertEqual(calc.to_minutes(timedelta(hours=1, minutes=5)), 65)

	def test_windows_are_merged_and_sorted(self):
		s = calc.make_schedule(
			[
				{"weekday": "monday", "start_time": "13:00", "end_time": "17:00"},
				{"weekday": "Monday", "start_time": "09:00", "end_time": "13:00"},
			]
		)
		self.assertEqual(s["days"][0], [(540, 1020)])

	def test_no_rows_means_24x7_and_bad_rows_raise(self):
		self.assertIsNone(calc.make_schedule([]))
		with self.assertRaises(ValueError):
			calc.make_schedule([{"weekday": "Monday", "start_time": "18:00", "end_time": "09:00"}])

	def test_working_days(self):
		self.assertTrue(calc.is_working_day(date(2026, 12, 24), SCHEDULE))
		self.assertFalse(calc.is_working_day(date(2026, 12, 25), SCHEDULE))  # holiday
		self.assertTrue(calc.is_working_day(date(2026, 12, 26), SCHEDULE))  # Saturday
		self.assertFalse(calc.is_working_day(date(2026, 12, 27), SCHEDULE))  # Sunday
		self.assertTrue(calc.is_working_day(date(2026, 12, 27), None))


class TestBusinessTime(UnitTestCase):
	def test_add_minutes_skips_lunch(self):
		self.assertEqual(
			calc.add_business_minutes("2026-12-21 12:30", 60, SCHEDULE), datetime(2026, 12, 21, 14, 30)
		)

	def test_add_minutes_from_outside_hours(self):
		self.assertEqual(
			calc.add_business_minutes("2026-12-21 07:00", 30, SCHEDULE), datetime(2026, 12, 21, 9, 30)
		)
		self.assertEqual(
			calc.add_business_minutes("2026-12-21 19:00", 30, SCHEDULE), datetime(2026, 12, 22, 9, 30)
		)

	def test_add_minutes_over_holiday_and_weekend(self):
		# Thursday 17:00 + 3h: 1h Thursday, Friday is a holiday, 2h on Saturday morning
		self.assertEqual(
			calc.add_business_minutes("2026-12-24 17:00", 180, SCHEDULE), datetime(2026, 12, 26, 12, 0)
		)
		# + 5h from Saturday 13:00: 1h Saturday, Sunday off, 4h on Monday morning
		self.assertEqual(
			calc.add_business_minutes("2026-12-26 13:00", 300, SCHEDULE), datetime(2026, 12, 28, 13, 0)
		)

	def test_without_schedule_is_calendar_time(self):
		self.assertEqual(calc.add_business_minutes("2026-12-25 23:00", 120), datetime(2026, 12, 26, 1, 0))

	def test_minutes_between(self):
		self.assertEqual(calc.business_minutes_between("2026-12-21 08:00", "2026-12-21 20:00", SCHEDULE), 480)
		self.assertEqual(calc.business_minutes_between("2026-12-24 17:30", "2026-12-26 10:30", SCHEDULE), 60)
		self.assertEqual(calc.business_minutes_between("2026-12-21 10:00", "2026-12-21 09:00", SCHEDULE), 0)

	def test_round_trip(self):
		start = datetime(2026, 12, 22, 11, 17)
		for minutes in (1, 45, 240, 600, 2000):
			end = calc.add_business_minutes(start, minutes, SCHEDULE)
			self.assertAlmostEqual(calc.business_minutes_between(start, end, SCHEDULE), minutes, places=4)


class TestSLA(UnitTestCase):
	def test_pauses_push_the_due_date(self):
		pauses = [
			(datetime(2026, 12, 21, 10, 0), datetime(2026, 12, 21, 11, 0)),
			(datetime(2026, 12, 21, 16, 0), None),
		]
		paused = calc.paused_minutes(pauses, SCHEDULE, until=datetime(2026, 12, 21, 17, 0))
		self.assertEqual(paused, 120)
		self.assertEqual(
			calc.due_by("2026-12-21 09:00", 240, SCHEDULE, paused), datetime(2026, 12, 21, 16, 0)
		)
		self.assertIsNone(calc.due_by("2026-12-21 09:00", 0, SCHEDULE))

	def test_percent_used(self):
		self.assertEqual(calc.percent_used("2026-12-21 09:00", "2026-12-21 12:00", 240, SCHEDULE), 75)
		self.assertEqual(
			calc.percent_used("2026-12-21 09:00", "2026-12-21 12:00", 240, SCHEDULE, paused=60), 50
		)
		self.assertEqual(calc.percent_used("2026-12-21 09:00", "2026-12-21 12:00", 0, SCHEDULE), 0)

	def test_statuses(self):
		due = datetime(2026, 12, 21, 16, 0)
		self.assertEqual(calc.sla_status("2026-12-21 10:00", due, used_percent=20), "On Track")
		self.assertEqual(calc.sla_status("2026-12-21 15:00", due, used_percent=80), "At Risk")
		self.assertEqual(calc.sla_status("2026-12-21 17:00", due), "Breached")
		self.assertEqual(calc.sla_status("2026-12-21 15:00", due, is_paused=True, used_percent=90), "Paused")
		self.assertEqual(calc.sla_status("2026-12-22 10:00", due, done_on="2026-12-21 15:59"), "Met")
		self.assertEqual(calc.sla_status("2026-12-22 10:00", due, done_on="2026-12-21 16:01"), "Breached")
		self.assertEqual(calc.worst_status("Met", "At Risk", "On Track"), "At Risk")
		self.assertEqual(calc.worst_status(None, "Met"), "Met")

	def test_raise_priority(self):
		self.assertEqual(calc.raise_priority("Low"), "Medium")
		self.assertEqual(calc.raise_priority("Urgent"), "Urgent")
		self.assertEqual(calc.raise_priority(None), "High")


class TestRouting(UnitTestCase):
	RULES: ClassVar[list[dict]] = [
		{
			"name": "R2",
			"sequence": 2,
			"keywords": "invoice, refund",
			"match_in": "Subject and Description",
			"team": "Billing",
		},
		{
			"name": "R1",
			"sequence": 1,
			"keywords": "acme.com",
			"match_in": "Sender Domain",
			"team": "Key Accounts",
		},
		{"name": "R3", "sequence": 3, "keywords": "api", "match_in": "Subject", "team": "Developers"},
		{
			"name": "R4",
			"sequence": 4,
			"keywords": "phone",
			"match_in": "Channel",
			"team": "Phones",
			"is_active": 0,
		},
	]

	def test_keywords_match_whole_words(self):
		ticket = {"subject": "Question", "description": "<p>Where is my <b>invoice</b>?</p>"}
		self.assertEqual(calc.first_rule(self.RULES, ticket)["team"], "Billing")
		self.assertIsNone(calc.first_rule(self.RULES, {"subject": "Invoices are late"}))
		self.assertIsNone(calc.first_rule(self.RULES, {"subject": "The rapid upgrade"}))

	def test_sequence_and_domains(self):
		ticket = {"subject": "refund please", "raised_by": "jo@eu.acme.com"}
		self.assertEqual(calc.first_rule(self.RULES, ticket)["team"], "Key Accounts")
		self.assertIsNone(calc.first_rule(self.RULES, {"subject": "hello", "raised_by": "x@notacme.com"}))

	def test_subject_only_and_inactive_rules(self):
		self.assertIsNone(calc.first_rule(self.RULES, {"subject": "help", "description": "the API fails"}))
		self.assertEqual(calc.first_rule(self.RULES, {"subject": "API fails"})["team"], "Developers")
		self.assertIsNone(calc.first_rule(self.RULES, {"subject": "hi", "channel": "Phone"}))


class TestAssignment(UnitTestCase):
	MEMBERS: ClassVar[list[dict]] = [
		{"user": "a@x.com", "is_available": 1},
		{"user": "b@x.com", "is_available": 0},
		{"user": "c@x.com", "is_available": 1, "max_open": 2},
		{"user": "d@x.com", "is_available": 1},
	]

	def test_round_robin_skips_away_agents(self):
		self.assertEqual(calc.pick_agent(self.MEMBERS), "a@x.com")
		self.assertEqual(calc.pick_agent(self.MEMBERS, last_assigned="a@x.com"), "c@x.com")
		self.assertEqual(calc.pick_agent(self.MEMBERS, last_assigned="d@x.com"), "a@x.com")

	def test_limits_and_least_open(self):
		counts = {"a@x.com": 3, "c@x.com": 2, "d@x.com": 1}
		self.assertEqual(
			calc.pick_agent(self.MEMBERS, last_assigned="a@x.com", open_counts=counts), "d@x.com"
		)
		self.assertEqual(calc.pick_agent(self.MEMBERS, "Least Open", open_counts=counts), "d@x.com")
		self.assertIsNone(calc.pick_agent(self.MEMBERS, open_counts=counts, team_max_open=1))
		self.assertIsNone(calc.pick_agent([]))


class TestEmails(UnitTestCase):
	def test_ticket_reference(self):
		self.assertEqual(calc.ticket_reference("Re: [#HT-00042] Printer"), "HT-00042")
		self.assertEqual(calc.ticket_reference("RE: [ht-7] x"), "HT-7")
		self.assertIsNone(calc.ticket_reference("Printer HT-00042"))

	def test_clean_subject_and_duplicates(self):
		self.assertEqual(calc.clean_subject("Re: Fwd: RE: [#HT-00042]  Printer   jammed"), "Printer jammed")
		recent = ["Invoice copy needed", "Printer on floor 2 is jammed again"]
		self.assertEqual(calc.likely_duplicate("RE: printer on floor 2 jammed again", recent), 1)
		self.assertIsNone(calc.likely_duplicate("Password reset", recent))
		self.assertEqual(calc.similarity("", "x"), 0)


class TestKnowledgeBase(UnitTestCase):
	ARTICLES: ClassVar[list[dict]] = [
		{
			"name": "a",
			"title": "Reset your password",
			"keywords": "login, password",
			"content": "<p>Open the login page and click Forgot password.</p>",
		},
		{
			"name": "b",
			"title": "Update billing details",
			"keywords": "invoice, card",
			"content": "Change the card used for invoices.",
		},
		{"name": "c", "title": "Getting started", "content": "Welcome. " + "password " * 50},
	]

	def test_title_beats_a_long_body(self):
		results = calc.search("password", self.ARTICLES)
		self.assertEqual([r["name"] for r in results], ["a", "c"])
		self.assertGreater(results[0]["score"], results[1]["score"])

	def test_prefixes_and_no_match(self):
		self.assertEqual(calc.search("invoic", self.ARTICLES)[0]["name"], "b")
		self.assertEqual(calc.search("the", self.ARTICLES), [])
		self.assertEqual(calc.search("kubernetes", self.ARTICLES), [])

	def test_snippet_and_html(self):
		self.assertEqual(calc.strip_html("<p>Hi&nbsp;<b>there</b></p><script>x()</script>"), "Hi there")
		long_text = "intro " * 60 + "the refund arrives in five days " + "outro " * 60
		piece = calc.snippet(long_text, "refund", 80)
		self.assertIn("refund", piece)
		self.assertTrue(piece.startswith("…") and piece.endswith("…"))
		self.assertEqual(calc.snippet("short", "x"), "short")

	def test_reading_and_helpful(self):
		self.assertEqual(calc.reading_minutes("word " * 450), 3)
		self.assertEqual(calc.reading_minutes(""), 1)
		self.assertEqual(calc.helpful_percent(3, 1), 75)
		self.assertIsNone(calc.helpful_percent(0, 0))


class TestStats(UnitTestCase):
	def test_percentile(self):
		self.assertEqual(calc.percentile([10, 20, 30, 40], 50), 25)
		self.assertEqual(calc.percentile([5], 90), 5)
		self.assertIsNone(calc.percentile([], 50))

	def test_csat(self):
		stats = calc.csat_stats([5, 4, 3, 5, None, 1])
		self.assertEqual((stats["count"], stats["average"], stats["csat"]), (5, 3.6, 60.0))
		self.assertEqual(stats["distribution"][5], 2)
		self.assertIsNone(calc.csat_stats([])["average"])

	def test_auto_close(self):
		self.assertTrue(calc.auto_close_due("2026-12-01 10:00", 7, "2026-12-08 10:00"))
		self.assertFalse(calc.auto_close_due("2026-12-01 10:00", 7, "2026-12-08 09:59"))
		self.assertFalse(calc.auto_close_due(None, 7, "2026-12-08"))


class TestCannedResponses(UnitTestCase):
	def test_placeholders(self):
		text = calc.render_placeholders(
			"Hi {{ ticket.contact_name }}, ticket {{ticket.name}} is with {{ agent }}.{{ ticket.missing }}{{ nothing.here }}",
			{"ticket": {"contact_name": "Ana <script>", "name": "HT-1"}, "agent": "Sam"},
		)
		self.assertEqual(text, "Hi Ana &lt;script&gt;, ticket HT-1 is with Sam.")

	def test_no_code_runs(self):
		self.assertEqual(
			calc.render_placeholders("{{ 7*7 }} {% for x in y %}", {}), "{{ 7*7 }} {% for x in y %}"
		)


class TestBacklogBuckets(UnitTestCase):
	def test_buckets(self):
		from help_center.help_tickets.report.help_backlog_ageing.help_backlog_ageing import bucket

		self.assertEqual(
			[bucket(d) for d in (0.2, 2, 5, 10, 20, 60)],
			["Under 1 day", "1-3 days", "3-7 days", "1-2 weeks", "2-4 weeks", "Over 4 weeks"],
		)
