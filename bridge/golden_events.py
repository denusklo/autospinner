"""Work order 122 (test E1 of the design): the finished event lists of the bridge against the packets that drag.py writes, and the golden file for the tests of the app.

    python bridge/golden_events.py --check      every recorded plan: the event list, written as packets, equals byte for byte (and pause for pause) what drag.send_once writes into a fake stream
    python bridge/golden_events.py --write      writes golden/touch-events.json from a choice of the recorded plans (needs the run folders of the main folder)

golden/touch-events.json (UTF-8, LF), read by test_golden.py and by the JVM tests of the app:

    {"format": 1, "profile": {"name", "steps", "pause_ms", "dwell", "end_hold", "end_rest_ms"},
     "plans": [{"name", "path": ["2,1", ...], "ms", "events": [[ms, "d"|"m"|"u", x, y], ...], "packets": "d 0 450 1510 100\\nc\\n..."}]}

`events` is `touch.events` of a plan or a confirm answer: ms after the DOWN, and x and y in pixels of the 1080x2340 screen (null for "u"). The routes have 1 move or 15 to 120 moves. `packets` is the whole text that MaaTouch gets for this list, in order: one packet for each event.
"""
import argparse
import contextlib
import json
from pathlib import Path
import sys
import tempfile
import time
from unittest.mock import patch

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))
import seam  # noqa: E402  (the import path of the tools)
import core  # noqa: E402
import drag  # noqa: E402
import numpy as np  # noqa: E402
import touch_profile  # noqa: E402

FILE = HERE / 'golden' / 'touch-events.json'
CHOICE = 24


class _Clock:
    """The clock of drag.py without waiting: a sleep moves it."""

    def __init__(self):
        self.now = 100.0
        self.time_ns = time.time_ns

    def monotonic(self):
        return self.now

    def sleep(self, seconds):
        self.now += seconds


class _Stream:
    stdin, returncode = None, 0

    @staticmethod
    def check_status():
        pass


def written(path, profile=None):
    """[(ms after DOWN, packet)] that the real drag.send_once writes for PATH, into a list in the place of the phone."""
    out, clock = [], _Clock()
    # One still screen: the reference and the gate capture. Grey noise: since work order 126 drag.send_once refuses a selection prompt on every capture, and colour noise has a few
    # red pixels at every corner of the cells, which is what the prompt reader counts (20 of 20). The packets do not depend on the picture.
    raw = np.repeat(np.random.default_rng(5).integers(0, 256, drag.RAW_BYTES // 3, np.uint8), 3).tobytes()

    @contextlib.contextmanager
    def stream(_adb, _attempt):
        yield _Stream
    with tempfile.TemporaryDirectory() as tmp, patch.dict('os.environ', dict(TOS_DRAG_SCHEDULE='host', TOS_DRAG_OBSERVER='raw')), patch.object(drag, 'time', clock), patch.object(drag, 'maatouch_stream', stream), \
            patch.object(drag, 'device_ready'), patch.object(drag, 'capture_ready'), patch.object(drag, 'capture_raw', return_value=raw), patch.object(drag, 'observe_board'), \
            patch.object(drag, 'write_packet', lambda _stream, packet: out.append((round((clock.now - 100) * 1000), packet))):
        drag.send_once(('none', seam.SERIAL), path, drag.board(drag.raw_frame(raw)), Path(tmp) / 'gate.raw', drag.Attempt(), log=lambda _: None, profile=profile or touch_profile.named(seam.PROFILE))
    return out


def packets(events):
    """[(ms, packet)] of an event list of the bridge."""
    return [(ms, touch_profile.packet(kind, x, y)) for ms, kind, x, y in events]


def recorded():
    """{path: name of the first plan that has it} of every plan in the run folders that drag.py takes."""
    import replay_session
    root, out = replay_session.data_root(), {}
    for log in sorted([*root.glob('*/actions.log'), *root.glob('*/*/actions.log')]):
        for turn in replay_session.parse_actions(log.parent):
            plan = log.parent / turn.plan
            if turn.plan and plan.is_file():
                with contextlib.suppress(ValueError):
                    out.setdefault(tuple(drag.route(plan.read_text(encoding='utf-8-sig', errors='replace'))), f'{log.parent.relative_to(root).as_posix()}/{turn.name}')
    return out


def entry(name, path):
    touch = core.Bridge._touch(dict(path=path))
    return dict(name=name, path=[f'{x},{y}' for x, y in path], ms=touch['ms'], events=touch['events'], packets=b''.join(p for _, p in written(path)).decode('ascii'))


def choice(plans):
    """CHOICE plans: the shortest and the longest route, and routes spread between them by length."""
    order = sorted(plans, key=lambda path: (len(path), path))
    return [order[round(i * (len(order) - 1) / (CHOICE - 1))] for i in range(CHOICE)]


def main(argv=None):
    p = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter, allow_abbrev=False)
    p.add_argument('--check', action='store_true')
    p.add_argument('--write', action='store_true')
    a = p.parse_args(argv)
    plans = recorded()
    if a.check:
        bad = [name for path, name in plans.items() if packets(core.Bridge._touch(dict(path=path))['events']) != written(path)]
        print(f'recorded plans with different paths: {len(plans)}, moves {min(map(len, plans)) - 1} to {max(map(len, plans)) - 1}; packets and pauses equal: {len(plans) - len(bad)}; different: {bad}')
        return 1 if bad else 0
    if a.write:
        profile = touch_profile.named(seam.PROFILE)
        head = dict(format=1, profile={k: getattr(profile, k) for k in ('name', 'steps', 'pause_ms', 'dwell', 'end_hold', 'end_rest_ms')})
        FILE.parent.mkdir(exist_ok=True)
        rows = ',\n'.join(json.dumps(entry(plans[path], path), separators=(',', ':')) for path in choice(plans))
        FILE.write_text(json.dumps(head)[:-1] + ', "plans": [\n' + rows + '\n]}\n', encoding='utf-8', newline='\n')
        print(f'{FILE.name}: {CHOICE} plans, {FILE.stat().st_size} bytes')
    return 0


if __name__ == '__main__':
    sys.exit(main())
