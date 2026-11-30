# ServiceMate V19 — test plan (review candidate)

Group 126. All member and operational seed data are synthetic. Catalogue entries are selected from the existing cleaned Kaggle CSV. The generator creates 55 scenario specifications, not executed results.

## Coverage

| IDs | Count | Coverage |
|---|---:|---|
| TC01–08 | 8 | Basic search, details, availability, account queries, missing metadata |
| TC09–13 | 5 | Missing information and ambiguous editions |
| TC14–17 | 4 | Multiple requests |
| TC18–20 | 3 | Out-of-scope |
| TC21–26 | 6 | Multi-step and confirmation, cancellation, idempotency; expected end states |
| TC27–34 | 8 | Business rules and fine boundaries |
| TC35–44 | 10 | Same returning member M0009 across four dated sessions, changed preference, forgotten facts, important inquiry and reservation |
| TC45–47 | 3 | Consent and customer isolation |
| TC48–55 | 8 | Retry, three-failure cutoff, isolated failure, failed write, restart, seeded 20% workload |

## Execution protocol

Reset to an identical baseline before each independent case. TC35–44 are one connected chain, not independent trials; reset only at TC35. Close the program and start a new process at each new session date. Planned dates are 1–4 December 2026; record actual timestamps separately. If implementation is not ready then, agree revised dates before freezing and do not claim simulated dates are actual execution dates. Apply the external return fixture at TC38 exactly once before the new session (decrease borrowed by one, increase available by one; no total change). No real users. Use deterministic failure injection in reliability edge cases; disable random failures for normal cases and use identical seeded random schedules when comparing reliability. For TC55, count actual injected failures divided by attempted backend calls, not by customer requests. Record repeats and seed. Treat `restart_after_turn` as a harness action, not customer text.

`expected_intents` and `expected_entities` describe scenario-level semantic expectations; book IDs resolved by tools are not necessarily extracted user entities. Before final freeze, add per-turn labels matching the final structured output schema, keep separate prompt-development examples, and review exact expected tool calls and response criteria. `expected_end_state` contains proposed machine-readable checks, not an implemented assertion engine. Define `domain_writes` as changes to reservation, stock, fine, member or durable personal memory records; session/log/pending metadata are excluded. Check all unrelated domain records remain unchanged in transactional cases. No persistence of inquiry memory without consent; explicit forget removes remembered facts from persisted context and caches but not legitimate reservations. Use synthetic member ID as authenticated demo context, not an ID extracted from a user prompt.

Evaluate intent exact set accuracy and entity precision/recall/F1 using annotated turns; task completion using end-state and response assertions; JSON format validity, business validation/recovery, false success and unauthorized write counts, latency and token usage. For memory compare two short-term strategies on first-session turns and at least one alternative long-term retrieval strategy; add a longer separate development workload if needed before freeze. Compare two prompting approaches, prompt revisions, generation settings, simpler orchestration vs ReAct, two models and an optimization on identical frozen workloads. Report harder missing/multi-intent subsets separately. Log every LLM and tool attempt, case/run IDs, timings, status, tokens, model settings and retries, avoiding personal details and raw sensitive memory. Use actual logs for all reported numbers. Test plan and benchmark need group review and freeze before final runs; do not tune on held-out evaluation cases.

## Baseline policy

100 members, one inventory row per catalogue book, 200 reservations, 500 past inquiries, 100 fine records and 60 consented preferences. Fixed seed 126. Controlled members M0001–M0010 are protected from random records. M0004 has three active reservations; M0005 has R000004. M0002/6/7/8 owe INR 250/199/200/201 respectively; other controlled members owe zero. M0009 starts with no memory or reservations. All current stock counts match active reservations and total = available + borrowed + reserved. The paid/unpaid amounts are integer paise. Background past inquiry outcomes are historical, not current availability.
