# Task 3(c) — Baseline versus ReAct
Extract into the existing repository. No existing files are replaced.

1. `python -m pytest tests/test_baseline_agent.py -q` (no API calls).
2. `python -m evaluation.compare_agents --live --cases fines multi_step` (small paired pilot).
3. `python -m evaluation.compare_agents --live` (five paired cases, when quota permits).

Both agents use the same model, v2 prompt, no prompt repair, shared conversation manager and independent copies of the same SQLite snapshot. The baseline takes one decision and executes at most one tool, then renders its result deterministically. ReAct can replan based on observations. Both use trusted explicit confirmation. The rules case bypasses both agents. Case order alternates arms to reduce order bias. The evaluation assumes the original M0001 fixture (zero fines, B000004 available). It does not change the source database. The reservation scorer checks the actual new ACTIVE row and inventory delta. The read-only scorer is intentionally simple and may reject otherwise correct paraphrases; inspect results manually, report rubric and any disagreements. A single run is a pilot, not a statistically robust comparison. Repeat with fixed cases and report variation and API failures separately. Do not claim baseline superiority until actual results support it. Preserve raw logs privately and review before public upload. No API keys included.

Potential limitation: baseline uses the existing ReAct-oriented prompt unchanged for fairness, so may select an intermediate tool for a complex request and stop; this is intentional. The live comparison uses no repair in either arm to isolate orchestration; normal production ReAct may use repair. The code assumes existing module signatures as in the conversation, and must be tested against the local repository. Model-specific token usage may be missing; known tokens are not a complete total if token_usage_complete is false.
