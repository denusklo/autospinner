/*
Status: COMPLETE
Purpose: Tests of remote-data.js (work order 135, issue #86): only local data below phone/ goes over, a damaged or cut file never replaces a good one, nothing is deleted there and no path leaves
         phone/. A stand-in for ssh runs the command on this machine in a folder that plays the home folder there. Made-up files; no network, no phone.
Usage: node docs/shared-harness/test-remote-data.js
*/
'use strict';

const assert = require('assert');
const crypto = require('crypto');
const fs = require('fs');
const os = require('os');
const path = require('path');
const { spawnSync } = require('child_process');
const data = require('./remote-data.js');

const SCRATCH = fs.realpathSync(fs.mkdtempSync(path.join(os.tmpdir(), 'remote-data-')));
process.on('exit', () => { try { fs.rmSync(SCRATCH, { recursive: true, force: true, maxRetries: 5, retryDelay: 200 }); } catch (_) { /* the temp root of run-tests.js goes with the run */ } });
const NODE = process.execPath;
const tests = [];
const test = (name, fn) => tests.push([name, fn]);

function findBash() {   // Git's own bash (on a Windows PATH the first `bash` can be the one of WSL)
  if (process.platform !== 'win32') return 'bash';
  let dir = spawnSync('git', ['--exec-path'], { encoding: 'utf8' }).stdout.trim();
  for (; dir && path.dirname(dir) !== dir; dir = path.dirname(dir)) if (fs.existsSync(path.join(dir, 'bin', 'bash.exe'))) return path.join(dir, 'bin', 'bash.exe');
  return 'bash';
}
// `ssh [-o X]... HOST COMMAND`. SSH_CUT=N: the connection ends after N bytes of input (as when it breaks in the middle of a file).
const FAKE_SSH = path.join(SCRATCH, 'fake-ssh.js');
fs.writeFileSync(FAKE_SSH, `
const { spawn } = require('child_process');
const args = process.argv.slice(2);
while (args[0] === '-o') args.splice(0, 2);
if (args[0] !== 'second') { console.error('ssh: no such host'); process.exit(255); }
const child = spawn(${JSON.stringify(findBash())}, ['-c', args.slice(1).join(' ')], { cwd: process.env.SSH_HOME, stdio: ['pipe', 'inherit', 'inherit'] });
let left = Number(process.env.SSH_CUT || Infinity);
process.stdin.on('data', chunk => { child.stdin.write(chunk.subarray(0, left)); left -= chunk.length; if (left <= 0) { child.stdin.end(); process.stdin.destroy(); } });
process.stdin.on('end', () => child.stdin.end());
child.stdin.on('error', () => {});
child.on('close', code => process.exit(Number.isFinite(Number(process.env.SSH_CUT)) && process.env.SSH_CUT && left <= 0 ? 255 : code));
`);

const git = (dir, ...args) => { const r = spawnSync('git', ['-C', dir, '-c', 'user.name=t', '-c', 'user.email=t@t', '-c', 'core.autocrlf=false', ...args], { encoding: 'utf8' }); assert.strictEqual(r.status, 0, r.stderr); return r.stdout.trim(); };
const put = (root, name, text) => { const file = path.join(root, name); fs.mkdirSync(path.dirname(file), { recursive: true }); fs.writeFileSync(file, text); return file; };
let worlds = 0;
/** `here` with tracked files and local data, `there` a clone of the tracked files. */
function makeWorld() {
  const home = path.join(SCRATCH, `home${worlds}`);
  const here = path.join(SCRATCH, `here${worlds++}`);
  put(here, '.gitignore', '/phone/screenshots/\n__pycache__/\nphone/*.png\n');
  put(here, 'phone/tool.js', 'tracked\n');
  put(here, 'phone/datasets/labelled/labels.csv', 'tracked too\n');
  git(here, 'init', '-q', '-b', 'master');
  git(here, 'add', '-A');
  git(here, 'commit', '-q', '-m', 'base');
  fs.mkdirSync(path.join(home, 'code'), { recursive: true });
  const there = path.join(home, 'code', 'clone');
  git(home, 'clone', '-q', here, there);
  put(here, 'phone/screenshots/run 1/\u62db\u5f0f.raw', 'frame one');   // a space and Chinese characters
  put(here, 'phone/screenshots/run 1/empty.log', '');
  put(here, 'phone/screenshots/run2/big.bin', crypto.randomBytes(300000));
  put(here, 'phone/datasets/review/answers.jsonl', '{}\n');
  put(here, 'phone/picture.png', 'png');
  put(here, 'phone/tools/__pycache__/x.pyc', 'never sent');
  const when = new Date('2026-12-09T10:00:00Z');
  fs.utimesSync(path.join(here, 'phone/screenshots/run2/big.bin'), when, when);
  const settings = put(SCRATCH, `settings${worlds}.json`, JSON.stringify({ host: 'second', repo: 'code/clone', ssh: [NODE, FAKE_SSH] }));
  const call = async (args, env = {}) => {
    const said = [];
    const saved = [console.log, console.error, process.env.SSH_HOME, process.env.SSH_CUT];
    Object.assign(process.env, { SSH_HOME: home, SSH_CUT: '', ...env });
    console.log = console.error = text => { said.push(String(text)); };
    try { return { code: await data.main([...args, '--config', settings], here), out: () => said.join('\n') }; }
    catch (error) { return { code: 2, out: () => error.message }; }
    finally { [console.log, console.error] = saved; for (const [n, name] of ['SSH_HOME', 'SSH_CUT'].entries()) { if (saved[n + 2] === undefined) delete process.env[name]; else process.env[name] = saved[n + 2]; } }
  };
  return { here, there, call };
}
const FIVE = ['datasets/review/answers.jsonl', 'picture.png', 'screenshots/run 1/empty.log', 'screenshots/run 1/\u62db\u5f0f.raw', 'screenshots/run2/big.bin'];

test('check names what is missing by folder and sends nothing; send brings exactly the local data, with content and time; the next check finds nothing', async () => {
  const w = makeWorld();
  const before = await w.call(['check']);
  assert.strictEqual(before.code, 1);
  assert.match(before.out(), /^ {2}screenshots\/run 1: 2 file\(s\)/m);
  assert.match(before.out(), /^REMOTE_DATA 5 files here, 5 missing there or with another size \(0\.3 MB\), 0 only there$/m);
  assert.ok(!fs.existsSync(path.join(w.there, 'phone/screenshots')), 'check sends nothing');
  const sent = await w.call(['send']);
  assert.strictEqual(sent.code, 0, sent.out());
  assert.match(sent.out(), /^REMOTE_DATA sent 5 file\(s\); still missing or different: 0$/m);
  for (const name of FIVE) assert.ok(fs.readFileSync(path.join(w.there, 'phone', name)).equals(fs.readFileSync(path.join(w.here, 'phone', name))), name);
  assert.strictEqual(fs.statSync(path.join(w.there, 'phone/screenshots/run2/big.bin')).mtimeMs, Date.parse('2026-12-09T10:00:00Z'), 'the time of the last change goes along');
  assert.ok(!fs.existsSync(path.join(w.there, 'phone/tools')), 'no __pycache__');
  assert.strictEqual((await w.call(['check'])).code, 0);
  assert.strictEqual((await w.call(['verify', '10'])).code, 0);
});

test('verify finds another content with the same size; a file that only the second machine has is counted, never deleted', async () => {
  const w = makeWorld();
  await w.call(['send']);
  fs.writeFileSync(path.join(w.there, 'phone/screenshots/run 1/\u62db\u5f0f.raw'), 'frame 0ne');
  put(w.there, 'phone/screenshots/own/there.txt', 'x');
  const check = await w.call(['check']);
  assert.deepStrictEqual([check.code, /, 1 only there$/m.test(check.out())], [0, true], check.out());
  const verify = await w.call(['verify', '10']);
  assert.strictEqual(verify.code, 1);
  assert.match(verify.out(), /^DIFFERENT phone\/screenshots\/run 1\/\u62db\u5f0f\.raw$/m);
  fs.writeFileSync(path.join(w.here, 'phone/screenshots/run 1/\u62db\u5f0f.raw'), 'frame one, longer');
  assert.strictEqual((await w.call(['send'])).code, 0);
  assert.strictEqual(fs.readFileSync(path.join(w.there, 'phone/screenshots/run 1/\u62db\u5f0f.raw'), 'utf8'), 'frame one, longer');
  assert.ok(fs.existsSync(path.join(w.there, 'phone/screenshots/own/there.txt')));
});

test('a connection that breaks in the middle of a file leaves the old file whole and no half file; the next call sends the rest', async () => {
  const w = makeWorld();
  put(w.there, 'phone/screenshots/run2/big.bin', 'the old content');
  const cut = await w.call(['send'], { SSH_CUT: '100000' });
  assert.strictEqual(cut.code, 2, cut.out());
  const wait = Date.now() + 20000;   // the receiver there ends a moment after the connection
  const half = () => fs.readdirSync(path.join(w.there, 'phone/screenshots/run2')).filter(name => name !== 'big.bin');
  while (half().length && Date.now() < wait) await new Promise(resolve => setTimeout(resolve, 100));
  assert.deepStrictEqual(half(), []);
  assert.strictEqual(fs.readFileSync(path.join(w.there, 'phone/screenshots/run2/big.bin'), 'utf8'), 'the old content');
  assert.strictEqual((await w.call(['send'])).code, 0);
  assert.strictEqual(fs.statSync(path.join(w.there, 'phone/screenshots/run2/big.bin')).size, 300000);
});

test('the limit is checked before the first byte; wrong use and an unknown host are refused', async () => {
  const w = makeWorld();
  const small = await w.call(['send', '--limit-gb', '0.0001']);
  assert.deepStrictEqual([small.code, /more than the limit of 0\.0001 GB/.test(small.out())], [2, true], small.out());
  assert.ok(!fs.existsSync(path.join(w.there, 'phone/screenshots')));
  for (const args of [[], ['push'], ['check', '5'], ['verify', 'all'], ['send', '--limit-gb', '0']]) assert.strictEqual((await w.call(args)).code, 2, args.join(' '));
});

const RECEIVER = `const tokenFile = ${data.tokenFile.toString()};\nconst run = ${data.receiver.toString()};\nrun();`;   // the program text as it goes to the second machine
test('the receiver writes below phone/ only: no path out of it, no tracked file, no way through a link, no damaged file', () => {
  const w = makeWorld();
  const outside = put(SCRATCH, 'outside/keep.txt', 'keep');
  fs.mkdirSync(path.join(w.there, 'phone/screenshots'), { recursive: true });
  fs.symlinkSync(path.dirname(outside), path.join(w.there, 'phone/screenshots/link'), 'junction');
  const frame = (name, text, over = {}) => Buffer.concat([Buffer.from(`${JSON.stringify({ name, size: Buffer.byteLength(text), mtime: 1e12, sha256: crypto.createHash('sha256').update(text).digest('hex'), ...over })}\n`), Buffer.from(text)]);
  const bad = ['../evil.txt', '/evil.txt', 'screenshots/../../evil.txt', 'screenshots\\..\\evil.txt', '', 'screenshots//a', 'tool.js', 'datasets/labelled/labels.csv', 'screenshots/link/keep.txt'];
  const input = Buffer.concat([...bad.map(name => frame(name, 'evil')), frame('screenshots/damaged.txt', 'text', { sha256: '0'.repeat(64) }), frame('screenshots/good.txt', 'good')]);
  const done = spawnSync(NODE, ['-e', RECEIVER], { cwd: w.there, input, encoding: 'utf8' });
  assert.strictEqual(done.status, 0, done.stderr);
  assert.deepStrictEqual(JSON.parse(done.stdout), { files: 1, bad: [...bad, 'screenshots/damaged.txt'] });
  assert.strictEqual(fs.readFileSync(outside, 'utf8'), 'keep');
  assert.strictEqual(git(w.there, 'status', '--porcelain'), '', 'no tracked file changed');
  assert.deepStrictEqual(fs.readdirSync(path.join(w.there, 'phone/screenshots')).sort(), ['good.txt', 'link']);
  assert.ok(!fs.existsSync(path.join(w.there, 'evil.txt')) && !fs.existsSync(path.join(path.dirname(w.there), 'evil.txt')));
});

test('the sample holds the largest files and spreads over the whole list', () => {
  const list = Array.from({ length: 100 }, (_, n) => [`f${n}`, n]);
  const names = data.sample(list, 30);
  assert.strictEqual(new Set(names).size, 30);
  for (let n = 85; n < 100; n++) assert.ok(names.includes(`f${n}`));
  assert.ok(names.includes('f0') && names.some(name => Number(name.slice(1)) > 40 && Number(name.slice(1)) < 85));
  assert.deepStrictEqual(data.sample(list.slice(0, 3), 300).sort(), ['f0', 'f1', 'f2']);
});

// ---- work order 156 (issue #133): the token of the bridge stays on the PC --------------------------------------------------------------------
test('work order 156: the token files of the bridge are never listed, never sent and never written there: by name (token.txt, token-digits.txt) and by content (what --token-file names)', async () => {
  const w = makeWorld();
  const token = 'Made_up-0123456789abcdefXYZ';   // 27 characters of the token alphabet, made up for this test
  const tokens = ['screenshots/bridge/token.txt', 'screenshots/bridge/token-digits.txt', 'screenshots/bridge/Token.bak', 'screenshots/elsewhere/the-service.cfg'];
  put(w.here, `phone/${tokens[0]}`, `${token}\n`);
  put(w.here, `phone/${tokens[1]}`, `${'1'.repeat(40)}\n`);
  put(w.here, `phone/${tokens[2]}`, 'by its name, with any content');
  put(w.here, `phone/${tokens[3]}`, `${token}\r\n`);   // by its content: --token-file with another name
  const plain = ['screenshots/run2/words.txt', 'screenshots/run2/short.txt', 'screenshots/run2/07-token.png', 'screenshots/run2/long.txt'];
  put(w.here, `phone/${plain[0]}`, 'two words or more of a text are no token');   // 24 to 130 bytes, but not one word
  put(w.here, `phone/${plain[1]}`, 'abc123');   // one word, under 24 characters
  put(w.here, `phone/${plain[2]}`, 'a picture: its name does not START with the word');
  put(w.here, `phone/${plain[3]}`, 'a'.repeat(131));   // one word, longer than a token with its line end
  assert.deepStrictEqual([...tokens.map(name => data.tokenFile(name, 0)), ...plain.map(name => data.tokenFile(name, 0))], [true, true, true, false, false, false, false, false], 'by the name alone');
  const check = await w.call(['check']);
  assert.match(check.out(), /^REMOTE_DATA LEFT OUT 4 token file\(s\) of the bridge here \(by name or by content\), never sent: phone\/screenshots\/bridge\/Token\.bak, phone\/screenshots\/bridge\/token-digits\.txt, phone\/screenshots\/bridge\/token\.txt, phone\/screenshots\/elsewhere\/the-service\.cfg$/m, 'issue #140, L6: a file that will be missing there has its name here');
  assert.match(check.out(), /^REMOTE_DATA 9 files here, 9 missing there or with another size /m);
  assert.ok(!/TOKEN FILES THERE/.test(check.out()) && !check.out().includes(token), 'the names only');
  const sent = await w.call(['send']);
  assert.match(sent.out(), /^REMOTE_DATA sent 9 file\(s\); still missing or different: 0$/m);
  for (const name of tokens) assert.ok(!fs.existsSync(path.join(w.there, 'phone', name)), name);
  assert.ok(!fs.existsSync(path.join(w.there, 'phone/screenshots/bridge')) && !fs.existsSync(path.join(w.there, 'phone/screenshots/elsewhere')), 'not even their folders');
  for (const name of plain) assert.ok(fs.existsSync(path.join(w.there, 'phone', name)), name);
  const all = dir => fs.readdirSync(dir, { withFileTypes: true }).flatMap(e => (e.isDirectory() ? all(path.join(dir, e.name)) : [path.join(dir, e.name)]));
  assert.deepStrictEqual(all(path.join(w.there, 'phone')).filter(file => fs.readFileSync(file, 'latin1').includes(token)), [], 'no file there holds the token');
  assert.strictEqual((await w.call(['verify', '50'])).code, 0, 'verify asks for no token file');
  // a token file that is there already (a send before this rule): named, not deleted, and not counted as "only there"
  put(w.there, `phone/${tokens[0]}`, `${token}\n`);
  const again = await w.call(['check']);
  assert.strictEqual(again.code, 0, again.out());
  assert.match(again.out(), /^REMOTE_DATA TOKEN FILES THERE: 1 \(from a send before work order 156; this tool deletes nothing: remove them there by hand\): phone\/screenshots\/bridge\/token\.txt$/m);
  assert.match(again.out(), /, 0 missing there or with another size \(0\.0 MB\), 0 only there$/m);
  assert.ok(fs.existsSync(path.join(w.there, 'phone', tokens[0])));
  // a small file that cannot be read counts as a token file (a folder where the file is expected)
  assert.strictEqual(data.tokenFile('screenshots/run2/unreadable.cfg', 40, path.join(w.here, 'phone/screenshots/run2')), true);
});

test('work order 156: the receiver there keeps no token file of a sender without this rule: by its name not even a temporary file, by its content no file', () => {
  const w = makeWorld();
  const token = 'Made_up-0123456789abcdefXYZ';
  const frame = (name, text) => Buffer.concat([Buffer.from(`${JSON.stringify({ name, size: Buffer.byteLength(text), mtime: 1e12, sha256: crypto.createHash('sha256').update(text).digest('hex') })}\n`), Buffer.from(text)]);
  const input = Buffer.concat([frame('screenshots/bridge/token.txt', `${token}\n`), frame('screenshots/bridge/token-digits.txt', 'x'), frame('screenshots/other/service.cfg', `${token}\n`), frame('screenshots/other/good.txt', 'good')]);
  const done = spawnSync(NODE, ['-e', RECEIVER], { cwd: w.there, input, encoding: 'utf8' });
  assert.strictEqual(done.status, 0, done.stderr);
  assert.deepStrictEqual(JSON.parse(done.stdout), { files: 1, bad: ['screenshots/bridge/token.txt', 'screenshots/bridge/token-digits.txt', 'screenshots/other/service.cfg'] });
  assert.deepStrictEqual([fs.existsSync(path.join(w.there, 'phone/screenshots/bridge')), fs.readdirSync(path.join(w.there, 'phone/screenshots/other'))], [false, ['good.txt']]);
});

(async () => {
  let failed = 0;
  for (const [name, fn] of tests) {
    try { await fn(); console.log(`ok   ${name}`); } catch (error) { failed++; console.log(`FAIL ${name}\n${error.stack}`); }
  }
  console.log(failed ? `${failed} of ${tests.length} failed` : `all ${tests.length} tests passed`);
  process.exit(failed ? 1 : 0);
})();
