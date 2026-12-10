# Copyright (c) 2026, Usama Abdullah and contributors
# For license information, please see license.txt

import frappe
from frappe import _
from frappe.utils import now_datetime

BUCKETS = (
	("Under 1 day", 1),
	("1-3 days", 3),
	("3-7 days", 7),
	("1-2 weeks", 14),
	("2-4 weeks", 28),
	("Over 4 weeks", None),
)
OPEN = ("Open", "In Progress", "Waiting on Customer", "On Hold")


def bucket(days: float) -> str:
	for label, limit in BUCKETS:
		if limit is None or days < limit:
			return label
	return BUCKETS[-1][0]


def execute(filters=None):
	f = frappe._dict(filters or {})
	field = {"Team": "team", "Agent": "agent", "Priority": "priority", "Status": "status"}.get(
		f.group_by or "Team", "team"
	)
	now = now_datetime()
	rows = {}
	for t in frappe.get_list("Help Ticket", filters={"status": ("in", OPEN)}, fields=[field, "creation"]):
		key = t.get(field) or _("(none)")
		row = rows.setdefault(
			key, {"group": key, **{label: 0 for label, _limit in BUCKETS}, "total": 0, "oldest_days": 0}
		)
		days = (now - t.creation).total_seconds() / 86400
		row[bucket(days)] += 1
		row["total"] += 1
		row["oldest_days"] = max(row["oldest_days"], round(days, 1))
	data = sorted(rows.values(), key=lambda r: -r["oldest_days"])
	columns = [{"fieldname": "group", "label": _(f.group_by or "Team"), "fieldtype": "Data", "width": 170}]
	columns += [
		{"fieldname": label, "label": _(label), "fieldtype": "Int", "width": 100} for label, _limit in BUCKETS
	]
	columns += [
		{"fieldname": "total", "label": _("Open"), "fieldtype": "Int", "width": 80},
		{"fieldname": "oldest_days", "label": _("Oldest (days)"), "fieldtype": "Float", "width": 110},
	]
	chart = {
		"data": {
			"labels": [_(label) for label, _limit in BUCKETS],
			"datasets": [
				{
					"name": _("Open tickets"),
					"values": [sum(r[label] for r in data) for label, _limit in BUCKETS],
				}
			],
		},
		"type": "bar",
		"colors": ["#e8590c"],
	}
	return columns, data, None, chart
