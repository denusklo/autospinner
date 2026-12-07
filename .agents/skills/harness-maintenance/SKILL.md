---
name: harness-maintenance
description: Validate and maintain the Codex harness in C:\Projects\autospinner. Use when adding a confirmed/provisional workflow pitfall, checking consistency, compacting lessons, refreshing verified paths or commands, running the harness review checklist, or preparing a model-name migration plan. Do not use for application source changes, feature work, safety-policy weakening, credential changes, networked MCP enablement, repository-scope changes, or bypassing independent review.
---

# Harness Maintenance

**Status:** COMPLETE
**Purpose:** Execute repeatable, bounded Codex harness maintenance.
**Intended readers:** Codex agents invoked for repository harness maintenance.
**Source-of-truth status:** Procedure only; policy remains in [05-KNOWLEDGE-ITERATION-PROTOCOL.md](../../../docs/codex-harness/05-KNOWLEDGE-ITERATION-PROTOCOL.md).
**Detailed checklists:** [MAINTENANCE-CHECKLIST.md](references/MAINTENANCE-CHECKLIST.md)

## Inputs

Require the objective, the operation, in-scope and out-of-scope paths, evidence for each proposed correction, and approval for any K3 change. Return `BLOCKED` instead of inventing a missing input.

## Allowed files

Edit only files assigned under `AGENTS.md`, `.codex/**`, `.agents/skills/harness-maintenance/**` and `docs/codex-harness/**`. Backup rule: see `AGENTS.md` and the shared policy.

## Forbidden files and actions

Never modify application source, tests, `CLAUDE.md`, `.claude/**`, `.git/**`, global Codex files, credentials or dependencies. Never weaken hooks, verification, review, retry limits or the repository boundary. Never add a networked MCP, commit, or create a bypass.

## Operations

Pick one operation, read only its checklist section, and do not combine operations: validate consistency, add a pitfall, compact lessons, refresh paths or commands, run the harness review, plan a model-name migration. Classify each change K1, K2 or K3. Stop for K3 unless the User approved the exact proposal.

## Verification

Run the harness commands listed in `AGENTS.md` ("For harness or adapter changes"). A missing validator dependency is a blocker, not a pass. A syntax check does not prove hook loading. Finish only with a distinct `fresh-context-reviewer` verdict that has zero unresolved Critical or High findings.

Retry limits, stop conditions and the report format: see the shared policy and `AGENTS.md` section 13.
