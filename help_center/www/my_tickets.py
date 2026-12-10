import frappe
from frappe import _

from help_center.portal import my_tickets

no_cache = 1


def get_context(context):
	context.no_cache = 1
	if frappe.session.user == "Guest":
		frappe.local.flags.redirect_location = "/login?redirect-to=/my-tickets"
		raise frappe.Redirect
	context.update(my_tickets())
	context.title = _("My Tickets")
	context.show_sidebar = True
