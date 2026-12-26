"""Test support: cache the output of the slow, deterministic helper programs (Node solver, cell reader,
shadow reader) so the offline suites do not start them again and again.

Used by test_freeze_live.py. Only commands that start `node` or this Python are cached; everything else
(adb, a fake device) goes to the real subprocess.run. The cache key hashes every argument, the CONTENT of
every file argument (board files, PNGs and the program itself, e.g. phone/autospin.js) and the stdin bytes,
and of every repository file that program loads (require / import graph: algorithm.js, parallel.js, puzzle-*.js, the
shadow reader's Python modules; not the untracked model files, whose hash is in the output),
so a changed solver, dependency or board simply misses the cache and runs for real. The file is
fixtures/freeze-live/subprocess-cache.json. Regenerate it with `node docs/shared-harness/regen-test-caches.js`
(`regen_subprocess_cache.py` records the guard-shell cache too and needs WSL)
(FREEZE_CACHE=record keeps only the entries a full run used; FREEZE_CACHE=update keeps the entries that hit, adds the misses and drops the rest: no real shell needed). FREEZE_CACHE=strict fails on a miss.
"""
import atexit
import base64
import hashlib
import json
import os
import re
import subprocess
import sys
from pathlib import Path

import strict_cache

CACHE_FILE = Path(__file__).resolve().parent/'fixtures/freeze-live/subprocess-cache.json'
CACHED = ('node', 'python', 'python.exe', Path(sys.executable).name)
MODE = os.environ.get('FREEZE_CACHE', '')


JS_REQUIRE = re.compile(r"""require\(\s*['"](\.{1,2}/[^'"]+)['"]\s*\)""")
PY_IMPORT = re.compile(r'^\s*(?:from\s+([A-Za-z_][\w.]*)\s+import|import\s+([A-Za-z_][\w.]*(?:\s*,\s*[A-Za-z_][\w.]*)*))', re.M)
REPO = Path(__file__).resolve().parents[4]
_digests = {}   # (path, mtime_ns, size) -> sha256 of the file; a changed file is read again


def content_bytes(path):
    """The bytes that count for a key. Work order 60: line ends of a text file do not count (Git on Windows checks files out with
    CRLF in one folder and LF in another, and a key must be the same in the main folder and in every builder worktree).
    Work order 134 (issue #85): text is decided by the CONTENT (no NUL byte), the same rule as phone/autospin-cache.js, not by a list of
    suffixes: a `.board` file was hashed with its CRLF here (core.autocrlf is true on the development machine) and with LF on macOS.
    Why the hash and not `.gitattributes`: an attribute changes a file only at its next checkout (an old folder keeps its line ends), and
    it does not reach a file that a test writes; the rule in the hash holds for every file and every folder, so it cannot drift."""
    data = Path(path).read_bytes()
    return data if b'\0' in data else data.replace(b'\r\n', b'\n')


def file_digest(path):
    st = path.stat()
    k = (str(path), st.st_mtime_ns, st.st_size)
    if k not in _digests:
        _digests[k] = hashlib.sha256(content_bytes(path)).hexdigest()
    return _digests[k]


def label(path):
    """Repository-relative path (two same-named files in different folders must not look alike)."""
    try:
        return path.relative_to(REPO).as_posix()
    except ValueError:
        return path.name   # outside the repository (a temporary helper): the path is random, the content counts


def local_deps(path):
    """Files that `path` loads from the repository: JS require('./x') / require('../x') (also inside functions)
    and Python imports (`import a, b`, `import a.b`, `from a import x`) that resolve to a .py file beside it.
    Not the standard library or site-packages. A strict refusal rather than a guess: a relative `from . import x`,
    a computed require path or a data file read is NOT followed (keep such loads out of the cached programs)."""
    text = path.read_text(encoding='utf-8', errors='replace')
    found = []
    if path.suffix == '.js':
        for rel in JS_REQUIRE.findall(text):
            base = (path.parent/rel).resolve()
            for cand in (base, base.with_name(base.name + '.js'), base/'index.js'):
                if cand.is_file():
                    found.append(cand)
                    break
    elif path.suffix == '.py':
        for a, b in PY_IMPORT.findall(text):
            for name in ([a] if a else re.split(r'\s*,\s*', b)):
                cand = path.parent/(name.replace('.', '/') + '.py')
                if cand.is_file():
                    found.append(cand.resolve())
    return found


def data_dirs(path):
    """Data folders a module reads at run time that the import graph cannot show: layout.py reads layouts/ (geometry,
    places, anchors, CURRENT), which decides where the cell crops are cut."""
    if path.name == 'layout.py':
        d = path.resolve().parents[2]/'.agents/skills/tos-phone-tour/layouts'
        if d.is_dir():
            return [d]
    return []


def closure_digest(path):
    """Digest of `path`, every repository file reachable from it (the require / import graph) and the data
    folders of those modules; the relative path of each file is part of the digest."""
    seen, todo, extra = {}, [Path(path).resolve()], {}
    while todo:
        f = todo.pop()
        if f in seen:
            continue
        seen[f] = file_digest(f)
        for d in data_dirs(f):
            for g in sorted(d.rglob('*')):
                if g.is_file():
                    extra[g] = file_digest(g)
        todo.extend(local_deps(f))
    h = hashlib.sha256()
    for f in sorted(list(seen) + list(extra), key=str):
        h.update(label(f).encode() + b'=' + (seen.get(f) or extra[f]).encode() + b';')
    return h.digest()


def key(cmd, stdin):
    h = hashlib.sha256()
    for part in cmd:
        text = str(part)
        path = Path(text)
        if len(text) > 3 and path.is_file():
            h.update(b'F' + hashlib.sha256(content_bytes(path)).digest())
            if path.suffix in ('.js', '.py'):
                h.update(b'D' + closure_digest(path))
        elif path.name in CACHED:
            h.update(b'X' + path.name.encode())
        else:
            h.update(b'A' + text.encode())
    h.update(b'I' + hashlib.sha256(stdin or b'').digest())
    return h.hexdigest()


class Cache:
    def __init__(self, real_run, cache_file=None):
        self.real = real_run
        self.file = Path(cache_file) if cache_file else CACHE_FILE
        self.store = {}
        self.used = {}
        self.misses = 0
        if self.file.exists() and MODE != 'record':
            self.store = json.loads(self.file.read_text(encoding='utf-8'))

    def run(self, cmd, *args, **kw):
        if not (isinstance(cmd, (list, tuple)) and cmd and Path(str(cmd[0])).name in CACHED):
            return self.real(cmd, *args, **kw)
        k = key(cmd, kw.get('input'))
        hit = self.store.get(k)
        if hit is None:
            if MODE == 'strict':
                strict_cache.miss(f'subprocess cache miss: {[str(c) for c in cmd][:4]}')
            self.misses += 1
            done = self.real(cmd, *args, **kw)
            out, err = done.stdout, done.stderr
            hit = dict(rc=done.returncode,
                       out=base64.b64encode(out.encode('utf-8') if isinstance(out, str) else out or b'').decode(),
                       err=base64.b64encode(err.encode('utf-8') if isinstance(err, str) else err or b'').decode())
            if MODE in ('record', 'update'):
                self.used[k] = hit
            return done
        self.used[k] = hit
        text = bool(kw.get('text') or kw.get('universal_newlines') or kw.get('encoding'))
        out, err = base64.b64decode(hit['out']), base64.b64decode(hit['err'])
        if text:
            out, err = out.decode('utf-8'), err.decode('utf-8')
        if kw.get('capture_output') or kw.get('stdout') is not None:
            return subprocess.CompletedProcess(cmd, hit['rc'], out, err)
        return subprocess.CompletedProcess(cmd, hit['rc'], None, None)

    def save(self):
        if MODE in ('record', 'update'):
            self.file.write_text(json.dumps(self.used, indent=0, sort_keys=True), encoding='utf-8')


def install(module=subprocess, cache_file=None):
    """Replace subprocess.run (the module object that freeze_live and the tests share) once. cache_file: another cache file than the freeze-live one
    (work order 78: a test file that has its own cache; run that file unsharded with FREEZE_CACHE=update, it keeps only the entries that it used)."""
    if getattr(module.run, 'is_cache', False):
        return module.run.cache
    cache = Cache(module.run, cache_file)
    def run(*args, **kw):
        return cache.run(*args, **kw)
    run.is_cache, run.cache = True, cache
    module.run = run
    atexit.register(cache.save)
    return cache


# ---- real-shell results (the guard script on WSL): keyed by the script and the test body ----------------
SHELL_FILE = Path(__file__).resolve().parent/'fixtures/freeze-live/guard-shell-cache.json'
_shell = {'store': None, 'used': {}}


def shell_key(*parts):
    return hashlib.sha256(chr(0).join(parts).encode('utf-8')).hexdigest()


def shell_get(key):
    if _shell['store'] is None:
        _shell['store'] = json.loads(SHELL_FILE.read_text(encoding='utf-8')) if SHELL_FILE.exists() and MODE != 'record' else {}
        if MODE == 'record':
            atexit.register(lambda: SHELL_FILE.write_text(json.dumps(_shell['used'], indent=0, sort_keys=True), encoding='utf-8'))
    hit = _shell['store'].get(key)
    if hit is not None:
        _shell['used'][key] = hit
    elif MODE == 'strict':
        strict_cache.miss('guard shell cache miss (needs regen_subprocess_cache.py with WSL)')
    return hit


def shell_put(key, out):
    if MODE == 'record':
        _shell['used'][key] = out
