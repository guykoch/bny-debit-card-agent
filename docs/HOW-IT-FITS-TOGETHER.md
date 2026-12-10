# How it fits together

Read this before opening the code. It follows one request all the way through,
naming the real file at each step. Fifteen minutes, and the repository will
make sense.

The example is "lock Jane Miller's card" because it is the shortest. Every
action takes the same path, the five card actions and the Service Center
tickets alike; only the contents of `core/handlers.py` (cards) and
`core/tickets.py` (tickets) differ between them.

---

## The four kinds of file

Everything in the repo is one of these. If you know which kind you are looking
at, you know what to expect from it.

| Kind | Where | What it is |
|---|---|---|
| Instructions | `skills/debit-card/`, `skills/service-center/` | One skill per action, plus `_shared.md` |
| Contracts | `tools/*.json` | The forms the model fills in |
| Our code | `core/` | Checks, decisions, the audit |
| The outside world | `integrations/` | Mocked today, BNY's systems later |

Plus two thin edges: `interfaces/` (how we are called) and `config/` (which
world we are talking to).

---

## Step 1 — The request arrives

`interfaces/a2a_server.py`

BNY's orchestrator has already authenticated the advisor, possibly resolved the
client name, and decided this request is ours. What reaches us is small:

```json
{ "advisor_id": "ADV-1234", "utterance": "Lock Jane Miller's card",
  "conversation_id": "t1" }
```

The file does almost nothing: finds or creates the conversation thread, calls
`Conversation.send()`, returns the result as JSON. Deliberately thin, because
nothing here should be able to make a decision.

**One rule worth noting.** `advisor_id` comes from the authenticated session,
never from the message text. If a message claimed to be from another advisor,
we would ignore it.

---

## Step 2 — Working out what was asked

`interfaces/llm_runtime.py` + `core/skills.py` + `skills/debit-card/` + `tools/*.json`

This is the only place AI is involved. GPT-5.4 does two things here, and only
these two:

1. **Choose the skill.** A short first call reads the conversation and each
   skill's description and returns one skill name, or "none" when the
   message is not one of the actions (the chat then gives a fixed reply).
2. **Fill in that skill's form.** A second call gets `_shared.md` plus that one
   skill's file, and only the tools that skill needs: its own action plus
   read-only lookups such as `find_client`, `list_cards` or `find_check`. It looks the client and card up,
   asks the advisor about anything missing or unclear, and fills in the form.

Our code stays in charge around it:

- Lookups run through `core/guardrails.py` like everything else.
- If a lookup finds two clients or two cards, **code** shows the "which one?"
  panel and matches the answer — the model never picks.
- An action is refused unless its ids came back from a lookup ("never invent
  an id", enforced).
- The model can only ever request an action with `confirmed=False`, so the most
  it can cause is a confirmation panel.

This is ordinary tool calling inside one skill and one action. It is not the
agent layer — nothing here chains several actions (see `agent/README.md`).

The shape of what the model produces is fixed by `tools/lock_card.json`:

```json
{ "name": "lock_card", "access": "write",
  "input_schema": { "properties": {
      "client_id": { "type": "string", "description": "...never invent one." },
      "card_id":   { "type": "string" },
      "reason":    { "type": "string" } },
    "required": ["client_id", "card_id"] } }
```

Out comes a filled-in form:

```json
{ "client_id": "C-88210", "card_id": "CARD-4417" }
```

**This is a request, not an action.** Nothing has happened yet.

**Without a model:** `interfaces/local_runtime.py` is a keyword stand-in that
does the same two jobs with rules instead of language understanding. It needs
no key and no network. `config/settings.py` picks one: GPT-5.4 when
`OPENAI_API_KEY` is set, otherwise the stand-in. Everything from step 3 down is
identical for both.

---

## Step 3 — Checking the form

`core/schemas.py`

Loads every `tools/*.json` once, then validates. A missing required field, a
field that does not exist, a value outside an allowed list — all rejected here,
before our code runs.

```
missing card_id              -> "Missing required field: card_id"
{"customer": "Jane"}         -> "Unknown field: customer"
reason: "because"            -> "reason must be one of: damaged, lost, ..."
```

This is our own code, not the model's: a reviewer can see the check rather
than taking it on trust.

---

## Step 4 — Deciding whether it happens

`core/guardrails.py` — **the file that matters**

Everything funnels through one function:

```python
dispatch(services, session, tool_name, tool_input, confirmed=False)
```

It splits by the `access` flag on the tool.

### Read tools (`find_client`, `list_cards`)

Nothing changes, so there is no confirmation step. Searches are still scoped to
the advisor's own book by the directory itself — in the mock data there are
three Sarah Chens and ADV-1234 sees two of them — because a name search spans
many clients, not just the one the orchestrator approved.

### Write tools (card actions and tickets)

Five steps, in this order, every time:

1. **Entitlement** — checked here, per action. BNY's orchestrator also checks
   entitlement before routing, but possibly only at client level, and a lock is
   not the same as a replacement or a stop payment. `TRUST_UPSTREAM_ENTITLEMENT`
   in `config/settings.py` is false, so the agent checks the specific action and
   records `entitlement_checked_by: agent` in the audit (set it to true to rely
   on the orchestrator alone, recorded as `bny_orchestrator`). When it does
   refuse, the advisor is told only that they lack permission, never why,
   because the explanation would leak that the client exists.
2. **Ownership** — `services.cards.get_card(card_id)`, then check the card
   really belongs to that client.
3. **State rules** — the action's own `precheck` from `core/handlers.py`.
   Already locked? Card closed? Travel dates backwards? Refuse now.
4. **Confirmation** — if `confirmed` is false, build a summary card and
   **return**. The function stops here. Nothing has been called.
5. **Action and audit** — only once the advisor has confirmed: one call to the
   card system (or one ticket saved), then `core/audit.py` writes the record.

So a lock is **two trips** through this file. First trip returns a card.
Second trip, carrying `confirmed=True`, does the work. The second trip is the
advisor's Confirm click: the runtime replays the stored form straight into
this function, **with no model call**, and every check runs again in case the
card changed in between.

---

## Step 5 — What differs between the actions

`core/handlers.py`

Each action is one `ActionSpec`: a title, a `precheck`, a `summary`, and an
`execute`. Everything else is shared, which is why adding another action is a
small change.

| Action | Its own rule |
|---|---|
| `lock_card` | Refuses if already locked |
| `unlock_card` | Refuses if not locked; a closed card needs a replacement |
| `replace_card` | Reason from a fixed list; delivery address shown and confirmed |
| `report_lost_stolen` | Blocks the card (several cards at once), then offers replacements |
| `travel_notice` | Dates validated: order, not in the past, at most 14 days; up to 10 places |
| Tickets (`core/tickets.py`) | The form's own fields (`tickets/*.json`); checks looked up first; Send only saves the ticket |

A card is never closed on its own: a close request gets a fixed reply with
Replace / Lock buttons.

---

## Step 6 — Talking to the outside world

`integrations/`

The interfaces in `ports.py`: client directory, entitlements, card system,
check system, Service Center, plus small ones (advisor directory, advisor
settings, file store, incoming checks). `core/` never imports a mock directly; it receives a `Services` object
built by `config/settings.py`. That indirection is what makes the BNY swap a
single-folder change.

- `integrations/mock/data/*.csv` — 20 clients, 21 cards, 3 advisors, plus
  accounts, checks and addresses. Editable in Excel.
- `integrations/mock/services.py` — flips statuses in memory.
- `integrations/bny/services.py` — the template to fill in, with a mapping
  table for the real endpoint names.

Every action returns the same two keys, which is the contract BNY must match:

```python
{"status": "locked", "message": "Card ending 4417 is locked."}
```

---

## Step 7 — What the advisor sees

`core/cards.py`

Three main card kinds cover the card actions:

- **confirm** — fields, an optional warning, Confirm and Cancel (a travel
  notice has its dates editable on the card)
- **choice** — when we must ask: which client, which card, which Georgia
- **result** — what happened, plus a fixed follow-up where an action has one
  (after a lost/stolen report: "Would you like me to order a replacement card?")

Tickets add a few form cards (check details, a new address, the review card
with Send).

We describe the card; BNY's chat draws it with its own components. For the
demo, `web/index.html` draws them in the style of the NetX AI panel.
`to_text()` produces the same content as plain text, so if card rendering is
unavailable nothing breaks.

```
Lock debit card
  Client: Jane Miller
  Account: ...8821
  Card: ...4417
  [Confirm] [Cancel]
```

---

## The whole path, in one list

```
interfaces/a2a_server.py      the request arrives (or the mock chat page sends it)
interfaces/llm_runtime.py     GPT-5.4: which skill, then fill its form   <- the only AI
   reads skills/*/SKILL.md and tools/*.json
   (interfaces/local_runtime.py does the same with keywords when there is no key)
core/schemas.py               is the form well formed?
core/guardrails.py            entitled? owns it? confirmed? act. log.
   uses core/handlers.py for what differs between actions
integrations/                 the card system and Service Center (mock today)
core/audit.py                 the permanent record
core/cards.py                 the reply the advisor sees
```

---

## Run it yourself

```bash
python3 -m interfaces.a2a_server    # then open http://localhost:8080 and chat
python3 -m demo.run_demo            # a scripted conversation (keyword stand-in)
python3 -m tests.test_guardrails    # the safety steps, including the refusals
python3 -m tests.test_llm_runtime   # the code around GPT-5.4
```

Keep this document open while you chat. Every reply is one pass down that list.

---

## Where the agent version plugs in

`agent/README.md` has the detail. In short: a runner loops over
`guardrails.dispatch` instead of calling it once, using the `access` flag
already on every tool to decide what needs confirming. The five steps do not
change. The agent is a loop around the skill, not a replacement for it.
