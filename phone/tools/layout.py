"""Versioned screen layouts of the Tower of Saviors app: tap targets, geometry and anchor crops.

A layout lives in .agents/skills/tos-phone-tour/layouts/<versionName>/ (places.json, geometry.json,
anchors.json + anchors/*.png); layouts/CURRENT names the version in use. Scripts read board geometry,
HUD regions and the PvE coin template from the layout instead of repeating numbers.

  layout.py status [--serial S] [--frame PNG] [--screen menu|pve_battle|arena_battle|auto]
  layout.py table [--write]            places table (markdown) generated from places.json
  layout.py crop FRAME NAME X Y W H --screen KIND [--margin N] [--min-score S]   cut a new anchor from a saved frame
Run `layout.py --help` for the re-tour procedure.
"""
import argparse
import json
import os
from pathlib import Path
import re
import subprocess
import sys

import cv2
import numpy as np

ROOT = Path(__file__).resolve().parents[2]
LAYOUTS = ROOT / '.agents/skills/tos-phone-tour/layouts'
SCRIPTS = ROOT / '.agents/skills/tos-phone-tour/scripts'
PACKAGE = 'com.madhead.tos.zh'
SCREEN_KINDS = ('menu', 'pve_battle', 'arena_battle')
EXIT_STALE, EXIT_UNKNOWN = 1, 2


class LayoutError(ValueError):
    pass


def current_version():
    return (LAYOUTS / 'CURRENT').read_text(encoding='utf-8').strip()


def available():
    return sorted(p.name for p in LAYOUTS.iterdir() if p.is_dir())


class Layout:
    def __init__(self, version):
        self.version = version
        self.dir = LAYOUTS / version
        if not (self.dir / 'places.json').is_file():
            raise LayoutError(f'No layout {version!r}. Available: {", ".join(available()) or "none"}.')
        self.places = json.loads((self.dir / 'places.json').read_text(encoding='utf-8'))
        self.geometry = json.loads((self.dir / 'geometry.json').read_text(encoding='utf-8'))
        path = self.dir / 'anchors.json'
        self.anchors = json.loads(path.read_text(encoding='utf-8'))['anchors'] if path.is_file() else []
        if self.geometry.get('version') != version or self.places.get('version') != version:
            raise LayoutError(f'Layout {version}: places.json/geometry.json name another version.')

    # --- geometry used by the scripts -------------------------------------------------
    @property
    def screen(self):
        return self.geometry['screen']['width'], self.geometry['screen']['height']

    def board(self):
        return self.geometry['board']

    def cell_center(self, col, row):
        b = self.board()
        return b['left'] + b['cell'] * col + b['cell'] // 2, b['top'] + b['cell'] * row + b['cell'] // 2

    def portraits(self):
        """The row of team portraits above the board (work order 88): slots, centres_x, tap_y, top, bottom, half_width."""
        return self.geometry["portraits"]

    def portrait_center(self, slot):
        """Screen point of the portrait of team SLOT (1 to 6; slot k is board column k-1, slot 6 is the ally)."""
        p = self.portraits()
        if type(slot) is not int or not 1 <= slot <= p["slots"]:
            raise LayoutError(f"Team slot {slot!r} is not 1 to {p['slots']}.")
        return p["centers_x"][slot - 1], p["tap_y"]

    def is_portrait_point(self, x, y):
        """True when (x, y) is inside the box of one of the portraits (never the board, never a button)."""
        p = self.portraits()
        return p["top"] <= y <= p["bottom"] and any(abs(x - c) <= p["half_width"] for c in p["centers_x"])

    def board_rows(self):
        """(top, bottom) pixel rows of the board in a full frame."""
        b = self.board()
        return b['top'], b['top'] + b['cell'] * b['rows']

    def region(self, name):
        """A named HUD region (x1, y1, x2, y2) in full-frame pixels."""
        return tuple(self.geometry['regions'][name])

    def anchor(self, name):
        for item in self.anchors:
            if item['name'] == name:
                return item
        raise LayoutError(f'No anchor {name!r} in layout {self.version}.')

    def anchor_image(self, name, gray=False):
        image = cv2.imread(str(self.dir / self.anchor(name)['file']))
        if image is None:
            raise LayoutError(f'Anchor image of {name!r} is missing or unreadable.')
        return cv2.cvtColor(image, cv2.COLOR_BGR2GRAY) if gray else image

    # --- anchors ----------------------------------------------------------------------
    def match(self, frame, name):
        """Template score of one anchor inside its search window: {name, score, ok, at}."""
        item = self.anchor(name)
        template = cv2.cvtColor(self.anchor_image(name), cv2.COLOR_BGR2GRAY)
        h, w = template.shape
        m = item.get('margin', 0)
        x1, y1 = max(0, item['x'] - m), max(0, item['y'] - m)
        window = cv2.cvtColor(frame[y1:item['y'] + h + m, x1:item['x'] + w + m], cv2.COLOR_BGR2GRAY)
        if window.shape[0] < h or window.shape[1] < w or float(window.std()) < 1:
            return dict(name=name, score=0.0, ok=False, at=None)
        result = cv2.matchTemplate(window, template, cv2.TM_CCOEFF_NORMED)
        _, score, _, where = cv2.minMaxLoc(result)
        return dict(name=name, score=round(float(score), 3), ok=bool(score >= item['min_score']),
                    at=[x1 + where[0], y1 + where[1]])

    def verify(self, frame, screen='auto'):
        """Check the anchors of `screen` (or of every kind with 'auto') on a full frame.
        Returns {screen, ok, anchors}; for auto, `screen` is the kind whose anchors all match, else None."""
        if frame is None or frame.shape[:2] != (self.screen[1], self.screen[0]):
            raise LayoutError(f'Expected a full {self.screen[0]}x{self.screen[1]} frame.')
        kinds = SCREEN_KINDS if screen == 'auto' else (screen,)
        reports = {k: [self.match(frame, a['name']) for a in self.anchors if a['screen'] == k] for k in kinds}
        for kind, rows in reports.items():
            if not rows:
                raise LayoutError(f'Layout {self.version} has no anchors for screen {kind!r}.')
        passing = [k for k, rows in reports.items() if all(r['ok'] for r in rows)]
        if screen == 'auto':
            return dict(screen=passing[0] if len(passing) == 1 else None, ok=len(passing) == 1,
                        anchors={k: rows for k, rows in reports.items()})
        return dict(screen=screen, ok=bool(passing), anchors=reports)


_cache = {}


def load(version=None):
    version = version or current_version()
    if version not in _cache:
        _cache[version] = Layout(version)
    return _cache[version]


def geometry():
    return load().geometry


def cell_center(col, row):
    return load().cell_center(col, row)


# --- game version ----------------------------------------------------------------------
def adb_runner(cmd):
    return subprocess.run(cmd, capture_output=True, text=True, timeout=20, encoding='utf-8', errors='replace')


def adb_prefix(serial):
    """`adb -s SERIAL` as an argv prefix, from the one seam of the phone tools (work order 69: with TOS_FAKE_SESSION the launcher of the fake
    phone, never the real adb)."""
    scripts = str(Path(__file__).resolve().parents[2] / '.agents' / 'skills' / 'tos-phone-tour' / 'scripts')
    if scripts not in sys.path:
        sys.path.append(scripts)
    import adb_seam
    return adb_seam.command(serial)


def detect_version(serial, runner=None):
    """versionName of the installed game. Read-only: `adb shell dumpsys package PACKAGE`. None if unreadable."""
    run = (runner or adb_runner)(adb_prefix(serial) + ['shell', 'dumpsys', 'package', PACKAGE])
    if run.returncode != 0:
        return None
    found = re.search(r'versionName=([0-9][0-9A-Za-z.\-]*)', run.stdout)
    return found.group(1) if found else None


def status(serial=None, frame=None, screen='auto', runner=None, version=None):
    """The state of the layout: 'current', 'stale' (version differs or an anchor fails on the stated
    screen) or 'unknown' (version unreadable, or auto screen detection matched no screen). Never taps."""
    lay = load(version)
    out = dict(layout=lay.version, game_version=None, status='current', reasons=[], screen=None, anchors=None)
    if serial:
        out['game_version'] = detect_version(serial, runner)
        if out['game_version'] is None:
            out['status'] = 'unknown'
            out['reasons'].append('game version unreadable (adb dumpsys package failed)')
        elif out['game_version'] != lay.version:
            out['status'] = 'stale'
            out['reasons'].append(f'game version {out["game_version"]} differs from layout {lay.version}')
    if frame is not None:
        report = lay.verify(frame, screen)
        out['anchors'], out['screen'] = report['anchors'], report['screen']
        if not report['ok']:
            if screen == 'auto':
                if out['status'] == 'current':
                    out['status'] = 'unknown'
                out['reasons'].append('no screen kind matched all of its anchors (not a known screen, or the layout is stale)')
            else:
                out['status'] = 'stale'
                bad = [r['name'] for r in report['anchors'][screen] if not r['ok']]
                out['reasons'].append(f'anchors failed on {screen}: {", ".join(bad)}')
    return out


# --- places table --------------------------------------------------------------------------
def places_table(lay):
    lines = [f'# City places, layout {lay.version} (generated from `layouts/{lay.version}/places.json` by `phone/tools/layout.py table --write`; do not edit)', '',
             f'Screen {lay.places["screen"]}. {lay.places["note"]}', '',
             '| Place | Tap (x,y) | From | Opens | Exit | Risk | Status |', '|---|---|---|---|---|---|---|']
    for p in lay.places['places']:
        cells = [p['name'], '{},{}'.format(*p['tap']), p['from'], p['opens'], p['exit'], p['risk'], p['status']]
        lines.append('| ' + ' | '.join(str(c).replace('|', '/') for c in cells) + ' |')
    tabs = lay.places.get('events_tabs')
    if tabs:
        lines += ['', f'## Events tabs (tap y={tabs["y"]})', '', '| Tab | x |', '|---|---|']
        lines += [f'| {name} | {x} |' for name, x in tabs['tabs'].items()]
    if lay.places.get('first_login'):
        lines += ['', '## First login dialogs', ''] + [f'- {item}' for item in lay.places['first_login']]
    return '\n'.join(lines) + '\n'


# --- cutting an anchor -----------------------------------------------------------------------
def crop_anchor(lay, frame_path, name, x, y, w, h, screen, margin=20, min_score=0.85, note=''):
    frame = cv2.imread(str(frame_path))
    if frame is None or frame.shape[:2] != (lay.screen[1], lay.screen[0]):
        raise LayoutError('Use a full-size saved frame.')
    if screen not in SCREEN_KINDS:
        raise LayoutError(f'screen must be one of {", ".join(SCREEN_KINDS)}.')
    if not (0 <= x and 0 <= y and w >= 16 and h >= 16 and x + w <= frame.shape[1] and y + h <= frame.shape[0]):
        raise LayoutError('Crop outside the frame or smaller than 16x16.')
    (lay.dir / 'anchors').mkdir(exist_ok=True)
    file = f'anchors/{name}.png'
    cv2.imwrite(str(lay.dir / file), frame[y:y + h, x:x + w])
    path = lay.dir / 'anchors.json'
    data = json.loads(path.read_text(encoding='utf-8')) if path.is_file() else {'anchors': []}
    data['anchors'] = [a for a in data['anchors'] if a['name'] != name]
    data['anchors'].append(dict(name=name, screen=screen, file=file, x=x, y=y, margin=margin, min_score=min_score,
                                source=note or str(frame_path)))
    path.write_text(json.dumps(data, ensure_ascii=False, indent=1) + '\n', encoding='utf-8')
    _cache.pop(lay.version, None)
    return load(lay.version).match(frame, name)


def main(argv=None):
    sys.path.insert(0, str(SCRIPTS))
    import helptext
    helptext.utf8_streams()
    parser = argparse.ArgumentParser(description=__doc__, epilog=helptext.text('layout'),
                                     formatter_class=argparse.RawDescriptionHelpFormatter, allow_abbrev=False)
    sub = parser.add_subparsers(dest='cmd', required=True)
    s = sub.add_parser('status', help='version + anchors check; exit 0 current, 1 stale, 2 unknown/usage')
    s.add_argument('--serial', default=os.environ.get('TOS_SERIAL'), help='adb serial (default $TOS_SERIAL); omitted = no version check')
    s.add_argument('--frame', type=Path, help='saved full PNG; anchors of --screen are matched on it')
    s.add_argument('--screen', default='auto', choices=('auto', *SCREEN_KINDS))
    s.add_argument('--layout', help='layout version (default layouts/CURRENT)')
    t = sub.add_parser('table', help='print the places table (markdown) of the current layout')
    t.add_argument('--write', action='store_true', help='write layouts/<version>/places.md')
    t.add_argument('--layout')
    c = sub.add_parser('crop', help='cut an anchor crop from a saved frame (re-tour step)')
    c.add_argument('frame', type=Path)
    c.add_argument('name')
    for field in 'xywh':
        c.add_argument(field, type=int)
    c.add_argument('--screen', required=True, choices=SCREEN_KINDS)
    c.add_argument('--margin', type=int, default=20)
    c.add_argument('--min-score', type=float, default=0.85)
    c.add_argument('--layout')
    a = parser.parse_args(argv)
    try:
        lay = load(getattr(a, 'layout', None))
        if a.cmd == 'status':
            frame = None
            if a.frame:
                frame = cv2.imread(str(a.frame))
                if frame is None:
                    raise LayoutError(f'Cannot read {a.frame}.')
            result = status(a.serial, frame, a.screen, version=lay.version)
            print(json.dumps(result, ensure_ascii=False))
            print(f'LAYOUT={result["layout"]} STATUS={result["status"]} GAME={result["game_version"]} SCREEN={result["screen"]}',
                  file=sys.stderr)
            for reason in result['reasons']:
                print('STALE: ' + reason if result['status'] == 'stale' else 'UNKNOWN: ' + reason, file=sys.stderr)
            return {'current': 0, 'stale': EXIT_STALE}.get(result['status'], EXIT_UNKNOWN)
        if a.cmd == 'table':
            text = places_table(lay)
            if a.write:
                (lay.dir / 'places.md').write_text(text, encoding='utf-8')
            else:
                print(text)
            return 0
        result = crop_anchor(lay, a.frame, a.name, a.x, a.y, a.w, a.h, a.screen, a.margin, a.min_score)
        print(json.dumps(result))
        return 0 if result['ok'] else EXIT_STALE
    except LayoutError as error:
        print(error, file=sys.stderr)
        return EXIT_UNKNOWN


if __name__ == '__main__':
    sys.exit(main())
