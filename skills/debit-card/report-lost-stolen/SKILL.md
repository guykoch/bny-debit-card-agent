---
name: report-lost-stolen
description: Block a card after it is lost or stolen.
tool: report_lost_stolen
lookups: find_client, list_cards
triggers: lost, stolen, wallet, theft, stole, missing card, pickpocket
priority: 90
---

# Report lost or stolen

Blocks the card. Transactions are never flagged.

**Required:** `client_id`, `card_id`, `incident_type` (`lost` or `stolen`)
**Optional:** `last_known_use`

## Rules of its own

- Lost or stolen is asked by the system with buttons. Fill `incident_type` only
  if the advisor clearly said it. Never ask about or flag transactions.
- After this succeeds, the system offers **replace-card** with Yes / No buttons.

## Example

> Advisor: Jane lost her wallet
> → resolve client and card(s): a wallet can hold several cards; tick them all
> → buttons: Lost / Stolen
> → restate → confirm → report_lost_stolen
> → "Would you like me to order a replacement?"
