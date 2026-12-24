"""Work order 133: the free custom stage (召喚師自設關卡, preview) through the real tools, from the recorded frames. No device, no adb, no input.

    python replay133.py screens  [--set free55|dialogs|busy|prompts|all] [--only TEXT] [--status] [--json OUT] [--ocr FILE] [--tree DIR]
    python replay133.py commands [--team 1-29|1-30|1-28] [--only TEXT] [--tree DIR] [--verbose]
    python replay133.py keys     [--folder TEXT] [--tree DIR]

screens   What the tools say about the screen of a recorded frame: turn.scan with the real OCR, status.screen_state (the word of STATUS) and turn.hud_state (the stop of the fast loop).
          free55   the 55 frames of the free stage of the session plan of 2026-12-24 (free-1218, cap-1224, phone-heart, diva/hl): a battle board, three of them with a selection prompt.
          dialogs  the named dialogs of work order 98 (fixtures/wo98/anchor-frames.json) and the story dialog of work order 116: no frame of the free stage.
          busy     frames of the free stage with a dim key: skill dialogs, the loading panel, the banner of a wave, the dissolve, GAME OVER.
          prompts  the free-stage frames with an open selection prompt.
          One line per frame, then the counts. Exit 2 when a frame of `dialogs` or `busy` reads as a battle that it is not (NOT_A_BOARD below), or a frame of `free55` does not.
          --status adds the whole STATUS line (status.build: the board readers too). --ocr FILE keeps the raw OCR answers between two runs (one frame takes 3 to 20 s without it).
commands  The commands of a GO/END wave on the free stage, typed as the operator types them (bash spin.sh, status.py), against the interactive fake phone (fake_session.py, fake_adb.py): the
          first command captures s1.png of the recording, the second one s3.png (about 3 s later), and the capture before the touch is s5.png. A send ends with the touch-down: the recording has
          no frame after a move, so exit 3 is the good end of a send here (the line says `touch-down`). --verbose prints the output of each command.
keys      The key 離開預覽 on every recorded full-size frame: how many show it, lit or dim, and the correlation of the nearest frame on both sides of the limit. Reads every picture (20 minutes).

`--tree DIR` takes the tool modules of another tree (the scripts folder of a copy of master): the table "before".
"""
import argparse
from collections import Counter
import contextlib
import hashlib
import io
import json
import os
from pathlib import Path
import re
import shutil
import subprocess
import sys
import tempfile

HERE = Path(__file__).resolve().parent
TOOLS = HERE
for _i, _a in enumerate(sys.argv):
    if _a == '--tree' and _i + 1 < len(sys.argv):   # the modules of another tree BEFORE the others import the ones of this tree
        TOOLS = Path(sys.argv[_i + 1]).resolve()
sys.path.insert(0, str(TOOLS))
FRAMES = json.loads((HERE / 'fixtures' / 'wo133' / 'frames.json').read_text(encoding='utf-8'))
NOT_A_BOARD = ('stone-run/r3w/e0.png', 'yizhuan-2/b/d11.ref.raw', 'yizhuan-2/b/t10.png')   # of `dialogs`: a real battle screen, and the story dialog: its HP strip is readable, so the screen word is
#                                                                                            `battle` on master too; the board reader refuses it (30 cells `Dim`, STATUS board=?)
TEAMS = {'1-29': 'b_goend29', '1-30': 'b_goend', '1-28': 'b_goend28'}
GO_END = '起結有序'


def shots():
    """phone/screenshots with the recordings: TOS_SHOTS, else the main folder of this repository."""
    here = Path(os.environ.get('TOS_SHOTS') or HERE.parents[3] / 'phone' / 'screenshots')
    if (here / 'free-1218').is_dir():
        return here
    try:
        common = subprocess.run(['git', '-C', str(HERE), 'rev-parse', '--path-format=absolute', '--git-common-dir'], capture_output=True, text=True, timeout=30).stdout.strip()
    except (OSError, subprocess.SubprocessError):
        common = ''
    main = Path(common).parent / 'phone' / 'screenshots' if common else None
    return main if main and (main / 'free-1218').is_dir() else None


SHOTS = shots()


class Reader:
    """The real RapidOCR with a memory by the pixels of the image (FILE: JSON between two runs, or None)."""
    def __init__(self, file=None):
        self.file, self.engine, self.dirty = Path(file) if file else None, None, False
        self.known = json.loads(self.file.read_text(encoding='utf-8')) if self.file and self.file.is_file() else {}

    def __call__(self, image, **options):
        key = hashlib.sha1(repr(image.shape).encode() + image.tobytes()).hexdigest()
        if key not in self.known:
            if self.engine is None:
                import screen
                self.engine = screen.engine()
            result, _ = self.engine(image, **options)
            self.known[key], self.dirty = [[[[float(v) for v in point] for point in quad], text, float(score)] for quad, text, score in result or []], True
        return self.known[key], None

    def save(self):
        if self.file and self.dirty:
            self.file.write_text(json.dumps(self.known, ensure_ascii=False), encoding='utf-8')
            self.dirty = False


def frame_of(name):
    """The 540x1170 BGR frame of a recorded .raw or .png."""
    import drag
    import screen
    import status
    path = SHOTS / name
    return status.small_frame(drag.raw_frame(path.read_bytes()) if path.suffix == '.raw' else screen.read_frame(path))


class Options:   # what turn.hud_state reads: no HP floor, no CD limit
    min_hp_percent, stop_cd = 1, None


def look(name, reader, with_status=False):
    """dict(frame, screen, stop, preview, dialog, status) of one recorded frame."""
    import status
    import turn
    frame = frame_of(name)
    data = turn.scan(frame, reader)
    try:
        stop = turn.hud_state(data, Options)
        stop = '' if stop == 'battle' else stop
    except turn.Stop as error:
        stop = str(error).split(':')[0]
    out = dict(frame=name, screen=status.screen_state(data), stop=stop, preview=data.get('preview'), dialog=data['dialog'] + (data['warnings'] or []))
    if with_status:
        out['status'] = status.build(frame, reader)
    return out


def screens(a):
    reader, wrong = Reader(a.ocr), []
    rows = []
    for group in ('free55', 'dialogs', 'busy', 'prompts') if a.set == 'all' else (a.set,):
        count = Counter()
        for name in FRAMES[group]:
            if a.only and a.only not in name:
                continue
            if not (SHOTS / name).is_file():
                print(f'{name}: not on this machine')
                continue
            row = dict(look(name, reader, a.status), group=group)
            rows.append(row)
            count[row['screen'] + (' (' + row['stop'] + ')' if row['stop'] else '')] += 1
            board = row['screen'] == 'battle' and not row['stop']
            if (group in ('dialogs', 'busy') and board and name not in NOT_A_BOARD) or (group == 'free55' and not board):
                wrong.append(name)
            print(f"{group:8} {name:62} screen={row['screen']:7} loop={row['stop'] or 'battle':32} key={row['preview'] or '-':7} {' '.join(row['dialog'])[:60]}", flush=True)
            if a.status:
                print('         ' + row['status'], flush=True)
            reader.save()
        print(f'== {group}: ' + ', '.join(f'{n} {what}' for what, n in count.most_common()), flush=True)
    if a.json:
        Path(a.json).write_text(json.dumps(rows, ensure_ascii=False, indent=1), encoding='utf-8')
    print(f'WRONG {len(wrong)}: ' + ' '.join(wrong) if wrong else 'WRONG 0')
    return 2 if wrong else 0


# ---- the shell commands ------------------------------------------------------------------------------------------------------------
def bash():
    """Git Bash (never the WSL launcher of Windows), or None."""
    found = [Path(p) for p in (os.environ.get('GIT_BASH'), shutil.which('bash')) if p]
    git = shutil.which('git')
    if git:
        found += [parent / 'bin' / 'bash.exe' for parent in Path(git).resolve().parents]
    return next((p for p in found if p.is_file() and 'system32' not in str(p).lower() and 'windowsapps' not in str(p).lower()), None)


class Phone:
    """A fake phone that shows one recorded GO/END board: capture s1 (then s3) for the commands, s5 before the touch. The tools run as commands of a shell (cwd: the folder of the run)."""
    def __init__(self, folder, team, plan='s1', live='s5'):
        import fake_adb
        import fake_session
        self.root, self.state = Path(folder), Path(folder) / 'fake'
        self.run = self.root / 'run'
        self.run.mkdir(parents=True)
        self.state.mkdir()
        self.source = source = SHOTS / 'free-1218' / TEAMS[team]
        scene = dict(name=team, kind='spin', wave=1, pre=str(source / f'{plan}.png'), gate=str(source / f'{live}.png'), post=str(source / f'{live}.png'), post_mode='ends', live_exit=None,
                     options=[], plan_log=None, followup=None, pre_full=None)
        fake_adb.write_json(self.state / 'session.json', dict(version=1, session=f'free-1218-{TEAMS[team]}', battle=1, folder=str(source), created=0, scenes=[scene], taps=[], tail_view=scene['pre'],
                                                              note=fake_adb.NOTE, data_env={}))
        fake_adb.write_json(self.state / 'state.json', dict(step=0, phase='pre', tap=0, post_n=0, post_t=0, noted=False, scene=team))
        fake_session.write_launchers(self.state)
        self.env = dict(os.environ, TOS_FAKE_SESSION=f'free-1218-{TEAMS[team]}', TOS_FAKE_STATE=str(self.state), TOS_FAKE_PYTHON=sys.executable, TOS_SERIAL='FAKE0001', ANDROID_SERIAL='FAKE0001',
                        TOS_EVAL_SANDBOX='1', TOS_DRAG_OBSERVER='raw', TOS_FAKE_BLOCK_S='1', TOS_SHOTS=str(SHOTS), TOS_REVIEW=os.environ.get('TOS_REVIEW') or str(SHOTS / 'review'), PYTHONIOENCODING='utf-8',
                        PATH=str(self.state / 'bin') + os.pathsep + os.environ['PATH'], TEMP=str(self.root), TMP=str(self.root), TMPDIR=str(self.root))
        cells = SHOTS.parent / 'datasets' / 'cells'
        if cells.is_dir():
            self.env.setdefault('TOS_CELLS_DATA', str(cells))
        for name in ('TOS_FAKE_CMD', 'FREEZE_CACHE'):
            self.env.pop(name, None)

    def show(self, name):
        """The planning captures from now on are this capture of the same board."""
        import fake_adb
        session = fake_adb.read_json(self.state / 'session.json')
        session['scenes'][0]['pre'] = str(self.source / f'{name}.png')
        fake_adb.write_json(self.state / 'session.json', session)

    def type(self, line):
        """Run LINE in bash with the shell variables of the session plan ($S the tools, $P the Python, $RUN the run folder). Returns (exit, output)."""
        script = f"S='{TOOLS.as_posix()}'; P='{Path(sys.executable).as_posix()}'; RUN='{self.run.as_posix()}'\n{line}\n"
        done = subprocess.run([str(bash()), '-c', script], env=self.env, cwd=self.root, stdout=subprocess.PIPE, stderr=subprocess.STDOUT, timeout=600)
        return done.returncode, done.stdout.decode('utf-8', 'replace')

    def touches(self):
        log = self.state / 'touch.jsonl'
        return sum(json.loads(line)['kind'] == 'd' for line in log.read_text(encoding='utf-8').splitlines()) if log.is_file() else 0


def answer(code, text, touched, log):
    """What a command did, in a few words: planned (route), touch-down, or its stop text."""
    route = re.search(r'^\[TOS\] PATH=(\S+)(?:.* (\S+))?$', log, re.M)
    if touched:
        return f'touch-down (route {route[1]} to {route[2]})'
    if code == 0 and route:
        return f'planned (route {route[1]} to {route[2]})'
    noise = ('FAKE ', '[TOS]', 'DEFENDER_LIST', '  ', 'TEAM ', 'grep: ')   # grep: spin.sh looks for the plan log of a run that stopped before it was made
    lines = [line for line in text.splitlines() if line.strip() and not line.startswith(noise)]
    status_line = next((line for line in reversed(lines) if line.startswith('STATUS ')), None)
    if code == 0 and status_line:
        missed = next((line for line in lines if line.startswith('READ_NOT_RECORDED')), None)
        screen = re.search(r' screen=\S+', status_line)
        board = re.search(r' board=\S+', status_line)
        return (missed.split('. ')[0] if missed else 'read recorded') + (screen[0] if screen else '') + (board[0] if board else '')
    return 'STOP ' + (lines[-1] if lines else f'exit {code}')[:230]


READ = f'$P $S/status.py --capture --run $RUN --defender {GO_END}'


def lines_of(team):
    """[(label, [commands typed one after the other in ONE run folder])]: the last one is the one that counts."""
    extra = {'1-29': ' --team-incomplete-ok', '1-30': ' --team-incomplete-ok', '1-28': ''}[team]
    return [
        ('as written in orders 108 and 110', [f'bash $S/spin.sh $RUN g1 --dry --defender {GO_END} --team {team}']),
        ('no option', ['bash $S/spin.sh $RUN g1 --dry']),
        ('the read step', [READ]),
        ('the read step, then the name', [READ, f'bash $S/spin.sh $RUN g1 --dry --defender {GO_END}']),
        ('the team', [f'bash $S/spin.sh $RUN g1 --dry --team {team}{extra}']),
        ('the read step, then name and team', [READ, f'bash $S/spin.sh $RUN g1 --dry --defender {GO_END} --team {team}{extra}']),
        ('SEND: no option', ['bash $S/spin.sh $RUN g2']),
        ('SEND: the read step, then name and team', [READ, f'bash $S/spin.sh $RUN g2 --defender {GO_END} --team {team}{extra}']),
        ('wrong on purpose: another start', ['bash $S/spin.sh $RUN g3 --dry --start=1,1']),
    ]


def commands(a):
    if bash() is None:
        print('No Git Bash on this machine.')
        return 1
    for team in (a.team,) if a.team else TEAMS:
        for label, typed in lines_of(team):
            if a.only and a.only not in label:
                continue
            with tempfile.TemporaryDirectory(prefix='replay133-', dir=os.environ.get('TEMP'), ignore_cleanup_errors=True) as tmp:
                phone = Phone(tmp, team)
                for number, line in enumerate(typed):
                    phone.show(('s1', 's3')[number])   # the move comes after the read step: another capture of the same board
                    code, text = phone.type(line)
                    if a.verbose:
                        print(f'$ {line}\n{text}')
                name = re.search(r'\$RUN (g\d)', typed[-1])
                log = phone.run / f'{name[1]}.log' if name else None
                said = answer(code, text, phone.touches(), log.read_text(encoding='utf-8-sig', errors='replace') if log and log.is_file() else '')
            print(f'{team} | {label} | exit {code} | {said}', flush=True)
            for line in typed:
                print('      ' + line, flush=True)
    return 0


# ---- the picture of the key --------------------------------------------------------------------------------------------------------
def keys(a):
    import cv2
    import numpy as np
    import screen
    seen, over, under, frames, files = Counter(), 1.0, -1.0, 0, 0
    x1, y1, x2, y2 = screen.PREVIEW_AT
    picture = cv2.imread(str(screen.PREVIEW_KEY), cv2.IMREAD_GRAYSCALE)
    for path in sorted(SHOTS.rglob('*')):
        if path.suffix.lower() not in ('.png', '.raw') or (a.folder and a.folder not in path.as_posix()):
            continue
        files += 1
        try:
            frame = frame_of(path.relative_to(SHOTS)) if path.suffix.lower() == '.raw' else cv2.imdecode(np.fromfile(str(path), np.uint8), cv2.IMREAD_COLOR)
        except (ValueError, OSError, cv2.error):   # an empty file, a file of another tool
            continue
        if frame is None or frame.shape not in ((1170, 540, 3), (2340, 1080, 3)):
            continue
        frame = frame if frame.shape[0] == 1170 else cv2.resize(frame, (540, 1170), interpolation=cv2.INTER_AREA)
        frames += 1
        state = screen.preview_key(frame)
        seen[state or 'no key'] += 1
        crop = cv2.cvtColor(frame[y1:y2, x1:x2], cv2.COLOR_BGR2GRAY)
        if float(crop.std()) >= 1:
            score = float(cv2.matchTemplate(crop, picture, cv2.TM_CCOEFF_NORMED)[0, 0])
            if state:
                over = min(over, score)
            else:
                under = max(under, score)
    print(f'{files} files, {frames} full-size frames: ' + ', '.join(f'{n} {what}' for what, n in seen.most_common()) + f'; correlation: lowest with the key {over:.3f}, highest without it {under:.3f}')
    return 0


def main(argv=None):
    p = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter, allow_abbrev=False)
    p.add_argument('what', choices=('screens', 'commands', 'keys'))
    p.add_argument('--set', default='all', choices=('free55', 'dialogs', 'busy', 'prompts', 'all'))
    p.add_argument('--only')
    p.add_argument('--status', action='store_true')
    p.add_argument('--json')
    p.add_argument('--ocr')
    p.add_argument('--team', choices=tuple(TEAMS))
    p.add_argument('--folder')
    p.add_argument('--verbose', action='store_true')
    p.add_argument('--tree')
    a = p.parse_args(argv)
    if SHOTS is None:
        print('The recordings (free-1218) are not on this machine: set TOS_SHOTS.')
        return 1
    return dict(screens=screens, commands=commands, keys=keys)[a.what](a)


if __name__ == '__main__':
    sys.stdout.reconfigure(encoding='utf-8')
    sys.stderr.reconfigure(encoding='utf-8')
    sys.exit(main())
