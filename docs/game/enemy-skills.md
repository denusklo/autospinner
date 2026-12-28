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
- Tools (work order 116): the reader labels a fog cell `Fog` (kind `fogged`, log line `FOG_CELLS=`) and every tool refuses a board with one, whatever an answer says (owner decision 2026-12-22). `autospin.js --check` on a fogged board ends with that reason. A grey cell that is not clearly fog and not in a hurricane column is `Fog?` (kind `unclear_fog`): also refused. Replay-proven on the recorded fog frames (`--check` on constructed frames only), NOT proven on the phone. Hand board: token `hx!` keeps a cell never moved and never dissolved; `h!` alone does not stop the solver (SAT). No user answer for fog exists. Frames: `phone/screenshots/emulator/fog/state-library/` (local).
- Related creator skills (FOG, list `phone/screenshots/emulator/fog/skill-list.md`, OCR): 隱匿之途 (-4 格 / -6 格): 敵人會將移動符石時所觸碰的符石轉化為隱藏符石 (the question-mark rune); 幽閉之途: touched runes turn black and white; 幽閉空間: all runes black and white; 移形換影: 召喚師無法看透符石的本質. Seen on a wave: 【隱匿之途 - 6 格】 on 黃昏號角洛基 (RLIST), meaning not tested.

### 指定連擊 / 連擊目標 (combo target emblems)
- Text, 撒達 bar 1: 「【移動符石時顯示】首批消除指定或 ±2 連擊 (Combo)，才會對敵人造成攻擊傷害。達成指定連擊數，敵人不會發動攻擊；反之，差距的連擊 (Combo) 數愈多，敵人的連擊次數愈多。」 (SAT)
- The target is **not a digit**. White fleur emblems show around the boss only while a move is held. Count seen on turns 1 to 5: 3, 4, 4, 3, 3 to 4. The game label "1st Batch: n Combo" was one below the emblem count. Idle board: no emblem. (SAT, lessons 4)
- **Phone-proven**: five moves of 2 or 3 first-batch combos in rows 0 and 1: damage every turn and one boss hit per turn.
- Move: first batch within ±2 of the emblem count. Flag that worked: `--first-combos` 2 or 3. Tool: no reader for the emblems; the operator counts them during the move.

### 每回合攻擊最多 20% (damage cap) and 4 s move time
- Text (same skill): 「移動符石時間變為 4 秒 (「界限突破及排珠類」以外的時間技能失效)。每回合攻擊最多只能造成敵人生命力 20% 的傷害 (主動技除外)。」 (SAT)
- **Phone-proven**: about 20 percent of the bar per turn at most (a move with damage far above the cap took 20 percent). Five moves were needed for bar 1. Damage per turn depended on the colours cleared, not on the cap.
- Tool: `status.py` prints a two-bar boss as `enemy_hp=12%+100%`: the active upper bar first, then the bar that follows (replay-proven on the saved frames of 撒達 and 崇宮真那, GitHub issue #19). Since work order 126 (issue #80) the wave signal reads both bars: `wave_changed=yes` needs every bar full, and the end of the upper bar is `sub_wave=ended bar_changed=yes` (replay-proven on `preset-run/s4/b`; not phone-proven). More than two bars for one enemy were never recorded.

## Start, end, shape

### 起結有序 (GO / END)
- Text, 恩莉兒 bar 1: 「每回合以指定 (火符石優先) 位置 (綠色漩渦) 開始轉珠及在指定位置 (紅色漩渦) 結束轉珠」. Text, 撒達 bar 2: 「每回合以指定 (暗符石優先) 位置 (綠色漩渦) 開始轉珠及在指定位置 (紅色漩渦) 結束轉珠，才會發動攻擊和回復。(達成條件前，無法進行回復)」. (SAT; wiki 3372, 3720: [relic-dark-plan.md](relic-dark-plan.md))
- It blocks our attack **and** our recovery until the move starts on GO and ends on END. (SAT)
- **Phone-proven**: one hand move GO 2,0 to END 0,4, 16 cells, first batch 2 combos, killed bar 2.
- **The route may cross GO and END in the middle** (phone-proven 2026-12-27, team 1-29): one move of 55 steps crossed GO two times and END one time. It went on to its last step, the first batch had its 7 combos, and the damage counted. Only the first and the last cell of the route matter. A glass rune under GO or END changes nothing (one move each).
- Ignored by: 華生 生命之觸 (members' damage ignores 起結有序); the P2 and P3 teams ([preset-teams.md](preset-teams.md)). On the free stage the icon of the skill (the whirl) is greyed with teams 1-28 and 1-30 and lit with 1-29 (`phone/screenshots/free-1218/b_goend28`, `b_goend`, `b_goend29`): a sign, no move was played. A GO/END test that must show the rule of the game needs team 1-29.
- Flags: `--start x,y --end x,y`. Built (marks, orders 42 and 44).
- Shape plus start/end (GitHub issue #4; work order 131, replay-proven, NOT proven on the phone): `autospin.js --puzzle "c,r;c,r;..." --board B --start GO --end END --dry` plans a TYPED board (plain runes): the route starts on GO, the held rune is released on END, and the first batch has the exact shape; or the tool says why not (`PUZZLE_CANNOT=by-count ...` is a proof by counting, `=not-found ...` and `=unsupported ...` are none). `--puzzle auto --puzzle-image PNG` reads the outline from a capture; the colours stay typed. On the one recorded board with both (撒達 bar 2, `sat-1212/relic/360-3.png`: GO 2,0, END 0,4, the outline is column 3) the plan inside 30 moves is Water, 26 moves, shape only; with a route limit of 45 the plan has 3 first-batch combos and 34 moves. Not built: the reader side of `--puzzle` on a live board with the marks (it still refuses the GO cell), the tools (`turn.py`, `spin.sh` stop at `ABORT=puzzle_outline`), and the rune KIND that the shape asks for (龍族強化符石). See [puzzle-shield.md](puzzle-shield.md).

### L字限盾 (L shield)
- Text, 希望吞蝕 ‧ 潘朵拉, seen on the phone 2026-12-26: 「【L字限盾 (≥3 組)】 以【L】形首批消除 ≥3 組 5 粒符石 ⇒ 才能對敵人造成傷害 ⇒ 否則敵人承受傷害變為 1」.
- Look, seen on the phone 2026-12-26: three glowing white L in front of the enemy, one for each demanded group; they turn slowly round one white ring. The icon beside the enemy (under the CD, and behind the title in the text): a brown square with five grey balls in the form of an L (down the left side and along the bottom) and a white-gold burst.
- Move: at least three first-batch groups that are each an L of five runes of one colour. Flag: `--l-groups=3` ([mechanics-plan.md](mechanics-plan.md), section e).
- **Phone-proven** (2026-12-26, ten moves of the app): each first batch had three such groups, the three L of the enemy were gone after it, and the damage was 47 million to 65 billion.
- A Heart L counts for the shield, but a Heart group does not attack in most teams. So the PC uses Heart last: only when the other types do not make the shapes (issue #155).

### T字限盾 and 十字限盾 (T and + shields)
- Text (the skill list of the stage editor): 「以【T】形首批消除 ≥N 組 5 粒符石 ⇒ 才能對敵人造成傷害 ⇒ 否則敵人承受傷害變為 1」, N = 1, 2 or 3, and the same with 【十】. Each of the three shapes also exists for one type: 水T字限盾, 火十字限盾, 木, 光, 暗. No text names a direction.
- Shapes: T = three runes in a line and two more from the middle one; + = one rune and its four neighbours. Exactly five runes: a sixth one that clears with them takes the shape away.
- Move: `--shape-groups=T,N[,type]` or `--shape-groups=+,N[,type]`; in the app the row "Shape alone, 1st batch". Auto plays both (their live moves: `bridge/first_live.py`).
- Seen on the phone, all played by hand on 2026-12-17 (`story-1217`): a + of Light at 十字限盾 killed the enemy; an upright T of Light at T字限盾 took 100 to 69 percent, and a second one killed; two upright T did damage where two were asked for. On 2026-12-28 the app played a T of Water on its side (38 percent of the bar), one upside down (it killed) and two + of Water (5 and 83 percent).

### 結界地型 (green grid)
- Text, 希望吞蝕 ‧ 潘朵拉, seen on the phone 2026-12-26: 「【結界地型】 6x5 個位置出現結界地型 / 地型內只能首批消除符石 / 地型內的符石 ⇒ 不能轉化或引爆」. The same grid lay over the board of 二人一體的暴風之舞 bar 2 on 2026-12-16.
- Look: a green glow on the edge of the board and thin white lines over the runes; it pulses. The icon: a bright green square with a white grid. A Pandora skull and the eye badge lie above it.
- Move: only the first batch clears, so a cascade is worth nothing: play for first-batch combos. Conversion skills do nothing to the runes under it.
- **Phone-proven**: only the first batch cleared on the ten moves of 2026-12-26. A line of three runes stood on the settled board after three of them, and the enemy was alive.
- Tools (work order 164): `spin.sh` and the app take the grid out of the picture and plan for the first batch; the wave rule is `--overlay grid` (`spin.sh --help`, GREEN GRID). The app read and played these ten boards with the first form of the reader. The one of today (work order 166) reads their pictures right, but it has no live move yet. The search for the most first-batch combos is replay-proven only.

### 指定形狀 with 龍族強化符石
- Text, 撒達 bar 2: 「以指定形狀消除龍族強化符石 (不可連同形狀旁的符石) 會對敵人造成攻擊傷害。」 (SAT, OCR of the phone text; the wiki text of 3720 says 「才會」)
- **Phone-proven (one case)**: with 莫里亞蒂 as leader the team skill ignores 指定形狀盾. The move did not follow the shape (first batch 2 combos) and the boss died. (SAT)
- Without that team skill the shape binds: no phone case. Flag: `--puzzle auto` reads the outline (gold in relics, silver in the arena). See [puzzle-shield.md](puzzle-shield.md).

### 火幻變空間 (fire-transform spaces)
- Text, 馬杜克 (wiki 3690): 「隨機將 4 個位置轉化為火屬幻變空間，經過幻變空間的起手符石會轉化為火符石 … 首批消除火符石 ⓵ 該回合全隊攻擊力變 0」. The four cells glow red. (relic-dark-plan.md, SAT)
- **Phone-proven**: a hand route that never touched the four cells, and no Fire in the first batch, killed 馬杜克. Flag: `--first-wave-no f`; the red cells need a hand route (new marks need `ask_user`).

### 黏腐之地 and 黏腐之軌 (sticky runes; free custom stage, 2026-12-27)
- 黏腐之地 has one variant for each rune type. It begins at the END of turn 1: the first board is an ordinary one (a move over ten Light cells landed whole). On the next board each rune of its type was sticky (Light: one, Water: three). Look: a splash of green slime with a hot middle, again every 10 to 15 s. Tools: `--sticky` (work orders 127 and 175): the route keeps out of each sticky rune, in each phase of the splash. Phone-proven on 2026-12-28 with `spin.sh --sticky`: two whole routes, 6 sticky Light runes and 3 Water ones. More than 6 are a stop (issue #207), and Auto of the app holds on such a board: [rune-states.md](rune-states.md), Sticky and Work order 175.
- 黏腐之軌, text: 「敵人會黏附移動符石時所觸碰的符石，被黏附的符石一經觸碰，即時停止移動符石」. A rune is sticky at once when the finger touches it, so **the second touch of a rune ends the move**: a route of 26 steps was cut at step 10, a route of 4 steps without a second touch was whole. The board shows no mark. `spin.sh` and `turn.py` have an option for it (issue #170): `--one-touch`, in a stage plan `"one-touch": "yes"`; the app has no row yet. The route enters no cell two times, the start included (29 steps at most, 17 in the mean). It costs combos: each of 60 recorded boards has such a path, with 5.1 combos in the first batch and 5.7 in all; an ordinary path of at most 29 steps has 6.1 and 7.2 (20 boards; 1 million states for each). After a move the service writes a line `route` into `actions.log` when the board is the one of a shorter route (`turned_runes.cut_short`: the recorded move reads `the one of its first 9 to 11 steps`). Replay-proven; NOT proven on the phone.

### 弱化圍城 with 弱化符石 (locked runes; free custom stage, 2026-12-27)
- All 30 runes are locked at the entry (the lock glow). **A locked rune stays locked until it dissolves**; the runes that fall in are plain. After the turn the enemy locked the runes of its type (seen with the Wood variant). Each locked rune that dissolves takes 10% of the attack of that turn: ten of them made it 0. (千變靈狐・稻荷 in the arena locks the Wood runes before each move: 20% for each one.) A locked rune can be moved.
- Look: a soft glow with sparkles that drift. Tools (work order 175): the glow is read for all six types; a plan never clears a locked rune and stops when no other type has runes enough ([rune-states.md](rune-states.md), Work order 175). Phone-proven on 2026-12-28 with locked Wood runes: one move of the app, one of `spin.sh`. The other types: replay-proven.

## Status and damage over time

### 90 percent poison (中毒)
- Text, 撒達 bar 2: 「所有成員中毒，每回合扣除召喚師 90% 生命力，直至敵人死亡。」 (SAT)
- **Phone-proven answer**: cast 柯南道爾 惡意感知 first (team ignores poison; the effect icon counted 3 turns). After the cast HP stayed full (611,497 of 611,497). Cast before the first move of that bar.

### 陰之氣 - 拘束 with 淨化印記
- Text, boss 天狐狂姿 ‧ 妲己 in the 異轉 stage (DY frame `26-before.png`): 【陰之氣 - 拘束】「進場時，敵人會擁有 5 層陰之氣」 「陰之氣為 0 時 ⇒ 回合結束時，陰之氣消失」 「陰之氣 ≥0 ⇒ 拘束所有成員：不能發動龍刻脈動、主動技能及龍刻技能」 (one quote per bullet of the frame; the report DYR writes 龍脈, the frame says 龍刻脈動). 【淨化印記 - 光】「每回合所有光符石 ⇒ 添加淨化印記」.
- Wiki, unverified: IDs 7407 to 7418; each cleared marked rune removes one layer ([mechanics-plan.md](mechanics-plan.md) section a).
- **Phone**: the layer icon was gone on the frame after one move that cleared all 6 Light runes in the first batch (`--clear-all` Light:6, plan `c1.txt`, frame `c1-after.png`). The same boss has 【≥6 連擊盾】 (the side mark ≥6 COM); c2 won with 6 first-batch combos, 7 in total (DYR). Before the move frame `26-before.png` shows the numeral 5 beside the icon; after c1 the icon is gone. "Gone at the move" against "gone at turn end" was not separated. Tool: `--mech-read` stays manual. Work order 116: the mark has the kind `purify_mark` (label `PurifyMark`) and a board with it is refused until a live wave shows the rule. The one override is `drag.py --allow-kind purify_mark --allow-cells C,R+C,R` for a typed plan of the commander (`drag.py --help`, THE PURIFY MARK). Replay-proven, NOT proven on the phone.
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
- Move: `autospin.js --board FILE --dry --dissolve-later C,R --first-wave-no X --max-moves N`, then send the plan with `drag.py --animated C,R` (the proven way). The colour of the marked rune MUST be in `--first-wave-no` (else `ABORT=dissolve-later-colour`: without the ban a plan could dissolve it in batch 1). `spin.sh` and `turn.py --dissolve-later C,R --max-turns 1` accept the flag, but on a real frame the shocked cell is refused by the frame gate (and `shock` is a stop kind in an arena plan), so they only help once that cell has an answer. The route never enters the cell (the touch would end the move); the plan must make the rune dissolve in batch 2 or later WITHOUT counting on skyfall (`phone/dissolve-later.js`, a bounded depth-first search over routes of 6 to 14 moves inside `--max-moves`, `--search-states` and `--search-ms`; the first rung with a plan and two more rungs, best plan by total combos). Line: `DISSOLVE_LATER_RESULT=5,0:batch3 of 3 batches, batch 1 colours Heart+Dark (no skyfall assumed) ok`; MISS or no route = ABORT, no touch. Fewer than 3 runes of the colour on the board (a group needs 3): `DISSOLVE_LATER_STALL=5,0 Light:2/3 ...` + `ABORT=dissolve-later-stall`: play a stall move (the same board without the flag, with `--first-wave-no X`, `--stop-cell C,R` and `--no-end-cell C,R` so that the route neither crosses nor ends on the shocked rune (work order 105); no damage this turn), as the commander did on battle 1 wave 4.
- Won on the phone with a hand route of the same kind (arena 2026-12-14: 波羅斯 b1w4, 琳叩斯 b2w2, both replayed in `phone/test-dissolve-later.js`). The flag itself: replay-proven only, NOT phone-proven. The shocked rune looks animated: the gate needs the user's answer for it, or the cell is named with `drag.py --shocked` (work order 89: picture test, no answer needed).

### 光符石加護 (glass shield on Light)
- Text: 【光符石加護】「每回合將光符石添加為加護符石 ⇒ 加護符石不能引爆 ⇒ 場上沒有加護符石 ⇒ 無法對敵人造成傷害」. (PRESET stage 4 wave 3)
- User answer, 2026-12-13: state `blessed`, handling "normal (no special rule)" (`phone/datasets/labelled/labels.csv`, row of 2026-12-13 14:19 UTC).
- Decision of the wave: `--shield-rule=clear_none` with `--first-wave-no l`. Log: `SHIELD_RESULT cleared 0 of 4 (first batch 0) ok`. The wave was cleared. The text can mean "damage only while no shielded rune is on the board"; which part of the plan did the work was not separated. See [rune-states.md](rune-states.md) glass shield.

### 20 次受擊護盾 (hit counter)
- Text: 「敵人受到 20 次傷害後，才能對其造成傷害，否則敵人承受傷害變為 1。」 (grey icon; 崇宮真那 phase 1). Same kind: 溫琪女巫 "needs 15 attacks before it takes damage" (RLIST, text not saved).
- **Phone**: with the W3 flags there was no damage; with `--first-wave-no w` the boss took about 7 to 15 percent per move (PRESET). How the 20 hits were counted: **not known**.

### 首消 ≥5 組 with 消水禁咒 (sealed Water)
- Text, 崇宮真那 phase 2: 【消水禁咒】「2 回合內，無法消除水符石」. Look: slash marks on Water runes. (PRESET)
- User answer, 2026-12-13: Water, state `no_solvable`, handling "may be moved, does not dissolve" (`labels.csv`, row of 14:57 UTC). It lasts as many turns as its text says: 2 here, ONE in the free custom stage (「1 回合內，無法消除水符石」: after that one move the board had no sign).
- Tools: `spin.sh`, `turn.py` and the app plan it (`--no-solvable=w`, work order 127). **Phone-proven** on 2026-12-27 with `spin.sh`: two moves, and the 12 signed runes stayed, also three side by side. (In the PRESET run the commander sent hand moves; after the marks went away: `--first-attr-combos 5+`.)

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

## 心動值 team 1-29: the rules of 諸神的決裂 夢魘級 and 為歌姬獻上喝采 地獄級, and what 攻略 does against them (work order 89)

One launch of 攻略 (a tap on a glowing portrait with 心動值 100 or more, see [touch-route.md](touch-route.md)) deals 100兆 neutral damage to EVERY enemy and ignores enemy skills (team text: 「此傷害無視加乘及敵人技能」). Status words as above. Sources: GODS = `phone/screenshots/arena-task/GODS-NIGHT-REPORT.md` (PART C, the real stage, 2026-12-15), DIVA = `DIVA-HELL-REPORT.md` and `DIVA-HELL-RUNSHEET.md` (free stage tests, then the real 地獄級 run), EMU = `EMU-HEART-REPORT.md`. Team facts: [teams/1-29.json](../../.agents/skills/tos-phone-tour/teams/1-29.json). Stage plans: `plans/gods-rift-nightmare.json`, `plans/diva-hell.json`.

| Rule | What it says (short) | What 攻略 does against it | Status | What the move and the casts do |
|---|---|---|---|---|
| 攻前盾 | no damage until the enemy attacks once | 攻略 lands on turn 1 (banner 100兆, bar 150 to 50兆) | phone-proven (free stage, then 地獄級 W1 m90) | launch on turn 1; no cast needed |
| 隱身 (華霜婷) | invisible until its first attack, no damage except actives, controls ignored | 攻略 lands on turn 1 | phone-proven (free stage) | as 攻前盾 |
| 魂暈狀態 (夢魘 ‧ 時崎狂三, the W3 variant of 地獄級) | after its first attack a member is stunned for good | the enemy must die in its FIRST move: it did (m95: no counter, no attack, no 魂暈) | phone-proven (one case) | 鏖殺公 on a non-Dark rune, then 3 launches; if only 2 can launch: do not move, tell the commander |
| shields in general (全版消除, 首消 ≥N 組, 首消不同/相同種類, ≥N 連擊, 減傷抗性 50%, 20 次受擊, 全消光/暗, 防禦盾 50%, 光以外弱攻 5%, 暗連擊零化 on a launch turn) | the normal damage is 1 or cut | none of them blocked a 攻略 hit | phone-proven (free stage and the real stages: 諸神 13 waves, 地獄級 14 moves); the 50% cap and 弱攻 5% also emulator-proven (EMU) | the shield only matters for the NORMAL damage and for the counter below |
| 反擊 (100%) | one counter of 100% ATK when the enemy takes attack damage | ONE counter per move, not per hit; a frozen enemy still counters | phone-proven (free stage) | the move heal (Hearts in the first batch) refilled HP before the counter each time; check HP above the counter before the move |
| 首消 N 粒數盾 - 反擊 (23 on W3, 25 on 諸神) | a first batch under N runes gives one counter per missing rune (11 counters seen at 23) | 攻略 hits land; the counters hurt | phone-proven (free stage: 11 counters); 冰結傀儡 greys it but a 無法控制 enemy still counters | 鏖殺公 makes 30 runes: no counter, no attack (地獄級 m95, W3 died in that move) |
| 深淵滅 (艾莉亞, W6) | on a KILL the enemy takes the gauge percent of our max HP (gauge 300%; Light rune -10% each, Dark rune +10% each) | the kill by 攻略 counts: gauge ~50% at the kill took HP 2.17M to 0 (GAME OVER, free stage) | phone-proven (free stage, then m99 and m118 in the real stage) | an ALL-Light first batch: 鏖殺公 on a plain Light rune gives 30 Light and the gauge goes to -300% (m99: the kill cost 0), BUT the cascades can raise it again: run 2 m118 went 300% -> 0% -> 50% and the kill cost 50% of max HP. Start W6 at 60% HP or more. Never a board with Dark in the first batch; never cast on a shield-shaped rune |
| 嗜血屠刀 90% (W6) | its attack takes 90% of HP, ignoring reductions and 意志 | not stopped by 攻略 | phone-proven (free stage: 217,120 of 2,171,205 left) | kill W6 in ONE move at full HP (令音 数據解析 ATK x3 + 鏖殺公 on Light + 3 launches: banner 329兆 vs 304兆); if it survives a move: heal first, kill only at gauge 0 or less |
| the 100 percent line (地獄級 W2 bar 2 and BOSS bar 2: 每回合敵人發動攻擊時會扣除召喚師 100% 生命力, 無視所有減傷效果和意志技能) | its first attack ends the run | not stopped by 攻略 alone: the bar must die before it attacks, or be frozen | phone-proven (free stage and real: m93-m94, m102-m103) | 冰結傀儡 (EP 4) before the first move of the bar: 2 safe moves; 士道's 不會死亡 line does NOT help (a 意志 effect) |
| 防禦崩壞 | the enemy ignores all reductions and 意志 | the 士道 survive line and 強減傷 do not help | phone-proven (W2 bar 1 counter + attack 821k each) | keep HP above the hits; heal by Hearts in the move |
| 兩相消耗 (「消耗敵人生命力時 ⇒ 消耗召喚師 100% 生命力」) | consuming ENEMY HP by a percent effect costs our HP | neither a 攻略 hit nor a normal attack triggered it (free stage, 4 turns, HP stayed full) | phone-proven (not triggered by damage; a percent-HP effect was not tested: none of ours exists) | nothing to do |
| 亡命爆擊 (800,000 on death, 諸神 W4) | the enemy hits us when it dies | not stopped by 攻略 | phone-proven (2 x 800,000 on the W4 kill: HP 571,205 left of 2.17M) | HP above 1.7M before the kill turn |
| 消心禁咒 (98 turns, Hearts cannot dissolve) / 消暗禁咒 / 消光禁咒 | a colour cannot be cleared | no effect on 攻略; the board must not need that colour | phone-proven (諸神 W4, 地獄級 W3; 鏖殺公 on another colour) | plan without the colour |
| 能力繼承 (W4 邦德思基 x2, 諸神 W1, W7) | while one enemy lives it heals fully and takes the abilities of the dead | one 攻略 hit lands on EVERY enemy: both die together | phone-proven (地獄級 m96: 2 launches, both dead; 諸神 W1, W7) | launch enough hits in the SAME move for all enemies |
| 悸動指數 (scene skill, both stages) | a cast needs 悸動 50 or more; each first-batch group of 5+ Hearts gives +5; casts by non-[X] members cost 10 | our team and 十香 are all [X]: no cast lowered it (50 at the start, 55 later) | phone-proven (地獄級: 50 at entry, 55 after the Heart first batch of m91) | read the gauge before every cast (stop rule: below 50) |
| 漆黑結聚 (scene skill of 諸神: 移動符石時觸碰的符石及周邊範圍陷入漆黑) | touched runes and their neighbours turn black | no effect on 攻略 | phone-proven (13 moves, no refusal beyond the listed cases) | none |
| 暗之佑律 (W6: removed runes become Dark) | every removed rune is replaced by Dark | raises 深淵滅 after cascades | phone-proven (the cascades after the 30-Light batch left the gauge near 0) | all-Light first batch; Dark cascades raise the gauge: kill in the first batch's gauge window |
| 回復顛倒 (BOSS bar 1) | clearing Hearts hurts instead of healing | not stopped by 攻略 | phone-proven (BOSS never damaged us) | 鏖殺公 on Water each move: no Hearts, no Light (反擊) |
| 力的印記 - 暗 (BOSS bar 1) | marked Dark runes: 10 layers needed for normal damage | no visible effect on 攻略 | phone-proven (one case: no effect seen) | none |
| 起結有序 (GO / END; 地獄級 W5, 諸神 W4) | the move must start on GO and end on END or ATK becomes 0 | 攻略 killed W5 and W4 with `--touch-route --start GO --end END` | phone-proven (m97, m37); `--touch-two-phase` refuses start/end pins | 鏖殺公 and 士道 do not remove GO/END: read the cells first; the gate rule is in the stage plan note |
| 血浴地型 (諸神 W7) | ending on one of 30 cells makes ATK 0 | the move ended off the cells | phone-proven (m41, sent by hand) | tool refuses the overlay: see the item 7 state name |
| 連環光牢, 電擊 (shocked Light), 暴風, 錮縛, 角色符石地型盾 | position and state marks of 諸神 | 鏖殺公 removes 暴風, shocked and marked runes; not 連環光牢, 血浴, position frames | phone-proven | see the plan notes per wave |
| 轉化符石技能無效 | every conversion skill fails | 士道's rewrite fails (hearts and 強減傷 held); 鏖殺公 worked | phone-proven (諸神 W5, 地獄級 W5) | cast 鏖殺公, not 士道, for the board |
| 技能封鎖 / 錮縛 / 陰之氣 - 拘束 | actives are bound | team 1-29 is immune to 拘束 (≥3 [X] members); 鏖殺公 worked through 錮縛 and 拘束 | phone-proven (諸神 W3 bar 2, W9 bar 3); EMU for 拘束 | none |

## Facts of 2026-12-16 and 2026-12-17 (work order 96, issue #51)

Status words as above. Sources (local, not in Git): RS = `phone/screenshots/arena-task/RELIC-SHEETS-1216.md`; H16 = `phone/screenshots/arena-task/HANDOVER-1216.md`; H17 = `phone/screenshots/arena-task/HANDOVER-1217.md`; the logs `gods-night/b/actions.log` (commander sends, "exception move"), `arena-1216/actions.log`, `arena-1217/actions.log`, `story-1217/actions.log`; `m` = the move number of the commander log. Team 1-29 = the 心動值 team with the official 十香; see [teams/1-29.json](../../.agents/skills/tos-phone-tour/teams/1-29.json).

### Shields that count runes, groups or combos (work order 179, issue #183; the paths are replay-proven, NOT phone-proven)
Texts of the skill list of the stage editor. In each one the enemy takes damage 1 when the demand is not met.

| Shield | Text | What the path must do | Option of `spin.sh` |
|---|---|---|---|
| 首消 N 粒數盾 (N = 13 to 25 seen) | 首批消除 N 粒符石 | exactly N runes in the first batch (the next section) | `--first-runes 13` (`13+`: at least) |
| 光暗, 三原屬, 五屬強化盾, also 指定 2, 3, 4 種屬性 | 同時消除 … 強化符石 | the first batch clears an enhanced rune of each colour | `--first-wave-have-enhanced l,d` |
| ≥N 粒 X 符石盾 (N = 5, 6, 9, 10, 12, 15, 20, 25, 30; Heart to 20) | 消除 ≥N 粒 X 符石 | N runes of the colour at least. The text does not say 首批: all groups and batches count together. 2026-12-14 (`arena-1214c/b3/m1.log`): 7 Hearts in two groups (4 and 3) killed the enemy with ≥6 粒心符石盾 | `--type-runes h,6` |
| 連擊相等盾 (2 to 5 types, also Heart) | 同時首批消除相同組數的 … 符石 | the first batch has the same number of groups of each type, one at least | `--equal-groups w,f` |
| ≤N 連擊盾 (N = 1 to 20) | 達成 ≤N 連擊 (Combo) | N combos at most in the whole move, and the runes that fall in count too | `--most-combos 4` |

**New runes make combos.** After an ordinary path one more combo or more came in 35 % of the played falls (one combo of three runes) to 60 % (four combos), and two or more in 12 to 28 %. So a path with exactly N combos breaks ≤N 連擊盾 in about every second move. `--most-combos` looks for fewer combos and for places where new runes find no neighbour. The price is `BoardSimulator.mostPrice`: a combo more is worth 5 % of risk. 30 recorded boards, one beam, 1500 falls of another seed for each path:

| N | price 5: combos, the number holds | price 10 | **price 20 (used)** | price 40 |
|---|---|---|---|---|
| 1 | 1.0, 95 % | 1.0, 95 % | **1.0, 95 %** | 1.0, 95 % |
| 2 | 2.0, 90 % | 1.0, 99 % | **1.0, 99 %** | 1.0, 99 % |
| 3 | 2.9, 83 % | 2.0, 99 % | **2.0, 99 %** | 2.0, 99 % |
| 4 | 3.0, 96 % | 3.0, 97 % | **2.9, 97 %** | 2.0, 100 % |
| 5 | 4.0, 93 % | 4.0, 93 % | **3.1, 99 %** | 3.0, 99 % |
| 6 | 5.0, 88 % | 4.4, 95 % | **4.0, 99 %** | 3.4, 100 % |
| 8 | 6.3, 87 % | 6.0, 93 % | **5.1, 99 %** | 5.0, 99 % |

**More combos beside it (issue #205).** With a number for the whole move too (`--total-combos 5+` beside at most 6) the search asks for exactly the lower number when its first look misses it. 20 recorded boards, 300,000 states: with the same number in both, or one less, a path on 119 of 120 (before: on none). The number holds less often then: in 55 to 72 % with the same number, in 77 to 88 % with one less.

Not known: combos that a skill of the team adds, and a 天降 of the team (more runes of one type): `--fall-chances` of `autospin.js` for a dry run.

### Count shields, counters and freezing (team 1-29, phone-proven on 12-16)
- **A count shield (首消 N 粒數盾 - 反擊) wants EXACTLY N runes in the first batch.** The gap counts both ways: 30 runes against N = 23 gave 7 counters plus the attack (暴風之舞 W5, m361, video g354). A wrong count is safe only when the move KILLS the enemy. (RS, "Proven facts")
- **An enemy that dies in the move does not counter** (m363; 歌姬 W3 in 7 runs). (RS)
- **A frozen enemy (冰結傀儡) shows the count icon greyed** (the NUM 17 icon of W2 of 千變萬化的贋造魔女) and a first batch of 6 runes against the count 17 brought no counter: m392 (千變萬化的贋造魔女 W2, frozen, enemy alive at about 46 percent, our HP full; `diva/actions.log` 22:15:31, `gods-night/b/m392.plan` `firstRunes=6`). The 30-rune move m396 killed the enemy, which proves nothing about the freeze. RS says "Counters when frozen: UNKNOWN" for the other cases; a frozen enemy that is 無法控制 still counters (地獄級 table above). (review 96 round 1)
- **冰結傀儡 gives its recovery buff even when the freeze does not take** (the enemy is 無法控制). On a bar without 無法控制 the freeze icon 2 means 2 frozen moves. (RS)
- **亡命爆擊 70% on two enemies killed by one launch is deadly**, also with 士道's no-death line (強減傷 + 「受到致命傷害 召喚師不會死亡」): 千變萬化的贋造魔女 W4, run 1, m398: HP full before the kill, dead after it, one free revive used (user-approved). Text: 「敵人死亡後 ⇒ 扣除召喚師 70% 生命力」, no 「無視意志」 in it. The safe method (user rule 2026-12-16): no launch; kill the two 邦德思基 one at a time with normal attacks through their opposite shields (#1 全消暗盾, #2 反首消光符石盾; ATK 190,365 each). (RS, H17 section 5)
- **開技消耗代價 50% costs 50 percent of MAX HP per cast.** Two casts from full leave 1 HP (free test, frames `relic9/B/32` and `relic9/B/37`). One cast from full is safe, never two. 鏖殺公 (the one-colour board skill of 十香) ignores the cost. (H16 section 2)
- **鏖殺公 removes 暴風 (storm), 結界地型 (the barrier grid) and glass-shield (加護) runes** from the board; it does NOT remove GO and END marks (they stay after it), 連環光牢, 血浴地型 or position frames. A glass rune on the start cell or on GO blocks the planner's padding (no column charge): cast 鏖殺公 first. (RS tool notes, H17 section 5) **For one turn the Dark and Heart runes that fall in are glass runes** (text: 「1 回合內 … 掉落的[暗][心]添加為加護符石」, [preset-tohka.json](../../.agents/skills/tos-phone-tour/teams/preset-tohka.json)), so it does not make a clean test board.
- **A launch (攻略) is not stopped by** the 加護 rule when no glass rune is on the board (g303), 減傷狀態 99% (free test, video g299), an ATK-0 rule (a 電擊 rune left unsolved, g312), 首消 ≥5 組, 火連擊零化 (first batch kept clean), 攻前盾, ≥7 / ≥6 連擊盾, 五屬強化盾, shape puzzles (Water shape, 洛基 and 木法沙 outlines), 10次受擊護盾, 力的印記 - 暗, and 火符石護盾 30 粒 (暴風 BOSS bar 1, m365). Surplus damage and a 2nd launch in the same move do not carry to the next bar. (H16 section 2, RS)
- **起動浮標 (buoy, 美的暴力 ‧ 內蒂 W2).** Text: 「每回合 1 個成員出現起動浮標; 只能在指定起動浮標位置起手」. The drag starts with the finger on the portrait of the member that carries the buoy; after each move the buoy goes to the next member. Text and the hand sends of 12-16 and 12-17; the tool route is `--start-portrait` ([drag.txt](../../.agents/skills/tos-phone-tour/scripts/help/drag.txt), replay-proven only). (RS, H17 section 5)
- **A marked rune is handled by the enemy text of its wave** (user rule, 2026-12-16 and 12-17: "just follow what enemy text said"): 虛之印記 - 心 (W3 of 千變萬化的贋造魔女: ten layers = death) means never clear a marked Heart; 力的印記 - 暗 stacks layers for damage. Plan by the text; send as a HAND move when the gate refuses the marked cell. (H16 section 3)

### The stone run of 12-17 (遺跡特許 遠古, team 1-28, official 十香 as helper)
- **Row rule proven on the phone:** one Magic Stone when the last stage of a row is cleared (遠古 row 4 妖相迷惑: both stages, 「你已完成遺跡特許 ‧ 妖相迷惑 獲贈 1 粒魔法石」). The wiki said so; the phone agrees. (H17 sections 2 and 5)
- **強化盾 ‧ 連續反擊 25% (哈梅爾, 遠古 W4):** the counter is 25 percent of ITS OWN ATK, twice; harmless. `--first-wave-have w,f,g,l,d` killed it in one move. (H17 section 5)
- **Count shields want exactly N** here too, **冰結傀儡 greys the NUM icon**, and the 背包上限 dialog (928 of 925 cards) blocks every battle: no fee was taken; only the user frees space. (H17 sections 1 and 5)

### Shapes and team 1-28 (see [teams/1-28.json](../../.agents/skills/tos-phone-tour/teams/1-28.json))
- Team 1-28 ignores the OUTLINED shape puzzle (指定形狀盾): Wood strict (12-15), **Light strict (法拉第, arena battle 2 wave 4, 12-16: plain move, dead)** and the loose variant (撲蝶燈球 W4 瑪特羅什卡, plain move). Phone-proven (see the profile for the cases). (H17 section 5; `arena-1216/actions.log` line "PHONE-PROVEN team 1-28 ignores the strict LIGHT shape")
- **That ignore is for the outlined shape plate only.** A 十字限盾 (cross) or 十字 / T字限盾 shield ("clear a T of 5 runes", the board shows no outline) is a different rule and the profile holds NO proof that team 1-28 ignores it. The 12-17 story stage 第五話 and 第十五話 (巡空號, T字限盾 with two T needed) were played with the forced default team and needed the real shape every time. An upright T of Light did damage (100 to 69 percent), an upright T of Heart did none, and a T of **Wood** on its side did none. The last two say nothing about the shape: the team of 第五話 was one Light card, so only Light runes attacked there. **No live move shows if a T on its side counts** (the text of the game names no direction; issue #180). (`story-1217/actions.log`, 16:30 to 16:42 and 17:20 to 17:23)
- **A Heart T deals no damage for the forced Light card** (one Light card as the whole team): the damage comes from the attribute of the card, so the shape must be of that colour (Light T). Whether a Heart shape would count for another team: not tested. (`story-1217/actions.log`, 16:37 to 16:39: "Heart T did no damage (69%)")

### Boards that lose the colour or glow (story and arena of 12-17; reader work in work order 96)
- **幽閉空間 (all runes black and white).** Text (the log of the commander: "幽閉空間 turns every rune black and white"). Look: grey runes with a symbol: cross = Light, leaves = Wood, swirl = Water, moon = Dark, flame = Fire, heart = Heart. The reader calls the cells `Hurricane` (a wrong state name). The commander read the three boards of 第二間章 第一話 BOSS 比夫隆 by the symbols on full-size captures and sent hand moves (`gods-night/b/actions.log` 16:00 and 16:07). Reader: `symbol_runes.py` (see [rune-states.md](rune-states.md)). (`story-1217/actions.log` 15:59:43)
- **A fixed board of dragon-enhanced runes** (the board after 純真狩獵, 第二間章 第一話 W1 m1): all 30 cells glow and carry the dragon badge; the operator typed a Dark as Heart at 5,1 (plan `m1h`, corrected in `m1i`; `story-1217/actions.log` 15:50:53 and 15:52:54; `m1c_col5.jpg` is the crop). The colour must come from a confident reading, not from the glow. The board after 劍骨熔毀 (16:06: columns 0 and 5 Light, columns 1 to 4 Heart, black and white under 幽閉空間, dragon badge on every cell) is another board and has no Dark.
- **爆破炸彈 (bomb runes, 巡空號 W1 to W3):** text 「爆破炸彈-水 (15,000 per touch)」 (story log, 第十五話 W1): a touch costs 15,000; the commander kept every route off the bomb cells and checked by simulation that no bomb dissolved. The reader shows bomb cells as `Fire#` (the skip list of the sends). What a dissolving bomb does was not tested.
- **Shocked runes of every colour (電擊):** a shocked Wood shows a cyan-green glow, the white share of the shocked picture test is 0.20 on Wood against 0.26 on Light; the colour shows only between the pulses: [rune-states.md](rune-states.md), work orders 96 and 101 (the colour of a shocked rune of every colour is read from a capture series, `spin.sh --shocked-series`; replay-proven, not phone-proven).
