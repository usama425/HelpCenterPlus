frappe.query_reports["Help KB Effectiveness"] = {
	filters: [
		{ fieldname: "status", label: __("Status"), fieldtype: "Select", options: "Published\nDraft\nArchived", default: "Published" },
		{ fieldname: "category", label: __("Category"), fieldtype: "Link", options: "Help KB Category" },
	],
	formatter(value, row, column, data, default_formatter) {
		value = default_formatter(value, row, column, data);
		if (column.fieldname === "needs" && data && data.needs) value = `<span class="text-warning">${value}</span>`;
		return value;
	},
};
