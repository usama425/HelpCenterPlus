frappe.ui.form.on("Help Organisation", {
	refresh(frm) {
		if (!frm.is_new()) {
			frm.add_custom_button(__("Tickets"), () => frappe.set_route("List", "Help Ticket", { organisation: frm.doc.name }));
			frm.add_custom_button(__("Customers"), () => frappe.set_route("List", "Help Customer", { organisation: frm.doc.name }));
		}
		if (frm.doc.erpnext_customer) frm.add_custom_button(__("ERPNext Customer"), () => frappe.set_route("Form", "Customer", frm.doc.erpnext_customer));
	},
});

frappe.listview_settings["Help Organisation"] = {
	onload(listview) {
		if (!frappe.boot.versions || !frappe.boot.versions.erpnext || !frappe.user.has_role(["Help Manager", "System Manager"])) return;
		listview.page.add_inner_button(__("Import from ERPNext"), () =>
			frappe.call({ method: "help_center.api.import_from_erpnext", type: "POST", freeze: true }).then((r) =>
				frappe.msgprint(__("Made {0} organisations and {1} customers.", [r.message.organisations, r.message.customers]))
			)
		);
	},
};
