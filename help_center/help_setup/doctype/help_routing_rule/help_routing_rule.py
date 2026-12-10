# Copyright (c) 2026, Usama Abdullah and contributors
# For license information, please see license.txt

import frappe
from frappe import _
from frappe.model.document import Document


class HelpRoutingRule(Document):
	def validate(self):
		if not any(k.strip() for k in (self.keywords or "").replace("\n", ",").split(",")):
			frappe.throw(_("Give at least one keyword."))
		if not (self.set_team or self.set_ticket_type or self.set_priority or self.add_tags):
			frappe.throw(_("Choose what the rule does: a team, a ticket type, a priority or tags."))
		if self.match_in == "Channel":
			channels = {"email", "portal", "api", "phone", "chat"}
			unknown = [
				k.strip()
				for k in self.keywords.replace("\n", ",").split(",")
				if k.strip() and k.strip().lower() not in channels
			]
			if unknown:
				frappe.throw(
					_("Channels are Email, Portal, API, Phone or Chat, not {0}.").format(", ".join(unknown))
				)
