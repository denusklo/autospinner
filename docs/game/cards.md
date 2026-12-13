# Cards: 強化合成 numbers, 異空轉生 of 妲己 (work order 83, facts of 2026-12-13)

Search terms: 強化合成, 技能強化, 等級強化, 強化經驗加成, quantity selector, 異空轉生, 異轉, 魅果精靈, 永恆之青魂, 虹螢騰蛇, 素材替代, 異力轉換, 妲己, 2770, 2963. Safety rules and the tool route: [backpack skill](../../.agents/skills/tos-backpack/SKILL.md); user rules for cards: [backlog.md](backlog.md) section F. Evidence is local (`phone/screenshots/`): SUN = `phone/screenshots/arena-task/SUN-PLAY-REPORT.md`, LOOK = `phone/screenshots/arena-task/DAJI-LOOK-REPORT.md`, TEAM = `phone/screenshots/arena-task/DAJI-TEAM-REPORT.md` (research, mostly wiki), DY = frames in `phone/screenshots/daji-yizhuan/` and `.../daji-level/` (the report of the 異轉 was not written when this page was made).

## 強化合成 (phone-proven, work order 81 probe of 2026-12-13)
- The screen **opens on the 技能強化 tab every time.** Tap the 等級強化 tab, then wait until a fresh capture shows the level tab and the planned tile. A read about 4 s after the tap still showed the skill list (probe 1, nothing tapped). (SUN, section DAJI-LEVEL)
- **One tap on a tile opens a quantity selector** over the tile: **CLEAR, −, a green count (1), +, MAX**, with the list dimmed. The tools do not know this screen yet (the probe stopped with exit 5, "selection may be left on the screen"). The points of CLEAR, −, + and the way out are not in `points.json`. (DY frame `daji-level/08.png`)
- **Experience of one item = item value x 1.5 (item attribute equals the card attribute) x (1 + 強化經驗加成).** Seen: Wood 6,000,000 on a Wood card, bonus +13 percent: 6,000,000 x 1.5 x 1.13 = **10,170,000** (panel: 「Lv. MAX, + 10,170,000, 累計經驗值 8,000,000 Exp」). The factor 1.5 for another attribute: **not seen**. The planner must use 1.5 x 1.13 = 1.695 for a same-attribute item. (DY frame `daji-level/08.png`)
- **Fee:** the panel read before any tap shows 所需金幣 0. With one item selected it showed **100**. A `--max-fee` of 0 is wrong; take the fee from the plan. "Lv. MAX" is the cap, not a level number.
- Result: the USER chose the items and pressed 確定: 染香綺狐 ‧ 妲己 went from Lv 1 to **Lv 91/99** and SLv 9/10 (frame `daji-level/cmd-after.png`).
- Open for the builder: [backlog.md](backlog.md) section D2.

## 異空轉生 of 染香綺狐 ‧ 妲己 No. 2770 (one-time user exception)
The user let the operator press 確定 for this card and this material option only (his words: "pB does all of it: presses 確定 on 異空轉生 (materials option 1), then plays the 異轉 stage (stamina as shown)"). The general rule stays: the user presses every final confirm.
- Menu: backpack, tap the card (it opens a menu: 移除最愛, 加入置頂, 發佈, 分享, 強化合成, 異空轉生, 昇華). Level 1 is enough for the 異轉 (wiki). (LOOK)
- **Option 1 (used):** 3 x 魅果精靈 (No. 504, Dark) + 2 x 永恆之青魂 (No. 258, Wood) + **49,500 coins** (9,900 per material, wiki formula 「召喚獸等級上限 × 100 × 材料數量」). Shown result: 天狐狂姿 ‧ 妲己 (幻化) with HP 2638 / ATK 1275 / RCV 1043 at Lv 1.
- Option 2: one more copy of the same card (9,900 coins): not possible with one copy.
- 素材替代 (6): a button next to 虹螢騰蛇 (No. 1951, owned 6) that skips the stage (wiki). **Not pressed.** The next dialog was never seen.
- **魅果精靈 source:** the 公會鎖匙商店, tab 進化素材, **55 布蘭克之匙 each** (不設時限, 不限次數). The user owned 2; one was bought (owned 2 to 3, keys 788 to 733). The 異轉 screen shows 數量不足 on all three slots until 3 are owned. The game shows no source button. (SUN)
- Dialog order (log in `daji-yizhuan/actions.log`): 異空轉生 screen 確定 → 「確定進化？」 確定 → 「進入戰鬥」 收斂利爪的妖狐, 體力 30, 戰鬥 3, NEW → 確定.
- **Stage 收斂利爪的妖狐** (30 stamina, 3 waves, forced solo team: only 妲己 2770, battle HP 5,166, her actives 穿透人心的惑力 (ACT I) and 泯滅原則的絕色 (ACT II)):
  - Wave 1: two 六目蜈蚣, CD 2, ATK 682, DEF 27,000, 【攻前盾】 and 【全消木盾】 ([enemy-skills.md](enemy-skills.md)). ACT I cast first (for 攻前盾), then 1 move.
  - Wave 2: 星火鱗跡 ‧ 奇行飛蛾, CD 2, ATK 1,813, DEF 53,000, 【反首消火符石盾 - 反擊】 and 【首消 ≥6 組屬性符石盾】. ACT II cast, then about 22 moves (`t2` to `u24`) and a second ACT II cast; STATUS showed `enemy_hp=1%` for 13 moves in a row. The cause is not recorded.
  - Boss 天狐狂姿 ‧ 妲己: CD 1, ATK 1,359, DEF 68,000, 【陰之氣 - 拘束】 (5 layers), 【淨化印記 - 光】, side mark ≥6 COM. Moves: one hand move (`c1`, all 6 Light runes in the first batch; the aura icon was gone on the next frame), one hand move (`c2`) that ended the stage. A `spin.sh` try with `--total-combos=6+` was refused (exit 1).
- **Result:** the card is **天狐狂姿 ‧ 妲己, No. 2963** (幻化), **Lv 91/99, SLv 9** kept (frame `daji-yizhuan/c2-after.png`: HP 3575, ATK 1728, RCV 1557, ACT I 逐蠱清心訣 CD 6). Level and skill level are kept: **phone-proven**.
- **異力轉換 (switch to 染香仙韻 煉化, No. 2962): not done.** The wiki says one manual switch registers the second form and that switching is free and repeatable; both are **wiki, unverified**. The button and its cost were not read in the evidence. Team and leader research for 2962 (wiki texts, damage model, guesses): TEAM.
- The card was a favourite and 使用中 (in a team) before the 異轉. What the game did to the team slot was **not read**: look at the team before the next battle.
