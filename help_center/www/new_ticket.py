import frappe
from frappe import _
from frappe.utils import cint

from help_center.portal import ticket_types
from help_center.utils.customers import customer_for_user
from help_center.utils.settings import setting

no_cache = 1


def get_context(context):
	context.no_cache = 1
	context.title = _("Contact Support")
	context.customer = customer_for_user()
	context.guest_allowed = bool(cint(setting("allow_guest_tickets", 1)))
	if not context.customer and not context.guest_allowed and frappe.session.user == "Guest":
		frappe.local.flags.redirect_location = "/login?redirect-to=/new-ticket"
		raise frappe.Redirect
	context.types = ticket_types()
	context.subject = (frappe.form_dict.get("subject") or "")[:140]
	context.suggest = bool(cint(setting("suggest_articles", 1))) and bool(cint(setting("kb_enabled", 1)))
