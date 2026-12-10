app_name = "help_center"
app_title = "HelpCenter+"
app_publisher = "Usama Abdullah"
app_description = "Multi-channel helpdesk on Frappe: email, portal and API tickets, team auto-assignment, business-hours SLAs, canned responses, CSAT surveys and a public knowledge base"
app_email = "uabdullah425@gmail.com"
app_license = "MIT"
required_apps = ["frappe"]

add_to_apps_screen = [
	{
		"name": "help_center",
		"logo": "/assets/help_center/images/helpcenter-logo.svg",
		"title": "HelpCenter+",
		"route": "/desk/helpcenter",
		"has_permission": "help_center.utils.roles.has_app_permission",
	}
]

# Assets
app_include_css = "/assets/help_center/css/help_center.css"
app_include_js = "/assets/help_center/js/help_center.js"
web_include_css = "/assets/help_center/css/help_center_web.css"

# Installation
after_install = "help_center.install.after_install"
after_migrate = "help_center.install.after_migrate"
before_uninstall = "help_center.install.before_uninstall"
before_tests = "help_center.install.before_tests"

# Email on tickets: replies reopen or wait, agent replies stamp the first response
doc_events = {
	"Communication": {"after_insert": "help_center.utils.inbox.on_communication"},
}

# The help centre
portal_menu_items = [
	{"title": "My Tickets", "route": "/my-tickets", "role": "Help Customer"},
	{"title": "Help Centre", "route": "/help"},
]

website_route_rules = [
	{"from_route": "/my-tickets/<name>", "to_route": "my-ticket"},
	{"from_route": "/help/article/<article>", "to_route": "help-article"},
	{"from_route": "/help/<category>", "to_route": "help-category"},
]

# Customers see their own tickets; agents optionally only their teams'
permission_query_conditions = {"Help Ticket": "help_center.utils.permissions.ticket_query"}
has_permission = {"Help Ticket": "help_center.utils.permissions.ticket_permission"}

scheduler_events = {
	"cron": {
		# SLA clocks, warnings and escalation
		"*/10 * * * *": ["help_center.tasks.refresh_sla"],
		"0 8 * * *": ["help_center.tasks.send_daily_digest"],
	},
	"hourly": ["help_center.tasks.hourly"],
}
