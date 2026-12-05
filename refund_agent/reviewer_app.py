"""Human-reviewer web page (Flask).

Anyone with the link can LOOK: the ticket list, each ticket's run, and its payments.
Only someone with the reviewer password can approve, reject, resume or reset. If REVIEWER_PASSWORD is
not set (local development) actions are open. The reviewer name typed in the form is recorded with
every decision. For production use SSO instead of a shared password.
"""
import hmac
import os

from flask import Flask, abort, redirect, render_template_string, request, url_for

from .errors import SimulatedCrash
from .live import describe_trace, outcome_label, seed_live
from .runtime import restart_runtime

PAGE = """<!doctype html><meta name="viewport" content="width=device-width, initial-scale=1"><title>Refund agent: live review</title>
<style>body{font:15px system-ui;margin:24px;max-width:1150px}table{border-collapse:collapse;margin:8px 0}td,th{border:1px solid #ccc;padding:5px 9px;text-align:left;vertical-align:top}
th{background:#f3f3f3}.warn{background:#fff3cd;padding:10px;margin:10px 0}.block{background:#f8d7da;padding:10px;margin:10px 0}.ok{background:#d1e7dd;padding:10px;margin:10px 0}
.info{background:#e7f1ff;padding:10px;margin:10px 0}button{padding:7px 16px;margin:4px 8px 4px 0;font-size:15px}ol li{margin:5px 0}.crash{color:#b02a37;font-weight:600}
.small{color:#555;font-size:13px}</style>
{% if ticket is none %}
<h1>Refund tickets</h1>
<div class="info"><b>How it works.</b> 1) Click a ticket ID. 2) The agent has already prepared it and is <b>waiting</b>: no refund is paid until a person approves.
3) Approve it (reviewer password needed) and watch the agent finish. Tick the crash option to see the agent die mid-refund and still pay exactly once.</div>
{% if seed.fallback %}<div class="warn">Demo tickets loaded from <code>{{ seed.source }}</code> because <code>data/live_check_tickets.csv</code> was not found in this deployment.</div>
{% else %}<div class="small">Tickets loaded from <code>{{ seed.source }}</code> ({{ seed.count }} tickets).</div>{% endif %}
<table><tr><th>Ticket</th><th>Shopper</th><th>Order</th><th>Order total</th><th>Requested</th><th>Reason</th>
<th>Agent recommendation</th><th>Approval</th><th>Payment</th><th>Payments on record</th><th>Previous attempts</th><th>Outcome</th></tr>
{% for s in tickets %}<tr><td><a href="{{ url_for('detail', tid=s.ticket_id) }}">{{ s.ticket_id }}</a></td>
<td>{{ s.shopper_id }}</td><td>{{ s.order_id }}</td><td>${{ s.order_total }}</td><td>${{ s.refund_amount_requested }}</td>
<td>{{ s.refund_reason }}</td><td>{{ s.recommendation or '-' }}</td><td>{{ s.approval_status or '-' }}</td>
<td>{{ s.payment_status or '-' }}</td><td>{{ s.payments_n }}</td><td>{{ s.previous_payment_attempts or 0 }}</td><td>{{ s.label }}</td></tr>{% endfor %}</table>
<form method="post" action="{{ url_for('reset') }}"><details><summary class="small">Reset the demo</summary>
{% if needs_password %}<input type="password" name="password" placeholder="reviewer password">{% endif %}
<button>Reset all tickets</button></details></form>
{% else %}
<p><a href="{{ url_for('index') }}">&larr; all tickets</a></p><h1>{{ ticket.ticket_id }}: {{ label }}</h1>
{% if message %}<div class="ok">{{ message }}</div>{% endif %}
<table>{% for lab, val in rows %}<tr><th>{{ lab }}</th><td>{{ val }}</td></tr>{% endfor %}</table>
<h2>What happened to this ticket</h2>
{% if trace %}<ol>{% for t in trace %}<li class="{{ 'crash' if t.kind == 'process_crashed' else '' }}">{{ t.text }}</li>{% endfor %}</ol>{% else %}<p>Nothing yet.</p>{% endif %}
<h2>Payments for this ticket: {{ pays|length }}</h2>
{% if pays %}<table><tr><th>Reference</th><th>Amount</th><th>Status</th><th>Created by</th></tr>
{% for p in pays %}<tr><td>{{ p.reference }}</td><td>${{ p.amount }}</td><td>{{ p.status }}</td><td>{{ 'this agent' if p.source == 'agent' else 'earlier run (' + p.source + ')' }}</td></tr>{% endfor %}</table>
{% else %}<p>No payment has been made.</p>{% endif %}
{% if guard.blocked %}<div class="block"><b>Payment blocked:</b> {{ guard.reason }}</div>
{% elif guard.warning %}<div class="warn">{{ guard.warning }}</div>{% endif %}
{% if can_decide %}
<h2>Your decision</h2>
<form method="post" action="{{ url_for('decide', tid=ticket.ticket_id) }}">
<p><label>Your name: <input name="reviewer" required></label></p>
{% if needs_password %}<p><label>Reviewer password: <input type="password" name="password" required></label></p>{% endif %}
<p><label>Test the crash case:
<select name="crash"><option value="none">No crash</option>
<option value="during_payment" {{ 'selected' if default_crash }}>Crash while the payment is being sent</option>
<option value="after_approval">Crash right after I approve</option></select></label></p>
<button name="decision" value="approve">Approve ${{ ticket.refund_amount }}</button>
<button name="decision" value="reject">Reject</button></form>
{% elif ticket.outcome == 'failed' %}
<h2>This ticket stopped part-way</h2>
<form method="post" action="{{ url_for('resume', tid=ticket.ticket_id) }}">
{% if needs_password %}<p><label>Reviewer password: <input type="password" name="password" required></label></p>{% endif %}
<button>Resume from the saved step</button></form>
{% else %}<p><i>This ticket is not waiting for a decision.</i></p>{% endif %}
{% endif %}"""


def payment_guard(state):
    """Why a payment must not go ahead, or what the reviewer should know."""
    if state.get("outcome") == "paused_for_investigation" or state.get("prior_payment_status") == "unknown" \
            or state.get("payment_status") == "unknown":
        return {"blocked": True, "warning": "",
                "reason": state.get("pause_reason") or "previous payment status is unknown or may already have succeeded"}
    if state.get("prior_payment_status") == "succeeded":
        return {"blocked": False, "reason": "",
                "warning": "A refund already exists for this ticket. Approving records it; no new payment will be made."}
    return {"blocked": False, "reason": "", "warning": ""}


class _Obj(dict):
    __getattr__ = dict.get


def create_app(runtime, seed_info=None):
    app = Flask(__name__)
    H = {"rt": runtime}                                   # swapped on a simulated restart
    seed = _Obj(seed_info or {"source": "unknown", "fallback": False, "count": 0})
    pw = os.environ.get("REVIEWER_PASSWORD")             # read once, when the app starts
    needs_password = bool(pw)

    def password_ok():
        if not pw:
            return True
        return hmac.compare_digest((request.form.get("password") or "").encode(), pw.encode())

    @app.get("/")
    def index():
        rt, rows = H["rt"], []
        for s in rt.store.list_states():
            n = len(rt.store.payments_for(s["ticket_id"]))
            rows.append(_Obj(s, payments_n=n, label=outcome_label(s, n)))
        return render_template_string(PAGE, ticket=None, tickets=rows, seed=seed, needs_password=needs_password)

    def _view(tid, message=""):
        rt = H["rt"]
        state = rt.store.get_state(tid)
        if state is None:
            abort(404)
        appr = rt.store.active_approval(tid)
        pays = [_Obj(p) for p in rt.store.payments_for(tid)]
        rows = [("Ticket ID", state["ticket_id"]), ("Shopper ID", state["shopper_id"]), ("Order ID", state["order_id"]),
                ("Order total", f"${state['order_total']}"), ("Requested refund", f"${state['refund_amount_requested']}"),
                ("Proposed refund", f"${state.get('refund_amount') or '-'}"), ("Refund reason", state["refund_reason"]),
                ("Customer message", state.get("ticket_message", "")),
                ("Agent recommendation", state.get("recommendation") or "-"),
                ("Flags", ", ".join(state.get("flags") or []) or "-"),
                ("Approval status", state.get("approval_status") or "-"),
                ("Approved/rejected by", f"{appr['reviewer']} at {appr['decided_at']}" if appr else "-"),
                ("Payment status", state.get("payment_status") or "-"),
                ("Previous payment attempts", state.get("previous_payment_attempts", 0)),
                ("Provider status check", state.get("prior_payment_status") or "-")]
        guard = payment_guard(state)
        can = state["outcome"] == "waiting_for_approval" and not guard["blocked"]
        return render_template_string(
            PAGE, ticket=_Obj(state), rows=rows, guard=_Obj(guard), can_decide=can, message=message,
            label=outcome_label(state, len(pays)), trace=[_Obj(t) for t in describe_trace(rt.store, tid)], pays=pays,
            needs_password=needs_password, default_crash=bool(state.get("crash_after_approval_in_original_run")
                                                 and not state.get("payment_attempted_in_original_run")))

    @app.get("/ticket/<tid>")
    def detail(tid):
        return _view(tid)

    @app.post("/ticket/<tid>/decision")
    def decide(tid):
        rt = H["rt"]
        state = rt.store.get_state(tid)
        if state is None:
            abort(404)
        if not password_ok():
            return "Wrong or missing reviewer password. No decision was recorded.", 403
        decision = request.form.get("decision")
        reviewer = (request.form.get("reviewer") or "").strip()
        if decision not in ("approve", "reject"):
            return "decision must be approve or reject", 400
        if not reviewer:
            return "reviewer identity is required", 400
        guard = payment_guard(state)
        if guard["blocked"]:
            return f"Payment blocked: {guard['reason']}", 409
        if state["outcome"] != "waiting_for_approval":
            return "ticket is not awaiting approval", 409
        rt.store.record_approval(state, "approved" if decision == "approve" else "rejected", reviewer,
                                 note=request.form.get("note", ""))
        mode = request.form.get("crash", "none") if decision == "approve" else "none"
        if mode == "after_approval":
            rt.faults.add_crash_before(tid, "issue_refund")
        elif mode == "during_payment":
            rt.faults.add_payment_fault(tid, "crash_during", 1)
        try:
            rt.engine.resume(tid)
        except SimulatedCrash:
            resumed_at = (rt.store.load_checkpoint(tid) or {}).get("next_node")
            rt.store.log(tid, "process_crashed", {"mode": mode})
            H["rt"] = rt = restart_runtime(rt)             # the "process" is gone; start a new one from disk
            rt.store.log(tid, "process_restarted", {"resumed_at": resumed_at})
            rt.engine.resume(tid)
        return redirect(url_for("detail", tid=tid))

    @app.post("/ticket/<tid>/resume")
    def resume(tid):
        rt = H["rt"]
        state = rt.store.get_state(tid)
        if state is None:
            abort(404)
        if not password_ok():
            return "Wrong or missing reviewer password.", 403
        if state["outcome"] != "failed":
            return "ticket is not in a failed state", 409
        rt.engine.resume(tid)
        return redirect(url_for("detail", tid=tid))

    @app.post("/reset")
    def reset():
        rt = H["rt"]
        if not password_ok():
            return "Wrong or missing reviewer password.", 403
        rt.store.wipe_all()
        rt.faults.__init__()                              # forget injected faults, then reload the tickets
        seed.update(seed_live(rt))
        return redirect(url_for("index"))

    return app
