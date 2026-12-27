"""Repeat runs of the 心動值 stages (work order 89): the operator loop beside turn.py. Replay-proven in its pure parts; NEVER run on a phone yet.

  heart_run.py PLAN --show                      the whole plan as the operator sheet: per wave and bar the variants, the casts, hearts, launch slots, hand reasons, stop rules
  heart_run.py PLAN --replay RUN_DIR --moves N,N,...   DRY mode: derive the planner flags of every move from the plan and compare them with the recorded plans
                                                (RUN_DIR/mN.plan, mN.taptest: gods-night/b); every difference is printed, exit 1 when there is one
  heart_run.py PLAN --gauge FRAME               read the 悸動 number of a battle frame (OCR of the heart-ring number under the enemy)
  heart_run.py PLAN --play RUN_DIR --prep-frame FRAME [--start N]   the loop in its PRINT-ONLY form (see below); --send is refused

PLAN is a plan id (diva-hell) or a path. The plan carries (stage_plan.py, fields `engine` and `heart`): casts, hearts (the bank), launch slots and order, flags, hand reasons
and stop rules; the team profile teams/1-29.json carries the engine facts. The tool never sends a cast: a portrait tap and a selection prompt stay with the operator.

The loop (`--play`, PRINT-ONLY, never run on a phone), per move. What it DOES: (1) capture the frame before the cast (`drag.py --capture-ref`, a screen capture, no input), read the 悸動 gauge and
stop below the plan's floor when a cast comes next; (2) print the instruction (casts, hearts, launch slots, hand reasons, stop rules) and wait for the operator; (3) capture a fresh frame and check
that it shows the board that the cast makes (the cell reader and the badge reader; a cell that cannot be read is a HAND hand-off naming the cells); (4) print the planner command
(`node phone/autospin.js --board B --dry --raw-board-log ...`, the bank of the plan) and the drag command with the launch slots, and wait until the operator says that the move is done by hand.
What it does NOT do (the commander does it by hand with the printed commands): run the planner, check the plan (MISS, budget, drag.py --plan-test and --tap-test), send the move (`--send` is
refused: that path was never run and was removed), read the launch result, print a STATUS line. The pure helpers `check_launch` and `hearts_after` are tested helpers for a later send path and have
no caller in this loop (work order 115 says so instead of listing them as steps). `--hearts a/b/c` is what the operator sees and counts for the FIRST move that is played (--start) only; every
later move uses the bank of the plan. Every capture of a run folder gets a new name when the name is taken (`hr3.before.raw`, then `hr3.before.2.raw`): a second start in the same RUN_DIR works and
overwrites nothing. First live use: a free custom stage or the real stage with the commander watching.
"""
import argparse
import json
import os
from pathlib import Path
import re
import subprocess as sp
import sys

import helptext
import play_sheet
import stage_plan
import team_profile

HERE = Path(__file__).resolve().parent
ROOT = HERE.parents[3]
GAUGE_BOX = (100, 890, 205, 1000)   # x0, y0, x1, y1 on the 1080x2340 screen: the heart-ring number left under the enemy (diva frames: 50, 55)
COLUMN_OF_SLOT = {1: 0, 2: 1, 6: 5}
PLAIN = dict(Water='w', Fire='f', Wood='g', Light='l', Dark='d', Heart='h')
LETTER_NAME = {v: k for k, v in PLAIN.items()}
# what a cast makes of the board (profile 1-29): 士道 with taps 0,0,1,1,5 = the member columns in their colour and the other columns Hearts; 鏖殺公 = 30 runes of the tapped type
MEMBER_COLOUR = {0: 'w', 1: 'w', 5: 'd'}


class Stop(Exception):
    """A stop rule of the plan: the loop ends, nothing is sent."""


def load_plan(ref):
    path = Path(ref)
    if not path.is_file():
        path = stage_plan.PLANS / f'{ref}.json'
    return stage_plan.load(path)


def all_moves(plan):
    """[(wave number, bar number, move index in the wave, move dict)] in play order."""
    out = []
    for w in plan['waves']:
        for i, m in enumerate(w.get('heart', {}).get('moves', []), 1):
            out.append((w['wave'], m['bar'], i, m))
    return out


def parse_hearts(text):
    a, b, c = (int(x) for x in text.split('/'))
    return a, b, c


def hearts_flag(hearts):
    return f'0:{hearts[0]},1:{hearts[1]},5:{hearts[2]}'


# ---- the plan of one move ----------------------------------------------------------------------------------------------------------------
def planner_flags(plan, wave, move, hearts=None):
    """The `node phone/autospin.js` flags (a list of arguments) of one move: the base flags of the plan with the hearts of the bank and the target of the move, then the
    solver flags (plan defaults, wave solver block, move solver block: the move wins). A touch-route move swaps the mode and names --start/--end as GO and END
    (the operator reads the cells on the frame; the two-phase planner refuses pins)."""
    hearts = hearts or parse_hearts(move['hearts'])
    flags = []
    for entry in plan['engine']['base_flags']:
        name, _, value = entry.replace('=', ' ', 1).partition(' ')
        if name == '--touch-hearts':
            value = hearts_flag(hearts)
        elif name == '--touch-target':
            value = str(move['target'])
        if name == '--touch-two-phase' and move['route'] == 'touch-route':
            name = '--touch-route'
        flags.append(name if not value else f'{name}={value}')
    if move['route'] == 'touch-route':
        flags = [f for f in flags if not f.startswith('--touch-hearts')] + [f'--touch-have={hearts_flag(hearts)}']
        if move.get('touch_cols'):   # work order 94 round 3: only the launch slots and then the farm of column 5 (the recorded commands of runs 4 to 7); the first candidate, see instruction()
            flags.append(f"--touch-cols={move['touch_cols'][0]}")
    solver = plan['defaults'] | wave['solver'] | move['solver']
    flags += [f'--{k}={v}' for k, v in solver.items()]
    return flags


def drag_flags(move):
    """The flags of drag.py after the plan: the launch slots in their order and the tap window flags of the move."""
    out = ['--launch-slots', ','.join(map(str, move['launch']))]
    lf = move.get('launch_flags', {})
    if 'min_groups' in lf:
        out += ['--launch-min-groups', str(lf['min_groups'])]
    if 'tap_short_max' in lf:
        out += ['--tap-short-max', str(lf['tap_short_max'])]
    return out


def instruction(plan, wave_no, move_index):
    """The text the operator reads before the move: the casts in order, the hearts, what the cast makes, the launches, the hand reasons."""
    wave = plan['waves'][wave_no - 1]
    heart = wave['heart']
    move = heart['moves'][move_index - 1]
    bar = next(b for b in heart['bars'] if b['bar'] == move['bar'])
    lines = [f"WAVE {wave_no} bar {bar['bar']} ({bar['hp_trillions']}兆, {bar['hits']} hits, {bar['enemies']} enemy): move {move_index} of {len(heart['moves'])}; HP floor of the wave {wave['min_hp_percent']}%",
             f"  wave note: {wave['note']}"]
    for danger in bar.get('danger', []):
        lines.append(f'  DANGER: {danger}')
    for v in heart.get('variants', []):
        lines.append(f"  variant: {v['label']}: " + '; '.join(v['rules']))
    if move['casts']:
        for k, cast in enumerate(move['casts'], 1):
            lines.append(f"  CAST {k}: {cast['active']} - {cast['target']}" + (f" ({cast['note']})" if cast.get('note') else ''))
        lines.append('  then wait: a fresh capture must show the board that the cast makes')
    else:
        lines.append('  no cast: the board stays as it is')
    lines.append(f"  hearts (columns 0/1/5) the planner starts from: {move['hearts']}; target {move['target']}; route {move['route']}")
    if move.get('touch_cols'):
        lines.append('  touch columns (try in order; send the FIRST plan without ABORT, short or ERROR): ' + '  '.join(f'--touch-cols={c}' for c in move['touch_cols']))
    lines.append(f"  launch slots in order: {','.join(map(str, move['launch']))}" + (f" ({'; '.join(f'{k}={v}' for k, v in move['launch_flags'].items())})" if move.get('launch_flags') else ''))
    lines.append(f"  expect: {move['expect']}" + ('  [KILLS]' if move['kills'] else ''))
    if move.get('note'):
        lines.append(f"  move note: {move['note']}")
    for h in move.get('hand', []) + heart.get('hand', []):
        lines.append(f'  HAND: {h}')
    for s in heart.get('stop', []):
        lines.append(f'  STOP: {s}')
    return '\n'.join(lines)


def expected_board(move):
    """The letters that the casts of the move make, as a function of the board: {(x, y): set of letters}, or None when the move has no cast that fixes the board."""
    sets = None
    for cast in move['casts']:
        if cast['active'] == '鏖殺公':
            target = cast['target'].upper()
            if 'NON-DARK' in target:
                letters = set('wfglh')
            else:
                letters = {l for word, l in (('WATER', 'w'), ('FIRE', 'f'), ('WOOD', 'g'), ('LIGHT', 'l'), ('DARK', 'd'), ('HEART', 'h')) if word in target}
            if not letters:
                return None   # the target names no colour (a plain rune of the wave's own choice): no check
            sets = {(x, y): set(letters) for x in range(6) for y in range(5)}
        elif cast['active'] == '聖潔約會' and sets is None:
            taps = {int(c) for c in re.findall(r'\d', cast['target'].split('y=')[0].split('at')[0])} if 'column taps' in cast['target'] else set()
            sets = {(x, y): ({MEMBER_COLOUR[x]} if x in MEMBER_COLOUR and x in taps else {'h'}) for x in range(6) for y in range(5)}
    return sets


def check_board(letters, move):
    """(ok, reason). LETTERS: {(x, y): letter or None}. A cell that was not read is not ok: it is a HAND hand-off naming the cells."""
    unread = sorted((c for c, l in letters.items() if l is None), key=lambda c: (c[1], c[0]))
    if unread:
        return False, 'HAND: cells not read with confidence: ' + ' '.join(f'{x},{y}' for x, y in unread)
    want = expected_board(move)
    if want is None:
        return True, 'no cast fixes the board: nothing to compare'
    wrong = sorted((c for c, l in letters.items() if l not in want[c]), key=lambda c: (c[1], c[0]))
    if wrong:
        return False, 'the board is not the one the cast makes (is the cast done and the dissolve over?): ' + ' '.join(f'{x},{y}={letters[(x, y)]}' for x, y in wrong[:8])
    return True, 'the board is the one the cast makes'


def hearts_after(hearts, launched, predicted=None):
    """The bank after a move: a launched member is at 0 (a launch resets it); the others keep theirs plus what the route made (PREDICTED: the TOUCH_POINTS of the plan,
    a lower bound: the first-batch gain is not counted). Without a prediction the others keep what they had."""
    out = []
    for column, now in zip((0, 1, 5), hearts):
        slot = {0: 1, 1: 2, 5: 6}[column]
        out.append(0 if slot in launched else max(now, (predicted or {}).get(column, now)))
    return tuple(out)


def check_gauge(plan, gauge, move):
    """The 悸動 floor of the plan before a move with a cast. GAUGE None = unreadable = stop (the cast needs the floor)."""
    if not move['casts']:
        return
    floor = plan['engine']['gauge_min']
    if floor and gauge is None:
        raise Stop(f'悸動 gauge unreadable before a cast (floor {floor}): read the number by eye and pass --gauge-seen N, or stop')
    if floor and gauge < floor:
        raise Stop(f'悸動 {gauge} is below {floor} before a cast: stop (each first-batch group of 5 or more Hearts gives +5)')


def check_launch(result, move):
    """After the move: the picture says which launches fired. Raises Stop when fewer fired than planned (the plan's stop rule); the tool never retries a tap."""
    if result is None:
        return 'launch result unreadable (no portrait row): look at the phone'
    if result['launched'] < result['planned']:
        raise Stop(f"launched={result['launched']}/{result['planned']} still_charged={result['still_charged']}{' unknown=' + str(result['unknown']) if result.get('unknown') else ''}: read the banner and tell the commander; never tap again by the tool")
    return f"launched={result['launched']}/{result['planned']}"


# ---- the gauge -------------------------------------------------------------------------------------------------------------------------
def read_gauge(frame, reader):
    """The 悸動 number of a battle frame (540x1170 or 1080x2340 BGR), or None. OCR of the box under the enemy; one reading of 1 to 3 digits at score .80 or more."""
    import cv2
    import screen
    full = screen.native_frame.to_native(frame) if frame.shape[:2] != (2340, 1080) else frame   # work order 134
    x0, y0, x1, y1 = GAUGE_BOX
    found = [t.replace(' ', '') for t, score, _, _ in screen.rows(reader, full[y0:y1, x0:x1], x0, y0) if score >= .80 and re.fullmatch(r'[0-9]{1,3}', t.replace(' ', ''))]
    if len(set(found)) != 1:
        return None
    value = int(found[0])
    return value if value % 5 == 0 and value <= 300 else None   # the gauge moves in steps of 5 and 10; a reading that is no multiple of 5 is another glyph (the turn counter, a sword count)


# ---- reading a board of letters from a frame ------------------------------------------------------------------------------------------
def board_letters(frame):
    """{(x, y): letter or None} of a 540x1170 BGR frame: the badge reader's accepted colours, else the plain label of the cell reader. A flagged cell is None (HAND)."""
    import cv2
    sys.path.insert(0, str(ROOT / 'phone/tools'))
    import badge_kind
    image = cv2.resize(frame, (1080, 2340), interpolation=cv2.INTER_NEAREST) if frame.shape[:2] != (2340, 1080) else frame
    done = sp.run(['node', str(ROOT / 'phone/autospin.js'), '--turn-frame', '--dry', '--inspect-cells', '--cell-rgb'], input=cv2.cvtColor(image, cv2.COLOR_BGR2RGBA).tobytes(),
                  stdout=sp.PIPE, stderr=sp.STDOUT, cwd=ROOT, timeout=120)
    text = done.stdout.decode('utf-8', 'replace')
    badges = badge_kind.parse(text)
    labels = None
    for pattern in ('CELL_RGB=', 'ORDINARY_CELLS='):
        if pattern in text:
            labels = [e.split(':')[0] for e in text.split(pattern)[1].split()[0].split(',')]
            break
    out = {}
    for y in range(5):
        for x in range(6):
            label = labels[y * 6 + x] if labels and len(labels) == 30 else None
            out[(x, y)] = badges.accepted.get((x, y)) or (PLAIN.get(label) if label in PLAIN else None)
    return out


# ---- the dry replay ----------------------------------------------------------------------------------------------------------------------
def recorded(run_dir, n):
    """What the recorded plan mN.plan and mN.taptest say: hearts, target, steps, first-wave-no letters, route kind, floor met, launch slots and tap flags."""
    run_dir = Path(run_dir)
    text = (run_dir / f'm{n}.plan').read_text(encoding='utf-8', errors='replace')
    out = {'kind': 'two-phase' if 'TOUCH_TWO_PHASE=' in text else ('touch-route' if 'TOUCH_ROUTE=' in text else '?')}
    m = re.search(r'TOUCH_TWO_PHASE=target (\d+) points, hearts now 0:(\d+),1:(\d+),5:(\d+)', text)
    if m:
        out['target'], out['hearts'] = int(m[1]), (int(m[2]), int(m[3]), int(m[4]))
    m = re.search(r'TOUCH_BUDGET=(\d+)', text) or re.search(r'TOUCH_STEPS=budget (\d+)', text)
    out['steps'] = int(m[1]) if m else None
    m = re.search(r'TOUCH_RESULT=\d+ column\(s\) ((?:\d:\d+/\d+ ?)+)', text)
    # the columns that the planner was asked for: `0:35/34` is 35 touches planned for the 34 wanted; the wanted ones are the --touch-cols of the recorded command
    out['cols'] = ','.join(f"{item.split(':')[0]}:{item.split('/')[1]}" for item in m[1].split()) if m else None
    m = re.search(r'FIRST_WAVE_NO=([A-Za-z,]+) ', text)
    out['no'] = sorted(PLAIN[w] for w in m[1].split(',')) if m else []
    m = re.search(r'TOUCH_RESULT=.*first batch (\d+) (?:group|combo)', text)
    out['first'] = int(m[1]) if m else None
    tap = json.loads((run_dir / f'm{n}.taptest').read_text(encoding='utf-8')) if (run_dir / f'm{n}.taptest').is_file() else None
    if tap:
        out['slots'], out['min_groups'], out['short_max'] = tap['slots'], tap['min_groups'], tap['short_max_taps']
    return out


def replay(plan, run_dir, pairs):
    """PAIRS: [(wave number, move index in the wave, recorded move number)]. Returns the list of differences (empty: the plan reproduces the recorded run).
    Compared: the planner kind, the hearts the planner started from, the target, the steps, the colours barred from the first batch, the launch slots and order, and the
    tap flags that the plan names (min groups, short max taps). The first-batch floor of the plan (`first-combos N+`) must be met by the recorded plan."""
    diffs = []
    for wave_no, index, n in pairs:
        wave = plan['waves'][wave_no - 1]
        move = wave['heart']['moves'][index - 1]
        rec = recorded(run_dir, n)
        flags = planner_flags(plan, wave, move)
        want = {f.split('=')[0]: f.split('=', 1)[1] if '=' in f else '' for f in flags}
        kind = 'touch-route' if '--touch-route' in want else 'two-phase'
        if rec['kind'] != kind:
            diffs.append(f'm{n}: planner kind {rec["kind"]} recorded, {kind} derived')
        if kind == 'two-phase':
            if rec.get('hearts') != parse_hearts(move['hearts']):
                diffs.append(f"m{n}: hearts {rec.get('hearts')} recorded, {parse_hearts(move['hearts'])} derived")
            if rec.get('target') != move['target']:
                diffs.append(f"m{n}: target {rec.get('target')} recorded, {move['target']} derived")
        if kind == 'touch-route' and rec.get('cols') is not None and move.get('touch_cols') and rec['cols'] not in move['touch_cols']:
            diffs.append(f"m{n}: touch columns {rec['cols']} recorded, not in the plan's touch_cols {move.get('touch_cols', [])}")
        if rec['steps'] != int(want.get('--touch-steps', 0)):
            diffs.append(f"m{n}: steps {rec['steps']} recorded, {want.get('--touch-steps')} derived")
        barred = sorted({l if len(l) == 1 else PLAIN[l.capitalize()] for l in (plan['defaults'] | wave['solver'] | move['solver']).get('first-wave-no', '').split(',') if l})
        if rec['no'] != barred:
            diffs.append(f"m{n}: first-wave-no {rec['no']} recorded, {barred} derived")
        floor = (plan['defaults'] | wave['solver'] | move['solver']).get('first-combos')
        if floor and rec['first'] is not None and rec['first'] < int(floor.rstrip('+')):
            diffs.append(f"m{n}: the recorded plan has {rec['first']} first-batch groups, the floor is {floor}")
        if 'slots' in rec:
            if rec['slots'] != move['launch']:
                diffs.append(f"m{n}: launch slots {rec['slots']} recorded, {move['launch']} derived")
            lf = move.get('launch_flags', {})
            if 'min_groups' in lf and rec['min_groups'] != lf['min_groups']:
                diffs.append(f"m{n}: min groups {rec['min_groups']} recorded, {lf['min_groups']} derived")
            if 'tap_short_max' in lf and rec['short_max'] != lf['tap_short_max']:
                diffs.append(f"m{n}: short max taps {rec['short_max']} recorded, {lf['tap_short_max']} derived")
    return diffs


# ---- the live loop -----------------------------------------------------------------------------------------------------------------------
def fresh_path(run_dir, name, limit=99):
    """The path for a capture NAME in RUN_DIR that does not exist yet: `hr3.before.raw`, then `hr3.before.2.raw`, `hr3.before.3.raw` ... `drag.py --capture-ref` creates its file exclusively (work order 89 review
    round 3, L5a: a second start in the same RUN_DIR failed). Nothing is ever overwritten or deleted. Raises Stop after LIMIT names."""
    run_dir = Path(run_dir)
    path = run_dir / name
    stem, suffix = path.stem, path.suffix
    for k in range(2, limit + 2):
        if not path.exists():
            return path
        path = run_dir / f'{stem}.{k}{suffix}'
    raise Stop(f'{limit} captures of {name} are in {run_dir} already: use a new RUN_DIR')


def run_cmd(cmd, **kw):
    return sp.run(cmd, stdout=sp.PIPE, stderr=sp.STDOUT, cwd=ROOT, **kw)


def play(plan, run_dir, prep_frame, send=False, hearts=None, gauge_seen=None, out=print, ask=input, start=1, allow_incomplete=False):
    """The loop in its PRINT-ONLY form (review 89 round 2, M2): it checks the team, reads the frame and the gauge, checks the board that the cast makes and prints the planner and drag
    commands of each move; it never sends. SEND is refused: the send path was never run, not even on the fake phone, and it was removed. The commander runs the printed commands
    (autospin.js, touch_budget.py, drag.py --plan-test, --tap-test, drag.py with the launch slots). START is the 1-based number of the move to begin with (a run is entered at a later move
    too). HEARTS (a/b/c) is what the operator sees: it is used for the FIRST move that is played (START) only, every later move uses the bank of the plan (work order 115, review 89 round 3 L5b);
    without it the plan's hearts of the move are used (the plan carries the bank)."""
    if send:
        raise Stop('--send is refused: the send path of this loop was never run (not on a phone, not on the fake phone) and does not exist. Run the printed commands by hand.')
    if not os.environ.get('TOS_SERIAL'):
        raise Stop('TOS_SERIAL is not set: pin the phone first (the tool never picks a device)')
    try:
        profile = team_profile.resolve(plan['team_profile'], allow_incomplete=allow_incomplete)   # a stub or an incomplete profile refuses, as turn.py --team does
    except team_profile.TeamError as error:
        raise Stop(f'{error} (--team-incomplete-ok is the commander\'s decision)') from error
    check = team_profile.check_frame(profile, prep_frame)   # the 戰鬥準備 frame that the operator saved before the entry: team label, leader skill, portraits, helper
    out('TEAM CHECK ' + json.dumps(check, ensure_ascii=False)[:400])
    if not (check.get('ok') if isinstance(check, dict) and 'ok' in check else True):
        raise Stop('the team check of 戰鬥準備 failed: ' + json.dumps(check, ensure_ascii=False)[:300])
    import cv2
    import drag
    import screen
    reader = screen.engine()
    run_dir = Path(run_dir).resolve()
    run_dir.mkdir(parents=True, exist_ok=True)

    def capture(name):
        ref = fresh_path(run_dir, name)
        done = run_cmd([sys.executable, str(HERE / 'drag.py'), '--capture-ref', str(ref)])
        if done.returncode or not ref.is_file():
            raise Stop('the capture failed: ' + done.stdout.decode('utf-8', 'replace')[-200:])
        frame = drag.raw_frame(ref.read_bytes())
        return ref, cv2.resize(frame, (540, 1170), interpolation=cv2.INTER_AREA) if frame.shape[:2] != (1170, 540) else frame

    moves = all_moves(plan)
    first = True
    for n, (wave_no, bar_no, index, move) in enumerate(moves, 1):
        if n < start:
            continue
        seen_hearts, first = (hearts if first else None), False   # the operator's count belongs to the first move that is played
        if seen_hearts is None and hearts is not None:
            out(f'HEARTS the plan bank {move["hearts"]} is used (--hearts {"/".join(map(str, hearts))} was for the first move only)')
        wave = plan['waves'][wave_no - 1]
        _, before = capture(f'hr{n}.before.raw')   # the gauge is read BEFORE the cast: the cast needs the floor (review 89 round 2, L3)
        gauge = gauge_seen if gauge_seen is not None else read_gauge(before, reader)
        out(f'GAUGE {gauge}')
        check_gauge(plan, gauge, move)
        out(instruction(plan, wave_no, index))
        if move.get('no_drag'):   # work order 94 round 2: a cast that kills (最後之劍): nothing to plan or send
            ask('the cast is done and the bar is dead? press Enter for the next move: ')
            continue
        if move['route'] == 'hand':
            raise Stop('this move is a HAND move in the plan: ' + '; '.join(move.get('hand', [])))
        if move['route'] == 'touch-route' and wave.get('sheet', {}).get('tool_notes', {}).get('start') != 'none':   # issue #163: a wave without a start/end rule (its sheet says so) needs no pins
            raise Stop('a touch-route move needs --start/--end (the GO and END cells that the operator reads on the frame): HAND; the plan names the flags: ' + ' '.join(planner_flags(plan, wave, move, seen_hearts)))
        ask('cast done (or none) and the dissolve is over? press Enter: ')
        ref, small = capture(f'hr{n}.ref.raw')
        ok, why = check_board(board_letters(small), move)
        out(('BOARD OK ' if ok else 'BOARD ') + why)
        if not ok:
            raise Stop(why)
        flags = planner_flags(plan, wave, move, seen_hearts)
        out('PLAN node phone/autospin.js --board B --dry --raw-board-log ' + ' '.join(flags))
        out('SEND (by hand) drag.py RUN ' + str(ref) + ' PLAN ' + ' '.join(drag_flags(move)))
        ask('move done by hand? press Enter for the next move, Ctrl-C to stop: ')
    return 0


def main(argv=None):
    p = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    p.add_argument('plan')
    p.add_argument('--show', action='store_true')
    p.add_argument('--replay', type=Path, metavar='RUN_DIR')
    p.add_argument('--moves', help='plan move -> recorded move numbers, WAVE.INDEX=N,WAVE.INDEX=N (for example 1.1=90,2.1=91)')
    p.add_argument('--gauge', type=Path, metavar='FRAME')
    p.add_argument('--play', type=Path, metavar='RUN_DIR')
    p.add_argument('--prep-frame', type=Path)
    p.add_argument('--send', action='store_true')
    p.add_argument('--hearts', help='the bank a/b/c (columns 0, 1, 5) when it differs from the plan')
    p.add_argument('--gauge-seen', type=int)
    p.add_argument('--start', type=int, default=1, help='the 1-based number of the move to begin with')
    p.add_argument('--team-incomplete-ok', action='store_true')
    a = p.parse_args(argv)
    helptext.utf8_streams()
    plan = load_plan(a.plan)
    if a.show:
        for wave in plan['waves']:
            for i in range(1, len(wave.get('heart', {}).get('moves', [])) + 1):   # work order 94: a wave without a heart block (a sheet-only plan) has no moves to print
                print(instruction(plan, wave['wave'], i))
                print()
        if 'engine' in plan:
            print('ENGINE STOP RULES:\n  ' + '\n  '.join(plan['engine']['stop']))
        print(play_sheet.render(plan))   # work order 94: the checked play sheet (kill method, casts, decisions, mechanics, expected stops, the entry check)
        return 0
    if a.replay:
        pairs = []
        for item in (a.moves or '').split(','):
            m = re.fullmatch(r'(\d+)\.(\d+)=(\d+)', item.strip())
            if not m:
                p.error('--moves takes WAVE.INDEX=N items')
            pairs.append((int(m[1]), int(m[2]), int(m[3])))
        diffs = replay(plan, a.replay, pairs)
        print(f'REPLAY {len(pairs)} move(s): ' + ('the plan reproduces the recorded run' if not diffs else f'{len(diffs)} difference(s)'))
        for d in diffs:
            print('  DIFF ' + d)
        return 1 if diffs else 0
    if a.gauge:
        import screen
        import cv2
        print(f'GAUGE {read_gauge(cv2.imread(str(a.gauge)), screen.engine())}')
        return 0
    if a.play:
        if not a.prep_frame:
            p.error('--play needs --prep-frame (the 戰鬥準備 frame saved before the entry)')
        try:
            return play(plan, a.play, a.prep_frame, a.send, parse_hearts(a.hearts) if a.hearts else None, a.gauge_seen, start=a.start, allow_incomplete=a.team_incomplete_ok)
        except Stop as stop:
            print('STOP ' + str(stop), file=sys.stderr)
            return 2
    p.error('choose --show, --replay, --gauge or --play')


if __name__ == '__main__':
    sys.exit(main())
