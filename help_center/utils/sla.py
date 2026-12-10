"""SLA clocks of tickets.

The policy comes from the ticket's organisation, else its team, else the settings' default (else the
policy marked default). Its target for the ticket's priority gives two clocks: first response and
resolution, both counted in the policy's working hours. The clocks stop while the ticket waits on the
customer or is on hold (when the policy says so): the paused working minutes push both due dates.
"""

import frappe
from frappe.utils import cint, flt, get_datetime, now_datetime

from help_center.utils import calculations as calc
from help_center.utils.settings import request_cache, setting, setting_float

PAUSING = {"Waiting on Customer": "pause_on_waiting", "On Hold": "pause_on_hold"}
DONE = ("Resolved", "Closed")


def policy_for(ticket) -> str | None:
	for doctype, field in (("Help Organisation", "organisation"), ("Help Team", "team")):
		if ticket.get(field):
			policy = frappe.db.get_value(doctype, ticket.get(field), "sla_policy")
			if policy and frappe.db.get_value("Help SLA Policy", policy, "is_active"):
				return policy
	default = setting("default_sla_policy")
	if default and frappe.db.get_value("Help SLA Policy", default, "is_active"):
		return default
	return frappe.db.get_value("Help SLA Policy", {"is_default": 1, "is_active": 1}, "name")


def policy_doc(name: str):
	cache = request_cache("sla_policies")
	if name not in cache:
		cache[name] = frappe.get_cached_doc("Help SLA Policy", name)
	return cache[name]


def schedule_of(policy) -> dict | None:
	cache = request_cache("sla_schedules")
	if policy.name not in cache:
		cache[policy.name] = calc.make_schedule(
			[r.as_dict() for r in policy.hours], [h.holiday_date for h in policy.holidays]
		)
	return cache[policy.name]


def targets(policy, priority: str) -> tuple[int, int] | tuple[None, None]:
	for row in policy.targets:
		if row.priority == priority:
			return cint(row.first_response_minutes), cint(row.resolution_minutes)
	return None, None


def opened_on(ticket):
	return get_datetime(ticket.get("creation") or now_datetime())


def is_pausing(policy, status: str) -> bool:
	field = PAUSING.get(status)
	return bool(field and policy and cint(policy.get(field)))


def apply(ticket) -> None:
	"""Choose the policy and set the due dates (on a new ticket, or when the priority or team changes)."""
	name = policy_for(ticket)
	ticket.sla_policy = name
	if not name:
		ticket.first_response_due = ticket.resolution_due = None
		return
	policy = policy_doc(name)
	schedule = schedule_of(policy)
	first, resolution = targets(policy, ticket.priority)
	paused = flt(ticket.paused_minutes)
	ticket.first_response_due = calc.due_by(opened_on(ticket), first, schedule, paused)
	ticket.resolution_due = calc.due_by(opened_on(ticket), resolution, schedule, paused)


def on_status_change(ticket, before_status: str | None, now=None) -> None:
	"""Stop or restart the clock, and stamp resolution."""
	now = get_datetime(now or now_datetime())
	policy = policy_doc(ticket.sla_policy) if ticket.sla_policy else None
	schedule = schedule_of(policy) if policy else None
	was_paused, pauses = bool(ticket.paused_since), is_pausing(policy, ticket.status)
	if was_paused and not pauses:
		ticket.paused_minutes = round(
			flt(ticket.paused_minutes) + calc.business_minutes_between(ticket.paused_since, now, schedule), 1
		)
		ticket.paused_since = None
		if policy:
			apply(ticket)
	elif pauses and not was_paused:
		ticket.paused_since = now
	if ticket.status in DONE and before_status not in DONE:
		ticket.resolved_on = ticket.resolved_on or now
		ticket.resolution_minutes = round(
			max(
				calc.business_minutes_between(opened_on(ticket), ticket.resolved_on, schedule)
				- flt(ticket.paused_minutes),
				0,
			),
			1,
		)
		ticket.resolution_breached = (
			1
			if ticket.resolution_due
			and get_datetime(ticket.resolved_on) > get_datetime(ticket.resolution_due)
			else 0
		)
	elif ticket.status not in DONE and before_status in DONE:
		ticket.resolved_on = None
		ticket.resolution_minutes = 0
		ticket.reopened_count = cint(ticket.reopened_count) + 1
	refresh(ticket, now)


def mark_first_response(ticket, when=None) -> None:
	if ticket.first_responded_on:
		return
	when = get_datetime(when or now_datetime())
	policy = policy_doc(ticket.sla_policy) if ticket.sla_policy else None
	schedule = schedule_of(policy) if policy else None
	ticket.first_responded_on = when
	ticket.first_response_minutes = round(
		max(calc.business_minutes_between(opened_on(ticket), when, schedule) - flt(ticket.paused_minutes), 0),
		1,
	)
	ticket.response_breached = (
		1 if ticket.first_response_due and when > get_datetime(ticket.first_response_due) else 0
	)


def refresh(ticket, now=None) -> str:
	"""The ticket's SLA status: the worse of its two clocks."""
	now = get_datetime(now or now_datetime())
	if not ticket.sla_policy:
		ticket.sla_status = "On Track"
		return ticket.sla_status
	policy = policy_doc(ticket.sla_policy)
	schedule = schedule_of(policy)
	first, resolution = targets(policy, ticket.priority)
	paused = flt(ticket.paused_minutes)
	if ticket.paused_since:
		paused += calc.business_minutes_between(ticket.paused_since, now, schedule)
	at_risk = flt(policy.at_risk_percent) or setting_float("at_risk_percent", 75)
	is_paused = bool(ticket.paused_since)
	response = calc.sla_status(
		now,
		ticket.first_response_due,
		ticket.first_responded_on,
		is_paused,
		calc.percent_used(opened_on(ticket), now, first, schedule, paused),
		at_risk,
	)
	resolution_state = calc.sla_status(
		now,
		ticket.resolution_due,
		ticket.resolved_on,
		is_paused,
		calc.percent_used(opened_on(ticket), now, resolution, schedule, paused),
		at_risk,
	)
	if ticket.first_responded_on:
		response = "Met" if not ticket.response_breached else "Breached"
	ticket.sla_status = calc.worst_status(response, resolution_state)
	if ticket.status in DONE:
		ticket.sla_status = "Breached" if ticket.resolution_breached or ticket.response_breached else "Met"
	elif is_paused and ticket.sla_status not in ("Breached",):
		ticket.sla_status = "Paused"
	return ticket.sla_status
