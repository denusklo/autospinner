# Tower of Saviors game knowledge

Index of what exists. A historical observation is not proof of what is on the phone now.

| Question | Where to look |
|---|---|
| Safety rules, navigation, stage research | [Phone tour skill](../../.agents/skills/tos-phone-tour/SKILL.md) |
| Where is a city control or event? | [places.json](../../.agents/skills/tos-phone-tour/layouts/2026.700/places.json) (version in `layouts/CURRENT`) |
| Plan a stage | `stage_plan.py --help` and the [JSON Schema](../../.agents/skills/tos-phone-tour/plans/schema/stage-plan.json) |
| Shield settings, guarded drags, arena, rune states | `spin.sh --help`, `drag.py --help`, `turn.py --help`, `known_states.py --help` |
| Backpack, duplicates, card operations | [Backpack skill](../../.agents/skills/tos-backpack/SKILL.md) |
| Card inventory and team candidates | [Team glossary skill](../../.agents/skills/tos-team-glossary/SKILL.md) |
| A touch ends the move (shot rows), exact first-batch rune count, enhanced runes | [rune-states.md](rune-states.md), `spin.sh --help` (work order 61) |
| 淪喪於光芒 地獄級 with team 1-27: damage model, verdict per wave, stops | [relic-dark-plan.md](relic-dark-plan.md), plan `plans/relic-dark.json` (work order 67) |
| How many combos should the solver aim for? Default policy, benchmark of the recorded boards (work order 70) | [combo-policy.md](combo-policy.md), `solver_bench.py --help`, `spin.sh --help` (COMBO POLICY) |
| Arena defender skill icons: what `turn.py` reads next to the enemy and what it does for each kind (work order 72) | [defender-icons.md](defender-icons.md), `defender_eval.py table`, `turn.py --help` (DEFENDER SKILL ICON) |
| A judge model answers a rune question first, the user confirms later: modes, provisional answers, what they may open per device class, benchmark (work order 76) | [judge.md](judge.md), [judge-benchmark.md](judge-benchmark.md), `ask_user.py --help`, `judge.py --help` |
| Puzzle shields | [puzzle-shield.md](puzzle-shield.md) |
| What do the rune states mean (frozen 冰封, iced 凍結, yellow position brackets, race rune, hurricane, glass shield 加護 and what a wave does with it ...)? | [rune-states.md](rune-states.md) |
| What is built, proven live or open; unbuilt mechanics | [backlog.md](backlog.md), [mechanics-plan.md](mechanics-plan.md) |
| What does the solver do today? | [algorithm.js](../../algorithm.js), [verify.js](../../verify.js) |
