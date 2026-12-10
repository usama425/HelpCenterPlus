# Copyright (c) 2026, Usama Abdullah and contributors
# For license information, please see license.txt

import frappe
from frappe import _
from frappe.model.document import Document


class HelpChannel(Document):
	def validate(self):
		if self.channel_type == "Email":
			if not self.email_account:
				frappe.throw(_("Choose the Email Account that receives support mail."))
			other = frappe.db.get_value(
				"Help Channel", {"email_account": self.email_account, "name": ("!=", self.name)}, "name"
			)
			if other:
				frappe.throw(_("{0} already feeds channel {1}.").format(self.email_account, other))
		else:
			self.email_account = None
		if (
			self.channel_type == "API"
			and self.is_active
			and not self.get_password("api_key", raise_exception=False)
		):
			frappe.throw(_("Set an API key for the API channel."))

	def on_update(self):
		"""Incoming mail of the account becomes Help Tickets."""
		if self.channel_type != "Email" or not self.is_active:
			return
		account = frappe.get_doc("Email Account", self.email_account)
		if account.get("append_to") != "Help Ticket":
			account.append_to = "Help Ticket"
			account.flags.ignore_permissions = True
			account.save()
			frappe.msgprint(
				_("Mail received by {0} now opens Help Tickets.").format(account.name), alert=True
			)
