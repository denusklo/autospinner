"""Plan the 強化合成 selection with the least waste that never uses a reserved material. NO tapping tool exists: the
user presses every final confirm himself (docs/game/backlog.md section F). This script only prints a plan.

    growth_plan.py READ.json [--goal level|skill] [--reserve RESERVE.json] [--factor 1.0] [--json]
    growth_plan.py --need EXP --materials MATERIALS.json --attribute 火 [--goal ...]
    growth_plan.py READ.json --target-level 90 [--level-min 85 --level-max 95] [--factor 1.0]     (a level WINDOW, work order 81)

READ.json is the output of `growth_read.py --json` of ONE frame (a list with one object; a list with several frames is
refused because scroll positions can show the same rows twice). The goal is the tab of that frame: level = 距離升級至最大,
skill = 距離升級至技能最大.

Rule: choose the multiset of usable materials whose Exp total reaches the need with the SMALLEST overshoot (waste); among
those the FEWEST items (the fee grows with the item count); at most 50 kinds (the game's limit: 最多50組). An unreadable
count (null) is 0: never used. A material that is not usable (reserved) is never in the plan, even when that makes the goal
unreachable (then the plan says so and lists the shortfall).

LEVEL WINDOW (work order 81): the user may want "about Lv 90, any level from 85 to 95", not the level cap. With
--target-level (and --level-min / --level-max, default target -5 / +5; --margin N aims N levels above level-min) the plan picks the items whose Exp (x factor) puts the
card inside the window: the SMALLEST total that reaches the lower bound (Lv level-min), then the fewest items. Never an item of
7,000,000 Exp or more (value under the tile), whatever the reserve file says; when no other set reaches the window the tool says
so and stops (exit 3, no plan). Only the level tab (goal level) and ONE frame. The tool prints the predicted level, the Exp
used and the items. The screen shows only the Exp to the cap, not the Exp per level: the first guess of the item set comes from the
wiki Exp curve cached in exp_curves.json (source and rule inside; the curve is the listed total whose level range holds the card's
Exp, else --curve-total). It is NOT the truth: growth.py reads the level that the GAME shows on the fusion screen (強化詳情 panel)
after the items are selected and accepts only when that level is inside the window. Use the list with 顯示所有 OFF (the card's
colour, the 6,000,000 items on its first screen); with it ON the list is longer than the screen and only its top is read.

Reserve file (JSON, optional; defaults below):
  {"level": {"reserve_value_at_least": 5000000, "allow": [{"value": 6000000, "attribute": "card", "count": 1}]},
   "skill": {"reserve_values": [23260]},
   "tiles": [{"tab": "level", "attribute": "水", "value": 150000, "count": null}]}
 - level: every material worth reserve_value_at_least or more is reserved, except `allow` rows: that many units (count)
   of the tile with this value and attribute ("card" = the target card's attribute) may be used.
 - skill: reserve_values are skill items that are never used (default: the 23,260 items).
 - tiles: more reservations; count null = all units, a number = that many units are reserved (the rest may be used).

--factor multiplies every tile value (default 1.0 = the number under the tile is the Exp it gives). Whether the same-attribute
bonus or 強化經驗加成 changes the value under the tile is NOT verified: check the preview of the game before anything is
confirmed.
"""
import argparse
import json
from math import ceil, gcd
from pathlib import Path
import sys

import numpy as np

DEFAULT_RESERVE = {
    'level': {'reserve_value_at_least': 5_000_000, 'allow': [{'value': 6_000_000, 'attribute': 'card', 'count': 1}]},
    'skill': {'reserve_values': [23_260]},
    'tiles': [],
}
MAX_KINDS = 50
BIG_ITEM = 7_000_000      # a window plan never uses an item worth this much (value under the tile) or more


class PlanError(ValueError):
    pass


def merged_reserve(extra=None):
    out = json.loads(json.dumps(DEFAULT_RESERVE))
    for key, value in (extra or {}).items():
        if key not in out:
            raise PlanError(f'unknown reserve key {key!r}')
        out[key] = value
    return out


def usable_units(materials, goal, card_attribute, reserve):
    """[{value, attribute, owned, usable, reserved, why}] for every tile; usable = units the plan may take."""
    rules = merged_reserve(reserve)
    allowed = {}
    if goal == 'level':
        for a in rules['level'].get('allow', []):
            allowed[(a['value'], card_attribute if a['attribute'] == 'card' else a['attribute'])] = a['count']
    out = []
    for m in materials:
        owned = m.get('owned') or 0
        usable, why = owned, ''
        if m.get('owned') is None:
            usable, why = 0, 'count unreadable'
        elif goal == 'level' and m['value'] >= rules['level'].get('reserve_value_at_least', float('inf')):
            key = (m['value'], m.get('attribute'))
            take = min(owned, allowed.get(key, 0))
            allowed[key] = allowed.get(key, 0) - take
            usable, why = take, f'value {m["value"]:,} is reserved' + (f' except {take} unit' if take else '')
        elif goal == 'skill' and m['value'] in rules['skill'].get('reserve_values', []):
            usable, why = 0, f'skill item {m["value"]:,} is reserved'
        for t in rules['tiles']:
            if t.get('tab') in (None, goal) and t['value'] == m['value'] and t.get('attribute') in (None, m.get('attribute')):
                keep = owned if t.get('count') is None else t['count']
                if usable > owned - keep:
                    usable, why = max(0, owned - keep), why or 'reserved by the reserve file'
        out.append(dict(m, usable=usable, reserved=owned - usable if usable < owned else 0, why=why))
    return out


def solve(need, kinds):
    """kinds: [(value, count)] (value > 0). Smallest total >= need, then fewest items. Returns {value: count} or None."""
    if need <= 0:
        return {}
    big = [v for v, c in kinds if v >= need and c > 0]
    small = [(v, c) for v, c in kinds if v < need and c > 0]
    best_big = min(big) if big else None            # one item alone: nothing can be less wasteful if it is the smallest total
    best = None
    if small:
        g = 0
        for v, _ in small:
            g = gcd(g, v)
        vmax = max(v for v, _ in small)
        cap = (need + vmax) // g + 1                  # a minimal total is below need + the largest item used
        goal = -(-need // g)
        inf = np.iinfo(np.int32).max // 2
        dp = np.full(cap, inf, np.int32)
        dp[0] = 0
        chunks = []
        for v, c in sorted(small, reverse=True):
            c = min(c, -(-(need + vmax) // v))
            k = 1
            while c > 0:
                take = min(k, c)
                chunks.append((v, take))
                c -= take
                k *= 2
        took = []
        for v, n in chunks:
            step = v // g * n
            if step >= cap:
                took.append(None)
                continue
            cand = dp[:cap - step] + n
            better = cand < dp[step:]
            dp[step:] = np.where(better, cand, dp[step:])
            took.append((step, np.packbits(better)))
        reachable = np.nonzero(dp[goal:] < inf)[0]
        if len(reachable):
            s = goal + int(reachable[0])
            items = int(dp[s])
            chosen, at = {}, s
            for (v, n), t in zip(reversed(chunks), reversed(took)):
                if t is None:
                    continue
                step, bits = t
                if at >= step and np.unpackbits(bits, count=cap - step)[at - step]:
                    chosen[v] = chosen.get(v, 0) + n
                    at -= step
            if at != 0 or sum(v * n for v, n in chosen.items()) != s * g:
                raise PlanError('internal error: the chosen items do not add up')
            best = (s * g, items, chosen)
    if best_big is not None and (best is None or best_big <= best[0]):   # a single item also has the fewest items
        return {best_big: 1}
    return best[2] if best else None


def plan(need, tiles, goal='level', card_attribute=None, reserve=None, factor=1.0, exclude_at_least=None, one_per_tile=False):
    """tiles: [{value, attribute, owned}] -> plan dict. exclude_at_least: tiles worth this much or more are never used."""
    if need is None or need < 0:
        raise PlanError('the Exp needed is not known')
    rows = usable_units(tiles, goal, card_attribute, reserve)
    if one_per_tile:                       # a tile is tapped at most once: no second tap on a selected tile (what it does is not known)
        for m in rows:
            m['usable'] = min(m['usable'], 1)
    if exclude_at_least is not None:
        for m in rows:
            if m['value'] >= exclude_at_least and m['usable']:
                m.update(usable=0, reserved=m['owned'], why=f'window plan: an item of {exclude_at_least:,} Exp or more is never used')
    value = lambda m: int(round(m['value'] * factor))   # noqa: E731
    pool = {}
    for m in rows:
        if m['usable']:
            pool.setdefault(value(m), []).append(m)
    chosen = solve(need, [(v, sum(m['usable'] for m in ms)) for v, ms in pool.items()])
    available = sum(value(m) * m['usable'] for m in rows)
    selection, total = [], 0
    if chosen is None:
        chosen = {}
    for v, n in sorted(chosen.items(), reverse=True):
        left = n
        for m in sorted(pool[v], key=lambda m: (m.get('attribute') != card_attribute, m.get('attribute') or '')):
            take = min(left, m['usable'])
            if take:
                selection.append(dict(value=m['value'], exp_each=v, attribute=m.get('attribute'), count=take, owned=m['owned'], tile=m.get('tile')))
                total += v * take
                left -= take
        if left:
            raise PlanError('internal error: not enough units')
    reached = total >= need
    result = dict(goal=goal, need=need, factor=factor, reached=reached, total=total, waste=max(total - need, 0), items=sum(s['count'] for s in selection),
                  kinds=len(selection), selection=selection, usable_total=available, shortfall=max(need - available, 0) if not reached else 0,
                  reserved=[dict(value=m['value'], attribute=m.get('attribute'), owned=m['owned'], reserved=m['reserved'], why=m['why'])
                            for m in rows if m['why'] and m['owned']], warnings=[])
    if result['kinds'] > MAX_KINDS:
        result['warnings'].append(f'{result["kinds"]} kinds: more than the {MAX_KINDS} groups the game accepts; split the plan')
    if not reached:
        result['warnings'].append('the usable materials cannot reach the goal; nothing is selected' if not selection else 'the goal is not reached')
    if any(m.get('owned') is None for m in tiles):
        result['warnings'].append('tiles with an unreadable count were not used')
    return result


class WindowError(PlanError):
    pass


CURVES = Path(__file__).resolve().parent / 'exp_curves.json'
_curves = {}


def curves():
    """The cached wiki Exp curves (exp_curves.json: tables and the rule, with their source)."""
    if not _curves:
        _curves.update(json.loads(CURVES.read_text(encoding='utf-8')))
    return _curves


class Curve:
    """Cumulative Exp from Lv 1 for one curve (total = the Exp from Lv 1 to the cap) and where the card stands on it."""

    def __init__(self, total, cap=99):
        data = curves()
        self.total, self.cap = total, cap
        table = data['tables'].get(str(total))
        if table:
            self.table = table['cumulative_by_level_1_to_99']
        else:                                                    # the rule of the wiki, checked equal to the fetched table of 8,000,000
            self.table = [ceil(total * (level - 1) ** 2 / (cap - 1) ** 2 - 1e-9) for level in range(1, cap + 1)]
        self.source = 'wiki table' if table else 'wiki rule'

    def at(self, level):
        """Cumulative Exp needed to stand at `level` (progress 0)."""
        return self.table[level - 1]

    def level_of(self, cumulative):
        """The level reached with this cumulative Exp (the cap at the most)."""
        level = 1
        while level < self.cap and self.table[level] <= cumulative:
            level += 1
        return level


def curve_for(level_now, level_cap, exp_to_max, total=None):
    """(Curve, cumulative Exp now). The screen gives the level and the Exp to the cap, not the curve: the curve is the listed total
    for which the card's cumulative Exp (total - exp_to_max) lies inside its current level. Several candidates, or none, stop the plan;
    `total` (--curve-total) names the curve by hand."""
    if not (isinstance(level_now, int) and isinstance(level_cap, int) and 1 <= level_now < level_cap):
        raise WindowError(f'the level of the card is not known or already at the cap (Lv {level_now}/{level_cap})')
    if not exp_to_max or exp_to_max <= 0:
        raise WindowError('the Exp to the level cap is not known')
    if level_cap != curves()['max_level']:
        raise WindowError(f'the cached Exp curves are for cap {curves()["max_level"]}, the card has cap {level_cap}: no window plan')
    found = []
    for candidate in ([total] if total else curves()['totals']):
        c = Curve(candidate, level_cap)
        now = candidate - exp_to_max
        if c.at(level_now) <= now < c.at(level_now + 1):
            found.append((c, now))
    if len(found) != 1:
        raise WindowError(f'the Exp curve of the card is {"ambiguous" if found else "not known"} (Lv {level_now}, {exp_to_max:,} Exp to the cap): '
                          f'{"candidates " + ", ".join(f"{c.total:,}" for c, _ in found) + "; " if found else ""}name it with --curve-total')
    return found[0]


def predicted_level(total, level_now, level_cap, exp_to_max, curve_total=None):
    """Level after `total` more Exp on the cached curve: a first guess for the choice of items, never a measurement."""
    c, now = curve_for(level_now, level_cap, exp_to_max, curve_total)
    return c.level_of(now + total)


def plan_window(read, target_level, level_min=None, level_max=None, reserve=None, factor=1.0, margin=0, curve_total=None):
    """Window plan from ONE growth_read result (dict). The result has the keys of plan() and `window`."""
    level_min = target_level - 5 if level_min is None else level_min
    level_max = target_level + 5 if level_max is None else level_max
    if not all(isinstance(v, int) for v in (target_level, level_min, level_max)):
        raise WindowError('target_level, level_min and level_max must be whole numbers')
    if not level_min <= target_level <= level_max:
        raise WindowError(f'the window must satisfy level_min <= target_level <= level_max (got {level_min}, {target_level}, {level_max})')
    if read['tab'] != 'level':
        raise WindowError('a level window needs the 等級強化 tab (goal level)')
    t = read['target']
    now, cap, need = t['level'], t['max_level'], read['exp_to_max']
    if cap is not None and level_max > cap:
        raise WindowError(f'level_max {level_max} is above the level cap {cap}')
    c, cum_now = curve_for(now, cap, need, curve_total)
    if level_min <= now:
        raise WindowError(f'the card is Lv {now} already: the window {level_min}..{level_max} starts at or below it')
    if not isinstance(margin, int) or margin < 0 or level_min + margin > level_max:
        raise WindowError(f'--margin must be a whole number of levels from 0 to {level_max - level_min}')
    lo = c.at(level_min + margin) - cum_now             # margin 0: the lower bound of the window itself
    hi = need if level_max >= cap else c.at(level_max + 1) - cum_now - 1
    result = plan(lo, read['materials'], 'level', t['attribute'], reserve, factor, exclude_at_least=BIG_ITEM, one_per_tile=True)
    one_per_tile = result['reached'] and result['total'] <= hi
    if not one_per_tile:                   # the items do not allow one unit per tile: a plan with rows of several units (needs --tap-rule add)
        result = plan(lo, read['materials'], 'level', t['attribute'], reserve, factor, exclude_at_least=BIG_ITEM)
    window = dict(target_level=target_level, level_min=level_min, level_max=level_max, exp_lo=lo, exp_hi=hi, margin=margin, level_now=now, level_cap=cap,
                  curve_total=c.total, curve_source=c.source, one_per_tile=one_per_tile,
                  model=f'wiki Exp curve of {c.total:,} ({c.source}, exp_curves.json): a first guess; the game preview decides')
    result.update(window=window, need=need)
    result['warnings'] = [w for w in result['warnings'] if 'cannot reach the goal' not in w and 'goal is not reached' not in w]
    if result['reached'] and not one_per_tile and result['total'] <= hi:
        result['warnings'].append('the items do not allow one unit per tile: a row has several units, so a second tap on a selected tile is needed, and what it does '
                                  'is not known (growth.py runs it only with --tap-rule add, after someone has seen a second tap add a unit)')
    if result['reached'] and result['total'] > hi:
        result['warnings'].append(f'no plan: the smallest set that reaches Lv {level_min} ({result["total"]:,} Exp, {result["items"]} items, '
                                  f'model level {predicted_level(result["total"], now, cap, need, c.total)}) is already above Lv {level_max}')
        result.update(reached=False, selection=[], total=0, items=0, kinds=0, waste=0)
    elif not result['reached']:
        result['warnings'].append(f'no plan: no set of usable items (never {BIG_ITEM:,} Exp or more) reaches Lv {level_min} ({lo:,} Exp needed, '
                                  f'usable items give {result["usable_total"]:,})')
        result.update(selection=[], total=0, items=0, kinds=0, waste=0)
    else:
        result['waste'] = result['total'] - lo           # Exp above the lower bound of the window
    if result['reached']:
        window['predicted_level'] = predicted_level(result['total'], now, cap, need, c.total)
        bonus = read.get('bonus_percent')
        if factor == 1.0 and bonus:
            raw = sum(s['value'] * s['count'] for s in result['selection'])
            window['predicted_level_if_bonus'] = predicted_level(round(raw * (1 + bonus / 100)), now, cap, need, c.total)
            window['bonus_percent'] = bonus
            if not level_min <= window['predicted_level_if_bonus'] <= level_max:
                result['warnings'].append(f'if the +{bonus}% bonus is added to the items the model level is {window["predicted_level_if_bonus"]}, outside the window; '
                                          f'the first tap then shows other Exp than planned and growth.py stops (probe: exit 4): make the plan again with --factor {1 + bonus / 100:g}')
    return result


def text(r):
    w = r.get('window')
    lines = [f'goal: {r["goal"]}, need {r["need"]:,} Exp (tile values x {r["factor"]})']
    if w:
        lines = [f'goal: level window Lv {w["level_min"]}..{w["level_max"]} (target {w["target_level"]}), card Lv {w["level_now"]}/{w["level_cap"]}, '
                 f'Exp to the cap {r["need"]:,}; window = {w["exp_lo"]:,}..{w["exp_hi"]:,} Exp (tile values x {r["factor"]})']
        if r['reached']:
            lines.append('one unit per tile: no tile is tapped twice' if w.get('one_per_tile') else 'SEVERAL UNITS ON A TILE: needs --tap-rule add')
            lines.append(f'plan: {r["items"]} items in {r["kinds"]} kinds, Exp used {r["total"]:,} ({r["waste"]:,} above the lower bound); '
                         f'PREDICTED Lv {w["predicted_level"]} (first guess from the cached wiki Exp curve {w["curve_total"]:,}; the game preview decides)')
            if 'predicted_level_if_bonus' in w:
                lines.append(f'  if the +{w["bonus_percent"]}% bonus applies to the items: Lv {w["predicted_level_if_bonus"]}')
        else:
            lines.append('NO PLAN for this window')
    elif r['reached']:
        lines.append(f'plan: {r["items"]} items in {r["kinds"]} kinds, total {r["total"]:,} Exp, waste {r["waste"]:,}')
    else:
        lines.append(f'NOT REACHABLE: usable materials give {r["usable_total"]:,} Exp, short by {r["shortfall"]:,}')
    for s in r['selection']:
        lines.append(f'  {s["count"]} x {s["attribute"] or "?"} {s["value"]:,} (owned {s["owned"]})')
    for s in r['reserved']:
        lines.append(f'  not used: {s["attribute"] or "?"} {s["value"]:,} owned {s["owned"]}: {s["why"]}')
    lines += [f'WARNING: {w}' for w in r['warnings']]
    lines.append('The user presses the final 確定 himself; check target, materials, Exp and fee in the preview first.')
    return '\n'.join(lines)


def main(argv=None):
    for stream in (sys.stdout, sys.stderr):
        if hasattr(stream, 'reconfigure'):
            stream.reconfigure(encoding='utf-8', errors='replace')
    p = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    p.add_argument('read', type=Path, nargs='?', help='growth_read.py --json output of one frame')
    p.add_argument('--goal', choices=('level', 'skill'))
    p.add_argument('--need', type=int)
    p.add_argument('--materials', type=Path, help='JSON list of {value, attribute, owned}')
    p.add_argument('--attribute', help='attribute of the target card (火 水 木 光 暗)')
    p.add_argument('--reserve', type=Path)
    p.add_argument('--factor', type=float, default=1.0)
    p.add_argument('--target-level', type=int, help='level WINDOW: the level the user wants (needs READ.json of the level tab)')
    p.add_argument('--level-min', type=int, help='window: lowest accepted level (default target - 5)')
    p.add_argument('--level-max', type=int, help='window: highest accepted level (default target + 5)')
    p.add_argument('--curve-total', type=int, help='window: the Exp from Lv 1 to the cap of the card (8000000 for a 800萬 card), only when the screen does not decide it')
    p.add_argument('--margin', type=int, default=0, help='window: aim this many levels above level-min (default 0 = the lower bound itself; the level model can be off by a level or two)')
    p.add_argument('--json', action='store_true')
    a = p.parse_args(argv)
    try:
        reserve = json.loads(a.reserve.read_text(encoding='utf-8')) if a.reserve else None
        if (a.level_min is not None or a.level_max is not None) and a.target_level is None:
            raise PlanError('--level-min / --level-max need --target-level')
        if a.target_level is not None:
            if not a.read or a.need is not None or a.materials or a.goal == 'skill':
                raise PlanError('a level window needs READ.json of the level tab (no --need, --materials or --goal skill)')
            data = json.loads(a.read.read_text(encoding='utf-8'))
            if isinstance(data, list):
                if len(data) != 1:
                    raise PlanError('give the read of ONE frame (several frames can show the same rows twice)')
                data = data[0]
            result = plan_window(data, a.target_level, a.level_min, a.level_max, reserve, a.factor, a.margin, a.curve_total)
            result['warnings'] += [w for w in data.get('warnings', []) if '顯示所有' in w]
            print(json.dumps(result, ensure_ascii=False, indent=1) if a.json else text(result))
            return 0 if result['reached'] else 3
        if a.read:
            data = json.loads(a.read.read_text(encoding='utf-8'))
            if isinstance(data, list):
                if len(data) != 1:
                    raise PlanError('give the read of ONE frame (several frames can show the same rows twice)')
                data = data[0]
            goal = a.goal or data['tab']
            if goal != data['tab']:
                raise PlanError(f'the frame shows the {data["tab"]} tab; the goal {goal} needs the other tab')
            need = data['exp_to_max'] if goal == 'level' else data['skill_exp_to_max']
            tiles, attribute = data['materials'], data['target']['attribute']
            warn = [w for w in data.get('warnings', []) if '顯示所有' in w]
        else:
            if a.need is None or not a.materials:
                p.error('give READ.json, or --need and --materials')
            need, tiles, attribute, goal, warn = a.need, json.loads(a.materials.read_text(encoding='utf-8')), a.attribute, a.goal or 'level', []
        if goal == 'level' and attribute is None:
            raise PlanError('the attribute of the target card is not known: the reserve exception for its colour needs it (--attribute)')
        result = plan(need, tiles, goal, attribute, reserve, a.factor)
        result['warnings'] += warn
    except (PlanError, OSError, KeyError, ValueError) as exc:
        print(f'STOPPED: {exc}', file=sys.stderr)
        return 2
    print(json.dumps(result, ensure_ascii=False, indent=1) if a.json else text(result))
    return 0 if result['reached'] else 3


if __name__ == '__main__':
    sys.exit(main())
