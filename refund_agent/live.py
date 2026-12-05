"""Live demo support: load tickets at startup and explain a ticket's run in plain words."""
import os
from pathlib import Path

from .replay import load_tickets, seed_and_inject

LIVE_DEFAULT = "data/live_check_tickets.csv"
FALLBACK_CSV = "data/Refund_Replay_Tickets__November_2026.csv"
# Used ONLY when the live-check file is not present. Chosen to show every kind of run.
FALLBACK_IDS = ["RT-1001", "RT-1005", "RT-1008", "RT-1019", "RT-1004", "RT-1010", "RT-1007", "RT-1009"]


def seed_live(rt, path=None):
    """Load tickets into the agent (idempotent: a ticket that already has state is resumed, not restarted)."""
    path = path or os.environ.get("LIVE_TICKETS_CSV") or LIVE_DEFAULT
    fallback = False
    if not Path(path).exists():
        path, fallback = FALLBACK_CSV, True
    rows = load_tickets(path)
    if fallback:
        rows = [r for r in rows if r["ticket_id"] in FALLBACK_IDS]
        rows.sort(key=lambda r: FALLBACK_IDS.index(r["ticket_id"]))
    seed_and_inject(rt, rows)
    for r in rows:
        rt.engine.start(r)
    return {"source": Path(path).name, "fallback": fallback, "count": len(rows)}


def outcome_label(state, payments_on_record):
    o = state.get("outcome")
    if o == "completed":
        if state.get("payment_status") in ("succeeded", "already_paid"):
            n = payments_on_record
            return f"Completed: refunded ${state.get('payment_amount') or state.get('refund_amount')} ({n} payment{'s' if n != 1 else ''} on record)"
        return "Completed: refund declined, no payment"
    if o == "waiting_for_approval":
        return "Waiting for a person to approve"
    if o == "paused_for_investigation":
        return "Paused: payment status unknown, needs investigation (nothing paid)"
    if o == "failed":
        return f"Failed at {state.get('failed_node')}: progress saved, can resume"
    return "In progress"


def describe_trace(store, ticket_id):
    """The ticket's run as plain sentences, in the order things happened."""
    out = []
    for e in store.events(ticket_id):
        d, k = e["detail"], e["kind"]
        text = None
        if k == "checkpoint":
            node, nxt = d.get("node", ""), d.get("next")
            if node == "__init__":
                text = "Ticket loaded into the agent."
            elif node.endswith(":waiting"):
                text = f"Stopped at {node.split(':')[0]}: waiting for a person to approve. No money has moved."
            elif node.endswith(":failed"):
                text = f"{node.split(':')[0]} failed. Progress is saved, so it can resume from this step."
            else:
                text = f"Finished {node}. Progress saved" + (f"; next step is {nxt}." if nxt and nxt != "__end__" else "; ticket is finished.")
        elif k == "retry":
            text = (f"{d['node']} got HTTP {d['status']} ({d['error_type']}). Waited {d['wait_seconds']} s and tried again "
                    f"(attempt {d['attempt']} failed).")
        elif k == "node_failed":
            text = f"{d['node']}: all {d['attempts']} attempts failed, so the agent stopped there instead of guessing."
        elif k == "approval_recorded":
            word = "approved" if d["decision"] == "approved" else "rejected"
            text = f"{d['reviewer']} {word} the refund ({d['ref']})."
        elif k == "approval_invalidated":
            text = f"An earlier approval was no longer valid ({d['why']}); a new decision is needed."
        elif k == "payment_issued":
            text = f"Payment sent: ${d['amount']}, reference {d['reference']}."
        elif k == "payment_found":
            text = (f"Found payment {d['reference']} already at the provider after the crash. No second payment was sent."
                    if d.get("recovered_after_crash")
                    else f"A refund ({d['reference']}) already existed at the provider. No new payment was sent.")
        elif k == "payment_error":
            text = f"The payment request returned an error (HTTP {d['status']}). The agent checks the provider before doing anything else."
        elif k == "payment_blocked":
            text = f"Payment blocked: {d.get('reason')}."
        elif k == "paused":
            text = f"Paused for investigation: {d.get('reason')}. Nothing was paid."
        elif k == "process_crashed":
            where = {"during_payment": "while the payment was being sent (the money had already gone out)",
                     "after_approval": "right after the approval, before any payment"}.get(d.get("mode"), "")
            text = f"CRASH: the agent process died {where}."
        elif k == "process_restarted":
            text = f"The agent restarted and resumed from its saved checkpoint at {d.get('resumed_at')}."
        if text:
            out.append({"at": e["at"], "text": text, "kind": k})
    return out
