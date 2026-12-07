# Backlog: enemy mechanics and tool work

User requests that are not built yet. Keep one line per item. Move an item to "Done" with its commit when it works live.

## Enemy mechanics (research done, not implemented)

Research and per-item plans: [mechanics-plan.md](mechanics-plan.md) (2026-12-06, w1:pF).

| ID | Mechanic | Status | First test stage (from the plan) |
|---|---|---|---|
| a | 寒、雷、炎、陰、陽之氣 (enemy layers and marked runes) | Planned | See plan section a |
| b | 脈流狀態 (scene rule that limits active skills) | Planned | See plan section b |
| c | 符石佑律 (what replaces exploded or removed runes) | Planned | 第四間章 眾生貪婪 › 第六話 欺凌 戰鬥 W1 (15 stamina): 暗之佑律 and 光之佑律 |
| d | (duplicate of b; user said ignore) | Dropped | — |
| e | Three L shapes: L 字限盾 (≥3 groups), not three outlined puzzles | Planned | 石碇岩 W2 (see plan section e) |
| f | 靈罩 (earn a player layer, then account for enemy attacks) | Planned | See plan section f |

## Tool work

| Item | Status |
|---|---|
| 703 orb counter (shadow mode, then auto) | In progress: work order 25 |
| Review page: unanswered filter, pre-filled answers, top buttons | In progress: work order 27 |
| Puzzle solver: exact-shape search | Built (work order 26), review fix in work order 27 |
| Freeze probe move-time budget: calibrate from the 2026-12-06 recordings | Open |
| Card inventory scan and team glossary | Skill built; scan running (2026-12-06) |
| Demo runs with a weaker team | Open, after the team glossary |
| Open Medium review findings (no High): orb counter (25, 2), card numbers (28, 2), stage plans (29, 2), Wi-Fi observer (30, 1) – see phone/screenshots/skill-task-20261203/REVIEW-*-FINDINGS.md | Open |

## Speed-up plan (user request 2026-12-07: battles are far too slow)

Measured: one arena battle took over an hour (about 9 minutes per turn). Cause: every turn passes through the language model several times, plus stops for questions. The drag sends 10 points per cell with 15 ms pauses (about 0.15–0.2 s per cell), so routes were kept short and combos low.

| Step | Work | Expected effect |
|---|---|---|
| S1 (built, work order 29) | Stage plan file: research once before entry, then one entry per wave with enemy skill and solver options (`stage-plan.json`). | No per-turn reasoning about options |
| S2 (built, work order 29) | `turn.py` reads the stage plan and plays every wave with its options; the agent only handles stops. | 9 min → about 10–20 s per turn |
| S3 | Faster drag: fewer points per cell and shorter pauses as an option, calibrated live on a cheap stage, then the default. | About 3× faster drag |
| S4 | Longer routes and higher combo targets once S3 works (`--max-path` 30+, larger beam). | More combos |
| S5 (built, work order 30) | Fewer stops: rune states the user labelled are handled automatically; after-drag check by PNG instead of the screen recorder (no false exit 3 over Wi-Fi). | Fewer questions and uncertain results |
| S6 | Executor runs at medium effort with short reports for routine play. | Faster agent steps |

Safety rules that stay: PvE-only freezing, no refills or purchases, never withdraw, never resend an uncertain drag.

## Game tasks

| Item | Status |
|---|---|
| 回鍋 高階 arena: 10 battles (5 done) | Open, free tickets after the noon reset |
| 回鍋 高階 relics 多重分裂, 淪喪於光芒 | Deferred: rated too hard for team 1-1 |
| Summons | Skipped by the user |

## Done

| Item | Commit |
|---|---|
| Freeze probe 285 (問號轉), 204 (weathering after the step) and 703 (orbs, agent count), live with video | `51e2095`, `327f619`, `79a3aef` |
