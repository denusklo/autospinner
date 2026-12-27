"""Issue #98: drag.capture_raw returns the picture when its last byte is there, and it leaves no process behind. No device: a small program stands in for adb, and a real shell runs the line of the phone
with a program `screenrecord` that writes one picture and then waits, as the recorder does on a still screen."""
import os
from pathlib import Path
from shutil import which
import signal
import subprocess
import sys
import tempfile
import time
import unittest
from unittest.mock import patch

import drag

PICTURE = (bytes(range(256)) * 9000)[:drag.RAW_BYTES]
ADB = '''import sys, time
size, code, stay = map(int, sys.argv[1:4])
sys.stdout.buffer.write((bytes(range(256)) * 9000)[:size]); sys.stdout.buffer.flush()
if stay: time.sleep(600)
sys.exit(code)
'''
RECORDER = '''#!/bin/sh
trap 'exit 0' INT
echo $$ > "$HERE/recorder.pid"
cat "$HERE/picture"
while :; do sleep 0.2; done
'''   # screenrecord looks each 250 ms if it got SIGINT, on a still screen too


class Capture(unittest.TestCase):
    def setUp(self):
        folder = tempfile.TemporaryDirectory(ignore_cleanup_errors=True)
        self.addCleanup(folder.cleanup)
        self.here, self.children, real = Path(folder.name), [], subprocess.Popen
        (self.here / 'adb.py').write_text(ADB, encoding='utf-8')

        def start(*args, **kw):
            self.children.append(real(*args, **kw))
            return self.children[-1]
        for target in (patch.object(drag.sp, 'Popen', start), patch.dict(os.environ)):
            target.start()
            self.addCleanup(target.stop)
        os.environ.pop('TOS_FAKE_SESSION', None)

    def adb(self, size=drag.RAW_BYTES, code=0, stay=False):
        return [sys.executable, str(self.here / 'adb.py'), str(size), str(code), str(int(stay))]

    def ended(self):
        self.assertEqual([child.poll() is not None for child in self.children], [True])

    def test_a_line_that_stays_open_after_the_picture_does_not_hold_it_back(self):
        """The line ends after 600 s. With the old code the capture ended here with TimeoutExpired."""
        self.assertEqual(drag.capture_raw(self.adb(len(PICTURE), stay=True), time.monotonic() + 20), PICTURE)
        self.ended()

    def test_a_short_picture_is_refused_as_before(self):
        with self.assertRaisesRegex(ValueError, 'Expected 1895400 raw RGB bytes, got 1895399'):
            drag.raw_frame(drag.capture_raw(self.adb(drag.RAW_BYTES - 1)))
        self.ended()

    def test_an_adb_that_fails_raises_as_before(self):
        with self.assertRaises(subprocess.CalledProcessError):   # device offline
            drag.capture_raw(self.adb(0, code=1))
        self.ended()

    def test_a_picture_that_does_not_come_in_time_ends_the_child_too(self):
        with self.assertRaises(subprocess.TimeoutExpired):
            drag.take_frame(self.adb(1000, stay=True), 1)
        self.ended()

    @unittest.skipUnless(which('bash'), 'no bash')
    def test_the_line_of_the_phone_stops_its_own_recorder_and_no_other(self):
        # A test run that a shell started in the background ignores SIGINT, its children inherit that, and a shell script cannot trap an ignored signal. screenrecord sets a handler of its own.
        self.addCleanup(signal.signal, signal.SIGINT, signal.signal(signal.SIGINT, signal.default_int_handler))
        (self.here / 'picture').write_bytes(PICTURE)
        (self.here / 'screenrecord').write_bytes(RECORDER.encode())
        (self.here / 'screenrecord').chmod(0o755)
        shell, here = [which('bash'), '--noprofile', '--norc', '-c'], 'HERE=$(cd "$0" && pwd); export HERE PATH="$HERE:$PATH"; '

        def run(script):
            return subprocess.run([*shell, here + script, str(self.here)], capture_output=True, text=True, timeout=60).stdout.strip()
        other = run('sleep 600 > /dev/null 2>&1 & echo $!')
        self.assertEqual(drag.take_frame([*shell, here + drag.FRAME_COMMAND, str(self.here)], 60), PICTURE)
        gone = 'p=$(cat "$HERE/recorder.pid"); n=0; while kill -0 $p 2>/dev/null && [ $n -lt 200 ]; do sleep 0.1; n=$((n+1)); done; kill -0 $p 2>/dev/null && echo alive || echo gone'
        self.assertEqual(run(gone), 'gone')
        self.assertEqual(run(f'kill -0 {other} && echo alive; kill {other}'), 'alive')


if __name__ == '__main__':
    unittest.main()
