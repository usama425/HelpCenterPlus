"""Who hears about what: desk notifications and live updates. Emails go out from utils/emails.py."""

import contextlib

import frappe
from frappe import _

from help_center.utils.roles import MANAGER


def publish(kind: str, **data) -> None:
	"""Tell open HelpCenter+ pages that something changed; they reload what they show."""
	with contextlib.suppress(Exception):
		frappe.publish_realtime("help_update", {"kind": kind, **data}, after_commit=True)


def users_with_roles(roles=(MANAGER,)) -> list[str]:
	users = frappe.get_all(
		"Has Role", filters={"role": ("in", list(roles)), "parenttype": "User"}, pluck="parent", distinct=True
	)
	return [
		u
		for u in frappe.get_all("User", filters={"name": ("in", users or [""]), "enabled": 1}, pluck="name")
		if u not in ("Administrator", "Guest")
	]


def notify(users, subject: str, doctype: str | None = None, name: str | None = None) -> None:
	"""A Notification Log entry (the bell in the desk)."""
	users = sorted({u for u in (users or []) if u and u not in ("Guest", "Administrator")})
	if not users:
		return
	try:
		from frappe.desk.doctype.notification_log.notification_log import enqueue_create_notification

		enqueue_create_notification(
			users,
			{
				"type": "Alert",
				"document_type": doctype,
				"document_name": name,
				"subject": subject,
				"email_content": subject,
				"from_user": frappe.session.user,
			},
		)
	except Exception:
		frappe.log_error(title="HelpCenter+: could not create a notification")


def ticket_created(ticket) -> None:
	from help_center.utils import emails

	# email tickets are acknowledged once their first mail is filed (utils/inbox.py)
	if ticket.channel in ("Portal", "API"):
		emails.auto_reply(ticket)
	publish("ticket", name=ticket.name)


def ticket_assigned(ticket, user: str) -> None:
	if user != frappe.session.user and frappe.db.get_single_value(
		"HelpCenter Settings", "notify_agent_on_assign"
	):
		notify(
			[user],
			_("{0} assigned to you: {1}").format(ticket.name, ticket.subject),
			"Help Ticket",
			ticket.name,
		)


def ticket_resolved(ticket) -> None:
	from help_center.utils import emails

	emails.resolved(ticket)
	publish("ticket", name=ticket.name)
