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
LETHAL_WORDS = re.compile(r'生命力|死亡|亡命|倒數|屠刀|暴擊|反擊|%|death|dies|counter|lethal', re.I)   # words of a text that can end the run: an unknown with one of them says can_kill true or why not
STOP_LINE = re.compile(r'\b(STOP|HAND|WAIT)\b')   # the words of the operator's log (uppercase, whole words: `STOPS`, `stop` and `recorder STOP` are not stops)
STOPS_MARK = re.compile(r'^\s*(?:\d\d:\d\d:\d\d\s+)?STOPS\s+\d')
ASKING = re.compile(r'ask(?:ing)? (?:the )?commander|wait(?:ing)? for (?:the )?commander|NO TAP', re.I)
NOT_A_STOP = re.compile(r'recorder\s+STOP|^\s*(?:\d\d:\d\d:\d\d\s+)?STOPS\b|\bpkill\b')


def launch_columns_ok(move, cand, gain=3):
    """Review 94 round 3 H: a launch slot needs its hearts: the bank of the move plus GAIN per step in --touch-cols must reach the target (100), else the member cannot launch and the planner
    still says ok. CAND: a --touch-cols value `0:34,1:34,5:22`. Slots 3 to 5 are no attackers and are not looked at. Returns (ok, the first slot that cannot launch or None)."""
    bank = dict(zip((0, 1, 5), (int(x) for x in move['hearts'].split('/'))))
    want = {int(c): int(n) for c, n in (x.split(':') for x in cand.split(','))}
    for slot in move['launch']:
        col = slot - 1
        if col in bank and bank[col] + gain * want.get(col, 0) < move['target']:
            return False, slot
    return True, None


def schema(obj, arr, num, string, TEXT):
    """(the schema of the wave field `sheet`, the schema of the plan field `sheet`). The helpers come from stage_plan (no import: stage_plan imports this module)."""
    key = string(r'[a-z0-9][a-z0-9-]{0,39}')
    flag = string(r'--[a-z][a-z0-9-]*(?:[ =][A-Za-z0-9:,.+_-]+)?')
    evidence = obj(dict(kind=dict(type='string', enum=['stage', 'free-stage']), where=TEXT, source=TEXT))
    mechanic = obj(dict(id=key, text=TEXT, status=dict(type='string', enum=['proven', 'unknown']), can_kill=dict(type='boolean'), evidence=evidence,
                        covers=arr(TEXT), ocr_forms=arr(TEXT), note=TEXT, not_lethal_because=TEXT), ['id', 'text', 'status', 'can_kill'])
    wave = obj(dict(
        kill=obj(dict(method=dict(type='string', enum=KILL_METHODS), reason=TEXT, attack_pct=num(0, 1000), launch_slots=arr(num(1, 6)), user_method=TEXT), ['method', 'reason']),
        skills_read=arr(TEXT),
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
            if kill['method'] == 'normal' and kill.get('launch_slots'):
                raise ValueError(f'{where}: launch_slots belong to the methods launch and skill, not to a normal kill')
            if kill['method'] == 'normal':
                if 'attack_pct' not in kill:
                    raise ValueError(f'{where}: the method normal states attack_pct (the enemy attack of one turn in percent of max HP)')
                if kill['attack_pct'] > limit and not kill.get('user_method'):
                    raise ValueError(f'{where}: the method normal with an attack of {kill["attack_pct"]}% of max HP: the rule allows {limit}% at most; use launch or skill and say why (or name the order of the user in kill.user_method)')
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
def entry_problems(plan, stage_info=None):
    """The list of reasons why the sheet may not be used to ENTER the battle. Empty = the sheet is complete. STAGE_INFO: the parsed STAGE-INFO.json of stage_info.py (the stage reading):
    every skill title that it shows for a wave must be inside a mechanic of that wave (review 94 round 2: `skills_read` is typed by the writer, the reading is not)."""
    out = []
    if stage_info is not None:
        out += reading_problems(plan, stage_info)
    if 'sheet' not in plan:
        return ['the plan has no sheet (plan field `sheet`, wave field `sheet`): no entry on an unchecked plan']
    if any(w['sheet'].get('kill', {}).get('method') == 'normal' for w in plan['waves'] if 'sheet' in w) and 'normal_rule' not in plan['sheet']:
        out.append(f'sheet.normal_rule is missing: a `normal` kill needs the stated limit (default {DEFAULT_MAX_ATTACK_PCT}% of max HP per enemy turn)')
    for w in plan['waves']:
        n, ws = w['wave'], w.get('sheet')
        if ws is None:
            out.append(f'W{n}: no sheet')
            continue
        for field in ('kill', 'casts', 'first_batch', 'tool_notes', 'decisions', 'mechanics', 'stops', 'skills_read'):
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
        if isinstance(stage_info, dict) and isinstance(stage_info.get('waves'), list):
            out += stage_info_problems(plan, w, ws, stage_info)
        if 'skills_read' in ws and not ws['skills_read']:
            out.append(f'W{n}: sheet.skills_read is empty: list the skill titles that the stage reading (關卡資訊) shows for this wave')
        if 'mechanics' in ws:
            if not ws['mechanics']:
                out.append(f'W{n}: sheet.mechanics is empty: list every mechanic of the wave with its status')
            for m in ws['mechanics']:
                if m['status'] == 'unknown' and not m['can_kill'] and LETHAL_WORDS.search(m['text'] + ' ' + ' '.join(m.get('covers', [])) + ' ' + m.get('note', '')) and not m.get('not_lethal_because', '').strip():
                    out.append(f'W{n}: mechanic {m["id"]} is UNKNOWN, its text names a percent-HP, death, counter or countdown line, and it says can_kill false without not_lethal_because (the reason it cannot end the run)')
                if m['status'] == 'unknown' and m['can_kill'] and not accepted(plan, n, m['id']):
                    out.append(f'W{n}: mechanic {m["id"]} is UNKNOWN and can kill ({m["text"][:60]}): blocked unless sheet.acceptances carries the user\'s words for W{n}:{m["id"]}')
            covered = ' '.join(m['text'] + ' ' + ' '.join(m.get('covers', [])) for m in ws['mechanics'])
            # every skill that the stage reading shows (sheet.skills_read: the titles as read from 關卡資訊) and every skill of the bars must be in a mechanic: a mechanic that nobody wrote down blocks
            wanted = [(t, 'skills_read') for t in ws.get('skills_read', [])] + [(sk, f'bar {bar["bar"]}') for bar in w.get('heart', {}).get('bars', []) for sk in bar['skills']]
            for skill, where in wanted:
                if skill not in covered:
                    out.append(f'W{n}: the skill `{skill}` ({where}) is in no mechanic (text or covers)')
            out += heart_problems(plan, w, ws)
    return out


def heart_problems(plan, w, ws):
    """Work order 94 round 2: the sheet and the heart block of the same wave must say the same (review 94 H1: two contradicting lines, `ENTRY OK`): the launch slots, the cast that kills without a drag
    and the number of steps."""
    h, out, n = w.get('heart'), [], w['wave']
    if not h:
        return out
    kill = ws.get('kill') or {}
    moves = h['moves']
    slots = {s for m in moves for s in m['launch']}
    if kill.get('method') in ('launch', 'skill') and set(kill.get('launch_slots', [])) != slots:
        out.append(f'W{n}: the sheet launches slots {sorted(kill.get("launch_slots", []))} but the heart moves launch {sorted(slots)}: the two lines contradict each other')
    if kill.get('method') == 'normal' and slots:
        out.append(f'W{n}: the sheet kills normally but the heart moves launch {sorted(slots)}')
    cast_sheet = {c['active'] for c in ws.get('casts', [])}
    missing = sorted({c['active'] for m in moves for c in m['casts']} - cast_sheet)
    if missing:
        out.append(f'W{n}: the heart moves cast {", ".join(missing)} but the sheet has no such cast')
    flags = (ws.get('tool_notes') or {}).get('flags', [])
    routes = {m['route'] for m in moves}
    # the flags of the sheet are the flags of the moves (review 94 round 2 H). An empty list is not a pass (round 4): a touch-route wave names --touch-route, a two-phase wave --touch-two-phase,
    # a wave with moves of both kinds names both (issue #163: W2 of diva-hell).
    if 'touch-route' in routes and ('--touch-route' not in flags or '--touch-two-phase' in flags and 'two-phase' not in routes):
        out.append(f'W{n}: the heart moves are touch-route but the sheet flags are not (--touch-route, and --touch-two-phase only with a two-phase move)')
    if 'two-phase' in routes and '--touch-two-phase' not in flags:
        out.append(f'W{n}: the heart moves are two-phase but the sheet flags lack --touch-two-phase')
    if any(f.startswith('--touch-cols') for f in flags):   # review 94 round 4: ONE flag cannot serve two moves with different banks (W5: 13 steps for 十香 instead of 45; W7: the cap); the columns are named per move
        out.append(f'W{n}: the sheet flags carry --touch-cols: the columns are per move (touch_cols of each heart move, heart_run.py --show); take the flag out of the sheet')
    if any(m.get('no_drag') for m in moves) != any(c['active'] == '最後之劍' for c in ws.get('casts', [])) and any(m.get('no_drag') for m in moves):
        out.append(f'W{n}: a heart move casts 最後之劍 without a drag but the sheet has no 最後之劍 cast')
    steps = {int(x) for f in (ws.get('tool_notes') or {}).get('flags', []) for x in re.findall(r'--touch-steps[ =](\d+)', f)}
    base = {int(x) for f in plan.get('engine', {}).get('base_flags', []) for x in re.findall(r'--touch-steps[ =](\d+)', f)}
    if steps and base and steps != base:
        out.append(f'W{n}: the sheet says --touch-steps {sorted(steps)} but the plan engine says {sorted(base)}')
    return out


def title_core(title):
    """The title of a skill of the reading without its brackets and blanks. Only the text inside the FIRST 【 】 pair counts: the reader joins the badge text at the right end of the row to the
    title (`【≥29連盾】≥29`), writes a wrong end bracket (`回復倒〗`) or none (review 94 round 5: the shipped plan was refused on the recorded view of BOSS bar 2)."""
    m = re.match(r'\s*【([^】〗]*)', title)
    return re.sub(r'\s', '', m[1] if m else re.sub(r'[【】〗]', '', title))


def skill_titles(stage_info, plan):
    """{plan wave number: set of skill titles (without 【】)} from a STAGE-INFO.json. The wave rows of the phone map to the plan: WAVE n is wave n, RANDOM is wave 1 (when no WAVE 1 row
    exists), BOSS is the last wave."""
    last = len(plan['waves'])
    labels = {w['label'] for w in stage_info.get('waves', [])}
    out = {}
    for w in stage_info.get('waves', []):
        label = w['label']
        number = int(label.split()[1]) if label.startswith('WAVE ') and label.split()[1].isdigit() else last if label == 'BOSS' else 1 if label == 'RANDOM' and 'WAVE 1' not in labels else None
        if number is None:
            continue
        for e in w.get('enemies', []):
            for b in e.get('bars', []):
                for s in [s for ph in b.get('phases') or [] for s in ph.get('skills', [])] + list(b.get('skills') or []):
                    title = title_core(s.get('title') or '')
                    if title:
                        out.setdefault(number, set()).add(title)
    return out


def stage_info_problems(plan, w, ws, stage_info):
    """A title of the reading must EQUAL (brackets and blanks away) a `covers` entry of a mechanic of the wave or an entry of `skills_read`: a short title that sits inside a longer text is not
    enough (review 94 round 3: 【反擊】 on W3 was covered by `首消 23 粒數盾 - 反擊`)."""
    norm = lambda t: re.sub(r'[【】\s]', '', t)
    covered = {norm(c) for m in ws.get('mechanics', []) for c in m.get('covers', [])} | {norm(t) for t in ws.get('skills_read', [])} | {norm(f) for m in ws.get('mechanics', []) for f in m.get('ocr_forms', [])}
    titles = skill_titles(stage_info, plan).get(w['wave'], set())
    return [f'W{w["wave"]}: the stage reading shows the skill `{t}` and no mechanic of the sheet covers it (covers or skills_read must carry the title as the phone shows it; a form that the reader writes and cannot repair goes into ocr_forms of the mechanic after you looked at the crop)' for t in sorted(titles) if t not in covered]


def ocr_matches(plan, w, ws, stage_info):
    """[(reader title, the covered title)] for the titles of the reading that match an `ocr_forms` entry (a form that the reader writes for a title that it cannot repair: recorded frames)."""
    norm = lambda t: re.sub(r'[【】\s]', '', t)
    exact = {norm(c) for m in ws.get('mechanics', []) for c in m.get('covers', [])} | {norm(t) for t in ws.get('skills_read', [])}
    forms = {norm(f): (m.get('covers') or [m['id']])[0] for m in ws.get('mechanics', []) for f in m.get('ocr_forms', [])}
    return [(t, forms[t]) for t in sorted(skill_titles(stage_info, plan).get(w['wave'], set())) if t not in exact and t in forms]


def reading_problems(plan, stage_info):
    """An incomplete or unreadable stage reading is refused (review 94 round 3 M): a block of the walk (`blocking`, or BLOCKING lines of an older file), a plan wave without a row, a row that no
    plan wave has. Returns the list of reasons."""
    if not isinstance(stage_info, dict) or not isinstance(stage_info.get('waves'), list) or not stage_info['waves']:
        return ['the stage reading has no waves: it is not a STAGE-INFO.json of stage_info.py']
    out = []
    blocks = list(stage_info['blocking']) if isinstance(stage_info.get('blocking'), list) else [f[len('BLOCKING: '):] for f in stage_info.get('walk_flags', []) if str(f).startswith('BLOCKING: ')]
    out += [f'the stage reading is BLOCKED (read the wave by hand and clear it, or read again): {b}' for b in blocks]
    last = len(plan['waves'])
    labels = [w['label'] for w in stage_info['waves']]
    mapped = set()
    for label in labels:
        number = int(label.split()[1]) if label.startswith('WAVE ') and label.split()[1].isdigit() else last if label == 'BOSS' else 1 if label == 'RANDOM' and 'WAVE 1' not in labels else None
        if number is None or not 1 <= number <= last:
            out.append(f'the stage reading has a row `{label}` that no wave of the plan has')
        else:
            mapped.add(number)
    out += [f'W{w["wave"]}: the stage reading has no row for this wave' for w in plan['waves'] if 'sheet' in w and w['wave'] not in mapped]
    out += [f'the stage reading has a row `{w["label"]}` with no enemy read (the walk did not read it: its skills cannot be compared)' for w in stage_info['waves'] if not w.get('enemies')]
    # work order 97 (review 97): a second barrier behind the `INCOMPLETE:` line of `blocking`: a stop, a wave read in part and an enemy with no bar or no skill are refused by what they are
    if stage_info.get('incomplete'):
        out.append(f'the stage reading is INCOMPLETE (the walk stopped at {stage_info["incomplete"].get("wave")}): read again with --resume')
    out += [f'the stage reading holds the wave `{w["label"]}` read only in part (a stop): read it again with --resume' for w in stage_info['waves'] if w.get('partial')]
    out += [f'the stage reading has an enemy with no bar read in `{w["label"]}` (enemy {e.get("index")}): the walk did not read it' for w in stage_info['waves'] for e in w.get('enemies', []) if not e.get('bars')]
    return out


def reading_notes(plan, stage_info):
    """Information for the operator (never a refusal): the waves whose block was cleared after a hand reading (their enemies beyond the cut portrait row are NOT in the reading; the sheet's
    `skills_read` of that wave is the hand reading), and titles that matched an `ocr_forms` entry (look at the crop). Review 94 round 4: a cleared block must be able to reach ENTRY OK."""
    if not isinstance(stage_info, dict) or not isinstance(stage_info.get('waves'), list):
        return []
    out = []
    for f in stage_info.get('walk_flags', []):
        m = re.search(r'the block of (.+?) (?:was|is) cleared', str(f))
        if m:
            out.append(f'NOTE: the block of {m[1]} was cleared (the wave was read by hand): its enemies beyond the cut portrait row are not in the reading; the sheet carries that hand reading in skills_read')
    for w in plan['waves']:
        if 'sheet' in w:
            out += [f'NOTE: W{w["wave"]}: the reader shows `{t}`, an OCR form of `{c}`: look at the crop of the reading' for t, c in ocr_matches(plan, w, w['sheet'], stage_info)]
    return out


def stage_reading_problems(plan, stage_info):
    out = reading_problems(plan, stage_info)
    if not isinstance(stage_info, dict):
        return out
    for w in plan['waves']:
        if 'sheet' in w:
            out += stage_info_problems(plan, w, w['sheet'], stage_info)
    return out


def expected_stops(plan):
    """[(label, kind, why)] of the hand-offs that the sheet expects (entry stops first). The count is the number the commander compares with the log."""
    sheet = plan.get('sheet') or {}
    out = [('entry', s['kind'], s['why']) for s in sheet.get('entry_stops', [])]
    for w in plan['waves']:
        out += [(f'W{w["wave"]}', s['kind'], s['why']) for s in w.get('sheet', {}).get('stops', [])]
    return out


# ---- the run log ---------------------------------------------------------------------------------------------------------------------------------
def count_stops(lines, after=None, whole=False):
    """The operator's stops in a run log: lines that carry the word STOP, HAND or WAIT (uppercase, whole word). One line is one stop. A recorder STOP, a `STOPS n` line and a pkill
    line are not stops. Plain words count too: `ask commander`, `wait for commander`, `NO TAP`. SCOPE: AFTER = only the lines after the LAST line that contains this text (the start of the run); without it the lines after the last `STOPS n` line (WHOLE = the whole log). Returns (n, {kind: count})."""
    lines = list(lines)
    if after:
        marks = [i for i, line in enumerate(lines) if after in line]
        if not marks:
            raise ValueError(f'no line contains {after!r}')
        lines = lines[marks[-1] + 1:]
    elif not whole:   # review 94 M: the default scope is the run since the last `STOPS` line (the operator's log holds many runs)
        marks = [i for i, line in enumerate(lines) if STOPS_MARK.search(line)]
        if marks:
            lines = lines[marks[-1] + 1:]
    kinds = {}
    for line in lines:
        if NOT_A_STOP.search(line):
            continue
        found = STOP_LINE.findall(line)
        if found:
            kinds[found[0]] = kinds.get(found[0], 0) + 1
        else:
            phrase = ASKING.search(line)   # the real log asks in plain words too: `NO TAP: ask commander`, `wait for commander`
            if phrase:
                kind = 'WAIT' if 'wait' in phrase[0].lower() else 'STOP'
                kinds[kind] = kinds.get(kind, 0) + 1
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
        if kill and kill.get('user_method'):
            out.append(f'    EXCEPTION to the normal-kill limit: the order of the user: {kill["user_method"]}')
        if ws.get('skills_read'):
            out.append('    skills read: ' + '; '.join(ws['skills_read']))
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
