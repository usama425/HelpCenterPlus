"""Ticket life: defaults, routing, duplicates, assignment and the side effects of status changes.

New ticket: the customer is found or made from the sender; the channel, ticket type and settings give
defaults; the first matching routing rule may set the team, the type, a higher priority and tags; the
SLA policy sets the due dates; a ticket that repeats a recent one from the same customer is flagged.
After insert it is assigned to the team's next agent (round robin or least open, skipping agents who
are away or at their limit).
"""

import frappe
from frappe import _
from frappe.utils import add_to_date, cint, now_datetime

from help_center.utils import calculations as calc
from help_center.utils import customers, sla
from help_center.utils.settings import setting, setting_int

OPEN_STATUSES = ("Open", "In Progress", "Waiting on Customer", "On Hold")


# ---------------------------------------------------------------- new tickets
def before_insert(doc) -> None:
	doc.access_key = frappe.generate_hash(length=24)
	doc.raised_by = (doc.raised_by or "").strip().lower() or None
	if doc.raised_by:
		customers.check_not_blocked(doc.raised_by)
	doc.subject = calc.clean_subject(doc.subject) or _("(no subject)")
	if not doc.customer and doc.raised_by:
		doc.customer = customers.find_or_create(doc.raised_by, doc.contact_name)
	if doc.customer:
		name, org = frappe.db.get_value("Help Customer", doc.customer, ["customer_name", "organisation"])
		doc.contact_name = doc.contact_name or name
		doc.organisation = doc.organisation or org
	apply_defaults(doc)
	apply_routing(doc)
	flag_duplicate(doc)
	doc.status = "Open" if doc.status in (None, "", "Closed", "Resolved") else doc.status


def apply_defaults(doc) -> None:
	if doc.via_channel:
		channel = frappe.get_cached_doc("Help Channel", doc.via_channel)
		doc.team = doc.team or channel.default_team
		doc.ticket_type = doc.ticket_type or channel.default_ticket_type
		if channel.default_priority and not doc.flags.priority_set:
			doc.priority = channel.default_priority
	if doc.ticket_type:
		team, priority = frappe.db.get_value(
			"Help Ticket Type", doc.ticket_type, ["default_team", "default_priority"]
		)
		doc.team = doc.team or team
		if priority and not doc.flags.priority_set:
			doc.priority = _higher(doc.priority, priority) if doc.priority else priority
	doc.ticket_type = doc.ticket_type or setting("default_ticket_type")
	doc.priority = doc.priority or setting("default_priority") or "Medium"
	if doc.customer and frappe.db.get_value("Help Customer", doc.customer, "is_vip"):
		doc.priority = _higher(doc.priority, "High")


def _higher(a: str, b: str) -> str:
	order = calc.PRIORITIES
	return max(a or "Low", b or "Low", key=lambda p: order.index(p) if p in order else 0)


def apply_routing(doc) -> dict | None:
	rules = frappe.get_all(
		"Help Routing Rule",
		filters={"is_active": 1},
		fields=[
			"name",
			"sequence",
			"match_in",
			"keywords",
			"set_team",
			"set_ticket_type",
			"set_priority",
			"add_tags",
		],
	)
	rule = calc.first_rule(rules, doc.as_dict())
	if not rule:
		doc.team = doc.team or setting("default_team")
		return None
	if rule.set_team and not doc.flags.team_set:
		doc.team = rule.set_team
	if rule.set_ticket_type and not doc.ticket_type:
		doc.ticket_type = rule.set_ticket_type
	if rule.set_priority:
		doc.priority = _higher(doc.priority, rule.set_priority)
	if rule.add_tags:
		doc.tags = ", ".join(
			dict.fromkeys(t.strip() for t in f"{doc.tags or ''},{rule.add_tags}".split(",") if t.strip())
		)
	doc.team = doc.team or setting("default_team")
	doc.flags.routed_by = rule.name
	return rule


def flag_duplicate(doc) -> str | None:
	hours = setting_int("duplicate_window_hours", 24)
	if not doc.customer or not hours:
		return None
	recent = frappe.get_all(
		"Help Ticket",
		filters={
			"customer": doc.customer,
			"creation": (">=", add_to_date(now_datetime(), hours=-hours)),
			"status": ("in", OPEN_STATUSES),
		},
		fields=["name", "subject"],
		order_by="creation desc",
	)
	index = calc.likely_duplicate(doc.subject, [r.subject for r in recent])
	if index is not None:
		doc.duplicate_of = recent[index].name
		doc.tags = ", ".join(
			dict.fromkeys(t.strip() for t in f"{doc.tags or ''},duplicate?".split(",") if t.strip())
		)
		return doc.duplicate_of
	return None


def after_insert(doc) -> None:
	if (
		doc.channel == "Phone"
		and doc.owner not in ("Guest", "Administrator")
		and frappe.db.exists(
			"Has Role", {"parent": doc.owner, "role": ("in", ("Help Agent", "Help Manager"))}
		)
	):
		# an agent took the call: that was the first response
		sla.mark_first_response(doc, doc.creation)
	sla.refresh(doc)
	values = {
		k: doc.get(k)
		for k in ("sla_status", "first_responded_on", "first_response_minutes", "response_breached")
	}
	frappe.db.set_value("Help Ticket", doc.name, values, update_modified=False)
	if doc.flags.routed_by:
		doc.add_comment("Info", _("Routed by rule {0}").format(doc.flags.routed_by))
	if doc.duplicate_of:
		doc.add_comment("Info", _("Looks like a repeat of {0}").format(doc.duplicate_of))
	if not doc.agent:
		auto_assign(doc)
	elif doc.agent:
		add_todo(doc, doc.agent)
	from help_center.utils import notify

	notify.ticket_created(doc)
	refresh_counts(doc)


# ---------------------------------------------------------------- assignment
def auto_assign(doc) -> str | None:
	if not doc.team:
		return None
	team = frappe.get_doc("Help Team", doc.team)
	if not team.is_active or team.assignment_method == "Manual":
		return None
	counts = dict(
		frappe.db.sql(
			"""select agent, count(*) from `tabHelp Ticket` where agent is not null and status in %s group by agent""",
			(OPEN_STATUSES,),
		)
	)
	user = calc.pick_agent(
		[m.as_dict() for m in team.members],
		team.assignment_method,
		team.last_assigned,
		counts,
		cint(team.max_open_per_agent),
	)
	if not user:
		doc.add_comment(
			"Info", _("No agent of {0} could take it: everyone is away or at their limit.").format(doc.team)
		)
		return None
	frappe.db.set_value("Help Team", team.name, "last_assigned", user, update_modified=False)
	doc.db_set("agent", user, update_modified=False)
	add_todo(doc, user)
	return user


def add_todo(doc, user: str) -> None:
	"""A ToDo for the agent, so the ticket shows in their assignments; older ones are closed."""
	for todo in frappe.get_all(
		"ToDo",
		filters={
			"reference_type": doc.doctype,
			"reference_name": doc.name,
			"status": "Open",
			"allocated_to": ("!=", user),
		},
		pluck="name",
	):
		frappe.db.set_value("ToDo", todo, "status", "Cancelled", update_modified=False)
	if frappe.db.exists(
		"ToDo",
		{"reference_type": doc.doctype, "reference_name": doc.name, "status": "Open", "allocated_to": user},
	):
		return
	frappe.get_doc(
		{
			"doctype": "ToDo",
			"allocated_to": user,
			"reference_type": doc.doctype,
			"reference_name": doc.name,
			"description": f"{doc.name}: {doc.subject}",
			"priority": {"Urgent": "High", "High": "High", "Low": "Low"}.get(doc.priority, "Medium"),
			"assigned_by": frappe.session.user,
		}
	).insert(ignore_permissions=True)
	from help_center.utils import notify

	notify.ticket_assigned(doc, user)


# ---------------------------------------------------------------- changes
def validate(doc) -> None:
	doc.total_minutes = sum(cint(r.minutes) for r in doc.time_logs)
	if doc.tags:
		doc.tags = ", ".join(dict.fromkeys(t.strip() for t in doc.tags.split(",") if t.strip()))
	if doc.is_new():
		sla.apply(doc)
		return
	before = doc.get_doc_before_save()
	if not before:
		return
	if (
		doc.has_value_changed("priority")
		or doc.has_value_changed("team")
		or doc.has_value_changed("organisation")
	):
		sla.apply(doc)
	if doc.has_value_changed("status"):
		if doc.status == "Resolved" and not (doc.resolution_notes or "").strip() and doc.flags.require_notes:
			frappe.throw(_("Say how it was resolved."))
		sla.on_status_change(doc, before.status)
		if doc.status == "Closed":
			doc.closed_on = doc.closed_on or now_datetime()
		elif doc.status not in ("Closed",):
			doc.closed_on = None
	else:
		sla.refresh(doc)
	if doc.has_value_changed("agent") and doc.agent:
		doc.flags.new_agent = doc.agent


def on_update(doc) -> None:
	if doc.flags.new_agent:
		add_todo(doc, doc.flags.new_agent)
	if doc.has_value_changed("status"):
		before = doc.get_doc_before_save()
		if doc.status in ("Resolved", "Closed"):
			for todo in frappe.get_all(
				"ToDo",
				filters={"reference_type": doc.doctype, "reference_name": doc.name, "status": "Open"},
				pluck="name",
			):
				frappe.db.set_value("ToDo", todo, "status", "Closed", update_modified=False)
		if doc.status == "Resolved" and before and before.status != "Resolved":
			from help_center.utils import notify

			notify.ticket_resolved(doc)
			if doc.kb_article:
				frappe.db.set_value(
					"Help KB Article",
					doc.kb_article,
					"tickets_linked",
					frappe.db.count("Help Ticket", {"kb_article": doc.kb_article}),
					update_modified=False,
				)
	if doc.has_value_changed("status") or doc.has_value_changed("customer"):
		refresh_counts(doc)
	frappe.publish_realtime(
		"help_ticket_update", {"name": doc.name, "status": doc.status, "agent": doc.agent}, after_commit=True
	)


def refresh_counts(doc) -> None:
	customers.refresh_customer(doc.customer)
	customers.refresh_organisation(doc.organisation)
	if doc.team:
		frappe.db.set_value(
			"Help Team",
			doc.team,
			"open_tickets",
			frappe.db.count("Help Ticket", {"team": doc.team, "status": ("in", OPEN_STATUSES)}),
			update_modified=False,
		)


# ---------------------------------------------------------------- merging
def merge(source, target) -> None:
	"""Close a duplicate into another ticket of the same customer; its emails move along."""
	if source.name == target.name:
		frappe.throw(_("A ticket cannot be merged into itself."))
	if source.customer != target.customer:
		frappe.throw(_("Only tickets of the same customer can be merged."))
	if target.status == "Closed":
		frappe.throw(_("{0} is closed.").format(target.name))
	frappe.db.sql(
		"""update `tabCommunication` set reference_name = %s
		where reference_doctype = 'Help Ticket' and reference_name = %s""",
		(target.name, source.name),
	)
	source.duplicate_of = target.name
	source.status = "Closed"
	source.resolution_notes = _("Merged into {0}").format(target.name)
	source.flags.ignore_permissions = True
	source.save()
	target.add_comment("Info", _("{0} was merged into this ticket").format(source.name))
