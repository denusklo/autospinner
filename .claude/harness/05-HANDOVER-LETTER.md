# 05 — Handover notes (compact)

> Background and advice, not rules; 01–04 win on conflict. Full letter: `git show de39f8f:.claude/harness/05-HANDOVER-LETTER.md`.

- The bottleneck is observability, not model intelligence. Invest in feedback loops (`[TOS]` logs, Node checks).
- If the simulator site is redesigned, F3–F6 are void. Sudden mass misreads mean: re-verify PROJECT-FACTS first; do not rush to fix the algorithm.
- Do not touch global config (`~/.claude*`).
- Failure modes to watch: ticks without evidence (ask for the evidence line); logging ordinary bugs (keep LESSONS short); a model that never reads the harness (keep CLAUDE.md thin); rules changed to excuse a failure (audit harness diffs); stale dated facts (reality wins).
- The system exists to make mistakes cheap, not the model smarter.

## Circuit-breaker handover area

None.
