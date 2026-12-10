frappe.query_reports["Help Backlog Ageing"] = {
	filters: [{ fieldname: "group_by", label: __("Group By"), fieldtype: "Select", options: "Team\nAgent\nPriority\nStatus", default: "Team" }],
};
