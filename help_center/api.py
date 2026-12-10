"""Whitelisted endpoints of the desk screens. Each checks the document permission it acts on."""

import frappe
from frappe import _

from help_center.utils import customers, tickets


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
