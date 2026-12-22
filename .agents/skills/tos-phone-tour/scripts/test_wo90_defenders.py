"""Work order 90, item 3: the arena defender list (plans/arena/defenders.json), its validator and what the tools print from it. No device."""
import contextlib
import copy
import io
import json
import re
import tempfile
import functools
import unittest
from pathlib import Path

import cv2

import defender
import defender_list as dl
import drag
import ocr_cache
import screen
import status
import team_profile

ocr_cache.install()
HERE = Path(__file__).resolve().parent
OUTLINE = HERE / 'fixtures' / 'wo90' / 'outline'


def without_shape_grey_b(test):
    """Work order 114: the greyed STRICT shape plate (木法沙) has a template now (shape_grey_b). The tests that pin the path of an UNKNOWN icon with a name read the same frames with
    that template taken out (defender_eval.without): the path is still there for another icon that no template names."""
    @functools.wraps(test)
    def run(*args, **kwargs):
        import defender_eval
        with defender_eval.without({'shape_grey_b'}):
            return test(*args, **kwargs)
    return run


def frame(name):
    return cv2.imread(str(OUTLINE / f'{name}.png'))


class ListFile(unittest.TestCase):
    def test_the_shipped_list_is_valid_and_its_schema_file_is_the_schema(self):
        data = dl.load()
        self.assertEqual(data['team'], '1-28')
        schema = json.loads(dl.SCHEMA_FILE.read_bytes())
        schema.pop('$schema')
        self.assertEqual(schema, dl.SCHEMA)
        self.assertGreaterEqual(len(data['entries']), 15)

    def test_the_entries_the_order_names_are_in_it(self):
        data = dl.load()
        for name, key in [('琳叩斯', 'shock-first-no'), ('米基利', 'shock-first-no'), ('洛基', 'shape-loose'), ('木法沙', 'shape-strict'), ('黑嘉嘉', 'disguise-runes'),
                          ('月讀', 'tsukuyomi'), ('鐵拐李', 'combo-side-mark'), ('毛倡妓', 'move-time-light'), ('巴風特', 'combo-shield-8')]:
            self.assertEqual(dl.lookup(name, data)['key'], key, name)
        self.assertEqual(dl.entry(data, 'n-rune-shield')['move']['flags'], ['--clear-all=X'])
        self.assertEqual(dl.entry(data, 'shock-first-no')['move']['flags'], ['--dissolve-later=C,R', '--first-wave-no=X'])

    def test_the_disguise_defender_is_a_stop_that_names_the_only_fix_and_its_cost(self):
        e = dl.lookup('黑嘉嘉')
        self.assertTrue(dl.stops(e))
        text = ' '.join(e['move']['instruction'].split())
        self.assertIn('絕色幻陣', text)
        self.assertIn('50 戰力點', text)

    def test_unproven_facts_are_not_written_as_proven(self):
        data = dl.load()
        # the profile says: fixed-combo, start-end and sticky were never tested alone (greyed_only), 五屬盾 was proven NOT
        for key, status_ in [('fixed-combo-shield', 'greyed_only'), ('start-end', 'greyed_only'), ('sticky', 'greyed_only'), ('n-colour-shield', None)]:
            e = dl.entry(data, key)
            states = {ig['profile_key']: ig['status'] for ig in e['ignores']}
            if status_:
                self.assertEqual(set(states.values()), {status_}, key)
        e = dl.entry(data, 'n-colour-shield')
        self.assertEqual({ig['profile_key']: ig['status'] for ig in e['ignores']}, {'n-colour-shield-4': 'proven', 'n-colour-shield-5': 'proven_not'})
        self.assertEqual(dl.entry(data, 'weathering')['move']['status'], 'text only')

    def test_every_phone_proven_move_names_its_evidence(self):
        for e in dl.load()['entries']:
            if e['move']['status'] == 'phone-proven':
                self.assertTrue(e['move']['evidence'], e['key'])


class Validator(unittest.TestCase):
    def check(self, change, text):
        data = copy.deepcopy(dl.load())
        change(data)
        with tempfile.TemporaryDirectory() as tmp:
            path = Path(tmp) / 'defenders.json'
            path.write_text(json.dumps(data, ensure_ascii=False), encoding='utf-8')
            with self.assertRaisesRegex(ValueError, text):
                dl.load(path)

    def test_an_ignore_the_profile_has_in_another_list_is_refused(self):
        def change(d):
            dl.entry(d, 'n-colour-shield')['ignores'][1]['status'] = 'proven'   # the profile has 五屬盾 as proven_not
        self.check(change, 'proven_not in the profile')

    def test_an_ignore_the_profile_does_not_have_is_refused(self):
        def change(d):
            dl.entry(d, 'sticky')['ignores'][0]['profile_key'] = 'no-such-ignore'
        self.check(change, 'has no ignore')

    def test_phone_proven_without_evidence_is_refused(self):
        def change(d):
            dl.entry(d, 'clear-all-shield')['move']['evidence'] = []
        self.check(change, 'phone-proven needs evidence')

    def test_a_flag_that_is_no_solver_flag_is_refused(self):
        def change(d):
            dl.entry(d, 'clear-all-shield')['move']['flags'] = ['--cast-everything=1']
        self.check(change, 'not a solver flag')

    def test_a_value_that_does_not_fit_the_flag_is_refused(self):
        def change(d):
            dl.entry(d, 'clear-all-shield')['move']['flags'] = ['--clear-all=Z']
        self.check(change, 'does not fit')

    def test_a_stop_needs_its_reason_and_a_name_cannot_belong_to_two_entries(self):
        def change(d):
            dl.entry(d, 'disguise-runes')['hand_off'] = []
        self.check(change, 'needs a hand_off')

        def change2(d):
            dl.entry(d, 'sticky')['names'].append('黑嘉嘉')
        self.check(change2, 'belongs to')

    def test_a_shape_rule_without_the_shape_ignore_is_refused(self):
        def change(d):
            dl.entry(d, 'shape-loose')['ignores'] = []
        self.check(change, 'needs the ignore entry shape-shield')

    def test_a_proven_ignore_without_a_battle_in_the_evidence_is_refused(self):
        def change(d):
            dl.entry(d, 'shape-loose')['ignores'][0]['evidence'] = ['it was seen']
        self.check(change, 'proven ignore needs evidence')


class Lookup(unittest.TestCase):
    def test_names_ignore_spaces_and_dots(self):
        self.assertEqual(dl.lookup('罪愆篡改‧洛基')['key'], 'shape-loose')
        self.assertEqual(dl.lookup('罪愆篡改 ‧ 洛基')['key'], 'shape-loose')
        self.assertEqual(dl.lookup('SHAPE-STRICT')['key'], 'shape-strict')

    def test_a_part_of_a_name_that_fits_two_entries_is_an_error(self):
        with self.assertRaisesRegex(dl.ListError, 'fits several'):
            dl.lookup('符石')

    def test_an_unknown_name_is_none_and_next_lines_refuses_it(self):
        self.assertIsNone(dl.lookup('潔琪'))
        with self.assertRaisesRegex(dl.ListError, 'no entry of that name'):
            dl.next_lines('none', '潔琪')

    def test_unlisted_is_an_answer_and_prints_no_read_defender(self):
        lines, entry, ask = dl.next_lines('unknown', 'unlisted')
        self.assertIsNone(entry)
        self.assertFalse(ask)
        self.assertFalse(any(l.startswith(dl.READ) for l in lines))


class IconPointers(unittest.TestCase):
    def test_the_icon_labels_of_the_recorded_waves(self):
        self.assertEqual({e['key'] for e in dl.by_icon('puzzle+combo_floor:6@side')}, {'shape-loose', 'shape-strict', 'combo-side-mark'})
        self.assertEqual({e['key'] for e in dl.by_icon('clear_all:l')}, {'clear-all-shield'})
        self.assertEqual({e['key'] for e in dl.by_icon('accumulate:g')}, {'n-rune-shield'})
        self.assertEqual({e['key'] for e in dl.by_icon('first_no:d')}, {'first-no-colour'})
        self.assertEqual({e['key'] for e in dl.by_icon('five_colour')}, {'n-colour-shield'})
        self.assertEqual({e['key'] for e in dl.by_icon('sticky')}, {'sticky'})

    def test_an_unknown_icon_or_no_icon_prints_read_defender_and_asks(self):
        for label in ('unknown', 'none', None, 'time_cut'):
            lines, entry, ask = dl.next_lines(label)
            self.assertTrue(ask, label)
            self.assertTrue(lines[0].startswith(dl.READ), label)
            self.assertIn('--defender', lines[0])

    def test_a_name_decides_over_the_icon(self):
        lines, entry, ask = dl.next_lines('light_cross', '毛倡妓')   # the gold cross is a stop that names both rules; the name says move time
        self.assertEqual(entry['key'], 'move-time-light')
        self.assertFalse(ask)
        self.assertTrue(any('NOT a clear-all shield' in l for l in lines))
        lines, entry, ask = dl.next_lines('first_no:d', '月讀')   # a defender entry named while the icon points to a RULE entry (work order 114: 毛倡妓 is a rule entry now)
        self.assertEqual(entry['key'], 'tsukuyomi')
        self.assertTrue(any(l.startswith('  NOTE the icon points to first-no-colour') for l in lines))

    def test_the_entry_prints_the_flags_text_ignores_and_lessons(self):
        text = '\n'.join(dl.lines(dl.lookup('米基利')))
        for part in ('--dissolve-later=C,R', '--first-wave-no=X', 'cascade', 'TEXT (frame)', 'LESSON'):
            self.assertIn(part, text)


class RecordedFrames(unittest.TestCase):
    """The six recorded outline waves: what the icon reader says and what the list prints."""

    def test_洛基_reads_as_the_greyed_shape_plate_with_the_side_mark(self):
        for name in ('b3w2', 'b4w2'):
            r = defender.read(frame(name))
            self.assertEqual((r.label, r.ignored), ('puzzle+combo_floor:6@side', ('puzzle:proven',)), name)
            keys = {e['key'] for e in dl.by_icon(r.label)}
            self.assertIn('shape-loose', keys)
            self.assertIn('combo-side-mark', keys)

    @without_shape_grey_b
    def test_木法沙_icon_is_unknown_so_the_tool_asks_and_the_name_answers(self):
        for name in ('b6w1', 'b7w1', 'b8w1', 'b9w1'):
            r = defender.read(frame(name))
            self.assertEqual(r.kind, 'unknown', name)
            lines, _, ask = dl.next_lines(r.label)
            self.assertTrue(ask and lines[0].startswith(dl.READ), name)
            lines, entry, ask = dl.next_lines(r.label, '木法沙')
            self.assertEqual((entry['key'], ask, entry['shape_variant']), ('shape-strict', False, 'strict'), name)

    def test_status_prints_the_list_above_the_status_line_and_the_status_line_stays_last(self):
        out = io.StringIO()
        with contextlib.redirect_stdout(out):
            code = status.main([str(OUTLINE / 'b3w2.png'), '--arena'])
        lines = out.getvalue().splitlines()
        self.assertEqual(code, 0)
        self.assertTrue(lines[-1].startswith('STATUS '), lines[-1])
        self.assertEqual(sum(l.startswith('STATUS ') for l in lines), 1)
        self.assertTrue(any(l.startswith('DEFENDER_LIST shape-loose') for l in lines))
        self.assertTrue(any(l.startswith('DEFENDER_LIST combo-side-mark') for l in lines))

    @without_shape_grey_b
    def test_status_with_an_unknown_icon_prints_read_defender(self):
        out = io.StringIO()
        with contextlib.redirect_stdout(out):
            status.main([str(OUTLINE / 'b6w1.png'), '--arena'])
        lines = out.getvalue().splitlines()
        self.assertTrue(lines[0].startswith('READ_DEFENDER'), lines[0])
        self.assertIn('defender=unknown', lines[-1])

    def test_status_with_the_name_prints_the_entry_and_a_wrong_name_is_refused(self):
        out = io.StringIO()
        with contextlib.redirect_stdout(out):
            code = status.main([str(OUTLINE / 'b6w1.png'), '--defender', '木法沙'])
        self.assertEqual(code, 0)
        self.assertTrue(out.getvalue().startswith('DEFENDER_LIST shape-strict'))
        err = io.StringIO()
        with contextlib.redirect_stderr(err), contextlib.redirect_stdout(io.StringIO()):
            self.assertEqual(status.main([str(OUTLINE / 'b6w1.png'), '--defender', '潔琪']), 2)
        self.assertIn('no entry of that name', err.getvalue())


class MaoIcon(unittest.TestCase):
    """Commander, 2026-12-16: 毛倡妓 (a move-time cut) is printed as defender=clear_all:l. Recorded frames of battles 6 and 10 wave 2."""

    def panel(self, name):
        import numpy as np
        out = np.full((1170, 540, 3), 45, np.uint8)
        out[100:470] = cv2.imread(str(HERE / 'fixtures' / 'wo90' / 'defender' / f'{name}.png'))
        return out

    def test_the_gold_cross_of_the_move_time_defender_is_a_stop_not_a_clear_all_shield(self):
        """Work order 114 (was: the known misreading, pinned as clear_all:l). The icon is the gold Light cross and no picture feature separates it from the real 全消光盾 (see the report of work
        orders 90 and 114): the reader says `light_cross`, a stop with no flag, so a tool never plans --clear-all=l on 毛倡妓. The dialog text names the rule (defender_list.read_dialog)."""
        for name in ('mao-b6w2', 'mao-b10w2'):
            r = defender.read(self.panel(name))
            self.assertEqual((r.label, r.stop, r.flags), ('light_cross', True, ()), name)
            self.assertIn('毛倡妓', r.why)

    def test_the_list_gives_the_right_rule_for_the_name_and_both_rules_for_the_icon_alone(self):
        label = defender.read(self.panel('mao-b6w2')).label
        lines, entry, ask = dl.next_lines(label, '毛倡妓')
        self.assertEqual((entry['key'], entry['move']['flags'], ask), ('move-time-light', ['--first-wave-no=l'], False))
        self.assertTrue(any('NOT a clear-all shield' in l for l in lines))
        alone, entry, ask = dl.next_lines(label)   # the icon alone points to BOTH rules: the text of the wave decides
        self.assertFalse(ask)
        text = '\n'.join(alone)
        self.assertIn('DEFENDER_LIST clear-all-shield', text)
        self.assertIn('DEFENDER_LIST move-time-light', text)
        self.assertIn('毛倡妓 shows the SAME gold cross and is NOT a clear-all shield', text)

    def test_a_real_clear_all_light_wave_of_the_same_towers_reads_as_the_same_stop(self):
        """The same cross on 莎塔如帕 (全消光盾, battle 2 wave 2): it was `unknown` (the icon sits a few pixels off the template of the time); now it is the same stop as 毛倡妓, with both rules named."""
        r = defender.read(self.panel('lightshield-b2w2'))
        self.assertEqual((r.label, r.stop), ('light_cross', True))

    def test_the_move_time_entry_names_battles_6_to_10(self):
        e = dl.lookup('毛倡妓')
        self.assertIn('10', ' '.join(e['move']['evidence']))
        self.assertIn('move-time', e['key'])


class Spin(unittest.TestCase):
    def test_spin_one_takes_the_arena_options_out_of_the_solver_flags(self):
        import spin_one
        rest, arena = spin_one.take_arena(['--first-combos=5+', '--defender=洛基', '--use-team-ignores', '--arena', '--team=1-28'])
        self.assertEqual(rest, ['--first-combos=5+', '--team=1-28'])
        self.assertEqual(arena, dict(defender='洛基', arena=True, use_ignores=True))
        with self.assertRaises(ValueError):
            spin_one.take_arena(['--defender=a', '--defender=b'])

    def test_a_stop_defender_stops_before_any_device_access(self):
        import spin_one
        import turn
        with contextlib.redirect_stdout(io.StringIO()):
            with self.assertRaisesRegex(turn.Stop, 'plan_handoff:defender_list:disguise-runes'):
                spin_one.named_defender('黑嘉嘉')
            with self.assertRaises(ValueError):
                spin_one.named_defender('潔琪')
            self.assertIsNone(spin_one.named_defender('unlisted'))

    def test_spin_sh_knows_the_options(self):
        text = (HERE / 'spin.sh').read_text(encoding='utf-8')
        for option in ('--defender', '--arena', '--use-team-ignores'):
            self.assertIn(option, text)


if __name__ == '__main__':
    unittest.main()
