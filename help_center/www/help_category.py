import frappe
from frappe import _

from help_center.portal import kb_category

no_cache = 1


def get_context(context):
	context.no_cache = 1
	try:
		context.update(kb_category(frappe.form_dict.get("category")))
	except frappe.DoesNotExistError:
		frappe.clear_messages()
		raise frappe.PageDoesNotExistError
	context.title = context.category.category_name
	context.parents = [{"route": "/help", "title": _("Help")}]
