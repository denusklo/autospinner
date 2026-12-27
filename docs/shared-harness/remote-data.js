/*
Status: COMPLETE (a proposal of work order 135, issue #86: nobody has to use it; the commander decides)
Purpose: Keep the copy of the local test data on the second machine up to date. The recordings (phone/screenshots, phone/datasets, the pictures in phone/) are not in git and hold account
         data: they go from the PC straight to the clone on the second machine of the same user over ssh, and nowhere else.
Usage: node docs/shared-harness/remote-data.js check  [--config FILE]                    what is missing or has another size there, by folder. Sends nothing
       node docs/shared-harness/remote-data.js send   [--config FILE] [--limit-gb N]     sends those files (default limit 5 GB: more is refused before the first byte)
       node docs/shared-harness/remote-data.js verify [N] [--config FILE]                SHA-256 of N files on both machines (default 300: the 15 largest, the rest spread over the list)
Data: every file below phone/ of the MAIN folder that git does not track, without __pycache__. The names are compared in Unicode form C and by size. The time of the last change goes along
  (a tool of the skill finds the capture that is nearest in time).
  NOT the token of the bridge (work order 156, issue #133): a token file is never sent and never written there. A token file is (tokenFile below):
    by its name   a file whose name starts with `token` (bridge/server.py writes phone/screenshots/bridge/token.txt; token-digits.txt is beside it);
    by its content   a file of 24 to 130 bytes that holds one word of the token alphabet and nothing else (the rule of read_token in bridge/server.py: 24 to 128 letters, digits,
                  - or _): what --token-file names, under any name. A small file that cannot be read counts as a token file.
  `check` and `send` name the files that were left out here (a file with a hash or an ID as its only word looks like a token: a test there looks for it in vain), and the token files that
  are on the second machine already (from a send before this rule): the tool does not delete them.
Settings: the same local file as remote-run.js (host, repo, path). No address, host name or user name is in this file.
It only reads on the PC. There it writes only below <repo>/phone: a new file under a temporary name, renamed when its SHA-256 is right. It never deletes a file (files that exist only there are
counted in `check`), never touches a file that git tracks there and never follows a link.
Exit codes: 0 nothing is missing / all sent / all equal; 1 something is missing or different; 2 refused or no connection.
Tests: test-remote-data.js (a stand-in for ssh, no network).
*/
'use strict';

const crypto = require('crypto');
const fs = require('fs');
const path = require('path');
const { spawn, spawnSync } = require('child_process');
const { readSettings, settingsFile, sshCall, nodeThere, Refused } = require('./remote-run.js');

// ---- programs that run on BOTH machines: self-contained functions, sent as text to the node there (tokenFile goes with each of them) ----------
/** true: `name` (a path below phone/) holds the token of the bridge, by its name or by its content (the header says how). `size`: its bytes. `file`: where its content is. */
function tokenFile(name, size, file) {
  if (/(^|\/)token[^/]*$/i.test(name)) return true;
  if (!(size >= 24 && size <= 130)) return false;
  try { return /^[A-Za-z0-9_-]{24,128}$/.test(require('fs').readFileSync(file || 'phone/' + name, 'latin1').trim()); } catch (_) { return true; }
}

/** [[path below phone/, size]] of the local data of the repository in the working folder, without the token files. tokens true: only the token files. */
function listing(tokens) {
  const cp = require('child_process');
  const fs = require('fs');
  const done = cp.spawnSync('git', ['ls-files', '-z', '--others', '--', 'phone'], { encoding: 'utf8', maxBuffer: 1 << 28 });
  if (done.status !== 0) throw new Error('git ls-files failed: ' + done.stderr);
  const out = [];
  for (const name of done.stdout.split('\0')) {
    if (!name || name.includes('__pycache__/')) continue;
    let info;
    try { info = fs.lstatSync(name); } catch (_) { continue; }
    if (info.isFile() && tokenFile(name.slice(6), info.size) === Boolean(tokens)) out.push([name.slice(6).normalize('NFC'), info.size]);
  }
  return out;
}

/** SHA-256 of the files (paths below phone/) named in `names`: [[path, hash or '']]. */
function hashes(names) {
  const fs = require('fs');
  const crypto = require('crypto');
  return names.map(name => {
    try {
      const hash = crypto.createHash('sha256');
      const fd = fs.openSync('phone/' + name, 'r');
      const part = Buffer.allocUnsafe(1 << 22);
      for (let n; (n = fs.readSync(fd, part, 0, part.length, null)) > 0;) hash.update(part.subarray(0, n));
      fs.closeSync(fd);
      return [name, hash.digest('hex')];
    } catch (_) { return [name, '']; }
  });
}

/** The receiver: frames on stdin, each a line of JSON {name, size, mtime, sha256} and `size` bytes. Prints {files, bad: [name]} at the end. */
function receiver() {
  const fs = require('fs');
  const path = require('path');
  const crypto = require('crypto');
  const cp = require('child_process');
  const tracked = new Set(cp.spawnSync('git', ['ls-files', '-z', '--', 'phone'], { encoding: 'utf8', maxBuffer: 1 << 28 }).stdout.split('\0').map(name => name.normalize('NFC')));
  const safe = name => typeof name === 'string' && name && !path.isAbsolute(name) && !name.includes('\\') && !name.split('/').some(p => p === '..' || p === '.' || p === '') && !tracked.has('phone/' + name);
  const link = file => { for (let p = file; p !== '.' && p !== 'phone'; p = path.posix.dirname(p)) { try { if (fs.lstatSync(p).isSymbolicLink()) return true; } catch (_) { /* not there yet */ } } return false; };
  let rest = Buffer.alloc(0);
  let now = null;
  let files = 0;
  const bad = [];
  const close = () => {
    if (now.fd !== null) {
      fs.closeSync(now.fd);
      if (tokenFile(now.head.name, now.head.size, now.temp)) { fs.unlinkSync(now.temp); bad.push(now.head.name); }   // a sender from before work order 156: the token is not kept
      else if (now.hash.digest('hex') === now.head.sha256) { fs.utimesSync(now.temp, now.head.mtime / 1000, now.head.mtime / 1000); fs.renameSync(now.temp, now.file); files++; }
      else { fs.unlinkSync(now.temp); bad.push(now.head.name); }
    }
    now = null;
  };
  process.stdin.on('data', chunk => {
    rest = rest.length ? Buffer.concat([rest, chunk]) : chunk;
    for (;;) {
      if (!now) {
        const at = rest.indexOf(10);
        if (at < 0) return;
        const head = JSON.parse(rest.subarray(0, at).toString('utf8'));
        rest = rest.subarray(at + 1);
        now = { head, left: head.size, hash: crypto.createHash('sha256'), fd: null };
        now.file = 'phone/' + head.name;
        if (!safe(head.name) || link(now.file) || tokenFile(head.name, 0)) bad.push(String(head.name));   // a token file by its name: not even a temporary file
        else {
          fs.mkdirSync(path.posix.dirname(now.file), { recursive: true });
          now.temp = now.file + '.remote-data-' + process.pid;
          now.fd = fs.openSync(now.temp, 'w');
        }
      }
      const part = rest.subarray(0, now.left);
      if (now.fd !== null && part.length) { fs.writeSync(now.fd, part); now.hash.update(part); }
      now.left -= part.length;
      rest = rest.subarray(part.length);
      if (now.left) return;
      close();
    }
  });
  process.stdin.on('end', () => {
    if (now) { if (now.fd !== null) { fs.closeSync(now.fd); fs.unlinkSync(now.temp); } bad.push(now.head.name); }   // cut in the middle of a file
    console.log(JSON.stringify({ files, bad }));
  });
}

// ---- here ------------------------------------------------------------------------------------------------------------------------
const program = (fn, call) => `const tokenFile = ${tokenFile.toString()};\nconst run = ${fn.toString()};\n${call}`;

function ask(settings, text, input = '') {
  const [ssh, args] = sshCall(settings, nodeThere(settings, text));
  const done = spawnSync(ssh, args, { input, encoding: 'utf8', maxBuffer: 1 << 28, windowsHide: true });
  const last = String(done.stdout).trimEnd().split('\n').pop();
  try { if (done.status === 0) return JSON.parse(last); } catch (_) { /* told below */ }
  throw new Refused(`no answer of the second machine (exit ${done.status}): ${String(done.stderr).trim().split(/\r?\n/).pop()}`);
}

/** The files that are missing there or have another size: [[name, size]], and the number of files that only the other side has. */
function difference(here, there) {
  const sizes = new Map(there);
  const names = new Set(here.map(([name]) => name));
  return { todo: here.filter(([name, size]) => sizes.get(name) !== size), only: there.filter(([name]) => !names.has(name)).length };
}

function byFolder(todo) {
  const folders = new Map();
  for (const [name, size] of todo) {
    const parts = name.split('/');
    const key = parts.length > 2 ? parts.slice(0, 2).join('/') : parts.length > 1 ? parts[0] : '(phone)';
    const at = folders.get(key) || [0, 0];
    folders.set(key, [at[0] + 1, at[1] + size]);
  }
  return [...folders].sort((a, b) => b[1][0] - a[1][0] || a[0].localeCompare(b[0]));
}

const mb = bytes => `${(bytes / 1048576).toFixed(1)} MB`;

/** Sends the files one after the other through one connection. Resolves with the answer of the receiver, or null. */
function sendFiles(settings, folder, todo) {
  return new Promise(resolve => {
    const [ssh, args] = sshCall(settings, nodeThere(settings, program(receiver, 'run();')));
    const child = spawn(ssh, args, { stdio: ['pipe', 'pipe', 'inherit'], windowsHide: true });
    let answer = '';
    child.stdout.on('data', chunk => { answer += chunk; });
    child.on('error', () => resolve(null));
    child.on('close', code => { try { resolve(code === 0 ? JSON.parse(answer.trim().split('\n').pop()) : null); } catch (_) { resolve(null); } });
    child.stdin.on('error', () => { /* `close` tells */ });
    const closed = new Promise(done => child.once('close', done));
    const write = data => (child.stdin.write(data) ? null : Promise.race([new Promise(done => child.stdin.once('drain', done)), closed]));
    (async () => {
      for (const [name] of todo) {
        if (child.exitCode !== null) return;
        let data;
        let info;
        try { data = fs.readFileSync(path.join(folder, name)); info = fs.statSync(path.join(folder, name)); } catch (_) { continue; }   // gone since the listing
        await write(`${JSON.stringify({ name, size: data.length, mtime: info.mtimeMs, sha256: crypto.createHash('sha256').update(data).digest('hex') })}\n`);
        if (data.length) await write(data);
      }
      child.stdin.end();
    })();
  });
}

const named = (list, max = 10) => list.slice(0, max).map(([name]) => `phone/${name}`).join(', ') + (list.length > max ? ` and ${list.length - max} more` : '');

function sample(list, wanted) {
  const picked = new Map([...list].sort((a, b) => b[1] - a[1]).slice(0, Math.min(15, wanted)));
  const step = Math.max(1, Math.floor(list.length / Math.max(1, wanted - picked.size)));
  for (let i = 0; i < list.length && picked.size < wanted; i += step) picked.set(...list[i]);
  return [...picked.keys()];
}

async function main(argv, folder) {
  const args = [...argv];
  const take = name => { const i = args.indexOf(name); if (i < 0) return null; const [, value] = args.splice(i, 2); if (!value) throw new Refused(`${name} needs a value`); return value; };
  const settings = readSettings(settingsFile(take('--config')));
  const limit = Number(take('--limit-gb') || 5);
  const [what, count, ...more] = args;
  if (!['check', 'send', 'verify'].includes(what) || more.length || (count !== undefined && (what !== 'verify' || !/^[1-9]\d*$/.test(count))) || !(limit > 0)) throw new Refused('usage: remote-data.js check | send [--limit-gb N] | verify [N]   [--config FILE]');
  const root = folder || path.dirname(spawnSync('git', ['-C', __dirname, 'rev-parse', '--path-format=absolute', '--git-common-dir'], { encoding: 'utf8' }).stdout.trim());
  const back = process.cwd();
  process.chdir(root);   // listing() and hashes() read the repository of the working folder, here and there
  try {
    const here = listing();
    if (what === 'verify') {
      const names = sample(here, Number(count || 300));
      const there = new Map(ask(settings, program(hashes, 'let s = ""; process.stdin.on("data", c => { s += c; }); process.stdin.on("end", () => console.log(JSON.stringify(run(JSON.parse(s)))));'), JSON.stringify(names)));
      const bad = hashes(names).filter(([name, hash]) => !hash || there.get(name) !== hash).map(([name]) => name);
      for (const name of bad.slice(0, 20)) console.log(`DIFFERENT phone/${name}`);
      console.log(`REMOTE_DATA ${bad.length ? 'DIFFERENT' : 'EQUAL'}: SHA-256 of ${names.length} of ${here.length} files, ${bad.length} different or missing there`);
      return bad.length ? 1 : 0;
    }
    const [leftOut, thereAlready] = [listing(true), ask(settings, program(listing, 'console.log(JSON.stringify(run(true)));'))];
    console.log(`REMOTE_DATA LEFT OUT ${leftOut.length} token file(s) of the bridge here (by name or by content), never sent${leftOut.length ? `: ${named(leftOut)}` : ''}`);
    if (thereAlready.length) console.log(`REMOTE_DATA TOKEN FILES THERE: ${thereAlready.length} (from a send before work order 156; this tool deletes nothing: remove them there by hand): ${named(thereAlready)}`);
    let { todo, only } = difference(here, ask(settings, program(listing, 'console.log(JSON.stringify(run()));')));
    const bytes = todo.reduce((sum, [, size]) => sum + size, 0);
    for (const [name, [n, size]] of byFolder(todo).slice(0, 40)) console.log(`  ${name}: ${n} file(s), ${mb(size)}`);
    console.log(`REMOTE_DATA ${here.length} files here, ${todo.length} missing there or with another size (${mb(bytes)}), ${only} only there`);
    if (what === 'check' || !todo.length) return todo.length ? 1 : 0;
    if (bytes > limit * 1073741824) throw new Refused(`${(bytes / 1073741824).toFixed(1)} GB is more than the limit of ${limit} GB (--limit-gb)`);
    const answer = await sendFiles(settings, path.join(root, 'phone'), todo);
    if (!answer) throw new Refused('the connection ended before all files were there; run `send` again (it sends what is missing)');
    for (const name of answer.bad.slice(0, 20)) console.log(`REFUSED OR DAMAGED phone/${name}`);
    ({ todo } = difference(listing(), ask(settings, program(listing, 'console.log(JSON.stringify(run()));'))));
    console.log(`REMOTE_DATA sent ${answer.files} file(s); still missing or different: ${todo.length}`);
    return answer.bad.length || todo.length ? 1 : 0;
  } finally { process.chdir(back); }
}

if (require.main === module) {
  main(process.argv.slice(2)).then(code => { process.exitCode = code; }, error => {
    if (!(error instanceof Refused)) { console.error(error); process.exitCode = 2; return; }
    console.error(`REMOTE_DATA REFUSED ${error.message}`);
    process.exitCode = 2;
  });
}
module.exports = { main, difference, byFolder, sample, listing, hashes, receiver, tokenFile };
