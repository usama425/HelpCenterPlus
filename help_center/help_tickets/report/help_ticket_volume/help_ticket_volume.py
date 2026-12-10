# Copyright (c) 2026, Usama Abdullah and contributors
# For license information, please see license.txt

import frappe
from frappe import _
from frappe.utils import add_days, getdate, nowdate

GROUPS = {
	"Channel": "channel",
	"Team": "team",
	"Ticket Type": "ticket_type",
	"Priority": "priority",
	"Organisation": "organisation",
}


def execute(filters=None):
	f = frappe._dict(filters or {})
	f.from_date = getdate(f.from_date or add_days(nowdate(), -30))
	f.to_date = getdate(f.to_date or nowdate())
	field = GROUPS.get(f.group_by or "Channel", "channel")
	period = {"Day": "%Y-%m-%d", "Week": "%x-W%v", "Month": "%Y-%m"}.get(f.period or "Week", "%x-W%v")
	values = {"from": f.from_date, "to": add_days(f.to_date, 1), "fmt": period}
	rows = frappe.db.sql(
		f"""select date_format(creation, %(fmt)s) as period, coalesce(`{field}`, '') as grp, count(*) as tickets,
			sum(status in ('Resolved', 'Closed')) as resolved
		from `tabHelp Ticket` where creation >= %(from)s and creation < %(to)s
		group by 1, 2 order by 1, 2""",
		values,
		as_dict=True,
	)
	groups = sorted({r.grp for r in rows})
	periods = sorted({r.period for r in rows})
	table = {p: {"period": p, "total": 0, "resolved": 0} for p in periods}
	for r in rows:
		key = frappe.scrub(r.grp or "none")
		table[r.period][key] = r.tickets
		table[r.period]["total"] += r.tickets
		table[r.period]["resolved"] += int(r.resolved or 0)
	columns = [{"fieldname": "period", "label": _("Period"), "fieldtype": "Data", "width": 110}]
	columns += [
		{
			"fieldname": frappe.scrub(g or "none"),
			"label": _(g) if g else _("(none)"),
			"fieldtype": "Int",
			"width": 110,
		}
		for g in groups
	]
	columns += [
		{"fieldname": "total", "label": _("Total"), "fieldtype": "Int", "width": 90},
		{"fieldname": "resolved", "label": _("Resolved Since"), "fieldtype": "Int", "width": 120},
	]
	data = [table[p] for p in periods]
	chart = {
		"data": {
			"labels": periods,
			"datasets": [
				{
					"name": _(g) if g else _("(none)"),
					"values": [table[p].get(frappe.scrub(g or "none"), 0) for p in periods],
				}
				for g in groups
			],
		},
		"type": "bar",
		"barOptions": {"stacked": 1},
	}
	return columns, data, None, chart
