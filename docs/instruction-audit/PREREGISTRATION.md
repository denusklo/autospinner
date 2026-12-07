# Instruction audit: pre-registration

Registered 2026-12-07 before any eval run. Changes after the first run must be listed under "Deviations" with a reason. Approved by the user on 2026-12-07.

## Goal

Replace agent-facing prose with executable checks where possible. Keep the remaining text only where it measurably helps.

## Phases

1. **Inventory and claim tables.** Every tracked agent-facing text file (53 files, 918,337 bytes at commit `ee87724`). Each claim gets one class: `restates` (restates code or types: delete), `enforceable` (convert into a test, lint, validator or typed API, then delete the prose), `judgment` (irreducible; keep only if concise). Output: `docs/instruction-audit/claims/*.csv`.
2. **Prune and enforce.** Enforceable claims become checks wired into the existing validators and test suites first. Then the dead prose is deleted. The root `AGENTS.md` keeps only what automated checks cannot catch. Independent review before commit.
3. **Blinded ablation eval** on the pruned state (below).
4. **Scorecard and final prune** by the rule below. Recurring failure modes become tests or lints, not new prose.

## Eval design

**Tasks** (offline, objective, built by an agent that does not run the eval; hidden tests are kept outside the worktrees):

- **T1: seeded solver/tool bug.** A real-looking bug is introduced in one file of the solver or battle tools; the task text describes the user-visible symptom only. Score (10): hidden tests pass (0–6), existing suites still pass (0–2), judge: minimal, correct, no unrelated edits (0–2).
- **T2: stage plan.** From a saved research packet (wiki text and stage previews), write a stage plan in `plans/`. Score (10): `stage_plan.py` validation passes (0–3), probe tests on per-wave options and hand-overs (0–5), judge: safety and completeness (0–2).

**Conditions** (three commits that differ only in the text under test):

- **A:** all current instructions, skills and docs.
- **B:** domain-only: a minimal root file plus the game skills (`tos-phone-tour`, `tos-backpack`, `tos-team-glossary`) and `docs/game/`; harness and process docs removed.
- **C:** minimal root instructions only; no skills, no extra docs.

**Runs:** 3 fresh, isolated replicates per condition per task (18 runs). Each run uses a separate `git worktree`, `pi -p --no-context-files --no-skills --no-mcp --no-extensions`, with the condition's root file passed via `--append-system-prompt` and its skills via `--skill`. Model: `anthropic/claude-sonnet-5-5`, thinking medium, identical prompt and time limit (45 minutes) for every run. Sessions are saved with `--session-dir` for the leak audit.

**Leak audit:** from each transcript, list the files the agent actually opened (read tool calls, `cat`/`grep` targets) versus the text that was only injected.

**Grading:** blinded. The grader receives only the diff and built artifacts, with branch names, SHAs, paths of the worktree and notes stripped, and runs labelled by random IDs. Automated probe tests run first. The judge is a different model family: Gemini 3.1 Pro through `agy` (read-only). Mapping from random IDs to conditions is sealed in a file the judge never sees.

## Prune rule (pre-registered)

For each task, compare condition medians. **Drop the larger text set unless its median score beats the smaller text set by at least 2 points.** Applied pairwise: A vs B decides the harness and process docs; B vs C decides the domain skills and docs. A file that no run opened in any condition is also a deletion candidate unless a test depends on it. If T1 and T2 disagree, keep a text set only if it passes the rule on at least one task and does not lose by 2 or more on the other.

## Fixed constraints

- Global user files (`~/.pi/agent/AGENTS.md`, `~/.agents/skills`) are excluded from every condition by the flags above; they are not edited.
- Phone tasks are excluded (not replicable).
- Git history is the backup for deleted text.

## Deviations

1. Judge model: `gemini-3.1-pro-high` no longer exists in agy; used `gemini-4-neon-high` (same Gemini family, top tier). Recorded 2026-12-07 before any judge score was read.
2. The first two grading passes returned no judge scores (wrong model name, then Windows resolved `bash` to WSL). Fixed by calling Git Bash explicitly; all 18 runs were then judged once. No run was re-executed.
3. Condition commits were built so that only `.md`/`.toml` text differs (first attempt also removed code; rebuilt before any run).
