/*
Status: COMPLETE
Purpose: Run the Android tests of ONE commit on the second machine (the Mac mini) and bring the result of every test back (work order 146, issue #124). No Gradle runs on this PC.
         The result is an EARLY check for work in android/. The merge check stays `harness-check.js --android` on the PC (docs/shared-harness/SECOND-MACHINE-ANDROID.md, section 1).
Usage: node docs/shared-harness/remote-android.js [COMMIT] [--build] [--wait MIN] [--limit MIN] [--config FILE]
  COMMIT    default HEAD. Only what is committed runs: a NOTE counts the uncommitted files of this folder.
  --build   also the debug APK, as `harness-check.js --android` does. The APK is not sent back: another debug key signs it there, so it is never for the phone.
  --wait    minutes to wait while another call runs there (default 10). --limit: minutes for the whole call (default 20; a run takes about 1).
It starts itself as a watched job (watch-job.js), so the watchdog tells the commander when it ended. The job is `remote-android-NAME`: NAME comes from COMMIT, or from the branch here
(wo/wo137 gives wo137). --direct leaves the job out.
Local settings (this machine only, never tracked): JSON in <git common dir>/info/remote-run.json, or --config FILE, or env REMOTE_RUN_CONFIG: {"host": "SSH_ALIAS"}
  host      an entry of the ssh configuration of the user. An address, a host name or a user name belongs in this file only.
  android   optional: the folder with the tools there, counted from the home folder (default .autospinner-android). Other keys belong to other programs.
What happens:
  1. This side reads the names of the planned tests from git: each @Test in the test sources (src/test...) of the modules in android/.
  2. `git push` of the commit over ssh into the bare repository there, to refs/remote-android/NAME. Nothing goes to GitHub.
  3. The agent (the text between <agent> and </agent> below) goes with the call and runs there. It makes a NEW worktree for this run, so no result of another run can be in it. It starts
     the Gradle wrapper of the commit with the options and tasks of `harness-check.js --android`, sends the result files of Gradle back and removes the worktree. A tree with a change stays.
  4. This side judges. PASS needs ALL of these: exit 0 of Gradle; the tree there at the asked commit and without a change after the run; one result of this run for each planned
     test, and no other result; no failed test; no skipped test outside of SKIPPED_ON_THE_PC_TOO; the JDK version of android/README.md; no settings of its own in the Gradle folder there;
     with --build also the APK.
A lost connection is INCOMPLETE, never a pass. A sign of life goes to the agent every 10 s. When its input ends or stays silent for 60 s, the agent ends its own Gradle processes (by
process ID, from the parent IDs), removes the worktree and gives the lock back.
Exit codes: 0 PASS; 1 FAIL: a test failed, or Gradle failed in a task that is no test task (a compile error); 2 refused here (wrong use, no settings, no such commit, a test that cannot
  be counted); 3 INCOMPLETE: no complete result (connection, limit, busy, fewer tests than planned, a changed tree, something that is missing there). The last line says which.
NOT seen: a change of the tree that is taken back before the end of the run; a test that needs Windows (line ends, paths, times): only the merge check on the PC sees it.
Tests: test-remote-android.js (a stand-in for ssh and for Gradle, no network).
*/
'use strict';

// <agent> The program that runs on the second machine. It goes there as text with each call, so it uses nothing from outside of these two marks.
const crypto = require('crypto');
const fs = require('fs');
const os = require('os');
const path = require('path');
const zlib = require('zlib');
const { spawn, spawnSync } = require('child_process');
const MARK = '@@REMOTE-ANDROID';

const pause = ms => new Promise(resolve => setTimeout(resolve, ms));
/** The options and tasks of the wrapper: the same as in harness-check.js --android (a test compares them). */
const gradleArgs = build => ['-p', 'android', '--offline', '--no-daemon', '--console=plain', 'testDebugUnitTest', ...(build ? ['assembleDebug'] : [])];

/** Each process as {pid, ppid, start, command}, or null when `ps` gives no answer. `start` tells a process from a later one with the same number. */
function processTable() {
  const done = spawnSync('sh', ['-c', 'ps -A -o pid= -o ppid= -o lstart= -o command='], { encoding: 'utf8', maxBuffer: 1 << 26, env: { ...process.env, LC_ALL: 'C' } });
  if (done.status !== 0) return null;
  return done.stdout.split('\n').map(line => /^\s*(\d+)\s+(\d+)\s+(\w+\s+\w+\s+\d+\s+[\d:]+\s+\d+)\s+(.*)$/.exec(line)).filter(Boolean)
    .map(m => ({ pid: Number(m[1]), ppid: Number(m[2]), start: m[3], command: m[4] }));
}

/** The process `pid` of the table with its children, their children and so on. */
function familyOf(pid, table) {
  const family = table.filter(p => p.pid === pid);
  for (const p of family) family.push(...table.filter(c => c.ppid === p.pid && !family.includes(c)));   // the loop also visits what it adds
  return family;
}

/** End our own child and its descendants by process ID. Gradle starts the build in a session of its own, so a signal to a process group would not reach it. */
async function endFamily(child) {
  const family = familyOf(child.pid, processTable() || []);   // read before the first signal: a process whose parent ended has another parent ID
  const alive = () => { const now = processTable() || []; return family.filter(p => now.some(q => q.pid === p.pid && q.start === p.start)); };
  const send = (list, signal) => { for (const p of list) try { process.kill(p.pid, signal); } catch (_) { /* it has ended */ } };
  send(family, 'SIGTERM');
  child.kill('SIGTERM');   // also when `ps` gave no table
  for (let n = 0; n < 40 && alive().length; n++) await pause(500);
  send(alive(), 'SIGKILL');
}

/** One Android run at a time there. '' when the lock is ours, else who has it. This saves load only: the result does not depend on it, because each run has its own worktree. */
function takeLock(file) {
  for (let n = 0; n < 3; n++) {
    try { fs.writeFileSync(file, String(process.pid), { flag: 'wx' }); return ''; } catch (error) { if (error.code !== 'EEXIST') throw error; }
    let pid = 0;
    try { pid = Number(fs.readFileSync(file, 'utf8')); process.kill(pid || process.pid, 0); return `process ${pid || '(it starts now)'} holds the lock`; } catch (error) {
      if (error.code === 'EPERM') return `process ${pid} holds the lock`;
      if (error.code === 'ESRCH') try { fs.unlinkSync(file); } catch (_) { /* another call was faster */ }
    }
  }
  return 'another call takes the lock';
}

async function agent(a) {
  const say = (kind, data) => new Promise(resolve => process.stdout.write(`${MARK} ${a.nonce} ${kind} ${JSON.stringify(data)}\n`, resolve));
  const refuse = async why => { await say('refused', { why }); return 1; };
  const git = (folder, ...args) => spawnSync('git', ['-C', folder, ...args], { encoding: 'utf8', maxBuffer: 1 << 26 });
  const [repo, run, lock] = [path.resolve('repo.git'), path.resolve('runs', a.nonce), path.resolve('lock')];
  const short = text => text.split(`${run}/`).join('').split(os.homedir()).join('~');   // the paths of the repository, and no user name
  const load = () => {
    const table = processTable();
    const tiers = table ? table.filter(p => /(^|[\\/\s])node(\.exe)?\s(.*[\\/\s])?(run-tests|py-report-ab)\.js(\s|$)/.test(p.command)).length : 'an unknown number of';
    return `load ${os.loadavg()[0].toFixed(1)} on ${os.cpus().length} CPUs, ${tiers} test tier(s) beside it`;
  };
  const changes = () => { const status = git(run, 'status', '--porcelain', '--untracked-files=all'); return status.status === 0 ? status.stdout.split('\n').filter(Boolean) : ['git gave no answer']; };
  let [heard, lost, child, locked, made] = [Date.now(), false, null, false, false];
  let done;
  const ended = new Promise(resolve => { done = resolve; });
  const lose = () => {   // nobody listens any more: end the run
    if (lost) return;
    lost = true;
    const runs = child && child.exitCode === null && child.signalCode === null;   // the number of a child that has ended can belong to another process
    (runs ? endFamily(child) : Promise.resolve()).then(() => done(null));
  };
  process.stdin.on('data', () => { heard = Date.now(); });
  for (const event of ['end', 'error', 'close']) process.stdin.on(event, lose);
  process.stdout.on('error', lose);
  const watch = setInterval(() => { if (Date.now() - heard > a.silenceSec * 1000) lose(); }, 1000);
  try {
    for (let told = 0, until = Date.now() + a.waitMin * 60000; ;) {
      const other = takeLock(lock);
      locked = !other;
      if (lost) return 1;
      if (locked) break;
      if (Date.now() >= until) return await refuse(`busy: ${other} (the file "lock" in the folder of the tools)`);
      if (Date.now() - told > 60000) { told = Date.now(); await say('waiting', { why: other }); }
      await pause(Math.min(2000, Math.max(100, until - Date.now())));
    }
    const added = git(repo, 'worktree', 'add', '--quiet', '--detach', run, a.commit);
    if (added.status !== 0) return await refuse(`no worktree of the commit: ${short(String(added.stderr)).trim().split('\n').pop()}`);
    made = true;
    let jdk = '';
    try { jdk = (/^JAVA_VERSION="([^"]+)"/m.exec(fs.readFileSync(path.join(process.env.JAVA_HOME || '', 'release'), 'utf8')) || [])[1] || ''; } catch (_) { /* the other side refuses a result without it */ }
    const store = process.env.GRADLE_USER_HOME || path.join(os.homedir(), '.gradle');
    const own = ['gradle.properties', 'init.gradle', 'init.gradle.kts', 'init.d'].filter(name => fs.existsSync(path.join(store, name)));   // each of them can change what a build does
    const [started, before] = [Date.now(), load()];
    await say('start', { platform: process.platform, jdk, load: before });
    if (lost) return 1;
    child = spawn('sh', ['-c', 'exec sh android/gradlew "$@" 2>&1', 'sh', ...gradleArgs(a.build)], { cwd: run, stdio: ['ignore', 'pipe', 'inherit'] });   // one stream: the reason of an error stays in one piece
    let rest = '';
    child.stdout.setEncoding('utf8');
    child.stdout.on('data', chunk => { const lines = (rest + chunk).split('\n'); rest = lines.pop(); for (const line of lines) process.stdout.write(`${short(line)}\n`); });   // whole lines, so that no line of ours is in the middle of one
    child.stdout.on('end', () => { if (rest) process.stdout.write(`${short(rest)}\n`); });
    child.on('error', () => done(null));
    child.on('close', code => { if (!lost) done(code); });   // null: a signal ended it. After a lost connection the end of ALL its processes counts
    const exit = await ended;
    const seconds = (Date.now() - started) / 1000;
    if (lost) return 1;
    const xml = {};
    for (const part of fs.readdirSync(path.join(run, 'android'))) {   // app, recorder
      const folder = path.join(run, 'android', part, 'build', 'test-results', 'testDebugUnitTest');
      if (fs.existsSync(folder)) for (const name of fs.readdirSync(folder)) if (name.endsWith('.xml')) xml[`${part}/${name}`] = short(fs.readFileSync(path.join(folder, name), 'utf8'));
    }
    let apk = null;
    if (a.build) try { const bytes = fs.readFileSync(path.join(run, 'android/app/build/outputs/apk/debug/app-debug.apk')); apk = { bytes: bytes.length, sha256: crypto.createHash('sha256').update(bytes).digest('hex') }; } catch (_) { /* null: no APK */ }
    const result = { exit, folder: `runs/${a.nonce}`, commit: git(run, 'rev-parse', 'HEAD').stdout.trim(), dirty: changes(), jdk, own, started, seconds, load: [before, load()], xml, apk };
    await say('result', { gz: zlib.gzipSync(JSON.stringify(result)).toString('base64') });
    return 0;
  } finally {
    clearInterval(watch);
    if (made && !changes().length) {   // a changed tree stays there for a look. Not `git worktree remove`: when a process still has a file open, it stops half way and cannot go on
      for (let n = 0; n < 120; n++) try { fs.rmSync(run, { recursive: true, force: true }); break; } catch (_) { await pause(500); }
      git(repo, 'worktree', 'prune');
    }
    if (locked) try { fs.unlinkSync(lock); } catch (_) { /* gone */ }
  }
}
// </agent>

const ROOT = path.resolve(__dirname, '..', '..');
const FOLDER = '.autospinner-android';
const SSH_OPTIONS = ['-o', 'BatchMode=yes', '-o', 'ConnectTimeout=20', '-o', 'ServerAliveInterval=15', '-o', 'ServerAliveCountMax=4'];
const JDK_MAJOR = '17';   // android/README.md, "Toolchain"
/** The test classes that skip in `harness-check.js --android` on the PC too (android/README.md, "Tests"): whole names. Another skipped test makes the result INCOMPLETE. */
const SKIPPED_ON_THE_PC_TOO = ['dev.autospinner.client.session.LiveServiceTest'];

class Refused extends Error {}
const git = (args, options = {}) => spawnSync('git', ['-C', ROOT, ...args], { encoding: 'utf8', maxBuffer: 1 << 28, ...options });
const some = (list, max = 3) => `${list.slice(0, max).join(', ')}${list.length > max ? ` and ${list.length - max} more` : ''}`;

// ---- the planned tests -----------------------------------------------------------------------------------------------------------
/** Kotlin source without its texts and comments. A `${...}` in a text is code that can hold texts again, so the open texts are kept in a list, the inner one last. */
function codeOnly(source) {
  const token = /`[^`\n]*`|\/\/[^\n]*|\/\*[\s\S]*?\*\/|'(?:\\.|[^'\\\n])+'|"""|[^`/'"{}]+|[\s\S]/y;
  const texts = [];   // {end, braces}: braces is null in the text itself, else the number of open braces in its ${...}
  let code = '';
  for (let at = 0; at < source.length;) {
    const text = texts[texts.length - 1];
    if (text && text.braces === null) {
      if (source[at] === '\\' && text.end === '"') at += 2;
      else if (source.startsWith('${', at)) { text.braces = 0; at += 2; }
      else if (source.startsWith(text.end, at)) { texts.pop(); at += text.end.length; while (text.end !== '"' && source[at] === '"') at++; }   // a raw text can end with quotes of its own
      else at++;
      continue;
    }
    token.lastIndex = at;
    const [word] = token.exec(source);
    at += word.length;
    if (word === '"' || word === '"""') texts.push({ end: word, braces: null });
    else if (!text) code += /^(\/[/*]|')/.test(word) ? ' ' : word;
    else if (word === '{') text.braces++;
    else if (word === '}') text.braces = text.braces ? text.braces - 1 : null;
  }
  return code;
}

/** The tests of one Kotlin source text as `package.Class :: name`. Throws when a @Test has no name that can be read here: then nobody knows how many tests are planned. */
function testsOf(source, file) {
  const code = codeOnly(source);
  const packageName = (/^\s*package\s+([\w.]+)/m.exec(code) || [])[1];
  const [tests, open] = [[], []];   // open: for each open brace the name of its class, or null
  let [next, round, waits] = [null, 0, false];   // next: a class whose body did not start yet, {name, round}. A brace in the parentheses of its constructor is not its body
  for (const m of code.matchAll(/[{}()]|(?<![:\w])(?:class|object|interface)\s+(\w+)|@(?:org\.junit\.)?Test\b|(?<!\w)fun\s+(?:<[^>]*>\s*)?(`[^`]+`|\w+)/g)) {
    if (m[0] === '(') round++;
    else if (m[0] === ')') round--;
    else if (m[0] === '{') { const body = next && round <= next.round; open.push(body ? next.name : null); if (body) next = null; }
    else if (m[0] === '}') open.pop();
    else if (m[1]) next = { name: m[1], round };
    else if (m[0][0] === '@') { if (waits) break; waits = true; }
    else if (waits) {
      const owner = open.filter(Boolean).join('$');
      if (!owner || !packageName) break;
      tests.push(`${packageName}.${owner} :: ${m[2].replace(/`/g, '')}`);
      waits = false;
    }
  }
  if (waits || open.length || (!tests.length && /\bimport\s+org\.junit\.(Test\b|\*)/.test(code))) throw new Refused(`the tests of ${file} cannot be counted here (a @Test without a class or a function that this program can read)`);
  return tests;
}

/** The tests of all sources {file: text}. Throws when there is none, or when a name is there two times (then a lost result could not be seen). */
function planOf(sources) {
  const tests = Object.entries(sources).flatMap(([file, text]) => testsOf(text, file));
  if (!tests.length) throw new Refused('the commit has no Android test');
  if (new Set(tests).size !== tests.length) throw new Refused(`two tests of the commit have the same name: ${some(tests.filter((key, n) => tests.indexOf(key) !== n))}`);
  return tests;
}

/** The names of all tests of the commit, from git on this machine. */
function plannedTests(commit) {
  const files = git(['ls-tree', '-r', '--name-only', '-z', commit, '--', 'android']).stdout.split('\0').filter(name => /^android\/[^/]+\/src\/test[^/]*\/.*\.(kt|java)$/.test(name));
  const all = git(['cat-file', '--batch'], { encoding: 'buffer', input: Buffer.from(files.map(name => `${commit}:${name}\n`).join('')) }).stdout;
  const sources = {};
  let at = 0;
  for (const name of files) {   // each answer: `ID blob BYTES`, a line feed, the content, a line feed
    const end = all.indexOf(10, at);
    const size = (/^[0-9a-f]+ blob (\d+)$/.exec(all.toString('utf8', at, end)) || [])[1];
    if (end < 0 || !size) throw new Refused(`git does not give ${name} of the commit`);
    at = end + 1 + Number(size) + 1;
    sources[name] = all.toString('utf8', end + 1, at - 1);
  }
  return planOf(sources);
}

// ---- the results -----------------------------------------------------------------------------------------------------------------
const plain = text => text.replace(/&(?:#(\d+)|#x([0-9a-f]+)|(lt|gt|amp|quot|apos));/gi, (all, dec, hex, name) => (name ? { lt: '<', gt: '>', amp: '&', quot: '"', apos: "'" }[name.toLowerCase()] : String.fromCodePoint(dec ? Number(dec) : parseInt(hex, 16))));
const attribute = (tag, name) => { const m = new RegExp(`\\s${name}="([^"]*)"`).exec(tag); return m ? plain(m[1]) : ''; };

/** The tests in the result files of Gradle: [{key, className, status, seconds, message}]. Throws when a file is not whole or is older than the run. */
function readResults(xml, started) {
  return Object.entries(xml || {}).flatMap(([file, raw]) => {
    const text = String(raw).replace(/<!\[CDATA\[[\s\S]*?\]\]>/g, '');   // what the tests printed
    const suite = (/<testsuite\b((?:\s+[\w:.-]+="[^"]*")*)/.exec(text) || [])[1] || '';
    const cases = [...text.matchAll(/<testcase\b((?:\s+[\w:.-]+="[^"]*")*)\s*(?:\/>|>([\s\S]*?)<\/testcase>)/g)];
    if (!/<\/testsuite>\s*$/.test(text) || attribute(suite, 'tests') !== String(cases.length)) throw new Error(`the result file ${file} is not whole`);
    if (!(Date.parse(attribute(suite, 'timestamp')) >= started)) throw new Error(`the result file ${file} is not of this run`);
    return cases.map(([, tag, body = '']) => ({
      key: `${attribute(tag, 'classname')} :: ${attribute(tag, 'name')}`, className: attribute(tag, 'classname'), seconds: Number(attribute(tag, 'time')),
      status: /<(failure|error)\b/.test(body) ? 'failed' : /<skipped\b/.test(body) ? 'skipped' : 'passed',
      message: attribute((/<(?:failure|error|skipped)\b((?:\s+[\w:.-]+="[^"]*")*)/.exec(body) || [])[1] || '', 'message').split('\n')[0].slice(0, 300),
    }));
  });
}

/**
 * The verdict: {code, line, tests}. asked: {commit, build, plan}. answer: {problem} when there is no result, else the result of the agent. output: what Gradle printed.
 * Another commit or a changed tree says nothing about the asked commit, so it is INCOMPLETE also when a test failed.
 */
function judge(asked, answer, output = '') {
  const verdict = (code, text) => ({ code, tests, line: `REMOTE_ANDROID ${['PASS', 'FAIL', '', 'INCOMPLETE'][code]} (${asked.build ? 'tests and debug APK' : 'tests'}, second machine) of ${asked.commit.slice(0, 12)}: ${text}` });
  const incomplete = why => verdict(3, `${why}. Planned: ${asked.plan.length} tests. Not a pass and not a failure`);
  let tests = [];
  if (answer.problem) return incomplete(answer.problem);
  if (answer.commit !== asked.commit) return incomplete(`the tree there was at another commit (${answer.commit || 'none'})`);
  if (!Array.isArray(answer.dirty) || answer.dirty.length) return incomplete(`the tree there has changes, so it is not the commit (${some(answer.dirty || ['git gave no answer'])}); it stays there for a look (${answer.folder} in the folder of the tools)`);
  try { tests = readResults(answer.xml, answer.started); } catch (error) { return incomplete(error.message); }
  const keys = tests.map(t => t.key);
  const of = status => tests.filter(t => t.status === status);
  const [passed, failed] = [of('passed').length, of('failed').map(t => t.key)];
  const skipped = of('skipped').filter(t => !SKIPPED_ON_THE_PC_TOO.includes(t.className)).map(t => t.key);
  const lacking = asked.plan.filter(key => !keys.includes(key));
  const other = keys.filter((key, n) => !asked.plan.includes(key) || keys.indexOf(key) !== n);
  const gaps = [];
  if (lacking.length) gaps.push(`${lacking.length} planned tests have no result: ${some(lacking)}`);
  if (other.length) gaps.push(`${other.length} results are for tests that this side does not find in the commit, or are there two times: ${some(other)}`);
  if (skipped.length) gaps.push(`${skipped.length} tests were skipped there and run on the PC: ${some(skipped)}`);
  if (!passed) gaps.push('no test passed');
  if (String(answer.jdk).split('.')[0] !== JDK_MAJOR) gaps.push(`the JDK there is ${answer.jdk || 'not known'}, android/README.md says ${JDK_MAJOR}`);
  if (!Array.isArray(answer.own) || answer.own.length) gaps.push(`Gradle there has settings of its own that the PC does not have (${some(answer.own || ['not known'])})`);
  if (asked.build && !(answer.apk && answer.apk.bytes > 0)) gaps.push('there is no debug APK');
  if (failed.length) return verdict(1, `${failed.length} of ${asked.plan.length} planned tests failed: ${some(failed)}${gaps.length ? `; and not complete: ${gaps.join('; ')}` : ''}`);
  if (answer.exit !== 0) {   // the gaps are only what follows from it
    const why = (/\* What went wrong:\n([\s\S]*?)\n\s*\n/.exec(output) || [])[1] || '';
    const task = (/Execution failed for task '([^']+)'/.exec(why) || [])[1];
    const last = why.split('\n').map(line => line.replace(/^[\s>]+/, '')).filter(Boolean).pop() || 'no reason in its output';
    const text = `Gradle ended with ${Number.isInteger(answer.exit) ? `exit ${answer.exit}` : 'a signal'}${task ? ` in ${task}` : ''} (${last.slice(0, 200)}), ${passed} of ${asked.plan.length} planned tests passed`;
    // FAIL: the commit does not build. Not so: a test task without a failed test (its process ended), a library that is not in the store there ("offline mode"), an error without a task.
    return Number.isInteger(answer.exit) && task && !/:test\w*$/.test(task) && !/offline mode/.test(output) ? verdict(1, text) : incomplete(text);
  }
  if (gaps.length) return incomplete(gaps.join('; '));
  return verdict(0, `${passed} of ${asked.plan.length} planned tests passed, ${of('skipped').length} skipped as on the PC, ${Number(answer.seconds).toFixed(0)} s. An early check, NOT the merge check`);
}

// ---- the call --------------------------------------------------------------------------------------------------------------------
function readSettings(given, env = process.env) {
  const file = given || env.REMOTE_RUN_CONFIG || path.join(git(['rev-parse', '--path-format=absolute', '--git-common-dir']).stdout.trim(), 'info', 'remote-run.json');
  let data;
  try { data = JSON.parse(fs.readFileSync(file, 'utf8')) || {}; } catch (error) { throw new Refused(`no settings of the second machine in ${file} (${error.code || error.message}); see docs/shared-harness/SECOND-MACHINE-ANDROID.md`); }
  const { host, android = FOLDER, ssh = ['ssh'] } = data;   // ssh: the program with options of its own (the tests put a stand-in here)
  if (typeof host !== 'string' || !/^[A-Za-z0-9_][A-Za-z0-9_.@-]*$/.test(host)) throw new Refused(`${file}: "host" must be an entry of the ssh configuration`);
  if (typeof android !== 'string' || !/^[A-Za-z0-9_./][A-Za-z0-9_./+-]*$/.test(android) || android.split('/').includes('..')) throw new Refused(`${file}: "android" must be a folder there (letters, digits and _ . / + - only)`);
  if (!Array.isArray(ssh) || !ssh.length || ssh.some(word => typeof word !== 'string' || /["\r\n]/.test(word))) throw new Refused(`${file}: "ssh" must be a program and its options`);
  return { host, android, ssh: [...ssh, ...SSH_OPTIONS] };
}

/** The command line for the second machine. The agent goes along compressed: a command line of Windows has at most 32,767 characters. */
function commandThere(settings, asked) {
  const source = fs.readFileSync(__filename, 'utf8').replace(/\r\n/g, '\n');
  const text = `${source.slice(source.indexOf('// <agent>'), source.indexOf('// </agent>'))}\nagent(${JSON.stringify(asked)}).then(code => process.exit(code), error => { console.error(error); process.exit(1); });`;
  return `cd ${settings.android} && . ./env.sh && exec "$NODE" -e 'eval(require("zlib").gunzipSync(Buffer.from("${zlib.gzipSync(text).toString('base64')}", "base64")).toString())'`;
}

/** One call over ssh: {answer, output}. The answer is {problem: why} when no result of this call came. */
function callAgent(settings, asked, options) {
  return new Promise(resolve => {
    const child = spawn(settings.ssh[0], [...settings.ssh.slice(1), settings.host, commandThere(settings, asked)], { stdio: ['pipe', 'pipe', 'pipe'], windowsHide: true });
    const lines = [];
    let [result, refused, late, rest] = [null, '', false, ''];
    const take = line => {
      const mine = line.startsWith(`${MARK} ${asked.nonce} `) && /^(\w+) (.*)$/.exec(line.slice(MARK.length + asked.nonce.length + 2));   // a line of another call is normal output
      if (!mine) { lines.push(line); console.log(line); return; }
      let data;
      try { data = JSON.parse(mine[2]); } catch (_) { return; }   // half a line is no answer
      if (mine[1] === 'result') result = data;
      else if (mine[1] === 'refused') refused = String(data.why);
      else if (mine[1] === 'waiting') console.log(`REMOTE_ANDROID waits: ${data.why}`);
      else if (mine[1] === 'start') console.log(`REMOTE_ANDROID started there (${data.platform}, JDK ${data.jdk}, ${data.load}); connection: process ${child.pid} here`);
    };
    child.stdout.setEncoding('utf8');
    child.stdout.on('data', chunk => { const parts = (rest + chunk).split(/\r?\n/); rest = parts.pop(); parts.forEach(take); });
    child.stderr.on('data', chunk => process.stderr.write(chunk));
    child.stdin.on('error', () => { /* the end of ssh tells */ });
    const beat = setInterval(() => child.stdin.write('.\n'), options.beatSec * 1000);
    const limit = setTimeout(() => { late = true; clearInterval(beat); child.stdin.end(); setTimeout(() => child.kill(), 40000).unref(); }, options.limitMin * 60000);   // the end of the input stops the run there; then our own ssh, by its handle
    const finish = why => {
      clearInterval(beat); clearTimeout(limit);
      if (rest) take(rest);
      rest = '';
      let answer = { problem: late ? `no result within ${options.limitMin} minutes (--limit)` : refused ? `the second machine refused: ${refused}` : `the connection ended before the result came (ssh: ${why})` };
      if (result) try { answer = JSON.parse(zlib.gunzipSync(Buffer.from(String(result.gz), 'base64'))); } catch (error) { answer = { problem: `the result is damaged (${error.message})` }; }   // gzip has its own check sum
      resolve({ answer, output: lines.join('\n') });
    };
    child.on('error', error => finish(error.message));
    child.on('close', (code, signal) => finish(signal || `exit ${code}`));
  });
}

function parse(argv) {
  const o = { commit: '', build: false, config: '', waitMin: 10, limitMin: 20, beatSec: 10, silenceSec: 60, direct: false };
  const numbers = { '--wait': 'waitMin', '--limit': 'limitMin', '--beat': 'beatSec', '--silence': 'silenceSec' };   // the last two: tests only
  for (let n = 0; n < argv.length; n++) {
    const arg = argv[n];
    if (arg === '--build') o.build = true;
    else if (arg === '--direct') o.direct = true;
    else if (arg === '--config' || numbers[arg]) {
      const value = argv[++n];
      if (!value || value.startsWith('--') || (numbers[arg] && !/^\d+(\.\d+)?$/.test(value))) throw new Refused(`${arg} needs a ${numbers[arg] ? 'number' : 'file'}`);
      o[numbers[arg] || 'config'] = numbers[arg] ? Number(value) : value;
    } else if (arg.startsWith('-') || o.commit) throw new Refused(`unknown argument ${arg}`);
    else o.commit = arg;
  }
  return o;
}

async function main(argv) {
  const o = parse(argv);
  const settings = readSettings(o.config);
  const commit = git(['rev-parse', '--verify', '--quiet', `${o.commit || 'HEAD'}^{commit}`]).stdout.trim();
  if (!/^[0-9a-f]{40}$/.test(commit)) throw new Refused(`${o.commit || 'HEAD'} is not a commit of this repository`);
  const asked = { commit, build: o.build, plan: plannedTests(commit) };
  const name = (o.commit && o.commit !== 'HEAD' ? o.commit : git(['branch', '--show-current']).stdout.trim()).replace(/^(refs\/heads\/)?(wo\/)?/, '').replace(/[^A-Za-z0-9_-]+/g, '-').replace(/^-+|-+$/g, '').slice(0, 40) || 'run';
  if (!o.direct) return spawnSync(process.execPath, [path.join(__dirname, 'watch-job.js'), `remote-android-${name}`, '--', process.execPath, __filename, ...argv, '--direct'], { stdio: 'inherit' }).status ?? 3;
  const dirty = git(['status', '--porcelain']).stdout.split('\n').filter(Boolean).length;
  console.log(`REMOTE_ANDROID ${commit} (${name}): ${asked.plan.length} tests planned${o.build ? ', and the debug APK' : ''}${dirty ? `; NOTE: ${dirty} uncommitted file(s) of this folder are not part of it` : ''}`);
  const program = settings.ssh.map(word => `"${word.replace(/\\/g, '/')}"`).join(' ');
  const sent = git(['push', '--quiet', `${settings.host}:${settings.android}/repo.git`, `+${commit}:refs/remote-android/${name}`], { env: { ...process.env, GIT_SSH_COMMAND: program, GIT_SSH_VARIANT: 'ssh', GIT_TERMINAL_PROMPT: '0' } });
  const { answer, output } = sent.status === 0 ? await callAgent(settings, { nonce: crypto.randomBytes(8).toString('hex'), commit, build: o.build, waitMin: o.waitMin, silenceSec: o.silenceSec }, o)
    : { answer: { problem: `the commit could not be sent (git push, exit ${sent.status}: ${String(sent.stderr).trim().split(/\r?\n/).pop()})` }, output: '' };
  const verdict = judge(asked, answer, output);
  for (const t of verdict.tests) if (t.status !== 'passed') console.log(`${t.status.toUpperCase()} ${t.key}${t.message ? `: ${t.message}` : ''}`);
  if (answer.load) console.log(`LOAD there: ${answer.load.join('; at the end ')}`);
  if (answer.apk) console.log(`APK there: ${answer.apk.bytes} bytes, SHA-256 ${answer.apk.sha256} (signed with the debug key of that machine: never for the phone)`);
  const folder = path.join(path.dirname(require('./watch-job.js').jobsDir()), 'results');
  const report = path.join(folder, `remote-android-${commit.slice(0, 12)}-${new Date().toISOString().replace(/[-:]/g, '').replace(/\..*/, '')}-${process.pid}.json`);
  const { xml, ...rest } = answer;
  fs.mkdirSync(folder, { recursive: true });
  fs.writeFileSync(report, JSON.stringify({ schema: 1, asked: { ...asked, plan: asked.plan.length }, code: verdict.code, line: verdict.line, ...rest, tests: verdict.tests }, null, 1));
  console.log(`REPORT: ${report}`);
  console.log(verdict.line);
  return verdict.code;
}

if (require.main === module) {
  if (process.argv.includes('--help') || process.argv.includes('-h')) console.log(fs.readFileSync(__filename, 'utf8').split('*/')[0].slice(3).trim());
  else {
    main(process.argv.slice(2)).then(code => { process.exitCode = code; }, error => {
      console.error(error instanceof Refused ? `REMOTE_ANDROID REFUSED ${error.message}` : error);
      process.exitCode = error instanceof Refused ? 2 : 3;
    });
  }
}
module.exports = { testsOf, planOf, plannedTests, readResults, judge, gradleArgs, familyOf, takeLock, readSettings, parse, commandThere, Refused, SKIPPED_ON_THE_PC_TOO };
