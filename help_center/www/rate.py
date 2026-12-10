import frappe
from frappe import _

from help_center.utils import csat

no_cache = 1


def get_context(context):
	context.no_cache = 1
	context.title = _("Rate Our Help")
	f = frappe.form_dict
	context.ticket_name, context.key = f.get("ticket"), f.get("key")
	context.error, context.result = None, None
	try:
		ticket = frappe.get_doc("Help Ticket", context.ticket_name)
		csat.check_key(ticket, context.key)
		context.subject = ticket.subject
		if f.get("rating"):
			context.result = csat.record(ticket.name, context.key, f.get("rating"), f.get("comment"))
			frappe.db.commit()  # a GET page: keep the one-click rating
		else:
			context.result = {"rating": ticket.csat_rating, "comment": ticket.csat_comment}
	except (frappe.DoesNotExistError, frappe.PermissionError):
		frappe.clear_messages()
		context.error = _("This link is not valid.")
	except frappe.ValidationError as e:
		frappe.clear_messages()
		context.error = str(e)
