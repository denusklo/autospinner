"""Offline tool of work order 72: build the icon library of defender.py from recorded frames, and judge the reader on every recorded arena wave.

  defender_eval.py build            cut the templates of LABELS from the recorded frames into fixtures/defender/ (needs the recordings)
  defender_eval.py build86          work order 86: cut ONLY the templates of NEW_1214 (arena-1214b) and relabel the shield templates by their dots; the other
                                    entries of library.json stay as they are (needs the recordings)
  defender_eval.py table [--md F]   every recorded arena wave: the frame, the kind that defender.py reads, what the live operator played, agree or not
  defender_eval.py frames           cut the strips of the test pictures into fixtures/defender/frames/ (test_defender.py reads them)
  defender_eval.py loo [--md F]     leave-one-out over every labelled recorded wave (work order 80: the 25 waves of sat-1212 and every template's frame)
  defender_eval.py waves [--md F]   the 25 waves of sat-1212: every recorded frame read against what the user said or the play that worked

The recordings are read from the main folder (read only; TOS_SHOTS wins), like replay_session.py does. The labels are what the live
operator did on that wave (the spin options in actions.log, the reports ARENA-1209-REPORT.md and ARENA.md, the user's answers quoted in them).
"""
import argparse
import json
import sys
from pathlib import Path

import cv2
import numpy as np

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))
sys.path.insert(0, str(HERE.parents[3] / 'phone' / 'tools'))

import defender
import drag

# id -> (session, frame name as parse_actions gives it, kind, param, why that label)
LABELS = {
    # ---- arena-1209 (tower 欸不是, battles 1 to 3; tower 鄧肯, battles 4 and 5) ------------------------------------------------------
    'hourglass': ('arena-1209', 't1', 'time_cut', '', 'report: "1 time-cut hourglass"; played plain with the user floor 5+'),
    'combo5': ('arena-1209', 't3', 'combo_floor', '5', 'report: wave 2 ">=5 combo"; live --first-combos=5+; c3a at 6+ with no damage: the shield is real'),
    'combo5_glow': ('arena-1209', 'q7', 'combo_floor', '5', 'battle 4 wave 3 ">=5 combo", fire glow behind the marker; live 6+/7+'),
    'combo5_purple': ('arena-t1', 't3', 'combo_floor', '5', 'tower 1 wave 2 ">=5 combo" on a purple effect; live --first-combos=5+'),
    'puzzle': ('arena-1209', 'b1w3', 'puzzle', '', 'report: wave 3 puzzle shape; played by hand with --puzzle'),
    'cross': ('arena-1209', 't4', 'light_cross', '', 'work order 114: the gold cross is the icon of 全消光盾 AND of 毛倡妓: a stop (light_cross). Work order 80: the user (2026-12-13, sat-1212 battle 2 wave 2 and battle 5 wave 3): "clear all Light in the first batch". '
              'The report of 2026-12-11 (wave 4 "Kamen Rider Light icon", user: no shield) was wrong or the wave was won by chance'),
    'orb': ('arena-1209', 'z7', 'none', 'orange orb', 'report: battle 4 wave 2 "orange orb icon", user: no shield; live 7+'),
    'shield3': ('arena-1209', 't6', 'five_colour', '', 'report: wave 5 Himiko "five-colour"; live --first-wave-have=w,f,g,l,d (a superset). WO86: the icon has THREE dots (blue, green, red = Water, Wood, Fire)'),
    'shield_dl': ('arena-1209', 'x7', 'colour_shield', 'd,l', 'report: battle 4 wave 1 Dark+Light shield; live --first-wave-have=d,l'),
    'flame': ('arena-1209', 'p7', 'clear_all', 'f', 'report: battle 4 wave 4 red flame icon: user first-clear-all Fire; live --clear-all=f'),
    # ---- arena-t1 (battles 1 to 5, five towers) -------------------------------------------------------------------------------------
    'shield_dl_b': ('arena-t1', 't5', 'colour_shield', 'd,l', 'live --first-wave-have=d,l (Dark+Light shield)'),
    'shield4': ('arena-t1', 'q4', 'five_colour', '', 'live --first-wave-have=w,f,g,l,d (a superset). WO86: FOUR dots (red, green, orange, blue = Fire, Wood, Light, Water), the icon of 四屬盾 (arena-1214 b2 w4)'),
    'whirl': ('arena-t1', 't9', 'start_end', '', 'live --start=5,4 --end=3,2 (GO and END tags)'),
    'six': ('arena-t1', 'u1', 'combo_exact', '6', 'live --first-combos=6 (exact)'),
    'swap_w': ('arena-t1', 'v1', 'clear_all', 'w', 'live --clear-all=w'),
    'swap_w_b': ('arena-t1', 'p2', 'clear_all', 'w', 'live --clear-all=w'),
    'lock_g': ('arena-t1', 'v2', 'lock', 'g', 'skill text: locks Wood runes before each move, a locked rune cleared = team attack -20%'),
    'crest_g': ('arena-t1', 'w1', 'first_no', 'g', 'live --first-wave-no=g'),
    'crest_f': ('arena-t1', 'q3', 'first_no', 'f', 'live --first-wave-no=f'),
    'star10': ('arena-t1', 'q1', 'accumulate', 'w', 'blue star with a counter (10, 7, 4, 3 on the same wave): the live operator played --clear-all=w; sat-1212 explains it: that many runes of the colour over all moves'),
    'star4': ('arena-t1', 'q2', 'accumulate', 'w', 'same wave, number 4'),
    'star7': ('arena-t1', 'g5', 'accumulate', 'w', 'same wave, number 7'),
    'star3': ('arena-t1', 'g6', 'accumulate', 'w', 'same wave, number 3'),
    # ---- clean backdrops and enemy art, played plain -------------------------------------------------------------------------------
    'none_panda': ('arena-1209', 't7', 'none', 'backdrop', 'report: wave 5 "panda no icon"; live 7+'),
    'none_cloud': ('arena-t1', 't1', 'none', 'backdrop', 'live --dry, plain'),
    'none_t4': ('arena-t1', 't4', 'none', 'backdrop', 'live --dry, plain'),
    'none_disc': ('arena-t1', 'u2', 'none', 'backdrop', 'no icon; the skill shows as no-entry signs on the board (marks.py)'),
    'none_armour': ('arena-t1', 'p1', 'none', 'backdrop', 'live --first-combos=6+, plain'),
}
DIGIT_BOX = {'combo5': (16, 5, 30, 26), 'combo5_glow': (16, 5, 30, 26), 'combo5_purple': (16, 5, 30, 26), 'six': (12, 8, 25, 29)}   # x0, y0, x1, y1 in the slot
DIGIT = {'combo5': ('com', 5), 'combo5_glow': ('com', 5), 'combo5_purple': ('com', 5), 'six': ('ring', 6)}   # the digit reader's family and digit of a template
MATCH_BOX = {i: (0, 6, 26, 40) for i in ('star10', 'star4', 'star7', 'star3')}   # the burst of a counter shield without its number (the number changes every turn)
GLYPH_BOX = {i: (8, 8, 32, 28) for i in ('shield3', 'shield_dl', 'shield_dl_b', 'shield4')}   # the dots of a shield
GLYPH_BOX.update({i: (9, 10, 27, 30) for i in ('flame', 'swap_w', 'swap_w_b', 'cross')})          # the symbol inside the plate
EXTRA = {   # frames with no actions.log entry: id -> (path under the recordings, kind, param, why)
    'head_sword': ('arena-dec07-0052/b2/drag-gate-1796582318765861500.raw', 'unknown', 'head and sword',
                   'a plate with a head and a sword (高階 arena, dec 7): no label in any report'),
    # ---- sat-1212 (work order 80): the 25 waves of the five arena battles of 2026-12-12/13 (game 2026.701). The meaning is the user's answer (SAT-REPORT.md)
    # or the play that worked on that wave; the frames are the captures of the run folder `phone/screenshots/sat-1212`.
    'combo6': ('sat-1212/b1/w1m1.ref.raw', 'combo_floor', '6', 'sat-1212 b1 w1: ">=6 COM" under the label; played --total-combos=max (8 combos, first batch 4: the first batch 6 was not reachable): the shield counts all combos'),
    'leaf': ('sat-1212/065-cap.png', 'clear_all', 'g', 'sat-1212 b1 w2: three leaves in a plate; the user: all Wood runes of the first batch (--clear-all=g)'),
    'plate_a': ('sat-1212/070-cap.png', 'puzzle', '', 'sat-1212 b1 w3: a plate with a shape = puzzle (the first batch must fill a shape); the outline on the board is silver'),
    'plate_b': ('sat-1212/093-cap.png', 'puzzle', '', 'sat-1212 b2 w4: the puzzle plate under a purple effect'),
    'plate_c': ('sat-1212/131-cap.png', 'puzzle', '', 'sat-1212 b4 w5: the puzzle plate'),
    'shield5_a': ('sat-1212/071-cap.png', 'five_colour', '', 'sat-1212 b1 w4: the "five-colour" shield; played --first-wave-have=w,f,g,l,d (a superset). WO86: FOUR dots = 四屬盾'),
    'shield5_fx': ('sat-1212/082-cap.png', 'five_colour', '', 'sat-1212 b2 w1: the same four-dot shield under an ice effect; played --first-wave-have=w,f,g,l,d'),
    'shield5_white': ('sat-1212/126-cap.png', 'five_colour', '', 'sat-1212 b4 w2: the same four-dot shield on a white cloud'),
    'shield5_red': ('sat-1212/144-cap.png', 'five_colour', '', 'sat-1212 b5 w2: the same four-dot shield on a red backdrop'),
    'cross_b': ('sat-1212/145-cap.png', 'light_cross', '', 'work order 114: light_cross (see cross). sat-1212 b5 w3: the gold cross; the user (b2 w2): clear all Light in the first batch'),
    'star_l': ('sat-1212/089-cap.png', 'accumulate', 'l', 'sat-1212 b2 w3: gold star with 10 = accumulate Light: --clear-all=l cleared 9 (counter 10 to 1), then --first-wave-have=l'),
    'whirl_b': ('sat-1212/095-cap.png', 'start_end', '', 'sat-1212 b2 w5: the whirl = start and end cell (GO and END marks)'),
    'whirl_c': ('sat-1212/111-cap.png', 'start_end', '', 'sat-1212 b3 w3: the whirl'),
    'whirl_d': ('sat-1212/148-cap.png', 'start_end', '', 'sat-1212 b5 w5: the whirl'),
    'arms_a': ('sat-1212/109-cap.png', 'none', 'arms up', 'sat-1212 b3 w1: a figure with raised arms (a buff of the enemy); the user: no shield; played plain'),
    'arms_b': ('sat-1212/128-cap.png', 'none', 'arms up', 'sat-1212 b4 w3: the same figure under a pink effect (the report called it "sword with red arrows"); played plain, damage dealt'),
    'burst_f': ('sat-1212/112-cap.png', 'accumulate', 'f', 'sat-1212 b3 w4: red burst with a counter 10 = accumulate Fire; --clear-all=f twice (counter 10 to 6, then dead)'),
    'burst_f6': ('sat-1212/113-cap.png', 'accumulate', 'f', 'sat-1212 b3 w4 after the first move: the same burst, counter 6'),
    'flame_sq': ('sat-1212/114-cap.png', 'clear_all', 'f', 'sat-1212 b3 w5: flame in a plate (like the leaf = clear all of the colour); --clear-all=f killed it'),
    'ring5': ('sat-1212/130-cap.png', 'combo_exact', '5', 'sat-1212 b4 w4: a ring with the number 5; --first-combos=5 (exact) cleared it. status.py read it as 6 before work order 80'),
    'burst_h': ('sat-1212/143-cap.png', 'accumulate', 'h', 'sat-1212 b5 w1: pink burst with a heart and a counter 6 = accumulate Heart; --clear-all=h cleared it'),
    'crest_d': ('sat-1212/146-cap.png', 'first_no', 'd', 'sat-1212 b5 w4: purple round crest; --first-wave-no=d cleared it (--clear-all=d was wrong: no damage, HP -19,000)'),
    'orb_b': ('sat-1212/b1/turn-loop-38327ece7fd1462b9f992e2d1b7ee240/arena-start.png', 'none', 'orange orb', 'sat-1212 b1 w5: the orange orb; played plain (the user said so on 2026-12-11)'),
}
# Work order 86: the icons of the arena battles of 2026-12-14 (team 1-28, `phone/screenshots/arena-1214b`, 1080x2340 captures `wNa.png` = wave N before its first move).
# id -> dict(rel frame, kind, param, why, slot 0 or 1 (the second icon), greyed + ignored (`sign` or `proven`), glyph_box, match_box, digit_box, family, digit)
GREY_MATCH = (3, 6, 38, 42)   # a greyed template is cut to the icon (x0, y0, x1, y1 of the slot): the backdrop around it is not part of what is matched
# Work order 86 round 3: the dots of a shield icon are INFORMATION (read from the picture, not proven as the demand); the demand of every three-, four- and
# five-dot shield is the superset that the live operator played (five_colour).
SHIELD_DOTS = {'shield3': '', 'shield4': 'w,f,g,l', 'shield5_a': 'w,f,g,l', 'shield5_fx': 'w,f,g,l', 'shield5_white': 'w,f,g,l', 'shield5_red': 'w,f,g,l'}
NEW_1214 = {
    'swords_l': dict(rel='arena-1214b/b3/w1a.png', kind='first_no_colour', param='',   # work order 114 round 2: the colour is in the dialog text, not in the icon
                     why='arena-1214 b3 w1 (真崎杏子＆黑魔導女孩): yellow crossed swords; 「首批消除光屬性的連擊…敵人會回復…及反擊」 = a Light combo in the first batch heals and counters; --first-wave-no=l (no Light in the first batch, 5 combos): dead'),
    'burst_g': dict(rel='arena-1214b/b2/w1a.png', kind='accumulate', param='g', glyph_box=(0, 8, 26, 40), match_box=(0, 6, 26, 40),
                    why='arena-1214 b2 w1 (達貢): green burst with a counter 10 = 【木符石護盾 10 粒】; --clear-all=g twice (counter 10 to 2, then dead)'),
    'star_l_b': dict(rel='arena-1214b/b3/w2a.png', kind='accumulate', param='l', glyph_box=(0, 8, 26, 40), match_box=(0, 6, 26, 40),
                     why='arena-1214 b3 w2 (愛蜜莉雅與帕克): gold star with a counter 10 = 【光符石護盾 10 粒】; --clear-all=l twice (7 to 2, then dead); a plain stall when fewer than 3 Light'),
    'shield5_dots': dict(rel='arena-1214b/b3/w4a.png', kind='five_colour', param='', dots='w,f,g,l,d', glyph_box=(8, 8, 32, 28),
                         why='arena-1214 b3 w4 (銀髮天使 ‧ 愛蜜莉雅): FIVE dots (Fire, Wood, Water, Light, Dark) = 【五屬盾】 「同時消除五屬符石」; the icon is NOT greyed; one plain move killed it (2 Light on the board)'),
    'shield4_dots': dict(rel='arena-1214b/b2/w4a.png', kind='five_colour', param='', dots='w,f,g,l', glyph_box=(8, 8, 32, 28),
                         why='arena-1214 b2 w4 (羅莎莉雅): FOUR dots (Fire, Wood, Light, Water) = 【四屬盾】 「同時消除指定 4 種屬性符石」; the icon is NOT greyed; a plain move killed it (2 Light on the board)'),
    'convert_orbs_a': dict(rel='arena-1214b/b3/w3a.png', kind='convert', param='',
                      why='arena-1214 b3 w3 (亞絲娜): an orb with a returning arrow = 「首回合敵人會轉換成水屬性，並將隨機 1 種符石轉化為水符石」; no rule for the move'),
    'crest_w': dict(rel='arena-1214b/b3/w3a.png', slot=1, kind='first_no', param='w',
                    why='arena-1214 b3 w3 (亞絲娜), SECOND icon: a round blue crest = 「首批消除水符石 ① 該回合全隊攻擊力變 0 ②…」; --first-wave-no=w: dead. The tower preview showed a water swirl: this crest, NOT the clear-all plate'),
    'shock_d': dict(rel='arena-1214b/b2/w2a.png', slot=1, kind='shock', param='',
                    why='arena-1214 b2 w2 (琳叩斯), SECOND icon: a grey stone with a lightning bolt = 「每回合移動符石前，敵人會電擊 1 粒暗符石…」; the first icon is the purple crest (first_no d)'),
    'ring6_grey': dict(rel='arena-1214b/b3/w5a.png', kind='combo_exact', param='6', greyed=True, ignored='sign', family='ring_grey', digit=6, digit_box=(12, 8, 25, 29), match_box=GREY_MATCH,
                       why='arena-1214 b3 w5 (安妮亞): the ring 6 GREYED (the title 【固定 6 連擊盾】 too) = the team skill may ignore 固定連擊盾; the played move had a first batch of 6, so the ignore was NOT tested: a sign only'),
    'ring6_grey_b': dict(rel='arena-1214b/b4/w4a.png', kind='combo_exact', param='6', greyed=True, ignored='sign', family='ring_grey', digit=6, digit_box=(12, 8, 25, 29), match_box=GREY_MATCH,
                         why='arena-1214 b4 w4 (綠谷出久) and b5 w4: the ring 6 GREYED on a white-mist backdrop (the same picture in both battles); the first batch was 6, the ignore was not tested'),
    'shape_grey': dict(rel='arena-1214b/b4/w1a.png', kind='puzzle', param='', greyed=True, ignored='proven', match_box=GREY_MATCH,
                       why='arena-1214 b4 w1 (洛基): the shape plate GREYED = 指定形狀盾; plain moves did damage on b1 w1, b4 w1 and b5 w1 (the shape was not followed): ignored by the team, proven on the phone'),
    'whirl_grey': dict(rel='arena-1214b/b4/w2a.png', kind='start_end', param='', greyed=True, ignored='sign', match_box=GREY_MATCH,
                       why='arena-1214 b4 w2 (銀時): the whirl GREYED = 起結有序; every move started on GO and ended on END, so the ignore was NOT tested: a sign only'),
    'whirl_grey_b': dict(rel='arena-1214b/b2/w5a.png', kind='start_end', param='', greyed=True, ignored='sign', match_box=GREY_MATCH,
                         why='arena-1214 b2 w5 (依蓮尼亞): the whirl GREYED on an orange backdrop; the same sign'),
    'splash_grey': dict(rel='arena-1214b/b4/w5a.png', kind='sticky', param='', greyed=True, ignored='sign', match_box=GREY_MATCH, tint_hue=(28, 55), tint_min=0.05,
                        why='arena-1214 b4 w5 (夸父): the green splash GREYED = 黏附 (sticky cells); two cells stuck on the board and the routes avoided them: the ignore was NOT tested: a sign only'),
}
# side marks: id -> (frame under the recordings, kind, param, why, window x0, y0, x1, y1 in the 540x1170 frame, digit family, digit, digit box in the window)
SIDE = {
    'side_com6': ('sat-1212/110-cap.png', 'combo_floor', '6', 'sat-1212 b3 w2: `>=6 COM` at the left edge with the turns left (5); the slot was empty; played --total-combos=max (8 combos): killed',
                  (4, 318, 40, 358), 'com_side', 6, (15, 3, 32, 26)),
    'side_hourglass': ('arena-1209/t3.ref.raw', 'time_cut', '', 'arena-1209 battle 1 wave 2: an hourglass with a red arrow and the turns left (1) at the left edge: the move time is cut for the turns left; the icon under the label was `>=5 COM`', (4, 318, 40, 358), None, None, None),
    'side_hourglass_b': ('arena-1209/u2.ref.raw', 'time_cut', '', 'arena-1209 battle 2 wave 2: the same mark', (4, 318, 40, 358), None, None, None),
    'side_hourglass_c': ('arena-1209/v2.ref.raw', 'time_cut', '', 'arena-1209 battle 3 wave 2: the same mark', (4, 318, 40, 358), None, None, None),
    'side_com6_b': ('sat-1212/112-cap.png', 'combo_floor', '6', 'sat-1212 b3 w4: the same mark (3 turns left) next to a Fire counter burst in the slot', (4, 318, 40, 358), 'com_side', 6, (15, 3, 32, 26)),
    'side_com6_c': ('sat-1212/113-cap.png', 'combo_floor', '6', 'sat-1212 b3 w4: the same mark (2 turns left)', (4, 318, 40, 358), 'com_side', 6, (15, 3, 32, 26)),
}
DIGIT.update({'combo6': ('com', 6), 'ring5': ('ring', 5)})
DIGIT_BOX.update({'combo6': (14, 4, 28, 26), 'ring5': (12, 8, 25, 29)})
GLYPH_BOX.update({i: (8, 8, 32, 28) for i in ('shield5_a', 'shield5_fx', 'shield5_white', 'shield5_red')})
GLYPH_BOX.update({i: (9, 10, 27, 30) for i in ('cross_b', 'flame_sq')})
MATCH_BOX.update({i: (0, 6, 26, 40) for i in ('star_l', 'burst_f', 'burst_f6', 'burst_h')})
GLYPH_BOX.update({i: (0, 8, 26, 40) for i in ('star10', 'star4', 'star7', 'star3', 'star_l', 'burst_f', 'burst_f6', 'burst_h')})   # the burst itself (vivid pixels)
GLYPH_BOX['leaf'] = (9, 10, 27, 32)


def shots():
    import replay_session as rs
    rs.use_main_folder_data()
    return rs.data_root()


def load(path):
    path = Path(path)
    if path.suffix == '.raw':
        return drag.raw_frame(path.read_bytes())
    image = cv2.imread(str(path), cv2.IMREAD_COLOR)
    if image is None:
        raise FileNotFoundError(path)
    return defender.small(image)


def turn_frame(root, session, name):
    import replay_session as rs
    for t in rs.parse_actions(root / session):
        if t.name == name and (root / session / t.ref).is_file():
            return load(root / session / t.ref), root / session / t.ref
    raise KeyError(f'{session}/{name}')


def side_window(frame, box):
    """The side-mark template window BOX (x0, y0, x1, y1 of the 540x1170 frame) with defender.MARGIN pixels of context (replicated at the frame edge)."""
    x0, y0, x1, y1 = box
    m = defender.MARGIN
    padded = cv2.copyMakeBorder(frame, m, m, m, m, cv2.BORDER_REPLICATE)
    return padded[y0:y1 + 2 * m, x0:x1 + 2 * m]


def build(out=defender.FIXTURES):
    root = shots()
    out.mkdir(parents=True, exist_ok=True)
    cd = cv2.imread(str(out / 'cd.png'), cv2.IMREAD_GRAYSCALE)
    entries = []
    sources = {}
    for ident, (session, name, kind, param, why) in LABELS.items():
        frame, path = turn_frame(root, session, name)
        sources[ident] = (frame, f'{session}/{path.name}', kind, param, why)
    for ident, (rel, kind, param, why) in EXTRA.items():
        sources[ident] = (load(root / rel), rel, kind, param, why)
    if cd is None:   # the label template comes from arena-1209 t1 (see defender.CD_TEMPLATE)
        frame = sources['hourglass'][0]
        y0, y1, x0, x1 = defender.CD_TEMPLATE
        cd = defender.redness(frame)[y0:y1, x0:x1]
        cv2.imwrite(str(out / 'cd.png'), cd)
    for ident, (frame, source, kind, param, why) in sources.items():
        x, score = defender.locate_cd(frame)
        if x is None:
            raise SystemExit(f'{ident}: no CD label in {source} (score {score:.2f})')
        cv2.imwrite(str(out / f'{ident}.png'), defender.window(frame, x))
        entry = dict(id=ident, file=f'{ident}.png', kind=kind, param=param, source=source, why=why)
        if kind == 'none' and param:
            entry['note'] = param
        if ident in GLYPH_BOX:
            entry['glyph_box'] = list(GLYPH_BOX[ident])
        if ident in DIGIT_BOX:
            entry['digit_box'] = list(DIGIT_BOX[ident])
            entry['family'], entry['digit'] = DIGIT[ident]
        if ident in MATCH_BOX:
            entry['match_box'] = list(MATCH_BOX[ident])
        if ident in SHIELD_DOTS:
            entry['dots'] = SHIELD_DOTS[ident]
        entries.append(entry)
    for ident, (rel, kind, param, why, box, family, digit, digit_box) in SIDE.items():
        window = side_window(load(root / rel), box)
        cv2.imwrite(str(out / f'{ident}.png'), window)
        entry = dict(id=ident, file=f'{ident}.png', kind=kind, param=param, source=rel, why=why, where='side', window=list(box))
        if digit_box:
            entry.update(family=family, digit=digit, digit_box=list(digit_box))
        entries.append(entry)
    entries += new_1214_entries(root, out)
    (out / 'library.json').write_text(json.dumps(dict(version=1, slot=[defender.SLOT_TOP, defender.SLOT_H, defender.SLOT_LEFT, defender.SLOT_W],
                                                      margin=defender.MARGIN, entries=entries), indent=1, ensure_ascii=False), encoding='utf-8')
    print(f'{len(entries)} templates in {out}')


def new_1214_entries(root, out):
    """Cut the templates of NEW_1214 (work order 86) into OUT and return their library entries."""
    entries = []
    for ident, spec in NEW_1214.items():
        frame = load(root / spec['rel'])
        x, score = defender.locate_cd(frame)
        if x is None:
            raise SystemExit(f'{ident}: no CD label in {spec["rel"]} (score {score:.2f})')
        cv2.imwrite(str(out / f'{ident}.png'), defender.window(frame, x, defender.SLOT2_DY if spec.get('slot') else 0))
        entry = dict(id=ident, file=f'{ident}.png', kind=spec['kind'], param=spec['param'], source=spec['rel'], why=spec['why'])
        for key in ('glyph_box', 'match_box', 'digit_box'):
            if spec.get(key):
                entry[key] = list(spec[key])
        if spec.get('dots'):
            entry['dots'] = spec['dots']
        if spec.get('family'):
            entry['family'], entry['digit'] = spec['family'], spec['digit']
        if spec.get('slot'):
            entry['slot'] = spec['slot']
        if spec.get('greyed'):
            entry['greyed'], entry['ignored'] = True, spec['ignored']
        if spec.get('tint_hue'):
            entry['tint_hue'], entry['tint_min'] = list(spec['tint_hue']), spec['tint_min']
        entries.append(entry)
    return entries


def build86(out=defender.FIXTURES):
    """Work order 86: cut ONLY the new templates; the other entries stay as they are. The shield templates that were labelled five_colour are relabelled by
    their dots (kind, param and why of LABELS / EXTRA); their pictures are not cut again."""
    root = shots()
    path = out / 'library.json'
    data = json.loads(path.read_text(encoding='utf-8'))
    relabel = {i: v for i, v in {**{k: (v[2], v[3], v[4]) for k, v in LABELS.items()}, **{k: (v[1], v[2], v[3]) for k, v in EXTRA.items()}}.items()
               if i in ('shield3', 'shield4', 'shield5_a', 'shield5_fx', 'shield5_white', 'shield5_red')}
    kept = []
    for e in data['entries']:
        if e['id'] in NEW_1214:
            continue
        if e['id'] in relabel:
            e['kind'], e['param'], e['why'] = relabel[e['id']]
            e['dots'] = SHIELD_DOTS[e['id']]
        kept.append(e)
    kept += new_1214_entries(root, out)
    data['entries'] = kept
    path.write_text(json.dumps(data, indent=1, ensure_ascii=False), encoding='utf-8')
    print(f'{len(kept)} templates in {out}')


# ---- test frames --------------------------------------------------------------------------------------------------------------------
# name -> (recorded frame under the recordings, the label that defender.py must read). Native captures of OTHER moments (and other towers where
# there is one) than the templates were cut from; test_defender.py reads them (no recording needed at test time).
TEST_FRAMES = {
    'hourglass': ('arena-1209/b2w1.png', 'time_cut'),
    'combo5': ('arena-run-20261203-193524/b3/w1.png', 'combo_floor:5'),
    'puzzle': ('arena-dec07-0052/b2/t4-puzzle.png', 'puzzle'),
    'shield_dl': ('arena-1209/b4w1.png', 'colour_shield:d,l'),
    'shield3': ('arena-1209/t5after.png', 'five_colour'),   # work order 86 round 3: every three-, four- and five-dot shield asks for the proven superset; the dots are information
    'shield4': ('arena-t1/f0.png', 'five_colour'),
    'flame': ('arena-dec07-0052/b1/inspect-fire-after.png', 'clear_all:f'),
    'swap_w': ('arena-t1/c.png', 'clear_all:w+combo_floor:6@side'),
    'crest_f': ('arena-t1/g8.png', 'first_no:f'),
    'crest_g': ('arena-t1/c5.png', 'first_no:g'),
    'whirl': ('arena-t1/b-now.png', 'start_end'),
    'six': ('arena-t1/b2w1.png', 'combo_exact:6'),
    'lock': ('arena-t1/v2-now.png', 'lock:g'),
    'orb': ('arena-1209/c2w2.png', 'none'),
    'backdrop': ('arena-1209/c5a.ref.raw', 'none'),   # an empty slot (work order 80: the earlier strip of this name, arena-run-20261203-193524/b3/t4.png, was the orange orb)
    'star': ('arena-t1/j2.png', 'accumulate:w'),
    # work order 80: the 25 waves of sat-1212 (another moment than the template of the same wave, and the other backdrops)
    'sat_com6': ('sat-1212/b1/w1m1c.ref.raw', 'combo_floor:6'),
    'sat_leaf': ('sat-1212/b1/w2m3d.ref.raw', 'clear_all:g'),
    'sat_plate_dim': ('sat-1212/b2/w4-ref.raw', 'puzzle'),
    'sat_shield_fx': ('sat-1212/b2/w1m2.ref.raw', 'five_colour'),
    'sat_cross': ('sat-1212/b2/w2m3d.ref.raw', 'light_cross'),   # work order 114: was clear_all:l
    'sat_star_l': ('sat-1212/b2/w3m2b.ref.raw', 'accumulate:l'),
    'sat_arms': ('sat-1212/b3/w1m1.ref.raw', 'none'),
    'sat_side_only': ('sat-1212/b3/w2m1.ref.raw', 'unknown'),
    'sat_burst_side': ('sat-1212/b3/w4m2.ref.raw', 'accumulate:f+combo_floor:6@side'),
    'sat_flame_side': ('sat-1212/b3/w5m1.ref.raw', 'clear_all:f+combo_floor:6@side'),
    'sat_blank_fx': ('sat-1212/b4/w1m1.ref.raw', 'unknown'),
    'sat_shield_white': ('sat-1212/b4/w2m1.ref.raw', 'five_colour'),
    'sat_arms_fx': ('sat-1212/b4/w3m1.ref.raw', 'none'),
    'sat_ring5': ('sat-1212/b4/w4m1.ref.raw', 'combo_exact:5'),
    'sat_burst_h': ('sat-1212/b5/w1m1.ref.raw', 'accumulate:h'),
    'sat_crest_d': ('sat-1212/b5/w4m2.ref.raw', 'first_no:d'),
    'sat_whirl': ('sat-1212/cy1.ref.raw', 'start_end'),
    'sat_whirl_side': ('sat-1212/drag-gate-1797095032523578900.raw', 'start_end+combo_floor:6@side'),
    'hourglass_side': ('arena-1209/v2.ref.raw', 'time_cut+combo_floor:5+time_cut@side'),   # the hourglass as a timed mark at the left edge, `>=5 COM` under the label
    'sat_number': ('sat-1212/b2/drag-gate-1797092465080848700.post.raw', 'unknown'),
}
# Work order 86: the battles of arena-1214 (another capture of the same wave than the template where there is one). name -> (frame, label, ignored)
TEST_FRAMES_86 = {
    'w86_swords_l': ('arena-1214b/b3/w1.png', 'first_no_colour', ()),
    'w86_burst_g': ('arena-1214b/b2/w1b.png', 'accumulate:g', ()),
    'w86_star_l': ('arena-1214b/b3/w2c.png', 'accumulate:l', ()),
    'w86_shield5': ('arena-1214b/b3/w3b.png', 'five_colour', ()),
    'w86_shield4': ('arena-1214b/b4/w2b.png', 'five_colour', ()),
    'w86_convert_crest': ('arena-1214b/b3/w2d.png', 'convert+first_no:w@slot2', ()),   # work order 114: was convert:w
    'w86_shock_crest': ('arena-1214b/b2/w1c.png', 'shock+first_no:d', ()),
    'w86_ring6_grey': ('arena-1214b/b3/w4b.png', 'combo_exact:6', ('combo_exact:6:sign',)),
    'w86_ring6_grey_b': ('arena-1214b/b5/w3b.png', 'combo_exact:6', ('combo_exact:6:sign',)),
    'w86_shape_grey': ('arena-1214b/b4/w1.png', 'puzzle', ('puzzle:proven',)),
    'w86_whirl_grey': ('arena-1214b/b4/w1b.png', 'start_end', ('start_end:sign',)),
    'w86_whirl_grey_b': ('arena-1214b/b2/w5x.png', 'start_end', ('start_end:sign',)),
    'w86_splash_grey': ('arena-1214b/b4/w4b.png', 'sticky', ('sticky:sign',)),
}
FRAME_DIR = defender.FIXTURES / 'frames'


def make_test_frames():
    """Cut the strip of each TEST_FRAMES picture into fixtures/defender/frames/ (the rest black): rows 220 to 310 and columns 60 to 250 of the 540x1170
    reduction (the label and the icon slot), and rows 270 to 430 and columns 0 to 90 (the side marks, work order 80)."""
    root = shots()
    FRAME_DIR.mkdir(parents=True, exist_ok=True)
    every = {**{n: (r, l, ()) for n, (r, l) in TEST_FRAMES.items()}, **TEST_FRAMES_86}
    for name, (rel, label, ignored) in every.items():
        frame = load(root / rel)
        out = np.zeros_like(frame)
        out[220:310, 60:250] = frame[220:310, 60:250]
        out[270:430, 0:90] = frame[270:430, 0:90]
        got = defender.read(out)
        if got.label != label or got.ignored != tuple(ignored):
            raise SystemExit(f'{name}: {rel} reads {got.label} ignored {got.ignored}, expected {label} ignored {tuple(ignored)}')
        cv2.imwrite(str(FRAME_DIR / f'{name}.png'), out)
    (FRAME_DIR / 'labels.json').write_text(json.dumps({n: dict(source=r, label=l, **(dict(ignored=list(i)) if i else {})) for n, (r, l, i) in every.items()}, indent=1), encoding='utf-8')
    print(f'{len(every)} test frames in {FRAME_DIR}')


# ---- the table ----------------------------------------------------------------------------------------------------------------------
def live_constraints(options):
    """The shield rules in the live options: dict of colour sets and counts. A combo floor is the user's wish on a plain wave as well."""
    out = dict(have=set(), no=set(), clear=set(), start=False, floor=None, exact=None, total=None)
    for o in options:
        key, _, value = o[2:].partition('=')
        if key == 'first-wave-have':
            out['have'] |= set(value.split(','))
        elif key == 'first-wave-no':
            out['no'] |= set(value.split(','))
        elif key == 'clear-all':
            out['clear'] |= set(value.split(','))
        elif key in ('start', 'end'):
            out['start'] = True
        elif key == 'first-combos':
            if value.endswith('+'):
                out['floor'] = max(out['floor'] or 0, int(value[:-1]))
            elif value.isdigit():
                out['exact'] = int(value)
        elif key == 'total-combos':
            if value == 'max':
                out['total'] = 'max'
            elif value.endswith('+') and out['total'] != 'max':
                out['total'] = max(out['total'] or 0, int(value[:-1]))
    return out


def live_text(live):
    return [f'{k}={live[k]}' for k in ('floor', 'exact', 'total') if live[k]]


def flag_agrees(flag, live, combos=None):
    """(ok, text) of one solver flag of a reading against what the live operator asked for. COMBOS: the combos of the live move (its plan log), which
    decide a `--total-combos` floor that no typed option states (a `max`, or a plan found by the combo policy: the floor holds when the found count does)."""
    name, _, value = flag.partition('=')
    letters = set(value.split(','))
    if name == '--first-wave-have':
        return letters <= live['have'], f'live have {",".join(sorted(live["have"])) or "none"}'
    if name == '--first-wave-no':
        return letters <= live['no'], f'live first-wave-no {",".join(sorted(live["no"])) or "none"}'
    if name == '--clear-all':
        return letters <= live['clear'], f'live clear-all {",".join(sorted(live["clear"])) or "none"}'
    if name == '--first-combos':
        if value.endswith('+'):
            floor = int(value[:-1])
            return (live['floor'] or 0) >= floor or (live['exact'] or 0) >= floor, f'live floor {live["floor"] or live["exact"]}'
        return live['exact'] == int(value), f'live exact {live["exact"]}'
    if name == '--total-combos':
        floor = int(value[:-1])
        have = max(live['floor'] or 0, live['exact'] or 0, live['total'] if isinstance(live['total'], int) else 0)
        if have >= floor:
            return True, f'live floor {have}'
        if combos is not None and combos >= floor:
            return True, f'the live move found {combos} combos ({" ".join(live_text(live)) or "no combo option"})'
        return False, f'live total {live["total"]}, first floor {live["floor"] or live["exact"]}, found {combos}'
    return False, f'flag {flag} is not compared'


def agree(reading, options, played, combos=None):
    """(verdict, text): `agree` the reading asks for what the live operator did; `stricter` it stops where the operator played; `LOOSER`
    the reading would let the wave be played with less than the live operator asked for (a finding); `n/a` no live ordinary move."""
    live = live_constraints(options)
    kind = reading.kind
    if not played:
        return ('agree' if kind == 'puzzle' else 'n/a'), 'played by hand (no spin move): ' + ('puzzle' if kind == 'puzzle' else 'no option to compare')
    if kind in KINDS_STOP:
        return 'stricter', f'turn.py stops (plan_handoff:defender_skill:{kind}); live played with {" ".join(options) or "no option"}'
    if kind == 'none':
        extra = live['have'] | live['no'] | live['clear'] | ({'start'} if live['start'] else set())
        return ('agree' if not extra else 'LOOSER'), ('no colour rule played live' if not extra else f'live also played {" ".join(options)}')
    if kind == 'lock':
        return ('agree' if not (live['have'] or live['no'] or live['clear']) else 'LOOSER'), 'no colour rule played live (lock handled by the board marks)'
    if kind == 'start_end':
        return ('agree' if live['start'] else 'LOOSER'), 'live --start/--end' if live['start'] else 'played with no --start/--end (the GO and END marks decide)'
    if kind == 'accumulate' and not reading.flags:
        return 'n/a', ''
    checks = [flag_agrees(f, live, combos) for f in reading.flags]
    if not checks:
        return 'n/a', ''
    bad = [text for ok, text in checks if not ok]
    return ('agree' if not bad else 'LOOSER'), '; '.join(bad or [text for _, text in checks])


KINDS_STOP = defender.KINDS_STOP


SUPERSEDED_NOTE = ('the gold cross: played plain with 5+ on 2026-12-11 on the word "no shield" (the icon was "not readable"); the user answered on 2026-12-13 '
                   '(sat-1212 battle 2 wave 2): clear all Light in the first batch, and plain moves did no damage there')
SUPERSEDED = {'arena-1209': {'t5': SUPERSEDED_NOTE, 'u3': SUPERSEDED_NOTE, 'v3b': SUPERSEDED_NOTE}}   # first move of the wave of the gold cross in arena-1209 battles 1 to 3


def superseded(session, names):
    """The note when the live play of this wave (the turn NAMES of the session) is overruled by a later answer of the user, else None."""
    notes = SUPERSEDED.get(session.replace(chr(92), '/').rstrip('/').split('/')[-1], {})
    return next((notes[n] for n in names if n in notes), None)
BOARD_MARKS = {('arena-t1', 2, 2): 'no icon: the skill (Water cannot be cleared) shows as grey no-entry signs on the Water runes; turn.py reads them (marks.py, --no-solvable=w), '
                                   'the live --first-wave-no=w asked for the same'}


def asked_options(battle, moves, waves):
    """{wave: options or None} of one recorded battle: everything the live operator asked for on that wave (every spin of it, a dry try that was
    never sent included: it belongs to the wave of the next sent move). None: the wave was played by hand (no spin at all)."""
    sent = [(t.order, w, t) for (t, _), w in zip(moves, waves)]
    asked = {w: None for _, w, _ in sent}
    for w in asked:
        spins = [t for _, ww, t in sent if ww == w and t.kind == 'spin']
        if spins:
            asked[w] = []
    for t in battle:
        if t.kind != 'spin':
            continue
        later = [w for o, w, _ in sent if o >= t.order]
        w = later[0] if later else sent[-1][1]
        asked[w] = (asked[w] or []) + [o for o in t.options if o != '--dry' and o not in (asked[w] or [])]
    return asked


def live_combos(folder, turns):
    """The combos (total) of the last sent move of a wave from its plan log (`[TOS] SOLVE ... combos=N`), or None."""
    import replay_session as rs
    for t in reversed(turns):
        log = folder / t.plan if t.plan else None
        if log is not None and log.is_file():
            value = rs.plan_facts(log.read_text(encoding='utf-8-sig', errors='replace'))['solve'].get('combos')
            if value and value.isdigit():
                return int(value)
    return None


def recorded_waves(session):
    """[(battle, wave, turn names, planning frame path, options of the last spin of the wave or None, combos of its last move)] of a recorded arena session."""
    import replay_session as rs
    import turn_replay as tr
    root = shots()
    folder = root / session
    turns = rs.parse_actions(folder)
    out = []
    for number, battle in enumerate(tr.split_battles(folder, turns), 1):
        moves = tr.moves_of(folder, battle)
        if not moves:
            continue
        waves = tr.wave_numbers(folder, moves)
        by_wave = {}
        for (t, _), w in zip(moves, waves):
            by_wave.setdefault(w, []).append(t)
        asked = asked_options(battle, moves, waves)
        for w, ts in sorted(by_wave.items()):
            out.append((number, w, [t.name for t in ts], folder / ts[0].ref, asked[w], live_combos(folder, ts)))
    return out


def table(sessions=('arena-1209', 'arena-t1'), md=None, crops=None):
    rows = []
    for session in sessions:
        for battle, wave, names, path, options, combos in recorded_waves(session):
            frame = load(path)
            reading = defender.read(frame)
            verdict, text = agree(reading, options or [], options is not None, combos)
            if verdict == 'LOOSER' and (session, battle, wave) in BOARD_MARKS:
                verdict, text = 'agree', BOARD_MARKS[(session, battle, wave)]
            elif verdict == 'LOOSER' and superseded(session, names):
                verdict, text = 'superseded', superseded(session, names)
            crop_file = ''
            if crops:   # the icon slot, with the label above it, enlarged 4 times
                x, _ = defender.locate_cd(frame)
                if x is not None:
                    Path(crops).mkdir(parents=True, exist_ok=True)
                    crop_file = f'{session}-b{battle}w{wave}-{Path(path.name).stem}.png'.replace('.ref', '')
                    piece = frame[222:297, max(0, x - 8):x + 56]
                    cv2.imwrite(str(Path(crops) / crop_file), cv2.resize(piece, None, fx=4, fy=4, interpolation=cv2.INTER_CUBIC))
            rows.append((session, battle, wave, names, path.name, reading, options, verdict, text, crop_file))
    lines = ['| session | battle | wave | turns | frame | icon crop | kind read | flags | score/next | live options | verdict |', '|---|---|---|---|---|---|---|---|---|---|---|']
    counts = {}
    for session, battle, wave, names, frame, r, options, verdict, text, crop_file in rows:
        counts[verdict] = counts.get(verdict, 0) + 1
        lines.append(f'| {session} | {battle} | {wave} | {",".join(names)} | {frame} | {crop_file or "-"} | {r.label} | {" ".join(r.flags) or "-"} | '
                     f'{r.score:.2f}/{r.rival:.2f} | {" ".join(options) if options else ("by hand" if options is None else "none")} | {verdict}: {text} |')
    text = '\n'.join(lines) + '\n\n' + ', '.join(f'{k}: {v}' for k, v in sorted(counts.items())) + '\n'
    if md:
        Path(md).write_text(text, encoding='utf-8')
    print(text)
    return rows


import contextlib
SAT_WAVES = HERE / 'fixtures' / 'defender' / 'sat1212-waves.json'


def sat_waves():
    return json.loads(SAT_WAVES.read_text(encoding='utf-8'))['waves']


@contextlib.contextmanager
def without(ids):
    """The library without the templates IDS (slot templates and side marks)."""
    full, side = defender.library(), defender.side_library()
    defender._LIBRARY = [t for t in full if t[0] not in ids]
    defender._SIDE = [t for t in side if t[0] not in ids]
    try:
        yield
    finally:
        defender._LIBRARY, defender._SIDE = full, side


def entry_truth(entry):
    """The label that a template stands for (without marks), e.g. `clear_all:l`, `five_colour`, `none`."""
    kind, param = entry['kind'], entry.get('param', '')
    if kind in ('combo_floor', 'combo_exact', 'accumulate', 'clear_all', 'first_no', 'colour_shield', 'lock'):
        return f'{kind}:{param}'.replace(' ', '-')
    return kind


def primary(label):
    return label.split('+')[0]


def verdict_of(reading, truth, with_marks):
    got = reading.label if with_marks else primary(reading.label)
    want = truth if with_marks else primary(truth)
    if got == want:
        return 'same'
    if reading.kind == 'light_cross' and truth.split('+')[0] == 'clear_all:l':
        return 'unknown (safe)'   # work order 114: the gold cross is a stop (全消光盾 and 毛倡妓 show the same picture): not a wrong name, not a play
    if reading.kind == 'none' and reading.confirm:
        return 'unknown (safe)'   # an empty slot is only trusted after a second capture (turn.confirm_empty): an icon that is still fading in shows up there
    return 'unknown (safe)' if reading.kind in ('unknown', 'convert_unread') else 'WRONG'   # work order 114 round 3: a conversion whose crest was not read is a stop with no flag


def loo_items(root):
    """[(name, frame path, truth label, with marks, ids of the templates cut from the same wave or frame)] for the leave-one-out: every template's own
    frame, and every recorded frame of the 25 waves of sat-1212 (the templates of the same wave are taken out)."""
    waves = sat_waves()
    data = json.loads((defender.FIXTURES / 'library.json').read_text(encoding='utf-8'))
    wave_of = {}
    for wid, w in waves.items():
        for rel in w['frames']:
            wave_of['sat-1212/' + rel] = wid
    same_source = {}
    for e in data['entries']:
        same_source.setdefault(wave_of.get(e['source'], e['source']), set()).add(e['id'])
    items = []
    for e in data['entries']:
        items.append((f'template {e["id"]}', root / e['source'], entry_truth(e), False, same_source[wave_of.get(e['source'], e['source'])]))
    for wid, w in waves.items():
        for rel in w['frames']:
            items.append((f'{wid} {rel}', root / 'sat-1212' / rel, w['truth'], True, same_source.get(wid, set())))
    return items


def loo(md=None):
    """Work order 80: the leave-one-out over every recorded arena wave with a label. (a) each template's own frame and each recorded frame of the 25
    waves of sat-1212 is read with the templates cut from that wave taken out of the library (a new frame of an icon that is in the library from
    ANOTHER wave still finds its siblings): `same` the label is right, `unknown (safe)` the loop would stop, `WRONG` a known label that is not the
    wave's (the number that matters: it must be 0). (b) leave the whole icon out: every template of one kind and parameter is removed and the frames of
    that kind are read: the answer must be `unknown`."""
    root = shots()
    counts, wrong, lines, per_wave = {}, [], [], {}
    for name, path, truth, marks, ids in loo_items(root):
        with without(ids):
            r = defender.read(load(path))
        v = verdict_of(r, truth, marks)
        counts[v] = counts.get(v, 0) + 1
        if name.startswith('template'):
            lines.append(f'| {name[9:]} | {truth} | {r.label} | {v} |')
        else:
            c = per_wave.setdefault(name.split()[0], {})
            c[v] = c.get(v, 0) + 1
        if v == 'WRONG':
            wrong.append(f'{name}: truth {truth}, read {r.label} ({r.why[:80]})')
    out = ['## (a) leave one wave out (the templates cut from that wave are removed)', '',
           f'frames read: {sum(counts.values())}: ' + ', '.join(f'{k} {v}' for k, v in sorted(counts.items())), '',
           '| template (its own frame) | truth | read without it | verdict |', '|---|---|---|---|'] + lines
    out += ['', '| sat-1212 wave | truth | frames: same / unknown (safe) / WRONG |', '|---|---|---|']
    truth_of = {w: v['truth'] for w, v in sat_waves().items()}
    for wid, c in per_wave.items():
        out.append(f'| {wid} | {truth_of[wid]} | {c.get("same", 0)} / {c.get("unknown (safe)", 0)} / {c.get("WRONG", 0)} |')
    if wrong:
        out += ['', 'WRONG readings:'] + [f'- {w}' for w in wrong]
    data = json.loads((defender.FIXTURES / 'library.json').read_text(encoding='utf-8'))
    groups = {}
    for e in data['entries']:
        if e['kind'] not in ('none', 'unknown'):
            groups.setdefault(entry_truth(e), []).append(e)
    out += ['', '## (b) leave the whole icon out (every template of the label is removed; the answer must be unknown)', '',
            '| label | templates removed | frames read | unknown | read as another label (WRONG) |', '|---|---|---|---|---|']
    waves_ = sat_waves()
    total_wrong = 0
    for label, entries in sorted(groups.items()):
        ids = {e['id'] for e in entries}
        frames = [root / e['source'] for e in entries]
        frames += [root / 'sat-1212' / rel for w in waves_.values() if primary(w['truth']) == label for rel in w['frames']]
        with without(ids):
            reads = [defender.read(load(f)) for f in frames]
        later = [r for r in reads if r.kind == 'none' and r.confirm]
        wrong_ = [r for r in reads if r.kind != 'unknown' and not (r.kind == 'none' and r.confirm)]
        total_wrong += len(wrong_)
        out.append(f'| {label} | {len(ids)} | {len(reads)} | {sum(r.kind == "unknown" for r in reads)} + {len(later)} empty slot (second capture decides) | {len(wrong_)}'
                   + (f' ({sorted({r.label for r in wrong_})})' if wrong_ else '') + ' |')
    out.append(f'\nreads of a removed icon that are not unknown: {total_wrong}')
    text = '\n'.join(out) + '\n'
    if md:
        Path(md).write_text(text, encoding='utf-8')
    print(text)
    return counts, total_wrong


def waves(md=None):
    """Every recorded frame of the 25 waves of sat-1212 read with the real library: label counts per wave against the truth (what the user said or the
    play that worked)."""
    root = shots()
    lines = ['| wave | icon | truth | reads (frames) | unknown / right / WRONG |', '|---|---|---|---|---|']
    total = {}
    for wid, w in sat_waves().items():
        seen = {}
        for rel in w['frames']:
            r = defender.read(load(root / 'sat-1212' / rel))
            seen[r.label] = seen.get(r.label, 0) + 1
            v = verdict_of(r, w['truth'], True)
            total[v] = total.get(v, 0) + 1
        right = seen.get(w['truth'], 0)
        unk = sum(n for k, n in seen.items() if k.startswith('unknown'))
        lines.append(f'| {wid} | {w["icon"]} | {w["truth"]} | ' + ', '.join(f'{k} x{n}' for k, n in sorted(seen.items(), key=lambda kv: -kv[1]))
                     + f' | {unk} / {right} / {sum(seen.values()) - right - unk} |')
    text = '\n'.join(lines) + '\n\n' + ', '.join(f'{k}: {v}' for k, v in sorted(total.items())) + '\n'
    if md:
        Path(md).write_text(text, encoding='utf-8')
    print(text)
    return total


def main(argv=None):
    p = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    p.add_argument('cmd', choices=('build', 'build86', 'table', 'loo', 'frames', 'waves'))
    p.add_argument('--md', help='write the table to this file')
    p.add_argument('--crops', help='write the icon crop of every row into this folder')
    p.add_argument('--sessions', default='arena-1209,arena-t1')
    a = p.parse_args(argv)
    if a.cmd == 'build':
        build()
    elif a.cmd == 'build86':
        build86()
    elif a.cmd == 'frames':
        make_test_frames()
    elif a.cmd == 'table':
        table(tuple(a.sessions.split(',')), a.md, a.crops)
    elif a.cmd == 'waves':
        waves(a.md)
    else:
        loo(a.md)
    return 0


if __name__ == '__main__':
    sys.stdout.reconfigure(encoding='utf-8')
    sys.exit(main())
