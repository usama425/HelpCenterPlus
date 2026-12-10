# Copyright (c) 2026, Usama Abdullah and contributors
# For license information, please see license.txt

import frappe
from frappe import _
from frappe.model.document import Document
from frappe.utils import cint


class HelpCSATResponse(Document):
	def validate(self):
		if not 1 <= cint(self.rating) <= 5:
			frappe.throw(_("A rating is 1 to 5 stars."))
