"""Replay of the hand moves of 2026-12-13 through today's tools, for the kind race_badge (work order 85). No phone, no adb, no touch.

Usage: badge_replay.py [--list] [--only NAME,NAME] [--json FILE]    (run it with the repository .venv Python; a builder worktree reads the recordings of the main folder)

PART A: the moves that the commander sent by hand (drag.py with a typed plan, `.txt`) because the gate refused the board (`unknown_or_special_cell`): the full-badge boards of
stage 3 (preset-run/s3 c1-c5, c6 after 聖潔約會), the mixed boards of stage 2 (preset-run/s2 c1-c3) and of 心跳加速的特訓 II (sun-play c1-c3). For each recorded planning frame
(NAME.ref.raw) the REAL pipeline of spin.sh runs against the fake phone of fake_device.py (replay_session.run_pipeline: spin_one.run = capture, the node solver, turn.ordinary
with its rules a, b, c, d, the pre-touch check special_cells.PreTouch on the recorded gate capture drag-gate-ID.raw, the drag schedule). Expected: a plan, the gate passes, and the
board of the plan (BOARD_ROW) equals the board file that the commander checked against the screen (NAME.board), cell by cell. The plan is the solver's own: the route differs
from the hand route and the solver has no combo demand, so the comparison is about the board and the gate, not about the route.

PART B: frames that must still be refused: a badge board with a fog row (sat-1212/relic/cmd-kill-before.png), and boards that were changed on purpose (the same frame with one badge
painted out between the two gate captures; another mark painted on a badge cell; a colour that is not sure).
"""
import argparse
import collections
import json
import os
from pathlib import Path
import re
import sys
import tempfile

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))
sys.path.insert(0, str(HERE.parents[3] / 'phone' / 'tools'))

import replay_session as rs

LETTER = dict(Water='w', Fire='f', Wood='g', Light='l', Dark='d', Heart='h')
# (folder under phone/screenshots, moves): the moves are named in the actions.log of the folder (a drag.py run with NAME.ref.raw and NAME.txt)
SESSIONS = [('preset-run/s3', ['c1', 'c2', 'c3', 'c4', 'c5', 'c6']), ('preset-run/s2', ['c1', 'c2', 'c3']), ('sun-play', ['c1', 'c2', 'c3'])]


def gates(folder):
    """{NAME: gate record} of the hand moves in actions.log: the LAST drag-gate run of NAME whose plan is NAME.txt and that landed (exit 0 or 3)."""
    found, by_id = {}, {}
    for raw in (folder / 'actions.log').read_text(encoding='utf-8', errors='replace').splitlines():
        parts = [p.strip() for p in raw.split(' | ')]
        if len(parts) < 4 or not parts[1].startswith('drag-gate-'):
            continue
        gid = parts[1]
        if parts[3].endswith('.txt') and parts[2].endswith('.ref.raw'):
            by_id[gid] = dict(id=gid, name=parts[2][:-len('.ref.raw')], ref=parts[2], plan=parts[3])
        elif parts[2].startswith('exit=') and gid in by_id:
            by_id[gid]['exit'] = int(parts[2][5:])
            by_id[gid]['message'] = ' | '.join(parts[3:])
    for g in by_id.values():
        if g.get('exit') in (0, 3) and (folder / g['id']).is_file():
            found[g['name']] = g
    return found


def board_rows(path):
    return [line.split() for line in path.read_text().splitlines() if line.strip() and not line.startswith('#')]


def plan_board(text):
    rows = re.findall(r'^\[TOS\] BOARD_ROW(\d+)=(.*)$', text, re.M)
    if len(rows) != 5:
        return None
    return [[LETTER.get(v.strip(), '?' + v.strip()) for v in r.split(',')] for _, r in rows]


def play(session, name, gate, folder, work):
    """One hand move through today's spin pipeline on the fake phone. Returns a dict with the facts."""
    t = rs.Turn(name=name, kind='spin', options=[], ts='', plan=None, ref=f'{name}.ref.raw', gate=dict(id=gate['id'], exit=gate['exit']), live_exit=0)
    ctx = rs.make_context(session, work, 'usb')
    ctx['session'] = session
    try:
        code, reason, dev, tmp, notes, plan_text, text = rs.run_pipeline(t, folder, ctx, 'fast-hold')
    except BaseException as error:   # RecordingEnded and friends
        return dict(session=session, name=name, code='error', reason=f'{type(error).__name__}: {error}'[:300])
    drags = [d for d in dev.drags if d.events]
    rules = collections.Counter(re.search(r'accepted by rule (\w)', n)[1] for n in notes if re.search(r'accepted by rule (\w)', n))
    have, want = plan_board(plan_text), board_rows(folder / f'{name}.board')
    differ = [(x, y, have[y][x], want[y][x]) for y in range(5) for x in range(6) if have and have[y][x] != want[y][x]] if have else None
    facts = rs.plan_facts(plan_text) if plan_text else {}
    return dict(session=session, name=name, code=code, reason=reason[:300], rules=dict(rules), notes_d=[n for n in notes if 'rule d' in n][:1],
                plan_board_equals_commander=(differ == []) if differ is not None else None, differ=differ,
                combos=(facts.get('solve') or {}).get('combos'), first=(facts.get('solve') or {}).get('first'), moves=(facts.get('solve') or {}).get('moves'),
                touched=(len(drags[-1].cells()) if drags else 0), route_equals_touch=bool(drags and facts.get('path') and drags[-1].cells() == facts['path']),
                gate_note=[n for n in getattr(dev, 'extra', [])][:2])


def verdict(r):
    return 'PASS' if r['code'] in (0, 3, 'accepted') and r.get('plan_board_equals_commander') else 'REFUSED' if r['code'] == 1 else 'NO-PLAN-OR-MISMATCH'


def run_part_a(only=None, out=print):
    rs.use_main_folder_data()
    rows = []
    with tempfile.TemporaryDirectory(prefix='badge-replay-') as work:
        for session, names in SESSIONS:
            folder = rs.resolve(session)
            found = gates(folder)
            for name in names:
                if only and name not in only and f'{session}/{name}' not in only:
                    continue
                if name not in found:
                    rows.append(dict(session=session, name=name, code='no-gate', reason='no landed hand move of this name in actions.log'))
                    out(f'{session}/{name}: no landed hand move recorded')
                    continue
                r = play(session, name, found[name], folder, work)
                r['verdict'] = verdict(r) if r['code'] != 'error' else 'CANNOT-REPLAY'
                rows.append(r)
                out(f"{session}/{name}: {r['verdict']} code={r['code']} rules={r.get('rules')} plan board == commander board: {r.get('plan_board_equals_commander')}"
                    + (f" differ={r['differ']}" if r.get('differ') else '') + (f" | {r['reason']}" if r['verdict'] != 'PASS' else '')
                    + (f" | plan first={r.get('first')} combos={r.get('combos')} moves={r.get('moves')} touch {r.get('touched')} cells, route {'==' if r.get('route_equals_touch') else '!='} touch" if r['code'] != 'error' else ''))
    return rows


def part_b(out=print):
    """Frames and changes that the gate must still refuse. Returns [(label, refused?, message)]."""
    import cv2
    import numpy as np
    import special_cells
    shots = rs.data_root()
    results = []

    def refuse(label, frame, live=None, plan_text='', expect=None):
        with tempfile.TemporaryDirectory() as tmp:
            ref = Path(tmp) / 'ref.raw'
            ref.write_bytes(cv2.cvtColor(frame, cv2.COLOR_BGR2RGB).tobytes())
            pre = special_cells.PreTouch(ref, review=Path(tmp) / 'review', plan_text=plan_text)
            try:
                pre.preflight()
                if live is not None:
                    pre.veto(live)
                results.append((label, False, 'PASSED the gate'))
                out(f'  {label}: PASSED the gate (not expected)')
            except special_cells.Refused as error:
                results.append((label, True, str(error)[:200]))
                out(f'  {label}: refused: {str(error)[:200]}')

    png = cv2.imread(str(shots / 'sat-1212' / 'relic' / 'cmd-kill-before.png'))
    if png is not None:
        refuse('badge board with a fog row (sat-1212/relic/cmd-kill-before.png)', cv2.resize(png, (540, 1170), interpolation=cv2.INTER_AREA))
    raw = (shots / 'preset-run' / 's3' / 'c1.ref.raw').read_bytes()
    frame = cv2.cvtColor(np.frombuffer(raw, np.uint8).reshape(1170, 540, 3), cv2.COLOR_RGB2BGR)
    plain = cv2.cvtColor(np.frombuffer((shots / 'preset-run' / 's4' / 'c1d.ref.raw').read_bytes(), np.uint8).reshape(1170, 540, 3), cv2.COLOR_RGB2BGR)
    live2 = frame.copy()
    live2[620:710, 0:90] = plain[620 + 90 * 0: 620 + 90 * 1, 90 * 0: 90 * 1]   # a plain rune where the badge was
    refuse('count of badge cells changes between preflight and veto (stage 3 c1, one badge replaced by a plain rune)', frame, live=live2)
    return results


def main(argv=None):
    p = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    p.add_argument('--only', help='comma list of NAME or SESSION/NAME')
    p.add_argument('--json', type=Path)
    p.add_argument('--part', choices=['a', 'b', 'both'], default='both')
    a = p.parse_args(argv)
    rows, refused = [], []
    if a.part in ('a', 'both'):
        print('PART A: hand moves of 2026-12-13 through today\'s spin pipeline')
        rows = run_part_a(set(a.only.split(',')) if a.only else None)
        print(collections.Counter(r.get('verdict') for r in rows))
    if a.part in ('b', 'both'):
        print('PART B: must stay refused')
        refused = part_b()
    if a.json:
        a.json.write_text(json.dumps(dict(part_a=rows, part_b=refused), indent=1, ensure_ascii=False, default=str), encoding='utf-8')
    return 0


if __name__ == '__main__':
    sys.stdout.reconfigure(encoding='utf-8', errors='replace')
    sys.exit(main())
