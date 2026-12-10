frappe.pages["help-inbox"].on_page_load = (wrapper) => {
	const page = frappe.ui.make_app_page({ parent: wrapper, title: __("Agent Inbox"), single_column: true });
	wrapper.inbox = new help_center.Inbox(page);
	page.set_primary_action(__("New Ticket"), () => frappe.new_doc("Help Ticket", { channel: "Phone" }), "add");
	page.add_inner_button(__("Dashboard"), () => frappe.set_route("help-dashboard"));
	frappe.realtime.on("help_ticket_update", frappe.utils.debounce(() => wrapper.inbox.load(), 1500));
	frappe.realtime.on("help_update", frappe.utils.debounce(() => wrapper.inbox.load(), 3000));
};

frappe.pages["help-inbox"].on_page_show = (wrapper) => wrapper.inbox && wrapper.inbox.load();

help_center.Inbox = class Inbox {
	static VIEWS = [
		["mine", __("Mine")],
		["unassigned", __("Unassigned")],
		["team", __("My Teams")],
		["risk", __("At Risk / Breached")],
		["waiting", __("Waiting on Customer")],
		["all", __("All Open")],
	];

	constructor(page) {
		this.page = page;
		this.view = localStorage.getItem("hc_inbox_view") || "mine";
		this.$tabs = $('<div class="hc-tabs"></div>').appendTo(page.main);
		this.$list = $('<div class="hc-panel" style="padding: 0"></div>').appendTo(page.main);
		this.$tabs.on("click", "button", (e) => {
			this.view = $(e.currentTarget).attr("data-view");
			localStorage.setItem("hc_inbox_view", this.view);
			this.load();
		});
		this.$list.on("click", ".hc-take", (e) => {
			e.stopPropagation();
			help_center.call("take_ticket", { ticket: $(e.currentTarget).attr("data-name") }).then(() => this.load());
		});
		this.$list.on("click", ".hc-inbox-row[data-name]", (e) => frappe.set_route("Form", "Help Ticket", $(e.currentTarget).attr("data-name")));
	}

	load() {
		this.$tabs.html(Inbox.VIEWS.map(([key, label]) => `<button class="btn btn-sm btn-default ${key === this.view ? "active" : ""}" data-view="${key}">${label}</button>`).join(""));
		help_center.call("inbox", { view: this.view }).then((rows) => this.render(rows));
	}

	due(row) {
		const due = row.first_responded_on ? row.resolution_due : row.first_response_due;
		if (!due) return "";
		const late = due < frappe.datetime.now_datetime();
		const soon = !late && frappe.datetime.get_minute_diff(due, frappe.datetime.now_datetime()) < 60;
		return `<span class="hc-due ${late ? "late" : soon ? "soon" : ""}">${row.first_responded_on ? "" : __("reply") + " "}${frappe.datetime.prettyDate(due)}</span>`;
	}

	render(rows) {
		if (!rows.length) {
			this.$list.html(`<div class="hc-empty">${__("Nothing here. Nice work.")}</div>`);
			return;
		}
		this.$list.html(
			`<div class="hc-inbox-row text-muted" style="cursor: default; font-weight: 500;"><span>${__("Ticket")}</span><span>${__("Subject")}</span><span>${__("Customer")}</span><span>${__("Due")}</span><span>${__("Status")}</span><span>${__("Agent")}</span></div>` +
				rows
					.map(
						(r) => `<div class="hc-inbox-row" data-name="${help_center.e(r.name)}">
					<span>${help_center.pill(r.priority)}<div class="text-muted small">${help_center.e(r.name)}</div></span>
					<span class="hc-subject" title="${help_center.e(r.subject)}">${help_center.e(r.subject)}<div class="text-muted small">${help_center.e(r.team || "")} · ${help_center.e(__(r.channel || ""))}</div></span>
					<span>${help_center.e(r.contact_name || r.raised_by || "")}</span>
					<span>${this.due(r)}<div>${r.sla_status ? help_center.pill(r.sla_status) : ""}</div></span>
					<span>${help_center.pill(r.status)}</span>
					<span>${r.agent ? help_center.e(frappe.user.full_name(r.agent)) : `<button class="btn btn-xs btn-primary hc-take" data-name="${help_center.e(r.name)}">${__("Take")}</button>`}</span>
				</div>`
					)
					.join("")
		);
	}
};
