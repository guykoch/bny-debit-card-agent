# Debit Card Agent: Implementation Guide

**BNY Pershing · NetX360** · How to run the agent, see what it did, understand how it is
built, and connect it to BNY's systems. A printable copy is in
[`BNY_Implementation_Guide.pdf`](BNY_Implementation_Guide.pdf).

| What you're receiving | |
|---|---|
| **The code** | This repository: the agent, a mock NetX AI chat page, mock data and 11 test suites |
| **What it does** | 5 debit card actions plus Service Center tickets, always confirmed by the advisor |
| **Status** | Working prototype on mock systems; production needs BNY's APIs, model gateway and logging |
| **Runs on** | Python 3.10 or newer, standard library only (nothing to install) |
| **Prepared by** | NYU Stern Tech Solutions team · December 2026 · version 1.2 |

**Chapters**

1. [The agent on one page](#1-the-agent-on-one-page): what it does and what is AI
2. [Run it on your laptop](#2-run-it-on-your-laptop): a working chat in 10 minutes
3. [Tickets and audit logs](#3-tickets-and-audit-logs): what happened and what is recorded
4. [How it works](#4-how-it-works): one request and the safety steps
5. [Repository map](#5-repository-map): find any file
6. [Where the data lives](#6-where-the-data-lives): tables, files and audit fields
7. [Connecting it to BNY](#7-connecting-it-to-bny): the production plan
8. [Rules, settings and open decisions](#8-rules-settings-and-open-decisions): what must never change
9. [Testing, troubleshooting and go-live](#9-testing-troubleshooting-and-go-live): check it works and is ready

---

## 1. The agent on one page

Advisors type a request in the NetX360 chat in plain English. The agent understands it,
asks for anything missing with buttons and small forms, and shows a review card. Only
after the advisor clicks **Confirm** (or **Send**) does anything happen, and every step
is logged.

| Do it now (acts on the card) | Send a ticket (to the Service Center) |
|---|---|
| Lock the card | Stop a check (BNY form: Stop Payment) |
| Unlock the card | Get check details, and request a copy from there |
| Replace the card | Change an address (Address Update) |
| Report it lost or stolen (several cards at once) | Other request (Misc), e.g. a checkbook |
| Add a travel notice (up to 14 days, 10 places) | Check deposit inquiry (typed only, not in the menu) |

**A ticket only saves a request** for the Service Center team; it changes nothing else.
Anything else (balances, statement questions, PINs) gets a fixed reply pointing to the
usual NetX360 screens.

### What is AI and what is plain code

| Part | Who does it |
|---|---|
| Understanding the sentence: which action, client and card | AI (GPT-5.4), two short calls per message |
| Asking for missing details, the review card, the Confirm click | Plain code |
| Permission, ownership, card state, limits | Plain code (`core/guardrails.py`) |
| The card action or the ticket, and the audit | Plain code, one call, always logged |

> **Three promises the design keeps**
> 1. **Nothing changes without the advisor's click.** The AI can never call the card system directly.
> 2. **The AI never decides permissions.** Those checks are code it cannot reach around.
> 3. **Everything is recorded:** every chat line, and every action, whether done, refused or not permitted.

---

## 2. Run it on your laptop

About 10 minutes. You need **Python 3.10+** and **Git**. An OpenAI key is optional:
without one, a keyword stand-in replaces the AI.

**1. Get the code** (replace the address with the one you received)

```bash
git clone <repository-address>
cd bny-debit-card-agent
```

**2. Add the AI key** (optional, first time only). Put the key after `OPENAI_API_KEY=`
and save. The `.env` file never goes to GitHub.

```bash
cp .env.example .env && open -e .env          # macOS / Linux
copy .env.example .env && notepad .env        # Windows
```

**3. Start the server.** Keep the window open; Ctrl + C stops it. Ready when it prints
`listening on http://localhost:8080`. Data is kept in memory: a restart resets it.

```bash
python3 -m interfaces.a2a_server              # macOS / Linux
py -m interfaces.a2a_server                   # Windows
```

**4. Open http://localhost:8080 and try these**

- "Lock Jane Miller's card" → review card → Confirm → locked
- "Robert Castellano's wallet got stolen this morning" → tick both cards → offer of replacements
- "Stop check 1043 for Jane Miller" → amount filled from records → Send → SR number
- "What can you do?" → fixed reply · **Actions** → menu · **Admin ▾** → switch advisor (ADV-5678 can't see Jane Miller)

Useful variations:

```bash
PORT=8090 python3 -m interfaces.a2a_server    # port 8080 busy
curl localhost:8080 -d '{"advisor_id":"ADV-1234","utterance":"lock Jane Miller card"}'   # as BNY's orchestrator would
```

---

## 3. Tickets and audit logs

| Log | What it holds |
|---|---|
| **Action log** (`audit_actions`) | One row per card action or ticket that reached the checks: **Completed**, **Refused** or **Not permitted**, with client, card, the review-card details and the advisor's words |
| **Chat log** (`audit_chat`) | Every line of every conversation: what the advisor typed or clicked (Typed / Button / Form) and what the chat answered |

| What happened | Chat log | Action log |
|---|---|---|
| Advisor asks "What can you do?" (no action) | ✔ | — |
| Locks a card and clicks Confirm | ✔ | ✔ Completed |
| Opens a review card, then clicks Cancel | ✔ | — nothing attempted |
| Tries an action without permission | ✔ | ✔ Not permitted |
| Asks for a 3-week travel notice (over the limit) | ✔ | ✔ Refused |
| Sends a Stop a check ticket | ✔ | ✔ Completed |
| The greeting shown when the page opens | — shown by the page | — |

### Where to open them

| Where it runs | Tickets | Audit logs |
|---|---|---|
| **Chat page** (any setting) | **Admin ▾** → **Active Tickets**; click a row for all fields and attachments | Not in the page |
| **Laptop** (chapter 2) | `localhost:8080/api/tickets?advisor=ADV-1234` | `localhost:8080/api/audit` · `localhost:8080/api/audit/chat` (add `?conversation=<id>` for one chat) |
| **Hosted demo** (Vercel + Convex) | Convex dashboard → Production → **Data** → `tickets` (files under **Files**) | Same place: `audit_actions`, `audit_chat` |
| **Production** | BNY's Service Center | BNY's Persistent Logging, same field names |

**Tip:** both logs start with **when** (US format, Eastern time), **advisor_id** and
**conversation_id**; filter both by one conversation_id to see a chat and its actions
side by side.

---

## 4. How it works

![One advisor message, from the NetX360 chat to the reply card](img/flow.png)

| Safety step (`core/guardrails.py`) | Question it answers | If no |
|---|---|---|
| 1. Permission | May this advisor do this action for this client? | "Not permitted", logged |
| 2. Ownership & state | Is the card or account the client's, and in a state that allows it? | Clear message, logged |
| 3. Confirmation | Did the advisor click Confirm / Send? | Nothing happens |
| 4. Action | One card-system call, or one ticket saved | Error shown |
| 5. Audit | Always, including refusals | — |

Also enforced: card-state rules (`core/handlers.py`) and per-advisor volume limits. The
chat keeps context between messages (`interfaces/threads.py`), so "ok, stop that payment
then" or "also Italy" work; it never silently reuses a client or value from an earlier
request.

---

## 5. Repository map

![The layers. Only the green dashed files change to go live](img/layers.png)

| Key file | Why you'd open it |
|---|---|
| `interfaces/a2a_server.py` | Every endpoint; match BNY's A2A message format in `handle()` |
| `interfaces/llm_runtime.py` | The conversation: routing, question cards, follow-ups |
| `interfaces/llm_client.py` | The one place that calls the model; point it to BNY's gateway |
| `core/guardrails.py` | The five safety steps: review, never loosen |
| `core/tickets.py`, `tickets/*.json` | Service Center forms and field names |
| `core/audit.py` | The two logs and their field names |
| `integrations/ports.py` → `integrations/bny/` | The contracts, and the template for BNY's real systems |
| `config/settings.py` | Mock or live, limits, model, storage |
| `demo_tools/`, `web/`, `app.py`, `convex-demo-db/` | Demo only: not needed in production |

Deeper notes are in this folder: [`ARCHITECTURE.md`](ARCHITECTURE.md),
[`INTEGRATION.md`](INTEGRATION.md), [`HOW-IT-FITS-TOGETHER.md`](HOW-IT-FITS-TOGETHER.md),
and [`DEPLOY.md`](DEPLOY.md) for the hosted demo. Development notes and the fix log are
in [`history/`](history/).

---

## 6. Where the data lives

![The same data in each setting](img/data.png)

| Mock data (`integrations/mock/data/`, edit in Excel) | Holds |
|---|---|
| `clients` · `advisors` · `entitlements` | 20 clients, 3 advisors (ADV-1234, ADV-5678, ADV-9012), who may do what |
| `cards` · `addresses` | 21 cards and their statuses; profile addresses (replacements go only to these, US only) |
| `accounts` · `checks` · `incoming_checks` | Accounts, checks written (outstanding / posted / stopped), checks received at the desks |

All names and numbers are invented.

| Audit field | Example |
|---|---|
| when · advisor_id · conversation_id | 12/08/2026 11:30:30 AM ET · ADV-1234 · t1 (both logs) |
| action_name · result | Lock card · Completed / Refused / Not permitted |
| client · card · details | Jane Miller (C-88210) · ...4417 · what the review card showed |
| message · advisor_request | What the advisor saw · the advisor's own words |
| speaker · input · card (chat log) | Advisor / NetX AI · Typed / Button / Form · card shown |

Every record (a ticket, an audit row) is a JSON-style document. On a laptop they are kept
in memory; on the hosted demo, one document per row in Convex; in production they go to
BNY's systems with the same fields.

---

## 7. Connecting it to BNY

Everything BNY-specific sits in a few places. Do the steps in order and run the tests
(chapter 9) after each.

| # | Step | What to do |
|---|---|---|
| 1 | Agree on behavior | Run it (chapter 2), walk the demo script, settle the open decisions (chapter 8) |
| 2 | Connect BNY's model | Same API as OpenAI's Chat Completions: set `OPENAI_BASE_URL` and the credential. Otherwise rewrite only `interfaces/llm_client.py` (needs tool calling + JSON answers) |
| 3 | Connect BNY's systems | Fill in `integrations/bny/services.py` following `integrations/ports.py`, set `DCA_MODE=bny`. **Note:** the `bny` branch of `build_services()` in `config/settings.py` passes only cards, clients and entitlements today; **add the ticket, check, advisor and file services there** or tickets won't work |
| 4 | Audit → Persistent Logging | Register writers with `audit.add_sink()` and `audit.add_chat_sink()` (as `a2a_server.py` does for Convex). Keep the field names |
| 5 | Tickets → Service Center | Implement `ServiceCenter.submit()`; fields use the names in `tickets/*.json`; keep the one-ticket-per-draft check |
| 6 | Orchestrator and chat | Match the A2A envelope in `handle()`; render `card` or use the text `message`; take advisor name and Call Back # from NetX360 |
| 7 | Remove demo pieces | Delete `demo_tools/`, `web/demo-tools.js`; leave `DEMO_MODE` / `DEMO_PASSCODE` unset |
| 8 | Test and go live | Repeat the demo script in a BNY test environment; compliance reviews a day of audit rows; chapter 9 checklist |

More detail: [`INTEGRATION.md`](INTEGRATION.md).

### The message format (`POST /` or `/api/chat`)

```json
IN   {"advisor_id": "ADV-1234", "utterance": "lock Jane Miller card",
      "client_id": "C-88210", "conversation_id": "abc-123"}
OUT  {"status": "awaiting_confirmation", "message": "Lock debit card ...",
      "card": {"kind": "confirm", ...}}
```

`advisor_id` must come from the signed-in session, never the text; `client_id` and
`conversation_id` are optional. `status` is ok, awaiting_confirmation, needs_input or
error; `message` is always plain text. Button clicks come back as `utterance` values
(e.g. `confirm`).

---

## 8. Rules, settings and open decisions

> **Never change these**
> - `CONFIRM_REQUIRED_FOR_WRITES` stays True; no path may let the AI act without the review card.
> - The advisor's identity comes only from the session, never from the message text.
> - Keys live only in `.env` (git-ignored) or a secret store, never in code, chats, tickets or GitHub.
> - Refusals are audited like completed actions.

| Setting | Default | What it does |
|---|---|---|
| `OPENAI_API_KEY` / `OPENAI_BASE_URL` / `DCA_MODEL` | — / OpenAI / gpt-5.4 | Model key, gateway and name |
| `DCA_MODE` | mock | `bny` = BNY's real systems |
| `DCA_STORE` / `CONVEX_URL` | auto | memory on a laptop, Convex for the hosted demo |
| `DEMO_MODE` / `DEMO_PASSCODE` | unset | Hosted demo only; leave unset in production |
| `MAX_TRAVEL_DAYS` / `VOLUME_LIMITS` | 14 / e.g. 5 per 10 min | Travel limit; per-advisor volume brake |

### Open decisions for BNY

| Question | Today | Setting / file |
|---|---|---|
| Permissions per action, or all-or-nothing per client? | Per action | `PERMISSION_MODEL` |
| Is the orchestrator's check at client or action level? | We also check per action | `TRUST_UPSTREAM_ENTITLEMENT` |
| What may a not-yet-activated card allow? | Lock, replace | `PENDING_CARD_ACTIONS` |
| Volume limits per advisor | Team defaults | `VOLUME_LIMITS` |
| Second request for the same check: warn or block? | Warn | `llm_runtime.py` |
| PO boxes; real lockbox list; Misc IBD / Office / IP # | Allowed / invented / optional | settings, `tickets/*.json` |
| Advisor's Call Back # from the NetX360 profile? | From `advisors.csv` | Chapter 7, step 6 |

---

## 9. Testing, troubleshooting and go-live

Run from the repository folder; no key needed:

```bash
for t in tests/test_*.py; do python3 $t; done     # all 11 suites
python3 -m tests.test_guardrails                    # one suite
python3 -m demo.run_demo                            # a scripted conversation
```

Each suite ends with `N passed, 0 failed`. They cover the safety steps, routing, tickets,
follow-ups, both audit logs and every fix from live testing
([`history/FIXES.md`](history/FIXES.md)). For a guided live run, use the demo script
spreadsheet (shared separately: 30 steps, two examples per action).

| Problem | Fix |
|---|---|
| `Address already in use` | Start on another port: `PORT=8090` |
| Says keyword stand-in, not GPT-5.4 | Check `.env` is in the repo folder with `OPENAI_API_KEY=sk-...` |
| Audit or ticket pages show `[]` | Nothing happened yet in this run; act in the chat, then refresh |
| Everything reset | Laptop data is in memory; a restart resets it by design |
| Hosted `/api/...` says "Passcode required" | Use the Convex dashboard instead |
| A test fails after editing a CSV | Some rows are used by tests: see `integrations/mock/data/README.md` |

### Go-live checklist

- [ ] All 11 test suites pass on the final build
- [ ] Model calls go to BNY's approved gateway
- [ ] `DCA_MODE=bny` with every service implemented, including tickets and checks
- [ ] Audit rows reach Persistent Logging with the documented fields; compliance reviewed a sample
- [ ] Tickets reach the Service Center; a double click saves one ticket
- [ ] `advisor_id` only from the session; `CONFIRM_REQUIRED_FOR_WRITES = True`
- [ ] Open decisions answered and set; demo pieces removed; no keys in the repository
- [ ] Demo script repeated in a BNY test environment; support knows where tickets and logs are
