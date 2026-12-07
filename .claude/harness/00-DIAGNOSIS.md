# 00 — Harness background (compact)

> Background only. Where rules conflict, 01–04 win, and the [shared policy](../../docs/shared-harness/REPOSITORY-POLICY.md) wins over all. The audit removed the diagnosis report; full text: `git show de39f8f:.claude/harness/00-DIAGNOSIS.md`.

Rules kept:

- **Hypothesis first.** Before you change code, write the hypothesis and the log line or output that confirms or refutes it. If you cannot name a signal, do not edit.
- **Name the tools.** A work order lists the tools the subagent may use. Use beyond the list fails acceptance.
- **Perceptual words** ("smooth", "human-like"): replace them with measured proxies (ms per step, px spacing). Offer 2–3 parameter sets and let the user choose.
- **Algorithm taste** (beam width, weights): tune by A/B on fixed boards with a comparison table, never by feel.
- **Unverifiable facts:** mark `UNVERIFIED` in PROJECT-FACTS and design a one-click user test.
- **No verification method means stop and ask.** A weak model's value is verifiable execution, not unverifiable judgment.
