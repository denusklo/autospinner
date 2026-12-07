# 02 — Judgment checks (compact)

> Shared authority: [`docs/shared-harness/REPOSITORY-POLICY.md`](../../docs/shared-harness/REPOSITORY-POLICY.md) owns cross-runtime completion, review, retry, and circuit-breaker invariants. This file supplies Claude-specific examples and may be stricter but never weaker. Full earlier text: `git show de39f8f:.claude/harness/02-JUDGMENT-MATRIX.md`.

Check this when stuck, when you are about to say "done", or when you want to retry.

## Change-path signals

- **Same function twice, no new evidence.** Stop tuning; add a `[TOS]` log or Node probe first. (Raising a drag interval 50, 100, 200 ms guesses at one hypothesis three times.)
- **Many special cases.** If a fix adds two or more branches to protect one assumption, the assumption is wrong. Go up one level and restate the problem.
- **No verification signal.** If you cannot write "fixed means we see X, not fixed means Y" with concrete output, you are guessing. Design the signal first.
- **Blaming the platform.** Chrome, simulator or timing causes need a minimal reproduction of about 10 lines. Without one, check your own code.

## Done means evidence

Every check needs an evidence pointer (command output, file:line, or the user's words). Without a pointer it does not count: "tests passed, quality is good" is zero evidence.
- No collateral damage: the diff has only task changes; solver output on fixed boards is unchanged when `algorithm.js` changes.
- Route new knowledge: application facts → targeted PROJECT-FACTS.md sections; application/Claude history → LESSONS.md; cross-runtime workflow pitfalls → `docs/codex-harness/lessons/PITFALLS.md`.

## Circuit breaker

- Ask only when a requirement has two or more readings with large divergent rework cost. When the ambiguity is small and reversible, do not ask.
- Taste limit: turn "better" into 1–2 measurable metrics and run A/B. If it does not translate, ask the user with 2–3 costed options. Never optimize by feel.
