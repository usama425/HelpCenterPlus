"""Install HelpCenter+: roles, a default SLA policy, ticket types, a first team and the settings."""

import frappe
from frappe import _

from help_center.utils.roles import ROLES
from help_center.utils.settings import SETTINGS, clear_cache

# priority: (first response, resolution) in working minutes
STANDARD_TARGETS = {"Urgent": (30, 240), "High": (60, 480), "Medium": (240, 1440), "Low": (480, 2880)}
TICKET_TYPES = [
	("Question", "Medium", "How do I…?"),
	("Problem", "Medium", "Something does not work."),
	("Incident", "High", "Something is down for several people."),
	("Feature Request", "Low", "An idea or a wish."),
	("Billing", "Medium", "Invoices, payments and refunds."),
]


def after_install():
	create_roles()
	create_masters()
	setup_settings()
	sync_custom_fields()
	frappe.db.commit()
	print(_("HelpCenter+ installed. Open the HelpCenter+ workspace to get started."))


def after_migrate():
	# ERPNext may be installed after HelpCenter+, so (re)apply its field on every migrate
	sync_custom_fields()


def sync_custom_fields():
	from help_center.utils.erpnext import sync_custom_fields as sync

	sync()


def before_uninstall():
	from help_center.utils.erpnext import get_custom_fields

	for doctype, fields in get_custom_fields().items():
		for field in fields:
			frappe.db.delete("Custom Field", {"dt": doctype, "fieldname": field["fieldname"]})


def before_tests():
	frappe.clear_cache()
	after_install()


def create_roles():
	for role, desk_access in ROLES:
		if not frappe.db.exists("Role", role):
			frappe.get_doc({"doctype": "Role", "role_name": role, "desk_access": desk_access}).insert(
				ignore_permissions=True
			)


def create_masters():
	if not frappe.db.exists("Help SLA Policy", "Standard"):
		frappe.get_doc(
			{
				"doctype": "Help SLA Policy",
				"policy_name": "Standard",
				"is_default": 1,
				"targets": [
					{"priority": p, "first_response_minutes": f, "resolution_minutes": r}
					for p, (f, r) in STANDARD_TARGETS.items()
				],
				"hours": [
					{"weekday": d, "start_time": "09:00:00", "end_time": "17:00:00"}
					for d in ("Monday", "Tuesday", "Wednesday", "Thursday", "Friday")
				],
			}
		).insert(ignore_permissions=True)
	if not frappe.db.exists("Help Team", "Support"):
		frappe.get_doc(
			{"doctype": "Help Team", "team_name": "Support", "assignment_method": "Round Robin"}
		).insert(ignore_permissions=True)
	for name, priority, description in TICKET_TYPES:
		if not frappe.db.exists("Help Ticket Type", name):
			frappe.get_doc(
				{
					"doctype": "Help Ticket Type",
					"type_name": name,
					"default_priority": priority,
					"description": description,
				}
			).insert(ignore_permissions=True)


def setup_settings():
	settings = frappe.get_doc(SETTINGS)
	settings.update(
		{
			"default_team": settings.default_team or "Support",
			"default_ticket_type": settings.default_ticket_type or "Question",
			"default_sla_policy": settings.default_sla_policy or "Standard",
		}
	)
	settings.flags.ignore_permissions = True
	settings.flags.ignore_mandatory = True
	settings.save()
	clear_cache()
