"""Work orders 120 and 122: the PC service ("bridge") for the phone app: HTTP on one private address, with a token. See README.md and PROTOCOL.md.

    python bridge/server.py [--host ADDRESS] [--port 8765] [--token-file FILE] [--speed full|fast]

Standard library only. It answers; it never opens a connection, starts adb or sends a touch.
"""
import argparse
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
import ipaddress
import json
import os
from pathlib import Path
import re
import secrets
import socket
import sys

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))
import frames as frame_heads  # noqa: E402

RUNS = HERE.parent / 'phone' / 'screenshots' / 'bridge'
TOKEN_ENV, TOKEN_HEADER = 'TOS_BRIDGE_TOKEN', 'X-Bridge-Token'
MAX_JSON = 16_384
MAX_BODY = 5 * 10_108_816 + MAX_JSON   # five raw `screencap` files (GO and END marks); one plan has one frame
IDLE_S = 120               # an idle connection stays open this long
FIELDS = {
    'session/start': {'team', 'stage', 'mode', 'flags', 'arena', 'defender', 'use_team_ignores', 'hp_floor', 'speed', 'enemy_read', 'twos_stay', 'turned_runes', 'long_list'},
    'session/wave': {'session', 'step', 'mode', 'flags', 'icon_read', 'defender', 'device', 'frames'},
    'session/rules': {'session', 'options', 'flags', 'wave', 'use'},
    'session/stop': {'session'},
    'plan': {'session', 'device', 'flags', 'wave_step', 'frame', 'exclude', 'cells', 'nobody_looks', 'frames'},
    'ticket': {'session', 'plan'},
    'confirm': {'session', 'plan', 'ticket', 'device', 'captured_ms_ago', 'nobody_looks', 'frames'},
    'result': {'session', 'plan', 'touch', 'down_to_up_ms', 'frames'}}
WAVE_STEP = FIELDS['session/wave'] - {'session', 'device', 'frames'}
# Work order 154: what this service has beside the calls of protocol 1 (`health`). `options`: GET /v1/options and session/rules; an app that does not find the word shows no rules. `board` (work order
# 161): the field `reading` of each answer of a plan, and the field `cells` of a plan request; an app that does not find the word has no key Board and sends no `cells`. `twos_stay` (work order 171): 2消 for
# the battle or for one turn; an app that finds the word and knows the two asks GET /v1/options?twos_stay, and says `twos_stay: true` at the session start. `turned_runes` (work order 173): 轉化, a row more with a
# number; an app that has the room for it asks GET /v1/options?twos_stay&turned_runes, and says both words at the session start. `nobody_looks` (work order 172): the field of that name in `plan` and `confirm`;
# an app that does not find the word plays no path without Go. `long_list` (work order 177): the list for a panel that scrolls, with rows of the kind `picks`; an app that can show both asks
# GET /v1/options?twos_stay&turned_runes&long_list, and says the three words at the session start. `use_count` (issue #138): the fields `wave` and `use` of `session/rules`; an app that does not find the word
# leaves them out
FEATURES = ['options', 'board', 'twos_stay', 'turned_runes', 'nobody_looks', 'long_list', 'use_count']
LISTS = {'/v1/options': {}, '/v1/options?twos_stay': dict(twos_stay=True), '/v1/options?twos_stay&turned_runes': dict(twos_stay=True, turned_runes=True),
         '/v1/options?twos_stay&turned_runes&long_list': dict(twos_stay=True, turned_runes=True, long_list=True)}   # each list has a version of its own
SHARED = ipaddress.IPv4Network((100 << 24 | 64 << 16, 10))   # the shared range that private overlay networks (VPN) use


def address(text):
    """One loopback or private address. Never every interface, never a public address, never a name."""
    ip = ipaddress.ip_address(text)
    if ip.is_unspecified or ip.is_multicast or not (ip.is_loopback or ip.is_private or ip in (SHARED if ip.version == 4 else ())):
        raise ValueError('give ONE loopback or private address of this PC')
    return str(ip)


def read_token(path):
    """The token of the environment, else of the file PATH (made with a new token when it does not exist)."""
    token = os.environ.get(TOKEN_ENV, '').strip()
    if not token:
        if not path.exists():
            path.parent.mkdir(parents=True, exist_ok=True)
            with path.open('x', encoding='ascii') as out:
                out.write(secrets.token_urlsafe(32) + '\n')
        token = path.read_text(encoding='ascii').strip()
    if not re.fullmatch(r'[A-Za-z0-9_-]{24,128}', token):
        raise ValueError('the token needs 24 to 128 letters, digits, - or _')
    return token


def parse(name, data):
    """(JSON object, [frames.Sent]) of a request body: one line of JSON, then the bytes of the frames; `frames` in the JSON has one entry for each (frames.head)."""
    line, _, rest = data.partition(b'\n')
    if len(line) > MAX_JSON:
        raise ValueError('the JSON line is too long')
    body = json.loads(line.decode('utf-8'))
    if not isinstance(body, dict):
        raise ValueError('the first line must be a JSON object')
    unknown = set(body) - FIELDS[name] or (set(body.get('wave_step') or ()) - WAVE_STEP if name == 'plan' else set())
    if unknown:
        raise ValueError('unknown field: ' + ', '.join(sorted(str(k)[:40] for k in unknown)))
    entries = body.pop('frames', [])
    if not isinstance(entries, list):
        raise ValueError('frames: a list')
    heads = [frame_heads.head(entry) for entry in entries]
    if sum(size for size, _ in heads) != len(rest):
        raise ValueError('frames: the sizes in bytes of the frames that follow the JSON line')
    frames, at = [], 0
    for size, sent in heads:
        frames.append(sent._replace(data=rest[at:at + size]))
        at += size
    return body, frames


class Handler(BaseHTTPRequestHandler):
    protocol_version = 'HTTP/1.1'   # the connection stays open between the requests
    timeout = IDLE_S
    disable_nagle_algorithm = True

    def log_message(self, *_args):
        pass                        # the run folder has the log; a request line could hold what a caller typed

    def version_string(self):
        return 'bridge'             # the `Server` header: no version of Python

    def send_error(self, code, message=None, explain=None):
        """What http.server refuses before do_GET and do_POST: another method (501) or bytes that are no request. Not its HTML page: another method needs the token too, a broken request gets no detail."""
        if code == 501:
            return self.reply(*((405, dict(error='no such call')) if self.allowed() else (401, dict(error='token'))), close=True)
        self.headers, self.request_version = {}, self.protocol_version   # the head of this request was not read; an earlier request of the connection says nothing about it
        return self.reply(400, dict(error='no valid request'), close=True)

    def reply(self, code, answer, close=False):
        if self.request_version == 'HTTP/0.9':   # an answer without a head: send_response would make none
            self.close_connection = True
            return
        data = json.dumps(answer, ensure_ascii=False, separators=(',', ':')).encode('utf-8')
        self.send_response(code)
        self.send_header('Content-Type', 'application/json; charset=utf-8')
        self.send_header('Content-Length', str(len(data)))
        if close:                   # the body was not read
            self.send_header('Connection', 'close')
            self.close_connection = True
        self._headers_buffer.append(b'\r\n' + data)   # one packet: head and body
        self.flush_headers()
        length = self.headers.get('Content-Length', '')
        if close and re.fullmatch(r'[0-9]{1,12}', length, re.A):   # take a small body off the line, else the reset of the connection can overtake the answer
            self.connection.settimeout(0.5)
            try:
                self.rfile.read(min(int(length), 65536))
            except OSError:
                pass

    def allowed(self):
        given = self.headers.get(TOKEN_HEADER, '')
        return secrets.compare_digest(given.encode('utf-8', 'replace'), self.server.token.encode())

    def do_GET(self):
        if not self.allowed():
            return self.reply(401, dict(error='token'), close=True)
        if self.path == '/v1/health':
            return self.reply(200, dict(service='bridge', protocol=1, features=FEATURES))
        if self.path in LISTS:   # work order 154: the choices that an app can show. It reads the table and the team profiles, and changes nothing
            try:
                return self.reply(200, dict(service='bridge', protocol=1, options=self.server.bridge.options(**LISTS[self.path])))
            except Exception as error:  # a fault of the service
                print(f'options: {type(error).__name__}: {error}', file=sys.stderr, flush=True)
                return self.reply(500, dict(error='fault of the service'))
        return self.reply(404, dict(error='no such call'))

    def do_POST(self):
        came = self.server.bridge.clock.monotonic()   # before the body: the time that the frame needs to come over the network counts
        if not self.allowed():
            return self.reply(401, dict(error='token'), close=True)
        name = self.path.removeprefix('/v1/')
        if not self.path.startswith('/v1/') or name not in FIELDS:
            return self.reply(404, dict(error='no such call'), close=True)
        length = self.headers.get('Content-Length', '')
        if self.headers.get('Transfer-Encoding') or not re.fullmatch(r'[0-9]{1,12}', length, re.A):
            return self.reply(411, dict(error='Content-Length'), close=True)
        if int(length) > MAX_BODY:
            return self.reply(413, dict(error=f'at most {MAX_BODY} bytes'), close=True)
        data = self.rfile.read(int(length))
        if len(data) != int(length):
            self.close_connection = True
            return None
        whole = self.server.bridge.clock.monotonic()   # work order 147: the last byte of the body is here. `came` to `whole` is the time of the upload, as this PC saw it
        try:
            try:
                body, frames = parse(name, data)
            except (ValueError, TypeError, RecursionError) as error:
                self.server.bridge.not_valid(name, error)
                raise
            answer = self.server.bridge.call(name, body, frames, came, whole)
        except (ValueError, TypeError, RecursionError) as error:
            return self.reply(400, dict(error=str(error)[:300]))
        except Exception as error:  # a fault of the service is never a GO
            print(f'{name}: {type(error).__name__}: {error}', file=sys.stderr, flush=True)
            return self.reply(500, dict(error='fault of the service: no touch'))
        self.reply(200, answer)
        self.server.bridge.afterwards()   # work order 161: the answer has left (a GO has 3.0 s); what the owner said about a rune is stored now


class Server(ThreadingHTTPServer):
    daemon_threads = True
    allow_reuse_address = os.name != 'nt'   # on Windows the option would let a second program take the same port

    def __init__(self, host, port, token, bridge):
        self.token, self.bridge = token, bridge
        self.address_family = socket.AF_INET6 if ':' in host else socket.AF_INET
        super().__init__((address(host), port), Handler)

    def handle_error(self, request, client_address):
        if not isinstance(sys.exc_info()[1], (ConnectionError, TimeoutError)):
            super().handle_error(request, client_address)


def main(argv=None):
    p = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter, allow_abbrev=False)
    p.add_argument('--host', type=address, default='127.0.0.1', help='ONE loopback or private address of this PC (default 127.0.0.1)')
    p.add_argument('--port', type=int, default=8765)
    p.add_argument('--token-file', type=Path, default=RUNS / 'token.txt', help=f'the token (made when it does not exist); the environment variable {TOKEN_ENV} wins')
    p.add_argument('--runs', type=Path, default=RUNS, help='where the run folders go')
    p.add_argument('--speed', choices=['full', 'fast'], default='full', help='the search of a session that names no speed: full = as the tools (8 s, more for a combo floor), fast = 2 s, then the full search when it finds no plan')
    a = p.parse_args(argv)
    token = read_token(a.token_file)
    import core   # after the arguments: the tools take a second to load
    import board_answers
    bridge = core.Bridge(a.runs, speed=a.speed, records=board_answers.review_dir())
    try:
        with Server(a.host, a.port, token, bridge) as server:
            print(f'bridge: {a.host} port {server.server_port}; token: {TOKEN_ENV if os.environ.get(TOKEN_ENV) else a.token_file}; the runes that you set and play go to {bridge.records}', flush=True)
            server.serve_forever()
    except KeyboardInterrupt:
        pass
    finally:
        bridge.close()
    return 0


if __name__ == '__main__':
    sys.exit(main())
