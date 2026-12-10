# Copyright (c) 2026, Usama Abdullah and contributors
# For license information, please see license.txt

from frappe.model.document import Document


class HelpKBFeedback(Document):
	"""A reader's "was this helpful?" vote, made from the help pages."""
