"""Work order 114 (issues #21, #15): cut the defender icon templates, the icon test strips and the dialog crops from the recorded arena day 2026-12-15.

    python make_wo114_fixtures.py            needs the recordings of the main folder (read only; TOS_SHOTS or the main folder of git)

It edits fixtures/defender/library.json IN PLACE (the entries of NEW are replaced, the relabelled ones are changed, every other entry stays: the same way as defender_eval.build86; do NOT run
`defender_eval.py build`, it makes the library again without them) and writes:
  fixtures/defender/<id>.png                      the slot window (the template) of each new entry
  fixtures/defender/frames/w114_*.png + labels    the strips (label and slot, side strip; the rest black) of frames of ANOTHER moment than the template (the dialog was open: wN-e.png), with the label that
                                                  defender.read must give
  fixtures/defender/dialog/*.png + manifest.json  the dialog panel (defender_list.DIALOG_REGION) of one recorded dialog per defender text, the entry that it must name, and the source

The templates are cut from the frame AFTER the dialog closed (wN-x.png); the test strips come from the frame with the dialog open (wN-e.png) or from another battle of the same defender.
No HUD, no name and no number of the account is in a strip (rows 220-310 and the side strip show the enemy art, the CD label, the icon column) or in a dialog crop (the title, the defender's own
attack and defence, the rule text).
"""
import json
from pathlib import Path
import sys

import cv2
import numpy as np

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))
import defender  # noqa: E402
import defender_list  # noqa: E402
import replay114  # noqa: E402

LIB = defender.FIXTURES / 'library.json'
FRAMES = defender.FIXTURES / 'frames'
DIALOGS = defender.FIXTURES / 'dialog'
A = 'arena-1215/'
GREY_MATCH = [3, 6, 38, 42]
CREST_BOX = [6, 8, 32, 36]   # round 3 (review 114 round 2): the disc of a round crest without the backdrop around it (x0, y0, x1, y1 of the slot)
CONVERT_WHY = ' [work order 114: the SAME picture is the conversion to Light (arena-1215 b6 to b10 w3, 魯迪烏斯) and to Dark (b5 w5, 月讀; arena-1214 b4 w4, 睡魔): the colour is not part of the icon, so the template names none]'
REMOVED = ('convert_orbs',)   # a second template of the orb stack (arena-1215 b6 w3) scored 0.75 on a Dark conversion (arena-1214 b4 w4) with a colour score of 0.42 and made the frame unknown: the first template alone reads it

# id -> spec. `slot`: 1 = the second icon (cut SLOT2_DY lower). The `why` says what the dialog and the live play of that wave were.
NEW = {
    'disguise': dict(rel=A + 'b5/w5-x.png', kind='disguise', param='',
                     why='arena-1215 b5 w3 (黑嘉嘉, issue #15): the rainbow orb with a red cross = 虛偽符石 「敵人會令召喚師無法看透符石的本質」: the LOOK of the runes is false; two --clear-all d moves did no damage; the list entry disguise-runes is a stop'),
    'shape_grey_b': dict(rel=A + 'b6/w1-x.png', kind='puzzle', param='', match_box=GREY_MATCH, greyed=True, ignored='proven',
                         why='arena-1215 b6 w1 (木法沙): the STRICT shape plate GREYED (the title of the dialog greyed too) = 指定形狀盾 (不可連同形狀外旁邊的符石消除); a plain move killed it in battles 6 to 10 (the profile ignore shape-shield, proven)'),
    'cross_c': dict(rel=A + 'b1/w2-x.png', kind='light_cross', param='', glyph_box=(9, 10, 27, 30),
                    why='arena-1215 b1 w2 (莎塔如帕, 【全消光盾】): the gold cross. 毛倡妓 (battles 6 to 10 w2, a move-time rule) shows the SAME picture: no picture feature separates them, so the icon is a stop and the dialog decides'),
    'crest_l': dict(rel=A + 'b6/w3-x.png', slot=1, kind='first_no', param='l',
                    why='arena-1215 b6 w3 (魯迪烏斯), SECOND icon: a round gold crest = 「首批消除光符石 ① 該回合全隊攻擊力變 0」; --first-wave-no=l: dead in battles 6 to 9'),
    'crest_d_b': dict(rel='arena-1214c/b4/w4-x.png', slot=1, kind='first_no', param='d', match_box=CREST_BOX,
                      why='arena-1214c b4 w4 (睡魔), SECOND icon under the orb stack: a round purple crest = 「首批消除暗符石該回合全隊攻擊力變0」 and counter hits (the dialog of the wave); crest_d scored 0.55 there. '
                          'Read on ANOTHER wave and backdrop too: b2 w2 (艾爾文‧史密斯, the same ban, 0.92 with colour 0.99). Cut to the disc: a crest of another colour has a colour score of 0.16 at most'),
    'leaf_b': dict(rel=A + 'b6/w4-x.png', kind='clear_all', param='g', glyph_box=(9, 10, 27, 32),
                   why='arena-1215 b6 w4 (肯, 【全消木盾】): three leaves in a plate (0.59 against the template leaf before); --clear-all=g (cl.sh g): dead'),
    'burst_g_b': dict(rel=A + 'b6/w5-x.png', kind='accumulate', param='g', glyph_box=(0, 8, 26, 40), match_box=(0, 6, 26, 40),
                      why='arena-1215 b6 w5 (小桃, 【木符石護盾10粒】): green burst with a counter; the plate of burst_g did not pass its glyph check on this backdrop; --clear-all=g: dead'),
    'star_l_c': dict(rel=A + 'b1/w1-x.png', kind='accumulate', param='l', glyph_box=(0, 8, 26, 40), match_box=(0, 6, 26, 40),
                     why='arena-1215 b1 w1 (柯內莉亞, 【光符石護盾10粒】): gold star with a counter, partly under the art of the enemy; clear-all l x2 + a plain move: dead'),
    'combo8': dict(rel=A + 'b5/w6-x.png', kind='combo_floor', param='8', digit_box=(16, 5, 30, 26), family='com', digit=8,
                   why='arena-1215 b5 w6 (巴風特, 【≥8連擊盾·追擊】): `>=8 COM` under the label; at least 8 combos (three plain stalls, then 8 combos in 32 steps: dead); the list entry combo-shield-8'),
    'ring6_grey_c': dict(rel=A + 'b1/w4-x.png', kind='combo_exact', param='6', match_box=GREY_MATCH, digit_box=(12, 8, 25, 29), family='ring_grey', digit=6, greyed=True, ignored='sign',
                         why='arena-1215 b1 w4 (ZERO與C.C., 【固定6連盾】): the ring 6 GREYED on a bright orange backdrop; --first-combos 6: dead'),
}
# test strips: name -> (recorded frame, label, ignored)
STRIPS = {
    'w114_disguise': (A + 'b5/w4-e.png', 'disguise', ()),
    'w114_shape_grey_b': (A + 'b9/w1-e.png', 'puzzle', ('puzzle:proven',)),
    'w114_cross_light_shield': (A + 'b2/w2-e.png', 'light_cross', ()),
    'w114_cross_move_time': (A + 'b10/w2-e.png', 'light_cross', ()),
    'w114_convert_light': (A + 'b8/w3-e.png', 'convert+first_no:l@slot2', ()),
    'w114_convert_dark': ('arena-1214c/b2/w2-e.png', 'convert+first_no:d@slot2', ()),   # round 3: 艾爾文‧史密斯, another wave than the template crest_d_b
    'w114_crest_white': ('sat-1212/relic/v6/t15.8.png', 'unknown', ()),   # round 3: a white crest (another rule, nobody has read it): the hue of its faint tint is the blue crest's
    'w114_leaf': (A + 'b9/w4-e.png', 'clear_all:g', ()),
    'w114_burst_g': (A + 'b9/w5-e.png', 'accumulate:g', ()),
    'w114_star_l': (A + 'b2/w1-e.png', 'accumulate:l', ()),
    'w114_ring6_grey': (A + 'b1/w4-e.png', 'combo_exact:6', ('combo_exact:6:sign',)),
    'w114_combo8': (A + 'b5/w6-e.png', 'combo_floor:8', ()),
    'w114_shield3_text': (A + 'b5/w1-e.png', 'five_colour', ()),
    'w114_orb_weathering': (A + 'b1/w5-e.png', 'none', ()),
    'w114_swords_unknown_dark': (A + 'b3/w1-e.png', 'unknown', ()),
    # round 2 (review 114, High): the SAME crossed swords on three defenders of three colours; the dialog of each says the colour. Paths relative to phone/screenshots.
    'w114_cross_light_shield_b': ('arena-1217/b4/w1t.png', 'light_cross', ()),   # 全消光盾 of a second day (公爵奈寶尼): cross_c wins on shape and fails its glyph check, `cross` passes
    'w114_swords_dark': ('arena-1214c/b2/w3-e.png', 'first_no_colour', ()),     # 志村新八: 「首批消除暗屬性的連擊…」
    'w114_swords_fire': ('arena-1216/b1/w4t.png', 'first_no_colour', ()),       # 庸子: 「首批消除火屬性的連擊…」
    'w114_swords_light': ('arena-1214b/b3/w1-skill.png', 'first_no_colour', ()),  # 真崎杏子: 「首批消除光屬性的連擊…」
}
# one dialog per defender text: name -> (recorded frame, the key that it names or None)
DIALOG_FRAMES = {name: (A + f'{b}/{w}-e.png', key) for name, b, w, key in [
    ('shape_strict', 'b6', 'w1', 'shape-strict'), ('move_time', 'b6', 'w2', 'move-time-light'), ('first_no_light', 'b6', 'w3', 'first-no-colour'), ('clear_all_wood', 'b6', 'w4', 'clear-all-shield'),
    ('accumulate_wood', 'b6', 'w5', 'n-rune-shield'), ('accumulate_light_long_title', 'b1', 'w1', 'n-rune-shield'), ('clear_all_light', 'b1', 'w2', 'clear-all-shield'),
    ('shock_first_no', 'b1', 'w3', 'shock-first-no'), ('fixed_combo', 'b1', 'w4', 'fixed-combo-shield'), ('weathering', 'b1', 'w5', 'weathering'), ('side_mark', 'b3', 'w1', 'combo-side-mark'),
    ('shape_loose', 'b3', 'w2', 'shape-loose'), ('after_death_time', 'b3', 'w3', None), ('fire_blocked', 'b3', 'w4', None), ('four_colour', 'b3', 'w5', 'n-colour-shield'),
    ('three_runes', 'b5', 'w1', None), ('disguise', 'b5', 'w5', 'disguise-runes'), ('tsukuyomi', 'b5', 'w5n', 'tsukuyomi'), ('combo_shield_8', 'b5', 'w6', 'combo-shield-8')]}
DIALOG_FRAMES['accumulate_light'] = (A + 'b5/w2-e.png', 'n-rune-shield')


def load_library():
    return json.loads(LIB.read_text(encoding='utf-8'))


def cut_templates(root):
    data = load_library()
    kept = []
    for e in data['entries']:
        if e['id'] == 'convert_w' or e['id'] in NEW or e['id'] in REMOVED:   # convert_w is renamed below: the picture is the same for every colour of conversion
            continue
        if e['id'] == 'convert_orbs_a' and 'SAME picture' not in e['why']:
            e['why'] = e['why'].split(' [work order 114')[0] + CONVERT_WHY
        if e['id'] in ('cross', 'cross_b') and 'work order 114' not in e['why']:   # the gold cross: 全消光盾 and 毛倡妓 show the same picture (work order 114)
            e['kind'], e['param'] = 'light_cross', ''
            e['why'] = e['why'] + ' [work order 114: the same cross is the icon of 毛倡妓 (a move-time rule): the kind is light_cross, a stop; the dialog decides]'
        if e['id'] == 'shield3' and 'work order 114' not in e['why']:
            e['dots'] = ''   # work order 114: 莫比烏斯 (b5 w1) shows this icon with the text 「同時消除水、木符石、光強化符石」: the red dot is not Fire; the dots of this icon are not named
            e['why'] = e['why'] + ' [work order 114: the dots are NOT read: the dialog of the same icon (arena-1215 b5 w1) says Water, Wood and enhanced Light]'
        kept.append(e)
    old = {e['id']: e for e in data['entries']}
    ordered = dict(NEW)
    for ident in REMOVED:
        (defender.FIXTURES / f'{ident}.png').unlink(missing_ok=True)
    for ident, spec in ordered.items():
        frame = replay114.frame_of(root / spec['rel'])
        x, score = defender.locate_cd(frame)
        if x is None:
            raise SystemExit(f'{ident}: no CD label in {spec["rel"]} (score {score:.2f})')
        cv2.imwrite(str(defender.FIXTURES / f'{ident}.png'), defender.window(frame, x, defender.SLOT2_DY if spec.get('slot') else 0))
        entry = dict(id=ident, file=f'{ident}.png', kind=spec['kind'], param=spec['param'], source=spec['rel'], why=spec['why'])
        for key in ('glyph_box', 'match_box', 'digit_box'):
            if spec.get(key):
                entry[key] = list(spec[key])
        if spec.get('family'):
            entry['family'], entry['digit'] = spec['family'], spec['digit']
        if spec.get('slot'):
            entry['slot'] = spec['slot']
        if spec.get('greyed'):
            entry['greyed'], entry['ignored'] = True, spec['ignored']
        kept.append(entry)
    if 'convert_w' in old:   # the first template of the orb stack (arena-1214, 亞絲娜) stays, under a name without the colour
        e = dict(old['convert_w'], id='convert_orbs_a', file='convert_orbs_a.png', param='')
        (defender.FIXTURES / 'convert_w.png').replace(defender.FIXTURES / 'convert_orbs_a.png')
        e['why'] = old['convert_w']['why'] + CONVERT_WHY
        kept.append(e)
    data['entries'] = kept
    LIB.write_text(json.dumps(data, indent=1, ensure_ascii=False), encoding='utf-8')
    print(f'{len(kept)} templates')


SWORDS_WHY = (' [work order 114 round 2: the colour is NOT in this icon. The same yellow crossed swords are 志村新八 (Dark, arena-1214c b2 w3 and w4), 庸子 (Fire, arena-1216 b1 w4) and 真崎杏子 (Light, '
              'arena-1214b b3 w1): the kind is first_no_colour, a stop with no flag; the dialog text names the colour]')


def relabel_library():
    """Round 2 (review 114, High): the crossed swords name the KIND of the rule only (first_no_colour), never a colour. Idempotent; edits library.json in place (no recording needed)."""
    data = load_library()
    for e in data['entries']:
        if e['id'] == 'swords_l' and e['kind'] != 'first_no_colour':
            e['kind'], e['param'] = 'first_no_colour', ''
            e['why'] = e['why'] + SWORDS_WHY
        if e['kind'] == 'first_no' and not e.get('match_box'):   # round 3 (Low): only the disc is compared: with the backdrop in the window crest_l had a colour score of 0.46 on a purple crest
            e['match_box'] = CREST_BOX
    LIB.write_text(json.dumps(data, indent=1, ensure_ascii=False), encoding='utf-8')


def cut_strips(root):
    labels = json.loads((FRAMES / 'labels.json').read_text(encoding='utf-8'))
    for name, (rel, label, ignored) in STRIPS.items():
        frame = defender.small(replay114.frame_of(root / rel))
        out = np.zeros_like(frame)
        out[220:310, 60:250] = frame[220:310, 60:250]
        out[270:430, 0:90] = frame[270:430, 0:90]
        got = defender.read(out)
        if got.label != label or got.ignored != tuple(ignored):
            raise SystemExit(f'{name}: {rel} reads {got.label} ignored {got.ignored}, expected {label} ignored {tuple(ignored)}')
        cv2.imwrite(str(FRAMES / f'{name}.png'), out)
        labels[name] = dict(source=rel, label=label, **(dict(ignored=list(ignored)) if ignored else {}))
    (FRAMES / 'labels.json').write_text(json.dumps(labels, indent=1), encoding='utf-8')
    print(f'{len(STRIPS)} strips')


def cut_dialogs(root):
    DIALOGS.mkdir(exist_ok=True)
    x1, y1, x2, y2 = defender_list.DIALOG_REGION
    manifest = {}
    for name, (rel, key) in DIALOG_FRAMES.items():
        crop = replay114.frame_of(root / rel)[y1:y2, x1:x2]
        cv2.imwrite(str(DIALOGS / f'{name}.png'), crop, [cv2.IMWRITE_PNG_COMPRESSION, 9])
        manifest[name] = dict(source='phone/screenshots/' + rel, key=key)
    # the same region of a battle frame after the dialog closed: no panel (negative)
    for name, rel in (('none_battle_a', A + 'b6/w1-x.png'), ('none_battle_b', A + 'b3/w3-x.png')):
        crop = replay114.frame_of(root / rel)[y1:y2, x1:x2]
        # round 2 (review 114, Low): the upper rows of the region show the team row and the HP bar with its number (HUD): only the BOARD rows are kept (rows 260 to the end) and stacked
        # to the size of a dialog crop. A board is what a battle frame shows under the long press; the test needs only that there is no dark panel with a coloured title.
        board = crop[260:]
        crop = np.vstack([board, board[:crop.shape[0] - board.shape[0]]])
        cv2.imwrite(str(DIALOGS / f'{name}.jpg'), crop, [cv2.IMWRITE_JPEG_QUALITY, 85])   # a board: lossy keeps it small
        manifest[name] = dict(source='phone/screenshots/' + rel, key=None, panel=False)
    (DIALOGS / 'manifest.json').write_text(json.dumps(manifest, ensure_ascii=False, indent=1), encoding='utf-8')
    print(f'{len(manifest)} dialog crops')


def main():
    if '--relabel-only' in sys.argv:
        relabel_library()
        return
    root = replay114.shots().parent
    if '--strips-only' not in sys.argv:
        cut_templates(root)
    relabel_library()
    cut_strips(root)
    cut_dialogs(root)


if __name__ == '__main__':
    main()
