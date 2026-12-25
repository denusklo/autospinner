"""Work order 149 (issue #127): the service of the app through a second machine, for a phone outside the home network. See PASSTHROUGH.md.

    python bridge/passthrough.py --host ADDRESS --port 8765 --target ADDRESS --target-port 8765 --pid-file FILE [--connections 8] [--silence 150] [--reach 2]

It listens on ONE address and port and passes each TCP connection on to ONE target, both ways, piece by piece. It knows no HTTP: it never looks at, changes, keeps or logs a byte of the traffic (the
token is in it). When the target cannot be reached, or when one side ends, both sides are closed at once. Nothing is tried again and nothing is sent twice: the app then has no answer, and without an
answer no finger moves.

The log (standard output) has one line for each connection, written at its end:
    start | vpn, private or loopback: where the caller is, never its address | bytes to the target | bytes back | duration | how it ended
Ctrl+C or SIGTERM ends it: exit 0. Exit 1: it cannot listen there, or cannot write FILE. Exit 2: an address or a limit is refused. Standard library only (and clock.py of this folder), Python 3.12,
macOS and Windows.
"""
import argparse
import contextlib
import errno
import ipaddress
import itertools
import logging
import os
from pathlib import Path
import random
import select
import signal
import socket
import sys

import clock as clocks

CONNECTIONS = 8     # at the same time. The app has ONE. A call that it gave up can go on sending on a slow network beside the next one: two were seen at once
SILENCE_S = 150     # no byte passed on in either direction. Longer than each silence that is right: the app waits 41 s for a plan, and the service itself ends an idle connection after 120 s
REACH_S = 2         # to reach the target. Shorter than the shortest wait of the app (3.0 s), so the app hears that the PC is off before it gives up
PIECE = 65_536      # bytes of one read. One piece at most waits for each side: a picture is never in memory as a whole
TICK_S = 0.5        # how often a loop without traffic looks at the limits and at Ctrl+C
PORTS = range(20_000, 24_000)   # from where it calls the target. Not the ports that the system gives out (from 49152 on): a test run on the second machine used up all of them for more than a minute

# Every address that this tool takes: its own, the one of the target and the one of a caller. These are the ranges of the app (android/README.md) and their IPv6 form, a part of what `address` in
# server.py takes (test_passthrough.py compares the two). The bytes are written out: a test of this repository looks for addresses in the text of a file.
PLACES = {'loopback': ((bytes((127, 0, 0, 0)), 8), '::1/128'),
          'private': ((bytes((10, 0, 0, 0)), 8), (bytes((172, 16, 0, 0)), 12), (bytes((192, 168, 0, 0)), 16), 'fc00::/7'),
          'vpn': ((bytes((100, 64, 0, 0)), 10),)}
PLACES = {name: tuple(map(ipaddress.ip_network, ranges)) for name, ranges in PLACES.items()}
WAYS = (('client', 'target'), ('target', 'client'))   # (the side that takes, the side that sends). The way back is the first: an answer goes on before the next piece of a body
LOG = logging.getLogger('passthrough')


def place(text):
    """'loopback', 'private' or 'vpn'. None: every other address, and a text that is no address."""
    try:
        ip = ipaddress.ip_address(text)
    except ValueError:
        return None
    return next((name for name, ranges in PLACES.items() if any(ip in one for one in ranges)), None)


def address(text):
    """ONE loopback, private or VPN address. Never a name, a public address or every interface."""
    if place(text) is None:
        raise argparse.ArgumentTypeError('give ONE loopback, private or VPN address: no name, no public address, not every interface')
    return str(ipaddress.ip_address(text))


def number(low, high, kind=int):
    """A reader of a number from LOW to HIGH for argparse. (nan is not between them.)"""
    def read(text):
        with contextlib.suppress(ValueError):
            if low <= kind(text) <= high:
                return kind(text)
        raise argparse.ArgumentTypeError(f'a number from {low} to {high}')
    return read


def named(code):
    """The name of an error of the system (ECONNREFUSED). Its text can hold more than the name."""
    return errno.errorcode.get(code, f'error {code}')


def new_socket(host):
    out = socket.socket(socket.AF_INET6 if ':' in host else socket.AF_INET, socket.SOCK_STREAM)
    out.setblocking(False)
    return out


class Connection:
    """One connection of a caller (`client`) and the one that was opened for it (`target`)."""

    def __init__(self, client, kind, began):
        self.client, self.target, self.kind, self.began = client, None, kind, began
        self.record = LOG.makeRecord(LOG.name, logging.INFO, __file__, 0, '', (), None)   # the line of the log: it has the time of the start, and gets its text at the end
        self.reached = False                    # the target has taken the connection
        self.over = None                        # how it ended
        self.until = began                      # when it is over if nothing moves before
        self.waiting = dict(client=b'', target=b'')   # read from the other side, and this side has not taken it yet
        self.passed = dict(client=0, target=0)        # bytes that this side has taken


class PassThrough:
    """`serve` passes the connections to (HOST, PORT) on to (TARGET, TARGET_PORT) until `stop`. One thread and no lock: all sockets are non-blocking, and `_turn` is the only place that waits."""

    def __init__(self, host, port, target, target_port, connections=CONNECTIONS, silence=SILENCE_S, reach=REACH_S, clock=None, tick=TICK_S):
        self.kind, self.goal, self.connections, self.silence, self.reach = place(host), (target, target_port), connections, silence, reach
        self.clock, self.tick, self.open, self.stopping = clock or clocks.Steady(), tick, [], False
        ports = [port for port in PORTS if port != target_port]   # (a call from the port that it calls can end at itself, when the target is this machine and nobody listens there)
        self.ports = itertools.cycle(random.sample(ports, len(ports)))   # one after the other: the system keeps a port for some time after its connection
        self.listener = new_socket(host)
        try:
            if os.name != 'nt':   # as server.py: start again at once after an end. On Windows the option would let a second program take the same port
                self.listener.setsockopt(socket.SOL_SOCKET, socket.SO_REUSEADDR, 1)
            self.listener.bind((host, port))
            self.listener.listen()
        except OSError:
            self.listener.close()
            raise
        self.port = self.listener.getsockname()[1]

    def stop(self):
        self.stopping = True

    def serve(self):
        try:
            while not self.stopping:
                self._turn()
        finally:
            for c in self.open[:]:
                self._close(c, 'the pass-through was stopped')
            self.listener.close()

    def _turn(self):
        """Wait until a socket can go on (or for one tick), then do what can be done without a wait."""
        calling = [c.target for c in self.open if not c.reached]
        reading, writing = [self.listener], calling[:]
        for c in self.open:
            for side, source in WAYS if c.reached else ():
                if c.waiting[side]:   # first the piece that waits, then the next one. So the end of a side is seen when all that it sent before has gone on
                    writing.append(getattr(c, side))
                else:
                    reading.append(getattr(c, source))
        readable, writable, failed = select.select(reading, writing, calling, self.tick)   # Windows shows a call that was refused in the third list
        now = self.clock.monotonic()
        for c in self.open[:]:
            if c.reached:
                self._move(c, readable, writable)
            elif c.target in writable or c.target in failed:
                self._called(c, c.target in failed)
            if not c.over and now >= c.until:
                c.over = f'silent for {self.silence:g} s' if c.reached else f'the target cannot be reached: no answer in {self.reach:g} s'
            if c.over:
                self._close(c, c.over)
        if self.listener in readable:
            self._accept()

    def _accept(self):
        try:
            client, peer = self.listener.accept()
        except (ConnectionError, BlockingIOError):   # the caller went away before its turn
            return
        except OSError:   # the system has no room for one more (too many open files): not again and again without a pause
            return self.clock.sleep(self.tick)
        kind = place(peer[0])
        c = Connection(client, kind or 'public', self.clock.monotonic())
        if kind != self.kind:   # a caller on the VPN has a VPN address. Another one came to this address around the VPN (a system can take a packet for each of its addresses from every network)
            return self._close(c, f'refused: only {self.kind} callers')
        if len(self.open) >= self.connections:
            return self._close(c, f'refused: {self.connections} connections are open')
        c.until = c.began + self.reach
        try:
            c.target = new_socket(self.goal[0])
            code = self._call(c.target)
        except OSError as error:
            code = error.errno
        if code not in (0, errno.EINPROGRESS, errno.EWOULDBLOCK):
            return self._close(c, f'the target cannot be reached: {named(code)}')
        client.setblocking(False)
        for side in (client, c.target):
            with contextlib.suppress(OSError):   # no wait for a full packet: a call of the app is small. (macOS refuses the option when the caller has gone; the next read says so)
                side.setsockopt(socket.IPPROTO_TCP, socket.TCP_NODELAY, 1)
        self.open.append(c)

    def _call(self, target):
        """Begin the ONE call to the target, from the next free port of PORTS. Returns the code of the system."""
        for port in itertools.islice(self.ports, 100):
            try:
                target.bind(('', port))
            except OSError:   # another program has this port
                continue
            return target.connect_ex(self.goal)
        return errno.EADDRINUSE

    def _called(self, c, failed):
        code = c.target.getsockopt(socket.SOL_SOCKET, socket.SO_ERROR)
        if code or failed:
            c.over = f'the target cannot be reached: {named(code)}'
        else:
            c.reached, c.until = True, self.clock.monotonic() + self.silence

    def _move(self, c, readable, writable):
        for side, source in WAYS:
            if c.waiting[side]:
                if getattr(c, side) in writable:
                    self._give(c, side)
            elif getattr(c, source) in readable:
                self._take(c, source, side)
            if c.over:
                return

    def _take(self, c, source, side):
        """One piece from SOURCE for SIDE."""
        try:
            piece = getattr(c, source).recv(PIECE)
        except BlockingIOError:
            return
        except OSError as error:
            c.over = f'the {source} broke off: {named(error.errno)}'
            return
        if not piece:
            c.over = f'the {source} ended'
            return
        c.waiting[side] = piece
        self._give(c, side)

    def _give(self, c, side):
        """What SIDE can take now of the piece that waits for it. The rest waits for the next turn."""
        try:
            taken = getattr(c, side).send(c.waiting[side])
        except BlockingIOError:
            return
        except OSError as error:
            c.over = f'the {side} broke off: {named(error.errno)}'
            return
        c.waiting[side] = c.waiting[side][taken:]
        c.passed[side] += taken
        c.until = self.clock.monotonic() + self.silence

    def _close(self, c, how):
        """Both sides, at once, and the line of the log."""
        if c in self.open:
            self.open.remove(c)
        for side in (c.client, c.target):
            with contextlib.suppress(OSError):
                if side:
                    side.close()
        c.record.msg = f'{c.kind} | {c.passed["target"]} bytes to the target | {c.passed["client"]} bytes back | {self.clock.monotonic() - c.began:.3f} s | {how}'
        LOG.handle(c.record)


def main(argv=None):
    p = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter, allow_abbrev=False)
    p.add_argument('--host', type=address, required=True, help='ONE address of this machine: the callers use it (its VPN address)')
    p.add_argument('--port', type=number(0, 65535), required=True, help='0: a free one, the log names it')
    p.add_argument('--target', type=address, required=True, metavar='ADDRESS', help='the address on which the service listens (the VPN address of the PC)')
    p.add_argument('--target-port', type=number(1, 65535), required=True, metavar='PORT')
    p.add_argument('--pid-file', type=Path, required=True, metavar='FILE', help='the ID of this process goes into it, and it is deleted at the end')
    p.add_argument('--connections', type=number(1, 100), default=CONNECTIONS, metavar='N', help=f'at the same time (default {CONNECTIONS}); one more is closed at once')
    p.add_argument('--silence', type=number(1, 3600, float), default=SILENCE_S, metavar='S', help=f'a connection without a byte in either direction ends after so many seconds (default {SILENCE_S})')
    p.add_argument('--reach', type=number(0.1, 60, float), default=REACH_S, metavar='S', help=f'seconds to reach the target (default {REACH_S})')
    a = p.parse_args(argv)
    if (a.host, a.port) == (a.target, a.target_port):
        p.error('the target is this pass-through itself')
    lines = logging.StreamHandler(sys.stdout)
    lines.setFormatter(logging.Formatter('%(asctime)s.%(msecs)03d | %(message)s', '%Y-%m-%dT%H:%M:%S'))
    LOG.setLevel(logging.INFO)
    LOG.addHandler(lines)
    LOG.propagate = False
    try:
        through = PassThrough(a.host, a.port, a.target, a.target_port, a.connections, a.silence, a.reach)
    except OSError as error:   # for example: the VPN is off, so this machine does not have the address
        print(f'passthrough: cannot listen on this address and port: {named(error.errno)}', file=sys.stderr)
        return 1
    for name in ('SIGINT', 'SIGTERM', 'SIGBREAK'):   # the last one: Ctrl+Break of Windows
        if hasattr(signal, name):
            signal.signal(getattr(signal, name), lambda *_: through.stop())
    own = f'{os.getpid()}\n'
    try:
        a.pid_file.write_text(own, encoding='ascii')
    except OSError as error:
        through.listener.close()
        print(f'passthrough: cannot write the file for the process ID: {named(error.errno)}', file=sys.stderr)
        return 1
    try:
        LOG.info(f'process {own.strip()} listens on its {place(a.host)} address, port {through.port}; the target has a {place(a.target)} address, port {a.target_port}; '
                 f'limits: {a.connections} connections, {a.silence:g} s of silence, {a.reach:g} s to reach the target')
        through.serve()
        LOG.info('ended')
    finally:
        with contextlib.suppress(OSError, ValueError):   # never the file of another one
            if a.pid_file.read_text(encoding='ascii') == own:
                a.pid_file.unlink()
    return 0


if __name__ == '__main__':
    sys.exit(main())
