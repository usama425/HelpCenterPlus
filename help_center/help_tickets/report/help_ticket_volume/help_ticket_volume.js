frappe.query_reports["Help Ticket Volume"] = {
	filters: [
		{ fieldname: "from_date", label: __("From"), fieldtype: "Date", default: frappe.datetime.add_days(frappe.datetime.get_today(), -30), reqd: 1 },
		{ fieldname: "to_date", label: __("To"), fieldtype: "Date", default: frappe.datetime.get_today(), reqd: 1 },
		{ fieldname: "period", label: __("Per"), fieldtype: "Select", options: "Day\nWeek\nMonth", default: "Week" },
		{ fieldname: "group_by", label: __("Split By"), fieldtype: "Select", options: "Channel\nTeam\nTicket Type\nPriority\nOrganisation", default: "Channel" },
	],
};
