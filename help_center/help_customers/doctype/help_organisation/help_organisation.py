# Copyright (c) 2026, Usama Abdullah and contributors
# For license information, please see license.txt

import re

import frappe
from frappe import _
from frappe.model.document import Document

FREE_MAIL = {
	"gmail.com",
	"yahoo.com",
	"hotmail.com",
	"outlook.com",
	"live.com",
	"icloud.com",
	"aol.com",
	"proton.me",
	"protonmail.com",
}


class HelpOrganisation(Document):
	def validate(self):
		domains = []
		for line in (self.domains or "").replace(",", "\n").splitlines():
			domain = line.strip().lower().lstrip("@")
			if not domain:
				continue
			if not re.fullmatch(r"[a-z0-9.-]+\.[a-z]{2,}", domain):
				frappe.throw(_("{0} is not an email domain.").format(line.strip()))
			if domain in FREE_MAIL:
				frappe.throw(
					_("{0} is a public mail service: every customer using it would join {1}.").format(
						domain, self.name
					)
				)
			other = frappe.db.sql(
				"select name from `tabHelp Organisation` where name != %s and concat('\\n', domains, '\\n') like %s",
				(self.name or "", f"%\n{domain}\n%"),
			)
			if other:
				frappe.throw(_("{0} already belongs to {1}.").format(domain, other[0][0]))
			domains.append(domain)
		self.domains = "\n".join(dict.fromkeys(domains))

	def on_update(self):
		if self.has_value_changed("domains") and self.domains:
			# customers who wrote in before the domain was added join now
			from help_center.utils.customers import organisation_for

			frappe.local.help_center_cache = {}
			for name in frappe.get_all(
				"Help Customer", filters={"organisation": ("is", "not set")}, pluck="name"
			):
				if organisation_for(name) == self.name:
					frappe.db.set_value(
						"Help Customer", name, "organisation", self.name, update_modified=False
					)
