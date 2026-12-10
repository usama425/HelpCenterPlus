# Copyright (c) 2026, Usama Abdullah and contributors
# For license information, please see license.txt

import frappe
from frappe import _
from frappe.model.document import Document
from frappe.utils import nowdate

from help_center.utils import calculations as calc
from help_center.utils import kb


class HelpKBArticle(Document):
	def validate(self):
		self.title = " ".join((self.title or "").split())
		self.route = kb.unique_route(self.doctype, kb.slugify(self.route or self.title), self.name)
		self.reading_minutes = calc.reading_minutes(self.content)
		if self.status == "Published":
			if not calc.strip_html(self.content):
				frappe.throw(_("An empty article cannot be published."))
			self.published_on = self.published_on or nowdate()
		if not self.author:
			self.author = frappe.session.user

	def on_update(self):
		kb.clear_index()
		kb.refresh_category(self.category)
		before = self.get_doc_before_save()
		if before and before.category != self.category:
			kb.refresh_category(before.category)

	def on_trash(self):
		frappe.db.delete("Help KB Feedback", {"article": self.name})

	def after_delete(self):
		kb.clear_index()
		kb.refresh_category(self.category)
