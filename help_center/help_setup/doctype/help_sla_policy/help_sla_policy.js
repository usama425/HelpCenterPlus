frappe.ui.form.on("Help SLA Policy", {
	refresh(frm) {
		if (frm.is_new() || (frm.doc.hours || []).length) return;
		frm.add_custom_button(__("Add Office Hours (Mon-Fri 9-17)"), () => {
			["Monday", "Tuesday", "Wednesday", "Thursday", "Friday"].forEach((weekday) =>
				frm.add_child("hours", { weekday, start_time: "09:00:00", end_time: "17:00:00" })
			);
			frm.refresh_field("hours");
			frm.dirty();
		});
	},
});
