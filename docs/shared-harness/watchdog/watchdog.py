#!/usr/bin/env python3
"""Status: COMPLETE
Purpose: tells the commander pane when a worker pane (a pi agent in Herdr) needs a look. Work order 86 (E): the tracked copy of the live script
         C:\\tmp\\watchdog\\watchdog.sh, with the blind spot closed. Work order 94 (issue #29): it finds the commander by itself, says so when it cannot reach
         the commander, reports ended background jobs and repeats a report that nobody answered.

What it reports to the commander pane (one `herdr agent prompt` per poll, the messages joined):
  1. a pane that STOPPED WORKING between two polls (working -> idle), after a re-check of SETTLE seconds (the old rule, unchanged);
  2. a pane that is IDLE now and whose visible text (hash of the last LINES lines) is not the text of the last report, ONCE per
     change (work order 86). A pane seen for the first time only sets the baseline (no report);
  3. a pane inside ONE command for LONG_MIN minutes or more ("Elapsed Nm" in its visible text), once per LONG_MIN-minute step (unchanged);
  4. NEW (work order 94, c): a pane that was reported as idle with a changed screen and still shows the SAME screen REPEAT_MIN minutes later (nobody acted: on 2026-12-16 a
     ready plan waited 90 minutes): the report is repeated ONCE;
  5. NEW (work order 94, b): a background job that ended: `job NAME ended: exit N, last line ...` (state files of watch-job.js in DIR/jobs/), once; and a job whose
     heartbeat stopped (the wrapper was killed) once; and (issue #29) a job that has run for JOB_MIN minutes and has not ended, once per JOB_MIN-minute step. The longest usual job
     (a merge check on a busy machine, a tier on the second machine: 45 minutes at most) is under the default of 60.
It never reports the commander's own pane, and a pane that is not a pi agent of the workspace prefix.

THE COMMANDER (work order 94, a). On 2026-12-16 the watchdog was started with the pane id of the commander; the pane was restarted under a new id and 75 prompts failed without
anybody being told. Now the watchdog follows the SESSION: `herdr agent list` gives every pi pane with its `agent_session` (the path of the session file) and `herdr agent get PANE`
gives the same for one pane. At start (and with --register) the watchdog reads the session of the commander pane (the argument, else $HERDR_PANE_ID: the pane that starts it) and
writes DIR/commander.json {pane, session}. At every poll it looks for the pane whose session is that session: a new pane id is followed ("commander pane is now ..."); a session
that is gone while the pane id still exists as a pi agent (a /new in the same pane) is adopted. The file is read again at every poll: a commander that starts a new session in a new pane
runs `python watchdog.py --register` (no argument: its own $HERDR_PANE_ID) and the running watchdog follows. A RESTART by watchdog.sh after a crash passes --no-register: it must not
write commander.json again when the file exists (it would put back the pane that first started the script, over the one that a new commander registered; review 113). Nothing is invented: only `agent list`, `agent get`, `agent prompt`.
WHEN THE COMMANDER IS NOT REACHABLE (the pane cannot be found, or `agent prompt` fails) 3 polls in a row, the watchdog says so where the user looks: the file DIR/ALERT.txt and a
herdr notification (`herdr notification show`, sound request); again every 30 failed polls; the file is removed when a prompt arrives. The reports stay pending meanwhile.

THE WATCHDOG ITSELF (work order 113, issue #29: it died once without a message). A process cannot tell that it was killed, so three things are built:
  - a poll that raises an error is written to log.txt (`the watchdog's poll failed ...`) and the loop goes on; an end of the loop is written to log.txt (`the watchdog stopped: ...`);
  - every poll writes DIR/heartbeat.json {pid, started, beat, polls, errors, last_error, ended}; `python watchdog.py --status [--max-age S]` reads it: exit 0 alive, 1 the
    heartbeat is older than S seconds (default 60), 2 no file or the watchdog ended on purpose. The commander runs it at the start of a session and before a long job; `watch-job.js`
    prints a notice at its start when the heartbeat is stale. This is the only thing that can notice a kill: it comes from OUTSIDE the watchdog;
  - watchdog.sh starts watchdog.py again after a crash (not after a STOP), at most 5 fast crashes in a row.

Usage:   python watchdog.py [COMMANDER_PANE] [--dir DIR] [--interval 10] [--settle 10] [--lines 20] [--long-min 20] [--repeat-min 10] [--job-min 60] [--prefix w1:] [--once] [--register] [--no-register]
         python watchdog.py --status [--dir DIR] [--max-age 120]
Stop:    touch DIR/STOP      (watchdog.sh removes it at start)
State:   DIR/state.json (per pane: last state, last reported text hash, long-command step, the repeat), DIR/commander.json, DIR/ALERT.txt, DIR/heartbeat.json, DIR/log.txt (messages), DIR/debug.txt.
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
FAILS_BEFORE_ALERT = 3      # failed polls in a row before the user is told
ALERT_EVERY = 30            # and again after this many more failed polls
STALE_JOB_S = 180           # a running job whose heartbeat is older than this has lost its wrapper
HEARTBEAT_MAX_AGE_S = 120   # --status: the watchdog polls every 10 s, but a poll waits the settle time (10 s) for each pane that changed: 5 such panes give 60 s and more (review 113)
ERRORS_IN_ROW_MAX = 3       # --status: this many failed polls in a row (every poll raises) is exit 1, not alive


class Herdr:
    """The herdr commands of the live script, through one runner (a test gives a fake runner)."""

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

    def agents(self):
        """{pane id: session} of every pi agent (`herdr agent list`: agent_session.value is the path of the session file), or None when the command failed."""
        answer = self.run(['agent', 'list'])
        if answer is None:
            return None
        try:
            out = {}
            for a in json.loads(answer or '{}')['result']['agents']:
                if a.get('agent') == 'pi':
                    out[a['pane_id']] = (a.get('agent_session') or {}).get('value')
            return out
        except (ValueError, KeyError, TypeError):
            return None

    def session_of(self, pane):
        """The session of one pane (`herdr agent get PANE`), or None."""
        try:
            return (json.loads(self.run(['agent', 'get', pane]) or '{}')['result']['agent'].get('agent_session') or {}).get('value')
        except (ValueError, KeyError, TypeError, AttributeError):
            return None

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

    def notify(self, title, body):
        """A herdr notification (`herdr notification show`): the only thing herdr offers to reach the user without a pane. True when the command worked."""
        return self.run(['notification', 'show', title, '--body', body, '--sound', 'request', '--position', 'top-right']) is not None


def clean(text):
    return [ANSI.sub('', line).rstrip() for line in str(text).splitlines()]


def tail_hash(text, lines):
    """Hash of the last LINES non-empty-tail lines of a screen (colours and trailing blanks do not count)."""
    rows = clean(text)
    while rows and not rows[-1]:
        rows.pop()
    return hashlib.sha1('\n'.join(rows[-lines:]).encode('utf-8')).hexdigest()[:16]


def read_json(path):
    try:
        value = json.loads(Path(path).read_text(encoding='utf-8'))
        return value if isinstance(value, dict) else {}
    except (OSError, ValueError):
        return {}


def register(directory, herdr, pane):
    """Write DIR/commander.json for the commander pane PANE. Returns the identity written. A pane without a readable session is written with the pane only."""
    ident = dict(pane=pane, session=herdr.session_of(pane))
    d = Path(directory)
    d.mkdir(parents=True, exist_ok=True)
    (d / 'commander.json').write_text(json.dumps(ident, ensure_ascii=False, sort_keys=True), encoding='utf-8')
    return ident


class Watchdog:
    def __init__(self, me, herdr, directory, *, prefix='w1:', lines=20, settle=10.0, long_min=20, repeat_min=10, job_min=60, sleep=time.sleep, clock=time.time):
        self.me, self.herdr, self.dir = me, herdr, Path(directory)
        self.prefix, self.lines, self.settle, self.long_min, self.repeat_min, self.job_min = prefix, lines, settle, long_min, repeat_min, job_min
        self.sleep, self.clock = sleep, clock
        self.dir.mkdir(parents=True, exist_ok=True)
        self.state_file = self.dir / 'state.json'
        try:
            self.state = json.loads(self.state_file.read_text(encoding='utf-8'))
        except (OSError, ValueError):
            self.state = {}
        self.health = self.state.pop('_health', {}) if isinstance(self.state, dict) else {}
        self.sessions_seen = {}
        self.started = self.clock()
        self.polls = 0
        self.errors = 0
        self.errors_in_row = 0
        self.last_error = None

    # ---- helpers --------------------------------------------------------------------------------------------------------------
    def stamp(self):
        return datetime.fromtimestamp(self.clock()).strftime('%H:%M')

    def log(self, text):
        with (self.dir / 'log.txt').open('a', encoding='utf-8') as out:
            out.write(f"{datetime.fromtimestamp(self.clock()).strftime('%F %T')} {text}\n")

    def debug(self, text):
        with (self.dir / 'debug.txt').open('a', encoding='utf-8') as out:
            out.write(f"{datetime.fromtimestamp(self.clock()).strftime('%F %T')} {text}\n")

    def busy(self, pane):
        """Working by the agent status, or the word Working in the last 8 visible lines (the old test)."""
        status = self.herdr.status(pane)
        tail = clean(self.herdr.read(pane, 8))
        return status == 'working' or any('Working' in line for line in tail)

    def save(self):
        self.state_file.write_text(json.dumps({**self.state, '_health': self.health}, sort_keys=True), encoding='utf-8')

    def beat(self, ended=None):
        """DIR/heartbeat.json: written at the end of every poll (and at the end of the loop, with `ended`); `--status` and watch-job.js read it (work order 113)."""
        data = dict(pid=os.getpid(), started=round(self.started), beat=round(self.clock()), polls=self.polls, errors=self.errors, errors_in_row=self.errors_in_row, last_error=self.last_error, ended=ended)
        target = self.dir / 'heartbeat.json'
        part = target.with_name(f'heartbeat.json.{os.getpid()}.tmp')
        part.write_text(json.dumps(data, sort_keys=True), encoding='utf-8')
        os.replace(part, target)

    def safe_poll(self):
        """One poll that never ends the loop: an error is written to log.txt and to the heartbeat; the poll is tried again at the next interval."""
        try:
            msgs = self.poll()
        except Exception as error:                      # a bug or a herdr answer that nobody expected must not kill the watchdog silently
            self.errors += 1
            self.errors_in_row += 1
            self.last_error = f'{type(error).__name__}: {str(error)[:200]}'
            self.log(f"the watchdog's poll failed ({self.errors} in all): {self.last_error}; it goes on")
            msgs = []
        else:
            self.errors_in_row = 0
        self.polls += 1
        self.beat()
        return msgs

    # ---- the commander (work order 94 a) ----------------------------------------------------------------------------------------
    def resolve_commander(self):
        """The pane of the commander NOW, or None when it cannot be found. Follows the session (commander.json), see the module text. Without `agents` on the herdr object
        (an old fake) or when `herdr agent list` fails, the last known pane is kept (a prompt to it may still work and is judged by its own result)."""
        ident = read_json(self.dir / 'commander.json')
        pane, session = ident.get('pane') or self.me, ident.get('session')
        agents = self.herdr.agents() if hasattr(self.herdr, 'agents') else None
        if agents is None:
            return pane
        found = next((p for p, s in agents.items() if session and s == session), None)
        if found is None and pane in agents:
            if session and agents[pane] != session:
                self.log(f'the commander has a new session in pane {pane} (a /new): following it')
            found = pane                                  # the pane id still exists (the session may be new, or was never known)
        if found is None:
            return None
        if found != self.me or agents[found] != session or found != ident.get('pane'):
            if found != self.me:
                self.log(f'the commander pane is now {found} (it was {self.me}): following the session')
            (self.dir / 'commander.json').write_text(json.dumps(dict(pane=found, session=agents[found]), ensure_ascii=False, sort_keys=True), encoding='utf-8')
        self.me = found
        return found

    def note_failure(self, why, pending):
        """One failed poll. At FAILS_BEFORE_ALERT in a row (and every ALERT_EVERY after that) the user is told: DIR/ALERT.txt and a herdr notification."""
        n = self.health['fails'] = self.health.get('fails', 0) + 1
        self.health['why'] = 'lookup' if 'no pane runs' in why else 'prompt'
        self.debug(f'the commander is not reachable ({n} in a row): {why}')
        if n == FAILS_BEFORE_ALERT or (n > FAILS_BEFORE_ALERT and (n - FAILS_BEFORE_ALERT) % ALERT_EVERY == 0):
            text = (f'{datetime.fromtimestamp(self.clock()).strftime("%F %T")} WATCHDOG: the commander is not reachable for {n} polls in a row ({why}). '
                    f'Pending report: {pending[:300] or "none"}. Start `python docs/shared-harness/watchdog/watchdog.py --register` in the commander pane, or restart the watchdog there.')
            (self.dir / 'ALERT.txt').write_text(text + '\n', encoding='utf-8')
            self.log(text)
            notify = getattr(self.herdr, 'notify', None)
            if notify is None or not notify('WATCHDOG: the commander is not reachable', text[:400]):
                self.debug('no herdr notification (it failed or is not offered): ALERT.txt is the only notice')

    def note_success(self):
        if self.health.get('fails', 0) >= FAILS_BEFORE_ALERT:
            self.log('the commander is reachable again')
            try:
                (self.dir / 'ALERT.txt').unlink()
            except OSError:
                pass
        self.health['fails'] = 0

    # ---- one poll -------------------------------------------------------------------------------------------------------------
    def poll(self):
        """Look at every worker pane and job once; returns the list of messages (also sent to the commander and logged)."""
        msgs = []
        before = json.loads(json.dumps(self.state))   # a failed prompt gives the state back: the same report comes at the next poll
        commander = self.resolve_commander()
        for pane in self.herdr.panes(self.prefix):
            if pane == self.me:
                continue
            msgs += self.check(pane)
        msgs += self.check_jobs()
        if msgs:
            text = ' '.join(msgs)
            self.log(text)
            if commander is None:
                sent = False
                self.note_failure('no pane runs the commander session', text)
            else:
                sent = self.herdr.prompt(commander, f'WATCHDOG: {text} check these panes now (read their last lines and reports), act, and tell the user only what matters.')
                if sent is False:
                    self.note_failure('herdr agent prompt failed', text)
                else:
                    self.note_success()
            if sent is False:
                self.state = before
                self.debug('prompt to the commander failed: the report is kept for the next poll')
        elif commander is None:
            self.note_failure('no pane runs the commander session', '')
        elif self.health.get('fails') and self.health.get('why') == 'lookup':
            self.note_success()                       # the commander pane is found again and no prompt failed: the lookup failures are over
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
                self.mark_reported(entry, digest)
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
                        self.mark_reported(entry, digest)
            else:
                out += self.repeat(entry, short, digest)
            entry.pop('long', None)
        else:
            entry.pop('rep', None)                      # working again: whoever acted, the waiting is over
            text = '\n'.join(clean(self.herdr.read(pane, 10)))
            found = ELAPSED.findall(text)
            minutes = int(found[-1]) if found else None
            if minutes is not None and minutes >= self.long_min and entry.get('long') != minutes // self.long_min:
                out.append(f'{short} has been inside one command for {minutes} min;')
                entry['long'] = minutes // self.long_min
        entry['now'] = now
        return out

    # ---- a report that nobody answered (work order 94 c) --------------------------------------------------------------------------
    def mark_reported(self, entry, digest):
        entry['rep'] = dict(at=self.clock(), hash=digest, repeated=False)

    def repeat(self, entry, short, digest):
        """The pane was reported, is idle and shows the same screen as at the report: REPEAT_MIN minutes later the report is repeated ONCE (the commander did not act: a
        reply, a prompt or any key would have changed the screen or started work)."""
        rep = entry.get('rep')
        if not rep or rep.get('repeated') or rep.get('hash') != digest or not self.repeat_min:
            return []
        waited = (self.clock() - rep['at']) / 60
        if waited < self.repeat_min:
            return []
        rep['repeated'] = True
        return [f"{short} has waited {int(waited)} min since {datetime.fromtimestamp(rep['at']).strftime('%H:%M')} (idle, the same screen: a plan, a HAND or a question may be waiting for you; this is the one repeat);"]

    # ---- background jobs (work order 94 b) ------------------------------------------------------------------------------------------
    def check_jobs(self):
        """DIR/jobs/NAME.json is written by watch-job.js: status running|ended, exit, last_line, started, ended, beat. An ended job is reported once (per run: NAME and its
        start time); a running job whose heartbeat stopped for STALE_JOB_S is reported once as lost; one that runs on and on is reported at each step of JOB_MIN minutes."""
        out, seen, steps = [], self.state.setdefault('_jobs', {}), self.state.setdefault('_job_steps', {})
        for path in sorted((self.dir / 'jobs').glob('*.json')):
            job = read_json(path)
            name = job.get('name') or path.stem
            key = f"{name}@{job.get('started')}"
            last = str(job.get('last_line') or '').strip()
            last = (last[:140] + '...') if len(last) > 140 else last
            if job.get('status') == 'ended' and seen.get(key) != 'ended':   # a job that was reported lost and then ended is reported again
                how = f"exit {job.get('exit')}" if job.get('exit') is not None else f"signal {job.get('signal')}"
                out.append(f'job {name} ended: {how}, last line "{last}";')
                seen[key] = 'ended'
            elif job.get('status') == 'running' and key not in seen and self.clock() - float(job.get('beat') or 0) > STALE_JOB_S:
                out.append(f'job {name} lost: no heartbeat for {int((self.clock() - float(job.get("beat") or 0)) / 60)} min, its wrapper may have been killed; last line "{last}";')
                seen[key] = 'lost'
            elif job.get('status') == 'running' and key not in seen and self.job_min:
                minutes = int((self.clock() - float(job.get('started') or self.clock())) / 60)
                if minutes // self.job_min > steps.get(key, 0):
                    out.append(f'job {name} has run for {minutes} min and has not ended; last line "{last}";')
                    steps[key] = minutes // self.job_min
        return out


def status(directory, max_age=HEARTBEAT_MAX_AGE_S, clock=time.time):
    """(exit code, text) of `--status`: 0 alive, 1 the heartbeat is too old (killed or hung), 2 no heartbeat file, or the watchdog ended on purpose."""
    data = read_json(Path(directory) / 'heartbeat.json')
    if not data or 'beat' not in data:
        return 2, f'watchdog: NOT RUNNING (no heartbeat in {directory}): start it from the commander pane (bash docs/shared-harness/watchdog/watchdog.sh &)'
    age = int(clock() - float(data['beat']))
    if data.get('ended'):
        return 2, f"watchdog: STOPPED ({data['ended']}) {age} s ago: start it from the commander pane (bash docs/shared-harness/watchdog/watchdog.sh &)"
    if age > max_age:
        return 1, f"watchdog: STALE: the last poll was {age} s ago (limit {max_age} s), pid {data.get('pid')}: it was killed or hangs (or it is in a long poll). Check that pid first (is it still a python watchdog.py?) and end that process by its pid; start a new one only when it is gone, or two watchdogs report twice"
    if int(data.get('errors_in_row') or 0) >= ERRORS_IN_ROW_MAX:
        return 1, f"watchdog: FAILING: the last {data['errors_in_row']} polls in a row failed (it polls, but sees nothing), last error {data.get('last_error')}, pid {data.get('pid')}: read log.txt; a changed herdr answer is the usual cause"
    return 0, f"watchdog: alive, last poll {age} s ago, {data.get('polls')} polls, {data.get('errors')} poll errors" + (f", last error {data['last_error']}" if data.get('last_error') else '')


def main(argv=None, herdr=None):
    p = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    p.add_argument('me', nargs='?', help='pane id of the commander (never reported), for example w1:pS; default: $HERDR_PANE_ID, the pane that starts the watchdog')
    p.add_argument('--dir', default=os.environ.get('WATCHDOG_DIR', 'C:/tmp/watchdog'))
    p.add_argument('--interval', type=float, default=10.0, help='seconds between two polls')
    p.add_argument('--settle', type=float, default=10.0, help='seconds to wait before a stop or a text change is believed')
    p.add_argument('--lines', type=int, default=20, help='last N visible lines that the text hash covers')
    p.add_argument('--long-min', type=int, default=20)
    p.add_argument('--repeat-min', type=int, default=10, help='minutes after which an unanswered report is repeated once (0 = never)')
    p.add_argument('--job-min', type=int, default=60, help='minutes after which a background job that has not ended is reported, and again after each of these steps (0 = never)')
    p.add_argument('--prefix', default='w1:')
    p.add_argument('--once', action='store_true', help='one poll, then exit')
    p.add_argument('--status', action='store_true', help='read DIR/heartbeat.json and exit: 0 alive, 1 stale (killed or hung), 2 not running or stopped on purpose')
    p.add_argument('--max-age', type=float, default=HEARTBEAT_MAX_AGE_S, help='--status: seconds after which the heartbeat is stale')
    p.add_argument('--no-register', action='store_true', help='used by the restart of watchdog.sh: a start does NOT write commander.json when it already exists (a new commander may have written it with --register); without a file it registers as always')
    p.add_argument('--register', action='store_true', help='write DIR/commander.json for the commander pane (the argument or $HERDR_PANE_ID) and exit; a running watchdog follows it')
    a = p.parse_args(argv)
    if a.status:
        code, text = status(a.dir, a.max_age)
        print(text, flush=True)
        return code
    me = a.me or os.environ.get('HERDR_PANE_ID')
    if not me:
        p.error('no commander pane: give it as an argument or start the watchdog from the commander pane ($HERDR_PANE_ID)')
    herdr = herdr or Herdr()
    if a.register:
        ident = register(a.dir, herdr, me)
        print(f"registered the commander: pane {ident['pane']}, session {ident['session'] or 'unknown (pane only)'}", flush=True)
        return 0
    stop = Path(a.dir) / 'STOP'
    if a.no_register and read_json(Path(a.dir) / 'commander.json').get('pane'):
        print(f'restart: the commander stays as registered in {a.dir}/commander.json (no register)', flush=True)
    else:
        register(a.dir, herdr, me)                    # review 94 H: a start ALWAYS registers the pane that starts it (an old commander.json never wins: it sent reports to an old pane)
    dog = Watchdog(me, herdr, a.dir, prefix=a.prefix, lines=a.lines, settle=a.settle, long_min=a.long_min, repeat_min=a.repeat_min, job_min=a.job_min)
    why = 'the loop ended'
    try:
        while not stop.exists():
            for message in dog.safe_poll():
                print(message, flush=True)
            if a.once:
                why = 'one poll (--once)'
                break
            waited = 0.0
            while waited < a.interval and not stop.exists():
                time.sleep(min(1.0, a.interval - waited))
                waited += 1.0
        else:
            why = 'the STOP file'
    except BaseException as error:                       # also a Ctrl-C or a termination that Python can see: the end is written, then raised again
        why = f'{type(error).__name__}: {str(error)[:200]}'
        raise
    finally:
        dog.log(f'the watchdog stopped: {why}')
        dog.beat(ended=why)
    return 0


if __name__ == '__main__':
    sys.exit(main())
