# Equipped teams and candidate teams

## Last observed team, not a current scan

[編輯隊伍 1-1](../../../../phone/screenshots/nav-1796035058-team.jpg) shows five owned positions, cost **117/195**, **12,926 HP**, and **5,678 Recovery**. The five CD readings from left to right are **6, 7, 6, 5, 5**. The leader skill is 萬惡之源 ‧ 災厄. The names below come from the separate [same-lineup skill inspection](../../../../phone/screenshots/arena-task/TEAM-SKILLS.md), not OCR guesses from the team portraits.

| Slot | Role | Card | Observed active skill |
|---:|---|---|---|
| 1 | Leader | 希望吞蝕 ‧ 潘朵拉 | 絕望的詛咒 ‧ 吞噬 |
| 2 | Member | 奏響世界之音 ‧ 莎娜 | 元素的音韻 |
| 3 | Member | 妖舞焰花 ‧ 芙拉 | 婀娜舞姿 |
| 4 | Member | 情深狐思 ‧ 蘇妲己 | 傾國傾城 · 魅術 and 醉迷眾生 |
| 5 | Member | 藍海魅槍兵 ‧ 丹尼絲 | 妖族紋章 |

The sixth battle portrait was a helper. It is not an inventory slot. Do not mix the edit-screen stats with battle HP after helper and leader effects. This lineup is not the low-damage example.

**To refresh:** Open 隊伍 only for an approved inspection. Capture each visible numbered team page. Do not press a member-replacement, copy, delete, share, or save control. Use `teams.py screen IMAGE` for its number, five CD positions, and team HP/Recovery. The command never fills names from CD or portrait similarity. For each slot, bind the name to a separately verified card detail and the same team's visible position. If the screen does not establish the identity, mark it unknown and ask the user. Record empty slots as empty only after visual inspection. Inspect any other team pages without changing the equipped team. Keep one dated entry per team; do not call an old screenshot current.

## Candidates from a single inventory snapshot

**Historical low-attack demo draft:** `teams.py candidate inventory.csv demo` selected the following five distinct copies from the six readable slots in the shipped sample. This is a relative comparison within a partial scan, not the lowest attack in the account.

| Role | Slot | Card |
|---|---:|---|
| Leader | 412 | 光盾守衛 |
| Member | 335 | 法芙尼爾 |
| Member | 204 | 皮亞沙 |
| Member | 320 | 銘黃金閃・萊昂內爾 |
| Member | 156 | 迷失者的聖炎・巴哈姆特 |

**Rough strength:** 7,418 base HP, 2,698 base ATK, 400 base Recovery, before helpers or skills. The demo ranking uses low base ATK first and high HP to break ties. This can help keep a demonstration enemy alive. It does **not** prove low final damage or enough defense for a hit.

**Defensive demo:** First verify a leader's damage reduction or HP effect in the [glossary](glossary.md). Use `demo --leader-slot SLOT` to keep that owned copy and select four lower-attack companions. Compare HP after the leader effect with the stage's largest hit. Check recovery, team cost, race restrictions, and any forced damage or follow-up attacks. If the wiki or stage evidence is missing, leave the draft unapproved.

**蒼壁 request:** The name in the historical portrait labels is **卿雲護庇・蒼璧**, with 璧. The historical slot 1 OCR missed a character and the advisory distance exceeded its cutoff. `teams.py candidate inventory.csv dragon` returns `2` for the shipped example. Do not substitute the similar name. When a fresh snapshot confirms that exact leader and four eligible 龍類 copies, the command returns their slot numbers and base stats. This is a dragon-themed draft, not proof of a team skill. If the user means another form, ask for the full title and card number.

Exclude unresolved names, materials, copies without relevant stats, and helpers. Never borrow a member from another snapshot. Check the conditions for each candidate before recommending it. A recommendation is not approval to equip it.
