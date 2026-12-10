"""Whitelisted endpoints of the desk screens. Each checks the document permission it acts on."""

import frappe
from frappe import _

from help_center.utils import calculations as calc
from help_center.utils import customers, tickets
from help_center.utils.roles import STAFF, require


def _doc(doctype: str, name: str, ptype: str = "write"):
	doc = frappe.get_doc(doctype, name)
	doc.check_permission(ptype)
	return doc


# ---------------------------------------------------------------- customers
@frappe.whitelist()
def invite_customer(customer: str) -> str:
	return customers.ensure_portal_user(_doc("Help Customer", customer))


# ---------------------------------------------------------------- tickets
@frappe.whitelist()
def merge_tickets(source: str, target: str) -> None:
	tickets.merge(_doc("Help Ticket", source), _doc("Help Ticket", target))


# ---------------------------------------------------------------- canned responses
@frappe.whitelist()
def canned_responses(ticket: str) -> list[dict]:
	doc = _doc("Help Ticket", ticket, "read")
	rows = frappe.get_all(
		"Help Canned Response",
		or_filters={"is_shared": 1, "owner": frappe.session.user},
		fields=["name", "title", "team", "set_status", "set_priority", "usage_count"],
		order_by="usage_count desc, title asc",
	)
	# a response without a team is for everyone
	return [r for r in rows if not r.team or r.team == doc.team]


@frappe.whitelist()
def render_canned(ticket: str, response: str) -> dict:
	"""The response filled in for the ticket, and the status and priority it sets."""
	doc = _doc("Help Ticket", ticket, "write")
	canned = frappe.get_doc("Help Canned Response", response)
	if not canned.is_shared and canned.owner != frappe.session.user:
		raise frappe.PermissionError
	from help_center.utils.settings import brand_name

	html = calc.render_placeholders(
		canned.response,
		{
			"ticket": doc.as_dict(),
			"agent_name": frappe.utils.get_fullname(frappe.session.user),
			"brand": brand_name(),
		},
	)
	frappe.db.set_value(
		"Help Canned Response",
		canned.name,
		"usage_count",
		(canned.usage_count or 0) + 1,
		update_modified=False,
	)
	return {
		"content": html,
		"subject": f"Re: [#{doc.name}] {doc.subject}",
		"set_status": canned.set_status,
		"set_priority": canned.set_priority,
	}


@frappe.whitelist()
def send_csat(ticket: str) -> bool:
	require(*STAFF)
	from help_center.utils import csat

	return csat.send_request(_doc("Help Ticket", ticket, "read"))


# ---------------------------------------------------------------- API channel
def _api_channel() -> str:
	"""The active API channel whose key came in the X-Help-Key header."""
	import hmac

	key = frappe.get_request_header("X-Help-Key") or ""
	if key:
		for name in frappe.get_all(
			"Help Channel", filters={"channel_type": "API", "is_active": 1}, pluck="name"
		):
			stored = frappe.get_doc("Help Channel", name).get_password("api_key", raise_exception=False) or ""
			if stored and hmac.compare_digest(stored, key):
				return name
	frappe.throw(_("Send a valid key in the X-Help-Key header."), frappe.AuthenticationError)


@frappe.whitelist(allow_guest=True, methods=["POST"])
def create_ticket(
	subject: str,
	description: str,
	email: str,
	name: str | None = None,
	priority: str | None = None,
	ticket_type: str | None = None,
) -> dict:
	"""Open a ticket from another system (a website widget, a monitoring tool, a CRM)."""
	from frappe.rate_limiter import rate_limit

	@rate_limit(limit=300, seconds=3600)
	def _create():
		channel = _api_channel()
		if priority and priority not in calc.PRIORITIES:
			frappe.throw(_("Priority is one of {0}.").format(", ".join(calc.PRIORITIES)))
		doc = frappe.get_doc(
			{
				"doctype": "Help Ticket",
				"subject": (subject or "").strip()[:140],
				"description": frappe.utils.sanitize_html(description or ""),
				"raised_by": (email or "").strip().lower(),
				"contact_name": (name or "").strip()[:140] or None,
				"priority": priority or None,
				"ticket_type": ticket_type
				if ticket_type and frappe.db.exists("Help Ticket Type", ticket_type)
				else None,
				"channel": "API",
				"via_channel": channel,
			}
		)
		if not doc.raised_by or not frappe.utils.validate_email_address(doc.raised_by):
			frappe.throw(_("Send the customer's email address."))
		doc.flags.ignore_permissions = True
		doc.flags.priority_set = bool(priority)
		doc.insert()
		return {
			"ticket": doc.name,
			"status": doc.status,
			"priority": doc.priority,
			"team": doc.team,
			"agent": doc.agent,
		}

	return _create()


@frappe.whitelist(allow_guest=True)
def ticket_status(ticket: str) -> dict:
	"""Where a ticket opened through the API stands."""
	channel = _api_channel()
	doc = frappe.get_doc("Help Ticket", ticket)
	if doc.via_channel != channel:
		raise frappe.PermissionError
	return {
		k: doc.get(k)
		for k in ("name", "status", "priority", "agent", "sla_status", "resolved_on", "modified")
	}


# ---------------------------------------------------------------- pages
INBOX_FIELDS = [
	"name",
	"subject",
	"status",
	"priority",
	"sla_status",
	"agent",
	"team",
	"contact_name",
	"raised_by",
	"first_response_due",
	"first_responded_on",
	"resolution_due",
	"last_customer_reply",
	"modified",
	"channel",
]


@frappe.whitelist()
def inbox(view: str = "mine") -> list[dict]:
	require(*STAFF)
	from help_center.utils.permissions import teams_of

	open_statuses = ("Open", "In Progress", "Waiting on Customer", "On Hold")
	filters = {"status": ("in", open_statuses)}
	if view == "mine":
		filters["agent"] = frappe.session.user
	elif view == "unassigned":
		filters["agent"] = ("is", "not set")
	elif view == "team":
		filters["team"] = ("in", teams_of(frappe.session.user) or [""])
	elif view == "risk":
		filters["sla_status"] = ("in", ("At Risk", "Breached"))
	elif view == "waiting":
		filters["status"] = "Waiting on Customer"
	rows = frappe.get_list(
		"Help Ticket", filters=filters, fields=INBOX_FIELDS, order_by="modified desc", limit_page_length=300
	)
	# most urgent first, then whatever is due soonest
	rank = {p: i for i, p in enumerate(reversed(calc.PRIORITIES))}
	far = frappe.utils.get_datetime("2999-12-31")
	return sorted(
		rows,
		key=lambda r: (
			rank.get(r.priority, 9),
			frappe.utils.get_datetime(r.first_response_due if not r.first_responded_on else r.resolution_due)
			if (r.first_response_due or r.resolution_due)
			else far,
		),
	)


@frappe.whitelist()
def take_ticket(ticket: str) -> str:
	doc = _doc("Help Ticket", ticket)
	doc.agent = frappe.session.user
	if doc.status == "Open":
		doc.status = "In Progress"
	doc.save()
	return doc.agent


@frappe.whitelist()
def dashboard() -> dict:
	require(*STAFF)
	from frappe.utils import add_days, getdate, nowdate

	from help_center.utils import reports

	today = getdate(nowdate())
	days = [add_days(today, -i) for i in range(13, -1, -1)]
	created = dict(
		frappe.db.sql(
			"select date(creation), count(*) from `tabHelp Ticket` where creation >= %s group by date(creation)",
			days[0],
		)
	)
	resolved = dict(
		frappe.db.sql(
			"select date(resolved_on), count(*) from `tabHelp Ticket` where resolved_on >= %s group by date(resolved_on)",
			days[0],
		)
	)
	since = add_days(today, -30)
	agents = frappe.db.sql(
		"""select agent, count(*) as resolved, avg(first_response_minutes) as frt, avg(nullif(csat_rating, 0)) as csat,
			sum(response_breached = 0 and resolution_breached = 0) * 100 / count(*) as sla
		from `tabHelp Ticket` where agent is not null and resolved_on >= %s group by agent order by resolved desc limit 15""",
		since,
		as_dict=True,
	)
	for row in agents:
		row.agent_name = frappe.utils.get_fullname(row.agent)
	return {
		"kpis": reports.kpis(),
		"days": [
			{"label": d.strftime("%d %b"), "created": created.get(d, 0), "resolved": resolved.get(d, 0)}
			for d in days
		],
		"by_channel": frappe.db.sql(
			"select channel, count(*) from `tabHelp Ticket` where creation >= %s group by channel order by 2 desc",
			since,
		),
		"backlog": frappe.db.sql(
			"""select coalesce(team, ''), count(*), sum(sla_status = 'Breached') from `tabHelp Ticket`
			where status in ('Open', 'In Progress', 'Waiting on Customer', 'On Hold') group by team order by 2 desc"""
		),
		"agents": agents,
	}


# ---------------------------------------------------------------- ERPNext
@frappe.whitelist(methods=["POST"])
def import_from_erpnext() -> dict:
	from help_center.utils import erpnext
	from help_center.utils.roles import MANAGER

	require(MANAGER)
	return erpnext.import_customers()


# ---------------------------------------------------------------- demo
@frappe.whitelist(methods=["POST"])
def load_demo() -> dict:
	"""Sample teams, SLA policies, knowledge base and tickets made through the real flows."""
	from help_center.utils import demo
	from help_center.utils.roles import MANAGER

	require(MANAGER)
	return demo.load()
