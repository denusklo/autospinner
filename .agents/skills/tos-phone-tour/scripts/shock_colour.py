"""Shocked runes over a capture series: is a cell shocked, and what colour is under the shock (work orders 96 and 101, issue #64). No device access.

A shocked rune flickers: lightning arcs around it and a white wash over the gem that comes and goes with the pulse. One capture hides the colour (on the free-stage series the white
wash covered 0.5 to 0.9 of the body in almost every capture). Give 4 to 8 full-size captures of the SAME, still board (6 to 8 are asked for; 540x1170 `.raw`/`.png` or a 1080x2340 `.png`;
four equal captures or the same file twice are refused):

    python shock_colour.py COL,ROW CAPTURE CAPTURE ...          one line:  SHOCK_COLOUR c,r captures=8 symbol=Water ... colour=Water stability=0.88 | no_answer: reason
    python shock_colour.py --look CAPTURE CAPTURE ...           one line per cell that is shocked or may be:  SHOCK_LOOK c,r state=shocked hits=8/8 pulse=58.2 [colour=...]

TIME BASE (review 101, from the file times): the recordings of free-1218 and pot-1217 are 1.40 to 1.55 s apart (a png capture of about 1.2 s plus the `sleep 0.25` of the recording script;
LABELS.md says "0.25 s apart", that is the pause only). Spacings are quoted from `shock_eval.py --spacing`, which reads the file times. The reviewer's own check on screen recordings
(true time stamps) covers 0.25 to 1.45 s.

WHAT THE SERIES SHOWS (work order 101, measured on free-1218 and pot-1217, see REPORT.md):
  * LIGHTNING (marks.halo_scores): the blue arcs in the corners of the cell. A cell is SHOCKED (proven; the tool may name it itself) only when the lightning shows on at least half of the
    captures and at least two AND the cell has evidence of its own: a white-test hit on one capture or a body that pulses (PULSE_BODY). Lightning alone names nothing (the rule of review 96:
    a glass Water between shocked Lights shows lightning on 2 of 4 captures, white 0, pulse 3.1). A cell with lightning only is MAYBE.
  * PULSE: the gem changes between the captures (mean of max minus min over the body): shocked 29.5 to 79.7 on the free-stage series, 15.3 to 19.8 on the real arena Light (review 101);
    a plain cell 0 to 8, a GO/END/buoy mark 18 to 65. A cell that shows lightning on one capture, or a white-test hit, or a pulse of 20 or more is MAYBE shocked: the caller must not touch it
    (a shocked rune that is read as plain is the dangerous mistake; a plain rune read as "maybe" only costs a stop). The pulse is no safe floor for a cell that both other tests miss.
  * ONE capture: the white test (marks.find_shocked) proves a cell (recall by colour on the free-stage captures: see REPORT.md); the lightning alone gives only MAYBE; the colour is read from
    one capture only rarely (see `colour_of_one`) and is not used.

THE COLOUR (read_series): the white wash and the lightning only ADD light, so the per-channel MINIMUM of the cell over the series is what the rune shows in its darkest phase of
every pixel: the gem in its own colour with its symbol (a contact sheet of the 26 labelled cells shows blue Water, red Fire, green Wood, gold Light, purple Dark, pink Heart). Then:
  1. the SYMBOL of the minimum image (symbol_runes: the edge map of the middle of the cell against the labelled cells) must be CONFIDENT (similarity 0.6, margin 0.25; Heart: 0.8 and 0.5,
     because a shocked Dark was read as a confident Heart on recordings: review 101);
  2. the COLOUR of the outer ring of the gem (radius 26 to 35, badge corner left out; median hue and saturation) must lie in the box of that colour AND IN NO OTHER BOX (BOX): the symbol alone
     is not enough (Dark and Heart, Fire and Heart have close symbols), the hue alone is not enough (the shocked Fire and Heart shift towards pink, the old hue bands read Heart as Dark).
     Between the Dark ring range (138 to 149 on plain Dark, lossless captures) and Heart there is a GUARD BAND (hue 150 to 154): no answer. Where boxes overlap (a glowing Dark, Heart against
     Fire) there is no answer;
  3. no capture of the series has a CONFIDENT symbol that names another colour; and
  4. the answer must survive leaving any one capture out: the minimum image of the other captures is read the same way; none may name another colour and at least 0.6 of them (the
     STABILITY printed, and `confidence` in the result: it is a stability number, not independent evidence, because the images share all captures but one) must name the same colour.
  Anything else is NO ANSWER (the operator or the commander reads the cell). A wrong colour is worse than none. Fewer than 4 captures: no answer (on 2 or 3 captures a shocked Dark read
  Heart); more than 8: no answer.
  THE COLOUR IS THE ONLY SOURCE on a path without the enemy text (`spin.sh --shocked-series` without `--dissolve-later`): compare it with the skill colour by eye before the first live use.
"""
import itertools
import math
import sys
from pathlib import Path

import cv2
import numpy as np

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))
import marks

MIN_CAPTURES = 4
MAX_CAPTURES = 8
SYMBOL_SIM = 0.6          # symbol_runes.SIM_MIN / MARGIN_MIN: the reading counts only when confident
SYMBOL_MARGIN = 0.25
SYMBOL_STRICT = {'Heart': (0.8, 0.5)}   # review 101: a shocked Dark read as a confident Heart (similarity 0.61 to 0.66, margin 0.27 to 0.38); the shocked Heart sample reads 0.92 / 0.68
RING_PIXELS = 300         # at least this many saturated pixels in the ring
LOO_SHARE = 0.6           # leave-one-out stability needed
PULSE_MAYBE = 20.0        # mean grey change over the body: plain 0 to 8 (marks: GO, END, buoy 18 to 65); a cell with this pulse may be shocked (a stop), it is not named
PULSE_BODY = 12.0         # evidence of its own for a cell that the tool names: a body that pulses (the real arena Light 15.3 to 19.8, the false glass Water 3.1, plain cells 0 to 8 and one neighbour at 12.3)
BODY_RADIUS = 34
_YY, _XX = np.mgrid[:90, :90]
_R = np.hypot(_YY - 45, _XX - 45)
_BADGE = np.hypot(_YY - 22, _XX - 68) <= 26
_RING = (_R >= 26) & (_R < 35) & ~_BADGE
_BODY = _R <= BODY_RADIUS
# Colour boxes of the OUTER RING of the minimum image: ([hue ranges 0..179], saturation low, saturation high). Measured on the shocked cells (ring median hue, saturation):
# Water 98-102 / 128-148, Fire 160-174 / 181-199, Wood 70-80 / 189-225, Light 176-11 / 106-136, Dark 138-144 / 126-220, Heart 151 / 147 (ONE cell, the only Heart sample).
# Review 101: the ring of plain Dark runes reaches hue 149 on lossless captures and a shocked Dark of a screen recording read 146 (the recording shifts hue by 1 to 3): the Heart box
# fitted at 146 between two samples read a shocked Dark as Heart. Now: Dark ends at 149, Heart starts at 155, hue 150 to 154 is a GUARD BAND (no answer), and Heart needs a saturation
# under 150 (Fire starts at 150), so a Heart answer needs ring AND symbol (0.8 / 0.5) clear of Dark and Fire. A reading must lie in EXACTLY ONE box (the box of the symbol's colour).
BOX = {
    'Fire': ([(155, 179), (0, 12)], 150, 255),
    'Heart': ([(155, 172)], 100, 149),
    'Dark': ([(125, 149)], 120, 255),
    'Light': ([(165, 179), (0, 32)], 0, 160),
    'Water': ([(88, 115)], 0, 175),
    'Wood': ([(55, 95)], 150, 255),
}


def load(path):
    """A capture as a 540x1170 BGR frame (a .raw is RGB 540x1170 like the gate references)."""
    path = Path(path)
    if path.suffix.lower() == '.raw':
        return cv2.cvtColor(np.frombuffer(path.read_bytes(), np.uint8).reshape(1170, 540, 3), cv2.COLOR_RGB2BGR)
    image = cv2.imread(str(path))
    if image is None:
        raise ValueError(f'cannot read {path}')
    return cv2.resize(image, (540, 1170), interpolation=cv2.INTER_AREA) if image.shape[:2] == (2340, 1080) else image


def cell_image(frame, cell):
    return marks.cell_of(marks.board(frame), cell[0], cell[1])


def composite(frames, cell):
    """The per-channel minimum of the cell over the captures: the gem in its darkest phase of every pixel (90x90 BGR)."""
    return np.stack([cell_image(f, cell) for f in frames]).min(axis=0)


def ring_colour(image):
    """(median hue, median saturation, pixels) of the saturated pixels in the outer ring of the gem, or None when there are too few (the hue median is taken around 90 so that red does not wrap)."""
    hsv = cv2.cvtColor(image, cv2.COLOR_BGR2HSV).astype(int)
    h, s, v = hsv[..., 0], hsv[..., 1], hsv[..., 2]
    mask = _RING & (s >= 60) & (v >= 100)
    count = int(mask.sum())
    if count < RING_PIXELS:
        return None
    return float((np.median((h[mask] + 90) % 180) - 90) % 180), float(np.median(s[mask])), count


def in_box(name, hue, sat):
    ranges, low, high = BOX[name]
    return any(a <= hue <= b for a, b in ranges) and low <= sat <= high


def boxes_of(hue, sat):
    """The colours whose box holds the ring colour (more than one = the boxes overlap there: no answer)."""
    return sorted(name for name in BOX if in_box(name, hue, sat))


def _symbol(image):
    """(colour name or None, similarity, margin) of a 90x90 cell by its symbol; the name only when confident."""
    import symbol_runes
    letter, sim, margin, _ = symbol_runes.classify_patch(image)
    name = symbol_runes.LETTER_NAME.get(letter)
    need_sim, need_margin = SYMBOL_STRICT.get(name, (SYMBOL_SIM, SYMBOL_MARGIN))
    if name and sim >= need_sim and margin >= need_margin:
        return name, round(float(sim), 2), round(float(margin), 2)
    return None, round(float(sim), 2), round(float(margin), 2)


def read_minimum(frames, cell):
    """(colour name or None, detail) of ONE minimum image (steps 1 and 2 of the module text)."""
    image = composite(frames, cell)
    name, sim, margin = _symbol(image)
    ring = ring_colour(image)
    detail = {'symbol': name, 'similarity': sim, 'margin': margin, 'ring': None if ring is None else [round(ring[0], 1), round(ring[1], 1), ring[2]]}
    if name is None:
        detail['why'] = f'the symbol of the minimum image is not confident (similarity {sim}, margin {margin}; {SYMBOL_SIM} and {SYMBOL_MARGIN} needed)'
        return None, detail
    if ring is None:
        detail['why'] = 'too few coloured pixels in the ring of the gem'
        return None, detail
    boxes = boxes_of(ring[0], ring[1])
    if boxes != [name]:
        detail['why'] = (f'the symbol names {name} but the ring (hue {ring[0]:.0f}, saturation {ring[1]:.0f}) is not {name} coloured' if name not in boxes
                         else f'the symbol names {name} but the ring (hue {ring[0]:.0f}, saturation {ring[1]:.0f}) is also in the box of {" and ".join(b for b in boxes if b != name)}')
        return None, detail
    return name, detail


def colour_of_one(frame, cell):
    """What ONE capture says about the colour (the same two steps on the minimum image of one frame). It answers rarely (REPORT.md: 14 of 200 readings of shocked cells, all right) because
    the wash hides the symbol; the reader still refuses fewer than 4 captures (on 2 or 3 captures a shocked Dark read Heart). Only for the table of what one frame can decide."""
    return read_minimum([frame], cell)[0]


def check_series(frames):
    """'' when FRAMES are a usable series, else the reason: 4 to 8 captures, no two of them byte-for-byte equal (the same file twice, or four copies of one frame, would let one capture
    prove a cell by lightning: review 101)."""
    if len(frames) > MAX_CAPTURES:
        return f'{len(frames)} captures: at most {MAX_CAPTURES} (a series is 6 to 8 captures)'
    if len(frames) < MIN_CAPTURES:
        return f'{len(frames)} captures: at least {MIN_CAPTURES} are needed (6 to 8 are asked for)'
    for i, j in itertools.combinations(range(len(frames)), 2):
        if frames[i].shape == frames[j].shape and np.array_equal(frames[i], frames[j]):
            return f'captures {i + 1} and {j + 1} are equal: a series is captures taken one after the other, not the same capture twice'
    return ''


def read_series(frames, cell):
    """The colour of CELL over the captures: {'cell', 'colour' (name or None), 'confidence' = 'stability' (0 when none: the leave-one-out share, a stability number), 'captures', 'reason', 'symbol', 'similarity', 'margin', 'ring', 'loo'}."""
    out = {'cell': list(cell), 'captures': len(frames), 'colour': None, 'confidence': 0.0, 'stability': 0.0, 'reason': '', 'symbol': None, 'similarity': 0.0, 'margin': 0.0, 'ring': None, 'loo': None}
    out['reason'] = check_series(frames)
    if out['reason']:
        return out
    colour, detail = read_minimum(frames, cell)
    out.update({k: detail[k] for k in ('symbol', 'similarity', 'margin', 'ring')})
    if colour is None:
        out['reason'] = detail['why']
        return out
    other = sorted({n for n in (_symbol(cell_image(f, cell))[0] for f in frames) if n and n != colour})
    if other:
        out['reason'] = f'a capture has a confident symbol that names {other[0]}: it disagrees with {colour}'
        return out
    same, names = 0, []
    for i in range(len(frames)):
        n, _ = read_minimum([f for j, f in enumerate(frames) if j != i], cell)
        names.append(n)
        same += n == colour
    out['loo'] = names
    contradicting = sorted({n for n in names if n and n != colour})
    if contradicting:
        out['reason'] = f'with one capture left out the series reads {contradicting[0]}, not {colour}'
        return out
    out['confidence'] = out['stability'] = round(same / len(frames), 2)
    if out['confidence'] < LOO_SHARE:
        out['reason'] = f'{colour} survives leaving one capture out in {same} of {len(frames)} cases ({LOO_SHARE} needed)'
        return out
    out['colour'] = colour
    return out


# ------------------------------------------------------------------------------------------------ is the cell shocked?
def pulse_scores(frames):
    """{(x, y): mean over the body of (max - min of the grey value over the captures)} of the 30 cells."""
    grey = np.stack([cv2.cvtColor(marks.board(f), cv2.COLOR_BGR2GRAY).astype(np.float32) for f in frames])
    spread = grey.max(axis=0) - grey.min(axis=0)
    return {(x, y): float(spread[90 * y:90 * y + 90, 90 * x:90 * x + 90][_BODY].mean()) for y in range(5) for x in range(6)}


def lightning_hits(frames, cells):
    """{cell: captures with the lightning of a shocked rune (marks.halo_cells: arcs in the corners)}; the white test is NOT counted here (marks.shocked_series counts both)."""
    hits = {c: 0 for c in cells}
    for frame in frames:
        for c in marks.halo_cells(frame):
            if c in hits:
                hits[c] += 1
    return hits


def look_series(frames, cells=None):
    """{cell: {'state': 'shocked' | 'maybe' | 'plain', 'hits': captures with lightning, 'captures': n, 'white': captures that pass the white test, 'pulse': float}} for CELLS (default: all 30).
    shocked = LIGHTNING on at least half of the captures and at least two, AND evidence of the cell's own: a white-test hit on one capture or a pulse of PULSE_BODY or more (lightning alone
    names nothing: review 96, and review 101 where a glass Water between shocked Lights was proven by lightning on 2 of 4 captures, white 0, pulse 3.1);
    maybe = any lightning, any white-test hit, or a pulse of PULSE_MAYBE or more; else plain. A 'maybe' cell is not proven and not cleared: the caller stops (a touch on a shocked rune
    ends the move). FRAMES must be a series (check_series: 4 to 8 captures, no two equal): a ValueError otherwise."""
    reason = check_series(frames)
    if reason:
        raise ValueError(reason)
    cells = list(cells) if cells is not None else [(x, y) for y in range(5) for x in range(6)]
    lit = lightning_hits(frames, cells)
    white = {c: 0 for c in cells}
    for frame in frames:
        for c in marks.find_shocked(frame):
            if c in white:
                white[c] += 1
    pulse = pulse_scores(frames)
    need = max(2, math.ceil(len(frames) / 2))
    out = {}
    for c in cells:
        own = white[c] >= 1 or pulse[c] >= PULSE_BODY
        state = 'shocked' if lit[c] >= need and own else 'maybe' if lit[c] or white[c] or pulse[c] >= PULSE_MAYBE else 'plain'
        out[c] = {'state': state, 'hits': lit[c], 'captures': len(frames), 'white': white[c], 'pulse': round(pulse[c], 1)}
    return out


def look_frame(frame):
    """What ONE capture can say: {cell: 'shocked'} for the white test (marks.find_shocked), {cell: 'maybe'} for a lightning-only cell. A cell that is not in the result is NOT cleared: a pulse can
    hide both. One frame never gives the colour."""
    out = {c: 'maybe' for c in marks.halo_cells(frame)}
    out.update({c: 'shocked' for c in marks.find_shocked(frame)})
    return out


def read_all(frames):
    """[(cell, look, reading or None)] of the cells that are shocked or maybe shocked; the colour is read for the shocked ones only."""
    out = []
    for cell, look in look_series(frames).items():
        if look['state'] != 'plain':
            out.append((cell, look, read_series(frames, cell) if look['state'] == 'shocked' else None))
    return out


def main(argv):
    if len(argv) < 2 or argv[0] in ('-h', '--help'):
        print(__doc__)
        return 0 if argv and argv[0] in ('-h', '--help') else 2
    if argv[0] == '--look':
        frames = [load(p) for p in argv[1:]]
        if len(frames) < MIN_CAPTURES or len(frames) > MAX_CAPTURES:
            print(f'SHOCK_LOOK no_answer: {len(frames)} captures, {MIN_CAPTURES} to {MAX_CAPTURES} are needed', file=sys.stderr)
            return 2
        shown = 0
        for (x, y), look, reading in sorted(read_all(frames), key=lambda t: (t[0][1], t[0][0])):
            shown += 1
            tail = ''
            if reading is not None:
                tail = f" colour={reading['colour']} stability={reading['stability']}" if reading['colour'] else f" colour=no_answer ({reading['reason']})"
            print(f"SHOCK_LOOK {x},{y} state={look['state']} hits={look['hits']}/{look['captures']} white={look['white']} pulse={look['pulse']}{tail}")
        if not shown:
            print('SHOCK_LOOK none: no cell is shocked or may be (the series is not proof for a cell that the pulse hid in every capture: look at it)')
        return 0
    if len(argv) < 3:
        print(__doc__)
        return 2
    try:
        col, row = (int(t) for t in argv[0].split(','))
        if not (0 <= col <= 5 and 0 <= row <= 4):
            raise ValueError
    except ValueError:
        print('The cell is COL,ROW from 0,0 to 5,4.', file=sys.stderr)
        return 2
    result = read_series([load(p) for p in argv[1:]], (col, row))
    head = f"SHOCK_COLOUR {col},{row} captures={result['captures']} symbol={result['symbol']} similarity={result['similarity']} margin={result['margin']} ring={result['ring']}"
    if result['colour']:
        print(f"{head} colour={result['colour']} stability={result['stability']}")
        return 0
    print(f"{head} no_answer: {result['reason']}")
    return 1


if __name__ == '__main__':
    sys.exit(main(sys.argv[1:]))
