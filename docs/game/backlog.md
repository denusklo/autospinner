# Backlog: enemy mechanics and tool work

Unbuilt user requests, one line per item. Built items and dated status logs were removed (git history holds them).

## Enemy mechanics (research done, not implemented; plans in [mechanics-plan.md](mechanics-plan.md))

- a: 寒、雷、炎、陰、陽之氣 (enemy layers and marked runes)
- b: 脈流狀態 (scene rule that limits active skills)
- c: 符石佑律 (what replaces exploded or removed runes). First test: 第四間章 眾生貪婪 › 第六話 欺凌 W1.
- e: L 字限盾 (≥3 groups), not three outlined puzzles. First test: 石碇岩 W2.
- f: 靈罩 (earn a player layer, then account for enemy attacks)

## Tool work (open)

- Freeze probe move-time budget: calibrate from the 2026-12-06 recordings.
- Versioned layouts per game version with an anchor check and a re-tour when stale.
- Read-only tour of uncovered areas: guild, 召喚師基地, 時光旅塔, 訓練所, 元素連鎖, 靈罩塔, 交錯命途, friends, mail, settings, daily dungeons, 地獄遺跡, card upgrade tabs.
- Test speed: parallel runs, fake clocks, cached solver results, split fast unit tests from slow integration tests. Node stays (Bun measured about 2x slower on the solver).
- Demo runs with a weaker team.
- Faster battles: longer routes and higher combo targets once the fast drag profile is calibrated (`--max-path` 30+, larger beam); executor at medium effort with short reports.

Safety rules that stay: PvE-only freezing, no refills or purchases, never withdraw, never resend an uncertain drag.
