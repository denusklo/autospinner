"""Live freeze probe for PvE battles only. Arena battles are refused.

Touch the start cell, step one cell, hold, pause the game process (su kill -STOP),
read the frozen screen, plan from the held cell, resume (kill -CONT), finish the route.

Modes
  weather  Skills 185/204: find newly weathered runes; the route never touches them.
  reveal   Skill 285: read the board that the first step reveals.
  orbs     Skill 703: plan exactly N first-batch combos. The log names a new answer file per
           attempt (RUN/orbs-answer-<token>.txt); the agent counts the orbs on RUN/frozen.png
           while the game is paused and writes 3, 4 or 5 there.

usage: freeze_live.py MODE --run DIR --start C,R --step C,R [--record] [-- SOLVER OPTIONS]

Exit codes: 0 route sent; 1 refused before touch; 3 uncertain after touch (inspect,
never resend); 4 released in place after one step (turn used, no route).
"""
import argparse
import adb_seam   # work order 69: which adb is started (the real one, or the fake phone)
import helptext
import special_cells
import ipaddress
import json
import math
import os
import queue
import shutil
import re
import subprocess as sp
import sys
import tempfile
import threading
import time
from datetime import datetime
from pathlib import Path
sys.path.insert(0, str(Path(__file__).resolve().parents[4] / 'phone' / 'tools'))
import layout  # board geometry, HUD regions and anchors of the game version in layouts/CURRENT

import cv2
import numpy as np

from drag import points, route
import touch_profile
from freeze_probe import crack_mask, first_batch

ROOT = Path(__file__).resolve().parents[4]
FX = Path(__file__).resolve().parent / 'fixtures/freeze-live'
PKG = 'com.madhead.tos.zh'
MAATOUCH = 'CLASSPATH=/data/local/tmp/maatouch app_process / com.shxyke.MaaTouch.App'
LETTER = dict(water='w', fire='f', wood='g', light='l', dark='d', heart='h')
HUE = {'f': [(0, 12), (175, 180)], 'l': [(15, 35)], 'g': [(40, 85)], 'w': [(90, 125)],
       'd': [(130, 155)], 'h': [(158, 174)]}
FREEZE_LIMIT = 20.0      # seconds frozen, weather and reveal
ORB_WAIT = 40.0          # extra seconds for the agent's orb answer
HEADER_WAIT = 6.0
MAX_MOVES = 34           # live routes of 28-34 moves finished inside the move timer
MOVE_BUDGET = 5.0         # base move time; a longer limit must be given with --move-budget
PACKET_COST = 0.02       # estimated seconds per touch packet
FRESH_LIMIT = 3.0         # default: pre-DOWN capture timeout and capture age, seconds
FRESH_MIN, FRESH_MAX = 1.0, 10.0  # --fresh-limit range (Wi-Fi ADB: one PNG takes about 5.9 s)
PRE_STOP_BUDGET = 3.0     # seconds from DOWN to a confirmed STOP; later: release in place
MAX_GAP = 0.5            # seconds between touch packets after CONT; longer means a stall
# Offline solver options only. Values must match the pattern.
SOLVER_OPTS = {
    '--first-combos': r'(?:[1-9][0-9]?\+?|max)', '--first-attr-combos': r'[1-9][0-9]?\+?',
    '--first-runes': r'[1-9][0-9]?\+?', '--beam': r'[0-9]{2,4}', '--max-path': r'[0-9]{1,2}',
    '--first-wave-no': r'[wfgldh](?:,[wfgldh])*', '--first-wave-have': r'[wfgldh](?:,[wfgldh])*',
    '--clear-all': r'[wfgldh](?:,[wfgldh])*', '--shock-bases': r'[wfgldh](?:,[wfgldh])*',
}


GUARD_PATH = '/data/local/tmp/freeze-guard.sh'
# Phone-side guard. 'run' is the background job; its command line is the tag
# "freeze-guard.sh run PID SECONDS". The PID file lets arm/disarm find and kill it.
GUARD_SH = r"""# usage: freeze-guard.sh arm|disarm|stop|cont|check|reserve|release|run PID SECONDS TOKEN
# TOKEN names one attempt. Every verb runs under an exclusive flock on a lock file, so STOP,
# CONT, the timer and arm/disarm run one at a time. The kernel releases the lock when the last
# holder exits; a live slow holder keeps it. A lock error stops the command: nothing is signalled
# without the lock (the timer retries). The token file holds the attempt state:
#   TOKEN            active: armed, a STOP may be outstanding
#   expired:TOKEN    the timer sent CONT          off:TOKEN   the attempt sent CONT or disarmed
# arm is refused (GUARD_BUSY) while another attempt is active, so a second run cannot cancel the
# only timer of a stopped game. STOP needs the active token (EXPIRED otherwise). CONT needs the
# active token, or the terminal state of the SAME attempt; any other state gives NOT_OWNER.
# reserve/release: ONE touch session per game PID (an atomic mkdir, no timer lock; kept by the host
# from before DOWN until after UP). A second run gets BUSY_SESSION. A stale reservation (host died)
# is cleared by hand: rm -rf /data/local/tmp/freeze-session-PID.
# Legacy terminal values 'off' / 'expired' (no token) count as idle only with no live guard and no
# stopped game; they never acknowledge a CONT.
# check prints IDLE only if no guard, no lock holder, no active token and the game is not stopped.
# The lock is taken with a group redirect: { flock -x 9; ...; } 9>FILE (Android mksh closes
# an fd that was opened with a plain exec before it starts flock).
P=$2
T=/data/local/tmp/freeze-guard-$P
tok() { cat $T.tok 2>/dev/null; }
S=/data/local/tmp/freeze-session-$P
game_stopped() {
  ST=$(sed 's/^.*) //;s/ .*//' /proc/$P/stat 2>/dev/null)
  [ "$ST" = T ] || [ "$ST" = t ]
}
# terminal state of the token file: empty, tokenised terminal, or legacy value with nothing live
terminal() {
  case "$cur" in
  ''|off:*|expired:*) return 0 ;;
  off|expired) if guard_alive || game_stopped; then return 1; fi; return 0 ;;
  esac
  return 1
}
guard_alive() {
  G=$(cat $T.pid 2>/dev/null)
  [ -n "$G" ] && tr '\0' ' ' < /proc/$G/cmdline 2>/dev/null | grep -q "freeze-guard.sh run $P "
}
killguard() {
  if guard_alive; then kill -9 $G; fi
  rm -f $T.pid
}
main() {
  cur=$(tok)
  case "$1" in
  run)
    if [ "$cur" = "$4" ]; then kill -CONT "$P"; echo expired:$4 > $T.tok; fi
    ;;
  stop)
    if [ "$cur" = "$4" ]; then kill -STOP "$P" && echo SIGNAL_OK; else echo EXPIRED; fi
    ;;
  cont)
    if [ "$cur" = "$4" ]; then
      if kill -CONT "$P"; then echo off:$4 > $T.tok; killguard; R=SIGNAL_OK; else R=SIGNAL_FAIL; fi
    elif [ "$cur" = expired:$4 ] || [ "$cur" = off:$4 ]; then
      R=SIGNAL_OK
    else
      R=NOT_OWNER
    fi
    echo $R
    ;;
  disarm)
    if [ "$cur" = "$4" ]; then echo off:$4 > $T.tok; killguard; R=DISARMED
    elif [ "$cur" = expired:$4 ] || [ "$cur" = off:$4 ]; then killguard; R=DISARMED
    else R=NOT_OWNER; fi
    echo $R
    ;;
  check)
    if guard_alive; then echo BUSY_GUARD; return 0; fi
    if game_stopped; then echo BUSY_STOPPED; return 0; fi
    if ! terminal; then echo BUSY_TOKEN; return 0; fi
    echo IDLE
    ;;
  arm)
    if ! terminal; then echo GUARD_BUSY; return 0; fi
    echo "$4" > $T.tok
    if [ "$(tok)" != "$4" ]; then echo TOKEN_FAIL; exit 1; fi
    killguard
    nohup sh "$0" run "$P" "$3" "$4" >/dev/null 2>&1 9>&- &
    G=$!
    echo $G > $T.pid
    sleep 0.2
    if tr '\0' ' ' < /proc/$G/cmdline 2>/dev/null | grep -q "freeze-guard.sh run $P " \
       && [ "$(cat $T.pid 2>/dev/null)" = "$G" ] && [ "$(tok)" = "$4" ]; then
      R=GUARD=$G
    else
      R=GUARD_FAIL
      # no working timer: clear this attempt under the lock, so nothing stays active
      killguard
      echo off:$4 > $T.tok
    fi
    echo $R
    ;;
  esac
  return 0
}
runlocked() {
  { flock $LOCKOPT 9 || return 9; main "$@"; return 0; } 9>$T.flk
}
case "$1" in
reserve)
  if mkdir $S 2>/dev/null; then
    # success only if the owner token is really on the phone; undo the incomplete reservation
    if echo "$4" > $S/tok 2>/dev/null && [ "$(cat $S/tok 2>/dev/null)" = "$4" ]; then
      echo RESERVED
    else
      rm -rf $S
      echo RESERVE_FAIL
    fi
  else
    echo BUSY_SESSION
  fi
  exit 0
  ;;
release)
  if [ "$(cat $S/tok 2>/dev/null)" = "$4" ]; then
    rm -rf $S
    if [ -e $S ]; then echo RELEASE_FAIL; else echo RELEASED; fi
  else
    echo NOT_OWNER
  fi
  exit 0
  ;;
esac
LOCKOPT=-x
[ "$1" = check ] && LOCKOPT=-n
if [ "$1" = run ]; then
  sleep "$3"
  n=0
  until runlocked "$@"; do
    n=$((n+1))
    [ $n -ge 300 ] && break
    sleep 1
  done
else
  runlocked "$@"
  if [ $? -ne 0 ]; then
    if [ "$1" = check ]; then echo BUSY_LOCK; else echo LOCK_FAIL; fi
  fi
fi
"""


class Refused(Exception):
    """Refusal before any touch."""


class NoPause(Exception):
    """The game was not paused; release in place."""


USB_SERIAL = re.compile(r'[A-Za-z0-9][A-Za-z0-9._-]{0,63}')
BARE_IPV4 = re.compile(r'[0-9]+(?:\.[0-9]+){3}')
HOST_NAME = re.compile(r'(?:[A-Za-z0-9](?:[A-Za-z0-9-]{0,61}[A-Za-z0-9])?)(?:\.[A-Za-z0-9](?:[A-Za-z0-9-]{0,61}[A-Za-z0-9])?)*')
PORT = re.compile(r'[0-9]{1,5}')


def valid_serial(text):
    """What may follow `adb -s`: a USB serial (also emulator and mDNS names), or an endpoint HOST:PORT with an
    IPv4 address, a bracketed IPv6 address ([fd00::1]:5555) or a host name (phone.local:5555); ASCII only, the port
    1-65535. A bare IPv4 address without a port is refused. Anything else is not passed to adb."""
    if not isinstance(text, str) or not text.isascii():
        return False
    if BARE_IPV4.fullmatch(text):
        return False  # an address needs its port
    if USB_SERIAL.fullmatch(text):
        return True
    host, sep, port = text.rpartition(':')
    if not sep or not PORT.fullmatch(port) or not 1 <= int(port) <= 65535:
        return False
    if host.startswith('[') and host.endswith(']'):
        try:
            ipaddress.IPv6Address(host[1:-1])
        except ValueError:
            return False
        return True
    if BARE_IPV4.fullmatch(host):
        try:
            ipaddress.IPv4Address(host)
        except ValueError:
            return False
        return True
    return len(host) <= 253 and bool(HOST_NAME.fullmatch(host))


def check_fresh_limit(value):
    """The pre-DOWN capture timeout and age limit: a finite number from FRESH_MIN to FRESH_MAX seconds."""
    # compare with the range first: nan fails every comparison, and a huge int must not reach isfinite
    if isinstance(value, bool) or not isinstance(value, (int, float)) or not FRESH_MIN <= value <= FRESH_MAX \
            or not math.isfinite(value):
        raise Refused(f'--fresh-limit must be a finite number from {FRESH_MIN:g} to {FRESH_MAX:g} seconds.')
    return float(value)


def cell(text):
    m = re.fullmatch(r'([0-5]),([0-4])', text)
    if not m:
        raise argparse.ArgumentTypeError('cell must be C,R with C 0-5 and R 0-4')
    return int(m[1]), int(m[2])


def solver_flags(tokens, mode):
    out, seen = [], set()
    it = iter(tokens)
    for tok in it:
        key, _, val = tok.partition('=')
        if key not in SOLVER_OPTS or key in seen:
            raise Refused(f'Solver option not allowed: {key}')
        if mode == 'orbs' and key == '--first-combos':
            raise Refused('orbs mode sets --first-combos from the orb answer.')
        if mode == 'orbs' and key == '--first-runes':
            raise Refused('orbs mode sets --first-combos from the orb answer; it cannot be combined with --first-runes.')
        if not val:
            val = next(it, '')
        if not re.fullmatch(SOLVER_OPTS[key], val):
            raise Refused(f'Bad value for {key}: {val!r}')
        seen.add(key)
        out += [key, val]
    if '--first-runes' in seen and seen & {'--first-combos', '--first-attr-combos'}:
        raise Refused('Cannot combine --first-runes with --first-combos or --first-attr-combos '
                      '(as spin.sh). Select the required target.')
    return out


def cell_center(c):
    return layout.cell_center(c[0], c[1])


_COIN = None


def is_pve(img):
    """PvE battles show the gold coin icon at the top left; the arena shows a trophy and score.
    The coin must match the saved coin template at its fixed place."""
    global _COIN
    if img is None or img.shape[:2] != (2340, 1080):
        return False
    if _COIN is None:
        _COIN = layout.load().anchor_image('pve_coin', gray=True)   # layouts/CURRENT/anchors/pve_coin.png
    x1, y1, x2, y2 = layout.load().region('pve_coin_search')
    roi = cv2.cvtColor(img[y1:y2, x1:x2], cv2.COLOR_BGR2GRAY)
    if float(roi.std()) < 1:
        return False
    score = cv2.matchTemplate(roi, _COIN, cv2.TM_CCOEFF_NORMED).max()
    return bool(score >= 0.85)


def crack_scores(img):
    centers = [(layout.cell_center(c, r), r, c) for r in range(5) for c in range(6)]
    crops = [img[y - 60:y + 60, x - 60:x + 60] for (x, y), _, _ in centers]
    return np.array([(crack_mask(x) != 0).mean() for x in crops]).reshape(5, 6)


def weathered(pre, frozen, held):
    a, b = crack_scores(pre), crack_scores(frozen)
    return [(c, r) for r in range(5) for c in range(6)
            if (c, r) != held and b[r, c] > .07 and b[r, c] - a[r, c] > .05]


def hue_ok(img, c, letter):
    if letter not in HUE:
        return False
    x, y = cell_center(c)
    p = cv2.cvtColor(img[y - 55:y + 55, x - 55:x + 55], cv2.COLOR_BGR2HSV).reshape(-1, 3)
    m = p[(p[:, 1] > 120) & (p[:, 2] > 120)]
    if len(m) < 2000:
        return False
    h = float(np.median(m[:, 0]))
    return any(a <= h <= b for a, b in HUE[letter])


# Enhanced runes (white sparkle) match like normal runes. Mean colours of the enhanced signatures in
# phone/autospin.js (no enhanced Wood is known there); a single frame reads them as an electric
# candidate ("Water^"), because the flicker test needs several frames.
ENHANCED_RGB = {'w': (118, 193, 239), 'f': (246, 101, 67), 'l': (241, 188, 51), 'd': (225, 77, 237),
                'h': (253, 183, 204)}
ELECTRIC_RGB = ((172, 248, 247), (191, 251, 250))
ENHANCED_TOL = 15.0
# MaaTouch ends with exit 137 (it kills itself) after our stdin close; the phone prints "Killed".
# Verified on the phone with header-only sessions (no touch packets): rc 137 every time.
MAATOUCH_END_CODES = (0, None, 137)
EOF_WAIT = 3.0  # seconds to read MaaTouch's status stream through EOF after the close


class Board(list):
    """A board of letters; .enhanced maps (col, row) -> letter for cells read as enhanced runes."""
    enhanced = {}


def parse_shadow(text):
    rows = [l for l in text.splitlines() if l.count('|') == 5][:5]
    if len(rows) != 5:
        return None
    out = []
    for row in rows:
        cells = []
        for c in row.split('|'):
            label, conf = c.strip().rsplit(' ', 1)
            base, _, variant = label.partition(':')
            # Ordinary and enhanced runes are planned; shocked, locked and other variants are unknown.
            letter = LETTER.get(base, '?') if variant in ('normal', 'enhanced') else '?'
            cells.append((letter, float(conf), variant))
        out.append(cells)
    return out


def classify(png, img, overlay, timeout=20):
    """Board letters. Ordinary cells need confidence >= .55; overlay cells always need hue agreement."""
    try:
        res = sp.run([sys.executable, str(ROOT / 'phone/tools/shadow_board.py'), str(png)],
                     capture_output=True, text=True, timeout=timeout)
    except sp.TimeoutExpired:
        return None  # no reading in time: no route
    cells = parse_shadow(res.stdout)
    if cells is None:
        return None
    board = Board()
    board.enhanced = {}
    for r in range(5):
        row = []
        for c in range(6):
            t, conf, variant = cells[r][c]
            ok = hue_ok(img, (c, r), t) if (c, r) in overlay else conf >= .55
            row.append(t if ok and t != '?' else '?')
            if ok and t != '?' and variant == 'enhanced':
                board.enhanced[(c, r)] = t
        board.append(row)
    return board


def enhanced_as_candidate(label_rgb, letter):
    """True if a cell that a single frame reads as the electric candidate 'Water^' is really the
    enhanced rune of LETTER: its mean colour must sit on that enhanced signature and be nearer to
    it than to either electric signature."""
    parts = label_rgb.split(':')
    if len(parts) not in (2, 3) or (len(parts) == 3 and parts[2] != '0'):
        return False  # an unknown cell is never an enhanced rune
    label, rgb = parts[0], parts[1]
    sig = ENHANCED_RGB.get(letter)
    try:
        rgb = tuple(int(v) for v in rgb.split('.'))
    except ValueError:
        return False
    if label != 'Water^' or sig is None or len(rgb) != 3:
        return False
    d = math.dist(rgb, sig)
    return d <= ENHANCED_TOL and all(d < math.dist(rgb, e) for e in ELECTRIC_RGB)


SERIAL_IN_USE = None   # work order 76 round 2: the serial that gets the input (set by run()); the device class of a provisional judge answer follows it


def autospin_ordinary(img, timeout=30, enhanced=None):
    """Second, independent reader: autospin must see 30 ordinary runes (no locks, shocks,
    puzzle outline or other special cells). Returns the letters or None.
    ENHANCED {(col,row): letter}: cells that the shadow reader called enhanced. Autospin reads such a
    cell in one frame as the electric candidate 'Water^' and aborts; then (and only then) its
    per-cell colours are checked against the enhanced signature of that letter. Every other cell
    must still be an ordinary rune."""
    rgba = cv2.cvtColor(img, cv2.COLOR_BGR2RGBA).tobytes()
    cmd = ['node', str(ROOT / 'phone/autospin.js'), '--turn-frame', '--dry', '--inspect-cells']
    if enhanced:
        cmd.append('--cell-rgb')
    try:
        res = sp.run(cmd, input=rgba, capture_output=True, timeout=timeout)
    except sp.TimeoutExpired:
        return None
    m = re.search(rb'ORDINARY_CELLS=([A-Za-z,]+)', res.stdout)
    if res.returncode == 0 and not m and enhanced:
        raw = re.search(rb'CELL_RGB=(\S+)', res.stdout)
        entries = raw[1].decode().split(',') if raw else []
        if len(entries) != 30:
            return None
        board = []
        needs_answer = []  # enhanced runes read as 'Water^': the user must have answered for these pixels
        for r in range(5):
            row = []
            for c in range(6):
                entry = entries[r * 6 + c]
                fields = entry.split(':')
                if len(fields) != 3 or fields[2] != '0':
                    return None  # autospin calls this cell unknown (or the line is malformed): refuse
                name = fields[0].lower()
                if name in LETTER:
                    row.append(LETTER[name])
                elif (c, r) in enhanced and enhanced_as_candidate(entry, enhanced[(c, r)]):
                    row.append(enhanced[(c, r)])
                    needs_answer.append((c, r, fields[0]))
                else:
                    return None
            board.append(row)
        if needs_answer:
            try:
                special_cells.require_answers(img, needs_answer, serial=SERIAL_IN_USE or '')   # '' = no known serial = a real phone
            except (special_cells.Refused, ValueError):
                return None  # no user answer for an unknown or special rune: refuse
        return board
    if res.returncode != 0 or not m:
        return None
    names = m[1].decode().lower().split(',')
    if len(names) != 30 or any(n not in LETTER for n in names):
        return None
    return [[LETTER[names[r * 6 + c]] for c in range(6)] for r in range(5)]


def board_mismatch(frozen_board, expected, marks=()):
    """Cells where the frozen board disagrees with the expected board after the step.
    Unknown cells count as disagreement, except weathered cells, which may read as '?'."""
    if frozen_board is None:
        return ['unreadable']
    bad = []
    for r in range(5):
        for c in range(6):
            got = frozen_board[r][c]
            if (c, r) in marks and got == '?':
                continue
            if got != expected[r][c]:
                bad.append((c, r))
    return bad


class Device:
    def __init__(self, serial):
        self.a = adb_seam.command(serial)
        self._guard_pushed = False
        self.guard_token = None
        self.sessions = {}  # PID -> token of this run's touch session
        self.tokens = {}  # PID -> token of the attempt that this run armed

    def sh(self, cmd, timeout=15):
        return sp.run(self.a + ['shell', cmd], capture_output=True, text=True, timeout=timeout).stdout

    def signal(self, sig, pid, timeout=15):
        """Send STOP or CONT; True only when the device confirms success."""
        tok = self.tokens.get(str(pid))
        if tok and sig in ('STOP', 'CONT'):
            # Through the guard script: the phone orders STOP against expiry for this attempt.
            return 'SIGNAL_OK' in self._guard(sig.lower(), pid, 0, timeout, token=tok)
        out = self.sh(f'su -c "kill -{sig} {pid} && echo SIGNAL_OK"', timeout=timeout)
        return 'SIGNAL_OK' in out

    def push_guard(self, timeout=15):
        """Copy the guard script to the phone once per run (LF line ends, no shell quoting)."""
        if self._guard_pushed:
            return True
        with tempfile.TemporaryDirectory() as d:
            f = Path(d) / 'freeze-guard.sh'
            f.write_bytes(GUARD_SH.encode('ascii'))
            r = sp.run(self.a + ['push', str(f), GUARD_PATH], capture_output=True, timeout=timeout)
        self._guard_pushed = r.returncode == 0
        return self._guard_pushed

    def _guard(self, verb, pid, seconds=0, timeout=15, token=None):
        # One level of single quotes only: adb joins the words, the phone shell parses them once.
        self.guard_token = token or str(time.time_ns())
        return self.sh(f"su -c 'sh {GUARD_PATH} {verb} {int(pid)} {int(seconds)} {self.guard_token}'",
                       timeout=timeout)

    def arm_guard(self, pid, seconds, timeout=15):
        """Dead-man switch on the phone, armed BEFORE STOP: a background job sends CONT
        after SECONDS even if this host hangs. Any older guard for the PID is replaced.
        The job is tagged 'freeze-guard.sh run PID' and its PID is kept in a PID file.
        Returns the guard PID, or None when the phone does not confirm it."""
        if not self.push_guard(timeout=timeout):
            return None
        token = str(time.time_ns())
        self.tokens[str(pid)] = token  # kept on a timeout too, so cleanup can still disarm it
        m = re.search(r'GUARD=(\d+)', self._guard('arm', pid, seconds, timeout, token=token))
        if not m:
            self.tokens.pop(str(pid), None)
            return None
        return m[1]  # STOP, CONT and disarm reuse the token

    def reserve_session(self, pid, timeout=10):
        """Reserve the game PID for ONE touch session (until release_session). True if reserved."""
        if not self.push_guard(timeout=timeout):
            return False
        token = str(time.time_ns())
        self.sessions[str(pid)] = token  # saved BEFORE the request: an uncertain reply can be undone
        try:
            out = self._guard('reserve', pid, 0, timeout, token=token)
        except (sp.TimeoutExpired, TimeoutError, OSError):
            out = ''
        if 'RESERVED' in out and 'BUSY' not in out and 'FAIL' not in out:
            return True
        if 'BUSY_SESSION' in out:  # certain: somebody else holds it, nothing of ours
            self.sessions.pop(str(pid), None)
            return False
        # uncertain (timeout, lost reply, shell error): try to undo with our token
        try:
            rel = self._guard('release', pid, 0, timeout, token=token)
        except (sp.TimeoutExpired, TimeoutError, OSError):
            rel = ''
        if 'RELEASED' in rel or 'NOT_OWNER' in rel:  # undone, or never ours
            self.sessions.pop(str(pid), None)
        return False  # else the token stays: the caller reports the PID for a manual clean-up

    def release_session(self, pid, timeout=10):
        tok = self.sessions.get(str(pid))
        if not tok:
            return False
        out = self._guard('release', pid, 0, timeout, token=tok)
        if 'RELEASED' in out:
            self.sessions.pop(str(pid), None)
            return True
        return False

    def guard_idle(self, pid, timeout=10):
        """True only when the phone reports no guard, no lock holder, no active token and a game
        process that is not stopped. Anything else: refuse (strict rule)."""
        if not self.push_guard(timeout=timeout):
            return False
        return 'IDLE' in self._guard('check', pid, 0, timeout, token='x')

    def disarm_guard(self, pid, timeout=10):
        """Remove the guard of THIS attempt. True when the phone confirms: DISARMED, or
        NOT_OWNER (a newer attempt owns the PID; its guard is left alone)."""
        tok = self.tokens.get(str(pid))
        if not tok or not self.push_guard(timeout=timeout):
            return False
        out = self._guard('disarm', pid, 0, timeout, token=tok)
        if 'DISARMED' in out:
            self.tokens.pop(str(pid), None)
            return True
        return 'NOT_OWNER' in out

    def record_alive(self, rec_pid, name):
        out = self.sh(f'tr "\\0" " " < /proc/{rec_pid}/cmdline 2>/dev/null')
        return 'screenrecord' in out and name in out

    def png(self, path, timeout=20):
        if Path(path).exists():   # work order 62: a capture never replaces a saved frame (answers cite them by hash)
            raise ValueError(f'File already exists: {path}')
        data = sp.check_output(self.a + ['exec-out', 'screencap', '-p'], timeout=timeout)
        with Path(path).open('xb') as dest:
            dest.write(data)
        return cv2.imdecode(np.frombuffer(data, np.uint8), cv2.IMREAD_COLOR)

    def touch(self):
        """Start MaaTouch. Return the process after a complete, valid header, else None."""
        p = sp.Popen(self.a + ['shell', MAATOUCH], stdin=sp.PIPE, stdout=sp.PIPE, bufsize=0)
        lines = queue.Queue()

        def reader():
            buf = b''
            while True:
                ch = p.stdout.read(1)
                if not ch:
                    lines.put(None)
                    return
                buf += ch
                if ch == b'\n':
                    lines.put(buf.decode(errors='replace').strip())
                    buf = b''
        threading.Thread(target=reader, daemon=True).start()
        if header_ok(lines, HEADER_WAIT):
            p.status_lines = lines  # later injector messages are checked at cleanup
            return p
        p.kill()
        return None

    def record_start(self, name):
        pid = self.sh(f'nohup screenrecord --time-limit 120 /sdcard/{name} >/dev/null 2>&1 & echo $!').strip()
        return pid if pid.isdigit() else None

    def record_stop(self, pid, name, out):
        """Stop only our recorder (checked by its unique file name), pull, then delete the phone copy.
        Returns the local path, or a message with the remote path on failure."""
        def status():
            out = self.sh(f'if [ -e /proc/{pid} ]; then tr "\\0" " " < /proc/{pid}/cmdline; echo; '
                          f'echo PROC_EXISTS; else echo PROC_GONE; fi')
            if 'PROC_GONE' in out:
                return 'gone'
            if 'PROC_EXISTS' in out:
                ident = out.split('PROC_EXISTS')[0].strip()
                if not ident:
                    return 'unknown'  # process exists, identity unreadable
                return 'ours' if name in ident else 'gone'  # the PID now belongs to another process
            return 'unknown'
        state = status()
        if state == 'ours':
            self.sh(f'kill -INT {pid}')
            for _ in range(20):
                time.sleep(0.5)
                state = status()
                if state != 'ours':
                    break
        if state != 'gone':
            return f'recorder exit not confirmed; remote copy kept at /sdcard/{name}'
        r = sp.run(self.a + ['pull', f'/sdcard/{name}', str(out)], capture_output=True, timeout=60)
        if r.returncode == 0 and Path(out).exists() and Path(out).stat().st_size > 0:
            try:
                gone = self.sh(f'rm -f /sdcard/{name}; if [ -e /sdcard/{name} ]; then echo STILL; else echo REMOVED; fi')
                err = ''
            except (sp.TimeoutExpired, TimeoutError, OSError) as e:  # the pull is confirmed; keep its path
                gone, err = '', f' - removal failed: {e!r}'
            if 'REMOVED' in gone:
                return str(out)
            return f'{out} (saved, but the phone copy was NOT removed: /sdcard/{name}{err})'

        return f'not saved; remote copy kept at /sdcard/{name}'


def header_ok(lines, wait):
    """MaaTouch header: '^ contacts width height pressure' then '$ pid'."""
    end = time.monotonic() + wait
    caps = False
    while time.monotonic() < end:
        try:
            line = CLOCK.get(lines, max(0.01, end - time.monotonic()))
        except queue.Empty:
            return False
        if line is None:
            return False
        m = re.fullmatch(r'\^\s+(\d+)\s+(\d+)\s+(\d+)\s+(\d+)', line)
        if m:
            contacts, w, h, pressure = map(int, m.groups())
            if caps or contacts < 1 or pressure < 100 or (w, h) != (1080, 2340):
                return False
            caps = True
        elif re.fullmatch(r'\$\s+([1-9]\d*)', line):
            return caps
        elif not re.fullmatch(r'v\s+\d+', line):
            return False  # malformed header record
    return False


PLAN_TEXT = {}  # (run dir, tag) -> solver log text kept in memory while the game is paused (plan(defer=True))


class RealClock:
    """The waits on worker threads and queues. Production uses real time; the tests install a virtual clock
    (test_freeze_live.VirtualClock) so that no test waits for real. time.sleep and time.monotonic are read from
    the `time` module at each call, so a test can replace that too."""
    @staticmethod
    def spawn(target):
        worker = threading.Thread(target=target, daemon=True)
        worker.start()
        return worker

    @staticmethod
    def join(worker, timeout):
        worker.join(timeout)

    @staticmethod
    def get(lines, timeout):
        return lines.get(timeout=timeout)   # raises queue.Empty


CLOCK = RealClock()


def bounded_call(fn, deadline):
    """Run FN in a daemon thread and wait for it at most until DEADLINE (monotonic). Returns (result, timed_out);
    an exception of FN (also Ctrl+C-like ones) is raised here. A late FN is abandoned, its result is discarded."""
    box = {}

    def work():
        try:
            box['res'] = fn()
        except BaseException as e:  # noqa: BLE001 - re-raised in the caller
            box['exc'] = e
    worker = CLOCK.spawn(work)
    CLOCK.join(worker, max(0.0, deadline - time.monotonic()))
    if 'exc' in box:
        raise box['exc']
    if 'res' in box:
        return box['res'], False
    return None, True


def plan(board, start, run, solver, blocked=(), exact=None, timeout=60, defer=False):
    """Dry-run autospin from START on a typed board. Return a verified path or None.
    DEFER: keep the solver log in PLAN_TEXT instead of writing plan-TAG.log (the caller writes it after UP)."""
    rows = [' '.join(board[r][c] + ('!' if (c, r) in blocked else '') for c in range(6)) for r in range(5)]
    tag = exact or 'plan'
    bf = Path(run) / f'board-{tag}.txt'
    bf.write_text('\n'.join(rows) + '\n', encoding='ascii')
    cmd = ['node', str(ROOT / 'phone/autospin.js'), '--board', str(bf), '--dry',
           '--start', f'{start[0]},{start[1]}'] + solver
    if exact is not None:
        cmd += ['--first-combos', str(exact)]
    env = dict(os.environ, ANDROID_SERIAL='none-offline-plan', TOS_SERIAL='none-offline-plan')
    try:
        # Work order 134 (issue #85): the solver writes UTF-8. `text=True` alone decoded its log with the locale of the machine (cp1252 on the
        # development machine: the dash of `BOARD — DETECTED` became three other characters, and a byte that cp1252 does not know would end
        # the tool with UnicodeDecodeError; UTF-8 on macOS): the same log gave another text on another machine.
        res = sp.run(cmd, capture_output=True, encoding='utf-8', errors='replace', timeout=timeout, env=env)
    except sp.TimeoutExpired:
        return None  # no plan in time: no route
    text = res.stdout or ''
    def keep(text_):
        if defer:
            PLAN_TEXT[(str(Path(run)), str(tag))] = text_
        else:
            (Path(run) / f'plan-{tag}.log').write_text(text_, encoding='utf-8')
    if res.returncode != 0 or not re.search(r'(?m)^\[TOS\] DRY_RUN=1', text):
        keep(text)
        return None
    keep(text)
    try:
        path = route(text)
    except ValueError:
        return None
    if path[0] != tuple(start) or set(blocked) & set(path):
        return None
    cap = int(solver[solver.index('--max-path') + 1]) if '--max-path' in solver else MAX_MOVES
    if len(path) - 1 > min(cap, MAX_MOVES):
        return None  # longer than the requested limit: the move timer could cut it short
    if exact is not None and first_batch([''.join(r) for r in board], path) != exact:
        return None
    return path


def precheck(dev, pid_expected=None, timeout=15):
    if 'mWakefulness=Awake' not in dev.sh('dumpsys power', timeout=timeout):
        raise Refused('Screen is not awake.')
    focus = dev.sh('dumpsys window | grep mCurrentFocus', timeout=timeout)
    if not re.search(rf'\s{re.escape(PKG)}/', focus):
        raise Refused('Tower of Saviors is not focused.')
    pids = dev.sh(f'pidof {PKG}', timeout=timeout).split()
    if len(pids) != 1 or not pids[0].isdigit():
        raise Refused(f'Expected one game process, got {pids}.')
    if pid_expected and pids[0] != pid_expected:
        raise Refused('The game process changed.')
    return pids[0]


def same_board(a, b):
    """Every one of the 30 cells must be unchanged (per-cell mean difference)."""
    for r in range(5):
        for c in range(6):
            x, y = cell_center((c, r))
            d = cv2.absdiff(a[y - 70:y + 70, x - 70:x + 70], b[y - 70:y + 70, x - 70:x + 70])
            if float(d.mean()) > 6.0:
                return False
    return True


ORB_DETECTORS = ('shadow', 'auto')  # shadow: log only; auto: write the answer when the detector is confident
DEMO_MAX_MOVES = 8  # a demo route is short
# Enhanced runes (white sparkle) score about 0.08 on the crack detector with no crack at all. In a demo, an
# idle mark on a cell that the shadow reader called enhanced and that scores below this is artwork, not a
# weather mark; an enhanced cell at or above it stays blocked and is reported as uncertain.
ENHANCED_ART_MAX = 0.12
# Only artwork that is VERIFIED clean is exempt: the crack mask of the cell must stay inside the mask of a saved
# clean enhanced rune of the same colour (a reference crop exists for Dark only). Any other pattern, however
# faint, is ambiguous (a 60 % crack on enhanced Dark scores 0.107, below the cutoff).
ENHANCED_REF = {'d': 'enhanced-dark-cell.png'}  # 180 x 180 crop of one cell, in FX
ENHANCED_EXTRA_MAX = 20  # pixels of a 120 x 120 cell crop that may lie outside the reference art (clean: 0)
_ENH_MASKS = {}
RUNE_NAME = dict(w='water', f='fire', g='wood', l='light', d='dark', h='heart')


def detect_orbs(frozen):
    """The orb counter (phone/tools/orb_count.py) on the frozen frame; never raises. Returns its result dict,
    or a dict with count None and the error."""
    try:
        tools = str(ROOT / 'phone/tools')
        if tools not in sys.path:
            sys.path.insert(0, tools)
        import orb_count
        return orb_count.count_orbs(frozen)
    except Exception as e:  # noqa: BLE001 - a failing detector never blocks the turn
        return dict(count=None, confidence=0.0, confident=False, boxes=[], reason=f'detector error: {e!r}')


class OrbDetector:
    """The orb counter in a daemon worker thread. get(TIMEOUT) waits at most that long (auto: until the freeze
    deadline; shadow: not at all, it never holds up the agent). A late result is discarded."""

    def __init__(self, frozen):
        self.box = {}
        self.worker = CLOCK.spawn(lambda: self.box.update(res=detect_orbs(frozen)))

    def done(self):
        return 'res' in self.box

    def get(self, timeout):
        CLOCK.join(self.worker, max(0.0, timeout))
        if 'res' in self.box:
            return self.box['res']
        return dict(count=None, confidence=0.0, confident=False, boxes=[], reason='detector not finished in time',
                    pending=True)


def lookup_agent_answer(path):
    """ONE bounded lookup of the agent's answer file: a single read, no separate existence check. Returns
    (present, observed, valid, text). PRESENT comes from the same read as the value, so a file that is removed
    or replaced a moment later cannot discard what was seen. OBSERVED is any signed integer that was written
    (kept for the record and the review, also '04' or '-1' or '+7'); VALID is the count that may select a route
    and exists only if the stripped text is exactly 3, 4 or 5 (one rule for the selection and its record)."""
    try:
        text = Path(path).read_text(encoding='ascii', errors='replace').strip()
    except FileNotFoundError:
        return False, None, None, ''  # only this means "no answer yet"
    except OSError as e:  # locked, denied, a directory, a broken volume: the file is THERE but cannot be read
        return True, None, None, f'unreadable: {type(e).__name__}'
    observed = int(text) if re.fullmatch(r'[+-]?[0-9]{1,6}', text) else None
    return True, observed, (int(text) if text in ('3', '4', '5') else None), text


def bounded_lookup(path, deadline):
    """lookup_agent_answer in a daemon thread that the host waits for at most until DEADLINE (monotonic): a read
    that stalls (a slow or hung volume) cannot hold the release. On timeout the answer counts as unreadable."""
    remaining = deadline - time.monotonic()
    timed_out = (True, None, None, 'unreadable: lookup timed out')
    if remaining <= 0:
        return timed_out
    box = {}
    worker = CLOCK.spawn(lambda: box.update(res=lookup_agent_answer(path)))
    CLOCK.join(worker, max(0.0, deadline - time.monotonic()))
    return box.get('res', timed_out)


def read_agent_answer(path):
    """(observed, valid, text) of one lookup; see lookup_agent_answer."""
    return lookup_agent_answer(path)[1:]


def orb_review_item(rd, token, det, agent, conflicts=None):
    """A question for the user (ask_user.py style) when the detector and the agent disagree: the frozen frame
    is copied next to it. Returns the file name, or None when it could not be written."""
    try:
        img = f'orb-review-{token}-frozen.png'
        shutil.copy2(Path(rd) / 'frozen.png', Path(rd) / img)
        lines = ['# Recognition question', '', 'Stop input until the user answers.', '',
                 f'[Frozen frame]({img})', '',
                 f'- Agent answer: {agent}' + (f' ({conflicts[0]["timing"]})' if conflicts else ''),
                 *([f'- Conflicting agent observations: '
                    + '; '.join(f'{c["value"]} {c["timing"]}' for c in conflicts)] if conflicts else []),
                 f'- Detector: {det.get("count")} (confidence {det.get("confidence")}, confident {det.get("confident")}'
                 + (f', {det.get("reason")}' if det.get('reason') else '') + ')',
                 f'- Detector boxes: {det.get("boxes")}', '',
                 'How many white combo orbs (光球 with a clover) are on this frame? '
                 'Do not count the smaller status icon under "CD".']
        name = f'orb-review-{token}.md'
        tmp = Path(rd) / (name + '.tmp')
        tmp.write_text('\n'.join(lines) + '\n', encoding='utf-8')
        os.replace(tmp, Path(rd) / name)
        return name
    except OSError:
        return None


def copy_evidence(rd, src, dst):
    """Copy RUN/src to RUN/dst (atomically). Returns (dst, None), or (None, error text) when it failed."""
    try:
        tmp = Path(rd) / (dst + '.tmp')
        shutil.copy2(Path(rd) / src, tmp)
        os.replace(tmp, Path(rd) / dst)
        return dst, None
    except OSError as e:
        return None, repr(e)


def enhanced_ref_mask(letter):
    """Crack mask (120 x 120, dilated by 5) of the saved clean enhanced rune of LETTER, or None."""
    if letter not in ENHANCED_REF:
        return None
    if letter not in _ENH_MASKS:
        crop = cv2.imread(str(FX / ENHANCED_REF[letter]))
        if crop is None or crop.shape[:2] != (180, 180):
            _ENH_MASKS[letter] = None
        else:
            m = (crack_mask(crop[30:150, 30:150]) != 0).astype(np.uint8)
            _ENH_MASKS[letter] = cv2.dilate(m, np.ones((5, 5), np.uint8)) != 0
    return _ENH_MASKS[letter]


def verified_clean_art(img, cell, letter):
    """True only if the crack mask of the cell lies inside the reference artwork of an enhanced rune."""
    ref = enhanced_ref_mask(letter)
    if ref is None:
        return False
    x, y = cell_center(cell)
    mask = crack_mask(img[y - 60:y + 60, x - 60:x + 60]) != 0
    return int((mask & ~ref).sum()) <= ENHANCED_EXTRA_MAX


def safe_route(board, start, targets, max_moves=DEMO_MAX_MOVES, blocked=()):
    """Shortest route from START into the nearest cell of TARGETS that makes no match on the way.
    BOARD is the letters after the step (the held rune on START). BLOCKED cells are never entered and
    the route ends at its first contact with a target. Breadth first over (held cell, board layout)
    states, so a route may pass a cell again when the board has changed. Every state on the way, the
    last swap into the target included, must have zero combos; the result is replayed once more.
    Returns the path (START first) or None."""
    blocked = {tuple(b) for b in blocked}
    targets = {tuple(t) for t in targets} - blocked  # a blocked cell is never a target
    start = tuple(start)
    cur = [list(r) for r in board]
    count = lambda b: first_batch([''.join(r) for r in b], [start])  # combos of a board as it stands
    if not targets or start in targets or start in blocked or count(cur) != 0 or max_moves < 1:
        return None
    layout = lambda pos, b: (pos, ''.join(''.join(r) for r in b))
    seen = {layout(start, cur)}
    frontier = [([start], cur)]
    for _ in range(int(max_moves)):
        nxt = []
        for path, b in frontier:
            x, y = path[-1]
            for step in ((x + 1, y), (x - 1, y), (x, y + 1), (x, y - 1)):
                if not (0 <= step[0] <= 5 and 0 <= step[1] <= 4) or step in blocked:
                    continue
                nb = [r[:] for r in b]
                nb[y][x], nb[step[1]][step[0]] = nb[step[1]][step[0]], nb[y][x]
                if count(nb) != 0:  # a match after this swap: dead end
                    continue
                key = layout(step, nb)
                if key in seen:
                    continue
                seen.add(key)
                cand = path + [step]
                if step in targets:
                    rows = [''.join(r) for r in board]
                    ok = all(first_batch(rows, cand[:k + 1]) == 0 for k in range(1, len(cand)))
                    return cand if ok else None
                nxt.append((cand, nb))
        frontier = nxt
    return None


class RouteCancelled(Exception):
    """The route was withdrawn before its first packet (nothing was sent): release in place."""


def send_route(write, pts, active, budget, before_first=None, *, pause_ms=15):
    """Send the route packets. The turn budget and the packet gap are checked after the sleep and
    after every write, the last one included; an overrun raises (the caller releases once, exit 3).
    BEFORE_FIRST runs once at the first write boundary (after the first sleep, right before the first
    packet): the last point where the route can still be cancelled (RouteCancelled) or refused."""
    last = time.monotonic()
    first = True
    for px, py in pts:
        if active() > budget:
            raise RuntimeError('turn time budget used up; no more moves')
        time.sleep(pause_ms / 1000)
        if active() > budget:
            raise RuntimeError('turn time budget used up after the sleep; no more moves')
        if first and before_first is not None:
            before_first(last + MAX_GAP)
        first = False
        if time.monotonic() - last > MAX_GAP:
            raise RuntimeError('stall during the route; release in place')
        write(f'm 0 {px} {py} 100\nc\n')
        if active() > budget:
            raise RuntimeError('turn time budget used up by a write; route not trusted')
        if time.monotonic() - last > MAX_GAP:  # the write time counts in the gap
            raise RuntimeError('stall in a move write; no more moves')
        last = time.monotonic()


def run(args, dev=None):
    """Single thread. While the game is paused, every blocking call gets a timeout no longer
    than the time left before one deadline; after the deadline no route is sent."""
    rd = Path(args.run)
    rd.mkdir(parents=True, exist_ok=True)
    demo_id = f'demo-{int(time.time() * 1000)}'  # unique per attempt: summary, plan and evidence names
    evidence = {}

    defer_log = False
    pending_log = []

    def emit(stamp, s, show=True):
        try:
            with (rd / 'actions.log').open('a', encoding='utf-8') as f:
                print(stamp.astimezone().isoformat(), '|', s, file=f)
        except Exception:  # noqa: BLE001 - a log error must not interrupt cleanup
            pass
        if show:
            try:
                print(s, flush=True)
            except Exception:  # noqa: BLE001
                pass

    def log(s):
        entry = (datetime.now(), s)
        if defer_log:
            # paused: no file access. The console line (the orb prompt with the answer path included) is shown
            # at once; the log file gets the line after CONT and UP.
            try:
                print(s, flush=True)
            except Exception:  # noqa: BLE001
                pass
            pending_log.append(entry)
        else:
            emit(*entry)

    if not args.serial:
        raise Refused('Set TOS_SERIAL / --serial to the verified phone.')
    if not valid_serial(args.serial):
        raise Refused('The serial must be a USB serial or a Wi-Fi ADB serial IP:PORT.')
    global SERIAL_IN_USE
    SERIAL_IN_USE = args.serial
    try:
        profile = touch_profile.selected()
    except ValueError as e:
        raise Refused(str(e)) from e
    log(f'touch profile {profile.name}')
    fresh = check_fresh_limit(getattr(args, 'fresh_limit', FRESH_LIMIT))
    log(f'fresh limit {fresh:g} s (pre-touch capture timeout and capture age)')
    S, N = tuple(args.start), tuple(args.step)
    if not (0 <= S[0] <= 5 and 0 <= S[1] <= 4 and 0 <= N[0] <= 5 and 0 <= N[1] <= 4):
        raise Refused('Cells must be on the 6x5 board.')
    if abs(S[0] - N[0]) + abs(S[1] - N[1]) != 1:
        raise Refused('The step must go to a neighbour cell.')
    solver = solver_flags(args.solver, args.mode)
    orb_detector = getattr(args, 'orb_detector', 'shadow')
    if orb_detector not in ORB_DETECTORS:
        raise Refused(f'--orb-detector must be one of {", ".join(ORB_DETECTORS)}.')
    if orb_detector != 'shadow' and args.mode != 'orbs':
        raise Refused('--orb-detector auto works in orbs mode only.')
    demo_on = bool(getattr(args, 'demo', False))
    if demo_on and args.mode == 'reveal':
        raise Refused('--demo works in weather and orbs modes only.')
    budget = getattr(args, 'move_budget', MOVE_BUDGET)
    if not (isinstance(budget, (int, float)) and math.isfinite(budget) and budget > 0):
        raise Refused('The move budget must be a finite positive number of seconds.')
    dev = dev or Device(args.serial)
    pid = precheck(dev)
    pre = dev.png(rd / 'idle.png')
    if demo_on:  # evidence under the attempt ID: the next turn overwrites idle.png and frozen.png
        evidence['idle_image'], err = copy_evidence(rd, 'idle.png', f'{demo_id}-idle.png')
        if evidence['idle_image'] is None:
            raise Refused(f'Demo: the idle image could not be saved ({err}).')
    if not is_pve(pre):
        raise Refused('Not a PvE battle screen (no gold coin icon). Arena use is refused.')
    expected = None
    if args.mode != 'reveal':
        idle = classify(rd / 'idle.png', pre, overlay=set())
        if idle is None or any('?' in r for r in idle):
            raise Refused('Idle board is not fully recognized (or has non-ordinary runes).')
        enh = getattr(idle, 'enhanced', None)
        if autospin_ordinary(pre, **({'enhanced': enh} if enh else {})) != idle:
            raise Refused('autospin does not confirm 30 ordinary runes matching the board reading.')
        if idle[S[1]][S[0]] == idle[N[1]][N[0]]:
            raise Refused('Start and step cells have the same rune; a missed step could not be detected.')
        if demo_on:
            # The release in place (or the safe route) must not cost the enemy anything: the idle board and
            # the board after the opening swap must have no match at all.
            idle_rows = [''.join(r) for r in idle]
            if first_batch(idle_rows, [S]) != 0:
                raise Refused('Demo: the idle board already has a match.')
            if first_batch(idle_rows, [S, N]) != 0:
                raise Refused('Demo: the opening swap would make a combo.')
        expected = [r[:] for r in idle]
        expected[S[1]][S[0]], expected[N[1]][N[0]] = idle[N[1]][N[0]], idle[S[1]][S[0]]

    existing = []
    artwork = uncertain = []
    if args.mode == 'weather':
        a0 = crack_scores(pre)
        existing = [(c, r) for r in range(5) for c in range(6) if a0[r, c] > .07]
        if demo_on:
            enh = getattr(idle, 'enhanced', None) or {}
            artwork = [m for m in existing if m in enh and a0[m[1], m[0]] < ENHANCED_ART_MAX
                       and verified_clean_art(pre, m, enh[m])]
            uncertain = [m for m in existing if m in enh and m not in artwork]
            existing = [m for m in existing if m not in artwork]  # uncertain cells stay blocked
        if S in existing or N in existing:
            raise Refused(f'Start or step cell is already weathered: {existing}')
    demo = dict(mode=args.mode, demo=True, id=demo_id, start=list(S), step=list(N),
                weathered_new=None, weathered_existing=None, weathered_runes=None, weathered_rune_names=None,
                weathered_artwork=None, weathered_uncertain=None, weathered_unreliable=None, evidence_errors=[],
                orb_count=None, orb_detector=None, best_path=None, best_first_combos=None, best_solver_combos=None,
                best_plan_file=None, proposed_path=None, sent_path=None, transmission='none',
                packets_total=None, packets_sent=0, reason=None, final_error=None, causes=[], outcome=None,
                idle_image=None, frozen_image=None, video=None, summary_file=None) if demo_on else None
    if demo is not None and args.mode == 'weather':
        # idle marks (and their rune types) are known before DOWN; weathered_new stays null until a frozen
        # observation exists
        demo['weathered_existing'] = [list(m) for m in sorted(set(existing))]
        demo['weathered_artwork'] = [list(m) for m in sorted(artwork)]    # enhanced art, not weathering
        demo['weathered_uncertain'] = [list(m) for m in sorted(uncertain)]  # enhanced and high: blocked
        demo['weathered_runes'] = {f'{c},{r}': expected[r][c] for c, r in sorted(set(existing))}
        demo['weathered_rune_names'] = {k: RUNE_NAME.get(v, v) for k, v in demo['weathered_runes'].items()}
    demo_limit = DEMO_MAX_MOVES
    if '--max-path' in solver:
        demo_limit = min(DEMO_MAX_MOVES, int(solver[solver.index('--max-path') + 1]))
    limit = FREEZE_LIMIT + (ORB_WAIT if args.mode == 'orbs' else 0)
    st = dict(down=False, stop_tried=False, cont_ok=False, cont_tries=0, up_ok=False,
              failed=False, route_sent=False, record_failed=False, stop_ok=False, disarm=False, reserved=False)
    def fail(why):
        """Mark the turn uncertain and keep the cause (demo summary: final_error)."""
        st['failed'] = True
        if demo is not None:
            demo['causes'].append(why)

    orb_evidence = {}  # the orb detector record and the review item: written after the release

    def write_orb_evidence():
        rec_ = orb_evidence.get('rec')
        if rec_ is None:
            return
        handle = orb_evidence.get('handle')

        def late_detector():
            if rec_['detector'].get('pending') and handle is not None and handle.done():
                # the worker finished since the decision: keep what it returned, a count or its own error
                rec_['detector'] = handle.box['res']
                log(f'orb detector late result: count {rec_["detector"].get("count")}, '
                    f'confident {rec_["detector"].get("confident")}'
                    + (f' ({rec_["detector"].get("reason")})' if rec_['detector'].get('reason') else ''))
        late_detector()
        path = orb_evidence.get('answer_path')
        if path is not None:  # one more read for the evidence, separate from every decision
            present_after, after, _, after_text = bounded_lookup(path, time.monotonic() + 2.0)
            if present_after:  # the status of THIS lookup: a rename right after it discards nothing
                rec_['agent_answer_after'] = after
                rec_['agent_answer_after_text'] = after_text
                if after_text.startswith('unreadable:'):
                    rec_['agent_read_error'] = after_text
        late_detector()  # the worker may have finished while the lookup was running: poll again, no waiting
        count = rec_['detector'].get('count')
        seen = [(t, v) for t, v in (('at the decision', rec_['agent_answer']),
                                    ('after the planning', rec_.get('agent_answer_reread')),
                                    ('before the first move', rec_.get('agent_answer_late')),
                                    ('after the release', rec_.get('agent_answer_after'))) if v is not None]
        conflicts = [dict(timing=t, value=v) for t, v in seen if count is not None and v != count]
        rec_['conflicts'] = conflicts
        if count is not None and seen:
            rec_['agree'] = not conflicts  # any observation that differs, not just the first number
        if conflicts:
            rec_['review_item'] = orb_review_item(rd, rec_['token'], rec_['detector'], conflicts[0]['value'], conflicts)
            log(f'orb detector ({count}, confident {rec_["detector"].get("confident")}) disagrees with the agent '
                f'({"; ".join(str(c["value"]) + " " + c["timing"] for c in conflicts)}): review item {rec_["review_item"]}')
        try:
            (rd / f'orb-detector-{rec_["token"]}.json').write_text(json.dumps(rec_, indent=1) + '\n', encoding='utf-8')
        except OSError as e:
            log(f'orb detector record not written: {e!r}')

    def note(reason):
        """Demo: remember the first cause of a release or error (later notes do not replace it)."""
        if demo is not None and not demo.get('reason'):
            demo['reason'] = reason

    plan_tags = []     # plans of this turn whose log text waits in memory
    demo_copies = []   # (tag, demo file name, note): a demo copy of a plan log, written after UP
    frozen_pending = False  # the frozen frame was captured: its demo copy is made after UP

    def planned(tag, *a, **k):
        """A plan inside the freeze window: the whole call (solver, board file, everything) is bounded by the
        freeze deadline, and the log text stays in memory (written after UP by write_plan_files)."""
        res, late = bounded_call(lambda: plan(*a, defer=True, **k), deadline)
        if late:
            note('the plan did not finish before the freeze deadline')
            log(f'plan {tag} did not finish before the deadline -> no route')
            return None
        plan_tags.append(str(tag))
        return res

    def solver_combos_text(text):
        m = re.search(r'\[TOS\] SOLVE .*?\bcombos=(\d+)', text or '')
        return int(m[1]) if m else None

    def write_plan_files():
        """After the release: the plan logs and the demo copies. A demo copy that cannot be saved makes the turn
        uncertain (exit 3: the evidence is missing); the route decision was already made from the validated plan."""
        texts = {}
        for tag in dict.fromkeys(plan_tags):
            text = PLAN_TEXT.pop((str(rd), tag), None)
            if text is None:  # a plan that wrote its own log (or a test double): use what is on disk
                try:
                    text = (rd / f'plan-{tag}.log').read_text(encoding='utf-8')
                except OSError:
                    text = None
            else:
                try:
                    (rd / f'plan-{tag}.log').write_text(text, encoding='utf-8')
                except OSError as e:
                    log(f'plan log {tag} not written: {e!r}')
            texts[tag] = text
        for tag, dst, done_note in demo_copies:
            text = texts.get(str(tag))
            try:
                if text is None:
                    raise OSError('no plan text')
                tmp = rd / (dst + '.tmp')
                tmp.write_text(text, encoding='utf-8')
                os.replace(tmp, rd / dst)
                if demo is not None:  # the link and the message only after the rename succeeded
                    demo['best_plan_file'] = dst
                    demo['best_solver_combos'] = solver_combos_text(text)
                    if done_note:
                        note(done_note)
            except BaseException as e:  # noqa: BLE001 - also an interrupt: record it, finish the cleanup
                log(f'demo plan not saved: {e!r}')
                if demo is not None:
                    demo['evidence_errors'].append(f'best plan: {e!r}')
                    demo['best_plan_file'] = None
                fail(f'the demo plan {dst} could not be saved: {e!r}')
        if demo is not None and frozen_pending:
            try:
                name, err = copy_evidence(rd, 'frozen.png', f'{demo_id}-frozen.png')
            except BaseException as e:  # noqa: BLE001
                name, err = None, repr(e)
            if name:
                evidence['frozen_image'] = name
            else:
                log(f'demo: the frozen image could not be saved ({err})')
                demo['evidence_errors'].append(f'frozen image: {err}')
                fail(f'the frozen image could not be saved: {err}')

    def record_marks(new, old):
        runes = {f'{c},{r}': expected[r][c] for c, r in sorted(set(new) | set(old))}
        demo.update(weathered_new=[list(m) for m in new], weathered_existing=[list(m) for m in old],
                    weathered_runes=runes, weathered_rune_names={k: RUNE_NAME.get(v, v) for k, v in runes.items()})

    def demo_weather(best, new, old):
        """Demo: save the best route as a dry run, send only a short safe route into a NEW weathered cell."""
        if not best:
            note('the dry solver refused: no validated best route')
            log('demo: no validated best route -> release in place')
            return []
        rows = [''.join(r) for r in expected]
        plan_file = f'{demo_id}-best-plan.log'
        text = PLAN_TEXT.get((str(rd), 'plan'))

        def save_copy():
            body = text if text is not None else (rd / 'plan-plan.log').read_text(encoding='utf-8')
            tmp = rd / (plan_file + '.tmp')
            tmp.write_text(body, encoding='utf-8')
            os.replace(tmp, rd / plan_file)
            return body
        try:
            body, late = bounded_call(save_copy, deadline)  # the weather route needs this saved plan: bounded
            err = 'did not finish before the freeze deadline' if late else None
        except OSError as e:
            body, err = None, repr(e)
        demo.update(best_path=[list(c) for c in best], best_first_combos=first_batch(rows, best),
                    best_plan_file=None if err else plan_file,
                    best_solver_combos=None if err else solver_combos_text(body))
        if err:
            demo['evidence_errors'].append(f'best plan: {err}')
            note('the best plan could not be saved before the deadline')
            log(f'demo: the best plan was not saved ({err}) -> release in place')
            return []
        log(f'demo best route (not sent): {best}; first-batch combos (replay) {demo["best_first_combos"]}, '
            f'new weathered cells and rune types before the step: '
            f'{ {k: v for k, v in demo["weathered_runes"].items() if list(map(int, k.split(","))) in demo["weathered_new"]} }')
        if not new:
            note('no newly detected weathered cell (existing marks do not prove skill 204)')
            log('demo: no new weathered cell -> release in place')
            return []
        safe = safe_route(expected, N, new, max_moves=demo_limit, blocked=old)
        if safe is None:
            note(f'no safe route of at most {demo_limit} moves into a new weathered cell')
            log('demo: no safe route into a new weathered cell -> release in place')
            return []
        demo['proposed_path'] = [list(c) for c in safe]
        log(f'demo safe route into the new weathered cell {safe[-1]}: {safe}; zero combos on every prefix')
        return safe

    mt = rec = None
    rec_name = f'freeze-probe-{int(time.time() * 1000)}.mp4'

    def injector_ok():
        lines = getattr(mt, 'status_lines', None)
        if lines is not None and not lines.empty():
            msg = lines.get_nowait()
            if msg is None:
                raise OSError('MaaTouch status stream ended early (EOF)')
            raise OSError(f'MaaTouch message: {msg!r}')

    def write(s, check=True):
        """Write one whole packet. A partial write is completed (same packet, no replay)."""
        if check:
            injector_ok()
        data = memoryview(s.encode())
        for _ in range(50):
            n = mt.stdin.write(data)
            if n is None:
                n = len(data)
            if n <= 0:
                break
            data = data[n:]
            if not len(data):
                return
        raise OSError('MaaTouch did not accept the whole packet')

    def resume(why, timeout=15):
        """One shared budget of three CONT attempts for all paths."""
        nonlocal defer_log
        if args.mode == 'orbs':
            defer_log = True  # includes cleanup paths that never reached the answer prompt
        while st['stop_tried'] and not st['cont_ok'] and st['cont_tries'] < 3:
            st['cont_tries'] += 1
            try:
                st['cont_ok'] = dev.signal('CONT', pid, timeout=timeout)
            except BaseException as e:  # noqa: BLE001 - also Ctrl+C: keep trying
                fail(f'CONT attempt {st["cont_tries"]} failed: {e!r}')
                log(f'CONT attempt {st["cont_tries"]} failed: {e!r}')
        if st['stop_tried']:
            log(f'CONT ({why}) confirmed={st["cont_ok"]}')
        return st['cont_ok'] or not st['stop_tried']

    try:
        if args.record:
            rec = dev.record_start(rec_name)
            time.sleep(0.5)
            if not rec or not dev.record_alive(rec, rec_name):
                raise Refused('Screen recording did not start.')
        if not dev.push_guard(timeout=10):
            raise Refused('Could not install the phone-side guard script.')
        if not dev.reserve_session(pid, timeout=10):
            if getattr(dev, 'sessions', {}).get(str(pid)):
                raise Refused('The reservation reply is uncertain and could not be undone. Clear it by hand: '
                              f'rm -rf /data/local/tmp/freeze-session-{pid}')
            raise Refused('Another touch session holds the game process (or the reservation could not be made).')
        st['reserved'] = True  # kept through UP; released in cleanup
        if not dev.guard_idle(pid, timeout=10):
            raise Refused('A guard, a lock, an active attempt or a stopped game exists for the game process.')
        mt = dev.touch()
        if mt is None:
            raise Refused('No valid MaaTouch header.')
        # Final guards right before DOWN; the age (default 3 s, --fresh-limit) starts before the first check and
        # request, and includes the transfer and the checks.
        t_cap = time.monotonic()
        pid = precheck(dev, pid)
        again = dev.png(rd / 'pre-down.png', timeout=fresh)
        if not is_pve(again) or not same_board(pre, again):
            raise Refused('Screen changed before touch.')
        precheck(dev, pid)
        if time.monotonic() - t_cap > fresh:
            raise Refused(f'Pre-touch capture is too old (more than {fresh:g} s).')
        x, y = cell_center(S)
        injector_ok()  # the last status check; a known refusal sends no packet at all (exit 1)
        t_down = time.monotonic()
        st['down'] = True  # armed right before the first write: cleanup always releases
        args.touched = True
        write(f'd 0 {x} {y} 100\nc\n', check=False)
        for px, py in points([S, N], profile):
            time.sleep(profile.pause_ms / 1000)
            write(f'm 0 {px} {py} 100\nc\n')
        time.sleep(0.35)
        deadline = time.monotonic() + limit
        left = lambda cap: max(0.05, min(cap, deadline - time.monotonic()))
        try:
            guard = dev.arm_guard(pid, limit + 1, timeout=max(0.5, min(5, PRE_STOP_BUDGET - (time.monotonic() - t_down))))
        except (sp.TimeoutExpired, TimeoutError) as e:
            log(f'guard arm timed out: {e!r}')
            guard = None
            st['disarm'] = True  # best effort after UP
        if not guard:
            note('the phone-side guard was not confirmed')
            log('phone-side guard not confirmed -> no pause, release in place')
            raise NoPause()
        if time.monotonic() - t_down > PRE_STOP_BUDGET:
            note('the guard was armed too late for a safe pause')
            log('guard armed too late for a safe pause -> release in place')
            st['disarm'] = True  # after UP: the finger is released first
            raise NoPause()
        st['stop_tried'] = True  # armed before the command: cleanup always resumes
        defer_log = True  # the game is about to be paused: no log file access until CONT and UP
        # STOP goes through the guard script (ordered against expiry); its timeout is the real
        # time left in the pre-STOP budget. With (almost) nothing left, do not pause at all.
        stop_left = PRE_STOP_BUDGET - (time.monotonic() - t_down)
        if stop_left < 0.05:
            note('no time left for a safe pause')
            log('no time left for a safe pause -> release in place')
            st['disarm'] = True  # after UP
            st['stop_tried'] = False
            raise NoPause()
        if not dev.signal('STOP', pid, timeout=min(stop_left, left(15))):
            raise RuntimeError('STOP not confirmed')
        st['stop_ok'] = True
        pre_active = time.monotonic() - t_down  # running game time before the pause
        log(f'STOP sent, held at {N} after step from {S}; limit {limit:.0f} s')
        rest = []
        late_stop = pre_active > PRE_STOP_BUDGET
        frozen = None
        if late_stop:
            log(f'STOP confirmed {pre_active:.1f} s after DOWN (limit {PRE_STOP_BUDGET} s): '
                'no capture, no planning, no wait -> resume and release')
        else:
            try:
                frozen = dev.png(rd / 'frozen.png', timeout=left(20))
                frozen_pending = demo is not None  # copied under the attempt ID after the release
            except (sp.TimeoutExpired, TimeoutError) as e:
                log(f'frozen capture failed in time: {e!r}')
                frozen = None
        overlay = {N, (N[0], N[1] - 1)}
        if late_stop:
            note('STOP was confirmed too late')
        elif frozen is None:
            note('no frozen frame')
            log('no frozen frame -> release in place')
        elif not is_pve(frozen):
            note('the frozen frame is not a PvE battle')
            log('frozen frame is not a PvE battle -> release in place')
        elif args.mode == 'weather':
            new_marks = sorted(set(weathered(pre, frozen, N)) - set(existing))  # an idle mark is never new
            unreliable = []
            if demo is not None and S in new_marks:
                # The opening swap moved the other rune onto the start cell: its artwork alone can raise the
                # score there, so no comparison on that cell is reliable. Never a target; kept blocked.
                unreliable = [S]
                new_marks = [m for m in new_marks if m != S]
            marks = sorted(set(new_marks) | set(existing) | set(unreliable))
            log(f'weathered cells (before and new): {marks}')
            if demo is not None:
                record_marks(new_marks, sorted(set(existing)))
                demo['weathered_unreliable'] = [list(m) for m in unreliable]
            bad = board_mismatch(classify(rd / 'frozen.png', frozen, overlay, timeout=left(20)), expected, marks)
            if bad:
                note(f'the frozen board disagrees with the expected board at {bad}')
                log(f'frozen board disagrees with the expected board at {bad} -> release in place')
            else:
                best = planned('plan', expected, N, rd, solver, blocked=marks, timeout=left(60)) or []
                if demo is None:
                    rest = best
                else:
                    rest = demo_weather(best, new_marks, sorted(set(existing) | set(unreliable)))
        elif args.mode == 'reveal':
            board = classify(rd / 'frozen.png', frozen, overlay, timeout=left(20))
            log('revealed board: ' + (' / '.join(''.join(r) for r in board) if board else 'none'))
            if board and not any('?' in r for r in board):
                enh = getattr(board, 'enhanced', None)
                other = autospin_ordinary(frozen, timeout=left(30), **({'enhanced': enh} if enh else {}))
                bad = ['unreadable'] if other is None else [
                    (c, r) for r in range(5) for c in range(6)
                    if other[r][c] != board[r][c]]
                if bad:
                    log(f'independent reader disagrees on the revealed board at {bad} -> release in place')
                else:
                    rest = planned('plan', board, N, rd, solver, timeout=left(60)) or []
        else:
            token = f'{int(time.time() * 1000)}'
            answer = rd / f'orbs-answer-{token}.txt'   # new name per attempt: no stale answers
            log(f'frozen frame {rd / "frozen.png"}; write the orb count (3, 4 or 5) to {answer}')
            defer_log = True  # the agent has the path; diagnostics must not delay CONT or UP
            bad = board_mismatch(classify(rd / 'frozen.png', frozen, overlay, timeout=left(20)), expected)
            if bad:
                note(f'the frozen board disagrees with the expected board at {bad}')
                log(f'frozen board disagrees with the expected board at {bad} -> release in place')
            else:
                # The orb detector (shadow: log only and never waited for; auto: it selects the count when it is
                # confident, waited for at most until the freeze deadline). The tool never writes the agent's file.
                det_handle = OrbDetector(frozen) if time.monotonic() < deadline else None
                det, expired, auto_n = None, False, None
                if det_handle is None:
                    log('orb detector skipped: the freeze deadline has passed')
                else:
                    # registered BEFORE any blocking wait or solve: an interrupt there still leaves the evidence
                    orb_evidence.update(
                        handle=det_handle, answer_path=answer,
                        rec=dict(token=token, mode=orb_detector, detector=det_handle.get(0),
                                 agent_answer=None, agent_answer_valid=None, agent_answer_reread=None,
                                 agent_answer_late=None, agent_answer_after=None, agent_read_error=None,
                                 cancelled_before_send=False,
                                 answer=None, answer_source=None, agree=None, conflicts=[], review_item=None))
                    if demo is not None:
                        demo['orb_detector'] = orb_evidence['rec']
                    if orb_detector == 'auto':
                        det = det_handle.get(deadline - time.monotonic())
                        orb_evidence['rec']['detector'] = det
                        log(f'orb detector (auto): count {det.get("count")}, confidence {det.get("confidence")}, '
                            f'confident {det.get("confident")}' + (f' ({det.get("reason")})' if det.get('reason') else ''))
                if orb_detector == 'auto' and time.monotonic() >= deadline:
                    expired = True
                    note('the freeze deadline passed (before or during the orb detector)')
                    log('deadline passed -> no answer, no planning, resume and release')
                if orb_detector == 'auto' and not expired:
                    if det and det.get('confident') and det.get('count') in (3, 4, 5):
                        auto_n = det['count']
                        log(f'orb detector auto: selects {auto_n}')
                    else:
                        log('orb detector auto: not confident or not 3-5 -> waiting for the agent')

                def solve(n):
                    """One exact solve, only if the freeze deadline has not passed (checked now, before each solve)."""
                    if time.monotonic() >= deadline:
                        note('the freeze deadline passed before the solve')
                        log(f'no exact-{n} solve after the deadline')
                        return None
                    return planned(n, expected, N, rd, solver, exact=n, timeout=left(60))
                # demo: read the answer first, then solve only that N with the time that is left
                plans = {} if (demo is not None or expired) else {n: solve(n) for n in (3, 4, 5)}
                if demo is None and not expired:
                    log('plans ready for N=' + ','.join(str(n) for n, p in plans.items() if p))
                a, selected_by, observed, valid = '', None, None, None
                if not expired and time.monotonic() >= deadline:
                    expired = True  # the planning used the time: no further file read, resume and release first
                    note('the freeze deadline passed during the planning')
                    log('deadline passed after the planning -> no answer read, resume and release')
                def read_error(text):
                    """An unreadable answer file (locked, denied, hung) is no answer and no absence: no route."""
                    if text.startswith('unreadable:'):
                        if orb_evidence.get('rec') is not None:
                            orb_evidence['rec']['agent_read_error'] = text
                        note(f'the agent answer file could not be read ({text}): no decision')
                        log(f'agent answer file unreadable ({text}) -> no route, release in place')

                def observe(field, number, valid_=None):
                    """Save an observation the moment the read returns, whether or not the decision completes."""
                    rec_ = orb_evidence.get('rec')
                    if rec_ is not None and number is not None:
                        rec_[field] = number
                        if field == 'agent_answer':
                            rec_['agent_answer_valid'] = valid_ is not None
                if not expired:
                    if auto_n:  # the detector selects; the agent file is only read, after the planning time
                        present, observed, valid, text = bounded_lookup(answer, deadline)
                        observe('agent_answer', observed, valid)
                        read_error(text)
                        if time.monotonic() >= deadline:  # the lookup used the time: resume and release first
                            expired = True
                            note('the freeze deadline passed during the answer lookup')
                            log('deadline passed after the answer lookup -> no decision, resume and release')
                        elif present and valid != auto_n:
                            note(f'the agent answer ({text!r}) contradicts the detector ({auto_n}): no action')
                            log(f'orb detector auto ({auto_n}) and the agent ({text!r}) disagree -> release in place')
                        else:
                            a, selected_by = str(auto_n), 'detector'
                    else:
                        while True:
                            if time.monotonic() >= deadline:
                                break  # not even a read after the deadline
                            present, observed, valid, text = bounded_lookup(answer, deadline)  # one lookup per pass
                            if present:
                                observe('agent_answer', observed, valid)
                                read_error(text)
                                if time.monotonic() >= deadline:
                                    expired = True
                                    note('the freeze deadline passed during the answer lookup')
                                    log('deadline passed after the answer lookup -> no decision, resume and release')
                                else:
                                    a = text
                                    selected_by = 'agent' if valid else None
                                break
                            time.sleep(max(0.0, min(0.3, deadline - time.monotonic())))
                if demo is not None and not expired:
                    if a in ('3', '4', '5'):
                        n = int(a)
                        demo['orb_count'] = n  # the observation, whether or not a plan exists
                        log(f'orb answer N={a}')
                        exact = solve(n)
                        if not exact:
                            note(f'no validated exact-{n} plan')
                            log(f'demo: no validated exact-{n} plan -> release in place')
                        else:
                            plan_file = f'{demo_id}-best-orbs-{n}.log'  # written after UP; linked once it exists
                            demo_copies.append((n, plan_file, 'demo: the exact-N route is saved, not sent'))
                            demo.update(best_path=[list(c) for c in exact], best_plan_file=None,
                                        best_first_combos=first_batch([''.join(r) for r in expected], exact),
                                        best_solver_combos=solver_combos_text(PLAN_TEXT.get((str(rd), str(n)))))
                            log('demo: exact-N route computed, saved after the release, not sent -> release in place')
                    else:
                        note(f'no usable orb answer ({a!r})')
                        log(f'no usable orb answer ({a!r})')
                if selected_by == 'detector' and time.monotonic() < deadline:
                    # the agent may have answered while the plans (or the demo solve) ran: one more lookup
                    # (not after the deadline: the post-release read keeps that evidence)
                    present, reread, valid2, text = bounded_lookup(answer, deadline)
                    observe('agent_answer_reread', reread)
                    read_error(text)
                    if time.monotonic() >= deadline:
                        expired = True
                        note('the freeze deadline passed during the answer lookup')
                        log('deadline passed after the answer re-read -> no route, resume and release')
                        a, selected_by = '', None
                    elif present and valid2 != auto_n:
                        note(f'the agent answer ({text!r}) contradicts the detector ({auto_n}): no action')
                        log(f'orb detector auto ({auto_n}) and the agent ({text!r}) disagree -> release in place')
                        a, selected_by = '', None
                # the record; the files are written AFTER the release (cleanup), never while the game is paused
                if det is None and det_handle is not None:
                    det = det_handle.get(0)  # shadow: whatever is ready now, a result or still pending
                    log(f'orb detector (shadow): count {det.get("count")}, confidence {det.get("confidence")}, '
                        f'confident {det.get("confident")}' + (f' ({det.get("reason")})' if det.get('reason') else ''))
                if orb_evidence.get('rec') is not None:
                    orb_evidence['rec'].update(
                        detector=det, agent_answer=observed,
                        agent_answer_valid=(valid is not None) if observed is not None else None,
                        answer=int(a) if a in ('3', '4', '5') else None, answer_source=selected_by)
                    if orb_detector != 'auto' and observed is not None:
                        orb_evidence.pop('answer_path', None)  # shadow: the decision read is the one read
                    if selected_by == 'detector':
                        orb_evidence['selected'] = (answer, auto_n)  # the last cancel point checks it again
                if demo is None and a in ('3', '4', '5') and plans.get(int(a)):
                    rest = plans[int(a)]
                    log(f'orb answer N={a} (selected by {selected_by})')
                elif demo is None:
                    log(f'no usable orb answer ({a!r})')
        if time.monotonic() >= deadline:
            note('the freeze deadline passed')
            log('deadline passed -> release in place')
            rest = []
        if demo is not None and rest and len(rest) - 1 > demo_limit:
            note(f'the route is longer than the limit of {demo_limit} moves')
            log('demo: the route exceeds the move limit -> release in place')
            rest = []
        log(f'route: {len(rest) - 1 if rest else 0} more moves')
        t_cont = time.monotonic()  # the clock includes the CONT attempts and their replies
        cont_deadline = t_cont + 2.5
        if not resume('done', timeout=10):
            raise RuntimeError('CONT not confirmed; no route')
        if st['failed']:
            raise RuntimeError('CONT was interrupted; no route')
        if rest:
            precheck(dev, pid, timeout=2.0)
            if time.monotonic() >= min(deadline, cont_deadline):
                raise RuntimeError('too slow after CONT; no route')
            pts = list(points(rest, profile))
            packet_cost = PACKET_COST + max(0, profile.pause_ms - 15) / 1000
            active = lambda: pre_active + (time.monotonic() - t_cont)  # game time since DOWN
            route_deadline = t_cont + budget - pre_active - len(pts) * packet_cost
            if time.monotonic() >= route_deadline:
                note('the route does not fit in the turn budget')
                log(f'route needs about {len(pts) * packet_cost:.1f} s, only {budget - active():.1f} s left '
                    f'in the turn budget -> release in place')
                rest = []
        if rest:
            def first_write_gate(gap_deadline):
                """Do not wait for an answer past the last safe start time."""
                if orb_evidence.get('selected'):
                    sel_path, sel_n = orb_evidence['selected']
                    rec_ = orb_evidence['rec']
                    cutoff = min(deadline, cont_deadline, gap_deadline, route_deadline)
                    present, late_obs, late_valid, late_text = bounded_lookup(sel_path, cutoff)
                    rec_['agent_answer_late'] = late_obs
                    if late_text.startswith('unreadable:'):
                        rec_['agent_read_error'] = late_text
                        reason = f'the agent answer file could not be read ({late_text})'
                    elif present and late_valid != sel_n:
                        reason = f'orb detector auto ({sel_n}) and a late agent answer ({late_text!r}) disagree'
                    elif time.monotonic() >= cutoff:
                        reason = 'the time limit for the first move passed'
                    else:
                        reason = None
                    if reason is not None:
                        rec_.update(cancelled_before_send=True, answer=None, answer_source=None)
                        note(reason)
                        log(f'{reason} -> no route, release in place')
                        raise RouteCancelled()
                if time.monotonic() >= min(deadline, cont_deadline):
                    raise RuntimeError('too slow before the first move; no route')
                if time.monotonic() >= route_deadline:
                    note('the route does not fit in the turn budget')
                    log('route does not fit in the turn budget at the first move -> release in place')
                    raise RouteCancelled()

            def counted(text):
                if not st['route_sent']:  # the first write is about to happen
                    st['route_sent'] = True
                    if demo is not None:
                        demo.update(transmission='started', packets_total=len(pts), packets_sent=0)
                write(text)
                if demo is not None:
                    demo['packets_sent'] += 1
                    if demo['packets_sent'] == demo['packets_total']:  # the last full write succeeded; a
                        demo.update(transmission='complete', sent_path=demo['proposed_path'])  # later timing error is separate
            try:
                send_route(counted, pts, active, budget, before_first=first_write_gate, pause_ms=profile.pause_ms)
                if demo is not None:  # complete only after every packet was written
                    demo.update(transmission='complete', sent_path=demo['proposed_path'])
            except RouteCancelled:
                rest = []  # nothing was sent
    except NoPause:
        pass  # finger is down, game never paused: clean release in place (exit 4)
    except Refused as e:
        if not st['down']:
            raise
        fail(f'refused after the touch: {e}')
    except BaseException as e:  # noqa: BLE001 - after touch: uncertain, never resend
        log(f'error: {e!r}')
        note(f'error: {e!r}')
        fail(f'error: {e!r}')
    finally:
        for step in ('cont', 'up', 'plan_files', 'orb_evidence', 'disarm', 'close', 'release', 'record'):
            try:
                if step == 'cont':
                    resume('cleanup')
                    if st['cont_ok'] and st['stop_ok']:
                        st['disarm'] = True  # CONT already cancelled the guard; confirm after UP
                elif step == 'up' and st['down'] and mt is not None:
                    write('u 0\nc\n', check=False)
                    st['up_ok'] = True
                    time.sleep(0.3)
                elif step == 'plan_files':
                    write_plan_files()
                elif step == 'orb_evidence':
                    defer_log = False  # both CONT and UP have had their attempts
                    for entry in pending_log:
                        emit(*entry, show=False)
                    write_orb_evidence()
                elif step == 'disarm' and st['disarm']:
                    if not dev.disarm_guard(pid):
                        log('guard disarm not confirmed')
                elif step == 'release' and st['reserved']:
                    if not dev.release_session(pid):
                        log('session reservation not released: clear it by hand '
                            f'(rm -rf /data/local/tmp/freeze-session-{pid})')
                        fail('the session reservation was not released')
                elif step == 'close' and mt is not None:
                    # A process that is gone BEFORE our close died on its own: a successful pipe write
                    # proves nothing about the touch. Uncertain (exit 3); UP is never resent.
                    early = getattr(mt, 'poll', lambda: None)()
                    if early is not None:
                        log(f'MaaTouch exited early (code {early}) before the stdin close')
                        fail(f'MaaTouch exited early (code {early}) before the stdin close')
                    # EOF (or a message) already in the status queue before our close: the stream ended on its
                    # own, so the process is dying or dead whatever poll() says.
                    lines0 = getattr(mt, 'status_lines', None)
                    while lines0 is not None and not lines0.empty():
                        pre = lines0.get_nowait()
                        if pre is None:
                            log('MaaTouch status stream reached EOF before the stdin close')
                            fail('MaaTouch status stream reached EOF before the stdin close')
                        else:
                            if pre:
                                log(f'injector message before the close: {pre}')
                            fail(f'injector message before the close: {pre!r}')
                    mt.stdin.close()
                    rc = mt.wait(timeout=10)
                    # 137 is MaaTouch's normal end after the stdin close; with a DOWN it counts only
                    # after a confirmed UP, and only if no early exit was seen. Any other code is real
                    # uncertainty.
                    if rc not in MAATOUCH_END_CODES or (rc == 137 and st['down'] and not st['up_ok']):
                        fail(f'MaaTouch exit code {rc}' + (' without a confirmed UP' if rc == 137 else ''))
                    lines = getattr(mt, 'status_lines', None)
                    if lines is not None:
                        # read the status through EOF: messages fail the run; no EOF in time is uncertain
                        end = time.monotonic() + EOF_WAIT
                        eof = False
                        while True:
                            try:
                                msg = CLOCK.get(lines, max(0.01, end - time.monotonic()))
                            except queue.Empty:
                                break
                            if msg is None:
                                eof = True
                                break
                            if msg:  # MaaTouch prints nothing after its header in normal use
                                log(f'injector message: {msg}')
                                fail(f'injector message: {msg!r}')
                        if not eof:
                            log('MaaTouch status stream did not reach EOF after the close')
                            fail('MaaTouch status stream did not reach EOF after the close')
                elif step == 'record' and rec:
                    try:
                        time.sleep(6 if st['down'] else 0)
                    except BaseException as e:  # noqa: BLE001 - still stop the recorder
                        fail(f'interrupted in the recorder delay: {e!r}')
                        log(f'interrupted in the recorder delay: {e!r}')
                    video_out = rd / (f'{demo_id}-probe.mp4' if demo is not None else 'probe.mp4')
                    msg = dev.record_stop(rec, rec_name, video_out)
                    log('recording: ' + msg)
                    if demo is not None and msg.startswith(str(video_out)) and video_out.exists():
                        evidence['video'] = video_out.name  # saved locally, whatever happened on the phone
                    if not msg.startswith(str(video_out)) or 'NOT removed' in msg:
                        st['record_failed'] = True
                        if demo is not None:
                            demo['causes'].append(f'recording failed: {msg}')
            except BaseException as e:  # noqa: BLE001 - also Ctrl+C: finish every step
                log(f'cleanup {step} failed: {e!r}')
                if step == 'close' and mt is not None:
                    try:
                        mt.kill()
                    except Exception:  # noqa: BLE001
                        pass
                if step == 'record':
                    st['record_failed'] = True
                    if demo is not None:
                        demo['causes'].append(f'cleanup {step} failed: {e!r}')
                    log(f'remote recording kept at /sdcard/{rec_name}')
                else:
                    fail(f'cleanup {step} failed: {e!r}')
    if not st['down']:
        outcome = 1
    elif st['failed'] or not st['up_ok'] or (st['stop_tried'] and not st['cont_ok']):
        outcome = 3
    elif args.record and st['record_failed']:
        outcome = 3  # requested evidence is missing
    else:
        outcome = 0 if st['route_sent'] else 4
    if demo is not None and st['down']:
        demo['outcome'] = outcome
        if demo['transmission'] == 'started':
            demo['transmission'] = 'interrupted'  # partial or uncertain: see packets_sent / packets_total
        derived = []
        if outcome == 3:  # causes that are visible only in the flags
            if not st['up_ok']:
                derived.append('UP was not confirmed')
            if st['stop_tried'] and not st['cont_ok']:
                derived.append('CONT was not confirmed')
            if args.record and st['record_failed'] and not any('record' in c for c in demo['causes']):
                derived.append('the requested recording is missing')
            demo['final_error'] = '; '.join(demo['causes'] + derived) or 'uncertain end (no single cause recorded)'
        demo.update(idle_image=evidence.get('idle_image'), frozen_image=evidence.get('frozen_image'),
                    video=evidence.get('video'))
        if not demo['reason']:
            if outcome == 3:
                demo['reason'] = ('the route was transmitted completely, but the turn ended uncertain'
                                  if demo['transmission'] == 'complete' else 'uncertain end after the touch')
            else:
                demo['reason'] = ('the safe route was sent completely' if demo['transmission'] == 'complete'
                                  else 'released in place')
        name = f'{demo_id}-summary.json'
        demo['summary_file'] = name
        try:
            tmp = rd / (name + '.tmp')
            tmp.write_text(json.dumps(demo, indent=1, ensure_ascii=False) + '\n', encoding='utf-8')
            os.replace(tmp, rd / name)  # published whole or not at all
            log(f'demo summary: {rd / name}')
        except Exception as e:  # noqa: BLE001 - missing evidence makes the demo turn uncertain
            log(f'demo summary not written: {e!r}')
            if outcome in (0, 4):
                outcome = 3
    log(f'outcome {outcome}; no retry')
    return outcome


def main(argv=None):
    argv = list(sys.argv[1:] if argv is None else argv)
    solver = argv[argv.index('--') + 1:] if '--' in argv else []
    own = argv[:argv.index('--')] if '--' in argv else argv
    p = argparse.ArgumentParser(description=__doc__, epilog=helptext.text('freeze'), formatter_class=argparse.RawDescriptionHelpFormatter)
    p.add_argument('mode', choices=['weather', 'reveal', 'orbs'])
    p.add_argument('--run', required=True)
    p.add_argument('--start', required=True, type=cell)
    p.add_argument('--step', required=True, type=cell)
    p.add_argument('--serial', default=os.environ.get('TOS_SERIAL'),
                   help='USB serial or Wi-Fi ADB serial IP:PORT (always pinned).')
    p.add_argument('--fresh-limit', type=float, default=FRESH_LIMIT, metavar='SECONDS',
                   help=f'Timeout and age limit of the pre-touch capture, %(default)s s by default, {FRESH_MIN:g} to '
                        f'{FRESH_MAX:g} s. Raise it for slow links (Wi-Fi ADB: one PNG takes about 5.9 s).')
    p.add_argument('--move-budget', type=float, default=MOVE_BUDGET,
                   help='Seconds of running game time for the whole turn: the move time of the current '
                        'team and stage (default %(default)s, the base time).')
    p.add_argument('--orb-detector', choices=ORB_DETECTORS, default='shadow',
                   help='orbs mode: shadow (default) logs the orb counter next to the agent answer and never acts '
                        'on it or waits for it; auto SELECTS the count in memory when the counter is confident '
                        '(it never writes the agent answer file, so that file stays empty), else waits for the agent. '
                        'Both write the record RUN/orb-detector-TOKEN.json (and RUN/orb-review-TOKEN.md when the '
                        'two numbers differ) after the release.')
    p.add_argument('--demo', action='store_true',
                   help='weather/orbs: save the best route as a dry run but send only a short safe route '
                        '(weather) or release in place (orbs); writes RUN/demo-ID-summary.json (unique per turn).')
    p.add_argument('--record', action='store_true', help='Screen-record the move to RUN/probe.mp4.')
    a = p.parse_args(own)
    a.solver = solver
    try:
        return run(a)
    except Refused as e:
        print(f'refused before touch: {e}', flush=True)
        return 1
    except KeyboardInterrupt:
        if getattr(a, 'touched', False):
            print('interrupted after touch: inspect the screen, never resend', flush=True)
            return 3
        print('interrupted before touch', flush=True)
        return 1


if __name__ == '__main__':
    sys.exit(main())
