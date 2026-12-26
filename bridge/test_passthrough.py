"""Work order 149 (issue #127): the pass-through of the second machine, on the loopback only. No phone, no recording, no second machine.

The limits are tried with their real values: the pass-through asks a clock that only the test moves (`clock.Hand`), so no test waits for them and a busy machine changes no verdict. LONG ends a test that
hangs, nothing else."""
import contextlib
import errno
from hashlib import sha256
import http.client
import io
import itertools
import logging
import os
from pathlib import Path
import queue
import random
import re
import select
import signal
import socket
import socketserver
import struct
import subprocess
import sys
import tempfile
import threading
import time
import unittest
from unittest.mock import patch

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))
import clock as clocks  # noqa: E402
import passthrough  # noqa: E402
import server  # noqa: E402

LONG = 60
PICTURE = 540 * 1170 * 3   # the bytes of one frame of the recorder: 1,895,400
UP, DOWN = random.Random(149).randbytes(PICTURE), random.Random(150).randbytes(PICTURE)
TOKEN = 'made-up-token-' + 'q7' * 12
LINE = re.compile(r'(loopback|private|vpn|public) \| (\d+) bytes to the target \| (\d+) bytes back \| (\d+\.\d{3}) s \| ([^|]+)')


def soon(ready, what):
    """Wait until READY() is true. A test that waits here for LONG seconds has found a fault."""
    until = time.monotonic() + LONG
    while not ready():
        if time.monotonic() > until:
            raise AssertionError(f'never came: {what}')
        time.sleep(0.005)


def exactly(line, size):
    """SIZE bytes of the socket LINE."""
    out = bytearray()
    while len(out) < size:
        piece = line.recv(min(65536, size - len(out)))
        if not piece:
            raise AssertionError(f'the line ended after {len(out)} of {size} bytes')
        out += piece
    return bytes(out)


def rest(line):
    """Everything until the other side ends. A reset is an end too."""
    out = bytearray()
    with contextlib.suppress(ConnectionError):
        while piece := line.recv(65536):
            out += piece
    return bytes(out)


def push(line, data):
    """Send DATA until the line takes nothing for half a second (or all of it is sent). Returns how much it took."""
    line.setblocking(False)
    sent = 0
    while sent < len(data) and select.select([], [line], [], 0.5)[1]:
        with contextlib.suppress(BlockingIOError):
            sent += line.send(data[sent:sent + 65536])
    line.settimeout(LONG)
    return sent


def reset(line):
    """End LINE as a program does that was ended by force: no orderly end, everything that is under way is thrown away."""
    line.setsockopt(socket.SOL_SOCKET, socket.SO_LINGER, struct.pack('ii' if os.name != 'nt' else 'hh', 1, 0))
    line.close()


class Target(socketserver.ThreadingTCPServer):
    """A program in the place of the service, on a free port of 127.0.0.1. TALK(line) plays each connection; what it returns, or its fault, goes into `said`."""
    daemon_threads = True

    def __init__(self, talk):
        super().__init__(('127.0.0.1', 0), None)
        self.port, self.talk, self.said, self.taken = self.server_address[1], talk, queue.Queue(), 0

    def finish_request(self, line, _caller):
        self.taken += 1
        line.settimeout(LONG)
        try:
            self.said.put(self.talk(line))
        except Exception as error:   # noqa: BLE001  (the test reads it)
            self.said.put(error)


class Lines(logging.Handler):
    """The lines of the log, without their time."""

    def __init__(self):
        super().__init__()
        self.lines = []

    def emit(self, record):
        self.lines.append(record.getMessage())


class Counted(passthrough.PassThrough):
    """It counts its turns, so a test can say `now it has looked at the clock again`."""
    turns = 0

    def _turn(self):
        super()._turn()
        self.turns += 1


class Rig(unittest.TestCase):
    def setUp(self):
        self.clock, self.log = clocks.Hand(), Lines()
        passthrough.LOG.addHandler(self.log)
        self.addCleanup(passthrough.LOG.removeHandler, self.log)
        self.addCleanup(setattr, passthrough.LOG, 'propagate', passthrough.LOG.propagate)
        passthrough.LOG.propagate = False

    def serving(self, service):
        threading.Thread(target=service.serve_forever, args=(0.02,), daemon=True).start()
        self.addCleanup(service.server_close)
        self.addCleanup(service.shutdown)
        return service

    def target(self, talk):
        return self.serving(Target(talk))

    def through(self, port, **limits):
        """The pass-through to PORT of this machine, on a free port, in a thread."""
        out = Counted('127.0.0.1', 0, '127.0.0.1', port, clock=self.clock, tick=0.02, **limits)
        thread = threading.Thread(target=out.serve, daemon=True)
        thread.start()

        def stop():
            out.stop()
            thread.join(LONG)
            self.assertFalse(thread.is_alive(), 'the loop goes on after `stop`')
        self.addCleanup(stop)
        return out

    def call(self, port):
        line = socket.create_connection(('127.0.0.1', port), timeout=LONG)
        self.addCleanup(line.close)
        return line

    def reached(self, through):
        """A new line through the pass-through to its target, and both parts of it stand. (A caller that breaks off before the pass-through has taken its call was never there: no line in the log.)"""
        count = len(through.open)
        line = self.call(through.port)
        soon(lambda: len(through.open) > count and through.open[-1].reached, 'the connection to the target')
        return line

    def later(self, through, seconds):
        """The clock goes on, and the pass-through has looked at it."""
        self.clock.forward(seconds)
        turns = through.turns
        soon(lambda: through.turns >= turns + 2, 'two turns of the loop')

    def ended(self, count=1):
        """The last of COUNT lines of the log as (bytes to the target, bytes back, how it ended). Each line must have the one form."""
        soon(lambda: len(self.log.lines) >= count, f'line {count} of the log')
        self.assertEqual(len(self.log.lines), count, self.log.lines)
        found = LINE.fullmatch(self.log.lines[-1])
        self.assertIsNotNone(found, self.log.lines[-1])
        self.assertEqual(found[1], 'loopback')
        return int(found[2]), int(found[3]), found[5]


class Bytes(Rig):
    """What goes in comes out."""

    def test_a_picture_there_and_a_picture_back(self):
        def talk(line):
            came = exactly(line, PICTURE)
            line.sendall(DOWN)
            return came, rest(line)
        target = self.target(talk)
        line = self.call(self.through(target.port).port)
        line.sendall(UP)
        back = exactly(line, PICTURE)
        line.close()
        came, more = target.said.get(timeout=LONG)
        self.assertEqual([sha256(x).hexdigest() for x in (came, back)], [sha256(x).hexdigest() for x in (UP, DOWN)])
        self.assertEqual(more, b'')
        self.assertEqual(self.ended(), (PICTURE, PICTURE, 'the client ended'))

    def test_both_ways_at_the_same_time_and_no_line_gets_a_byte_of_another_one(self):
        """Each caller sends a picture of its own and gets it back while it still sends."""
        def echo(line):
            while piece := line.recv(5000):
                line.sendall(piece)
        port = self.through(self.target(echo).port).port
        lines = [self.call(port) for _ in range(5)]
        own = [random.Random(n).randbytes(PICTURE) for n in range(5)]
        for line, data in zip(lines, own):
            threading.Thread(target=line.sendall, args=(data,), daemon=True).start()
        back = [None] * 5

        def read(n):
            back[n] = exactly(lines[n], PICTURE)
        readers = [threading.Thread(target=read, args=(n,), daemon=True) for n in range(5)]
        for reader in readers:
            reader.start()
        for reader in readers:
            reader.join(LONG)
        self.assertEqual([sha256(b or b'').hexdigest() for b in back], [sha256(o).hexdigest() for o in own])

    def test_a_side_that_does_not_read_stops_the_other_one(self):
        """The proof that nothing is kept as a whole: 20 MB (10 pictures) for a side that does not read do not go in, only what the buffers of the system hold (4.7 MB on Windows, 3.0 MB on macOS). When it
        reads, every byte comes once and in order."""
        data = random.Random(151).randbytes(20_000_000)
        go = threading.Event()
        self.assertLessEqual(passthrough.PIECE, 65_536)

        def slow(line):   # reads nothing until the test says so
            go.wait(LONG)
            return sha256(exactly(line, len(data))).digest()

        def eager(line):   # sends everything to a caller that does not read
            taken = push(line, data)
            stuck.put(taken)
            line.sendall(data[taken:])
            return rest(line)
        with self.subTest('to the target'):
            target = self.target(slow)
            through = self.through(target.port)
            line = self.call(through.port)
            taken = push(line, data)
            self.assertLess(taken, len(data) // 2)
            self.assertLessEqual(max(map(len, through.open[0].waiting.values())), 65_536)
            go.set()
            line.sendall(data[taken:])
            self.assertEqual(target.said.get(timeout=LONG), sha256(data).digest())
            line.close()
        with self.subTest('to the caller'):
            stuck = queue.Queue()
            through = self.through(self.target(eager).port)
            line = self.call(through.port)
            self.assertLess(stuck.get(timeout=LONG), len(data) // 2)
            self.assertLessEqual(max(map(len, through.open[0].waiting.values())), 65_536)
            self.assertEqual(sha256(exactly(line, len(data))).digest(), sha256(data).digest())

    def test_a_system_that_takes_a_part_of_a_piece(self):
        """The rest of the piece follows, one time. (Windows takes a piece as a whole, so the test brings a socket that does not.)"""
        class Part(socket.socket):
            def send(self, data):
                return super().send(data[:7001])

        def part(_host):
            out = Part(socket.AF_INET, socket.SOCK_STREAM)
            out.setblocking(False)
            return out
        target = self.target(rest)
        through = self.through(target.port)
        with patch.object(passthrough, 'new_socket', part):
            line = self.reached(through)
        self.assertIsInstance(through.open[0].target, Part)
        line.sendall(UP)
        line.close()
        self.assertEqual(sha256(target.said.get(timeout=LONG)).digest(), sha256(UP).digest())
        self.assertEqual(self.ended(), (PICTURE, 0, 'the client ended'))

    def test_one_address_and_no_wait_for_a_full_packet(self):
        """It listens on the address that it was given, not on every one of the machine. And a small call is not held back until more comes (TCP_NODELAY on both sides)."""
        through = self.through(self.target(rest).port)
        self.assertEqual(through.listener.getsockname(), ('127.0.0.1', through.port))
        self.reached(through)
        for side in (through.open[0].client, through.open[0].target):
            self.assertTrue(side.getsockopt(socket.IPPROTO_TCP, socket.TCP_NODELAY))


    def test_it_calls_the_target_from_its_own_ports(self):
        """A program beside it can use up every port that the system gives out (a test run on the second machine did). So the call comes from a port of PORTS, and a port that another program has is left out."""
        target = self.target(lambda line: line.getpeername()[1])
        through = self.through(target.port)
        for _ in range(3):
            rest(self.call(through.port))
        seen = [target.said.get(timeout=LONG) for _ in range(3)]
        self.assertEqual((len(set(seen)), set(seen) - set(passthrough.PORTS)), (3, set()))
        with socket.create_server(('', 0)) as other:
            taken = [other.getsockname()[1]] * 5
            through.ports = itertools.chain(taken, through.ports)
            rest(self.call(through.port))
            self.assertIn(target.said.get(timeout=LONG), set(passthrough.PORTS) - set(seen))
            through.ports = iter(taken)   # no port at all: the caller hears it at once
            self.assertEqual(rest(self.call(through.port)), b'')
        self.assertRegex(self.ended(5)[2], r'^the target cannot be reached: (WSA)?EADDRINUSE$')
        ports = passthrough.PORTS
        self.assertEqual(sorted(itertools.islice(self.through(ports[7]).ports, len(ports) - 1)), [p for p in ports if p != ports[7]])   # never from the port that it calls: the call could end at itself


class Ends(Rig):
    """One side ends, or nothing comes: both sides are closed, nothing is made up and nothing is sent again."""

    def test_a_client_that_ends_in_the_middle_of_a_body(self):
        head = b'POST /v1/confirm HTTP/1.1\r\nContent-Length: 1895400\r\n\r\n'
        target = self.target(rest)
        line = self.call(self.through(target.port).port)
        line.sendall(head + UP[:700_000])
        line.close()
        self.assertEqual(target.said.get(timeout=LONG), head + UP[:700_000])   # the target got what was sent, then the end. The clock stands still: no limit made this end
        self.assertEqual(self.ended(), (len(head) + 700_000, 0, 'the client ended'))
        self.assertEqual(target.taken, 1)

    def test_a_client_that_breaks_off(self):
        target = self.target(rest)
        line = self.reached(self.through(target.port))
        line.sendall(UP[:100_000])
        reset(line)
        came = target.said.get(timeout=LONG)
        self.assertEqual(came, UP[:len(came)])
        up, back, how = self.ended()
        self.assertGreaterEqual(up, len(came))   # a reset can throw away what is under way
        self.assertEqual(back, 0)
        self.assertRegex(how, r'^the client broke off: (WSA)?ECONN(RESET|ABORTED)$')
        self.assertEqual(target.taken, 1)

    def test_a_target_that_ends_after_its_answer(self):
        """As the service does after `Connection: close`: the whole answer first, then the end."""
        target = self.target(lambda line: (exactly(line, 10), line.sendall(DOWN))[0])
        line = self.call(self.through(target.port).port)
        line.sendall(b'0123456789')
        self.assertEqual(sha256(rest(line)).digest(), sha256(DOWN).digest())
        self.assertEqual(self.ended(), (10, PICTURE, 'the target ended'))

    def test_a_target_that_breaks_off_in_the_middle_of_its_answer(self):
        """The caller gets a part and then the end. The length in the head of the answer tells the app that it is not whole."""
        def talk(line):
            exactly(line, 10)
            line.sendall(b'HTTP/1.1 200 OK\r\nContent-Length: 5000\r\n\r\n' + b'x' * 1000)
        target = self.target(talk)
        app = http.client.HTTPConnection('127.0.0.1', self.through(target.port).port, timeout=LONG)
        self.addCleanup(app.close)
        app.request('GET', '/v1/health')
        with self.assertRaises(http.client.IncompleteRead) as broken:
            app.getresponse().read()
        self.assertEqual(broken.exception.partial, b'x' * 1000)
        self.assertEqual(target.taken, 1)

    def test_a_target_that_is_down(self):
        with socket.create_server(('127.0.0.1', 0)) as free:
            port = free.getsockname()[1]
        through = self.through(port)
        line = self.call(through.port)   # the pass-through itself is there
        with contextlib.suppress(ConnectionError):
            line.sendall(UP[:1000])
        self.assertEqual(rest(line), b'')
        up, back, how = self.ended()
        self.assertEqual((up, back), (0, 0))
        self.assertRegex(how, r'^the target cannot be reached: (WSA)?ECONNREFUSED$')
        self.assertEqual(through.open, [])

    def test_a_target_that_gives_no_sign(self):
        """A PC that is off: nobody refuses the call. The stand-in is a socket that never can write, as one whose call has no answer."""
        with socket.create_server(('127.0.0.1', 0)) as listener:
            full = socket.create_connection(listener.getsockname())
            other = listener.accept()[0]
        self.addCleanup(other.close)
        self.assertLess(push(full, bytes(20_000_000)), 20_000_000)
        full.setblocking(False)

        class Calling(socket.socket):
            def bind(self, _address):
                pass

            def connect_ex(self, _address):
                return errno.EINPROGRESS
        through = self.through(9)   # the port is never called: the socket below is the target
        with patch.object(passthrough, 'new_socket', lambda _host: Calling(fileno=full.detach())):
            line = self.call(through.port)
            line.sendall(b'a request')
            soon(lambda: through.open, 'the connection')
        self.later(through, passthrough.REACH_S - 0.1)
        self.assertEqual((len(through.open), self.log.lines), (1, []))
        self.later(through, 0.1)
        self.assertEqual(rest(line), b'')
        self.assertEqual(self.ended(), (0, 0, 'the target cannot be reached: no answer in 2 s'))

    def test_a_target_that_takes_the_request_and_never_answers(self):
        target = self.target(rest)
        through = self.through(target.port)
        line = self.reached(through)
        self.later(through, 100)
        line.sendall(UP[:5000])
        soon(lambda: through.open and through.open[0].passed['target'] == 5000, 'the request at the target')
        self.later(through, passthrough.SILENCE_S - 1)   # the silence counts from the last byte, not from the start
        self.assertEqual((len(through.open), self.log.lines), (1, []))
        self.later(through, 1)
        self.assertEqual(rest(line), b'')
        self.assertEqual(target.said.get(timeout=LONG), UP[:5000])   # it sees the end too
        self.assertEqual(self.ended(), (5000, 0, 'silent for 150 s'))

    def test_a_client_that_sends_nothing(self):
        target = self.target(rest)
        through = self.through(target.port)
        line = self.reached(through)
        held = through.open[0]   # the test keeps it: Python closes a socket that nobody holds any more, and that would hide a side that the tool forgot
        self.later(through, passthrough.SILENCE_S - 1)
        self.assertEqual((len(through.open), self.log.lines), (1, []))
        self.later(through, 1)
        self.assertEqual((rest(line), target.said.get(timeout=LONG)), (b'', b''))
        self.assertEqual(self.ended(), (0, 0, 'silent for 150 s'))
        self.assertEqual((held.client.fileno(), held.target.fileno()), (-1, -1))

    def test_more_connections_than_the_limit(self):
        def echo(line):
            while piece := line.recv(100):
                line.sendall(piece)
        target = self.target(echo)
        port = self.through(target.port, connections=2).port
        lines = [self.call(port) for _ in range(2)]
        for line in lines:
            line.sendall(b'one')
            self.assertEqual(exactly(line, 3), b'one')
        third = self.call(port)
        with contextlib.suppress(ConnectionError):
            third.sendall(b'a request')
        self.assertEqual(rest(third), b'')
        self.assertEqual(self.ended(), (0, 0, 'refused: 2 connections are open'))
        self.assertEqual(target.taken, 2)   # the target never heard of it
        for line in lines:   # and the two go on
            line.sendall(b'two')
            self.assertEqual(exactly(line, 3), b'two')
        lines[0].close()
        self.assertEqual(self.ended(2), (6, 6, 'the client ended'))
        fourth = self.call(port)   # there is room again
        fourth.sendall(b'four')
        self.assertEqual(exactly(fourth, 4), b'four')

    def test_a_call_that_cannot_be_taken(self):
        """The caller has gone: the next one, at once. The system has no room (too many open files): a pause of one tick, and then it goes on."""
        class Listener:
            def __init__(self, real, faults):
                self.real, self.faults = real, faults

            def accept(self):
                if self.faults:
                    raise self.faults.pop(0)
                return self.real.accept()

            def __getattr__(self, name):
                return getattr(self.real, name)
        target = self.target(lambda line: line.sendall(b'here'))
        through = self.through(target.port)
        through.listener = Listener(through.listener, [ConnectionAbortedError(errno.ECONNABORTED, ''), BlockingIOError(errno.EAGAIN, ''), OSError(errno.EMFILE, ''), OSError(errno.ENFILE, '')])
        self.assertEqual(rest(self.call(through.port)), b'here')
        self.assertEqual(through.listener.faults, [])
        self.assertAlmostEqual(self.clock.slept, 2 * through.tick)
        self.assertEqual(self.ended(), (0, 4, 'the target ended'))

    def test_a_caller_from_another_network_is_refused(self):
        """The own address is a VPN address and the caller has none: it came around the VPN."""
        target = self.target(rest)
        through = self.through(target.port)
        for own, caller in (('vpn', 'private'), ('loopback', None)):
            with self.subTest(own=own), patch.object(through, 'kind', own), patch.object(passthrough, 'place', lambda _address: caller):   # noqa: B023  (called inside)
                self.log.lines.clear()
                line = self.call(through.port)
                with contextlib.suppress(ConnectionError):
                    line.sendall(b'a request')
                self.assertEqual(rest(line), b'')
                soon(lambda: self.log.lines, 'the line of the log')
                self.assertEqual(self.log.lines, [f'{caller or "public"} | 0 bytes to the target | 0 bytes back | 0.000 s | refused: only {own} callers'])
        self.assertEqual(target.taken, 0)


class Judge:
    """In the place of the calculation (core.Bridge): it says what came to it, so an answer shows every byte of its request."""

    def __init__(self):
        self.clock, self.calls = clocks.Hand(), []

    def call(self, name, body, frames, *_times):
        self.calls.append(name)
        return dict(name=name, body=body, frames=[[len(f.data), f.stamp, sha256(f.data).hexdigest()] for f in frames])

    def afterwards(self):
        """server.py calls it when an answer has left (work order 161)."""

    def not_valid(self, name, error):
        self.calls.append(f'{name}: {type(error).__name__}')


class Service(server.Server):
    """The real transport of the service (server.py). `taken` counts the connections that it took, `closed` the ones that it has finished with."""
    taken = closed = 0

    def process_request(self, request, client_address):
        self.taken += 1
        super().process_request(request, client_address)

    def shutdown_request(self, request):
        super().shutdown_request(request)
        self.closed += 1


class SameAnswers(Rig):
    """The transport of the real service, asked directly and through the pass-through."""

    def setUp(self):
        super().setUp()
        self.judge = Judge()
        self.service = self.serving(Service('127.0.0.1', 0, TOKEN, self.judge))
        self.ways = dict(direct=self.service.server_port, through=self.through(self.service.server_port).port)

    def frame(self, data, stamp):
        return b'{"session":"s","frames":[{"bytes":%d,"format":"recorder","stamp":%d}]}\n' % (len(data), stamp) + data

    def asked(self, port):
        """What the service answers to each kind of request: (status, head without the time of day, body, is the connection still open)."""
        out, own = [], {server.TOKEN_HEADER: TOKEN}
        calls = [('GET', '/v1/health', None, own), ('GET', '/v1/health', None, {}), ('GET', '/v1/other', None, own), ('PUT', '/v1/plan', b'x', own), ('PUT', '/v1/plan', b'x', {}),
                 ('POST', '/v1/plan', self.frame(UP, 1), own), ('POST', '/v1/confirm', self.frame(DOWN, 2), own), ('POST', '/v1/ticket', b'{"session":"s","plan":"p"}\n', own),
                 ('POST', '/v1/ticket', b'{"session":"s","plan":"p"}\n', {server.TOKEN_HEADER: 'x' * 30}), ('POST', '/v1/other', b'{}\n', own), ('POST', '/v1/plan', b'no json\n', own),
                 ('POST', '/v1/plan', self.frame(UP[:50], 3)[:-1], own), ('POST', '/v1/plan', b'', {**own, 'Content-Length': str(server.MAX_BODY + 1)})]
        app = http.client.HTTPConnection('127.0.0.1', port, timeout=LONG)
        self.addCleanup(app.close)
        for method, path, body, head in calls:   # one connection, as the app: a new one only after the service has closed it
            app.request(method, path, body, head)
            reply = app.getresponse()
            out.append((reply.status, sorted((k, v) for k, v in reply.getheaders() if k != 'Date'), reply.read(), reply.will_close))
        for text in (b'POST /v1/plan HTTP/1.1\r\n%s: %s\r\n\r\n', b'POST /v1/plan HTTP/1.1\r\n%s: %s\r\nTransfer-Encoding: chunked\r\n\r\n', b'no request at all %s %s\r\n\r\n'):   # what http.client does not send
            line = self.call(port)
            line.sendall(text % (server.TOKEN_HEADER.encode(), TOKEN.encode()))
            out.append(re.sub(rb'Date: [^\r]*\r\n', b'', rest(line)))
        return out

    def test_every_answer_is_the_same(self):
        direct, asked = self.asked(self.ways['direct']), self.judge.calls[:]
        self.judge.calls.clear()
        self.assertEqual(self.asked(self.ways['through']), direct)
        self.assertEqual(self.judge.calls, asked)
        self.assertEqual([d[0] if isinstance(d, tuple) else int(d.split()[1]) for d in direct], [200, 401, 404, 405, 401, 200, 200, 200, 401, 404, 400, 400, 413, 411, 411, 400])   # not sixteen times the same one
        self.assertIn(sha256(UP).hexdigest().encode(), direct[5][2])

    def test_a_request_that_comes_in_small_parts(self):
        """A slow network: the head in two parts, then the body."""
        body = self.frame(UP[:3000], 7)
        data = b'POST /v1/plan HTTP/1.1\r\n%s: %s\r\nContent-Length: %d\r\n\r\n' % (server.TOKEN_HEADER.encode(), TOKEN.encode(), len(body)) + body
        for way, port in self.ways.items():
            with self.subTest(way):
                line = self.call(port)
                for part in (data[:30], data[30:70], data[70:71], data[71:500], data[500:]):
                    line.sendall(part)
                    time.sleep(0.01)
                reply = http.client.HTTPResponse(line)
                reply.begin()
                self.assertIn(sha256(UP[:3000]).hexdigest().encode(), reply.read())

    def test_a_body_that_stops_is_no_call(self):
        """The service does nothing with a body that is shorter than its length: no plan, no GO. Through the pass-through it is the same, for an orderly end and for a reset. (The reset comes after a part of
        a picture: macOS often does not tell the reader of a loopback line about a reset behind a whole one, with and without the pass-through. Over the VPN it did each time.)"""
        for way, port in self.ways.items():
            for end, size in ((socket.socket.close, PICTURE), (reset, 100_000)):
                body = self.frame(UP[:size], 9)
                head = b'POST /v1/confirm HTTP/1.1\r\n%s: %s\r\nContent-Length: %d\r\n\r\n' % (server.TOKEN_HEADER.encode(), TOKEN.encode(), len(body))
                with self.subTest(way, end=end.__name__):
                    taken, closed = self.service.taken, self.service.closed
                    line = self.call(port)
                    line.sendall(head + body[:-1])
                    soon(lambda: self.service.taken > taken, 'the connection at the service')   # noqa: B023  (called inside)
                    end(line)
                    soon(lambda: self.service.closed > closed, 'the end at the service')   # noqa: B023  (called inside)
                    self.assertEqual(self.judge.calls, [])
        line = self.call(self.ways['through'])   # the control: the last byte makes it a call
        line.sendall(head + body)
        http.client.HTTPResponse(line).begin()
        self.assertEqual(self.judge.calls, ['confirm'])


class Addresses(unittest.TestCase):
    """The tool takes loopback, private and VPN addresses, and nothing else. (Addresses are built from their bytes: test_privacy.py looks for addresses in the text of a file.)"""
    TAKEN = {'loopback': ['127.0.0.1', '127.8.9.10', '::1'],
             'private': [socket.inet_ntoa(bytes(b)) for b in ((10, 0, 0, 1), (10, 255, 255, 254), (172, 16, 0, 1), (172, 31, 255, 254), (192, 168, 1, 5))] + ['fd00::1'],
             'vpn': [socket.inet_ntoa(bytes(b)) for b in ((100, 64, 0, 1), (100, 127, 255, 254))]}
    REFUSED = {'a name': ['localhost', 'example.com', 'the-pc', ''],
               'a public address': ['8.8.8.8', '1.2.3.4', '2001:4860:4860::8888', '2002:808:808::1', '::ffff:8.8.8.8'] + [socket.inet_ntoa(bytes(b)) for b in ((100, 63, 255, 255), (100, 128, 0, 1), (172, 15, 0, 1), (172, 32, 0, 1), (11, 0, 0, 1))],
               'every interface': ['0.0.0.0', '::', '::ffff:0.0.0.0'],
               'a group': ['224.0.0.1', 'ff02::1', '255.255.255.255'],
               'no single address': ['10.0.0.1/32', '10.0.0.1,10.0.0.5', '10.0.0.1:8765', '10.1', '127.1', '2130706433', ' 127.0.0.1', '127.0.0.01'],
               'the other form of a private address': ['::ffff:10.0.0.1', '::ffff:127.0.0.1']}

    def test_each_kind_that_is_taken(self):
        for kind, texts in self.TAKEN.items():
            for text in texts:
                with self.subTest(text):
                    self.assertEqual((passthrough.place(text), passthrough.address(text)), (kind, text))

    def test_each_kind_that_is_refused_ends_the_start_with_2(self):
        given = {'--host': '127.0.0.1', '--port': '0', '--target': '127.0.0.1', '--target-port': '9'}
        with tempfile.TemporaryDirectory() as tmp, patch.object(passthrough, 'PassThrough', side_effect=AssertionError('it wanted to listen')):
            file = Path(tmp) / 'pid'
            wrong = [(option, text) for texts in self.REFUSED.values() for text in texts for option in ('--host', '--target')]
            wrong += [('--port', '-1'), ('--port', '65536'), ('--port', 'x'), ('--target-port', '0'), ('--connections', '0'), ('--silence', '0'), ('--silence', 'nan'), ('--silence', 'inf'), ('--reach', '0'), ('--reach', '61')]
            for option, text in wrong:
                with self.subTest(option=option, text=text), contextlib.redirect_stderr(io.StringIO()) as said, self.assertRaises(SystemExit) as end:
                    passthrough.main([f'{k}={v}' for k, v in {**given, option: text, '--pid-file': file}.items()])
                self.assertEqual(end.exception.code, 2)
                self.assertIn(f'argument {option}', said.getvalue())
            for left_out in given:   # every address and port is named by the caller: there is no default that could be the port of the live service
                with self.subTest(left_out=left_out), contextlib.redirect_stderr(io.StringIO()), self.assertRaises(SystemExit) as end:
                    passthrough.main([f'{k}={v}' for k, v in {**given, '--pid-file': file}.items() if k != left_out])
                self.assertEqual(end.exception.code, 2)
            with contextlib.redirect_stderr(io.StringIO()), self.assertRaises(SystemExit) as end:   # itself as the target: a circle
                passthrough.main([f'{k}={v}' for k, v in {**given, '--port': '9', '--pid-file': file}.items()])
            self.assertEqual(end.exception.code, 2)
            self.assertFalse(file.exists())

    def test_the_rule_is_a_part_of_the_one_of_the_service(self):
        """Every address that this tool takes is one that server.py takes, in the same form. What server.py refuses, it refuses."""
        texts = [t for group in (self.TAKEN, self.REFUSED) for texts in group.values() for t in texts]
        texts += [socket.inet_ntoa(bytes((a, b, c, d))) for a in range(256) for b in (0, 15, 16, 31, 32, 63, 64, 127, 128, 167, 168, 169, 254, 255) for c, d in ((0, 0), (1, 2), (255, 255))]
        texts += [f'{first:x}::1' for first in range(0, 0x10000, 0x40)]
        both = 0
        for text in texts:
            try:
                service = server.address(text)
            except ValueError:
                service = None
            if passthrough.place(text):
                self.assertEqual(passthrough.address(text), service, text)
                both += 1
        self.assertGreater(both, 100)
        self.assertGreater(len(texts), 10_000)


class Limits(unittest.TestCase):
    def test_the_limits_fit_the_app_and_the_service(self):
        """The app: the time limits of its calls (Bridge.kt, `Limits`) and of Test connection (Health.kt). A silence that is right must never end a connection here."""
        app = HERE.parent / 'android' / 'app' / 'src' / 'main' / 'kotlin' / 'dev' / 'autospinner' / 'client'
        ms = {name: int(value.replace('_', '')) for name, value in re.findall(r'val (\w+): Int = ([\d_]+)', re.search(r'class Limits\(.*', (app / 'net' / 'Bridge.kt').read_text(encoding='utf-8'))[0])}
        self.assertLessEqual({'connect', 'plan', 'ticket', 'confirm', 'result'}, set(ms))
        connect = ms.pop('connect')
        health = int(re.search(r'limitMs: Int = ([\d_]+)', (app / 'ui' / 'Health.kt').read_text(encoding='utf-8'))[1].replace('_', ''))
        self.assertGreater(passthrough.SILENCE_S * 1000, connect + max(ms.values()))
        self.assertGreater(passthrough.SILENCE_S, server.IDLE_S)   # the service ends an idle connection first, as without the pass-through
        self.assertLess(passthrough.REACH_S * 1000, min(health, connect + min(ms.values())))   # the app hears of a target that is off before its own limit
        self.assertGreater(passthrough.CONNECTIONS, 3)


# The tool as a program that can hear a signal on every system: Windows has none that another process can send, so a line on the standard input names the one to raise.
CHILD = ('import signal, sys, threading; sys.path.insert(0, sys.argv.pop(1)); import passthrough; '
         'threading.Thread(target=lambda: signal.raise_signal(getattr(signal, sys.stdin.readline().strip())), daemon=True).start(); sys.exit(passthrough.main())')


class Program(Rig):
    """The command line: a process of its own."""

    def setUp(self):
        super().setUp()
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.tmp = Path(tmp.name)
        self.pid, self.file = self.tmp / 'pid', self.tmp / 'log'

    def start(self, port):
        """The pass-through to PORT on a free port. Returns (process, port)."""
        command = [sys.executable, '-B', *(['-c', CHILD, str(HERE)] if os.name == 'nt' else [str(HERE / 'passthrough.py')]),
                   '--host', '127.0.0.1', '--port', '0', '--target', '127.0.0.1', '--target-port', str(port), '--pid-file', str(self.pid)]
        with self.file.open('ab') as out:
            child = subprocess.Popen(command, stdin=subprocess.PIPE, stdout=out, stderr=subprocess.STDOUT)
        self.addCleanup(self.finish, child)
        soon(lambda: b' s to reach the target' in self.file.read_bytes() or child.poll() is not None, 'the first line of the log')
        self.assertIsNone(child.poll(), self.file.read_bytes())
        return child, int(re.search(r' address, port (\d+); the target', self.file.read_text(encoding='ascii'))[1])

    def end(self, child, name):
        """The signal NAME to the process that this test started, and to no other one. Returns its exit code."""
        if os.name == 'nt':
            child.stdin.write(name.encode() + b'\n')
            child.stdin.flush()
        else:
            child.send_signal(getattr(signal, name))
        return child.wait(LONG)

    def finish(self, child):
        if child.poll() is None:
            self.end(child, 'SIGTERM')
        child.stdin.close()

    def test_nothing_of_the_traffic_and_no_address_is_in_the_log(self):
        """A made-up token and a made-up text go both ways, and one line breaks off. The log has one line for each connection in the one form, and none of it."""
        secret = b'secret-of-the-body-' + b'z9' * 10

        def talk(line):
            line.recv(65536)
            line.sendall(b'a word ' + secret + TOKEN.encode())
            return rest(line)
        target = self.target(talk)
        _, port = self.start(target.port)
        for end in (socket.socket.close, reset):
            line = self.call(port)
            line.sendall(b'POST /v1/plan HTTP/1.1\r\n%s: %s\r\n\r\n' % (server.TOKEN_HEADER.encode(), TOKEN.encode()) + secret)
            self.assertIn(secret, exactly(line, len(secret) + len(TOKEN) + 7))
            end(line)
            target.said.get(timeout=LONG)
        soon(lambda: self.file.read_bytes().count(b'\n') >= 3, 'three lines of the log')
        text = self.file.read_text(encoding='ascii')
        for never in (TOKEN, TOKEN[:16], server.TOKEN_HEADER, 'secret', 'z9z9', 'POST', '/v1/', 'a word', '127.0.0.1', '127.', 'localhost', str(HERE)):
            self.assertNotIn(never.lower(), text.lower())
        self.assertEqual(re.findall(r'\d+\.\d+\.\d+', text), [])
        first, *lines = text.splitlines()
        self.assertRegex(first, r'^\d{4}-\d\d-\d\dT\d\d:\d\d:\d\d\.\d{3} \| process \d+ listens on its loopback address, port \d+; the target has a loopback address, port \d+; '
                                r'limits: 8 connections, 150 s of silence, 2 s to reach the target$')
        self.assertEqual(len(lines), 2)
        for line in lines:
            when, _, said = line.partition(' | ')
            self.assertRegex(when, r'^\d{4}-\d\d-\d\dT\d\d:\d\d:\d\d\.\d{3}$')
            self.assertRegex(said, LINE.pattern + '$')

    def test_a_signal_ends_it_cleanly(self):
        """The process ID is in the file that the caller named. The signal closes both sides of an open connection, the file goes, exit 0."""
        self.pid.write_text('1\n')   # left by an earlier one that was ended by force
        for name in ('SIGTERM', 'SIGINT'):
            with self.subTest(name):
                self.file.unlink(missing_ok=True)
                there = threading.Event()
                target = self.target(lambda line: (exactly(line, 14), there.set(), rest(line))[::2])   # noqa: B023  (called inside)
                child, port = self.start(target.port)
                own = int(self.pid.read_text(encoding='ascii'))
                self.assertIn(f'process {own} listens', self.file.read_text(encoding='ascii'))
                line = self.call(port)
                line.sendall(b'half a request')
                self.assertTrue(there.wait(LONG))
                if os.name != 'nt':   # (on Windows the interpreter of a virtual environment is a child of the process that was started)
                    self.assertEqual(own, child.pid)
                self.assertEqual(self.end(child, name), 0)
                self.assertEqual((rest(line), target.said.get(timeout=LONG)), (b'', (b'half a request', b'')))
                self.assertFalse(self.pid.exists())
                last = [text.partition(' | ')[2] for text in self.file.read_text(encoding='ascii').splitlines()][1:]
                self.assertRegex(last[0], r'^loopback \| 14 bytes to the target \| 0 bytes back \| \d+\.\d{3} s \| the pass-through was stopped$')
                self.assertEqual(last[1:], ['ended'])

    def test_a_port_that_is_taken(self):
        """Exit 1, a text without the address, and the file of the one that runs stays as it is."""
        _, port = self.start(self.target(rest).port)
        own = self.pid.read_text(encoding='ascii')
        second = subprocess.run([sys.executable, '-B', str(HERE / 'passthrough.py'), '--host', '127.0.0.1', '--port', str(port), '--target', '127.0.0.1', '--target-port', '9', '--pid-file', str(self.pid)],
                                capture_output=True, timeout=LONG)
        self.assertEqual(second.returncode, 1, second)
        self.assertRegex(second.stderr.decode(), r'^passthrough: cannot listen on this address and port: (WSA)?E(ADDRINUSE|ACCES)\s*$')
        self.assertEqual(second.stdout, b'')
        self.assertEqual(self.pid.read_text(encoding='ascii'), own)

    def test_a_file_that_cannot_be_written(self):
        done = subprocess.run([sys.executable, '-B', str(HERE / 'passthrough.py'), '--host', '127.0.0.1', '--port', '0', '--target', '127.0.0.1', '--target-port', '9', '--pid-file', str(self.tmp / 'no' / 'pid')],
                              capture_output=True, timeout=LONG)
        self.assertEqual((done.returncode, done.stdout), (1, b''))
        self.assertRegex(done.stderr.decode(), r'^passthrough: cannot write the file for the process ID: ENOENT\s*$')


if __name__ == '__main__':
    unittest.main()
