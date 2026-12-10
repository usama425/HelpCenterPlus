"""The knowledge base: slugs, search, views, helpfulness votes and ticket deflection.

Search ranks published articles with calculations.search_score (title, keywords, summary and body, with
prefix matches). The new-ticket form shows the best matches for what the customer typed; when they read
one and then leave without sending the ticket, that article gets a deflection: a ticket it saved.
"""

import re

import frappe
from frappe import _
from frappe.utils import cint

from help_center.utils import calculations as calc
from help_center.utils.settings import request_cache

CACHE_KEY = "help_center_kb_index"


def slugify(text: str) -> str:
	slug = re.sub(r"[^a-z0-9]+", "-", calc.strip_html(text).lower()).strip("-")
	return slug[:80].strip("-") or "article"


def unique_route(doctype: str, route: str, name: str | None) -> str:
	base, n = route, 2
	while frappe.db.exists(doctype, {"route": route, "name": ("!=", name or "")}):
		route = f"{base}-{n}"
		n += 1
	return route


def published_categories() -> set[str]:
	return set(frappe.get_all("Help KB Category", filters={"is_published": 1}, pluck="name"))


def index() -> list[dict]:
	"""Published articles in published categories, cached until an article or category changes."""
	cache = request_cache("kb_index")
	if "rows" in cache:
		return cache["rows"]
	rows = frappe.cache().get_value(CACHE_KEY)
	if rows is None:
		rows = frappe.get_all(
			"Help KB Article",
			filters={"status": "Published", "category": ("in", list(published_categories()) or [""])},
			fields=[
				"name",
				"title",
				"route",
				"category",
				"summary",
				"keywords",
				"content",
				"views",
				"is_featured",
				"helpful_percent",
			],
		)
		for row in rows:
			row["content"] = calc.strip_html(row.get("content"))[:20000]
		frappe.cache().set_value(CACHE_KEY, rows, expires_in_sec=3600)
	cache["rows"] = rows
	return rows


def clear_index() -> None:
	frappe.cache().delete_value(CACHE_KEY)
	request_cache("kb_index").clear()


def search(query: str, limit: int = 10) -> list[dict]:
	query = (query or "").strip()[:200]
	if not query:
		return []
	results = calc.search(query, index(), limit)
	return [
		{
			"name": r["name"],
			"title": r["title"],
			"route": r["route"],
			"category": r["category"],
			"snippet": r.get("summary") or calc.snippet(r["content"], query),
			"score": r["score"],
		}
		for r in results
	]


def suggestions(subject: str, description: str | None = None, limit: int = 3) -> list[dict]:
	"""Articles to show before a ticket is sent; only reasonably strong matches."""
	text = f"{subject or ''} {calc.strip_html(description)[:500]}"
	return [r for r in search(text, limit * 2) if r["score"] >= 5][:limit]


COUNTERS = ("views", "deflections")


def bump(article: str, field: str, by: int = 1) -> None:
	"""Add to a counter in one statement, so concurrent readers do not lose counts."""
	if field not in COUNTERS:
		raise ValueError(field)
	frappe.db.sql(
		f"update `tabHelp KB Article` set `{field}` = coalesce(`{field}`, 0) + %s where name = %s",
		(by, article),
	)


def record_view(article: str) -> None:
	bump(article, "views")


def record_feedback(article: str, helpful, comment: str | None, session_key: str) -> dict:
	if not frappe.db.exists("Help KB Article", {"name": article, "status": "Published"}):
		raise frappe.DoesNotExistError
	session_key = (session_key or "")[:64]
	previous = (
		frappe.db.get_value(
			"Help KB Feedback",
			{"article": article, "session_key": session_key},
			["name", "helpful"],
			as_dict=True,
		)
		if session_key
		else None
	)
	helpful = 1 if cint(helpful) else 0
	if previous:
		frappe.db.set_value(
			"Help KB Feedback", previous.name, {"helpful": helpful, "comment": (comment or "")[:2000] or None}
		)
	else:
		frappe.get_doc(
			{
				"doctype": "Help KB Feedback",
				"article": article,
				"helpful": helpful,
				"comment": (comment or "")[:2000] or None,
				"session_key": session_key,
				"user": frappe.session.user if frappe.session.user != "Guest" else None,
			}
		).insert(ignore_permissions=True)
	refresh_votes(article)
	return {"thanks": _("Thank you for the feedback.")}


def refresh_votes(article: str) -> None:
	yes, no = frappe.db.sql(
		"""select coalesce(sum(helpful = 1), 0), coalesce(sum(helpful = 0), 0)
		from `tabHelp KB Feedback` where article = %s""",
		article,
	)[0]
	frappe.db.set_value(
		"Help KB Article",
		article,
		{"helpful_yes": yes, "helpful_no": no, "helpful_percent": calc.helpful_percent(yes, no) or 0},
		update_modified=False,
	)


def record_deflection(articles: list[str]) -> int:
	"""The visitor read these suggestions and did not send the ticket."""
	names = [
		a
		for a in dict.fromkeys(articles or [])
		if frappe.db.exists("Help KB Article", {"name": a, "status": "Published"})
	][:3]
	for name in names:
		bump(name, "deflections")
	return len(names)


def refresh_category(category: str) -> None:
	if category:
		frappe.db.set_value(
			"Help KB Category",
			category,
			"article_count",
			frappe.db.count("Help KB Article", {"category": category, "status": "Published"}),
			update_modified=False,
		)
