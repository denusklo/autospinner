#!/usr/bin/env python3
"""Status: COMPLETE
Purpose: tells the commander pane when a worker pane (a pi agent in Herdr) needs a look. Work order 86 (E): the tracked copy of the live script
         C:\\tmp\\watchdog\\watchdog.sh, with the blind spot closed.

What it reports to the commander pane (one `herdr agent prompt` per poll, the messages joined):
  1. a pane that STOPPED WORKING between two polls (working -> idle), after a re-check of SETTLE seconds (the old rule, unchanged);
  2. NEW (work order 86): a pane that is IDLE now and whose visible text (hash of the last LINES lines) is not the text of the last report, ONCE per
     change. The old rule saw only a working -> idle edge BETWEEN two polls: a pane that worked for less than one poll interval and stopped with a
     question was never reported (35 minutes lost on 2026-12-14). A pane seen for the first time only sets the baseline (no report);
  3. a pane inside ONE command for LONG_MIN minutes or more ("Elapsed Nm" in its visible text), once per LONG_MIN-minute step (unchanged).
It never reports the commander's own pane (ME), and a pane that is not a pi agent of the workspace prefix.

Usage:   python watchdog.py COMMANDER_PANE [--dir DIR] [--interval 40] [--settle 20] [--lines 20] [--long-min 20] [--prefix w1:] [--once]
Stop:    touch DIR/STOP      (watchdog.sh removes it at start)
State:   DIR/state.json (per pane: last state, last reported text hash, last long-command step), DIR/log.txt (messages), DIR/debug.txt (state changes).
Install: see docs/shared-harness/watchdog/README.md. Tests: test_watchdog.py (a fake Herdr, no herdr needed).
"""
import argparse
import hashlib
import json
import os
import re
import subprocess
import sys
import time
from datetime import datetime
from pathlib import Path

ANSI = re.compile(r'\x1b\[[0-9;?]*[A-Za-z]')
ELAPSED = re.compile(r'Elapsed (\d+)m')


class Herdr:
    """The four herdr commands of the live script, through one runner (a test gives a fake runner)."""

    def __init__(self, binary=None, run=None):
        self.binary = binary or os.environ.get('HERDR_BIN') or 'herdr'
        self.run = run or self._run

    def _run(self, args):
        try:
            done = subprocess.run([self.binary, *args], capture_output=True, text=True, encoding='utf-8', errors='replace', timeout=60)
        except (OSError, subprocess.SubprocessError):
            return None
        return done.stdout if done.returncode == 0 else None   # None = the command failed (an empty answer of a command that worked is '')

    def panes(self, prefix):
        """Ids of the pi agents of the workspace (pane id starts with PREFIX)."""
        try:
            data = json.loads(self.run(['pane', 'list']) or '{}')
            return [p['pane_id'] for p in data['result']['panes'] if str(p.get('pane_id', '')).startswith(prefix) and p.get('agent') == 'pi']
        except (ValueError, KeyError, TypeError):
            return []

    def status(self, pane):
        try:
            return json.loads(self.run(['agent', 'get', pane]) or '{}')['result']['agent']['agent_status']
        except (ValueError, KeyError, TypeError):
            return ''

    def read(self, pane, lines):
        return self.run(['pane', 'read', pane, '--source', 'visible', '--lines', str(lines)]) or ''

    def prompt(self, pane, text):
        """True when herdr took the prompt (review 86 round 2: a failed prompt must not use up the report)."""
        return self.run(['agent', 'prompt', pane, text]) is not None


def clean(text):
    return [ANSI.sub('', line).rstrip() for line in str(text).splitlines()]


def tail_hash(text, lines):
    """Hash of the last LINES non-empty-tail lines of a screen (colours and trailing blanks do not count)."""
    rows = clean(text)
    while rows and not rows[-1]:
        rows.pop()
    return hashlib.sha1('\n'.join(rows[-lines:]).encode('utf-8')).hexdigest()[:16]


class Watchdog:
    def __init__(self, me, herdr, directory, *, prefix='w1:', lines=20, settle=20.0, long_min=20, sleep=time.sleep, clock=time.time):
        self.me, self.herdr, self.dir = me, herdr, Path(directory)
        self.prefix, self.lines, self.settle, self.long_min = prefix, lines, settle, long_min
        self.sleep, self.clock = sleep, clock
        self.dir.mkdir(parents=True, exist_ok=True)
        self.state_file = self.dir / 'state.json'
        try:
            self.state = json.loads(self.state_file.read_text(encoding='utf-8'))
        except (OSError, ValueError):
            self.state = {}

    # ---- helpers --------------------------------------------------------------------------------------------------------------
    def stamp(self):
        return datetime.fromtimestamp(self.clock()).strftime('%H:%M')

    def debug(self, text):
        with (self.dir / 'debug.txt').open('a', encoding='utf-8') as out:
            out.write(f"{datetime.fromtimestamp(self.clock()).strftime('%F %T')} {text}\n")

    def busy(self, pane):
        """Working by the agent status, or the word Working in the last 8 visible lines (the old test)."""
        status = self.herdr.status(pane)
        tail = clean(self.herdr.read(pane, 8))
        return status == 'working' or any('Working' in line for line in tail)

    def save(self):
        self.state_file.write_text(json.dumps(self.state, sort_keys=True), encoding='utf-8')

    # ---- one poll -------------------------------------------------------------------------------------------------------------
    def poll(self):
        """Look at every worker pane once; returns the list of messages (also sent to the commander and logged)."""
        msgs = []
        before = json.loads(json.dumps(self.state))   # a failed prompt gives the state back: the same report comes at the next poll
        for pane in self.herdr.panes(self.prefix):
            if pane == self.me:
                continue
            msgs += self.check(pane)
        if msgs:
            text = ' '.join(msgs)
            with (self.dir / 'log.txt').open('a', encoding='utf-8') as out:
                out.write(f"{datetime.fromtimestamp(self.clock()).strftime('%F %T')} {text}\n")
            sent = self.herdr.prompt(self.me, f'WATCHDOG: {text} check these panes now (read their last lines and reports), act, and tell the user only what matters.')
            if sent is False:
                self.state = before
                self.debug('prompt to the commander failed: the report is kept for the next poll')
        self.save()
        return msgs

    def check(self, pane):
        short = pane.split(':', 1)[-1]
        entry = self.state.setdefault(pane, {})
        prev = entry.get('now')
        now = 'working' if self.busy(pane) else 'idle'
        if now == 'idle' and prev == 'working':
            self.sleep(self.settle)                    # a pane that only paused between two tool calls is still working
            if self.busy(pane):
                now = 'working'
        if now != prev:
            self.debug(f'{short} {prev or "new"} -> {now}')
        out = []
        if now == 'idle':
            screen = self.herdr.read(pane, self.lines)
            if not screen.strip():
                self.debug(f'{short} unreadable (empty answer of herdr): not judged this poll')
                return []                              # a failed read is no blank screen: it must not set a hash or report a change
            digest = tail_hash(screen, self.lines)
            if prev == 'working':
                out.append(f'{short} stopped working at {self.stamp()};')
                entry['hash'] = digest                  # this text is reported: the text rule must not report it again
            elif 'hash' not in entry:
                entry['hash'] = digest                  # first sight of an idle pane: the baseline, not a report
            elif digest != entry['hash']:
                # The text changed since the last report and the pane is idle now (it worked for less than one poll, or it was never seen working).
                self.sleep(self.settle)
                if self.busy(pane):
                    now = 'working'                      # it went on: the edge rule reports it when it stops
                else:
                    again_screen = self.herdr.read(pane, self.lines)
                    again = tail_hash(again_screen, self.lines) if again_screen.strip() else None
                    if again == digest:
                        out.append(f'{short} is idle and its screen changed since the last report ({self.stamp()}): a question or a result may wait;')
                        entry['hash'] = digest
            entry.pop('long', None)
        else:
            text = '\n'.join(clean(self.herdr.read(pane, 10)))
            found = ELAPSED.findall(text)
            minutes = int(found[-1]) if found else None
            if minutes is not None and minutes >= self.long_min and entry.get('long') != minutes // self.long_min:
                out.append(f'{short} has been inside one command for {minutes} min;')
                entry['long'] = minutes // self.long_min
        entry['now'] = now
        return out


def main(argv=None):
    p = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    p.add_argument('me', help='pane id of the commander (never reported), for example w1:pS')
    p.add_argument('--dir', default=os.environ.get('WATCHDOG_DIR', 'C:/tmp/watchdog'))
    p.add_argument('--interval', type=float, default=40.0, help='seconds between two polls')
    p.add_argument('--settle', type=float, default=20.0, help='seconds to wait before a stop or a text change is believed')
    p.add_argument('--lines', type=int, default=20, help='last N visible lines that the text hash covers')
    p.add_argument('--long-min', type=int, default=20)
    p.add_argument('--prefix', default='w1:')
    p.add_argument('--once', action='store_true', help='one poll, then exit')
    a = p.parse_args(argv)
    stop = Path(a.dir) / 'STOP'
    dog = Watchdog(a.me, Herdr(), a.dir, prefix=a.prefix, lines=a.lines, settle=a.settle, long_min=a.long_min)
    while not stop.exists():
        for message in dog.poll():
            print(message, flush=True)
        if a.once:
            break
        waited = 0.0
        while waited < a.interval and not stop.exists():
            time.sleep(min(1.0, a.interval - waited))
            waited += 1.0
    return 0


if __name__ == '__main__':
    sys.exit(main())
