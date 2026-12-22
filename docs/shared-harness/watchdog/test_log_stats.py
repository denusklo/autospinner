"""Status: COMPLETE
Tests of log_stats.py (work order 113, issue #61): the count of the reports of the pane watchdog, the quick resumes (possible false alarms), the wait of a pane, and the delay of
the commander's first answer from a session file. Small synthetic logs: no real log, no herdr, no phone.
Run: python docs/shared-harness/watchdog/test_log_stats.py
"""
import contextlib
import io
import json
from datetime import datetime
from pathlib import Path
import tempfile
import unittest

import log_stats as ls

LOG = """2026-12-17 10:00:00 pB stopped working at 10:00;
2026-12-17 10:05:00 pC stopped working at 10:05; pB is idle and its screen changed since the last report (10:05): a question or a result may wait;
2026-12-17 10:20:00 pC has waited 10 min since 10:05 (idle, the same screen: a plan, a HAND or a question may be waiting for you; this is the one repeat);
2026-12-17 11:00:00 job merge-x ended: exit 0, last line "HARNESS_CHECK PASS";
2026-12-17 11:01:00 job full-y lost: no heartbeat for 3 min, its wrapper may have been killed; last line "x";
2026-12-17 11:30:00 pB has been inside one command for 20 min;
2026-12-18 09:00:00 pD stopped working at 09:00;
not a stamped line
"""
DEBUG = """2026-12-17 09:59:50 pB working -> idle
2026-12-17 10:00:08 pB idle -> working
2026-12-17 10:05:00 pC working -> idle
2026-12-17 10:05:00 pB working -> idle
2026-12-17 10:09:00 pB idle -> working
2026-12-17 12:00:00 pC idle -> working
2026-12-18 09:00:00 pD working -> idle
"""


def parse(text):
    out = []
    for line in text.splitlines():
        m = ls.STAMP.match(line)
        if m:
            out.append((ls.when(m.group(1)), m.group(2)))
    return out


class Counts(unittest.TestCase):
    def setUp(self):
        self.r = ls.analyse(parse(LOG), parse(DEBUG))

    def test_reports_by_kind(self):
        self.assertEqual(self.r['reports'], dict(stopped=3, changed=1, long=1, repeat=1, job_ended=1, job_lost=1))
        self.assertEqual(self.r['total'], 8)

    def test_waits_and_quick_resumes(self):
        # judged: pB 10:00 (+8 s), pC 10:05 (+115 min), pB changed 10:05 (+4 min); pD 09:00 has no later work
        self.assertEqual((self.r['judged'], self.r['no_later_work']), (3, 1))
        self.assertEqual(self.r['quick'], 1)
        self.assertEqual(self.r['quick_list'][0]['pane'], 'pB')
        self.assertEqual(self.r['quick_list'][0]['wait_s'], 8)
        self.assertEqual(self.r['within_60_s'], 1)
        self.assertEqual(self.r['over_10_min'], 1)
        self.assertEqual(self.r['repeated'], 1)

    def test_the_range_is_by_day(self):
        r = ls.analyse(parse(LOG), parse(DEBUG), since=datetime(2026, 12, 18))
        self.assertEqual(r['total'], 1)
        r = ls.analyse(parse(LOG), parse(DEBUG), until=datetime(2026, 12, 18))
        self.assertEqual(r['reports']['stopped'], 2)

    def test_the_quick_limit_can_change(self):
        self.assertEqual(ls.analyse(parse(LOG), parse(DEBUG), quick_s=5)['quick'], 0)

    def test_render_says_that_the_wait_is_a_proxy(self):
        text = ls.render(self.r)
        self.assertIn('QUICK', text)
        self.assertIn('proxy', text)
        self.assertIn('possible false alarms', text)

    def test_an_empty_range_renders(self):
        r = ls.analyse([], [])
        self.assertEqual(r['total'], 0)
        self.assertIn('no stop report', ls.render(r))


def entry(stamp, role, text):
    return json.dumps({'type': 'message', 'timestamp': stamp, 'message': {'role': role, 'content': [{'type': 'text', 'text': text}]}})


class Session(unittest.TestCase):
    def file(self, *rows):
        holder = tempfile.TemporaryDirectory()
        self.addCleanup(holder.cleanup)
        path = Path(holder.name) / 's.jsonl'
        path.write_text('\n'.join(rows) + '\n', encoding='utf-8')
        return path

    def test_the_delay_to_the_first_answer(self):
        path = self.file(
            json.dumps({'type': 'session', 'timestamp': '2026-12-20T06:00:00.000Z'}),
            entry('2026-12-20T06:08:39.000Z', 'user', 'WATCHDOG: job x ended: exit 0; check these panes now'),
            entry('2026-12-20T06:08:44.000Z', 'assistant', 'ok'),
            entry('2026-12-20T06:08:45.000Z', 'assistant', 'second'),
            entry('2026-12-20T06:10:00.000Z', 'user', 'a normal user message'),
            entry('2026-12-20T06:10:02.000Z', 'assistant', 'answer'),
            entry('2026-12-20T06:20:00.000Z', 'user', 'WATCHDOG: pB stopped working at 06:20;'),
            entry('2026-12-20T06:21:10.000Z', 'assistant', 'late'),
            '{broken json')
        found = ls.session_delays(path)
        self.assertEqual([round(d) for _, d in found], [5, 70])
        s = ls.session_summary(found)
        self.assertEqual((s['count'], s['max_s'], s['over_30_s']), (2, 70.0, 1))

    def test_a_message_with_a_plain_string_and_a_missing_file(self):
        path = self.file(json.dumps({'type': 'message', 'timestamp': '2026-12-20T06:00:00Z', 'message': {'role': 'user', 'content': 'WATCHDOG: x'}}),
                         entry('2026-12-20T06:00:03Z', 'assistant', 'hi'))
        self.assertEqual([round(d) for _, d in ls.session_delays(path)], [3])
        self.assertEqual(ls.session_delays(path.with_name('missing.jsonl')), [])
        self.assertIsNone(ls.session_summary([]))

    def test_a_message_without_an_answer_is_not_counted(self):
        path = self.file(entry('2026-12-20T06:00:00.000Z', 'user', 'WATCHDOG: x'))
        self.assertEqual(ls.session_delays(path), [])


class Cli(unittest.TestCase):
    def test_main_reads_the_folder_and_json_works(self):
        with tempfile.TemporaryDirectory() as tmp:
            (Path(tmp) / 'log.txt').write_text(LOG, encoding='utf-8')
            (Path(tmp) / 'debug.txt').write_text(DEBUG, encoding='utf-8')
            out = io.StringIO()
            with contextlib.redirect_stdout(out):
                self.assertEqual(ls.main(['--dir', tmp, '--json']), 0)
            self.assertEqual(json.loads(out.getvalue())['total'], 8)
            out = io.StringIO()
            with contextlib.redirect_stdout(out):
                self.assertEqual(ls.main(['--dir', tmp, '--since', '2026-12-17']), 0)
            self.assertIn('8 reports', out.getvalue())

    def test_a_missing_log_is_exit_2(self):
        with tempfile.TemporaryDirectory() as tmp, contextlib.redirect_stderr(io.StringIO()):
            self.assertEqual(ls.main(['--dir', tmp]), 2)


if __name__ == '__main__':
    unittest.main()
