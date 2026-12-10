# Copyright (c) 2026, Usama Abdullah and contributors
# For license information, please see license.txt

import frappe
from frappe import _
from frappe.utils import add_days, getdate, nowdate

from help_center.utils import calculations as calc


def execute(filters=None):
	f = frappe._dict(filters or {})
	f.from_date = getdate(f.from_date or add_days(nowdate(), -30))
	f.to_date = getdate(f.to_date or nowdate())
	field = {"Team": "team", "Priority": "priority", "SLA Policy": "sla_policy", "Agent": "agent"}.get(
		f.group_by or "Team", "team"
	)
	tickets = frappe.get_all(
		"Help Ticket",
		filters={"creation": ("between", (f.from_date, add_days(f.to_date, 1))), "sla_policy": ("is", "set")},
		fields=[
			field,
			"first_responded_on",
			"response_breached",
			"resolved_on",
			"resolution_breached",
			"first_response_minutes",
			"resolution_minutes",
			"sla_status",
		],
	)
	groups = {}
	for t in tickets:
		g = groups.setdefault(
			t.get(field) or _("(none)"),
			{
				"tickets": 0,
				"responded": 0,
				"response_met": 0,
				"resolved": 0,
				"resolution_met": 0,
				"frt": [],
				"res": [],
				"open_breached": 0,
			},
		)
		g["tickets"] += 1
		if t.first_responded_on:
			g["responded"] += 1
			g["response_met"] += 0 if t.response_breached else 1
			g["frt"].append(t.first_response_minutes)
		if t.resolved_on:
			g["resolved"] += 1
			g["resolution_met"] += 0 if t.resolution_breached else 1
			g["res"].append(t.resolution_minutes)
		elif t.sla_status == "Breached":
			g["open_breached"] += 1
	data = []
	for key in sorted(groups):
		g = groups[key]
		data.append(
			{
				"group": key,
				"tickets": g["tickets"],
				"response_met": round(g["response_met"] * 100 / g["responded"], 1)
				if g["responded"]
				else None,
				"median_frt": calc.percentile(g["frt"], 50),
				"p90_frt": calc.percentile(g["frt"], 90),
				"resolution_met": round(g["resolution_met"] * 100 / g["resolved"], 1)
				if g["resolved"]
				else None,
				"median_resolution": calc.percentile(g["res"], 50),
				"open_breached": g["open_breached"],
			}
		)
	columns = [
		{"fieldname": "group", "label": _(f.group_by or "Team"), "fieldtype": "Data", "width": 170},
		{"fieldname": "tickets", "label": _("Tickets"), "fieldtype": "Int", "width": 80},
		{
			"fieldname": "response_met",
			"label": _("First Response Met %"),
			"fieldtype": "Percent",
			"width": 150,
		},
		{
			"fieldname": "median_frt",
			"label": _("Median First Response (min)"),
			"fieldtype": "Float",
			"width": 180,
		},
		{"fieldname": "p90_frt", "label": _("90th Percentile (min)"), "fieldtype": "Float", "width": 150},
		{"fieldname": "resolution_met", "label": _("Resolution Met %"), "fieldtype": "Percent", "width": 130},
		{
			"fieldname": "median_resolution",
			"label": _("Median Resolution (min)"),
			"fieldtype": "Float",
			"width": 170,
		},
		{"fieldname": "open_breached", "label": _("Open and Breached"), "fieldtype": "Int", "width": 130},
	]
	return (
		columns,
		data,
		_("Times are working minutes of each ticket's SLA policy, without the time it was paused."),
	)
