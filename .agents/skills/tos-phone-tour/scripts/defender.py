"""The skill icon of the arena defender (work order 72). Reads only; no device, no input.

An arena defender is not known before the battle, so a plan cannot name its shield. The game shows the defender's skills as a
small icon column under the `CD n` label of the enemy (a plate with a symbol, a shield with coloured dots, a ring with a number,
the marker `>=5 COM`). This module reads that icon from one battle frame and names its KIND:

  none            no skill icon (a clean backdrop), or an icon that the user said is no shield (gold cross, orange orb)
  combo_floor N   `>=N COM`: at least N combos in the first batch                  -> --first-combos=N+
  combo_exact N   a ring with the number N: exactly N combos in the first batch    -> --first-combos=N
  colour_shield   a shield with the dots of two colours (purple + orange = Dark + Light) -> --first-wave-have=d,l
  five_colour     a shield with three or four dots (the live operator played all five colours) -> --first-wave-have=w,f,g,l,d
  clear_all       a plate with a flame or a water swirl: clear every rune of that colour in the first batch -> --clear-all=f / w
  first_no        a round crest of one colour: no rune of that colour in the first batch  -> --first-wave-no=g / f
  lock            a sword and a leaf: runes are locked (turn.py reads the lock glow on the board itself) -> no flag
  puzzle          a plate with a shape (the first batch must fill a shape)          -> stop
  start_end       a whirl: start and end cell                                        -> stop
  time_cut        an hourglass with a red arrow: a shorter move time                -> stop (only turn.py --time-cut-ms N goes on)
  unknown         anything else, an icon that is covered by an effect or a number, a look-alike, no CD label -> stop

The reading is TEMPLATE based. The templates are cut from recorded frames (fixtures/defender/, built by defender_eval.py) and every
kind is labelled with what the live operator did on that wave. A frame is compared with each template after a high pass filter
(the backdrop and the glow behind a translucent icon are low frequency), with a shift of a few pixels. A kind is accepted only when the
best template scores high, no template of another kind comes close, and, for the marker `>=N COM`, the digit is a known digit.
`none` needs positive evidence too: no template scores, and the slot is a quiet backdrop (little structure, not washed out). An icon
that is half hidden by an effect, a look-alike with other colours and a never seen icon are `unknown`, never `none`.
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
GLYPH_MIN = 0.80            # shields and clear-all plates: this share of the glyph pixels of EVERY part of the template's glyph (each dot, the flame, each part of the swirl) must have the same vivid hue in the frame (review 72 H1, H2); recorded: the same icon on another backdrop 0.9 to 1.0, one dot or the symbol changed 0.0 to 0.6
DIGIT_MIN = 0.70             # the number of `>=N COM` / of the ring must match the template's digit (recorded: the same digit on other backdrops 0.73 to 1.0)

KINDS_STOP = ('puzzle', 'start_end', 'time_cut', 'unknown')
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


def crop(frame, x, pad):
    """The slot window of a 540x1170 frame with PAD pixels of context on every side (replicated at the frame edge)."""
    top, left = SLOT_TOP - pad, x + SLOT_LEFT - pad
    h, w = SLOT_H + 2 * pad, SLOT_W + 2 * pad
    padded = cv2.copyMakeBorder(frame, 0, 0, 40, 40, cv2.BORDER_REPLICATE)
    return padded[top:top + h, left + 40:left + 40 + w]


def window(frame, x):
    """The hit window of a template: MARGIN context for the filter, cut to the slot afterwards."""
    return crop(small(frame), x, MARGIN)


# ---- the library -------------------------------------------------------------------------------------------------------------------
_LIBRARY = None


def library():
    """[(id, entry dict, filtered template, plain template)] from fixtures/defender/library.json."""
    global _LIBRARY
    if _LIBRARY is None:
        data = json.loads((FIXTURES / 'library.json').read_text(encoding='utf-8'))
        out = []
        for entry in data['entries']:
            image = cv2.imread(str(FIXTURES / entry['file']), cv2.IMREAD_COLOR)
            hp = high_pass(image)[MARGIN:-MARGIN, MARGIN:-MARGIN]
            plain = image[MARGIN:-MARGIN, MARGIN:-MARGIN]
            if entry.get('glyph_box'):
                entry = dict(entry, glyph_mask=glyph_mask(plain, entry['glyph_box']))
            out.append((entry['id'], entry, hp, plain))
        _LIBRARY = out
    return _LIBRARY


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


def hue_match(found, tpl):
    """Share of the saturated, bright pixels of TPL (the dots of a shield, the flame, the digit of a ring) whose hue in FOUND is the same (+-12 of
    180, round the circle). The high pass filter sees the shape and hardly the colour: a shield with other dots has the same shape. 1.0 when the
    template has too few such pixels (a grey plate) for the colour to mean anything."""
    t, f = cv2.cvtColor(tpl, cv2.COLOR_BGR2HSV), cv2.cvtColor(found, cv2.COLOR_BGR2HSV)
    mask = (t[..., 1] > 120) & (t[..., 2] > 90)
    if int(mask.sum()) < 12:
        return 1.0
    d = np.abs(t[..., 0].astype(int) - f[..., 0].astype(int))
    return float((np.minimum(d, 180 - d)[mask] <= 12).mean())


def scores(frame, x):
    """[(score, colour score, id, entry, digit score, glyph score)] of every template at the slot (best over a shift of +-SHIFT px), best first.
    The colour score (hue_match) is the share of the template's saturated pixels that have the same hue at the place of the best match. The digit score is the filtered correlation of
    the digit box alone (templates with a `digit_box`: `>=N COM`, the ring with a number): another digit is another kind, and the rest of the
    icon is the same for every N. 1.0 when the template has no digit."""
    wide = crop(small(frame), x, MARGIN + SHIFT)
    hp = high_pass(wide)[MARGIN:-MARGIN, MARGIN:-MARGIN]      # SHIFT px of slack around the slot
    plain = wide[MARGIN:-MARGIN, MARGIN:-MARGIN]
    out = []
    for ident, entry, tpl_hp, tpl in library():
        m = cv2.matchTemplate(hp, tpl_hp, cv2.TM_CCOEFF_NORMED)
        _, best, _, loc = cv2.minMaxLoc(m)
        h, w = tpl.shape[:2]
        found = plain[loc[1]:loc[1] + h, loc[0]:loc[0] + w]
        colour = hue_match(found, tpl) if found.shape == tpl.shape else -1.0
        glyph = glyph_match(found, tpl, entry['glyph_mask'], entry['glyph_box']) if 'glyph_mask' in entry and found.shape == tpl.shape else 1.0
        digit = 1.0
        box = entry.get('digit_box')
        if box:
            x0, y0, x1, y1 = box
            piece = tpl_hp[y0:y1, x0:x1]
            area = hp[max(0, loc[1] + y0 - 2):loc[1] + y1 + 2, max(0, loc[0] + x0 - 2):loc[0] + x1 + 2]
            digit = float(cv2.matchTemplate(area, piece, cv2.TM_CCOEFF_NORMED).max()) if area.shape[0] >= piece.shape[0] and area.shape[1] >= piece.shape[1] else -1.0
        out.append((float(best), colour, ident, entry, digit, glyph))
    out.sort(key=lambda t: -t[0])
    return out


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
    STOP true when turn.py must stop (`plan_handoff:defender_skill:KIND`); SCORE/RIVAL/TEMPLATE for the log."""

    def __init__(self, kind, detail='', flags=(), score=0.0, rival=0.0, template=None, floor=None, why=''):
        self.kind, self.detail, self.flags, self.score, self.rival, self.template, self.floor, self.why = (
            kind, detail, tuple(flags), score, rival, template, floor, why)

    @property
    def stop(self):
        return self.kind in KINDS_STOP

    @property
    def label(self):
        """The text of `defender=` in the STATUS line: no spaces, no `=`."""
        return (self.kind if not self.detail else f'{self.kind}:{self.detail}').replace(' ', '-')

    def line(self):
        extra = f' flags: {" ".join(self.flags)}' if self.flags else ' flags: none'
        return f'DEFENDER {self.label} (score {self.score:.2f}, next kind {self.rival:.2f}{", template " + self.template if self.template else ""}){extra}' + (f' [{self.why}]' if self.why else '')

    def as_dict(self):
        return dict(kind=self.kind, detail=self.detail, flags=list(self.flags), stop=self.stop, score=round(self.score, 3),
                    rival=round(self.rival, 3), template=self.template, why=self.why)


def _from_entry(entry, score, rival, ident):
    kind = entry['kind']
    param = entry.get('param', '')
    if kind == 'combo_floor':
        return Reading(kind, str(param), [f'--first-combos={param}+'], score, rival, ident, floor=int(param))
    if kind == 'combo_exact':
        return Reading(kind, str(param), [f'--first-combos={param}'], score, rival, ident, floor=int(param))
    if kind in ('colour_shield', 'first_no', 'clear_all'):
        flag = dict(colour_shield='--first-wave-have', first_no='--first-wave-no', clear_all='--clear-all')[kind]
        return Reading(kind, param, [f'{flag}={param}'], score, rival, ident)
    if kind == 'five_colour':
        return Reading(kind, '', [f'--first-wave-have={ALL_COLOURS}'], score, rival, ident)
    if kind == 'none':
        return Reading('none', '', (), score, rival, ident, why=entry.get('note', ''))
    if kind == 'lock':
        return Reading(kind, param, (), score, rival, ident, why='runes are locked: the lock glow on the board is read by turn.py (mark_info)')
    return Reading(kind, '', (), score, rival, ident, why=entry.get('param', ''))


def label_of(record):
    """The `defender=` text of a reading that `as_dict` made (the one the loop used, kept in turns.jsonl), or None."""
    if not record:
        return None
    return (record['kind'] if not record.get('detail') else f"{record['kind']}:{record['detail']}").replace(' ', '-')


def read(frame):
    """Reading of the defender icon on one battle frame (540x1170 or 1080x2340). Never raises for a picture that does not show an icon."""
    x, cd = locate_cd(frame)
    if x is None:
        return Reading('unknown', '', (), cd, 0.0, why='no single CD label' if cd < CD_MIN else 'two CD labels')
    ranked = scores(frame, x)
    best = ranked[0]
    rival = next((t for t in ranked if (t[3]['kind'], t[3].get('param')) != (best[3]['kind'], best[3].get('param'))), None)
    rival_score = rival[0] if rival else 0.0
    if best[0] >= ACCEPT:
        if best[0] - rival_score < RIVAL:
            return Reading('unknown', '', (), best[0], rival_score, best[2], why=f'{best[2]} and {rival[2]} are too close')
        if best[1] < COLOUR_MIN:
            return Reading('unknown', '', (), best[0], rival_score, best[2], why=f'the shape of {best[2]} but not its colours (colour score {best[1]:.2f})')
        if best[5] < GLYPH_MIN:
            return Reading('unknown', '', (), best[0], rival_score, best[2], why=f'the frame and the shape of {best[2]} but not its glyph (dots, flame or swirl): glyph score {best[5]:.2f}')
        if best[4] < DIGIT_MIN:
            return Reading('unknown', '', (), best[0], rival_score, best[2], why=f'the marker of {best[2]} but not its number (digit score {best[4]:.2f}): a number that no template has')
        return _from_entry(best[3], best[0], rival_score, best[2])
    ratio, structure, washed, warm = quiet(frame, x)
    if best[0] < NONE_MAX and ratio <= QUIET_RATIO and structure <= QUIET_MEAN and washed < WASHED and warm >= WARM_MIN:
        return Reading('none', '', (), best[0], rival_score, why='clean backdrop')
    why = f'best {best[2]} {best[0]:.2f} (below {ACCEPT}), structure {structure:.1f}' + (', washed out' if washed >= WASHED else '') + (f', not backdrop colours ({warm:.2f})' if warm < WARM_MIN else '')
    return Reading('unknown', '', (), best[0], rival_score, best[2], why=why)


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
        if name not in names:
            out.append(flag)
            names[name] = len(out) - 1
            continue
        mine = out[names[name]].partition('=')[2]
        if name in ('--first-wave-have', '--first-wave-no', '--clear-all'):
            out[names[name]] = f'{name}=' + ','.join(sorted(set(_letters(mine)) | set(_letters(value))))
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
