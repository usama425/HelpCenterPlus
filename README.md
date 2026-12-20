<div align="center">

<img src="help_center/public/images/helpcenter-logo.svg" width="72" alt="HelpCenter+ logo">

# HelpCenter+

**A multi-channel helpdesk with a knowledge base, on Frappe**

Email-to-Ticket · Portal, API & Phone Channels · Teams & Auto-Assignment · Business-Hours SLAs with Pauses · Escalation · Canned Responses & Macros · CSAT Surveys · Public Knowledge Base with Search & Deflection

![Frappe](https://img.shields.io/badge/Frappe-v14%20%7C%20v15%20%7C%20v16-0089FF?logo=frappe&logoColor=white)
![ERPNext](https://img.shields.io/badge/ERPNext-optional-2F9E44)
![Python](https://img.shields.io/badge/Python-3.10%2B-3776AB?logo=python&logoColor=white)
![License](https://img.shields.io/badge/License-MIT-yellow)

</div>

---

HelpCenter+ turns support mail, a web form, an API and phone calls into one ticket queue. Each ticket is routed to a team and assigned to the next free agent. Two SLA clocks run for each ticket, counted in working hours, and they stop while the ticket waits on the customer. After resolution the customer is asked for a one-click rating. A public knowledge base answers common questions before they become tickets, and it counts the tickets it saved.

It runs on plain Frappe. With ERPNext installed, organisations link to ERPNext Customers and can be imported from them.

## Table of contents

- [Features](#features)
- [How a ticket flows](#how-a-ticket-flows)
- [Modules and DocTypes](#modules-and-doctypes)
- [Installation](#installation)
- [Getting started](#getting-started)
- [Channels](#channels)
- [SLA clocks](#sla-clocks)
- [Knowledge base](#knowledge-base)
- [Customer portal](#customer-portal)
- [Roles and permissions](#roles-and-permissions)
- [Reports and pages](#reports-and-pages)
- [Automation](#automation)
- [API](#api)
- [Running tests](#running-tests)
- [Project structure](#project-structure)
- [Technical highlights](#technical-highlights)
- [Roadmap](#roadmap)
- [License](#license)

## Features

### Tickets
- Customers are made from the sender's email on first contact. They join their organisation by email domain; public mail domains such as gmail.com never count.
- Defaults come from the channel, the ticket type and the settings. VIP customers start at High priority.
- **Routing rules**, tried in order:
  - keywords in the subject or description, the sender's domain, or the channel
  - each sets a team, a ticket type, tags, or a higher priority
- **Auto-assignment** per team:
  - round robin, or the agent with the fewest open tickets
  - agents who are away or at their limit (their own, or the team's) are skipped
  - each assignment becomes a ToDo for the agent
- A ticket that repeats a recent open one from the same customer is **flagged as a likely duplicate** (Jaccard similarity of the cleaned subjects). Duplicates can be **merged**, and their emails move along.
- **Canned responses as macros**: placeholders such as `{{ ticket.contact_name }}` are filled in, then the response can set the status and priority. Placeholders are not Jinja, so agents cannot run code.
- Time logs per ticket.
- The ticket form shows the SLA due time and status, the customer's other tickets, and the rating once it arrives.

### SLAs
- Policies with first-response and resolution targets per priority.
- Working hours per weekday; a day can have several windows, such as a lunch break. Holidays are excluded.
- The policy comes from the organisation, else the team, else the default.
- Clocks pause while the ticket is **Waiting on Customer** or **On Hold**. The paused working minutes push both due dates.
- **At Risk** (by default once 75% of the time is used) and **Breached** warnings go to the agent and the team lead. A breached ticket's priority is raised once.

### Feedback
- A rating request goes out an hour after resolution, with five star links that work without logging in (the ticket's secret key).
- One rating per ticket; answering again changes it. Links expire.
- Ratings of 1 or 2 stars alert the agent and the team lead.
- CSAT % (the share of 4 and 5 stars), the average, and the distribution by team, agent or customer.

### Knowledge base
- Categories (nested, with an emoji), and articles with slugs, a summary, keywords, a featured flag and a last-reviewed date.
- Search ranks the title above keywords, the summary and the body, matches word prefixes, and rewards finding every word.
- "Was this helpful?" votes, one per browser, which can be changed.
- **Deflection**: the contact form suggests articles while the customer types. Reading one and leaving without sending counts a ticket saved for that article.

## How a ticket flows

```
Email / Portal / API / Phone ──► Ticket (customer, organisation, defaults, routing rule, SLA, duplicate check)
        └──► assigned to the team's next agent
Open ──(agent works it)──► In Progress ──(agent replies)──► Waiting on Customer   [clock paused]
Waiting on Customer ──(customer replies)──► Open                                    [clock resumes]
──► Resolved ──(1 h)──► rating request ──(7 days)──► Closed
Closed ──(reply within 14 days)──► reopened · (later) ──► a new ticket linked to the old one
```

## Modules and DocTypes

| Module | DocTypes |
|---|---|
| **Help Setup** | HelpCenter Settings, Help Team (+ Team Member), Help Ticket Type, Help SLA Policy (+ SLA Target, SLA Hours, SLA Holiday), Help Channel, Help Routing Rule |
| **Help Customers** | Help Customer, Help Organisation |
| **Help Tickets** | Help Ticket (+ Ticket Time Log), Help Canned Response, Help CSAT Response |
| **Help Knowledge Base** | Help KB Category, Help KB Article, Help KB Feedback |

That is 19 DocTypes, all prefixed "Help", so they never clash with ERPNext's Issue or the Helpdesk app.

## Installation

Use the branch that matches your bench:

| Branch | Frappe | Python |
|---|---|---|
| [`version-16`](https://github.com/usama425/HelpCenterPlus/tree/version-16) | v16 | 3.14 |
| [`version-15`](https://github.com/usama425/HelpCenterPlus/tree/version-15) | v15 | 3.10 or newer |
| [`version-14`](https://github.com/usama425/HelpCenterPlus/tree/version-14) | v14 | 3.10 or newer |

```bash
cd ~/frappe-bench
bench get-app https://github.com/usama425/HelpCenterPlus --branch version-16   # or version-15 / version-14

bench --site your-site.local install-app help_center
bench --site your-site.local migrate
```

On install, HelpCenter+ adds:
- **Roles**: Help Manager, Help Agent, Help KB Editor and Help Customer (website).
- **A Standard SLA policy** (Mon–Fri 9–17) with these targets:

  | Priority | First response | Resolution |
  |---|---|---|
  | Urgent | 30 min | 4 h |
  | High | 1 h | 8 h |
  | Medium | 4 h | 24 h |
  | Low | 8 h | 48 h |

- **A Support team**.
- **Five ticket types**: Question, Problem, Incident, Feature Request and Billing.
- **With ERPNext**: the ERPNext Customer field on Help Organisation.

## Getting started

1. Open **HelpCenter Settings** and set the brand, portal title and support email.
2. Click **Load Demo Data** (Help Manager) for:
   - three agents in three teams, and a Premium SLA for key accounts
   - routing rules, canned responses and a published knowledge base
   - two weeks of tickets: rated, waiting, breached and unassigned
3. Or set up for real:
   - **Help Team**: add your agents and pick round robin or least open.
   - **Help Channel** (Email): choose the Email Account that receives support mail. Its Append To is set to Help Ticket for you.
   - Add **Help Routing Rules**, **Canned Responses** and **KB Articles**.
4. Work from the **Agent Inbox**. Watch the **Support Dashboard**.

## Channels

| Channel | How tickets arrive |
|---|---|
| Email | Frappe's Email Account with Append To = Help Ticket; [threading](#email-threading) below |
| Portal | `/new-ticket`, for logged-in customers or visitors (if allowed), with attachments |
| API | `POST /api/method/help_center.api.create_ticket` with the channel's key |
| Phone / Chat | Agents log them from the desk. A phone ticket counts as answered when it is logged. |

Each channel can set a default team, type and priority, and its own automatic reply.

### Email threading
- A new email opens a ticket. Its body becomes the description.
- Replies file on the same ticket: by Frappe's own threading, or by `[#HT-00042]` in the subject when that fails.
- A customer reply reopens a resolved ticket and resumes a waiting one. If the ticket has been closed longer than the reopen window, the reply starts a new ticket linked to the old one.
- An agent reply stamps the first response and can set the ticket to Waiting on Customer.

## SLA clocks

The logic is pure functions in `help_center/utils/calculations.py`, covered by 31 unit tests.

| Topic | Rule |
|---|---|
| Working time | per-weekday windows, merged where they overlap or touch; holidays excluded; no hours means 24x7 |
| Due date | opened + target working minutes + paused working minutes |
| Paused | working minutes between each pause and its end, or now while still paused |
| Status | Met / Breached (once done), else Breached past due, else Paused, else At Risk past the threshold, else On Track; the ticket shows the worse of its two clocks |
| Escalation | first breach: priority +1 (once), the agent and team lead are told |
| Statistics | linear-interpolated percentiles (median and P90 response times), CSAT % = share of 4–5 stars |

## Knowledge base

| Page | Shows |
|---|---|
| `/help` | search, featured answers and categories with their top articles |
| `/help/<category>` | sub-categories and articles |
| `/help/article/<slug>` | the article, reading time, related articles and helpful votes |

Search weights the title ×5, keywords ×4, the summary ×2 and the body ×1. A word's hits are capped, so long articles do not win on length. Prefix matches count half, and finding every query word multiplies the score by 1.5.

## Customer portal

| Page | What it does |
|---|---|
| `/new-ticket` | contact form with live article suggestions and attachments |
| `/my-tickets` | the customer's tickets |
| `/my-tickets/<ticket>` | the email thread, replies, "this solved my problem"; visitors open it with the key in their emails |
| `/rate` | the one-click rating page |

## Roles and permissions

| Role | Can |
|---|---|
| Help Manager | everything, including settings, SLA policies, teams and demo data |
| Help Agent | tickets, customers, canned responses; with "Agents See Only Their Teams", only their teams' tickets, their own and unassigned |
| Help KB Editor | the knowledge base |
| Help Customer | the portal: their own tickets |

## Reports and pages

**Desk pages**
- **Agent Inbox**:
  - live views: Mine, Unassigned, My Teams, At Risk / Breached, Waiting on Customer, All Open
  - sorted by priority and next due time
  - one-click **Take**
- **Support Dashboard**:
  - open, unassigned, at-risk and breached counts
  - median and P90 first response, SLA met %, CSAT, deflections
  - a 14-day created/resolved chart, backlog by team, channels, and an agent leaderboard

**Script reports**

| Report | Shows |
|---|---|
| Help Ticket Volume | tickets per day, week or month, split by channel, team, type, priority or organisation |
| Help SLA Compliance | first-response and resolution met %, median and P90 by team, priority, policy or agent |
| Help Backlog Ageing | open tickets by age bucket per team, agent, priority or status |
| Help Agent Performance | new, resolved, open, response and resolution medians, SLA met, reopen rate, CSAT, hours logged |
| Help CSAT Summary | ratings, CSAT %, star distribution and the latest low-rating comment |
| Help KB Effectiveness | views, helpful %, deflections, tickets answered and what needs attention |

**Workspace**: HelpCenter, with 6 number cards, 4 charts and shortcuts. On v16 there is also a Dock with one sidebar per module.

## Automation

| When | Job |
|---|---|
| every 10 minutes | refresh SLA clocks, warn about at-risk and breached tickets, raise breached priorities |
| hourly | rating requests, auto-close resolved tickets |
| 08:00 daily | the managers' digest |

Each ticket runs in its own savepoint. Emails cover:
- the acknowledgement or channel auto-reply
- resolution
- the rating request
- the digest

Every email carries `[#HT-…]` so replies thread back.

## API

```bash
curl -X POST https://your-site/api/method/help_center.api.create_ticket \
  -H "X-Help-Key: <the API channel's key>" \
  -d subject="Disk almost full" -d email="ops@customer.example" \
  -d description="Server db-2 at 95%" -d priority="High"

curl https://your-site/api/method/help_center.api.ticket_status?ticket=HT-00042 -H "X-Help-Key: <key>"
```

## Running tests

```bash
# pure logic: no site needed
python -m unittest help_center.tests.test_calculations

# integration tests on a test site
bench --site test_site set-config allow_tests true
bench --site test_site run-tests --app help_center
```

The integration tests cover:
- customers, organisations, routing, round-robin assignment and duplicates
- the paused clock and reopening
- agent and customer email replies, and follow-ups to old tickets
- merging
- CSAT keys and expiry
- knowledge base search and votes
- customer access and canned-response placeholders
- breach escalation

## Project structure

```
help_center/
├── help_setup/            settings, teams, ticket types, SLA policies, channels, routing rules
├── help_customers/        customers, organisations
├── help_tickets/          tickets, canned responses, CSAT, Agent Inbox and Dashboard pages, reports, workspace
├── help_knowledge_base/   categories, articles, feedback, KB report
├── utils/
│   ├── calculations.py    pure logic: working time, SLA, routing, assignment, search, statistics (unit-tested)
│   ├── tickets.py         new tickets, assignment, status changes, merging
│   ├── sla.py             policies, due dates, pauses, status
│   ├── inbox.py           email threading, reopen and follow-up
│   ├── kb.py              slugs, search index, votes, deflection
│   ├── csat.py            rating requests and answers
│   ├── permissions.py     customer and team-bound agent access
│   └── erpnext.py         optional ERPNext Customer link and import
├── portal.py, www/        help centre and customer portal
├── api.py                 desk endpoints and the API channel
└── tasks.py               scheduled jobs
```

## Technical highlights

- **Working-time arithmetic that survives real calendars**: several windows per day, holidays, pauses, and a round-trip property tested over many durations.
- **Two clocks, one status**: first response and resolution are tracked separately. The ticket shows the worse one, and a met clock stays met.
- **Safe templating**: canned responses use a tiny placeholder renderer with HTML escaping instead of Jinja.
- **Email that threads**: replies are matched by Frappe's threading or by the ticket reference. Stale replies become linked follow-ups instead of reopening history, and HelpCenter+'s own notices are never mistaken for agent replies.
- **Measurable self-service**: deflections are counted with a `sendBeacon` when a visitor reads a suggestion and leaves.
- **Version-aware**: one code base for Frappe v14, v15 and v16. Only the pins and desk links differ per branch, and v16 adds the Dock.

## Roadmap

- [ ] Live chat widget for the website
- [ ] WhatsApp and SMS channels
- [ ] Article versions and translations
- [ ] Sentiment flags on incoming email
- [ ] Customer-facing status page for incidents

## Contributing

Bug reports, ideas and pull requests are welcome. See [CONTRIBUTING.md](CONTRIBUTING.md) for the development setup, code style and how to run the tests, and use the [issue forms](https://github.com/usama425/HelpCenterPlus/issues/new/choose) to report a bug or request a feature.

Security problems should be reported privately as described in [SECURITY.md](SECURITY.md).

## License

MIT. See [license.txt](license.txt).
