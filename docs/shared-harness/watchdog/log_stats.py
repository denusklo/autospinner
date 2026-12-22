#!/usr/bin/env python3
"""Status: COMPLETE
Purpose: counts what the pane watchdog reported and how long the panes waited (work order 113, issue #61: "count the false alarms over one session; the delay between each
         stop and the commander's first action"). Reads DIR/log.txt (the messages) and DIR/debug.txt (the state changes `pane working -> idle` and `pane idle -> working`).
         Read-only. Nothing here calls herdr or touches the phone.
Usage:   python docs/shared-harness/watchdog/log_stats.py [--dir C:/tmp/watchdog] [--since 2026-12-17] [--until 2026-12-24] [--quick-s 20] [--session FILE ...] [--json]
         --session: a session file (JSON lines) of the COMMANDER pane (its path is `session` in DIR/commander.json). For every user message that starts with or holds `WATCHDOG:`
         it gives the time to the first answer of the assistant after that message: the commander's first action on a report. (The message time is the time at which pi took
         the message; a message that waited while the commander was inside a command is counted from the moment it was taken, so the wait inside a command is NOT in it.)
What it measures (and what not):
  - reports by kind: stopped working, idle with a changed screen, inside one command, waited 10 min (the repeat), job ended, job lost;
  - the WAIT of a stop or changed-screen report: the time from the report to the next `idle -> working` of the same pane in debug.txt. That is the first sign that somebody acted on
    the pane (the commander's prompt, the operator's own next step). It is a PROXY: debug.txt does not say who acted, and the commander's session file has the exact time of its first action;
  - QUICK = a wait of at most --quick-s seconds (default 20: about one poll and one settle). A pane that works again that fast was probably not waiting for anybody, so these reports are
    the candidates for a false alarm. A count is not a verdict: read the lines that the tool lists with --json;
  - REPEATED = reports that came a second time (nobody acted for 10 minutes).
  - A normal stop (a task is done) leaves the pane idle until the next task, so the median wait is NOT a reaction time: it is the time to the next task. Use QUICK, REPEATED and
    --session for the questions of issue 61.
"""
import argparse
import json
import re
import statistics
import sys
from datetime import datetime
from pathlib import Path

STAMP = re.compile(r'^(\d{4}-\d\d-\d\d \d\d:\d\d:\d\d) (.*)$')
KINDS = [
    ('stopped', re.compile(r'\b(p\w+) stopped working at')),
    ('changed', re.compile(r'\b(p\w+) is idle and its screen changed')),
    ('long', re.compile(r'\b(p\w+) has been inside one command')),
    ('repeat', re.compile(r'\b(p\w+) has waited \d+ min')),
    ('job_ended', re.compile(r'\bjob (\S+) ended')),
    ('job_lost', re.compile(r'\bjob (\S+) lost')),
]
CHANGE = re.compile(r'^(\S+) (?:\w+|new) -> (working|idle)$')


def when(text):
    return datetime.strptime(text, '%Y-%m-%d %H:%M:%S')


def lines(path):
    try:
        raw = Path(path).read_text(encoding='utf-8', errors='replace').splitlines()
    except OSError:
        return []
    out = []
    for line in raw:
        m = STAMP.match(line)
        if m:
            out.append((when(m.group(1)), m.group(2)))
    return out


def reports(log):
    """[(time, kind, pane or job name)] from log.txt; one line can hold several messages."""
    found = []
    for at, text in log:
        for kind, pattern in KINDS:
            for m in pattern.finditer(text):
                found.append((at, kind, m.group(1)))
    return found


def work_starts(debug):
    """{pane: sorted times of `idle -> working`}"""
    starts = {}
    for at, text in debug:
        m = CHANGE.match(text)
        if m and m.group(2) == 'working' and ' idle -> ' in text:
            starts.setdefault(m.group(1), []).append(at)
    return starts


def analyse(log, debug, since=None, until=None, quick_s=20):
    found = [r for r in reports(log) if (since is None or r[0] >= since) and (until is None or r[0] < until)]
    starts = work_starts(debug)
    counts = {kind: 0 for kind, _ in KINDS}
    for _, kind, _ in found:
        counts[kind] += 1
    waits, open_waits, quick = [], 0, []
    for at, kind, pane in found:
        if kind not in ('stopped', 'changed'):
            continue
        later = [t for t in starts.get(pane, []) if t >= at]
        if not later:
            open_waits += 1
            continue
        wait = (later[0] - at).total_seconds()
        waits.append(wait)
        if wait <= quick_s:
            quick.append(dict(at=at.strftime('%F %T'), kind=kind, pane=pane, wait_s=int(wait)))
    result = dict(
        since=since.strftime('%F') if since else None, until=until.strftime('%F') if until else None,
        reports=counts, total=sum(counts.values()), judged=len(waits), no_later_work=open_waits, quick_s=quick_s, quick=len(quick), quick_list=quick,
        repeated=counts['repeat'])
    if waits:
        ordered = sorted(waits)
        result.update(wait_median_s=int(statistics.median(ordered)), wait_p90_s=int(ordered[min(len(ordered) - 1, int(len(ordered) * 0.9))]),
                      within_60_s=sum(1 for w in waits if w <= 60), over_10_min=sum(1 for w in waits if w >= 600))
    return result


def session_delays(path):
    """[(time of the WATCHDOG message, seconds to the first assistant entry after it)] from a pi session file (JSON lines, `timestamp` in UTC with a Z)."""
    rows = []
    try:
        for raw in Path(path).read_text(encoding='utf-8', errors='replace').splitlines():
            try:
                rows.append(json.loads(raw))
            except ValueError:
                continue
    except OSError:
        return []
    def stamp(row):
        try:
            return datetime.fromisoformat(str(row.get('timestamp')).replace('Z', '+00:00'))
        except ValueError:
            return None
    found = []
    for i, row in enumerate(rows):
        message = row.get('message') if isinstance(row, dict) else None
        if not isinstance(message, dict) or message.get('role') != 'user':
            continue
        content = message.get('content')
        text = content if isinstance(content, str) else ' '.join(str(part.get('text', '')) for part in content if isinstance(part, dict)) if isinstance(content, list) else ''
        at = stamp(row)
        if 'WATCHDOG:' not in text or at is None:
            continue
        for later in rows[i + 1:]:
            m = later.get('message') if isinstance(later, dict) else None
            if isinstance(m, dict) and m.get('role') == 'assistant' and stamp(later) and stamp(later) >= at:
                found.append((at, (stamp(later) - at).total_seconds()))
                break
    return found


def session_summary(delays):
    if not delays:
        return None
    ordered = sorted(d for _, d in delays)
    return dict(count=len(ordered), median_s=round(statistics.median(ordered), 1), p90_s=round(ordered[min(len(ordered) - 1, int(len(ordered) * 0.9))], 1),
                max_s=round(ordered[-1], 1), over_30_s=sum(1 for d in ordered if d > 30))


def render(r):
    out = [f"watchdog log {r['since'] or 'start'} to {r['until'] or 'end'}: {r['total']} reports"]
    out.append('  ' + ', '.join(f'{k} {v}' for k, v in r['reports'].items()))
    if r['judged']:
        out.append(f"  wait from a stop or changed-screen report to the next `idle -> working` of the pane: {r['judged']} judged, median {r['wait_median_s']} s, "
                   f"90th percentile {r['wait_p90_s']} s, within 60 s: {r['within_60_s']}, over 10 min: {r['over_10_min']}; {r['no_later_work']} with no later work seen")
        out.append(f"  QUICK (at most {r['quick_s']} s: possible false alarms, read them): {r['quick']}; REPEATED (nobody acted for 10 min): {r['repeated']}")
        for q in r['quick_list'][:20]:
            out.append(f"    {q['at']} {q['pane']} {q['kind']} wait {q['wait_s']} s")
    else:
        out.append('  no stop report with a later `idle -> working` in this range')
    if r.get('session'):
        s = r['session']
        out.append(f"  commander's first answer after a WATCHDOG message (session file): {s['count']} messages, median {s['median_s']} s, 90th percentile {s['p90_s']} s, "
                   f"longest {s['max_s']} s, over 30 s: {s['over_30_s']}")
    out.append('  The wait is a proxy (debug.txt does not say who acted). The exact delay to the commander\'s first action is in the commander\'s session file.')
    return '\n'.join(out)


def main(argv=None):
    p = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    p.add_argument('--dir', default='C:/tmp/watchdog')
    p.add_argument('--since', help='first day (YYYY-MM-DD)')
    p.add_argument('--until', help='first day NOT counted (YYYY-MM-DD)')
    p.add_argument('--quick-s', type=int, default=20)
    p.add_argument('--session', action='append', default=[], help='a session file of the commander pane (repeatable)')
    p.add_argument('--json', action='store_true')
    a = p.parse_args(argv)
    d = Path(a.dir)
    log = lines(d / 'log.txt')
    if not log:
        print(f'no readable {d / "log.txt"}', file=sys.stderr)
        return 2
    day = lambda text: datetime.strptime(text, '%Y-%m-%d') if text else None
    result = analyse(log, lines(d / 'debug.txt'), day(a.since), day(a.until), a.quick_s)
    delays = [x for path in a.session for x in session_delays(path)]
    if a.since or a.until:
        keep = lambda at: (not a.since or at.replace(tzinfo=None) >= day(a.since)) and (not a.until or at.replace(tzinfo=None) < day(a.until))   # UTC against the day: close enough for a count
        delays = [(at, s) for at, s in delays if keep(at)]
    result['session'] = session_summary(delays)
    print(json.dumps(result, ensure_ascii=False, indent=1) if a.json else render(result))
    return 0


if __name__ == '__main__':
    sys.exit(main())
