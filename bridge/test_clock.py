"""Work order 130 (issue #84): the bridge asks the real clock only where clock.REAL says so and why. No service, no recording, no device: it reads the source of bridge/ and tries the two clocks."""
import ast
from pathlib import Path
import re
import sys
import time
import unittest

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))
import clock  # noqa: E402

CLOCKS = {'time', 'datetime'}   # the modules (and the class) that know the real time


def calls(source):
    """[(name, line)] of everything in SOURCE that depends on the real time: `time.X` and `datetime.X`, names imported from them, getattr(time, ...), a Timer, and a time limit of a wait (`timeout=` that is not None, settimeout, a class with a `timeout`)."""
    tree, found, names = ast.parse(source), [], {}
    for node in ast.walk(tree):
        if isinstance(node, ast.Import):
            for a in node.names:
                if a.name in CLOCKS and a.asname:
                    names[a.asname] = a.name
        elif isinstance(node, ast.ImportFrom) and node.module in CLOCKS:
            for a in node.names:
                if a.name not in ('datetime', 'timedelta', 'timezone'):   # the class `datetime` counts where it is asked
                    found.append((f'from {node.module} import {a.name}', node.lineno))
    for node in ast.walk(tree):
        if isinstance(node, ast.Attribute) and isinstance(node.value, ast.Name) and names.get(node.value.id, node.value.id) in CLOCKS:
            found.append((f'{names.get(node.value.id, node.value.id)}.{node.attr}', node.lineno))
        elif isinstance(node, ast.Call):
            called = node.func.id if isinstance(node.func, ast.Name) else getattr(node.func, 'attr', '')
            if called == 'getattr' and node.args and isinstance(node.args[0], ast.Name) and node.args[0].id in CLOCKS:
                found.append((f'getattr({node.args[0].id})', node.lineno))
            if called == 'Timer':
                found.append(('Timer', node.lineno))
            if called == 'settimeout' or any(k.arg == 'timeout' and not (isinstance(k.value, ast.Constant) and k.value.value is None) for k in node.keywords):
                found.append(('timeout=', node.lineno))
        elif isinstance(node, ast.Assign) and any(isinstance(t, ast.Name) and t.id == 'timeout' for t in node.targets):
            found.append(('timeout=', node.lineno))
    return found


class Source(unittest.TestCase):
    def files(self):
        return [p for p in sorted(HERE.glob('*.py')) if not p.name.startswith('test_')]

    def test_every_real_clock_has_its_reason(self):
        self.assertGreater(len(self.files()), 15)
        seen = set()
        for path in self.files():
            for name, line in calls(path.read_text(encoding='utf-8')):
                self.assertIn((path.name, name), clock.REAL, f'{path.name}:{line} asks the real clock. A rule about an age or a time limit takes the clock of its Bridge; anything else needs its reason in clock.REAL')
                seen.add((path.name, name))
        self.assertEqual(set(clock.REAL) - seen, set(), 'clock.REAL names what is not there any more')
        self.assertTrue(all(len(why) > 10 for why in clock.REAL.values()))

    def test_the_rules_have_no_real_clock(self):
        """The two files with the age rules: what is left is a stopwatch, the time of day in a log, and a file name."""
        for name, allowed in (('core.py', {'time.perf_counter', 'time.time_ns', 'datetime.now', 'timeout='}), ('seam.py', {'getattr(time)'}), ('server.py', {'timeout='})):
            self.assertEqual({call for call, _ in calls((HERE / name).read_text(encoding='utf-8'))}, allowed, name)
        core = (HERE / 'core.py').read_text(encoding='utf-8')
        self.assertEqual(re.findall(r'^\s*(?:if|elif|while|raise)\b.*perf_counter.*$', core, re.M), [])   # a stopwatch decides nothing

    def test_the_reader_of_the_source_sees_each_way(self):
        for source, wanted in (('import time\ntime.sleep(1)', 'time.sleep'), ('import time as t\nt.monotonic()', 'time.monotonic'), ('from time import monotonic', 'from time import monotonic'),
                               ('from datetime import datetime\ndatetime.now()', 'datetime.now'), ('getattr(time, x)', 'getattr(time)'), ('threading.Timer(3, f)', 'Timer'), ('q.get(timeout=3)', 'timeout='), ('line.settimeout(3)', 'timeout='), ('class A:\n    timeout = 3', 'timeout=')):
            self.assertEqual([name for name, _ in calls(source)], [wanted], source)
        self.assertEqual(calls('q.get(timeout=None)\nself.clock.monotonic()\nfrom datetime import datetime'), [])


class Clocks(unittest.TestCase):
    def test_a_clock_by_hand(self):
        hand = clock.Hand(100.0)
        self.assertEqual([hand.monotonic(), hand.monotonic()], [100.0, 100.0])
        hand.forward(2.5)
        hand.sleep(0.5)
        hand.sleep(-1)
        self.assertEqual((hand.monotonic(), hand.slept), (103.0, 0.5))
        stamps = [hand.stamp() for _ in range(3)]
        self.assertEqual(stamps, sorted(set(stamps)))   # two captures at one moment have two stamps
        self.assertTrue(all(0 < s - 103_000_000_000 < 10 for s in stamps))

    def test_the_clock_of_the_service(self):
        steady = clock.Steady()
        a, b = steady.monotonic(), steady.monotonic()
        self.assertLessEqual(a, b)
        self.assertLess(steady.stamp(), steady.stamp())
        steady.sleep(0)

    def test_the_clock_of_the_service_moves(self):
        """Review 130 (Low): a Steady whose `monotonic` gave one fixed number passed every test. It is the steady clock of the PC itself, and after its own sleep (the wait of a ticket) it shows a
        later time. Not a measurement: the test asks only that the clock is not standing still, so a busy machine cannot fail it."""
        for own, real in ((clock.Steady.monotonic, time.monotonic), (clock.Steady.sleep, time.sleep), (clock.Steady.stamp, time.perf_counter_ns)):
            self.assertIs(own, real)
        steady = clock.Steady()
        began = steady.monotonic()
        steady.sleep(0.05)
        self.assertGreater(steady.monotonic(), began)


if __name__ == '__main__':
    unittest.main()
