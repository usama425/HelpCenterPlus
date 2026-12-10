"""The public help centre and the customer portal.

Knowledge base pages are public. A ticket is reached either by its customer (logged in) or with its
secret key (the link in every email), so visitors can follow tickets without an account. Guest
endpoints are rate-limited.
"""

import hmac

import frappe
from frappe import _
from frappe.rate_limiter import rate_limit
from frappe.utils import cint, now_datetime, validate_email_address

from help_center.utils import calculations as calc
from help_center.utils import customers, files, kb
from help_center.utils.settings import get_settings, setting

DONE = ("Resolved", "Closed")


# ---------------------------------------------------------------- knowledge base
def _kb_on() -> None:
	if not cint(setting("kb_enabled", 1)):
		raise frappe.PageDoesNotExistError


def kb_home() -> dict:
	_kb_on()
	categories = frappe.get_all(
		"Help KB Category",
		filters={"is_published": 1, "parent_category": ("is", "not set")},
		fields=["name", "category_name", "route", "icon", "description", "article_count"],
		order_by="sequence asc, category_name asc",
	)
	articles = kb.index()
	for c in categories:
		c.top = sorted(
			(a for a in articles if a["category"] == c.name), key=lambda a: -(a.get("views") or 0)
		)[:4]
	return {
		"categories": categories,
		"featured": [a for a in articles if a.get("is_featured")][:6],
		"popular": sorted(articles, key=lambda a: -(a.get("views") or 0))[:6],
		"settings": get_settings(),
	}


def kb_category(route: str) -> dict:
	_kb_on()
	category = frappe.db.get_value(
		"Help KB Category",
		{"route": route, "is_published": 1},
		["name", "category_name", "route", "icon", "description", "parent_category"],
		as_dict=True,
	)
	if not category:
		raise frappe.DoesNotExistError
	return {
		"category": category,
		"children": frappe.get_all(
			"Help KB Category",
			filters={"parent_category": category.name, "is_published": 1},
			fields=["category_name", "route", "icon", "article_count"],
			order_by="sequence asc",
		),
		"articles": sorted(
			(a for a in kb.index() if a["category"] == category.name),
			key=lambda a: (-(a.get("is_featured") or 0), a["title"]),
		),
		"parent": frappe.db.get_value(
			"Help KB Category", category.parent_category, ["category_name", "route"], as_dict=True
		)
		if category.parent_category
		else None,
	}


def kb_article(route: str) -> dict:
	_kb_on()
	name = frappe.db.get_value("Help KB Article", {"route": route, "status": "Published"}, "name")
	if not name:
		raise frappe.DoesNotExistError
	article = frappe.get_doc("Help KB Article", name)
	category = frappe.db.get_value(
		"Help KB Category", article.category, ["category_name", "route", "is_published"], as_dict=True
	)
	if not category or not category.is_published:
		raise frappe.DoesNotExistError
	kb.record_view(article.name)
	related = [a for a in kb.search(article.title, 6) if a["name"] != article.name][:4]
	return {"article": article, "category": category, "related": related}


@frappe.whitelist(allow_guest=True)
@rate_limit(limit=120, seconds=3600)
def kb_search(q: str) -> list[dict]:
	_kb_on()
	return kb.search(q, 15)


@frappe.whitelist(allow_guest=True)
@rate_limit(limit=120, seconds=3600)
def kb_suggest(subject: str, description: str | None = None) -> list[dict]:
	if not cint(setting("suggest_articles", 1)) or not cint(setting("kb_enabled", 1)):
		return []
	return kb.suggestions(subject, description)


@frappe.whitelist(allow_guest=True, methods=["POST"])
@rate_limit(limit=30, seconds=3600)
def kb_feedback(article: str, helpful, comment: str | None = None, session_key: str | None = None) -> dict:
	_kb_on()
	return kb.record_feedback(article, helpful, comment, session_key or "")


@frappe.whitelist(allow_guest=True, methods=["POST"])
@rate_limit(limit=30, seconds=3600)
def kb_deflect(articles) -> int:
	articles = frappe.parse_json(articles) if isinstance(articles, str) else articles
	return kb.record_deflection(articles or [])


# ---------------------------------------------------------------- tickets
def _ticket(name: str, key: str | None = None):
	"""The ticket, if the visitor is its customer or holds its key."""
	ticket = frappe.get_doc("Help Ticket", name)
	mine = customers.customer_for_user()
	if mine and ticket.customer == mine:
		return ticket
	if key and hmac.compare_digest(str(ticket.access_key or ""), str(key)):
		return ticket
	raise frappe.PermissionError


def my_tickets() -> dict:
	customer = customers.customer_for_user()
	if not customer:
		return {"tickets": [], "customer": None}
	return {
		"customer": customer,
		"tickets": frappe.get_all(
			"Help Ticket",
			filters={"customer": customer},
			fields=["name", "subject", "status", "priority", "creation", "modified", "access_key"],
			order_by="modified desc",
			limit_page_length=200,
		),
	}


def ticket_view(name: str, key: str | None = None) -> dict:
	ticket = _ticket(name, key)
	messages = frappe.get_all(
		"Communication",
		filters={
			"reference_doctype": "Help Ticket",
			"reference_name": ticket.name,
			"communication_type": "Communication",
		},
		fields=["name", "sender", "sender_full_name", "content", "communication_date", "sent_or_received"],
		order_by="communication_date asc",
	)
	return {
		"ticket": ticket,
		"messages": [{**m, "content": frappe.utils.sanitize_html(m.content or "")} for m in messages],
		"key": key if key else None,
		"can_reply": ticket.status != "Closed",
	}


def _channel(kind: str) -> str | None:
	return frappe.db.get_value("Help Channel", {"channel_type": kind, "is_active": 1}, "name")


@frappe.whitelist(allow_guest=True, methods=["POST"])
@rate_limit(limit=10, seconds=3600)
def new_ticket(
	subject: str,
	description: str,
	ticket_type: str | None = None,
	email: str | None = None,
	full_name: str | None = None,
	attachments=None,
	read_articles=None,
) -> dict:
	"""A ticket from the help centre form."""
	customer = customers.customer_for_user()
	if customer:
		email = customer
	else:
		if not cint(setting("allow_guest_tickets", 1)):
			frappe.throw(_("Please log in to contact support."), frappe.PermissionError)
		email = (email or "").strip().lower()
		if not validate_email_address(email):
			frappe.throw(_("Enter a valid email address so we can reply."))
	subject, description = (subject or "").strip()[:140], (description or "").strip()[:20000]
	if not subject or not description:
		frappe.throw(_("Tell us the subject and what happened."))
	if ticket_type and not frappe.db.get_value("Help Ticket Type", ticket_type, "is_active"):
		ticket_type = None
	attachments = frappe.parse_json(attachments) if isinstance(attachments, str) else (attachments or [])
	if len(attachments) > 5:
		frappe.throw(_("Attach at most 5 files."))
	decoded = [(a.get("file_name"), files.decode(a.get("file_name"), a.get("data"))) for a in attachments]
	ticket = frappe.get_doc(
		{
			"doctype": "Help Ticket",
			"subject": subject,
			"description": "<p>" + frappe.utils.escape_html(description).replace("\n", "<br>") + "</p>",
			"raised_by": email,
			"contact_name": (full_name or "").strip()[:140] or None,
			"ticket_type": ticket_type,
			"channel": "Portal",
			"via_channel": _channel("Portal"),
		}
	)
	ticket.flags.ignore_permissions = True
	ticket.insert()
	for file_name, content in decoded:
		files.attach("Help Ticket", ticket.name, file_name, content)
	return {"ticket": ticket.name, "key": ticket.access_key}


@frappe.whitelist(allow_guest=True, methods=["POST"])
@rate_limit(limit=30, seconds=3600)
def reply(ticket: str, message: str, key: str | None = None, attachments=None) -> dict:
	"""The customer's reply: filed as an email received on the ticket, which reopens it."""
	doc = _ticket(ticket, key)
	if doc.status == "Closed":
		frappe.throw(_("This ticket is closed. Please open a new one."))
	message = (message or "").strip()[:20000]
	if not message:
		frappe.throw(_("Write your reply."))
	attachments = frappe.parse_json(attachments) if isinstance(attachments, str) else (attachments or [])
	decoded = [(a.get("file_name"), files.decode(a.get("file_name"), a.get("data"))) for a in attachments[:5]]
	comm = frappe.get_doc(
		{
			"doctype": "Communication",
			"communication_type": "Communication",
			"communication_medium": "Email",
			"sent_or_received": "Received",
			"subject": f"Re: [#{doc.name}] {doc.subject}",
			"content": "<p>" + frappe.utils.escape_html(message).replace("\n", "<br>") + "</p>",
			"sender": doc.raised_by,
			"sender_full_name": doc.contact_name,
			"reference_doctype": "Help Ticket",
			"reference_name": doc.name,
			"communication_date": now_datetime(),
			"status": "Linked",
		}
	)
	comm.insert(ignore_permissions=True)
	for file_name, content in decoded:
		files.attach("Communication", comm.name, file_name, content)
	return {"status": frappe.db.get_value("Help Ticket", doc.name, "status")}


@frappe.whitelist(allow_guest=True, methods=["POST"])
@rate_limit(limit=30, seconds=3600)
def mark_solved(ticket: str, key: str | None = None) -> str:
	doc = _ticket(ticket, key)
	if doc.status in DONE:
		return doc.status
	doc.status = "Resolved"
	doc.resolution_notes = doc.resolution_notes or _("The customer marked it solved.")
	doc.flags.ignore_permissions = True
	doc.save()
	return doc.status


def ticket_types() -> list[dict]:
	return frappe.get_all(
		"Help Ticket Type", filters={"is_active": 1}, fields=["name", "description"], order_by="name asc"
	)


def suggestion_count(subject: str) -> int:
	return len(kb.suggestions(subject))


def plain(text) -> str:
	return calc.strip_html(text)
