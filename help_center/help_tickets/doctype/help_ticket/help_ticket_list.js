frappe.listview_settings["Help Ticket"] = {
	add_fields: ["status", "sla_status", "priority", "resolution_due"],
	get_indicator(doc) {
		if (["Open", "In Progress"].includes(doc.status) && ["Breached", "At Risk"].includes(doc.sla_status)) {
			return [__(doc.sla_status), help_center.COLORS[doc.sla_status], `sla_status,=,${doc.sla_status}`];
		}
		return help_center.indicator(doc.status);
	},
	onload(listview) {
		listview.page.add_inner_button(__("Agent Inbox"), () => frappe.set_route("help-inbox"));
	},
};
