"""Work order 133: the lines that the operator types for a GO/END wave on the free custom stage, run in a real shell (bash spin.sh, status.py) against the interactive fake phone with the recorded boards.
No device. Needs the local recordings (TOS_SHOTS: free-1218, phone-heart) and Git Bash; skipped without them. The table of every team and line: `python replay133.py commands`."""
from pathlib import Path
import re
import tempfile
import unittest

import replay133

READY = replay133.SHOTS is not None and replay133.bash() is not None


@unittest.skipUnless(READY, 'the local recordings or Git Bash are not on this machine')
class TypedLines(unittest.TestCase):
    def setUp(self):
        folder = tempfile.TemporaryDirectory(prefix='wo133-', ignore_cleanup_errors=True)
        self.addCleanup(folder.cleanup)
        self.phone = replay133.Phone(folder.name, '1-30')

    def test_team_1_30_the_line_of_the_old_reports_stops_and_the_new_lines_plan(self):
        lines = dict(replay133.lines_of('1-30'))
        old, = lines['as written in orders 108 and 110']
        code, text = self.phone.type(old)
        self.assertEqual(code, 1, text)
        self.assertIn('read_defender: READ_DEFENDER: the first wave of this battle was not read', text)
        read, move = lines['the read step, then name and team']
        self.assertEqual((read, move), (replay133.READ, 'bash $S/spin.sh $RUN g1 --dry --defender 起結有序 --team 1-30 --team-incomplete-ok'))   # the lines of `spin.sh --help`, FREE CUSTOM STAGE
        code, text = self.phone.type(read)
        status_line = text.splitlines()[-2]   # the last line is the note of the fake phone
        self.assertEqual(code, 0, text)
        self.assertNotIn('READ_NOT_RECORDED', text)
        self.assertRegex(status_line, r'^STATUS .* board=special:0,0\+5,4\+badge:\d+ screen=battle ')
        self.phone.show('s3')   # the move comes some seconds later: another capture of the same board
        self.phone.run.joinpath('g1.log').unlink(missing_ok=True)
        code, text = self.phone.type(move)
        plan = self.phone.run.joinpath('g1.log').read_text(encoding='utf-8-sig')
        self.assertEqual(code, 0, text)
        self.assertIn('TEAM id=1-30 ', text)
        self.assertRegex(plan, re.compile(r'^\[TOS\] PATH=0,0 .* 5,4$', re.M))
        self.assertEqual(self.phone.touches(), 0)

    def test_the_read_step_does_not_count_while_a_dialog_is_open(self):
        """The skill dialog of the free stage (phone-heart s0) and the choice of a column after it (s1): the first is refused by name."""
        self.phone.source = replay133.SHOTS / 'phone-heart'
        self.phone.show('s0')
        code, text = self.phone.type(replay133.READ)
        self.assertEqual(code, 0, text)
        self.assertIn('READ_NOT_RECORDED: the screen is `dialog`, not a settled battle screen', text)
        self.assertIn(' board=not-a-board screen=dialog ', text)


class TheHelpNamesTheSameLines(unittest.TestCase):
    def test_spin_help_and_the_replay_agree(self):
        """The lines of `spin.sh --help` are the lines that the replay runs (and the ones above)."""
        text = Path(__file__).with_name('help').joinpath('spin.txt').read_text(encoding='utf-8')
        section = text.split('FREE CUSTOM STAGE (召喚師自設關卡')[1].split('OUTLINE OF A SHAPE SHIELD')[0]
        shown = [re.sub(r'  +.*', '', line.strip()) for line in section.splitlines() if line.startswith(('  bash $S/', '  $P $S/'))]
        want = ['bash $S/spin.sh $RUN g1 --dry', replay133.READ] + [dict(replay133.lines_of(team))['the read step, then name and team'][1] for team in ('1-29', '1-30', '1-28')]
        self.assertEqual(shown, want)


if __name__ == '__main__':
    unittest.main()
