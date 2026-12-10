// wait-for-file logic (plain CommonJS, tested offline by test-logic.js). No pi, no TUI.
// Limits (review 55 L5, L6; all fail in the safe direction: the read happens at once, as without this extension):
//  - a path that the command writes with `cd DIR && ... > file`, with a variable ($OUT/file) or with ~ is not matched, so a read of
//    a missing file in that form can still give ENOENT; write the full or the cwd-relative path in the same command;
//  - a command that makes the file inside a script (`python shot.py out.png`, out.png already there) names no write target, so the
//    read returns the old file at once.
'use strict';
const fs = require('node:fs');
const path = require('node:path');

const VERSION = 1;
const STABLE_MS = 300;
const POLL_MS = 100;
const MAX_WAIT_MS = 120000;
const SHELL_TOOLS = new Set(['bash', 'powershell']);

// Same spelling for a path in a command and a read path: forward slashes, Git Bash /c/x -> c:/x, lower case on Windows.
function norm(text, platform = process.platform) {
  let s = String(text).replace(/\\/g, '/').replace(/(^|[\s"'=(;])\/([a-zA-Z])\//g, '$1$2:/');
  s = s.replace(/\/\.\//g, '/').replace(/(^|[\s"'=>(;|&])\.\//g, '$1');
  return platform === 'win32' ? s.toLowerCase() : s;
}

function resolveReadPath(p, cwd) {
  let s = String(p || '');
  if (s.startsWith('@')) s = s.slice(1);
  return path.resolve(cwd, s);
}

// Paths the strict logic refuses to judge (the built-in read expands ~ and fixes Unicode spaces): never wait for them.
function isUnknownPath(p) {
  const s = String(p || '');
  return s.startsWith('~') || s.startsWith('@~') || /[\u00A0\u1680\u2000-\u200A\u202F\u205F\u3000]/.test(s);
}

const BEFORE_OK = /[\s"'=>(;|&]/;
const AFTER_OK = /[\s"'<>;|&)]/;
// Positions where `needle` stands as a whole path in `cmd` (path boundary on both sides).
function occurrences(cmd, needle) {
  const out = [];
  if (!needle) return out;
  let i = cmd.indexOf(needle);
  while (i !== -1) {
    const before = i === 0 ? ' ' : cmd[i - 1];
    const end = i + needle.length;
    const after = end >= cmd.length ? ' ' : cmd[end];
    if (BEFORE_OK.test(before) && AFTER_OK.test(after)) out.push({ start: i, end });
    i = cmd.indexOf(needle, i + 1);
  }
  return out;
}

// Is this occurrence a write target: after > or >>, -o / --output / output= / of=, tee, or the last argument of cp/mv?
function isWriteTarget(cmd, occ) {
  const head = cmd.slice(0, occ.start).replace(/["']$/, '').replace(/\s+$/, '');
  if (/>$/.test(head)) return true;
  if (/(^|[\s;|&])(-o|-O|--output|--out)$/.test(head)) return true;
  if (/(output|of)=$/.test(cmd.slice(0, occ.start).replace(/["']$/, ''))) return true;
  if (/(^|[\s;|&])tee(\s+-a)?$/.test(head)) return true;
  const segStart = Math.max(cmd.lastIndexOf(';', occ.start), cmd.lastIndexOf('|', occ.start), cmd.lastIndexOf('&', occ.start)) + 1;
  const tail = cmd.slice(occ.end).replace(/^["']/, '');
  if (/^\s*($|[;|&])/.test(tail) && /^\s*(cp|mv|copy|move)\s/.test(cmd.slice(segStart))) return true;
  return false;
}

// Does the shell command text name this file (absolute or relative to cwd)? Strict: whole-path match only.
// writeOnly: the command must also write to it (existing file); a missing file only needs to be named.
function commandNames(command, absPath, cwd, platform = process.platform, writeOnly = false) {
  const cmd = norm(command, platform);
  const needles = [norm(absPath, platform)];
  const rel = norm(path.relative(cwd, absPath), platform);
  if (rel && !rel.startsWith('..') && !path.isAbsolute(rel)) needles.push(rel);
  for (const n of needles) {
    for (const occ of occurrences(cmd, n)) if (!writeOnly || isWriteTarget(cmd, occ)) return true;
  }
  return false;
}

// PNG ends with the IEND chunk (+4 byte CRC), JPEG with FFD9. Other types: complete as soon as stable.
function isComplete(file, buf) {
  const ext = path.extname(file).toLowerCase();
  if (ext === '.png') return buf.length >= 12 && buf.subarray(buf.length - 8, buf.length - 4).toString('latin1') === 'IEND';
  if (ext === '.jpg' || ext === '.jpeg') return buf.length >= 4 && buf[buf.length - 2] === 0xff && buf[buf.length - 1] === 0xd9;
  return true;
}

// Review 55 M4: an EXISTING file is waited for only when it is an image or another binary target (screencap, copy). A text log
// (python run.py > out.log) is read at once: the agent wants the partial output, not a delay of up to 120 s.
const BINARY_EXT = new Set(['.png', '.jpg', '.jpeg', '.gif', '.webp', '.bmp', '.ico', '.tif', '.tiff', '.mp4', '.mkv', '.mov', '.webm', '.avi',
  '.mp3', '.wav', '.ogg', '.zip', '.gz', '.tgz', '.7z', '.rar', '.tar', '.pdf', '.apk', '.exe', '.dll', '.so', '.bin', '.raw', '.dat', '.npy', '.npz',
  '.db', '.sqlite', '.onnx', '.pt', '.pyc']);
const TEXT_EXT = new Set(['.txt', '.log', '.md', '.json', '.jsonl', '.csv', '.tsv', '.yaml', '.yml', '.xml', '.html', '.htm', '.css', '.js', '.mjs',
  '.cjs', '.ts', '.tsx', '.py', '.sh', '.bat', '.ps1', '.ini', '.toml', '.cfg', '.conf', '.out', '.err', '.diff', '.patch', '.sql', '.lock']);
// Unknown extension: binary when the file is empty (a writer has just truncated it) or the first 8 KB hold a NUL byte; an unreadable
// file counts as text: read at once. Only the first 8 KB are read (review 64: a large file was read whole).
function isBinaryTarget(file, fsApi) {
  const ext = path.extname(file).toLowerCase();
  if (BINARY_EXT.has(ext)) return true;
  if (TEXT_EXT.has(ext)) return false;
  try {
    if (fsApi.statSync(file).size === 0) return true;
    if (typeof fsApi.openSync !== 'function') return fsApi.readFileSync(file).subarray(0, 8192).includes(0);
    const fd = fsApi.openSync(file, 'r');
    try {
      const head = Buffer.alloc(8192);
      return head.subarray(0, fsApi.readSync(fd, head, 0, 8192, 0)).includes(0);
    } finally { fsApi.closeSync(fd); }
  } catch (_) { return false; }
}

// In-flight shell calls, fed by tool_execution_start / tool_execution_end.
function createTracker(now = Date.now) {
  const calls = new Map();
  return {
    start(id, name, args) {
      if (!SHELL_TOOLS.has(name)) return;
      const a = args || {};
      calls.set(id, { id, command: String(a.command || ''), timeoutSec: Number(a.timeout) > 0 ? Number(a.timeout) : null, startedAt: now() });
    },
    end(id) { calls.delete(id); },
    inflight() { return [...calls.values()]; },
    has(id) { return calls.has(id); },
  };
}

const realSleep = (ms, signal) => new Promise((resolve) => {
  let onAbort = null;
  const t = setTimeout(() => { if (signal && onAbort) signal.removeEventListener('abort', onAbort); resolve(); }, ms);
  if (signal) {
    onAbort = () => { clearTimeout(t); resolve(); };
    signal.addEventListener('abort', onAbort, { once: true });
  }
});

/**
 * Decide and wait. Returns { waited: bool, ms, reason }. Never throws for ordinary conditions.
 * opts: { path, cwd, tracker, fsApi, sleep, now, signal, platform }
 */
async function waitForRead(opts) {
  const fsApi = opts.fsApi || fs;
  const sleep = opts.sleep || realSleep;
  const now = opts.now || Date.now;
  const platform = opts.platform || process.platform;
  const abs = resolveReadPath(opts.path, opts.cwd);
  const t0 = now();
  const stat = () => { try { return fsApi.statSync(abs); } catch (_) { return null; } };
  if (isUnknownPath(opts.path)) return { waited: false, ms: 0, reason: 'path not judged (~ or unicode space)' };
  const bashes = opts.tracker.inflight();
  if (bashes.length === 0) return { waited: false, ms: 0, reason: 'no bash in flight' };

  const exists = !!stat();
  if (exists && !isBinaryTarget(abs, fsApi)) return { waited: false, ms: 0, reason: 'existing text file is read at once' };
  // Strict: only a bash call whose command names this path (existing file: as a write target) is waited for.
  const watched = bashes.filter((b) => commandNames(b.command, abs, opts.cwd, platform, exists));
  if (watched.length === 0) return { waited: false, ms: 0, reason: exists ? 'file exists, no bash writes it' : 'no bash names the missing file' };
  // Longest allowed wait: the remaining time of the watched bash calls (their timeout), at most 120 s.
  let limit = MAX_WAIT_MS;
  if (watched.every((b) => b.timeoutSec)) {
    const remain = Math.max(...watched.map((b) => b.startedAt + b.timeoutSec * 1000 - t0));
    limit = Math.min(limit, Math.max(remain, 0));
  }
  const deadline = t0 + limit;
  const running = () => watched.some((b) => opts.tracker.has(b.id));

  let lastSize = -1;
  let stableSince = 0;
  while (true) {
    if (opts.signal && opts.signal.aborted) return { waited: now() > t0, ms: now() - t0, reason: 'aborted' };
    const st = stat();
    if (exists) {
      // Old content is on disk: only the end of the writer matters.
      if (!running()) return { waited: true, ms: now() - t0, reason: 'bash ended' };
    } else if (st && st.isFile()) {
      if (st.size !== lastSize) { lastSize = st.size; stableSince = now(); }
      else if (now() - stableSince >= STABLE_MS) {
        let ok = true;
        try { ok = isComplete(abs, fsApi.readFileSync(abs)); } catch (_) { ok = false; }
        if (ok) return { waited: true, ms: now() - t0, reason: 'file ready' };
      }
      // A file that was complete-looking is returned above; incomplete: keep waiting until bash ends.
      if (!running()) return { waited: true, ms: now() - t0, reason: 'bash ended' };
    } else if (!running()) {
      return { waited: true, ms: now() - t0, reason: 'bash ended, file missing' };
    }
    if (now() >= deadline) return { waited: true, ms: now() - t0, reason: 'timeout' };
    await sleep(POLL_MS, opts.signal);
  }
}

// The execute() of the replacement read tool. Any failure of the wait or of the notice falls back to the plain read.
function makeExecute(baseExecute, tracker, getLogic) {
  return async function execute(toolCallId, params, signal, onUpdate, ctx) {
    try {
      if (tracker) {
        const r = await getLogic().waitForRead({ path: params && params.path, cwd: (ctx && ctx.cwd) || process.cwd(), tracker, signal });
        if (r.waited && r.ms >= 200) {
          try { ctx.ui.notify('read waited ' + (r.ms / 1000).toFixed(1) + ' s for ' + path.basename(String(params.path)), 'info'); } catch (_) { /* ignore */ }
        }
      }
    } catch (_) { /* fall back to the normal read */ }
    return baseExecute(toolCallId, params, signal, onUpdate, ctx);
  };
}

module.exports = { isBinaryTarget, makeExecute, isUnknownPath, occurrences, isWriteTarget, VERSION, STABLE_MS, POLL_MS, MAX_WAIT_MS, norm, resolveReadPath, commandNames, isComplete, createTracker, waitForRead };
