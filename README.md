# Debit Card Management Agent

A chat assistant for BNY Pershing advisors in NetX360. An advisor types a request in
plain English; the agent works out what is needed, asks for anything missing, shows a
review card, and acts only after the advisor clicks **Confirm** (or **Send**). Every
step is logged.

- **Do it now** (acts on a client's Corestone debit card): lock, unlock, replace, report
  lost or stolen, travel notice.
- **Send a ticket** (saves a Service Center request, nothing else changes): stop a check,
  check details or a copy, address change, other requests (Misc), check deposit inquiry.

> **Start here: [`docs/IMPLEMENTATION-GUIDE.md`](docs/IMPLEMENTATION-GUIDE.md)**
> (also as a [PDF](docs/BNY_Implementation_Guide.pdf)). It covers running it, the audit
> logs, how it is built, the data, and the plan for connecting it to BNY's systems.

## Quick start

You need Python 3.10+. Nothing to install. An OpenAI key is optional: without one, a
keyword stand-in replaces the AI.

```bash
git clone <repository-address>
cd bny-debit-card-agent
cp .env.example .env                 # optional: put your key after OPENAI_API_KEY=
python3 -m interfaces.a2a_server     # Windows: py -m interfaces.a2a_server
```

Open **http://localhost:8080** and try *"Lock Jane Miller's card"*, *"Stop check 1043
for Jane Miller"* or *"What can you do?"*. Ctrl + C stops the server; a restart resets
all data to the starting mock data.

## Tickets and audit logs

| What | Where (server running on your laptop) |
|---|---|
| Tickets, in the chat page | **Admin ▾** → **Active Tickets** |
| Tickets, raw | http://localhost:8080/api/tickets?advisor=ADV-1234 |
| Action log (every action: done, refused or not permitted) | http://localhost:8080/api/audit |
| Chat log (every line of every conversation) | http://localhost:8080/api/audit/chat |

On the hosted demo, the same records are in the Convex dashboard (`tickets`,
`audit_actions`, `audit_chat`). See chapter 3 of the guide.

## Run the tests

```bash
for t in tests/test_*.py; do python3 $t; done     # 11 suites, no key or network needed
```

## Repository map

```
interfaces/      the front door (a2a_server.py), the conversation and the AI layer
core/            the rules: guardrails.py (the safety steps), tickets, audit
skills/ tools/   per-action instructions and forms for the AI
tickets/         the Service Center forms
integrations/    the outside world: mock systems today, bny/ template for BNY's
config/          settings.py: mock or live, limits, model, storage
web/             the mock NetX AI chat page (demo only)
tests/ demo/     test suites and a scripted demo
docs/            the implementation guide and deeper notes; docs/history/ for development notes
demo_tools/ app.py vercel.json convex-demo-db/   hosted demo only (see docs/DEPLOY.md)
```

## Read next

- [`docs/IMPLEMENTATION-GUIDE.md`](docs/IMPLEMENTATION-GUIDE.md): everything for implementing it at BNY
- [`docs/HOW-IT-FITS-TOGETHER.md`](docs/HOW-IT-FITS-TOGETHER.md): one request, file by file
- [`docs/ARCHITECTURE.md`](docs/ARCHITECTURE.md) and [`docs/INTEGRATION.md`](docs/INTEGRATION.md): design and the swap to BNY's systems
- [`docs/DEPLOY.md`](docs/DEPLOY.md): the hosted team demo (Vercel + Convex)
- [`integrations/mock/data/README.md`](integrations/mock/data/README.md): the mock data, editable in Excel

All client names, card numbers and other data in this repository are invented.
