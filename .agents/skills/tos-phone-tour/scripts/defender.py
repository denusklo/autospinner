"""The skill icon of the arena defender (work order 72). Reads only; no device, no input.

An arena defender is not known before the battle, so a plan cannot name its shield. The game shows the defender's skills as a
small icon column under the `CD n` label of the enemy (a plate with a symbol, a shield with coloured dots, a ring with a number,
the marker `>=5 COM`). This module reads that icon from one battle frame and names its KIND:

  none            ONLY a known no-shield icon (an orange orb, the arms-up figure, a clean-backdrop sample) or an empty slot proved empty by the
                  positive test (quiet backdrop, no flash, no effect colours) AND a quiet strip on the left (work order 80, see below)
  combo_floor N   `>=N COM`: at least N combos (all batches of the move, work order 80)   -> --total-combos=N+
  combo_exact N   a ring with the number N: exactly N combos in the first batch    -> --first-combos=N
  accumulate X    a burst or star with a counter and the symbol of one colour: that many runes of the colour in all moves
                  (work order 80; the counter goes down)                            -> --clear-all=X every move
  colour_shield   a shield with the dots of two colours (purple + orange = Dark + Light) -> --first-wave-have=d,l (played with exactly these colours: proven)
  five_colour     a shield with three, four or five dots -> --first-wave-have=w,f,g,l,d (the superset that the live operator played; work order 86 round 3). The colours
                  of its dots (Water, Fire, Wood / Fire, Wood, Light, Water = 四屬盾 / all five = 五屬盾) are read as INFORMATION (`Reading.dots`): not proven as the demand,
                  the tools never play a shield with fewer colours than the superset.
  clear_all       a plate with a flame, a water swirl, a leaf or a gold cross: clear every rune of that colour in the first batch -> --clear-all=f / w / g / l
  first_no        a round crest of one colour: no rune of that colour in the first batch  -> --first-wave-no=g / f / d / w / l (the colour is the colour of the crest)
  first_no_colour the yellow crossed swords (a combo of ONE colour in the first batch heals the enemy and is countered, work order 86): the colour is in the dialog TEXT, not in the icon
                  (志村新八 says Dark, 庸子 says Fire, 真崎杏子 says Light; the swords are yellow for all three) -> stop, no flag (work order 114 round 2): the tools never name the colour
  convert         an orb stack with a returning arrow: the enemy converts runes at the first turn (work order 86; the colour is NOT in the icon, work order 114) -> no flag of its own; named
                  only when the SECOND icon is read as a crest (`convert+first_no:X@slot2`), which gives --first-wave-no=X
  convert_unread  the same orb stack and NO crest read under it (work order 114 round 3) -> stop, no flag: every recorded conversion defender bans one colour in the first batch (attack 0 and
                  counter hits), so a conversion without its ban is a rule that was not read, never `no rule`: the dialog text says the colour
  sticky          a green splash: runes stick at random places, a touch on one ends the move (work order 86) -> stop (the icon does not give the cells; work order 127: with --sticky the tools read the glowing cells from every capture)
  shock           a grey stone with a lightning bolt: runes are shocked each turn (work order 86) -> stop (--dissolve-later C,R with --first-wave-no)
  lock            a sword and a leaf: runes are locked (turn.py reads the lock glow on the board itself) -> no flag
  puzzle          a plate with a shape (the first batch must fill a shape)          -> stop
  start_end       a whirl: start and end cell; the GO and END marks on the board (marks.py, over three captures) give --start / --end   -> no flag here;
                  turn.py stops with plan_handoff:defender_skill:start_end_marks_not_seen when the board shows no GO and END (work order 80)
  time_cut        an hourglass with a red arrow: a shorter move time                -> stop (only turn.py --time-cut-ms N goes on)
  disguise        a rainbow orb with a red cross (虛偽符石, 黑嘉嘉): the LOOK of the runes is false -> stop with its own reason (work order 114, issue #15); the same picture is also the first
                  icon of wave 5 of the relic stage 淪喪於光芒 (sat-1212/relic), where nobody has read what the skill says (owner question): a stop with no flag there too
  light_cross     the gold cross in a dark plate: the icon of 全消光盾 AND of 毛倡妓, the same picture -> stop; the dialog text decides (work order 114)
  unknown         anything else, an icon that is covered by an effect or a number, a look-alike, no CD label -> stop

GREYED ICONS (work order 86). A skill that the team ignores is drawn greyed (dim, no colour; the title in the skill dialog too). A greyed icon is read by a
template of its own (cut from a recorded frame, `greyed: true` in library.json) and gives the SAME kind and flags as the bright icon: the rule is never dropped.
The reading carries `ignored` (a tuple, empty for a bright icon) as a SEPARATE field: `kind:sign` = the icon is greyed (a sign only), `kind:proven` = greyed AND a
plain move did damage on the phone (only the shape shield, 指定形狀盾). A greyed template needs a dim icon in the frame (the brightness of its icon box): a bright icon
of the same shape is NOT read as greyed. A greyed icon that no template has stays `unknown` (or reads as an empty slot: see defender-icons.md).

TWO ICONS (work order 86). A defender with two skills shows two icons one under the other (SLOT2_DY px apart). The slot under the label is read as before; the second
window is read with the same templates and ADDS its flags and a mark (`first_no:w@slot2`) when it reads as a known icon with the usual checks. An unknown second icon is
not read (said in defender-icons.md). A second icon of a stop kind makes the reading that stop kind.

THE STOPS (work order 114 round 3). KINDS_STOP is the ONE list of the kinds that stop. `time_cut` is the only one that an option opens (--time-cut-ms), so it never takes the place of
another stop: a kind of KINDS_FIRM (the list without time_cut) keeps its name, its reason and its stop beside any side mark and beside a second icon (`firm`).

The reading is TEMPLATE based. The templates are cut from recorded frames (fixtures/defender/, built by defender_eval.py) and every
kind is labelled with what the live operator did on that wave. A frame is compared with each template after a high pass filter
(the backdrop and the glow behind a translucent icon are low frequency), with a shift of a few pixels. A kind is accepted only when the
best template scores high, no template of another kind comes close, and, for the marker `>=N COM`, the digit is a known digit.
`none` needs positive evidence too: a known no-shield template, or no template scores and the slot is a quiet backdrop (little structure,
not washed out). An icon that is half hidden by an effect, a look-alike with other colours and a never seen icon are `unknown`, never `none`
(work order 80: the gold four-point cross was in the library as `none` and is a clear-all Light shield; the library holds no icon as `none`
without a user answer that it is no shield).

SIDE MARKS (work order 80). A timed skill is not an icon under the label but a mark at the left edge of the arena (`>=6 COM` and the number of
turns left, seen at about x 8-55, y 320-355 of the 540x1170 frame). The slot can be empty or show another icon at the same time. The strip is read
with the same templates (the marker) and must be quiet outside the mark; a strip with structure that no template explains is `unknown`.

DIGITS. The number of `>=N COM` and of the ring is read by a digit reader (the white / gold glyph pixels of the digit box against the masks of the
known digits, shift +-2, area ratio and a lead over every other digit) and is accepted only with a margin; a digit that no template has is `unknown`.
"""
import json
from pathlib import Path

import cv2
import numpy as np

HERE = Path(__file__).resolve().parent
FIXTURES = HERE / 'fixtures' / 'defender'

# ---- geometry (540x1170 frame; the live capture and a native capture reduced by 2 are the same) --------------------------------------
CD_ROWS = (180, 330)         # rows in which the `CD` label is looked for (it sits at row 226 on every recorded arena frame)
CD_TEMPLATE = (226, 246, 88, 116)    # rows and columns of the red letters `CD` in arena-1209 t1.ref.raw (redness map)
CD_MIN = 0.80                # score of the CD label
SLOT_TOP, SLOT_H, SLOT_LEFT, SLOT_W = 247, 48, -3, 41   # the icon window, relative to the left edge of the label
MARGIN = 8                   # context around a template (the high pass needs it)
SHIFT = 4                    # px of search around the slot
SIGMA = 3.0                  # high pass: the picture minus its Gaussian blur

# ---- decision ----------------------------------------------------------------------------------------------------------------------
ACCEPT = 0.60                # the best template of a kind must reach this
RIVAL = 0.20                 # and lead the best template of any other kind by this much (the three shields are 0.4 to 0.55 apart)
NONE_MAX = 0.30              # `none`: no template reaches this ...
QUIET_RATIO, QUIET_MEAN = 1.05, 11.5   # ... and the slot is quiet: structure inside / around, mean structure (recorded: none 0.63-0.94 / 5.9-9.3; every icon 1.17+ / 12.7+)
WASHED = 0.05                # share of near white pixels (gray over 215) in the slot above which the frame is a flash (an icon can be gone in it)
WARM_MIN = 0.90              # `none`: this share of the slot is the warm brown / gold of the arena backdrop or grey (a pink or blue flash, a number in colour is not); recorded none 0.95 to 1.0
COLOUR_MIN = 0.45            # a look-alike with other colours: this share of the template's saturated pixels must have the same hue (+-12 of 180); recorded: the same icon on another backdrop 0.60 to 1.0, hue rotated by 20 or more 0.0
CREST_SAT = 60               # work order 114 round 3: a round crest IS its colour (--first-wave-no=X), so its disc must be saturated in the frame too: the WHITE crest of the relic stage (sat-1212/relic/v6) has a faint blue tint and scored 0.49 on the blue crest by hue alone (0.00 now); every recorded coloured crest keeps its score
GLYPH_MIN = 0.80            # shields and clear-all plates: this share of the glyph pixels of EVERY part of the template's glyph (each dot, the flame, each part of the swirl) must have the same vivid hue in the frame (review 72 H1, H2); recorded: the same icon on another backdrop 0.9 to 1.0, one dot or the symbol changed 0.0 to 0.6
DIGIT_IOU = {'com': 0.65, 'com_side': 0.65, 'ring': 0.85, 'ring_grey': 0.75}   # the digit reader (work order 80): overlap of the glyph pixels of the frame's digit with the known digit's mask (recorded: the white digit of `>=N COM` on other backdrops 0.71 to 1.0, 5 against 6 0.29 to 0.33; the gold digit in the ring 1.0 on every backdrop, 5 against 6 0.68)
DIGIT_MARGIN = 0.15          # ... and it must lead the mask of every other digit of the same marker by this much
DIGIT_AREA = 0.75            # ... and the glyph must have about the same size (5 against 6 of `>=N COM`: 45 against 75 pixels)
DEMOTED = 0.25               # a template whose digit is not the frame's digit scores no more than this (it is no match and no rival)
DIGIT_STYLE = {'com': 'white', 'com_side': 'white', 'ring': 'gold', 'ring_grey': 'grey_gold'}   # the colour of the digit pixels of a marker family
SIDE_AREA = (0, 270, 90, 430)          # x0, y0, x1, y1 (540x1170 frame) where a side mark can sit (the recorded `>=6 COM` is at x 7-37, y 321-354, its counter at x 41-52)
SIDE_QUIET = (0, 280, 70, 420)         # the strip that must be quiet outside a mark
SIDE_QUIET_MEAN, SIDE_QUIET_SHARE = 4.0, 0.03   # recorded on 25 waves: quiet 1.3-2.6 / 0.002-0.017, a side mark 8.2-8.7 / 0.086-0.094
SIDE_PAD = (4, 26, 4)                  # around a found mark that is left out of the quiet test: left, right (the counter), top and bottom

SLOT2_DY = 27                # work order 86: the second icon of a defender with two skills sits this many px (540x1170 frame) below the first (recorded: arena-1214 b2 w2, b3 w3)
GREY_BOX = (8, 10, 34, 38)   # work order 86: the icon box of a slot picture (x0, y0, x1, y1) in which a greyed icon must be dim
GREY_V = 30                  # ... the 90th percentile of the brightness in that box may be at most this much above the greyed template's (recorded: greyed 115-150, bright icons 220-250)
GREY_ACCEPT = 0.75           # a greyed template is faint (its icon has little contrast), so it needs a better shape score than ACCEPT (recorded: other frames 0.18-0.42, the same icon on another backdrop 0.9+)
GREY_VIVID = 0.06            # ... and the share of vivid pixels (saturation over 150, brightness over 120) at most this much above the template's
KINDS_STOP = ('puzzle', 'time_cut', 'unknown', 'sticky', 'shock', 'disguise', 'light_cross', 'first_no_colour', 'convert_unread')   # work order 80: start_end is no stop any more (the marks of the board decide)
KIND_OPENED = 'time_cut'     # the only stop that an option opens (turn.py --time-cut-ms N)
KINDS_FIRM = tuple(k for k in KINDS_STOP if k != KIND_OPENED)   # work order 114 round 3: the stops that nothing beside them may replace (never a second hand-written list)
COLOURS = 'wfgldh'
ALL_COLOURS = 'w,f,g,l,d'


def small(frame):
    if frame.shape == (1170, 540, 3):
        return frame
    if frame.shape == (2340, 1080, 3):
        return cv2.resize(frame, (540, 1170), interpolation=cv2.INTER_AREA)
    raise ValueError('Expected a 540x1170 or 1080x2340 capture.')


def redness(image):
    b, g, r = (image[..., i].astype(np.int16) for i in range(3))
    return np.clip(r - np.maximum(g, b), 0, 255).astype(np.uint8)


def high_pass(image, sigma=SIGMA):
    f = image.astype(np.float32)
    return f - cv2.GaussianBlur(f, (0, 0), sigma)


def _cd_template():
    return cv2.imread(str(FIXTURES / 'cd.png'), cv2.IMREAD_GRAYSCALE)


def locate_cd(frame):
    """(x, score): left edge of the `CD` label and how well it matches, or (None, score). One label only: two far apart labels = None."""
    r = redness(small(frame))[CD_ROWS[0]:CD_ROWS[1]]
    m = cv2.matchTemplate(r, _cd_template(), cv2.TM_CCOEFF_NORMED)
    _, best, _, loc = cv2.minMaxLoc(m)
    if best < CD_MIN:
        return None, float(best)
    far = m.copy()
    far[:, max(0, loc[0] - 40):loc[0] + 41] = -1
    if float(far.max()) >= CD_MIN:
        return None, float(best)     # a second enemy (the arena has one defender): not read
    return int(loc[0]), float(best)


def crop(frame, x, pad, dy=0):
    """The slot window of a 540x1170 frame with PAD pixels of context on every side (replicated at the frame edge). DY moves it down (the second icon)."""
    top, left = SLOT_TOP + dy - pad, x + SLOT_LEFT - pad
    h, w = SLOT_H + 2 * pad, SLOT_W + 2 * pad
    padded = cv2.copyMakeBorder(frame, 0, 0, 40, 40, cv2.BORDER_REPLICATE)
    return padded[top:top + h, left + 40:left + 40 + w]


def window(frame, x, dy=0):
    """The hit window of a template: MARGIN context for the filter, cut to the slot afterwards. DY: the second icon."""
    return crop(small(frame), x, MARGIN, dy)


# ---- the library -------------------------------------------------------------------------------------------------------------------
_LIBRARY = None
_SIDE = None


def _shift_box(box, dx, dy):
    return [box[0] - dx, box[1] - dy, box[2] - dx, box[3] - dy]


def _load_entry(entry):
    """(entry, filtered template, plain template) of one library entry. `match_box` (x0, y0, x1, y1 of the slot) cuts the part of the icon that is compared
    (the burst of a counter shield without its changing number); the glyph and digit boxes are then relative to the cut."""
    image = cv2.imread(str(FIXTURES / entry['file']), cv2.IMREAD_COLOR)
    hp = high_pass(image)[MARGIN:-MARGIN, MARGIN:-MARGIN]
    plain = image[MARGIN:-MARGIN, MARGIN:-MARGIN]
    entry = dict(entry)
    if entry.get('match_box'):
        x0, y0, x1, y1 = entry['match_box']
        hp, plain = hp[y0:y1, x0:x1], plain[y0:y1, x0:x1]
        for key in ('glyph_box', 'digit_box'):
            if entry.get(key):
                entry[key] = _shift_box(entry[key], x0, y0)
    if entry.get('greyed'):
        entry['grey_stats'] = grey_stats(plain)
    if entry.get('glyph_box'):
        entry['glyph_mask'] = glyph_mask(plain, entry['glyph_box'])
    if entry.get('digit_box'):
        entry['digit_mask'] = digit_mask(entry['family'], plain[entry['digit_box'][1]:entry['digit_box'][3], entry['digit_box'][0]:entry['digit_box'][2]])
    return entry, hp, plain


def library():
    """[(id, entry dict, filtered template, plain template)] from fixtures/defender/library.json (the icons under the label; side marks: side_library)."""
    global _LIBRARY
    if _LIBRARY is None:
        data = json.loads((FIXTURES / 'library.json').read_text(encoding='utf-8'))
        _LIBRARY = [(e['id'],) + _load_entry(e) for e in data['entries'] if e.get('where') != 'side']
    return _LIBRARY


def side_library():
    """[(id, entry, filtered template, plain template)] of the side marks (library.json entries with `where: side`; a window of SIDE_BOX of the frame)."""
    global _SIDE
    if _SIDE is None:
        data = json.loads((FIXTURES / 'library.json').read_text(encoding='utf-8'))
        _SIDE = [(e['id'],) + _load_entry(e) for e in data['entries'] if e.get('where') == 'side']
    return _SIDE


def grey_stats(plain):
    """(90th percentile of the brightness, share of vivid pixels) in the icon box of a slot picture: a greyed icon is dim, a bright icon is not."""
    x0, y0, x1, y1 = GREY_BOX
    box = plain[y0:y1, x0:x1]
    if box.size == 0:
        return 255.0, 1.0
    hsv = cv2.cvtColor(box, cv2.COLOR_BGR2HSV)
    return float(np.percentile(hsv[..., 2], 90)), float(((hsv[..., 1] > 150) & (hsv[..., 2] > 120)).mean())


def grey_ok(found, entry):
    """A frame shows the greyed icon of a template only when its icon box is as dim as the template's (a bright icon of the same shape is not it)."""
    v, vivid = grey_stats(found)
    tv, tvivid = entry['grey_stats']
    if entry.get('tint_hue'):   # a faint coloured icon (the olive splash): the frame must show its tint, an empty backdrop has none
        hsv = cv2.cvtColor(found, cv2.COLOR_BGR2HSV)
        lo, hi = entry['tint_hue']
        if float(((hsv[..., 0] >= lo) & (hsv[..., 0] <= hi) & (hsv[..., 1] >= 60) & (hsv[..., 2] >= 60)).mean()) < entry.get('tint_min', 0.05):
            return False
    return v <= tv + GREY_V and vivid <= tvivid + GREY_VIVID


def digit_mask(family, piece):
    """The pixels of a digit in PIECE (a BGR crop): white with a dark outline (`>=N COM`) or gold on the dark ring."""
    hsv = cv2.cvtColor(piece, cv2.COLOR_BGR2HSV)
    if DIGIT_STYLE[family] == 'grey_gold':   # work order 86: the digit of a GREYED ring is dim gold (hue 8-30, saturation over 110, brightness 90 to 200)
        return ((hsv[..., 0] >= 8) & (hsv[..., 0] <= 30) & (hsv[..., 1] > 110) & (hsv[..., 2] > 90) & (hsv[..., 2] < 200)).astype(np.uint8)
    if DIGIT_STYLE[family] == 'gold':
        return ((hsv[..., 0] >= 8) & (hsv[..., 0] <= 30) & (hsv[..., 1] > 150) & (hsv[..., 2] > 170)).astype(np.uint8)
    return ((hsv[..., 1] < 70) & (hsv[..., 2] > 200)).astype(np.uint8)


def digit_overlap(found, known):
    """Overlap (intersection over union, best shift of +-2 px) of two digit masks of the same size; 0.0 when the glyphs differ in size by more than
    DIGIT_AREA (the 5 of `>=5 COM` has 45 glyph pixels, the 6 has 75)."""
    a, b = int(found.sum()), int(known.sum())
    if min(a, b) < 8 or min(a, b) / max(a, b) < DIGIT_AREA or found.shape != known.shape:
        return 0.0
    h, w = known.shape
    pad = np.pad(known, 2)
    best = 0.0
    for dy in range(5):
        for dx in range(5):
            shifted = pad[dy:dy + h, dx:dx + w]
            best = max(best, float((found & shifted).sum()) / max(1.0, float((found | shifted).sum())))
    return best


def glyph_mask(tpl, box):
    """The glyph pixels of a template: the vivid pixels (saturation over 150, value over 60, eroded by 2x2) inside BOX (x0, y0, x1, y1 of the slot). For a
    shield these are its dots, for a clear-all plate its flame or swirl: the backdrop is not in the box or not vivid."""
    hsv = cv2.cvtColor(tpl, cv2.COLOR_BGR2HSV)
    vivid = ((hsv[..., 1] > 150) & (hsv[..., 2] > 60)).astype(np.uint8)
    inside = np.zeros_like(vivid)
    x0, y0, x1, y1 = box
    inside[y0:y1, x0:x1] = 1
    return cv2.erode(vivid & inside, np.ones((2, 2), np.uint8)).astype(bool)


def glyph_match(found, tpl, mask, box=None):
    """Share of the glyph pixels of TPL that are vivid and of the same hue (+-12 of 180, round the circle) in FOUND. A shield whose dot has another
    colour, or a plate with another symbol, scores low: the other pixels (frame, backdrop) are not looked at."""
    t = cv2.cvtColor(tpl, cv2.COLOR_BGR2HSV)
    f = cv2.cvtColor(cv2.GaussianBlur(found, (0, 0), 0.7), cv2.COLOR_BGR2HSV)
    d = np.abs(t[..., 0].astype(int) - f[..., 0].astype(int))
    ok = (np.minimum(d, 180 - d) <= 12) & (f[..., 1] > 90) & (f[..., 2] > 60)
    if not int(mask.sum()):
        return 1.0
    # every dot (every connected part of the glyph) must keep its colour: a shield of which ONE dot changed has most of its dot pixels right
    count, labels = cv2.connectedComponents(mask.astype(np.uint8), connectivity=8)
    shares = [float(ok[labels == k].mean()) for k in range(1, count) if int((labels == k).sum()) >= 3]
    score = min(shares) if shares else float(ok[mask].mean())
    if box is not None:
        # Review 72 r2 M1: the frame's vivid pixels inside the box must lie on the template's glyph. A filled blob in the swirl's own blue has the hue
        # of every glyph pixel it covers, but most of its vivid pixels are not on the swirl.
        seen = glyph_mask(found, box)
        near = cv2.dilate(mask.astype(np.uint8), np.ones((3, 3), np.uint8), iterations=2).astype(bool)
        grown = cv2.dilate(seen.astype(np.uint8), np.ones((3, 3), np.uint8), iterations=1).astype(bool)
        if int(seen.sum()):
            score = min(score, float((seen & near).sum()) / float(seen.sum()))   # the frame's glyph lies on the template's
        score = min(score, float((grown & mask).sum()) / float(mask.sum()))      # and the template's glyph is covered by the frame's
    return score


def hue_match(found, tpl, sat_min=-1):
    """Share of the saturated, bright pixels of TPL (the dots of a shield, the flame, the digit of a ring) whose hue in FOUND is the same (+-12 of
    180, round the circle). The high pass filter sees the shape and hardly the colour: a shield with other dots has the same shape. 1.0 when the
    template has too few such pixels (a grey plate) for the colour to mean anything. SAT_MIN: such a pixel counts only when FOUND is saturated above it too (CREST_SAT)."""
    t, f = cv2.cvtColor(tpl, cv2.COLOR_BGR2HSV), cv2.cvtColor(found, cv2.COLOR_BGR2HSV)
    mask = (t[..., 1] > 120) & (t[..., 2] > 90)
    if int(mask.sum()) < 12:
        return 1.0
    d = np.abs(t[..., 0].astype(int) - f[..., 0].astype(int))
    return float(((np.minimum(d, 180 - d) <= 12) & (f[..., 1] > sat_min))[mask].mean())


def match_entry(hp, plain, entry, tpl_hp, tpl):
    """One template against the slot window (best over the shift): (shape score, colour score, glyph score, digit overlap or None)."""
    m = cv2.matchTemplate(hp, tpl_hp, cv2.TM_CCOEFF_NORMED)
    _, best, _, loc = cv2.minMaxLoc(m)
    h, w = tpl.shape[:2]
    found = plain[loc[1]:loc[1] + h, loc[0]:loc[0] + w]
    whole = found.shape == tpl.shape
    colour = hue_match(found, tpl, CREST_SAT if entry['kind'] == 'first_no' else -1) if whole else -1.0
    if whole and entry.get('greyed'):
        colour = 1.0 if grey_ok(found, entry) else 0.0   # the colour of a greyed template means nothing: the brightness decides (a bright icon of this shape is not this template)
    glyph = glyph_match(found, tpl, entry['glyph_mask'], entry['glyph_box']) if 'glyph_mask' in entry and whole else 1.0
    return float(best), colour, glyph, (digit_of(found, entry) if whole else 0.0) if entry.get('digit_box') else None


def digit_of(found, entry):
    """Digit overlap of the digit box of FOUND (a piece the size of the template) with the digit of the template ENTRY."""
    x0, y0, x1, y1 = entry['digit_box']
    return digit_overlap(digit_mask(entry['family'], found[y0:y1, x0:x1]).astype(bool), entry['digit_mask'].astype(bool))


def settle_digits(rows):
    """Work order 80: the digit reader. ROWS are [score, colour, ident, entry, digit overlap or None, glyph, shape score] of the templates; the
    templates of one marker family (`>=N COM`, the ring) differ only by their digit, so the shape cannot tell them apart. Of a family, a template
    whose digit overlap is below DIGIT_IOU of its family, or less than DIGIT_MARGIN below the best of its family, is DEMOTED (it is neither a match nor a rival):
    a ring with a 5 is no ring with a 6 although its digit box correlates 0.81 with the 6."""
    best = {}
    for r in rows:
        if r[4] is not None and r[6] >= 0.3:
            best[r[3]['family']] = max(best.get(r[3]['family'], 0.0), r[4])
    for r in rows:
        if r[4] is not None and r[6] >= 0.3 and (r[4] < DIGIT_IOU[r[3]['family']] or r[4] < best[r[3]['family']] - DIGIT_MARGIN):
            r[0] = min(r[6], DEMOTED)
    return rows


def scores(frame, x, dy=0):
    """[(score, colour score, id, entry, digit overlap, glyph score, shape score)] of every template at the slot (best over a shift of +-SHIFT px), best first.
    The colour score (hue_match) is the share of the template's saturated pixels that have the same hue at the place of the best match. The digit overlap is
    the digit reader's (settle_digits): None for a template without a digit; a template whose digit is not the frame's digit has its SCORE lowered to DEMOTED
    (the shape score stays in the last field). The glyph score is 1.0 when the template has no glyph box."""
    wide = crop(small(frame), x, MARGIN + SHIFT, dy)
    hp = high_pass(wide)[MARGIN:-MARGIN, MARGIN:-MARGIN]      # SHIFT px of slack around the slot
    plain = wide[MARGIN:-MARGIN, MARGIN:-MARGIN]
    rows = []
    for ident, entry, tpl_hp, tpl in library():
        shape, colour, glyph, digit = match_entry(hp, plain, entry, tpl_hp, tpl)
        rows.append([shape, colour, ident, entry, digit, glyph, shape])
    settle_digits(rows)
    for r in rows:
        if r[3].get('greyed') and r[6] < GREY_ACCEPT:
            r[0] = min(r[0], DEMOTED)   # a faint template needs a clear shape match
    rows.sort(key=lambda t: -t[0])
    return [tuple(r) for r in rows]


def quiet(frame, x):
    """(structure ratio, structure, washed share, warm share): a clean backdrop has little structure in the slot and none more than around
    it, is the warm brown of the arena hall (or grey), and is no flash."""
    big = crop(small(frame), x, 12)
    gray = cv2.cvtColor(big, cv2.COLOR_BGR2GRAY).astype(np.float32)
    hp = np.abs(gray - cv2.GaussianBlur(gray, (0, 0), 2.5))
    inner = hp[12:12 + SLOT_H - 4, 12:12 + SLOT_W - 3]
    ring = np.ones(hp.shape, bool)
    ring[8:8 + SLOT_H - 4 + 8, 8:8 + SLOT_W - 3 + 8] = False
    inside = big[12:-12, 12:-12]
    washed = float((cv2.cvtColor(inside, cv2.COLOR_BGR2GRAY) > 215).mean())
    hsv = cv2.cvtColor(inside, cv2.COLOR_BGR2HSV)
    warm = float((((hsv[..., 0] <= 40) & (hsv[..., 1] <= 200)) | (hsv[..., 1] < 50)).mean())
    return float(inner.mean() / max(float(hp[ring].mean()), 1.0)), float(inner.mean()), washed, warm


# ---- the reading -------------------------------------------------------------------------------------------------------------------
class Reading:
    """What the icon is. KIND is one of the kinds in the module text; DETAIL a short text; FLAGS the solver flags the tool may add;
    STOP true when turn.py must stop (`plan_handoff:defender_skill:KIND`); SCORE/RIVAL/TEMPLATE for the log. MARKS (work order 80): the other
    skills that were read besides KIND (a side mark `combo_floor:6@side`); their flags are in FLAGS. CONFIRM: see the attribute below."""

    def __init__(self, kind, detail='', flags=(), score=0.0, rival=0.0, template=None, floor=None, why='', marks=(), confirm=False, ignored=(), dots=''):
        self.kind, self.detail, self.flags, self.score, self.rival, self.template, self.floor, self.why = (
            kind, detail, tuple(flags), score, rival, template, floor, why)
        self.marks = tuple(marks)
        self.dots = dots                # work order 86 round 3: the colours of the dots of a shield icon, `w,f,g,l`: information, NOT the demand
        self.ignored = tuple(ignored)   # work order 86: `kind:sign` / `kind:proven` of the greyed icons that were read: a SEPARATE field, the flags of the rule stay
        self.confirm = confirm    # `none` from an EMPTY slot (a backdrop look-alike or the positive test): turn.py reads a second capture before it trusts it (an icon can still be fading in)

    @property
    def stop(self):
        return self.kind in KINDS_STOP

    @property
    def label(self):
        """The text of `defender=` in the STATUS line: no spaces, no `=`."""
        return ((self.kind if not self.detail else f'{self.kind}:{self.detail}') + ''.join('+' + m for m in self.marks)).replace(' ', '-')

    def line(self):
        extra = f' flags: {" ".join(self.flags)}' if self.flags else ' flags: none'
        grey = f' ignored?: {", ".join(self.ignored)} (greyed icon: the rule is still reported and its flags kept)' if self.ignored else ''
        grey += f' dots: {self.dots} (read from the icon: information, NOT proven as the demand; the flags are the proven superset)' if self.dots else ''
        return f'DEFENDER {self.label} (score {self.score:.2f}, next kind {self.rival:.2f}{", template " + self.template if self.template else ""}){extra}{grey}' + (f' [{self.why}]' if self.why else '')

    def as_dict(self):
        return dict(kind=self.kind, detail=self.detail, flags=list(self.flags), stop=self.stop, score=round(self.score, 3),
                    rival=round(self.rival, 3), template=self.template, why=self.why, marks=list(self.marks), confirm=self.confirm, ignored=list(self.ignored), dots=self.dots)


def _from_entry(entry, score, rival, ident):
    r = _plain_reading(entry, score, rival, ident)
    if entry.get('greyed'):
        r.ignored = (f'{r.kind}{":" + r.detail if r.detail else ""}:{entry.get("ignored", "sign")}',)
    return r


def _plain_reading(entry, score, rival, ident):
    kind = entry['kind']
    param = entry.get('param', '')
    if kind == 'combo_floor':
        return Reading(kind, str(param), [f'--total-combos={param}+'], score, rival, ident, floor=int(param))
    if kind == 'combo_exact':
        return Reading(kind, str(param), [f'--first-combos={param}'], score, rival, ident, floor=int(param))
    if kind in ('colour_shield', 'first_no', 'clear_all', 'accumulate'):
        flag = dict(colour_shield='--first-wave-have', first_no='--first-wave-no', clear_all='--clear-all', accumulate='--clear-all')[kind]
        return Reading(kind, param, [f'{flag}={param}'], score, rival, ident)
    if kind == 'five_colour':
        return Reading(kind, '', [f'--first-wave-have={ALL_COLOURS}'], score, rival, ident, dots=entry.get('dots', ''))
    if kind == 'none':
        empty = entry.get('note') == 'backdrop'   # a clean-backdrop sample: an empty slot; an orb or a figure is an icon that is known to be no shield
        return Reading('none', '', (), score, rival, ident, why=('empty slot like the backdrop sample ' if empty else 'known no-shield icon: ') + entry.get('note', ident), confirm=empty)
    if kind == 'lock':
        return Reading(kind, param, (), score, rival, ident, why='runes are locked: the lock glow on the board is read by turn.py (mark_info)')
    if kind == 'start_end':
        return Reading(kind, '', (), score, rival, ident, why='the GO and END marks of the board give --start and --end (turn.mark_info)')
    if kind == 'sticky':
        return Reading(kind, '', (), score, rival, ident, why='runes stick at random places and a touch on one ends the move: the icon does not give the cells. Read the enemy text; when it says sticky positions the tools read the glowing cells from every capture with --sticky (work order 127), else HAND')
    if kind == 'shock':
        return Reading(kind, '', (), score, rival, ident, why='runes are shocked each turn: read the shocked cell and play --dissolve-later C,R with --first-wave-no X (turn.py --dissolve-later)')
    if kind == 'convert':
        return Reading(kind, param, (), score, rival, ident, why='the enemy converts runes at the first turn: no rule for the move (the colour is not in this icon: the second icon and the text say it)')
    if kind == 'convert_unread':
        return Reading(kind, '', (), score, rival, ident, why='the enemy converts runes at the first turn and the round crest under the orb stack was not read: every recorded conversion defender bans ONE colour in the first batch (attack 0 and counter hits), the colour is in the dialog text: read the dialog, then play with spin.sh and --first-wave-no=X')
    if kind == 'first_no_colour':
        return Reading(kind, '', (), score, rival, ident, why='the crossed swords: a combo of ONE colour in the first batch heals the enemy and is countered, but the colour is in the dialog text, not in the icon (志村新八 Dark, 庸子 Fire, 真崎杏子 Light): read the dialog, then play with spin.sh and --first-wave-no=X; the recorded texts hold a SECOND rule too, the start and end cell (GO and END on the board: --start, --end)')
    if kind == 'disguise':
        return Reading(kind, '', (), score, rival, ident, why='the rainbow orb with a red cross = 虛偽符石 (黑嘉嘉): the LOOK of the runes is false (the true colour stays), so no plan on colours can be trusted: a cast (the list entry disguise-runes), not a plan (the same picture on wave 5 of the relic stage 淪喪於光芒 is not read yet: also a stop, no flag)')
    if kind == 'light_cross':
        return Reading(kind, '', (), score, rival, ident, why='the gold cross is the icon of 全消光盾 (clear all Light in the first batch) AND of 毛倡妓 (every Light rune cleared cuts the next move time): the picture cannot tell them apart, read the dialog text')
    return Reading(kind, '', (), score, rival, ident, why=entry.get('param', ''))


def note_of(record):
    """Work order 86 round 3: the extra facts of a reading that the label does not carry, for the STATUS line (`defender_info=`): `dots:w,f,g,l` and `ignored:puzzle:proven`,
    joined by `|`; '' when there are none. RECORD is what `as_dict` made."""
    if not record:
        return ''
    parts = ([f"dots:{record['dots']}"] if record.get('dots') else []) + [f'ignored:{x}' for x in record.get('ignored') or ()]
    return '|'.join(parts).replace(' ', '-')


def label_of(record):
    """The `defender=` text of a reading that `as_dict` made (the one the loop used, kept in turns.jsonl), or None."""
    if not record:
        return None
    base = record['kind'] if not record.get('detail') else f"{record['kind']}:{record['detail']}"
    return (base + ''.join('+' + m for m in record.get('marks') or ())).replace(' ', '-')


def read_slot(frame):
    """Reading of the icon under the CD label alone (see read for the side marks). Never raises for a picture that does not show an icon."""
    x, cd = locate_cd(frame)
    if x is None:
        return Reading('unknown', '', (), cd, 0.0, why='no single CD label' if cd < CD_MIN else 'two CD labels')
    ranked = scores(frame, x)
    best = ranked[0]
    if best[0] >= ACCEPT and (best[1] < COLOUR_MIN or best[5] < GLYPH_MIN):
        # round 2 (review 114, Low): a newer template of the SAME kind and parameter (cross_c) must not hide an older one that passes the checks (cross, on the 全消光盾 of arena-1217: the
        # shape of cross_c is the better one but fails its glyph check). Only the same kind and parameter stands in: another kind never does.
        same = (best[3]['kind'], best[3].get('param'))
        stand_in = next((t for t in ranked[1:] if (t[3]['kind'], t[3].get('param')) == same and t[0] >= ACCEPT and t[1] >= COLOUR_MIN and t[5] >= GLYPH_MIN), None)
        best = stand_in or best
    # work order 86: a rival is a template of ANOTHER kind that could be the icon too: its colours and its glyph (the dots) must hold. A look-alike whose dots
    # are not the frame's dots (a four-dot shield beside the five-dot one) is no rival.
    rival = next((t for t in ranked if (t[3]['kind'], t[3].get('param')) != (best[3]['kind'], best[3].get('param')) and t[1] >= COLOUR_MIN and t[5] >= GLYPH_MIN), None)
    rival_score = rival[0] if rival else 0.0
    if best[0] >= ACCEPT:
        if best[0] - rival_score < RIVAL:
            return Reading('unknown', '', (), best[0], rival_score, best[2], why=f'{best[2]} and {rival[2]} are too close')
        if best[1] < COLOUR_MIN:
            return Reading('unknown', '', (), best[0], rival_score, best[2], why=f'the shape of {best[2]} but not its colours (colour score {best[1]:.2f})')
        if best[5] < GLYPH_MIN:
            return Reading('unknown', '', (), best[0], rival_score, best[2], why=f'the frame and the shape of {best[2]} but not its glyph (dots, flame or swirl): glyph score {best[5]:.2f}')
        return _from_entry(best[3], best[0], rival_score, best[2])
    shape = max(ranked, key=lambda t: t[6])
    if shape[6] >= ACCEPT and shape[0] < ACCEPT:
        # work order 114: a GREYED (faint) template with a shape score between ACCEPT and GREY_ACCEPT is lowered to DEMOTED too and has no digit overlap (it crashed here on `None`)
        why = (f'the marker of {shape[2]} but not its number (digit overlap {shape[4]:.2f}): a number that no template has' if shape[4] is not None
               else f'the faint template {shape[2]} (shape score {shape[6]:.2f}) is below its limit {GREY_ACCEPT}: not named')
        return Reading('unknown', '', (), shape[6], rival_score, shape[2], why=why)
    ratio, structure, washed, warm = quiet(frame, x)
    if best[0] < NONE_MAX and ratio <= QUIET_RATIO and structure <= QUIET_MEAN and washed < WASHED and warm >= WARM_MIN:
        return Reading('none', '', (), best[0], rival_score, why='empty slot: positive test (clean backdrop, no icon, no flash)', confirm=True)
    why = f'best {best[2]} {best[0]:.2f} (below {ACCEPT}), structure {structure:.1f}' + (', washed out' if washed >= WASHED else '') + (f', not backdrop colours ({warm:.2f})' if warm < WARM_MIN else '')
    return Reading('unknown', '', (), best[0], rival_score, best[2], why=why)


def read_second(frame):
    """Work order 86: the reading of the SECOND icon (a defender with two skills shows them one under the other, SLOT2_DY px apart), or None when the window shows
    no known icon: the same templates and checks as the first slot, but only a clear reading counts (an unknown or look-alike second icon is not read: said in
    defender-icons.md) and a backdrop sample is no reading."""
    x, _ = locate_cd(frame)
    if x is None:
        return None
    ranked = [t for t in scores(frame, x, SLOT2_DY) if t[3]['kind'] != 'none']
    if not ranked:
        return None
    best = ranked[0]
    if best[0] < ACCEPT or best[1] < COLOUR_MIN or best[5] < GLYPH_MIN:
        return None
    rival = next((t for t in ranked if (t[3]['kind'], t[3].get('param')) != (best[3]['kind'], best[3].get('param')) and t[1] >= COLOUR_MIN and t[5] >= GLYPH_MIN), None)
    rival_score = rival[0] if rival else 0.0
    if best[0] - rival_score < RIVAL:
        return None
    return _from_entry(best[3], best[0], rival_score, best[2])


def firm(kind):
    """True for a stop that no option opens: neither a side mark nor a second icon may take its place (work order 114 round 3)."""
    return kind in KINDS_FIRM


def without_crest(reading):
    """Work order 114 round 3: a conversion whose crest was not read is the stop `convert_unread` (all recorded conversion defenders ban a colour in the first batch)."""
    return _plain_reading(dict(kind='convert_unread'), reading.score, reading.rival, reading.template)


def add_second_icon(frame, slot):
    """SLOT (the reading of the icon under the label) with the second icon added: its flags (merged), a mark `kind@slot2`, its greyed signs. A second icon of a
    stop kind makes the reading that kind (the first icon stays as a mark); a hard stop also takes the place of a time cut, which an option opens. An unknown first icon stays unknown.
    A conversion goes on only with the crest of its ban: with no second icon, or another one, it is `convert_unread`; a conversion as the SECOND icon has no place for a crest."""
    if slot.kind == 'unknown':
        return slot
    second = read_second(frame)
    if slot.kind == 'convert' and (second is None or second.kind != 'first_no'):
        slot = without_crest(slot)
    if second is None:
        return slot
    if second.kind == 'convert':
        second = without_crest(second)
    label = f'{second.kind}{":" + second.detail if second.detail else ""}@slot2'
    try:
        flags = merge_flags(list(slot.flags), Reading('slot2', '', second.flags))
    except Conflict as error:
        return Reading('unknown', '', (), slot.score, slot.rival, slot.template, why=f'{slot.label} and the second icon {label} cannot both hold: {error}')
    ignored = slot.ignored + second.ignored
    if slot.kind == 'none' or (second.kind in KINDS_STOP and slot.kind not in KINDS_STOP) or (firm(second.kind) and not firm(slot.kind)):
        marks = ([] if slot.kind == 'none' else [slot.label]) + list(slot.marks)
        return Reading(second.kind, second.detail, flags, second.score, second.rival, second.template, floor=second.floor,
                       why=(second.why + '; ' if second.why else '') + f'second icon (first: {slot.label})', marks=marks, ignored=ignored, dots=second.dots or slot.dots)
    return Reading(slot.kind, slot.detail, flags, slot.score, slot.rival, slot.template, floor=slot.floor, why=slot.why, marks=slot.marks + (label,),
                   confirm=slot.confirm, ignored=ignored, dots=slot.dots or second.dots)


def read_side(frame):
    """(marks, issue): the side marks at the left edge as Readings (kind combo_floor, flags --total-combos=N+, `marks` = ('combo_floor:N@side',)), and a
    text when the strip holds something that no template explains: a mark of another kind, a number that no template has, an effect over the strip.
    A quiet strip is ([], None)."""
    image = small(frame)
    sx0, sy0, sx1, sy1 = SIDE_AREA
    hp_all = high_pass(image)[sy0:sy1, sx0:sx1]
    found_marks, issue = [], None
    for ident, entry, tpl_hp, tpl in side_library():
        m = cv2.matchTemplate(hp_all, tpl_hp, cv2.TM_CCOEFF_NORMED)
        _, score, _, loc = cv2.minMaxLoc(m)
        if score < ACCEPT:
            continue
        h, w = tpl.shape[:2]
        piece = image[sy0 + loc[1]:sy0 + loc[1] + h, sx0 + loc[0]:sx0 + loc[0] + w]
        colour = hue_match(piece, tpl)
        if colour < COLOUR_MIN:
            issue = issue or f'the shape of the side mark {ident} but not its colours (colour score {colour:.2f})'
            continue
        found_marks.append((digit_of(piece, entry) if entry.get('digit_box') else 1.0, score, ident, entry, (sx0 + loc[0], sy0 + loc[1], w, h)))
    chosen = []
    if found_marks:
        best_digit = max(f[0] for f in found_marks)
        for digit, score, ident, entry, box in sorted(found_marks, key=lambda t: -t[0]):
            if entry.get('digit_box') and (digit < DIGIT_IOU[entry['family']] or digit < best_digit - DIGIT_MARGIN):
                continue
            if any(abs(box[0] - c[4][0]) < 12 and abs(box[1] - c[4][1]) < 12 for c in chosen):
                continue   # the same place: one mark, read once
            chosen.append((digit, score, ident, entry, box))
        if not chosen:
            issue = issue or f'a side mark ({found_marks[0][2]}) whose number no template has (digit overlap {best_digit:.2f})'
    out, quiet_mask = [], None
    gray = cv2.cvtColor(image, cv2.COLOR_BGR2GRAY).astype(np.float32)
    strength = np.abs(gray - cv2.GaussianBlur(gray, (0, 0), 2.5))
    qx0, qy0, qx1, qy1 = SIDE_QUIET
    strip = strength[qy0:qy1, qx0:qx1]
    keep = np.ones(strip.shape, bool)
    for digit, score, ident, entry, (bx, by, bw, bh) in chosen:
        r = _from_entry(entry, score, 0.0, ident)
        r.marks = (f'{r.kind}{":" + r.detail if r.detail else ""}@side',)
        out.append(r)
        keep[max(0, by - SIDE_PAD[2] - qy0):max(0, by + bh + SIDE_PAD[2] - qy0), max(0, bx - SIDE_PAD[0] - qx0):max(0, bx + bw + SIDE_PAD[1] - qx0)] = False
    rest = strip[keep]
    if issue is None and rest.size and (float(rest.mean()) > SIDE_QUIET_MEAN or float((rest > 25).mean()) > SIDE_QUIET_SHARE):
        issue = (f'the strip at the left edge is not quiet (structure {float(rest.mean()):.1f}, share {float((rest > 25).mean()):.3f}) '
                 'and no side mark of the library explains it')
    return out, issue


def read(frame):
    """Reading of the defender's skills on one battle frame (540x1170 or 1080x2340): the icon under the label (read_slot) and the side marks
    (read_side). A side mark adds its flags; an empty slot with a timed mark is that mark; a strip that holds something unexplained makes the wave
    `unknown` (an empty slot is `none` only with a quiet strip). Never raises for a picture that does not show an icon."""
    slot = read_slot(frame)
    if locate_cd(frame)[0] is None:
        return slot
    slot = add_second_icon(frame, slot)   # work order 86: the second icon of a defender with two skills
    # Review 80 round 1 (M1): a puzzle plate and an hourglass are stops of their own, but a side mark beside them is still read: `time_cut` goes on with
    # --time-cut-ms and must then keep the combo floor of the mark; an unexplained strip makes it `unknown` (a stop also with --time-cut-ms).
    marks, issue = read_side(frame)
    if issue:
        if slot.kind == 'unknown':
            slot.why += '; ' + issue
            return slot
        return Reading('unknown', '', (), slot.score, slot.rival, slot.template, why=f'{issue} (the icon is {slot.label})')
    if not marks:
        return slot
    if slot.kind == 'unknown':
        slot.why += f'; side mark {marks[0].marks[0]}'
        return slot
    timed = [m for m in marks if m.kind == 'time_cut']
    if timed:
        # Work order 80: the hourglass as a timed mark at the left edge (arena-1209: wave 2 of three battles, `1` turn left): the move time is cut for the turns left.
        # The kind is time_cut (a stop unless the run types --time-cut-ms); the flags of the icon under the label and of the other marks stay with it.
        # Review 80 round 2 (N1): the kind `time_cut` must not hide the kind of the icon under the label. Work order 114 round 3: EVERY firm stop (KINDS_FIRM) stays a stop of its own with its
        # own reason (before: a hand-written list, so the crossed swords, sticky and shock became a time cut that --time-cut-ms opened). start/end and lock are checked by turn.py on
        # the KIND, so beside an hourglass mark they are refused (`unknown`): a simple strict stop.
        if firm(slot.kind):
            sides = tuple(label for m in marks for label in m.marks)
            slot.marks += sides
            slot.why = (slot.why + '; ' if slot.why else '') + 'hourglass side mark: ' + sides[0]
            return slot
        if slot.kind in ('start_end', 'lock'):
            return Reading('unknown', '', (), slot.score, slot.rival, slot.template, why=f'the icon {slot.label} with an hourglass side mark (time cut): not played, read the picture')
        rest = [m for m in marks if m.kind != 'time_cut']
        try:
            flags = merge_flags(list(slot.flags), Reading('side', '', [f for m in rest for f in m.flags]))
        except Conflict as error:
            return Reading('unknown', '', (), slot.score, slot.rival, slot.template, why=f'{slot.label} and the side marks cannot both hold: {error}')
        labels = ([] if slot.kind in ('none', 'time_cut') else [slot.label]) + [label for m in marks for label in m.marks]
        return Reading('time_cut', '', flags, timed[0].score, timed[0].rival, timed[0].template, why=f'hourglass side mark {timed[0].marks[0]}: the move time is cut for the turns left', marks=labels, ignored=slot.ignored, dots=slot.dots)
    try:
        flags = merge_flags(list(slot.flags), Reading('side', '', [f for m in marks for f in m.flags]))
    except Conflict as error:
        return Reading('unknown', '', (), slot.score, slot.rival, slot.template, why=f'{slot.label} and the side mark {marks[0].marks[0]} cannot both hold: {error}')
    labels = tuple(label for m in marks for label in m.marks)
    if slot.kind == 'none':
        first = marks[0]    # an empty slot with a timed mark: the mark is the skill
        return Reading(first.kind, first.detail, flags, first.score, first.rival, first.template, floor=first.floor, why=f'side mark {labels[0]}; slot: {slot.why}', ignored=first.ignored, dots=first.dots)
    return Reading(slot.kind, slot.detail, flags, slot.score, slot.rival, slot.template, floor=slot.floor, why=slot.why, marks=slot.marks + labels, ignored=slot.ignored, dots=slot.dots)


# ---- merging with the flags of a plan -----------------------------------------------------------------------------------------------
class Conflict(Exception):
    pass


def _letters(value):
    return [c for c in value.split(',') if c]


def merge_flags(plan_flags, reading):
    """The flags of a wave: the plan's flags plus what the icon asks for. A flag the plan already names is combined (colours: the union;
    a combo floor: the higher floor). Raises Conflict when the two cannot both hold: an exact count against a floor above it, a colour
    that has to be in the first batch and not in it, a `max` target the icon's floor is not sure of."""
    out = list(plan_flags)
    names = {f.partition('=')[0]: i for i, f in enumerate(out)}
    if any(f.startswith('--first-combos=') for f in reading.flags) and any(f.partition('=')[0] in ('--first-runes', '--first-attr-combos') for f in out):
        raise Conflict('first-runes or first-attr-combos of the plan and the combo count of the defender icon: two targets of the first batch')
    for flag in reading.flags:
        name, _, value = flag.partition('=')
        if name == '--total-combos' and '--first-combos' in names:
            have = out[names['--first-combos']].partition('=')[2]
            if have == 'max':
                raise Conflict(f'first-combos=max of the plan does not promise the {value} of the defender icon (and the solver takes no total count with it)')
            if int(have.rstrip('+')) >= int(value.rstrip('+')):
                continue   # a first batch with that many combos has them in all batches
        if name not in names:
            out.append(flag)
            names[name] = len(out) - 1
            continue
        mine = out[names[name]].partition('=')[2]
        if name in ('--first-wave-have', '--first-wave-no', '--clear-all'):
            out[names[name]] = f'{name}=' + ','.join(sorted(set(_letters(mine)) | set(_letters(value))))
        elif name == '--total-combos':
            if mine == 'max' or value == 'max':
                raise Conflict(f'total-combos={mine} of the plan and {value} of the defender icon: max does not promise the floor')
            out[names[name]] = f'{name}={max(int(mine.rstrip("+")), int(value.rstrip("+")))}+'
        elif name == '--first-combos':
            floor, exact = (int(value.rstrip('+')), not value.endswith('+'))
            have = mine
            if have == 'max':
                raise Conflict(f'first-combos=max of the plan does not promise the {value} of the defender icon')
            have_n, have_exact = int(have.rstrip('+')), not have.endswith('+')
            if have_exact and exact and have_n != floor:
                raise Conflict(f'first-combos={have} of the plan and {value} of the defender icon differ')
            if have_exact and have_n < floor:
                raise Conflict(f'first-combos={have} of the plan is below the floor {value} of the defender icon')
            if exact and not have_exact and have_n > floor:
                raise Conflict(f'first-combos={have} of the plan is above the exact {value} of the defender icon')
            if exact:
                out[names[name]] = f'{name}={value}'
            elif not have_exact:
                out[names[name]] = f'{name}={max(have_n, floor)}+'
        else:
            raise Conflict(f'{name} of the plan and of the defender icon')
    have = set()
    no = set()
    for f in out:
        if f.startswith('--first-wave-have='):
            have |= set(_letters(f.partition('=')[2]))
        if f.startswith('--first-wave-no='):
            no |= set(_letters(f.partition('=')[2]))
        if f.startswith('--clear-all='):
            have |= set(_letters(f.partition('=')[2]))
    if have & no:
        raise Conflict('a colour has to be in the first batch and is not allowed in it: ' + ','.join(sorted(have & no)))
    return out
