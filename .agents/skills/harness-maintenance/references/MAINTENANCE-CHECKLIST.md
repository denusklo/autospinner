# Harness Maintenance Checklist

**Status:** COMPLETE
**Purpose:** Provide operation-specific checklists loaded only after the parent skill selects one maintenance task.
**Intended readers:** Agents using the `harness-maintenance` skill and independent reviewers.
**Source-of-truth status:** Supporting procedure; [SKILL.md](../SKILL.md) owns routing and the [knowledge protocol](../../../../docs/codex-harness/05-KNOWLEDGE-ITERATION-PROTOCOL.md) owns policy.
**Related files:** [harness index](../../../../docs/codex-harness/00-README.md), [pitfalls](../../../../docs/codex-harness/lessons/PITFALLS.md)

Read only the section selected by the parent skill. The validator (`.codex/hooks/validate-harness.js`) already checks hooks, pitfall IDs, fields, status values, size budgets and links.

## 1. Validate consistency

Inspect every validator failure by path; do not bulk-edit from a count. Classify it K1, K2 or K3 and correct only K1/K2 with current evidence. Re-run the failed checks and the full validator, read back each file, then dispatch `fresh-context-reviewer`. Stop if a fix needs safety weakening, scope growth, evidence deletion or application changes, or after two failed repairs.

## 2. Add a pitfall

Search `PITFALLS.md` first. Update the record that owns the same root cause; do not add a symptom-only duplicate. Use `CONFIRMED` only with direct evidence for cause and prevention; otherwise `PROVISIONAL`. Set a concrete review condition. Have the label, evidence and duplication reviewed independently.

## 3. Compact lesson records

Only at a documented threshold. Make the sibling backup, cluster by proven root cause, keep every original ID (mark retained records `SUPERSEDED` and link the canonical one), and preserve evidence and scope. Bytes must go down, not only lines. Stop if evidence would be deleted or a legacy `.claude` file would need consolidation. A read-only reviewer must map old IDs to new records.

## 4. Refresh stale paths or commands

Re-run the command or re-read the owning symbol before correcting it. Do not assume a moved path is committed User intent. Prefer symbol or section references over line counts. Correct only references proven stale; do not change policy meaning.

## 5. Run the harness review

Give `fresh-context-reviewer` the objective, initial Git status, pre-existing dirty files, paths to re-read, commands, and a read-only/no-defense instruction. Lanes: instruction hierarchy, boundary, retries and completion evidence, agent fields, hook behaviour, links and budgets, change detection, secret scan, lower-capability simulation, TC-01 to TC-10. Fix every valid Critical/High finding and re-review; resolve disputes by one reproduction; record the review in document 07.

## 6. Plan a model-name migration

Inspect the installed model surface or official docs; record only available identifiers; map to Tier A/B/C; prefer inheriting the parent model. Output a plan unless approved. Change one pin at a time. Do not edit a pin because a newer name exists. Keep `agents.max_depth = 1` and the thread cap.

## 7. Reporting and handoff

Use the completion headings in `AGENTS.md`. If context quality degrades, finish and read back the current file, update the handoff, stop new workstreams and mark remaining operations incomplete.
