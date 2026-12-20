"""Work order 94, item 4 (issue #50): the BLOCKING flag of a wave with a cut portrait row survives --resume. Replay on the stand-in phone (fake_stage): a wave with 5 portraits (3 in view
and a cut one), the walk stops (--max-waves 1), is resumed, and must still end with exit 6, with the warning in STAGE-INFO.md and STAGE-INFO.json; --clear-block (no phone) ends it after the
hand reading. No local files."""
import json
from pathlib import Path
import shutil
import tempfile
import unittest

import ocr_cache
ocr_cache.install()

import fake_stage as F  # noqa: E402
import sim_support as T  # noqa: E402
import stage_info as S  # noqa: E402

# work order 106 (issue #74): the folders that this module makes with tempfile.mkdtemp() are removed when it ends
import scratch  # noqa: E402
setUpModule, tearDownModule = scratch.module_fixtures()


def pool(n):
    def sk(t):
        return F.SSkill(t, [f'{t} 行0'], ['•'])
    return F.FakeStage([F.SWave('RANDOM', [F.SEnemy(f'e{i}', '1', [F.SBar(skills=[sk(f'【p{i}】')])]) for i in range(n)]),
                        F.SWave('BOSS', [F.SEnemy('王', '1', [F.SBar(skills=[sk('【王】')])])])], opened=0)


def main(stage, out, *extra):
    return S.main(['--out', str(out), '--settle', '0', *extra], device=T.SimDevice(stage), reader=T.FakeReader())


def info(out):
    return json.loads((Path(out) / 'STAGE-INFO.json').read_text(encoding='utf-8'))


class Walked:
    """One walk of the pool of 5 (stopped at --max-waves 1, then resumed), made once: the stand-in walks are the slow part. FIRST is a copy of the folder after the first run."""
    done = False

    @classmethod
    def walk(cls):
        if cls.done:
            return
        base = Path(tempfile.mkdtemp(prefix='si-w94-'))
        cls.first_dir, cls.out_dir = base / 'first', base / 'resumed'
        cls.first_code = main(pool(5), cls.first_dir, '--max-waves', '1')
        shutil.copytree(cls.first_dir, cls.out_dir)
        cls.resumed_code = main(pool(5), cls.out_dir, '--resume')
        cls.done = True

    @classmethod
    def fresh(cls, source):
        target = Path(tempfile.mkdtemp(prefix='si-w94c-')) / 'copy'
        shutil.copytree(source, target)
        return target


class Resume(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        Walked.walk()

    def test_the_block_of_a_cut_row_survives_the_resume(self):
        """Before work order 94 the resumed run ended with exit 0 and STAGE-INFO.md said nothing about the enemies that were not read."""
        self.assertEqual(Walked.first_code, S.EXIT_COUNT, 'the first run stops at the limit: waves can be missing')
        self.assertEqual(Walked.resumed_code, S.EXIT_COUNT)
        data = info(Walked.out_dir)
        self.assertEqual([w['label'] for w in data['waves']], ['RANDOM', 'BOSS'], 'the resumed walk read the rest')
        self.assertTrue(any(b.startswith('RANDOM: the portrait row shows more enemies') for b in data['blocking']), data['blocking'])
        self.assertTrue(any('BLOCKING' in f and 'kept from the earlier run' in f for f in data['walk_flags']))
        self.assertEqual(len([b for b in data['blocking'] if b.startswith('RANDOM: ')]), 1, 'the same block is not twice in the list')

    def test_the_markdown_keeps_the_warning(self):
        text = (Walked.out_dir / 'STAGE-INFO.md').read_text(encoding='utf-8')
        self.assertIn('BLOCKING (the tool ends with exit 6)', text)
        self.assertIn('RANDOM: the portrait row shows more enemies', text)
        self.assertLess(text.index('BLOCKING'), text.index('| Wave |'), 'the warning is above the table')

    def test_a_progress_file_of_an_older_run_gives_the_same_answer(self):
        """The block is derived from the flag of the wave in progress.json: a file written before work order 94 (no `cleared`) works."""
        out = Walked.fresh(Walked.first_dir)
        prog = json.loads((out / 'progress.json').read_text(encoding='utf-8'))
        prog.pop('cleared', None)
        (out / 'progress.json').write_text(json.dumps(prog), encoding='utf-8')
        self.assertEqual(main(pool(5), out, '--resume'), S.EXIT_COUNT)

    def test_a_walker_that_resumes_has_the_block_before_it_reads_anything(self):
        """A resumed walk that stops again saves the waves, so the next resume still finds the block."""
        out = Walked.fresh(Walked.first_dir)
        walker, _ = T.make_walker(pool(5), out_dir=out, resume=True)
        try:
            self.assertEqual(len(walker.blocking), 1)
            self.assertTrue(walker.blocking[0].startswith('RANDOM: '))
            walker.save_progress()
            self.assertTrue(wave_blocks_of(out))
        finally:
            walker.p.close()

    def test_a_pool_that_fits_still_resumes_with_exit_0_and_no_block(self):
        out = Path(tempfile.mkdtemp(prefix='si-r94-'))
        self.assertEqual(main(pool(3), out, '--max-waves', '1'), S.EXIT_COUNT)
        self.assertEqual(main(pool(3), out, '--resume'), 0)
        self.assertEqual(info(out)['blocking'], [])
        self.assertNotIn('BLOCKING', (out / 'STAGE-INFO.md').read_text(encoding='utf-8'))


def wave_blocks_of(out):
    prog = json.loads((Path(out) / 'progress.json').read_text(encoding='utf-8'))
    return S.wave_blocks(prog['waves'], prog.get('cleared', []))


class Clear(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        Walked.walk()

    def copy(self):
        return Walked.fresh(Walked.out_dir)

    def test_clear_block_ends_the_block_after_the_hand_reading(self):
        out = self.copy()
        self.assertEqual(main(pool(5), out, '--resume'), S.EXIT_COUNT, 'still blocked before the clear')
        code = S.main(['--out', str(out), '--clear-block', 'RANDOM'])
        self.assertEqual(code, 0)
        data = info(out)
        self.assertEqual(data['blocking'], [])
        self.assertIn('the block of RANDOM is cleared', ' '.join(data['walk_flags']))
        self.assertNotIn('BLOCKING (the tool', (out / 'STAGE-INFO.md').read_text(encoding='utf-8'))
        self.assertEqual(main(pool(5), out, '--resume'), 0, 'a later resume does not block again')
        self.assertEqual(json.loads((out / 'progress.json').read_text(encoding='utf-8'))['cleared'], ['RANDOM'])

    def test_the_trace_of_a_clear_stays_after_the_next_resume(self):
        """Review 94 M: clear, then resume (a normal order): the new outputs must still say that the wave was read by hand and that its enemies are not in the table."""
        out = self.copy()
        self.assertEqual(S.main(['--out', str(out), '--clear-block', 'RANDOM']), 0)
        self.assertEqual(main(pool(5), out, '--resume'), 0)
        data = info(out)
        self.assertTrue(any('block of RANDOM was cleared' in f and 'NOT in the table' in f for f in data['walk_flags']), data['walk_flags'])
        self.assertIn('block of RANDOM was cleared', (out / 'STAGE-INFO.md').read_text(encoding='utf-8'))

    def test_an_older_json_without_the_blocking_list_keeps_the_other_blocks(self):
        """Review 94 Low: STAGE-INFO.json of an older walk has no `blocking`; the other blocks stand in walk_flags and must keep the exit code 6."""
        out = self.copy()
        data = info(out)
        data.pop('blocking')
        data['walk_flags'].append('BLOCKING: the end of the wave list is not proven (made up for this test)')
        (out / 'STAGE-INFO.json').write_text(json.dumps(data), encoding='utf-8')
        self.assertEqual(S.main(['--out', str(out), '--clear-block', 'RANDOM']), S.EXIT_COUNT)
        self.assertEqual(info(out)['blocking'], ['the end of the wave list is not proven (made up for this test)'])

    def test_clear_block_of_a_wave_without_a_block_is_refused(self):
        out = self.copy()
        self.assertEqual(S.main(['--out', str(out), '--clear-block', 'BOSS']), S.EXIT_USAGE)
        self.assertEqual(S.main(['--out', str(out), '--clear-block', 'WAVE 9']), S.EXIT_USAGE)
        self.assertEqual(S.main(['--out', str(Path(tempfile.mkdtemp(prefix='si-empty-'))), '--clear-block', 'RANDOM']), S.EXIT_USAGE)

    def test_another_block_stays_after_a_clear(self):
        out = self.copy()
        data = info(out)
        data['blocking'].append('the end of the wave list is not proven (made up for this test)')
        (out / 'STAGE-INFO.json').write_text(json.dumps(data), encoding='utf-8')
        self.assertEqual(S.main(['--out', str(out), '--clear-block', 'RANDOM']), S.EXIT_COUNT)
        self.assertEqual(info(out)['blocking'], ['the end of the wave list is not proven (made up for this test)'])
        self.assertIn('BLOCKING', (out / 'STAGE-INFO.md').read_text(encoding='utf-8'))


if __name__ == '__main__':
    unittest.main()
