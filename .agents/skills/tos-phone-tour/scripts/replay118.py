"""Work order 118 (issues #13, #39): the selection prompt on every recorded frame, through the real readers and tools, no device.

A selection prompt is the screen after 確定 of some skills: the game waits for column taps (聖潔約會 five, 靈魂重生 and 惡意感知 one) or for a rune tap (鏖殺公 one). One row per recorded frame
(`fixtures/wo118/prompt-frames.json`: 166 frames with an open prompt, 12 frames after its last tap):

  status    what `status.py` calls the board (status.read_board)
  spin      what `spin_one.run --dry` does (the program behind spin.sh) with the frame as its planning capture: the text of the stop, or PLANNED
  outline   the same with an outline decision of team 1-28 in force (--use-team-ignores on a shape wave: the reader then reads the cells UNDER a border)
  turn      what `turn.inspect_cells` says (the check of every start, planning and final frame of turn.py)

    python replay118.py [--part I/N] [--only TEXT] [--column status,spin,outline,turn] [--special-cells DIR]

`--special-cells DIR` takes the modules of another tree (master): the table "before". Exit 2 when a frame with an open prompt was planned, or a closed one was called a prompt.
"""
import argparse
import contextlib
import io
import json
from pathlib import Path
import re
import sys

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))
for _i, _a in enumerate(sys.argv):
    if _a == '--special-cells' and _i + 1 < len(sys.argv):   # the modules of another tree BEFORE the others import the ones of this tree
        sys.path.insert(0, sys.argv[_i + 1])
import replay93  # noqa: E402
import replay110  # noqa: E402

SHOTS = replay93.SHOTS
CASES = HERE / 'fixtures' / 'wo118' / 'prompt-frames.json'
COLUMNS = ('status', 'spin', 'outline', 'turn')


def cases():
    """[(relative frame path, prompt is open)] of the frames that exist on this machine."""
    data = json.loads(CASES.read_text(encoding='utf-8'))
    return [(name, is_open) for key, is_open in (('open', True), ('closed', False)) for name in data[key] if SHOTS is not None and (SHOTS / name).is_file()]


def small(name):
    import cv2
    frame = replay93.frame_of(SHOTS / name)
    return cv2.resize(frame, (540, 1170), interpolation=cv2.INTER_AREA) if frame.shape[:2] == (2340, 1080) else frame


def spin(name, outline=False):
    """The result text of spin_one.run --dry on the frame."""
    import spin_one
    case = replay110.Case(name, 'prompt', [SHOTS / name], None, {})
    keep = spin_one.outline_decision
    if outline:
        import outline_play
        import team_profile
        profile = team_profile.load(team_profile.path_of('1-28'))
        variants = [dict(v, evidence=[dict(c, outline='partial') for c in v['evidence']]) for v in team_profile.outline_variants(profile).values()]
        spin_one.outline_decision = lambda team, arena, frame: outline_play.Decision('1-28', variants, 'icon')
    try:
        got = replay110.run_case(case, ['--first-combos=3+'], 200000)
    finally:
        spin_one.outline_decision = keep
    return 'PLANNED ' + got.path if got.kind in ('planned', 'WRONG') else f'{got.kind} {got.text}'.replace('\n', ' ')


def row(name, columns=COLUMNS):
    import status
    import turn
    out = {}
    if 'status' in columns:
        out['status'] = status.read_board(small(name))[0]
    if 'spin' in columns:
        out['spin'] = spin(name)
    if 'outline' in columns:
        out['outline'] = spin(name, True)
    if 'turn' in columns:
        try:
            out['turn'] = 'ACCEPTED ' + ','.join(turn.inspect_cells(small(name), turn.atlas(), 60))
        except turn.Stop as error:
            out['turn'] = str(error)
    return out


def short(text):
    """The kind of an answer, for the count."""
    m = re.search(r'selection_prompt\w*|puzzle_outline\w*|ABORT=[\w-]+|PLANNED|ACCEPTED|special:[a-z_]+|^ordinary|^\?', text)
    return m[0] if m else re.sub(r'\d+', 'N', text)[:60]


def main(argv=None):
    p = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    p.add_argument('--part', metavar='I/N')
    p.add_argument('--only', metavar='TEXT')
    p.add_argument('--column', default=','.join(COLUMNS))
    p.add_argument('--special-cells', metavar='DIR')
    a = p.parse_args(argv)
    if SHOTS is None:
        sys.exit('The recordings of the main folder are not on this machine.')
    sys.stdout.reconfigure(encoding='utf-8', errors='replace')
    rows = [c for c in cases() if not a.only or a.only in c[0]]
    if a.part:
        i, n = map(int, a.part.split('/'))
        rows = rows[i::n]
    bad = 0
    for name, is_open in rows:
        with contextlib.redirect_stderr(io.StringIO()):
            got = row(name, a.column.split(','))
        planned = any(v.startswith(('PLANNED', 'ACCEPTED')) or (k == 'status' and v == 'ordinary') for k, v in got.items())
        called = any('selection_prompt' in v for v in got.values())
        bad += planned if is_open else called
        print(' | '.join([name, 'open' if is_open else 'closed', *(f'{k}={v[:200]}' for k, v in got.items())]), flush=True)
    return 2 if bad else 0


if __name__ == '__main__':
    sys.exit(main())
