frappe.ui.form.on("Help Organisation", {
	refresh(frm) {
		if (!frm.is_new()) {
			frm.add_custom_button(__("Tickets"), () => frappe.set_route("List", "Help Ticket", { organisation: frm.doc.name }));
			frm.add_custom_button(__("Customers"), () => frappe.set_route("List", "Help Customer", { organisation: frm.doc.name }));
		}
		if (frm.doc.erpnext_customer) frm.add_custom_button(__("ERPNext Customer"), () => frappe.set_route("Form", "Customer", frm.doc.erpnext_customer));
	},
});
