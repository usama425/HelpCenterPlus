import frappe
from frappe import _

from help_center.portal import kb_article

no_cache = 1


def get_context(context):
	context.no_cache = 1
	try:
		context.update(kb_article(frappe.form_dict.get("article")))
	except frappe.DoesNotExistError:
		frappe.clear_messages()
		raise frappe.PageDoesNotExistError
	context.title = context.article.title
	context.metatags = {"title": context.article.title, "description": context.article.summary or ""}
