# 01 — Model dispatch (Claude adapter, compact)

> Shared authority: [`docs/shared-harness/REPOSITORY-POLICY.md`](../../docs/shared-harness/REPOSITORY-POLICY.md) owns cross-runtime retry, review, evidence, commit, and safety invariants. This file is the Claude-specific adapter and may be stricter but never weaker. Full earlier text: `git show de39f8f:.claude/harness/01-MODEL-DISPATCH.md`.

## Roles

- The commander coordinates, dispatches and adjudicates. Workers search, read and implement. A cheap model only applies an already-fixed pattern; it does no judgment work.
- The implementer never verifies its own work. The verifier is a fresh-context, read-only subagent. Brief it with the acceptance criteria and file paths only, not the implementation story.
- Trade-off tasks: use two independent reviewers. If they conflict, run an experiment; do not vote.

## Delegation

- Delegate: reads of 4+ files, over 200 lines or over 20 KiB; cross-directory scans; implementations over 150 new lines; external doc lookups (bring back the conclusion and its source, not the pages).
- The commander may do: read one file section, edits of 20 lines or less, run one check, talk with the user. For 21–150 lines the default is to delegate; the acceptance rules still apply.
- A work order has a goal with required reading, mechanically checkable acceptance criteria, and a report format (paths, key lines, at most 10 lines of conclusion, real command output; no large code blocks).

## Retry

`RETRY_BUDGET = 2 materially different repair attempts per capability tier`.

- Retry key: (bounded goal, failing acceptance check, observed symptom). A changed error message or symptom wording, or a regression in the same patch chain does not reset the counter.
- A Haiku error goes to Sonnet once. A second Sonnet failure goes to Opus with the full failure trail (each attempt's hypothesis, change and error output). Saying only "failed, redo" is forbidden.
- After the strongest tier fails twice: stop, compile the trail, report to the user.
- When Opus solves a fixed pattern, hand it back as a pattern plus one worked example.
- A Codex rescue run is an optional second opinion, only after Opus fails twice and with user consent.
