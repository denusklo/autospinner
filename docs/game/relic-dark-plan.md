# 淪喪於光芒 地獄級 with team 1-27: damage model, verdict per wave, stops (work order 67, 2026-12-10, not played)

Plan file: `.agents/skills/tos-phone-tour/plans/relic-dark.json` (validated with `stage_plan.py`; every wave is `agent`, the validator allows `ordinary` only for the skills 1926 and 3248). This file is the long form of its notes. A plan never authorizes entry, a skill or a drag. Local evidence (not in Git): `phone/screenshots/arena-task/` (`TEAM-PLAY-PLAN-REPORT.md` section 4, `HIGH-RELICS.md` section 5, `RELIC-RUN-REPORT.md`, `TEAM-ANALYSIS-REPORT.md`, `team-play-drafts/draft-relic-dark.json`) and `phone/screenshots/relic-run/` (the 多重分裂 run; `056b.png` is team 1-27, `055-leader.png` the leader skill).

Marks: **[TEXT]** wiki skill text. **[SEEN]** seen on the phone. **[CALC]** my arithmetic. **[GUESS]** inference, not verified.

## 1. Short answer

| Wave | Enemy HP / DEF | Verdict for a kill in the moves available | Spin only? |
|---|---|---|---|
| W1 尼祿 | 48.7M / 21.8k | **UNCERTAIN** (by move 3 only if the lock penalty does not carry over; nobody has seen the board) | yes |
| W2 加塔諾托亞 | 76.3M / **15,000,000** | **UNLIKELY** | no: 莎娜 (CD 7), enhanced Wood only |
| W3 道羅斯 | 157.2M / 50.4k | **UNCERTAIN, leaning unlikely** (about 3 moves) | no: leader Pandora removes the shocks |
| W4 bar 1 恩莉兒 | 95.6M / 42.2k | **UNCERTAIN** (about 3 moves) | yes: GO to END route |
| W4 bar 2 恩莉兒 | 232.9M / 42.2k | **UNLIKELY** in one move, uncertain in three | no: helper Pandora + 藍寶石 |
| W5 馬杜克 | 129.2M / 39.6k | **UNCERTAIN** (2 to 4 moves) | yes |
| W6 bar 1 撒達 | 98.6M / 63.2k | **UNCERTAIN** (5 or more turns at the 20 percent cap) | yes |
| W6 bar 2 撒達 | 370.6M | **UNLIKELY** | no: 敖廣, exact dragon shape, GO to END, poison |

Three waves are unlikely, five are uncertain (review round 1: W1 is no longer "likely"; it is the first look at an all-locked board and you may stop there). A clear of the whole relic is **unlikely** with this team. An attempt costs 50 stamina and the entry fee; the only prize is one Magic Stone on the first clear and the 高階 row. The user decides whether to enter.

## 2. What the leader skill really says (this changes the old numbers)

The team screen of 1-27 (`relic-run/056b.png`, read from the picture) shows for 萬惡之源 ‧ 災厄: team members ATK, HP and RCV x3.5; move time +2 s always; all runes carry 300 percent of every rune effect; at 5 or more combos team ATK x5 and **fairy ATK x3**. The wiki says x15 for fairies (and the old report's 68,906 used it). The icon in front of "隊伍成員" is the ATK icon, not Dark: the x3.5 applies to the whole team (an earlier note read it as Dark only).

Two Pandoras (leader and helper) give, at 5 or more combos: fairy members 52.5 x 52.5 = **2,756 x ATK**, other members 17.5 x 17.5 = 306 x ATK. All earlier "minimum unit" numbers (5.6e8, 2.8e8, ...) are 25 times too high. [CALC]

Team 1-27 (screen): ATK Water 3,054 (藍寶石 1,137 + 敖廣 1,917), Fire 1,367, Wood 1,507, Dark 1,895 (Pandora); the helper adds another Pandora with the same Dark ATK 1,895 and HP 4,231 [CALC from 1-26: 17,377 - 13,146]. Team HP on the prep screen 16,012 + 4,231, battle HP about 20,243 x 12.25 = **248,000** (the earlier 231k was a guess; read it). CDs on the team screen: Pandora 6, 梅格蘭斯 6, 藍寶石 5, 莎娜 7, 敖廣 4 (full CDs, not the CD at the start).

## 3. Damage really seen in the 多重分裂 run (team 1-26, the same leader)

Dark attackers of 1-26 incl. the helper: 8,073 ATK (6,178 + 1,895). Unit = 8,073 x 2,756 = 2.2e7. Every row is one move that killed the wave; the real damage was at least the HP, so the factor K = HP / unit is a **floor**, never an average (the overkill is not known).

| Wave of 多重分裂 | HP killed in 1 move | Move | K at least |
|---|---|---|---|
| W1 (two enemies) | 31.0M | plain, 8 combos | 1.4 |
| W2 | 62.7M | plain, 7 combos | 2.8 |
| W4a | 73.8M | 7+ combos, no Dark on the first try (see below) | 3.3 |
| W5 | 83.7M | box on, 5 combos | 3.8 |
| W6b | 98.1M | 23 runes | 4.4 |
| W4b | 136.1M | leader Pandora skill + box, Dark 8/8 | 6.1 |
| W6a | 153.1M | helper Pandora skill + shape + shock | 6.9 |

Not every row is a pure Dark move: the W4a kill (`w5set1`) was a 7+ combo move planned without Dark, and W5 and W4b ran with the box. So K is a floor per Dark unit only for the plain Dark rows; for the others the damage also came from other colours, and the true Dark floor may be lower. The verdicts use it with that doubt.

Dark attackers of 1-27 (two Pandoras): 3,790 ATK, unit 1.04e7 = **0.47 x** the unit of 1-26. Scaled floors for 1-27 [CALC]:

- **Plain Dark move, 7 combos:** at least 3.3 x 1.04e7 = **35M**; at 5 combos about 28M (combo factor 2.0 instead of 2.5).
- **Move with a Pandora skill:** the skill's extra attacks use the ATK of the whole team, and the whole team ATK of 1-27 (9,718) equals that of 1-26 (9,535): between 0.47 x 153M = **72M** (all from the Dark runes) and 1.02 x 153M = **156M** (all from the extra attacks). I use 100M as a typical figure, 72M as the floor.
- Other colours (W4 bar 2): Water, Fire and Wood fairies 4,011 ATK, x1.6 with 藍寶石, plus 敖廣 (not a fairy): unit 1.8e7, a plain move at least 60M.

Rules for the verdicts: **likely** = the HP is below the floor of the moves available; **uncertain** = up to three times that; **unlikely** = above. The enemy skill text can lower the damage further (a lock, a cap, DEF): said per wave.

## 4. Per wave

The solver settings are in the plan file (`solver`; for W4 and W6 it holds the flags of bar 1 only: for bar 2 ignore it and use the flags below); the notes there are the short form of the lines below. Flags that the plan cannot carry (`--stop-cell`, `--start/--end`, `--sealed`, `--rearrange --convert`, `--enhanced-cell`) are named here. `spin.sh --help` has the full list. Do not pass `--beam` or `--max-path` to search harder: the solver widens its own search (ladder) and prints `ESCALATE` lines; a pin switches the ladder off.

**W1 負罪役夫 ‧ 尼祿 (2467)** 「首回合鎖定場上所有符石；每消除 1 粒被鎖定的符石，全隊攻擊力減少 20% (發動龍刻脈動視作消除場上的鎖定符石)。每回合發動攻擊時會扣除召喚師 100% 生命力」. 48.7M, init CD 3.
- **Verdict: UNCERTAIN.** If the penalty ends with the move, two plain attack moves are worth 2 x 28M to 2 x 35M = 56M to 69M against 48.7M. Move 1 is spent on the locks. The text 「全隊攻擊力減少 20%」 does not say "that turn": if the loss lasts, moves 2 and 3 do nothing and the first hit (100 percent HP) ends the run.
- **Spin only.** Move 1: `--first-combos max` (clear as many locked runes as possible; the attack is lost anyway, a cleared locked rune becomes a fresh unlocked rune). Moves 2 and 3: the plan flags `--first-wave-have d --first-combos 5+`, planned from a hand board that marks every still-locked rune `x` (cannot dissolve). `--avoid-clear` is NOT used: it is a soft penalty per rune of the listed colours, it does not know which runes are locked, and with all colours listed it only lowers the combos. `turn.py` and `marks.py` read only the Wood glow so far: all 30 runes locked is a state nobody has seen, expect `ask_user`.
- **Box OFF**: its pulse counts as clearing the locks.
- **Read on entry:** every rune glows locked; the enemy HP bar; the three-move clock (first attack after move 3 takes 100 percent HP: a run-ender).
- **Stop:** the enemy above 40 percent after move 2; any state the tools do not know.

**W2 原初潔淨 ‧ 加塔諾托亞 (3451)** 「首回合優先突擊 1 次。將場上的符石變回原始模樣 … 敵人只會受到強化符石的攻擊傷害；若受到非強化符石的攻擊，敵人會反擊自身 100% 攻擊傷害」. 76.3M, **DEF 15,000,000**, entry hit 18,036, counter 72,144.
- **Verdict: UNLIKELY.** Only enhanced runes hurt it and the only Wood member is 莎娜 (ATK 1,507 x 2 with her skill): one enhanced Wood group is worth about 8.3e6 x K = 27M at K 3.3, and **every hit must beat the 15M DEF** (12M left). That needs about six separate enhanced Wood groups in one move. Her CD is 7: after W1 (1 to 3 moves) she is probably not ready, and stalling costs a hit per move.
- **Active:** 莎娜 元素的音韻 (12 s free move, runes touched in the first move become enhanced Wood). Hand run: `--rearrange --convert wood:N`; the reader does not mark enhanced Wood: `--enhanced-cell`. `--first-wave-have-enhanced` cannot run together with `--rearrange` or `--convert` (the solver aborts), so it is not in the plan's `solver`. Clear ONLY enhanced Wood: any plain group is countered for 72k. The leader text 「所有符石兼具 300% 所有符石效果」 might make every rune count as enhanced: [GUESS], unverified, read the live result before relying on it.
- **Read on entry:** 莎娜 CD (portrait dialog, then cancel), HP after the entry hit, the board after the reset.
- **Stop:** CD above 0 or HP below 60 percent: stall (one safe move), never a plain attack.

**W3 悖論創造 ‧ 道羅斯 (1583)** 「首批消除光符石 ⓵ 該回合全隊攻擊力變 0 … 每回合移動符石前，敵人會電擊 3 粒光符石；如有符石被電擊而未被消除時，該回合無法對敵人造成攻擊傷害。被電擊的符石一經觸碰，即時停止移動符石」. 157.2M, DEF 50.4k, init CD 1.
- **Verdict: UNCERTAIN, leaning unlikely.** The skill move is worth 72M to 156M (typical 100M), a plain move 35M: 157M needs the skill move plus two more, about 3 moves, and the enemy acts every move.
- **Active:** leader Pandora (CD 6): removes the shocks, makes the board enhanced team colours and Heart, her own ATK x(1 + shocks removed). Without her, no move does damage unless a cascade clears all three shocks: stall.
- **Touch-ends-move cells:** the 3 shocked Light runes. Use `--stop-cell=C,R+C,R+C,R` (board suffix `s`): the route may END on one and never starts on or passes one (add `--no-end-cell=C,R+C,R+C,R` with the same cells so that it never ends on one either: work order 105, replay-proven only; the plan flags below do not carry it). Plan flags: `--first-wave-no l --first-wave-have d --first-combos 5+`.
- **Read on entry:** Pandora CD, the 3 shocked cells (fresh frame every move: they change), HP.
- **Stop:** CD above 0 and HP below 60 percent. Box optional (then `--sealed`).

**W4 bar 1 智火解析 ‧ 恩莉兒 (3372)** 「首批消除火屬性的連擊 (Combo) 及對敵人發動攻擊，敵人會回復相等於該回合召喚師所造成傷害的血量及反擊自身 100% 攻擊傷害。每回合以指定 (火符石優先) 位置 (綠色漩渦) 開始轉珠及在指定位置 (紅色漩渦) 結束轉珠」. 95.6M, DEF 42.2k.
- **Verdict: UNCERTAIN, about 3 moves** (plain floor 28M to 35M a move). Spin only.
- Flags: `--first-wave-no f --first-wave-have d --first-combos 5+`, and `--start c,r --end c,r` from the GO tag and the red spikes of a fresh frame each turn (`marks.py` reads both; the drag is accepted only from GO to END). Whether 5 combos fit a fixed start and end is not known.
- **Read:** the two marks, HP. **Stop:** a mark not read, no plan with 5 combos, bar above 50 percent after 3 moves.

**W4 bar 2 恩莉兒 (3674)** 「敵人首次攻擊變為 CD 1。同時消除「水、火、木」強化符石 ⇒ 才能對敵人造成傷害 … 首批消除光或暗符石 ⇒ 敵人承受傷害變為 1 … 敵人所受傷害減至 10%；只有敵人置身在點燃狀態，才會對其造成完整攻擊傷害」. 232.9M.
- **Verdict: UNLIKELY in one move** (helper Pandora skill + 藍寶石 ignite + enhanced W/F/G: about 60M from the runes + the extra attacks, 140M to 200M in all), **uncertain in three** (ignite lasts 3 turns; below half HP the enemy hits twice).
- **Actives in one move:** helper Pandora (all runes enhanced) and 天穹倒影 ‧ 藍寶石 (ignite, fairy ATK x1.6). Flags: `--first-wave-have w,f,g --first-wave-have-enhanced w,f,g --first-wave-no d,l --first-combos 5+` (the enhanced reader marks Water and Fire; Wood needs `--enhanced-cell`). The extra attacks must be Water, Fire or Wood, never Dark.
- **Read:** both CDs (藍寶石 CD 5 full, start unknown), ignite on the enemy, the enhanced board. **Stop:** bar 2 above 40 percent after the big move.

**W5 厲火法典 ‧ 馬杜克 (3690)** 「隨機將 4 個位置轉化為火屬幻變空間，經過幻變空間的起手符石會轉化為火符石 … 首批消除火符石 ⓵ 該回合全隊攻擊力變 0」. 129.2M, DEF 39.6k, init CD 1.
- **Verdict: UNCERTAIN, 2 to 4 moves** (a plain move is at least a quarter of the HP). Spin only: `--first-wave-no f --first-wave-have d --first-combos 5+`, route off the four marked cells (new state: `ask_user` first). Both Pandora skills are probably on CD (used at W3 and W4).
- **Stop:** a mark not read; Fire in the first batch of the dry plan.

**W6 bar 1 心靈崩解 ‧ 撒達 (3719)** 「首批消除 指定或 ±2 連擊 (Combo)，才會對敵人造成攻擊傷害 … 達成指定連擊數，敵人不會發動攻擊 … 移動符石時間變為 4 秒 … 每回合攻擊最多只能造成敵人生命力 20% 的傷害 (主動技除外)。霧化第 3 橫行的符石位置」. 98.6M, DEF 63.2k.
- **Verdict: UNCERTAIN.** At the 20 percent cap a normal move kills in 5 or more turns, the enemy acts every turn, about 21k a hit, up to 3 more hits when the combo count is far from the target. A Pandora skill is exempt from the cap, so one ready skill move (72M to 156M) may kill it: [GUESS], the text says 「主動技除外」 and the extra attacks may or may not count as the active.
- Flags: `--first-combos 5 --first-wave-have d` (exactly 5 is inside the window of every target 3 to 6; the shield counts first-batch combos). Move time: the plan has 7 s; here the wave says 4 s (+2 s from the leader, [GUESS]): pass `--move-time-ms 6000` to be safe. Row 3 is fogged: a hidden rune needs `ask_user`.
- **Stop:** HP below 50 percent; the target number is shown during the move only, exactly 5 needs no read.

**W6 bar 2 撒達 (3720)** 「以指定形狀消除龍族強化符石 (不可連同形狀旁邊的符石) 才會對敵人造成攻擊傷害。每回合以指定 (暗符石優先) 位置 (綠色漩渦) 開始轉珠及在指定位置 (紅色漩渦) 結束轉珠 … 所有成員中毒，每回合扣除召喚師 90% 生命力，直至敵人死亡」. 370.6M. (The wiki text of 3720 has no shot rows; those belong to 極光 23.)
- **Verdict: UNLIKELY.** At most 72M to 156M a move against 370.6M: three or more moves, but the poison takes 90 percent of the HP every turn (about 224k of 248k on the first tick, dead on the second unless healed; the 28,957 hit comes on top). One shape group is also all the damage the shape allows.
- **Active:** 敖廣 真龍懾勢 (dragon enhanced runes, move time 20 s). Shape plus GO to END: `autospin.js --puzzle auto --dry` and a hand check; no tool combines shape with start and end. Helper Pandora full heal only if not spent.
- **Before this bar the user decides** (the run can be stopped at bar 1 with the stage unfinished only by dying: never withdraw).

## 5. Lessons of the 多重分裂 run that apply

1. **A wave-1 skill can reset all CDs** (2430 in that run): after it all CDs were full, and W3 needed three stall moves (one hit of 108,150, HP 212,919 to 104,769). Nothing in 淪喪 W1 text resets CDs [TEXT], but read every CD at entry and again after any wave that took more moves than planned. **The start CDs of this team are unknown** (the screen shows the full CD: Pandora 6, 莎娜 7, 藍寶石 5, 敖廣 4).
2. **The box (龍脈儀 / 潘朵拉盒子) is a one-shot safety net**: three turns, six extra combos per combo, but the outer columns cannot clear (`--sealed`; only 20 cells clear). It killed W4b (136.1M) and W5 (83.7M) there. Use it for one hard wave, never on W1 (its pulse clears locks), never with an exact shape or start and end in the outer columns (W4 bar 1, W6 bar 2), and not with `first-runes` counts. The best single use here is W4 bar 2 or W3 (both enhanced and combo-hungry); decide with the user before entry.
3. **A route that ends on a touch-ends-move cell** reaches more than one that avoids it: in the 多重分裂 W6b the working route ended on a shot cell (22 runes inside rows 1 to 3, exactly 23 with the last step into the shot cell). Here the shocked Light runes of W3 are such cells: `--stop-cell`. Marks that animate (sticky, shock, lock glow) were refused by the per-pixel answer store; the kinds recogniser (work order 62) accepts a known kind with a user answer for that state: ask the user about `shot`, `blessed`, `thorn` before the run if they can appear.
4. **Pressing 確定 on 戰鬥準備 before reading the 預設隊伍 tab** entered the stage with the wrong team once. Read the tab first, then press.
5. **A move meant as a dry check sent a drag** (a `drag.py` call without `--dry` accepted a puzzle plan). Use `spin.sh --dry` / `--dry` flags and read `actions.log` after each call.
6. **The guard refuses enhanced and sticky cells** (a per-pixel answer never matches an animated glow). The commander's exception rule covered it in that run; the kinds recogniser (work order 62) and `--enhanced-cell` are the merged answers, not yet proven live.

## 6. What the tools can and cannot do for this stage

- Can: exact first-batch combo count (`--first-combos 5`), exact rune count (`--first-runes`), colours that must clear enhanced (`--first-wave-have-enhanced`, Water, Fire, Light, Dark and Heart are read, Wood is not), touch-ends-move cells (`--stop-cell`, `--stop-rows`), `--avoid-clear` for locked runes, `--start/--end` from the marks, its own search escalation, STATUS lines after each move, drag profile by transport (USB `fast-hold`, Wi-Fi `wifi-hold`).
- Cannot: spin-only play of W2, W3, W4 bar 2, W6 bar 2 (skills and enhanced identity), a shape together with start and end, the fogged row 3, the four marked cells of W5 until the user has answered once, `turn.py` for any wave (all waves are `agent`: handoff).
- The wave book (`turn.py --plan`) has no references for this stage: do not use `turn.py` here; use `spin.sh` and `drag.py` per move with `TOS_WAVE=n/6`.

## 7. Order of play

Entry (after the user's approval): 預設隊伍 tab, team 1-27, official Pandora helper, fee, slots. Before move 1: open every portrait dialog (no turn used), write down all CDs. W1 three moves. W2: stall or 莎娜. W3: Pandora. W4 bar 1, bar 2. W5. W6 bar 1, then the user decides about bar 2. After a failed wave there is no second attempt without a new approval.
