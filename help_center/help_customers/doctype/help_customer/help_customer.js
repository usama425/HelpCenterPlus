frappe.ui.form.on("Help Customer", {
	refresh(frm) {
		if (frm.is_new()) return;
		frm.add_custom_button(__("Tickets"), () => frappe.set_route("List", "Help Ticket", { customer: frm.doc.name }));
		frm.add_custom_button(__("New Ticket"), () =>
			frappe.new_doc("Help Ticket", { customer: frm.doc.name, raised_by: frm.doc.email, contact_name: frm.doc.customer_name, channel: "Phone" })
		);
		if (!frm.doc.user) {
			frm.add_custom_button(__("Invite to Portal"), () =>
				help_center.call("invite_customer", { customer: frm.doc.name }).then(() => frm.reload_doc())
			);
		}
		if (frm.doc.is_vip) frm.dashboard.set_headline_alert(`<span class="text-warning">★ ${__("VIP customer")}</span>`);
	},
});
