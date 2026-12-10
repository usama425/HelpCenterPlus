# Copyright (c) 2026, Usama Abdullah and contributors
# For license information, please see license.txt

import frappe
from frappe import _
from frappe.model.document import Document
from frappe.utils import validate_email_address

from help_center.utils.customers import organisation_for


class HelpCustomer(Document):
	def autoname(self):
		self.name = (self.email or "").strip().lower()

	def validate(self):
		self.email = (self.email or "").strip().lower()
		validate_email_address(self.email, throw=True)
		if not self.is_new() and self.has_value_changed("email"):
			frappe.throw(_("The email address is the customer's ID: make a new customer instead."))
		self.customer_name = " ".join((self.customer_name or "").split()) or self.email
		if not self.organisation:
			self.organisation = organisation_for(self.email)
