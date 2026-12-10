frappe.ui.form.on("Help KB Article", {
	refresh(frm) {
		const d = frm.doc;
		if (!frm.is_new() && d.status === "Published" && d.route) {
			frm.add_custom_button(__("View on Website"), () => window.open(`/help/article/${encodeURIComponent(d.route)}`));
		}
		if (!frm.is_new()) {
			frm.add_custom_button(__("Feedback"), () => frappe.set_route("List", "Help KB Feedback", { article: d.name }));
			frm.add_custom_button(__("Tickets Answered"), () => frappe.set_route("List", "Help Ticket", { kb_article: d.name }));
		}
		if (d.status === "Draft" && !frm.is_new()) frm.add_custom_button(__("Publish"), () => frm.set_value("status", "Published").then(() => frm.save())).addClass("btn-primary");
		if (d.helpful_yes + d.helpful_no) frm.dashboard.add_indicator(__("{0}% found it helpful ({1} votes)", [d.helpful_percent, d.helpful_yes + d.helpful_no]), d.helpful_percent >= 70 ? "green" : "orange");
	},
});
