# Stage record, 2026-12-03 and 2026-12-04

The table separates completed battles from wiki research. HP and DEF are the largest listed values for one enemy or bar. They are not wave totals. Check the current title, difficulty, costs, NEW/CLEAR, and available backpack space before entry. A first-clear reward is not a repeat reward. Evidence links under `phone/screenshots/` can be local-only.

## Completed battles

A = 活動 › 古神遺跡 › RECOMMENDED. R = 活動 › 遺跡特許 › 地獄遺跡. Costs are per entry. The three A stages had a published end date of December 6 at 23:59. Do not assume they are still open.

| Date | Name and path | Stamina and other cost | HP / DEF | Skills and settings used | Result and evidence |
|---|---|---|---|---|---|
| Dec 3 | A › 戀愛的預感 | 20 | 100 / 10 | Two waves, no listed skill. `--first-combos=5+` | One first-clear stone and a draw ticket. [Log][love] |
| Dec 3, 4 | A › 世界孕育的奇蹟 I | 20 | 100 / 10 | Four waves, preset team. `--first-combos=5+` on the first clear. | One first-clear stone. Two repeats gave no new stone (3/5 toward the first milestone). Entry 4 stopped at 907/905 cards. [Log][world1], [repeats][second] |
| Dec 3 | A › 世界孕育的奇蹟 II | 30 | 100 / 10 | Four waves, preset team. `--first-combos=5+` | One first-clear stone. [Log][world2] |
| Dec 4 | R › 親吻斷頭台 › 一秒分離術 地獄級 | 50 + 250,000 coins (from balance and receipt) | 36,795,450 / 28,490 | 2400: frozen Hearts and non-Machine CD reset. 581: seven **total** combos on the enemy attack turn. `--sealed 0,5 --first-combos max` with 潘朵拉盒子. | Both bars cleared. One stone, 17,832 coins. Three inner groups predicted 21 counted combos. Actual total not recorded. [Receipt and plan][second] |
| Dec 4 | R › 質量世界的支配 › 天體運行的規律 地獄級 | 50 + 250,000 coins (listed and reconciled) | 97,605,460 / 69,150 | Locks, shocks, two-second moves, enhanced outline, and Light restrictions. See the wave table below. | Six waves, two boss bars, one stone, 29,750 coins, 5,000 EXP, one Lv. 1 card. [Price][price], [clear][clear] |

The three A first clears cost 70 stamina and gave three stones in total. The first clear of 戀愛的預感 each day also gave a ticket under the published rules. The World I and II schedules listed two 神木之芽 at five clears and two more at ten. A 神木之芽 is not a Magic Stone. The relic fee applies on entry, not only on victory. Stamina approval does not authorize the coin fee.

## 天體運行的規律: plan versus result

Team 1-1 used the official 希望吞蝕 ‧ 潘朵拉 helper. The pair had 205,643 battle HP. At five total combos, the leader pair gives Elves a 2,756.25× attack factor. Below five it gives 12.25×. If no 災害 cell dissolves, the team rule adds 5× and bypasses the specified shape shield. A damage estimate alone does not establish a clear.

| Wave | Skill and stats (HP / DEF) | What happened on the completed entry |
|---|---|---|
| 1 水 | 1750. 14,605,630 / 24,080. The enemy locks all starting runes. Each cleared lock reduces team attack by 20%. 龍刻脈動 counts as clearing the locks. | The first move left seven locks. Turn 2 cleared them. The enemy hit for 13,806. Turn 3 cleared the wave. Locked runes move and match. Do not mark them `!`. |
| 2 木 and 光 | 651: 8,364,170 / 7,260. 787: 8,256,430 / 7,390. Attacks change rows or columns to Wood or Light. | The team targeted Light first. |
| 3 光 | 866. 17,695,410 / 35,830. Two shocks. Touch stops the route. An uncleared shock cancels damage. | The preview and live board confirmed shocks despite an older notice that listed no skill. The route matched shocked Dark and Heart without contact. [Plan][shocks] |
| 4 木 and 水 | 3176: 13,867,930 / 8,140. First-batch Water heals the Wood enemy and triggers a counter on attack. 38: 13,728,470 / 8,090. Two-second move limit. | The team targeted Water. An eight-step route avoided first-batch Water and predicted five combos with cascades. |
| 5 木 | 2563. 15,906,340 / 28,410. Exact enhanced outline. At CD 0 the enemy takes 100% HP, ignoring reduction and willpower. | The outline reached the right edge. 潘朵拉盒子 sealed the outer columns. The team bypassed the shape with the 災害 rule. It did not complete the outline. |
| 6a 光 | 3157. 39,180,630 / 69,150. Entry hit and three Light columns. Light cannot dissolve. Light explosions increase the next attack. | With the box active, the leader used Dark. The plan had no Light match. |
| 6b 光 | 3159. 97,605,460 / 69,150. A shot column stops movement on contact. First-batch Light cancels team attack and adds enemy hits. | The helper used Dark. The 20-step route avoided the shot column and all first-batch Light groups. Complete. |

**Opening plan, not a measured formula:** Use `--board FILE --dry --first-combos max` to remove locks before damage matters. The earlier plan predicted 22 clears. The planning estimate subtracts 20 percentage points per lock, including cascades. The exact stacking rule was not measured. On the next turn, inspect the remaining locks and prefer five combos with Dark and few locks. The flags do not count locks. Do not reuse an archived path. [Lock analysis][locks], [executed turns][clear].

## Team 1-1: active skills and gauge

The following CDs are remaining/full in the saved 一秒分離術 final-bar dialogs, not a current readiness check. None was ready then. Inspect each portrait after a reset. [Six dialogs and skill records][team].

| Slot | Card and active | CD | Effect relevant to planning |
|---|---|---|---|
| 1 and 6 | 希望吞蝕 ‧ 潘朵拉: 絕望的詛咒 ‧ 吞噬 | 5/6 each | Heals, replaces the board with enhanced team-color and Heart Elf runes, and adds attacks of the selected type. The team had no Light member. |
| 2 | 奏響世界之音 ‧ 莎娜: 元素的音韻 | 6/7 | Gives 12 seconds of free movement. Touched runes become enhanced Wood Elf runes. Wood and Elf members ignore 三屬盾 and 五屬盾. |
| 3 | 妖舞焰花 ‧ 芙拉: 婀娜舞姿 | 5/6 | Gives Elves 1.6× attack and recovery. Equal base recovery also enhances touched Elf runes and extends the effect to three turns. |
| 4 | 情深狐思 ‧ 蘇妲己: 傾國傾城 · 魅術 / 醉迷眾生 | 4/5 each | First skill: 20 seconds of free movement and enhanced Elf runes. Second skill: one turn of evasion for an all-Elf team. |
| 5 | 藍海魅槍兵 ‧ 丹尼絲: 妖族紋章 | 4/5 | Explodes the selected type, replaces it with other types, and extends movement to 12 seconds. |

**潘朵拉盒子** is a turn-start 龍脈儀 team ability, not a portrait skill or ordinary 龍刻脈動. The pair starts with a full gauge under the team rules. Inspect the gauge before use. For three turns, the outer columns cannot dissolve or explode. Each real combo adds six counted combos. Use `--sealed 0,5` on the dry board plan only while the box is active. An Elf mark alone is not enhancement. The helper's equipment was 【001】虛之狂暴龍紋. [Ability dialog][box].

## Other routes inspected on December 3

These are research results, not completed battles or current offers. No solver settings or victories were recorded for the rows below. See the [dated comparison and its wiki sources][options]. Check full titles on 詳細: the 高階 task preview clipped three names.

| Path and stage | Stamina | Max HP / DEF | Relevant skill, reward, or limit |
|---|---:|---|---|
| 以諾時代 › 以諾塔 › 解開第一階段封印 (classic) | 2 (final) | 13,000 / not verified | Defeat the guards first. The list showed CLEAR. No new seal entry. |
| 古神遺跡 › SPECIAL › 週四資源關 | 25 | Not verified | Three waves, preset team. The saved list showed CLEAR. |
| 大型活動 › 2026 十二月挑戰 LV.1 / LV.2 / LV.3 | 10 each | LV.1: 212,350 / 3,620. LV.2: 41,047,460 / 384,000. LV.3: 2,582,401,230 / 7.6M | LV.2 requires exactly 13 first-batch runes. No Magic Stones in the listed LV.1 to LV.10 rewards. |
| 大型活動 › 元素連鎖 › 阿斯嘉特的寶庫 | 40 | Varies by tile, not verified | Three connected tiles of one attribute trigger chain rewards. A direct stone reward is not verified. |
| R › 樹琴的濟世弦音 › 贖罪的苦行 | 50 + coins | 146,271,900 / 36,540 | Restricted shape. First-batch Wood heals the final boss. |
| R › 國王所背負的重擔 › 多重分裂 | 50 + coins | 153,087,560 / 158,010 | Shape and counters. The final bar requires 23 first-batch runes. |
| R › 在永絕的黑暗中 › 淪喪於光芒 | 50 + coins | 370,593,670 / 15M | Four-second move limit, then enhanced Dragon shape, start/end marks, and 90% poison. |
| 大型活動 › 初心試煉塔 | Not verified | Not verified | Rotating training stages. No first-clear stones under the published rules. |
| 大型活動 › 靈罩塔 › 諸神遺落的意志 | 30 | Lv.1: 410T / 850M. Lv.2: 610T / 850M | Specified squares. Five stones only at Dark Lv.2, the last of ten stages. |
| 古神遺跡 › 不容褻瀆的公義 / 窺探天際的眼睛 | 60 / 50 | 772T / 2.1B and 719T / 1.25B | First: Gods or Dragons and a Wood square. Second: 30 turns and rust after active skills. |

Other 古神遺跡 banners in the same list are below. These values came from the stage tables, not live battles. An announcement does not prove that a reward is unclaimed. The December maze 世界樹底的沉淪與復甦 had its own reward pool. Do not substitute a different difficulty, event, or purchase for a named task.

| Limited stage | Stamina | Max HP / DEF | Distinguishing condition |
|---|---:|---|---|
| 凝結生機的果實 | 40 | 18.6T / 75M | Final shield requires at least 13 combos. |
| 啃蝕根基的雙影 | 40 | 19.8T / 90M | Final shield requires at least 13 combos. Five clears give two 神木之芽. |
| 極光下的守護者 | 40 | 195T / 830M | At least seven first-batch attribute groups. Light runes cost HP. |
| 陷入絕望的永夜 I / II | 40 each | 182T / 650M | Light members give soul points. One first-clear stone after II. |
| 腐蝕生命的幽暗 I / II | 40 each | 191T / 580M | Fire members give soul points. One first-clear stone after II. |
| 萬箭穿心的戰場 I to V | 40 each | 186T / 580M | Gods of the specified attribute only. One first-clear stone for the set. |
| 聖地守門人的重任 地獄級 | 50 | 388T / 860M | 30 turns. A first-batch cross costs HP. No healing. |
| 龍血融鑄的鎧甲 夢魘級 | 50 | 719T / 1.4B | 30 turns. First-batch 3×3 Light square. |

[love]: ../../../../phone/screenshots/stones-run-20261203-214304/love/actions.log
[world1]: ../../../../phone/screenshots/stones-run-20261203-214304/world1/actions.log
[world2]: ../../../../phone/screenshots/stones-run-20261203-214304/world2/actions.log
[second]: ../../../../phone/screenshots/arena-task/STAMINA-2-REPORT.md
[clear]: ../../../../phone/screenshots/arena-task/CELESTIAL-REPORT.md
[price]: ../../../../phone/screenshots/celestial-20261204-0735/price-after.jpg
[shocks]: ../../../../phone/screenshots/celestial-local-20261204-0919/w3/plan.log
[locks]: ../../../../phone/screenshots/arena-task/CELESTIAL-W1-PLAN.md
[team]: ../../../../phone/screenshots/arena-task/TEAM-SKILLS.md
[box]: ../../../../phone/screenshots/pandora-20261204-002729/gauge-after.jpg
[options]: ../../../../phone/screenshots/arena-task/STONES.md
