# TOS Auto Spinner — Claude Code entry point

Chrome MV3 extension (vanilla JS, no build step) that reads the orb-spinning simulator board <https://louisalflame.github.io/TOSwebsite/canvas.html> and simulates mouse drags. A second channel, `phone/autospin.js`, drives the real Android game over adb.

## Shared Policy Authority

SHARED_POLICY_AUTHORITY=docs/shared-harness/REPOSITORY-POLICY.md

The shared repository policy at [docs/shared-harness/REPOSITORY-POLICY.md](docs/shared-harness/REPOSITORY-POLICY.md) owns all cross-runtime invariants: safety, retry, review, commit, evidence, scope, and knowledge-routing rules. This file plus `.claude/harness/01`–`05` are the Claude Code adapter and may be stricter, never weaker.

After changing shared-harness or adapter files run `node docs/shared-harness/harness-check.js` (it runs `validate-shared-harness.js` in both modes and the other harness checks). It must pass.

## Non-obvious facts

- `manifest.json` loads `algorithm.js` before `content.js`; keep `algorithm.js` browser-pure (`phone/parallel.js` is Node-only).
- `docs/autodora-algorithm-spec.md` swaps Water/Fire against this project's encoding (0=Water, 1=Fire). Convert before porting.
- `test-algorithm.html` is a manual page for the User, not automated verification.
- Phone channel: demo account only; `--dry` solves without touching the device.

## Hard rules

- **R1 Search first, load targeted**: read only the targeted `.claude/harness/PROJECT-FACTS.md` sections and the relevant `LESSONS.md` entries, never either file wholesale. Do not write assumptions into code that contradict the facts.
- **R2 Node verification**: after changing `algorithm.js` run `node docs/shared-harness/harness-check.js --app` (or `node verify.js`) and paste the actual output.
- **R3 Structured logs**: browser-side output the User must report is single-line `[TOS] KEY=value`; ask the User to paste only those lines.
- **R5 Record pitfalls at once, routed by owner**: facts to targeted PROJECT-FACTS sections, application history to `LESSONS.md`, cross-runtime workflow pitfalls to `docs/codex-harness/lessons/PITFALLS.md`.

## Tool routing

| Task | Use | Do not |
|---|---|---|
| Find code | Grep / Glob; broad scans go to an Explore subagent | find/grep through Bash |
| Run board logic | `node ...` in Bash | Ask the User to open a browser to test pure logic |
| Chrome extension API | context7 MCP | Answer from memory |
| User pastes a game screenshot | zai-mcp-server image analysis | — |
| consult7, web-search-prime, web-reader, codegraph | Never used here | Call them |

Harness documents live in `.claude/harness/` (facts, lessons, recognition protocol `06-RECOGNITION-PROTOCOL.md`, dispatch and judgment rules `01`–`05`). Search them; do not load them wholesale. No `CLAUDE.local.md`; local permissions are in `.claude/settings.local.json`.
