"""Customer satisfaction: a rating request after resolution and the one-click answer.

The request goes out a little after the ticket is resolved (the settings say how long), once. Its five
links carry the ticket's secret key, so the customer rates without logging in. One rating per ticket:
answering again changes it. Links stop working after the settings' number of days.
"""

import hmac

import frappe
from frappe import _
from frappe.utils import add_days, add_to_date, cint, get_datetime, get_url, now_datetime

from help_center.utils import calculations as calc
from help_center.utils.customers import refresh_customer
from help_center.utils.settings import setting_int


def rating_links(ticket) -> list[dict]:
	return [
		{"rating": r, "url": get_url(f"/rate?ticket={ticket.name}&key={ticket.access_key}&rating={r}")}
		for r in range(5, 0, -1)
	]


def due_requests(now=None) -> list[str]:
	"""Resolved tickets whose rating request is due."""
	hours = setting_int("csat_after_hours", 1)
	return frappe.get_all(
		"Help Ticket",
		filters={
			"status": ("in", ("Resolved", "Closed")),
			"csat_sent": 0,
			"raised_by": ("is", "set"),
			"resolved_on": (
				"between",
				(add_days(now or now_datetime(), -7), add_to_date(now or now_datetime(), hours=-hours)),
			),
		},
		pluck="name",
	)


def send_request(ticket) -> bool:
	from help_center.utils import emails

	doc = frappe.get_doc("Help Ticket", ticket) if isinstance(ticket, str) else ticket
	sent = emails.csat_request(doc, rating_links(doc))
	doc.db_set("csat_sent", 1, update_modified=False)
	return sent


def check_key(ticket, key: str) -> None:
	if not key or not hmac.compare_digest(str(ticket.access_key or ""), str(key)):
		raise frappe.PermissionError


def link_valid(ticket, now=None) -> bool:
	days = setting_int("csat_valid_days", 14)
	if not ticket.resolved_on:
		return False
	return not days or get_datetime(now or now_datetime()) <= get_datetime(add_days(ticket.resolved_on, days))


def record(ticket_name: str, key: str, rating, comment: str | None = None) -> dict:
	ticket = frappe.get_doc("Help Ticket", ticket_name)
	check_key(ticket, key)
	if ticket.status not in ("Resolved", "Closed"):
		frappe.throw(_("This ticket is not resolved yet."))
	if not link_valid(ticket):
		frappe.throw(_("This rating link has expired."))
	rating = cint(rating)
	if not 1 <= rating <= 5:
		frappe.throw(_("Choose 1 to 5 stars."))
	comment = (comment or "").strip()[:2000] or None
	existing = frappe.db.get_value("Help CSAT Response", {"ticket": ticket.name}, "name")
	doc = frappe.get_doc("Help CSAT Response", existing) if existing else frappe.new_doc("Help CSAT Response")
	doc.update(
		{
			"ticket": ticket.name,
			"rating": rating,
			"comment": comment if comment is not None else doc.get("comment"),
			"submitted_on": now_datetime(),
		}
	)
	doc.flags.ignore_permissions = True
	doc.save()
	ticket.db_set({"csat_rating": rating, "csat_comment": doc.comment}, update_modified=False)
	refresh_customer(ticket.customer)
	if rating <= 2 and ticket.agent:
		from help_center.utils import notify

		lead = frappe.db.get_value("Help Team", ticket.team, "lead") if ticket.team else None
		notify.notify(
			[ticket.agent, lead],
			_("{0} rated {1} with {2} star(s)").format(ticket.contact_name, ticket.name, rating),
			"Help Ticket",
			ticket.name,
		)
	return {"rating": rating, "comment": doc.comment}


def stats(filters: dict | None = None) -> dict:
	ratings = frappe.get_all("Help CSAT Response", filters=filters or {}, pluck="rating")
	return calc.csat_stats(ratings)
