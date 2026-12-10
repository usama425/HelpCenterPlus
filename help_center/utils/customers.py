"""Customers (the people who raise tickets) and their organisations."""

import frappe
from frappe import _
from frappe.utils import validate_email_address

from help_center.utils.roles import CUSTOMER
from help_center.utils.settings import request_cache


def domain_of(email: str) -> str:
	return (email or "").rpartition("@")[2].strip().lower()


def organisation_for(email: str) -> str | None:
	"""The organisation whose domains include the email's domain (subdomains count)."""
	domain = domain_of(email)
	if not domain:
		return None
	cache = request_cache("organisation_domains")
	if "rows" not in cache:
		cache["rows"] = [
			(
				name,
				[
					d.strip().lower().lstrip("@")
					for d in (domains or "").replace(",", "\n").splitlines()
					if d.strip()
				],
			)
			for name, domains in frappe.get_all(
				"Help Organisation",
				filters={"domains": ("is", "set")},
				fields=["name", "domains"],
				as_list=True,
			)
		]
	for name, domains in cache["rows"]:
		if any(domain == d or domain.endswith("." + d) for d in domains):
			return name
	return None


def find_or_create(email: str, name: str | None = None, phone: str | None = None) -> str | None:
	"""The Help Customer for an email address, made on first contact."""
	email = (email or "").strip().lower()
	if not email or not validate_email_address(email):
		return None
	if frappe.db.exists("Help Customer", email):
		return email
	doc = frappe.get_doc(
		{
			"doctype": "Help Customer",
			"email": email,
			"customer_name": (name or "").strip()[:140] or email.partition("@")[0].replace(".", " ").title(),
			"phone": phone,
			"organisation": organisation_for(email),
		}
	)
	doc.insert(ignore_permissions=True)
	return doc.name


def customer_for_user(user: str | None = None) -> str | None:
	user = user or frappe.session.user
	if user in ("Guest", None):
		return None
	cache = request_cache("customer_for_user")
	if user not in cache:
		cache[user] = frappe.db.get_value("Help Customer", {"user": user}, "name") or (
			frappe.db.exists("Help Customer", user) and user
		)
	return cache[user] or None


def ensure_portal_user(customer) -> str:
	"""A website user with the Help Customer role, linked to the customer."""
	doc = frappe.get_doc("Help Customer", customer) if isinstance(customer, str) else customer
	if doc.user:
		return doc.user
	user = frappe.db.get_value("User", {"email": doc.email}, "name")
	if not user:
		first, _sep, last = doc.customer_name.partition(" ")
		new = frappe.get_doc(
			{
				"doctype": "User",
				"email": doc.email,
				"first_name": first,
				"last_name": last,
				"user_type": "Website User",
				"send_welcome_email": 1,
			}
		)
		new.flags.ignore_permissions = True
		new.insert()
		user = new.name
	if CUSTOMER not in frappe.get_roles(user):
		user_doc = frappe.get_doc("User", user)
		user_doc.flags.ignore_permissions = True
		user_doc.add_roles(CUSTOMER)
	doc.db_set("user", user)
	return user


def refresh_customer(customer: str) -> None:
	if not customer:
		return
	total, open_count = frappe.db.sql(
		"""select count(*), coalesce(sum(status not in ('Resolved', 'Closed')), 0)
		from `tabHelp Ticket` where customer = %s""",
		customer,
	)[0]
	rating = frappe.db.sql(
		"select avg(csat_rating) from `tabHelp Ticket` where customer = %s and csat_rating > 0", customer
	)[0][0]
	frappe.db.set_value(
		"Help Customer",
		customer,
		{"tickets_count": total, "open_tickets": open_count, "average_rating": round(rating or 0, 2)},
		update_modified=False,
	)


def refresh_organisation(organisation: str) -> None:
	if not organisation:
		return
	from frappe.utils import getdate, nowdate

	year_start = getdate(nowdate()).replace(month=1, day=1)
	open_count, this_year = frappe.db.sql(
		"""select coalesce(sum(status not in ('Resolved', 'Closed')), 0), coalesce(sum(creation >= %s), 0)
		from `tabHelp Ticket` where organisation = %s""",
		(year_start, organisation),
	)[0]
	frappe.db.set_value(
		"Help Organisation",
		organisation,
		{"open_tickets": open_count, "tickets_this_year": this_year},
		update_modified=False,
	)


def check_not_blocked(email: str) -> None:
	if email and frappe.db.get_value("Help Customer", (email or "").strip().lower(), "blocked"):
		frappe.throw(_("Tickets from {0} are blocked.").format(email), frappe.PermissionError)
