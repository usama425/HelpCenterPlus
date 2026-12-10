"""Row-level access to tickets.

Customers (website users) reach only their own tickets. With "Agents See Only Their Teams" ticked, a
Help Agent sees tickets of the teams they belong to, tickets assigned to them and tickets with no team;
Help Managers and System Managers always see everything.
"""

import frappe

from help_center.utils.customers import customer_for_user
from help_center.utils.roles import AGENT, CUSTOMER, MANAGER, roles
from help_center.utils.settings import request_cache, setting


def teams_of(user: str) -> list[str]:
	cache = request_cache("teams_of")
	if user not in cache:
		cache[user] = frappe.get_all(
			"Help Team Member",
			filters={"user": user, "parenttype": "Help Team"},
			pluck="parent",
			distinct=True,
		)
	return cache[user]


def _scope(user: str):
	mine = roles(user)
	if "System Manager" in mine or MANAGER in mine:
		return None
	if AGENT in mine:
		return ("agent", user) if setting("restrict_agents_to_teams") else None
	if CUSTOMER in mine:
		return ("customer", customer_for_user(user) or "__none__")
	return None


def ticket_query(user: str | None = None, doctype: str | None = None) -> str:
	user = user or frappe.session.user
	scope = _scope(user)
	if not scope:
		return ""
	kind, who = scope
	if kind == "customer":
		return f"`tabHelp Ticket`.`customer` = {frappe.db.escape(who)}"
	teams = ", ".join(frappe.db.escape(t) for t in teams_of(who)) or "''"
	return (
		f"(`tabHelp Ticket`.`agent` = {frappe.db.escape(who)} or ifnull(`tabHelp Ticket`.`team`, '') = ''"
		f" or `tabHelp Ticket`.`team` in ({teams}))"
	)


def ticket_permission(doc, ptype=None, user=None) -> bool:
	user = user or frappe.session.user
	scope = _scope(user)
	if not scope:
		return True
	kind, who = scope
	if kind == "customer":
		return doc.customer == who
	return doc.agent == who or not doc.team or doc.team in teams_of(who)
