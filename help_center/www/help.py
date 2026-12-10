import frappe
from frappe import _

from help_center.portal import kb_home

no_cache = 1


def get_context(context):
	context.no_cache = 1
	context.update(kb_home())
	context.title = context.settings.kb_title or _("Knowledge Base")
	context.q = (frappe.form_dict.get("q") or "").strip()
	if context.q:
		from help_center.utils import kb

		context.results = kb.search(context.q, 20)
	else:
		context.results = None
