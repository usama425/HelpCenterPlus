# Copyright (c) 2026, Usama Abdullah and contributors
# For license information, please see license.txt

import frappe
from frappe import _
from frappe.model.document import Document
from frappe.utils import cint, flt

from help_center.utils import calculations as calc


class HelpSLAPolicy(Document):
	def validate(self):
		seen = set()
		for row in self.targets:
			if row.priority in seen:
				frappe.throw(_("Row {0}: {1} has two targets.").format(row.idx, _(row.priority)))
			seen.add(row.priority)
			if cint(row.first_response_minutes) <= 0 or cint(row.resolution_minutes) <= 0:
				frappe.throw(_("Row {0}: targets are positive numbers of minutes.").format(row.idx))
			if cint(row.first_response_minutes) > cint(row.resolution_minutes):
				frappe.throw(
					_("Row {0}: the first response cannot be due after the resolution.").format(row.idx)
				)
		try:
			calc.make_schedule([r.as_dict() for r in self.hours], [h.holiday_date for h in self.holidays])
		except ValueError as e:
			frappe.throw(_(str(e)))
		if self.at_risk_percent and not 0 < flt(self.at_risk_percent) < 100:
			frappe.throw(_("At Risk is a share of the time between 1 and 99%."))
		if self.is_default:
			frappe.db.set_value(
				"Help SLA Policy", {"is_default": 1, "name": ("!=", self.name)}, "is_default", 0
			)

	def on_update(self):
		frappe.cache().delete_value("help_center_schedules")
