frappe.pages["help-dashboard"].on_page_load = (wrapper) => {
	const page = frappe.ui.make_app_page({ parent: wrapper, title: __("Support Dashboard"), single_column: true });
	wrapper.board = new help_center.Dashboard(page);
	page.set_primary_action(__("Refresh"), () => wrapper.board.load(), "refresh");
	page.add_inner_button(__("Agent Inbox"), () => frappe.set_route("help-inbox"));
};

frappe.pages["help-dashboard"].on_page_show = (wrapper) => wrapper.board && wrapper.board.load();

help_center.Dashboard = class Dashboard {
	constructor(page) {
		this.$root = $("<div></div>").appendTo(page.main);
	}

	load() {
		help_center.call("dashboard").then((d) => this.render(d));
	}

	render(d) {
		const k = d.kpis;
		const kpi = help_center.kpi;
		const url = (q) => `${help_center.url("Help Ticket")}?${q}`;
		const csat = k.csat || {};
		this.$root.html(`
			<div class="hc-kpis">
				${kpi(__("Open"), k.open, "blue", url("status=Open"))}
				${kpi(__("Unassigned"), k.unassigned, k.unassigned ? "orange" : "green", `${help_center.desk}/help-inbox`)}
				${kpi(__("At risk"), k.at_risk, k.at_risk ? "orange" : "green", url("sla_status=At%20Risk"))}
				${kpi(__("Breached"), k.breached, k.breached ? "red" : "green", url("sla_status=Breached"))}
				${kpi(__("Waiting on customer"), k.waiting, "")}
				${kpi(__("New today"), k.created_today, "")}
				${kpi(__("Resolved today"), k.resolved_today, "green")}
				${kpi(__("Median first response"), help_center.minutes(k.median_first_response), "")}
				${kpi(__("90% answered within"), help_center.minutes(k.p90_first_response), "")}
				${kpi(__("Median resolution"), help_center.minutes(k.median_resolution), "")}
				${kpi(__("SLA met (30 days)"), help_center.pct(k.sla_met_percent), k.sla_met_percent == null ? "" : k.sla_met_percent >= 90 ? "green" : k.sla_met_percent >= 75 ? "orange" : "red")}
				${kpi(__("CSAT (30 days)"), csat.csat == null ? "—" : `${csat.csat}% · ${csat.average}★`, csat.csat == null ? "" : csat.csat >= 80 ? "green" : "orange", `${help_center.desk}/help-csat-response`)}
				${kpi(__("Tickets deflected by articles"), k.deflections, "green")}
			</div>
			<div class="hc-grid-2">
				<div class="hc-panel"><h5>${__("Created and resolved, 14 days")}</h5><div class="hc-chart-days"></div></div>
				<div class="hc-panel"><h5>${__("Open backlog by team")}</h5>${this.table([__("Team"), __("Open"), __("Breached")], d.backlog.map((r) => [help_center.e(r[0] || __("No team")), r[1], r[2] ? `<span class="text-danger">${r[2]}</span>` : 0]))}
					<h5 class="mt-3">${__("Channels, 30 days")}</h5>${this.table([__("Channel"), __("Tickets")], d.by_channel.map((r) => [help_center.e(__(r[0] || "")), r[1]]))}</div>
			</div>
			<div class="hc-panel"><h5>${__("Agents, last 30 days")}</h5>${this.table(
				[__("Agent"), __("Resolved"), __("Avg first response"), __("SLA met"), __("Rating")],
				d.agents.map((a) => [help_center.e(a.agent_name), a.resolved, help_center.minutes(a.frt), help_center.pct(a.sla), a.csat ? `${flt(a.csat, 1)}★` : "—"])
			)}</div>`);
		new frappe.Chart(this.$root.find(".hc-chart-days")[0], {
			type: "bar",
			height: 230,
			colors: ["#3730a3", "#2f9e44"],
			data: {
				labels: d.days.map((r) => r.label),
				datasets: [
					{ name: __("Created"), values: d.days.map((r) => r.created) },
					{ name: __("Resolved"), values: d.days.map((r) => r.resolved) },
				],
			},
		});
	}

	table(head, rows) {
		if (!rows.length) return `<div class="hc-empty">${__("Nothing yet.")}</div>`;
		return `<table class="hc-table"><tr>${head.map((h, i) => `<th class="${i ? "num" : ""}">${h}</th>`).join("")}</tr>
			${rows.map((r) => `<tr>${r.map((c, i) => `<td class="${i ? "num" : ""}">${c}</td>`).join("")}</tr>`).join("")}</table>`;
	}
};
