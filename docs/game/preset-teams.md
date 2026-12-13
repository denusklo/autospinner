# Preset teams and forced teams (work order 83, facts of 2026-12-13)

Search for the team name or the stage. Status words as in [enemy-skills.md](enemy-skills.md): **phone-proven**, **text only** (read on the screen, effect not seen), **guess**. Evidence is local (`phone/screenshots/`). Texts: `phone/screenshots/preset-run/s2/TEAM-TEXT.md`, `s3/TEAM-TEXT.md`, `s4/TEAM-TEXT.md`; run report `phone/screenshots/arena-task/PRESET-RUN-REPORT.md` (PRESET); relic run `phone/screenshots/arena-task/SAT-REPORT.md` (SAT); list of presets `phone/screenshots/arena-task/RELIC-LIST-REPORT.md` (RLIST); Sunday run `phone/screenshots/arena-task/SUN-PLAY-REPORT.md` (SUN).

## Reading rule: read the team text in full BEFORE the first move

1. Open 戰鬥準備 (tabs 隊長技能, 戰友技能, 隊伍技能) and, in the battle menu, 隊伍資訊 (TEAM page, CRAFT page, member dialogs).
2. Scroll every panel to the very top first.
3. Capture, scroll, capture again until two frames are equal.
4. Count the section headers (▼ bars) and write the count down.
5. Press both page arrows (◀ ▶) until the pages repeat. Do 2 to 4 on every page.
6. In every member dialog open every tab (ACT I, ACT II, 昇華, 龍刻技能).
7. Transcribe ALL text. Write one list: "what changes the board or the move" (rune conversions, extra move time, forced start type, fixed boards, combo bonuses, leader swaps, survival rules).
8. Only then plan the first move.

**The failure behind the rule (PRESET, s2):** the TEAM panel of stage 讓精靈嬌羞吧！ has several pages. One page was read, only ▶ was pressed, ◀ never. Two sections were missed: 「以[十香]作隊長，並以[X]角色作戰友」 (it holds both 「移動符石時間 必延 10 秒」 and the touch rule 「將觸碰的符石添加為[種族]符石；將觸碰的符石轉化為強化符石；將觸碰的首 10 粒符石轉化為起手的種類符石」) and 「以[十香]作成員」. The first transcript said "NO rune changes" and "no extra move time". That was wrong. Moves were planned on a board that changes during the move. The user's own frame (`s2/cmd/a0.png`) showed the missing page.

## 新手適用 (預設隊伍 tab; leader 變量義 ‧ 莫里亞蒂, skill 魔女的詛咒)
- Team: 莫里亞蒂 (L, Light), 卓識症 ‧ 華生, 心理觀測 ‧ 克拉克, 萌緝凶 ‧ 柯南道爾, 午茶前推理 ‧ 阿嘉莎, 莫里亞蒂 (ally). Battle HP 611,497 (s4), team HP 23,785 on 戰鬥準備 (RLIST, SAT).
- **The leader must stay 莫里亞蒂.** Her team skill (text, s4): members of her type, 種族 and 人類 ignore 指定形狀盾, 攻前盾 and 固定連擊盾; the team ignores 燃燒 and 黏腐; move time +5 s; all runes count 100 percent as member runes; 一步一傷 0; clearing [+] (Light) = full HP; each 20 runes cleared = member CD -1; at the start of the turn or before our attack the leader hits 25,000,000 Wood (ignores DEF); +9 combos after a dissolve. Phone-proven: with her as leader the 指定形狀盾 did not bind on 撒達 bar 2 (SAT).
- **固定版面 (fixed board):** 「發動角色符石：回合結束時：將所有符石轉化為固定版面符石 (五屬[人類]強化符石)」. It fires only after 角色符石. Phone: the boards of stage AST stayed plain (PRESET); after the 靈魂重生 cast of the relic run all runes were enhanced (eye badge) because of that active (SAT). Do not expect a fixed board on every turn.
- **華生 ACT II 靈魂重生 swaps the leader.** Text (OCR, s4): 「將場上的符石變回原始模樣；將所有符石轉化為強化符石；點選隊長以外成員直行 1 次：隊長與點選的直行成員交換位置」. It opens a **selection prompt** with ONE column tap (see [LESSONS.md](../../.agents/skills/tos-phone-tour/LESSONS.md)). The first swap made 克拉克 leader and removed 莫里亞蒂's team skill; a second cast put her back before the kill (SAT, lesson 2). Do not cast it unless the plan swaps her back before the kill.
- **阿嘉莎 甜點的啟示 (CD 6):** self ATK x6, damage taken -66 percent, +6 combos, 2 turns (leader version), no board change, no prompt. Phone: cast 4 times in stage AST; it about doubled the damage per move (PRESET, an estimate).
- Other actives (text, SAT): 莫里亞蒂 元素魔咒 (ignores 連擊相等盾, 反首消符石盾, 符石連擊零化; then choose one of 5); 烏鴉的低語 (tap 2 kinds: first removed, second drops); 克拉克 心靈導引; 柯南道爾 惡意感知 (needs 2 members able to act; the cast opens a **selection prompt** and ONE column tap answers it; poison immunity, see [enemy-skills.md](enemy-skills.md) 90 percent poison).
- Stage AST的最強王牌: 40 stamina, 4 battles, no coin fee, NEW; **+1 Magic Stone**; about 75 moves. Waves and what each needed: PRESET "Stage 4 waves"; shields in [enemy-skills.md](enemy-skills.md). No turn limit and no enemy healing seen; HP never under 72 percent.
- Relic use: the same preset cleared 淪喪於光芒 地獄級 ([relics.md](relics.md)).

## DATE A LIVE forced teams (P2, P3, P4)
All six cards of P2 and P3 are collab "X" members at Lv 99 (IV All Max). The collab icon is written [X] in the texts. The game forces the team: no 我的隊伍 tab.

### P2 公主 ‧ 夜刀神十香 (leader skill 靈晶凝粹, Dark; stage 讓精靈嬌羞吧！ and 心跳加速的特訓 II)
- Leader: Dark, 種族 and X members ATK x100, HP and RCV x4; ally leader the same card (so twice). Battle HP 5,754,300 (s2).
- **Touch rule (text, s2 corrected, PRESET):** 「移動符石時：將觸碰的符石添加為[種族]符石；將觸碰的符石轉化為強化符石；將觸碰的首 10 粒符石轉化為起手的種類符石」. So every touched rune becomes an enhanced race rune (the **eye badge**) and the **first 10 touched runes become the start type**. A touched rune moves one cell back along the route.
- **Move time +10 s** (「必延 10 秒」). **All runes count as all five attributes** (100 percent).
- **≥10 runes cleared: ATK x10 and +10 combos** (「消除符石數量 ≥ 10：隊伍成員攻擊力 10 倍；增加 10 連擊」).
- **The 11-cell snake route (phone-proven once):** start on a Dark rune; a snake of 11 cells (start + 10 touches) over two adjacent rows, so the 11 touched cells hold the start type and form one group. Hand route `h1`: Dark start, one move cleared 鳶一折紙 (1st batch 1 combo, 50 combos shown, more than a quadrillion damage). (PRESET stage 2)
- **士道 ACT I 聖潔約會 (CD 0/5):** 「點選自身以外成員直行符石 5 次：轉化所有符石：將點選的直行轉化為該直行成員屬性種族強化符石；將其他符石轉化為[心]」; 1 turn: neighbours' ATK x5, damage reduced to 0; with 角色符石 runes move freely without dissolving; each column tap +100 心動值 to that member. It is a **selection prompt with FIVE column taps** (a repeat of a column was accepted). 攻略 (only-X team): at 心動值 ≥100 a hit of **100 兆** no-attribute damage before our attack (the hit was **not seen** in 1-fps samples, PRESET).
- 心動值 (text): +8 for each first-batch rune of the member's attribute or race; +3 when the move touches the member's column; the cap is 300 (1,000 for 十香 in a pure X team).
- Tools: the solver models only part of the touch rule. `autospin.js --convert TYPE:N` (header of `phone/autospin.js`; hand runs in [relic-dark-plan.md](relic-dark-plan.md)): the first N touched runes turn into TYPE, the picked-up rune keeps its type; with a Dark start `--convert dark:10` is the core of the 十香 rule. **Not tried live for P2.** Missing: the start type from the start rune, enhanced race runes, the ≥10 runes bonus (ATK x10, +10 combos), +10 s, and the gate for eye-badge runes. A plan that leaves out the missing parts is wrong about the board after the touch. See [backlog.md](backlog.md) section D2.
- Stage 心跳加速的特訓 II (SUN): 30 stamina, 4 battles, no coin fee, **+1 Magic Stone**. Stage 讓精靈嬌羞吧！: 30 stamina, no fee, **+1 Magic Stone**.

### P3 夢魘 ‧ 時崎狂三 (leader skill 蝕時之城, Dark; stage 炙熱的依戀)
- Leader: Dark, 種族 and X members ATK x100, HP and RCV x3; ignores ⑥ 固定連擊盾 and DEF; clearing 狂三 or race runes refills HP to 100 percent. Battle HP 3,303,261 (s3).
- **At entry and at the end of EVERY turn all runes become race-enhanced runes** (「進場時或回合結束時：將所有符石轉化為[種族]強化符石」). Every board shows the eye badge on all 30 cells. Until work order 85 `spin.sh` refused every cell every turn (every move was a hand move); since then the tools read the badge as its base colour (kind `race_badge`, [rune-states.md](rune-states.md); replay-proven on the six boards of stage 3, not phone-proven). (s3, PRESET)
- **No "first 10 touched runes become the start type" rule** in P3. Touched runes become 消炎印記 runes only against an enemy with 炎之氣 (none seen).
- Move time +3 s. **+3 combos per cleared group of X-member attribute runes (max +39)**. Probably this bonus does not count against a ≥12 連擊盾: only real combos count (**unproven**: c5 had 7 real combos and did 1 damage, and the leader got 魂暈 at c5; c6 had 8 first-batch combos, 51 shown, and won after 聖潔約會; the real total of c6 was not counted). A third reading is open: the team lines 「…無視 … 連擊護盾」 (P3 with 刻印, and P2 for [種族] and [X] members, s2 and s3 TEAM-TEXT) may name the ≥12 連擊盾; not known.
- First batch clearing all Dark: 刻印 +1 and damage reduction to 0.
- **Survival:** 以[士道]作成員 in a pure X team: a fatal hit does not kill the summoner; full HP at turn end (text). Not tested by a fatal hit; HP stayed high.
- Answer to the boss (魂暈狀態, ≥12 連擊盾): 士道 聖潔約會, 5 column taps (2, 3, 4, 5, and 4 again; repeats accepted) turned the board into member-colour columns and Hearts. Then one move (c6) won. The tap prompt of 聖潔約會 is a column-tap prompt; check for it after the cast.
- Stage 炙熱的依戀: 30 stamina, 5 battles, no fee, **+1 Magic Stone**.

### P4 聖果使命 (stage 進獻魔女的禮物 II): NOT fully read
- Known (RLIST, frame `125-after.jpg` in `phone/screenshots/relic-list/`): leader 聖果使命 (Light), HP 38,633, ATK x150, HP/RCV x5, ignores 反首消 shields. Battle HP 5,795,400 (s1 STATUS).
- **Not read by the rule:** no TEAM text, no member dialogs, no section count. Plain moves were enough: enemies 掃帚精靈 HP 100, ATK 100; 6 moves (`spin.sh` and 1 hand move, PRESET). Stage: 30 stamina, no fee, 1 per week, **+1 Magic Stone**.
- Do not assume P4 changes nothing on the board. Read it before another stage with P4.

## 異轉 stage team
The stage 收斂利爪的妖狐 forces a **solo** team: only 染香綺狐 ‧ 妲己 No. 2770 (battle HP 5,166). See [cards.md](cards.md).
