"""Email on tickets: every Communication linked to a Help Ticket moves the ticket along.

Frappe's Email Account (Append To: Help Ticket) turns a new mail into a ticket and files replies on the
ticket they answer. HelpCenter+ then:

- on the first mail of a ticket, copies the body into the description, finds the channel of the
  receiving account (team, type and priority defaults, auto-reply) and assigns it;
- files a reply that Frappe could not thread (but whose subject carries [#HT-00042]) on that ticket;
- on a customer reply, resumes a waiting ticket or reopens a resolved one; a reply to a ticket closed
  longer than the reopen window starts a new ticket that points to the old one;
- on an agent reply, stamps the first response and, if the settings say so, waits on the customer.
"""

import frappe
from frappe import _
from frappe.utils import add_days, cint, get_datetime, now_datetime

from help_center.utils import calculations as calc
from help_center.utils import sla, tickets
from help_center.utils.settings import setting, setting_int


def on_communication(comm, method=None) -> None:
	if (
		comm.reference_doctype != "Help Ticket"
		or not comm.reference_name
		or comm.communication_type != "Communication"
	):
		return
	if frappe.flags.help_center_notice:
		return  # our own notice (utils/emails.py), not an agent reply
	if not frappe.db.exists("Help Ticket", comm.reference_name):
		return
	ticket = frappe.get_doc("Help Ticket", comm.reference_name)
	if comm.sent_or_received == "Received":
		if refile_reply(comm, ticket):
			return
		first = (
			frappe.db.count(
				"Communication",
				{
					"reference_doctype": "Help Ticket",
					"reference_name": ticket.name,
					"communication_type": "Communication",
					"sent_or_received": "Received",
				},
			)
			<= 1
		)
		if first and not ticket.last_customer_reply and ticket.channel == "Email":
			first_mail(ticket, comm)
		else:
			customer_reply(ticket, comm)
	elif comm.sent_or_received == "Sent":
		agent_reply(ticket, comm)


def _save(ticket) -> None:
	ticket.flags.ignore_permissions = True
	ticket.flags.ignore_mandatory = True
	ticket.save()


def first_mail(ticket, comm) -> None:
	ticket.description = ticket.description or comm.content
	ticket.last_customer_reply = comm.communication_date or now_datetime()
	if comm.email_account and not ticket.via_channel:
		ticket.email_account = comm.email_account
		channel = frappe.db.get_value(
			"Help Channel", {"email_account": comm.email_account, "is_active": 1}, "name"
		)
		if channel:
			ticket.via_channel = channel
			tickets.apply_defaults(ticket)
	before_team = ticket.team
	tickets.apply_routing(ticket)
	sla.apply(ticket)
	sla.refresh(ticket)
	_save(ticket)
	if ticket.team and (ticket.team != before_team or not ticket.agent):
		if not ticket.agent:
			tickets.auto_assign(ticket)
	from help_center.utils import emails

	emails.auto_reply(ticket)


def customer_reply(ticket, comm) -> None:
	when = comm.communication_date or now_datetime()
	if ticket.status == "Closed":
		window = setting_int("reopen_days", 14)
		if (
			not window
			or not ticket.closed_on
			or get_datetime(ticket.closed_on) < get_datetime(add_days(now_datetime(), -window))
		):
			follow_up(ticket, comm)
			return
	ticket.last_customer_reply = when
	if ticket.status in ("Waiting on Customer", "Resolved", "Closed"):
		ticket.status = "Open"
	_save(ticket)
	if ticket.agent:
		from help_center.utils import notify

		notify.notify(
			[ticket.agent],
			_("{0} replied on {1}").format(ticket.contact_name or ticket.raised_by, ticket.name),
			"Help Ticket",
			ticket.name,
		)
	frappe.publish_realtime(
		"help_ticket_update",
		{"name": ticket.name, "status": ticket.status, "agent": ticket.agent},
		after_commit=True,
	)


def follow_up(old, comm) -> str:
	"""A reply to a ticket closed long ago: a new ticket linked to it."""
	new = frappe.get_doc(
		{
			"doctype": "Help Ticket",
			"subject": calc.clean_subject(comm.subject) or old.subject,
			"raised_by": old.raised_by,
			"contact_name": old.contact_name,
			"customer": old.customer,
			"channel": "Email",
			"ticket_type": old.ticket_type,
			"team": old.team,
			"description": comm.content,
			"duplicate_of": old.name,
			"email_account": old.email_account,
			"via_channel": old.via_channel,
		}
	)
	new.flags.ignore_permissions = True
	new.insert()
	frappe.db.set_value("Communication", comm.name, "reference_name", new.name, update_modified=False)
	new.add_comment("Info", _("Follows up closed ticket {0}").format(old.name))
	return new.name


def agent_reply(ticket, comm) -> None:
	when = comm.communication_date or now_datetime()
	ticket.last_agent_reply = when
	sla.mark_first_response(ticket, when)
	if cint(setting("wait_after_reply", 1)) and ticket.status in ("Open", "In Progress"):
		ticket.status = "Waiting on Customer"
	if not ticket.agent and frappe.session.user not in ("Guest", "Administrator"):
		ticket.agent = frappe.session.user
	_save(ticket)


def refile_reply(comm, new_ticket) -> bool:
	"""A reply Frappe did not thread made a new ticket: move it to the ticket its subject names."""
	ref = calc.ticket_reference(comm.subject)
	if not ref or ref == new_ticket.name or not frappe.db.exists("Help Ticket", ref):
		return False
	fresh = (now_datetime() - get_datetime(new_ticket.creation)).total_seconds() < 300
	only_mail = (
		frappe.db.count(
			"Communication", {"reference_doctype": "Help Ticket", "reference_name": new_ticket.name}
		)
		<= 1
	)
	if not (fresh and only_mail and new_ticket.channel == "Email"):
		return False
	frappe.db.set_value("Communication", comm.name, "reference_name", ref, update_modified=False)
	for todo in frappe.get_all(
		"ToDo", filters={"reference_type": "Help Ticket", "reference_name": new_ticket.name}, pluck="name"
	):
		frappe.delete_doc("ToDo", todo, ignore_permissions=True)
	frappe.db.delete("Comment", {"reference_doctype": "Help Ticket", "reference_name": new_ticket.name})
	frappe.delete_doc("Help Ticket", new_ticket.name, ignore_permissions=True, force=True)
	target = frappe.get_doc("Help Ticket", ref)
	comm.reference_name = ref
	customer_reply(target, comm)
	return True
