"""Work order 110 (issues #10, #9, #40): the colour under GO that the ring names (the pale enhanced Heart of team 1-28), and the wiring of the veto of spin.sh.

CORE (no recording; skipped: none): the boards of phone/tools/fixtures/goend-108 (`free-b28-a`, `free-b28-b`: the free stage, team 1-28, GO 0,0 and END 5,4 on enhanced Hearts, two captures 0.25 s
apart) pasted into a black frame.
  1. GoColour: marks.go_colour / turn.mark_info name the Heart under GO from the ring on several captures; one capture, a capture that disagrees, a ring that is gone, or the ring of another colour:
     no reading (the tool stops `mark_colour_unreadable`); real runes of every colour under the GO plate are never read as Heart (the Dark against Heart pair included); the limits are pinned.
  2. SpinShVeto: `spin_one.run` against the fake phone (the real reader and solver, the real send path up to the touch-down packet; no device): the pair is planned and passes; the veto that
     `_run` builds refuses a changed board, a capture without the GO tag and a changed colour under GO: a `spin_one` that ignores the result of `marked_board.check` fails
     these tests (checked by a mutation of a copy of the tree, see the report; review 108 round 2, Low: the wiring had no behaviour test; the `turn.py` wiring has the rig tests of test_turn.py).
  3. RingAgreesWithTheReaders (review 110 round 2, Medium 1): a median or vote colour under GO needs ring support for THAT colour, else no answer (the real GO tag of b_goend29 on real pale Hearts, a forced
     median, the veto, mark_info; real Fire cells that the ring alone calls Heart). The crops are in phone/tools/fixtures/goend-110 (tag-b29-*, fire-ring-*).
NOT proven here: a live move on the phone.
"""
import contextlib
import io
from pathlib import Path
import subprocess
import sys
import tempfile
import unittest
from unittest import mock

import cv2
import numpy as np

HERE = Path(__file__).resolve().parent
ROOT = HERE.parents[3]
sys.path.insert(0, str(HERE))
sys.path.insert(0, str(ROOT / 'phone/tools'))
import fake_device
import marked_board
import marks
import special_cells
import turn

FIX = ROOT / 'phone/tools/fixtures/goend-108'
BASE = cv2.imread(str(HERE / 'fixtures/turn-plain.png'))
NAMES = turn.NAMES


def frame(name, change=None):
    image = cv2.imread(str(FIX / f'{name}.png'))
    out = np.zeros((1170, 540, 3), np.uint8)
    out[620:1070] = image
    if change:
        change(out)
    return out


def cell(x, y):
    return (slice(620 + 90 * y, 620 + 90 * y + 90), slice(90 * x, 90 * x + 90))


def under_the_plate(donor):
    """A change of a frame: the rune at 0,0 is DONOR (90x90) with the white plate of the GO tag of that frame laid on it."""
    def change(out):
        original = out[cell(0, 0)].copy()
        hsv = cv2.cvtColor(original, cv2.COLOR_BGR2HSV)
        plate = (hsv[..., 1] < 40) & (hsv[..., 2] > 235)
        out[cell(0, 0)] = donor
        out[cell(0, 0)][plate] = original[plate]
    return change


def plain_rune(letter):
    at = turn.PLAIN.index(letter)
    return BASE[(at // 6) * 90:(at // 6) * 90 + 90, (at % 6) * 90:(at % 6) * 90 + 90].copy()


class GoColour(unittest.TestCase):
    A, B = frame('free-b28-a'), frame('free-b28-b')

    def test_nothing_but_the_ring_reads_the_pale_heart_under_go(self):
        for f in (self.A, self.B):
            self.assertIsNone(marks.base_colour(f, 0, 0, tag=True))
            self.assertIsNone(marks.read_cell(f, 0, 0)[0])
            self.assertEqual(marks.go_colour(f, (0, 0)), ('Heart', 'ring'))

    def test_the_tool_reads_heart_under_go_from_three_captures_and_plans_the_marks(self):
        got = turn.mark_info(self.A, [], more=lambda: [self.B, self.A])
        self.assertEqual(got['exempt'], {(0, 0): 'Heart', (5, 4): 'Heart'})
        self.assertEqual(got['route'], ((0, 0), (5, 4)))
        self.assertIn('--start=0,0', got['flags'])

    def test_one_capture_alone_does_not_name_it(self):
        with self.assertRaisesRegex(turn.Stop, 'mark_colour_unreadable:0,0'):
            turn.mark_info(self.A, [], more=None)
        with self.assertRaisesRegex(turn.Stop, 'mark_colour_unreadable:0,0'):
            turn.mark_info(self.A, [], more=lambda: [])

    def test_a_further_capture_that_does_not_agree_stops(self):
        def other(out):
            under_the_plate(plain_rune('w'))(out)
        water = frame('free-b28-b', other)
        no_go = frame('free-b28-b', lambda out: out.__setitem__(cell(0, 0), plain_rune('w')))
        gone = frame('free-b28-b', lambda out: out.__setitem__(cell(0, 0), np.zeros((90, 90, 3), np.uint8)))
        for what, extra in (('Water under the plate', water), ('no GO tag', no_go), ('no ring', gone)):
            with self.subTest(what):
                with self.assertRaisesRegex(turn.Stop, 'mark_colour_unreadable:0,0'):
                    turn.mark_info(self.A, [], more=lambda extra=extra: [self.B, extra])

    def test_a_further_capture_without_the_go_tag_stops_although_the_colour_is_heart(self):
        """Review 110 round 2 (Low, mutation (a)): the further captures must show the GO TAG at the cell, not only the same colour: a plain Heart (read as Heart by the hue) where the tag was is no confirmation."""
        no_tag = frame('free-b28-b', lambda out: out.__setitem__(cell(0, 0), plain_rune('h')))
        self.assertIsNone(marks.find_go(no_tag))
        self.assertEqual(marks.go_colour(no_tag, (0, 0))[0], 'Heart')
        with self.assertRaisesRegex(turn.Stop, 'mark_colour_unreadable:0,0'):
            turn.mark_info(self.A, [], more=lambda: [self.B, no_tag])

    def test_no_other_colour_is_read_as_heart_under_the_go_plate(self):
        for letter in 'wfgld':
            donor = plain_rune(letter)
            for source in ('free-b28-a', 'free-b28-b'):
                with self.subTest(f'{NAMES[letter]} on {source}'):
                    f = frame(source, under_the_plate(donor))
                    self.assertEqual(marks.find_go(f), (0, 0))
                    name, how = marks.go_colour(f, (0, 0))
                    self.assertNotEqual(name, 'Heart')
                    self.assertIsNone(marks.go_ring_colour(f, 0, 0)[0], marks.go_ring_colour(f, 0, 0)[1])
                    try:
                        got = turn.mark_info(f, [], more=lambda f=f: [f, f])
                    except turn.Stop:
                        continue
                    self.assertEqual(got['exempt'][(0, 0)], NAMES[letter])

    def test_a_plain_heart_under_the_plate_reads_by_the_hue_not_the_ring(self):
        f = frame('free-b28-a', under_the_plate(plain_rune('h')))
        self.assertEqual(marks.go_colour(f, (0, 0))[0], 'Heart')

    def test_the_limits_of_the_ring_are_pinned(self):
        def read(heart, fire, other):
            shares = dict(Light=other, Wood=0.0, Water=0.0, Dark=0.0, Heart=heart, Fire=fire, n=500)
            with mock.patch.object(marks, 'ring_shares', lambda f, x, y: shares):
                return marks.go_ring_colour(self.A, 0, 0)[0]
        self.assertEqual(read(0.34, 0.50, 0.17), 'Heart')   # the pale Heart of the recording
        self.assertEqual(read(0.28, 0.50, 0.0), 'Heart')
        self.assertIsNone(read(0.27, 0.60, 0.0))            # Heart band under the limit (a Dark rim has 0.23 at most)
        self.assertIsNone(read(0.30, 0.40, 0.0))            # Heart and Fire band together under 0.75
        self.assertEqual(read(0.30, 0.45, 0.20), 'Heart')
        self.assertIsNone(read(0.30, 0.45, 0.21))           # another colour above 0.20
        self.assertIsNone(read(0.0, 0.99, 0.0))             # a Fire rim: no Heart band: never Heart
        with mock.patch.object(marks, 'ring_shares', lambda f, x, y: None):
            self.assertIsNone(marks.go_ring_colour(self.A, 0, 0)[0])

    def test_the_veto_reads_the_ring_too_and_refuses_when_it_is_gone(self):
        exempt = {(0, 0): 'Heart', (5, 4): 'Heart'}
        board = marks.board(self.A)
        self.assertIsNone(marked_board.check(board, self.B, ((0, 0), (5, 4)), exempt))
        lost = frame('free-b28-b', under_the_plate(plain_rune('w')))
        self.assertRegex(marked_board.check(board, lost, ((0, 0), (5, 4)), exempt) or '', r'colour under the GO mark at \(0, 0\) reads')


PAIRS = {'arena-c5w2': dict(go=(2, 2), end=(4, 3), names=('Light', 'Fire')), 'free-b28': dict(go=(0, 0), end=(5, 4), names=('Heart', 'Heart'))}
DISC = (np.hypot(*np.mgrid[:90, :90] - 45) <= 30)


def rune_under(kind, where, donor):
    """A change of a frame: a real rune DONOR (90x90) under the mark of KIND ('go': the white plate of the tag stays on it; 'end': the sparks stay, only the middle of the gem, radius 30, is the donor's) at WHERE."""
    def change(out):
        original = out[cell(*where)].copy()
        if kind == 'go':
            hsv = cv2.cvtColor(original, cv2.COLOR_BGR2HSV)
            plate = (hsv[..., 1] < 40) & (hsv[..., 2] > 235)
            out[cell(*where)] = donor
            out[cell(*where)][plate] = original[plate]
        else:
            out[cell(*where)][DISC] = donor[DISC]
    return change


class WrongColourUnderMarks(unittest.TestCase):
    """The dangerous direction: a wrong colour planned under a mark (the plan then starts or ends on a false rune). A real rune of every colour (taken from the plain board, 6 colours, Dark and Heart
    among them) is put under the GO plate and under the END sparks of the real frames of two sends: the tool reads that colour or stops; it never keeps the colour that stood there before, and the
    veto of a planning capture against the live capture with another rune under a mark refuses."""

    def test_the_tool_reads_the_rune_that_is_there_or_stops(self):
        for name, info in PAIRS.items():
            for kind, where, was in (('go', info['go'], info['names'][0]), ('end', info['end'], info['names'][1])):
                for letter in 'wfgldh':
                    with self.subTest(f'{name} {kind} {NAMES[letter]}'):
                        f = frame(f'{name}-a', rune_under(kind, where, plain_rune(letter)))
                        self.assertEqual((marks.find_go(f), marks.find_end(f)), (info['go'], info['end']))
                        try:
                            got = turn.mark_info(f, [], more=lambda f=f: [f, f])
                        except turn.Stop:
                            continue
                        self.assertEqual(got['exempt'][where], NAMES[letter])
                        if NAMES[letter] != was:
                            self.assertNotEqual(got['exempt'][where], was)

    def test_another_rune_under_a_mark_on_the_capture_before_the_touch_is_refused_by_the_veto(self):
        for name, info in PAIRS.items():
            planning, live = frame(f'{name}-a'), frame(f'{name}-b')
            exempt = {info['go']: marked_board.colour_under(planning, 'go', info['go']), info['end']: marked_board.colour_under(planning, 'end', info['end'])}
            self.assertIsNone(marked_board.check(marks.board(planning), live, (info['go'], info['end']), exempt))
            for kind, where, was in (('go', info['go'], info['names'][0]), ('end', info['end'], info['names'][1])):
                for letter in 'wfgldh':
                    if NAMES[letter] == was:
                        continue
                    with self.subTest(f'{name} {kind} {NAMES[letter]} instead of {was}'):
                        problem = marked_board.check(marks.board(planning), frame(f'{name}-b', rune_under(kind, where, plain_rune(letter))), (info['go'], info['end']), exempt)
                        self.assertIsNotNone(problem)


class MarkMisread(unittest.TestCase):
    """GO taken for END or END for GO: the two mark cells swapped on the frame (the plate and the sparks change places). The veto against the planning capture of the other order refuses (a route
    that starts on the END cell is never sent). The planning side reads the marks from the picture and has no second source to swap; the frame with swapped cells is no real picture (the sparks
    stay round the old place), so the planning is not judged here."""
    def swapped(self, name):
        info = PAIRS[name]

        def change(out):
            go_cell, end_cell = out[cell(*info['go'])].copy(), out[cell(*info['end'])].copy()
            out[cell(*info['go'])], out[cell(*info['end'])] = end_cell, go_cell
        return frame(f'{name}-a', change), info

    def test_the_veto_refuses_the_other_order(self):
        for name in PAIRS:
            f, info = self.swapped(name)
            planning = frame(f'{name}-a')
            exempt = {info['go']: marked_board.colour_under(planning, 'go', info['go']), info['end']: marked_board.colour_under(planning, 'end', info['end'])}
            self.assertIn('the GO tag is', marked_board.check(marks.board(planning), f, (info['go'], info['end']), exempt) or '')


def raw(f):
    return cv2.cvtColor(f, cv2.COLOR_BGR2RGB).tobytes()


class SpinShVeto(unittest.TestCase):
    """spin_one.run on the pair free-b28 (a: planning captures, b: the capture before the touch) against the fake phone."""
    FLAGS = ['--search-ms=0', '--search-states=200000']

    def run_tool(self, live, execute=None):
        scene = fake_device.Scene('x', pre=[raw(frame('free-b28-a')), raw(frame('free-b28-b')), raw(frame('free-b28-a'))], gate=raw(live), post=None)
        dev = fake_device.FakeDevice([scene], advance_on_drag=False)
        import spin_one
        out = io.StringIO()
        with tempfile.TemporaryDirectory() as tmp, dev.installed(), fake_device.environment('FAKE0001'), contextlib.redirect_stdout(out), contextlib.redirect_stderr(out):
            patches = [mock.patch.object(spin_one.drag, 'execute_plan', execute)] if execute else []
            with contextlib.ExitStack() as stack:
                for p in patches:
                    stack.enter_context(p)
                try:
                    code = spin_one.run(Path(tmp), 'x', list(self.FLAGS))
                except fake_device.RecordingEnded:
                    code = 'ended' if any(d.events for d in dev.drags) else 'ended without a touch'
                except (OSError, ValueError, turn.Stop, subprocess.SubprocessError) as error:
                    code = f'stop: {error}'
            log = (Path(tmp) / 'actions.log').read_text(encoding='utf-8') if (Path(tmp) / 'actions.log').is_file() else ''
        return code, log, dev

    def veto_of_the_tool(self):
        """The frame_veto that spin_one._run builds, caught from the call of drag.execute_plan (the real planning ran before it)."""
        seen = {}

        def execute(adb, folder, ref, plan, path, before, **kw):
            seen.update(kw, path=path, before=before, plan=plan.read_text(encoding='utf-8-sig'))
            return 0
        code, log, dev = self.run_tool(frame('free-b28-b'), execute)
        self.assertEqual(code, 0, (code, log[-400:]))
        self.assertIn('frame_veto', seen)
        return seen

    def test_the_pair_is_planned_and_passes_to_the_touch(self):
        code, log, dev = self.run_tool(frame('free-b28-b'))
        self.assertEqual(code, 'ended', (code, log[-500:]))   # the recording ends after the release: the touch-down was written
        self.assertTrue(any(d.events for d in dev.drags))
        self.assertNotIn('GO/END board changed', log)

    def test_a_changed_board_on_the_capture_before_the_touch_is_refused_before_the_touch(self):
        code, log, dev = self.run_tool(frame('free-b28-b', lambda out: out.__setitem__(cell(3, 3), plain_rune('w'))))
        self.assertEqual(code, 1, (code, log[-400:]))
        self.assertFalse(any(d.events for d in dev.drags))   # the gate of drag.py refuses first (`Board comparison refused`); the veto of the tool itself is judged in the next test

    def test_the_veto_function_itself_refuses_what_marked_board_refuses(self):
        seen = self.veto_of_the_tool()
        veto = seen['frame_veto']
        veto(frame('free-b28-b'))   # the other capture of the pair: no exception
        import drag
        changes = {
            'a rune in a far cell': lambda out: out.__setitem__(cell(3, 3), plain_rune('w')),
            'the GO tag is gone': lambda out: out.__setitem__(cell(0, 0), plain_rune('h')),
            'another colour under GO': under_the_plate(plain_rune('w')),
        }
        for what, change in changes.items():
            with self.subTest(what):
                with self.assertRaisesRegex(drag.GuardRefusal, 'The GO/END board changed after planning'):
                    veto(frame('free-b28-b', change))


TAGS = ROOT / 'phone/tools/fixtures/goend-110'


def tag_donor(name):
    return cv2.imread(str(TAGS / f'{name}.png'))


def tag_mask(donor):
    """The plate and the burst of a real GO cell (plain Fire rune under it): the white plate and the green and yellow sparks (hue 28 to 100, S 100, V 150), grown by 3 px. The red of the rune is not taken."""
    hsv = cv2.cvtColor(donor, cv2.COLOR_BGR2HSV).astype(int)
    plate = ((hsv[..., 1] < 40) & (hsv[..., 2] > 235)).astype(np.uint8)
    burst = ((hsv[..., 0] >= 28) & (hsv[..., 0] <= 100) & (hsv[..., 1] >= 100) & (hsv[..., 2] >= 150)).astype(np.uint8)
    grow = np.ones((3, 3), np.uint8)
    return (cv2.dilate(plate, grow) | cv2.dilate(burst, grow)).astype(bool)


def with_the_tag(out, where, donor):
    """OUT with the plate and the burst of DONOR pasted on the cell WHERE (a real rune stays under them)."""
    mask = tag_mask(donor)
    out[cell(*where)][mask] = donor[mask]
    return out


class RingAgreesWithTheReaders(unittest.TestCase):
    """Review 110, Medium 1: under a GO tag a `median` or `vote` colour is an answer only when the ring of the gem supports THAT colour; a ring that names another colour than the median (or is too
    thin to say) is NO ANSWER. On a pale Heart the median reader sees only the green burst (the Wood and Light bands). The rule is in marks.go_colour, which turn.mark_info and the veto
    (marked_board.colour_under) read through. The gate (PreTouch._colour_agrees) asks the same ring for a colour of the hue."""
    PALE = ((3, 2), (5, 2), (0, 4), (1, 4))   # real pale enhanced Hearts of the board free-b28 (the crops of order 108)

    def test_the_real_go_tag_on_real_pale_hearts_reads_heart_or_nothing(self):
        for source in ('free-b28-a', 'free-b28-b'):
            for where in self.PALE:
                for tag in ('tag-b29-s1', 'tag-b29-s4', 'tag-b29-s7'):
                    with self.subTest(f'{source} {where} {tag}'):
                        f = with_the_tag(frame(source), where, tag_donor(tag))
                        name, how = marks.go_colour(f, where)
                        self.assertIn(name, ('Heart', None), (name, how))

    def test_the_median_reader_alone_does_read_a_wrong_colour_there(self):
        """The reader that go_colour asks first is wrong on these pasted tags (that is why the ring must be asked): Light on the phase s4 of the burst, Fire where the red of the donor leaks in."""
        seen = set()
        for where in self.PALE:
            for tag in ('tag-b29-s1', 'tag-b29-s4', 'tag-b29-s7'):
                f = with_the_tag(frame('free-b28-a'), where, tag_donor(tag))
                seen.add(marks.base_colour(f, *where, tag=True))
        self.assertTrue(seen & {'Light', 'Wood', 'Fire'}, seen)
        self.assertNotIn('Heart', seen - {None})

    def gate(self, letter):
        """'ok' or the refusal of the gate for the plan letter LETTER at the GO cell 0,0 of the board A (a badge board)."""
        pre = special_cells.PreTouch(None, review=None, inspector=lambda f: [], route=[(0, 0), (1, 0)], plan_text='')
        pre.letters = {(0, 0): letter}
        try:
            pre._colour_agrees(self.A, (0, 0), tag=True, plan_trust=True)
        except special_cells.Refused as refused:
            return str(refused)
        return 'ok'

    def test_a_median_colour_that_the_ring_does_not_support_is_no_answer_in_the_three_places(self):
        """The real pale Heart under the real GO tag (free-b28), with the median reader forced to say Wood (150 pixels of the burst, the case of the review): no answer in go_colour, mark_info,
        colour_under and the veto, and the gate refuses a typed plan with that letter (round 2, Low: it passed); with the true reading restored the same frames pass."""
        a, b = self.A, self.B
        real = marks.base_colour
        for forced in ('Wood', 'Light'):
            with self.subTest(forced):
                def say(frame_, x, y, *args, _name=forced, **kw):
                    return _name if kw.get('tag') else real(frame_, x, y, *args, **kw)
                with mock.patch.object(marks, 'base_colour', say):
                    self.assertEqual(marks.go_colour(a, (0, 0))[0], None)
                    self.assertTrue(marks.go_colour(a, (0, 0))[1].startswith('ring_refuses'))
                    self.assertIsNone(marked_board.colour_under(a, 'go', (0, 0)))
                    with self.assertRaisesRegex(turn.Stop, rf'^mark_colour_unreadable:0,0: ring_refuses the median colour {forced}: the ring of the rune shows \w+ \(0\.\d\d\) and {forced} only 0\.\d\d'):   # round 2, Low: the numbers
                        turn.mark_info(a, [], more=lambda: [b, a])
                    self.assertRegex(self.gate(turn.LETTER[forced]), rf'^The colour under the GO tag at \(0, 0\) is not sure: the hue says {forced}, but the ring of the rune shows')
                    exempt = {(0, 0): 'Heart', (5, 4): 'Heart'}
                    self.assertRegex(marked_board.check(marks.board(a), b, ((0, 0), (5, 4)), exempt) or '', r'colour under the GO mark at \(0, 0\) reads')
        self.assertEqual(marks.go_colour(a, (0, 0)), ('Heart', 'ring'))
        self.assertEqual(turn.mark_info(a, [], more=lambda: [b, a])['exempt'][(0, 0)], 'Heart')
        self.assertEqual(self.gate('h'), 'ok')
        for extra, words in (([], 'there is no further capture'), ([np.zeros_like(a)], 'a further capture does not show the same')):
            with self.assertRaisesRegex(turn.Stop, f'^mark_colour_unreadable:0,0: only the ring of the rune names a colour.*{words}'):
                turn.mark_info(a, [], more=lambda: extra)

    def test_a_vote_that_the_ring_does_not_support_is_no_answer_too(self):
        real = marks.read_cell
        with mock.patch.object(marks, 'base_colour', lambda *a, **k: None), mock.patch.object(marks, 'read_cell', lambda f, x, y: ('Wood', 0.9) if (x, y) == (0, 0) else real(f, x, y)):
            name, how = marks.go_colour(self.A, (0, 0))
            self.assertIsNone(name)
            self.assertIn('vote colour Wood', how)

    def test_the_ring_must_have_pixels_for_a_median_colour(self):
        """A median colour with a ring too thin to judge (fewer than RING_PIXELS saturated pixels) is no answer."""
        with mock.patch.object(marks, 'base_colour', lambda *a, **k: 'Heart'), mock.patch.object(marks, 'ring_shares', lambda f, x, y: None):
            self.assertIsNone(marks.go_colour(self.A, (0, 0))[0])

    def test_a_median_colour_with_ring_support_is_kept(self):
        """The recorded GO cells that the median reads (b_goend: Wood, b_goend29: Fire, 111 of 111 in the review) keep their colour: a plain rune under a GO plate."""
        for letter in 'wfgldh':
            f = frame('free-b28-a', under_the_plate(plain_rune(letter)))
            name, how = marks.go_colour(f, (0, 0))
            self.assertEqual((name, how), (NAMES[letter], how))
            self.assertIn(how, ('median', 'vote'))

    def test_real_fire_cells_that_the_ring_alone_calls_heart_are_never_planned_as_heart(self):
        """The ring names Heart on real Fire cells (lightning or frost at the rim: Heart 0.34 to 0.47 against a Fire band of 0.34 to 0.55). It is the only cue on the path of the ring, so this is the
        limit of that path (see the comment of GO_RING_HEART_MIN): what keeps the Fire cells safe is that the median and the vote read first. With the GO tag on them: Fire or no answer, never Heart."""
        for name in ('fire-ring-m32', 'fire-ring-a5', 'fire-ring-m376a', 'fire-ring-m376b'):
            rune = tag_donor(name)
            out = np.zeros((1170, 540, 3), np.uint8)
            out[cell(0, 0)] = rune
            self.assertEqual(marks.go_ring_colour(out, 0, 0)[0], 'Heart', name)   # the bare cell: the ring says Heart (documented limit)
            for tag in ('tag-b29-s1', 'tag-b29-s4', 'tag-b29-s7'):
                with self.subTest(f'{name} {tag}'):
                    f = with_the_tag(out.copy(), (0, 0), tag_donor(tag))
                    self.assertNotEqual(marks.go_colour(f, (0, 0))[0], 'Heart')

    A, B = frame('free-b28-a'), frame('free-b28-b')



if __name__ == '__main__':
    unittest.main()
