"""The colour under a shock, from a series of captures (work order 96, item 1, issue #64). No device access.

A shocked rune flickers: lightning arcs around it and a white wash over the gem that comes and goes with the pulse. One capture shows the colour of the rune only now and then; the
colour is there BETWEEN the pulses. Give 6 to 8 full-size captures of the board, 0.25 s apart (540x1170 `.raw`/`.png` or a 1080x2340 `.png`), and the cell:

    python shock_colour.py COL,ROW CAPTURE CAPTURE ...          prints one line:  SHOCK_COLOUR c,r colour=Wood confidence=0.67 usable=6 votes={'Wood': 4} ... | no_answer: reason

How it reads (per capture, then over the series):
  * a capture counts only when the gem is not washed out: the white share of the body (radius 34, S < 60, V >= 215) is under 0.5, and at least 100 pixels of the body are saturated
    and not over-bright (S >= 90, 90 <= V <= 235). The pulse capture is dropped, not guessed.
  * a counting capture votes the colour band of the 25th percentile of the hue of those pixels (the blue light of the lightning pulls the hue towards blue; the low quarter is the
    least pulled). A hue within 3 of a band edge does not vote (it still counts as usable, so it lowers the confidence).
  * the Water band does not vote (the blue of the lightning is in it: a shocked Dark or Fire voted Water on the free-stage series); the answer is a colour with at least 3 votes, at least 0.6 of
    the usable captures, no other colour with 2 votes or more, one capture whose confident SYMBOL names the same colour and none whose confident symbol names another (review 96 round 1); at
    most 8 captures. Anything else is NO ANSWER and the commander or the
    operator reads the cell. The confidence printed is votes / usable captures.
Measured on the recorded series of 2026-12-17 (pot-1217, true colours from the typed boards): shocked Wood, 6 captures: Wood, confidence 0.67 (4 usable captures vote Wood,
2 sit on the Wood/Water edge); shocked Light (2 cells, 14 captures) and shocked Heart (14 captures): NO ANSWER (the white wash covers every capture: 0.7 to 0.9 of the body; the colour
that the saturated edge pixels show there is the violet of the lightning, never the rune). Colours without a sample: Water, Fire, Dark (the operator collects them on the free stage).
A wrong colour is worse than no colour: the Light and Heart series would read Dark from the edge pixels if the washed captures were allowed to vote.
"""
import json
import sys
from pathlib import Path

import cv2
import numpy as np

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))
import marks

BODY_RADIUS = 34
WASH_MAX = 0.5
MIN_PIXELS = 100
EDGE_MARGIN = 3
VOTES_MIN = 3
SHARE_MIN = 0.6
RIVAL_VOTES = 2
BANDS = (('Fire', -1, 13), ('Light', 14, 36), ('Wood', 37, 88), ('Water', 89, 122), ('Dark', 123, 156), ('Heart', 157, 176), ('Fire', 177, 180))
_YY, _XX = np.mgrid[:90, :90]
_BODY = np.hypot(_YY - 45, _XX - 45) <= BODY_RADIUS


def load(path):
    """A capture as a 540x1170 BGR frame (a .raw is RGB 540x1170 like the gate references)."""
    path = Path(path)
    if path.suffix.lower() == '.raw':
        return cv2.cvtColor(np.frombuffer(path.read_bytes(), np.uint8).reshape(1170, 540, 3), cv2.COLOR_RGB2BGR)
    image = cv2.imread(str(path))
    if image is None:
        raise ValueError(f'cannot read {path}')
    return cv2.resize(image, (540, 1170), interpolation=cv2.INTER_AREA) if image.shape[:2] == (2340, 1080) else image


def band_of(hue):
    """(colour name, near an edge) of a hue 0..179."""
    for name, low, high in BANDS:
        if low <= hue <= high:
            return name, min(hue - low, high - hue) < EDGE_MARGIN
    return None, True


def read_capture(frame, cell):
    """What one capture says about the cell: {'usable': bool, 'why': text, 'colour': name or None, 'hue': p25, 'pixels': n, 'wash': share}."""
    x, y = cell
    hsv = cv2.cvtColor(marks.cell_of(marks.board(frame), x, y), cv2.COLOR_BGR2HSV).astype(int)
    h, s, v = hsv[..., 0], hsv[..., 1], hsv[..., 2]
    wash = float(((s < 60) & (v >= 215))[_BODY].mean())
    mask = _BODY & (s >= 90) & (v >= 90) & (v <= 235)
    pixels = int(mask.sum())
    out = {'usable': False, 'colour': None, 'hue': None, 'pixels': pixels, 'wash': round(wash, 2), 'why': ''}
    if wash >= WASH_MAX:
        out['why'] = 'washed out by the pulse'
        return out
    if pixels < MIN_PIXELS:
        out['why'] = 'too few coloured pixels'
        return out
    out['usable'] = True
    hue = int(np.percentile(h[mask], 25))
    name, edge = band_of(hue)
    out['hue'] = hue
    if edge:
        out['why'] = 'hue on the edge of a band'
    else:
        out['colour'] = name
    return out


LIGHTNING_BAND = 'Water'   # the blue of the lightning (hue 111 to 121) is in the Water band whatever the rune is (review 96 round 1: shocked Dark and Fire voted Water): Water never votes
MAX_CAPTURES = 8


def symbol_of(frame, cell):
    """The colour name that the symbol reader names on a capture (confident), else None."""
    import symbol_runes
    return symbol_runes.read_symbol(frame, *cell)[0]


def read_series(frames, cell):
    """The colour of CELL over the captures: {'colour': name or None, 'confidence': float, 'usable': n, 'votes': {...}, 'captures': [...], 'reason': text}.
    Review 96 round 1: an answer needs (1) the hue votes (the Water band does not vote: it is the colour of the lightning), (2) at least one capture whose SYMBOL is confident and names the
    same colour, and (3) no capture whose confident symbol names another colour. At most MAX_CAPTURES captures. Anything else is NO ANSWER."""
    caps = [read_capture(f, cell) for f in frames]
    usable = [c for c in caps if c['usable']]
    votes = {}
    for c in usable:
        if c['colour'] and c['colour'] != LIGHTNING_BAND:
            votes[c['colour']] = votes.get(c['colour'], 0) + 1
    out = {'cell': list(cell), 'captures': caps, 'usable': len(usable), 'votes': votes, 'colour': None, 'confidence': 0.0, 'reason': ''}
    if len(frames) > MAX_CAPTURES:
        out['reason'] = f'{len(frames)} captures: at most {MAX_CAPTURES} (a series is 6 to 8 captures, 0.25 s apart)'
        return out
    if len(frames) < 4:
        out['reason'] = f'{len(frames)} captures: at least 4 are needed (6 to 8 are asked for)'
        return out
    if not votes:
        out['reason'] = 'no capture shows the colour (all washed out, too dark or the blue of the lightning): read the cell by eye from a series'
        return out
    best = max(votes, key=votes.get)
    share = votes[best] / len(usable)
    out['confidence'] = round(share, 2)
    rivals = [n for n, k in votes.items() if n != best and k >= RIVAL_VOTES]
    symbols = [n for n in (symbol_of(f, cell) for f in frames) if n]
    if votes[best] < VOTES_MIN:
        out['reason'] = f'only {votes[best]} votes for {best} (3 needed)'
    elif share < SHARE_MIN:
        out['reason'] = f'{best} has {share:.2f} of the usable captures (0.6 needed)'
    elif rivals:
        out['reason'] = f'{best} and {rivals[0]} both have {RIVAL_VOTES} votes or more'
    elif any(n != best for n in symbols):
        out['reason'] = f'the symbol names {sorted(set(symbols) - {best})[0]} on a capture: it disagrees with the hue votes'
    elif best not in symbols:
        out['reason'] = f'no capture has a confident symbol that names {best}: the hue alone is not enough'
    else:
        out['colour'] = best
    return out


def main(argv):
    if len(argv) < 3 or argv[0] in ('-h', '--help'):
        print(__doc__)
        return 0 if argv and argv[0] in ('-h', '--help') else 2
    try:
        col, row = (int(t) for t in argv[0].split(','))
        if not (0 <= col <= 5 and 0 <= row <= 4):
            raise ValueError
    except ValueError:
        print('The cell is COL,ROW from 0,0 to 5,4.', file=sys.stderr)
        return 2
    result = read_series([load(p) for p in argv[1:]], (col, row))
    head = f"SHOCK_COLOUR {col},{row} captures={len(argv) - 1} usable={result['usable']} votes={result['votes']}"
    if result['colour']:
        print(f"{head} colour={result['colour']} confidence={result['confidence']}")
        return 0
    print(f"{head} no_answer: {result['reason']}")
    return 1


if __name__ == '__main__':
    sys.exit(main(sys.argv[1:]))
