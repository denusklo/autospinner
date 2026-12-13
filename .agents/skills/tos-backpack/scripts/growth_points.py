"""The tap and swipe points of the 'level up a card' route (強化合成), read from ONE tracked place (work order 81).

    growth_points.py [--version V] [--json]      print the table of the layout in use (CURRENT unless --version)

The file is .agents/skills/tos-phone-tour/layouts/<game version>/growth/points.json (the versioned layout of phone/tools/layout.py).
Every point has a name, the screen it belongs to, the check made before the tap and who sends it (growth.py or the operator).
growth.py takes every zone, fixed point, forbidden zone and tile geometry from here; a point stored in places.json or
geometry.json of the same layout (`ref`) is resolved from there, never copied. A game version without this file stops growth.py
(re-tour the route and write the file) instead of tapping old points.
"""
import argparse
import json
from pathlib import Path
import sys

HERE = Path(__file__).resolve().parent
ROOT = HERE.parents[3]
sys.path.insert(0, str(ROOT / 'phone/tools'))
import layout  # noqa: E402

KINDS = ('tap', 'longpress', 'swipe', 'key')
DRIVERS = ('growth.py', 'operator')
SCREENS = ('city', 'grid', 'detail', 'popup', 'growth', 'selector')


class PointsError(ValueError):
    pass


def _box(value, what):
    if not (isinstance(value, list) and len(value) == 4 and all(isinstance(v, int) for v in value) and value[0] < value[2] and value[1] < value[3]):
        raise PointsError(f'{what}: must be [x1, y1, x2, y2] with x1 < x2 and y1 < y2')
    return value


def _xy(value, what):
    if not (isinstance(value, list) and len(value) == 2 and all(isinstance(v, int) for v in value)):
        raise PointsError(f'{what}: must be [x, y]')
    return value


class Points:
    """points: name -> dict (resolved: xy or swipe filled from the refs); zones, forbidden, regions as in the file."""

    def __init__(self, version=None):
        self.layout = layout.load(version)
        self.version = self.layout.version
        self.path = self.layout.dir / 'growth' / 'points.json'
        if not self.path.is_file():
            raise PointsError(f'layout {self.version} has no growth/points.json: tour the 強化合成 route again and write {self.path}')
        raw = json.loads(self.path.read_text(encoding='utf-8'))
        if raw.get('version') != self.version:
            raise PointsError(f'{self.path} names version {raw.get("version")!r}, the layout is {self.version!r}')
        self.raw = raw
        self.points = {}
        for name, p in raw['points'].items():
            self.points[name] = self._resolve(name, dict(p))
        self.regions = raw['regions']
        self._check_selector(self.regions.get('selector'))
        self.zones = {name: tuple(p['zone']) for name, p in self.points.items() if p.get('zone')}
        pad = self.regions['confirm_pad']
        cx1, cy1, cx2, cy2 = _box(self.regions['confirm_button'], 'regions.confirm_button')
        self.confirm = (cx1, cy1, cx2, cy2)
        self.forbidden = {'確定 button': (cx1 - pad, cy1 - pad, cx2, cy2 + pad)}
        for name, box in raw['forbidden'].items():
            if not name.startswith('_'):
                self.forbidden[name] = tuple(_box(box, f'forbidden.{name}'))

    def _check_selector(self, sel):
        """regions.selector (work order 82): template files that exist, offsets of the four controls, the count box. Missing = the tool stops."""
        if sel is None:
            raise PointsError(f'{self.path}: regions.selector is missing (the quantity selector of a tile tap)')
        names = ('clear', 'minus', 'plus', 'max')
        if set(sel.get('templates', {})) != set(names) or set(sel.get('offsets', {})) != set(names):
            raise PointsError('regions.selector needs templates and offsets for clear, minus, plus and max')
        for name in names:
            _xy(sel['offsets'][name], f'regions.selector.offsets.{name}')
            if not (self.path.parent / sel['templates'][name]).is_file():
                raise PointsError(f'regions.selector: template {sel["templates"][name]} is missing in {self.path.parent}')
        _xy(sel['count']['offset'], 'regions.selector.count.offset')
        _xy(sel['count']['half'], 'regions.selector.count.half')
        if not isinstance(sel.get('template_half'), int) or not isinstance(sel.get('search'), dict):
            raise PointsError('regions.selector needs template_half and search')

    def _resolve(self, name, p):
        for key in ('kind', 'screen', 'driver', 'check'):
            if not p.get(key):
                raise PointsError(f'point {name}: {key} is missing')
        if p['kind'] not in KINDS or p['screen'] not in SCREENS:
            raise PointsError(f'point {name}: unknown kind {p["kind"]!r} or screen {p["screen"]!r}')
        if not any(p['driver'].startswith(d) for d in DRIVERS):
            raise PointsError(f'point {name}: the driver must be growth.py or an operator tool')
        ref = p.get('ref')
        if ref and 'places' in ref:
            found = [x for x in self.layout.places['places'] if x['name'] == ref['places']]
            if len(found) != 1:
                raise PointsError(f'point {name}: places.json has no unique place {ref["places"]!r}')
            p['xy'] = _xy(found[0]['tap'], f'places.json {ref["places"]}')
        elif ref and 'geometry' in ref:
            g = self.layout.geometry[ref['geometry']]
            x, near, far, ms = g['swipe_x'], g['swipe_to_y'], g['swipe_from_y'], g['swipe_ms']
            if ref['swipe'] == 'to_top':      # the finger moves down: the list goes to the top
                p['swipe'] = [x, near, x, far, ms]
            elif ref['swipe'] == 'forward':
                p['swipe'] = [x, far, x, near, ms]
            else:
                raise PointsError(f'point {name}: unknown swipe {ref["swipe"]!r}')
        elif p.get('xy') is not None:
            _xy(p['xy'], f'point {name}.xy')
        if p.get('zone'):
            _box(p['zone'], f'point {name}.zone')
            if p.get('xy') and not (p['zone'][0] <= p['xy'][0] <= p['zone'][2] and p['zone'][1] <= p['xy'][1] <= p['zone'][3]):
                raise PointsError(f'point {name}: xy {p["xy"]} lies outside its zone {p["zone"]}')
        if p['driver'].startswith('growth.py') and p['kind'] in ('tap', 'longpress') and not p.get('zone'):
            raise PointsError(f'point {name}: a tap that growth.py sends needs a zone')
        if p['kind'] in ('tap', 'longpress') and p['driver'] == 'operator' and p.get('xy') is None and not p.get('status'):
            raise PointsError(f'point {name}: an operator tap needs xy (or a status that says it is not recorded)')
        return p

    def xy(self, name):
        got = self.points[name].get('xy')
        if got is None:
            raise PointsError(f'point {name} has no fixed xy')
        return tuple(got)

    def point_names(self, driver):
        return [n for n, p in self.points.items() if p['driver'].startswith(driver)]


_cache = {}


def load(version=None):
    key = version or layout.current_version()
    if key not in _cache:
        _cache[key] = Points(key)
    return _cache[key]


def text(pts):
    lines = [f'layout {pts.version}: {pts.path}']
    for name, p in pts.points.items():
        where = (f'xy {tuple(p["xy"])}' if p.get('xy') else f'swipe {tuple(p["swipe"])}' if p.get('swipe')
                 else 'NOT RECORDED' if p.get('status') else 'computed from the screen')
        zone = f', zone {tuple(p["zone"])}' if p.get('zone') else ''
        lines.append(f'  {name}: {p["kind"]} on {p["screen"]}, {where}{zone}; driver {p["driver"]}')
        lines.append(f'      check: {p["check"]}')
        if p.get('status'):
            lines.append(f'      STATUS: {p["status"]}')
    for name, box in pts.forbidden.items():
        lines.append(f'  NEVER tap {name}: {box}')
    return '\n'.join(lines)


def main(argv=None):
    for stream in (sys.stdout, sys.stderr):
        if hasattr(stream, 'reconfigure'):
            stream.reconfigure(encoding='utf-8', errors='replace')
    p = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    p.add_argument('--version', help='game version of the layout (default: layouts/CURRENT)')
    p.add_argument('--json', action='store_true')
    a = p.parse_args(argv)
    try:
        pts = load(a.version)
    except (PointsError, layout.LayoutError, OSError, ValueError, KeyError) as exc:
        print(f'STOPPED: {exc}', file=sys.stderr)
        return 2
    print(json.dumps(dict(version=pts.version, points=pts.points, forbidden=pts.forbidden, regions=pts.regions), ensure_ascii=False, indent=1) if a.json else text(pts))
    return 0


if __name__ == '__main__':
    sys.exit(main())
