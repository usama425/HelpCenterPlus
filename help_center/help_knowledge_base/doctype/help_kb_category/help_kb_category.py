# Copyright (c) 2026, Usama Abdullah and contributors
# For license information, please see license.txt

import frappe
from frappe import _
from frappe.model.document import Document

from help_center.utils import kb


class HelpKBCategory(Document):
	def validate(self):
		self.route = kb.unique_route(self.doctype, kb.slugify(self.route or self.category_name), self.name)
		if self.route in ("article", "search"):
			frappe.throw(_("{0} is used by the help pages: choose another slug.").format(self.route))
		parent, seen = self.parent_category, {self.name}
		while parent:
			if parent in seen:
				frappe.throw(_("A category cannot sit inside itself."))
			seen.add(parent)
			parent = frappe.db.get_value("Help KB Category", parent, "parent_category")

	def on_update(self):
		kb.clear_index()
