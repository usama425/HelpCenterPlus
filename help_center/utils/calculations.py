"""Pure helpdesk logic.

Business-hours SLA clocks (per-weekday working windows, holidays and pauses), routing rules, agent
assignment, duplicate detection, knowledge base search and snippets, CSAT and response-time statistics,
and canned-response placeholders. Nothing here touches the database, so all of it is unit-tested
directly (tests/test_calculations.py).
"""

import html
import math
import re
from datetime import date, datetime, time, timedelta

WEEKDAYS = ("Monday", "Tuesday", "Wednesday", "Thursday", "Friday", "Saturday", "Sunday")
PRIORITIES = ("Low", "Medium", "High", "Urgent")
STOPWORDS = {
	"a", "an", "and", "are", "as", "at", "be", "but", "by", "can", "do", "does", "for", "from", "have", "how",
	"i", "if", "in", "is", "it", "its", "me", "my", "no", "not", "of", "on", "or", "our", "so", "that", "the",
	"this", "to", "was", "we", "what", "when", "where", "which", "why", "with", "you", "your",
}  # fmt: skip
REPLY_PREFIX = re.compile(r"^\s*((re|fw|fwd|aw|sv|antw)\s*(\[\d+\])?\s*:\s*)+", re.IGNORECASE)


# ---------------------------------------------------------------- times and schedules
def to_minutes(value) -> int:
	"""Minutes after midnight from "HH:MM[:SS]", datetime.time or timedelta (MariaDB TIME)."""
	if isinstance(value, timedelta):
		return int(value.total_seconds() // 60)
	if isinstance(value, time):
		return value.hour * 60 + value.minute
	parts = str(value).strip().split(":")
	return int(parts[0]) * 60 + int(parts[1] if len(parts) > 1 else 0)


def to_datetime(value) -> datetime:
	if isinstance(value, datetime):
		return value
	if isinstance(value, date):
		return datetime.combine(value, time(0))
	text = str(value).strip().replace("T", " ")
	return datetime.fromisoformat(text if len(text) > 10 else text + " 00:00:00")


def make_schedule(rows, holidays=()) -> dict | None:
	"""Working windows per weekday from rows of {weekday, start_time, end_time}; None means 24x7.

	Overlapping or touching windows on a day are merged, so a lunch break is two rows.
	"""
	days: dict[int, list] = {}
	for row in rows or ():
		name = str(row.get("weekday") or "").strip().title()
		if name not in WEEKDAYS:
			continue
		start, end = to_minutes(row.get("start_time")), to_minutes(row.get("end_time"))
		if end <= start:
			raise ValueError(f"{name}: the working window ends before it starts")
		days.setdefault(WEEKDAYS.index(name), []).append((start, end))
	if not days:
		return None
	for windows in days.values():
		windows.sort()
		merged = [list(windows[0])]
		for start, end in windows[1:]:
			if start <= merged[-1][1]:
				merged[-1][1] = max(merged[-1][1], end)
			else:
				merged.append([start, end])
		windows[:] = [tuple(w) for w in merged]
	return {"days": days, "holidays": {to_datetime(h).date() for h in holidays or ()}}


def is_working_day(day: date, schedule: dict | None) -> bool:
	if not schedule:
		return True
	return day.weekday() in schedule["days"] and day not in schedule["holidays"]


def windows_on(day: date, schedule: dict | None) -> list[tuple[datetime, datetime]]:
	midnight = datetime.combine(day, time(0))
	if not schedule:
		return [(midnight, midnight + timedelta(days=1))]
	if not is_working_day(day, schedule):
		return []
	return [
		(midnight + timedelta(minutes=s), midnight + timedelta(minutes=e))
		for s, e in schedule["days"][day.weekday()]
	]


def add_business_minutes(start, minutes: float, schedule: dict | None = None) -> datetime:
	"""`start` plus `minutes` of working time (calendar time when there is no schedule)."""
	current = to_datetime(start)
	remaining = float(minutes or 0)
	if not schedule:
		return current + timedelta(minutes=remaining)
	day = current.date()
	for _guard in range(366 * 5):
		for win_start, win_end in windows_on(day, schedule):
			if current >= win_end:
				continue
			current = max(current, win_start)
			available = (win_end - current).total_seconds() / 60
			if remaining <= available + 1e-9:
				return current + timedelta(minutes=remaining)
			remaining -= available
			current = win_end
		day += timedelta(days=1)
		current = max(current, datetime.combine(day, time(0)))
	raise ValueError("No working time in the next five years: check the working hours")


def business_minutes_between(start, end, schedule: dict | None = None) -> float:
	start, end = to_datetime(start), to_datetime(end)
	if end <= start:
		return 0.0
	if not schedule:
		return (end - start).total_seconds() / 60
	total, day = 0.0, start.date()
	while day <= end.date():
		for win_start, win_end in windows_on(day, schedule):
			low, high = max(win_start, start), min(win_end, end)
			if high > low:
				total += (high - low).total_seconds() / 60
		day += timedelta(days=1)
	return round(total, 2)


# ---------------------------------------------------------------- SLA
def paused_minutes(pauses, schedule: dict | None = None, until=None) -> float:
	"""Working minutes inside pause intervals [(from, to or None while still paused)]."""
	total = 0.0
	for start, end in pauses or ():
		end = end or until
		if start and end:
			total += business_minutes_between(start, end, schedule)
	return round(total, 2)


def due_by(opened_on, target_minutes, schedule: dict | None = None, paused: float = 0) -> datetime | None:
	"""When a target falls due: the clock stops while the ticket is paused."""
	if not target_minutes:
		return None
	return add_business_minutes(opened_on, float(target_minutes) + float(paused or 0), schedule)


def percent_used(opened_on, now, target_minutes, schedule: dict | None = None, paused: float = 0) -> float:
	if not target_minutes:
		return 0.0
	used = max(business_minutes_between(opened_on, now, schedule) - float(paused or 0), 0)
	return round(used * 100 / float(target_minutes), 1)


def sla_status(now, due, done_on=None, is_paused=False, used_percent=0.0, at_risk_percent=75) -> str:
	"""On Track, At Risk, Breached, Paused or Met for one target (first response or resolution)."""
	if not due:
		return "On Track"
	due = to_datetime(due)
	if done_on:
		return "Met" if to_datetime(done_on) <= due else "Breached"
	if to_datetime(now) > due:
		return "Breached"
	if is_paused:
		return "Paused"
	return "At Risk" if used_percent >= float(at_risk_percent or 75) else "On Track"


def worst_status(*statuses) -> str:
	order = ("Breached", "At Risk", "On Track", "Paused", "Met")
	present = [s for s in statuses if s]
	return min(present, key=order.index) if present else "On Track"


def raise_priority(priority: str) -> str:
	i = PRIORITIES.index(priority) if priority in PRIORITIES else 1
	return PRIORITIES[min(i + 1, len(PRIORITIES) - 1)]


# ---------------------------------------------------------------- routing and assignment
def _keywords(text) -> list[str]:
	return [k.strip().lower() for k in re.split(r"[,\n]", str(text or "")) if k.strip()]


def rule_matches(rule: dict, ticket: dict) -> bool:
	"""A rule matches when any of its keywords is found where it looks.

	match_in: "Subject and Description" (default), "Subject", "Sender Domain" or "Channel".
	"""
	keywords = _keywords(rule.get("keywords"))
	if not keywords:
		return False
	where = rule.get("match_in") or "Subject and Description"
	if where == "Sender Domain":
		domain = str(ticket.get("raised_by") or "").rpartition("@")[2].lower()
		return any(domain == k.lstrip("@") or domain.endswith("." + k.lstrip("@")) for k in keywords)
	if where == "Channel":
		return str(ticket.get("channel") or "").lower() in keywords
	text = str(ticket.get("subject") or "")
	if where != "Subject":
		text += " " + strip_html(ticket.get("description"))
	text = " " + re.sub(r"\s+", " ", text.lower()) + " "
	return any(re.search(r"(?<![a-z0-9])" + re.escape(k) + r"(?![a-z0-9])", text) for k in keywords)


def first_rule(rules, ticket: dict) -> dict | None:
	for rule in sorted(rules or (), key=lambda r: (int(r.get("sequence") or 0), r.get("name") or "")):
		if rule.get("is_active", 1) and rule_matches(rule, ticket):
			return rule
	return None


def pick_agent(
	members, method="Round Robin", last_assigned=None, open_counts=None, team_max_open=0
) -> str | None:
	"""The next agent of a team.

	members: [{user, is_available, max_open}] in team order. Agents who are away or at their limit (their
	own max_open, else the team's) are skipped. Round Robin takes the next one after the last assigned;
	Least Open takes the agent with the fewest open tickets (ties go round robin).
	"""
	open_counts = open_counts or {}
	users = [m["user"] for m in members or () if m.get("user")]

	def can_take(m):
		limit = int(m.get("max_open") or team_max_open or 0)
		return m.get("is_available", 1) and (not limit or open_counts.get(m["user"], 0) < limit)

	eligible = [m["user"] for m in members or () if m.get("user") and can_take(m)]
	if not eligible:
		return None
	start = users.index(last_assigned) + 1 if last_assigned in users else 0
	rotation = sorted(eligible, key=lambda u: (users.index(u) - start) % len(users))
	if method == "Least Open":
		return min(rotation, key=lambda u: open_counts.get(u, 0))
	return rotation[0]


# ---------------------------------------------------------------- emails and duplicates
def ticket_reference(subject, prefix="HT-") -> str | None:
	"""HT-00042 from a subject like "Re: [#HT-00042] Printer"."""
	m = re.search(r"\[#?(" + re.escape(prefix) + r"\d+)\]", str(subject or ""), re.IGNORECASE)
	return m.group(1).upper() if m else None


def clean_subject(subject) -> str:
	text = REPLY_PREFIX.sub("", str(subject or ""))
	text = re.sub(r"\[#?[A-Z]+-\d+\]", "", text, flags=re.IGNORECASE)
	return re.sub(r"\s+", " ", text).strip()


def tokens(text) -> list[str]:
	words = re.findall(r"[a-z0-9]+", strip_html(text).lower())
	return [w for w in words if w not in STOPWORDS and len(w) > 1]


def similarity(a, b) -> float:
	"""Jaccard similarity of the word sets of two texts."""
	x, y = set(tokens(a)), set(tokens(b))
	if not x or not y:
		return 0.0
	return round(len(x & y) / len(x | y), 3)


def likely_duplicate(subject, recent_subjects, threshold=0.8) -> int | None:
	"""Index of the first recent subject that is nearly the same, or None."""
	subject = clean_subject(subject)
	for i, other in enumerate(recent_subjects or ()):
		if similarity(subject, clean_subject(other)) >= threshold:
			return i
	return None


# ---------------------------------------------------------------- knowledge base
def strip_html(text) -> str:
	text = re.sub(r"(?is)<(script|style)[^>]*>.*?</\1>", " ", str(text or ""))
	text = re.sub(r"<[^>]+>", " ", text)
	return re.sub(r"\s+", " ", html.unescape(text)).strip()


def search_score(query, article: dict) -> float:
	"""Relevance of an article to a query.

	Title words count 5x, keywords 4x, summary 2x and body 1x (body capped per word so long articles do not
	win on length). A word that only starts a longer word counts half. All query words found adds a bonus.
	"""
	words = tokens(query)
	if not words:
		return 0.0
	fields = (
		(5.0, tokens(article.get("title"))),
		(4.0, tokens(article.get("keywords"))),
		(2.0, tokens(article.get("summary"))),
		(1.0, tokens(article.get("content"))),
	)
	score, found = 0.0, set()
	for word in words:
		for weight, field in fields:
			exact = field.count(word)
			partial = sum(1 for t in field if t != word and t.startswith(word)) if len(word) >= 3 else 0
			hits = min(exact + partial * 0.5, 3.0)
			if hits:
				found.add(word)
				score += weight * (1 + math.log(hits)) if hits >= 1 else weight * hits
	if found == set(words) and len(words) > 1:
		score *= 1.5
	return round(score, 3)


def search(query, articles, limit=10) -> list[dict]:
	scored = [(search_score(query, a), a) for a in articles]
	ranked = sorted((x for x in scored if x[0] > 0), key=lambda x: (-x[0], str(x[1].get("title") or "")))
	return [{**a, "score": s} for s, a in ranked[:limit]]


def snippet(text, query, length=180) -> str:
	"""A plain-text excerpt around the first query word found."""
	plain = strip_html(text)
	words = tokens(query)
	lower = plain.lower()
	pos = min((lower.find(w) for w in words if lower.find(w) >= 0), default=-1)
	if pos < 0 or len(plain) <= length:
		return plain[:length] + ("…" if len(plain) > length else "")
	start = max(pos - length // 3, 0)
	piece = plain[start : start + length]
	return ("…" if start else "") + piece + ("…" if start + length < len(plain) else "")


def reading_minutes(text) -> int:
	return max(1, math.ceil(len(strip_html(text).split()) / 200))


def helpful_percent(yes, no) -> float | None:
	total = int(yes or 0) + int(no or 0)
	return round(int(yes or 0) * 100 / total, 1) if total else None


# ---------------------------------------------------------------- statistics
def percentile(values, p: float) -> float | None:
	"""Linear-interpolated percentile (p from 0 to 100)."""
	data = sorted(float(v) for v in values if v is not None)
	if not data:
		return None
	k = (len(data) - 1) * float(p) / 100
	low, high = math.floor(k), math.ceil(k)
	if low == high:
		return round(data[int(k)], 2)
	return round(data[low] + (data[high] - data[low]) * (k - low), 2)


def csat_stats(ratings) -> dict:
	"""Average rating, CSAT % (share of 4 and 5 stars) and the distribution."""
	values = [int(r) for r in ratings if r]
	distribution = {star: values.count(star) for star in range(1, 6)}
	if not values:
		return {"count": 0, "average": None, "csat": None, "distribution": distribution}
	return {
		"count": len(values),
		"average": round(sum(values) / len(values), 2),
		"csat": round((distribution[4] + distribution[5]) * 100 / len(values), 1),
		"distribution": distribution,
	}


def auto_close_due(resolved_on, days, now) -> bool:
	return bool(resolved_on and days) and to_datetime(now) >= to_datetime(resolved_on) + timedelta(
		days=int(days)
	)


# ---------------------------------------------------------------- canned responses
def render_placeholders(template, context: dict) -> str:
	"""Fill {{ name }} and {{ ticket.field }} placeholders; anything unknown becomes empty.

	Deliberately not Jinja: agents write these, so they get no code execution.
	"""

	def value(match):
		current = context
		for part in match.group(1).split("."):
			if isinstance(current, dict):
				current = current.get(part)
			else:
				current = getattr(current, part, None)
			if current is None:
				return ""
		return html.escape(str(current))

	return re.sub(r"\{\{\s*([a-zA-Z_][a-zA-Z0-9_.]*)\s*\}\}", value, str(template or ""))
