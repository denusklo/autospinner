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
| Enemy skill glossary: exact text, what the move must do, flags that worked, tool status, proof status. Search: 首消 N 粒數盾, 強化盾, ≥N 粒符石盾, 連擊相等盾, ≤N 連擊盾, 迷霧, 霧化, fog, 指定連擊, ±2, 20%, 起結有序, GO, END, 指定形狀, 龍族強化符石, 中毒, 90%, 火幻變空間, 光符石加護, 光連擊零化, 暗連擊零化, 全消木盾, ≥12 連擊盾, 首消 ≥5, 首消 ≥6, 反首消, 20 次受擊護盾, 消水禁咒, 魂暈, 陰之氣, 淨化印記, 攻前盾 (work order 83) | [enemy-skills.md](enemy-skills.md) |
| Team profiles (one JSON file per team: 1-28, 1-1, 1-29, 1-30, 新手適用, P2 十香, P3 狂三, P4 聖果使命): index, reading rule (numbered), what each team does to the board, ignores proven / greyed / proven not, actives, `--team ID`, pre-entry check (work orders 83 and 87) | [preset-teams.md](preset-teams.md), files `.agents/skills/tos-phone-tour/teams/`, `team_profile.py --help` |
| 古神遺跡 and 遺跡特許: NEW and CLEAR marks, CLEAR 39 / 275, coin fees 200,000 / 250,000 / 500,000, which first clear gave a Magic Stone, stamina, stages left (work order 83) | [relics.md](relics.md) |
| 強化合成 quantity selector, Exp x 1.5 x 1.13, fee = Lv x 100 x materials, 異空轉生 (妲己 2770, 魅果精靈, 異轉 stage 收斂利爪的妖狐, 天狐狂姿 2963, 異力轉換) (work order 83) | [cards.md](cards.md) |
| The same reading and the same plan on every machine: the split and the threads of the solver, the enlarged half-size frame, what still depends on the machine (work order 134) | [platforms.md](platforms.md), `phone/test-split-134.js`, `phone/tools/native_frame.py` |
| Touch route for the 心動值 teams: many touches of chosen columns in one move, the touch rule that is NOT proven, the probe, the route budget (work order 88) | [touch-route.md](touch-route.md), `touch_budget.py`, `autospin.js --touch-route` |
| Puzzle shields | [puzzle-shield.md](puzzle-shield.md) |
| What do the rune states mean (frozen 冰封, iced 凍結, yellow position brackets, race rune, hurricane, glass shield 加護 and what a wave does with it, fog cell, eye badge, slashed Water no_solvable, 淨化印記 ...)? | [rune-states.md](rune-states.md) |
| Where the open tasks live (GitHub issues, labels, privacy rule), the user's standing rules, durable facts | [backlog.md](backlog.md) |
| Unbuilt enemy mechanics (probes and tool requirements) | [mechanics-plan.md](mechanics-plan.md) |
| What does the solver do today? | [algorithm.js](../../algorithm.js), [verify.js](../../verify.js) |
