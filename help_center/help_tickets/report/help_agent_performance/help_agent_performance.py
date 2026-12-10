# Copyright (c) 2026, Usama Abdullah and contributors
# For license information, please see license.txt

import frappe
from frappe import _
from frappe.utils import add_days, get_fullname, getdate, nowdate

from help_center.utils import calculations as calc


def execute(filters=None):
	f = frappe._dict(filters or {})
	f.from_date = getdate(f.from_date or add_days(nowdate(), -30))
	end = add_days(getdate(f.to_date or nowdate()), 1)
	conditions = {"agent": ("is", "set"), "modified": (">=", f.from_date)}
	if f.team:
		conditions["team"] = f.team
	tickets = frappe.get_all(
		"Help Ticket",
		filters=conditions,
		fields=[
			"agent",
			"status",
			"creation",
			"resolved_on",
			"first_responded_on",
			"first_response_minutes",
			"resolution_minutes",
			"response_breached",
			"resolution_breached",
			"csat_rating",
			"reopened_count",
			"total_minutes",
		],
	)
	agents = {}
	for t in tickets:
		a = agents.setdefault(
			t.agent,
			{
				"assigned": 0,
				"resolved": 0,
				"open": 0,
				"frt": [],
				"res": [],
				"met": 0,
				"ratings": [],
				"reopened": 0,
				"minutes": 0,
			},
		)
		if getdate(t.creation) >= f.from_date and getdate(t.creation) < end:
			a["assigned"] += 1
		if t.resolved_on and f.from_date <= getdate(t.resolved_on) < end:
			a["resolved"] += 1
			a["res"].append(t.resolution_minutes)
			a["met"] += 0 if (t.response_breached or t.resolution_breached) else 1
			a["reopened"] += 1 if t.reopened_count else 0
			if t.csat_rating:
				a["ratings"].append(t.csat_rating)
		if t.first_responded_on and f.from_date <= getdate(t.first_responded_on) < end:
			a["frt"].append(t.first_response_minutes)
		if t.status not in ("Resolved", "Closed"):
			a["open"] += 1
		a["minutes"] += t.total_minutes or 0
	data = []
	for agent, a in agents.items():
		stats = calc.csat_stats(a["ratings"])
		data.append(
			{
				"agent": agent,
				"agent_name": get_fullname(agent),
				"assigned": a["assigned"],
				"resolved": a["resolved"],
				"open": a["open"],
				"median_frt": calc.percentile(a["frt"], 50),
				"median_resolution": calc.percentile(a["res"], 50),
				"sla_met": round(a["met"] * 100 / a["resolved"], 1) if a["resolved"] else None,
				"reopen_rate": round(a["reopened"] * 100 / a["resolved"], 1) if a["resolved"] else None,
				"ratings": stats["count"],
				"csat": stats["csat"],
				"average_rating": stats["average"],
				"hours_logged": round(a["minutes"] / 60, 1),
			}
		)
	data.sort(key=lambda r: -r["resolved"])
	columns = [
		{"fieldname": "agent", "label": _("Agent"), "fieldtype": "Link", "options": "User", "width": 170},
		{"fieldname": "agent_name", "label": _("Name"), "fieldtype": "Data", "width": 150},
		{"fieldname": "assigned", "label": _("New"), "fieldtype": "Int", "width": 70},
		{"fieldname": "resolved", "label": _("Resolved"), "fieldtype": "Int", "width": 85},
		{"fieldname": "open", "label": _("Open Now"), "fieldtype": "Int", "width": 85},
		{
			"fieldname": "median_frt",
			"label": _("Median First Response (min)"),
			"fieldtype": "Float",
			"width": 170,
		},
		{
			"fieldname": "median_resolution",
			"label": _("Median Resolution (min)"),
			"fieldtype": "Float",
			"width": 160,
		},
		{"fieldname": "sla_met", "label": _("SLA Met %"), "fieldtype": "Percent", "width": 95},
		{"fieldname": "reopen_rate", "label": _("Reopened %"), "fieldtype": "Percent", "width": 95},
		{"fieldname": "ratings", "label": _("Ratings"), "fieldtype": "Int", "width": 75},
		{"fieldname": "csat", "label": _("CSAT %"), "fieldtype": "Percent", "width": 85},
		{"fieldname": "average_rating", "label": _("Avg Stars"), "fieldtype": "Float", "width": 85},
		{"fieldname": "hours_logged", "label": _("Hours Logged"), "fieldtype": "Float", "width": 100},
	]
	return columns, data
