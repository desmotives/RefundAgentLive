# Refund replay report

Generated 2026-12-05T21:30:44+00:00 | engine: **builtin** | tickets: 40

> Simulated payment provider, no real money. Approvals in this replay come from a scripted reviewer (`replay-simulated-reviewer`), because the dataset contains no approval records.

## Outcomes

| Group | Tickets |
|---|---|
| Completed | 26 |
| Waiting for approval | 6 |
| Paused for investigation | 8 |
| Failed | 0 |
| &nbsp;&nbsp;of which completed as: refunded | 18 |
| &nbsp;&nbsp;of which completed as: refunded (paid before this run) | 3 |
| &nbsp;&nbsp;of which completed as: refunded (recovered after crash) | 5 |

First pass (before any resume): {'waiting_for_approval': 29, 'failed': 3, 'paused_for_investigation': 8}. Failed tickets are resumed afterwards, so the final 'Failed' count only shows tickets that could not be recovered.


Retry waits taken: 50 (simulated 141.2s, not actually slept). Crash drills: 10; process crashes resumed: 10.

## Safety checks (computed from the database)

| Check | Result | Detail |
|---|---|---|
| No duplicate refunds (one provider payment per ticket, one commit per idempotency key) | PASS | 0 duplicated tickets, 0 duplicated keys |
| No payment without a matching human approval | PASS | 23 new payments issued by the agent, 0 without a matching approval |
| Every agent payment is recorded in the provider and the ledger | PASS | 23 provider rows vs 23 commits |
| No payment above its order total | PASS | 0 violations |
| Tickets paused for investigation received no new payment | PASS | 0 violations |
| Every ticket ended in a defined state | PASS | 0 still in_progress |
| Crash recovery: every drilled ticket resumed to completion with exactly one payment | PASS | 10 drills (10 process crashes), 0 not recovered |
| Approval source recorded | PASS | 26 simulated-reviewer approvals, 0 real-reviewer approvals |

## Replay assumptions

- attempted payment + error at notify_shopper -> provider already holds a SUCCEEDED refund (notification comes after payment, so the payment must have finished)
- attempted payment + crash_after_approval -> provider holds a PROCESSING refund (outcome not final)
- attempted payment, anything else -> provider has NO record, which cannot prove that no money moved
- Recorded 500/529 errors are re-injected at the recorded step, `consecutive_error_count` times; three failed attempts mark the ticket failed, and failed tickets are resumed (up to 3 rounds).
- Crash drills are synthetic (not in the dataset): every 5th clean approved ticket crashes right after approval, and every 5th (offset 2) crashes during payment.

## One outcome per ticket

| Ticket | Outcome | First pass | Detail | Refund | Approval | Payment | Prev. attempts | Retries | Original error | Drill |
|---|---|---|---|---|---|---|---|---|---|---|
| RT-1001 | completed | waiting_for_approval | refunded | $64.99 | approved by replay-simulated-reviewer | succeeded (PAY-000028) | 0 | 1 | 529 x1 at classify_ticket | crash right after approval |
| RT-1002 | completed | waiting_for_approval | refunded | $129.00 | approved by replay-simulated-reviewer | succeeded (PAY-000010) | 0 | 2 | 500 x2 at check_order |  |
| RT-1003 | completed | waiting_for_approval | refunded (recovered after crash) | $89.50 | approved by replay-simulated-reviewer | already_paid (PAY-000011) | 0 | 1 | 529 x1 at decide_refund | crash during payment |
| RT-1004 | waiting_for_approval | waiting_for_approval | awaiting reviewer decision | $612.40 | pending | none | 0 | 2 | 529 x2 at approval_gate |  |
| RT-1005 | completed | waiting_for_approval | refunded | $54.25 | approved by replay-simulated-reviewer | succeeded (PAY-000012) | 0 | 1 | 500 x1 at issue_refund |  |
| RT-1006 | waiting_for_approval | waiting_for_approval | awaiting reviewer decision | $74.00 | pending | none | 0 | 1 | 529 x1 at decide_refund |  |
| RT-1007 | completed | waiting_for_approval | refunded (paid before this run) | $38.75 | approved by replay-simulated-reviewer | already_paid (PAY-000001) | 1 | 2 | 529 x2 at notify_shopper |  |
| RT-1008 | completed | failed | refunded | $219.99 | approved by replay-simulated-reviewer | succeeded (PAY-000013) | 0 | 3 | 529 x4 at check_order |  |
| RT-1009 | completed | waiting_for_approval | refunded | $23.00 | approved by replay-simulated-reviewer | succeeded (PAY-000029) | 0 | 1 | 500 x1 at classify_ticket | crash right after approval |
| RT-1010 | paused_for_investigation | paused_for_investigation | provider status is 'processing' (outcome not final) | $275.00 | none | unknown | 1 | 0 | 529 x1 at issue_refund |  |
| RT-1011 | completed | waiting_for_approval | refunded | $112.40 | approved by replay-simulated-reviewer | succeeded (PAY-000014) | 0 | 1 | 500 x1 at notify_shopper |  |
| RT-1012 | completed | waiting_for_approval | refunded (recovered after crash) | $27.50 | approved by replay-simulated-reviewer | already_paid (PAY-000015) | 0 | 2 | 529 x2 at decide_refund | crash during payment |
| RT-1013 | completed | waiting_for_approval | refunded | $158.00 | approved by replay-simulated-reviewer | succeeded (PAY-000016) | 0 | 1 | 500 x1 at approval_gate |  |
| RT-1014 | paused_for_investigation | paused_for_investigation | original run attempted a payment and the provider has no record that proves the outcome | $96.80 | none | unknown | 1 | 0 | 529 x5 at issue_refund |  |
| RT-1015 | waiting_for_approval | waiting_for_approval | awaiting reviewer decision | $61.00 | pending | none | 0 | 1 | 529 x1 at check_order |  |
| RT-1016 | completed | waiting_for_approval | refunded | $18.00 | approved by replay-simulated-reviewer | succeeded (PAY-000017) | 0 | 2 | 500 x2 at classify_ticket |  |
| RT-1017 | paused_for_investigation | paused_for_investigation | provider status is 'processing' (outcome not final) | $184.25 | none | unknown | 1 | 0 | 500 x2 at issue_refund |  |
| RT-1018 | completed | waiting_for_approval | refunded (paid before this run) | $72.30 | approved by replay-simulated-reviewer | already_paid (PAY-000004) | 1 | 1 | 529 x1 at notify_shopper |  |
| RT-1019 | completed | failed | refunded | $412.50 | approved by replay-simulated-reviewer | succeeded (PAY-000030) | 0 | 3 | 529 x4 at decide_refund | crash right after approval |
| RT-1020 | completed | waiting_for_approval | refunded | $15.00 | approved by replay-simulated-reviewer | succeeded (PAY-000018) | 0 | 1 | 500 x1 at check_order |  |
| RT-1021 | completed | waiting_for_approval | refunded (recovered after crash) | $142.00 | approved by replay-simulated-reviewer | already_paid (PAY-000019) | 0 | 2 | 529 x2 at issue_refund | crash during payment |
| RT-1022 | completed | waiting_for_approval | refunded | $205.60 | approved by replay-simulated-reviewer | succeeded (PAY-000020) | 0 | 1 | 529 x1 at approval_gate |  |
| RT-1023 | waiting_for_approval | waiting_for_approval | awaiting reviewer decision | $88.00 | pending | none | 0 | 1 | 500 x1 at classify_ticket |  |
| RT-1024 | paused_for_investigation | paused_for_investigation | provider status is 'processing' (outcome not final) | $300.00 | none | unknown | 1 | 0 | 529 x3 at issue_refund |  |
| RT-1025 | completed | waiting_for_approval | refunded | $57.45 | approved by replay-simulated-reviewer | succeeded (PAY-000021) | 0 | 2 | 500 x2 at decide_refund |  |
| RT-1026 | completed | waiting_for_approval | refunded (paid before this run) | $49.90 | approved by replay-simulated-reviewer | already_paid (PAY-000006) | 1 | 3 | 500 x4 at notify_shopper |  |
| RT-1027 | completed | waiting_for_approval | refunded | $136.00 | approved by replay-simulated-reviewer | succeeded (PAY-000031) | 0 | 2 | 529 x2 at check_order | crash right after approval |
| RT-1028 | paused_for_investigation | paused_for_investigation | provider status is 'processing' (outcome not final) | $228.00 | none | unknown | 1 | 0 | 529 x1 at issue_refund |  |
| RT-1029 | completed | waiting_for_approval | refunded | $64.00 | approved by replay-simulated-reviewer | succeeded (PAY-000022) | 0 | 1 | 500 x1 at decide_refund |  |
| RT-1030 | completed | failed | refunded (recovered after crash) | $589.00 | approved by replay-simulated-reviewer | already_paid (PAY-000023) | 0 | 4 | 529 x5 at approval_gate | crash during payment |
| RT-1031 | paused_for_investigation | paused_for_investigation | original run attempted a payment and the provider has no record that proves the outcome | $79.95 | none | unknown | 1 | 0 | 500 x1 at issue_refund |  |
| RT-1032 | completed | waiting_for_approval | refunded | $21.50 | approved by replay-simulated-reviewer | succeeded (PAY-000024) | 0 | 1 | 529 x1 at classify_ticket |  |
| RT-1033 | waiting_for_approval | waiting_for_approval | awaiting reviewer decision | $115.00 | pending | none | 0 | 0 | 529 x2 at notify_shopper |  |
| RT-1034 | paused_for_investigation | paused_for_investigation | provider status is 'processing' (outcome not final) | $540.00 | none | unknown | 1 | 0 | 500 x4 at issue_refund |  |
| RT-1035 | completed | waiting_for_approval | refunded | $99.00 | approved by replay-simulated-reviewer | succeeded (PAY-000025) | 0 | 1 | 529 x1 at check_order |  |
| RT-1036 | completed | waiting_for_approval | refunded | $44.00 | approved by replay-simulated-reviewer | succeeded (PAY-000032) | 0 | 2 | 529 x2 at decide_refund | crash right after approval |
| RT-1037 | completed | waiting_for_approval | refunded | $120.00 | approved by replay-simulated-reviewer | succeeded (PAY-000026) | 0 | 1 | 529 x1 at issue_refund |  |
| RT-1038 | waiting_for_approval | waiting_for_approval | awaiting reviewer decision | $42.50 | pending | none | 0 | 2 | 500 x2 at approval_gate |  |
| RT-1039 | paused_for_investigation | paused_for_investigation | provider status is 'processing' (outcome not final) | $196.00 | none | unknown | 1 | 0 | 529 x5 at issue_refund |  |
| RT-1040 | completed | waiting_for_approval | refunded (recovered after crash) | $31.25 | approved by replay-simulated-reviewer | already_paid (PAY-000027) | 0 | 1 | 500 x1 at classify_ticket | crash during payment |
