# 04 — Knowledge protocol (compact)

> Shared authority: [`docs/shared-harness/REPOSITORY-POLICY.md`](../../docs/shared-harness/REPOSITORY-POLICY.md) owns cross-runtime knowledge routing, policy-change approval, backups, and commit authority. This file owns Claude/application fact and history procedures. Full earlier text: `git show de39f8f:.claude/harness/04-KNOWLEDGE-PROTOCOL.md`.

## Where knowledge goes

- Application facts → targeted `PROJECT-FACTS.md` sections. Application/Claude history → `LESSONS.md`.
- Route shared workflow pitfalls to `docs/codex-harness/lessons/PITFALLS.md` in its confirmed/provisional format. An evidence record never changes policy by itself.
- Prefer a test or validator over a new prose line. Record only costly or surprising failures: a wrong assumption that wasted two or more rounds, a fact that contradicts reality, a non-obvious tool failure, or a user correction.

## Formats

- LESSONS entry: one index line `- **L{n}** date title. Rule: ...`. Keep IDs stable; source comments cite them.
- PROJECT-FACTS entry: one line per fact with the verification method and date. Mark unverified inferences `UNVERIFIED`. Cite function names, not bare line numbers. When a fact conflicts with reality, reality wins: fix it at once.

## Changing harness rules

- A semantic change to a rule in 01–05 or the shared policy needs explicit user consent. Show current text, proposed text and motivation first. Then back up, validate and get independent review.
- "The rule inconvenienced me" is not a reason. A rule that blocks you is usually doing its job.
- No commit without an explicit User request. Keep harness changes isolated in the reported diff. If a commit is requested, keep harness work separate from application work and use `harness:`, or `harness-rule-change:` for semantic changes.
- Audit with `git log --oneline -- .claude/harness CLAUDE.md` before a large task.
