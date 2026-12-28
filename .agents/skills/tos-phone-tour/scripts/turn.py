"""Play ordinary turns in one approved wave. Stop on any uncertain observation."""
import argparse
import hashlib
from contextlib import contextmanager
from functools import lru_cache
import json
import os
from pathlib import Path
import re
import subprocess as sp
import sys
import time
from uuid import uuid4

import cv2
import numpy as np

import bar_ends
import defender
import drag
import enemy
import glow_board
import helptext
import marked_board
import marks
import mechanics
import route_limit
import screen
import stage_plan
import status
from status import UNREADABLE   # `status` is a local name in the turn loop
import defender_list
import outline_play
import selection_prompt
import special_cells
import team_profile
import wave_change
import wave_id

if __name__ == '__main__':   # work order 127: spin_one.py (the shocked-series checks) imports `turn`; when this file runs as a script that must be THIS module (one Stop class)
    sys.modules.setdefault('turn', sys.modules['__main__'])

HERE = Path(__file__).resolve().parent
PHONE = HERE.parents[3] / 'phone'
NAMES = dict(w='Water', f='Fire', g='Wood', l='Light', d='Dark', h='Heart')
PLAIN = 'ldwhlf hwfwll ldwfgw wghldd wllhfl'.replace(' ', '')
FLAGS = stage_plan.FLAGS


TURN_EXIT = '''

Exit codes: 0 the screen shows Complete (the loop sends no input on a receipt); 2 a stop: read the JSON `reason`
(sleep, lost focus, warning or dialog, low or unknown HP, CD limit, changed wave or stage, turn limit, unknown or
special cell, unsettled board, solver timeout, MISS/ABORT, invalid plan, drag refusal, uncertain drag); 1 a
configuration, capture, solver process or file error before touch-down. Evidence: turns.jsonl and actions.log in
RUN_DIR/turn-loop-*. After touch-down never resend the move or the release.'''


class Stop(Exception):
    pass


class Parser(argparse.ArgumentParser):
    def error(self, message):
        raise ValueError(message)


def options(args):
    p = Parser(description=__doc__, epilog=helptext.text('turn')+TURN_EXIT, formatter_class=argparse.RawDescriptionHelpFormatter, allow_abbrev=False)
    p.add_argument('run_dir', type=Path)
    p.add_argument('--wave-ref', type=Path, help='Verified fast PNG of the expected enemy and stage.')
    p.add_argument('--plan', type=Path, help='Validated stage plan. Does not authorize entry.')
    p.add_argument('--wave', type=int, help='Verified starting wave. Omit to identify it on a fresh screen.')
    p.add_argument('--wave-refs', type=Path, help='Directory of verified STAGE-wN.png references for this encounter.')
    p.add_argument('--max-turns', type=int, default=1)
    p.add_argument('--min-hp-percent', type=int, default=50)
    p.add_argument('--stop-cd', type=int, help='Stop at this CD or lower. Refuse an incomplete CD reading.')
    p.add_argument('--enemy-count', type=int, help='Verified number of enemies for --stop-cd.')
    p.add_argument('--solver-seconds', type=int, default=20)
    p.add_argument('--max-moves', type=int, help='Work order 89: a cap of the route in cells (1 to 127), never above the room that the move time, the profile and the team allow. It pins no search (unlike --max-path). Replaces the trick of a shorter --move-time-ms.')
    p.add_argument('--move-time-ms', type=int, help='Move time of the wave in ms (default: the plan field move_time_ms, else 5000). With the touch profile it sets the route limit in cells.')
    p.add_argument('--time-cut-ms', type=int, help='Arena only (work order 72): the move time of a defender with the hourglass icon (a time cut), in ms, from 1000 to 4999, read from its skill text. The only way past that icon: a plan field or --move-time-ms is not enough. Used as the move time of that wave (the shorter of it and the move time of the run).')
    p.add_argument('--mech-read', help='Work order 75: what the operator read for ONE move of a wave with a `mechanics` field (layers=7,marked=8, flow=water, attacks=1, survives=yes). Needs --plan and --max-turns 1; without it such a wave stops with plan_handoff:<mechanic>:read.')
    p.add_argument('--dissolve-later', help='Work order 86: the shocked rune(s) of this move, cells COL,ROW or COL,ROW+COL,ROW (the enemy skill: a shocked rune that is not dissolved = no damage, and no first-batch group of its colour). The rune must dissolve in batch 2 or later; use with --first-wave-no X. The cell changes every turn, so it holds for ONE move: needs --max-turns 1 (autospin.js --dissolve-later; no stage-plan field).')
    p.add_argument('--shocked-series', help='Work order 127 (issue #12): 4 to 8 capture files of THIS board, comma list (take them with `drag.py --capture-ref RUN/shN.raw`, one after the other, no touch, after the last move). The shocked runes (電擊) and their colour are read from the series as in spin.sh (shock_colour.py): a proven shocked cell plays as its colour and the route never enters it (--stop-cell, --no-end-cell); with --dissolve-later the series proves the named cells and checks the colour of --first-wave-no. Every stop of spin.sh applies (shocked_maybe, shocked_colour_unreadable, shocked_unnamed, shocked_series_other_board, plan_shocked_cell ...). Holds for ONE move: needs --max-turns 1. Replay-proven only.')
    p.add_argument('--sticky', action='store_true', help='Work order 127 (issue #3): the enemy text of this wave says STICKY positions (a touch on such a rune stops the move). The cells with the glow haze are read from every capture; each plays as the colour of its gem ring and the route never enters it. Without the option a glow haze that is not close to a user-answered sticky example stops the turn (sticky_look_unnamed): one capture cannot tell a sticky rune from a shocked one. Round 2: the option is for the wave where the run STARTS (after a wave change it has ended: read the next enemy), and the first capture of the run must show at least one cell with the haze (sticky_declared_not_seen). Replay-proven only.')
    p.add_argument('--team', dest='team_id', help='Work order 87: the team profile (teams/ID.json, `team_profile.py --help`): sets the route limit, the default solver flags and the move time default of the team, prints ONE TEAM line to the log. A stub, an incomplete profile (without --team-incomplete-ok) and a team that turns the touched runes (preset-tohka: spin.sh plans it) are refused. A plan may name its profile (team_profile).')
    p.add_argument('--use-team-ignores', action='store_true', help='Work order 87: relax a defender demand ONLY for the PROVEN ignores of the team profile (today: the greyed shape shield). Default: the strict demand. Needs --team or a plan with team_profile.')
    p.add_argument('--sticky-count', type=int, metavar='N', help='Issue #3, with --sticky: the number of sticky positions that the enemy text says (夸父: 2). Every capture of the wave must show exactly N of them, else the turn stops (sticky_count_differs). Leave it out when the text gives no number (黏腐之地: every rune of one colour)')
    p.add_argument('--defender', help='Work order 90 (arena plan only): the defender the operator read (a name or key of `defender_list.py list`, or unlisted). Its entry of the defender list is printed as the next instruction for the FIRST wave of this run; the name never adds a flag. An entry with the route stop (黑嘉嘉) stops the run before the first move; the sticky entry (夸父) stops by its name alone and goes on with --defender NAME --sticky (work order 127 round 2). A defender that the list cannot name prints READ_DEFENDER.')
    p.add_argument('--waves-read', action='store_true', help='Work order 90 (arena plan only): the operator read the skill text of EVERY defender of this tower in the preview (the plan lists them as ordinary): go on across a wave change. Default: the loop stops at every wave change (wave_changed=yes or unsure) with READ_DEFENDER, and the next run needs --defender NAME for the new wave.')
    p.add_argument('--team-incomplete-ok', action='store_true', help='Work order 87: accept a team profile whose text_complete is false (unread rules may apply).')
    for name, pattern in FLAGS.items():
        p.add_argument('--' + name, **(dict(action='store_const', const=['yes']) if pattern == 'yes' else dict(action='append')))   # (--one-touch has no value)
    # argparse normally keeps the last occurrence of a scalar option, even a weaker stop limit.
    seen = set()
    for token in args:
        if token == '--':
            break
        if token.startswith('--'):
            name = token.partition('=')[0]
            if name in seen:
                raise ValueError('Repeated option: ' + name)
            seen.add(name)
    a = p.parse_args(args)
    if not a.run_dir.is_dir(): raise ValueError('Use an existing run directory.')
    a.stage = None
    if a.plan is not None:
        a.stage = stage_plan.load(a.plan)
        if a.wave is not None and not 1 <= a.wave <= len(a.stage['waves']): raise ValueError('Specify a wave in the plan.')
        if any('--'+f in seen for f in FLAGS): raise ValueError('Do not mix plan and command-line solver options.')
        if a.wave_refs is not None:
            if a.wave_ref is not None or not a.wave_refs.is_dir(): raise ValueError('Specify one reference source.')
            if a.wave is not None: a.wave_ref = reference_path(a,a.wave)
    elif a.wave is not None or a.wave_refs is not None: raise ValueError('--wave and --wave-refs require --plan.')
    if a.stage and a.stage['kind']=='arena':
        # No saved reference exists for an arena defender: the first settled frame of the run is the reference.
        if a.wave is None or a.wave_refs is not None or a.wave_ref is not None:
            raise ValueError('An arena plan needs --wave N (the defender you checked in the preview), no --wave-ref and no --wave-refs.')
    elif not a.stage or (a.wave is not None and a.stage['waves'][a.wave-1]['mode']=='ordinary'):
        if a.wave_ref is None or not a.wave_ref.is_file(): raise ValueError('Use a verified PNG for the starting wave.')
    if not (1 <= a.max_turns <= 100 and 1 <= a.min_hp_percent <= 100 and 1 <= a.solver_seconds <= 120
            and (a.stop_cd is None or 1 <= a.stop_cd <= 99)):
        raise ValueError('Invalid turn limit, HP floor, CD limit or solver timeout.')
    if (a.stop_cd is None) != (a.enemy_count is None) or (a.enemy_count is not None and not 1 <= a.enemy_count <= 6):
        raise ValueError('Use --stop-cd with --enemy-count 1 to 6.')
    if a.first_runes and (a.first_combos or a.first_attr_combos):
        raise ValueError('Select either a rune target or a combo target.')
    a.flags = []
    for name, pattern in FLAGS.items():
        values = getattr(a, name.replace('-', '_'))
        if values is not None:
            if len(values) != 1 or not re.fullmatch(pattern, values[0], re.ASCII):
                raise ValueError('Invalid or repeated --' + name)
            a.flags.append(f'--{name}={values[0]}')
    a.move_limit = int(a.max_path[0]) if a.max_path else None
    # Work order 87: the team profile (--team, or the plan field team_profile). A stub, an incomplete profile and a team that turns the touched runes stop here, before any capture.
    team_id = a.team_id
    if a.stage and a.stage.get('team_profile'):
        if team_id and team_id != a.stage['team_profile']: raise ValueError(f"--team {team_id} differs from the team_profile {a.stage['team_profile']} of the plan")
        team_id = a.stage['team_profile']
    a.use_team_ignores = bool(a.use_team_ignores or (a.stage and a.stage.get('use_team_ignores')))
    if a.use_team_ignores and not (a.stage and a.stage['kind'] == 'arena'): raise ValueError('--use-team-ignores (and the plan field) works on an ARENA plan only: it relaxes a defender icon stop, and only the arena reads defender icons.')   # review 87 round 2: no silent no-op
    if a.waves_read and not (a.stage and a.stage['kind'] == 'arena'): raise ValueError('--waves-read works on an ARENA plan only.')
    a.defender_entry, a.defender_pending = None, a.defender   # work order 90: the entry of --defender (printed at the first planning step of the first wave) and whether it is still to be printed
    if a.defender:
        if not (a.stage and a.stage['kind'] == 'arena'): raise ValueError('--defender works on an ARENA plan only (the defender list is the list of arena defenders).')
        import defender_list
        try: defender_list.next_lines(None, a.defender)   # a name that no entry has stops here
        except defender_list.ListError as e: raise ValueError(str(e)) from e
    a.team, a.team_route_limit = None, None
    if team_id:
        try: a.team = team_profile.for_tools(team_id, a.team_incomplete_ok)
        except team_profile.TeamError as e: raise Stop(f'team_profile:{e}') from e
        if 'convert' in team_profile.solver_flags(a.team):   # issue #5: spin_one.py keeps the turning touches out of marked runes and counts the plan again (turned_runes.py); this loop has neither look
            raise Stop(f'team_profile:team {team_id} turns the first touched runes into the type of the start rune. turn.py does not plan that: play each move with spin.sh --team {team_id}')
        a.team_route_limit = team_profile.route_limit(a.team)
        typed = {f.partition('=')[0][2:] for f in a.flags}
        a.flags = [f'--{k}={v}' for k, v in team_profile.merge_flags(a.team, dict.fromkeys(typed)).items()] + a.flags   # typed flags win (and a typed target removes the profile's target); the profile is the lowest priority
        if a.team['defaults']['combo_policy'] == 'off' and not any(f.startswith('--combo-policy=') for f in a.flags): a.flags.append('--combo-policy=off')
    elif a.use_team_ignores: raise ValueError('--use-team-ignores needs a team profile (--team ID or a plan with team_profile).')
    # Work order 59: the route limit in cells comes from the move time and the profile of the drag (route_limit.py); the profile is
    # known in run_turns, so the limit is computed there. Here only the move time is read and checked.
    a.move_time = a.move_time_ms if a.move_time_ms is not None else ((a.stage or {}).get('move_time_ms') or (team_profile.move_time_ms(a.team) if a.team else None))
    if a.time_cut_ms is not None:
        if not 1000 <= a.time_cut_ms < route_limit.DEFAULT_MOVE_TIME_MS:
            raise ValueError('--time-cut-ms must be from 1000 to 4999 (the hourglass shortens the move time).')
        if not (a.stage and a.stage['kind'] == 'arena'):
            raise ValueError('--time-cut-ms is for an arena plan.')
    if a.max_moves is not None and not 1 <= a.max_moves <= 127:
        raise ValueError('--max-moves must be from 1 to 127 cells.')
    a.wave_move_time = a.move_time   # the move time of the wave that is played (a time cut shortens it, see defender_flags)
    route_limit.max_moves(a.move_time, drag.touch_profile.CONSERVATIVE)   # refuses an invalid move time
    a.ladder = False   # solver flags typed on the command line pin the search (no ladder)
    a.cli_hp_floor = a.min_hp_percent
    a.min_total_combos = None
    a.mech = None   # work order 75: the `mechanics` field of the wave that is played (apply_wave), inert when the plan has none
    a.mech_read = mechanics.parse_read(a.mech_read)
    if a.dissolve_later is not None:   # work order 86: a per-move reading of the operator, like --mech-read: never a field of a plan (the cell changes every turn)
        if not re.fullmatch(r'[0-5],[0-4](?:\+[0-5],[0-4]){0,5}', a.dissolve_later, re.ASCII): raise ValueError('--dissolve-later takes cells COL,ROW or COL,ROW+COL,ROW (column 0 to 5, row 0 to 4).')
        if a.max_turns != 1: raise ValueError('--dissolve-later holds for one move (the shocked cell changes every turn): use --max-turns 1.')
    a.shocked_series_paths = ()
    if a.shocked_series is not None:   # work order 127: the same file checks as spin.sh, before any device access
        import spin_one
        if a.max_turns != 1: raise ValueError('--shocked-series holds for one move (the board changes every turn): use --max-turns 1.')
        if not re.fullmatch(r'[^,\s]+(?:,[^,\s]+){3,7}', a.shocked_series): raise ValueError('--shocked-series takes 4 to 8 capture files, a comma list without blanks.')
        a.shocked_series_paths = spin_one.take_shocked_series(['--shocked-series=' + a.shocked_series])[1]
        if a.sticky: raise ValueError('--sticky and --shocked-series are two kinds of stop cells: no board with both was recorded. Use one.')
    if a.sticky and a.dissolve_later is not None: raise ValueError('--sticky and --dissolve-later are two kinds of stop cells: no board with both was recorded. Use one.')
    if a.sticky_count is not None and not (a.sticky and 1 <= a.sticky_count <= marks.STICKY_MAX): raise ValueError(f'--sticky-count is a number from 1 to {marks.STICKY_MAX}, and it goes with --sticky.')
    if a.mech_read and (a.stage is None or a.max_turns != 1): raise ValueError('--mech-read holds for one move of a plan wave: use --plan and --max-turns 1.')
    if a.stage and a.wave is not None: apply_wave(a,a.wave)
    return a


def reference_path(a,n): return a.wave_refs / f"{a.stage['id']}-w{n}.png"


def apply_wave(a,n):
    w=a.stage['waves'][n-1]
    a.wave=n  # Record the identified wave even when it requires a handoff.
    if getattr(a,'sticky',False):   # work order 127 round 2 (review 127, Low): --sticky is the enemy text of ONE wave, the wave where the run starts; another wave has another enemy and needs its own read
        if getattr(a,'sticky_wave',None) is None: a.sticky_wave=n
        elif a.sticky_wave!=n:
            a.sticky=False
            drag.emit(sys.stderr,f'STICKY the declaration --sticky was for wave {a.sticky_wave} and has ended: wave {n} is played without it (a sticky icon or a glow haze stops there; read the enemy text, then run again with --wave {n} --sticky)')
    if w['mode']!='ordinary': raise Stop(stage_plan.handoff(a.stage,w))
    plan_flags=a.stage['defaults'] | w['solver']
    flags=(team_profile.merge_flags(a.team,plan_flags) if getattr(a,'team',None) else {}) | plan_flags   # work order 87: the team profile is the lowest priority (and adds no second target)
    a.flags=[f'--{k}={v}' for k,v in flags.items()]
    if getattr(a,'team',None) and a.team['defaults']['combo_policy']=='off': a.flags.append('--combo-policy=off')
    a.move_limit=int(flags['max-path']) if 'max-path' in flags else None
    # Work order 59: beam and max-path of a plan are the FIRST search only. The ladder widens it by itself (--ladder); max-path stays
    # a cap of the route (passed as --max-moves), so a plan that asks for short routes never gets a longer one.
    a.ladder=True
    a.min_hp_percent=max(a.cli_hp_floor,w['min_hp_percent'])
    a.min_total_combos=w.get('min_total_combos')
    a.mech=w.get('mechanics')
    if a.mech or a.mech_read:   # work order 75: a wave that names a mechanic needs the operator's reading BEFORE any capture; no field, no change
        if not a.mech: raise Stop('mech_read_without_mechanics: this wave of the plan has no mechanics field')
        extra=set(a.mech_read)-set(mechanics.needs(a.mech))
        if extra: raise Stop('mech_read_not_needed:'+','.join(sorted(extra)))
        try: mechanics.prepare(a.mech,a.mech_read)
        except mechanics.Handoff as e: raise Stop('plan_handoff:'+str(e)) from e
    if a.wave_refs: a.wave_ref=reference_path(a,n)


SETTLING_DARK = 45.0   # mean gray of the loading screen (正在結算戰利品...) is 26; the dimmest battle frames measured are 64


def scan(frame, reader):
    im = screen.native_frame.to_native(frame)   # work order 134: the same pixels on every machine for a 540x1170 frame
    full = screen.rows(reader, im)

    def crop(x, y, X, Y):
        return screen.rows(reader, im[y:Y, x:X], x, y)

    data = screen.parse(full, *(crop(*bounds) for bounds in screen.CROPS.values()))
    hp_rows = crop(550, 1186, 1040, 1244)
    def hp_texts(rows):
        return [text.replace(' ', '') for text, score, x, y in rows
                if 600 <= x <= 1000 and 1190 <= y <= 1240 and score >= .90 and re.fullmatch(r'[0-9]{1,8}/[1-9][0-9]{0,7}', text.replace(' ', ''))]
    texts, crop_texts = hp_texts(full + hp_rows), set(hp_texts(hp_rows))
    hp = {tuple(map(int, text.split('/'))) for text in texts}
    if len(hp) > 1 and len(crop_texts) == 1 and all(text.startswith(next(iter(crop_texts))) for text in texts) and bar_matches(
            cv2.resize(frame, (540, 1170), interpolation=cv2.INTER_AREA)[596:620], tuple(map(int, next(iter(crop_texts)).split('/')))):
        # Work order 68: the full-screen row can add a digit at its end (the ornament at the end of the bar was read as `1`:
        # `224200/2327501` against `224200/232750` of the crop, arena-t1 p4, p6, g5: unknown_team_hp on a plain HP strip). The crop
        # alone decides when every other reading only continues its text AND the fill end of the bar agrees with it (review 68 L2: a
        # crop that lost its last digit would read 6.4% as 64%); any other disagreement stays unknown.
        hp = {tuple(map(int, next(iter(crop_texts)).split('/')))}
    data['hp'] = hp.pop() if len(hp) == 1 else None
    cd_rows = crop(0, 430, 1080, 505)
    # OCR reads the gap of `CD 2` as a hyphen when lightning or glare is behind it (relic-run w1d: `CD-2` at .88; work order 63).
    cds = [re.fullmatch(r'CD\s*[-\u2010-\u2015.:]?\s*([0-9]{1,2})', t, re.I) if s >= .80 else None for t, s, _, _ in cd_rows]
    data['cd_positions'] = sorted((round(x/2),int(m[1])) for m,(_,_,x,_) in zip(cds,cd_rows) if m)
    data['enemy_cd'] = [value for _,value in data['cd_positions']] or None
    data['cd_complete'] = bool(cds) and all(cds)
    labels = [(screen.normalize(t), x, y) for t, s, x, y in full if s >= .75]
    def caption(text, x1, x2, y1, y2):
        return any(t == screen.normalize(text) and x1 < x < x2 and y1 < y < y2 for t,x,y in labels)

    story = caption('獲得Exp', 0, 480, 740, 950)
    arena = (caption('競技場', 380, 700, 335, 400) and caption('總分', 160, 380, 1120, 1205)
             and any(re.fullmatch('[0-9]+', t) and 670 < x < 950 and 1120 < y < 1205 for t,x,y in labels)
             and caption('競技場HP', 160, 420, 1205, 1300))
    data['result'] = (any(t in ('complete', 'omplete') and 300 < x < 800 and 500 < y < 750 for t,x,y in labels)
                      and (story or arena) and caption('返回選單', 70, 320, 2190, 2320) and data['hp'] is None)
    # A receipt can remain readable behind a prompt. Use overlapping strips only as extra vetoes.
    veto_rows = list(full)
    if data['result']:
        for y in range(0,2340,360):
            veto_rows.extend(crop(0,y,1080,y+480))
        veto = screen.parse(veto_rows, [], [])
        data['warnings'] = list(dict.fromkeys(data['warnings'] + veto['warnings']))
        data['buttons'] = list(dict.fromkeys(data['buttons'] + veto['buttons']))
    words = tuple(map(screen.normalize,('確定', '取消', '是否', '繼續', '復活', '關閉', '離開', '確認', '重試',
                                        'LEVEL UP', '獲得召喚師', '領取')))
    # Work order 133: on the free custom stage (召喚師自設關卡) the key 離開預覽 stands at the top left of the battle screen, and OCR reads 離開 there (36 of 55 recorded frames were a `dialog`). The
    # label of that key is no dialog word: the picture of the key at its place says it, never the text alone. Every other label counts as before, also the same words at another place.
    key = screen.preview_key(frame)
    data['dialog'] = [t for text,s,x,y in veto_rows if s >= .75 and not (key and screen.preview_label(text,x,y)) for t in [screen.normalize(text)]
                      if any(w in t for w in words) or t in ('ok','yes','no','confirm','cancel','retry')]
    # A dim key: the game takes no move (a skill dialog, a popup, the choice of a skill, the dissolve). `busy` is never a battle screen (hud_state, status.screen_state), whatever OCR reads.
    # The choice of a skill has a stop of its own with a better text (selection_prompt.py), so it is named here.
    data['preview'] = None if key is None else 'ready' if key == 'lit' else 'prompt' if selection_prompt.read(frame).state else 'busy'
    # Battle itself is sufficient for refusal. OCR punctuation and digits are not reliable.
    data['transition'] = any('battle' in screen.normalize(t) for t,_,_,_ in veto_rows)
    # OCR reads the first characters of the title 戰鬥結算 badly (b3res: `門結算` at .77), so only `結算` (settlement) is required.
    data['victory'] = any(t == 'victory' and 300 < y < 1000 for t,x,y in labels)   # the VICTORY banner over the board (work order 63)
    data['result_title'] = any(screen.normalize('結算') in t and 300 < x < 780 and 440 < y < 540 for t,x,y in labels)
    # Work order 68 (C3): the dark loading screen after the last kill (正在結算戰利品..., bottom right, no HP strip). OCR drops a
    # character of it (`正在結算利品..` at .89 on arena-1209 u4), so the words 結算 with 利品 or 戰利 or 正在 and the place are enough;
    # the frame must also be dark (mean gray below SETTLING_DARK: u4 26, a battle screen 64 or more) and show no HP.
    data['settling'] = bool(data['hp'] is None and float(cv2.cvtColor(frame, cv2.COLOR_BGR2GRAY).mean()) < SETTLING_DARK
                            and any(s_ >= .75 and screen.normalize('結算') in screen.normalize(t) and any(screen.normalize(w) in screen.normalize(t) for w in ('利品', '戰利', '正在'))
                                    and 480 < x < 1060 and 2100 < y < 2340 for t, s_, x, y in full))
    # Work order 68 (review round 2): the words `Combo!!` of the combo counter at the bottom right (OCR also gives `Cembo!!`).
    data['combo_text'] = any(re.search(r'c[eo]mbo', t, re.I) and y > 1900 for t, x, y in labels)
    data.update(wave_id.observations(full))
    return data


def no_selection_prompt(frame, refusal=Stop):
    """Work order 118 (issue #13): raise REFUSAL when FRAME shows a selection prompt (selection_prompt.py): the game waits for the choice of a skill. Before any plan and before any touch."""
    why = selection_prompt.problem(frame)
    if why: raise refusal(why)


PREVIEW_BUSY = ('preview_busy: the key 離開預覽 of the free stage is dim: the game takes no move now (a dialog or popup without a button text, the banner of a wave, or a move that still plays). '
                'Look at the screen; capture again when the key is bright')   # work order 133


def require_hp_floor(hp, floor):
    if 100 * hp[0] < floor * hp[1]: raise Stop('low_team_hp')


def hud_state(data, a, *, defer_floor=False):
    if data['warnings'] != []:
        raise Stop('warning_or_unreadable_scan')
    result = data['result']
    if data['dialog'] or set(data['buttons']) - ({'返回選單', '戰鬥準備'} if result else set()):
        raise Stop('dialog_or_menu')
    if ARENA and (data.get('settling') or data.get('victory')):
        return 'ended'   # work order 68 (C3): the loading screen or the VICTORY banner after the last kill: the battle is over
    if data['transition']:
        raise Stop('wave_transition')
    if result:
        return 'finished'
    if data.get('preview') == 'busy':
        raise Stop(PREVIEW_BUSY)
    if not data['hp'] or data['hp'][0] > data['hp'][1]:
        raise Stop('unknown_team_hp')
    if not defer_floor: require_hp_floor(data['hp'],a.min_hp_percent)
    if a.stop_cd is not None:
        if data['enemy_cd'] and min(data['enemy_cd']) <= a.stop_cd:
            raise Stop('enemy_cd_limit')
        if not data['cd_complete'] or len(data['enemy_cd'] or []) != a.enemy_count:
            raise Stop('unknown_enemy_cd')
    return 'battle'


@lru_cache(maxsize=1)
def idle_phases():
    return json.loads((HERE/'fixtures/turn-idle.json').read_text(encoding='utf-8'))


# Reviewed complete HP strips, including the fill, frame, digits, and denominator.
# Sources: relics-20261204-1121/arena/{light2,water4}-ref.png, in that order.
HP_STRIPS = {'b470e945d1957e1c6b181b519e9d8f41dff6da6f2c0bc43890894d515a3d98bb': (311521,315000),
             '6e5e4cebb6219d7507403303b18d684b9cfd69aeb56e848debd716da3d938284': (315000,315000)}


def hp_digit_starts(strip, text):
    # Each digit and slash has one dark top stroke in this native font. Refuse other layouts.
    x = np.flatnonzero(strip[3,260:500].max(axis=1) < 128) + 260
    strokes = np.split(x,np.flatnonzero(np.diff(x) > 1)+1)
    if len(strokes) == len(text) and all(2 <= len(s) <= 11 for s in strokes):
        return [int(s[0]) for s in strokes]
    return []


def hp_update(before, after, old, new):
    if old is None or new is None or old[1] != new[1] or old[0] == new[0]:
        return False
    if all(HP_STRIPS.get(hashlib.sha256(strip.tobytes()).hexdigest()) == tuple(hp)
           for strip,hp in ((before,old),(after,new))):
        return True
    # For small damage or healing, the fill can stay at the same pixel. Accept a digit change
    # only if the observed pixels come from that same glyph in the verified original counter.
    a,b = (f'{hp[0]}/{hp[1]}' for hp in (old,new))
    if len(a) != len(b) or not np.array_equal(before[0],after[0]):
        return False
    src,dst = hp_digit_starts(before,a),hp_digit_starts(after,b)
    if not src or not dst:
        return False
    unexplained = np.any(before[1:] != after[1:],axis=(0,2))
    for i,(left,right) in enumerate(zip(a,b)):
        if left == right:
            if src[i] != dst[i]:
                return False
            continue
        # No broad text mask: prove every changed column against a donor of the expected digit.
        x = np.arange(max(0,min(src[i],dst[i])-5), min(540,max(src[i],dst[i])+13))
        for j,c in enumerate(a):
            if c != right:
                continue
            donor = x + src[j] - dst[i]
            if donor.min() < 0 or donor.max() >= 540:
                continue
            matches = np.all(after[1:,x] == before[1:,donor],axis=(0,2))
            if np.all(matches[(x >= dst[i]) & (x < dst[i]+6)]):
                unexplained[x[matches]] = False
                break
        else:
            return False
    return not np.any(unexplained)


@lru_cache(maxsize=1)
def cd_gallery():
    values = (2,1,3,2,1,3,2,2,3,1)
    strip = screen.read_frame(HERE/'fixtures/turn-cd.png')
    if strip.shape != (25,51*len(values),3):
        raise ValueError('Invalid enemy CD gallery.')
    return tuple(zip(values,np.hsplit(strip,len(values))))


def with_verified_counters(ref, frame, old, new):
    # OCR locates the counters. Only complete, verified pixel patches can explain a change.
    panel = frame[120:503]
    if not old or not new or len(old) != len(new) or old == new:
        return panel
    changes = []
    for (ox,ov),(nx,nv) in zip(old,new):
        if abs(ox-nx) > 4:
            return panel
        if ov == nv:
            continue
        center = (ox+nx)//2
        for x in range(max(0,center-29),min(490,center-20)):
            before,after = (f[223:248,x:x+51] for f in (ref,frame))
            if (any(v == ov and np.array_equal(before,t) for v,t in cd_gallery())
                    and any(v == nv and np.array_equal(after,t) for v,t in cd_gallery())):
                if changes and x < changes[-1]+51:
                    return panel
                changes.append(x)
                break
        else:
            return panel
    if changes:
        panel = panel.copy()
        for x in changes:
            panel[103:128,x:x+51] = ref[223:248,x:x+51]
    return panel


def same_hp(before, after, old_hp, new_hp):
    if np.array_equal(before,after):
        if old_hp is not None and tuple(old_hp) != tuple(new_hp):
            raise Stop('hp_reading_changed_without_pixels')
    elif not hp_update(before,after,old_hp,new_hp):
        raise Stop('hp_hud_changed')


# Work order 68 (C1). In the arena the HP strip (frame rows 596 to 619) was compared pixel by pixel. Three things differ between two
# captures of the same strip, and none of them is a changed HUD: (1) the six small arrows under the party portraits blink (rows 596 to
# 603, x = 34 + 89 k to 60 + 89 k: the top rows of the strip); (2) the heart icon at the left (x below 52) and the ornament at the right
# end (x above 513) shimmer a little; (3) the bar itself has render noise: over the 10,125 pairs of captures of both arena sessions, two
# strips with the same HP differ in at most 11 pixels of the bar, by at most 10 per channel, while every pair with another HP differs in
# at least 497 pixels. So a pixel counts as changed only above STRIP_NOISE per channel, and only inside the bar (the arrows, the icon and
# the end cap are left out).
# After a move the team HP itself has changed (the enemy attacked, a heal). That is explained only by the reading of the HP number (scan,
# the existing reader): both frames have a readable value, the maximum is the same, the value differs, the fill end of the bar agrees with
# each reading (row 598 is lit up to the fill end), and every changed pixel lies at or right of the bar end that the lower value implies
# or of the digits (x 325 to 505). A change left of that (a dialog, a banner, a dim that touches the whole strip) is a changed HUD. The
# floor of the plan (min_hp_percent) is checked on the reading by the caller (hud_state).
ARROWS = tuple((34 + 89*k, 60 + 89*k) for k in range(6))
HP_BAR = (52, 513)        # first and last column of the bar (x 52 to 513; the icon is left of it, the end cap right of it)
HP_DIGITS_FROM = 325      # the digits of the number start here
HP_BAR_SLACK = 6
STRIP_NOISE = 30          # per channel: a smaller difference is render noise


def strip_changes(before, after):
    """Boolean mask (rows x columns) of the pixels of the HP strip that really changed (see above)."""
    changed = np.abs(before.astype(np.int16) - after.astype(np.int16)).max(axis=2) > STRIP_NOISE
    for x, X in ARROWS:
        changed[0:8, x:X] = False
    changed[:, :HP_BAR[0]] = False
    changed[:, HP_BAR[1] + 1:] = False
    return changed


def bar_end(strip):
    """x of the first column (arrow columns skipped) where row 2 of the strip (frame row 598, the lit top of the bar, above the digits)
    is not lit any more: the end of the fill, 514 for a full bar."""
    row = strip[2].astype(np.int32).mean(axis=1)
    for x in range(HP_BAR[0], HP_BAR[1] + 1):
        if any(a <= x < b for a, b in ARROWS):
            continue
        if row[x] <= 100:
            return x
    return HP_BAR[1] + 1


def bar_matches(strip, hp):
    """The fill end of STRIP agrees with the reading HP (within HP_BAR_SLACK px; an arrow band that holds the end adds its width)."""
    expected = HP_BAR[0] + int((HP_BAR[1] + 1 - HP_BAR[0]) * hp[0] / hp[1])
    slack = HP_BAR_SLACK + (max(b - a for a, b in ARROWS) if any(a - HP_BAR_SLACK <= expected < b + HP_BAR_SLACK for a, b in ARROWS) else 0)
    return abs(bar_end(strip) - expected) <= slack


def hp_change_explained(changed, old_hp, new_hp, raw):
    """True when the changed pixels (strip_changes) are the drawing of the HP change old_hp -> new_hp. RAW: the two strips."""
    if old_hp is None or new_hp is None or old_hp[1] != new_hp[1] or old_hp[0] == new_hp[0]:
        return False
    if not (0 <= old_hp[0] <= old_hp[1] and 0 <= new_hp[0] <= new_hp[1]) or old_hp[1] <= 0:
        return False
    if not (bar_matches(raw[0], old_hp) and bar_matches(raw[1], new_hp)):
        return False
    low = min(old_hp[0], new_hp[0]) / old_hp[1]
    bar_end_low = HP_BAR[0] + int((HP_BAR[1] + 1 - HP_BAR[0]) * low)
    first = max(0, min(HP_DIGITS_FROM, bar_end_low) - HP_BAR_SLACK)
    columns = np.flatnonzero(changed.any(axis=0))
    return len(columns) > 0 and int(columns.min()) >= first


def arena_same_hp(before, after, old_hp, new_hp):
    try:
        same_hp(before, after, old_hp, new_hp)
        return
    except Stop as e:
        if str(e) != 'hp_hud_changed':
            raise
    changed = strip_changes(before, after)
    if not changed.any():
        if old_hp is not None and tuple(old_hp) != tuple(new_hp):
            raise Stop('hp_reading_changed_without_pixels')
        return   # arrows, icon, end cap, noise
    if not hp_change_explained(changed, old_hp, new_hp, (before, after)):
        raise Stop('hp_hud_changed')


# Work order 52: small objects of the battle screen animate all the time and must not stop the loop. Measured on
# phone/screenshots/arena-task/run7 (w1-ref.png against two live frames, arena Soul Crystal stage 1): the box with a
# butterfly/gear at the right of the enemy area (x 454-539, y 377-470, a different frame each capture) and the six small
# double arrows under the party portraits (21 px wide at x = 37 + 89 k, rows 586-601, they blink). Everything else in
# the 540x1170 frame was identical. A frame that differs only there passes the same rules as an identical one; a
# real wave change or dialog differs in the enemy art, the banner or the board area and still stops. The mask covers
# the top rows 596-601 of the HP strip in the arrow columns only: the HP bar and number below row 601 are compared as
# before (the last arrow shares 3 rows with the top of the last two digits). A CD digit of 1 blinks between pale pink
# and red: only the blue and green channels change (measured: red channel identical, blue/green differ by up to 158)
# in the CD row (rows 222-246), so in that band only the red channel is compared; a different digit or enemy art
# changes the red channel.
ANIMATED = ((374, 478, 448, 540),) + tuple((584, 604, 34 + 89*k, 60 + 89*k) for k in range(6))   # (y0, y1, x0, x1)


def quiet(frame):
    """A copy of the frame with the animated boxes blanked (compare two quiet frames, never output one)."""
    out = frame.copy()
    for y, Y, x, X in ANIMATED:
        out[y:Y, x:X] = 0
    out[222:247, :, :2] = 0   # BGR: keep the red channel of the CD row
    return out


# Issue #93: the free custom stage (召喚師自設關卡). Its clock, the glow of its pause sign and the clouds behind the enemy move all the time, so two captures of one board are never equal pixel for pixel: all 13 recorded
# pairs of dmg-1218 were refused. Its key 離開預覽 is bright on BOTH pictures of such a pair; with a dim key (a dialog, the popup of the enemy, the banner of a wave) or without the key the rule below is not asked.
# Measured on 100 recorded pairs (the planning picture and the picture before the touch, 2026-12-10 to 2026-12-27) and on 444 pictures of the free stage with 18 looks of the panel:
#   - PREVIEW_HUD (the frame above the field, the gear key, the rows under the board) never changes: 0 pixels on 100 of 100 pairs.
#   - PREVIEW_ENEMY, where the one enemy stands: the edges miss 1.5% at most on a still pair; another enemy, or one that dissolves, misses 37.8% or more; a target mark that comes or goes 6%.
#   - the HP bar of the enemy, read from its two ends (bar_ends.py): on all 100 pairs one bar, the same place within 1 px, the same percentage within 1.
#   - the strip of the team HP: the GO mark on the first rune of the top row shines over its columns 52 to 87 (4 pairs); the digits begin at column 325.
PREVIEW_HUD = ((0, 99, 0, 540), (99, 120, 440, 540), (1070, 1170, 0, 540))   # (y0, y1, x0, x1)
PREVIEW_ENEMY = (270, 475, 150, 390)
PREVIEW_MISS = 0.05
PREVIEW_GO_LIGHT = 90     # first column of the HP strip that the light of a GO mark at 0,0 does not reach
PREVIEW_BAR_END, PREVIEW_BAR_PCT = 2, 1


def preview_pair(ref, frame):
    """Both pictures show the free custom stage at rest: its key 離開預覽 is bright on both."""
    return screen.preview_key(ref) == 'lit' and screen.preview_key(frame) == 'lit'


def preview_bars(ref, frame, still=False):
    """The HP bars of the enemy on both pictures of a preview_pair: the same bars at the same places, and none is higher than before (a refilled bar is another enemy). STILL: no move lies between the two, so none is lower either."""
    old, new = bar_ends.read(ref), bar_ends.read(frame)
    if not old or len(old) != len(new):
        raise Stop('preview_enemy_bar_changed: the HP bar of the enemy is not on both pictures')
    for a, b in zip(old, new):
        if abs(a[0] - b[0]) > PREVIEW_BAR_END or abs(a[1] - b[1]) > PREVIEW_BAR_END:
            raise Stop('preview_enemy_bar_changed: the HP bar of the enemy is at another place')
        for before, after in zip(a[2:], b[2:]):
            if before is None and after is None:
                continue   # no second bar on both pictures
            if not isinstance(before, int) or not isinstance(after, int):
                raise Stop('preview_enemy_bar_changed: an HP bar of the enemy cannot be read')
            if after > before + PREVIEW_BAR_PCT or (still and after < before - PREVIEW_BAR_PCT):
                raise Stop(f'preview_enemy_bar_changed: an HP bar of the enemy had {before} percent and has {after} now')


def preview_scene(ref, frame, old_hp=None, new_hp=None, old_cd=None, new_cd=None):
    """exact_scene for a preview_pair (see above). Raises Stop when the enemy, his HP bar, his CD, the team, the team HP or the frame of the screen is another one."""
    before, after = ref[596:620], frame[596:620]
    if strip_changes(before, after)[:, PREVIEW_GO_LIGHT:].any():
        arena_same_hp(before, after, old_hp, new_hp)
    elif old_hp is not None and tuple(old_hp) != tuple(new_hp):
        raise Stop('hp_reading_changed_without_pixels')
    for y, Y, x, X in PREVIEW_HUD:
        if int((channel_max(cv2.absdiff(ref[y:Y, x:X], frame[y:Y, x:X])) > ARENA_STRIP_LEVEL).sum()) > ARENA_STRIP_PIXELS:
            raise Stop('wave_stage_or_dialog_changed')
    if edge_miss(ref[503:596], frame[503:596]) > ARENA_LIMITS['party']:
        raise Stop('wave_stage_or_dialog_changed')
    y, Y, x, X = PREVIEW_ENEMY
    if edge_miss(ref[120:503], frame[120:503]) > ARENA_LIMITS['enemy'] or edge_miss(ref[y:Y, x:X], frame[y:Y, x:X]) > PREVIEW_MISS:
        raise Stop('preview_enemy_changed: the picture of the enemy is another one')
    shift = hue_shift(ref[120:503], frame[120:503])
    if shift is None or shift > ENEMY_HUE:   # (None: hardly a coloured pixel, so this is not the field of the free stage)
        raise Stop('preview_enemy_changed: the field has other colours')
    if not arena_cd_unchanged(old_cd, new_cd, ref, frame):
        raise Stop('preview_enemy_changed: the CD of the enemy is not at its place')
    preview_bars(ref, frame)


def same_scene(ref, frame, old_hp=None, new_hp=None, old_cd=None, new_cd=None):
    if not ARENA and preview_pair(ref, frame):
        return preview_scene(ref, frame, old_hp, new_hp, old_cd, new_cd)
    try:
        return exact_scene(ref, frame, old_hp, new_hp, old_cd, new_cd)
    except Stop as e:
        if str(e) not in ('hp_hud_changed', 'wave_stage_or_dialog_changed') or ARENA:
            raise
    # Only the two "the picture is not the same" reasons may retry, and only without the animated boxes.
    return exact_scene(quiet(ref), quiet(frame), old_hp, new_hp, old_cd, new_cd)


# Work order 80: in the arena the defender's art and glow reach over the edge of its panel into the last row of the top strip (rows 0-119): on sat-1212 battle 2
# 4 of 4 loops stopped at move 0 with `wave_stage_or_dialog_changed` for 1 or 2 pixels in row 119 that differ by 1 to 3 levels (the enemy glow and the pink arrows under the
# portraits move). A dialog, a banner or a result screen changes thousands of pixels strongly. The strips may differ in at most ARENA_STRIP_PIXELS pixels by more than
# ARENA_STRIP_LEVEL; outside the arena they stay exact.
ARENA_STRIP_LEVEL, ARENA_STRIP_PIXELS = 24, 40


def strips_unchanged(ref, live):
    if np.array_equal(ref, live):
        return True
    return ARENA and int((channel_max(cv2.absdiff(ref, live)) > ARENA_STRIP_LEVEL).sum()) <= ARENA_STRIP_PIXELS


def exact_scene(ref, frame, old_hp=None, new_hp=None, old_cd=None, new_cd=None):
    # The party animation ends at row 595. Row 596 starts the HP bar and number.
    (arena_same_hp if ARENA else same_hp)(ref[596:620],frame[596:620],old_hp,new_hp)
    for y,Y in ((0,120), (1070,1170)):
        if not strips_unchanged(ref[y:Y], frame[y:Y]):
            raise Stop('wave_stage_or_dialog_changed')
    groups = idle_phases()
    for name,y,Y in (('enemy',120,503), ('party',503,596)):
        live = with_verified_counters(ref,frame,old_cd,new_cd) if name == 'enemy' else frame[y:Y]
        if np.array_equal(ref[y:Y], live):
            continue
        if ARENA:
            if name == 'enemy' and not arena_cd_unchanged(old_cd, new_cd, ref, frame):
                raise Stop('arena_defender_changed')
            if not arena_panel_unchanged(name, ref[y:Y], live):
                raise Stop('arena_defender_changed' if name == 'enemy' else 'wave_stage_or_dialog_changed')
            continue
        pair = {hashlib.sha256(panel.tobytes()).hexdigest() for panel in (ref[y:Y],live)}
        groups = [group for group in groups if pair.issubset(group[name])]
        if not groups:
            raise Stop('wave_stage_or_dialog_changed')


# Arena: the defender, the fog behind it and our portraits animate all the time, so no two captures are identical and
# there is no saved idle phase to compare with. The first settled frame of the run is the reference. Work order 56: the
# old rule (6x6 block means) refused tonight's three starts because the fog and smoke of the background moved
# (2,000 to 2,900 pixels). Stable evidence is the SHAPE: the strong edges (Sobel magnitude on a blurred gray image above
# EDGE_LEVEL) of the panel. Fog is soft and has no strong edge; a defender, a banner or a dialog has. A panel counts as
# unchanged if at most the limit of its strong edge pixels (of either frame) lie farther than EDGE_REACH px from a
# strong edge of the other frame. Tonight's three starts miss 0.01 to 0.13% (the old rule refused them).
# Review round 1 (High): an earlier "different defenders 45 to 99%" came from selection dialogs, not from battle frames. On
# the 23 pre-drag battle frames of arena-1209 (drag-gate-*.raw: 5 defenders shown 3 times, 3 more defenders, 253 pairs)
# the whole-panel edge rule alone separates only 2.4% (same, largest) from 21.8% (different, smallest). So a defender
# needs THREE independent agreements (any failure stops the loop for the agent):
#   1. whole panel edges: miss <= ARENA_LIMITS enemy 0.10    (same max 0.024, different min 0.218)
#   2. centre edges (rows 80-350, columns 40-500 of the panel, where the defender stands, no fog): miss <= ENEMY_CENTRE 0.15
#      (same max 0.056, different min 0.372)
#   3. colour: histogram of the saturated pixels (18 hue bins, total variation distance) <= ENEMY_HUE 0.06 (same max 0.016,
#      different min 0.113); checked only if both frames have at least HUE_MIN_PIXELS saturated pixels (a grey defender).
# Party panel (rows 503-596): same team 1.7 to 8.8% at the start, up to 32% turns apart; a result screen, dialog or banner
# over it 46 to 83%: limit 40%. The enemy CD badges must keep count and place (a reading that exists on one side only
# is a change; no reading on either side yet is no evidence).
ARENA = False
ARENA_NEW_WAVE_STOPS = ('arena_defender_changed', 'hp_hud_changed', 'hp_reading_changed_without_pixels')
EDGE_LEVEL = 160.0   # Sobel magnitude (gx, gy of the blurred gray image)
EDGE_REACH = 3
ARENA_LIMITS = dict(enemy=0.10, party=0.40)   # largest share of strong edge pixels without a partner in the other frame
ENEMY_CENTRE = 0.15
ENEMY_HUE = 0.06
HUE_MIN_PIXELS = 400


def strong_edges(panel):
    gray = cv2.GaussianBlur(cv2.cvtColor(panel, cv2.COLOR_BGR2GRAY), (0, 0), 1.2).astype(np.float32)
    return np.hypot(cv2.Sobel(gray, cv2.CV_32F, 1, 0), cv2.Sobel(gray, cv2.CV_32F, 0, 1)) > EDGE_LEVEL


def edge_miss(ref, live):
    """Largest share of the strong edge pixels of one panel that has no strong edge of the other within EDGE_REACH px."""
    a, b = strong_edges(ref), strong_edges(live)
    kernel = np.ones((2*EDGE_REACH+1,)*2, np.uint8)
    near_a, near_b = cv2.dilate(a.astype(np.uint8), kernel) > 0, cv2.dilate(b.astype(np.uint8), kernel) > 0
    return max(float((a & ~near_b).sum()) / max(int(a.sum()), 1), float((b & ~near_a).sum()) / max(int(b.sum()), 1))


def hue_profile(panel, exclude=None):
    """(18-bin hue histogram of the saturated pixels, their count). EXCLUDE: a boolean mask of pixels that do not count."""
    hsv = cv2.cvtColor(panel, cv2.COLOR_BGR2HSV)
    mask = (hsv[..., 1] > 90) & (hsv[..., 2] > 70)
    if exclude is not None:
        mask &= ~exclude
    mask = mask.astype(np.uint8)
    hist = cv2.calcHist([hsv], [0], mask, [18], [0, 180]).ravel()
    return hist / max(float(hist.sum()), 1.0), int(mask.sum())


def hue_shift(ref, live, exclude=None):
    (ha, na), (hb, nb) = hue_profile(ref, exclude), hue_profile(live, exclude)
    return None if na < HUE_MIN_PIXELS or nb < HUE_MIN_PIXELS else 0.5 * float(np.abs(ha - hb).sum())


# Work order 68 (C4). arena-t1 q5 and j5: the planning frame and the gate frame of ONE board, 1 s apart, show the same defender (the
# woman with the spear), but the glowing crystal shards around her (pale, translucent, bright, with lightning) moved between the two
# captures: whole edges missed 13.3% and 13.1% (limit 10%), the centre 23.0% and 22.0% (limit 15%), the hue 4.6% and 5.6% (limit 6%).
# Over the 202 frames of both arena sessions (ref and gate frames, one cluster per defender) this defender alone reaches 17.4% / 29.3% /
# 7.5% between two of its own frames; every other defender stays under 6.2% / 13.7% / 3.3%. A different defender is at least 20.3%
# / 36.7% away (whole / centre). So a second reading is allowed for the glow: pixels near a bright area (blurred gray above
# GLOW_LEVEL, grown by GLOW_REACH px) of EITHER frame are left out of the edge comparison and of the hue profile, and the limits
# keep a margin on both sides: whole 15% (same-defender maximum 9.1%, different-defender minimum 27.6%), centre 22% (13.6%, 36.5%),
# hue 6% (4.9%). The second reading only adds a pass for a panel that the first rule refused. It needs GLOW_MIN_EDGES strong edge pixels
# left on both sides (the 202 panels have 3,542 or more after the mask) and at most GLOW_MAX_SHARE of the panel under the mask (one panel: 10 to 22%,
# the two frames together up to 25.5%; a mostly white picture leaves no evidence).
GLOW_LEVEL = 230
GLOW_REACH = 9
GLOW_LIMITS = dict(whole=0.15, centre=0.22)
GLOW_MIN_EDGES = 2500
GLOW_MAX_SHARE = 0.35


def glow_mask(panel):
    gray = cv2.GaussianBlur(cv2.cvtColor(panel, cv2.COLOR_BGR2GRAY), (0, 0), 1.2)
    return cv2.dilate((gray > GLOW_LEVEL).astype(np.uint8), np.ones((GLOW_REACH,)*2, np.uint8)) > 0


def edge_miss_outside(ref, live, skip):
    """edge_miss over the pixels outside the mask SKIP. Returns (miss, strong edge pixels left in ref, in live)."""
    a, b = strong_edges(ref) & ~skip, strong_edges(live) & ~skip
    kernel = np.ones((2*EDGE_REACH+1,)*2, np.uint8)
    near_a, near_b = cv2.dilate(a.astype(np.uint8), kernel) > 0, cv2.dilate(b.astype(np.uint8), kernel) > 0
    miss = max(float((a & ~near_b).sum()) / max(int(a.sum()), 1), float((b & ~near_a).sum()) / max(int(b.sum()), 1))
    return miss, int(a.sum()), int(b.sum())


def enemy_unchanged_but_glow(ref, live):
    skip = glow_mask(ref) | glow_mask(live)
    if float(skip.mean()) > GLOW_MAX_SHARE:
        return False
    miss, na, nb = edge_miss_outside(ref, live, skip)
    if min(na, nb) < GLOW_MIN_EDGES or miss > GLOW_LIMITS['whole']:
        return False
    miss, _, _ = edge_miss_outside(ref[80:350, 40:500], live[80:350, 40:500], skip[80:350, 40:500])
    if miss > GLOW_LIMITS['centre']:
        return False
    shift = hue_shift(ref, live, skip)
    return shift is None or shift <= ENEMY_HUE


def arena_panel_unchanged(name, ref, live):
    if edge_miss(ref, live) <= ARENA_LIMITS[name]:
        if name != 'enemy':
            return True
        if edge_miss(ref[80:350, 40:500], live[80:350, 40:500]) <= ENEMY_CENTRE:
            shift = hue_shift(ref, live)
            if shift is None or shift <= ENEMY_HUE:
                return True
    return name == 'enemy' and enemy_unchanged_but_glow(ref, live)


BADGE = (223, 248, 26)     # rows and half width (px) of the CD badge crop around the x of its reading: the badge `CD 1` is 51 px wide
BADGE_LEVEL = 60           # per channel
BADGE_SHARE = 0.20         # share of the crop that may differ (a digit 1 to 2, the fog behind it)


def badge_present(ref, frame, x):
    """Work order 68 (C4): True when the CD badge that REF shows at x is on FRAME at the same place (the pixels of the crop agree: the CD
    badge is the same red UI element on every defender, so this proves that a badge is there, not which defender it belongs to). OCR
    misses a badge of an unchanged defender now and then (arena-t1 p2 to p4: `CD 1` read on one frame and not on the next, while the
    badge is plainly on both); over the 2,451 pairs of frames of one defender the crops differ in at most 5.5% of their pixels, and a
    frame without that badge differs much more."""
    y, Y, half = BADGE
    a, b = ref[y:Y, max(0, x - half):x + half].astype(np.int16), frame[y:Y, max(0, x - half):x + half].astype(np.int16)
    return a.shape == b.shape and float((np.abs(a - b).max(axis=2) > BADGE_LEVEL).mean()) <= BADGE_SHARE


def arena_cd_unchanged(old, new, ref=None, frame=None):
    """CD badges: None (not read yet) is no evidence; otherwise same count (an empty reading counts) and same places. A badge that
    one reading lacks is confirmed by the pixels when both frames are given (badge_present): OCR flicker is no change, a badge that
    really is gone is."""
    if old is None or new is None:
        return True
    if len(old) == len(new):
        return all(abs(ox-nx) <= 4 for (ox,_),(nx,_) in zip(old,new))
    if ref is None or frame is None:
        return False
    more, less = (old, new) if len(old) > len(new) else (new, old)
    seen = [x for x, _ in less]
    missing = [x for x, _ in more if not any(abs(x - y) <= 4 for y in seen)]
    return len(more) - len(less) == len(missing) and all(badge_present(ref, frame, x) for x in missing)


def tiles(board):
    return [board[y:y+90, x:x+90] for y in range(0,450,90) for x in range(0,540,90)]


def atlas():
    image = screen.read_frame(HERE / 'fixtures/turn-plain.png')
    if image.shape != (450,540,3):
        raise ValueError('Invalid plain-rune reference.')
    skull = screen.read_frame(HERE / 'fixtures/turn-pandora-light.png')
    other = screen.read_frame(HERE / 'fixtures/turn-pandora-other.png')
    if skull.shape != (90,90,3) or other.shape != (90,450,3):
        raise ValueError('Invalid Pandora-mark reference.')
    marked = [(NAMES[k], cell) for k,cell in zip('wfgdh', np.hsplit(other,5), strict=True)]
    native = screen.read_frame(HERE / 'fixtures/turn-native.png')
    if native.shape != (900,540,3):
        raise ValueError('Invalid native-rune references.')
    # Native RGB captures, not downscaled full-resolution PNGs. Each source board has 30 verified cells.
    layouts = ('hdghgh fwldhd gdfdhg dhhfwg hwllfl', 'ddflgg wffhgl ldwhhw hdglld fwffdl')
    plain = [(NAMES[k], cell) for k,cell in zip(PLAIN, tiles(image), strict=True)]
    for layout, board in zip(layouts,np.vsplit(native,2),strict=True):
        plain.extend((NAMES[k], cell) for k,cell in zip(layout.replace(' ',''), tiles(board), strict=True))
    water = screen.read_frame(HERE / 'fixtures/turn-water-edge.png')
    if water.shape != (90,90,3):
        raise ValueError('Invalid native Water reference.')
    return plain + [('Water',water)] + marked + [('Light', skull)]


@lru_cache(maxsize=1)
def today_atlas():
    """{(colour name, place 0 to 29): 90x90 picture}: the six plain runes at each of the 30 places of the board, as the game draws them today (issue #95): fixtures/turn-today.png, six boards one below the
    other, made by make_today_atlas.py. ordinary() uses them for one more look (stands_out), and in the place of the edge look with the exemplars of other places (neighbours_light, issue #175)."""
    image = screen.read_frame(HERE / 'fixtures/turn-today.png')
    if image.shape != (2700, 540, 3):
        raise ValueError('Invalid reference of the runes of today.')
    return {(NAMES[k], i): cell for k, board in zip('wfgldh', np.vsplit(image, 6), strict=True) for i, cell in enumerate(tiles(board))}


# A reinstall or a graphics change (for example 60 -> 120 FPS) redraws every rune a little differently, so a rune
# may differ from a saved exemplar pixel for pixel. Work order 52: every cell that is not pixel-identical is judged
# on its own (a few odd cells are as normal as a whole board that is shifted). It passes by ONE of three rules:
#   a. tolerant: the cell matches an exemplar of the color the dry recognizer reported within the strong-pixel
#      limits (a pixel is different if a channel differs by more than CELL_STRONG after the best shift of up to
#      CELL_SHIFT pixels; at most CELL_MAX_STRONG of them, no connected patch larger than CELL_MAX_BLOB and no row
#      or column with more than CELL_MAX_LINE; dotted outlines, cracks, skulls, locks and shocks exceed these) AND
#      autospin's independent reader (special_cells.inspect) does not flag the cell. In the bottom row of the board
#      the last CELL_BOTTOM_BAND..89 rows show the frame under the board (an ornament moves there): they are not
#      compared. Measured on phone/screenshots/arena-task/run7: the plain Heart at 5,4 and the Wood at 0,4 and 5,4
#      differ only in that band (37 to 84 strong pixels, 15 to 53 in one row; nothing above row 82);
#   b. the user answered THIS cell on THIS board (board_answers: validated answer, same cell, handling normal, state
#      normal or enhanced, same colour as the recognizer, the cell passes the tolerant match against the saved crop, and
#      all 30 cells pass it against the frame saved with the question: the board is unchanged, however long the user
#      took; work order 57; and the cell shows the picture of the question, with the strict edge line on every board: a
#      mark that came after the answer is not hidden by it; work order 155 round 3, mark_guard.same_picture);
#   c. enhanced rune with a confident base colour equal to the recognizer's colour (work order 48, enhanced.resolve).
# Anything else stops (unknown_or_special_cell). Measured on phone/screenshots/arena-t1 (new install, 27 of 30
# cells fail exact): worst strong pixels 29, patch 27, row/column 11. An enhanced Fire (arena-task/run7 t7, 3,1)
# has 1001 strong pixels, patch 617: only rule b or c can take it.
CELL_BOTTOM_BAND = 82
CELL_BAND_STRONG = 140
CELL_BAND_ROW = 90
CELL_SHIFT = 2
CELL_STRONG = 80
CELL_MAX_STRONG = 45
CELL_MAX_BLOB = 40
CELL_MAX_LINE = 14


def channel_max(image):
    """image.max(2) for a 3-channel image, 30 times faster (numpy reduces a short last axis slowly). Same values."""
    b, g, r = cv2.split(image)
    return cv2.max(cv2.max(b, g), r)


def cell_difference(cell, example, shift=CELL_SHIFT):
    """Per-pixel max-channel difference after the best shift of EXAMPLE by up to SHIFT pixels (min over shifts)."""
    padded = cv2.copyMakeBorder(example, shift, shift, shift, shift, cv2.BORDER_REPLICATE)
    h, w = cell.shape[:2]
    best = None
    for dy in range(2 * shift + 1):
        for dx in range(2 * shift + 1):
            d = channel_max(cv2.absdiff(cell, padded[dy:dy+h, dx:dx+w]))
            best = d if best is None else np.minimum(best, d)
    return best


def resolve_mask(mask, cell, example):
    """Work order 80: a mask is a boolean 90x90 array (True = not compared) or a function of (cell, exemplar) that makes one (the spill of a GO or END cell
    depends on what the exemplar looks like at the same pixels)."""
    return mask(cell, example) if callable(mask) else mask


def cell_strong_stats(cell, example, bottom=False, mask=None):
    """(strong pixels, largest connected patch, most strong pixels in one row or column).

    BOTTOM: the cell is in the bottom row of the board; its last rows show the frame under the board and are skipped."""
    strong = cell_difference(cell, example) > CELL_STRONG
    if bottom:
        strong[CELL_BOTTOM_BAND:] = False
    mask = resolve_mask(mask, cell, example)
    if mask is not None:
        strong[mask] = False   # work order 77 round 2: pixels that a bracket, its glow or an ice crystal cover are not compared (soft_masks)
    count = int(strong.sum())
    if not count:
        return 0, 0, 0
    n, _, stats, _ = cv2.connectedComponentsWithStats(strong.astype(np.uint8), connectivity=8)
    return count, int(stats[1:, cv2.CC_STAT_AREA].max()), max(int(strong.sum(0).max()), int(strong.sum(1).max()))


# A faint puzzle outline (contrast 23) is invisible to the strong-pixel limits and to the reader. On a board where only
# a few cells are inexact (the rest exact) it shows as a straight line of weak differences along the cell edge (2 to 4
# px inside the tile). So on such a board rule a also requires, for the best exemplar, at most CELL_EDGE_LINE pixels
# that differ by more than CELL_WEAK in any one of the edge rows and columns (1-4 and 85-88; the bottom-row band is
# left out). Measured: dotted outline 34-36 per line, solid 89, 1-pixel render noise 0. A board that is off as a whole
# (CELL_GLOBAL_MIN or more inexact cells) cannot be judged this way (every cell differs at the edge there) and keeps
# the same limits as before work order 52.
CELL_GLOBAL_MIN = 21
CELL_WEAK = 8
CELL_EDGE_LINE = 10
CELL_SHIMMER_MIN = 12   # this many inexact cells: the render shimmers on the board; the edge line is then judged with a higher threshold
# Work order 62 (review 57, Medium): on a shimmering board (12 to 20 inexact cells) the edge lines of a plain cell are noisy
# at the weak threshold (up to 53 pixels in one line, as many as a faint dotted outline gives) so the faint outline of a
# cell with a noisy interior was no longer stopped. Shimmer is small in amplitude, an outline dot is not: counted at
# CELL_EDGE_STRONG (a pixel that differs by more than 16) the worst edge line of the 18 inexact cells of arena-1209 z1, z1b,
# z1c, z1d (72 cell readings) has at most 13 such pixels, and the same cells with a 1 px dotted outline (dots every 5 px at
# the lines 2 and 87, contrast 23, 32 and 64) have 17 to 26. The limit is 15. An outline of contrast 18 or less is not stopped
# on a shimmering board (6 to 19 pixels, no limit separates it); on a board with few inexact cells the strict rule above
# (weak threshold, limit 10) still stops it.
CELL_EDGE_STRONG = 16
CELL_EDGE_STRONG_LINE = 15
EDGE_LINES = (1, 2, 3, 4, 85, 86, 87, 88)


def _edge_top(diff, threshold, bottom, mask=None):
    flags = diff > threshold
    if bottom:
        flags[CELL_BOTTOM_BAND:] = False
    if mask is not None:
        flags[mask] = False
    return max([int(flags[r].sum()) for r in EDGE_LINES] + [int(flags[:, c].sum()) for c in EDGE_LINES])


def edge_line_ok(cell, label, gallery, bottom=False, shimmer=False, mask=None):
    """True if no edge row or column of CELL stands out against its exemplars of LABEL (work orders 52, 57 and 62).

    SHIMMER is false (few inexact cells on the board): the cell passes if for ANY exemplar of the label at most CELL_EDGE_LINE
    pixels in any edge line differ by more than CELL_WEAK (work order 52: a skull, crack or outline on an otherwise exact
    board; the strong-pixel limits and the reader alone do not see them).
    SHIMMER is true (CELL_SHIMMER_MIN or more inexact cells; arena-1209/z1 has 18): the NEAREST exemplar (the one with the
    fewest weak differences; a far exemplar has a noisy interior and would hide a line) must have at most
    CELL_EDGE_STRONG_LINE pixels in any edge line that differ by more than CELL_EDGE_STRONG."""
    nearest = None
    for base, example in gallery:
        if base != label:
            continue
        diff = cell_difference(cell, example)
        weak = diff > CELL_WEAK
        if bottom:
            weak[CELL_BOTTOM_BAND:] = False
        own = resolve_mask(mask, cell, example)
        if own is not None:
            weak[own] = False
        if not shimmer and _edge_top(diff, CELL_WEAK, bottom, own) <= CELL_EDGE_LINE:
            return True
        if nearest is None or int(weak.sum()) < nearest[0]:
            nearest = (int(weak.sum()), diff, own)
    if nearest is None:
        return True
    return shimmer and _edge_top(nearest[1], CELL_EDGE_STRONG, bottom, nearest[2]) <= CELL_EDGE_STRONG_LINE


# Issue #95: the look above comes only on a board with at most 20 cells that differ from the exemplars, and no board of today is one: a rune is drawn a little differently at each place (two tones of wood, the
# size), and the exemplars have 34 of the 180 pairs of a colour and a place. At ONE place the game draws a plain rune the same every time, pixel for pixel (23,917 recorded cells: 88 percent equal the most
# common picture of their pair). So today_atlas() has that picture for each pair. Where 10 cells or more of a board equal it, each other cell that rule a takes is asked one thing more: does a LINE or a CRACK
# stand out? The limits are the ones of the strict form (CELL_WEAK, CELL_EDGE_LINE). The light of a neighbour is no line: the gold ring of an eye badge covers 24 pixels of an edge in 3 of its 9 parts (10
# pixels each), a fire hazard 44 in 5, the sparks of GO and END up to 7 parts. So a line must reach LINE_PARTS parts. A cell with pixels that rule a leaves out (beside GO or END, in or beside a yellow bracket,
# iced) is asked for a line only: sparks and the shine of a bracket reach the middle of a rune.
# On the 807 recorded boards with 10 such cells or more this look stops no plain rune. The glow of a special rune fills an edge beside it on 3 of them: the reader stops on that rune before.
LINE_PARTS = 8
CELL_MIDDLE = slice(20, 70)


def as_today(cell, name, place):
    """True when the 90x90 CELL is the plain rune NAME at PLACE as the game draws it today, pixel for pixel. Not compared: the top row (the tip of the rune above reaches into it) and, in the bottom row
    of the board, the band (CELL_BOTTOM_BAND)."""
    example, end = today_atlas().get((name, place)), CELL_BOTTOM_BAND if place >= 24 else 90
    return example is not None and np.array_equal(cell[1:end], example[1:end])


def unlike_today(cell, name, place, mask=None):
    """(boolean 90x90: the pixels of CELL that differ from the plain rune NAME at PLACE as the game draws it today, boolean 90x90: the ones of them that are darker there). MASK: the pixels that rule a leaves
    out for this cell; the top row and, in the bottom row of the board, the band are left out too (as_today)."""
    example = today_atlas()[name, place]
    seen = channel_max(cv2.absdiff(cell, example)) > CELL_WEAK
    seen[0] = False
    if place >= 24:
        seen[CELL_BOTTOM_BAND:] = False
    own = resolve_mask(mask, cell, example)
    if own is not None:
        seen[own] = False
    return seen, seen & (channel_max(cv2.subtract(example, cell)) > CELL_WEAK)


def stands_out(cell, name, place, mask=None, middle=True, glow=None):
    """What stands out on CELL against the plain rune NAME at PLACE as the game draws it today: words for the stop, or '' (issue #95). MASK: the pixels that rule a leaves out for this cell. MIDDLE False: the
    middle of the rune is not asked. GLOW (work order 175): boolean 90x90, the pixels that the light of a locked rune beside the cell reaches: in the middle the ones of them that are only brighter say nothing."""
    seen, darker = unlike_today(cell, name, place, mask)
    for line in [seen[n] for n in EDGE_LINES] + [seen[:, n] for n in EDGE_LINES]:
        if int(line.sum()) > CELL_EDGE_LINE and int(line.reshape(9, 10).any(1).sum()) >= LINE_PARTS:
            return f'a line along an edge of the rune ({int(line.sum())} pixels)'
    if glow is not None:
        seen = seen & (darker | ~glow)
    count = int(seen[CELL_MIDDLE, CELL_MIDDLE].sum())
    return f'a mark or a crack in the middle of the rune ({count} pixels)' if middle and count > CELL_EDGE_LINE else ''


# Issue #175: a cell that the owner set counts on no side, so beside 4 set runes and more fewer than 21 cells differ from the exemplars. Then the old look for a line comes (edge_line_ok), and it compares a plain
# rune with exemplars of OTHER places: on 1,008 recorded boards it refused a plain rune on 6 percent of the draws with 4 set runes and on 49 percent with 8. Where the pictures of today can be used, the old
# question is asked against the picture of the same place: a cell that equals it is plain. In any other cell an edge line with more than CELL_EDGE_LINE pixels that differ is a stop as before, but for the light
# of a neighbour. Of 300 recorded edges with such a line 298 lie beside a cell under a known mark or one that is no plain rune (the gold ring of an eye badge, a fire hazard, lightning, the glow of a locked rune,
# the sparks of GO and END); the two others have 11 and 12 pixels. 293 have at most 7 darker pixels in the four lines: light adds, and the gold ring covers a few. A line over 8 of the 9 parts of an edge and a
# mark in the middle are a stop there too (stands_out).
CELL_EDGE_DARKER = 8
CELL_LIGHT = 2000   # so many pixels of a cell that is no plain rune differ from each plain rune of today (recorded: a rune with a skull 2,277 and more, an enhanced one 4,406, one with an eye badge 5,286; a plain
#                     rune with the light of a neighbour in it 1,702 at most). Without it two halves of one line, on two plain runes beside each other, would each be the light of the other
SIDES = (((0, -1), False, slice(1, 5)), ((0, 1), False, slice(85, 89)), ((-1, 0), True, slice(1, 5)), ((1, 0), True, slice(85, 89)))   # (the step to the neighbour, are its edge lines columns, these lines)


def gives_light(cell, place, known=()):
    """Issue #175: True when the CELL at PLACE can throw light on the cells beside it: it lies under a known mark (KNOWN: these cells), or it is no plain rune of any colour (CELL_LIGHT)."""
    return (place % 6, place // 6) in known or all(int(unlike_today(cell, name, place)[0].sum()) >= CELL_LIGHT for name in NAMES.values())


def neighbours_light(cells, name, place, mask=None, known=()):
    """Issue #175: True when each edge line of the cell at PLACE of CELLS (the 30 tiles of a board) that differs from the plain rune NAME of today in more than CELL_EDGE_LINE pixels shows the light of a
    neighbour: on that side of the cell (straight or at a corner) lies one that gives_light, and at most CELL_EDGE_DARKER pixels of the four lines are darker. MASK as in stands_out; KNOWN: the cells under a mark."""
    seen, darker = unlike_today(cells[place], name, place, mask)
    for (dx, dy), columns, lines in SIDES:
        side, dark = (seen.T[lines], darker.T[lines]) if columns else (seen[lines], darker[lines])
        if int(side.sum(1).max()) <= CELL_EDGE_LINE:
            continue
        beside = [(place % 6 + dx + a * dy, place // 6 + dy + a * dx) for a in (-1, 0, 1)]
        if int(dark.sum()) > CELL_EDGE_DARKER or not any(0 <= x < 6 and 0 <= y < 5 and gives_light(cells[6 * y + x], 6 * y + x, known) for x, y in beside):
            return False
    return True


def within_band(cell, example, mask=None):
    """Bottom-row band (rows CELL_BOTTOM_BAND..89): the frame under the board moves there, so it gets its own, looser limits.
    Measured on 17 saved boards (arena-task run7 to run13, 92 plain bottom-row cells whose rune above the band is exact):
    at most 90 strong pixels, at most 90 in one ROW (a whole ornament row shifts: plain Wood at 1,4). The limits keep a
    margin: 140 pixels in total; a row may be as wide as the cell."""
    strong = cell_difference(cell, example)[CELL_BOTTOM_BAND:] > CELL_STRONG
    mask = resolve_mask(mask, cell, example)
    if mask is not None:
        strong[mask[CELL_BOTTOM_BAND:]] = False
    return int(strong.sum()) <= CELL_BAND_STRONG and int(strong.sum(1).max()) <= CELL_BAND_ROW


def within_limits(stats):
    count, blob, line = stats
    return count <= CELL_MAX_STRONG and blob <= CELL_MAX_BLOB and line <= CELL_MAX_LINE


def tolerant_cell_match(cell, label, gallery, bottom=False, mask=None):
    """True if CELL matches an exemplar of LABEL within the rules above."""
    small = cv2.resize(cell, (18, 18), interpolation=cv2.INTER_AREA).astype(np.int16)
    ranked = sorted((int(np.abs(small - cv2.resize(ex, (18, 18), interpolation=cv2.INTER_AREA).astype(np.int16)).sum()), n)
                    for n, (base, ex) in enumerate(gallery) if base == label)
    for _, n in ranked:   # every exemplar of the color, nearest first; the first one inside the limits is enough
        if within_limits(cell_strong_stats(cell, gallery[n][1], bottom, mask)) and (not bottom or within_band(cell, gallery[n][1], mask)):
            return True
    return False


def embed_board(board):
    frame = np.zeros((1170, 540, 3), np.uint8)
    frame[620:1070] = board
    return frame


def answer_pixels(cell, small, bottom=False):
    return within_limits(cell_strong_stats(cell, small, bottom)) and (not bottom or within_band(cell, small))


SOFT_BORDER, SOFT_BOTTOM, SOFT_CORNER, SPILL = 8, 18, 24, 8   # pixels (90x90 cell): the glow lines along a bracket cell, the glow at its bottom (p01.png), its corner blocks, the spill into a neighbour


def soft_masks(soft):
    """{cell: bool mask 90x90, True = not compared} for the cells next to and the cells that are SOFT (work order 77 round 2). SOFT is {(x, y): kind}:
    `position` (yellow brackets): the border band, the bottom 18 rows (the glow) and the four corner blocks of the cell are left out, the rest of the rune is judged as usual;
    `iced`: only the two top corner patches are compared (the crystal covers the rest; a skull or an emblem in a top corner still shows);
    `both` (an iced rune inside brackets): nothing is compared (the reader flags, the skull test and the colour read still apply).
    Every neighbour (8 directions) leaves out the strip or corner square that faces such a cell: the corner blocks and the crystal hang over the cell edge
    (measured on fz01.png and p01.png: the neighbours failed the edge-line rule)."""
    masks = {}
    def get(cell):
        return masks.setdefault(cell, np.zeros((90, 90), bool))
    for (x, y) in soft:
        for dx in (-1, 0, 1):
            for dy in (-1, 0, 1):
                if (dx or dy) and 0 <= x + dx < 6 and 0 <= y + dy < 5:
                    ys = slice(0, SPILL) if dy == 1 else slice(90 - SPILL, 90) if dy == -1 else slice(0, 90)
                    xs = slice(0, SPILL) if dx == 1 else slice(90 - SPILL, 90) if dx == -1 else slice(0, 90)
                    get((x + dx, y + dy))[ys, xs] = True
    for cell, kind in soft.items():
        own = get(cell)
        if kind == 'position':
            own[:SOFT_BORDER, :] = own[-SOFT_BOTTOM:, :] = own[:, :SOFT_BORDER] = own[:, -SOFT_BORDER:] = True
            for ys in (slice(0, SOFT_CORNER), slice(90 - SOFT_CORNER, 90)):
                for xs in (slice(0, SOFT_CORNER), slice(90 - SOFT_CORNER, 90)):
                    own[ys, xs] = True
        else:
            keep = np.zeros((90, 90), bool)
            if kind == 'iced':
                keep[:22, :20] = keep[:22, 70:] = True
            own |= ~keep
    return masks


SPILL_DEPTH = 45        # pixels (90x90 cell): how far the burst of a GO tag and the sparks of an END mark reach into a neighbour
SPILL_MAX = 450         # more new pixels of the spill colours than this in the strip are no spill (a real glow or a blob is not excused); recorded: 73 to 335 strong pixels in the strip, all of them in the colours of the mark
SPILL_KINDS = ('go', 'end', 'shock')
# Issue #12: the lightning of a SHOCKED rune (電擊) reaches into the runes beside it: on 80 recorded boards with shocked runes the cell check refused 377 of 614 neighbours that the reader calls plain. The
# lightning is ADDED light that is blue or white (shock_light). On the 32 of these boards with plain runes (381 neighbours) nearly all strong differences of a neighbour are such light (at most 45 others on 379
# of them), they lie in the 30 pixels at the shocked rune (farther away 29 pixels at most in one cell), and one cell has 1,205 of them at most. Everything else in the cell is judged as before, but for one thing
# (issue #206, L1): light makes nothing darker, so in the middle of such a rune only darker pixels are a mark or a crack (stands_out).
SHOCK_DEPTH = 30
SHOCK_MAX = 1250
SHOCK_BLUE = 225          # a blue channel that is full: the light adds nothing to it on a Water rune or in the white core of an arc
# Work order 110 (issues #10, #9, #40): the colour mask above fails where the rune has the colour of the sparks (a Water or Wood gem under the green burst of GO, a Dark or Heart gem under the red
# sparks of END: `theirs` then covers the whole rune and nothing is excused; 17 of 88 recorded GO/END references stopped at a neighbour for this reason). A spark is a thin SLIVER of ADDED LIGHT: a
# connected patch of strong differences (against the exemplar of the label) in the facing strip, at most SLIVER_AREA pixels, at most SLIVER_WIDTH wide (the short side of its rotated box), whose
# pixels are BRIGHTER than the exemplar in every channel (an overlay of light never darkens: no channel below -SLIVER_DARKER) by at least SLIVER_ADDED in one channel, and whose light is the light of
# the mark (END: red dominates the added light, or the pixels are red, orange or yellow; GO: green dominates, or the pixels are lime, green or cyan). It does not depend on what colour the rune is. A
# defect is no sliver: a blob, a wide patch, a patch that darkens or changes the rune, a patch outside the facing strip stays a difference; the total is capped (SPILL_MAX) and the limits of the
# cell rule still apply to everything that is left.
SLIVER_AREA = 260
SLIVER_WIDTH = 12
SLIVER_ADDED = 100
SLIVER_DARKER = 40
# Work order 127 (issue #79): a red END spark on a red Fire rune cannot ADD 100: the channel is full. gods-night/b cd399 (END on a glass Wood at 5,3): the Fire rune above it has one patch of 66 pixels of pure
# spark red (B 0, G 1, R 254) where the rune is (0, 1, 156): the light added 98 and the stop was `unknown_or_special_cell:5,2`. A patch whose lit channel is FULL (mean at least SLIVER_FULL) counts as added
# light when it added at least SLIVER_ADDED_FULL; every other condition of a sliver stays (thin, small, no channel darker, the light of the mark, the cap).
SLIVER_FULL = 250
SLIVER_ADDED_FULL = 85


def spark_light(cell, example, body, kind):
    """True when the pixels BODY (boolean 90x90) of CELL are the light of a spark of KIND on the EXAMPLE of the rune (see SLIVER_ADDED)."""
    delta = (cell.astype(int) - example.astype(int))[body].mean(0)   # B, G, R
    full = cell.astype(int)[body].mean(0)[int(delta.argmax())] >= SLIVER_FULL and delta.max() >= SLIVER_ADDED_FULL   # work order 127: the lit channel is full, it cannot add more
    if delta.min() < -SLIVER_DARKER or (delta.max() < SLIVER_ADDED and not full):
        return False
    hue = int(np.median(cv2.cvtColor(cell, cv2.COLOR_BGR2HSV)[..., 0][body]))
    if kind == 'go':
        return bool(delta[1] >= max(delta[0], delta[2]) - 20 or 30 <= hue <= 100)
    return bool(delta[2] >= max(delta[0], delta[1]) - 20 or hue <= 35 or hue >= 150)


def spark_slivers(cell, example, strip, kind):
    """Boolean 90x90: the spark slivers of CELL (see SLIVER_AREA) in the facing STRIP, judged against the EXAMPLE of the rune: patches of strong differences that are thin, small and the added light of KIND."""
    strong = (cell_difference(cell, example) > CELL_STRONG) & strip
    out = np.zeros((90, 90), bool)
    if not strong.any():
        return out
    count, labels, stats, _ = cv2.connectedComponentsWithStats(strong.astype(np.uint8), connectivity=8)
    for i in range(1, count):
        area = int(stats[i, cv2.CC_STAT_AREA])
        if area > SLIVER_AREA:
            continue
        body = labels == i
        ys, xs = np.nonzero(body)
        (_, _), (rw, rh), _ = cv2.minAreaRect(np.stack([xs, ys], 1).astype(np.float32))
        if min(rw, rh) > SLIVER_WIDTH or not spark_light(cell, example, body, kind):
            continue
        out |= body
    return out


def shock_light(cell, example):
    """The pixels of CELL (boolean 90x90) that are the EXAMPLE of the rune with blue or white light added: no channel is darker, one is much brighter, and blue gained as much as the others or is full."""
    delta = cell.astype(np.int16) - example.astype(np.int16)
    blue = (delta[..., 0] >= delta[..., 1:].max(axis=2) - 20) | (cell[..., 0] >= SHOCK_BLUE)
    return (delta.min(axis=2) >= -SLIVER_DARKER) & (delta.max(axis=2) >= SLIVER_DARKER) & blue


def spill_palette(cell, kind):
    """The pixels of CELL in the colours of the GO burst (lime and green sparks) or of the END sparks (red and orange)."""
    h, s, v = (c.astype(int) for c in cv2.split(cv2.cvtColor(cell, cv2.COLOR_BGR2HSV)))
    white = (s < 70) & (v >= 225)   # the hot centre of a spark
    if kind == 'go':
        return ((h >= 25) & (h <= 130) & (s >= 70) & (v >= 140)) | white
    return (((h <= 25) | (h >= 165)) & (s >= 110) & (v >= 150)) | white


def spill_masks(spill, left_out=None):
    """Work order 80 (the start/end shield 始終盾): {cell: mask function} for the neighbours (8 directions) of the GO and END cells. SPILL is {(x, y): `go` | `end`}.
    The GO burst and the END sparks reach over the edge into the next cell (sat-1212 battle 2 wave 5: 5,1 and 1,2; battle 3 wave 3: 1,0; battle 5 wave 5: 2,0)
    and move every frame, so a user answer for such a cell never fits twice. In the strip of the neighbour that faces the mark (SPILL_DEPTH pixels, a corner
    square for a diagonal neighbour) the pixels in the colours of that mark that the exemplar of the rune does not have at the same place are not compared:
    the rest of the cell is judged as usual, and a strip with more than SPILL_MAX such pixels (a glow, a blob) is not excused. A GO or END cell itself is exempt.
    Work order 110: the colour mask excuses nothing where the rune has the colour of the sparks, so the strip also leaves out the spark SLIVERS (spark_slivers: thin, small patches of added light in the
    colour of the mark, found against the exemplar of the rune, whatever its colour), up to SPILL_MAX pixels. Everything else in the cell is judged as before.
    LEFT_OUT (work order 110 round 2, review Low): a dict that the masks fill with {cell: sliver pixels left out} so that the caller can log which neighbour needed the new rule. A mask runs
    once for each comparison of its cell: the number is the one of the comparison that left out the most, not the sum of them."""
    parts = {}
    for (sx, sy), kind in spill.items():
        for dx in (-1, 0, 1):
            for dy in (-1, 0, 1):
                nx, ny = sx + dx, sy + dy
                if (dx or dy) and 0 <= nx < 6 and 0 <= ny < 5 and (nx, ny) not in spill:
                    strip, deep = np.zeros((90, 90), bool), SHOCK_DEPTH if kind == 'shock' else SPILL_DEPTH
                    rows = slice(90 - deep, 90) if dy == -1 else slice(0, deep) if dy == 1 else slice(0, 90)   # the mark is below (dy = -1 for the neighbour: sy - ny = -dy)
                    cols = slice(90 - deep, 90) if dx == -1 else slice(0, deep) if dx == 1 else slice(0, 90)
                    strip[rows, cols] = True
                    parts.setdefault((nx, ny), []).append((strip, kind))
    out = {}
    for cell, items in parts.items():
        def make(items=items, where=cell):
            def fn(frame_cell, example):
                found, left = np.zeros((90, 90), bool), 0
                for strip, kind in items:
                    if kind == 'shock':   # issue #12
                        new = shock_light(frame_cell, example) & strip
                        found |= new if int((new & (cell_difference(frame_cell, example) > CELL_STRONG)).sum()) <= SHOCK_MAX else False
                        continue
                    mine = spill_palette(frame_cell, kind) & strip
                    theirs = cv2.dilate(spill_palette(example, kind).astype(np.uint8), np.ones((5, 5), np.uint8)).astype(bool)
                    new = mine & ~theirs
                    if int(new.sum()) <= SPILL_MAX:
                        found |= new
                    slivers = spark_slivers(frame_cell, example, strip, kind)   # work order 110: thin patches in the colours of the mark, whatever the colour of the rune
                    if int(slivers.sum()) <= SPILL_MAX:
                        found |= slivers
                        left += int(slivers.sum())
                if left_out is not None and left:
                    left_out[where] = max(left_out.get(where, 0), left)
                return cv2.dilate(found.astype(np.uint8), np.ones((3, 3), np.uint8)).astype(bool)
            return fn
        out[cell] = make()
    return out


def both_masks(first, second):
    """One mask from two (arrays or functions of (cell, exemplar)); None when both are None."""
    if first is None or second is None:
        return first if second is None else second
    return lambda cell, example: resolve_mask(first, cell, example) | resolve_mask(second, cell, example)


def spill_of(marked, shocked=()):
    """{cell: kind} of the GO and END cells of a mark_info result (none when the board has no start/end marks), and of the SHOCKED cells of the move (issue #12): the picture has proven each of them."""
    route = marked.get('route') if marked else None
    return {**{tuple(cell): 'shock' for cell in shocked}, **({route[0]: 'go', route[1]: 'end'} if route else {})}


def unused_answer(answers, cell):
    """The words for a stop when rule b had a saved answer for CELL of this board and did not use it, '' when there is none: an answer of the user that was given for another picture (work order 155
    round 3: board_answers.match), else a provisional answer that the mark guard refused (work order 148)."""
    changed, guard = (getattr(answers, name, {}).get(cell) for name in ('changed', 'guard'))
    return f'the answer of the user was not used: {changed}' if changed else f'a provisional answer was refused: {guard}' if guard else ''


def reader_flags(framed, exempt, soft, spill=None, labels=None, notes=None):
    """The cells that autospin's reader flags, without the exempt cells; a soft iced cell is not flagged for the `+` that the reader reads from ice (`Fire+`),
    every other flag on a soft cell stays (thorn, curse, weathered ...).
    Work order 110: with SPILL (the GO and END cells, see spill_of) and LABELS (the plan's colour of each of the 30 cells) a cell next to END that the reader flags with a lone `$` (`Light$`: the
    fire-hazard test counts the red pixels of the END sparks) is not flagged when special_cells.end_spill_explained proves that it is only the sparks (an END spark has its centre in the cell, the
    cell has no red outside the sparks, read with the sparks painted out its colour is confident) AND that colour is the plan's colour of the cell. The order 96 rule for the solver and the gate, now
    also for the cell check of the planning side (before, the solver played the cell as Light and this check stopped on the same flag). One line per such cell goes to NOTES."""
    import special_cells
    out, listed = set(), []
    for x, y, label in special_cells.inspect(framed) or []:
        listed.append((x, y, label))
        if (x, y) in exempt:
            continue
        if soft.get((x, y)) in ('iced', 'both') and re.fullmatch(r'[A-Za-z]+\+', label):
            continue
        out.add((x, y))
    end = next((c for c, kind in (spill or {}).items() if kind == 'end'), None)
    if end is not None and labels is not None and out:
        for cell, (colour, share) in special_cells.end_spill_explained(framed, end, [c for c in listed if (c[0], c[1]) in out]).items():
            if labels[cell[1] * 6 + cell[0]] == colour:
                out.discard(cell)
                if notes is not None:
                    notes.append(f'cell {cell[0]},{cell[1]} {colour}: the reader flag is the END sparks spilling over from {end[0]},{end[1]}; read with the sparks painted out it is {colour} (vote {share:.2f}), the plan colour')
    return out


def ordinary(board, labels, gallery, exempt=(), *, answers=None, now=None, review=None, soft=None, spill=None, dead=(), owner=None, locked=()):
    """Raise Stop unless every cell is ordinary. Returns one line per accepted inexact cell (the caller logs them).

    Exact pixels always pass. Every other cell passes by rule a, b or c (see the comment above CELL_BOTTOM_BAND).
    Compare only with exemplars of the recognizer's color. Never supply a solver label.
    EXEMPT: cells under a known mark (mark_info: GO, END, skull, no-entry sign, lock glow). marks.py read the colour
    under each of them; they are not compared with the gallery. Every other cell keeps the full rule.
    SPILL (work order 80): {(x, y): 'go' | 'end'}, the GO and END cells (they are also EXEMPT); their neighbours are compared without the burst and the sparks
    that reach over the edge (spill_masks).
    SOFT (work order 77 round 2): {(x, y): 'position' | 'iced' | 'both'}, the cells that play as their colour although a bracket or ice covers part of
    them. They are NOT exempt: they are compared with the gallery without the covered pixels (soft_masks), the reader's flags still count, and
    their neighbours leave out the strip that the bracket glow or the crystal spills into.
    DEAD (work order 164): the cells on which the caller saw a Pandora skull; rule e (skull_rule) can take such a cell where the other rules do not. The fast loop gives none: rule e is not for it.
    ANSWERS: list from board_answers.recent (default: read the saved answers when a cell needs them); NOW and REVIEW
    are for tests.
    OWNER (work order 160): {(x, y): the plain label that the reader gives the cell by itself, or None}: the cells whose colour the owner set in the app (LABELS has his colour there). They are not
    judged here, and no other cell is judged more loosely because of them. A set cell counts on NO side of the two numbers that make the check of the other cells looser (from CELL_GLOBAL_MIN inexact
    cells on no edge line is asked, from CELL_SHIMMER_MIN on a softer one): not as an inexact cell (review 161, M1: 20 set weathered or enhanced runes are always inexact, and then the outline of another
    rune passed), and not as an exempt one, which would lower the number. It is not left out when a saved answer looks for its board, and the flags of the reader for the other cells are read when a set
    cell is the only inexact one (against the label of the reader; without a label, when it is no saved rune of any colour).
    LOCKED (work order 175): the cells of EXEMPT that lie under the lock glow. They count on no side of these numbers either: a board has up to 30 of them, and with 20 no look at all was left for the other
    ten runes. Their light reaches into the cells beside them (glow_board.STILL; stands_out: GLOW).
    """
    owner = dict(owner or {})
    soft = dict(soft or {})
    masks = soft_masks(soft)
    left_out = {}   # {cell: spark sliver pixels that the rule of work order 110 left out}, for the log line of rule a
    spills = spill_masks(spill or {}, left_out)   # work order 80: the burst and the sparks of a GO / END cell over the edge of its neighbours
    lightning = {(x, y) for x, y in spills if (x, y) not in masks and all(kind == 'shock' for (u, v), kind in spill.items() if max(abs(u - x), abs(v - y)) == 1)}   # beside shocked runes, and no other mark reaches in
    cells = tiles(board)
    inexact = [i for i, (cell, label) in enumerate(zip(cells, [owner.get((i % 6, i // 6), label) for i, label in enumerate(labels)], strict=True))
               if (i % 6, i // 6) not in exempt
               and not any((base == label or label is None) and np.array_equal(cell, example) for base, example in gallery)]
    if not inexact:
        return []
    import special_cells
    framed = embed_board(board)
    others = sum((i % 6, i // 6) not in owner for i in inexact)   # work order 160: the inexact cells that nobody set
    limit = CELL_GLOBAL_MIN - len(set(exempt) - set(owner) - set(locked))
    whole_board = others >= limit   # the render changed everywhere: edge lines cannot tell an outline
    # Work order 155 (issue #135): the edge form that rule a asks on THIS board, in words, for the mark guard of rule b (a provisional answer is asked the same form).
    # It is read from the two values that rule a itself reads below (whole_board, and OTHERS: the inexact cells that nobody set, work order 160); rule a is not changed.
    edge = 'none' if whole_board else 'shimmer' if others >= CELL_SHIMMER_MIN else 'strict'
    # Issue #95: one more look, with the runes of today. TODAY: 10 cells or more equal them (the count of WHOLE_BOARD: an exempt cell lowers the number, a cell that the owner set and a locked one do not).
    looks = {i: as_today(cells[i], labels[i], i) for i in range(30) if (i % 6, i // 6) not in exempt and (i % 6, i // 6) not in owner}
    today = any(looks.values()) and sum(not same for same in looks.values()) < limit
    glows = {}   # {place: the pixels that the light of a locked rune beside the cell reaches}
    if locked:
        far = glow_board.distance(locked)
        glows = {i: near for i, near in enumerate(tiles(far < glow_board.STILL)) if near.any()}
    flagged = None   # cells that autospin's reader flags; read once, only when a cell passes the pixel limits
    notes, covered, enhanced_cells = [], set(), None
    skulls = None
    badges = None    # work order 85: the eye-badge cells of the frame (the reading of the node run of special_cells.inspect), read once
    for i in inexact:
        col, row = i % 6, i // 6
        if (col, row) in owner:
            continue
        where, label = f'{col},{row}', labels[i]
        mask = both_masks(masks.get((col, row)), spills.get((col, row)))
        takes = lambda saved: tolerant_cell_match(cells[i], label, saved, bottom=row == 4, mask=mask)   # noqa: E731, B023  (called in this pass of the loop only)
        fine = takes(gallery) and (whole_board or edge_line_ok(cells[i], label, gallery, bottom=row == 4, shimmer=others >= CELL_SHIMMER_MIN, mask=mask)
                                   or today and (looks[i] or neighbours_light(cells, label, i, mask, exempt)))   # issue #175: the same question against the picture of this place
        beside = (col, row) in lightning
        odd = stands_out(cells[i], label, i, mask, middle=mask is None or beside, glow=np.ones((90, 90), bool) if beside else glows.get(i)) if fine and today and not looks[i] else ''
        if odd and takes(atlas()[-6:]):   # a saved rune with a Pandora skull: the skull is no line and no crack
            odd = ''
        if fine:   # (also when the look stops the cell: rule d below must know what the reader says of it)
            if flagged is None:
                try:
                    flagged = reader_flags(framed, {*exempt, *owner}, soft, spill, labels, notes)   # the reader misreads a mark: marks.py explained it
                except special_cells.Refused as e:
                    raise Stop(f'unknown_or_special_cell:{where}: {e}') from e
            if not odd and (col, row) not in flagged:
                slivers = left_out.get((col, row))
                notes.append(f'cell {where} {label}: not pixel-identical, accepted by rule a (tolerant match, reader sees an ordinary cell)'
                             + (f'; {slivers} spark sliver pixels of the GO/END mark were left out (work order 110)' if slivers else ''))
                continue
        if answers is None:
            import board_answers
            try:
                answers = board_answers.recent(review, now, board=cells, similar=answer_pixels, skip=set(exempt), edge=edge)
            except (OSError, ValueError, KeyError, TypeError, cv2.error):
                answers = []   # unusable answers count as none; rule c may still apply
        import board_answers

        def reader_says(cell=(col, row), where=where):
            """Work order 148 round 2: True when the reader flags this cell on the live board. Asked only for a PROVISIONAL answer (board_answers.match): such an answer
            never stands in for the reader, and not for the look with the pictures of today (issue #95). The flags are read once, as for rule a."""
            nonlocal flagged
            if odd:   # noqa: B023  (called in this pass of the loop only)
                return True
            if flagged is None:
                try:
                    flagged = reader_flags(framed, {*exempt, *owner}, soft, spill, labels, notes)
                except special_cells.Refused as e:
                    raise Stop(f'unknown_or_special_cell:{where}: {e}') from e
            return cell in flagged
        said = board_answers.match(answers, cells[i], col, row, label, lambda cell, small: answer_pixels(cell, small, row == 4), flagged=reader_says, edge=edge, mask=mask)
        if said:
            covered.add((col, row))
            notes.append(f'cell {where} {label}: accepted by rule b ({said[0]})')
            continue
        if badges is None:
            badges = special_cells.badges_of(framed)
        if skulls is None:
            # a skull on a badge cell: the fast loop never plays a board with a skull (mark_info). DEAD too (review 166, M2): the skull lies ABOVE the green grid, so on the board without the grid its score can
            # fall below the limit, and rule d would then take the rune before rule e compares the part that the skull leaves free
            skulls = set(dead) | (set(marks.analyse(framed).skulls) if badges.accepted else set())
        rule_d = badge_rule(badges, (col, row), label, flagged, skulls)   # work order 85: the kind race_badge (the eye badge): the base colour, by the standing rule of the user
        if rule_d:
            covered.add((col, row))
            notes.append(f'cell {where} {label}: accepted by rule d ({rule_d})')
            continue
        if enhanced_cells is None:
            enhanced_cells = enhanced_letters(framed, [(i % 6, i // 6) for i in inexact if (i % 6, i // 6) not in owner])
        note = enhanced_cells.get((col, row))
        if note and note['name'] == label:
            covered.add((col, row))
            notes.append(f'cell {where} {label}: accepted by rule c ({enhanced_describe((col, row), note)})')
            continue
        if (col, row) in dead:   # work order 164: a Pandora skull is harmless; the colour under it is read and the rest of the rune is a saved one (work order 166: also an enhanced one, which the reader can flag)
            why = skull_rule(framed, (col, row), label, cells[i], gallery, badges, reader_label(framed, (col, row)) if reader_says() else None)
            if why:
                covered.add((col, row))
                notes.append(f'cell {where} {label}: accepted by rule e ({why})')
                continue
        # Work order 148 (issue #125): a provisional answer for this cell of this board that the mark guard refused counts nowhere; the stop names the guard.
        unused = unused_answer(answers, (col, row))
        if (col, row) in badges.refused or (col, row) in badges.unsure:
            names, why = badges.refused.get((col, row)) or badges.unsure[(col, row)]
            raise Stop(f'unknown_or_special_cell:{where}: eye badge (race_badge), base colour not confident, candidates {names} ({why})' + (f'; {unused}' if unused else ''))
        why = '; '.join(filter(None, (odd, unused)))
        raise Stop(f'unknown_or_special_cell:{where}' + (f': {why}' if why else ''))
    # A cell that the reader flags and no answer or enhanced rule explained keeps the stop (a flagged exact cell too).
    if flagged is None:   # every inexact cell was explained by an answer or the enhanced rule: the reader still must agree
        try:
            flagged = reader_flags(framed, {*exempt, *owner}, soft, spill, labels, notes)
        except special_cells.Refused as e:
            raise Stop(f'unknown_or_special_cell:{inexact[0]%6},{inexact[0]//6}: {e}') from e
    left = sorted(flagged - covered, key=lambda c: (c[1], c[0]))
    if left:
        unused = unused_answer(answers, left[0])   # work order 148: named when the answers were read for this board
        raise Stop(f'unknown_or_special_cell:{left[0][0]},{left[0][1]}' + (f': {unused}' if unused else ''))
    return notes


@lru_cache(maxsize=1)
def skull_mask():
    """Boolean 90x90: the part of a cell that a Pandora skull covers (the skull, the small one and the purple flames): where a saved rune with the skull differs from the saved plain rune of its colour
    that is nearest to it, grown by 3 px. In at least two of the six colours (work order 166): one colour alone also differs at the lines of its symbol, which no skull covers. 43 percent of the
    cell, the lower right; the rest shows the rune."""
    saved = atlas()
    plain, marked = saved[:-6], saved[-6:]   # atlas(): the six runes with the skull are the last ones
    seen = np.zeros((90, 90), int)
    for name, cell in marked:
        seen += min((cell_difference(cell, example) > CELL_WEAK * 3 for base, example in plain if base == name), key=lambda diff: int(diff.sum()))
    return cv2.dilate((seen >= 2).astype(np.uint8), np.ones((7, 7), np.uint8)).astype(bool)


@lru_cache(maxsize=1)
def enhanced_atlas():
    """[(colour name, 90x90 picture)] of the six ENHANCED runes (the bright rune with the white symbol, no eye badge): fixtures/turn-enhanced.png, made by make_wo166_fixtures.py. The picture of an
    enhanced rune does not move, and under an eye badge the same rune lies (outside BADGE_DISC)."""
    image = screen.read_frame(HERE / 'fixtures/turn-enhanced.png')
    if image.shape != (90, 540, 3):
        raise ValueError('Invalid enhanced-rune reference.')
    return [(NAMES[k], cell) for k, cell in zip('wfgldh', np.hsplit(image, 6), strict=True)]


BADGE_DISC = np.hypot(*(np.mgrid[:90, :90] - np.array([22, 68])[:, None, None])) <= 27   # the round eye badge at the top right of a cell (recorded: 24 px round (68, 22), and its gold ring)
GLOW_FLAG = r'[A-Za-z]+[+^]'   # what the reader can say of an enhanced rune with a skull: its pale rim reads as a glass shield (`Heart+`), its bright picture as the electric candidate (`Water^`)


def skull_rule(framed, cell, label, tile, gallery, badges, flag=None):
    """Work order 164, rule e of ordinary(): a Pandora skull is harmless (verified by the user: the head comment of special_cells.py), so a rune with a skull plays as its colour. The text for the note
    line, or None when the rule does not cover the cell. The caller has seen the skull. The colour beside the skull (marks.base_colour with skull=True) must be the solver's colour LABEL, no confident
    reading (hue, symbol) may name another one, and the rest of the cell (without the pixels of skull_mask, the limits of rule a) must be ONE of three saved looks of that colour:
      a plain rune;
      an ENHANCED rune (work order 166; enhanced_atlas). Only here the reader may flag the cell (FLAG: its label), and only with a flag that the glow makes (GLOW_FLAG): the picture says what the flag
        is, because a glass shield, ice, a shock or a sign changes the rim and the symbol, which the skull leaves free;
      one of the two with an eye badge (without BADGE_DISC) whose badge colour is LABEL, or whose colour vote was split by the skull alone and LABEL is one of its two candidates.
    Another mark on the rune stops as before."""
    import overlay_read
    x, y = cell
    if flag is not None and not re.fullmatch(GLOW_FLAG, flag) or marks.base_colour(framed, x, y, skull=True) != label:
        return None
    found = overlay_read.read_cell(framed, x, y)
    if found.how == 'conflict' or found.letter not in (None, LETTER[label]):
        return None
    rest = lambda saved, hidden: tolerant_cell_match(tile, label, saved, bottom=y == 4, mask=hidden)   # noqa: E731
    names, why = badges.refused.get(cell) or badges.unsure.get(cell) or ('', '')
    if badges.accepted.get(cell) or names:
        if flag is not None or not any(rest(saved, skull_mask() | BADGE_DISC) for saved in (gallery, enhanced_atlas())):   # review 164, L1: a mark that no reader names (weathered) passed here
            return None
    if badges.accepted.get(cell):
        return f'a Pandora skull on an eye-badge rune: the badge and the colour beside the skull are {label}' if badges.accepted[cell] == LETTER[label] else None
    if names:
        return f'a Pandora skull on an eye-badge rune: the colour beside the skull is {label}, one of the candidates {names}' if 'Pandora skull' in why and label in names.split('/') else None
    if flag is None and rest(gallery, skull_mask()):
        return f'a Pandora skull: the colour beside it is {label} and the rest of the rune is plain'
    if rest(enhanced_atlas(), skull_mask()):
        return f'a Pandora skull on an enhanced rune: the colour beside it is {label} and the rest is the saved enhanced {label} rune' + (f' (the reader flag {flag} is its glow)' if flag else '')
    return None


def reader_label(framed, cell):
    """The label with which the reader flags CELL on FRAMED, or None."""
    import special_cells
    return next((label for x, y, label in special_cells.inspect(framed) or [] if (x, y) == cell), None)


def skull_marks(frame, dead):
    """Work order 166 (the owner's battle of 2026-12-26: an enhanced Heart with a skull, `ABORT=unknown-or-special 0,0:Heart+`): the runes with a Pandora skull (DEAD: their cells) that the reader flags
    only because they are enhanced. Returns ({(x, y): letter}, [log lines]) for the solver, as enhanced_marks; ordinary() judges the same cells again with the solver's letters. A cell that skull_rule
    does not take is not returned: the solver stops on it as before."""
    import special_cells
    try:
        flagged = {(x, y): label for x, y, label in special_cells.inspect(frame) or []} if dead else {}
    except special_cells.Refused:
        return {}, []   # the planning run reports it
    out, lines = {}, []
    for cell in sorted(set(flagged) & set(dead), key=lambda c: (c[1], c[0])):
        colour = marks.base_colour(frame, *cell, skull=True)
        why = skull_rule(frame, cell, colour, tiles(drag.board(frame))[6 * cell[1] + cell[0]], (), special_cells.badges_of(frame), flagged[cell]) if colour else None
        if why:
            out[cell] = LETTER[colour]
            lines.append(f'cell {cell[0]},{cell[1]}: read as {flagged[cell]}, passed to the solver as {colour} (rule e: {why})')
    return out, lines


def badge_rule(badges, cell, label, flagged=None, skulls=None):
    """Work order 85, rule d of ordinary(): a cell of the kind race_badge (enhanced race rune, the eye badge) is its base colour by the user's standing rule
    (phone/tools/known-kinds.json, with its source). Returns the text for the note line, or None when the rule does not cover the cell: no badge at the cell, a badge
    whose colour the one reader (phone/badge-runes.js) did not read with confidence, a label (the solver's colour) that differs from the badge colour, a cell that
    the reader also flags, a Pandora skull on it, or a policy that does not accept the kind or asks for an answer again."""
    sys.path.insert(0, str(PHONE / 'tools'))
    import badge_kind
    letter = badges.accepted.get(cell)
    if letter is None or badge_kind.WORD[letter] != label or (flagged and cell in flagged) or (skulls and cell in skulls):
        return None
    rule = badge_kind.policy()
    if not rule.get('accept') or rule.get('user_answer_needed'):
        return None
    return f'race_badge: enhanced race rune, the eye badge, plays as its base colour {label}; standing rule of the user, {rule["source_short"]}'


def enhanced_marks(frame, answers=None, now=None, review=None):
    """Work order 52 (point 5): cells that autospin's one-frame reader flags as the electric candidate X^ (an enhanced
    rune looks like it) and that are confirmed as enhanced runes of a base colour. Returns (marks, lines): MARKS is
    {(x, y): letter} for the solver (--mark-cells), LINES one log line per cell with the evidence.

    Confirmed by (c) enhanced.resolve (mean colour on one enhanced signature AND the classifier says enhanced), or (b) the
    user answered THIS cell within 10 minutes with a rune colour and state enhanced (same pixels as the saved crop).
    Everything else (a real shock, any other flagged cell, a user answer with another state) is not returned: the
    solver stops as before. A frame the reader accepts gives ({}, [])."""
    import special_cells
    try:
        flagged = special_cells.inspect(frame) or []
    except special_cells.Refused:
        return {}, []   # the planning run reports it
    spill, spill_lines = end_spill_marks(frame, flagged)   # work order 96: the cells that the END sparks spill on (`Light$`) play as their colour
    read_as = {(x, y): label for x, y, label in flagged if label.endswith('^') and label[:-1] in special_cells.PLAIN}
    candidates = sorted(read_as)
    if not candidates:
        return spill, spill_lines
    cells = tiles(drag.board(frame))
    framed = frame if frame.shape == (1170, 540, 3) else cv2.resize(frame, (540, 1170), interpolation=cv2.INTER_AREA)
    resolved = enhanced_letters(framed, candidates)
    out, lines = {}, []
    for x, y in candidates:
        note = resolved.get((x, y))
        if note:
            out[(x, y)] = note['letter']
            lines.append(f'cell {x},{y}: read as {read_as[(x, y)]}, passed to the solver as {note["name"]} (rule c: {enhanced_describe((x, y), note)})')
            continue
        if answers is None:
            import board_answers
            try:
                answers = board_answers.recent(review, now, board=cells, similar=answer_pixels)
            except (OSError, ValueError, KeyError, TypeError, cv2.error):
                answers = []
        import board_answers
        # Work order 148 round 2: every candidate here is a cell that the reader flags (X^), so a PROVISIONAL answer `enhanced` never names it: only the user's answer does.
        said = board_answers.match(answers, cells[6 * y + x], x, y, None, answer_pixels, states=('enhanced',), flagged=lambda: True)
        if said:
            out[(x, y)] = LETTER[said[1]]
            lines.append(f'cell {x},{y}: read as {read_as[(x, y)]}, passed to the solver as {said[1]} (rule b: {said[0]})')
        elif unused_answer(answers, (x, y)):   # work order 148: a saved answer that was not used; say why the cell stays unknown
            lines.append(f'cell {x},{y}: read as {read_as[(x, y)]}, NOT passed to the solver, {unused_answer(answers, (x, y))}')
    return {**out, **spill}, lines + spill_lines


def symbol_exempt(frame):   # returns (exempt {cell: name}, lines, badge_cells decided by the symbol)
    """Work order 96 (items 3 and 4): cells that the SYMBOL reader (symbol_runes.py) names, as {(x, y): colour name} and lines; mark_info puts them in `exempt` like the cells under a GO tag
    (the solver gets them as `--mark-cells`, ordinary() does not compare them with the gallery):
    (a) a black-and-white board (幽閉空間) whose 30 cells ALL read by their symbols with confidence: all 30 cells;
    (b) a board under the full glow of the dragon badge: the cells whose colour is confident (the checked symbol or the hue without the badge corner; work order 103); the others stay as they are (a pale
        Water gem: read by its silhouette, but only the gate with a typed board accepts that; here the board still stops on it);
    (c) a `Badge?A/B` cell that the colour vote could not decide and whose symbol names one of the two candidates (special_cells._resolve_unsure_badges, the rule of the gate).
    A cell that is already read by the reader as a plain colour is passed too (the readings agree or the cell is not read by the reader); the typed board of a hand plan is checked by the gate
    (special_cells._symbol_boards)."""
    import special_cells
    import symbol_runes
    framed = frame if frame.shape == (1170, 540, 3) else cv2.resize(frame, (540, 1170), interpolation=cv2.INTER_AREA)
    out, lines, decided = {}, [], set()
    mono = symbol_runes.monochrome_board(framed)
    glow_now = None if mono is not None else symbol_runes.dragon_board(framed)
    if mono is not None or glow_now is not None:
        # work order 103 round 2 (review 103, Medium): a cell that may be SHOCKED (lightning, or white with blue arcs that is not a pale Water read by its silhouette) is HAND on these boards: no
        # cell is named by its symbol (the shocked rune has the same label as the glow and the symbol can say the wrong colour); the old readings and their refusals stand
        why = symbol_runes.shock_refusal(framed, None if glow_now is None else {c for c, (name, how) in glow_now.items() if how == 'silhouette'})
        if why:
            return {}, [f'black-and-white or dragon board: {why}. No cell is read by its symbol'], decided
    if mono is not None:
        if all(name for name, _, _ in mono.values()):
            out = {cell: name for cell, (name, _, _) in mono.items()}
            lines.append(f'black-and-white board: all 30 cells read by their symbols (lowest similarity {min(v[1] for v in mono.values()):.2f}, lowest margin {min(v[2] for v in mono.values()):.2f}), passed to the solver as their colours')
        return out, lines, decided
    glow = glow_now
    if glow is not None:
        for cell, (name, how) in glow.items():
            if name and how != 'silhouette':   # work order 103: a pale Water gem (silhouette) needs a typed board that agrees: the gate; the tool path leaves it a question
                out[cell] = name
        lines.append(f'dragon-enhanced board: {len(out)} of 30 cells read under the glow (symbol or hue), passed to the solver as their colours')
        return out, lines, decided
    try:
        flagged = special_cells.inspect(framed) or []
    except special_cells.Refused:
        return out, lines, decided
    if isinstance(flagged, list) and any(label.startswith('Badge?') for _, _, label in flagged):
        badges = special_cells.badges_of(framed)
        pre = special_cells.PreTouch(None, review=None, inspector=lambda f: [], route=None, plan_text='')
        pre._flagged = list(flagged)
        for cell, letter in pre._resolve_unsure_badges(framed, marks.analyse(framed), badges, dict(getattr(badges, 'unsure', None) or {})).items():
            out[cell] = next(n for n, l in marks.LETTERS.items() if l == letter)
            decided.add(cell)
        lines += list(pre.notes)
    return out, lines, decided


def end_spill_marks(frame, flagged):
    """Work order 96 (item 2, issue #9 follow-up): with a GO and an END mark on the board the cells that the END sparks spill on and that the reader flags `Light$` (the fire-hazard test counts
    spark pixels) play as the colour read with the sparks painted out (special_cells.end_spill_explained). Returns (marks {(x, y): letter}, lines)."""
    import special_cells
    found = marks.analyse(frame)
    if not (found.go and found.end):
        return {}, []
    framed = frame if frame.shape == (1170, 540, 3) else cv2.resize(frame, (540, 1170), interpolation=cv2.INTER_AREA)
    explained = special_cells.end_spill_explained(framed, found.end, flagged)
    return ({cell: marks.LETTERS[colour] for cell, (colour, _) in explained.items()},
            [f'cell {x},{y}: the flag is the END sparks spilling over from {found.end[0]},{found.end[1]}; read with the sparks painted out it is {colour} (vote {share:.2f}), passed to the solver as {colour}'
             for (x, y), (colour, share) in explained.items()])


def frozen_marks(frame, review=None):
    """Work order 73 (user, 2026-12-09 and 2026-12-12: a frozen rune can be moved, never dissolves and blocks a line): the frozen runes of
    FRAME as solver marks. Returns (marks, lines): MARKS is {(x, y): 'w#'}, LINES one log line per frozen cell. The base colour of a full
    crystal is NOT read (only a faint tint shows through): the letter is the placeholder w, which the solver does not use while the rune is
    frozen (the value FROZEN has no colour).

    A frozen cell is recognised by its look (state_kinds.py, kind frozen). It is passed to the solver ONLY when the user answered the state
    frozen with the handling "may be moved, does not dissolve"; without that answer (or if the answers cannot be read) nothing is passed
    and the turn stops as before on the unknown cell, with a line that names the missing answer."""
    sys.path.insert(0, str(PHONE / 'tools'))
    import special_cells
    import state_kinds
    try:
        seen = state_kinds.recognise(frame)
    except (OSError, ValueError, KeyError, cv2.error):
        return {}, []
    cells = sorted(special_cells.frozen_seen(seen), key=lambda c: (c[1], c[0]))
    if not cells:
        return {}, []
    try:
        import board_answers
        ok, reason = special_cells.frozen_answered(board_answers.review_dir())
    except (OSError, ValueError, KeyError, TypeError, cv2.error, special_cells.Refused) as error:
        ok, reason = False, f'the saved user answers cannot be read ({error})'
    if not ok:
        return {}, [f'cell {x},{y}: frozen look, not passed to the solver: {reason}. Ask the user once (phone/tools/ask_user.py, state frozen, '
                    f'handling "{special_cells.MOVABLE_HANDLING}")' for x, y in cells]
    marks, lines = {}, []
    for x, y in cells:
        marks[(x, y)] = 'w#'
        lines.append(f'cell {x},{y}: frozen ({next(s.detail for s in seen.cells[(x, y)] if s.state == "frozen")}), passed to the solver as frozen; '
                     'base colour not readable under the crystal (placeholder Water, unused while frozen); it can be moved, never dissolves, blocks a line')
    return marks, lines


def shield_marks(frame, review=None):
    """Work order 74 (user, 2026-12-12: the two pictures of a shield are ONE state, a glass shield 加護; it always dissolves when it is matched in
    three): the glass-shield runes of FRAME as solver marks. Returns (marks, lines): MARKS is {(x, y): 'd@'} (the colour under the shield and `@`),
    LINES one log line per cell. The colour under the shield is read by marks.base_colour; a shield whose colour cannot be read stops the turn
    (the solver needs it).

    A shield is recognised by its look (state_kinds.py, kind blessed) and passed to the solver ONLY when the user answered the state (handling
    normal; an old answer `shield` counts); without that answer nothing is passed and the turn stops as before on the unknown cell, with a line
    that names the missing answer. WHAT the plan does with the shielded runes is not decided here: see require_shield_decision."""
    sys.path.insert(0, str(PHONE / 'tools'))
    import special_cells
    import state_kinds
    try:
        seen = state_kinds.recognise(frame)
    except (OSError, ValueError, KeyError, cv2.error):
        return {}, []
    cells = sorted(special_cells.shield_seen(seen), key=lambda c: (c[1], c[0]))
    if not cells:
        return {}, []
    try:
        import board_answers
        ok, reason = special_cells.blessed_answered(board_answers.review_dir())
    except (OSError, ValueError, KeyError, TypeError, cv2.error, special_cells.Refused) as error:
        ok, reason = False, f'the saved user answers cannot be read ({error})'
    if not ok:
        return {}, [f'cell {x},{y}: glass shield look, not passed to the solver: {reason}. Ask the user once (phone/tools/ask_user.py, state blessed, '
                    f'handling "{special_cells.ORDINARY_HANDLING}")' for x, y in cells]
    out, lines = {}, []
    for x, y in cells:
        colour = marks.base_colour(frame, x, y, glow=True)
        if colour is None:
            raise Stop(f'shield_colour_unreadable:{x},{y}')
        out[(x, y)] = LETTER[colour] + '@'
        detail = next(s.detail for s in seen.cells[(x, y)] if s.state == 'blessed')
        lines.append(f'cell {x},{y}: glass shield ({detail}), passed to the solver as {colour} with a shield; '
                     'it dissolves when matched in three; what the plan does with it is the decision of the wave (--shield-rule)')
    return out, lines


def require_shield_decision(shields, flags):
    """Work order 74: with glass-shield runes on the board the wave needs a decision (--shield-rule in FLAGS). Never chosen by default:
    raises Stop `plan_handoff:shield_decision` BEFORE the first move, with what must be read and the three choices."""
    if shields and not any(f.partition('=')[0] == '--shield-rule' for f in flags):
        import special_cells
        where = ' '.join(f'{x},{y}' for x, y in sorted(shields, key=lambda c: (c[1], c[0])))
        raise Stop(f'plan_handoff:shield_decision: shielded runes at {where}. {special_cells.SHIELD_DECISION}')


NOTHING_FREE = 'plan_handoff:locked_runes_cleared: '   # the phone says: No path keeps every locked rune


def free_of_locks(frame, marked, flags):
    """Work order 175: a Stop when no path can clear anything without a locked rune, before the search. `--avoid-clear` keeps every rune of a colour that has a locked rune (as before this order), so on a board
    where all 30 runes are locked (each stage of 弱化符石 begins so) nothing is left. The solver gave a path that clears nothing there, or it took the glow for the outline of a shape. FRAME: the planning
    capture; MARKED: its mark_info result; FLAGS: the options of the move (--2-match, --convert). A rune whose colour the reader does not know counts for every colour, and so does one that turns on the way of
    the finger: then the solver decides."""
    if not marked or not marked.get('locked'):
        return
    import plan_replay
    import rune_light
    two = plan_replay.letters(','.join(f.partition('=')[2] for f in flags if f.startswith('--2-match=')))
    looks = rune_light.board_looks(frame).values()
    unknown = sum(look.kind not in ('plain', 'lock') for look in looks) + sum(int(n) for f in flags if f.startswith('--convert=') for n in re.findall(r'\d+', f))
    locked = {look.colour for look in looks if look.kind == 'lock'}
    free = [colour for colour in NAMES.values() if colour not in locked and unknown + sum(look.colour == colour for look in looks) >= plan_replay.need(LETTER[colour], two)]
    if not free:
        raise Stop(NOTHING_FREE + 'each rune type that has runes enough for a group on this board has a locked rune, so a path that clears no locked rune clears nothing. Owner decision of 2026-12-22: a plan never '
                   'clears a locked rune. HAND')


def shield_under_marks(shielded, named):
    """Work order 127 (issue #79): a glass-shield rune that ALSO carries a mark whose colour another reader named (the GO tag, the END mark, a bracket, a shock): NAMED is {(x, y): colour name}.
    The plan must keep the shield of such a cell (`--mark-cells=x,y:d@`, so that the log has its SHIELD_CELLS entry and the rule of the wave counts it); before, the plain colour of the mark
    replaced the shield entry in spin_one.py and the gate refused the plan (7 of the 88 recorded GO/END references). The two readers must name ONE colour (the shield reader: marks.base_colour
    with glow; the mark reader: go_colour, end_colour ...): a difference stops the move. Returns NAMED without the shielded cells (their one entry is the shield mark)."""
    for cell in sorted(set(shielded) & set(named), key=lambda c: (c[1], c[0])):
        under = NAMES[shielded[cell][0]]
        if under != named[cell]:
            raise Stop(f'shield_colour_differs_under_mark:{cell[0]},{cell[1]}: the shield reader says {under}, the reader of the mark says {named[cell]}; look at the picture, HAND')
    return {c: n for c, n in named.items() if c not in shielded}


def sticky_marks(frame, declared, review=None, skip=(), must=False, cracks=False):
    """Work order 127 (issue #3): the sticky cells of FRAME as solver input. Returns ({(x, y): colour name}, [log lines]); ({}, []) when no cell looks sticky.
    MUST (round 2, review 127): the operator typed --sticky for THIS capture (spin.sh: every move; turn.py: the first capture of the run). Then a capture without any hazy cell stops
    (`sticky_declared_not_seen`): a sticky rune that one capture shows without its haze would be planned as a plain rune. DECLARED can be the NUMBER that the enemy text says (issue #3): a capture with more or
    fewer cells stops (`sticky_count_differs`), also a later one without any. True: the text gives no number, or the operator compares it himself.
    CRACKS (issue #177; the fast loop of turn.py): WEATHERED runes (owner_cells.weathered: the white crack, by the saved look) are stop cells of the same kind: a touch stops the move, and they clear as their
    colour. The picture names them, so nobody declares them. Not together with a sticky look: no such board was recorded. Without CRACKS (spin.sh, the service of the app) such a board stops at the cell check, as before.

    The picture gives the POSITIONS (marks.sticky_look: the glow haze of state_kinds, or the splash of rune_light.py). It cannot give the KIND: a shocked rune in its white phase has the same haze. So the cells are played only when
      * DECLARED (the operator's --sticky: the enemy text of the wave says sticky), or every hazy cell is close to a sticky example that the user answered (state_kinds, the rule of work order 62);
      * the user answered the state sticky (the handling is read as "do not touch", owner decision of 2026-12-22);
      * no hazy cell looks shocked on this capture (the white test or lightning), at most marks.STICKY_MAX cells;
      * the colour of each is read (marks.sticky_colour: Water and Light from the rune below the splash; else from the ring of the gem: Water, Light, Dark; Heart with a confident symbol; Fire and Wood have
        no recorded sample).
    Everything else stops BY NAME before the solver: sticky_look_unnamed, sticky_answer_missing, sticky_looks_shocked, sticky_too_many, sticky_colour_unreadable.
    The caller passes the cells as their colour with --stop-cell and --no-end-cell: the route never enters one (a touch stops the move), the rune may still dissolve in a group.
    Work order 175 (issue #169): a sticky rune that also looks enhanced is never dropped. A cell with the splash (marks.splashed) counts always. With DECLARED so does each cell with the haze, whatever the cell
    reader says and also when it is a confirmed enhanced rune (enhanced_marks): the route then keeps out of one rune too many, or a check behind this one stops (sticky_under_mark). Without DECLARED a cell
    with the haze alone counts as before: when the cell reader flags it as a glow (`X^`) and it is no confirmed enhanced rune. So a board without a splash is planned exactly as before.
    No cell of SKIP (the shocked cells of the move) and no locked rune (marks.find_locked) is judged here. With DECLARED a cell that reads as locked while marks.find_locked names none (it wants three on a
    board) stops: sticky_looks_locked (issue #194, review 175, L4: the plan could clear a locked rune, or keep out of it as a sticky one, without a word)."""
    count, declared = None if isinstance(declared, bool) or not declared else declared, bool(declared)
    look = marks.sticky_look(frame)
    known = set(skip) | set(marks.find_locked(frame)) if look else set()
    haze = set(look) - known - set(marks.splashed(frame)) if look and not declared else set()   # the cells that only the haze names, and nobody declared
    if haze:
        sys.path.insert(0, str(PHONE / 'tools'))
        import special_cells
        try:
            glow = {(x, y) for x, y, label in special_cells.inspect(frame) or [] if '^' in label}
        except special_cells.Refused:
            glow = set()   # the reader stopped on the frame (an outline, a dark board): the old stop of the caller follows
        known |= {c for c in haze if c not in glow} | (set(enhanced_marks(frame)[0]) & haze if glow & haze else set())
    look = {c: v for c, v in look.items() if c not in known}
    sys.path.insert(0, str(PHONE / 'tools'))
    import owner_cells
    worn = {cell: colour for cell, colour in owner_cells.weathered(frame).items() if cell not in set(skip)} if cracks else {}
    if worn and look:
        raise Stop('sticky_with_weathered: sticky cells (' + ' '.join(f'{x},{y}' for x, y in sorted(look)) + ') and weathered ones (' + ' '.join(f'{x},{y}' for x, y in sorted(worn)) + ') on one board: no such board was recorded. HAND')
    if not look:
        if declared and count is not None and not must:
            raise Stop(f'sticky_count_differs: the enemy text says {count} sticky positions and no cell of this capture looks sticky: no move was sent. Capture again; when the wave has none any more, run without --sticky')
        if declared and must:
            raise Stop('sticky_declared_not_seen: sticky positions were declared for this board (--sticky) and no cell of this capture has the glow haze. A sticky rune that a capture shows without its haze '
                       'would be played as a plain rune: no move was sent. Look at the screen: when it shows a glowing rune, capture again (run the same command again); when it shows none, run without --sticky')
        cracks = [f'WEATHERED {x},{y} {colour} (the saved look of a weathered {colour} rune): a touch stops the move, so the route never enters it (--stop-cell, --no-end-cell); it plays as {colour}'
                  for (x, y), colour in sorted(worn.items(), key=lambda one: (one[0][1], one[0][0]))]
        if declared:
            return worn, ['STICKY declared (--sticky) but no cell of this capture has the glow haze: planned as an ordinary board', *cracks]
        return worn, cracks
    cells = sorted(look, key=lambda c: (c[1], c[0]))
    where = ' '.join(f'{x},{y}' for x, y in cells)
    if declared and count is not None and len(cells) != count:
        raise Stop(f'sticky_count_differs:{where}: {len(cells)} cells look sticky and the enemy text says {count}: a cell that the reader misses would be played as a plain rune. Capture again, or HAND')
    if declared:
        import rune_light
        locked = sorted((c for c, cell in rune_light.board_looks(frame).items() if cell.kind == 'lock' and c not in known), key=lambda c: (c[1], c[0]))
        if locked:
            raise Stop('sticky_looks_locked:' + ' '.join(f'{x},{y}' for x, y in locked) + ': a rune under the lock glow on a board with sticky runes (fewer than three locked ones have no rule). HAND')
    sys.path.insert(0, str(PHONE / 'tools'))
    import special_cells
    import board_answers
    pre = special_cells.PreTouch(None, review=review or board_answers.review_dir(), sticky={})
    if not declared:
        import state_kinds
        try:
            seen = state_kinds.recognise(frame, pre._kind_exemplars())
        except (OSError, ValueError, KeyError, TypeError, cv2.error, special_cells.Refused) as error:
            raise Stop(f'sticky_look_unnamed:{where}: the rune states cannot be read ({error})') from error
        unsure = [c for c in cells if not any(s.state == 'sticky' and s.confident for s in seen.cells.get(c, []))]
        if unsure:
            raise Stop('sticky_look_unnamed:' + ' '.join(f'{x},{y}' for x, y in unsure) + ': a glow haze of a kind that the picture cannot name (not close to a sticky example that the user answered). '
                       'It can be a sticky rune, a shocked rune in its white phase, or another glow (a dragon glow, a skill effect): read the enemy text. '
                       'ONLY when the text says sticky positions (黏附): run again with --sticky. When it says 電擊: --dissolve-later C,R --first-wave-no X or --shocked-series. '
                       'Every other glow is the stop for an unknown special cell, as before work order 127: HAND'
                       + (f'. (Also glowing, and close to such an example: {" ".join(f"{x},{y}" for x, y in cells if (x, y) not in unsure)})' if len(unsure) < len(cells) else ''))   # work order 175: the app marks every cell of this text
    try:
        pre._stop_answer('sticky', cells)
    except special_cells.Refused as error:
        raise Stop(f'sticky_answer_missing:{where}: {str(error)[:260]}') from error
    if len(cells) > marks.STICKY_MAX:
        raise Stop(f'sticky_too_many:{where}: {len(cells)} cells have the glow haze, at most {marks.STICKY_MAX} are played (2 per wave were seen). HAND')
    shocked = sorted((marks.find_shocked(frame) | set(marks.halo_cells(frame))) & set(cells), key=lambda c: (c[1], c[0]))
    if shocked:
        raise Stop('sticky_looks_shocked:' + ' '.join(f'{x},{y}' for x, y in shocked) + ': white with blue lightning: a shocked rune (電擊) has another rule (--dissolve-later, --shocked-series). HAND')
    out, lines, unread = {}, [], []
    for x, y in cells:
        colour, why = marks.sticky_colour(frame, x, y)
        if colour is None:
            unread.append(f'{x},{y} ({why})')
            continue
        out[(x, y)] = colour
        lines.append(f'STICKY {x},{y} {colour} ({why}; haze S {look[(x, y)][0]}, V {look[(x, y)][1]}, gradient {look[(x, y)][2]}): the route never enters it (--stop-cell, --no-end-cell); it plays as {colour}')
    if unread:
        raise Stop('sticky_colour_unreadable:' + '; '.join(unread) + '. The colour under a sticky glow is not guessed: HAND')
    lines.append('STICKY_SOURCE: ' + ('the operator declared the kind (--sticky, from the enemy text)' if declared else 'every cell is close to a sticky example that the user answered') + '; the cells and colours are read from this capture')
    return out, lines


def sticky_without_locks(sticky, marked):
    """Work order 175: a Stop when the board with the sticky cells STICKY has locked runes too (MARKED: the mark_info result, or None): no board with both was recorded."""
    locked = (marked or {}).get('locked')
    if sticky and locked:
        text = lambda cells: ' '.join(f'{x},{y}' for x, y in sorted(cells, key=lambda c: (c[1], c[0])))   # noqa: E731
        raise Stop(f'sticky_under_mark: sticky cells ({text(sticky)}) and locked runes ({text(locked)}) on one board: no such board was recorded. HAND')


def sticky_flags(flags, cells):
    """FLAGS with --stop-cell and --no-end-cell extended by the sticky CELLS (the route never starts on, passes or ends on one)."""
    if not cells:
        return list(flags)
    out = [f for f in flags if not f.startswith(('--stop-cell=', '--no-end-cell='))]
    for key in ('--stop-cell', '--no-end-cell'):
        typed = [c for f in flags if f.startswith(key + '=') for c in f.partition('=')[2].split('+')]
        out.append(key + '=' + '+'.join(dict.fromkeys(typed + [f'{x},{y}' for x, y in sorted(cells, key=lambda c: (c[1], c[0]))])))
    return out


def lit_flag(cells):
    """Issue #207: the sticky CELLS on which the tools have seen the slime, for the solver: its light on the wood beside them is no border of a shape (phone/puzzle-outline.js: 3 of 57 pictures of such boards read as one)."""
    return ['--lit-cells=' + '+'.join(f'{x},{y}' for x, y in sorted(cells, key=lambda c: (c[1], c[0])))] if cells else []


def sticky_plan_check(cells, labels, path):
    """The plan plays each sticky cell as the colour that was read and the route never enters it (the second guard behind --stop-cell and --no-end-cell)."""
    for cell, colour in cells.items():
        if labels[cell[1] * 6 + cell[0]] != colour or cell in [tuple(p) for p in path]:
            raise Stop(f'plan_sticky_cell:{cell[0]},{cell[1]}')


POLICY_PINS = ('--first-combos', '--first-attr-combos', '--first-runes', '--total-combos', '--combo-policy', '--l-groups', '--shape-groups', '--squares', '--colour-runes')   # work orders 75 and 177 add the last four


def policy_flags(flags, ladder, min_total_combos=None):
    """Work order 70: `--combo-policy=auto` when nothing pins the search: no explicit target (--first-combos, --first-attr-combos,
    --first-runes, --total-combos) and no typed --beam or --max-path without --ladder (a plan's beam and max-path are the first search only,
    so a plan with them still gets the policy). autospin.js then tries the best target of the table for the wave inside the work budget and
    the route limit (help/spin.txt, docs/game/combo-policy.md)."""
    names = {f.split('=', 1)[0] for f in flags}
    if names & set(POLICY_PINS) or (not ladder and names & {'--beam', '--max-path'}):
        return []
    return ['--combo-policy=auto'] + ([f'--min-total-combos={min_total_combos}'] if min_total_combos else [])   # the plan's floor: the policy never lowers it


def solver_flags(flags, limit, room, ladder, enhanced, min_total_combos=None):
    """The flags of one planning call: FLAGS, the route limit, --route-room (what the move time and the profile would allow, only when
    a plan's max-path made the limit smaller: the NOT_FOUND text names the cause), --ladder, the combo policy (policy_flags) and the enhanced marks."""
    return merge_mark_cells(flags + [f'--max-moves={limit}'] + ([f'--route-room={room}'] if limit < room else []) + (['--ladder'] if ladder else [])
                            + policy_flags(flags, ladder, min_total_combos), enhanced)


def merge_mark_cells(flags, marks):
    """FLAGS with --mark-cells extended by MARKS {(x, y): letter} (one flag, cells joined by +).

    Work order 61: MARKS are enhanced runes (turn.enhanced_marks: confirmed by enhanced.resolve or by a user answer). When the solver
    flags carry --first-wave-have-enhanced, the same cells are also passed as --enhanced-cell (the identity the demand needs); without
    that demand the flags are exactly as before."""
    if not marks:
        return list(flags)
    plain = {c: l for c, l in marks.items() if not l.endswith(('#', '@'))}   # work order 73: a frozen mark (`w#`) is no enhanced rune; work order 74: a shield mark (`d@`) is none either
    extra = '+'.join(f'{x},{y}:{letter}' for (x, y), letter in sorted(marks.items()))
    out, merged = [], False
    for f in flags:
        if f.startswith('--mark-cells='):
            f, merged = f + '+' + extra, True
        out.append(f)
    out = out if merged else out + ['--mark-cells=' + extra]
    if plain and any(f.startswith('--first-wave-have-enhanced=') for f in flags):
        typed = [i for i, f in enumerate(out) if f.startswith('--enhanced-cell=')]
        named = out[typed[0]].partition('=')[2].split('+') if typed else []
        cells = '+'.join(cell for cell in (f'{x},{y}' for (x, y) in sorted(plain)) if cell not in named)   # work order 179: each cell one time (the solver takes 30 at most)
        if typed and cells:
            out[typed[0]] += '+' + cells
        elif cells:
            out.append('--enhanced-cell=' + cells)
    return out


def enhanced_letters(framed, cells):
    """{(x, y): note} of the cells that are enhanced runes with a confident base colour (work order 48); {} if unusable. Work order 175: never a plain rune with a light over it (rune_light.lit: a sticky or a
    locked rune)."""
    sys.path.insert(0, str(PHONE / 'tools'))
    import enhanced
    import rune_light
    import special_cells
    cells = [cell for cell in cells if tuple(cell) not in rune_light.lit(framed)]
    def taught():   # work order 62: the answered enhanced crops (any colour) teach the kind; read only when a colour needs them
        import board_answers
        import known_states
        try:
            return known_states.KnownStates(board_answers.review_dir()).exemplars_with_base('enhanced')
        except (OSError, ValueError, KeyError, TypeError, cv2.error):
            return []
    try:
        return enhanced.resolve(special_cells.upscale(framed), cells, colour=cv2.resize(framed, (1080, 2340), interpolation=cv2.INTER_NEAREST),
                                exemplars=taught)
    except (OSError, ValueError, KeyError, cv2.error):
        return {}


def enhanced_describe(cell, note):
    sys.path.insert(0, str(PHONE / 'tools'))
    import enhanced
    return enhanced.describe(cell, note)


def frame_input(frame):
    image = cv2.resize(frame, (1080,2340), interpolation=cv2.INTER_NEAREST)
    return cv2.cvtColor(image, cv2.COLOR_BGR2RGBA).tobytes()


LETTER = {name: letter for letter, name in NAMES.items()}


def check_position_cells(text, frame):
    """Work order 77 round 2 (L4): the reader (JS, `[TOS] POSITION_CELLS=` of its log) and marks.py (Python) must see the same bracket cells; Stop when they differ
    (a fading frame: JS only would relax the outline check without an answer, Python only would refuse). FRAME is a 540x1170 frame (other shapes are not checked)."""
    if getattr(frame, 'shape', None) != (1170, 540, 3):
        return
    found = re.search(r'^\[TOS\] POSITION_CELLS=((?:\d,\d ?)+)', text or '', re.M)
    js = {tuple(map(int, p.split(','))) for p in found[1].split()} if found else set()
    py = set(marks.position_cells(frame))
    if js != py:
        raise Stop('position_cells_differ:reader=' + (' '.join(f'{x},{y}' for x, y in sorted(js)) or '-') + ' marks.py=' + (' '.join(f'{x},{y}' for x, y in sorted(py)) or '-'))


def special_cells_note(name):
    import special_cells
    return getattr(special_cells, name)


def require_answered(state, cells):
    """Work order 77: the user's answer for a state (position brackets, partly iced runes) must exist before the cells are passed on; Stop with the missing answer otherwise."""
    sys.path.insert(0, str(PHONE / 'tools'))
    import special_cells
    where = ' '.join(f'{x},{y}' for x, y in sorted(cells, key=lambda c: (c[1], c[0])))
    try:
        import board_answers
        ok, reason = (special_cells.position_answered if state == 'position' else special_cells.iced_answered)(board_answers.review_dir())
    except (OSError, ValueError, KeyError, TypeError, cv2.error, special_cells.Refused) as error:
        ok, reason = False, f'the saved user answers cannot be read ({error})'
    if not ok:
        raise Stop(f'{state}_answer_missing:{where}: {reason}. Ask the user once (phone/tools/ask_user.py, state {state})')


def iced_cells(frame, skulls=()):
    """Work order 77 (user, 2026-12-12: 凍結 = iced, it can still dissolve): {(x, y): base colour} of the CLEARLY iced runes of FRAME, read from the visible
    top (marks.base_colour iced=True). They are passed to the solver as that colour, ONLY with the user's answer for the state iced; without it the turn stops
    (iced_answer_missing). Round 2: an ice look between iced and frozen stops (ice_look_unclear: it may be a frozen rune that is thawing), so does an iced
    rune with a Pandora skull (iced_other_mark) and a colour that cannot be read (mark_colour_unreadable)."""
    sys.path.insert(0, str(PHONE / 'tools'))
    import special_cells
    import state_kinds
    try:
        seen = state_kinds.recognise(frame)
    except (OSError, ValueError, KeyError, cv2.error):
        return {}
    unclear = special_cells.unclear_ice_seen(seen)
    if unclear:
        raise Stop('ice_look_unclear:' + ' '.join(f'{x},{y}' for x, y in sorted(unclear, key=lambda c: (c[1], c[0]))) + ': neither clearly iced nor clearly frozen; ask the user')
    cells = special_cells.iced_seen(seen)
    if not cells:
        return {}
    require_answered('iced', cells)
    out = {}
    for x, y in sorted(cells, key=lambda c: (c[1], c[0])):
        if (x, y) in skulls:
            raise Stop(f'iced_other_mark:{x},{y}: a Pandora skull; the answer for iced does not cover it')
        colour = marks.base_colour(frame, x, y, iced=True)
        if colour is None:
            raise Stop(f'mark_colour_unreadable:{x},{y}')
        out[(x, y)] = colour
    return out


def info_marks(frame, found=None, owner=()):
    """Work order 77: ({(x, y): base colour}, [note], {(x, y): kind}) of the runes that play as their colour although their look is special: the clearly iced
    runes (凍結; the user's answer for iced is needed) and the runes inside yellow position brackets (information only; the user's answer for position is needed).
    KIND is `position`, `iced` or `both` (ordinary() judges such a cell with soft_masks, never as exempt). Stop when an answer is missing, a colour cannot be
    read, the ice look is unclear, or the rune carries another mark (a Pandora skull). The notes say that clearing iced runes this turn is usually wanted (not
    forced) and that the wave rule of the positions is a plan note.
    OWNER (work order 160): the cells whose colour the owner set in the app. A bracket on one of them keeps its KIND (the neighbours leave out the glow), but its colour is not read."""
    found = found or marks.analyse(frame)
    out, notes, kinds = {}, [], {}
    iced = iced_cells(frame, found.skulls)
    out.update(iced)
    kinds.update({cell: 'iced' for cell in iced})
    if iced:
        notes += [f'cell {x},{y}: {name} rune, partly iced ({special_cells_note("ICED_NOTE")})' for (x, y), name in sorted(iced.items(), key=lambda t: (t[0][1], t[0][0]))]
    if found.position:
        require_answered('position', found.position)
        for cell, name in sorted(found.position.items(), key=lambda t: (t[0][1], t[0][0])):
            if cell in owner:
                kinds[cell] = 'position'
                continue
            if cell in found.skulls or marks.skull_in_bracket(frame, *cell):
                raise Stop(f'position_other_mark:{cell[0]},{cell[1]}: a Pandora skull inside the brackets; the answer for position does not cover it')
            if cell in iced:
                kinds[cell] = 'both'   # an iced rune inside brackets: its colour is the one read from the visible top
                continue
            if name is None:
                raise Stop(f'mark_colour_unreadable:{cell[0]},{cell[1]}')
            out[cell] = name
            kinds[cell] = 'position'
        notes.append('position brackets at ' + ' '.join(f'{x},{y}' for x, y in sorted(found.position, key=lambda c: (c[1], c[0]))) + ': ' + special_cells_note('POSITION_NOTE'))
    return out, notes, kinds


def with_info_cells(flags, cells):
    """FLAGS with the cells {(x, y): colour name} added to --mark-cells (one flag, cells joined by +). Unlike merge_mark_cells these are no enhanced runes."""
    if not cells:
        return list(flags)
    extra = '+'.join(f'{x},{y}:{LETTER[name]}' for (x, y), name in sorted(cells.items(), key=lambda t: (t[0][1], t[0][0])))
    out, merged = [], False
    for f in flags:
        if f.startswith('--mark-cells='):
            f, merged = f + '+' + extra, True
        out.append(f)
    return out if merged else out + ['--mark-cells=' + extra]


MORE_FRAMES, MORE_GAP_S = 2, 0.15   # work order 80: captures after the first one when only one of the GO / END marks was read (the END sparks animate)


def more_frames(adb):
    """MORE_FRAMES further captures of the same board (read only; no touch), MORE_GAP_S apart."""
    out = []
    for _ in range(MORE_FRAMES):
        time.sleep(MORE_GAP_S)
        out.append(drag.raw_frame(drag.capture_raw(adb)))
    return out


def mark_info(frame, user_flags=(), more=None):
    """Known marks of this frame (marks.py) as solver input, or all-empty when there are none.

    Returns dict(exempt={(x, y): colour}, flags=[...], route=(go, end) or None, locked=[cells], blocked=[colours]).
    Rules (backlog A1, A1b): GO and END only together (start and end pinned to them); a no-entry sign blocks the colour
    for every batch (--no-solvable, the sign moves with the rune) and only if every rune of that colour carries it;
    a lock glow makes the colour soft-avoided in every batch (--avoid-clear) and the plan reports the count; the combo policy counts it too (issue #96). A colour that cannot be read under a mark stops the turn.
    """
    found = marks.analyse(frame)
    if found.go and not found.end and more is not None:
        # Work order 80: the END mark's red sparks animate and one capture can miss them. Read the marks over this capture and MORE: a mark seen in any counts,
        # GO and END must each be seen at least once, never in two places (marks.read_route).
        try:
            found = marks.analyse(frame, route=marks.read_route([frame, *more()]))
        except marks.RouteIssue as error:
            raise Stop(str(error)) from error
    exempt, flags, info = {}, [], dict(route=None, locked=[], blocked=[], notes=[], soft={}, plain={})

    def put(cell, name, how=''):
        if name is None:
            raise Stop(f'mark_colour_unreadable:{cell[0]},{cell[1]}' + (f': {how}' if how else ''))
        if exempt.get(cell, name) != name:
            raise Stop(f'mark_colour_conflict:{cell[0]},{cell[1]}')
        exempt[cell] = name

    if found.go or found.end:
        if not (found.go and found.end):
            raise Stop('go_mark_without_end_mark' if found.go else 'end_mark_without_go_mark')
        go_name, go_how = marks.go_colour(frame, found.go, skull=found.go in found.skulls)   # the median hue outside the tag, else the hue vote of the rune around the tag (work order 96, m400: Water 0.94), else (work order 110) the ring
        if go_how == 'ring':
            # Work order 110: a colour that only the ring names (a pale enhanced Heart under GO) is asked on the further captures too: every one must show the GO tag at this cell and the same colour, else the
            # colour stays unread (mark_colour_unreadable). Without further captures (more is None) nothing confirms it.
            extra = more() if more is not None else []
            if not extra or any(marks.find_go(other) != found.go or marks.go_colour(other, found.go)[0] != go_name for other in extra):
                go_name, go_how = None, f'only the ring of the rune names a colour ({go_name}), and a further capture does not show the same' if extra else 'only the ring of the rune names a colour, and there is no further capture'
        put(found.go, go_name, go_how)   # review 110 round 2, Low: the stop has the numbers of the ring (`ring_refuses the median colour ...`)
        put(found.end, *marks.end_colour(frame, found.end, skull=found.end in found.skulls))   # work order 96, round 3: the vote with the sparks painted out first (the sparks pull the median hue), then the SYMBOL of the rune. OPENED refusal: END on a pale enhanced rune no longer stops here (before round 2: mark_colour_unreadable); the symbol alone names it, no typed board and no PreTouch behind it in this loop. Phone evidence: the hand send of 12-17 (yz-1217 w4g, see REPORT 'round 3').
        flags += [f'--start={found.go[0]},{found.go[1]}', f'--end={found.end[0]},{found.end[1]}']
        info['route'] = (found.go, found.end)
    # A Pandora skull is NOT accepted here: the fast loop never plays a board with a skull (drag.py may, for a typed plan).
    if found.noentry:
        for cell, name in found.noentry.items():
            put(cell, name)
        colours = sorted(set(found.noentry.values()))
        for colour in colours:   # work order 127 (issue #6): only as far as the stored answer says: the colour (Water, 2026-12-13) and "may be moved, does not dissolve"
            where = ' '.join(f'{x},{y}' for x, y in sorted((c for c, n in found.noentry.items() if n == colour), key=lambda c: (c[1], c[0])))
            try:
                import board_answers
                ok, reason = special_cells.noentry_answered(colour, board_answers.review_dir())
            except (OSError, ValueError, KeyError, TypeError, cv2.error, special_cells.Refused) as error:
                ok, reason = False, f'the saved user answers cannot be read ({error})'
            if not ok:
                raise Stop(f'no_solvable_answer_missing:{where}: a {colour} rune under a no-entry sign: {reason}. Ask the user once (phone/tools/ask_user.py, state no_solvable, handling "{special_cells.MOVABLE_HANDLING}")')
        weak = marks.noentry_weak(frame)
        if weak:
            info['notes'].append('no-entry sign in its brighter phase at ' + ' '.join(f'{x},{y} (template {score})' for (x, y), score in sorted(weak.items(), key=lambda t: (t[0][1], t[0][0])))
                                 + ': counted because every other rune of that colour carries the sign (work order 127)')
        for y in range(5):
            for x in range(6):
                if (x, y) not in found.noentry and (x, y) not in found.locked:
                    if marks.base_colour(frame, x, y, skull=(x, y) in found.skulls, tag=(x, y) == found.go) in colours:
                        raise Stop(f'no_entry_sign_on_some_runes_only:{x},{y}')
        flags.append('--no-solvable=' + ','.join(LETTER[c] for c in colours))
        info['blocked'] = colours
    if found.locked:
        for cell, name in found.locked.items():
            put(cell, name)
        flags.append('--avoid-clear=' + ','.join(sorted({LETTER[c] for c in found.locked.values()})))
        if not any(f.partition('=')[0] == '--avoid-clear-penalty' for f in user_flags):
            flags.append('--avoid-clear-penalty=99')   # work order 127 (owner decision 2026-12-22): a plan never clears a locked rune: the largest penalty; check_marked_plan stops a plan that clears one
        info['locked'] = sorted(found.locked)
    sym, sym_lines, sym_badges = symbol_exempt(frame)   # work order 96: cells named by their symbols (black-and-white board, dragon glow, an unsure badge cell)
    for cell, name in sym.items():
        if exempt.get(cell, name) != name:
            raise Stop(f'mark_colour_conflict:{cell[0]},{cell[1]}')
        exempt[cell] = name
    info['notes'] += sym_lines
    info['symbol_badges'] = sorted(sym_badges)   # review 96 round 1: the badge cells that the symbol decided (inspect_cells drops only THEIR entries of BADGE_REFUSED / BADGE_UNSURE)
    plain, notes, kinds = info_marks(frame, found)   # work order 77: iced runes (凍結) and runes inside position brackets play as their base colour
    for cell, name in plain.items():
        if exempt.get(cell, name) != name:
            raise Stop(f'mark_colour_conflict:{cell[0]},{cell[1]}')
    info['plain'], info['soft'] = plain, kinds   # round 2: not exempt: ordinary() compares them with soft_masks, check_marked_plan checks their colour
    info['notes'] += notes
    named = {f.partition('=')[0] for f in user_flags}
    if named & {f.partition('=')[0] for f in flags}:
        raise Stop('mark_flag_conflict:' + ','.join(sorted(named & {f.partition("=")[0] for f in flags})))
    if exempt or info['plain']:
        flags.append('--mark-cells=' + '+'.join(f'{x},{y}:{LETTER[n]}' for (x, y), n in sorted({**exempt, **info['plain']}.items())))
    return dict(exempt=exempt, flags=flags, **info)


def drop_symbol_badges(text, cells):
    """Remove from the `[TOS] BADGE_REFUSED=` and `BADGE_UNSURE=` lines of the reader the ENTRIES (`x,y:A/B (why)`, joined by `; `) of the CELLS that the symbol decided; a line with no entry left
    goes. Every other entry stays: the GO and END cells of a badge board, a lock or a no-entry cell keep the refusal of master (review 96 round 1, High)."""
    def fix(match):
        head, value, tail = match[1], match[2], match[3] or ''
        entries = re.split(r'; (?=\d,\d:)', value)
        keep = [e for e in entries if tuple(map(int, e.split(':', 1)[0].split(','))) not in cells]
        if len(keep) == len(entries):
            return match[0]
        return f'{head}{"; ".join(keep)}{tail}' if keep else ''
    return re.sub(r'^(\[TOS\] BADGE_(?:REFUSED|UNSURE)=)(.*?)( \(the old reading of the cell stays.*)?$', fix, text, flags=re.M).strip()


def inspect_cells(frame, gallery, timeout, more=None, animated=None):
    """ANIMATED (work order 127): the Animated of this capture (shocked and sticky cells with their colours): they are passed as their colour and are not compared with the gallery."""
    no_selection_prompt(frame)   # work order 118: its frame is the border of a shape shield round all 30 cells; the readers below named it a puzzle outline, a missing answer or a shield decision
    # Use the planning detector, including its puzzle veto, but do not request a route.
    marked = mark_info(frame, more=more)
    enhanced, _ = enhanced_marks(frame)   # confirmed enhanced runes that the reader calls X^ play as their base colour
    frozen, _ = frozen_marks(frame)       # work order 73: frozen runes (look + the user's answer) are passed as frozen marks
    shielded, _ = shield_marks(frame)     # work order 74: glass-shield runes (look + the user's answer); the decision of the wave is checked when the wave is planned
    extra = animated.colours if animated is not None else {}
    if animated is not None:
        animated.under_mark({**enhanced, **frozen, **shielded, **marked['exempt'], **marked.get('plain', {})})
    try:
        proc = sp.run(['node', str(PHONE/'autospin.js'), '--turn-frame', '--dry', '--inspect-cells', *([outline_play.NODE_FLAG] if special_cells.OUTLINE_IGNORED is not None else []),   # work order 90
                       *[f for f in with_info_cells(merge_mark_cells(marked['flags'], {**enhanced, **frozen, **shielded}), extra) if f.startswith(('--mark-cells=', '--avoid-clear='))],   # (issue #184: the locked cells are those of the two options together, and their glow is no border of a shape)
                       *lit_flag(animated.lit if animated is not None else ())],
                      input=frame_input(frame), stdout=sp.PIPE, stderr=sp.STDOUT, timeout=timeout, check=False)
    except sp.TimeoutExpired as e:
        raise Stop('solver_timeout') from e
    text = proc.stdout.decode('utf-8').strip()
    check_position_cells(text, frame)
    text = re.sub(r'^\[TOS\] (?:MARK_CELLS|POSITION_CELLS|BADGE_CELLS|BADGE_READ|OUTLINE_SEEN)=.*$', '', text, flags=re.M).strip()
    text = drop_symbol_badges(text, set(map(tuple, marked.get('symbol_badges', ()))))   # review 96 round 1: entry by entry, only the cells that the symbol decided; GO and END cells keep their refusal
    match = re.fullmatch(r'\[TOS\] ORDINARY_CELLS=([A-Za-z#+,]+)',text)
    if proc.returncode or not match:
        raise Stop('cells_refused:' + text[:200])
    labels = match[1].split(',')
    if len(labels) != 30:
        raise Stop('incomplete_cell_inspection')
    labels = [re.sub(r'#$', '', v) if (i % 6, i // 6) in frozen else re.sub(r'\+$', '', v) if (i % 6, i // 6) in shielded else v for i, v in enumerate(labels)]   # work order 73: the label of a frozen mark is its colour; the cell is not compared with the gallery (work order 74: the same for a glass shield, `Dark+`)
    ordinary(drag.board(frame), labels, gallery, {**marked['exempt'], **extra, **{c: 'frozen' for c in frozen}, **{c: 'blessed' for c in shielded}}, soft=marked.get('soft'), spill=spill_of(marked, animated.shocked if animated is not None else ()),
             locked=marked['locked'])
    return tuple(labels)


def dry(frame, flags, timeout, log, min_total_combos=None, frozen=(), shielded=()):
    # Node reads this exact image from stdin. It cannot capture another board in this mode.
    with log.open('xb') as f:
        try:
            proc = sp.run(['node', str(PHONE/'autospin.js'), '--turn-frame', '--dry', '--raw-board-log', *([outline_play.NODE_FLAG] if special_cells.OUTLINE_IGNORED is not None else []), *flags],   # work order 90: the outline of a shape shield that the team ignores
                          input=frame_input(frame), stdout=f, stderr=sp.STDOUT,
                          timeout=timeout, check=False)
        except sp.TimeoutExpired as e:
            raise Stop('solver_timeout') from e
    text = log.read_text(encoding='utf-8-sig')
    if proc.returncode == 0:
        check_position_cells(text, frame)
    return parse_plan(proc.returncode, text, min_total_combos, frozen, shielded)


def plan_frozen(text):
    """The cells that a plan log lists as frozen (`[TOS] FROZEN_CELLS=x,y ...`), as a set of (x, y)."""
    m = re.search(r'^\[TOS\] FROZEN_CELLS=(\S.*?)(?: \(|$)', text, re.M)
    return {tuple(map(int, p.split(','))) for p in m[1].split() if re.fullmatch(r'\d,\d', p)} if m else set()


def parse_plan(code, text, min_total_combos=None, frozen=(), shielded=()):
    refusal = re.search(r'^.*(?:ABORT|MISS|WARNING|SETTLE_|did not settle|UNKNOWN_CELLS|INFEASIBLE).*$', text, re.I | re.M)
    if refusal:
        # work order 105 (review 105): a stop that is not `no-end-cell-route` may still be the work of the no-end rule (the only plans left under it miss a floor): say so
        noted = re.search(r'^\[TOS\] NO_END_CELLS=(\S+(?: \S+)*?) \(', text, re.M)
        note = f' [--no-end-cell {noted[1]} was on: the same demand may have a plan that ends on such a cell; the route never touches a shocked or sticky rune (or a cell that you typed), so HAND or another target]' if noted and 'ABORT=no-end-cell' not in refusal[0] else ''
        raise Stop('solver_refused:' + refusal[0][:200] + note)
    if code != 0:
        raise RuntimeError(f'Solver exit {code}.')
    if not re.search(r'(?m)^\[TOS\] DRY_RUN=1(?: \(no touch sent\))?\s*\Z', text):
        raise Stop('missing_final_dry_marker')
    rows = re.findall(r'^\[TOS\] BOARD_ROW(\d+)=(.*)$', text, re.M)
    if [r for r,_ in rows] != list('01234') or any(len(s.split(',')) != 6 for _,s in rows):
        raise Stop('incomplete_recognition')
    # Work order 73: `Water#` is read as Water ONLY at a cell in FROZEN, the frozen marks that turn.py passed (frozen_marks); a `#` anywhere else stays an unknown label.
    # Work order 74: `Dark+` is read as Dark ONLY at a cell in SHIELDED, the glass-shield marks that turn.py passed (shield_marks); a `+` anywhere else stays an unknown label.
    labels = [re.sub(r'#$', '', v) if (i % 6, i // 6) in set(map(tuple, frozen)) else re.sub(r'\+$', '', v) if (i % 6, i // 6) in set(map(tuple, shielded)) else v for i, v in enumerate(v for _,s in rows for v in s.split(','))]
    if any(t not in NAMES.values() for t in labels):
        raise Stop('unknown_or_special_solver_cell')
    try:
        path=drag.route(text)
    except ValueError as e:
        raise Stop(str(e)) from e
    if min_total_combos is not None:
        solves=[s for s in text.splitlines() if s.startswith('[TOS] SOLVE ')]
        counts=[t[7:] for s in solves for t in s.split() if t.startswith('combos=')]
        if len(solves)!=1 or len(counts)!=1 or not re.fullmatch('[0-9]{1,2}',counts[0]):
            raise Stop('missing_or_ambiguous_total_combos')
        if int(counts[0])<min_total_combos:
            # Work order 70: the plan's floor is never lowered by the combo policy; say which step produced the plan that is below it.
            chosen=re.search(r'^\[TOS\] POLICY (chosen [^\n]{0,160})$', text, re.M)
            raise Stop(f'total_combos_below_minimum:{counts[0]}<{min_total_combos}' + (f' (policy: {chosen[1]})' if chosen else ''))
    return path,labels


def check_marked_plan(marked, path, labels, text, record):
    """The plan must obey the rule of every known mark, checked on the solver log and not trusted from the flags."""
    if marked['route'] and (tuple(path[0]), tuple(path[-1])) != marked['route']:
        raise Stop(f'plan_not_go_to_end:{path[0]}..{path[-1]} wants {marked["route"]}')
    for cell, name in {**marked['exempt'], **marked.get('plain', {})}.items():
        if labels[cell[1]*6 + cell[0]] != name:
            raise Stop(f'plan_colour_differs_under_mark:{cell[0]},{cell[1]}')
    if marked['blocked']:
        if not re.search(r'^\[TOS\] NO_SOLVABLE_RESULT=\S+ ok$', text, re.M) or any(
                c not in (re.search(r'^\[TOS\] NO_SOLVABLE=(\S+)', text, re.M) or [0, ''])[1].split(',') for c in marked['blocked']):
            raise Stop('plan_does_not_block_marked_colour')
        after = {}
        for m in re.finditer(r'^\[TOS\] BOARD_AFTER_ROW([0-4])=(.*)$', text, re.M):
            for x, v in enumerate(m[2].split(',')): after[(x, int(m[1]))] = v.rstrip('!^%+&$*#~')
        first = re.search(r'^\[TOS\] FIRST_WAVE_CLEARED=(.*)$', text, re.M)
        cleared = [tuple(map(int, p.split(','))) for p in first[1].split()] if first and first[1].strip() else []
        if len(after) != 30 or first is None or any(after[c] in marked['blocked'] for c in cleared):
            raise Stop('plan_clears_blocked_colour_in_first_batch')
    if marked['locked']:
        result = re.search(r'^\[TOS\] AVOID_CLEAR_RESULT=\S+ locked_cleared=(\d+) ', text, re.M)
        if not result:
            raise Stop('plan_does_not_report_locked_runes_cleared')
        record['locked_cleared_predicted'] = int(result[1])
        if int(result[1]) > special_cells.LOCKED_CLEAR_LIMIT:   # work order 127 (owner decision 2026-12-22, issue #16): limit 0; a board that cannot be played without it is a hand-off
            raise Stop(f'plan_handoff:locked_runes_cleared:{result[1]}: ' + special_cells.locked_refusal(int(result[1])))
        if not special_cells.first_batch(text):   # work order 175: with the largest penalty the best plan of a board on which nearly every colour is locked is a path that clears nothing: a lost turn
            raise Stop(NOTHING_FREE + 'the best path that keeps every locked rune clears nothing. Owner decision of 2026-12-22: a plan never clears a locked rune. HAND')
    if marked['exempt'] or marked.get('plain'):
        record['marks'] = dict(cells={f'{x},{y}': n for (x, y), n in sorted({**marked['exempt'], **marked.get('plain', {})}.items())}, flags=marked['flags'],
                               blocked=marked['blocked'], locked=[f'{x},{y}' for x, y in marked['locked']])


def prior_moves(run_dir, current):
    """Read completed touch attempts from the battle audit. A plan alone is not an attempt."""
    def entries(directory):
        # glob can silently skip an unreadable directory. Consume the entire listing or stop.
        try:
            return list(directory.iterdir())
        except OSError as e:
            raise Stop(f'prior move outcome unknown: cannot list {directory.name}') from e

    used = set()
    for folder in entries(run_dir):
        if folder == current or not folder.match('turn-loop-*'):
            continue
        files = entries(folder)
        if not files:
            continue
        plans = {p.stem:p for p in files if p.match('turn-*.log')}
        audit_path = folder/'turns.jsonl'
        try:
            with audit_path.open(encoding='utf-8') as audit:
                for line in audit:
                    row = json.loads(line)
                    if type(row['turn']) is not int or type(row['down_attempted']) is not bool:
                        raise ValueError('Invalid turn or touch outcome.')
                    plan = plans.pop(f"turn-{row['turn']:03}", None)
                    if row['down_attempted']:
                        if plan is None:
                            raise ValueError('Attempted move without a saved plan.')
                        text = plan.read_text(encoding='utf-8-sig')
                        path,labels = parse_plan(0,text,frozen=plan_frozen(text))   # work order 73: an earlier plan may carry frozen marks
                        used.add((tuple(labels),tuple(path)))
            if plans:
                raise ValueError('Plan without a recorded touch outcome.')
        except (OSError, ValueError, KeyError, TypeError, Stop) as e:
            raise Stop(f'prior move outcome unknown: inspect {folder.name}') from e
    return used


UNCHANGED = 'board unchanged after move'


def save_png(path, frame):
    ok, png = cv2.imencode('.png', frame)
    if not ok:
        raise OSError('Cannot encode the capture.')
    with path.open('xb') as f:
        f.write(png.tobytes())


def shadow(image):
    # Keep the required shadow record separate. Its labels are never read by the loop.
    sp.run([sys.executable, '-B', str(PHONE/'tools/shadow_board.py'), str(image)], check=True,
           stdout=sp.DEVNULL, timeout=20)


@contextmanager
def timed(record, name):
    start = time.monotonic()
    try:
        yield
    finally:
        record['seconds'][name] = round(time.monotonic() - start, 3)


def judge_uses_this_turn():
    """Work order 79: how many PROVISIONAL judge answers this turn used (judge_store.log_use writes run and turn of TOS_JUDGE_RUN / TOS_JUDGE_TURN). 0 when none or unreadable."""
    try:
        sys.path.insert(0, str(PHONE / 'tools'))
        import board_answers
        import judge_store
        if not os.environ.get(judge_store.RUN_ENV):
            return 0   # not a turn of turn.py main(): no run to count for
        where = judge_store.context()
        folder = Path(where['run']) / where['turn']   # the pre-touch of drag.py logs the output folder of the turn as `run` and the reference frame as `turn`
        return sum(1 for use in judge_store.uses(board_answers.review_dir())
                   if (use.get('run') == where['run'] and use.get('turn') == where['turn']) or (use.get('run') and Path(use['run']) == folder))
    except (OSError, ValueError, KeyError, TypeError, ImportError):
        return 0


def turn_status(post, pre, attempt, record, before_layout, wave, *, total=None, verified=False, before_frame=None):
    """Work order 56: the ONE STATUS line of this turn (status.py), from the post-move sample when there is one, else from the
    frame that was read before the move. Reads only what the turn already read; a field without a reader is `?`.
    Work order 63: WAVE/TOTAL is the wave of the plan (VERIFIED: the wave book identified it on the post-move frame); enemy_hp
    and wave_changed= (wave_change.judge_frames against BEFORE_FRAME, the frame before the move) come from the post-move frame."""
    if post.final is not None and post.final[0] is not None:
        data, state = post.final
        shown = {'battle': 'battle', 'banner': 'other', 'finished': 'result'}.get(state) or status.screen_state(data)
        frame = post.final_frame if shown == 'battle' else None
        signal = wave_change.judge_frames(before_frame, frame, arena=ARENA).text() if frame is not None and before_frame is not None else None   # the one wave signal (work orders 90 and 118)
        if state == 'battle' and data.get('layout') is not None:
            board = 'ordinary'   # inspect_cells accepted all 30 cells under the ordinary-cell rules
        else:
            board = 'not-a-board' if shown in ('dialog', 'result', 'other') else '?'
        after = record.get('post_layout')
        changed = 'yes' if after is not None and before_layout is not None and after != before_layout else (
            'no' if after is not None and before_layout is not None else '?')
        return status.line(data, board=board, changed=changed, wave=wave, total=total, state=shown, wave_info=signal,
                           enemy_hp=enemy.hp_text(frame) if frame is not None else None, verified=verified,
                           combos=post.combos_seen(), defender=defender.label_of(record.get('defender')) if ARENA else None, judge=judge_uses_this_turn(),
                           defender_note=defender.note_of(record.get('defender')) if ARENA else None)
    if pre is not None:
        shown = status.screen_state(pre)
        if attempt.down:   # review 56 L: PRE is the frame from BEFORE the move; its HP, CD and wave counter are not the state after it
            pre = dict(pre, hp=None, enemy_cd=None, cd_complete=False, wave_counters=[])
        return status.line(pre, board='not-a-board' if shown in ('dialog', 'result', 'other') else '?',
                           changed='no' if not attempt.down else '?', wave=wave, total=total, state=shown,
                           defender=defender.label_of(record.get('defender')) if ARENA else None, judge=judge_uses_this_turn(),
                           defender_note=defender.note_of(record.get('defender')) if ARENA else None)
    return status.line(status.UNKNOWN, changed='no' if not attempt.down else '?', wave=wave, total=total, state='?')


def append_record(path, record):
    line = json.dumps(record) + '\n'
    with path.open('a', encoding='utf-8') as f:
        if f.write(line) != len(line):
            raise OSError('Incomplete log write.')


def audit_stop(status, issue):
    status['audit_error'] = issue
    if status['screen_confirmed']:
        status.update(exit=2, reason='changed_board_stable_audit_error_do_not_resend')
    elif not status['down_attempted']:
        status.update(exit=1, reason='audit_error: ' + status['reason'])
    # An uncertain drag already has exit 2 and a no-resend reason. Preserve both.


def end_evidence(expired, state, post, book, wave_at_start, a):
    """Work order 63: why a move whose observation window expired still counts as played, or None. EXPIRED: the window ended
    without a confirmed change. Evidence: the result screen; a banner or a settled next wave that the wave book identified
    strictly; the next defender of an arena plan (arena_next_wave). Anything else stays an uncertain drag (never resend)."""
    if not expired:
        return None
    if state == 'finished':
        return 'result screen after the release'
    if state == 'ended':
        return 'battle-ended screen after the release (loading screen or VICTORY banner)'
    if state == 'banner':
        return 'verified new wave banner after the release'
    if book and a.wave != wave_at_start:
        return f'verified next wave {a.wave} after the release'
    if ARENA and post.final is not None and post.final[0] is not None and post.final[0].get('new_wave'):
        return 'next arena defender after the release'
    return None


def wave_lines(a, wave_at_start, moves, exit_code, reason, said=None):
    """Work order 63: one summary line per wave, printed when the wave ends or the run stops.
    WAVE n/total cleared moves=k              the plan went on to the next wave (or the stage finished)
    WAVE n/total stopped moves=k reason=..    the run stops in this wave (the reason says whether a handoff or a fault)
    SAID: the waves whose `cleared` line was printed already (the arena prints it when it goes on)."""
    total = len(a.stage['waves'])
    said = set() if said is None else said
    out = []
    if wave_at_start is not None and a.wave != wave_at_start and wave_at_start not in said:
        said.add(wave_at_start)
        out.append(f'WAVE {wave_at_start}/{total} cleared moves={moves.get(wave_at_start, 0)}')
    if exit_code is not None and a.wave is not None:
        if reason == 'battle_ended' and a.wave != total:   # review 68 L5: the loading screen says nothing about a win or a loss
            out.append(f'WAVE {a.wave}/{total} battle ended moves={moves.get(a.wave, 0)}')
        elif reason in ('stage_finished', 'battle_ended'):
            out.append(f'WAVE {a.wave}/{total} cleared moves={moves.get(a.wave, 0)} (stage finished)')
        else:
            out.append(f'WAVE {a.wave}/{total} stopped moves={moves.get(a.wave, 0)} reason={reason}')
    return out


def arena_next_wave(a, ref, frame, data, ref_hp, banner=False):
    """Work order 63 (backlog A4): the arena wave (defender) that FRAME shows when it is the next one of the plan, else None.

    Every condition must hold: the plan has a next wave; the enemy line-up is not the one of REF and all its bars are full
    (wave_change.judge_frames says `yes`: the one wave signal, work order 118); the header and the bottom frame are pixel-identical to REF; the party panel is the same team (same
    edge rule as inside a defender); the HP strip has the same maximum and a readable value. A change in anything else
    (dialog, result screen, another team, no bars) is not a next wave and the loop stops as before.

    Work order 68 (BANNER): the move before showed the banner of the next defender (arena_banner), so the old defender is dead. Then a
    frame whose enemy panel is another picture (the edge rule of arena_panel_unchanged) is the next defender even when its bars cannot
    be read (a red or glowing bar: arena-1209 y4 to y7 read no bar, so the signal says `unsure`), provided that no bar of FRAME is
    readable and damaged (a damaged enemy is never a new one; work order 126: the old test of the lower bars stays, and EVERY bar is tested too, the upper bar of a two-bar enemy: damaged_bar). The signal reads every bar too: `yes` needs
    every bar full and readable, and the arena answer `unsure` for the same picture with an unreadable bar (code `unread`) opens nothing here."""
    if not a.stage or a.stage['kind'] != 'arena' or a.wave is None or a.wave >= len(a.stage['waves']):
        return None
    hp = data.get('hp')
    if not hp or hp[0] > hp[1] or (ref_hp is not None and hp[1] != ref_hp[1]):
        return None
    if data['dialog'] or data['warnings'] or data['transition'] or data['result']:
        return None
    for y, Y in ((0, 120), (1070, 1170)):
        if not strips_unchanged(ref[y:Y], frame[y:Y]):   # work order 80: the glow of a defender may reach the last row of the top strip
            return None
    if not arena_panel_unchanged('party', ref[503:596], frame[503:596]):
        return None
    seen = wave_change.judge_frames(ref, frame, arena=True)
    if seen.changed == 'yes':
        return a.wave + 1
    if banner and seen.changed == 'unsure' and seen.code in ('bars', 'place', 'picture', 'between') and not arena_panel_unchanged('enemy', ref[120:503], frame[120:503]) and all(percent >= enemy.FRESH_PCT for _, _, percent in enemy.hp_bars(frame)) and not damaged_bar(frame):
        return a.wave + 1
    return None


def damaged_bar(frame):
    """Work order 126 (issue #80): True when a bar of FRAME is readable and damaged, the upper bar of a two-bar enemy too (enemy.hp_stack). A bar that is not readable (`?`) is not damaged."""
    return any(value != '?' and value < enemy.FRESH_PCT for _, _, lower, upper in enemy.hp_stack(frame) for value in ((lower,) if upper is None else (lower, upper)))


BATTLE_ENDED = ('BATTLE ENDED: the screen shows the loading screen (正在結算戰利品...), the VICTORY banner or the result: the battle is over. '
                'Nothing more is sent. Exit 0.')


# Work order 68 (C5). The last frame that the drag observer saw after a move is often NOT a settled battle screen: the board is pixel
# stable for 0.3 s while the game still plays the attack: the runes are dimmed (board V mean 72 to 78 on 38 of the 68 last frames of
# arena-1209 and arena-t1; a settled board has 127 to 153), or the combo counter hides the HP number (HP read as 1232750 or not at
# all). Such a frame is no evidence of anything: it is not judged cell by cell, nor against the HUD (the dim strip is not a changed
# HUD), and the next planning capture waits until the screen is settled. A dialog, a warning, a result and a low HP still stop at
# once (those checks come first). Only a frame that is settled, or the last one of a window that ended, counts.
ARENA_DIM = 100.0


def arena_unsettled(frame, data=None):
    """True while the attack animation runs: the board is dimmed (V mean below ARENA_DIM) or the combo counter is on screen."""
    import combo
    if float(cv2.cvtColor(drag.board(frame), cv2.COLOR_BGR2HSV)[..., 2].mean()) < ARENA_DIM:
        return True
    return combo.read(frame) is not None or bool(data and data.get('combo_text'))   # the digit reader misses some frames; the words `Combo!!` are read by OCR


def arena_sample_state(a, ref, frame, data, ref_hp):
    """hud_state for one frame after a move of an arena plan: 'battle', 'ended', 'banner' (the next defender's banner, arena_banner),
    'unsettled' (arena_unsettled) or a Stop of hud_state."""
    try:
        state = hud_state(data, a)
    except Stop as e:
        reason = str(e)
        if reason == 'wave_transition' and arena_banner(a, ref, frame, data, ref_hp):
            data['new_wave'] = True
            return 'banner'
        if reason == 'unknown_team_hp' and not data['dialog'] and arena_unsettled(frame, data):
            return 'unsettled'   # the HP number is hidden by the combo counter or the dim of the attack animation (review 68 M2: not on any other screen)
        raise
    return 'unsettled' if state == 'battle' and arena_unsettled(frame, data) else state


SETTLE_TRIES = 8      # captures after the first one that wait for the banner of the next defender to leave
SETTLE_PAUSE = 0.6    # seconds between two of them


def wait_for_defender(adb, frame, data, reader, path, captured):
    """The arena planning frame after a move shows the banner of the next defender (data['transition']) or the attack animation
    (arena_unsettled): capture again until it is gone (at most SETTLE_TRIES times, SETTLE_PAUSE s apart). Returns (frame, data, capture
    time); the last frame is saved to PATH. If the screen stays unsettled, that frame comes back and the checks stop as before
    (wave_transition, or the HUD and scene checks of a dimmed frame)."""
    for _ in range(SETTLE_TRIES):
        time.sleep(SETTLE_PAUSE)
        drag.capture_ready(adb)
        frame = drag.raw_frame(drag.capture_raw(adb))
        captured = time.monotonic()
        data = scan(frame, reader)
        if arena_end_screen(data) or data['dialog'] or data['warnings'] or not (
                data['transition'] or arena_unsettled(frame, data) or not data['hp'] or data['hp'][0] > data['hp'][1]):
            break   # settled, the end of the battle (review 68 M1), or a dialog or warning: hud_state reports it
    else:
        # Review 68 L3: still not settled after the last capture. A readable frame with a combo counter or a dim must never become the
        # reference of the next defender: stop (no touch). A banner or an unreadable HP is reported by hud_state as before.
        if not data['transition'] and data['hp'] and data['hp'][0] <= data['hp'][1] and arena_unsettled(frame, data):
            save_png(path, frame)
            raise Stop('arena_unsettled')
    save_png(path, frame)
    return frame, data, captured


def arena_end_screen(data):
    """The loading screen, the VICTORY banner or the result screen (review 68 M1): the wait must not look past them."""
    return bool(data.get('settling') or data.get('victory') or data.get('result'))


def arena_banner(a, ref, frame, data, ref_hp):
    """Work order 68 (C2): True when FRAME (a scan DATA with a banner on it) is the banner of the NEXT defender of the arena plan.

    Needed: the plan has a next wave; the HUD is a battle HUD above the floor of the plan (hud_state without the banner: a warning, a
    dialog or a low or unreadable HP still stops); the HP maximum is the one of the wave; the header and the bottom frame are
    pixel-identical to REF; the party panel is the same team; a counter that can be read says exactly the next wave of the plan (an
    unreadable one is a banner that still slides in). The enemy panel is under the banner: the next turn identifies the defender
    on a settled frame (arena_next_wave) before anything is planned."""
    if not a.stage or a.stage['kind'] != 'arena' or a.wave is None or a.wave >= len(a.stage['waves']):
        return False
    if data['dialog'] or data['warnings'] or data['result'] or hud_state(dict(data, transition=False), a) != 'battle':
        return False
    if ref_hp is not None and data['hp'][1] != ref_hp[1]:
        return False
    total = len(a.stage['waves'])
    for seen in data.get('wave_counters') or []:
        if seen is not None and tuple(seen) != (a.wave + 1, total):
            return False
    for y, Y in ((0, 120), (1070, 1170)):
        if not np.array_equal(ref[y:Y], frame[y:Y]):
            return False
    return arena_panel_unchanged('party', ref[503:596], frame[503:596])


class PostSamples:
    """Keep distinct full frames in capture order. OCR must not extend the drag observation deadline."""
    def __init__(self):
        self.frames = {}
        self.order = []
        self.count = 0
        self.overflow = False
        self.banner = False   # work order 68: a sample showed the banner of the next defender (arena_banner)
        self.final = None   # (scan data, state) of the last sample that was read, for the STATUS line
        self.final_frame = None   # the frame of that sample (enemy HP bars and enemy change of the STATUS line)

    def add(self, raw):
        self.count += 1
        if raw not in self.frames and len(self.frames) >= 12:
            self.overflow = True
            return
        index = self.frames.setdefault(raw,len(self.frames))
        if not self.order or self.order[-1][1] != index:
            self.order.append((self.count,index))  # A repeated frame can be the final observation.

    def combos_seen(self):
        """Work order 66: the highest combo counter on any frame of the post-drag sequence, or None (a read error is None)."""
        try:
            import combo
            return combo.seen(drag.raw_frame(raw) for raw in self.frames)
        except Exception:
            return None

    def inspect(self, reader, a, ref, record, image, gallery, ref_hp=None, ref_cd=None, book=None):
        if self.overflow or not self.frames:
            raise Stop('incomplete_post_observation')
        frames = tuple(self.frames)
        readings = {}; layouts = {}
        receipt = None
        error = None
        for sample,index in self.order:
            raw = frames[index]
            data = None
            try:
                frame = drag.raw_frame(raw)
                if index not in readings: readings[index] = scan(frame, reader)
                data = readings[index]
                if book:
                    state = book.screen_state(frame,data,post=True)
                elif ARENA:
                    # Work order 68 (C2, C5): the banner of the next defender after the killing move is a wave advance; a frame in the
                    # middle of the attack animation is not judged (arena_sample_state).
                    state = arena_sample_state(a,ref,frame,data,ref_hp)
                    self.banner |= state == 'banner'
                else:
                    state = hud_state(data,a)
                if state == 'battle':
                    if book: book.inspect(frame,data)  # Recheck wave and HP history even on a repeated sample.
                    else:
                        try: same_scene(ref,frame,ref_hp,data['hp'],ref_cd,data.get('cd_positions'))
                        except Stop as e:
                            # Work order 63: the next defender of the arena plan is the end of the wave, not a fault. The
                            # planning capture of the next turn checks it again (arena_next_wave) and takes the new reference.
                            if not (ARENA and str(e) in ARENA_NEW_WAVE_STOPS and arena_next_wave(a,ref,frame,data,ref_hp,self.banner)): raise
                            data['new_wave'] = True
                if state in ('battle','banner'):
                    if data.get('new_wave'):
                        # Work order 68 (C5): the first frame of the next defender (or its banner) is not judged cell by cell here: the new
                        # board can show runes of the next wave (a puzzle outline, an enhanced rune: arena-1209 t3, u2, v2). The planning
                        # frame of the next turn identifies the wave, stops on a plan that says agent, and judges the cells settled.
                        data['layout'] = None
                    else:
                        if index not in layouts: layouts[index] = inspect_cells(frame,gallery,a.solver_seconds,more=lambda: [drag.raw_frame(r) for k,r in enumerate(frames) if k != index][-MORE_FRAMES:])
                        data['layout'] = layouts[index]
            except Stop as e:
                state = str(e)
                break
            except Exception as e:
                state, error = 'screen_unreadable', f'{type(e).__name__}: {e}'
                break
            if state in ('battle','banner') and receipt:
                state = 'battle_after_receipt'
                break
            if state == 'unsettled' and receipt:
                state = receipt   # review 68 M2: a later frame (rank-up screen, animation) does not undo the end of the battle
            elif state in ('finished','ended'):
                receipt = state
        else:
            sample = self.count  # Include consecutive copies of the final sample.
        self.final = (data, state)
        self.final_frame = locals().get('frame')
        if state != 'battle':
            record['post_event'] = dict(sample=sample, state=state, screen=data)
            if error is not None:
                record['post_event']['error'] = error
            try:
                save_png(image, drag.raw_frame(raw))
            except (OSError, ValueError, cv2.error) as e:
                record['post_image_error'] = str(e)
            if state not in ('finished','banner','ended','unsettled'):
                raise Stop('post_release:' + state)
        if state in ('battle','banner'):
            record['post_layout'] = data['layout']  # Final sample, not an earlier animation frame.
        return state


def read_ref(path):
    with path.open('rb') as src:
        if src.read(8) != b'\x89PNG\r\n\x1a\n':
            raise ValueError('Use a lossless PNG for the wave reference.')
    ref = screen.read_frame(path)
    drag.board(ref)  # Only native fast frames have this geometry.
    return ref


# Penance W1 and W2: complete HP strips from high1-20261206-011111/penance/{w1,t2}.png, in entry order.
PENANCE_ENTRY_HP = (
    ('8d81f939d6e795bad38f3381b5ffafc5d00516ceba72fb693b7b5a6788b86834',(205643,205643)),
    ('3215698158952a89b07f302ef4f9cd07928ee721ac0f87443273b139fd9f3463',(197375,205643)),
)


# Independent pins from the reviewed Penance plan and the original W1/W2 enemy regions.
# Never substitute hashes supplied with a plan copy for these checks.
PENANCE_ENTRY_CONTEXT = ('703cee062449931648b9586d1d8e1931f0444d1caed3f303b7300eea0c0887e9',
                         'e4dc7a4e12707fa89032e2cdc44411cb3721641905b4891f611d845b973c57f2')
PENANCE_ENTRY_ART = ('d3f2f31e7c09f938d28fcf493a9a7bd20d8af8944818c75d45928e927889409a',
                     '20b9b9d6dcb79541fce78b42f0b6ccfdb0f4af651678211b019becd15e2caced')


class WaveBook:
    """Advance only to an independently identified, verified next scene after a confirmed drag."""
    def __init__(self,a,ref,library=None):
        self.a=a; self.refs={a.wave:ref}; self.hp=self.cd=None; self.advance_from=None
        self.last_hp=None; self.observed_wave=a.wave; self.pending=None
        self.library=library if library is not None else wave_id.Library(a.plan,a.stage)
        if a.wave_refs:
            for n in range(1,len(a.stage['waves'])+1):
                path=reference_path(a,n)
                if n!=a.wave and path.exists(): self.refs[n]=read_ref(path)
        # Do not distinguish enemies by HP, CD, party, board, or known animation phases.
        groups=idle_phases(); identities=set()
        for image in self.refs.values():
            core=hashlib.sha256(image[250:503].tobytes()).hexdigest()
            panel=hashlib.sha256(image[120:503].tobytes()).hexdigest()
            keys={core} | {i for i,g in enumerate(groups) if panel in g['enemy']}
            if identities & keys: raise ValueError('Ambiguous wave references. Use --wave-ref for one verified wave.')
            identities.update(keys)

    def screen_state(self,frame,data,*,post=False):
        if not data['transition']:
            state=hud_state(data,self.a,defer_floor=True)
            if self.pending and state!='battle': raise Stop('unsettled_wave_transition')
            return state
        # No banner can be a planning frame. Do not skip a warning, menu, CD or HP veto.
        if hud_state(dict(data,transition=False),self.a,defer_floor=True)!='battle': raise Stop('wave_transition')
        n,signals=self.library.identify(frame,data); data['wave_evidence']=signals
        if n is None or n!=self.a.wave+1 or self.advance_from!=self.a.wave: raise Stop('wave_transition')
        self.observed_wave=n; w=self.a.stage['waves'][n-1]
        if w['mode']!='ordinary': raise Stop(stage_plan.handoff(self.a.stage,w))
        if not post or self.library.rows.get(n,{}).get('banner')!=wave_id.fingerprint(frame): raise Stop('unverified_wave_banner')
        strip,hp=self.last_hp; same_hp(strip,frame[596:620],hp,data['hp'])
        require_hp_floor(data['hp'],max(self.a.cli_hp_floor,w['min_hp_percent']))
        self.pending=n; return 'banner'  # Read-only. The next settled frame still needs a complete scene reference.

    def inspect(self,frame,data):
        a=self.a; n=a.wave; ref=self.refs[n]; nxt=self.refs.get(n+1)
        target,signals=self.library.identify(frame,data,self.pending); data['wave_evidence']=signals
        if signals.get('refusal'): raise Stop('next_wave_identity_unverified')
        exact=(np.array_equal(frame[:620],nxt[:620]) and np.array_equal(frame[1070:],nxt[1070:]) if nxt is not None
               else self.library.rows.get(n+1,{}).get('scene')==wave_id.scene(frame))
        if exact or (target is not None and target!=n):
            if self.advance_from!=n or target!=n+1: raise Stop('next_wave_identity_unverified')
            self.observed_wave=target
            w=a.stage['waves'][target-1]
            if w['mode']!='ordinary': raise Stop(stage_plan.handoff(a.stage,w))
            if not exact: raise Stop('wave_stage_or_dialog_changed')
            recorded=nxt is None
            if recorded: nxt=frame.copy()  # All non-board bytes matched the recorded scene fingerprint.
            self.refs[target]=nxt; self.pending=None
            strip,hp=self.last_hp
            after=frame[596:620]
            pair=tuple((hashlib.sha256(s.tobytes()).hexdigest(),tuple(reading)) for s,reading in ((strip,hp),(after,data['hp'])))
            penance=((a.stage['id'],n)==('penance',1) and pair==PENANCE_ENTRY_HP
                     and tuple(wave_id.context(a.stage,i) for i in (1,2))==PENANCE_ENTRY_CONTEXT
                     and tuple(wave_id.fingerprint(f[260:415,150:395]) for f in (ref,frame))==PENANCE_ENTRY_ART)
            if not (penance or self.library.entry_hp(n,ref,strip,hp,frame,data['hp'])):
                same_hp(strip,after,hp,data['hp'])
            apply_wave(a,n+1); ref=nxt; self.hp=self.cd=None
            if recorded: a.wave_ref=wave_id.library_path(a.plan,a.stage)/f'w{target}/reference.json'
        elif any(v!=n for v in signals.values()): raise Stop('unconfirmed_wave_change')
        same_scene(ref,frame,self.hp,data['hp'],self.cd,data.get('cd_positions'))
        require_hp_floor(data['hp'],a.min_hp_percent)
        if self.hp is None: self.hp=tuple(data['hp']); self.cd=data.get('cd_positions')
        self.last_hp=(frame[596:620].copy(),tuple(data['hp']))


class Animated:
    """Work order 127: the cells of one capture that animate and where a touch stops the move: shocked runes (issue #12) and sticky runes (issue #3)."""
    def __init__(self, flags, shocked_colours=None, shocked=(), series=(), sticky=None, lines=()):
        self.flags, self.shocked_colours, self.shocked, self.series = list(flags), dict(shocked_colours or {}), list(shocked), tuple(series)
        self.sticky, self.lines = dict(sticky or {}), list(lines)
        self.gate = None

    @property
    def colours(self):
        """{cell: colour name} of every animated cell (they go to the solver as that colour)."""
        return {**self.shocked_colours, **self.sticky}

    @property
    def cells(self):
        return tuple(sorted(self.colours, key=lambda c: (c[1], c[0])))

    def solver(self, flags):
        """FLAGS of one planning call with the animated cells as their colours and as cells that the route never enters."""
        return with_info_cells(sticky_flags(flags, self.sticky), self.colours) + lit_flag(self.lit)

    @property
    def lit(self):
        """The sticky cells with the slime. The weathered runes, stop cells of the same kind (sticky_marks), have no light."""
        return () if any(line.startswith('WEATHERED ') for line in self.lines) else tuple(self.sticky)

    def under_mark(self, marked):
        """A cell that animates may not also carry a mark of another reader (review 101: no evidence for the pair): Stop."""
        both = sorted(set(self.colours) & set(marked), key=lambda c: (c[1], c[0]))
        if both:
            raise Stop(('shocked' if set(both) & set(self.shocked_colours) else 'sticky') + '_under_mark: ' + ' '.join(f'{x},{y}' for x, y in both)
                       + ' is also read as a marked rune (shield, enhanced, frozen, position, GO/END): a shocked or sticky rune under another mark is not covered by any evidence. HAND')

    def check_plan(self, frame, path, labels, text):
        """After the solver: the plan plays every animated cell as its colour and never enters it, and the picture test of the gate passes on the planning capture (the same test runs again on
        the capture before the touch: check_live). Returns the note lines; Stop otherwise."""
        if not self.colours:
            return []
        import spin_one
        spin_one.shocked_plan_check(self.shocked_colours, labels, path)
        sticky_plan_check(self.sticky, labels, path)
        self.gate = special_cells.PreTouch(None, route=path, plan_text=text, shocked=tuple(self.shocked), shocked_series=self.series, sticky=self.sticky)
        return self._judge(frame, 'the planning capture')

    def check_live(self, live):
        if self.gate is not None:
            self._judge(live, 'the capture before the touch')

    def _judge(self, frame, capture):
        self.gate._capture = capture
        try:
            self.gate._shocked(frame)
            self.gate._sticky(frame)
        except special_cells.Refused as error:
            raise Stop(('shocked' if self.shocked else 'sticky') + '_refused:' + str(error)[:400]) from error
        return list(self.gate.notes)


def animated_cells(a, frame, flags, image=None, outline=None):
    """Work order 127 (issues #12, #3): the shocked and the sticky cells of FRAME for the fast loop, with every check that spin.sh has (spin_one.py; work orders 90, 101, 105):
    --dissolve-later C,R with --first-wave-no X (the named cells must look shocked), --shocked-series FILES (the cells and colours from a series of captures of this run and this board), and the
    sticky cells of --sticky or of a user-answered look. Returns an Animated; a board without such cells gives an empty one and the flags unchanged. Every refusal is a Stop before the solver."""
    series_paths = getattr(a, 'shocked_series_paths', ())
    named = any(f.startswith('--dissolve-later=') for f in flags)
    out = Animated(flags)
    if named or series_paths:
        import spin_one
        series = ()
        if series_paths:
            try:
                drag.check_series_fresh(a.run_dir, image if image is not None else a.run_dir, series_paths)
                moved = max([p.stat().st_mtime for p in Path(a.run_dir).glob('turn-loop-*/turn-*.gate.raw')] or [0.0])   # a gate file of this loop or an earlier one = a move was tried
                old = [name for name in series_paths if Path(name).stat().st_mtime <= moved]
                if old:
                    raise ValueError(f'Shocked series: {old[0]} is older than the last move of a turn.py loop in this run. Take the series again after the last move. No touch.')
            except ValueError as error:
                raise Stop('shocked_series_not_fresh: ' + str(error)) from error
            series = drag.load_series(series_paths)
        new_flags, colours, cells, lines = spin_one.shocked_with_series(list(flags), frame, series)
        if series:
            spin_one.outline_series_check(outline, cells)
            spin_one.series_on_this_board(frame, series, cells)
        if len(cells) > special_cells.SHOCKED_MAX or (len(cells) > 6 and not series):   # more than 6 cells leave the board comparison only with the picture proof of a series
            raise Stop(f'shocked_too_many: {len(cells)} shocked cells; at most 6 without a series and {special_cells.SHOCKED_MAX} with one. HAND')
        out = Animated(new_flags, colours, cells, series, lines=lines)
    declared = getattr(a, 'sticky', False) and (getattr(a, 'sticky_count', None) or True)   # issue #3: the number of the enemy text
    sticky, lines = sticky_marks(frame, declared, skip=out.shocked, must=declared and not getattr(a, 'sticky_seen', False), cracks=True)   # round 2: --sticky is typed for the board on the screen: the first capture of the run must show a hazy cell
    if declared and sticky and not lines[0].startswith('STICKY declared'):
        a.sticky_seen = True
    if sticky and out.shocked:
        raise Stop('sticky_with_shocked: sticky cells (' + ' '.join(f'{x},{y}' for x, y in sorted(sticky)) + ') and shocked cells on one board: no such board was recorded. HAND')
    if sticky and outline:
        raise Stop('outline_with_sticky_rune: sticky cells on a board with an outline: the outline must be the ONLY special thing; the commander plays this wave')
    out.sticky, out.lines = sticky, out.lines + lines
    return out


def run(a, adb, output):
    global ARENA
    ARENA = bool(a.stage and a.stage['kind'] == 'arena')
    try:
        return run_loop(a, adb, output)
    finally:
        ARENA = False


def run_loop(a, adb, output):
    profile = drag.touch_profile.choose(adb[-1])   # work order 58: USB fast-hold, Wi-Fi wifi-hold, TOS_DRAG_PROFILE wins
    drag.schedule_mode(adb)   # refuse an invalid TOS_DRAG_SCHEDULE before any device access
    if a.max_turns == 1:
        return run_turns(a, adb, output, profile, None)
    session = drag.TurnStream(adb)
    status = None
    try:
        status = run_turns(a, adb, output, profile, session)
        return status
    finally:
        issue = session.finish()
        if issue and status is not None:
            status.update(exit=2, reason=f'{status["reason"]}: {issue} Do not resend.')
            drag.record(lambda msg: append_record(output/'actions.log', msg), status['reason'])


CONFIRM_EMPTY_S = 0.8   # work order 80: the wait before the second capture that confirms an empty icon slot


def confirm_empty(adb, reading, record):
    """Work order 80: `none` from an EMPTY slot (the positive test or a backdrop look-alike) is read from one capture, and an icon can still be fading in
    (sat-1212 battle 2 wave 4: a puzzle plate at a fifth of its opacity passed for a quiet backdrop). A second capture CONFIRM_EMPTY_S later is read
    too: the later picture is the settled one and is the reading (it is `none` only when both captures show the empty slot)."""
    time.sleep(CONFIRM_EMPTY_S)
    later = defender.read(drag.raw_frame(drag.capture_raw(adb)))
    record['defender_first'] = reading.as_dict()
    if later.kind == 'none':
        later.why += ' (the same on a second capture %.1f s later)' % CONFIRM_EMPTY_S
        later.confirm = False
    return later


def outline_with_shocked(a):
    """Review 90 round 1 (Medium): `--dissolve-later` (a shocked rune) on a board whose outline is played as an ordinary board is refused: no evidence exists for the pair."""
    if getattr(a, 'dissolve_later', None) and special_cells.OUTLINE_IGNORED is not None:
        raise Stop('outline_with_shocked_rune: --dissolve-later on a board with an outline: the outline must be the ONLY special thing; the commander plays this wave')


def wave_outline(a):
    """Work order 90: {wave: outline_play.Decision or None}, the decision of each wave of this run (kept on the options object)."""
    if not hasattr(a, 'wave_outline'):
        a.wave_outline = {}
    return a.wave_outline


def defender_listing(a, reading):
    """Work order 90: print the entry of the defender list that the wave points to: the NAME of --defender for the first wave of the run, else the rule entries that the
    icon label points to; READ_DEFENDER when neither names the defender. Printing only: nothing is added to the flags. Returns the entry of a NAME (else None)."""
    name, a.defender_pending = getattr(a, 'defender_pending', None), None
    lines, entry, ask = defender_list.next_lines(reading.label, name)
    for text in lines:
        drag.emit(sys.stderr, f'wave {a.wave}: ' + text if text.startswith(('DEFENDER_LIST', defender_list.READ)) else text)
    return entry if name else None   # only the entry of a NAME (an icon entry is information)


def icon_stop_opened(a, reading):
    """Work order 127 (issues #3, #12): the two icon stops that an option of the operator answers, or None. The icon `sticky` stops because the cells are not read from the icon: with --sticky the loop
    reads them from every capture (sticky_marks). The icon `shock` stops with "read the shocked cell and play --dissolve-later": with --dissolve-later (the named cell) or --shocked-series (the
    cells from a series) the loop now plays that move (animated_cells). The option alone opens nothing else: every other stop kind stays, and so does a second stop reason of the reading."""
    if reading.kind == 'sticky' and getattr(a, 'sticky', False):
        return 'icon sticky and --sticky: the sticky cells are read from every capture, the route never enters one'
    if reading.kind == 'shock' and (getattr(a, 'dissolve_later', None) or getattr(a, 'shocked_series_paths', ())):
        return 'icon shock and ' + ('--dissolve-later' if getattr(a, 'dissolve_later', None) else '--shocked-series') + ': the shocked cells of this move are named and proven by the picture, the route never enters one'
    return None


def defender_flags(a, frame, record, seen, adb=None):
    """Work order 72: the solver flags of the arena wave that FRAME shows. The defender's skill icon is read once per wave (defender.py, at the
    first planning step of the wave; the icon does not change inside a defender) and then decides: `none` or a kind with solver flags goes on
    (the flags are added to the plan's; the combo policy of work order 70 then works inside them); puzzle, start/end, a time cut that the
    run did not declare (--move-time-ms), an icon that is not known, covered or a look-alike stop with `plan_handoff:defender_skill:KIND`
    BEFORE any touch. One line per wave names the kind and the flags that were added."""
    reading = seen.get(a.wave)
    first = reading is None
    name = getattr(a, 'defender_pending', None) if first else None   # work order 90: the defender the operator named (this wave only); defender_listing takes it
    if first:
        reading = defender.read(frame)
        if reading.confirm and adb is not None:
            reading = confirm_empty(adb, reading, record)
    record['defender'] = reading.as_dict()
    a.wave_move_time = a.move_time
    if reading.kind == 'time_cut' and a.time_cut_ms is not None:
        # Review 72 M1: only the option typed for this case unlocks the hourglass (not a plan field and not --move-time-ms, which may be set for other reasons).
        a.wave_move_time = min(a.time_cut_ms, a.move_time if a.move_time is not None else a.time_cut_ms)
        note = f'time cut: the move time of this wave is {a.wave_move_time} ms (--time-cut-ms {a.time_cut_ms}, typed for this icon); the route limit and the schedule use it'
        reading = defender.Reading('time_cut', '', reading.flags, reading.score, reading.rival, reading.template, why=note, marks=reading.marks)   # work order 80: the flags of the other skills stay
        stop = False
    else:
        stop = reading.stop
        relaxed = team_profile.relax(getattr(a, 'team', None), reading, getattr(a, 'use_team_ignores', False)) if stop else None
        if relaxed:   # work order 87: the ONLY relaxation of a defender demand by a team profile (proven ignore + greyed icon + the flag)
            stop = False
            record['team_relax'] = relaxed.key
            if first: drag.emit(sys.stderr, relaxed.line())
    outlines = wave_outline(a)
    if first:   # work order 90 (item 1): the outline of a shape shield that the team ignores is played as an ordinary board (outline_play.decide: --use-team-ignores, the profile evidence, the shape defender)
        decision, why = outline_play.decide(getattr(a, 'team', None), getattr(a, 'use_team_ignores', False), reading, name, frame)
        outlines[a.wave] = decision
        if decision is None and getattr(a, 'use_team_ignores', False) and reading.kind in ('puzzle', 'unknown'):
            drag.emit(sys.stderr, 'OUTLINE not ignored: ' + why)
    if stop and outlines.get(a.wave) is not None and reading.kind in ('puzzle', 'unknown'):
        stop = False   # the shape defender is covered by the decision; every other stop kind stays
        record['outline_play'] = outlines[a.wave].via
    if first:
        drag.emit(sys.stderr, reading.line().replace('DEFENDER ', f'DEFENDER wave {a.wave}/{len(a.stage["waves"])}: ', 1))
        listed = defender_listing(a, reading)   # work order 90: the entry of the defender list as the next instruction (or READ_DEFENDER)
        clash = defender_list.contradicts(listed, reading.flags) if listed is not None else []
        if clash:   # review 90 round 1 (M): the name and the icon ask for different demands (毛倡妓: clear-all by the icon, first-wave-no by the text)
            raise Stop(f'plan_handoff:defender_list_conflict:{listed["key"]}: the entry says {" ".join(listed["move"]["flags"])} and the icon reading adds {" ".join(clash)}; '
                       'the icon is not the rule: play this wave with spin.sh and the flags of the entry, and KEEP every --total-combos=N+ of a side mark in the command (it is an added demand)')
        second = defender_list.second_rule(listed, reading.flags)
        if second:   # issue #110: the entry (`--sticky`) names no demand of the move, the icon has a second mark with one
            raise Stop(f'plan_handoff:defender_list_conflict:{listed["key"]}: the entry says only {" ".join(listed["move"]["flags"])}, and the icon reading adds {" ".join(second)}, the rule of a second mark: '
                       f'no such wave was recorded. Read the enemy text and play this wave with spin.sh --defender NAME {" ".join([*listed["move"]["flags"], *second])}: type the rule of the icon too, '
                       'and every --total-combos=N+ of a side mark')
        listed_stop = defender_list.stop_text(listed, ('--sticky',) if getattr(a, 'sticky', False) else ()) if listed is not None else None   # work order 127 round 2: the sticky entry goes on only with --sticky
        if listed_stop:
            raise Stop(listed_stop)
    opened = icon_stop_opened(a, reading) if stop else None
    if opened:   # work order 127: the operator named the cells or the kind for this move; the icon agrees with it; the picture checks of animated_cells follow
        stop = False
        record['icon_stop_opened'] = opened
        if first: drag.emit(sys.stderr, f'DEFENDER wave {a.wave}: {opened}')
    if stop:
        raise Stop(f'plan_handoff:defender_skill:{reading.kind}' + (f': {reading.why}' if reading.why else ''))   # the reason of the icon `sticky` names --sticky itself (defender.py, round 2 of work order 127)
    try:
        flags = defender.merge_flags(a.flags, reading)
    except defender.Conflict as error:
        raise Stop(f'plan_handoff:defender_skill_conflict:{reading.label}: {error}') from error
    seen[a.wave] = reading
    return flags


def run_turns(a, adb, output, profile, session):
    """The loop of the fast turns (see _run_turns). Work order 90: the outline scope of special_cells ends with the run."""
    try:
        return _run_turns(a, adb, output, profile, session)
    finally:
        special_cells.OUTLINE_IGNORED = None


def _run_turns(a, adb, output, profile, session):
    reader, gallery = screen.engine(), atlas(); library=None
    more = lambda: more_frames(adb)   # work order 80: further captures for the GO / END marks (mark_info)
    if a.stage and a.wave is None:
        library=wave_id.Library(a.plan,a.stage)
        drag.capture_ready(adb); initial=drag.raw_frame(drag.capture_raw(adb)); save_png(output/'starting-wave.png',initial)
        data=scan(initial,reader)
        if hud_state(dict(data,transition=False),a,defer_floor=True)!='battle': raise Stop('not_a_settled_start')
        no_selection_prompt(initial)
        n,signals=library.identify(initial,data)
        if data['transition']:
            if n and a.stage['waves'][n-1]['mode']!='ordinary': raise Stop(stage_plan.handoff(a.stage,a.stage['waves'][n-1]))
            raise Stop('not_a_settled_start:'+json.dumps({'wave':n,'signals':signals}))
        if n is None: raise Stop('starting_wave_unverified:'+json.dumps(signals))
        apply_wave(a,n); require_hp_floor(data['hp'],a.min_hp_percent)
        if a.wave_ref is not None and (not a.wave_refs or a.wave_ref.exists()):
            ref=read_ref(a.wave_ref); same_scene(ref,initial)
        elif library.rows.get(n,{}).get('scene')==wave_id.scene(initial):
            ref=initial; a.wave_ref=wave_id.library_path(a.plan,a.stage)/f'w{n}/reference.json'
        else: raise Stop('starting_scene_unverified')
        book=WaveBook(a,ref,library); book.inspect(initial,data)
        inspect_cells(initial,gallery,a.solver_seconds,more=more,animated=animated_cells(a,initial,[*a.flags,*(['--dissolve-later='+a.dissolve_later] if a.dissolve_later else [])],output/'starting-wave.png'))  # A later capture cannot clear a transient unsafe tile.
    elif a.stage and a.stage['kind']=='arena':
        drag.capture_ready(adb); initial=drag.raw_frame(drag.capture_raw(adb)); save_png(output/'arena-start.png',initial)
        data=scan(initial,reader)
        if hud_state(dict(data,transition=False),a,defer_floor=False)!='battle': raise Stop('not_a_settled_start')
        no_selection_prompt(initial)
        if getattr(a, 'use_team_ignores', False) and getattr(a, 'team', None):   # work order 90: the first wave may carry the outline of a shape shield that the team ignores (the name of --defender, or the greyed plate)
            first_outline, _ = outline_play.decide(a.team, True, defender.read(initial), getattr(a, 'defender', None), initial)
            wave_outline(a)[a.wave] = first_outline
            special_cells.OUTLINE_IGNORED = first_outline
        inspect_cells(initial,gallery,a.solver_seconds,more=more,animated=animated_cells(a,initial,[*a.flags,*(['--dissolve-later='+a.dissolve_later] if a.dissolve_later else [])],output/'arena-start.png',special_cells.OUTLINE_IGNORED))  # an unsafe tile at the start stops before any plan
        ref=initial; book=None
    else:
        ref=read_ref(a.wave_ref); book=WaveBook(a,ref) if a.stage else None
    sent = 0
    wave_moves = {}   # wave -> confirmed moves of this run (the summary line of each wave)
    said = set()      # waves whose `cleared` line is printed
    lock_checked = set()   # waves whose lock icon was checked against the board (review 72 r2)
    read_waves = {}   # work order 72: wave -> the reading of its defender icon (arena plans)
    used = previous_layout = None
    ref_hp = ref_cd = None
    after_banner = False   # work order 68: the move before ended with the banner of the next defender (arena_next_wave)
    while True:
        stem = f'turn-{sent+1:03}'
        image = output / (stem + '.png')
        plan = output / (stem + '.log')
        record = dict(turn=sent+1, sent=sent, seconds={}, flags=a.flags, image=image.name, team=a.team['id'] if getattr(a, 'team', None) else None,
                      wave_ref=str(a.wave_ref), touch_profile=profile.name, touch_profile_why=profile.why, down_attempted=False)
        if book: record.update(stage=a.stage['id'],wave=a.wave)
        attempt = drag.Attempt()
        post = PostSamples()
        observation_complete = False
        touch_state = None   # work order 118: (the wave state of the run folder before the touch mark,) once it is set
        audit_issue = None
        expired = False
        wave_at_start = wave_of_move = a.wave
        special_cells.OUTLINE_IGNORED = wave_outline(a).get(a.wave)   # work order 90: the decision of the wave that is played (None = the outline stops as always)
        start = time.monotonic()
        try:
            with timed(record, 'ready'):
                drag.capture_ready(adb)
            with timed(record, 'capture'):
                frame = drag.raw_frame(drag.capture_raw(adb))
                save_png(image, frame)
                captured = time.monotonic()
            shot = image   # the picture of the frame that is judged (the arena may replace it by a settled one)
            with timed(record, 'screen'):
                data = scan(frame, reader)
                if ARENA and not book and sent and not arena_end_screen(data) and (data['transition'] or (not data['dialog'] and not data['warnings'] and (
                        arena_unsettled(frame, data) or not data['hp'] or data['hp'][0] > data['hp'][1]))):
                    # Work order 68 (C2, C5): right after a move the banner of the next defender or the attack animation is still on
                    # screen. Look again until the screen is settled.
                    shot = output / (stem + '-settled.png')
                    frame, data, captured = wait_for_defender(adb, frame, data, reader, shot, captured)
                record['screen'] = data
                if shot != image:
                    record['settled_image'] = shot.name   # review 68 L4: the frame that is judged (the first capture is `image`)
                state = book.screen_state(frame,data) if book else hud_state(data,a)
                if state not in ('finished', 'ended'): no_selection_prompt(frame)   # work order 118: before the wave check, the defender, the mechanics and the solver
            if state == 'finished':
                code, reason = 0, 'stage_finished'
            elif state == 'ended':
                code, reason = 0, 'battle_ended'
                drag.emit(sys.stderr, BATTLE_ENDED)
            else:
                with timed(record, 'wave'):
                    if book:
                        book.inspect(frame,data)
                        record.update(wave=a.wave,wave_ref=str(a.wave_ref),flags=a.flags)
                    else:
                        try: same_scene(ref, frame, ref_hp, data['hp'], ref_cd, data.get('cd_positions'))
                        except Stop as e:
                            # Work order 63 (A4): in an arena plan the next defender goes on when the plan says ordinary and the
                            # identity check passes (arena_next_wave); apply_wave stops with plan_handoff for agent, puzzle, freeze.
                            n = arena_next_wave(a, ref, frame, data, ref_hp, after_banner) if ARENA and str(e) in ARENA_NEW_WAVE_STOPS else None
                            if n is None:
                                if ARENA and str(e) in ARENA_NEW_WAVE_STOPS:   # work order 90: the screen changed and the change is not a clean next wave: unsure, the operator reads the defender
                                    drag.emit(sys.stderr, 'WAVE_CHANGED wave_changed=unsure: the enemy panel or the HUD changed and this is not a clean new wave')
                                    drag.emit(sys.stderr, wave_change.read_lines(wave_change.Verdict('unsure', str(e)), dict(wave_seen=a.wave))[1])
                                raise
                            said.add(a.wave)
                            drag.emit(sys.stderr, f"WAVE {a.wave}/{len(a.stage['waves'])} cleared moves={wave_moves.get(a.wave, 0)}")
                            if not a.waves_read:   # work order 90: a new defender is on the screen: no move before the operator read it (--defender NAME on the next run, or --waves-read)
                                drag.emit(sys.stderr, f'WAVE_CHANGED wave_changed=yes wave_seen={n}: the enemy line-up of wave {n} is not the one that was read')
                                drag.emit(sys.stderr, wave_change.read_lines(wave_change.Verdict('yes', ''), dict(wave_seen=n))[1])
                                raise Stop(f'read_defender: wave {n} may carry another defender than wave {a.wave}; long-press the enemy, read its text, run again with --wave {n} --defender NAME (or --waves-read when the plan lists every defender as read in the preview)')
                            apply_wave(a, n); require_hp_floor(data['hp'], a.min_hp_percent)
                            ref, ref_hp, ref_cd, previous_layout = frame, None, None, None
                            record.update(wave=n, flags=a.flags, wave_ref='arena: first settled frame of the wave')   # work order 68: the audit shows the flags of the wave that is played
                    if ref_hp is None:
                        ref_hp = tuple(data['hp'])  # The first accepted HP strip matched the reference exactly.
                        ref_cd = data.get('cd_positions')
                board = drag.board(frame)
                if sent == a.max_turns:
                    with timed(record, 'final_cells'):
                        try:
                            layout = inspect_cells(frame, gallery, a.solver_seconds, more=more, animated=Animated([], **dict(zip(('sticky', 'lines'), sticky_marks(frame, getattr(a, 'sticky', False), cracks=True), strict=True))))   # work order 127: the sticky cells of the wave are still there after the move; a shocked cell of the move before is not named again
                        except Stop as e:
                            raise Stop('final_board:' + str(e)) from e
                    raise Stop(UNCHANGED if layout == previous_layout else 'max_turns')
                wave_flags = a.flags
                if ARENA:
                    with timed(record, 'defender'):
                        wave_flags = defender_flags(a, frame, record, read_waves, adb)   # a stop here is before any touch
                    record['flags'] = wave_flags
                    special_cells.OUTLINE_IGNORED = wave_outline(a).get(a.wave)
                    outline_with_shocked(a)   # review 90 round 1 (M): two opened refusals never stack
                if a.dissolve_later:   # work order 86: the shocked rune(s) of this move (the operator's reading); the solver plans their dissolve in batch 2 or later
                    wave_flags = [f for f in wave_flags if not f.startswith('--dissolve-later=')] + ['--dissolve-later=' + a.dissolve_later]
                    record['flags'] = wave_flags
                with timed(record, 'shadow'):
                    shadow(shot)
                mech_turn = None
                if a.mech:   # work order 75: the rules of the wave's mechanics for this move (the operator's reading, the board); a stop here is before any touch
                    record['plan_rule'] = f'{mechanics.label_of(a.mech)}(handoff)'
                    with timed(record, 'mechanics'):
                        try:
                            mech_turn = mechanics.prepare(a.mech, a.mech_read, inspect_cells(frame, gallery, a.solver_seconds, more=more) if mechanics.inspection_needed(a.mech) else None)
                        except mechanics.Handoff as e:
                            raise Stop('plan_handoff:' + str(e)) from e
                    record.pop('plan_rule')
                    wave_flags = [f for f in wave_flags if f[2:].partition('=')[0] not in mech_turn.drop] + mech_turn.flags
                    record['flags'] = wave_flags
                marked = mark_info(frame, wave_flags, more=more)
                free_of_locks(frame, marked, wave_flags)   # work order 175
                if ARENA and read_waves.get(a.wave) is not None and read_waves[a.wave].kind == 'start_end' and not marked['route']:
                    # Work order 80: the icon says start/end and the board shows no GO and END (a dialog, an effect, the wrong frame): never played plain.
                    raise Stop('plan_handoff:defender_skill:start_end_marks_not_seen')
                if marked.get('notes'):   # work order 77: iced runes (clearing them this turn is usually wanted) and position brackets (the wave rule is a plan note)
                    record['mark_notes'] = marked['notes']
                    with (output/'actions.log').open('a', encoding='utf-8') as f:
                        for line in marked['notes']:
                            print(stem, 'NOTE', line, file=f)
                if ARENA and read_waves.get(a.wave) is not None and read_waves[a.wave].kind == 'lock' and a.wave not in lock_checked and not lock_checked.add(a.wave) and not marked['locked']:   # the first planning step of the wave only: later the locks may be cleared
                    # Review 72 (low): the icon says that runes are locked; no lock glow is seen on the board. Playing on would clear locked runes (team attack -20 % each).
                    raise Stop('plan_handoff:defender_skill:lock_not_seen_on_board')
                # work order 127: shocked runes (--dissolve-later, --shocked-series) and sticky runes (--sticky, or a user-answered look); a stop here is before the solver (no timer of its own: the keys of `seconds` are read by other tools)
                animated = animated_cells(a, frame, wave_flags, image, special_cells.OUTLINE_IGNORED)
                wave_flags = animated.flags
                if animated.lines:
                    record['animated_cells'] = animated.lines
                    with (output/'actions.log').open('a', encoding='utf-8') as f:
                        for line in animated.lines:
                            print(stem, line, file=f)
                            drag.emit(sys.stderr, line)
                with timed(record, 'solve'):
                    enhanced, enhanced_lines = enhanced_marks(frame)
                    frozen, frozen_lines = frozen_marks(frame)   # work order 73
                    shielded, shield_lines = shield_marks(frame)   # work order 74
                    shield_under_marks(shielded, marked['exempt'])   # work order 127 (issue #79): a glass rune under GO or END keeps its shield mark; the two readers must name one colour
                    animated.under_mark({**enhanced, **frozen, **shielded, **marked['exempt'], **marked.get('plain', {})})
                    sticky_without_locks(animated.sticky, marked)   # work order 175
                    if shield_lines:
                        record['shield_cells'] = shield_lines
                        with (output/'actions.log').open('a', encoding='utf-8') as f:
                            for line in shield_lines:
                                print(stem, line, file=f)
                    require_shield_decision(shielded, wave_flags)   # work order 74: a stop here is before the solver and before any touch
                    if frozen_lines:
                        record['frozen_cells'] = frozen_lines
                        with (output/'actions.log').open('a', encoding='utf-8') as f:
                            for line in frozen_lines:
                                print(stem, line, file=f)
                    if enhanced_lines:
                        record['enhanced_cells'] = enhanced_lines
                        with (output/'actions.log').open('a', encoding='utf-8') as f:
                            for line in enhanced_lines:
                                print(stem, line, file=f)
                    # Work order 61 (review 59, M1): on the device schedule (Wi-Fi) every sleep line costs overhead, so the limit and the check count it.
                    sleep_ms = route_limit.device_sleep_ms(adb, profile)
                    room = route_limit.max_moves(a.wave_move_time, profile, sleep_ms)   # what the move time and the profile allow
                    limit = min(room, a.move_limit or 999) if a.ladder else room   # a plan's max-path caps its route; a typed --max-path only pins the first search
                    if getattr(a, 'team_route_limit', None): limit = min(limit, a.team_route_limit)   # work order 87: the route limit of the team profile is a cap, never a larger room
                    if a.max_moves is not None:
                        limit = min(limit, a.max_moves)   # work order 89: the operator's cap, never a larger room
                    record.update(max_moves=limit, ladder=a.ladder, device_sleep_ms=sleep_ms)
                    # --route-room: only for the NOT_FOUND text, so that it names the plan's max-path (not the move time) when that is the cap.
                    path, labels = dry(frame, animated.solver(solver_flags(wave_flags + marked['flags'], limit, room, a.ladder, {**enhanced, **frozen, **shielded}, a.min_total_combos)), a.solver_seconds, plan, a.min_total_combos, *([frozen] if frozen or shielded else []), *([shielded] if shielded else []))   # the cells only when there are marks (a test double of dry() takes none)   # the cells only when there are frozen marks (older callers and test doubles keep the old call)
                    seen_outline = outline_play.outline_seen(plan.read_text(encoding='utf-8-sig')) if special_cells.OUTLINE_IGNORED is not None and plan.is_file() else None
                    if seen_outline:   # work order 90: a border that the evidence does not cover stops before any touch; the log line names the decision
                        try: special_cells.OUTLINE_IGNORED.check(seen_outline)
                        except outline_play.Refusal as e: raise Stop(str(e)) from e
                        record['outline_ignored'] = special_cells.OUTLINE_IGNORED.line(seen_outline)
                        drag.emit(sys.stderr, record['outline_ignored'])
                        with (output/'actions.log').open('a', encoding='utf-8') as f:
                            print(stem, record['outline_ignored'], file=f)
                    chosen_policy = re.findall(r'^\[TOS\] POLICY ((?:chosen|result is below|no step)[^\n]*)$', plan.read_text(encoding='utf-8-sig'), re.M) if plan.is_file() else []
                    if chosen_policy: record['policy'] = chosen_policy   # work order 70: which step of the combo policy gave this plan (turns.jsonl)
                    if marked['exempt'] or marked.get('plain'): check_marked_plan(marked, path, labels, plan.read_text(encoding='utf-8-sig'), record)
                    animated_notes = animated.check_plan(frame, path, labels, plan.read_text(encoding='utf-8-sig') if animated.cells else '')   # work order 127: the plan never enters a shocked or sticky cell; the picture test of the gate on this capture
                    if animated_notes:
                        record['animated_gate'] = animated_notes
                        with (output/'actions.log').open('a', encoding='utf-8') as f:
                            for line in animated_notes:
                                print(stem, 'NOTE', line, file=f)
                    if mech_turn:   # work order 75: an independent replay of the route must show what the rule needs (plan_rule= in STATUS)
                        try: mech_turn.check(path, labels, plan.read_text(encoding='utf-8-sig'), record)
                        except mechanics.Handoff as e: raise Stop('plan_handoff:' + str(e)) from e
                    moves = len(path) - 1  # Count edges of the actual route, not a solver summary.
                    if a.move_limit is not None and moves > a.move_limit:
                        raise Stop(f'max_path_exceeded:{moves}>{a.move_limit}')
                    if moves > limit:
                        raise Stop(f'max_moves_exceeded:{moves}>{limit}')
                    try:
                        record['scheduled_ms'] = route_limit.check_schedule(path, profile, a.wave_move_time, sleep_ms)
                    except ValueError as e:
                        raise Stop(str(e)) from e
                with timed(record, 'plain_cells'):
                    if frozen:   # work order 73: the plan must prove that no frozen rune dissolves (special_cells.frozen_gate); the pixels of a frozen cell are no gallery match
                        try:
                            frozen_notes = special_cells.frozen_gate(frame, path, plan.read_text(encoding='utf-8-sig'))
                        except special_cells.Refused as e:
                            raise Stop('frozen_refused:' + str(e)[:200]) from e
                        record['frozen_gate'] = frozen_notes
                    if shielded:   # work order 74: the plan must name the decision of the wave and prove it (special_cells.shield_gate)
                        try:
                            shield_notes = special_cells.shield_gate(frame, path, plan.read_text(encoding='utf-8-sig'))
                        except special_cells.Refused as e:
                            raise Stop('shield_refused:' + str(e)[:300]) from e
                        record['shield_gate'] = shield_notes
                    accepted = ordinary(board, labels, gallery, {**marked['exempt'], **animated.colours, **{c: 'frozen' for c in frozen}, **{c: 'blessed' for c in shielded}}, soft=marked.get('soft'), spill=spill_of(marked, animated.shocked),
                                        locked=marked['locked'])
                    if accepted:
                        record['cell_rules'] = accepted
                        with (output/'actions.log').open('a', encoding='utf-8') as f:
                            for line in accepted:
                                print(stem, line, file=f)
                layout = tuple(labels)
                if layout == previous_layout:
                    raise Stop(UNCHANGED)
                if used is None:
                    used = prior_moves(a.run_dir, output)
                move = (layout, tuple(path))
                if move in used:
                    raise Stop('same route already attempted for this layout')

                def veto(live):
                    # This is the same fresh capture used by the injector. No intervening I/O.
                    no_selection_prompt(live)
                    if a.stop_cd is not None and not np.array_equal(frame[225:250], live[225:250]):
                        raise Stop('enemy_cd_region_changed')
                    # Use the same reviewed phases before touch. No OCR or disk reads inside this gate.
                    same_scene(frame, live)
                    if not ARENA and preview_pair(frame, live): preview_bars(frame, live, still=True)   # issue #93: no move lies between these two pictures
                    go_end = marked_board.go_end_only(marked, animated.cells)
                    locked = None if special_cells.OUTLINE_IGNORED is not None else glow_board.only(marked, animated.cells, frozen, shielded)
                    if animated.sticky:
                        # work order 175 (issue #169): the slime moves on the sticky runes and a little beside them; every other pixel is equal (as spin.sh); the picture test proves each of them again on THIS capture
                        problem = glow_board.check_sticky(frame, live, animated.sticky)
                        if problem:
                            raise Stop(f'board_did_not_settle:sticky:{problem}')
                        animated.check_live(live)
                    elif animated.cells:
                        # work order 127: the shocked cells flicker: they are left out of the comparison (the tolerant compare of the gate, as spin.sh); the picture test proves each of them again on THIS capture
                        if drag.changed_cells(board, drag.board(live), animated.cells):
                            raise Stop('board_did_not_settle')
                        animated.check_live(live)
                    elif go_end:
                        # work order 108: a GO/END board: the burst and the sparks animate, two captures are never equal. Equal outside the marks, the cells next to them and the colours under the marks judged.
                        problem = marked_board.check(board, live, go_end, marked['exempt'], labels)
                        if problem:
                            raise Stop(f'board_did_not_settle:go_end:{problem}')
                    elif locked:
                        # work order 175 (issue #168): a board with locked runes: their glow moves. Every rune read again, and no pixel changed that the glow does not reach (as spin.sh).
                        problem = glow_board.check(frame, live, locked, labels)
                        if problem:
                            raise Stop(f'board_did_not_settle:locked:{problem}')
                    elif not np.array_equal(board, drag.board(live)):
                        raise Stop('board_did_not_settle')

                def log(message):
                    nonlocal audit_issue
                    if message.startswith('Audit error:'):
                        audit_issue = message  # Includes a gate or post-frame archive error.
                    try:
                        with (output/'actions.log').open('a', encoding='utf-8') as f:
                            print(stem, message, file=f)
                    except (OSError, ValueError) as error:
                        audit_issue = f'actions.log: {error}'
                        raise

                wave_of_move = a.wave   # the wave this move is played in (the arena may have gone on to the next defender)
                with timed(record, 'drag_and_settle'):
                    time.sleep(max(0, captured + 1 - time.monotonic()))
                    log(f'{shot.name} | {plan.name} | send at most once')
                    if ARENA: touch_state = (wave_change.load_state(a.run_dir),); wave_change.mark_touch(a.run_dir)   # work order 118: one wave signal: spin.sh in the same run folder asks for a read after a move of this loop
                    drag.send_once(adb, path, board, output/(stem+'.gate.raw'), attempt, *([animated.cells] if animated.cells else []),   # work order 127: the animated cells are out of the board comparison of the send, and no touch point may lie in one
                                   log=log, frame_veto=veto, post_sample=post.add, profile=profile, session=session)
                    if not attempt.confirmed:
                        raise Stop('drag_not_confirmed')
                observation_complete = True
                code, reason = None, 'changed_board_stable'
        except drag.ObservationExpired as e:
            observation_complete = True
            expired = True
            code, reason = 2, str(e)
        except (Stop, drag.GuardRefusal) as e:
            code, reason = 2, str(e)
        except (Exception, KeyboardInterrupt) as e:
            code, reason = 1, f'{type(e).__name__}: {e}'
        if touch_state and not attempt.down:
            wave_change.undo_touch(a.run_dir, touch_state[0])   # refused before the touch: nothing happened
        if attempt.down:
            used.add(move)  # A partial touch counts. A refusal before touch does not.
            previous_layout = layout
        if attempt.down and (post.frames or attempt.confirmed):
            try:
                with timed(record, 'post_screen'):
                    # Work order 63: after an expired window (the board never settled) a verified next wave may still advance:
                    # it is itself the evidence that the move was played (the wave book checks its identity strictly).
                    if book: book.advance_from = a.wave if (attempt.confirmed and code is None) or expired else None
                    wave_before_post = a.wave   # review 63 H1: the wave advance of THIS planning step is no evidence for this move
                    state = post.inspect(reader, a, ref, record, output/(stem+'.post-event.png'), gallery, ref_hp, ref_cd, book)
                    if book: record['post_wave'] = a.wave
                    ended = end_evidence(expired and not attempt.confirmed, state, post, book, wave_before_post, a)
                    if ended:
                        # Work order 63: a result screen or a verified new wave after the release is positive evidence.
                        attempt.confirmed = True; code, reason = None, 'changed_board_stable'
                        record['end_evidence'] = ended
                        drag.record(lambda msg: append_record(output/'actions.log', msg), 'move played: ' + ended)
                if state == 'finished' and attempt.confirmed and code is None:
                    code, reason = 0, 'stage_finished'
                elif state == 'ended' and attempt.confirmed and code is None:
                    code, reason = 0, 'battle_ended'
                    drag.emit(sys.stderr, BATTLE_ENDED)
                elif observation_complete and state in ('battle','banner') and record['post_layout'] == previous_layout:
                    code, reason = 2, UNCHANGED
            except (Exception, KeyboardInterrupt) as e:
                post_reason = str(e) or 'post_screen_unreadable'
                if observation_complete:
                    code, reason = 2, post_reason
                else:
                    record['post_inspection_reason'] = post_reason  # Keep the original drag fault as the handoff reason.
        if attempt.confirmed:
            sent += 1
            if wave_of_move is not None:
                wave_moves[wave_of_move] = wave_moves.get(wave_of_move, 0) + 1
        elif attempt.down and reason != UNCHANGED:
            code, reason = 2, 'drag_uncertain_do_not_resend: ' + reason
        # Establish the physical outcome before any fallible audit or status I/O.
        status = dict(exit=code, reason=reason, sent=sent, down_attempted=attempt.down,
                      screen_confirmed=attempt.confirmed, log=str(output/'turns.jsonl'))
        if book: status.update(stage=a.stage['id'],wave=record['wave'],current_wave=book.observed_wave)
        elif a.stage: status.update(stage=a.stage['id'],wave=a.wave)   # arena plan: the defender of the plan (work order 63)
        if 'post_event' in record:
            status['post_state'] = record['post_event']['state']
        if audit_issue is not None:
            audit_stop(status, audit_issue)
        if a.stage:
            try:
                lines = wave_lines(a, wave_at_start, wave_moves, status['exit'], status['reason'], said)
                if lines:
                    status['wave_lines'] = lines
            except Exception:   # a summary line never changes the outcome of the turn
                pass
        try:
            # Work order 63: with a plan the wave book identified the wave on the post-move frame (counter, enemy art, name, badge:
            # a disagreement stops the turn), so its number is verified; an arena plan (no book) shows the defender the operator
            # declared, and only while wave_changed=no (work order 118: a change is said by wave_changed= alone).
            wave_now = total = None; verified = False
            if a.stage:
                total = len(a.stage['waves'])
                wave_now = book.observed_wave if book else a.wave
                verified = bool(book) and post.final is not None and post.final[1] in ('battle', 'banner')
            status['status_line'] = turn_status(post, locals().get('data'), attempt, record, locals().get('layout'), wave_now,
                                                total=total, verified=verified, before_frame=locals().get('frame'))
            status['status_line'] += mechanics.rule_suffix(record)   # work order 75: the rule of the wave's mechanics (empty without a mechanics field)
            record['status_line'] = status['status_line']
            drag.emit(sys.stderr, status['status_line'])
        except Exception as error:   # a status line never changes the outcome of the turn
            status['status_line'] = f'{UNREADABLE} error={type(error).__name__}'
        for text in status.get('wave_lines', ()):   # after the STATUS line of the move that ended the wave
            drag.emit(sys.stderr, text)
        record.update(status, total_s=round(time.monotonic()-start, 3))
        try:
            append_record(output/'turns.jsonl', record)
        except (OSError, ValueError, KeyboardInterrupt) as error:
            audit_stop(status, f'turns.jsonl: {type(error).__name__}: {error}')
            # Keep the no-resend status even if both files are unavailable.
            try:
                append_record(output/'actions.log', status)
            except (OSError, ValueError, KeyboardInterrupt) as fallback:
                status['fallback_error'] = str(fallback)
        if status['exit'] is not None:
            return status
        after_banner = post.banner


def require_first_read(a):
    """Work order 118 (issue #39; owner decision 14): in an arena run the wave gate holds from the FIRST wave: the run starts only when the operator says which defender stands there (--defender NAME) or
    that every defender of the tower was read in the preview (--waves-read). Before any device access; the wave of a hand-off mode stopped earlier (options)."""
    if a.stage and a.stage['kind'] == 'arena' and not (a.defender or a.waves_read):
        raise Stop(f'read_defender: nobody said which defender stands in wave {a.wave}: long-press the enemy (540,620), read its text, close the dialog, then run again with --defender NAME (a name of '
                   'defender_list.py list, or unlisted), or with --waves-read when you read the text of EVERY defender of this tower in the preview')


def main(args):
    try:
        a = options(args)
        require_first_read(a)
        adb = drag.adb_command()
        output = a.run_dir / ('turn-loop-' + uuid4().hex)
        output.mkdir()
        if a.team:   # work order 87: ONE TEAM line in the log: id, what is applied, the rules in force, the ignores
            line = team_profile.team_line(a.team, a.use_team_ignores)
            drag.emit(sys.stderr, line)
            with (output/'actions.log').open('a', encoding='utf-8') as f: print(line, file=f)
        os.environ['TOS_JUDGE_RUN'], os.environ['TOS_JUDGE_TURN'] = str(a.run_dir), output.name   # work order 76: where a provisional judge answer was used (judge_store.context)
        result = run(a, adb, output)
    except Stop as e:
        result = dict(exit=2, reason=str(e), sent=0, down_attempted=False)
    except (Exception, KeyboardInterrupt) as e:
        result = dict(exit=1, reason=f'{type(e).__name__}: {e}')
    message = json.dumps(result)
    if drag.emit(sys.stdout, message) is not None:
        drag.emit(sys.stderr, message)
    return result['exit']


if __name__ == '__main__':
    sys.exit(main(sys.argv[1:]))
