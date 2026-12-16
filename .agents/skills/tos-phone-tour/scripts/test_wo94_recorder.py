"""Work order 94, item 3 (issue #55): the bounded recorder (rec_loop.py) with a FAKE adb that keeps files with sizes and a fake clock (the sleeps advance the clock, nothing is slept).

Proven here: a pull-and-delete after every piece (never more than the limit on the phone), a free-space check before each piece with a stop and a reason, a piece that may still record is
never deleted, a pull whose size does not match stays on the phone, bit rate and size are options with a small default. NOT proven: a real phone (the first live use is a short run).
"""
import contextlib
import io
from pathlib import Path
import tempfile
import unittest
import unittest.mock

import rec_loop as rl

MB = 1024 * 1024


class FakeAdb:
    """The phone: files {path: dict(start, limit, rate, final)}; free space = total - sizes. Every call of `run(args)` is logged. The clock is `now[0]`."""

    def __init__(self, now, total_mb=8000, rate_share=0.3):
        self.now = now
        self.total_kb = total_mb * 1024
        self.files = {}
        self.calls = []
        self.max_files = 0
        self.fail_pull = set()
        self.short_pull = set()
        self.df_text = None
        self.down = False
        self.rate_share = rate_share        # a screen that mostly stands still writes this share of bit rate x seconds / 8

    def size(self, path):
        f = self.files.get(path)
        if f is None:
            return None
        if isinstance(f, int):
            return f
        elapsed = min(self.now[0] - f['start'], f['limit'])
        return int(f['rate'] * elapsed / 8 * self.rate_share)

    def recording(self):
        return [p for p, f in self.files.items() if not isinstance(f, int) and self.now[0] - f['start'] < f['limit'] + 1]

    def used_kb(self):
        return sum(self.size(p) or 0 for p in self.files) // 1024

    def run(self, args):
        self.calls.append(tuple(args))
        if self.down:
            return 1, ''
        if args[0] == 'pull':
            remote, local = args[1], Path(args[2])
            if remote in self.fail_pull or remote not in self.files:
                return 1, ''
            size = self.size(remote)
            if remote in self.short_pull:
                size //= 2
            local.write_bytes(b'x' * size)
            return 0, ''
        cmd = args[1]
        if cmd.startswith('df -k'):
            if self.df_text is not None:
                return 0, self.df_text
            free = self.total_kb - self.used_kb()
            return 0, f'Filesystem 1K-blocks Used Available Use% Mounted on\n/dev/fuse {self.total_kb} {self.used_kb()} {free} {100 * self.used_kb() // self.total_kb}% /storage/emulated\n'
        if cmd.startswith('ls '):
            return 0, '\n'.join(Path(p).name for p in self.files) + '\n'
        if cmd.startswith('stat -c %s '):
            size = self.size(cmd.split()[-1])
            return (0, f'{size}\n') if size is not None else (1, '')
        if cmd.startswith('pidof screenrecord'):
            return 0, '1234\n' if self.recording() else '\n'
        if cmd.startswith('rm '):
            self.files.pop(cmd.split()[-1], None)
            return 0, ''
        if cmd.startswith('nohup screenrecord'):
            words = cmd.split()
            opt = {words[i]: words[i + 1] for i in range(len(words) - 1) if words[i].startswith('--')}
            path = next(w for w in words if w.endswith('.mp4'))
            self.files[path] = dict(start=self.now[0], limit=int(opt['--time-limit']), rate=int(opt['--bit-rate']))
            self.max_files = max(self.max_files, len(self.files))
            return 0, ''
        raise AssertionError(f'the fake adb does not know {args}')

    def settle(self):
        """Pieces that ended are final files (the size stops growing)."""
        for p in list(self.files):
            f = self.files[p]
            if not isinstance(f, int) and self.now[0] - f['start'] >= f['limit']:
                self.files[p] = self.size(p)


class Rig(unittest.TestCase):
    def setUp(self):
        holder = tempfile.TemporaryDirectory()
        self.addCleanup(holder.cleanup)
        self.out = Path(holder.name)
        self.now = [1_700_000_000.0]
        self.adb = FakeAdb(self.now)
        self.said = []
        self.stop_at = None             # fake time after which the stop file appears
        self.fill_at = None             # fake time after which another app fills the phone

    def sleep(self, seconds):
        self.now[0] += seconds
        self.adb.settle()
        if self.fill_at is not None and self.now[0] >= self.fill_at and '/sdcard/other.bin' not in self.adb.files:
            self.adb.files['/sdcard/other.bin'] = 200 * MB
        if self.stop_at is not None and self.now[0] >= self.stop_at:
            (self.out / 'STOP').write_text('', encoding='utf-8')

    def recorder(self, **kw):
        phone = rl.Phone('SERIAL', run=self.adb.run, sleep=self.sleep)
        return rl.Recorder(phone, self.out, sleep=self.sleep, clock=lambda: self.now[0], say=self.said.append, **kw)

    def log(self):
        return (self.out / 'rec.log').read_text(encoding='utf-8')


class Loop(Rig):
    def test_every_piece_is_pulled_after_it_ended_and_the_phone_never_holds_more_than_two(self):
        self.stop_at = self.now[0] + 3 * 166 + 40        # about the fourth piece
        rec = self.recorder()
        self.assertEqual(rec.run(), 0)
        names = [n for n, _ in rec.pulled]
        self.assertGreaterEqual(len(names), 4)
        self.assertEqual(names, [f'g{i:02d}.mp4' for i in range(1, len(names) + 1)], 'in order, none lost')
        self.assertEqual(self.adb.files, {}, 'the phone holds nothing at the end')
        self.assertLessEqual(self.adb.max_files, 2, 'one piece records, the next one starts: never more than two at once')
        for n in names:
            self.assertTrue((self.out / n).is_file())
        log = self.log()
        self.assertIn('REC start g01.mp4 (540x1170, 3000 kbit/s, 178 s, at most 63 MB)', log)
        self.assertIn('deleted on the phone', log)
        # the piece before is pulled while the next one records, not after the battle
        first_pull = log.index('REC pulled g01.mp4')
        self.assertLess(first_pull, log.index('REC start g03.mp4'))

    def test_the_options_bit_rate_size_and_names(self):
        self.stop_at = self.now[0] + 100
        rec = self.recorder(size='720x1560', bit_rate=8_000_000, first=40, prefix='h', piece_s=60, overlap_s=5)
        rec.run()
        start = next(c for c in self.adb.calls if len(c) > 1 and str(c[1]).startswith('nohup screenrecord'))
        self.assertIn('--size 720x1560 --bit-rate 8000000 --time-limit 60 /sdcard/h40.mp4', start[1])
        self.assertTrue((self.out / 'h40.mp4').is_file())

    def test_the_default_is_small(self):
        self.assertEqual((rl.DEFAULT_SIZE, rl.DEFAULT_BIT_RATE, rl.DEFAULT_MAX_PIECES), ('540x1170', 3_000_000, 3))
        self.assertLess(rl.worst_case_bytes(rl.DEFAULT_BIT_RATE, rl.DEFAULT_PIECE_S), 70 * 10 ** 6)
        # the old loop (720x1560, 8 Mbit, 178 s): 178 MB per piece, as measured on 344 recorded pieces (largest 178,088,100 bytes)
        self.assertAlmostEqual(rl.worst_case_bytes(8_000_000, 178) / 178_088_100, 1.0, places=2)

    def test_an_old_stop_file_refuses_the_start_with_exit_2_and_a_line(self):
        """Review 94 M: an old DIR/STOP ended the loop at once with exit 0 and no recording (the old script removed it first)."""
        self.out.mkdir(parents=True, exist_ok=True)
        (self.out / 'STOP').write_text('', encoding='utf-8')
        rec = self.recorder()
        self.assertEqual(rec.run(), rl.EXIT_REFUSED)
        self.assertEqual(self.adb.files, {})
        self.assertFalse([c for c in self.adb.calls if len(c) > 1 and str(c[1]).startswith('nohup')])
        self.assertIn('REC STOPPED: the stop file', self.log())
        self.assertTrue(any('stop file' in line for line in self.said), 'said on the output too')

    def test_a_local_piece_with_the_same_name_is_never_overwritten(self):
        """Review 94 M: a second run with the same --out and the default --first 1 pulled g01.mp4 over the video of the first run."""
        self.out.mkdir(parents=True, exist_ok=True)
        (self.out / 'g01.mp4').write_bytes(b'the proof of the first run')
        rec = self.recorder()
        self.assertEqual(rec.run(), rl.EXIT_REFUSED)
        self.assertEqual((self.out / 'g01.mp4').read_bytes(), b'the proof of the first run')
        self.assertFalse([c for c in self.adb.calls if len(c) > 1 and str(c[1]).startswith('nohup')], 'no piece was started')
        self.assertIn('g01.mp4 already exists', self.log())

    def test_the_pull_never_overwrites_and_never_deletes_for_a_local_name(self):
        self.out.mkdir(parents=True, exist_ok=True)
        (self.out / 'g05.mp4').write_bytes(b'x')
        self.adb.files['/sdcard/g05.mp4'] = 5 * MB
        rec = self.recorder()
        self.assertFalse(rec.pull_and_delete('g05.mp4'))
        self.assertIn('/sdcard/g05.mp4', self.adb.files)
        self.assertEqual((self.out / 'g05.mp4').read_bytes(), b'x')

    def test_a_file_that_still_grows_is_not_pulled(self):
        """Review 94 Low: the size must be the same twice, a second apart (an open file grows)."""
        self.adb.files['/sdcard/g06.mp4'] = dict(start=self.now[0], limit=178, rate=3_000_000)
        rec = self.recorder()
        self.assertFalse(rec.pull_and_delete('g06.mp4'))
        self.assertIn('/sdcard/g06.mp4', self.adb.files)
        self.assertIn('still grows', self.log())
        self.assertFalse(list(self.out.glob('g06*')), 'nothing was pulled, not even a part file')

    def test_a_short_pull_leaves_no_file_with_the_final_name(self):
        self.adb.files['/sdcard/g07.mp4'] = 9 * MB
        self.adb.short_pull = {'/sdcard/g07.mp4'}
        rec = self.recorder()
        self.assertFalse(rec.pull_and_delete('g07.mp4'))
        self.assertFalse((self.out / 'g07.mp4').exists())
        self.assertIn('/sdcard/g07.mp4', self.adb.files)
        self.adb.short_pull = set()
        self.assertTrue(rec.pull_and_delete('g07.mp4'))   # the retry is not blocked by the earlier part file
        self.assertTrue((self.out / 'g07.mp4').is_file())


class FreeSpace(Rig):
    def test_under_the_limit_the_recording_stops_with_a_reason_before_a_piece_starts(self):
        self.adb.total_kb = 1200 * 1024
        rec = self.recorder(min_free_mb=1500)
        self.assertEqual(rec.run(), rl.EXIT_STORAGE)
        self.assertEqual(self.adb.files, {})
        self.assertIn('REC STOPPED: free space 1200 MB is under the limit: 1500 MB plus 63 MB for one more piece', self.log())
        self.assertTrue(any('REC STOPPED' in line for line in self.said), 'said on the output too')

    def test_the_worst_case_of_one_more_piece_counts(self):
        self.adb.total_kb = (1500 + 40) * 1024            # above the limit, but not by a whole piece (63 MB)
        self.assertEqual(self.recorder(min_free_mb=1500).run(), rl.EXIT_STORAGE)
        self.adb.total_kb = (1500 + 64) * 1024
        self.stop_at = self.now[0] + 20
        self.assertEqual(self.recorder(min_free_mb=1500).run(), 0)

    def test_the_space_that_runs_out_during_the_run_stops_it_and_the_pieces_are_pulled(self):
        self.adb.total_kb = (1500 + 120) * 1024                       # 120 MB above the limit: enough for the first pieces
        self.fill_at = self.now[0] + 100                              # then another app writes 200 MB
        rec = self.recorder(min_free_mb=1500)
        self.assertEqual(rec.run(), rl.EXIT_STORAGE)
        self.assertEqual({p for p in self.adb.files if p.endswith('.mp4')}, set(), 'what was recorded is pulled and deleted before the loop ends')
        self.assertTrue(rec.pulled)
        self.assertIn('REC STOPPED: free space', self.log())
        self.assertEqual(len([c for c in self.adb.calls if len(c) > 1 and str(c[1]).startswith('nohup')]), 1, 'the second piece was never started')

    def test_an_unreadable_free_space_is_not_a_safe_one(self):
        self.adb.df_text = 'df: not found\n'
        self.assertEqual(self.recorder().run(), rl.EXIT_STORAGE)
        self.assertIn('cannot be read', self.log())
        self.assertEqual(self.adb.files, {})

    def test_parse_of_the_toybox_line(self):
        text = 'Filesystem       1K-blocks     Used Available Use% Mounted on\n/dev/fuse        232000000 231500000    480000  99% /storage/emulated\n'
        self.assertEqual(rl.parse_free_kb(text), 480000)
        self.assertEqual(rl.parse_free_kb('/dev/fuse 100 40 60 40% /x'), 60)
        self.assertIsNone(rl.parse_free_kb(''))
        self.assertIsNone(rl.parse_free_kb('df: error'))


class Pieces(Rig):
    def old(self, names, mb=5):
        for n in names:
            self.adb.files[f'/sdcard/{n}'] = mb * MB

    def test_old_pieces_are_pulled_before_the_limit_stops_anything(self):
        self.old(['g90.mp4', 'g91.mp4', 'g92.mp4'])
        self.stop_at = self.now[0] + 20
        rec = self.recorder(max_pieces=3, first=93)
        self.assertEqual(rec.run(), 0)
        self.assertEqual({n for n, _ in rec.pulled} >= {'g90.mp4', 'g91.mp4', 'g92.mp4'}, True)
        self.assertEqual(self.adb.files, {})

    def test_when_pulling_does_not_help_the_loop_stops_at_the_limit(self):
        self.old(['g90.mp4', 'g91.mp4', 'g92.mp4'])
        self.adb.fail_pull = {'/sdcard/g90.mp4', '/sdcard/g91.mp4', '/sdcard/g92.mp4'}
        rec = self.recorder(max_pieces=3, first=93)
        self.assertEqual(rec.run(), rl.EXIT_STORAGE)
        self.assertIn('REC STOPPED: 3 pieces are on the phone (limit 3)', self.log())
        self.assertFalse([c for c in self.adb.calls if len(c) > 1 and str(c[1]).startswith('nohup')], 'no piece was started')
        self.assertEqual(len(self.adb.files), 3, 'nothing was deleted that was not pulled')

    def test_a_pull_with_another_size_stays_on_the_phone_and_is_retried(self):
        self.adb.short_pull = {'/sdcard/g01.mp4'}
        self.stop_at = self.now[0] + 3 * 166
        rec = self.recorder()
        rec.run()
        log = self.log()
        self.assertIn('REC pull of g01.mp4:', log)
        self.assertIn('it stays on the phone', log)
        self.assertNotIn('REC pulled g01.mp4', log)
        self.assertIn('/sdcard/g01.mp4', self.adb.files, 'a short pull is never deleted on the phone')
        self.assertIn('g02.mp4', [n for n, _ in rec.pulled])

    def test_a_failed_pull_stays_and_counts_as_a_piece_on_the_phone(self):
        self.adb.fail_pull = {'/sdcard/g01.mp4'}
        rec = self.recorder(max_pieces=2)           # g01 stays, g02 records: at the start of g03 two pieces are on the phone
        self.assertEqual(rec.run(), rl.EXIT_STORAGE)
        self.assertIn('REC pull of g01.mp4 failed: it stays on the phone', self.log())
        self.assertIn('/sdcard/g01.mp4', self.adb.files)

    def test_a_piece_that_may_still_record_is_never_deleted(self):
        rec = self.recorder(max_pieces=2)
        self.adb.files['/sdcard/g07.mp4'] = dict(start=self.now[0], limit=178, rate=3_000_000)   # recording now
        rec.started.append(('g07.mp4', self.now[0]))
        self.adb.files['/sdcard/g06.mp4'] = 9 * MB
        rec.drain()
        self.assertIn('/sdcard/g07.mp4', self.adb.files)
        self.assertNotIn('/sdcard/g06.mp4', self.adb.files)
        removed = [c for c in self.adb.calls if len(c) > 1 and str(c[1]).startswith('rm ')]
        self.assertEqual([c[1] for c in removed], ['rm /sdcard/g06.mp4'])

    def test_only_the_pieces_with_the_prefix_count(self):
        self.adb.files['/sdcard/notes.txt'] = 1 * MB
        self.adb.files['/sdcard/DCIM'] = 1
        self.assertEqual(rl.Phone('S', run=self.adb.run).pieces('/sdcard', 'g'), [])
        self.adb.files['/sdcard/g12.mp4'] = 1
        self.assertEqual(rl.Phone('S', run=self.adb.run).pieces('/sdcard', 'g'), ['g12.mp4'])


class Errors(Rig):
    def test_a_phone_that_does_not_answer_ends_with_exit_1(self):
        self.adb.down = True
        rec = self.recorder()
        self.assertEqual(rec.run(), rl.EXIT_PHONE)
        self.assertIn('the phone does not answer', self.log())

    def test_bad_options_are_refused(self):
        for kw in (dict(size='big'), dict(bit_rate=10), dict(bit_rate=50_000_000), dict(piece_s=5), dict(piece_s=300), dict(max_pieces=1), dict(overlap_s=100), dict(min_free_mb=-1)):
            with self.subTest(kw=kw), self.assertRaises(ValueError):
                self.recorder(**kw)

    def test_main_dry_prints_the_settings_and_needs_a_serial(self):
        out = io.StringIO()
        with contextlib.redirect_stdout(out):
            self.assertEqual(rl.main(['--serial', 'X', '--out', str(self.out / 'fresh'), '--dry']), 0)
        self.assertFalse((self.out / 'fresh').exists(), '--dry touches nothing, also not the folder')
        self.assertIn('540x1170, 3000 kbit/s', out.getvalue())
        self.assertIn('at most 3 on the phone', out.getvalue())
        with unittest.mock.patch.dict('os.environ', {}, clear=False) as env:
            env.pop('TOS_SERIAL', None)
            with contextlib.redirect_stderr(io.StringIO()), self.assertRaises(SystemExit):
                rl.main(['--out', str(self.out)])

    def test_the_tool_has_no_literal_adb(self):
        text = (Path(rl.__file__)).read_text(encoding='utf-8')
        self.assertNotIn("['adb'", text)
        self.assertIn('adb_seam.command', text)


class Round3(Rig):
    """Review 94 round 2 M: the normal use (touch STOP, start again in the same folder) must work."""

    def test_the_stop_file_is_removed_after_it_was_obeyed(self):
        self.stop_at = self.now[0] + 200
        rec = self.recorder()
        self.assertEqual(rec.run(), 0)
        self.assertFalse((self.out / 'STOP').exists(), 'the next start in this folder is not refused by the old stop file')

    def test_a_second_run_in_the_same_folder_goes_on_with_the_next_number(self):
        self.stop_at = self.now[0] + 200
        first = self.recorder()
        self.assertEqual(first.run(), 0)
        names = sorted(p.name for p in self.out.glob('g*.mp4'))
        self.assertTrue(names)
        self.assertEqual(rl.next_number(self.out, 'g'), int(names[-1][1:3]) + 1)
        self.stop_at = self.now[0] + 200
        second = self.recorder(first=rl.next_number(self.out, 'g'))
        self.assertEqual(second.run(), 0)
        later = sorted(p.name for p in self.out.glob('g*.mp4'))
        self.assertEqual(len(later), len(set(later)))
        self.assertTrue(set(names) < set(later), 'the pieces of the first run are all still there')
        self.assertEqual({p.name: p.stat().st_size for p in self.out.glob('g*.mp4') if p.name in names}, {n: (self.out / n).stat().st_size for n in names})

    def test_the_first_number_of_a_new_folder_is_1_and_other_files_do_not_count(self):
        self.assertEqual(rl.next_number(self.out / 'nothing', 'g'), 1)
        self.out.mkdir(parents=True, exist_ok=True)
        (self.out / 'g07.mp4').write_bytes(b'x')
        (self.out / 'g120.mp4').write_bytes(b'x')
        (self.out / 'h200.mp4').write_bytes(b'x')
        (self.out / 'g09.mp4.part').write_bytes(b'x')
        self.assertEqual(rl.next_number(self.out, 'g'), 121)

    def test_a_piece_with_the_new_name_that_cannot_be_pulled_is_not_written_over(self):
        self.adb.files['/sdcard/g01.mp4'] = 5 * MB
        self.adb.fail_pull = {'/sdcard/g01.mp4'}
        rec = self.recorder(max_pieces=3)
        self.assertEqual(rec.run(), rl.EXIT_STORAGE if False else rl.EXIT_REFUSED)
        self.assertIn('g01.mp4 is already on the phone', self.log())
        self.assertEqual(self.adb.files['/sdcard/g01.mp4'], 5 * MB)
        self.assertFalse([c for c in self.adb.calls if len(c) > 1 and str(c[1]).startswith('nohup')])

    def test_a_leftover_piece_with_the_next_number_is_pulled_first_and_the_start_goes_on(self):
        """Review 94 round 3 Low: the refusal pulled the piece, so only the second start worked. A recorder in the background must not need a second start."""
        self.adb.files['/sdcard/g01.mp4'] = 5 * MB
        self.stop_at = self.now[0] + 200
        rec = self.recorder(max_pieces=3)
        self.assertEqual(rec.run(), 0)
        self.assertNotIn('already on the phone', self.log())
        self.assertIn('REC pulled g01.mp4', self.log())
        self.assertTrue((self.out / 'g01.mp4').is_file())


if __name__ == '__main__':
    unittest.main()
