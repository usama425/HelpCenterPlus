"""Sample data made through HelpCenter+'s real flows, with two weeks of history.

Three agents in two teams, a premium SLA for key accounts, organisations matched by email domain,
routing rules, canned responses, a published knowledge base, and tickets from email, the portal, the
API and the phone: answered, waiting, resolved and rated, one breached and one still unassigned.
"""

import frappe
from frappe import _
from frappe.utils import add_to_date, now_datetime

from help_center.utils import csat, sla
from help_center.utils.roles import AGENT, MANAGER
from help_center.utils.settings import clear_cache

AGENTS = [
	("ana.ruiz@example.com", "Ana", "Ruiz"),
	("ben.osei@example.com", "Ben", "Osei"),
	("chen.li@example.com", "Chen", "Li"),
]
ARTICLES = {
	("Getting Started", "🚀"): [
		(
			"Set up your account in five minutes",
			"setup, onboarding, first steps",
			"Create your workspace, invite your team and connect your email. Each step takes about a minute.",
		),
		(
			"Invite your team",
			"users, invite, colleagues",
			"Open Settings, then Team, and enter their email addresses. Invitations expire after seven days.",
		),
	],
	("Account and Login", "🔐"): [
		(
			"Reset your password",
			"password, login, forgot, locked",
			"On the login page click Forgot password, enter your email and follow the link we send. The link works for one hour.",
		),
		(
			"Turn on two-factor authentication",
			"2fa, security, otp",
			"Open your profile, choose Security and scan the QR code with an authenticator app.",
		),
	],
	("Billing", "💳"): [
		(
			"Download an invoice",
			"invoice, receipt, billing",
			"Go to Billing, then Invoices, and click the download icon next to the invoice you need.",
		),
		(
			"Change your payment card",
			"card, payment, billing",
			"Billing, Payment Methods, Add Card. The new card is used from the next invoice.",
		),
		(
			"Request a refund",
			"refund, money back, cancel",
			"Refunds are possible within 30 days of payment. Reply to your invoice email or open a ticket with the invoice number.",
		),
	],
	("Troubleshooting", "🛠"): [
		(
			"Emails are not arriving",
			"email, spam, notifications",
			"Check the spam folder, then add our sending address to your contacts. Corporate filters may hold mail for up to an hour.",
		),
	],
}
# subject, sender, channel, hours ago, status, priority (None = defaults), rating, description
TICKETS = [
	(
		"Cannot log in after password change",
		"maria@acme.example",
		"Email",
		300,
		"Resolved",
		None,
		5,
		"I changed my password and now the login page says invalid.",
	),
	(
		"Invoice for November missing",
		"paul@acme.example",
		"Portal",
		250,
		"Resolved",
		None,
		4,
		"Our November invoice is not in the billing page.",
	),
	(
		"API returns 500 on export",
		"devops@globex.example",
		"API",
		200,
		"Resolved",
		"High",
		3,
		"Export endpoint fails since this morning.",
	),
	(
		"Refund for duplicate charge",
		"lena@gmail.com",
		"Email",
		170,
		"Closed",
		None,
		5,
		"I was charged twice for the same month.",
	),
	(
		"How do I add a colleague?",
		"tom@initech.example",
		"Portal",
		120,
		"Resolved",
		"Low",
		4,
		"Where do I invite a new colleague?",
	),
	(
		"Service is down for our office",
		"it@globex.example",
		"Phone",
		80,
		"Resolved",
		"Urgent",
		2,
		"Nobody in the office can reach the app.",
	),
	(
		"Two-factor codes rejected",
		"sara@acme.example",
		"Email",
		50,
		"Waiting on Customer",
		None,
		None,
		"My authenticator codes are not accepted.",
	),
	(
		"Change billing address",
		"paul@acme.example",
		"Portal",
		30,
		"In Progress",
		None,
		None,
		"Please update our billing address to the new office.",
	),
	(
		"Emails from you go to spam",
		"nina@hotmail.com",
		"Email",
		20,
		"Open",
		None,
		None,
		"Your notification emails land in spam.",
	),
	(
		"Bulk import fails with large files",
		"devops@globex.example",
		"API",
		6,
		"Open",
		"High",
		None,
		"Imports over 10 MB time out.",
	),
	(
		"Question about plans",
		"jo@startup.example",
		"Portal",
		2,
		"Open",
		"Low",
		None,
		"Is there a discount for non-profits?",
	),
]


def load() -> dict:
	if frappe.db.exists("Help KB Category", "Getting Started"):
		frappe.throw(_("The demo data is already loaded."))
	frappe.flags.in_help_demo = True
	try:
		agents = make_agents()
		make_setup(agents)
		make_customers()
		articles = make_kb()
		tickets = make_tickets(agents)
	finally:
		frappe.flags.in_help_demo = False
	clear_cache()
	return {"agents": len(agents), "articles": len(articles), "tickets": len(tickets)}


def make_agents() -> list[str]:
	users = []
	for email, first, last in AGENTS:
		if not frappe.db.exists("User", email):
			user = frappe.get_doc(
				{
					"doctype": "User",
					"email": email,
					"first_name": first,
					"last_name": last,
					"send_welcome_email": 0,
					"user_type": "System User",
				}
			)
			user.flags.ignore_permissions = True
			user.insert()
		user = frappe.get_doc("User", email)
		user.flags.ignore_permissions = True
		user.add_roles(AGENT, *([MANAGER] if email == AGENTS[0][0] else []))
		users.append(email)
	return users


def make_setup(agents) -> None:
	frappe.get_doc(
		{
			"doctype": "Help SLA Policy",
			"policy_name": "Premium",
			"targets": [
				{"priority": "Urgent", "first_response_minutes": 15, "resolution_minutes": 120},
				{"priority": "High", "first_response_minutes": 30, "resolution_minutes": 240},
				{"priority": "Medium", "first_response_minutes": 60, "resolution_minutes": 480},
				{"priority": "Low", "first_response_minutes": 120, "resolution_minutes": 960},
			],
			"hours": [
				{"weekday": d, "start_time": "08:00:00", "end_time": "20:00:00"}
				for d in ("Monday", "Tuesday", "Wednesday", "Thursday", "Friday", "Saturday")
			],
		}
	).insert(ignore_permissions=True)
	support = frappe.get_doc("Help Team", "Support")
	support.update({"lead": agents[0], "assignment_method": "Least Open", "max_open_per_agent": 20})
	support.set("members", [{"user": a} for a in agents])
	support.save(ignore_permissions=True)
	frappe.get_doc(
		{
			"doctype": "Help Team",
			"team_name": "Billing",
			"lead": agents[0],
			"assignment_method": "Round Robin",
			"members": [{"user": agents[1]}, {"user": agents[2]}],
		}
	).insert(ignore_permissions=True)
	frappe.get_doc(
		{
			"doctype": "Help Team",
			"team_name": "Key Accounts",
			"lead": agents[0],
			"sla_policy": "Premium",
			"members": [{"user": agents[0]}, {"user": agents[2]}],
		}
	).insert(ignore_permissions=True)
	for rule in (
		{
			"rule_name": "Billing questions",
			"sequence": 10,
			"keywords": "invoice, refund, charge, billing, payment",
			"set_team": "Billing",
			"set_ticket_type": "Billing",
		},
		{
			"rule_name": "Outages are urgent",
			"sequence": 5,
			"keywords": "down, outage, cannot reach",
			"set_priority": "Urgent",
			"set_ticket_type": "Incident",
			"add_tags": "outage",
		},
		{
			"rule_name": "Globex goes to key accounts",
			"sequence": 1,
			"match_in": "Sender Domain",
			"keywords": "globex.example",
			"set_team": "Key Accounts",
		},
	):
		frappe.get_doc({"doctype": "Help Routing Rule", **rule}).insert(ignore_permissions=True)
	for title, status, body in (
		(
			"Need more information",
			"Waiting on Customer",
			"<p>Hi {{ ticket.contact_name }},</p><p>Thanks for writing in. Could you send a screenshot and the time it happened? That helps us find it quickly.</p><p>{{ agent_name }}</p>",
		),
		(
			"Password reset steps",
			None,
			"<p>Hi {{ ticket.contact_name }},</p><p>Click <b>Forgot password</b> on the login page and follow the emailed link (valid for one hour).</p><p>{{ agent_name }}</p>",
		),
		(
			"Solved, closing the ticket",
			"Resolved",
			"<p>Hi {{ ticket.contact_name }},</p><p>Glad that is sorted. I am marking ticket {{ ticket.name }} as resolved; just reply if anything comes back.</p><p>{{ agent_name }}</p>",
		),
	):
		frappe.get_doc(
			{"doctype": "Help Canned Response", "title": title, "set_status": status, "response": body}
		).insert(ignore_permissions=True)


def make_customers() -> None:
	for name, domains, tier, policy in (
		("Acme Corp", "acme.example", "Standard", None),
		("Globex", "globex.example", "Enterprise", "Premium"),
		("Initech", "initech.example", "Standard", None),
	):
		frappe.get_doc(
			{
				"doctype": "Help Organisation",
				"organisation_name": name,
				"domains": domains,
				"support_tier": tier,
				"sla_policy": policy,
			}
		).insert(ignore_permissions=True)


def make_kb() -> list[str]:
	made = []
	for seq, ((category, icon), articles) in enumerate(ARTICLES.items(), start=1):
		frappe.get_doc(
			{
				"doctype": "Help KB Category",
				"category_name": category,
				"icon": icon,
				"sequence": seq * 10,
				"description": _("Answers about {0}.").format(category.lower()),
			}
		).insert(ignore_permissions=True)
		for i, (title, keywords, text) in enumerate(articles):
			doc = frappe.get_doc(
				{
					"doctype": "Help KB Article",
					"title": title,
					"category": category,
					"status": "Published",
					"keywords": keywords,
					"summary": text.split(". ")[0] + ".",
					"content": f"<p>{text}</p><h3>{_('Still need help?')}</h3><p>{_('Open a ticket from the help centre and we will reply by email.')}</p>",
					"is_featured": 1 if i == 0 else 0,
				}
			).insert(ignore_permissions=True)
			frappe.db.set_value(
				"Help KB Article",
				doc.name,
				{"views": 40 + 13 * len(made), "deflections": len(made) % 4},
				update_modified=False,
			)
			made.append(doc.name)
	return made


def make_tickets(agents) -> list[str]:
	now = now_datetime()
	made = []
	for subject, sender, channel, hours_ago, status, priority, rating, text in TICKETS:
		opened = add_to_date(now, hours=-hours_ago)
		doc = frappe.get_doc(
			{
				"doctype": "Help Ticket",
				"subject": subject,
				"raised_by": sender,
				"channel": channel,
				"priority": priority,
				"description": f"<p>{text}</p>",
			}
		)
		doc.flags.ignore_permissions = True
		doc.flags.priority_set = bool(priority)
		doc.insert()
		# move it back in time and rebuild its clocks from there
		frappe.db.set_value("Help Ticket", doc.name, "creation", opened, update_modified=False)
		doc = frappe.get_doc("Help Ticket", doc.name)
		sla.apply(doc)
		if status != "Open" and hours_ago > 3:
			sla.mark_first_response(doc, add_to_date(opened, minutes=25 if hours_ago != 80 else 300))
		doc.flags.ignore_permissions = True
		doc.status = "In Progress" if status != "Open" else "Open"
		doc.save()
		if status in ("Waiting on Customer", "Resolved", "Closed"):
			doc.status = status if status != "Closed" else "Resolved"
			doc.resolution_notes = (
				"<p>" + _("Fixed and confirmed with the customer.") + "</p>"
				if doc.status == "Resolved"
				else None
			)
			doc.save()
			if doc.status == "Resolved":
				resolved = add_to_date(opened, hours=min(hours_ago - 1, 6 if hours_ago != 80 else 30))
				frappe.db.set_value("Help Ticket", doc.name, "resolved_on", resolved, update_modified=False)
				doc.reload()
				if rating:
					frappe.db.set_value("Help Ticket", doc.name, "csat_sent", 1, update_modified=False)
					csat.record(
						doc.name,
						doc.access_key,
						rating,
						_("Quick and friendly.") if rating >= 4 else _("Took too long."),
					)
		if status == "Closed":
			doc.reload()
			doc.status = "Closed"
			doc.save()
		made.append(doc.name)
	return made
