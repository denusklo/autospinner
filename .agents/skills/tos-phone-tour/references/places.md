# City map and other places

These locations apply to the observed 1080x2340 screen. Seasonal icons can change. Use the current label and screenshot, not the coordinates alone. Local city evidence: `phone/screenshots/places-20261203-105138/`.

## City map (主畫面)

On the normal bottom bar, BATTLE (540,2172) returns to the city. If the city is already open, BATTLE does nothing. 背包 (271,2196) opens 召喚獸背包. See the [backpack skill](../../tos-backpack/SKILL.md).

| Place | Observed tap | What opens | Risk or exit |
|---|---|---|---|
| 額外任務 | (125,372) | Quest board: 初階 / 中階 / 高階 / 簽到, points, and rewards such as 黑金召喚券. | Some tasks require stamina or summons. Close X (989,96). |
| Collaboration PV | (329,384) | YouTube, outside the game. | Avoid during a tour. If open, use Android BACK. Drag any remaining video window off the bottom edge. Inspect the game again. |
| 盛宴聖果 | (530,372) | Daily chest. Choose one reward from 12:00. Observed storage: 0/6. | For inspection, close X (1006,84) without a selection. |
| 訓練所 S2 | (132,576) | 召喚師訓練所: 建構試煉, 資訊中心, 補給商店, 每週試煉, 挑戰試煉. | X leads to 召喚師自設關卡. Its back arrow leads to 活動. |
| 限時任務賞 | (329,576) | Login reward notice, then an event quest board such as 聖果與毒龍任務賞. | Tasks include stamina and summons. Close X (989,96). |
| 元素連鎖 | (530,576) | An enemy grid with 開始戰鬥. | No bottom bar. Do not start the fight during inspection. Use the back arrow (108,293). |
| 時光旅塔 | (883,948) | 神魔戰鬥通行證 and its task list. | Entry claims completed tasks automatically. 刷新 and 商店兌換: not verified. Close X (989,79). |
| 靈罩塔 | (197,1272) | The label did not open the tower. | Use 活動 › 大型活動 instead. |
| 召喚師基地 | (902,1296) | First visit: five tutorial pages. Next (1027,1169), then 確定 (557,1987). Tabs: 休息房間 / 功能房間 / 朋友房間. | Rooms train skill EXP or produce resources. Friend gifts give stamina and friend points. Expansion toolkits come from 以諾塔 stages. 解鎖【下一層】: not verified. Close X (994,72). |
| 新故事 | (560,1423) | 主線故事, 副線, and 以諾時代. | Distinguish 劇情 from 戰鬥 before entry. |
| 交錯命途 | (552,1728) | 尋覓聖果之力, with 古神遺跡, 任務, a center item control, and 召喚. | **The item control replaces BATTLE at (540,2172). Do not tap it.** Close X (989,79). |
| 深淵祭壇 / 召喚 | (984,2196) | 封印召喚 banner and pity counter. | One 魔法石封印 costs 5 Magic Stones. Ten cost 50. Summons require explicit approval. Use the back arrow (108,293). |
| 商店 | (811,2196) | Shops include 元素球商店, 魔石商店, 禮包商店, 珍念時光商店, 公會鑰匙商店, 喚靈商店, 元素商店, 貨幣商店, and expansion items. | Purchases spend currency and require explicit approval. Close paid offers with X only. |
| 隊伍 | (96,2196) | 編輯隊伍, leader skill text, and 分享隊伍. | Inspect only. Each team change requires explicit approval. |
| ≡ menu | (991,79) | 獎賞, 遊戲公告, 聊天室, 狂歡命運儀, 社群, 掃描, 設定, 其他. | Tap ≡ again to close. |

## Read screen text

Use `screen.py IMAGE --json` with the repository `.venv` Python. OCR is required for stamina, its timer, stones, coins, tickets, backpack usage, souls, and selection counts. A `null` field means unknown. Use cropped OCR for visible numbers that lack a structured field.

Before **every confirmation**, scan a fresh full screenshot for warnings with `screen.py IMAGE --json`. Inspect the full image, even if `warnings` is `[]`. Compare the action, target, and cost with the user's approval. For any warning, mismatch, or unreadable required value, stop and inspect the image. OCR never authorizes a tap. The optional after-tap warning scan cannot replace this check.

From the repository root, use `.venv/Scripts/python .agents/skills/tos-phone-tour/scripts/ocr.py IMAGE --json` to read a local image. Each box contains the raw text, confidence score, and four corners in input-image pixels. For a full 1080x2340 capture, add `--region x1,y1,x2,y2` to inspect one area. The right and bottom limits are exclusive.

For read-only name or label checks, give `ocr.py` one `--expect TEXT` per label. Never use its exit code as a tap gate. The helper compares normalized Simplified Chinese within each box. It ignores spaces and punctuation and accepts edit similarity of at least 0.8. OCR can read 隊 as 隧, 選 as 遥, or 潛 as 潜. If a required label is missing (exit 1), stop and inspect the image.

For a 分解 dialog, inspect the full-screen warning scan for `稀有` and `潛力`. A match means stop and ask the user. A missing match does **not** mean the selection is safe. Inspect the full dialog and portraits. Require approval for the exact cards, even if no warning appears. Never tap 確定 based on OCR alone.

## Returning-player tasks (回鍋任務)

Open 額外任務. The help screen calls this time-limited program 回鍋任務. Rewards include 黑金限定角色「霸王入陣・項羽」. On 2026-12-03, all 初階 tasks and 簽到 days 1 through 5 showed CLEAR. 中階 and 高階 remained open. Their tasks include spending 1000 or 3000 stamina, guild activities, arena battles, summons, and hell stages. A task is not approval to spend stamina or summon. Evidence: `phone/screenshots/stamina-20261203-125651/q5.jpg`, `q6.jpg`, and `q7.jpg`.

The progress record for 2026-12-03 at 14:30 shows 25/100 points. For 中階, the stamina bar indicated about 650 of 1000. Summons were 1/5, guild tasks 0/5, and arena battles 0/5. Two 遺跡特許 hell stages remained open. 高階 had similar targets at two to three times the 中階 totals. The summon task spends Magic Stones and requires explicit approval. See `phone/screenshots/dismantle-souls-20261203-142654/q2.jpg` and `q3.jpg` for the progress bars.

**Later readings, not current progress:** On 2026-12-03 after the three event clears, both stamina counters showed 760 (of 1,000 and 3,000). Arena was 4/5, 一秒分離術 was 0/1, and points were 25/100. After another 90 stamina, 850/1,000 was an estimate only. The December 4 relic clears did not show the final task counters. Read the current board before another entry. [Task readings](../../../../phone/screenshots/arena-task/STONES-REPORT.md), [later estimate](../../../../phone/screenshots/arena-task/STAMINA-2-REPORT.md). Evidence can be local-only.

**Stamina recovery:** On 2026-12-04, two [timed readings](../../../../phone/screenshots/arena-task/DROPS-REPORT.md) showed one point per **eight minutes**. The elapsed time was 10:16. The countdown changed from 06:05 to 03:49 as stamina increased by one. Use the current countdown for the next point. Arena tickets use a separate [noon reset](arena.md).

## Events hub (活動)

From the city, open 訓練所 S2 (132,576). Tap X (994,84). On 召喚師自設關卡, use the back arrow (108,293) to reach 活動. Inspect the tab before selecting an event. The tabs are near y=505. Evidence: `ev.jpg`.

| Tab | Observed x | Contents |
|---|---|---|
| 古神遺跡 | 150 | Limited dungeons, including SPECIAL 週四資源關, RECOMMENDED, CALAMITOUS, and ULTIMATE rows. |
| 大型活動 | 390 | 元素連鎖, 初心試煉塔 (新手適用), 靈罩塔, 每月挑戰, 召喚師自設關卡, 龍刻遊玩模式. |
| 遺跡特許 | 690 | 遠古遺跡 card collection. Observed progress: 30/275. |
| 育成訓練 | 930 | 敵技訓練 (初階/進階), 靈魂之日, 龍刻之日, 元素之日, 黃金之日 (EXTRA), 貪婪之日 (EXTRA). |

Under 育成訓練, open 靈魂之日 and inspect 沉積的原髓. The stamina costs are 初級: 30, 高級: 45, and 超級: 60. The 超級 clear on 2026-12-03 gave five max-level soul cards. Inspect the available backpack space before another approved entry. The cards are dismantle candidates only. Obtain explicit approval for the exact cards before dismantling. Evidence: `phone/screenshots/stamina-20261203-125651/pair.jpg` (dungeon list) and `phone/screenshots/soul-20261203-130721/res.jpg` (result).

The observed 元素連鎖 grid had five rows and five columns. The 訓練所 S2 screen showed PHASE I to III. 限時任務賞 included seven login days, five summons, and stamina tasks at 200 and 1,500. 交錯命途 showed 15 reward rows. These were seasonal displays, not current targets. See the [dated stages and relic fees](stages.md) before budgeting a battle.

## First login of the game day

Inspect each notice before using its control. Do not apply the entire sequence as a tap batch.

1. 你有新情報: OK only.
2. Stream or merchandise advert: X at the top right.
3. 活動 list: X (994,80).
4. 遊戲公告 login notice: 確定 (540,1577).
5. 簽到獎賞: 確定 (540,1310).
6. 瘋頭月禮包: close with **X (970,293) only**. Never tap 購買.
7. Quest reward or collaboration notice: 確定. Do not open 前往連結 or 官方網站.

## Story routes

- Open 新故事. For 主線故事, use the center control. Select the visible seal (嶄新第 1 封印 at (365,1340)). Swipe the seal cards horizontally. Tap the center card (540,1200), then the chapter row (525,490). Inspect the stage list. The back arrow (108,293) moves up one level here.
- In 嶄新第 1 封印, 倨傲貫穿 contains 第一間章 眾生傲慢. 突破第一層 contains 攻略以諾塔 I and 攻略以諾塔 II. The main menu showed 嶄新第 1..4 封印.
- On 困難, 攻略以諾塔 I costs 25 to 30 stamina. Ordinary enemies have 0.4 to 1.1 billion HP. Bosses have about 4 billion HP and 45 million defense. In 主線故事 › 嶄新第 2 封印 › 第二間章, enemies have 6 to 79 billion HP. Both routes were beyond the observed team's strength. Inspect the live stats before considering either route.
- For 副線, use (202,1838) in 新故事. For 以諾時代, use (878,1838). Subsequent routes and costs: not verified. Read the live preview.
- The observed 劇情 stages cost nothing and give +10 stamina. Chapter completion gives 1 Magic Stone. 獎賞 can also contain a summoner card.
- If 返回選單 does not respond during the result animation, capture the screen. Retry once only if the same control remains after the animation.
- A level-up screen can intercept 返回選單. Capture the screen. Retry only after the level-up screen closes and the control is visible again.

## December 7 update: 2026.700, 1080×2340

| Path | Observed tap | Screen, risk, and exit |
|---|---|---|
| 回鍋任務 › 高階 › stamina details | (920,866) | Shows exact progress. Tap the empty margin (60,1585) to close details. X (989,98) closes the board. A free arena receipt can cover the board after login. |
| City › guild castle | (166,1590) | Opens TOP 100 公會. 任務 (943,1484) showed a key-cap notice instead of a list. 確定 (540,1276) returned to the hall without spending keys. |
| Guild hall › 成員 / 展覽室 | (316,1490) / (227,1665) | Member ranking: Back (108,296). Exhibition list: the normal BATTLE bar (542,2174) returned to the city. |
| City › 召喚師基地 | (904,1295) | Opens 休息房間. 功能房間 (541,189) showed B1 練技房間1. 朋友房間 (902,187) showed decorated rooms, gift controls and a 0/30 gift limit. Avoid the unlock, gift and resource controls. |

[City layout](../../../../phone/screenshots/tour-live-20261207-171628/r06-after.jpg): 心動之約 now occupies the former 交錯命途 position. 收集角色進度資訊 occupies the former PV position. The previous training, task-reward and element shortcuts at y=576 were not visible. The bottom-right button has new collaboration artwork. Do not use old seasonal coordinates without reading their current labels.

| Additional route (2026.700) | Observed tap | Result and risk |
|---|---|---|
| City › 時光旅塔 › 任務 | (899,947), then (996,569) | Entry showed the reward track. The task tab showed four active tasks, refresh controls, and timed slots. Do not press 刷新 or 領取 during inspection. |
| 時光旅塔 › 商店兌換 | (901,2232) | Opens 通行證商店. The 旅塔印花 tab showed 30 stamps per card, with one purchase available per card. X (1003,74) returns to the pass. Its X (1003,72) returns to the city. No item was selected. |
| ≡ › 設定 / 其他 | ≡ (993,81); 設定 (928,1144), 其他 (928,1279) | Settings includes system, preference and music tabs. 確定 (540,1836) closed unchanged settings. 其他 lists reward codes, contacts, game information and other services. Avoid changes. |
| ≡ › 獎賞 | (926,352) | 目標獎賞, 限時獎賞 and 往日獎賞. Do not tap reward rows or 自動領取. The ≡ menu remains available. |
| ≡ › 社群 › 朋友 / 信箱 | 社群 (931,885), 朋友 (367,506), 朋友列表 (391,724); 信箱 (348,1149) | Back (108,295) exits each friend list level. Avoid batch deletion, requests and Facebook sync. Mail X (1003,74) returns to 社群. Do not select threads. |
| 商店 › 公會鎖匙商店 | 商店 (813,2203), shop (804,1281) | Current shop banner: 限時商店. The key shop lists 靈魂石, 練技素材 and 進化素材. The key ratio is not backpack usage. The normal bottom bar exits without buying. |
| 背包 › owned card | Hold a verified slot for 900 ms, e.g. (326,551). Android BACK exits. | The normal backpack popup for an identified card shows card-specific controls. No. 216 showed 強化合成 and 潛能解放; No. 2306 showed 突破等級. Tap the empty margin to close. Never use this shortcut in selection mode. |
| City › 心動之約 › 古神遺跡 | (540,1737), then (108,2236) | Current event venue has a center 精靈觀測 control, not BATTLE. Use the lower-left 古神遺跡 for the event tabs. |
| Events › 育成訓練 / 遺跡特許 | (933,506) / (672,511) | Daily resources and relic collection. Scroll the relic grid from (530,1900) to (530,710) for 地獄遺跡. No portrait tap or unlock is necessary. The normal BATTLE control returns to the city. |
| 大型活動 › 召喚師自設關卡 | (403,506), then (542,1516) | Four events on December 7. No 元素連鎖 or 靈罩塔 entry. The dark 召喚師訓練所 control (890,1838) did not open. Back (108,295) returned to 大型活動. |
| Guild hall › 公會代表 | (842,1665) | Shows the representative and equipped item. Tap empty margin (52,1809) to close. Avoid 更改公會代表. |
