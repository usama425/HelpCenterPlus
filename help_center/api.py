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
