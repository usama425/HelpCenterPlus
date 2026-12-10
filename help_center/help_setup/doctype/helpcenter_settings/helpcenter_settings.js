frappe.ui.form.on("HelpCenter Settings", {
	refresh(frm) {
		frm.add_custom_button(__("Agent Inbox"), () => frappe.set_route("help-inbox"));
		frm.add_custom_button(__("Help Centre"), () => window.open("/help"));
		frappe.db.count("Help KB Article").then((count) => {
			if (count || !frappe.user.has_role(["Help Manager", "System Manager"])) return;
			frm.add_custom_button(__("Load Demo Data"), () =>
				frappe.confirm(__("Create sample agents, teams, a knowledge base and two weeks of tickets?"), () =>
					frappe.call({ method: "help_center.api.load_demo", type: "POST", freeze: true, freeze_message: __("Creating demo data…") }).then((r) => {
						const m = r.message || {};
						frappe.msgprint(__("Created {0} agents, {1} articles and {2} tickets.", [m.agents, m.articles, m.tickets]));
						frm.reload_doc();
					})
				)
			);
		});
	},
});
