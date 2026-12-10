# Copyright (c) 2026, Usama Abdullah and contributors
# For license information, please see license.txt

import frappe
from frappe import _
from frappe.model.document import Document
from frappe.utils import cint, flt

from help_center.utils.settings import clear_cache


class HelpCenterSettings(Document):
	def validate(self):
		for field in (
			"auto_close_days",
			"reopen_days",
			"duplicate_window_hours",
			"csat_after_hours",
			"csat_valid_days",
		):
			if cint(self.get(field)) < 0:
				frappe.throw(_("{0} cannot be negative.").format(_(self.meta.get_label(field))))
		if not 0 < flt(self.at_risk_percent) < 100:
			frappe.throw(_("At Risk is a share of the time between 1 and 99%."))

	def on_update(self):
		clear_cache()
