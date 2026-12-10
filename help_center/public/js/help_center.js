frappe.provide("help_center");

// where the desk lives: /desk from Frappe v16, /app before
help_center.desk = "/desk";

help_center.COLORS = {
	Open: "red",
	"In Progress": "blue",
	"Waiting on Customer": "orange",
	"On Hold": "gray",
	Resolved: "green",
	Closed: "gray",
	"On Track": "green",
	"At Risk": "orange",
	Breached: "red",
	Met: "green",
	Paused: "gray",
	Urgent: "red",
	High: "orange",
	Medium: "yellow",
	Low: "gray",
	Draft: "gray",
	Published: "green",
	Archived: "gray",
};

help_center.e = (value) => frappe.utils.escape_html(value == null ? "" : String(value));

help_center.call = (method, args) => frappe.xcall(`help_center.api.${method}`, args || {});


help_center.pct = (value) => (value == null ? "—" : `${flt(value, 1)}%`);

help_center.pill = (text, color) =>
	`<span class="indicator-pill ${color || help_center.COLORS[text] || "gray"}">${help_center.e(__(text))}</span>`;

help_center.indicator = (status, field = "status") => [__(status), help_center.COLORS[status] || "gray", `${field},=,${status}`];

help_center.url = (doctype, name) => `${help_center.desk}/${frappe.router.slug(doctype)}${name ? "/" + encodeURIComponent(name) : ""}`;

help_center.link = (doctype, name, label) => `<a href="${help_center.url(doctype, name)}">${help_center.e(label || name)}</a>`;

help_center.print_url = (doctype, name, format) =>
	`/printview?doctype=${encodeURIComponent(doctype)}&name=${encodeURIComponent(name)}&format=${encodeURIComponent(format)}&no_letterhead=1`;

help_center.kpi = (label, value, color, href) => `
	<a class="hc-kpi ${color || ""}" ${href ? `href="${href}"` : ""}>
		<div class="hc-kpi-value">${value}</div>
		<div class="hc-kpi-label">${help_center.e(label)}</div>
	</a>`;

help_center.minutes = (value) => {
	const m = Math.round(flt(value));
	if (!m) return "0m";
	const d = Math.floor(m / 1440), h = Math.floor((m % 1440) / 60), r = m % 60;
	return [d ? `${d}d` : "", h ? `${h}h` : "", r && !d ? `${r}m` : ""].filter(Boolean).join(" ");
};

help_center.stars = (rating) => (rating ? "★".repeat(cint(rating)) + "☆".repeat(5 - cint(rating)) : "—");
