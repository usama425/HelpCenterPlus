frappe.query_reports["Help SLA Compliance"] = {
	filters: [
		{ fieldname: "from_date", label: __("From"), fieldtype: "Date", default: frappe.datetime.add_days(frappe.datetime.get_today(), -30), reqd: 1 },
		{ fieldname: "to_date", label: __("To"), fieldtype: "Date", default: frappe.datetime.get_today(), reqd: 1 },
		{ fieldname: "group_by", label: __("Group By"), fieldtype: "Select", options: "Team\nPriority\nSLA Policy\nAgent", default: "Team" },
	],
	formatter(value, row, column, data, default_formatter) {
		value = default_formatter(value, row, column, data);
		if (["response_met", "resolution_met"].includes(column.fieldname) && data && data[column.fieldname] != null) {
			value = `<span class="${data[column.fieldname] >= 90 ? "text-success" : data[column.fieldname] >= 75 ? "text-warning" : "text-danger"}">${value}</span>`;
		}
		return value;
	},
};
