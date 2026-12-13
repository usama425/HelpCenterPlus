"""HelpCenter+ emails to customers and managers. A failed email never stops the action that sent it.

Every email about a ticket carries [#HT-00042] in its subject and is filed on the ticket, so a reply
threads back to it.
"""

import frappe
from frappe import _
from frappe.utils import cint, get_url

from help_center.utils import calculations as calc
from help_center.utils.notify import users_with_roles
from help_center.utils.roles import MANAGER
from help_center.utils.settings import brand_name, desk_url, get_settings


def can_send_email() -> bool:
	return bool(frappe.conf.get("mail_server")) or bool(
		frappe.db.exists("Email Account", {"enable_outgoing": 1})
	)


def _on(flag: str) -> bool:
	return bool(cint(get_settings().get(flag)))


def ticket_link(ticket) -> str:
	return get_url(f"/my-tickets/{ticket.name}?key={ticket.access_key}")


def _send(ticket, recipients, subject: str, template: str, args: dict, as_communication: bool = True) -> bool:
	recipients = [r for r in dict.fromkeys(recipients or []) if r and r not in ("Administrator", "Guest")]
	if not recipients or not can_send_email() or frappe.flags.in_test or frappe.flags.in_help_demo:
		return False
	try:
		message = frappe.render_template(
			f"templates/emails/{template}.html",
			{
				"site_url": get_url(),
				"brand": brand_name(),
				"settings": get_settings(),
				"ticket": ticket,
				**args,
			},
		)
		if ticket and as_communication:
			# filed on the ticket like an agent reply, so it shows on the timeline and replies thread
			from frappe.core.doctype.communication.email import make

			# our own notices are not agent replies: utils/inbox.py ignores them
			frappe.flags.help_center_notice = True
			try:
				make(
					doctype="Help Ticket",
					name=ticket.name,
					subject=subject,
					content=message,
					recipients=", ".join(recipients),
					sender=frappe.db.get_value("Email Account", ticket.email_account, "email_id")
					if ticket.email_account
					else None,
					send_email=True,
					communication_medium="Email",
				)
			finally:
				frappe.flags.help_center_notice = False
		else:
			frappe.sendmail(
				recipients=recipients,
				subject=subject,
				message=message,
				reference_doctype=ticket.doctype if ticket else None,
				reference_name=ticket.name if ticket else None,
				delayed=True,
			)
	except Exception:
		frappe.log_error(title=f"HelpCenter+: could not send {template}")
		return False
	else:
		return True


def subject_of(ticket, text: str) -> str:
	return f"[#{ticket.name}] {text}"


def acknowledge(ticket) -> bool:
	if not _on("notify_customer_on_create") or ticket.channel not in ("Email", "Portal", "API"):
		return False
	return _send(
		ticket,
		[ticket.raised_by],
		subject_of(ticket, _("We received your request: {0}").format(ticket.subject)),
		"help_ticket_received",
		{"link": ticket_link(ticket)},
		as_communication=False,
	)


def auto_reply(ticket) -> bool:
	"""The channel's own automatic reply, instead of the standard acknowledgement."""
	channel = frappe.get_cached_doc("Help Channel", ticket.via_channel) if ticket.via_channel else None
	if not channel or not channel.auto_reply or not channel.auto_reply_message:
		return acknowledge(ticket)
	body = calc.render_placeholders(channel.auto_reply_message, {"ticket": ticket.as_dict()})
	return _send(
		ticket,
		[ticket.raised_by],
		subject_of(ticket, ticket.subject),
		"help_auto_reply",
		{"body": body, "link": ticket_link(ticket)},
		as_communication=False,
	)


def resolved(ticket) -> bool:
	if not _on("notify_on_resolve"):
		return False
	return _send(
		ticket,
		[ticket.raised_by],
		subject_of(ticket, _("Resolved: {0}").format(ticket.subject)),
		"help_ticket_resolved",
		{"link": ticket_link(ticket)},
	)


def csat_request(ticket, links: list[dict]) -> bool:
	if not _on("send_csat"):
		return False
	return _send(
		ticket,
		[ticket.raised_by],
		subject_of(ticket, _("How did we do? {0}").format(ticket.subject)),
		"help_csat_request",
		{"links": links},
		as_communication=False,
	)


def daily_digest(figures: dict) -> bool:
	if not _on("send_daily_digest"):
		return False
	return _send(
		None,
		users_with_roles((MANAGER,)),
		_("{0}: today's support figures").format(brand_name()),
		"help_digest",
		{"f": figures, "link": desk_url("helpcenter", full=True)},
		as_communication=False,
	)
