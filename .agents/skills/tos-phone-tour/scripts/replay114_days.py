"""Work order 114 round 2: replay the defender ICON on EVERY recorded arena day, with the long-press dialog of the same wave as the truth (review 114 round 1, High).

No device, no adb. Reads the recordings of the main folder (read only). One line per frame that has a `CD` label; the table per day is  right / stop / WRONG / CHECK / no dialog:

  right      every part of the icon label is what the dialog says (the kind of the defender entry, the colour or the number that the dialog TEXT names)
  stop       the safe stops: the reading does not say the rule (`unknown`; `convert_unread`: a conversion whose crest was not read, round 3). Never counted as right
  WRONG      a part that the dialog contradicts: another kind, a colour that is not in the text, a number that is not in the text; and (round 3) a label that GOES ON with no first_no
             flag on a dialog that bans a colour in the first batch (`NO BAN`: before round 3 a bare `convert` was counted as right)
  CHECK      a named label on a dialog that the defender list does not explain (the list has no entry) and that does not name the kind: a dialog lists some skills by their icon only (the third
             icon row), so the text neither says nor contradicts it; read by a person
  loose      a frame with NO wave number in its name (a drag gate, a move picture `mN`, `wNa`): it is judged against ALL dialogs of its battle folder (a file time is no proof of the wave: a frame of
             the next wave can be older than its dialog). `loose right` fits at least one dialog of the battle
  day        the frame fits no dialog of its battle (or the battle has none recorded: the towers of the day repeat) but one dialog of the DAY (`arena-1214` has none: it takes those of 1214b and 1214c)
  loose WRONG  fits no dialog of the battle and none of the day (read by a person)
  no dialog  no dialog of the day at all (not judged)

The dialog of a wave: a frame of the same battle folder and wave number (digits of the file name) that shows the dark dialog panel (`defender_list._panel_ok`) and is a dialog file name
(`-e`, `-skill`, `t`, `tp`). What the dialogs say is kept as a TRUTH file (`fixtures/defender/day_truth.json`, made by `--write-truth`): per wave only the entry key of the defender list, the colours
and numbers that the text names and the kinds of icon that the text explains; no name and no text, so the file is safe to commit. `--write-truth` reads the dialogs by the live OCR (slow; the OCR
text is kept in the JSON file `REPLAY114_TEXTS=path` so that a second run is quick; that file holds game texts of the recordings: keep it out of the repository). A table run reads the truth file only.

    python replay114_days.py [DAY ...] [--list]      DAY = arena-1214, arena-1214b, arena-1214c, arena-1215, arena-1216, arena-1217 (default: all); the truth file is read
    python replay114_days.py --write-truth           make the truth file from the dialogs (live OCR)
    python replay114_days.py --relic                 the relic frames of the rainbow orb (no dialog: the meaning is an owner question)
Importable: `rows(day, truth)`, `judge(label, truths)`, `truth_of(body, key)`.
"""
import argparse
import json
import os
from pathlib import Path
import re
import sys

import cv2
import numpy as np

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))
import defender  # noqa: E402
import defender_list  # noqa: E402

DAYS = ['arena-1214', 'arena-1214b', 'arena-1214c', 'arena-1215', 'arena-1216', 'arena-1217']
COLOUR = {'火': 'f', '水': 'w', '木': 'g', '光': 'l', '暗': 'd', '心': 'h'}   # the OCR text is normalized to simplified Chinese: these glyphs are the same
DIALOG_NAME = re.compile(r'^(?:b\d+)?w(\d+)[a-z]?(?:-e|-skill|t|tp|tc)\d?$')
# a frame name that says its wave without doubt: the dialog frames themselves (`wN-e`, `wN-skill`, `wNt`, `wNtp`, `wNtc`, with a letter for a second defender of the wave: `w4b-e`, `w5n-e`), the
# frame after the dialog closed (`wN-x`) and the capture of the planning (`wN.ref.raw`, taken at the start of the spin: stem `wNref`). Every other name can be a frame of the NEXT wave and is judged
# loosely: `wNa` is the frame AFTER wave N in arena-1215 and the start of wave N in arena-1214b; `wN.png` is the frame after the move in arena-1217 (it shows the next defender) and a frame
# of the wave in arena-1216; `wNb`, `wNc`, `wNs`, `mN`, a drag gate and `bNwM-after.png` likewise.
WAVE_NAME = re.compile(r'^(?:b\d+)?w(\d+)(?:[a-z]?-(?:e|x|skill|icon)\d?|t|tp|tc|ref)$')
GENERIC = ('time_cut', 'combo_floor')   # a timed skill of the earlier defender that the side mark carries over (only `@side` labels and the hourglass)

# entry key -> the (kind, detail) parts the icon of that defender may be made of; COLOURS and DIGITS are what the dialog text names
FITS = {
    'n-rune-shield': lambda k, d, c, n: k == 'accumulate' and d in c,
    'clear-all-shield': lambda k, d, c, n: (k == 'clear_all' and d in c) or (k == 'light_cross' and 'l' in c),
    'shock-first-no': lambda k, d, c, n: k == 'shock' or (k == 'first_no' and d in c) or k == 'first_no_colour',
    'first-no-colour': lambda k, d, c, n: k in ('convert', 'first_no_colour') or (k == 'first_no' and d in c),   # a bare `convert` that goes on is caught by `no_ban`
    'fixed-combo-shield': lambda k, d, c, n: k == 'combo_exact' and d in n,
    'combo-side-mark': lambda k, d, c, n: k == 'combo_floor' and d in n,
    'n-colour-shield': lambda k, d, c, n: k == 'five_colour' or (k == 'colour_shield' and set(d.split(',')) <= c),
    'shape-loose': lambda k, d, c, n: k == 'puzzle',
    'shape-strict': lambda k, d, c, n: k == 'puzzle',
    'start-end': lambda k, d, c, n: k == 'start_end',
    'sticky': lambda k, d, c, n: k == 'sticky',
    'disguise-runes': lambda k, d, c, n: k == 'disguise' or (k == 'clear_all' and d == 'd'),
    'move-time-light': lambda k, d, c, n: k == 'light_cross',
    'combo-shield-8': lambda k, d, c, n: k == 'combo_floor' and d == '8',
    'weathering': lambda k, d, c, n: k == 'none',
    'tsukuyomi': lambda k, d, c, n: k in ('convert', 'first_no_colour') or (k == 'first_no' and d in c),   # round 3: a crest of ANY colour was right here
}


def shots():
    """phone/screenshots of the main folder: TOS_SHOTS, else the main folder of git (a builder worktree has no recordings)."""
    import subprocess
    found = [Path(os.environ['TOS_SHOTS'])] if os.environ.get('TOS_SHOTS') else []
    done = subprocess.run(['git', '-C', str(HERE), 'rev-parse', '--path-format=absolute', '--git-common-dir'], capture_output=True, text=True)
    if done.returncode == 0:
        found.append(Path(done.stdout.strip()).parent / 'phone' / 'screenshots')
    root = next((c for c in found if (c / 'arena-1215').is_dir()), None)
    if root is None:
        raise SystemExit('the recordings of the main folder are not found (phone/screenshots; set TOS_SHOTS)')
    return root


def frame_of(path):
    """The frame as a BGR array, or None for a file that is empty, cut short or not a picture."""
    path = Path(path)
    data = path.read_bytes()
    if path.suffix == '.raw':
        return cv2.cvtColor(np.frombuffer(data, np.uint8).reshape(1170, 540, 3), cv2.COLOR_RGB2BGR) if len(data) == 1170 * 540 * 3 else None
    return cv2.imdecode(np.frombuffer(data, np.uint8), cv2.IMREAD_COLOR) if data else None


def colours_of(body):
    """The colours that the (normalized) dialog text names: a colour glyph before 属性, 符石, 盾 (`首批消除暗属性`, `光符石护盾`)."""
    return {COLOUR[m] for m in re.findall(r'([火水木光暗心])(?:属性|符石|盾|护盾)', body)}


def numbers_of(body):
    return set(re.findall(r'\d+', body))


# a dialog that the list has no entry for: the text itself must explain the part (checked by keyword, never by a flag)
TEXT_FITS = {
    'first_no_colour': lambda d, c, b: '首批消除' in b and ('反击' in b or '回复' in b or '力变' in b),
    'first_no': lambda d, c, b: '首批消除' in b and d in c,
    'accumulate': lambda d, c, b: ('累' in b or '符石盾' in b) and d in c,   # 累積 N 粒 / 【≥6粒心符石盾】
    'convert': lambda d, c, b: '转换' in b or '变成' in b,
    'five_colour': lambda d, c, b: '同时消除' in b,
    'colour_shield': lambda d, c, b: '同时消除' in b,
    'combo_exact': lambda d, c, b: '固定' in b,
    'combo_floor': lambda d, c, b: '连击' in b,
    'puzzle': lambda d, c, b: '形状' in b,
    'sticky': lambda d, c, b: '黏附' in b or '粘' in b,
    'start_end': lambda d, c, b: '指定位置' in b,
    'shock': lambda d, c, b: '电' in b or '雷' in b,
    'clear_all': lambda d, c, b: '全消' in b or '所有' in b,
    'none': lambda d, c, b: not re.search('盾|全消|固定|累|形状|同时消除|黏|粘|指定位置|连击', b),   # an effect skill (3 turns of Light members at 0%): no shield, so no shield icon
}


def parts_of(label):
    """[(kind, detail, slot)] of a label `a:b+c@side+d:e@slot2`."""
    out = []
    for p in label.split('+'):
        base, _, where = p.partition('@')
        kind, _, detail = base.partition(':')
        out.append((kind, detail, where))
    return out


def truth_of(key, body):
    """The truth of one dialog as plain data (no text): the list key, the colours and numbers the text names, and the `kind:detail` of the icons that the TEXT explains (for a dialog the list has no entry for)."""
    colours, numbers = colours_of(body), sorted(numbers_of(body))
    text = []
    if key is None:   # only a dialog that the list does not explain needs the keyword rules; a keyed one is judged by the entry
        for kind, fits in TEXT_FITS.items():
            details = ['', *sorted(colours)] + (numbers if kind in ('combo_exact', 'combo_floor') else [])
            text += [f'{kind}:{detail}' for detail in details if fits(detail, colours, body)]
    return dict(key=key, colours=''.join(sorted(colours)), numbers=numbers, text=text)


SAFE_STOPS = ('unknown', 'convert_unread')   # the stops that say `the rule was not read`: safe, not right
BAN_KEYS = ('first-no-colour', 'tsukuyomi')   # a conversion or a crest: the dialog bans one colour in the first batch (attack 0 and counter hits)


def no_ban(parts, truth):
    """True when the label GOES ON (no part of a stop kind) without a first_no part on a dialog that bans a colour in the first batch."""
    bans = truth['key'] in BAN_KEYS or (truth['key'] is None and any(t.startswith('first_no') for t in truth['text']))
    kinds = {kind for kind, _, _ in parts}
    return bans and not kinds & {'first_no', *defender.KINDS_STOP}


def judge(label, truths):
    """(verdict, why). TRUTHS: [truth_of(...)] of the dialogs of the wave. A label is right when every part fits ONE dialog of the wave (a wave can show two defenders one after the other)."""
    parts = parts_of(label)
    if parts[0][0] in SAFE_STOPS:
        return 'stop', ''
    reasons = []
    for truth in truths:
        key, colours, numbers = truth['key'], set(truth['colours']), set(truth['numbers'])
        bad = [f'NO BAN: {label} goes on, the dialog bans {sorted(colours)} in the first batch'] if no_ban(parts, truth) else []
        for kind, detail, where in parts:
            if kind == 'time_cut' or (kind == 'combo_floor' and where == 'side'):
                continue
            if key is None:
                if f'{kind}:{detail}' in truth['text']:
                    continue
                if kind in ('first_no', 'accumulate', 'clear_all') and colours and detail not in colours:
                    bad.append(f'{kind}:{detail} contradicts the text of an unlisted dialog (it names {sorted(colours)})')
                else:   # the dialog lists some skills by their icon only (the third icon of a dialog): the text neither says nor contradicts it: read by a person
                    bad.append(f'{kind}:{detail} (the list has no entry and the text does not say it: CHECK)')
            elif not FITS[key](kind, detail, colours, numbers):
                bad.append(f'{kind}:{detail}{"@" + where if where else ""} does not fit {key} (colours in the text {sorted(colours)}, numbers {sorted(numbers)[:6]})')
        if not bad:
            return 'right', ''
        reasons.append(bad)
    if all(t['key'] is None for t in truths) and all(any('CHECK' in x for x in bad) and not any('contradicts' in x or 'NO BAN' in x for x in bad) for bad in reasons):
        return 'CHECK', '; '.join(reasons[0])
    return 'WRONG', ' | '.join('; '.join(b) for b in reasons)


def texts_path():
    return Path(os.environ['REPLAY114_TEXTS']) if os.environ.get('REPLAY114_TEXTS') else None


def dialog_text(path, store):
    """(title, body, numbers) of the dialog frame at PATH: the live OCR once, then the JSON store."""
    key = str(path)
    if key not in store:
        got = defender_list.read_dialog(frame_of(path))
        store[key] = [got.title, got.body, got.numbers, got.basis]
    return store[key]


def files_of(day):
    """[(path, folder key, wave digits or None)] of the png and raw frames of a day (not the sub folders hv and hw of arena-1215: they are board strips)."""
    root = shots() / day
    out = []
    for path in sorted(root.rglob('*')):
        if path.suffix not in ('.png', '.raw') or any(p in ('hv', 'hw') for p in path.parts) or path.name.endswith('.post.raw'):
            continue
        folder = path.parent.relative_to(root).as_posix()
        stem = path.name[:-4] if path.suffix == '.png' else path.name[:-8] + 'ref' if path.name.endswith('.ref.raw') else path.stem
        m = re.match(r'^b(\d+)w\d+', stem) if folder == 'cmd' else None
        if m:
            folder, wave = f'b{m.group(1)}', None   # a frame of the command folder: its battle is in the name, its wave is not sure
        else:
            m = WAVE_NAME.match(stem)
            wave = m.group(1) if m else None
        out.append((path, folder, wave, stem))
    return out


TRUTH_FILE = HERE / 'fixtures' / 'defender' / 'day_truth.json'


def dialogs_of(day, store):
    """{(folder, wave): [truth_of(...)]} of the recorded dialogs of a day: the live OCR (kept in STORE), the list reading its key. Slow: only `--write-truth` calls it."""
    files = files_of(day)
    dialogs = {}
    for path, folder, wave, stem in files:
        if path.suffix == '.png' and wave is not None and DIALOG_NAME.match(stem):
            frame = frame_of(path)
            if frame is None or frame.shape != (2340, 1080, 3):
                continue
            x1, y1, x2, y2 = defender_list.DIALOG_REGION
            dark, ink = defender_list._panel_ok(frame[y1:y2, x1:x2])
            if dark >= defender_list.PANEL_DARK and ink >= defender_list.TITLE_INK:
                title, body, numbers, basis = dialog_text(path, store)
                key = defender_list.name_dialog(title, body, numbers=numbers, structure=True).key
                one = truth_of(key, defender_list._norm(body))
                if one not in dialogs.setdefault((folder, wave), []):
                    dialogs[(folder, wave)].append(one)
    return dialogs


def write_truth(store, days):
    out = {}
    for day in days:
        out[day] = {f'{folder}/w{wave}': truths for (folder, wave), truths in sorted(dialogs_of(day, store).items())}
    TRUTH_FILE.write_text(json.dumps(out, ensure_ascii=False, indent=1), encoding='utf-8')
    return out


def load_truth(day):
    data = json.loads(TRUTH_FILE.read_text(encoding='utf-8'))[day]
    out = {}
    for name, truths in data.items():
        folder, wave = name.rsplit('/w', 1)
        out[(folder, wave)] = truths
    return out


DAY_GROUP = {'arena-1214': ('arena-1214b', 'arena-1214c')}   # arena-1214 has no dialog pair of its own: the same calendar day


def day_union(day):
    out = []
    for name in DAY_GROUP.get(day, (day,)):
        if TRUTH_FILE.exists():
            for truths in load_truth(name).values():
                out.extend(truths)
    return out


def rows(day, truth, exact_only=False):
    """[(path relative to the day, folder, wave, label, stop, verdict, why, key of the dialog)] of every frame with a CD label. TRUTH: {(folder, wave): [truth_of(...)]}. EXACT_ONLY leaves out
    the frames whose name does not say their wave (they are judged loosely): about half of the frames, so the test file stays short."""
    by_folder = {}
    for (folder, wave), items in truth.items():
        by_folder.setdefault(folder, []).extend(items)
    days_all = day_union(day)
    out = []
    for path, folder, wave, stem in files_of(day):
        if exact_only and wave is None:
            continue
        frame = frame_of(path)
        if frame is None or frame.shape not in ((2340, 1080, 3), (1170, 540, 3)):
            continue
        if defender.locate_cd(frame)[0] is None:
            continue
        r = defender.read(frame)
        rel = path.relative_to(shots() / day).as_posix()
        loose = wave is None
        found = by_folder.get(folder) if loose else truth.get((folder, wave))
        if found:
            verdict, why = judge(r.label, found)
            if loose and verdict in ('right', 'WRONG'):
                verdict = 'loose ' + verdict
        else:
            verdict, why = 'no dialog', ''
        if loose and verdict in ('WRONG', 'loose WRONG', 'no dialog'):   # the towers of a day repeat: try every dialog of the day
            everything = days_all
            if everything:
                v2, why2 = judge(r.label, everything)
                if v2 in ('right', 'stop'):
                    verdict, why = ('day right' if v2 == 'right' else 'stop'), ''
                elif found:
                    verdict, why = 'loose WRONG', why
                else:
                    verdict, why = 'loose WRONG', why2
        out.append((rel, folder, wave, r.label, r.stop, verdict, why, (found[0]['key'] or 'unlisted') if found else ''))
    return out


def load_store():
    p = texts_path()
    return json.loads(p.read_text(encoding='utf-8')) if p and p.exists() else {}


def save_store(store):
    p = texts_path()
    if p:
        p.write_text(json.dumps(store, ensure_ascii=False), encoding='utf-8')


def summary(table):
    count = {v: 0 for v in ('right', 'loose right', 'day right', 'stop', 'WRONG', 'loose WRONG', 'CHECK', 'no dialog')}
    for r in table:
        count[r[5]] += 1
    return count


def relic_rows():
    """[(file, label, stop, flags)] of every frame with a CD label in sat-1212/relic (the relic stage 淪喪於光芒). No dialog was recorded there: the rainbow orb on wave 5 is the SAME picture as the
    disguise icon of 黑嘉嘉 and what the skill says is an owner question; the reading must be a stop with no flag (`disguise`, `unknown`)."""
    out = []
    for path in sorted((shots() / 'sat-1212' / 'relic').rglob('*')):
        if path.suffix not in ('.png', '.raw') or path.name.endswith('.post.raw'):
            continue
        frame = frame_of(path)
        if frame is None or frame.shape not in ((2340, 1080, 3), (1170, 540, 3)) or defender.locate_cd(frame)[0] is None:
            continue
        r = defender.read(frame)
        out.append((path.name, r.label, r.stop, list(r.flags)))
    return out


def main(argv=None):
    p = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    p.add_argument('days', nargs='*')
    p.add_argument('--list', action='store_true', help='print every frame, not only the ones that are not right')
    p.add_argument('--relic', action='store_true')
    p.add_argument('--write-truth', action='store_true', help='make fixtures/defender/day_truth.json from the dialogs (live OCR)')
    a = p.parse_args(argv)
    sys.stdout.reconfigure(encoding='utf-8')
    if a.relic:
        table = relic_rows()
        for name, label, stop, flags in table:
            if a.list or 'disguise' in label:
                print(f'sat-1212/relic/{name:34} {label:40} {"stop" if stop else "go  "} flags={flags}')
        hist = {}
        for _, label, stop, flags in table:
            hist[label] = hist.get(label, 0) + 1
        print('== relic frames with a CD label:', len(table), hist, '| disguise frames that go on or carry a flag:', [r for r in table if 'disguise' in r[1] and (not r[2] or r[3])])
        return 0
    if a.write_truth:
        store = load_store()
        out = write_truth(store, a.days or DAYS)
        save_store(store)
        print('truth written:', {d: len(v) for d, v in out.items()})
        return 0
    total = {}
    for day in (a.days or DAYS):
        table = rows(day, load_truth(day))
        count = summary(table)
        for row in table:
            if a.list or row[5] in ('WRONG', 'loose WRONG', 'CHECK'):
                print(f'{day}/{row[0]:34} w{row[2]} {row[3]:50} {"stop" if row[4] else "go  "} {row[5]:9} {row[7]} {row[6]}')
        print(f'== {day}: {count}')
        for k, v in count.items():
            total[k] = total.get(k, 0) + v
    print('== all days:', total)
    return 1 if total.get('WRONG') or total.get('loose WRONG') else 0


if __name__ == '__main__':
    sys.exit(main())
