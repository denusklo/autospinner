# Arena defender skill icons (work order 72)

An arena defender is not known before the battle, so a plan cannot name its shield. The game shows the skills of the defender as an icon under the `CD n` label of the enemy. `defender.py` reads that icon from one battle frame, `turn.py` uses the reading for every arena wave before its first move, and `status.py` prints it as `defender=<kind>`. This page has the kinds, what the tool does for each, the evidence, and what the reader does not know.

## What `turn.py` does

At the first planning step of each wave of an arena plan, before the solver and before any touch, `turn.py` reads the icon and prints one line: `DEFENDER wave 2/5: combo_floor:5 (score 1.00, next kind 0.19, template combo5) flags: --first-combos=5+`.

| Kind | Icon | Flags added | Evidence (what the live operator did) |
|---|---|---|---|
| `none` | clean backdrop; gold cross; orange orb | none | arena-1209 w4 "Kamen Rider Light icon": the user said no shield; battle 4 w2 "orange orb": the user said no shield; panda wave: no icon |
| `combo_floor:N` | `>=N COM` | `--first-combos=N+` | arena-1209 w2 `--first-combos=5+`; battle 5 w3 (c3a): 6+ played, no damage, the shield was real. Only N = 5 was ever recorded |
| `combo_exact:N` | a ring with the number N | `--first-combos=N` | arena-t1 battle 2 w1 `--first-combos=6`. Only N = 6 was recorded |
| `colour_shield:d,l` | shield, one purple and one orange dot | `--first-wave-have=d,l` | arena-1209 battle 4 w1, battle 5 w1; arena-t1 battle 1 w4 |
| `five_colour` | shield, three or four dots | `--first-wave-have=w,f,g,l,d` | the live operator played all five colours on every such shield (arena-1209 w5, arena-t1 w5 of battles 3 to 5). The dots show three or four colours, not five: the stricter reading is used |
| `clear_all:f` / `:w` | plate with a flame / a water swirl | `--clear-all=f` / `w` | arena-1209 battle 4 w4 (the user's first reading `首消火` did no damage, `首消全火` killed it); arena-t1 `--clear-all=w` |
| `first_no:g` / `:f` | round crest, green / red | `--first-wave-no=g` / `f` | arena-t1 `--first-wave-no=g`, `--first-wave-no=f` |
| `lock:g` | sword and leaf | none | skill text: locks Wood runes, a locked rune cleared = team attack -20 %. `turn.py` reads the lock glow on the board itself (`mark_info`, `--avoid-clear`) |
| `puzzle` | plate with a shape | stop | the first batch must fill a shape; `autospin.js --puzzle` by hand |
| `start_end` | whirl | stop | arena-t1 `--start --end` (GO and END tags) |
| `time_cut` | hourglass with a red arrow | stop | arena-1209 w1 of all three battles of tower 欸不是; played plain with the user's floor |
| `unknown` | anything else | stop | a star with a number (arena-t1 battle 3 to 5: the live operator mixed `--clear-all=w` and `--first-combos=5+`), a head with a sword (高階 arena), an icon covered by an effect or a damage number, a look-alike, a number no template has |

A stop is `plan_handoff:defender_skill:KIND` (exit 2, before any touch, no solver call). `time_cut` goes on only with `--time-cut-ms N` (1000 to 4999, the number the operator reads from the skill text), typed for this icon. A plan field `move_time_ms` or `--move-time-ms` is not enough (they may be set for other reasons). N is the move time of that wave: the route limit and the schedule check use it. Without it the reader cannot know how much the move time is cut.

The flags are added to those of the plan. Colours are united, a combo floor becomes the higher floor. What cannot both hold (an exact count against a higher floor, a colour that must and must not be in the first batch) is `plan_handoff:defender_skill_conflict:KIND`. The reading is made once per wave and kept for the other moves of that wave.

A typed `--first-combos` pins the combo policy of work order 70 off (`combo-policy.md`). So a `combo_floor` or `combo_exact` wave is played at its floor and is not climbed to 7+. The colour kinds (`--first-wave-have`, `--clear-all`, `--first-wave-no`) keep the policy: it works inside those flags.

## How the reader decides

`defender.read(frame)` finds the `CD` label (a template of the red letters, score 0.8 or more, exactly one label), cuts the slot under it (41 x 48 px of the 540x1170 frame) and compares it with every template of `fixtures/defender/` after a high pass filter (the picture minus its Gaussian blur, sigma 3: the backdrop and a glow behind a translucent icon are low frequency), with a shift of 4 px.

- A kind is accepted when its best template scores 0.60 or more, no template of another kind is within 0.20, at least 45 % of the template's saturated pixels have the same hue, and, for `>=N COM` and the ring, the digit region matches (0.70). For the shields and the clear-all plates (review 72) the colour of the glyph is checked part by part: the vivid pixels of the dots or of the flame / swirl (`glyph_box` in `library.json`) must keep their hue (+-12 of 180) in every dot or part (0.80), because the frame of a shield or a plate has the same shape whatever the dots are. A shield with one other dot, a plate with another symbol or colour: `unknown`. The vivid pixels of the frame inside the box must also lie on the template's glyph and cover it (review 72 r2), so a filled blob in the hue of the swirl is `unknown` too. The three shields are 0.4 to 0.55 apart; the same icon on another backdrop scored 0.60 to 1.0.
- `none` needs positive evidence: no template reaches 0.30, the slot has little structure and none more than around it, no near-white flash, and at least 90 % of its pixels are the warm brown of the hall (or grey). A pink flash over half of an icon, a damage number, a white flash, a look-alike with other colours, a flipped icon are `unknown`.
- Everything else is `unknown`.

The templates are cut from recorded frames by `defender_eval.py build` (`library.json` names the frame and the live play of every template). A new icon is `unknown` until a template with its label is added.

## What was measured

`defender_eval.py table`: every recorded wave of the two replayable sessions (50 waves). Read: 42 agree with what the live operator asked for on that wave, 1 is played by hand with no option to compare, 7 are stops where the live operator played (3 time cut, 1 start/end, 3 star counter). No wave is read looser than the live operator played. The table with the icon crop of every wave is in the report of work order 72.

`defender_eval.py loo` (each template taken out, its own frame read again): 29 templates; 11 are read as their own label (`>=5` on three backdrops, Dark+Light on two, the unknown star on four, the head with a sword as unknown, the panda slot by the clean-backdrop rule); 18 read `unknown` (the safe answer: no sibling, or a sibling on another backdrop below 0.60); no template is read as a wrong kind.

## What the reader does not know

- Only the icons of the recordings are in the library: arena-1209, arena-t1 and one icon of the 高階 arena. Another tower can show an icon that is `unknown` until it is added.
- Only `>=5` and the ring 6 were seen. Another number is `unknown` (the digit check), never a guess.
- The meaning of the star with a number, of the head with a sword and of a hexagon pattern is not established.
- A shield with other dots than purple + orange, or with three or four dots, is `unknown` (every dot must keep its colour). Only fire and water clear-all plates were recorded; the plates of the other colours are `unknown`.
- The numbers of this page (42 of 50 agree, the strips) measure the RECORDED towers only. A template is cut from the same frames the table reads, and the leave-one-out shows that most kinds fall to `unknown` on a new backdrop. On a tower that is not in the recordings the loop stops at most waves (safe): watch its first battle.
- `lock:g` stops with `plan_handoff:defender_skill:lock_not_seen_on_board` when the icon says that runes are locked and no lock glow is seen on the board at the first planning step of the wave (later steps are not checked: the locks may be cleared).
- `defender=` in the STATUS line of a turn is the reading the loop used for that wave (also on a stop before the touch); `status.py` alone reads the frame itself.
- An enemy that animates over the slot (a number, a glow, a flash) is `unknown`: the loop stops and the operator reads the picture. Of the 142 saved frames of the 高階 session (arena-dec07-0052) that show a CD label, 50 read `unknown` (an effect over the slot, or an icon that is not in the library).
- `time_cut`: the amount of the cut is not known. The live plays at conservative (5.3 s) and at fast-hold (1.2 s) both ended with a changed board, but the recording does not show whether the end of the route was reached.
