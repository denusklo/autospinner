# 03 — Delegation briefs (compact)

> Shared authority: [`docs/shared-harness/REPOSITORY-POLICY.md`](../../docs/shared-harness/REPOSITORY-POLICY.md) owns cross-runtime scope, retry, review, evidence, and reporting invariants. These notes supply Claude-specific model and Agent syntax. Full templates: `git show de39f8f:.claude/harness/03-DELEGATION-TEMPLATES.md`.

Every brief has: goal, background, scope or allowed files and tools, mechanically checkable acceptance criteria, and a report format. Use absolute paths. Only optional parts may be dropped.

- Model per tier is set in the adapter: search, implement, refactor, review → sonnet; fixed-pattern batch work → haiku; escalated redo → opus with the failure trail.
- Background line: read `C:\Projects\autospinner\CLAUDE.md`, then only the targeted PROJECT-FACTS.md section that owns the task. The commander names the files and sections.
- **Research:** question, scope, no edits; every claim cites file:line; open items listed.
- **Implement:** allowed-file list; browser behavior prints `[TOS] KEY=value`; criteria are commands with expected output; the diff has only allowed files.
- **Refactor:** behavior unchanged; baseline command output identical before and after.
- **Review:** correctness (board edges, `grid[y][x]`), collateral damage; no style comments. One line per finding with BLOCKER or MINOR; final `Verdict: APPROVE or REQUEST_CHANGES`.
- **Fresh-context acceptance:** the verifier did not implement. It re-reads files, runs the command, and reports PASS or FAIL per criterion with evidence. "Mostly fine" is FAIL.
