# Copyright (c) 2026, Usama Abdullah and contributors
# For license information, please see license.txt

import re

import frappe
from frappe import _
from frappe.model.document import Document

KNOWN = {"ticket", "agent_name", "brand"}


class HelpCannedResponse(Document):
	def validate(self):
		unknown = {
			m.split(".")[0]
			for m in re.findall(r"\{\{\s*([a-zA-Z_][a-zA-Z0-9_.]*)\s*\}\}", self.response or "")
			if m.split(".")[0] not in KNOWN
		}
		if unknown:
			frappe.throw(
				_("Unknown placeholders: {0}. Use ticket.<field>, agent_name or brand.").format(
					", ".join(sorted(unknown))
				)
			)
