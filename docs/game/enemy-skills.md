# Enemy skills: glossary (work order 83, facts of 2026-12-13)

One entry per skill. Search for the Chinese name. Status words: **phone-proven** (seen on the real phone), **emulator-proven**, **wiki, unverified**, **text only** (read, never played), **guess**. "Move" = what the move must do. Evidence is local and not in Git (`phone/screenshots/`); the report names the file. Stage and team facts: [preset-teams.md](preset-teams.md), [relics.md](relics.md). Rune looks: [rune-states.md](rune-states.md). Rule side of the five wiki mechanics: [mechanics-plan.md](mechanics-plan.md). Arena defender icons: [defender-icons.md](defender-icons.md).

Source key: SAT = `phone/screenshots/arena-task/SAT-REPORT.md`; FOG = `phone/screenshots/arena-task/EMU-FOG-REPORT.md`; PRESET = `phone/screenshots/arena-task/PRESET-RUN-REPORT.md`; RLIST = `phone/screenshots/arena-task/RELIC-LIST-REPORT.md`; s2, s3, s4 = `phone/screenshots/preset-run/s2` to `s4`; DY = frames in `phone/screenshots/daji-yizhuan/`; DYR = `phone/screenshots/arena-task/DAJI-YIZHUAN-REPORT.md`.

## Position and view

### 迷霧 / 霧化 (fog)
- Text, relic 撒達 bar 1: 「霧化第 3 橫行的符石位置。」 Nothing about moving, touching, dissolving or end. (SAT)
- Text, creator list: 【迷霧】 隨機霧化 2 / 4 / 6 / 8 / 10 個位置; 【迷霧符石轉水】 to 【…轉心】: 回合結束時，將霧化位置的符石轉化為 水/火/木/光/暗/心符石. No row fog in the list. (FOG)
- Look: a grey cloud over a cell. The colour shows only faintly. On a 10-cell board the cloud spilled onto 3 neighbour cells; fog in row 0 spills over the HP numbers.
- **Emulator-proven** (stage 自設關卡 slot 01, skill 迷霧 10 個位置; FOG part 1): the fog is on the CELL, not on the rune. A fogged rune can be moved (it shows at once on the new cell). A rune that lands in a fogged cell dissolves normally in a group. Touch, move or match does not clear fog. The same cells stayed fogged for 4 turns. The fog went away when the enemy died.
- **Phone**: row fog of 撒達 was never touched. The moves stayed in rows 0 and 1. The row did not change, did not refill, and was gone after bar 1 died (SAT, lesson 3). Move, dissolve and turn behaviour of fog on the phone: **not seen**.
- Move: no rule from the skill. Fog hides colours: plan only from cells you can read. Phone-proven way: keep the route out of the fog row.
- Tools: the reader names fog cells `special` or `Dark+` and refuses them (`unknown_or_special_cell`, no kind `fog`). `autospin.js --check` on a fogged board: exit 1 `board did not settle`. Hand board: token `hx!` keeps a cell never moved and never dissolved; `h!` alone does not stop the solver (SAT). No user answer for fog exists. Frames for a future kind: `phone/screenshots/emulator/fog/state-library/` (local).
- Related creator skills (FOG, list `phone/screenshots/emulator/fog/skill-list.md`, OCR): 隱匿之途 (-4 格 / -6 格): 敵人會將移動符石時所觸碰的符石轉化為隱藏符石 (the question-mark rune); 幽閉之途: touched runes turn black and white; 幽閉空間: all runes black and white; 移形換影: 召喚師無法看透符石的本質. Seen on a wave: 【隱匿之途 - 6 格】 on 黃昏號角洛基 (RLIST), meaning not tested.

### 指定連擊 / 連擊目標 (combo target emblems)
- Text, 撒達 bar 1: 「【移動符石時顯示】首批消除指定或 ±2 連擊 (Combo)，才會對敵人造成攻擊傷害。達成指定連擊數，敵人不會發動攻擊；反之，差距的連擊 (Combo) 數愈多，敵人的連擊次數愈多。」 (SAT)
- The target is **not a digit**. White fleur emblems show around the boss only while a move is held. Count seen on turns 1 to 5: 3, 4, 4, 3, 3 to 4. The game label "1st Batch: n Combo" was one below the emblem count. Idle board: no emblem. (SAT, lessons 4)
- **Phone-proven**: five moves of 2 or 3 first-batch combos in rows 0 and 1: damage every turn and one boss hit per turn.
- Move: first batch within ±2 of the emblem count. Flag that worked: `--first-combos` 2 or 3. Tool: no reader for the emblems; the operator counts them during the move.

### 每回合攻擊最多 20% (damage cap) and 4 s move time
- Text (same skill): 「移動符石時間變為 4 秒 (「界限突破及排珠類」以外的時間技能失效)。每回合攻擊最多只能造成敵人生命力 20% 的傷害 (主動技除外)。」 (SAT)
- **Phone-proven**: about 20 percent of the bar per turn at most (a move with damage far above the cap took 20 percent). Five moves were needed for bar 1. Damage per turn depended on the colours cleared, not on the cap.
- Tool: `status.py` reads the two-bar boss wrong (see [backlog.md](backlog.md) section D2).

## Start, end, shape

### 起結有序 (GO / END)
- Text, 恩莉兒 bar 1: 「每回合以指定 (火符石優先) 位置 (綠色漩渦) 開始轉珠及在指定位置 (紅色漩渦) 結束轉珠」. Text, 撒達 bar 2: 「每回合以指定 (暗符石優先) 位置 (綠色漩渦) 開始轉珠及在指定位置 (紅色漩渦) 結束轉珠，才會發動攻擊和回復。(達成條件前，無法進行回復)」. (SAT; wiki 3372, 3720: [relic-dark-plan.md](relic-dark-plan.md))
- It blocks our attack **and** our recovery until the move starts on GO and ends on END. (SAT)
- **Phone-proven**: one hand move GO 2,0 to END 0,4, 16 cells, first batch 2 combos, killed bar 2.
- Ignored by: 華生 生命之觸 (members' damage ignores 起結有序); the P2 and P3 teams ([preset-teams.md](preset-teams.md)).
- Flags: `--start x,y --end x,y`. Built: [backlog.md](backlog.md) A1. Gap: `--puzzle` refuses a board with GO/END, so shape plus start/end is not plannable (SAT).

### 指定形狀 with 龍族強化符石
- Text, 撒達 bar 2: 「以指定形狀消除龍族強化符石 (不可連同形狀旁的符石) 會對敵人造成攻擊傷害。」 (SAT, OCR of the phone text; the wiki text of 3720 says 「才會」)
- **Phone-proven (one case)**: with 莫里亞蒂 as leader the team skill ignores 指定形狀盾. The move did not follow the shape (first batch 2 combos) and the boss died. (SAT)
- Without that team skill the shape binds: no phone case. Flag: `--puzzle auto` reads the outline (gold in relics, silver in the arena). See [puzzle-shield.md](puzzle-shield.md).

### 火幻變空間 (fire-transform spaces)
- Text, 馬杜克 (wiki 3690): 「隨機將 4 個位置轉化為火屬幻變空間，經過幻變空間的起手符石會轉化為火符石 … 首批消除火符石 ⓵ 該回合全隊攻擊力變 0」. The four cells glow red. (relic-dark-plan.md, SAT)
- **Phone-proven**: a hand route that never touched the four cells, and no Fire in the first batch, killed 馬杜克. Flag: `--first-wave-no f`; the red cells need a hand route (new marks need `ask_user`).

## Status and damage over time

### 90 percent poison (中毒)
- Text, 撒達 bar 2: 「所有成員中毒，每回合扣除召喚師 90% 生命力，直至敵人死亡。」 (SAT)
- **Phone-proven answer**: cast 柯南道爾 惡意感知 first (team ignores poison; the effect icon counted 3 turns). After the cast HP stayed full (611,497 of 611,497). Cast before the first move of that bar.

### 陰之氣 - 拘束 with 淨化印記
- Text, boss 天狐狂姿 ‧ 妲己 in the 異轉 stage (DY frame `26-before.png`): 【陰之氣 - 拘束】「進場時，敵人會擁有 5 層陰之氣」 「陰之氣為 0 時 ⇒ 回合結束時，陰之氣消失」 「陰之氣 ≥0 ⇒ 拘束所有成員：不能發動龍刻脈動、主動技能及龍刻技能」 (one quote per bullet of the frame; the report DYR writes 龍脈, the frame says 龍刻脈動). 【淨化印記 - 光】「每回合所有光符石 ⇒ 添加淨化印記」.
- Wiki, unverified: IDs 7407 to 7418; each cleared marked rune removes one layer ([mechanics-plan.md](mechanics-plan.md) section a).
- **Phone**: the layer icon was gone on the frame after one move that cleared all 6 Light runes in the first batch (`--clear-all` Light:6, plan `c1.txt`, frame `c1-after.png`). The same boss has 【≥6 連擊盾】 (the side mark ≥6 COM); c2 won with 6 first-batch combos, 7 in total (DYR). Before the move frame `26-before.png` shows the numeral 5 beside the icon; after c1 the icon is gone. "Gone at the move" against "gone at turn end" was not separated. Tool: `--mech-read` stays manual; no reader.
- The aura binds **our actives** until it is gone: do not plan an active in that bar.

## First-batch shields

### 全消木盾 (clear all Wood)
- Text: 「首批消除場上所有木符石 ⇒ 才能對敵人造成攻擊傷害 ⇒ 否則敵人承受傷害變為 1 (需消除木符石)」. (DY frame `14-before.png`, wave 1 of the 異轉 stage; PRESET stage 4 wave 2)
- **Phone-proven**: plain moves did nothing; `--clear-all g` gave about 4 to 8 percent per move. With fewer than 3 Wood on the board play a plain stall move. (PRESET)

### 首消 ≥5 / ≥6 組屬性符石盾
- Text (≥6): 「首批消除 ≥6 組屬性符石 才能對敵人造成傷害。」 (DY frame `18-before.png`). The ≥5 text is the same with 5 (PRESET, s3).
- The tool counts groups of the five colours; **Hearts do not count** (`--first-attr-combos N+`, see `phone/autospin.js` comment). Whether the game counts Hearts: not tested.
- **Phone-proven** (≥5): `--first-attr-combos 5+` gave about 5 to 15 percent per move. (PRESET stage 4 phase 2)
- Ignored by: nothing in P2, P3 or 新手適用 (P2 and P3 ignore 二屬 to 五屬盾 and 指定形狀盾, 新手適用 ignores 指定形狀盾, 攻前盾 and 固定連擊盾; none names 首消組數). The active 逐蠱清心訣 of the 異轉 result 天狐狂姿 ‧ 妲己 says 「無視 全消盾及首消組數屬性符石盾」 (frame `c2-after.png`, text only, never cast).

### ≥12 連擊盾
- Text: 「≥12 連擊盾」 with 「…否則敵人承受傷害變為 1」. (PRESET stages 3 and 4; the full line was not saved). A third reading: team lines 「…無視 … 連擊護盾」 (P3, P2) may name this shield: [preset-teams.md](preset-teams.md).
- **Phone**: c5 had 7 real combos (the team skill added +3 per member-colour group): the bar did not move (damage 1). c6 had "1st Batch: 8 Combo", 51 combos shown, and won after the 士道 active. Whether the bonus combos count: **unproven** (guess: they do not). The real combo count of c6 including cascades was not counted.

### 反首消水符石盾 - 反擊 / 反首消火符石盾 - 反擊
- Text (water, 崇宮真那 phase 1): 「首批消除水符石及擊中敵人：① 敵人承受傷害變為 1 ② 敵人反擊 ⇒ 自身 100% 攻擊傷害」. Fire version on 星火鱗跡 ‧ 奇行飛蛾 (DY frame `18-before.png`) has the same text with 火. Light-first and Dark-first variants exist: 光連擊零化, 暗連擊零化 (below).
- **Phone-proven** (water): `--first-wave-no w` gave about 7 to 15 percent per move. Fire version (異轉 stage wave 2): 6 groups were often not possible, so no-Fire stall moves followed (`--first-attr-combos 6+ --first-wave-no f` when possible); STATUS showed `enemy_hp=1%` on 13 moves in a row; HP swung between 65 and 100 percent (one hit of 1,813 every second turn, healed by Hearts) (DYR). The active 泯滅原則的絕色 (「1 回合內 I. 符石首批 1 粒 ⇒ 即可發動消除 II. 全隊無視「反首消符石盾」」) cut the wave from 100 to 55 percent in one move and killed it at the end (phone-proven, DYR).
- Ignored by (text only): the P3 team skill (「…無視 …反首消符石盾」), 炎魔 ‧ 五河琴里 ACT I (P2), 莫里亞蒂 元素魔咒 (SAT). Not tested.

### 光連擊零化 / 暗連擊零化
- Text 光: 「首批消除光符石：① 該回合全隊攻擊力變 0 ② 敵人根據首消光符石組數 ⇒ 額外追打相應次數攻擊」 (PRESET stage 4 wave 3, 鳶一折紙). Dark version: label read from the OCR (RLIST: 體鳴清脆 ‧ 鐵片琴; the boss of 降伏人類 "first batch of Dark: team ATK 0"); the text was not read.
- Move: `--first-wave-no l` (or `d`). **Phone-proven** for Light. The actives 刻刻帝 and 灼爛殲鬼 ignore a skill named 符石連擊零化 (s2 and s3 TEAM-TEXT); that it is the same skill: **not known**.

### 電擊 + 首消X零化 (shocked rune; arena defenders 波羅斯 Light, 琳叩斯 Dark; work order 86)
- Text: 「首批消除光符石 ① 該回合全隊攻擊力變 0 ② …額外追打」 together with 「每回合移動符石前，敵人會電擊 1 粒光符石；如有符石被電擊而未被消除時，該回合無法對敵人造成攻擊傷害。被電擊的符石一經觸碰，即時停止移動符石」 (the Dark twin says 暗). The shock names no batch: the shocked rune must dissolve in a LATER batch while batch 1 holds no group of the colour.
- Move: `autospin.js --board FILE --dry --dissolve-later C,R --first-wave-no X --max-moves N`, then send the plan with `drag.py --animated C,R` (the proven way). The colour of the marked rune MUST be in `--first-wave-no` (else `ABORT=dissolve-later-colour`: without the ban a plan could dissolve it in batch 1). `spin.sh` and `turn.py --dissolve-later C,R --max-turns 1` accept the flag, but on a real frame the shocked cell is refused by the frame gate (and `shock` is a stop kind in an arena plan), so they only help once that cell has an answer. The route never enters the cell (the touch would end the move); the plan must make the rune dissolve in batch 2 or later WITHOUT counting on skyfall (`phone/dissolve-later.js`, a bounded depth-first search over routes of 6 to 14 moves inside `--max-moves`, `--search-states` and `--search-ms`; the first rung with a plan and two more rungs, best plan by total combos). Line: `DISSOLVE_LATER_RESULT=5,0:batch3 of 3 batches, batch 1 colours Heart+Dark (no skyfall assumed) ok`; MISS or no route = ABORT, no touch. Fewer than 3 runes of the colour on the board (a group needs 3): `DISSOLVE_LATER_STALL=5,0 Light:2/3 ...` + `ABORT=dissolve-later-stall`: play a stall move (the same board without the flag, with `--first-wave-no X` and `--stop-cell C,R` so that the route does not cross the shocked rune; no damage this turn), as the commander did on battle 1 wave 4.
- Won on the phone with a hand route of the same kind (arena 2026-12-14: 波羅斯 b1w4, 琳叩斯 b2w2, both replayed in `phone/test-dissolve-later.js`). The flag itself: replay-proven only, NOT phone-proven. The shocked rune looks animated: the gate still needs the user's answer for it (hand flow with `drag.py --animated`).

### 光符石加護 (glass shield on Light)
- Text: 【光符石加護】「每回合將光符石添加為加護符石 ⇒ 加護符石不能引爆 ⇒ 場上沒有加護符石 ⇒ 無法對敵人造成傷害」. (PRESET stage 4 wave 3)
- User answer, 2026-12-13: state `blessed`, handling "normal (no special rule)" (`phone/datasets/labelled/labels.csv`, row of 2026-12-13 14:19 UTC).
- Decision of the wave: `--shield-rule=clear_none` with `--first-wave-no l`. Log: `SHIELD_RESULT cleared 0 of 4 (first batch 0) ok`. The wave was cleared. The text can mean "damage only while no shielded rune is on the board"; which part of the plan did the work was not separated. See [rune-states.md](rune-states.md) glass shield.

### 20 次受擊護盾 (hit counter)
- Text: 「敵人受到 20 次傷害後，才能對其造成傷害，否則敵人承受傷害變為 1。」 (grey icon; 崇宮真那 phase 1). Same kind: 溫琪女巫 "needs 15 attacks before it takes damage" (RLIST, text not saved).
- **Phone**: with the W3 flags there was no damage; with `--first-wave-no w` the boss took about 7 to 15 percent per move (PRESET). How the 20 hits were counted: **not known**.

### 首消 ≥5 組 with 消水禁咒 (sealed Water)
- Text, 崇宮真那 phase 2: 【消水禁咒】「2 回合內，無法消除水符石」. Look: slash marks on Water runes. (PRESET)
- User answer, 2026-12-13: Water, state `no_solvable`, handling "may be moved, does not dissolve" (`labels.csv`, row of 14:57 UTC). Lasts 2 turns.
- Tools: the answer is stored but the solver aborts on the reader label (`ABORT=unknown-or-special 5,0:Fire#`). The commander sent hand moves (5 groups, no Water group). After the marks went away: `--first-attr-combos 5+`.

### 魂暈狀態 (stun)
- Text, 時崎狂三 boss (paraphrase, exact text not saved): after each enemy attack a member is stunned for good: no active, no attack, no 角色符石. The leader got it at c5. (PRESET, stage 3)
- Answer used: 士道 聖潔約會 (see [preset-teams.md](preset-teams.md)).

### 連擊 (two attacks)
- Text, phase 2: 【連擊】「敵人會在 1 回合內連續攻擊 2 次」. Count 2 hits when you judge HP. (PRESET)

### 攻前盾 (pre-attack shield)
- Text: 【攻前盾】「敵人無視任何傷害，直至敵人第 1 次攻擊。」 (DY frame `14-before.png`). 妲己 ACT I 穿透人心的惑力 (CD 0/9): 「敵方互相或自我進行 1 次攻擊，持續 1 回合；1 回合內全隊無視攻前盾」 (DYR).
- Move: do not spend a strong move before the first enemy attack; use an active that ignores it: 妲己 ACT I 穿透人心的惑力 was cast for it at the start of wave 1 (DYR: then one move `--clear-all g` killed both enemies); the 莫里亞蒂 team skill ignores it (text); 惑世迷心咒 of 2962 ignores it (wiki, unverified).

### First turn: all active CDs become 0 (首回合 … CD 變 0)
- Text (second 六目蜈蚣 of the 異轉 stage wave 1): 「首回合敵人會將召喚師所有主動技能 CD 變 0」 (DYR). The enemy sets OUR active CDs to 0, so every active is ready in the first turn. Also seen in the 關卡資訊 of 鬼魅千年靈魂石, wave 1 of 讓精靈嬌羞吧！ (RLIST, paraphrase, Chinese not read). 妲己 ACT I (0/9) was ready on the first turn and was cast; this fits the skill but was not separated from other causes. The P2 and P3 team skills also set member CDs to 0 at entry: do not mix the two sources.
