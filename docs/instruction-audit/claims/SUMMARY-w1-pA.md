# Claim-table summary: pane w1:pA

Scope: 31 files (AGENTS.md, CLAUDE.md, CODEX-RUNBOOK.md, README.md, the Tell GPT md file, docs/codex-harness/**, docs/harness-bootstrap/**, docs/shared-harness/REPOSITORY-POLICY.md, docs/game/*.md, docs/autodora-algorithm-spec.md, .codex/**/*.md and *.toml). One CSV per file in this folder (`<path with / as __>.csv`). Row sources and the generator are in `rows/` and `_mk.py` (helper files; delete after review if not wanted). No instruction file was edited. Offline, no commit.

Granularity: long reference prose (spec, mechanics plan, templates, PITFALLS, bootstrap prompts) is split by section or item, not by sentence. Line numbers of code evidence were checked with grep before use.

## Per file: bytes and claim counts

| file | bytes | claims | restates | enforceable | judgment | obsolete | history |
|---|---:|---:|---:|---:|---:|---:|---:|
| `.codex/agents/coding-worker.toml` | 2649 | 9 | 1 | 4 | 3 | 0 | 1 |
| `.codex/agents/fresh-context-reviewer.toml` | 3689 | 12 | 2 | 3 | 6 | 0 | 1 |
| `.codex/agents/harness-explorer.toml` | 2197 | 9 | 2 | 3 | 3 | 0 | 1 |
| `.codex/agents/harness-worker.toml` | 2665 | 10 | 1 | 5 | 3 | 0 | 1 |
| `.codex/config.toml` | 590 | 6 | 5 | 1 | 0 | 0 | 0 |
| `.codex/hooks/README.md` | 10249 | 21 | 10 | 3 | 6 | 0 | 2 |
| `AGENTS.md` | 6658 | 35 | 3 | 14 | 18 | 0 | 0 |
| `CLAUDE.md` | 6722 | 31 | 7 | 8 | 15 | 1 | 0 |
| `CODEX-RUNBOOK.md` | 13481 | 42 | 6 | 20 | 14 | 1 | 1 |
| `README.md` | 2336 | 10 | 5 | 1 | 4 | 0 | 0 |
| `Tell GPT-5.6 Sol Extra High Implement Codex Harness.md` | 3552 | 6 | 4 | 0 | 0 | 0 | 2 |
| `docs/autodora-algorithm-spec.md` | 17989 | 24 | 14 | 0 | 3 | 4 | 3 |
| `docs/codex-harness/00-README.md` | 8552 | 14 | 6 | 4 | 2 | 0 | 2 |
| `docs/codex-harness/01-HARNESS-LEAK-DIAGNOSIS.md` | 23145 | 29 | 4 | 8 | 3 | 1 | 13 |
| `docs/codex-harness/02-MODEL-DISPATCH-PROTOCOL.md` | 12987 | 31 | 7 | 8 | 16 | 0 | 0 |
| `docs/codex-harness/03-JUDGMENT-EXTERNALIZATION-MATRIX.md` | 22620 | 34 | 1 | 14 | 19 | 0 | 0 |
| `docs/codex-harness/04-DISPATCH-PROMPT-TEMPLATES.md` | 19630 | 16 | 3 | 4 | 5 | 1 | 3 |
| `docs/codex-harness/05-KNOWLEDGE-ITERATION-PROTOCOL.md` | 11897 | 20 | 1 | 8 | 10 | 1 | 0 |
| `docs/codex-harness/06-HANDOFF-TO-FUTURE-SESSIONS.md` | 13212 | 14 | 1 | 6 | 3 | 1 | 3 |
| `docs/codex-harness/07-ADVERSARIAL-REVIEW.md` | 10908 | 9 | 0 | 1 | 1 | 0 | 7 |
| `docs/codex-harness/08-VERIFICATION-REPORT.md` | 14530 | 11 | 0 | 1 | 1 | 2 | 7 |
| `docs/codex-harness/lessons/PITFALLS.md` | 23797 | 15 | 8 | 4 | 2 | 1 | 0 |
| `docs/codex-harness/lessons/README.md` | 3507 | 9 | 1 | 4 | 4 | 0 | 0 |
| `docs/game/README.md` | 2120 | 4 | 0 | 1 | 3 | 0 | 0 |
| `docs/game/backlog.md` | 5042 | 18 | 0 | 0 | 4 | 3 | 11 |
| `docs/game/mechanics-plan.md` | 15552 | 20 | 1 | 1 | 13 | 1 | 4 |
| `docs/game/puzzle-shield.md` | 3463 | 14 | 11 | 0 | 2 | 0 | 1 |
| `docs/harness-bootstrap/README.md` | 6288 | 13 | 2 | 1 | 8 | 0 | 2 |
| `docs/harness-bootstrap/prompts/Portable Codex + existing Claude harness prompt.md` | 16136 | 23 | 9 | 0 | 11 | 3 | 0 |
| `docs/harness-bootstrap/prompts/Tell CC Fable 5 Implement CC Harness.md` | 10523 | 19 | 3 | 0 | 16 | 0 | 0 |
| `docs/shared-harness/REPOSITORY-POLICY.md` | 13357 | 52 | 4 | 24 | 24 | 0 | 0 |
| **Total (31 files)** | 310043 | 580 | 122 | 151 | 222 | 20 | 65 |

## Who reads each file (validators and code; checked with `git grep` on tracked code)

- `AGENTS.md`: `.codex/hooks/validate-harness.js` (required file, status COMPLETE, budget 300 lines / 24 KiB, links and anchors, no `AGENTS.override.md`, no "148 checks" or "verify_hazard.js", secret scan, retry-token search in the joined policy text). `docs/shared-harness/validate-shared-harness.js` (required, marker once, precedence regexes, validator command, 450 lines / 32 KiB, links, secrets). `.codex/hooks/README.md:94` links the anchor `AGENTS.md#13-completion-report-format`, so the heading "13. Completion report format" must stay until that link and `completion-evidence-guard.js:5,15` change. The `.codex/agents/*.toml` text names it in allow and deny lists.
- `CLAUDE.md`: `validate-shared-harness.js` (required, marker, legacy-phrase rule, "targeted ... PROJECT-FACTS.md" regex, size, links). `verify.js:2` cites "CLAUDE.md R2" in a comment. `.codex/agents/*.toml` list it as a forbidden path.
- `CODEX-RUNBOOK.md`: no code reads it. It is still linked from `AGENTS.md:61` and `docs/shared-harness/REPOSITORY-POLICY.md:7,32,165`; both link checks fail on a missing target. Delete only after those links go.
- `README.md` (root): no code reads it. `docs/game/README.md`: linked from `AGENTS.md:28` (link-checked), read by no validator.
- `Tell GPT-5.6 ... Codex Harness.md`: no code reads it; only `docs/harness-bootstrap/README.md:87` names it. The file says it is retired and duplicates the bootstrap README table.
- `docs/codex-harness/00..08` and `lessons/*`: all 11 are in `validate-harness.js` REQUIRED (status COMPLETE, 450 lines / 32 KiB, links, ID uniqueness; exactly 10 TC and 15 DG, at least 10 AP and CB IDs; pitfall field and status checks; secret scan). `00`, `02`, `03`, `05` are also in the shared validator list. `02` is matched by regex for the retry token and the route tokens (`validate-shared-harness.js:133-139`). `01` must keep two phrases (`validate-harness.js:212-214`). `02`, `03`, `04` are joined for the retry-token and "three attempts" checks (`:285-289`). Hook files cite 01, 03, 08 as "source of truth" in comments.
- `docs/harness-bootstrap/**`: no validator or code reads it.
- `docs/shared-harness/REPOSITORY-POLICY.md`: `validate-shared-harness.js` (eight constant tokens once each; status; size; links; secrets).
- `docs/game/*.md`: no validator reads them. `phone/autospin.js:13` cites `puzzle-shield.md` in a comment. `backlog.md` and `mechanics-plan.md` link each other.
- `docs/autodora-algorithm-spec.md`: no validator reads it; comments cite it at `algorithm.js:1012,1288` and `content.js:621`; `CLAUDE.md:30`, `README.md:39` and PROJECT-FACTS F9 refer to it.
- `.codex/config.toml` and `.codex/agents/*.toml`: parsed and value-checked by `validate-harness.js:176-209`. `.codex/hooks/README.md`: required file, link-checked, named "Source of truth" by `test-hooks.js`.

## Top enforceable conversions (by number of prose copies removed)

1. **One `harness-check` script** (both shared-validator modes, `validate-harness.js`, `test-hooks.js`, `git diff --check`). The same list is in AGENTS.md:53, CLAUDE.md:11-16, CODEX-RUNBOOK.md:129-139, REPOSITORY-POLICY.md:174-181, hooks README:129-140, 00-README.md:9-21 (6 copies).
2. **Pre-commit gate for `algorithm.js`** (run `node verify.js`; run `node --check` on changed JS). AGENTS.md:38, CLAUDE.md R2, README.md:38, CODEX-RUNBOOK.md:141-142, 00-README.md:85-94, coding-worker.toml:18 (6 copies).
3. **Port `completion-evidence-guard.js` to a pi `agent_end` extension.** Replaces AGENTS.md:63-65, REPOSITORY-POLICY.md:71, CODEX-RUNBOOK.md:191-211 and the 04 template headings. Drift: the guard accepts `Status: COMPLETE | PASS | PASS WITH DOCUMENTED LIMITATIONS` and rejects `BLOCKED`, while the runbook and the bootstrap prompts allow `BLOCKED`.
4. **Port `pre-tool-use-guard.js` to a pi extension** (root boundary, destructive Git, commit only on request, out-of-root writes, backup or HEAD-clean check before editing a harness file). Replaces AGENTS.md:11-24, REPOSITORY-POLICY.md:42-51, CODEX-RUNBOOK.md:16-26,45,178,182-188, harness-worker.toml:16-24. It also settles a contradiction: the runbook, the 05 protocol, harness-worker and the bootstrap prompts demand a `.bak` copy always; AGENTS.md:22 and policy line 49 accept HEAD history when the file is clean.
5. **Herdr wrapper for the reviewer pane** (footer must show `(openai-codex) gpt-6.2-astra` and `xhigh`, zero cost, one retry). Three copies: AGENTS.md:40-49, REPOSITORY-POLICY.md:94, PITFALLS CH-20261204-001 and CH-20261203-001.
6. **Link-check `docs/game/*.md`** by adding `docs/game` to the markdown walk in `validate-harness.js:251-254`. It would catch the two broken links in `docs/game/mechanics-plan.md:5` (`../../phone/screenshots/../...` resolves into `phone/`).
7. **`verify.js` additions**: manifest `content_scripts` order (CLAUDE.md:26), `algorithm.js` free of `worker_threads` (CLAUDE.md:29), project rune encoding 0=Water and 1=Fire (the spec table is swapped; spec lines 37-43).
8. **Command-repeat hook** (hash of failing commands per session; block an identical repeat) for the retry rules in policy:104, 02 protocol:168, CODEX-RUNBOOK.md:119 and all four agent TOML files.
9. **Dispatch linter** (no `{{`, retry line, scope, output cap) for 04-DISPATCH-PROMPT-TEMPLATES.md:9-19,320-322.
10. **AP-09 diff budget script** (`git diff --numstat`: 200 lines, 25 percent outside the owner file) and an AP-02 scope check against the dispatch file list.

## Notable findings

- Many enforceable claims are already enforced. The prose copy can go once the check no longer needs its literal sentence. Literal text that validators still require: the marker `SHARED_POLICY_AUTHORITY=...` (AGENTS.md, CLAUDE.md), the eight `SHARED_*` tokens (policy section 1), the retry-token line and route tokens (02 protocol lines 13, 20-25), the phrases "Deploy four narrow project agents", "application coding worker" and "Confirm four agent files contain the approved model/effort routes" (01 diagnosis), the AP/TC/CB/DG IDs (03, 06), and the `## 13.` heading in AGENTS.md.
- Obsolete (20 claims): CODEX-RUNBOOK says PowerShell is the primary shell (AGENTS.md uses Git Bash); CLAUDE.md:9 lists adapter files 01-05 while 06 exists; 08-VERIFICATION-REPORT and 06-HANDOFF say three agents and a missing `.gitattributes` (four agents exist and `.gitattributes` exists); the Portable Codex prompt still names `gpt-5.6-sol` as reviewer and AGENTS.md as the Codex router; PITFALLS CH-20260710-001 points to the old Codex AGENTS.md; the spec table (byte cell, Water/Fire order, 8-direction default) differs from the code; `docs/game/backlog.md` lists wave detection (WO 32) and `ask_user.py --wait` (WO 33) as queued although commit ee87724 shipped them; a 04 template example proposes `--board`, which already exists.
- History (65 claims): verification, review and handoff reports (07, 08, most of 01 and 06), backlog status, dated stage lists in mechanics-plan. They carry no instruction; Git keeps them.
- Several copies of one rule: capability-limit response (4 copies), instruction precedence (4), startup checklist (3), bootstrap decision table (3: Tell file, bootstrap README, and the prompts' header text), Herdr procedure (3).
- Uncertain claims are marked `uncertain:` in keep_note: MCP availability (CLAUDE.md tool table), external wiki facts in mechanics-plan, unverified timing and URL claims in README.
- Side note: the untracked `bash.exe.stackdump` at the repo root and the many `.bak.*` copies conflict with the "remove temporary files" and backup rules.
