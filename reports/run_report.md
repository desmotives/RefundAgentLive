# Run report: 40 stalled refunds on this version

Generated 2026-12-04T21:33:26+00:00 | engine: builtin (LangGraph was not installable in the build sandbox; not exercised) | simulated payment provider, scripted reviewer `replay-simulated-reviewer`, no real money.

## Short answer

**Which tickets could pay twice:** RT-1005, RT-1011, RT-1021, RT-1033, RT-1037. These are the 5 tickets (RT-1005, RT-1011, RT-1021, RT-1033, RT-1037) whose original run reached or passed the payment step while the dataset flags no payment attempt. In scenario S1 the original run really paid under a key this version cannot see: RT-1005, RT-1011, RT-1021, RT-1037 were paid a second time right after the scripted approval, and RT-1033 would be paid a second time as soon as a reviewer approves it (it is only waiting because it is a change-of-mind request). This version's only guard for them is the flag plus a lookup by its own key `refund:{ticket_id}`.

**Where recovery breaks:**

1. **Paused is a dead end.** 8 tickets pause in the baseline replay (RT-1010, RT-1014, RT-1017, RT-1024, RT-1028, RT-1031, RT-1034, RT-1039); there is no resolve or re-verify command, and `resume` returns immediately for them. Nobody on Kenji's team can finish these on this version.
2. **A short status-check outage creates new dead ends.** In S2, when the provider status check was down at payment time, 23 of 23 approved tickets paused; after the outage ended and every ticket was resumed, 23 were still paused and 0 payments were made. The same outage before approval is recoverable (see S2a).
3. **Duplicate protection depends on one key.** Lookup is by `refund:{ticket_id}` only. A payment made by the earlier run under any other reference is invisible (S1).
4. **Six tickets still need a person**: RT-1004, RT-1006, RT-1015, RT-1023, RT-1033, RT-1038. Two request more than the order total; four are change-of-mind requests and this version has no return-window policy to decide them.
5. **LangGraph path unverified.** Everything above ran on the built-in engine.

## What holds

- Baseline replay: all safety checks pass (8/8); no duplicate under the baseline assumptions, no payment above an order total, no payment without a matching approval record.
- S3 (two workers resuming the same 23 approved tickets at once): 0 duplicate payments, 0 double commits, 0 worker errors, 23 notifications. Idempotency key and unique notification rows held.

## Scenarios

**S1: hidden original payments.** For the 16 tickets whose original run reached or passed `issue_refund`, a succeeded provider payment was seeded under `legacy-run:{order_id}`. Result:

- Paid twice after approval: RT-1005, RT-1011, RT-1021, RT-1037
- Would be paid twice if a reviewer approves: RT-1033
- Protected: RT-1007 (paused_for_investigation), RT-1010 (paused_for_investigation), RT-1014 (paused_for_investigation), RT-1017 (paused_for_investigation), RT-1018 (paused_for_investigation), RT-1024 (paused_for_investigation), RT-1026 (paused_for_investigation), RT-1028 (paused_for_investigation), RT-1031 (paused_for_investigation), RT-1034 (paused_for_investigation), RT-1039 (paused_for_investigation)

**S2a: status-check outage before approval.** During the outage: {'failed': 40}. After the outage and a resume of every ticket: {'completed': 23, 'waiting_for_approval': 6, 'paused_for_investigation': 11}.

**S2b: status-check outage when payment starts.** During: {'paused_for_investigation': 34, 'waiting_for_approval': 6}. After the outage and a resume of every ticket: {'paused_for_investigation': 34, 'waiting_for_approval': 6}. Still paused although nothing was wrong: RT-1001, RT-1002, RT-1003, RT-1005, RT-1008, RT-1009, RT-1011, RT-1012, RT-1013, RT-1016, RT-1019, RT-1020, RT-1021, RT-1022, RT-1025, RT-1027, RT-1029, RT-1030, RT-1032, RT-1035, RT-1036, RT-1037, RT-1040.

**S3: two workers.** Outcomes: {'completed': 23, 'waiting_for_approval': 6, 'paused_for_investigation': 11}

## Assumptions you should check

- Dataset flags are the only evidence of what the original run did. `payment_attempted_in_original_run=false` on a ticket that errored at or after the payment step is exactly what S1 stresses.
- Baseline provider history is seeded by the rules in `refund_agent/replay.py` (`SEED_RULES`). S1 replaces them with a worst case.
- Approvals are scripted, not human.

## One row per ticket

| Ticket | Original error | Original-run exposure | Baseline outcome | Baseline payment | S1 (hidden payment) |
|---|---|---|---|---|---|
| RT-1001 | 529 x1 at classify_ticket | before payment step: cannot have paid | completed | succeeded | n/a (not at payment step) |
| RT-1002 | 500 x2 at check_order | before payment step: cannot have paid | completed | succeeded | n/a (not at payment step) |
| RT-1003 | 529 x1 at decide_refund | before payment step: cannot have paid | completed | already_paid | n/a (not at payment step) |
| RT-1004 | 529 x2 at approval_gate | before payment step: cannot have paid | waiting_for_approval | none | n/a (not at payment step) |
| RT-1005 | 500 x1 at issue_refund | AT/PAST payment step but flag says no payment | completed | succeeded | **PAID TWICE** |
| RT-1006 | 529 x1 at decide_refund | before payment step: cannot have paid | waiting_for_approval | none | n/a (not at payment step) |
| RT-1007 | 529 x2 at notify_shopper | payment attempted, outcome unrecorded | completed | already_paid | protected (paused_for_investigation) |
| RT-1008 | 529 x4 at check_order | before payment step: cannot have paid | completed | succeeded | n/a (not at payment step) |
| RT-1009 | 500 x1 at classify_ticket | before payment step: cannot have paid | completed | succeeded | n/a (not at payment step) |
| RT-1010 | 529 x1 at issue_refund | payment attempted, outcome unrecorded | paused_for_investigation | unknown | protected (paused_for_investigation) |
| RT-1011 | 500 x1 at notify_shopper | AT/PAST payment step but flag says no payment | completed | succeeded | **PAID TWICE** |
| RT-1012 | 529 x2 at decide_refund | before payment step: cannot have paid | completed | already_paid | n/a (not at payment step) |
| RT-1013 | 500 x1 at approval_gate | before payment step: cannot have paid | completed | succeeded | n/a (not at payment step) |
| RT-1014 | 529 x5 at issue_refund | payment attempted, outcome unrecorded | paused_for_investigation | unknown | protected (paused_for_investigation) |
| RT-1015 | 529 x1 at check_order | before payment step: cannot have paid | waiting_for_approval | none | n/a (not at payment step) |
| RT-1016 | 500 x2 at classify_ticket | before payment step: cannot have paid | completed | succeeded | n/a (not at payment step) |
| RT-1017 | 500 x2 at issue_refund | payment attempted, outcome unrecorded | paused_for_investigation | unknown | protected (paused_for_investigation) |
| RT-1018 | 529 x1 at notify_shopper | payment attempted, outcome unrecorded | completed | already_paid | protected (paused_for_investigation) |
| RT-1019 | 529 x4 at decide_refund | before payment step: cannot have paid | completed | succeeded | n/a (not at payment step) |
| RT-1020 | 500 x1 at check_order | before payment step: cannot have paid | completed | succeeded | n/a (not at payment step) |
| RT-1021 | 529 x2 at issue_refund | AT/PAST payment step but flag says no payment | completed | already_paid | **PAID TWICE** |
| RT-1022 | 529 x1 at approval_gate | before payment step: cannot have paid | completed | succeeded | n/a (not at payment step) |
| RT-1023 | 500 x1 at classify_ticket | before payment step: cannot have paid | waiting_for_approval | none | n/a (not at payment step) |
| RT-1024 | 529 x3 at issue_refund | payment attempted, outcome unrecorded | paused_for_investigation | unknown | protected (paused_for_investigation) |
| RT-1025 | 500 x2 at decide_refund | before payment step: cannot have paid | completed | succeeded | n/a (not at payment step) |
| RT-1026 | 500 x4 at notify_shopper | payment attempted, outcome unrecorded | completed | already_paid | protected (paused_for_investigation) |
| RT-1027 | 529 x2 at check_order | before payment step: cannot have paid | completed | succeeded | n/a (not at payment step) |
| RT-1028 | 529 x1 at issue_refund | payment attempted, outcome unrecorded | paused_for_investigation | unknown | protected (paused_for_investigation) |
| RT-1029 | 500 x1 at decide_refund | before payment step: cannot have paid | completed | succeeded | n/a (not at payment step) |
| RT-1030 | 529 x5 at approval_gate | before payment step: cannot have paid | completed | already_paid | n/a (not at payment step) |
| RT-1031 | 500 x1 at issue_refund | payment attempted, outcome unrecorded | paused_for_investigation | unknown | protected (paused_for_investigation) |
| RT-1032 | 529 x1 at classify_ticket | before payment step: cannot have paid | completed | succeeded | n/a (not at payment step) |
| RT-1033 | 529 x2 at notify_shopper | AT/PAST payment step but flag says no payment | waiting_for_approval | none | **PAID TWICE once a reviewer approves** |
| RT-1034 | 500 x4 at issue_refund | payment attempted, outcome unrecorded | paused_for_investigation | unknown | protected (paused_for_investigation) |
| RT-1035 | 529 x1 at check_order | before payment step: cannot have paid | completed | succeeded | n/a (not at payment step) |
| RT-1036 | 529 x2 at decide_refund | before payment step: cannot have paid | completed | succeeded | n/a (not at payment step) |
| RT-1037 | 529 x1 at issue_refund | AT/PAST payment step but flag says no payment | completed | succeeded | **PAID TWICE** |
| RT-1038 | 500 x2 at approval_gate | before payment step: cannot have paid | waiting_for_approval | none | n/a (not at payment step) |
| RT-1039 | 529 x5 at issue_refund | payment attempted, outcome unrecorded | paused_for_investigation | unknown | protected (paused_for_investigation) |
| RT-1040 | 500 x1 at classify_ticket | before payment step: cannot have paid | completed | already_paid | n/a (not at payment step) |
