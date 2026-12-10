# Copyright (c) 2026, Usama Abdullah and contributors
# For license information, please see license.txt

import frappe
from frappe import _
from frappe.model.document import Document
from frappe.utils import cint

from help_center.utils.roles import AGENT


class HelpTeam(Document):
	def validate(self):
		seen = set()
		for row in self.members:
			if row.user in seen:
				frappe.throw(_("Row {0}: {1} is listed twice.").format(row.idx, row.user))
			seen.add(row.user)
			if cint(row.max_open) < 0:
				frappe.throw(_("Row {0}: the limit cannot be negative.").format(row.idx))
		if cint(self.max_open_per_agent) < 0:
			frappe.throw(_("The limit cannot be negative."))
		if self.assignment_method != "Manual" and self.is_active and not self.members:
			frappe.msgprint(
				_("Add agents to the team, or tickets for it stay unassigned."),
				indicator="orange",
				alert=True,
			)

	def on_update(self):
		# everyone in a team can work tickets
		for row in self.members:
			if AGENT not in frappe.get_roles(row.user):
				user = frappe.get_doc("User", row.user)
				user.flags.ignore_permissions = True
				user.add_roles(AGENT)
