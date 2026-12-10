"""
Checks for the third round of live-testing fixes (docs/history/pending_fixes_2.md, P2-01 to
P2-05 = tracker F-47 to F-51). Run:

    python -m tests.test_pending2

CodeOnly never calls a tool (code must drive everything); ScriptedModel replays
tool calls. No network.
"""

from __future__ import annotations

import sys, os
sys.path.insert(0, os.path.join(os.path.dirname(__file__), ".."))
os.environ["DCA_STORE"] = "memory"

import json

from config import settings
from tests.test_fixes import fresh, has_cancel, labels, values
from tests.test_llm_runtime import ScriptedModel, call, route
from tests.test_pending import CodeOnly

RESULTS: dict[str, bool] = {}
PASS, FAIL = [], []


def check(tid, label, condition, detail=""):
    RESULTS[tid] = RESULTS.get(tid, True) and bool(condition)
    (PASS if condition else FAIL).append(f"{tid} {label}")
    print(f"  {'PASS' if condition else 'FAIL'}  {tid}  {label}{(' - ' + detail) if detail else ''}")


def kind(r):
    return (r.card or {}).get("kind")


def run():
    settings.ADDRESS_PROVIDER = "sample"
    trip = "Michael Donnelly is traveling to Japan from November 20 to December 15 2027"

    print("\nP2-01 (F-47)  A named client who can't be found is said on the card")
    _, conv = fresh(CodeOnly(), "ADV-1234")
    r = conv.send(trip)
    check("T-47a", "'No client named Michael Donnelly was found.' above the field",
          kind(r) == "client_input" and r.card.get("notice") == "No client named Michael "
          "Donnelly was found." and has_cancel(r))
    m = ScriptedModel(route("travel-notice"), call("find_client", query="Michael Donnelly"))
    _, conv = fresh(m, "ADV-1234")
    r = conv.send(trip)
    check("T-47a", "same when the AI looked him up (another advisor's client: same words)",
          kind(r) == "client_input" and "Michael Donnelly was found" in r.card.get("notice", ""))
    _, conv = fresh(CodeOnly(), "ADV-9012")
    r = conv.send(trip)
    check("T-47a", "his own advisor: found, then the travel card (over 14 days)",
          kind(r) == "travel_form" and "at most 14" in r.card["message"])
    _, conv = fresh(CodeOnly())
    conv.send("__actions__")
    r = conv.send("lock-card")
    check("T-47b", "no name given: the plain field, no 'not found' line, one heading",
          kind(r) == "client_input" and not r.card.get("notice")
          and r.card["message"] != r.card["title"])

    print("\nP2-02 (F-48)  'she' right after a request: one-tap check for that client")
    _, conv = fresh(CodeOnly(), "ADV-5678")
    conv.send("Claire Beaumont's card was stolen")
    r = conv.send("So she never actually got the card and needs a replacement")
    check("T-48a", "'Is this for Claire Beaumont (...)?' Yes / Another client / Cancel",
          kind(r) == "choice" and r.card["message"].startswith("Is this for Claire Beaumont")
          and labels(r) == ["Yes, Claire Beaumont", "Another client"] and has_cancel(r))
    r = conv.send("Yes, Claire Beaumont")
    check("T-48a", "Yes: the replacement goes on (no US address -> Address Update ticket)",
          labels(r) == ["Send an Address Update ticket"])
    _, conv = fresh(CodeOnly(), "ADV-5678")
    conv.send("Claire Beaumont's card was stolen")
    conv.send("So she never actually got the card and needs a replacement")
    r = conv.send("Another client")
    check("T-48b", "Another client: the empty client field", kind(r) == "client_input")
    _, conv = fresh(CodeOnly())
    conv.send("Lock Jane Miller's card")
    conv.send("cancel")
    conv.send("__actions__")
    r = conv.send("replace-card")
    check("T-48c", "from the Actions menu: no client offered (starts clean)",
          kind(r) == "client_input")

    print("\nP2-03 (F-49)  Apartment line after picking an address (page; server check)")
    from integrations import address_lookup
    _, conv = fresh(CodeOnly())
    conv.send("Jane Miller moved, change her address")
    pid = address_lookup.suggest("1 Bryant Park")["suggestions"][0]["id"]
    r = conv.send("ticket_address:" + json.dumps({"pick": pid, "unit": "Apt 12C", "phone": ""}))
    check("T-49a", "the unit sent with 'Use this address' is on the ticket's review card",
          r.status == "awaiting_confirmation" and "Apt 12C" in json.dumps(r.data["input"]))

    print("\nP2-04 (F-50)  Part of a name: check the client first")
    _, conv = fresh(CodeOnly())
    r = conv.send("Jane needs a new card")
    check("T-50a", "'Is this for Jane Miller (New York, born 1979)?' Yes / Another client",
          kind(r) == "choice" and r.card["message"] == "Is this for Jane Miller (New York, "
          "born 1979)?" and values(r) == ["C-88210", "__another__"])
    r = conv.send("Yes, Jane Miller")
    check("T-50a", "Yes: then the Reason buttons", r.card["title"] == "Reason")
    m = ScriptedModel(route("lock-card"), call("find_client", query="Jane Miller"))
    _, conv = fresh(m)
    r = conv.send("Lock Jane's card")
    check("T-50b", "also when the AI expanded 'Jane' to Jane Miller",
          kind(r) == "choice" and r.card["message"].startswith("Is this for Jane Miller"))
    _, conv = fresh(CodeOnly())
    r = conv.send("Lock Jane Miller's card")
    check("T-50c", "full name written: no extra check", r.status == "awaiting_confirmation")

    print("\nP2-05 (F-51)  An address typed in the message is explained on the address card")
    _, conv = fresh(ScriptedModel(route("address-update")))
    r = conv.send("Change Jane Miller's address to 10 Downing St, London")
    check("T-51a", "outside the US: says so above the field (Address Update ticket)",
          kind(r) == "ticket_address" and r.card.get("notice", "").startswith(
              "10 Downing St, London is outside the US") and not r.card.get("prefill"))
    _, conv = fresh(ScriptedModel(route("address-update")))
    r = conv.send("Change Jane Miller's address to 1100 Congress Ave, Austin")
    check("T-51b", "US address: put in the field to pick from the suggestions",
          kind(r) == "ticket_address" and r.card.get("prefill") == "1100 Congress Ave, Austin"
          and "Pick the address" in r.card.get("info", ""))

    print("\nP2-06 (F-52)  Capitals and small typos in the client's name")
    _, conv = fresh(CodeOnly())
    r = conv.send("LOCK JANE MILLER'S CARD")
    check("T-52a", "any capitalisation of the full name: found, no extra question",
          r.status == "awaiting_confirmation" and r.data["input"]["client_id"] == "C-88210")
    for typed in ("Lock Jnae Millre's card", "lock jane millar card", "Lock Jane Mlller's card"):
        _, conv = fresh(CodeOnly())
        r = conv.send(typed)
        check("T-52b", f"typo '{typed}': 'Did you mean Jane Miller (New York, born 1979)?'",
              kind(r) == "choice" and r.card["title"] == "Did you mean?"
              and r.card["message"] == "Did you mean Jane Miller (New York, born 1979)?"
              and values(r) == ["C-88210", "__another__"] and has_cancel(r))
    r = conv.send("Yes, Jane Miller")
    check("T-52b", "Yes: carries on with Jane Miller", r.status == "awaiting_confirmation"
          and r.data["input"]["client_id"] == "C-88210")
    m = ScriptedModel(route("lock-card"), call("find_client", query="robert castelano"))
    _, conv = fresh(m)
    r = conv.send("lock robert castelano card")
    check("T-52c", "also when the AI looked up the misspelled name",
          r.card["message"].startswith("Did you mean Robert Castellano"))
    m = ScriptedModel(route("replace-card"), call("find_client", query="margaret osei-bonshu"))
    _, conv = fresh(m)
    r = conv.send("replace margaret osei-bonshu's card, it's damaged")
    check("T-52c", "hyphenated name with a typo, lower case",
          r.card["message"] == "Did you mean Margaret Osei-Bonsu (Short Hills, born 1958)?")
    r = conv.send("Yes, Margaret Osei-Bonsu")
    check("T-52c", "Yes: then the permission refusal (no replace permission)",
          r.data.get("code") == "not_entitled")
    _, conv = fresh(CodeOnly())
    r = conv.send("lock margaret osei-bonshu card")
    check("T-52c", "same when code reads the name", r.card["message"].startswith(
        "Did you mean Margaret Osei-Bonsu"))
    _, conv = fresh(CodeOnly())
    r = conv.send("lock sara chen card")
    check("T-52d", "several close names: 'Did you mean one of these?' buttons",
          r.card["title"] == "Did you mean?" and len(values(r)) == 2)
    _, conv = fresh(CodeOnly(), "ADV-5678")
    r = conv.send("Lock Jnae Millre's card")
    check("T-52e", "another advisor's client is never suggested",
          kind(r) == "client_input" and "Jane Miller" not in json.dumps(r.card))
    _, conv = fresh(CodeOnly(), "ADV-5678")
    r = conv.send("Lock Robert Castellanos's card")
    check("T-52e", "and the not-found line repeats what was typed, never the real spelling",
          r.card.get("notice") == "No client named Robert Castellanos was found.")

    print("\nF-76  Typos in places; a follow-up message changes the open travel notice")
    def dest(r):
        return next((f["value"] for f in r.card.get("fields", []) if f["label"] == "Destination"), "")
    _, conv = fresh(CodeOnly())
    r = conv.send("Elena Vasquez is heading to oItaly and Greece with her family from March 18 "
                  "to March 30 2027, can you make sure her card works over there?")
    check("T-76a", "'oItaly' is read as Italy (never dropped), and the card says so",
          r.status == "awaiting_confirmation" and dest(r) == "Italy, Greece"
          and r.card.get("note") == "Read 'oItaly' as Italy.")
    _, conv = fresh(CodeOnly())
    r = conv.send("Elena Vasquez is heading to Greece from March 18 to March 30 2027")
    r = conv.send("going to greece and italy")
    check("T-76b", "follow-up 'greece and italy': Italy added to the open card, no 'Did you mean'",
          r.status == "awaiting_confirmation" and dest(r) == "Greece, Italy"
          and r.card.get("note") == "Updated: added Italy.")
    r = conv.send("she's not going to Greece anymore")
    check("T-76b", "'not going to Greece anymore': Greece removed",
          dest(r) == "Italy" and "removed Greece" in r.card.get("note", ""))
    r = conv.send("Spain instead")
    check("T-76b", "'Spain instead': replaced", dest(r) == "Spain")
    r = conv.send("actually March 20 to March 31 2027")
    check("T-76b", "new dates on the same card",
          r.status == "awaiting_confirmation" and "03/20/2027 to 03/31/2027" in json.dumps(r.card))
    r = conv.send("confirm")
    check("T-76b", "Confirm runs the updated trip", r.status == "ok" and "Spain" in r.message)
    _, conv = fresh(CodeOnly())
    r = conv.send("Elena Vasquez is heading to Greece from March 18 to March 30 2027")
    r = conv.send("lock Jane Miller's card")
    check("T-76c", "another client or another action: a new request, the trip is not touched",
          r.status != "awaiting_confirmation" or "Lock" in r.card.get("title", ""))
    _, conv = fresh(CodeOnly())
    r = conv.send("Elena Vasquez is heading to oItaly and Greece from March 18 to March 30 2027")
    r = conv.send("Elena Vasquez is heading to Greece from March 18 to March 30 2027")
    check("T-76b", "the whole request typed again (client + places + dates): it replaces the trip",
          r.status == "awaiting_confirmation" and dest(r) == "Greece")
    _, conv = fresh(CodeOnly())
    r = conv.send("Add a travel notice for Elena Vasquez")
    r = conv.send("Italy and Grece")
    check("T-76d", "typed while the travel form is open: places go into the form",
          kind(r) == "travel_form" and r.card["destinations"] == ["Italy", "Greece"])
    r = conv.send("March 18 to March 30 2027")
    check("T-76d", "then the dates: the confirmation card",
          r.status == "awaiting_confirmation" and dest(r) == "Italy, Greece")
    from core import places
    check("T-76e", "typos fixed only when clear; ordinary words never become places",
          places.typo_destination("Itlay") == "Italy" and places.typo_destination("Grece") == "Greece"
          and places.typo_destination("while") is None and places.typo_destination("Indian") is None
          and places.typo_destination("Russian") is None)

    print(f"\n{len(PASS)} passed, {len(FAIL)} failed")
    return 1 if FAIL else 0


if __name__ == "__main__":
    sys.exit(run())
