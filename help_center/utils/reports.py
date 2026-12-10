"""Figures shared by the dashboard page, the digest and the reports."""

import frappe
from frappe.utils import add_days, getdate, nowdate

from help_center.utils import calculations as calc

OPEN = ("Open", "In Progress", "Waiting on Customer", "On Hold")


def kpis(today=None) -> dict:
	today = getdate(today or nowdate())
	since = add_days(today, -30)
	created_today = frappe.db.count("Help Ticket", {"creation": (">=", today)})
	resolved_today = frappe.db.count("Help Ticket", {"resolved_on": (">=", today)})
	first = frappe.get_all(
		"Help Ticket",
		filters={"first_responded_on": (">=", since), "first_response_minutes": (">", 0)},
		pluck="first_response_minutes",
	)
	resolution = frappe.get_all(
		"Help Ticket",
		filters={"resolved_on": (">=", since), "resolution_minutes": (">", 0)},
		pluck="resolution_minutes",
	)
	met, total = frappe.db.sql(
		"""select coalesce(sum(response_breached = 0 and resolution_breached = 0), 0), count(*)
		from `tabHelp Ticket` where resolved_on >= %s""",
		since,
	)[0]
	ratings = frappe.get_all("Help CSAT Response", filters={"submitted_on": (">=", since)}, pluck="rating")
	return {
		"open": frappe.db.count("Help Ticket", {"status": ("in", OPEN)}),
		"unassigned": frappe.db.count("Help Ticket", {"status": ("in", OPEN), "agent": ("is", "not set")}),
		"at_risk": frappe.db.count("Help Ticket", {"status": ("in", OPEN), "sla_status": "At Risk"}),
		"breached": frappe.db.count("Help Ticket", {"status": ("in", OPEN), "sla_status": "Breached"}),
		"waiting": frappe.db.count("Help Ticket", {"status": "Waiting on Customer"}),
		"created_today": created_today,
		"resolved_today": resolved_today,
		"median_first_response": calc.percentile(first, 50),
		"p90_first_response": calc.percentile(first, 90),
		"median_resolution": calc.percentile(resolution, 50),
		"sla_met_percent": round(met * 100 / total, 1) if total else None,
		"csat": calc.csat_stats(ratings),
		"deflections": frappe.db.sql("select coalesce(sum(deflections), 0) from `tabHelp KB Article`")[0][0],
	}


def digest_figures(today=None) -> dict:
	k = kpis(today)

	def minutes(value):
		return f"{round(value)} min" if value is not None else "—"

	return {
		"Open tickets": k["open"],
		"Unassigned": k["unassigned"],
		"At risk": k["at_risk"],
		"Breached": k["breached"],
		"New today": k["created_today"],
		"Resolved today": k["resolved_today"],
		"Median first response (30 days)": minutes(k["median_first_response"]),
		"SLA met (30 days)": f"{k['sla_met_percent']}%" if k["sla_met_percent"] is not None else "—",
		"CSAT (30 days)": f"{k['csat']['csat']}%" if k["csat"]["csat"] is not None else "—",
	}
