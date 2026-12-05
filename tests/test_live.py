"""The live page: tickets are loaded, each run is explained, crashes still pay exactly once."""
import os
import re
import tempfile
import unittest
from pathlib import Path
from unittest import mock

from refund_agent.config import Settings
from refund_agent.live import FALLBACK_IDS, seed_live
from refund_agent.reviewer_app import create_app
from refund_agent.runtime import build_runtime

ROOT = Path(__file__).resolve().parent.parent
PW = {"REVIEWER_PASSWORD": "rosa-secret"}


def make_client(env=None):
    d = tempfile.mkdtemp(prefix="refund_live_")
    rt = build_runtime(Settings(db_path=os.path.join(d, "live.sqlite")), engine_name="builtin", sleep=lambda s: None)
    cwd = os.getcwd(); os.chdir(ROOT)                     # data/ paths are relative to the project root
    try:
        info = seed_live(rt, path=str(ROOT / "data" / "no_such_live_file.csv"))
    finally:
        os.chdir(cwd)
    with mock.patch.dict(os.environ, env or {}, clear=False):
        app = create_app(rt, info)
    return app, rt


class LiveTable(unittest.TestCase):
    def test_table_has_ticket_rows_without_any_click(self):
        app, rt = make_client()
        html = app.test_client().get("/").get_data(as_text=True)
        for tid in FALLBACK_IDS:
            self.assertIn(f">{tid}</a>", html)
        self.assertNotIn("<td></td>", html)               # no empty cells

    def test_outcome_column_is_filled_and_both_kinds_of_ticket_exist(self):
        app, rt = make_client()
        html = app.test_client().get("/").get_data(as_text=True)
        self.assertIn("Failed at check_order: progress saved, can resume", html)      # failed partway
        self.assertIn("Waiting for a person to approve", html)                         # normal
        self.assertIn("Paused: payment status unknown", html)                          # safely blocked
        labels = re.findall(r"<td>([^<]*)</td></tr>", html)
        self.assertTrue(labels and all(l.strip() for l in labels))

    def test_failed_ticket_can_be_resumed_and_then_waits_for_approval(self):
        app, rt = make_client(PW)
        c = app.test_client()
        self.assertEqual(rt.store.get_state("RT-1008")["outcome"], "failed")
        self.assertEqual(c.post("/ticket/RT-1008/resume", data={"password": "wrong"}).status_code, 403)
        self.assertEqual(c.post("/ticket/RT-1008/resume", data={"password": "rosa-secret"}).status_code, 302)
        self.assertEqual(rt.store.get_state("RT-1008")["outcome"], "waiting_for_approval")


class ApprovalNeedsPassword(unittest.TestCase):
    def test_wrong_password_records_nothing_and_pays_nothing(self):
        app, rt = make_client(PW)
        r = app.test_client().post("/ticket/RT-1001/decision",
                                   data={"decision": "approve", "reviewer": "Rosa", "password": "nope"})
        self.assertEqual(r.status_code, 403)
        self.assertIsNone(rt.store.active_approval("RT-1001"))
        self.assertEqual(rt.store.payments_for("RT-1001"), [])

    def test_anyone_can_view_without_password(self):
        app, rt = make_client(PW)
        c = app.test_client()
        self.assertEqual(c.get("/").status_code, 200)
        self.assertEqual(c.get("/ticket/RT-1001").status_code, 200)


class OneTicketRun(unittest.TestCase):
    def approve(self, c, tid, crash):
        return c.post(f"/ticket/{tid}/decision", data={
            "decision": "approve", "reviewer": "Rosa Martinez", "password": "rosa-secret", "crash": crash})

    def test_normal_approval_pays_once_and_explains_the_run(self):
        app, rt = make_client(PW)
        c = app.test_client()
        self.assertEqual(self.approve(c, "RT-1001", "none").status_code, 302)
        page = c.get("/ticket/RT-1001").get_data(as_text=True)
        self.assertIn("Completed: refunded $64.99 (1 payment on record)", page)
        self.assertIn("Payments for this ticket: 1", page)
        self.assertIn("Rosa Martinez approved the refund", page)
        self.assertIn("Waited", page)                      # the injected 529 and its retry are explained
        self.assertEqual(len(rt.store.payments_for("RT-1001")), 1)

    def test_crash_during_payment_still_pays_exactly_once(self):
        app, rt = make_client(PW)
        c = app.test_client()
        self.approve(c, "RT-1001", "during_payment")
        page = c.get("/ticket/RT-1001").get_data(as_text=True)
        self.assertIn("CRASH: the agent process died while the payment was being sent", page)
        self.assertIn("restarted and resumed from its saved checkpoint", page)
        self.assertIn("No second payment was sent", page)
        self.assertIn("Payments for this ticket: 1", page)
        self.assertIn("Completed: refunded $64.99 (1 payment on record)", page)
        n = app.test_client()                              # new request after the "restart" still works
        self.assertEqual(n.get("/").status_code, 200)
        committed = H_rt(app).store.conn.execute(
            "SELECT COUNT(*) FROM provider_calls WHERE ticket_id='RT-1001' AND result='committed'").fetchone()[0]
        self.assertEqual(committed, 1)

    def test_crash_right_after_approval_still_pays_exactly_once(self):
        app, rt = make_client(PW)
        c = app.test_client()
        self.approve(c, "RT-1001", "after_approval")
        page = c.get("/ticket/RT-1001").get_data(as_text=True)
        self.assertIn("died right after the approval, before any payment", page)
        self.assertIn("Payments for this ticket: 1", page)

    def test_ticket_with_unknown_payment_cannot_be_approved(self):
        app, rt = make_client(PW)
        c = app.test_client()
        page = c.get("/ticket/RT-1010").get_data(as_text=True)
        self.assertIn("Payment blocked", page)
        self.assertNotIn("Approve $", page)
        self.assertEqual(self.approve(c, "RT-1010", "none").status_code, 409)
        self.assertEqual([p for p in rt.store.payments_for("RT-1010") if p["source"] == "agent"], [])   # only the earlier run's record

    def test_reject_pays_nothing(self):
        app, rt = make_client(PW)
        c = app.test_client()
        c.post("/ticket/RT-1001/decision", data={"decision": "reject", "reviewer": "Rosa", "password": "rosa-secret"})
        self.assertEqual(rt.store.payments_for("RT-1001"), [])
        self.assertIn("refund declined, no payment", c.get("/ticket/RT-1001").get_data(as_text=True))


class Reset(unittest.TestCase):
    def test_reset_restores_the_starting_tickets(self):
        app, rt = make_client(PW)
        c = app.test_client()
        c.post("/ticket/RT-1001/decision", data={"decision": "approve", "reviewer": "Rosa", "password": "rosa-secret"})
        self.assertEqual(c.post("/reset", data={"password": "bad"}).status_code, 403)
        self.assertEqual(c.post("/reset", data={"password": "rosa-secret"}).status_code, 302)
        self.assertEqual(H_rt(app).store.payments_for("RT-1001"), [])
        self.assertEqual(H_rt(app).store.get_state("RT-1001")["outcome"], "waiting_for_approval")


def H_rt(app):
    """The app's current runtime (it is replaced after a simulated restart)."""
    return app.view_functions["index"].__closure__ and [c.cell_contents for c in app.view_functions["index"].__closure__
                                                         if isinstance(c.cell_contents, dict) and "rt" in c.cell_contents][0]["rt"]


if __name__ == "__main__":
    unittest.main()
