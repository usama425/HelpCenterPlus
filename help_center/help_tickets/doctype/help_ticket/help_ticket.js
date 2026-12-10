frappe.ui.form.on("Help Ticket", {
	setup(frm) {
		frm.set_query("agent", () => ({ query: "frappe.core.doctype.user.user.user_query", filters: { ignore_user_type: 0 } }));
		frm.set_query("duplicate_of", () => ({ filters: { name: ["!=", frm.doc.name], customer: frm.doc.customer } }));
		frm.set_query("kb_article", () => ({ filters: { status: "Published" } }));
	},
	onload(frm) {
		if (frm.is_new() && !frm.doc.channel) frm.set_value("channel", "Phone");
	},
	refresh(frm) {
		const d = frm.doc;
		if (frm.is_new()) return;
		const set_status = (status) => frm.set_value("status", status).then(() => frm.save());
		if (d.agent !== frappe.session.user && !["Resolved", "Closed"].includes(d.status)) {
			frm.add_custom_button(__("Assign to Me"), () => frm.set_value("agent", frappe.session.user).then(() => frm.save()));
		}
		if (d.status === "Open") frm.add_custom_button(__("Start Work"), () => set_status("In Progress"), __("Status"));
		if (["Open", "In Progress", "On Hold"].includes(d.status)) frm.add_custom_button(__("Waiting on Customer"), () => set_status("Waiting on Customer"), __("Status"));
		if (["Open", "In Progress", "Waiting on Customer"].includes(d.status)) frm.add_custom_button(__("On Hold"), () => set_status("On Hold"), __("Status"));
		if (!["Resolved", "Closed"].includes(d.status)) {
			frm.add_custom_button(__("Resolve"), () =>
				frappe.prompt(
					[
						{ fieldname: "notes", fieldtype: "Text Editor", label: __("How was it resolved?"), reqd: 1, default: d.resolution_notes },
						{ fieldname: "kb_article", fieldtype: "Link", options: "Help KB Article", label: __("Answered by Article") },
					],
					(v) => {
						frm.set_value({ resolution_notes: v.notes, kb_article: v.kb_article || d.kb_article, status: "Resolved" }).then(() => frm.save());
					},
					__("Resolve Ticket")
				)
			).addClass("btn-primary");
		} else {
			frm.add_custom_button(__("Reopen"), () => set_status("Open"), __("Status"));
			if (d.status === "Resolved") frm.add_custom_button(__("Close"), () => set_status("Closed"), __("Status"));
		}
		frm.add_custom_button(__("Log Time"), () =>
			frappe.prompt(
				[
					{ fieldname: "minutes", fieldtype: "Int", label: __("Minutes"), reqd: 1 },
					{ fieldname: "note", fieldtype: "Data", label: __("Note") },
				],
				(v) => {
					frm.add_child("time_logs", { agent: frappe.session.user, logged_on: frappe.datetime.get_today(), minutes: v.minutes, note: v.note });
					frm.save();
				},
				__("Log Time")
			)
		);
		if (d.customer && !["Closed"].includes(d.status)) {
			frm.add_custom_button(__("Merge into…"), () =>
				frappe.prompt(
					{ fieldname: "target", fieldtype: "Link", options: "Help Ticket", label: __("Ticket"), reqd: 1, get_query: () => ({ filters: { customer: d.customer, name: ["!=", d.name], status: ["!=", "Closed"] } }) },
					(v) => help_center.call("merge_tickets", { source: d.name, target: v.target }).then(() => frappe.set_route("Form", "Help Ticket", v.target)),
					__("Merge Ticket")
				), __("Actions"));
		}
		if (d.customer) frm.add_custom_button(__("Customer's Tickets"), () => frappe.set_route("List", "Help Ticket", { customer: d.customer }), __("Actions"));
		if (!["Closed"].includes(d.status)) frm.add_custom_button(__("Canned Response"), () => frm.trigger("canned"));
		if (["Resolved", "Closed"].includes(d.status) && !d.csat_sent && d.raised_by) {
			frm.add_custom_button(__("Ask for Rating"), () => help_center.call("send_csat", { ticket: d.name }).then(() => frm.reload_doc()), __("Actions"));
		}
		if (d.csat_rating) frm.dashboard.add_indicator(`${__("Rated")} ${help_center.stars(d.csat_rating)}`, d.csat_rating >= 4 ? "green" : d.csat_rating == 3 ? "orange" : "red");
		frm.trigger("sla_banner");
	},
	canned(frm) {
		help_center.call("canned_responses", { ticket: frm.doc.name }).then((rows) => {
			if (!rows.length) return frappe.msgprint(__("No canned responses yet: add some under Help Canned Response."));
			const d = new frappe.ui.Dialog({ title: __("Canned Responses"), fields: [{ fieldname: "list", fieldtype: "HTML" }] });
			d.fields_dict.list.$wrapper.html(
				`<div class="hc-canned">${rows.map((r) => `<div class="hc-card" data-name="${help_center.e(r.name)}"><b>${help_center.e(r.title)}</b>
					<div class="text-muted small">${[r.team, r.set_status && __("then {0}", [__(r.set_status)]), r.set_priority && __("priority {0}", [__(r.set_priority)])].filter(Boolean).map(help_center.e).join(" · ")}</div></div>`).join("")}</div>`
			);
			d.fields_dict.list.$wrapper.on("click", ".hc-card", (e) => {
				const name = $(e.currentTarget).attr("data-name");
				d.hide();
				help_center.call("render_canned", { ticket: frm.doc.name, response: name }).then((r) => {
					new frappe.views.CommunicationComposer({
						doc: frm.doc,
						frm,
						subject: r.subject,
						recipients: frm.doc.raised_by,
						message: r.content,
						real_name: frm.doc.contact_name,
					});
					const changes = {};
					if (r.set_status) changes.status = r.set_status;
					if (r.set_priority) changes.priority = r.set_priority;
					if (Object.keys(changes).length) frm.set_value(changes).then(() => frm.save());
				});
			});
			d.show();
		});
	},
	sla_banner(frm) {
		const d = frm.doc;
		if (!d.sla_policy || ["Resolved", "Closed"].includes(d.status)) return;
		const color = help_center.COLORS[d.sla_status] || "gray";
		const due = d.first_responded_on ? d.resolution_due : d.first_response_due;
		const what = d.first_responded_on ? __("Resolution") : __("First response");
		if (due) frm.dashboard.add_indicator(`${what} ${__("due")} ${frappe.datetime.prettyDate(due)} · ${__(d.sla_status)}`, color);
		if (d.duplicate_of) frm.dashboard.add_comment(__("This may repeat {0}.", [help_center.link("Help Ticket", d.duplicate_of)]), "orange", true);
	},
});
