# The options of the PC tools, and where they are in the app

This page is made from the one table in `options.py`. Do not change it by hand: `python bridge/options.py --page` writes it, and a test compares it with the table (`test_options.py`).

**In short**

- The PC tools and the PC service have 54 options. The Rules panel of the app has 18 of them, in 22 lines of keys. The panel scrolls and has room for 40 lines.
- 715 commands were typed with the PC tools until 2026-12-26. The app can make 521 of them as they were typed. It can make 551 when the PC reads the arena and the GO and END marks on the picture by itself, as it does today.
- With the wider searches of the PC in the place of `--beam` and `--max-path` it is 597. The path is then not always the same one.
- The largest gap is `--use-team-ignores`: 98 commands. 70 of them also name the enemy of the arena.

## The panel, as the app draws it

```
Combos, first batch          at least   4 | 5 | 6 | 7 | 8 | 9 | 10 | try most
                             exactly    3 | 4 | 5 | 6 | 7 | 8 | 9 | 10
Non-Heart combos, 1st batch             4+ | 5+ | 6+ | 7+ | =4 | =5 | =6 | =7
Combos, whole move           at least   5 | 6 | 7 | 8 | 9 | 10 | most
Must clear, 1st batch                   水 | 火 | 木 | 光 | 暗 | 心
Never clear                             水 | 火 | 木 | 光 | 暗 | 心
Not in 1st batch                        水 | 火 | 木 | 光 | 暗 | 心
Clear a colour                          水 | 火 | 木 | 光 | 暗 | 心 | most
Clears in twos (2消)                     水 | 火 | 木 | 光 | 暗 | 心 | 1st only | 1 turn
First runes turn (轉化)                   − | 5 | + | 1 turn
Shielded runes                          all in 1st | keep 1+ | keep 2+ | keep 3+ | keep 4+ | keep 5+ | keep 6+ | clear none
Shape alone, 1st batch                  L | T | + | 1 | 2 | 3
                             rune type  水 | 火 | 木 | 光 | 暗 | 心
Green grid 結界地型                         only 1st batch clears
Move time, at most                      1 s | 1.5 s | 2 s | 2.5 s | 3 s | 3.5 s | 4 s | 4.5 s
Runes, 1st batch                        − | 13 | + | or more
Enhanced runes, 1st batch               水 | 火 | 木 | 光 | 暗 | 心
Many runes of one colour                水 | 火 | 木 | 光 | 暗 | 心
                             at least   5 | 6 | 9 | 10 | 12
                             or         15 | 20 | 25 | 30
Equal groups, 1st batch                 水 | 火 | 木 | 光 | 暗 | 心
Combos, at most                         − | 4 | +
```

Each row has one value or none. In the seven rows with the colours each colour is its own switch. A colour stands in one of the rows `Never clear` and `Not in 1st batch`, not in both. `1st only` in the row `Clears in twos` says in which batch the marked colours count, `1 turn` says how long 2消 counts (the two can go together), and `most` in the row `Clear a colour` makes a wish of the rule. None of these keys goes without a colour. A mark counts only after the key Use.

The rows `First runes turn`, `Runes, 1st batch` and `Combos, at most` have a number and no keyboard. A tap on the number marks the row, or takes the mark away. `−` and `+` change the number and mark the row. The number stays there when the row has no mark, and then it counts nothing.

The row `Shape alone` has three groups of keys: the shape, the number and the rune type. Mark the shape first: the other keys are grey before that. The number begins with 1. The rune type can stay without a mark: then each type counts, and Heart comes last. A second tap on the shape takes the whole row away. The row `Many runes of one colour` has two such groups: the colour first, and the number begins with 6.

The last five rows are for the shields that count runes, groups or combos (work order 179). They go together with each other and with nearly every other row. `Equal groups` needs two colours or more.

The signs: 水 Water, 火 Fire, 木 Wood, 光 Light, 暗 Dark, 心 Heart.

## Every option

The last column says how many of the recorded commands have the option. A `-` is a setting that the tools have in no command.

| Option | What it does | In the panel | Good to know, or why not and what brings it | Typed |
|---|---|---|---|---|
| `--first-combos` | The first batch makes at least N combos, or exactly N (enemy text: 固定 N 連擊盾). | **yes**: Combos, first batch | `try most` has no floor and is one short search: on 85 of 131 recorded boards it made fewer first-batch combos than `at least 5`. For many combos take a number. It goes with no rule for the whole move. | 238 |
| `--first-attr-combos` | The first batch makes at least N (`N+`) or exactly N (`=N`) combos that are not Heart (enemy text: 首消 N 屬). | **yes**: Non-Heart combos, 1st batch | A Heart combo can clear too: it is not counted. All five colours count together, it is not one colour. | 40 |
| `--total-combos` | All batches of the move together make at least N combos. | **yes**: Combos, whole move | Runes that fall in from above are not counted: 30 runes make at most 10 combos, and more only with `Clears in twos`. `most`: as many as the search finds. | 49 |
| `--first-wave-have` | The first batch clears a group of EACH marked colour (enemy text: 三屬盾, 五屬盾). | **yes**: Must clear, 1st batch | The five-colour shield: mark the five colours without Heart. | 114 |
| `--keep` | NO batch of the move clears a rune of a marked colour, so these runes stay on the board. The row below is for a colour that only the first batch must not clear. | **yes**: Never clear | New runes fall in at random and can still clear a marked rune. The PC takes a path with a small risk, and the status line says the rest: `火 stays 93%`. It counts with each type equally often: a team with a 天降 of its own changes that. More marked colours leave fewer combos, and the first batch is often small (3 or 4 combos): when it counts, set `Combos, first batch` too. With all six marked no rune can clear: the PC then says that there is no path. Under the green grid only the first batch clears. An app without the row `First runes turn` has the key `1st only` in this row in the place of the row below. | 0 |
| `--first-wave-no` | The first batch clears NO rune of a marked colour. A later batch can clear it (enemy text: 連擊零化). | **yes**: Not in 1st batch | It goes together with `Never clear` for another colour. When the two rows hold all six, no rune can clear, and the PC says so at once. More marked colours leave fewer combos of the first batch. An app without the row `First runes turn` does not have this row: there the key `1st only` says it for each marked colour of `Never clear`. | 117 |
| `--clear-all` | The first batch clears EVERY rune of a marked colour that is on the board (enemy text: 首消全 X 盾). With `most` it is a wish and no rule: the path clears as many runes of the marked colours as it can in the whole move, and still makes good combos. | **yes**: Clear a colour | With one or two runes of the colour on the board there is no path that clears them all. `most` is never a reason for `No path`, and the status line says how many clear: `水火 14/16`. A few more of these runes can cost a combo. | 152 |
| `--2-match` | A line of TWO runes of a marked colour is a combo: in every batch, or with `1st only` in the first batch only. It counts for the whole battle, also after `Next wave` (a team skill). With `1 turn` it counts for one played move and then goes away by itself (the skill of a card); a 2消 of the battle that you had before comes back then. It is what your team can do, not what the enemy wants. | **yes**: Clears in twos (2消) | Mark it only when the team can do it: the path counts on these combos. No live wave has proven it yet: Auto holds, and you look at the path and tap Go. A new enemy does not put it in doubt. It goes away when the battle ends, and at Start. The PC does not always see a move that you play by hand: then mark this row as it was before the card. It goes with every other rule but the L shapes. Under the green grid it counts in the first batch, the only one that clears there. A colour under the no-entry sign cannot clear in twos: the PC then says so. An app without the key `1 turn` has `not 1st` in its place, and there 2消 goes at Next wave. | 0 |
| `--convert` | The first N runes that the finger touches turn into the type of the start rune (轉化), before the first batch. The start rune does not count, and a rune that is touched two times counts two times. The PC picks the start rune and the path for the board after them. It counts for the whole battle, also after `Next wave` (a team skill). With `1 turn` it counts for one played move and then goes away by itself (the skill of a card); a 轉化 of the battle that you had before comes back then. | **yes**: First runes turn (轉化) | It is off until you mark it. A tap on the number marks it or takes the mark away. The keys `−` and `+` change the number (1 to 30) and mark it. A number without a mark counts nothing. Mark it only when a card or the team does it: without it the runes do not turn, and the move is another one. No live wave has proven it yet: Auto holds, and you look at the path and tap Go. It goes with every other rule but the L shapes. It goes away when the battle ends, and at Start. The PC does not always see a move that you play by hand: then set this row as it was before the card, the number of your team or no mark. When your app does not have this row, it is an older one. | 0 |
| `--shield-rule` | What the path does with the shielded runes (加護): all of them clear in the first batch, none clears in the whole move, or at least N are still there after the move. | **yes**: Shielded runes | The enemy text says which. It is never set by itself, and it is never carried to the next wave. Keep 7, 8 or 9 has no key: the line has room for 8 keys, and nobody typed it. | 26 |
| `--shape-groups` | The first batch makes at least N groups that are each exactly this shape of five runes: L, T or + (enemy text: L字限盾, T字限盾, 十字限盾), in any direction. With a rune type each of them has this type (水T字限盾). | **yes**: Shape alone, 1st batch | One shape at a time. Without a rune type each group can have another one, and Heart comes last: only when the other types do not make the shapes. It goes alone: beside any other rule about the enemy or the team its keys are grey (clear the others first). Only `Green grid` and `Move time` can stand beside it. It needs a board without marks, also without shielded runes. One or two groups are found with each `Move time` from 1.5 s. Three need a longer path: with 2.5 s they are found nearly always, with 2 s three + on 3 of 5 boards, with 1.5 s three T on about half of the boards and three + on 1 of 7. All three shapes are proven on the phone, T and + with one group. An app without this row has the row `L shapes alone, 1st batch` in its place. | 0 |
| `--overlay` | Only the first batch clears: the path is made for the most combos of the first batch, and a number for the whole move counts for the first batch (enemy text: 結界地型). | **yes**: Green grid 結界地型 | The PC sees the green grid on the picture by itself and does the same without this rule. Set it when the enemy text names the grid and the PC does not see it. It goes with every other rule. | 0 |
| `--move-time-ms` | The path fits into this time. For an enemy that cuts the move time. | **yes**: Move time, at most | The PC keeps 0.15 s spare, and after the move it also looks if the finger was faster than this time. 1.5 s gives a path of 32 steps at most, 5 s one of 120. More than 5 s is never a choice: the game would cut such a path in the middle. | 249 |
| `--first-runes` | The first batch clears exactly N runes, or at least N with `or more` (enemy text: 首消 N 粒數盾). | **yes**: Runes, 1st batch | The shield wants the exact number: 30 runes for 23 gave 7 counters. A tap on the number marks it, and `−` and `+` change it (3 to 30). It goes without a number of combos in the first batch: the runes decide how many can be there. 13 to 23 runes were found on each of 60 recorded boards, 25 on 55. Auto holds until one live move has proven it: look at the path and tap Go. | 0 |
| `--first-wave-have-enhanced` | The first batch clears an ENHANCED rune (its sign shines) of EACH marked colour (enemy text: 光暗, 三原屬, 五屬強化盾). | **yes**: Enhanced runes, 1st batch | The PC reads the enhanced runes on the picture. With no enhanced rune of a marked colour it says so. It does not go beside `First runes turn`: nobody has seen what a turned rune does there. Auto holds until one live move has proven it: look at the path and tap Go. | 4 |
| `--type-runes` | At least N runes of the marked colour clear in the whole move, in all groups together (enemy text: ≥N 粒 X 符石盾). | **yes**: Many runes of one colour | A path with all of them in the first batch comes first, because that batch is certain. When the board has too few of these runes the PC says so at once. Auto holds until one live move has proven it: look at the path and tap Go. | 0 |
| `--equal-groups` | The first batch has the same number of groups of each marked colour, one at least (enemy text: 連擊相等盾, for example 水火). | **yes**: Equal groups, 1st batch | Mark two colours or more. Other colours can clear too, as many as they like. Auto holds until one live move has proven it: look at the path and tap Go. | 0 |
| `--most-combos` | The whole move makes N combos at most (enemy text: ≤N 連擊盾). | **yes**: Combos, at most | New runes fall in and can make combos too. So the path has fewer combos than the shield allows, and the status line says how sure the number is: `<= 4 holds 97%`. For more combos set a number in `Combos, whole move` too: then the risk is larger. Combos that a skill of the team adds are not known to the PC. Auto holds until one live move has proven it: look at the path and tap Go. | 0 |
| `--combo-policy` | `auto`: the PC tries for more combos by itself until its search time ends. `off`: one plain search. | no | `auto` is always on when you ask for no number of combos (`spin.sh` typed it by itself). For a short search there is the box Fast. **Not planned: only when a battle shows that it is missing** | 352 |
| `--dry` | Plans and does not touch. | no | The box NO TOUCH on the settings screen does it. **Never** | 218 |
| `team` (`--team`) | The team: its longest path and its own rules. | no | It is chosen before Start, not for a wave. Today you type its ID on the settings screen. The PC takes only a team whose skill texts were read in full on the phone: another one is refused at Start, and the text says what is missing. **The choices of the settings screen: order OP-3 of issue #119** | 98 |
| `use_team_ignores` (`--use-team-ignores`) | Plays a board with a shape shield as an ordinary board, when the team is proven to ignore the shape. | no | It takes a stop of the PC away: the owner decides that first. **The choices of the settings screen: order OP-3 of issue #119** | 98 |
| `defender` (`--defender`) | The name of the arena enemy whose text you read. | no | You say it after you read the enemy, with the key Enemy read. That key has no names yet: it says only that you read the text. **The choices of the settings screen: order OP-3 of issue #119** | 70 |
| `arena` (`--arena`) | Says that this is a battle of the arena. | no | The PC sees the arena on the picture by itself. **Not planned: only when a battle shows that it is missing** | 68 |
| `--max-path` | How long a path of the one fixed search can be. | no | As `--beam`. For a short path take `Move time`. **Never** | 46 |
| `--beam` | How many boards the search keeps at each step. | no | A setting of the search, not of the path. It switches the wider searches of the PC off. **Never** | 44 |
| `--start` | The path starts on this cell. | no | The PC reads the GO mark on the picture by itself. **A mark on the board: issue #129** | 31 |
| `--end` | The path ends on this cell. | no | The PC reads the END mark on the picture by itself. **A mark on the board: issue #129** | 31 |
| `--max-moves` | The path has N steps at most. | no | It had a line until 2026-12-26: `Clears in twos` has it now, and `Move time` makes the path shorter too. **A longer panel: no order yet** | 15 |
| `--no-final` | Takes no picture after the move. | no | The app always looks at the board after a move. **Never** | 13 |
| `--enhanced-cell` | These cells hold an enhanced rune that the PC did not see. | no | Cells of one board: true for one move only. **The board editor: issue #144** | 1 |
| `--dissolve-later` | The shocked rune (電擊) on this cell clears in the second batch or later. | no | A cell of one board, and no live wave has proven it. **The board editor: issue #144** | 1 |
| `--shock-bases` | The colours under the shocked runes, when the PC cannot see them. | no | True for one board only: the order of its shocked runes. **The board editor: issue #144** | 1 |
| `--l-groups` | The first batch makes at least N groups that are each exactly an L of five runes (enemy text: L 字限盾). | no | It goes alone: beside any other rule about the enemy or the team its keys are grey (clear the others first). Only `Green grid` and `Move time` can stand beside it. It needs a board without marks, also without shielded runes. `Move time` 2.5 s or more finds it about as often as no limit. When the PC finds none, try 2.5 s. 2 s finds it less often, 1.5 s much less often. **Nothing: the panel has it, in another row** | 0 |
| `--prefer` | The path clears as many runes of a named colour as it can, and still makes good combos. | no | It has no row of its own: the key `most` of the row `Clear a colour` says it. **Nothing: the panel has it, in another row** | 0 |
| `--2-match-when` | In which batches two runes are enough: in every batch (`all`), in the first one only (`first`), or in every one but the first (`later`). | no | It has no row of its own: the last two keys of the row `Clears in twos` say it. **Nothing: the panel has it, in another row** | 0 |
| `--stop-rows` | A touch on a rune of these rows ends the move (rows that the enemy shot): the path can end there and never goes through. | no | The PC does not know the look of a shot rune, and the panel has no free line. **The look of a shot rune first (issue #24), then a longer panel** | 0 |
| `--stop-cell` | A touch on one of these cells ends the move: the path can end there and never goes through. | no | Cells of one board: true for one move only. **The board editor: issue #144** | 0 |
| `--no-end-cell` | The path does not end on one of these cells. | no | Cells of one board. The key Re-plan uses it by itself. **Never** | 0 |
| `--squares` | The first batch has one group that is exactly a square of 3 by 3 or 4 by 4 runes. | no | No live wave has proven it. **A live proof first: issue #48** | 0 |
| `--colour-runes` | The first batch clears as many runes of one colour as it can, up to N. | no | No live wave has proven it. **A live proof first: issue #48** | 0 |
| `speed` | Fast: 2 s of search, and the full search only when no path was found. Full: 8 s, for more combos. | no | It is chosen before Start. Today: the box Fast on the settings screen. **The choices of the settings screen: order OP-3 of issue #119** | - |
| `hp_floor` | Auto stops when the HP of the team is below this part. | no | It is chosen before Start. Today it is always 35 %. **The choices of the settings screen: order OP-3 of issue #119** | - |
| `stage` | A text for the log. | no | Nothing reads it. Today you can type it on the settings screen. **Not planned: only when a battle shows that it is missing** | - |
| `mode` | Preview (a Go for each move) or auto. | no | The keys Plan and Auto say it. **Never** | - |
| `flags` | Rules that count from Start on. | no | Each wave starts with no rule, so that no rule is forgotten in another battle. **Never** | - |
| `enemy_read` | The PC asks about the enemy icon, or it does not. | no | It is the box Enemy read on the settings screen. **Never** | - |
| `twos_stay` | The app knows 2消 for the battle and for one turn (`1 turn`). | no | The app says it by itself. One without the key `1 turn` does not: there 2消 counts for one wave. **Never** | - |
| `turned_runes` | The app has the room for the row `First runes turn` and knows how long it counts. | no | The app says it by itself. **Never** | - |
| `long_list` | The app has a panel that scrolls (40 lines of keys) and knows a row with groups of keys, as `Shape alone`. | no | The app says it by itself. **Never** | - |
| `--team-incomplete-ok` | Takes a team whose text was not read in full. | no | A decision at the PC. **Never** | 0 |
| `--sticky` | The enemy text says sticky positions: the path keeps out of the glowing cells. | no | Proven with `spin.sh` on 2026-12-28. The app finds such runes in another way, and nobody has played a path of that way. **A live proof first: issue #3** | 0 |
| `--one-touch` | The path enters no cell two times (enemy text: 黏腐之軌, the second touch of a rune ends the move). | no | No row in the panel yet, and no live wave has proven it. **A live proof first, then a row: issue #170** | 0 |
| `--shocked-series` | Reads the shocked runes from 4 to 8 pictures. | no | It names files of the PC. **Never** | 0 |
