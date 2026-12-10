# Copyright (c) 2026, Usama Abdullah and contributors
# For license information, please see license.txt

import frappe
from frappe import _
from frappe.utils import add_days, getdate, nowdate

from help_center.utils import calculations as calc


def execute(filters=None):
	f = frappe._dict(filters or {})
	f.from_date = getdate(f.from_date or add_days(nowdate(), -90))
	end = add_days(getdate(f.to_date or nowdate()), 1)
	field = {"Team": "team", "Agent": "agent", "Customer": "customer"}.get(f.group_by or "Team", "team")
	rows = frappe.get_all(
		"Help CSAT Response",
		filters={"submitted_on": ("between", (f.from_date, end))},
		fields=[field, "rating", "comment", "ticket"],
	)
	groups = {}
	for r in rows:
		groups.setdefault(r.get(field) or _("(none)"), []).append(r)
	data = []
	for key in sorted(groups):
		stats = calc.csat_stats([r.rating for r in groups[key]])
		low = [r for r in groups[key] if r.rating <= 2 and r.comment]
		data.append(
			{
				"group": key,
				"responses": stats["count"],
				"average": stats["average"],
				"csat": stats["csat"],
				**{f"s{star}": stats["distribution"][star] for star in range(1, 6)},
				"latest_complaint": (low[-1].comment[:140] if low else ""),
			}
		)
	total = calc.csat_stats([r.rating for r in rows])
	columns = [
		{"fieldname": "group", "label": _(f.group_by or "Team"), "fieldtype": "Data", "width": 170},
		{"fieldname": "responses", "label": _("Ratings"), "fieldtype": "Int", "width": 80},
		{"fieldname": "average", "label": _("Avg Stars"), "fieldtype": "Float", "width": 85},
		{"fieldname": "csat", "label": _("CSAT % (4-5 stars)"), "fieldtype": "Percent", "width": 130},
		*[{"fieldname": f"s{s}", "label": "★" * s, "fieldtype": "Int", "width": 70} for s in range(5, 0, -1)],
		{
			"fieldname": "latest_complaint",
			"label": _("Latest Low-Rating Comment"),
			"fieldtype": "Data",
			"width": 300,
		},
	]
	chart = {
		"data": {
			"labels": ["★" * s for s in range(1, 6)],
			"datasets": [{"name": _("Ratings"), "values": [total["distribution"][s] for s in range(1, 6)]}],
		},
		"type": "bar",
		"colors": ["#f59f00"],
	}
	summary = [
		{"label": _("Ratings"), "value": total["count"], "datatype": "Int"},
		{"label": _("CSAT"), "value": total["csat"] or 0, "datatype": "Percent", "indicator": "Green"},
		{"label": _("Average stars"), "value": total["average"] or 0, "datatype": "Float"},
	]
	return columns, data, None, chart, summary
