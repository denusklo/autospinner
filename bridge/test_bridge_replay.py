"""Work orders 120 and 122: recorded sends through the HTTP interface, as the app would send them. Needs the run folders of the main folder (skipped without them). No device, no adb.
The whole table is `python bridge/replay_client.py` (about 370 sends)."""
import os
from pathlib import Path
import sys
import tempfile
import unittest
from unittest.mock import patch

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))
import clock as clocks  # noqa: E402
import gate_area  # noqa: E402
import replay_client  # noqa: E402
import replay_session  # noqa: E402
import test_gate_area as area  # noqa: E402
import turn as turn_tools  # noqa: E402

replay_session.use_main_folder_data()
SHOTS = replay_session.data_root()
HAVE = all((SHOTS / name).is_dir() for name in ('sat-1212/b3', 'yz-1217', 'arena-1216/b4', 'arena-1217/b5'))
another = replay_client.another


@unittest.skipUnless(HAVE, 'the recordings of the main folder are not on this machine')
class Recorded(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        import known_states
        review = Path(os.environ.get('TOS_REVIEW') or SHOTS.parent / 'datasets' / 'review')
        cls.before, known_states.REVIEW = known_states.REVIEW, review
        cls.tmp = tempfile.TemporaryDirectory()
        cls.clock = clocks.Hand()   # the service and the app: it stands still until a test moves it
        cls.service = replay_client.Service(Path(cls.tmp.name), clock=cls.clock, speeds=dict(full=(('--search-ms=0', f'--search-states={replay_session.WORK_STATES}'), None)))
        cls.cases = {c[0]: c for c in replay_client.cases()}

    @classmethod
    def tearDownClass(cls):
        import known_states
        cls.service.__exit__()
        cls.tmp.cleanup()
        known_states.REVIEW = cls.before

    def setUp(self):
        self.app = self.service.app()
        self.addCleanup(self.app.http.close)

    def few(self):
        """A small search: these tests are about the wave, not about the plan."""
        self.enterContext(patch.dict(self.service.bridge.speeds, full=(('--search-ms=0', '--search-states=20000'), None)))

    def one(self, name):
        return replay_client.one(self.app, *self.cases[name], bridge=self.service.bridge)

    def test_the_path_and_the_gate_of_recorded_sends(self):
        for name in ('arena-1209/t2', 'relic-run/w3c', 'yz-1217/w1f'):   # the last one: glass shields and other marks, the saved answers of the user are needed
            with self.subTest(name):
                row = self.one(name)
                self.assertEqual((row['plan'], row['confirm'], row['cells'], row['from_zero']), ('equal', 'pass', 0, True), row)

    def test_the_same_answers_with_the_cuts_of_order_122(self):
        """The readings beside the search, one reading for the same pixels, and the answer for the planning frame used again: against the plain sequence, on recorded sends (time stamps, differences)."""
        self.few()
        seam = self.service.bridge.seam
        for name in ('arena-1209/t2', 'yz-1217/w1f', 'gods-night/b/m110'):   # the last one: glowing brackets, two captures are never equal
            with self.subTest(name):
                self.app = self.service.app(pack=True)
                self.addCleanup(self.app.http.close)
                cut = self.one(name)
                self.app = self.service.app()
                self.addCleanup(self.app.http.close)
                with patch.object(seam, '_beside', lambda _frame: None), patch.object(type(seam.memory), '_ask', lambda _memory, _key, call: call()[0]), patch.object(gate_area, 'same', lambda *_: False):
                    plain = self.one(name)
                keep = lambda row: {k: v for k, v in row.items() if k not in ('ms', 'gate_ms', 'age', 'wire', 'same_pixels')}   # noqa: E731
                self.assertEqual(keep(cut), keep(plain))
                self.assertIs(plain.get('same_pixels') or False, False)
                self.assertTrue(cut['from_zero'])

    def test_the_gate_reads_nothing_outside_its_table_on_recorded_frames(self):
        """Review 122: the proof of test_gate_area.py with what a fixture cannot have: the letters and the route of the real plan, the saved answers of the user, the preflight and the whole veto."""
        self.few()
        for name in ('arena-1209/t2', 'relic-run/w3c', 'yz-1217/w1f', 'gods-night/b/m110'):   # plain, and boards with marks
            with self.subTest(name):
                _, folder, turn = self.cases[name]
                raw = (folder / turn.ref).read_bytes()
                self.app.start(**replay_client.fields_of(turn)[0])
                if replay_client.arena(raw):
                    self.app.read(another(raw))
                self.assertIn('plan', self.app.plan(raw))
                plan = self.service.bridge.session.plan
                with patch.object(type(self.service.bridge.seam.memory), '_ask', lambda _memory, _key, call: call()[0]):   # each reader runs each time
                    count, first = area.differences(Path(self.tmp.name), plan['frame'], [turn_tools.NAMES[c] for c in ''.join(plan['rows'])], plan['path'])
                self.assertGreater(count, 300)
                self.assertIsNone(first)

    def test_the_rules_of_a_wave_by_session_rules_give_the_path_of_the_session_start(self):
        """Work order 154: recorded sends with typed flags that are choices of the app. The flags come with `session/start` (the way of before), or with `session/rules` after a plain
        start: the same board, the same path, and the solver got the same rules. The whole table is `python bridge/replay_client.py --rules`."""
        for name in ('arena-1209/t2', 'yz-1217/w1f'):   # a combo target in the arena (the read step comes after the rules); a shield rule on a board with glass shields
            with self.subTest(name):
                self.assertIsNotNone(replay_client.rules_of(self.cases[name][2]), name)
                row, = replay_client.by_rules(self.app, [self.cases[name]])
                self.assertEqual((row['start']['code'], row['same'], row['rules']['said']), ('plan', True, row['flags']), row)
        self.assertEqual(replay_client.rules_of(self.cases['relic-run/w3c'][2]), (dict(flags={'--first-combos': 'max'}), {'--first-combos': 'max'}))   # a choice since work order 158
        self.assertIsNone(replay_client.rules_of(self.cases['relic-run/w5go'][2]))   # `--beam` is no choice of the app: not in this table

    def test_the_set_of_the_panel_gives_the_path_of_the_typed_command(self):
        """Work order 158: two recorded commands with rows that the list did not have before (combos that are not Heart; the move time, in the arena). The typed options with
        `session/start`, and the set of the panel with `session/rules` after a plain start: the same path, and the solver got the same options. The whole table: `python bridge/options.py --by-rules`."""
        import options
        self.few()
        typed = {'story-1217/k8': ['--first-attr-combos=5+'], 'arena-1215/b8/w4a': ['--move-time-ms=1500', '--clear-all=g', '--combo-policy=auto']}
        todo = [(name.rpartition('/')[0], name.rpartition('/')[2], options_, SHOTS / f'{name}.ref.raw') for name, options_ in typed.items()]
        if not all(path.is_file() for *_, path in todo):
            self.skipTest('the recordings of these two commands are not on this machine')
        rows = options.by_rules(self.service, self.app, todo)
        self.assertEqual([(r['name'], r['start']['code'], r['verdict'], r['solver'], r['rules']['line']) for r in rows],
                         [('story-1217/k8', 'plan', 'same path', True, 'first 5+ non-Heart'), ('arena-1215/b8/w4a', 'plan', 'same path', True, 'every: \u6728 \u00b7 time 1.5 s')], rows)
        self.assertEqual(rows[1]['rules']['got']['--max-moves'], '32')   # the move time of 1.5 s

    def test_the_live_frame_of_another_send(self):
        _, folder, turn = self.cases['arena-1209/t2']
        _, _, other = self.cases['arena-1209/t3']
        self.app.start(flags={'--first-combos': '5+'})
        self.app.read(another((folder / turn.ref).read_bytes()))
        plan = self.app.plan((folder / turn.ref).read_bytes())['plan']
        self.assertEqual(self.app.confirm(plan, lambda: (folder / other.gate['id']).read_bytes())['refused']['code'], 'board_changed')

    def test_the_result_after_a_kill(self):
        """sat-1212 b3 w1m1 killed wave 1: the picture after it shows the next enemy. The OCR of the service is the real one."""
        self.few()
        _, folder, turn = self.cases['sat-1212/b3/w1m1']
        self.app.start()
        self.app.read(another((folder / turn.ref).read_bytes()))
        answer = self.move(folder, turn)
        self.assertEqual((answer['wave'], answer['settled'], answer['screen'], answer['battle_over']), ('changed', True, 'battle', False), answer)
        self.assertIsNotNone(answer['team_hp'])
        self.assertEqual(self.app.plan(another((folder / 'w1m1.png').read_bytes(), 2))['refused']['code'], 'wave_step')

    def move(self, folder, turn):
        """Plan, confirm and result of a recorded send: the answer for the frame about 9 s after it."""
        plan = self.app.plan((folder / turn.ref).read_bytes())
        self.assertIn('plan', plan, plan)
        self.assertTrue(self.app.confirm(plan['plan'], lambda: (folder / turn.gate['id']).read_bytes())['go'])
        after = (folder / f'{turn.name}.png').read_bytes()
        self.assertFalse(self.app.result(plan['plan'], after)['settled'])
        self.clock.forward(40)   # the animation of a result screen never settles: the service then decides after 30 s
        return self.app.result(plan['plan'], another(after))

    def test_the_arena_days_ask_for_a_read_where_spin_sh_asks(self):
        """A first wave, a wave change without and with a read, and a new battle, on two recorded days. Nothing in the session says that it is the arena. The text reader is the real one."""
        self.few()
        for battle, one, two, last, following in (('arena-1216/b3', 'w2', 'w3', 'w5', ('arena-1216/b4', 'w2')), ('arena-1217/b5', 'w2', 'w3', None, None)):
            with self.subTest(battle):
                folder = replay_session.resolve(battle)
                turns = {t.name: t for t in replay_session.parse_actions(folder)}
                shot = lambda name, mark=0: another((folder / turns[name].ref).read_bytes(), mark) if mark else (folder / turns[name].ref).read_bytes()   # noqa: B023, E731
                code = lambda answer: (answer.get('refused') or {}).get('code', 'plan')   # noqa: E731
                self.app.start()
                self.assertEqual(code(self.app.plan(shot(one, 2))), 'read_defender')   # the first wave
                self.assertEqual(self.app.read(shot(one, 1))['read']['defender'], 'unlisted')
                answer = self.move(folder, turns[one])
                self.assertEqual((answer['wave'], answer['read_defender']), ('changed', True), answer)
                self.assertEqual(code(self.app.plan(shot(two, 2))), 'wave_step')
                self.app.post('session/wave', dict(step='next'))   # without a read
                self.assertEqual(code(self.app.plan(shot(two, 3))), 'read_defender')
                self.app.read(shot(two, 1))   # with it
                self.assertIn(code(self.app.plan(shot(two))), ('plan', 'shape_outline'))   # the gate of the wave is open; b5 w3 of the second day has a shape
                if last:
                    self.app.read(shot(last, 1), step='next')
                    answer = self.move(folder, turns[last])
                    self.assertEqual((answer['battle_over'], answer['read_defender']), (True, True), answer)
                    folder = replay_session.resolve(following[0])
                    turns = {t.name: t for t in replay_session.parse_actions(folder)}
                    self.assertEqual(code(self.app.plan(shot(following[1], 2))), 'read_defender')   # the first wave of the next battle
                    self.app.read(shot(following[1], 1), step='next')
                    self.assertEqual(code(self.app.plan(shot(following[1]))), 'plan')


if __name__ == '__main__':
    unittest.main()
