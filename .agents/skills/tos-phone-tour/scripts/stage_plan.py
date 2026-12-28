"""Validate a stage plan offline. --schema prints its JSON Schema. No device imports."""
import argparse
import helptext
import json
import mechanics
import play_sheet
from pathlib import Path
import re

PLANS = Path(__file__).resolve().parents[1] / 'plans'
TARGET = r'(?:0?[1-9]|[1-9][0-9])\+?'
COLORS = r'(?:[wfgldh](?:,[wfgldh])*|(?:water|fire|wood|light|dark|heart)(?:,(?:water|fire|wood|light|dark|heart))*)'
# Intersection of spin.sh and autospin.js --turn-frame. Never forward a shell command.
FLAGS = {'first-combos': f'(?:max|{TARGET})', 'first-attr-combos': TARGET, 'first-runes': TARGET,
         'first-wave-no': COLORS, 'first-wave-have': COLORS, 'clear-all': COLORS,
         # Work order 61: enhanced colours that must clear in the first batch; rows where a touch ends the move (enemy shot rows).
         'first-wave-have-enhanced': COLORS, 'stop-rows': r'[0-4](?:,[0-4]){0,4}',
         'one-touch': 'yes',   # issue #170 (黏腐之軌): the second touch of a rune ends the move, so the route enters no cell two times. Typed for spin.sh and turn.py: --one-touch, without a value
         'beam': r'[0-9]{2,4}', 'max-path': r'[0-9]{1,2}',
         # Work order 44: a colour the enemy blocks for this turn (never cleared, every batch); a colour of locked runes
         # to avoid clearing in every batch (soft, penalty per rune). turn.py also sets both itself from the marks it sees.
         'no-solvable': COLORS, 'avoid-clear': COLORS, 'avoid-clear-penalty': r'[0-9]{1,2}',
         # Work order 74: what the wave wants done with the glass-shield (加護) runes: the decision comes from the enemy skill of the wave.
         # clear_all (every shielded rune dissolves in the first batch), keep_one / keep:N (at least N stay after the drag), clear_none (none dissolves).
         # A wave field only (not in `defaults`): turn.py and spin_one.py stop with plan_handoff:shield_decision when shielded runes are on the board and the wave has none.
         'shield-rule': r'(?:clear_all|keep_one|keep:[1-9]|clear_none)'}


def obj(properties, required=None):
    return dict(type='object', properties=properties, additionalProperties=False,
                required=list(properties) if required is None else required)


def arr(items, minimum=0): return dict(type='array', items=items, minItems=minimum)
def num(low, high): return dict(type='integer', minimum=low, maximum=high)
def string(pattern): return dict(type='string', pattern='^'+pattern+'$')


TEXT = string(r'[^\s\x00-\x1f][^\x00-\x1f]{0,399}')
SOLVER = obj({key:string(pattern) for key,pattern in FLAGS.items()}, [])
MODES = ['ordinary','agent','puzzle-dry','freeze-weather','freeze-orbs']
SKILL = obj(dict(id={'type':['integer','null'],'minimum':1}, rule=TEXT,
                 requirement={'type':'string','enum':['first-water-fire-wood','enhanced-water-fire-wood']}), ['id','rule'])
WAVE = obj(dict(wave=num(1,99), enemies=arr(TEXT), skills=arr(SKILL),
                mode=dict(type='string', enum=MODES), solver=SOLVER, min_hp_percent=num(1,100),
                untouchable=arr(TEXT), skills_to_use=arr(TEXT), note=TEXT))
# Optional result gate, not a solver flag. Version 1 plans without it remain valid.
WAVE['properties']['min_total_combos']=num(1,99)
# Work order 75: optional enemy mechanics of the wave (aura, flow, replace, l-shield, spirit): rules in mechanics.py, all inert without the field.
WAVE['properties']['mechanics']=mechanics.schema(obj, arr, num, string, TEXT)
# Work order 89: the 心動值 engine of a stage plan (team 1-29: stages 諸神的決裂 夢魘級, 為歌姬獻上喝采 地獄級). Everything here is optional and inert for the older plans.
# Plan field `engine`: the entry checks, the base touch flags and the stop rules. Wave field `heart`: variants (random first wave, W3 enemy), bars (hits needed),
# moves (casts in order, hearts, launch slots and order, planner flags) and HAND conditions. turn.py does not send a cast: the casts are INSTRUCTIONS for the operator
# (a portrait tap and a selection prompt stay with the operator); `heart_run.py` prints them and plans the two-phase route. See docs/game/touch-route.md.
CAST_ACTIVES = ['聖潔約會', '鏖殺公', '冰結傀儡', '數據解析', '最後之劍']   # work order 94 (issue #28): 最後之劍 is a cast of the main line
CAST = obj(dict(active=dict(type='string', enum=CAST_ACTIVES), target=TEXT, note=TEXT), ['active', 'target'])
HEARTS = string(r'[0-9]{1,4}/[0-9]{1,4}/[0-9]{1,4}')   # hearts of the columns 0, 1 and 5 (slot 1, slot 2 and the ally 十香) that the planner starts from, AFTER the casts
LAUNCH_FLAGS = obj(dict(min_groups=num(1, 9), tap_short_max=num(0, 3)), [])
VARIANT = obj(dict(label=TEXT, enemies=arr(TEXT), rules=arr(TEXT), must_die_in_move=num(1, 20), note=TEXT), ['label', 'enemies', 'rules'])
BAR = obj(dict(bar=num(1, 3), hp_trillions=num(1, 99999), enemies=num(1, 5), hits=num(1, 9), skills=arr(TEXT), danger=arr(TEXT), note=TEXT), ['bar', 'hp_trillions', 'enemies', 'hits', 'skills'])
MOVE = obj(dict(bar=num(1, 3), casts=arr(CAST), hearts=HEARTS, target=num(100, 1000), launch=arr(num(1, 6)), launch_flags=LAUNCH_FLAGS,
                route=dict(type='string', enum=['two-phase', 'touch-route', 'hand']), solver=SOLVER, kills=dict(type='boolean'), expect=TEXT, hand=arr(TEXT), note=TEXT, no_drag=dict(type='boolean'), touch_cols=arr(string(r'[0-5]:[0-9]{1,3}(?:,[0-5]:[0-9]{1,3}){0,5}'), 1)),
           ['bar', 'casts', 'hearts', 'target', 'launch', 'route', 'solver', 'kills', 'expect'])
HEART = obj(dict(variants=arr(VARIANT), bars=arr(BAR, 1), moves=arr(MOVE, 1), hand=arr(TEXT), stop=arr(TEXT)), ['bars', 'moves'])
WAVE['properties']['heart'] = HEART
# Work order 94: the play sheet (play_sheet.py): optional, checked by `stage_plan.py check FILE [--entry]`.
WAVE['properties']['sheet'], PLAN_SHEET = play_sheet.schema(obj, arr, num, string, TEXT)
ENGINE = obj(dict(entry=arr(TEXT, 1), base_flags=arr(string(r'--[a-z][a-z0-9-]*(?:[ =][A-Za-z0-9:,.+_-]+)?'), 1), tap_flags=arr(string(r'--[a-z][a-z0-9-]*(?:[ =][A-Za-z0-9:,.+_-]+)?')),
                  gauge_min=num(0, 300), stop=arr(TEXT, 1), hand=arr(TEXT), never=arr(TEXT), after_clear=arr(TEXT)),
                 ['entry', 'base_flags', 'gauge_min', 'stop', 'never'])

# Work order 44: enemy skill text -> the rule of the mark it causes, so the agent does not improvise. Optional
# field `skill_rules` of a plan (the arena template carries DEFAULT_RULES). `rule_for(text)` returns the matches.
RULES = ['locked', 'no_solvable', 'start_end', 'shield']
SKILL_RULE = obj(dict(pattern=TEXT, rule=dict(type='string', enum=RULES), action=TEXT))
DEFAULT_RULES = [
    dict(pattern=r'鎖定.*符石|locks? .*runes?|locked rune', rule='locked',
         action='Lock glow on every rune of the colour (state locked). turn.py and spin.sh read it and set --avoid-clear=COLOUR with the largest penalty; a plan never clears a locked rune (limit 0, owner decision of 2026-12-22: plan_handoff:locked_runes_cleared:N is a HAND). In the game each locked rune cleared = team attack -20%.'),
    dict(pattern=r'不能消除|無法消除|cannot be cleared|can.?t be cleared', rule='no_solvable',
         action='Grey no-entry sign on every rune of the colour (state no_solvable), it moves WITH the rune. turn.py reads it and sets --no-solvable=COLOUR (never cleared in any batch). Do not type the board with x tokens (cell based, wrong).'),
    dict(pattern=r'指定起點|始終盾|起點.*終點|start.*end', rule='start_end',
         action='GO tag = the drag must START there, red spikes = it must END there (states go and end; they move every turn). turn.py reads both and sets --start and --end. Typed plans: drag.py accepts them only on a route from GO to END.'),
    # Work order 74: the glass shield (加護) is ONE state; its decision belongs to the wave. The text says which of the three it is.
    dict(pattern=r'加護|glass shield', rule='shield',
         action='Glass shield (state blessed): it always dissolves when matched in three; THIS skill text decides what the plan does. Set the wave solver field shield-rule: clear_all (dissolve all in the first batch), keep_one or keep:N (dissolve some, keep at least N), clear_none (dissolve none). Without it turn.py stops with plan_handoff:shield_decision.'),
]


def rule_for(text):
    """Rules (name, action) whose pattern matches the enemy skill TEXT, from DEFAULT_RULES. No match = no known rule."""
    return [(r['rule'], r['action']) for r in DEFAULT_RULES if re.search(r['pattern'], text or '', re.I)]


SCHEMA = obj(dict(version=dict(type='integer',enum=[1]), id=string(r'[a-z][a-z0-9-]{0,47}'),
                  kind=dict(type='string',enum=['pve','arena']), name=TEXT, path=arr(TEXT,1),
                  cost=obj({k:num(0,999999999) for k in ('stamina','coins','tickets')}), team=TEXT, helper=TEXT,
                  sources=arr(TEXT,1), preview=arr(TEXT,1), defaults=SOLVER, waves=arr(WAVE,1), skill_rules=arr(SKILL_RULE),
                  move_time_ms=num(1000,60000),
                  # Work order 87: the team profile of the stage (teams/ID.json; stage_plan.load checks that it exists) and the plan's own request to relax the PROVEN ignores of that team (default: the strict demand).
                  team_profile=string(r'[a-z0-9][a-z0-9-]{0,47}'), use_team_ignores=dict(type='boolean'), engine=ENGINE, sheet=PLAN_SHEET),
             ['version','id','kind','name','path','cost','team','helper','sources','preview','defaults','waves'])



def check(value, schema, path):
    """Check the closed subset of JSON Schema keywords used above."""
    kind={str:'string', dict:'object', list:'array', int:'integer', bool:'boolean', type(None):'null'}.get(type(value))
    types=schema['type']; types=types if isinstance(types,list) else [types]
    if kind not in types or ('enum' in schema and value not in schema['enum']): raise ValueError(f'{path}: invalid type or value')
    if kind=='string' and 'pattern' in schema and not re.fullmatch(schema['pattern'],value,re.ASCII): raise ValueError(f'{path}: invalid text')
    if kind=='integer' and not schema.get('minimum',value)<=value<=schema.get('maximum',value): raise ValueError(f'{path}: outside range')
    if kind=='array':
        if len(value)<schema['minItems']: raise ValueError(f'{path}: missing entries')
        for i,v in enumerate(value): check(v,schema['items'],f'{path}[{i}]')
    if kind=='object':
        if set(schema['required'])-value.keys() or value.keys()-schema['properties'].keys(): raise ValueError(f'{path}: missing or unknown field')
        for k,v in value.items(): check(v,schema['properties'][k],f'{path}.{k}')


def unique(pairs):
    result={}
    for k,v in pairs:
        if k in result: raise ValueError('Duplicate JSON key: '+k)
        result[k]=v
    return result


def load(path):
    plan=json.loads(path.read_text(encoding='utf-8-sig'),object_pairs_hook=unique)
    check(plan,SCHEMA,'plan')
    if 'team_profile' in plan:
        import team_profile   # lazy: team_profile imports this module
        if not team_profile.exists(plan['team_profile']): raise ValueError(f"team_profile {plan['team_profile']!r}: no such file in teams/ (team_profile.py new ID --kind slot writes a stub)")
    if plan.get('use_team_ignores') and 'team_profile' not in plan: raise ValueError('use_team_ignores needs team_profile')
    for r in plan.get('skill_rules',[]):
        try: re.compile(r['pattern'])
        except re.error as exc: raise ValueError('skill_rules: invalid pattern: '+str(exc)) from exc
    for i,w in enumerate(plan['waves'],1):
        if w['wave']!=i: raise ValueError('List each wave once, in order, starting at 1.')
        if 'shield-rule' in plan['defaults']: raise ValueError('shield-rule is a decision of one wave (the enemy skill of that wave): put it in the solver block of the wave, not in defaults.')
        flags=plan['defaults'] | w['solver']
        if 'first-runes' in flags and flags.keys() & {'first-combos','first-attr-combos'}: raise ValueError('Conflicting rune and combo targets.')
        if 'max-path' in flags and int(flags['max-path'])==0: raise ValueError('A move limit must be positive.')
        if w['mode']=='ordinary' and (w['skills_to_use'] or w['untouchable']): raise ValueError('Special cells and agent skills require handoff.')
        if w['mode']=='ordinary':
            ids={s['id'] for s in w['skills'] if s['id'] is not None}
            if ids-{1926,3248}: raise ValueError(f'Wave {i}: unsupported enemy skill ID requires handoff.')
            if 1926 in ids and not {'g','wood'}.intersection(flags.get('first-wave-no','').split(',')):
                raise ValueError('Skill 1926 requires first-batch Wood exclusion.')
            for skill in w['skills']:
                req=skill.get('requirement')
                if req=='enhanced-water-fire-wood' or (skill['id'] is None and req is None):
                    raise ValueError(f'Wave {i}: this shield requires handoff.')
                if req=='first-water-fire-wood':
                    have=set(flags.get('first-wave-have','').split(','))
                    if not ({'w','f','g'}<=have or {'water','fire','wood'}<=have):
                        raise ValueError('The three-color shield requires first-batch Water, Fire, and Wood.')
            if 3248 in ids and w.get('min_total_combos',0)<6: raise ValueError('Skill 3248 requires at least six total combos.')
        mechanics.validate(w, flags, i, plan["kind"])
        check_heart(plan, w, i)
        if plan['kind']=='arena' and w['mode'].startswith('freeze-'): raise ValueError('Never use a freeze probe in the arena.')
    play_sheet.validate(plan)
    return plan


def check_heart(plan, w, i):
    """Work order 89: consistency of the engine fields (wave field `heart`, plan field `engine`) with each other and with the team profile. Raises ValueError."""
    h = w.get('heart')
    if h is None: return
    if 'engine' not in plan: raise ValueError(f'Wave {i}: a heart block needs the plan field engine.')
    if 'team_profile' not in plan: raise ValueError(f'Wave {i}: a heart block needs team_profile (the attackers, the cap and the casts come from its engine block).')
    if w['mode'] != 'agent': raise ValueError(f'Wave {i}: a heart wave is played with the operator: mode agent.')
    import team_profile   # lazy, as in load
    eng = team_profile.load(team_profile.path_of(plan['team_profile'])).get('engine')
    if eng is None: raise ValueError(f"team_profile {plan['team_profile']!r} has no engine block.")
    slots = set(eng['attackers']['slots']); cap = eng['touch']['cap']; ally_cap = 1000 if eng['attackers']['ally_slot'] in slots else cap
    bars = {b['bar'] for b in h['bars']}
    if sorted(bars) != list(range(1, len(bars) + 1)): raise ValueError(f'Wave {i}: bars are numbered 1, 2, ... once each.')
    seen = set(); last = {}
    for j, m in enumerate(h['moves'], 1):
        where = f'Wave {i} move {j}'
        if m['bar'] not in bars: raise ValueError(f'{where}: bar {m["bar"]} is not listed in bars.')
        if m['bar'] < max(seen, default=1): raise ValueError(f'{where}: moves are listed in bar order.')
        seen.add(m['bar']); last[m['bar']] = j
        if not set(m['launch']) <= slots or len(set(m['launch'])) != len(m['launch']): raise ValueError(f'{where}: launch slots must be distinct attacker slots {sorted(slots)}.')
        if m['target'] > ally_cap or (m['target'] > cap and not m['launch']): raise ValueError(f'{where}: target above the cap.')
        a, b, c = (int(x) for x in m['hearts'].split('/'))
        if max(a, b) > cap or c > ally_cap: raise ValueError(f'{where}: hearts above the cap.')
        for k in m['casts']:
            if k['active'] not in {x['name'] for x in eng['proven_actives']}: raise ValueError(f'{where}: cast {k["active"]} is not a proven active of the team.')
        flags = plan['defaults'] | w['solver'] | m['solver']
        if 'first-runes' in flags and flags.keys() & {'first-combos', 'first-attr-combos'}: raise ValueError(f'{where}: conflicting rune and combo targets.')
        if m['route'] == 'hand' and not m['hand']: raise ValueError(f'{where}: a hand move names its reason (hand).')
        if m['route'] == 'touch-route':   # work order 94 round 3 (review 94 H): where the steps go IS the main line: the columns of the launch slots, then column 5 (the farm of 十香)
            if not m.get('touch_cols') and 'sheet' in w: raise ValueError(f'{where}: a touch-route move names touch_cols (the --touch-cols candidates, tried in order: the first plan without ABORT, short or ERROR is sent).')
            later = [x for n, v in enumerate(plan['waves'][i - 1:], i) for k, x in enumerate(v.get('heart', {}).get('moves', []), 1) if (n, k) >= (i, j)]
            allowed = {s - 1 for x in later for s in x['launch']} | {5}   # issue #163: the launch slots of this move, those of a later one (the bank), and the farm
            gain = eng['touch']['gain_per_step']
            for cand in m.get('touch_cols', []):
                pairs = [(int(c), int(n)) for c, n in (x.split(':') for x in cand.split(','))]
                if len({c for c, _ in pairs}) != len(pairs) or 5 not in {c for c, _ in pairs} or not {c for c, _ in pairs} <= allowed or sum(n for _, n in pairs) > 100:
                    raise ValueError(f'{where}: touch_cols {cand!r}: only the columns of the slots that this move or a later one launches and column 5, each once, column 5 always (the farm), at most 100 steps.')
                ok, slot = play_sheet.launch_columns_ok(m, cand, gain)
                if not ok:
                    raise ValueError(f'{where}: touch_cols {cand!r}: slot {slot} starts from {m["hearts"]} and cannot reach {m["target"]} hearts with these steps: it would fire no launch (the planner still says ok).')
        if m.get('no_drag'):   # work order 94 round 2: the cast itself kills (最後之劍): no drag, no launch
            if '最後之劍' not in [k['active'] for k in m['casts']] or m['launch'] or not m['kills']:
                raise ValueError(f'{where}: a no_drag move casts 最後之劍, launches nothing and kills.')
    if set(last) != bars: raise ValueError(f'Wave {i}: every bar needs at least one move.')
    for b in h['bars']:
        if not h['moves'][last[b['bar']] - 1]['kills']: raise ValueError(f'Wave {i} bar {b["bar"]}: its last move must be the one that kills.')
        launched = sum(10 if m.get('no_drag') else len(m['launch']) for m in h['moves'] if m['bar'] == b['bar'])   # 最後之劍: 10 x 100兆
        if launched < b['hits']: raise ValueError(f'Wave {i} bar {b["bar"]}: {launched} launches planned, {b["hits"]} hits needed.')
    for v in h.get('variants', []):
        if 'must_die_in_move' in v and v['must_die_in_move'] > len(h['moves']): raise ValueError(f'Wave {i}: variant {v["label"]!r}: must_die_in_move is beyond the moves.')


def handoff(plan,w):
    # Work order 56: a puzzle wave carries its combo floor (plan field min_total_combos, else 5 as for Pandora); the puzzle
    # planner steps down from it (N+, ..., 3+, shape only) and prints PUZZLE_FLOOR=.
    floor = f" [puzzle floor: --min-total-combos {w.get('min_total_combos', 5)}, no --first-combos; work order 70: add --combo-policy auto --max-moves N for 7+ first]" if w['mode']=='puzzle-dry' else ''
    return f"plan_handoff:{plan['id']}:W{w['wave']}:{w['mode']}: {w['note']}{floor}{mechanics.note(w)}"


def fields_summary():
    def line(name, spec):
        kind = spec.get('enum') or spec.get('type')
        low = f" {spec['minimum']}..{spec['maximum']}" if 'maximum' in spec else ''
        return f'  {name}: {kind}{low}'
    out = ['STAGE FIELDS (all required; unknown fields are refused)']
    out += [line(k, v) for k, v in SCHEMA['properties'].items()]
    out += ['  (move_time_ms is optional: the move time of the stage in ms, default 5000; with the touch profile it gives the route limit in cells, see touch_profile.max_moves)']
    out += ['  (team_profile is optional: the id of teams/ID.json, see team_profile.py; use_team_ignores is optional: true = relax the PROVEN ignores of that team, default strict)']
    out += ['  (skill_rules is optional: [{pattern, rule: locked|no_solvable|start_end, action}] maps enemy skill text to the rule of its mark; see rule_for)']
    out += ['WAVE FIELDS (min_total_combos and mechanics are optional; mechanics: aura, flow, replace, l-shield (its `shape`: L, T or +), spirit, see mechanics.py and docs/game/mechanics-plan.md)']
    out += [line(k, v) for k, v in WAVE['properties'].items()]
    out += ['SOLVER KEYS (string values): ' + ', '.join(FLAGS) + ' (shield-rule: a wave only, never defaults)', 'Validate: stage_plan.py [PLAN.json ...] (no path = all plans); --schema prints the JSON Schema.', '']
    return chr(10).join(out) + chr(10)


def resolve(ref):
    path=Path(ref)
    return path if path.is_file() else PLANS/f'{ref}.json'


def sheet_main(argv):
    """Work order 94: `check FILE [--entry]` and `stops LOG [--plan FILE] [--after TEXT] [--append]` (play_sheet.py). Exit 0 ok, 1 refused."""
    helptext.utf8_streams()
    p=argparse.ArgumentParser(prog='stage_plan.py', description=play_sheet.__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    sub=p.add_subparsers(dest='cmd', required=True)
    c=sub.add_parser('check', help='validate the plan and its play sheet; --entry refuses an incomplete sheet')
    c.add_argument('file'); c.add_argument('--entry', action='store_true', help='refuse (exit 1) unless every wave of the sheet is complete')
    c.add_argument('--stage-info', type=Path, metavar='STAGE-INFO.json', help='the stage reading (stage_info.py): every skill title in it must be in a mechanic of its wave; without it the titles are only the writer\'s list')
    t=sub.add_parser('stops', help='count the STOP / HAND / WAIT lines of a run log and print `STOPS n`')
    t.add_argument('log', type=Path); t.add_argument('--plan', help='a plan id or path: the expected stops of its sheet are printed with the count')
    t.add_argument('--after', metavar='TEXT', help='count only the lines after the last line that contains TEXT (the start of the run); default: the lines after the last STOPS line')
    t.add_argument('--whole', action='store_true', help='count the whole log')
    t.add_argument('--append', action='store_true', help='append the line `HH:MM:SS STOPS n ...` to the log')
    a=p.parse_args(argv)
    if a.cmd=='check':
        try: plan=load(resolve(a.file))
        except (ValueError,OSError) as exc: print(f'REFUSED: {a.file}: {exc}'); return 1
        print(play_sheet.render(plan))
        info=None
        if a.stage_info:
            try: info=json.loads(a.stage_info.read_text(encoding='utf-8-sig'))
            except (OSError,ValueError) as exc: print(f'REFUSED: {a.stage_info}: {exc}'); return 1
        problems=play_sheet.entry_problems(plan,info)
        for line in play_sheet.reading_notes(plan,info): print(line)
        if info is not None:
            for line in play_sheet.stage_reading_problems(plan,info): print(f'  - {line}')   # render() does not know the reading
        if a.entry and problems:
            print(f'ENTRY REFUSED: {len(problems)} problem(s) in the play sheet of {plan["id"]}')
            return 1
        if a.entry: print(f'ENTRY OK: the play sheet of {plan["id"]} is complete; expected stops {len(play_sheet.expected_stops(plan))}' + ('' if info is not None else '; NOT compared with a stage reading (--stage-info): skills_read is the writer\'s own list'))
        return 0
    expected=None
    if a.plan:
        try: expected=len(play_sheet.expected_stops(load(resolve(a.plan))))
        except (ValueError,OSError) as exc: print(f'REFUSED: {a.plan}: {exc}'); return 1
    try: lines=a.log.read_text(encoding='utf-8-sig').splitlines()
    except OSError as exc: print(f'REFUSED: {a.log}: {exc}'); return 1
    try: n,kinds=play_sheet.count_stops(lines,a.after,a.whole)
    except ValueError as exc: print(f'REFUSED: {exc}'); return 1
    import time
    out=play_sheet.stops_line(n,kinds,expected,time.strftime('%H:%M:%S') if a.append else None)
    print(out)
    if a.append:
        old=a.log.read_bytes(); nl=bytes([13,10]) if bytes([13,10]) in old else bytes([10])
        lead=b"" if not old or old.endswith(bytes([10])) else nl
        with a.log.open("ab") as f: f.write(lead+out.encode("utf-8")+nl)
    return 0


def main(argv=None):
    import sys
    argv=sys.argv[1:] if argv is None else list(argv)
    if argv and argv[0] in ('check','stops'): sys.exit(sheet_main(argv))
    p=argparse.ArgumentParser(epilog=fields_summary()+helptext.text('plan'), formatter_class=argparse.RawDescriptionHelpFormatter, description=__doc__); p.add_argument('files',type=Path,nargs='*'); p.add_argument('--schema',action='store_true'); p.add_argument('--rule',metavar='SKILL_TEXT',help='Print the rule that matches this enemy skill text.'); a=p.parse_args(argv)
    if a.rule is not None:
        found=rule_for(a.rule); print(chr(10).join(f'{n}: {t}' for n,t in found) if found else 'no known rule: stop and ask'); return
    if a.schema:
        print(json.dumps({'$schema':'https://json-schema.org/draft/2020-12/schema',**SCHEMA},indent=2)); return
    for path in a.files or sorted(PLANS.glob('*.json')):
        try: plan=load(path)
        except (ValueError,OSError) as exc: p.exit(1,f'{path}: {exc}\n')
        print(f"{path.name}: {len(plan['waves'])} waves")


if __name__=='__main__': main()
