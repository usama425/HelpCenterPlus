"""Optional ERPNext link: organisations point at ERPNext Customers, and can be imported from them.

With ERPNext installed, Help Organisation gets an "ERPNext Customer" field, and "Import from ERPNext"
makes an organisation for every company Customer, with the email domains of its contacts, and a Help
Customer for every contact that has an email address. Without ERPNext none of this exists.
"""

import frappe
from frappe import _
from frappe.custom.doctype.custom_field.custom_field import create_custom_fields

from help_center.utils.customers import domain_of
from help_center.utils.organisation_rules import FREE_MAIL
from help_center.utils.settings import erpnext_installed


def get_custom_fields() -> dict:
	return {
		"Help Organisation": [
			{
				"fieldname": "erpnext_customer",
				"fieldtype": "Link",
				"label": "ERPNext Customer",
				"options": "Customer",
				"insert_after": "account_manager",
			}
		]
	}


def sync_custom_fields() -> None:
	if erpnext_installed():
		create_custom_fields(get_custom_fields(), update=True)


def import_customers(limit: int = 2000) -> dict:
	if not erpnext_installed():
		frappe.throw(_("ERPNext is not installed."))
	made_orgs = made_people = 0
	for customer in frappe.get_all(
		"Customer",
		filters={"disabled": 0, "customer_type": "Company"},
		fields=["name", "customer_name"],
		limit=limit,
	):
		contacts = frappe.db.sql(
			"""select c.email_id, c.first_name, c.last_name, c.mobile_no from `tabContact` c
			join `tabDynamic Link` l on l.parent = c.name and l.parenttype = 'Contact'
			where l.link_doctype = 'Customer' and l.link_name = %s and ifnull(c.email_id, '') != ''""",
			customer.name,
			as_dict=True,
		)
		org = frappe.db.get_value("Help Organisation", {"erpnext_customer": customer.name}, "name") or (
			customer.customer_name if frappe.db.exists("Help Organisation", customer.customer_name) else None
		)
		domains = sorted({domain_of(c.email_id) for c in contacts} - FREE_MAIL - {""})
		if not org:
			taken = set(
				d
				for row in frappe.get_all("Help Organisation", pluck="domains")
				for d in (row or "").splitlines()
			)
			doc = frappe.get_doc(
				{
					"doctype": "Help Organisation",
					"organisation_name": customer.customer_name,
					"erpnext_customer": customer.name,
					"domains": "\n".join(d for d in domains if d not in taken),
				}
			)
			doc.insert(ignore_permissions=True)
			org, made_orgs = doc.name, made_orgs + 1
		for c in contacts:
			email = c.email_id.strip().lower()
			if frappe.db.exists("Help Customer", email):
				continue
			frappe.get_doc(
				{
					"doctype": "Help Customer",
					"email": email,
					"customer_name": " ".join(filter(None, [c.first_name, c.last_name])) or email,
					"phone": c.mobile_no,
					"organisation": org,
				}
			).insert(ignore_permissions=True)
			made_people += 1
	return {"organisations": made_orgs, "customers": made_people}
