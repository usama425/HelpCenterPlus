# Copyright (c) 2026, Usama Abdullah and contributors
# For license information, please see license.txt

import frappe
from frappe import _
from frappe.utils import add_days, getdate, nowdate


def execute(filters=None):
	f = frappe._dict(filters or {})
	conditions = {"status": f.status or "Published"}
	if f.category:
		conditions["category"] = f.category
	articles = frappe.get_all(
		"Help KB Article",
		filters=conditions,
		fields=[
			"name",
			"title",
			"category",
			"views",
			"helpful_yes",
			"helpful_no",
			"helpful_percent",
			"deflections",
			"tickets_linked",
			"last_reviewed_on",
			"modified",
		],
	)
	stale_before = add_days(nowdate(), -180)
	data = []
	for a in articles:
		votes = (a.helpful_yes or 0) + (a.helpful_no or 0)
		reviewed = a.last_reviewed_on or a.modified
		needs = []
		if votes >= 5 and (a.helpful_percent or 0) < 60:
			needs.append(_("rewrite: readers are not helped"))
		if getdate(reviewed) < getdate(stale_before):
			needs.append(_("review: not checked for six months"))
		if (a.views or 0) >= 50 and not a.deflections and not a.tickets_linked:
			needs.append(_("check: read often, never answers a ticket"))
		data.append(
			{
				**a,
				"votes": votes,
				"saves": (a.deflections or 0) + (a.tickets_linked or 0),
				"needs": "; ".join(needs),
			}
		)
	data.sort(key=lambda r: -(r["views"] or 0))
	columns = [
		{
			"fieldname": "name",
			"label": _("Article"),
			"fieldtype": "Link",
			"options": "Help KB Article",
			"width": 110,
		},
		{"fieldname": "title", "label": _("Title"), "fieldtype": "Data", "width": 240},
		{
			"fieldname": "category",
			"label": _("Category"),
			"fieldtype": "Link",
			"options": "Help KB Category",
			"width": 140,
		},
		{"fieldname": "views", "label": _("Views"), "fieldtype": "Int", "width": 80},
		{"fieldname": "votes", "label": _("Votes"), "fieldtype": "Int", "width": 70},
		{"fieldname": "helpful_percent", "label": _("Helpful %"), "fieldtype": "Percent", "width": 90},
		{"fieldname": "deflections", "label": _("Deflections"), "fieldtype": "Int", "width": 95},
		{"fieldname": "tickets_linked", "label": _("Tickets Answered"), "fieldtype": "Int", "width": 120},
		{"fieldname": "saves", "label": _("Tickets Saved"), "fieldtype": "Int", "width": 105},
		{"fieldname": "needs", "label": _("Needs Attention"), "fieldtype": "Data", "width": 280},
	]
	top = data[:10]
	chart = {
		"data": {
			"labels": [r["title"][:24] for r in top],
			"datasets": [
				{"name": _("Views"), "values": [r["views"] or 0 for r in top]},
				{"name": _("Tickets saved"), "values": [r["saves"] for r in top]},
			],
		},
		"type": "bar",
	}
	return columns, data, None, chart
