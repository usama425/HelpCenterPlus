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
