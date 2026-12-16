"""The play sheet (work order 94, item 5, issue #56 and issue #28): the checked part of a stage plan that replaces the operator's Markdown table. No device imports.

WHY IT IS PART OF THE STAGE PLAN (not a sibling file): the plan already holds the waves, the enemy skills, the casts of a 心動值 stage and the team profile. A second file would
repeat them and drift. The sheet is the optional plan field `sheet` (plan level) and the optional wave field `sheet` (one per wave); every plan without one stays valid.

  stage_plan.py check FILE            format and consistency of the sheet (a sheet may be partial: the missing parts are listed as `entry would refuse`)
  stage_plan.py check FILE --entry    REFUSES (exit 1) an entry sheet unless every wave is complete (below); prints the expected stops
  stage_plan.py stops LOG [--plan FILE] [--after TEXT] [--append]    counts the operator's STOP / HAND / WAIT lines of a run log and prints `STOPS n`; --append writes that line to the log
  heart_run.py FILE --show            prints the sheet

WHAT EVERY WAVE MUST HAVE before the entry (`sheet` of the wave):
  kill        the method `launch` | `normal` | `skill` and the reason. `normal` is the default where the enemy attack is small against the team HP: the plan's `sheet.normal_rule`
              states the limit (`max_attack_pct`, the attack of one enemy turn in percent of the team's max HP; a counter that the move can cause counts) and a `normal` wave states its
              `attack_pct`, which must not be above the limit. `launch` names the `launch_slots`; `skill` names the casts that kill (in `casts`).
  casts       the casts in order (an empty list says: none). 最後之劍 is a cast.
  first_batch the rule for the first batch of the move (colours, counts, what must not be in it), also `none`.
  tool_notes  `overlay`, `marks`, `start` (each: what the tools do with it, or `none`) and `flags`: the flags that the operator will pass.
  decisions   the rules for the cases where the operator would otherwise ask: `hp_limit` (always) and `missed_launch` (when the method is `launch`); others are allowed
              (`wave_changed`, `refusal`, `other`).
  mechanics   every mechanic of the wave with a status: `proven` (with the evidence: a stage or a free-stage test: where and the source) or `unknown`. `can_kill` says that the
              mechanic can end the run (a percent-HP or death line, a counter per rune). An `unknown` that can kill BLOCKS the entry unless the plan field `sheet.acceptances` has an entry
              for it (`mechanic` = `W<wave>:<id>`, the user's words in `text`, `date`). A wave of a 心動值 plan (a `heart` block) must also cover every skill text of its bars.
  stops       the hand-offs that the tools still need in this wave, each with its kind (`HAND`, `WAIT`, `STOP`) and the reason. The sheet counts them (plus `sheet.entry_stops`):
              EXPECTED STOPS n. The run log gets a line `STOPS n` at the end (`stage_plan.py stops LOG --append`): the number that the commander reports to the user.
Not enforced: that the text is true. The sheet is checked for being complete and consistent; the evidence is the reader's to judge.
"""
import re

KILL_METHODS = ['launch', 'normal', 'skill']
CASES = ['hp_limit', 'missed_launch', 'wave_changed', 'refusal', 'other']
STOP_KINDS = ['HAND', 'WAIT', 'STOP']
ACTIVES = ['聖潔約會', '鏖殺公', '冰結傀儡', '數據解析', '最後之劍']
DEFAULT_MAX_ATTACK_PCT = 10   # the default limit of `normal`: one enemy turn costs at most this percent of max HP (a stricter value is always allowed)
STOP_LINE = re.compile(r'\b(STOP|HAND|WAIT)\b')   # the words of the operator's log (uppercase, whole words: `STOPS`, `stop` and `recorder STOP` are not stops)
NOT_A_STOP = re.compile(r'recorder\s+STOP|^\s*(?:\d\d:\d\d:\d\d\s+)?STOPS\b|\bpkill\b')


def schema(obj, arr, num, string, TEXT):
    """(the schema of the wave field `sheet`, the schema of the plan field `sheet`). The helpers come from stage_plan (no import: stage_plan imports this module)."""
    key = string(r'[a-z0-9][a-z0-9-]{0,39}')
    flag = string(r'--[a-z][a-z0-9-]*(?:[ =][A-Za-z0-9:,.+_-]+)?')
    evidence = obj(dict(kind=dict(type='string', enum=['stage', 'free-stage']), where=TEXT, source=TEXT))
    mechanic = obj(dict(id=key, text=TEXT, status=dict(type='string', enum=['proven', 'unknown']), can_kill=dict(type='boolean'), evidence=evidence,
                        covers=arr(TEXT), note=TEXT), ['id', 'text', 'status', 'can_kill'])
    wave = obj(dict(
        kill=obj(dict(method=dict(type='string', enum=KILL_METHODS), reason=TEXT, attack_pct=num(0, 1000), launch_slots=arr(num(1, 6))), ['method', 'reason']),
        casts=arr(obj(dict(active=dict(type='string', enum=ACTIVES), target=TEXT, note=TEXT), ['active', 'target'])),
        first_batch=TEXT,
        tool_notes=obj(dict(overlay=TEXT, marks=TEXT, start=TEXT, flags=arr(flag)), []),
        decisions=arr(obj(dict(case=dict(type='string', enum=CASES), rule=TEXT))),
        mechanics=arr(mechanic),
        stops=arr(obj(dict(kind=dict(type='string', enum=STOP_KINDS), why=TEXT)))), [])
    plan = obj(dict(
        main_line=string(r'[^\s\x00-\x1f][^\x00-\x1f]{0,1999}'),
        normal_rule=obj(dict(max_attack_pct=num(1, 100), text=TEXT)),
        acceptances=arr(obj(dict(mechanic=string(r'W[1-9][0-9]?:[a-z0-9][a-z0-9-]{0,39}'), text=TEXT, date=string(r'20[0-9]{2}-[01][0-9]-[0-3][0-9]')))),
        entry_stops=arr(obj(dict(kind=dict(type='string', enum=STOP_KINDS), why=TEXT)))), [])
    return wave, plan


# ---- consistency (always, also for a partial sheet) -------------------------------------------------------------------------------------------
def validate(plan):
    """Raises ValueError for a sheet that contradicts itself. A partial sheet is fine here (entry_problems lists what is missing)."""
    sheet = plan.get('sheet')
    waves = [(w['wave'], w['sheet']) for w in plan['waves'] if 'sheet' in w]
    if waves and sheet is None:
        raise ValueError('a wave has a sheet but the plan has no sheet field (sheet.normal_rule, sheet.acceptances ...): add `"sheet": {}`')
    limit = _limit(sheet)
    ids = set()
    for number, ws in waves:
        where = f'Wave {number} sheet'
        kill = ws.get('kill')
        if kill:
            if kill['method'] == 'launch' and not kill.get('launch_slots'):
                raise ValueError(f'{where}: the method launch names launch_slots')
            if kill['method'] != 'launch' and kill.get('launch_slots'):
                raise ValueError(f'{where}: launch_slots belong to the method launch only')
            if kill['method'] == 'normal':
                if 'attack_pct' not in kill:
                    raise ValueError(f'{where}: the method normal states attack_pct (the enemy attack of one turn in percent of max HP)')
                if kill['attack_pct'] > limit:
                    raise ValueError(f'{where}: the method normal with an attack of {kill["attack_pct"]}% of max HP: the rule allows {limit}% at most; use launch or skill and say why')
            if kill['method'] == 'skill' and not ws.get('casts'):
                raise ValueError(f'{where}: the method skill names the casts that kill (casts)')
        for m in ws.get('mechanics', []):
            if (number, m['id']) in ids:
                raise ValueError(f'{where}: mechanic id {m["id"]} twice')
            ids.add((number, m['id']))
            if m['status'] == 'proven' and 'evidence' not in m:
                raise ValueError(f'{where}: mechanic {m["id"]} is `proven` without evidence (a stage or a free-stage test: where and source)')
        cases = [d['case'] for d in ws.get('decisions', [])]
        if len(cases) != len(set(cases)):
            raise ValueError(f'{where}: a decision case twice')
    for a in (sheet or {}).get('acceptances', []):
        n, _, mid = a['mechanic'][1:].partition(':')
        if (int(n), mid) not in ids:
            raise ValueError(f'sheet.acceptances: {a["mechanic"]} is not a mechanic of the sheet')
        if len(a['text'].strip()) < 8:
            raise ValueError(f'sheet.acceptances: {a["mechanic"]}: the user\'s words are missing')


def _limit(sheet):
    rule = (sheet or {}).get('normal_rule')
    return rule['max_attack_pct'] if rule else DEFAULT_MAX_ATTACK_PCT


def accepted(plan, number, mechanic_id):
    return any(a['mechanic'] == f'W{number}:{mechanic_id}' and a['text'].strip() for a in (plan.get('sheet') or {}).get('acceptances', []))


# ---- the entry check ---------------------------------------------------------------------------------------------------------------------------
def entry_problems(plan):
    """The list of reasons why the sheet may not be used to ENTER the battle. Empty = the sheet is complete."""
    out = []
    if 'sheet' not in plan:
        return ['the plan has no sheet (plan field `sheet`, wave field `sheet`): no entry on an unchecked plan']
    if any(w['sheet'].get('kill', {}).get('method') == 'normal' for w in plan['waves'] if 'sheet' in w) and 'normal_rule' not in plan['sheet']:
        out.append(f'sheet.normal_rule is missing: a `normal` kill needs the stated limit (default {DEFAULT_MAX_ATTACK_PCT}% of max HP per enemy turn)')
    for w in plan['waves']:
        n, ws = w['wave'], w.get('sheet')
        if ws is None:
            out.append(f'W{n}: no sheet')
            continue
        for field in ('kill', 'casts', 'first_batch', 'tool_notes', 'decisions', 'mechanics', 'stops'):
            if field not in ws:
                out.append(f'W{n}: sheet.{field} is missing' + (' (an empty list says: none)' if field in ('casts', 'stops') else ''))
        kill = ws.get('kill')
        if kill and not kill['reason'].strip():
            out.append(f'W{n}: sheet.kill.reason is empty')
        notes = ws.get('tool_notes')
        if notes is not None:
            for k in ('overlay', 'marks', 'start', 'flags'):
                if k not in notes:
                    out.append(f'W{n}: sheet.tool_notes.{k} is missing (`none` says: none)')
        cases = {d['case'] for d in ws.get('decisions', [])}
        if 'decisions' in ws:
            if 'hp_limit' not in cases:
                out.append(f'W{n}: sheet.decisions has no hp_limit (the HP at which the operator stops or heals)')
            if kill and kill['method'] == 'launch' and 'missed_launch' not in cases:
                out.append(f'W{n}: sheet.decisions has no missed_launch (what the operator does when a launch does not land)')
        if 'mechanics' in ws:
            if not ws['mechanics']:
                out.append(f'W{n}: sheet.mechanics is empty: list every mechanic of the wave with its status')
            for m in ws['mechanics']:
                if m['status'] == 'unknown' and m['can_kill'] and not accepted(plan, n, m['id']):
                    out.append(f'W{n}: mechanic {m["id"]} is UNKNOWN and can kill ({m["text"][:60]}): blocked unless sheet.acceptances carries the user\'s words for W{n}:{m["id"]}')
            covered = ' '.join(m['text'] + ' ' + ' '.join(m.get('covers', [])) for m in ws['mechanics'])
            for bar in w.get('heart', {}).get('bars', []):
                for skill in bar['skills']:
                    if skill not in covered:
                        out.append(f'W{n}: the skill `{skill}` of bar {bar["bar"]} is in no mechanic (text or covers)')
    return out


def expected_stops(plan):
    """[(label, kind, why)] of the hand-offs that the sheet expects (entry stops first). The count is the number the commander compares with the log."""
    sheet = plan.get('sheet') or {}
    out = [('entry', s['kind'], s['why']) for s in sheet.get('entry_stops', [])]
    for w in plan['waves']:
        out += [(f'W{w["wave"]}', s['kind'], s['why']) for s in w.get('sheet', {}).get('stops', [])]
    return out


# ---- the run log ---------------------------------------------------------------------------------------------------------------------------------
def count_stops(lines, after=None):
    """The operator's stops in a run log: lines that carry the word STOP, HAND or WAIT (uppercase, whole word). One line is one stop. A recorder STOP, a `STOPS n` line and a pkill
    line are not stops. AFTER: only the lines after the LAST line that contains this text (the start of the run). Returns (n, {kind: count})."""
    lines = list(lines)
    if after:
        marks = [i for i, line in enumerate(lines) if after in line]
        if not marks:
            raise ValueError(f'no line contains {after!r}')
        lines = lines[marks[-1] + 1:]
    kinds = {}
    for line in lines:
        if NOT_A_STOP.search(line):
            continue
        found = STOP_LINE.findall(line)
        if found:
            kinds[found[0]] = kinds.get(found[0], 0) + 1
    return sum(kinds.values()), kinds


def stops_line(n, kinds, expected=None, clock=None):
    detail = ', '.join(f'{k} {v}' for k, v in sorted(kinds.items()))
    return (f'{clock} ' if clock else '') + f'STOPS {n}' + (f' ({detail})' if detail else '') + (f' expected {expected}' if expected is not None else '')


# ---- print ---------------------------------------------------------------------------------------------------------------------------------------
def render(plan):
    """The sheet as text for the operator (heart_run.py --show, stage_plan.py check)."""
    sheet = plan.get('sheet')
    if sheet is None:
        return 'PLAY SHEET: none (this plan has no sheet field: no entry check possible)'
    out = [f'PLAY SHEET of {plan["id"]}']
    if sheet.get('main_line'):
        out.append(f'  MAIN LINE: {sheet["main_line"]}')
    rule = sheet.get('normal_rule')
    out.append(f'  normal kill allowed up to {_limit(sheet)}% of max HP per enemy turn' + (f': {rule["text"]}' if rule else ' (default)'))
    for s in sheet.get('entry_stops', []):
        out.append(f'  ENTRY {s["kind"]}: {s["why"]}')
    for w in plan['waves']:
        ws = w.get('sheet')
        if ws is None:
            out.append(f'W{w["wave"]}: NO SHEET')
            continue
        kill = ws.get('kill')
        head = f'W{w["wave"]}: kill by {kill["method"]}' if kill else f'W{w["wave"]}: kill method MISSING'
        if kill:
            head += (f' slots {",".join(map(str, kill["launch_slots"]))}' if kill.get('launch_slots') else '') + (f' (enemy attack {kill["attack_pct"]}% of max HP)' if 'attack_pct' in kill else '') + f': {kill["reason"]}'
        out.append(head)
        for c in ws.get('casts', []):
            out.append(f'    CAST {c["active"]}: {c["target"]}' + (f' ({c["note"]})' if c.get('note') else ''))
        if 'first_batch' in ws:
            out.append(f'    first batch: {ws["first_batch"]}')
        notes = ws.get('tool_notes')
        if notes:
            out.append('    tool notes: ' + '; '.join(f'{k} {notes[k] if k != "flags" else " ".join(notes[k]) or "none"}' for k in ('overlay', 'marks', 'start', 'flags') if k in notes))
        for d in ws.get('decisions', []):
            out.append(f'    DECIDE {d["case"]}: {d["rule"]}')
        for m in ws.get('mechanics', []):
            tag = m['status'].upper() + (' CAN KILL' if m['can_kill'] else '')
            ev = f' [{m["evidence"]["kind"]}: {m["evidence"]["where"]}]' if 'evidence' in m else ''
            acc = ' ACCEPTED by the user' if m['status'] == 'unknown' and m['can_kill'] and accepted(plan, w['wave'], m['id']) else ''
            out.append(f'    mechanic {m["id"]} {tag}{acc}: {m["text"]}{ev}')
        for s in ws.get('stops', []):
            out.append(f'    EXPECTED {s["kind"]}: {s["why"]}')
    stops = expected_stops(plan)
    out.append(f'EXPECTED STOPS {len(stops)}' + (': ' + ', '.join(f'{label} {kind}' for label, kind, _ in stops) if stops else ''))
    problems = entry_problems(plan)
    out.append('ENTRY CHECK: ' + ('complete' if not problems else f'{len(problems)} problem(s), entry refused'))
    out += [f'  - {p}' for p in problems]
    return '\n'.join(out)
