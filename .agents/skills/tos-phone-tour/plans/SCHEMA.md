# Stage plans, version 1

A plan records research. It does not authorize entry, spending, skill use, a drag, or a second attempt. Before entry, compare the plan with the current stage, each wave preview, the approved team and helper, and the cost. Stop on a mismatch. Store full screenshots and operator references in the private run directory, not here.

## Format and validation

Use one UTF-8 JSON object per stage. See the [machine-readable JSON Schema](schema/stage-plan.json) and the [validator](../scripts/stage_plan.py). From the repository root:

```bash
S=.agents/skills/tos-phone-tour/scripts
.venv/Scripts/python -B "$S/stage_plan.py"                  # all four plans
.venv/Scripts/python -B "$S/stage_plan.py" path/to/plan.json
.venv/Scripts/python -B "$S/stage_plan.py" --schema        # print the schema
```

| Stage field | Meaning |
|---|---|
| `version`, `id`, `kind`, `name`, `path` | Version 1, local stable ID, `pve` or `arena`, exact stage and difficulty, and ordered navigation labels. The ID is not a wiki monster number. |
| `cost`, `team`, `helper` | Expected stamina, coins and tickets per entry, and the required party and helper. Never infer current balances from this file. |
| `sources`, `preview` | Evidence and checks for the operator before entry. Strings are notes, not commands. |
| `defaults`, `waves` | Solver defaults and one entry per physical wave, in order from 1. Keep both boss HP bars in the same entry. |

| Wave field | Meaning |
|---|---|
| `wave`, `enemies`, `skills` | One-based wave, enemy names, and `{ "id": 204, "rule": "..." }` entries. A null ID means the effect is known but its number is not verified. An empty list means the report does not identify the lineup or skill list. It does **not** mean no skill. Read the live preview. |
| `skills[].requirement` | `enhanced-water-fire-wood` requires handoff, even with a numeric ID. `first-water-fire-wood` requires all three colors in `first-wave-have`. A skill with a null ID and no requirement cannot use ordinary mode. |
| `solver` | Override defaults by key, using string values. Ordinary turns allow `first-combos`, `first-attr-combos`, `first-runes`, `first-wave-no`, `first-wave-have`, `clear-all`, `beam`, and `max-path`. The values follow `spin.sh`. Do not combine rune and combo targets. No shell commands, board overrides, live flags, or touch options. |
| `min_total_combos` | Optional integer from 1 to 99. The dry solver must report at least this many predicted combos across all batches. A missing, ambiguous, or lower count stops before touch. This is not a `first-combos` target. Skill 3248 requires at least 6. |
| `mode` | `ordinary` permits the guarded turn loop. `agent`, `puzzle-dry`, `freeze-weather`, and `freeze-orbs` stop before a new move and show `note`. The last two are PvE-only. None starts another tool. |
| `untouchable`, `skills_to_use`, `note` | States that the agent must keep off the route, skills to inspect for manual use, and the procedure or handoff reason. Either nonempty list prohibits `ordinary`. Do not use plan text as coordinates. |
| `min_hp_percent` | Stop below this HP percentage. The stricter of the CLI floor (default 50%) and the wave floor applies. Unknown HP, a dialog, a banner, an unfamiliar scene or cell, solver refusal, and uncertain touch still stop. CLI CD, timeout, and turn limits still apply. To lower the route limit, lower `max-path` in a plan copy and validate that copy. The CLI refuses solver overrides in plan mode. |

The validator rejects duplicate keys, unknown fields, nonconsecutive waves, and unsupported solver options before device access. Only numeric enemy skill IDs 1926 and 3248 have ordinary plans. Skill 1926 requires `g` or `wood` in `first-wave-no` after applying wave overrides. A first-batch color count does not prove that a rune was enhanced. Other numeric IDs require handoff, including 703 and 204, even with empty special-handling lists. A reviewed plain Pandora mark is not evidence for a mark combined with ice. A special-cell entry is a handoff, not an exception to whole-cell recognition.

## Wave evidence (optional)

Store evidence beside the plan in `PLAN_ID/refs/wN/`. Copy that directory with a private plan copy if you want automatic identification. `wave_id.py record` writes a new wave directory only. It does not operate the device or replace an existing reference. From the repository root, for example:

```bash
S=.agents/skills/tos-phone-tour
.venv/Scripts/python -B "$S/scripts/wave_id.py" identify "$S/plans/momoyama.json" "$FRAME"
# Record in a plan copy that does not already have this wave. Inspect the frame first.
.venv/Scripts/python -B "$S/scripts/wave_id.py" record "$PLAN_COPY" "$FRAME" --verified --wave 4 \
  --badge-x 144 --skill first-water-fire-wood --hp 205643/205643
```

Verify the stage, lineup, skill icon, and wave independently before recording. Use a settled lossless native frame. The tool can reduce a 1080×2340 PNG to 540×1170 for archive analysis. A reduced image is not interchangeable with a native recorder capture. For `--badge-x`, inspect the entire 26×31 icon at native row 250. Do not mark background, counters, or part of the enemy as a skill icon. Omit the option if the icon or its meaning is unclear. `--skill` must identify one wave in the plan. `--hp` is optional. Read both numbers yourself. The recorder requires OCR to agree. `--banner FILE` stores the counter crop and fingerprint of a separately verified transition frame, not a second enemy observation.

`reference.json` binds the crops to the stage, wave, lineup and skills. `enemy.png` contains a 180×120 region of the enemy. Optional `badge.png`, `counter.png`, and `hp.png` contain the status icon, caption, and complete HP strip. The full frame stays local. A digest covers every non-board scene pixel. A changed crop stops loading. A changed encounter needs new evidence. Do not edit fingerprints to approve a mismatch.

The identifier needs an exact `Battle NN/NN` counter at the observed location with the correct stage length, or two independent signals: enemy artwork, a distinct skill icon, or OCR of the complete lineup in the enemy header. It never counts two pieces of the enemy artwork as two signals. Conflicting or ambiguous observations stop identification. A name or artwork alone is insufficient. The exact counter can identify a wave without making its banner playable. `identify` returns 0 for an identity, 2 for insufficient evidence, and never authorizes input.

The example crops come from `high1-20261206-011111/penance/{w1,t2}.png`, `demo703-20261206-125309/{turn3,wave4-handoff}.png`, and `demo204-20261206-105627/{a3,a4,wave7-handoff}.png` under the local screenshot archive. The settled samples do not show a persistent wave number or enemy name. Momoyama W3 and W7 supply artwork only, not an automatic starting-wave identification. Do not infer missing waves from coins, chests, elapsed turns, or the expected order.

## Examples

- [贖罪的苦行 地獄級](penance.json): first-batch Wood exclusion, reserve Hearts, then hand over the multi-bar and marked waves.
- [後有追兵 高級](pursuit.json): W4 hidden 703 count, W7 exact Dark T in dry puzzle mode, and W8 enhanced three-color attack.
- [進入桃山的契機 高級](momoyama.json): W4 Water, Fire, and Wood in the same batch. W7 hands over to the 204 weather probe.
- [Arena preview template](arena.json): each defender starts on `agent`. Specialize a copy only after reading the actual tower preview. Never use a freeze probe in the arena.

See the [battle procedure](../references/battle.md#play-a-stage-plan) for reference images, wave changes, and exit status.
