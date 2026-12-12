import frappe
from frappe import _

from help_center.portal import ticket_view

no_cache = 1


def get_context(context):
	context.no_cache = 1
	name, key = frappe.form_dict.get("name"), frappe.form_dict.get("key")
	try:
		context.update(ticket_view(name, key))
	except (frappe.DoesNotExistError, frappe.PermissionError):
		frappe.clear_messages()
		if frappe.session.user == "Guest" and not key:
			frappe.local.flags.redirect_location = (
				f"/login?redirect-to=/my-tickets/{frappe.utils.quote(name or '')}"
			)
			raise frappe.Redirect
		context.ticket = None
	if context.ticket:
		# sanitize here: the template sandbox does not offer sanitize_html
		from frappe.utils.html_utils import sanitize_html

		context.description_html = sanitize_html(context.ticket.get("description") or "")
		context.resolution_html = sanitize_html(context.ticket.get("resolution_notes") or "")
	context.title = _("Ticket {0}").format(name) if context.ticket else _("Ticket")
	context.parents = [{"route": "/my-tickets", "title": _("My Tickets")}]
