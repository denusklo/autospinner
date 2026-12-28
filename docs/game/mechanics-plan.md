# PvE mechanics: probes and tool requirements

**Start with `嶄新時代 › 第四間章 眾生貪婪 › 第六話 欺凌 戰鬥` W1** (15 stamina; the same entry gives both 暗之佑律 and 光之佑律). For three Ls use 石碇岩 W2. Neither needs a held move.

**Status (work order 75):** the rule side of a to f is built behind the wave field `mechanics` (no field, no change); no saved frame shows any of them, so there is no screen reader and the operator gives the on-screen values (`turn.py --mech-read`). Nothing is proven live: [backlog.md](backlog.md) (Durable facts) has the rule side, the open tests are the GitHub issues #47 and #48, `python mechanics.py --rules` prints the quoted rule texts.

Notes: enemy IDs are `ES`, scene IDs `WS`. `0` coins means no published entry fee, not a live quote. Event dates are published windows, not proof of access. Stage lists with HP and costs were removed as dated history; look them up on the wiki. Existing tools: `spin.sh --help` and `drag.py --help`, [puzzle guide](puzzle-shield.md). No phone, new battle frames, implementation or spending in this plan. Recognition needs labeled examples before use.

## a. 寒、雷、炎、陰、陽之氣: enemy layers and marked runes

Each six-ID aura range means 5, 10, 15, 20, 25, 30 entry layers; each mark range means 水、火、木、光、暗、心, in order. Use the paired mark, not the aura name, to select the color. At zero the aura disappears **at turn end**, not on the last match.

- 寒 ([7849–7854](https://tos.fandom.com/zh/wiki/敵人技能/7849), marks 冰炎印記 7855–7860): runes cannot be converted, exploded or removed, and only first-batch runes can be cleared. Maximize marked first-batch clears; do not plan for cascades.
- 雷 ([7861–7866](https://tos.fandom.com/zh/wiki/敵人技能/7861), marks 除雷印記 7867–7872): each attacking or hitting member takes 1,000,000 damage and gets permanent 觸電 (no active skills or rune effects). Refuse a hit without a verified survival plan.
- 炎 ([7873–7878](https://tos.fandom.com/zh/wiki/敵人技能/7873), marks 消炎印記 7879–7884): shields fail, the enemy ignores reduction and willpower, and its death costs the summoner 100% HP. Do not kill until the aura disappears.
- 陰 ([7407–7412](https://tos.fandom.com/zh/wiki/敵人技能/7407), marks 淨化印記 7413–7418): members are bound (no gauge, active or 龍刻 skills). Use normal marked matches, not an active or the gauge.
- 陽 ([7419–7424](https://tos.fandom.com/zh/wiki/敵人技能/7419), marks 淡化印記 7425–7430): damage is nullified and heals the enemy. Save damage skills for the next turn. Unlike the other families, the 淡化 text does not say its marks clear after summoner death.
- **Recognition and timing:** read the enemy badge and layer numeral, the mark on each rune, its base color and the affected portraits. Compare idle, first clear, turn end and the next idle. Predict one layer per actual marked rune and compare the counter. An ordinary rune of the same color is not evidence. No held-step freeze.

## b. 脈流狀態: a scene rule that limits active skills

Scene records WS10922–10927 are **not enemy IDs**. A member whose attribute differs from the current flow cannot use its active skill; white flow is neutral (not Light). WS10922 flow becomes the caster's attribute; WS10923 the attribute other than the caster's; WS10924 and WS10925 follow a counter rule; WS10927 is random; WS10926 is covered in d. The flow resets to white when the summoner dies.

- **Recognition and plan:** read the scene panel (`SKI1598`), the current white or elemental flow and the ready portraits. Do not infer flow from rune colors or a dim portrait alone. Record before and after one eligible cast. Plan the active order before the drag and read the state again after each cast and wave change. No move freeze.
- No permanent low-cost stage is confirmed; the known low-HP stages were event or monthly stages that ended.

## c. 符石佑律: what replaces exploded or removed runes

ES7926 replaces all removed and exploded runes with random types at entry, at each turn end and after each active skill. ES7920–7925 are the fixed 水、火、木、光、暗、心 versions. An explicit 無視「佑律」 exception exists; do not assume Pandora or 丹尼絲 has it. The rule does **not** say an ordinary dissolve, conversion or skill rerolls every cell.

- Recognize the enemy icon (`SKI1600` random, `SKI1601–1606` fixed) and the replacement colors.
- **Plan:** record the settled board, use one known removal or explosion, then read the board again before the drag. Compare affected and unaffected cells. For random replacement, do not reuse a dry route or predict the new layout. No held-step freeze.
- First test: 第六話 欺凌 W1 (7924 Dark) and W3 (7923 Light). Repeatable comparison: 攻略第四層 III › 第十一話 被囚禁的狼 W1 (two enemies, both 7924). The only stage with 7926 found was a May 2026 event that ended.

## d. Duplicate 脈流狀態: rotating flow or a required-flow damage shield?

One testable distinction: **WS10926 脈流 - 五屬** rotates the flow through the five attributes when a member casts from white; matching runes does not select it. A different mechanic is [ES7935–7940](https://tos.fandom.com/zh/wiki/敵人技能/7935) (非白芒／非水屬… 脈流 - 弱攻): the enemy takes damage only while the field flow matches, so it tests the **field state**, not the attacker's attribute or a rune match. 龍刻脈動 is the separate player gauge.

No indexed PvE stage has ES7935–7940, so no wave, cost or HP is verified. Do not spend to test it on a WS-only stage. **Plan:** read the required-flow badge (`SKI1557–1562`) separately from the current scene state and compare them before estimating damage. If a named stage has both, capture one matching and one non-matching outcome without a bypass, on settled frames (no freeze). Keep this detector unverified until then.

## e. Three Ls: L 字限盾 (≥3 組), not three outlined puzzles

[ES7281](https://tos.fandom.com/zh/wiki/敵人技能/7281): the enemy takes damage only if ≥3 groups of five runes in an L shape are cleared in the first batch; otherwise damage becomes 1. ES7279/7280 require one or two; color variants 7284 水、7287 火、7290 木、7293 光、7296 暗.

- Read the icon (`SKI1301`) **and the count**; there need not be an outline. Form at least three separate L groups of five runes in the first batch (example `X../X../XXX`). Each group is one color; the colors need not differ. Cascades and bonus combos do not count.
- **In a stage plan (issue #192):** `"mechanics": {"l-shield": {"groups": 1 to 3, "colour": "light", "shape": "T"}}`. `colour` and `shape` can be left out: any type, and L. `turn.py --plan` gives the solver `--l-groups` for an L and `--shape-groups` for a T or a + (T字限盾, 十字限盾), and a second count of its own must find the shapes before the touch. T and + are proven live with the app (2026-12-28), and not yet with `turn.py`.
- **Live, 2026-12-26: ten moves of the app with `--l-groups=3`** (work order 174). Each first batch had three real L shapes, the three L of the enemy were gone after it, and the damage was never 1.
- **Tool gap:** `--puzzle auto` reads one closed gold outline and `--puzzle cross` tests a plus; neither counts free-position L groups. Enumerate the four rotations of a three-by-three corner (arms 3+3, shared elbow), simulate the first batch, reject overlap, merged groups and any sixth connected matched cell, and apply the required color to each group. No freeze.
- **Acceptance for a detector:** an offline positive board plus negatives (two Ls, a six-rune group, a third L only after a cascade), compared with the screenshot. Never validate it with a shape bypass or sealed outer columns. Suitable fixtures belong in `phone/test-puzzle-route.js`.
- Shortest route: 攻略第四層 III › 第十五話 石碇岩 W2 (7281, also 技能封鎖 and 每回轉化⏵五屬均分).

## f. 靈罩: earn a player layer, then account for enemy attacks

A first-batch group of a specified square (3×3 for WS10902–10908, 4×4 for WS10909–10915) of the specified type earns **one** layer (cap 99), not one per rune. [ES7800–7809](https://tos.fandom.com/zh/wiki/敵人技能/7800) remove 1 or more layers per enemy attack; at zero layers the summoner loses 100% HP (7800; higher IDs remove more). Do not assume an initial balance or a grace hit at zero.

- **Recognition and plan:** read the square size and color, the player layer counter, the enemy drain badge (`SKI1538`) and CD. A gold outline is not required. Search exact first-batch monochrome squares. Forecast `min(99, current + earned) − total due drains`; do not rely on a result ≤0. Record before the match, after the gain and after each attack. No held-step freeze and no automatic drag.
- The best low-HP training stage found (早上晨練 ‧ 妖精 W1, 靈罩塔) ended on Jan 11, 2026.
