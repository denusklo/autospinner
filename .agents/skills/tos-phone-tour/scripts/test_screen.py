"""Offline tests for screen readings and the optional after-tap report."""
from contextlib import redirect_stdout, redirect_stderr
import io
from concurrent.futures import ThreadPoolExecutor
import json
import os
from pathlib import Path
from shutil import copyfile, which
import subprocess
import tempfile
from unittest.mock import patch

import cv2
import numpy as np
import drag
import ocr_cache
import screen

ocr_cache.install()  # OCR model output replayed from fixtures/ocr-cache.json

SCRIPTS = Path(__file__).resolve().parent
ARCHIVE = Path(os.environ.get('TOS_SHOTS') or SCRIPTS.parents[3]/'phone/screenshots')


def row(text, x, y, score=.99):
    return text, score, x, y


def fields():
    header = [row('12,345,678', 820, 87), row('12', 760, 160), row('99', 960, 160)]
    foot = [row('123 / 456', 540, 2110), row('BATTLE', 540, 2170), row('03:49', 540, 2220)]
    full = [row('移至素材背包', 350, 290), row('911 / 905', 950, 410), row('確定', 330, 1450),
            row('取消', 750, 1450), row('5/5', 560, 1070)]
    r = screen.parse(full, header, foot)
    assert (r['title'], r['stamina'], r['regen_timer'], r['magic_stones'], r['coins'], r['backpack']) == (
        '移至素材背包', '123/456', '03:49', 12, 12345678, '911/905')
    assert r['buttons'] == ['確定','取消'] and r['arena_tickets'] is None and r['warnings'] == []
    assert screen.parse([], [], foot[:1])['stamina'] is None
    assert screen.parse([row('5/456',540,2110)], [], foot)['stamina'] is None
    assert screen.parse([], header + [row('13',760,160)], [])['magic_stones'] is None
    assert screen.parse([row('10/20',950,410)], [], [])['backpack'] is None
    for t in ('0/5', '5 / 5 1 1 1 1 1'):
        r = screen.parse([], [row('12',815,96),row(t,720,172)], [])
        assert r['arena_tickets'] == t[0]+'/5' and r['magic_stones'] == 12 and r['coins'] is None
    for t in ('5/50', '6/5', '5/51', '0/5 tickets?'):
        assert screen.parse([], [row(t,720,172)], [])['arena_tickets'] is None
    for word in screen.WARN:
        assert screen.parse([row(word,590,1550)], [], [])['warnings'] == [word]
    assert screen.parse([], header, [])['warnings'] is None
    assert screen.parse([], [row('購買',750,150)], [])['warnings'] == ['購買']
    assert '確定' not in screen.parse([row('确定购买',520,1500)], [], [])['buttons']
    r = screen.parse([row('背包上限已满',530,680), row('/905',597,1030), row('907',497,1028)], [], [])
    assert r['backpack'] == '907/905' and r['warnings'] == ['背包上限已满']
    full = [row('贵族伊莉莎白',380,50),row('生命力',130,950),row('SLv.1',950,1200)]
    assert screen.parse(full, [], [])['card_name'] == full[0][0]
    assert screen.parse(full[:1], [], [])['card_name'] is None
    # Issue #152: the leader skill tab of the page of a card has no badge SLv. Its keys at the bottom say what it is (the labels as OCR reads them on recorded pages; the third one is often missed).
    keys = [row('主動技',166,2234),row('隧長技',414,2235),row('隧伍技',662,2235)]
    for shown in (keys, keys[:2]):
        assert screen.parse(full[:2]+shown, [], [])['card_name'] == full[0][0]
    for other in ([row('隊長技能',414,2234),row('隊伍技能',662,2234)], [row(t,x,1500) for t, _, x, _ in keys], keys[:1]):   # the words of a team page, the same words at another place, one key alone
        assert screen.parse(full[:2]+other, [], [])['card_name'] is None
    assert screen.parse(full[:1]+keys, [], [])['card_name'] is None   # without the HP of the card
    assert screen.parse([row('分解',900,2060)], [], [])['selection_count'] is None
    assert screen.parse([row('分解 (2)',900,2060),row('分解已定的1張封印卡？',520,1150)], [], [])['selection_count'] is None
    print('PASS: numeric fields, conflicts, warning text, unknown values and button readings.')


def archived():
    reader = screen.engine()
    def read(file):
        return screen.inspect(screen.read_frame(ARCHIVE/file), reader)
    flow = 'cards-ocr-20261204-0302/'
    r = read(flow+'01-pack-after.png')
    assert (r['souls'],r['backpack'],r['stamina'],r['regen_timer']) == (12345,'907/905','12/345','07:56')
    for f in ['07-select-after.png', '08-dialog-after.png']:
        r = read(flow+f)
        assert r['selection_count'] == 1 and r['warnings'] == [], (f,r)
    assert read(flow+'11-clear-after.png')['selection_count'] is None
    name = read(flow+'05-detail-after.png')['card_name']
    assert screen.normalize(name) == screen.normalize('銀曉信徒'), name
    rare = ARCHIVE/'dismantle8b-20261203-000956/004-after.png'
    with patch.object(screen,'engine',return_value=reader), redirect_stdout(io.StringIO()) as out:
        assert screen.main([str(rare),'--warnings-only']) == 0
    line, = out.getvalue().splitlines()
    assert line.startswith('WARNINGS=') and any('稀有' in t for t in json.loads(line.partition('=')[2]))
    print('PASS: archived backpack souls, selection count, dialog, cleared selection, card name and rare warning.')


def capture_mock(run):
    frame = np.full((1170,540,3), 85, dtype=np.uint8)
    raw = cv2.cvtColor(frame,cv2.COLOR_BGR2RGB).tobytes()
    reader = lambda image: ([[[[100,260],[250,260],[250,305],[100,305]], '確定', .99]], None)
    with patch.dict(os.environ,TOS_SERIAL='offline-only'), patch.object(drag.sp,'Popen',side_effect=AssertionError('no ADB')), \
         patch.object(drag,'capture_ready') as ready, patch.object(drag,'capture_raw',return_value=raw) as grab, \
         patch.object(screen,'engine',return_value=reader), redirect_stdout(io.StringIO()) as out:
        assert screen.main(['--live','--run-dir',str(run),'--json']) == 0
        ready.assert_called_once_with(['adb','-s','offline-only']); grab.assert_called_once_with(['adb','-s','offline-only'])
    r = json.loads(out.getvalue()); path = Path(r['image'])
    assert path.parent == run and np.array_equal(screen.read_frame(path), frame)
    assert r == json.loads(path.with_suffix('.json').read_bytes()) and 'total' in r['timings_s']
    with patch.object(screen,'engine',return_value=lambda im:(None,None)), redirect_stdout(io.StringIO()) as out:
        assert screen.main([str(path),'--json']) == 2 and json.loads(out.getvalue())['warnings'] is None
    print('PASS: serial-pinned mock capture, paired PNG/JSON, and unreadable image.')


# The shell can execute no real device or OCR tool. Each stub records its calls.
SHELL = '''
    name=$(type -P dirname) && clock=$(type -P date) || exit 98
    PATH=/no-device-tools; hash -p "$name" dirname; hash -p "$clock" date
    sleep() { :; }
    ffmpeg() {
        if [[ $MODE == jpeg && ${!#} == *-after.jpg ]]; then return 17; fi
        : > "${!#}"
    }
    bash() { [[ $1 == */step.sh ]] || return 98; local script=$1; shift; ( source "$script" "$@" ); }
    timeout() {
        if [[ $2 == adb ]]; then
            [[ $3 == -s && $4 == offline-only ]] || return 98
            case "${*:5}" in
                'shell dumpsys power') echo power >> trace; echo 'mWakefulness=Awake';;
                'shell dumpsys window | grep mCurrentFocus')
                    echo focus >> trace
                    if [[ $MODE == lost-focus && -s s-before.png ]]; then echo 'focus other.app/mock'
                    else echo 'focus com.madhead.tos.zh/mock'; fi;;
                'exec-out screencap -p') echo capture >> trace; if [[ $MODE == png && -f tapped ]]; then return 19; fi; echo 'mock image';;
                'shell input tap 10 20'|'shell input tap 889 2234') echo tap >> trace; : > tapped
                    if [[ $MODE == dispatch ]]; then return 21; fi;;
                *) return 98;;
            esac
        else
            [[ $1 == 60 && $3 == -B && $4 == */screen.py && $5 == *-after.png && -s $5 && $6 == --warnings-only && $# == 6 && -f tapped ]] || return 98
            echo scan >> trace
            case $MODE in
                ocr-error) return 2;; timeout) return 124;; malformed) echo 'unrelated output';;
                clear) echo 'WARNINGS=[]';; *) echo 'WARNINGS=["rare"]';;
            esac
        fi
    }
    source "$0"
'''


def step_tests(run):
    shell = which('bash'); assert shell
    # Work order 60: step.sh looks for <root>/.venv/Scripts/python.exe four folders above its scripts. A builder worktree has no
    # .venv (the stubs never run it), so the test stages a copy of the two scripts with an empty stand-in for the interpreter.
    staged = run/'with-venv'
    scripts_dir = staged/'a'/'b'/'c'/'scripts'; scripts_dir.mkdir(parents=True)
    (staged/'.venv'/'Scripts').mkdir(parents=True); (staged/'.venv'/'Scripts'/'python.exe').write_bytes(b'')
    (staged/'.venv'/'Scripts'/'python.exe').chmod(0o755)   # work order 135: repo_python looks with -x; outside Windows only the mode makes a file executable
    for file in ('snap.sh','step.sh','enter.sh'):
        copyfile(SCRIPTS/file, scripts_dir/file)
    def trial(args, mode='clear', script='step.sh', scripts=scripts_dir):
        folder = Path(tempfile.mkdtemp(dir=run))
        p = subprocess.run([shell,'--noprofile','--norc','-c',SHELL,(scripts/script).as_posix(),*args],
                           cwd=folder,env={**os.environ,'TOS_SERIAL':'offline-only','BASH_ENV':'','MODE':mode},
                           capture_output=True,text=True,encoding='utf-8',timeout=120)
        trace = (folder/'trace').read_text().splitlines() if (folder/'trace').exists() else []
        return p.returncode, trace, p.stdout.splitlines(), folder
    args = ['.','s','10','20','label']
    modes = [('clear',0,1,'WARNINGS=[]'), ('warning',0,1,'WARNINGS=["rare"]'),
             ('ocr-error',0,1,'WARNINGS=unknown'), ('timeout',0,1,'WARNINGS=unknown'),
             ('malformed',0,1,'WARNINGS=unknown'), ('jpeg',17,1,'WARNINGS=["rare"]'),
             ('png',19,1,'WARNINGS=unknown'), ('dispatch',21,1,None), ('lost-focus',1,0,None)]
    # Work order 60 round 3: the modes are independent (own folder, own bash process), so they run side by side. Each one starts two Git Bash
    # processes; one after the other, a loaded machine (16 test files at once) made this file take 150 s for 7 s of work. Same asserts.
    def check_mode(spec):
        mode,code,taps,line = spec
        base,b,output,base_dir = trial(args,mode)
        scan,s,reports,folder = trial([*args,'--scan-warnings'],mode)
        assert base == scan == code and s.count('tap') == b.count('tap') == taps, (mode,base,scan,b,s)
        scanned = line is not None and mode != 'png'
        assert 'scan' not in b and [v for v in s if v != 'scan'] == b and s.count('scan') == int(scanned)
        assert not any(v.startswith('WARNINGS=') for v in output)
        assert [v for v in reports if v.startswith('WARNINGS=')] == ([line] if line else []), reports
        if scanned:
            assert s.index('tap') < len(s)-1 and s[-2:] == ['capture','scan']
        if code == 0:
            for root in (base_dir, folder):
                assert all((root/f's-{phase}.{ext}').exists() for phase in ('before','after') for ext in ('png','jpg'))
                log = (root/'actions.log').read_text()
                assert log.count('tap 10,20') == 1 and 'captured after tap' in log and 'WARNINGS=' not in log
    with ThreadPoolExecutor(len(modes)) as pool:
        for outcome in pool.map(check_mode, modes):   # an AssertionError of any mode is raised here
            pass
    isolated = run/'no-venv'/'a'/'b'/'c'/'scripts'
    isolated.mkdir(parents=True)
    for file in ('snap.sh','step.sh'):
        copyfile(SCRIPTS/file, isolated/file)
    for args_extra, warning in (([],False), (['--scan-warnings'],True)):
        code, trace, output, _ = trial([*args,*args_extra],scripts=isolated)
        assert code == 0 and trace.count('tap') == 1 and 'scan' not in trace
        assert ('WARNINGS=unknown' in output) == warning
    # Removed options must not silently become ordinary taps. Even entry rejects its old extra argument.
    for extra in (['--expect-before','dialog'], ['--expect-after','receipt'], ['--expect-stage-before=Stage'],
                  ['--scan-warnings','--scan-warnings'], ['--scan']):
        code, trace, _, folder = trial([*args,*extra]); assert code != 0 and not trace and not list(folder.iterdir())
    for label in ['--expect-before','label --expect-after title']:
        code, trace, _, _ = trial([*args[:-1],label]); assert code != 0 and not trace
    code, trace, _, _ = trial(['.','old title'],script='enter.sh'); assert code != 0 and not trace
    code, trace, _, folder = trial(['.'],script='enter.sh')
    assert code == 0 and trace.count('tap') == 1 and 'scan' not in trace and (folder/'w1.png').is_file()
    with redirect_stderr(io.StringIO()), patch.object(screen,'engine',side_effect=AssertionError('OCR started')):
        try: screen.main(['sample.png','--expect','dialog'])
        except SystemExit as e: assert e.code == 2
        else: raise AssertionError('screen.py accepted a tap expectation')
    print('PASS: optional scan changes only printed warnings. Foreground, dispatch, capture and preview exits preserved.')
    print('PASS: removed options refused before I/O; entry performed one mock tap.')


if __name__ == '__main__':
    fields(); archived()
    with tempfile.TemporaryDirectory() as tmp:
        capture_mock(Path(tmp)); step_tests(Path(tmp))
