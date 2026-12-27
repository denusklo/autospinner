"""Work order 130 (issue #84): the ONE clock of the age and time rules of the bridge.

A rule that counts seconds asks the clock of its Bridge, and nothing else:
  the age of a live frame (3.0 s, drag.send_once), the settle time before a ticket (0.8 s), the time that a plan and a kept frame stay open (180 s), the time stamps against the ticket, the two
  settled frames after a move (1 s), the text of a screen that moves for long (6 s) and the end of the wait after a move (30 s).
drag.py and spin_one.py run inside the service; seam.py puts this clock in the place of their `time`. The running service has `Steady`, the steady clock of this PC, and so have the
tables of replay_client.py and reduced_table.py. The tests and auto_stops.py have `Hand`: it stands still until they move it. So a busy machine cannot change a verdict (Gate.test_another_plan_for_the_same_board failed at 83 percent load: its checks took longer than 3.0 s).

REAL names every call of `time`, `datetime` and every time limit of a process or a thread that stays on the real clock, and why. No rule reads one of them. test_clock.py fails when the bridge
calls the real clock anywhere else.
"""
import time

REAL = {
    ('clock.py', 'time.monotonic'): 'the steady clock of the running service itself (Steady)',
    ('clock.py', 'time.sleep'): 'the same clock: the wait of the ticket in the running service',
    ('clock.py', 'time.perf_counter_ns'): 'time stamps as a phone makes them, for a replay against a running service (Steady.stamp)',
    ('core.py', 'time.perf_counter'): 'a stopwatch: how long each stage of a request took (`ms`) and the search (`search.ms`). Information for the app and the tables; a refusal never reads it',
    ('core.py', 'time.time_ns'): 'the name of a gate file (drag-gate-NUMBER.raw): the time of day, as drag.py names it',
    ('core.py', 'datetime.now'): 'the time of day in the log lines, in bridge.jsonl and in the name of the run folder',
    ('core.py', 'timeout='): 'the wait of 1 s for another request of the same service that still runs (`busy`): two threads, not two frames',
    ('board_pane.py', 'time.sleep'): 'the wait for the lock file of the answer store (20 times 0.05 s at most), which a tool of the PC holds while it writes: another process needs real seconds',
    ('seam.py', 'getattr(time)'): 'what drag.py and spin_one.py ask of `time` besides monotonic, sleep and time_ns. Today one call: time.time() in drag.check_series_fresh, the age of the capture '
                                  'files of a --shocked-series (a file has the time of day, so the real clock is the right one there)',
    ('nodepool.py', 'time.perf_counter'): 'the stopwatch of the node calls (the stages `read` and `solve`)',
    ('nodepool.py', 'Timer'): 'the end of a reader process that hangs: a real process needs real seconds',
    ('nodepool.py', 'timeout='): 'the same for a search and for the end of a process',
    ('server.py', 'timeout='): 'the time limits of the connection (an idle phone, a body that stops): the network',
    ('golden_events.py', 'time.time_ns'): 'the name of a gate file in a temporary folder',
    ('replay_client.py', 'time.perf_counter'): 'the measured time tables (--time, --speeds, --sizes): their purpose is the real time',
    ('replay_client.py', 'time.time_ns'): 'the name of a gate file',
    ('replay_client.py', 'timeout='): 'the limit of the HTTP connection of the test client',
    ('options.py', 'datetime.date'): 'the day on which the typed commands were counted (--recorded --keep), for a text of the page OPTIONS-TABLE.md: the command line only, the service never calls it',
    ('auto_stops.py', 'getattr(time)'): 'the stopwatches and the file names of a service from before work order 130 (--tree): its rules get the clock by hand',
}


class Steady:
    """The clock of the running service."""
    monotonic = staticmethod(time.monotonic)
    sleep = staticmethod(time.sleep)
    stamp = staticmethod(time.perf_counter_ns)   # ns, never the same twice: the time stamp of a capture (the clock of a phone; only durations of the two clocks are compared)


class Hand:
    """A clock that somebody moves by hand. `sleep` moves it too and returns at once; `slept` is the sum of the sleeps."""

    def __init__(self, now=1000.0):
        self.now, self.slept, self.stamps = now, 0.0, 0

    def monotonic(self):
        return self.now

    def forward(self, seconds):
        self.now += seconds

    def sleep(self, seconds):
        self.slept += max(0.0, seconds)
        self.forward(max(0.0, seconds))

    def stamp(self):
        """The time stamp of a capture made now: two captures never have the same one."""
        self.stamps += 1
        return round(self.now * 1e9) + self.stamps
