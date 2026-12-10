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
