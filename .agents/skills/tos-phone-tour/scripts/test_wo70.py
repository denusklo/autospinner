"""Work order 70: solver benchmark tool and the combo policy flag (Python side).

Offline, fast tier. The node solver and the policy itself are tested in phone/test-combo-policy.js (slow tier, counts of work); the saved
arena frame through --spin-frame is in test_ladder_frame.py. Here: solver_bench.py on a small recorded session that the test writes
(grouping, wave kinds, the live row, the target flags, the parser, the report), the route limits, spin.sh (policy added only when nothing
pins the search), turn.py (policy_flags, solver_flags, the plan floor check names the policy step) and the help text.
"""
import json
from pathlib import Path
import re
import tempfile
import unittest

import helptext
import route_limit
import solver_bench as sb
import stage_plan
import touch_profile as tp
import turn

HERE = Path(__file__).resolve().parent
SPIN = (HERE / 'spin.sh').read_text(encoding='utf-8')

ROWS = ['Water,Fire,Wood,Light,Dark,Heart', 'Fire,Wood,Light,Dark,Heart,Water', 'Wood,Light,Dark,Heart,Water,Fire',
        'Light,Dark,Heart,Water,Fire,Wood', 'Dark,Heart,Water,Fire,Wood,Light']


def plan_log(first, combos, moves, rows=ROWS, abort=None, sealed='[]'):
    lines = [f'[TOS] SEALED_COLS={sealed} (inferred from thorn overlay)']
    lines += [f'[TOS] BOARD_ROW{i}={r}' for i, r in enumerate(rows)]
    lines.append('[TOS] WORKERS=15 (beam sharded ~14/worker; --workers 1 for exact sequential)')
    if abort:
        lines.append(f'[TOS] SOLVE ms=5 engine=DoraSolver start=0,0 moves={moves} first={first} firstAttr=1 firstRunes=3 combos={combos} chains=0 weight=9')
        lines.append(f'[TOS] ABORT={abort} (no touch sent)')
        return '\n'.join(lines) + '\n'
    lines.append(f'[TOS] SOLVE ms=5 engine=DoraSolver start=0,0 moves={moves} first={first} firstAttr=1 firstRunes=3 combos={combos} chains=0 weight=9')
    lines.append('[TOS] PATH=' + ' '.join(f'{i % 2},0' for i in range(moves + 1)))
    lines.append('[TOS] DRY_RUN=1 (no touch sent)')
    return '\n'.join(lines) + '\n'


def write_session(folder, turns):
    """turns: (name, options text, exit code, plan log text or None). Writes actions.log the way spin.sh does."""
    log = []
    for name, options, code, text in turns:
        log.append(f'2026-12-09T10:00:00+08:00 | {name} | guarded spin {options} | {name}.log')
        log.append(f'2026-12-09T10:00:01+08:00 | {name} | guarded spin exit {code} | do not retry automatically')
        if text is not None:
            (folder / f'{name}.log').write_text(text, encoding='utf-8')
    (folder / 'actions.log').write_text('\n'.join(log) + '\n', encoding='utf-8')


class Boards(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.folder = Path(self.tmp.name)
        other = ['Fire,Fire,Wood,Light,Dark,Heart'] + ROWS[1:]
        write_session(self.folder, [
            ('a1', '--first-combos=7+ --dry', 1, plan_log(5, 6, 20, abort='first-combos first=5 required=>=7')),
            ('a2', '--first-combos=5+', 0, plan_log(5, 7, 24)),                       # played: the live row of the board
            ('a3', '--first-combos=6+ --beam=600 --max-path=90 --dry', 0, plan_log(6, 6, 30)),   # same board, a pin: the pins are not constraints
            ('b1', '--first-wave-have=d,l', 0, plan_log(2, 4, 20, rows=other)),
            ('c1', '--clear-all=f --first-combos=4+', 0, plan_log(4, 4, 18, rows=other)),
            ('d1', '--first-combos=6', 0, plan_log(6, 6, 26, rows=other)),             # exact count
            ('e1', '--start=0,0 --end=1,1', 0, plan_log(3, 3, 12, rows=other)),
            ('f1', '--dry', 1, '[TOS] ABORT=unknown-or-special 3,0:Water^\n'),         # refused special cell: no board
        ])
        self.boards, self.skipped = sb.collect([str(self.folder)])

    def tearDown(self):
        self.tmp.cleanup()

    def by_turn(self, name):
        return next(b for b in self.boards if name in b['turns'])

    def test_turns_on_one_board_with_the_same_constraints_are_one_board(self):
        a = self.by_turn('a1')
        self.assertEqual(a['turns'], ['a1', 'a2', 'a3'])        # floors and pins differ, the board and the constraints do not
        self.assertEqual(len(self.boards), 5)
        self.assertEqual(sum(self.skipped.values()), 1)         # f1: no plain board in the log

    def test_the_live_row_is_the_played_turn_with_a_valid_plan(self):
        live = self.by_turn('a1')['live']
        self.assertEqual((live['turn'], live['state'], live['first'], live['combos'], live['moves'], live['floor']), ('a2', 'played', 5, 7, 24, '5+'))
        self.assertEqual(live['floor_flag'], '--first-combos=5+')

    def test_a_refused_plan_has_no_live_numbers(self):
        only = [b for b in self.boards if b['turns'] == ['a1']]
        self.assertEqual(only, [])                               # a1 sits in the group of a2 (valid plans win)
        text = plan_log(5, 6, 20, abort='first-combos first=5 required=>=7')
        self.assertFalse(sb.live_record(type('T', (), dict(name='x', options=['--first-combos=7+']))(), None, 'dry-fail', text)['valid'])

    def test_wave_kinds(self):
        kinds = {b['turns'][0]: b['kind'] for b in self.boards}
        self.assertEqual(kinds, {'a1': 'plain', 'b1': 'colour shield', 'c1': 'clear-all', 'd1': 'exact count', 'e1': 'start/end'})

    def test_exact_floor_is_part_of_the_board_and_the_flags_keep_it(self):
        board = self.by_turn('d1')
        self.assertEqual(board['exact'], '--first-combos=6')
        self.assertEqual(sb.target_flags(board, 'total'), ['--first-combos=6', '--total-combos=max'])
        self.assertEqual(sb.target_flags(board, 'auto'), ['--first-combos=6', '--combo-policy=auto'])
        self.assertEqual(sb.target_flags(board, 'floor'), ['--first-combos=6'])

    def test_target_flags(self):
        board = self.by_turn('c1')
        self.assertEqual(sb.target_flags(board, 'floor'), ['--clear-all=f', '--first-combos=4+'])
        self.assertEqual(sb.target_flags(board, 'max'), ['--clear-all=f', '--first-combos=max'])
        self.assertEqual(sb.target_flags(board, 'total'), ['--clear-all=f', '--total-combos=max'])
        self.assertEqual(sb.target_flags(board, 'f7'), ['--clear-all=f', '--first-combos=7+'])
        self.assertEqual(sb.target_flags(board, 'auto'), ['--clear-all=f', '--combo-policy=auto'])

    def test_board_file_marks_sealed_columns(self):
        board = dict(self.boards[0], sealed=[0, 5])
        first = sb.board_text(board).splitlines()[0].split()
        self.assertEqual(first, ['w*', 'f', 'g', 'l', 'd', 'h*'])

    def test_solver_command_has_a_fixed_work_budget_and_no_clock(self):
        cmd = sb.solver_command('b.txt', ['--clear-all=f'], 23)
        for part in ('--dry', '--raw-board-log', '--work-log', '--search-ms=0', f'--search-states={sb.STATES}', f'--workers={sb.WORKERS}', '--max-moves=23', '--clear-all=f'):
            self.assertIn(part, cmd)

    def test_route_limits_are_the_two_profiles_at_the_default_move_time(self):
        self.assertEqual(sb.move_limits(), {'fast-hold': route_limit.max_moves(None, tp.FAST_HOLD), 'conservative': route_limit.max_moves(None, tp.CONSERVATIVE)})
        self.assertEqual(sb.move_limits(), {'fast-hold': 120, 'conservative': 23})
        self.assertGreater(sb.move_limits(7000)['fast-hold'], 120)       # move time 5 s + 2 s from the leader


class Round2(unittest.TestCase):
    """Review 70 round 1: the benchmark runs the tool as it runs live; the arena template no longer caps the route at 16."""

    def test_autocap_is_the_policy_with_the_real_wall_cap(self):
        board = dict(constraints=['--clear-all=f'], exact='', live=dict(floor=''))
        self.assertEqual(sb.target_flags(board, 'autocap'), sb.target_flags(board, 'auto'))
        self.assertIn('autocap', sb.TARGETS)
        self.assertEqual(sb.CAP_MS, 8000)                                  # = autospin.js DEFAULT_SEARCH_MS
        self.assertIn('--search-ms=8000', sb.solver_command('b.txt', [], 120, 15, sb.STATES, 8000))
        self.assertIn('--search-ms=0', sb.solver_command('b.txt', [], 120))   # every other target: no cap, repeatable

    def test_autocap_has_its_own_report_table(self):
        row = dict(board='s:a', kind='plain', target='autocap', limit='fast-hold', status='found', first=5, combos=8, moves=24, states=900000,
                   ms=5, seconds=7.0, path=[(0, 0)], problems=[], reason='')
        boards = [dict(id='s:a', kind='plain', session='s', turns=['a'], live=dict(first=5, combos=7, moves=24, floor='5+', state='played', valid=True))]
        text = sb.report(boards, [row], [], {}, sb.move_limits())
        self.assertIn('8 s wall cap and 15 workers', text)
        # Work order 134: the bench runs `autocap` with the split of the live tools, which is the constant of phone/parallel.js.
        split = re.search(r'^const DEFAULT_SPLIT = (\d+);$', (HERE.parents[3] / 'phone' / 'parallel.js').read_text(encoding='utf-8'), re.M)
        self.assertEqual(int(split[1]), sb.LIVE_SPLIT)

    def test_the_arena_template_does_not_cap_the_route(self):
        data = json.loads((stage_plan.PLANS / 'arena.json').read_text(encoding='utf-8-sig'))
        self.assertNotIn('max-path', data['defaults'])                    # 16 cells made the policy and the old default play 2 to 5 combos
        self.assertEqual(data['defaults'], {'beam': '800'})
        stage_plan.load(stage_plan.PLANS / 'arena.json')                  # still a valid plan
        wave = data['waves'][0]
        flags = [f'--{k}={v}' for k, v in (data['defaults'] | wave['solver']).items()]
        self.assertEqual(turn.policy_flags(flags, True), ['--combo-policy=auto'])


class Parser(unittest.TestCase):
    def test_found(self):
        text = plan_log(7, 8, 30) + '[TOS] SEARCH_WORK states=4242 of 4000000\n'
        r = sb.parse_run(text.replace('[TOS] DRY_RUN', '[TOS] DRY_RUN'))
        self.assertEqual((r['status'], r['first'], r['combos'], r['moves'], r['states']), ('found', 7, 8, 30, 4242))
        self.assertEqual(len(r['path']), 31)

    def test_not_found_and_abort(self):
        r = sb.parse_run(plan_log(3, 4, 20, abort='first-combos first=3 required=>=7'))
        self.assertEqual((r['status'], r['first']), ('not-found', 3))
        r = sb.parse_run('[TOS] ERROR=board file needs 5 rows\n')
        self.assertEqual(r['status'], 'abort')
        r = sb.parse_run('[TOS] NOT_FOUND by count: five runes of every colour cannot make 7 combos\n[TOS] DRY_RUN=1 (no touch sent)\n')
        self.assertEqual(r['status'], 'not-found')

    def test_policy_lines_are_kept(self):
        text = plan_log(5, 5, 10) + '[TOS] POLICY chosen step 1 of 3 target=first-combos=5+ first=5 combos=5 moves=10 work=1 of 4000000 states\n'
        self.assertEqual(len(sb.parse_run(text)['policy']), 1)


class Report(unittest.TestCase):
    def rows(self):
        def row(board, kind, target, limit, first, combos, moves, status='found', states=1000):
            return dict(board=board, kind=kind, target=target, limit=limit, status=status, first=first, combos=combos, moves=moves, states=states,
                        ms=5, seconds=0.5, path=[(0, 0)], problems=[], reason='')
        out = []
        for limit, f, t in (('fast-hold', 8, 9), ('conservative', 5, 6)):
            out += [row('s:a', 'plain', 'floor', limit, 5, 7, 24), row('s:a', 'plain', 'f7', limit, f, t, 30, 'found' if f >= 7 else 'not-found'),
                    row('s:a', 'plain', 'total', limit, 4, t, 28), row('s:a', 'plain', 'max', limit, 4, 6, 20, states=0)]
        return out

    def test_report_has_every_table_and_the_counts(self):
        boards = [dict(id='s:a', kind='plain', session='s', turns=['a'], live=dict(first=5, combos=7, moves=24, floor='5+', state='played'))]
        text = sb.report(boards, self.rows(), [], dict(x=1), sb.move_limits())
        for head in ('### 1.', '### 2.', '### 3.', '### 4.', '### 5.', 'fast-hold 120', 'conservative 23'):
            self.assertIn(head, text)
        self.assertIn('1 of 1', text)                                    # first 7+ reachable under fast-hold
        self.assertIn('| plain | 1 | conservative | 1 of 1 | 0 of 1 |', text)  # 5+ yes, 7+ no with 23 cells
        self.assertIn('s:a', text.split('### 5.')[1])                    # a higher floor exists than the live one


class Pins(unittest.TestCase):
    """spin.sh and turn.py add the policy only when nothing pins the search."""

    def test_spin_sh_patterns(self):
        self.assertIn("--total-combos) pattern=", SPIN)
        self.assertIn("--combo-policy) pattern='^(auto|off)$'", SPIN)
        # the policy line is conditional on every pin
        m = re.search(r'if \[\[ !(.*?)\]\]; then\n  options\+=\("--combo-policy=auto"\)', SPIN, re.S)
        self.assertIsNotNone(m)
        for pin in ('--combo-policy', '--first-combos', '--first-attr-combos', '--first-runes', '--total-combos', '--beam', '--max-path'):
            self.assertIn('seen[' + pin + ']', m[1])
        self.assertIn('POLICY ', SPIN.split('grep -E')[1].split('\n')[0])   # spin.sh prints the POLICY lines

    def test_turn_policy_flags(self):
        self.assertEqual(turn.policy_flags([], False), ['--combo-policy=auto'])
        self.assertEqual(turn.policy_flags(['--first-wave-have=w,f'], False), ['--combo-policy=auto'])
        for pin in ('--first-combos=5+', '--first-attr-combos=3', '--first-runes=6+', '--total-combos=max', '--combo-policy=off'):
            self.assertEqual(turn.policy_flags([pin], False), [], pin)
        self.assertEqual(turn.policy_flags(['--beam=600'], False), [])        # typed beam / max-path pin
        self.assertEqual(turn.policy_flags(['--max-path=16'], False), [])
        self.assertEqual(turn.policy_flags(['--beam=800', '--max-path=16'], True), ['--combo-policy=auto'])   # a plan's first search: the policy still runs
        self.assertEqual(turn.policy_flags([], True, 6), ['--combo-policy=auto', '--min-total-combos=6'])     # the plan floor goes along
        self.assertEqual(turn.policy_flags(['--first-combos=5+'], True, 6), [])                                # but not into a pinned search

    def test_turn_solver_flags_carry_the_policy_after_the_limit(self):
        self.assertEqual(turn.solver_flags([], 120, 120, True, {}), ['--max-moves=120', '--ladder', '--combo-policy=auto'])
        self.assertEqual(turn.solver_flags(['--first-combos=5+'], 23, 23, False, {}), ['--first-combos=5+', '--max-moves=23'])

    def test_a_plan_wave_without_a_target_gets_the_policy_and_its_floor(self):
        data = json.loads((stage_plan.PLANS / 'momoyama.json').read_text(encoding='utf-8-sig'))
        wave = next(w for w in data['waves'] if w['mode'] == 'ordinary')
        self.assertEqual(data['defaults']['first-combos'], '5+')   # the shipped plan has an explicit floor: it pins, nothing changes for it
        del data['defaults']['first-combos']                        # a copy without a target (the arena template): the policy applies
        with tempfile.TemporaryDirectory() as tmp:
            plan = Path(tmp) / 'plan.json'
            wave['min_total_combos'] = 6
            plan.write_text(json.dumps(data), encoding='utf-8')
            a = turn.options([tmp, '--plan', str(plan), '--wave', str(wave['wave']), '--wave-ref', str(HERE / 'fixtures/turn-plain.png')])
            self.assertTrue(a.ladder)
            self.assertEqual(a.min_total_combos, 6)
            self.assertEqual(turn.policy_flags(a.flags, a.ladder, a.min_total_combos)[:2], ['--combo-policy=auto', '--min-total-combos=6'])

    def test_the_plan_floor_is_not_lowered_and_the_message_names_the_policy_step(self):
        text = plan_log(5, 5, 10).replace('[TOS] DRY_RUN=1 (no touch sent)', '') + \
            '[TOS] POLICY chosen step 2 of 3 target=first-combos=5+ first=5 combos=5 moves=10 work=1 of 4000000 states\n[TOS] DRY_RUN=1 (no touch sent)\n'
        rows = ['Water,Fire,Wood,Light,Dark,Heart'] * 5
        text = text.replace('\n'.join(f'[TOS] BOARD_ROW{i}={r}' for i, r in enumerate(ROWS)), '\n'.join(f'[TOS] BOARD_ROW{i}={r}' for i, r in enumerate(rows)))
        with self.assertRaises(turn.Stop) as stop:
            turn.parse_plan(0, text, 6)
        self.assertRegex(str(stop.exception), r'^total_combos_below_minimum:5<6 \(policy: chosen step 2 of 3 ')
        path, labels = turn.parse_plan(0, text, 5)                      # POLICY lines are not a refusal
        self.assertEqual(len(path), 11)

    def test_policy_lines_use_no_refusal_word(self):
        js = (HERE.parents[3] / 'phone/autospin.js').read_text(encoding='utf-8')
        for line in re.findall(r"realLog\(`(\[TOS\] POLICY[^`]*)`", js):
            self.assertIsNone(re.search(r'ABORT|MISS|WARNING|INFEASIBLE|SETTLE_|did not settle|UNKNOWN_CELLS', re.sub(r'\$\{[^}]*\}', '', line), re.I), line)


class Docs(unittest.TestCase):
    def test_help_topics_and_texts(self):
        self.assertIn('bench', helptext.topics())
        text = helptext.text('bench')
        for word in ('--targets', '4 000 000', 'work clock', 'BOARD_ROW', 'lower'):
            self.assertIn(word, text)
        spin = helptext.text('spin')
        for word in ('COMBO POLICY', '--combo-policy', '--total-combos', 'POLICY step', 'never plays below a floor'):
            self.assertIn(word, spin)
        self.assertIn('COMBO POLICY', helptext.text('turn'))

    def test_the_policy_doc_exists_and_holds_the_table(self):
        doc = (HERE.parents[3] / 'docs/game/combo-policy.md').read_text(encoding='utf-8')
        for word in ('plain', 'colour shield', 'clear-all', 'start/end', 'puzzle', 'exact count', 'does not show', 'skyfall'):
            self.assertIn(word, doc)


if __name__ == '__main__':
    unittest.main()
