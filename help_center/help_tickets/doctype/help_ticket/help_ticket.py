# Copyright (c) 2026, Usama Abdullah and contributors
# For license information, please see license.txt

from frappe.model.document import Document

from help_center.utils import tickets


class HelpTicket(Document):
	def before_insert(self):
		tickets.before_insert(self)

	def validate(self):
		tickets.validate(self)

	def after_insert(self):
		tickets.after_insert(self)

	def on_update(self):
		if not self.flags.in_insert:
			tickets.on_update(self)
