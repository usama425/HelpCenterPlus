"""Scheduled jobs. Each ticket runs in its own savepoint, so one bad record does not stop the rest."""

import frappe
from frappe import _
from frappe.utils import cint, now_datetime

from help_center.utils import calculations as calc
from help_center.utils import sla
from help_center.utils.settings import clear_cache, setting, setting_int

OPEN = ("Open", "In Progress", "Waiting on Customer", "On Hold")


def _each(items, fn, title) -> int:
	done = 0
	for item in items:
		try:
			frappe.db.savepoint("help_task")
			fn(item)
			done += 1
		except Exception:
			frappe.db.rollback(save_point="help_task")
			frappe.log_error(title=_("{0}: {1}").format(title, item))
		if not frappe.flags.in_test:
			frappe.db.commit()
	return done


def refresh_sla(now=None) -> dict:
	"""Every few minutes: move the clocks, warn about tickets at risk, escalate breaches."""
	clear_cache()
	now = now or now_datetime()
	moved = {}

	def one(name):
		ticket = frappe.get_doc("Help Ticket", name)
		before = ticket.sla_status
		after = sla.refresh(ticket, now)
		values = {"sla_status": after}
		if after == "Breached" and not ticket.escalated and cint(setting("escalate_breached", 1)):
			values["priority"] = calc.raise_priority(ticket.priority)
			values["escalated"] = 1
		if after != before or len(values) > 1:
			frappe.db.set_value("Help Ticket", name, values, update_modified=False)
			moved[after] = moved.get(after, 0) + 1
			if after in ("At Risk", "Breached") and before != after:
				warn(ticket, after)

	names = frappe.get_all(
		"Help Ticket", filters={"status": ("in", OPEN), "sla_policy": ("is", "set")}, pluck="name"
	)
	_each(names, one, _("SLA refresh"))
	return moved


def warn(ticket, state: str) -> None:
	from help_center.utils import notify

	users = [ticket.agent]
	if cint(setting("notify_team_lead", 1)) and ticket.team:
		users.append(frappe.db.get_value("Help Team", ticket.team, "lead"))
	if not ticket.agent:
		users += notify.users_with_roles()
	text = (
		_("{0} is at risk of missing its SLA: {1}") if state == "At Risk" else _("{0} breached its SLA: {1}")
	).format(ticket.name, ticket.subject)
	notify.notify(users, text, "Help Ticket", ticket.name)
	frappe.publish_realtime(
		"help_update", {"kind": "sla", "name": ticket.name, "state": state}, after_commit=True
	)


def hourly():
	"""Rating requests after resolution, and closing tickets resolved long enough ago."""
	clear_cache()
	from help_center.utils import csat

	if cint(setting("send_csat", 1)):
		_each(csat.due_requests(), csat.send_request, _("Rating request"))
	auto_close()


def auto_close(now=None) -> int:
	days = setting_int("auto_close_days", 7)
	if not days:
		return 0
	now = now or now_datetime()

	def close(name):
		ticket = frappe.get_doc("Help Ticket", name)
		if calc.auto_close_due(ticket.resolved_on, days, now):
			ticket.status = "Closed"
			ticket.flags.ignore_permissions = True
			ticket.save()
			ticket.add_comment("Info", _("Closed automatically {0} days after it was resolved.").format(days))

	return _each(
		frappe.get_all("Help Ticket", filters={"status": "Resolved"}, pluck="name"), close, _("Auto close")
	)


def send_daily_digest():
	from help_center.utils import emails, reports

	emails.daily_digest(reports.digest_figures())
