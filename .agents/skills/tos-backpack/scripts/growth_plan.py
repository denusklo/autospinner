"""Plan the 強化合成 selection with the least waste that never uses a reserved material. NO tapping tool exists: the
user presses every final confirm himself (docs/game/backlog.md section F). This script only prints a plan.

    growth_plan.py READ.json [--goal level|skill] [--reserve RESERVE.json] [--factor 1.0] [--json]
    growth_plan.py --need EXP --materials MATERIALS.json --attribute 火 [--goal ...]

READ.json is the output of `growth_read.py --json` of ONE frame (a list with one object; a list with several frames is
refused because scroll positions can show the same rows twice). The goal is the tab of that frame: level = 距離升級至最大,
skill = 距離升級至技能最大.

Rule: choose the multiset of usable materials whose Exp total reaches the need with the SMALLEST overshoot (waste); among
those the FEWEST items (the fee grows with the item count); at most 50 kinds (the game's limit: 最多50組). An unreadable
count (null) is 0: never used. A material that is not usable (reserved) is never in the plan, even when that makes the goal
unreachable (then the plan says so and lists the shortfall).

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
from math import gcd
from pathlib import Path
import sys

import numpy as np

DEFAULT_RESERVE = {
    'level': {'reserve_value_at_least': 5_000_000, 'allow': [{'value': 6_000_000, 'attribute': 'card', 'count': 1}]},
    'skill': {'reserve_values': [23_260]},
    'tiles': [],
}
MAX_KINDS = 50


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


def plan(need, tiles, goal='level', card_attribute=None, reserve=None, factor=1.0):
    """tiles: [{value, attribute, owned}] -> plan dict."""
    if need is None or need < 0:
        raise PlanError('the Exp needed is not known')
    rows = usable_units(tiles, goal, card_attribute, reserve)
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


def text(r):
    lines = [f'goal: {r["goal"]}, need {r["need"]:,} Exp (tile values x {r["factor"]})']
    if r['reached']:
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
    p.add_argument('--json', action='store_true')
    a = p.parse_args(argv)
    try:
        reserve = json.loads(a.reserve.read_text(encoding='utf-8')) if a.reserve else None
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
