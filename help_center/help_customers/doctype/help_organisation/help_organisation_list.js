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
