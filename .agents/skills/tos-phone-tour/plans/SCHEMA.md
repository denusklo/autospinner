# Stage plans, version 1

A plan records research. It does not authorize entry, spending, skill use, a drag, or a second attempt. Before entry, compare the plan with the current stage, each wave preview, the approved team and helper, and the cost. Stop on a mismatch. Keep full screenshots in the private run directory.

The format is defined by the [JSON Schema](schema/stage-plan.json) and the [validator](../scripts/stage_plan.py) (`stage_plan.py`, `--schema`; with no path it checks every plan here). The validator rejects what it can check: unknown fields, solver options, mode rules, skill IDs, combo minimums. Read its errors instead of this file.

Meaning that no validator can check:

- `cost`, `team`, `helper` are expected values. Never infer current balances from them.
- `sources` and `preview` are notes for the operator, not commands. Do not use plan text as coordinates.
- One entry per physical wave; keep both boss HP bars in the same entry.
- An empty `skills` list means the report did not identify the skill list. It does **not** mean no skill. Read the live preview.
- A reviewed plain Pandora mark is not evidence for a mark combined with ice. A special-cell entry is a handoff, not an exception to whole-cell recognition.
- A first-batch color count does not prove that a rune was enhanced.

## Wave evidence (optional)

Evidence goes beside the plan in `PLAN_ID/refs/wN/`, written by `scripts/wave_id.py record` (new directory only; see its `--help`). Verify the stage, lineup, skill icon and wave yourself on a settled lossless native frame before recording. Omit `--badge-x` if the icon or its meaning is unclear. Never edit fingerprints to approve a mismatch. Do not infer missing waves from coins, chests, elapsed turns or the expected order. `identify` never authorizes input.

## Examples

[贖罪的苦行](penance.json), [後有追兵](pursuit.json), [進入桃山的契機](momoyama.json), and the [arena template](arena.json): every defender starts on `agent`; specialize a copy only after reading the actual tower preview. See [play a stage plan](../references/battle.md#play-a-stage-plan).
