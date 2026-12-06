# Card glossary

**Coverage:** The [inventory example](../../../../phone/datasets/cards/inventory.csv) contains seven selected slots from the December 1 backpack (904/905). It is not a current inventory. Six names agree with the portrait model. Slot 1 is unresolved. The CSV keeps the slot, crop, detail path, both image hashes, OCR reading, and matcher result. A blank means unknown, not zero.

## Names in the example

| Card | Slot | Copy Lv / skill Lv | Displayed CD | Wiki record to refresh |
|---|---:|---|---:|---|
| 迷失者的聖炎・巴哈姆特 | 156 | 1 / unknown | 15 | [Card API](https://tos.fandom.com/zh/api.php?action=parse&page=迷失者的聖炎_‧_巴哈姆特&prop=wikitext&format=json) |
| 翱翔銀翼・科雷 | 162 | 99 / 12 | 5 | [Card API](https://tos.fandom.com/zh/api.php?action=parse&page=翱翔銀翼_‧_科雷&prop=wikitext&format=json) |
| 皮亞沙 | 204 | 1 / unknown | 19 | [Card API](https://tos.fandom.com/zh/api.php?action=parse&page=皮亞沙&prop=wikitext&format=json) |
| 銘黃金閃・萊昂內爾 | 320 | 1 / 10 | 8 | [Card API](https://tos.fandom.com/zh/api.php?action=parse&page=銘黃金閃_‧_萊昂內爾&prop=wikitext&format=json) |
| 法芙尼爾 | 335 | 1 / unknown | 19 | [Card API](https://tos.fandom.com/zh/api.php?action=parse&page=法芙尼爾&prop=wikitext&format=json) |
| 光盾守衛 | 412 | 30 / 10 | unknown | [Card API](https://tos.fandom.com/zh/api.php?action=parse&page=光盾守衛&prop=wikitext&format=json) |

No saved card-page response established the leader skill, active skill name, team skill, or series for these six cards in this build. The links are lookup targets, not evidence that a lookup succeeded. Do not infer a shield effect from the name 光盾守衛. Do not add slot 1 under 蒼壁 or 蒼璧 until the name has an answer for that evidence.

## Verified wiki examples, not ownership records

These facts come from the saved [card wikitext](../../../../phone/screenshots/drops-20261204-0128/wiki-cards.txt) and [expanded card tables](../../../../phone/screenshots/drops-20261204-0128/wiki-stats.txt). They describe card types, not current copies. In particular, the later [ten-card receipt](../../../../phone/screenshots/arena-task/CARDS-2-REPORT.md) records the removal of specific copies.

| Card | Attribute / race / rarity | Leader | Active, initial CD → minimum CD | Series / team skill |
|---|---|---|---|---|
| [549 銀曉信徒](https://tos.fandom.com/zh/api.php?action=parse&page=銀曉信徒&prop=wikitext&format=json) | 光 / 人類 / 3★ | 聖之力: Light ATK ×1.5 | 橫掃攻擊 ‧ 光, 14 → 5; three Light hits to all enemies | 異神使徒 / unknown |
| [578 蘊魔晶寵](https://tos.fandom.com/zh/api.php?action=parse&page=蘊魔晶寵&prop=wikitext&format=json) | 暗 / 強化素材 / 5★ | 邪之力: Dark ATK ×1.5 | 橫掃攻擊 ‧ 暗, 14 → 5; three Dark hits to all enemies | 靈魂精髓 / unknown |
| [2372 貝貝豬](https://tos.fandom.com/zh/api.php?action=parse&page=貝貝豬&prop=wikitext&format=json) | 光 / 強化素材 / 5★ | 聖之力: Light ATK ×1.5 | 橫掃攻擊 ‧ 光, 14 → 5; three Light hits to all enemies | 素材 / unknown |

## Update procedure

1. Use the export from a single scan. `glossary.py` looks up only agreed names and names with a user answer. It retains the snapshot and lists unresolved slot numbers, even if no name is readable. A second copy gets its own slot but does not need a second wiki lookup.
2. Use `action=parse`, the exact full form name, `prop=wikitext`, and `format=json`. The saved 銀曉信徒 page, for example, contains `{{549|圖鑑}}`, not the skill descriptions. Use `prop=text` on the **same page** to expand the table. Keep both responses in the run cache. The parser compares the page ID, title, template number, expanded number and name, and any number from the copy.
3. Copy the leader name and effect, all active skills with their CD ranges, the series, and the team-skill activation conditions. Keep restrictions and helper requirements. The parser reads skill headings from HTML table headers. A link inside an effect does not start a new section. If only unstructured text is available, review the source instead of publishing a partial effect. A recognized icon label stays in the effect text. An unknown icon marks the effect incomplete. Each active skill needs its own numeric CD before its effect description. `CD unknown` on one skill requires review even if another skill has a CD. If the layout does not parse, inspect the cached source and cite the reviewed text. A missing team-skill section means unknown. A variant, redirect to a different name, or conflicting number requires review. Do not apply another form's skills.
4. When the source and the image disagree, keep them separate. Never use a wiki value to resolve an unreadable portrait or make a team change.
