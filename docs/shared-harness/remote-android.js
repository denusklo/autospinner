/*
Status: COMPLETE
Purpose: Run the Android tests of ONE commit on the second machine (the Mac mini) and bring the result of every test back (work order 146, issue #124). No Gradle runs on this PC.
         The result is an EARLY check for work in android/. The merge check stays `harness-check.js --android` on the PC (docs/shared-harness/SECOND-MACHINE-ANDROID.md, section 1).
Usage: node docs/shared-harness/remote-android.js [COMMIT] [--build] [--wait MIN] [--limit MIN] [--config FILE]
       node docs/shared-harness/remote-android.js --owner-plays on|off|status [--config FILE]      the owner plays through that machine: no run (below)
  COMMIT    default HEAD of the worktree that you call it from (from outside of the repository: of the worktree of this file). Only what is committed runs: the first and the last line
            count the uncommitted files of the worktree of the named branch, else those of your worktree when its HEAD is the commit. For another commit (a trial merge) they say nothing:
            it can hold these files.
  --build   also the debug APK, as `harness-check.js --android` does. The APK is not sent back: another debug key signs it there, so it is never for the phone.
  --wait    minutes to wait while another call runs there (default 10). With --owner-plays: the look waits at most 25 s for a run that ends itself, and less with a smaller --wait.
  --limit   minutes for the run itself, from its start there (default 5). Without a start the call ends after --wait and --limit ("no start there within N minutes"). The longest call so far took 99 s (beside a full test tier), the first one after the caches of Gradle were
            deleted 71 s, a usual one 45 to 50 s.
It starts itself as a watched job (watch-job.js), so the watchdog tells the commander when it ended. The job is `remote-android-NAME`: NAME comes from COMMIT, or from the branch of your
worktree (wo/wo137 gives wo137). --direct leaves the job out.
Local settings (this machine only, never tracked): JSON in <git common dir>/info/remote-run.json, or --config FILE, or env REMOTE_RUN_CONFIG: {"host": "SSH_ALIAS"}
  host      an entry of the ssh configuration of the user. An address, a host name or a user name belongs in this file only.
  android   optional: the folder with the tools there, counted from the home folder (default .autospinner-android). Other keys belong to other programs. `--owner-plays` reads one of
            them: `repo`, the clone of remote-run.js, to look at its lock.
What happens:
  1. This side reads the names of the planned tests from git: each @Test in the test sources (src/test...) of the modules in android/. It reads the list of the permitted skips too:
     android-skips.json beside this file, `class :: test` and a reason for each, no patterns. The list of the commit counts, because tests and list change together. A commit from before
     order 146 has no list: then the one of HEAD beside this file counts. An entry whose test is not in the commit is an error (exit 2), so a stale list is never silent.
  2. `git push` of the commit over ssh into the bare repository there, to refs/remote-android/NAME. Nothing goes to GitHub.
  3. The agent (the text between <agent> and </agent> below) goes with the call and runs there. It makes a NEW worktree for this run, so no result of another run can be in it. It starts
     the Gradle wrapper of the commit with the options and tasks of `harness-check.js --android`, sends the result files of Gradle back and removes the worktree. A tree with a change stays.
     It refuses a commit with a Gradle version that is not installed there: the wrapper does not know --offline and would download it.
  4. This side judges. PASS needs ALL of these: exit 0 of Gradle; the tree there at the asked commit and without a change after the run; one result of this run for each planned
     test, and no other result; no failed test; each skipped test by its exact name in the list of the permitted skips; the JDK version of android/README.md; no settings of its own in the
     Gradle folder there; with --build also the APK.
A lost connection is INCOMPLETE, never a pass. A sign of life goes to the agent every 10 s. When its input ends or stays silent for 60 s, the agent ends its own Gradle processes (by
process ID, from the parent IDs), removes the worktree and gives the lock back.
A run never takes the machine away from the owner, who plays through it (work order 151, issue #128; bridge/PASSTHROUGH.md; the page, section 9):
  - The sign: ONE file of that machine, `~/.autospinner-android/owner-plays` (the constant SIGN below). No setting of a caller moves it: a call with another folder of the tools looks
    at the same file. While it is there no run starts, and nothing is sent. A run that is under way ends itself in some seconds. A call with another folder of the tools also makes,
    removes and obeys a copy in that folder, for an older program whose env.sh looks there.
    `--owner-plays on` makes the file, `off` removes it, `status` looks. Only the commander switches the sign. `on`, and `status` with the sign, look at that machine until no test
    run was there for 20 s in a row (45 s at most): the ONE lock of the test runs (below), each Gradle process of the machine, each test tier of run-tests.js, each call of this program or of
    remote-run.js (also one that waits for its lock or checks its commit out), each checkout of git, and the lock of remote-run.js when the settings name its clone (`repo`). The look
    sends no signal and ends nothing. Two lines before the last one say what it looked at and what it cannot see. Exit 0: the state is as asked, two ways to read the file agree,
    and with the sign nothing was there for 20 s. Exit 3: NOT FREE (with what was seen), or NOT KNOWN.
  - The ports: 100 times a second the agent reads the number of all TCP connections of that machine (`sysctl net.inet.tcp.pcbcount`, no sudo, 0.6 ms). It counts also the closed ones
    that still hold a port (30 s). A usual run came to 1,327 at most. Above 2,000 all processes of the run stand still at once (SIGSTOP by process ID, from a process list that the agent
    reads beside the run: nobody waits for `ps` at that moment). Then the test process goes on only to say which test ran (a thread dump): 3 ms at a time, and not above 2,800
    connections. The last line has the number and the test. A loop opens 15,000 to 25,500 connections a second there, and the number counts both ends of each one: in the real
    proof it went up by 54 in a ms (59 at most). Computed peak with that: 2,000 + 14 ms of a loop (one look and its delay) = 2,760 at the stop, and 2,800 + 3 ms = 2,960 with
    the question. A quarter of the 16,384 ports is 4,096. NOT covered: a process that is younger than the last process
    list (0.3 s), and a slow loop (below 3,300 connections a second) in a process of the run that is no test process.
    Shown on the real machine with a test in a loop (2026-12-26): 2,219 connections at the stop, 10 ms after 1,719; 2,831 at most; 1,442 ports in use at most. The test was NOT
    named there: the question (SIGQUIT) goes to a JVM that stands still, and such a JVM did not answer before 2,800. In a loop on a Mac the last line says "the test that ran is
    not known". (At a lowered bound without a loop, and with a JVM in a loop in WSL, the test is named.)
  - ONE test run at a time on that machine (work order 156): the lock is `~/.autospinner-android/lock`, ONE file of the machine as the sign, with the process ID as its text.
    remote-run.js takes the same file, so a test tier (878 connections at most) and an Android run (1,327) never count together against the bound. A call waits for it (--wait).
  - The limit (--limit): the agent holds it too, and names the test that ran.
  In each case the agent ends its own processes by process ID, first the one of the tests, and the call is INCOMPLETE.
Exit codes: 0 PASS; 1 FAIL: a test failed, or Gradle failed in a task that is no test task (a compile error); 2 refused here (wrong use, no settings, no such commit, a test that cannot
  be counted, a list of permitted skips that is wrong or stale); 3 INCOMPLETE: no complete result (connection, limit, busy, fewer tests than planned, a skipped test that is not on the
  list, a changed tree, something that is missing there, the owner plays, too many connections). The last line says which.
NOT seen: a change of the tree that is taken back before the end of the run; WHY a test skipped (the result files of Gradle do not say it, so a test of the list can skip for another reason);
  a test that needs Windows (line ends, paths, times): only the merge check on the PC sees it.
Tests: test-remote-android.js (a stand-in for ssh and for Gradle, no network).
*/
'use strict';

// <agent> The program that runs on the second machine. It goes there as text with each call, so it uses nothing from outside of these two marks. What is between <run> and </run> goes
// only with a run, what is between <sign> and </sign> only with --owner-plays: one command of ssh has 8,000 characters.
const crypto = require('crypto');
const fs = require('fs');
const os = require('os');
const path = require('path');
const zlib = require('zlib');
const { spawn, spawnSync } = require('child_process');
const MARK = '@@REMOTE-ANDROID';
/** The sign "the owner plays through this machine": ONE file of the machine, in the home folder there, whatever folder of the tools the settings of a caller name (review 151, M1). */
const SIGN = ['.autospinner-android', 'owner-plays'];
const TIER = /(^|[\\/\s])node(\.exe)?\s(.*[\\/\s])?(run-tests|py-report-ab)\.js(\s|$)/;   // a test tier of run-tests.js

const pause = ms => new Promise(resolve => setTimeout(resolve, ms));
const say = (a, kind, data) => new Promise(resolve => process.stdout.write(`${MARK} ${a.nonce} ${kind} ${JSON.stringify(data)}\n`, resolve));
/** The place of the sign, and the copy in the folder of the tools of this call when that is another folder: older programs look there. */
const signs = () => [...new Set([path.join(os.homedir(), ...SIGN), path.resolve(SIGN[1])])];

/** Since when the owner plays through this machine, '' when he does not. A copy is a sign too. A sign that is there and cannot be read is a sign. */
function ownerPlays(files = signs()) {
  for (const file of files) {
    try { return (fs.readFileSync(file, 'utf8').trim().split('\n')[0] || 'an unknown time') + (file === files[0] ? '' : ' (the copy in the folder of the tools of this call)'); } catch (error) { if (error.code !== 'ENOENT') return `an unknown time (${error.code})`; }
  }
  return '';
}

const PS = ['sh', ['-c', 'ps -A -o pid= -o ppid= -o lstart= -o command='], { encoding: 'utf8', maxBuffer: 1 << 26, env: { ...process.env, LC_ALL: 'C' } }];
const rows = text => text.split('\n').map(line => /^\s*(\d+)\s+(\d+)\s+(\w+\s+\w+\s+\d+\s+[\d:]+\s+\d+)\s+(.*)$/.exec(line)).filter(Boolean).map(m => ({ pid: Number(m[1]), ppid: Number(m[2]), start: m[3], command: m[4] }));
/** Each process as {pid, ppid, start, command}, or null when `ps` gives no answer. `start` tells a process from a later one with the same number. It takes 11 to 95 ms there. */
function processTable() {
  const done = spawnSync(...PS);
  return done.status === 0 ? rows(done.stdout) : null;
}

/** The TCP connections of the whole machine, with the closed ones that still hold a port (TIME_WAIT, half closed). null: no answer. It needs no sudo and takes 0.6 ms. */
function connections() {
  const done = process.platform === 'win32' ? spawnSync('sh', ['-c', 'sysctl -n net.inet.tcp.pcbcount'], { encoding: 'utf8' }) : spawnSync('sysctl', ['-n', 'net.inet.tcp.pcbcount'], { encoding: 'utf8' });   // win32: the tests only
  return done.status === 0 && /^\d+\s*$/.test(done.stdout) ? Number(done.stdout) : null;
}
// <run>
const TESTER = /\bGradleWorkerMain\b/;   // the process of Gradle that runs the tests
/** The options and tasks of the wrapper: the same as in harness-check.js --android (a test compares them). */
const gradleArgs = build => ['-p', 'android', '--offline', '--no-daemon', '--console=plain', 'testDebugUnitTest', ...(build ? ['assembleDebug'] : [])];

/** The process list without a wait for it: `then` gets the processes, or null. */
function tableLater(then) {
  let [text, told] = ['', false];
  const tell = table => { if (!told) { told = true; then(table); } };
  const ps = spawn(PS[0], PS[1], { stdio: ['ignore', 'pipe', 'ignore'], env: PS[2].env });
  ps.stdout.on('data', chunk => { text += chunk; });
  ps.on('error', () => tell(null));
  ps.on('close', code => tell(code === 0 ? rows(text) : null));
}

/** The process `pid` of the table with its children, their children and so on. */
function familyOf(pid, table) {
  const family = table.filter(p => p.pid === pid);
  for (const p of family) family.push(...table.filter(c => c.ppid === p.pid && !family.includes(c)));   // the loop also visits what it adds
  return family;
}

/** The processes that run the tests in our child, each with its own children. */
const testersOf = (pid, table) => familyOf(pid, table).filter(p => TESTER.test(p.command)).flatMap(p => familyOf(p.pid, table));
const send = (list, signal) => { for (const p of list) try { process.kill(p.pid, signal); } catch (_) { /* it has ended */ } };

/** End our own child and its descendants by process ID. Gradle starts the build in a session of its own, so a signal to a process group would not reach it. The process of the tests goes at
 *  once: it writes nothing that stays, and a loop in it would go on. The others can be in the middle of a write into the store, so they have 8 s to end by themselves. */
async function endFamily(child, known) {
  const table = processTable() || known;   // no answer now: the last list, so that no process of the run stays there and stands still
  const family = familyOf(child.pid, table);   // read before the first signal: a process whose parent ended has another parent ID
  const alive = () => { const now = processTable() || []; return family.filter(p => now.some(q => q.pid === p.pid && q.start === p.start)); };
  send(testersOf(child.pid, table), 'SIGKILL');
  send(family, 'SIGTERM');
  send(family, 'SIGCONT');   // a process that stands still sees no SIGTERM
  child.kill('SIGTERM');   // also when `ps` gave no table
  for (let n = 0; n < 32 && alive().length; n++) await pause(250);
  send(alive(), 'SIGKILL');
}

/** Ask the process of the tests what it does, and end it. The run can stand still already: `known` got SIGSTOP at the moment of the decision, so a loop in it opens nothing while this
 *  function reads the process list. Then, step by step, and each step only while the connections are below `cap`:
 *  1. All of the run stands still for 30 ms more. Do the connections go up also then? Then another program opens them (or the system still closes some): go on with 2. If not, the
 *     processes that are NOT the tests go on for 30 ms. Do the connections go up now? Then the loop is in them, and all of the run gets SIGKILL: -1.
 *  2. SIGQUIT is a question for a JVM: it prints a thread dump into the output of Gradle (its threads stand still for it) and goes on. A loop goes on too, before the answer and after
 *     it: so the tests go on for 3 ms at a time, and stand still for 10 ms in which their words come through Gradle. This ends with their answer, at `cap`, or after 5 s.
 *  `lines`: where the output goes from now on. Returns how many processes were asked, null when `ps` gave no table. */
async function askTests(child, lines, cap, known, mark) {
  const table = processTable();
  const [family, testers] = [familyOf(child.pid, table || known), testersOf(child.pid, table || known)];   // no answer: the last list
  const [asked, others] = [testers.filter(p => TESTER.test(p.command)), family.filter(p => !testers.includes(p))];
  send(family, 'SIGSTOP');   // also what the last list did not have
  send(known.filter(k => !family.some(p => p.pid === k.pid && p.start === k.start)), 'SIGCONT');   // a number that is not of this run any more
  mark('the run stands still');
  const said = () => lines.some(line => /^JNI global ref/.test(line));   // the line behind the last thread
  const below = () => { const now = connections(); return now !== null && now < cap; };
  const up = async list => { const from = connections(); send(list, 'SIGCONT'); await pause(30); const to = connections(); return from === null || to === null || to > from + 100; };
  if (others.length && !(await up([])) && await up(others)) { send(family, 'SIGKILL'); mark('the loop is not in the tests'); return -1; }
  send(others, 'SIGCONT');   // they bring the words of the tests to this program
  if (asked.length && below()) {
    send(asked, 'SIGQUIT');
    const clock = new Int32Array(new SharedArrayBuffer(4));
    for (const until = Date.now() + 5000; !said() && Date.now() < until && below();) {
      send(testers, 'SIGCONT');
      Atomics.wait(clock, 0, 0, 3);   // 3 ms without a timer: nothing else of this program can make them longer
      send(testers, 'SIGSTOP');
      await pause(10);
    }
    mark('the tests were asked');
    for (const until = Date.now() + 500; !said() && Date.now() < until;) await pause(5);   // the last words
  }
  send(testers, 'SIGKILL');   // the numbers are still theirs: a number comes again only after some 99,000 other processes
  mark(said() ? 'the tests said what ran, and ended' : 'the tests ended without an answer');
  return table && asked.length;
}

/** '' when the Gradle version of the tree is installed in the store, else its name. The wrapper does not know --offline: it would download a version that is not there.
 *  The folder of a version has the MD5 of its address in base 36 as its name. `ZIP.ok` in it says that the version is whole. Settings in another form than the usual one count as "not installed". */
function gradleMissing(tree, store) {
  let own = {};
  try { own = Object.fromEntries(fs.readFileSync(path.join(tree, 'android', 'gradle', 'wrapper', 'gradle-wrapper.properties'), 'utf8').split(/\r?\n/).map(line => line.split(/=(.*)/))); } catch (_) { /* no file: no version */ }
  const url = String(own.distributionUrl || '').replace(/\\/g, '');
  const zip = url.split('/').pop();
  const hash = BigInt(`0x${crypto.createHash('md5').update(url).digest('hex')}`).toString(36);
  const usual = own.distributionBase === 'GRADLE_USER_HOME' && own.zipStoreBase === 'GRADLE_USER_HOME' && own.distributionPath === 'wrapper/dists' && own.zipStorePath === 'wrapper/dists';
  return usual && fs.existsSync(path.join(store, 'wrapper', 'dists', zip.replace(/\.zip$/, ''), hash, `${zip}.ok`)) ? '' : zip || 'no address of a version';
}

/** ONE test run at a time on that machine (work order 156): '' when the lock is ours, else who has it. The file is `lock` beside the sign, with the process ID as its whole text, and
 *  remote-run.js takes the same file: the bound of TCP connections is one number for the whole machine, so an Android run beside a test tier would end both. */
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

const LOST = 'nobody listens';
async function agent(a) {
  const refuse = async why => { await say(a, 'refused', { why }); return 1; };
  const git = (folder, ...args) => spawnSync('git', ['-C', folder, ...args], { encoding: 'utf8', maxBuffer: 1 << 26 });
  const [repo, run, lock] = [path.resolve('repo.git'), path.resolve('runs', a.nonce), path.join(os.homedir(), SIGN[0], 'lock')];   // the lock: ONE file of the machine, as the sign
  const short = text => text.split(`${run}/`).join('').split(os.homedir()).join('~');   // the paths of the repository, and no user name
  const load = () => {
    const table = processTable();
    return `load ${os.loadavg()[0].toFixed(1)} on ${os.cpus().length} CPUs, ${table ? table.filter(p => TIER.test(p.command)).length : 'an unknown number of'} test tier(s) beside it`;
  };
  const changes = () => { const status = git(run, 'status', '--porcelain', '--untracked-files=all'); return status.status === 0 ? status.stdout.split('\n').filter(Boolean) : ['git gave no answer']; };
  let [heard, over, child, began, locked, made] = [Date.now(), null, null, 0, false, false];   // over: why the run ends before its time
  const tcp = { start: 0, most: 0 };
  let [read, done, known] = [0, null, []];   // read: when the last count came. known: the processes of the run in the last process list
  const ended = new Promise(resolve => { done = resolve; });
  /** The processes of the run, read again and again beside the run: at the moment when the connections are too many, nobody has the time to wait for a process list. */
  const runs = () => child && child.exitCode === null && child.signalCode === null;   // the number of a child that has ended can belong to another process
  const list = () => { if (!over && runs()) tableLater(table => { known = table && !over && runs() ? familyOf(child.pid, table) : known; setTimeout(list, 250); }); else if (!over) known = []; };
  const end = async (why, ask = false) => {
    if (over) return;
    const [at, live] = [Date.now(), runs()];
    over = { why, ask, lines: [], marks: [] };
    const mark = text => over.marks.push([Date.now() - at, text, connections()]);
    try { if (live && ask) over.asked = await askTests(child, over.lines, a.most * 1.4, known, mark); } catch (_) { /* then without the name of the test */ }
    try { if (live) await endFamily(child, known); } catch (error) { console.error(error); }
    mark('all processes of the run ended');
    done(null);
  };
  const leave = async () => {
    const { why, ask, asked, lines, marks } = over;
    const last = { why, ask, asked, marks, seconds: child ? (Date.now() - began) / 1000 : 0, tcp, gz: zlib.gzipSync(lines.join('\n')).toString('base64') };
    if (why !== LOST) await Promise.race([say(a, child ? 'ended' : 'refused', last), pause(10000)]);   // the connection can be dead: the lock and the worktree go also then
    return 1;
  };
  /** Must the run end now? Asked 100 times a second: a loop opens 15,000 to 25,000 connections a second there, and the machine has 16,384 ports. */
  const look = () => {
    if (over) return undefined;
    if (Date.now() - heard > a.silenceSec * 1000) return end(LOST);
    const since = ownerPlays();
    if (since) return end(`the owner plays through this machine since ${since}`);
    if (!child) return undefined;
    if (Date.now() - began > a.limitMin * 60000) return end(`a run has ${a.limitMin} minutes (--limit)`, true);
    const now = connections();
    if (now === null) return Date.now() - read > 2000 ? end('the number of TCP connections there cannot be read') : undefined;
    read = Date.now();
    tcp.most = Math.max(tcp.most, now);
    if (now <= a.most) return undefined;
    send(runs() ? known : [], 'SIGSTOP');   // at once, and all of the run: wherever the loop is, it stands still. Everything else has time now
    return end(`${now} TCP connections on that machine (${tcp.start} at the start of the run), the bound is ${a.most}`, true);
  };
  process.stdin.on('data', () => { heard = Date.now(); });
  for (const event of ['end', 'error', 'close']) process.stdin.on(event, () => end(LOST));
  process.stdout.on('error', () => end(LOST));
  const watch = setInterval(() => { try { look(); } catch (error) { end(`the watch there failed (${error.message})`); } }, a.lookMs);
  try {
    look();
    fs.mkdirSync(path.dirname(lock), { recursive: true });
    for (let told = 0, until = Date.now() + a.waitMin * 60000; !over;) {
      const other = takeLock(lock);
      locked = !other;
      if (locked) break;
      if (Date.now() >= until) return await refuse(`busy: ${other} of that machine (an Android run or a test tier of remote-run.js: ONE test run at a time there)`);
      if (Date.now() - told > 60000) { told = Date.now(); await say(a, 'waiting', { why: other }); }
      await pause(Math.min(2000, Math.max(100, until - Date.now())));
    }
    if (over) return await leave();
    const added = git(repo, 'worktree', 'add', '--quiet', '--detach', run, a.commit);
    if (added.status !== 0) return await refuse(`no worktree of the commit: ${short(String(added.stderr)).trim().split('\n').pop()}`);
    made = true;
    let jdk = '';
    try { jdk = (/^JAVA_VERSION="([^"]+)"/m.exec(fs.readFileSync(path.join(process.env.JAVA_HOME || '', 'release'), 'utf8')) || [])[1] || ''; } catch (_) { /* the other side refuses a result without it */ }
    const store = process.env.GRADLE_USER_HOME || path.join(os.homedir(), '.gradle');
    const missing = gradleMissing(run, store);
    if (missing) return await refuse(`the Gradle version of the commit (${missing}) is not installed there, and the wrapper would download it: SECOND-MACHINE-ANDROID.md, section 6`);
    const own = ['gradle.properties', 'init.gradle', 'init.gradle.kts', 'init.d'].filter(name => fs.existsSync(path.join(store, name)));   // each of them can change what a build does
    tcp.start = connections();
    if (tcp.start === null) return await refuse('the number of TCP connections there cannot be read');
    if (tcp.start > a.most) return await refuse(`${tcp.start} TCP connections on that machine before the start, the bound is ${a.most}: another program holds them. Run again in a minute`);
    const [started, before] = [Date.now(), load()];
    await say(a, 'start', { platform: process.platform, jdk, load: before });
    look();
    if (over) return await leave();
    began = read = Date.now();
    child = spawn('sh', ['-c', 'exec sh android/gradlew "$@" 2>&1', 'sh', ...gradleArgs(a.build)], { cwd: run, stdio: ['ignore', 'pipe', 'inherit'] });   // one stream: the reason of an error stays in one piece
    list();
    let rest = '';
    child.stdout.setEncoding('utf8');
    child.stdout.on('data', chunk => {   // whole lines, so that no line of ours is in the middle of one
      const lines = (rest + chunk).split('\n');
      rest = lines.pop();
      for (const line of lines) if (over) over.lines.push(short(line)); else process.stdout.write(`${short(line)}\n`);
    });
    child.stdout.on('end', () => { if (rest && !over) process.stdout.write(`${short(rest)}\n`); });
    child.on('error', () => done(null));
    child.on('close', code => { if (!over) done(code); });   // null: a signal ended it. When the run ends before its time, the end of ALL its processes counts
    const exit = await ended;
    const seconds = (Date.now() - started) / 1000;
    if (over) return await leave();
    const xml = {};
    for (const part of fs.readdirSync(path.join(run, 'android'))) {   // app, recorder
      const folder = path.join(run, 'android', part, 'build', 'test-results', 'testDebugUnitTest');
      if (fs.existsSync(folder)) for (const name of fs.readdirSync(folder)) if (name.endsWith('.xml')) xml[`${part}/${name}`] = short(fs.readFileSync(path.join(folder, name), 'utf8'));
    }
    let apk = null;
    if (a.build) try { const bytes = fs.readFileSync(path.join(run, 'android/app/build/outputs/apk/debug/app-debug.apk')); apk = { bytes: bytes.length, sha256: crypto.createHash('sha256').update(bytes).digest('hex') }; } catch (_) { /* null: no APK */ }
    const result = { exit, folder: `runs/${a.nonce}`, commit: git(run, 'rev-parse', 'HEAD').stdout.trim(), dirty: changes(), jdk, own, started, seconds, load: [before, load()], tcp, xml, apk };
    await say(a, 'result', { gz: zlib.gzipSync(JSON.stringify(result)).toString('base64') });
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
// </run>
// <sign>
/** The living process that holds a lock file, or ''. The file has the process ID, or JSON with `pid` (remote-run.js). A file that cannot be read yet is a process that starts. */
function holder(file) {
  let pid = 0;
  try {
    const text = fs.readFileSync(file, 'utf8');
    try { pid = Number(JSON.parse(text).pid || JSON.parse(text)) || 0; } catch (_) { /* half a file */ }
    process.kill(pid || process.pid, 0);
  } catch (error) { if (error.code !== 'EPERM') return ''; }
  return `process ${pid || '(it starts now)'}`;
}

/** What a look at this machine finds of test runs: [[kind, words]]. It ends nothing and sends no signal (signal 0 only asks if a process is there). `lock`: the lock file of remote-run.js. */
function testRuns(lock) {
  const [table, found] = [processTable(), []];
  if (!table) found.push(['list', 'the process list gave no answer, so nobody knows what runs']);
  const [one, copy] = [path.join(os.homedir(), SIGN[0], 'lock'), path.resolve('lock')];   // copy: where a program from before work order 156 has its lock, when the folder of the tools is another one
  if (holder(one)) found.push([one, `a test run (${holder(one)} has the lock of that machine: an Android run, or a tier of remote-run.js)`]);
  if (copy !== one && holder(copy)) found.push([copy, `an Android run of an older program (${holder(copy)} has the lock in the folder of the tools of this call)`]);
  if (lock && holder(lock)) found.push(['lock', `a run of remote-run.js (${holder(lock)} has its lock)`]);
  for (const [name, rule] of [
    ['Gradle process(es)', /GradleDaemon|GradleWrapperMain|GradleWorkerMain|gradlew/], ['test tier(s) of run-tests.js', TIER],
    ['call(s) of remote-android.js or remote-run.js', /gunzipSync\(Buffer\.from\((?!.* owner-plays$)/], ['checkout(s) of git', /(^|\/)git\s(.*\s)?(checkout|worktree\s+add)(\s|$)/],
  ]) {
    const list = (table || []).filter(p => p.pid !== process.pid && rule.test(p.command));
    if (list.length) found.push([name, `${list.length} ${name}: process ${list.slice(0, 3).map(p => p.pid).join(', ')}`]);
  }
  return found;
}

/** The call `--owner-plays`: set the sign, remove it, or only look. With the sign it looks until no test run was there for a.quietSec in a row, at most a.waitSec: a run of this program that
 *  sees the sign ends by itself, and a program that does not look at the sign can start a second later (review 151, M2). The answer says what the look could see. */
async function sign(a) {
  const [place, copy] = signs();
  if (a.sign === 'on') {
    const now = new Date();
    const time = new Date(now - now.getTimezoneOffset() * 60000).toISOString().slice(0, 19).replace('T', ' ');   // the time on the wall there
    for (const file of [place, copy]) if (file && !ownerPlays([file])) {
      fs.mkdirSync(path.dirname(file), { recursive: true });
      fs.writeFileSync(`${file}.new`, time);
      fs.renameSync(`${file}.new`, file);   // never half a sign
    }
  }
  if (a.sign === 'off') for (const file of [place, copy]) if (file) fs.rmSync(file, { recursive: true, force: true });
  const shell = spawnSync('sh', ['-c', `if [ -e ~/${SIGN.join('/')} ]; then echo there; else echo none; fi`], { encoding: 'utf8' });   // the second way to read the sign: a shell and its own home folder
  const clone = a.repo ? spawnSync('git', ['-C', path.resolve(os.homedir(), a.repo.replace(/^~\//, '')), 'rev-parse', '--absolute-git-dir'], { encoding: 'utf8' }) : null;
  const lock = clone && clone.status === 0 ? path.join(clone.stdout.trim(), 'remote-run.lock') : '';
  const [from, seen] = [Date.now(), new Map()];   // seen: kind -> [words, when it was there last]
  let quiet = from;
  const look = () => { const found = testRuns(lock); for (const [kind, words] of found) seen.set(kind, [words, Date.now()]); if (found.length) quiet = Date.now(); };
  look();
  while (a.sign !== 'off' && ownerPlays() && Date.now() - quiet < a.quietSec * 1000 && Date.now() - from < a.waitSec * 1000) { await pause(500); look(); }
  const end = Date.now();
  await say(a, 'sign', {
    since: ownerPlays([place]), shell: shell.status === 0 ? shell.stdout.trim() : '', copy: copy ? ownerPlays([copy]) : null, looked: (end - from) / 1000, quiet: (end - quiet) / 1000,
    seen: [...seen.values()].map(([words, last]) => [words, (end - last) / 1000]), lock: lock ? 'seen' : a.repo ? 'no clone' : 'no setting', connections: connections(),
  });
  return 0;
}
// </sign>
// </agent>

const ROOT = path.resolve(__dirname, '..', '..');
const FOLDER = '.autospinner-android';
const SSH_OPTIONS = ['-o', 'BatchMode=yes', '-o', 'ConnectTimeout=20', '-o', 'ServerAliveInterval=15', '-o', 'ServerAliveCountMax=4'];
const JDK_MAJOR = '17';   // android/README.md, "Toolchain"
// TCP connections of the whole second machine: above MOST a run stands still at once and ends itself (work order 151, review M3). A usual run came to 1,327 at most: 673 below it. The
// test process goes on only to say which test ran, 3 ms at a time, and only below 1.4 x MOST = 2,800. A quarter of the 16,384 ports is 4,096.
const MOST = 2000;
const QUIET = 20;   // seconds without any test run there, in a row, before `--owner-plays` says that the machine is free (review M2)
const SKIPS = 'docs/shared-harness/android-skips.json';   // the permitted skips, for each `class :: test` a reason

class Refused extends Error {}
const git = (args, options = {}) => spawnSync('git', ['-C', ROOT, ...args], { encoding: 'utf8', maxBuffer: 1 << 28, ...options });
const some = (list, max = 3) => `${list.slice(0, max).join(', ')}${list.length > max ? ` and ${list.length - max} more` : ''}`;
const notInIt = asked => (asked.uncommitted ? ` (${asked.uncommitted} uncommitted file(s) NOT in it)` : '');   // behind the commit, in the first and in the last line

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

// ---- the permitted skips ----------------------------------------------------------------------------------------------------------
/** The text of a list as Map(test -> reason). Throws when it is not whole, or when it names a test that is not planned: a stale entry is an error, never silent. */
function readSkips(text, plan, list, advice) {
  const wrong = why => new Refused(`the list of permitted skips ${list} (${SKIPS}): ${why}`);
  let entries = null;
  try { entries = JSON.parse(text).skips; } catch (error) { throw wrong(error.message); }
  if (!Array.isArray(entries)) throw wrong('there is no list "skips"');
  const skips = new Map();
  for (const { test, reason } of entries.map(entry => entry || {})) {
    if (typeof test !== 'string' || typeof reason !== 'string' || reason.trim().length < 20) throw wrong(`each entry needs a "test" and a "reason" of 20 characters or more (${test})`);
    if (skips.has(test)) throw wrong(`${test} is there two times`);
    skips.set(test, reason);
  }
  const stale = [...skips.keys()].filter(test => !plan.includes(test));
  if (stale.length) throw wrong(`${stale.length} of its entries have no test in the commit: ${some(stale)}. ${advice}`);
  return skips;
}

/** The permitted skips of a commit: {skips, list: which list it is}. Both places are read from git, so a list that is edited and not committed never counts. */
function permittedSkips(commit, plan) {
  const places = [[commit, 'of the commit', 'Correct the list'], ['HEAD', 'beside this program (the commit has none)', 'The commit is older than the list: merge master into its branch']];
  for (const [ref, list, advice] of places) {
    const shown = git(['show', `${ref}:${SKIPS}`]);
    if (shown.status === 0) return { skips: readSkips(shown.stdout, plan, list, advice), list };
  }
  throw new Refused(`there is no list of permitted skips (${SKIPS}) in the commit and none beside this program`);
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
    return cases.map(([, tag, body = '']) => {
      const said = attribute((/<(?:failure|error|skipped)\b((?:\s+[\w:.-]+="[^"]*")*)/.exec(body) || [])[1] || '', 'message').split('\n')[0];
      const loop = /^\s*Suppressed: \S+ (A loop: .*)/m.exec(plain(body));   // FakeService.kt: a check that failed because of the loop can stand in front of it
      return {
        key: `${attribute(tag, 'classname')} :: ${attribute(tag, 'name')}`, className: attribute(tag, 'classname'), seconds: Number(attribute(tag, 'time')),
        status: /<(failure|error)\b/.test(body) ? 'failed' : /<skipped\b/.test(body) ? 'skipped' : 'passed',
        message: (loop ? `${loop[1]} (${said})` : said).slice(0, 300),
      };
    });
  });
}

/**
 * The verdict: {code, line, tests, lacking, other}. asked: {commit, build, plan, skips, uncommitted}. answer: {problem} when there is no result, else the result of the agent. output: what
 * Gradle printed. lacking: planned tests without a result. other: results without a planned test.
 * Another commit or a changed tree says nothing about the asked commit, so it is INCOMPLETE also when a test failed.
 */
function judge(asked, answer, output = '') {
  const what = `(${asked.build ? 'tests and debug APK' : 'tests'}, second machine) of ${asked.commit.slice(0, 12)}${notInIt(asked)}`;
  const verdict = (code, text) => ({ code, tests, lacking, other, line: `REMOTE_ANDROID ${['PASS', 'FAIL', '', 'INCOMPLETE'][code]} ${what}: ${text}` });
  const incomplete = why => verdict(3, `${why}. Planned: ${asked.plan.length} tests. Not a pass and not a failure`);
  let [tests, lacking, other] = [[], asked.plan, []];
  if (answer.problem) return incomplete(answer.problem);
  if (answer.commit !== asked.commit) return incomplete(`the tree there was at another commit (${answer.commit || 'none'})`);
  if (!Array.isArray(answer.dirty) || answer.dirty.length) return incomplete(`the tree there has changes, so it is not the commit (${some(answer.dirty || ['git gave no answer'])}); it stays there for a look (${answer.folder} in the folder of the tools)`);
  try { tests = readResults(answer.xml, answer.started); } catch (error) { return incomplete(error.message); }
  const keys = tests.map(t => t.key);
  const of = status => tests.filter(t => t.status === status);
  const [passed, failed] = [of('passed').length, of('failed').map(t => t.key)];
  const skipped = of('skipped').map(t => t.key);
  const unlisted = skipped.filter(key => !asked.skips.has(key));
  lacking = asked.plan.filter(key => !keys.includes(key));
  other = keys.filter((key, n) => !asked.plan.includes(key) || keys.indexOf(key) !== n);
  const gaps = [];
  if (lacking.length) gaps.push(`${lacking.length} planned tests have no result: ${some(lacking)}`);
  if (other.length) gaps.push(`${other.length} results are for tests that this side does not find in the commit, or are there two times: ${some(other)}`);
  if (unlisted.length) gaps.push(`${unlisted.length} tests were skipped there and are NOT on the list of permitted skips (${SKIPS}): ${some(unlisted)}`);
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
  return verdict(0, `${passed} of ${asked.plan.length} planned tests passed, ${skipped.length} skipped${skipped.length ? ', each on the list of permitted skips' : ''}, ${Number(answer.seconds).toFixed(0)} s. An early check, NOT the merge check`);
}

// ---- a run that ended before its time ----------------------------------------------------------------------------------------------
/** What a thread dump of the test process says: {tests: the planned tests that have a function on a stack, stack: the lines of the first thread with one}. */
function testsInDump(dump, plan) {
  const [tests, stack] = [new Set(), []];
  for (const thread of dump.split(/\n(?=")/)) {
    const calls = [...thread.matchAll(/^\s+at (.+)\.([^.\n]+)\([^()\n]*\)$/gm)].map(m => `${m[1]} :: ${m[2]}`).filter(key => plan.includes(key));
    if (calls.length && !tests.size) stack.push(...thread.trim().split('\n'));
    calls.forEach(key => tests.add(key));
  }
  return { tests: [...tests], stack };
}

/** The answer for the `ended` line of the agent: {problem, ended}. */
function endedThere(data, plan) {
  let dump = '';
  try { dump = zlib.gunzipSync(Buffer.from(String(data.gz), 'base64')).toString(); } catch (_) { /* then the test is not known */ }
  const { tests, stack } = testsInDump(dump, plan);
  const ran = !data.ask ? '' : tests.length ? `; the test that ran: ${some(tests)}` : data.asked === 0 ? '; no test ran at that time'
    : data.asked === -1 ? '; the connections came from a process of the run that is no test process (the build, or a program that it started)' : '; the test that ran is not known';
  return { problem: `the second machine ended the run after ${Math.round(data.seconds)} s: ${data.why}${ran}`, ended: { why: data.why, seconds: data.seconds, tcp: data.tcp, marks: data.marks || [], tests, stack } };
}

/** What `--owner-plays` says: {code, line, notes}. `notes`: what the look there could see, and what it could not. Exit 0 needs the state that was asked for, a sign that two ways of
 *  reading agree on, and with the sign also QUIET seconds in a row without any test run there: no option makes this time shorter for a "free". */
function judgeSign(asked, answer) {
  if (!answer.sign) return { code: 3, line: `OWNER_PLAYS NOT KNOWN: ${answer.problem}`, notes: [] };
  const { since, shell, copy, looked, quiet, seen, lock, connections } = answer.sign;
  const place = `~/${SIGN.join('/')}`;
  const seconds = n => `${Math.floor(n)} s`;
  const blind = seen.some(([words]) => /^the process list gave no answer/.test(words));
  const notes = [
    `LOOKED AT there: the sign at its one place (${place}), read in two ways (the file, and a shell)${copy === null ? '' : `, and its copy in the folder of the tools of this call (${copy ? 'there' : 'none'})`}; `
      + `${blind ? 'NOT the whole time the process list (no answer)' : 'the process list: Gradle, test tiers of run-tests.js, calls of remote-android.js and remote-run.js, checkouts of git'}; the ONE lock of the test runs there; `
      + `${lock === 'seen' ? 'the lock of remote-run.js in its clone' : `NOT the lock of remote-run.js (${lock === 'no clone' ? '"repo" of the settings is no clone there' : 'the settings of this call name no clone, "repo"'})`}`,
    'NOT SEEN: a test run that starts after this look with a program that does not look at the sign (a test that somebody starts by hand there, a remote-run.js from before work order 156); a program with another name',
  ];
  const tcp = `${connections === null ? 'an unknown number of' : connections} TCP connections`;
  const found = seen.map(([words, ago]) => `${words}${ago < 1 ? '' : ` (not seen in the last ${seconds(ago)})`}`).join('; ');
  const says = (code, line) => ({ code, line, notes });
  if (!['there', 'none'].includes(shell) || (shell === 'there') !== Boolean(since)) return says(3, `OWNER_PLAYS NOT KNOWN: two ways to read the sign at ${place} do not agree (the file: ${since ? `since ${since}` : 'none'}; a shell: ${shell || 'no answer'})`);
  if (!since) return says(asked === 'on' ? 3 : 0, `OWNER_PLAYS OFF: test runs can start there. ${found ? `There now: ${found}. ` : ''}${tcp}${copy ? `. A copy of the sign is in the folder of the tools of this call (since ${copy}): calls with these settings are refused` : ''}`);
  if (found && !(quiet >= QUIET)) return says(3, `OWNER_PLAYS ON since ${since}, but NOT FREE. Seen in a look of ${seconds(looked)}: ${found}. ${tcp}. This command ends nothing there: a run of remote-android.js ends itself, for all else wait, then look again (--owner-plays status)`);
  if (!(quiet >= QUIET)) return says(3, `OWNER_PLAYS ON since ${since}, but NOT KNOWN if the machine is free: the look had ${seconds(quiet)} without a test run, and ${QUIET} s are necessary. ${tcp}`);
  return says(asked === 'off' ? 3 : 0, `OWNER_PLAYS ON since ${since}: no test run was there for ${seconds(quiet)} in a row${found ? ` (before: ${found})` : ''}, and no Android test run starts. ${tcp}`);
}

// ---- the call --------------------------------------------------------------------------------------------------------------------
/** The worktree of the caller: people start the program of another worktree too. From outside of this repository: the worktree of this file. */
function callersFolder(from = process.cwd()) {
  const at = folder => git(['-C', folder, 'rev-parse', '--path-format=absolute', '--show-toplevel', '--git-common-dir']).stdout.trim().split('\n');
  const [top, common] = at(from);
  return common && common === at(ROOT)[1] ? top : ROOT;
}

/** How many uncommitted files are not in the run: those of the worktree of the named branch, else those of the caller when its HEAD is the commit. A trial commit on top of HEAD can hold the
 *  uncommitted files, so nothing is said about it. */
function uncommittedFiles(name, commit, folder) {
  const branch = `branch refs/heads/${name.replace(/^refs\/heads\//, '')}`;
  const named = git(['worktree', 'list', '--porcelain']).stdout.split('\n\n').map(text => text.split('\n')).find(lines => lines.includes(branch));
  const tree = named ? named[0].replace(/^worktree /, '') : git(['-C', folder, 'rev-parse', 'HEAD']).stdout.trim() === commit ? folder : '';
  if (!tree) return 0;
  const status = git(['-C', tree, '--no-optional-locks', 'status', '--porcelain']);   // no lock: it can be the folder of another agent
  return status.status === 0 ? status.stdout.split('\n').filter(Boolean).length : 'an unknown number of';
}

function readSettings(given, env = process.env) {
  const file = given || env.REMOTE_RUN_CONFIG || path.join(git(['rev-parse', '--path-format=absolute', '--git-common-dir']).stdout.trim(), 'info', 'remote-run.json');
  let data;
  try { data = JSON.parse(fs.readFileSync(file, 'utf8')) || {}; } catch (error) { throw new Refused(`no settings of the second machine in ${file} (${error.code || error.message}); see docs/shared-harness/SECOND-MACHINE-ANDROID.md`); }
  const { host, android = FOLDER, ssh = ['ssh'] } = data;   // ssh: the program with options of its own (the tests put a stand-in here)
  if (typeof host !== 'string' || !/^[A-Za-z0-9_][A-Za-z0-9_.@-]*$/.test(host)) throw new Refused(`${file}: "host" must be an entry of the ssh configuration`);
  if (typeof android !== 'string' || !/^[A-Za-z0-9_./][A-Za-z0-9_./+-]*$/.test(android) || android.split('/').includes('..')) throw new Refused(`${file}: "android" must be a folder there (letters, digits and _ . / + - only)`);
  if (!Array.isArray(ssh) || !ssh.length || ssh.some(word => typeof word !== 'string' || /["\r\n]/.test(word))) throw new Refused(`${file}: "ssh" must be a program and its options`);
  const repo = typeof data.repo === 'string' && /^(?!-)[A-Za-z0-9_./~+-]+$/.test(data.repo) && !data.repo.split('/').includes('..') ? data.repo : '';   // the clone of remote-run.js: only `--owner-plays` looks at its lock
  return { host, android, repo, ssh: [...ssh, ...SSH_OPTIONS] };
}

/** The command line for the second machine. The agent goes along compressed, without its comments and without the part that this call does not need: the ssh of Git for Windows cuts a
 *  command at 8,192 characters. OWNER_PLAYS: this program looks at the sign by itself. env.sh there stops each older copy of it. The last word `owner-plays` tells a look from a run in the
 *  process list there. */
function commandThere(settings, asked) {
  const source = fs.readFileSync(__filename, 'utf8').replace(/\r\n/g, '\n');
  const other = asked.sign ? 'run' : 'sign';
  const agent = source.slice(source.indexOf('// <agent>'), source.indexOf('// </agent>')).replace(new RegExp(`^// <${other}>\\n[\\s\\S]*?^// </${other}>\\n`, 'gm'), '')
    .replace(/^ *\/\*\*[\s\S]*?\*\/\n/gm, '').replace(/ {3}\/\/ .*$/gm, '').replace(/^\/\/ .*\n/gm, '');
  const text = `${agent}\n${asked.sign ? 'sign' : 'agent'}(${JSON.stringify(asked)}).then(code => process.exit(code), error => { console.error(error); process.exit(1); });`;
  const command = `cd ${settings.android} && OWNER_PLAYS=asked && . ./env.sh && exec "$NODE" -e 'eval(require("zlib").gunzipSync(Buffer.from("${zlib.gzipSync(text, { level: 9 }).toString('base64')}", "base64")).toString())'${asked.sign ? ' owner-plays' : ''}`;
  if (command.length > 8000) throw new Refused(`the program for the second machine is too long for one command of ssh (${command.length} characters)`);
  return command;
}

/** One call over ssh: {answer, output}. The answer is {problem: why} when no result of this call came. plan: the planned tests. */
function callAgent(settings, asked, options, plan = []) {
  return new Promise(resolve => {
    const child = spawn(settings.ssh[0], [...settings.ssh.slice(1), settings.host, commandThere(settings, asked)], { stdio: ['pipe', 'pipe', 'pipe'], windowsHide: true });
    const lines = [];
    let [result, sign, ended, refused, late, rest, started] = [null, null, null, '', false, '', false];
    const take = line => {
      const mine = line.startsWith(`${MARK} ${asked.nonce} `) && /^(\w+) (.*)$/.exec(line.slice(MARK.length + asked.nonce.length + 2));   // a line of another call is normal output
      if (!mine) { lines.push(line); console.log(line); return; }
      let data;
      try { data = JSON.parse(mine[2]); } catch (_) { return; }   // half a line is no answer
      if (mine[1] === 'result') result = data;
      else if (mine[1] === 'sign') sign = data;
      else if (mine[1] === 'ended') ended = data;
      else if (mine[1] === 'refused') refused = String(data.why);
      else if (mine[1] === 'waiting') console.log(`REMOTE_ANDROID waits: ${data.why}`);
      else if (mine[1] === 'start') {
        console.log(`REMOTE_ANDROID started there (${data.platform}, JDK ${data.jdk}, ${data.load}); connection: process ${child.pid} here`);
        started = true;
        endAfter(options.limitMin);
      }
    };
    child.stdout.setEncoding('utf8');
    child.stdout.on('data', chunk => { const parts = (rest + chunk).split(/\r?\n/); rest = parts.pop(); parts.forEach(take); });
    child.stderr.on('data', chunk => process.stderr.write(chunk));
    child.stdin.on('error', () => { /* the end of ssh tells */ });
    const beat = setInterval(() => child.stdin.write('.\n'), options.beatSec * 1000);
    // The agent holds the limit by itself and says which test ran. This is the second guard, a fifth later: the end of the input stops the run there; then our own ssh, by its handle
    let limit = null;
    const endAfter = minutes => {
      clearTimeout(limit);
      limit = setTimeout(() => { late = true; clearInterval(beat); child.stdin.end(); setTimeout(() => child.kill(), 40000).unref(); }, minutes * 1.2 * 60000);
    };
    endAfter(options.waitMin + options.limitMin);
    const finish = why => {
      clearInterval(beat); clearTimeout(limit);
      if (rest) take(rest);
      rest = '';
      let answer = sign ? { sign } : ended ? endedThere(ended, plan) : { problem: late ? (started ? `no result within ${options.limitMin} minutes (--limit)` : `no start there within ${options.waitMin + options.limitMin} minutes (--wait and --limit)`) : refused ? `the second machine refused: ${refused}` : `the connection ended before the result came (ssh: ${why})` };
      if (result) try { answer = JSON.parse(zlib.gunzipSync(Buffer.from(String(result.gz), 'base64'))); } catch (error) { answer = { problem: `the result is damaged (${error.message})` }; }   // gzip has its own check sum
      resolve({ answer, output: lines.join('\n') });
    };
    child.on('error', error => finish(error.message));
    child.on('close', (code, signal) => finish(signal || `exit ${code}`));
  });
}

function parse(argv) {
  const o = { commit: '', build: false, config: '', sign: '', waitMin: 10, limitMin: 5, beatSec: 10, silenceSec: 60, lookMs: 10, most: MOST, quietSec: QUIET, direct: false };
  const numbers = { '--wait': 'waitMin', '--limit': 'limitMin', '--beat': 'beatSec', '--silence': 'silenceSec', '--look': 'lookMs', '--most': 'most', '--quiet': 'quietSec' };   // the last five: tests only
  for (let n = 0; n < argv.length; n++) {
    const arg = argv[n];
    if (arg === '--build') o.build = true;
    else if (arg === '--direct') o.direct = true;
    else if (arg === '--owner-plays') o.sign = argv[++n] || 'nothing';
    else if (arg === '--config' || numbers[arg]) {
      const value = argv[++n];
      if (!value || value.startsWith('--') || (numbers[arg] && !/^\d+(\.\d+)?$/.test(value))) throw new Refused(`${arg} needs a ${numbers[arg] ? 'number' : 'file'}`);
      o[numbers[arg] || 'config'] = numbers[arg] ? Number(value) : value;
    } else if (arg.startsWith('-') || o.commit) throw new Refused(`unknown argument ${arg}`);
    else o.commit = arg;
  }
  if (o.sign && (!['on', 'off', 'status'].includes(o.sign) || o.commit || o.build)) throw new Refused('--owner-plays needs on, off or status, and no commit');
  if (o.most > MOST) throw new Refused(`--most: ${MOST} at most`);
  return o;
}

async function main(argv) {
  const o = parse(argv);
  const settings = readSettings(o.config);
  const nonce = crypto.randomBytes(8).toString('hex');
  if (o.sign) {
    const { code, line, notes } = judgeSign(o.sign, (await callAgent(settings, { nonce, sign: o.sign, waitSec: o.quietSec + Math.min(25, o.waitMin * 60), quietSec: o.quietSec, repo: settings.repo }, o)).answer);
    for (const note of [...notes, line]) console.log(note);
    return code;
  }
  const folder = callersFolder();
  const commit = git(['-C', folder, 'rev-parse', '--verify', '--quiet', `${o.commit || 'HEAD'}^{commit}`]).stdout.trim();
  if (!/^[0-9a-f]{40}$/.test(commit)) throw new Refused(`${o.commit || 'HEAD'} is not a commit of this repository`);
  const plan = plannedTests(commit);
  const asked = { commit, build: o.build, plan, ...permittedSkips(commit, plan) };
  const name = (o.commit && o.commit !== 'HEAD' ? o.commit : git(['-C', folder, 'branch', '--show-current']).stdout.trim()).replace(/^(refs\/heads\/)?(wo\/)?/, '').replace(/[^A-Za-z0-9_-]+/g, '-').replace(/^-+|-+$/g, '').slice(0, 40) || 'run';
  if (!o.direct) return spawnSync(process.execPath, [path.join(__dirname, 'watch-job.js'), `remote-android-${name}`, '--', process.execPath, __filename, ...argv, '--direct'], { stdio: 'inherit' }).status ?? 3;
  asked.uncommitted = uncommittedFiles(o.commit, commit, folder);
  console.log(`REMOTE_ANDROID ${commit} (${name})${notInIt(asked)}: ${plan.length} tests planned, ${asked.skips.size} of them on the list of permitted skips ${asked.list}${o.build ? '; and the debug APK' : ''}`);
  const program = settings.ssh.map(word => `"${word.replace(/\\/g, '/')}"`).join(' ');
  // nothing goes there while the owner plays: this look comes before the first byte of the commit. The one place of the sign first, then the copy in the folder of the tools. The agent looks again
  const receive = `{ for f in "$HOME/${SIGN.join('/')}" ${settings.android}/${SIGN[1]}; do [ ! -e "$f" ] || { echo "the owner plays through this machine since $(cat "$f")" >&2; exit 1; }; done; } && git-receive-pack`;
  const sent = git(['push', '--quiet', `--receive-pack=${receive}`, `${settings.host}:${settings.android}/repo.git`, `+${commit}:refs/remote-android/${name}`], { env: { ...process.env, GIT_SSH_COMMAND: program, GIT_SSH_VARIANT: 'ssh', GIT_TERMINAL_PROMPT: '0' } });
  const plays = sent.status !== 0 && /^the owner plays through this machine.*/m.exec(String(sent.stderr));
  const { answer, output } = sent.status === 0 ? await callAgent(settings, { nonce, commit, build: o.build, waitMin: o.waitMin, limitMin: o.limitMin, silenceSec: o.silenceSec, lookMs: o.lookMs, most: o.most }, o, plan)
    : { answer: { problem: plays ? `the second machine refused: ${plays[0].trim()}` : `the commit could not be sent (git push, exit ${sent.status}: ${String(sent.stderr).trim().split(/\r?\n/).pop()})` }, output: '' };
  const verdict = judge(asked, answer, output);
  const why = t => (t.status === 'skipped' ? asked.skips.get(t.key) || 'NOT on the list of permitted skips' : t.message);
  for (const t of verdict.tests) if (t.status !== 'passed') console.log(`${t.status.toUpperCase()} ${t.key}${why(t) ? `: ${why(t)}` : ''}`);
  if (verdict.tests.length) for (const key of verdict.lacking) console.log(`NO RESULT ${key}`);   // without any result this is the whole plan: the report has it
  for (const key of verdict.other) console.log(`NOT PLANNED ${key}`);
  if (answer.load) console.log(`LOAD there: ${answer.load.join('; at the end ')}; TCP connections at most ${answer.tcp.most} (above ${o.most} a run ends itself)`);
  if (answer.ended) for (const line of answer.ended.stack.slice(0, 60)) console.log(`STACK ${line}`);
  if (answer.ended && answer.ended.marks.length) console.log(`THE END there, from the decision: ${answer.ended.marks.map(([ms, text, count]) => `+${ms} ms ${text} (${count === null ? 'no number of' : count} connections)`).join('; ')}`);
  if (answer.apk) console.log(`APK there: ${answer.apk.bytes} bytes, SHA-256 ${answer.apk.sha256} (signed with the debug key of that machine: never for the phone)`);
  const results = path.join(path.dirname(require('./watch-job.js').jobsDir()), 'results');
  const report = path.join(results, `remote-android-${commit.slice(0, 12)}-${new Date().toISOString().replace(/[-:]/g, '').replace(/\..*/, '')}-${process.pid}.json`);
  const { xml, ...rest } = answer;
  fs.mkdirSync(results, { recursive: true });
  const { code, line, tests, lacking, other } = verdict;
  fs.writeFileSync(report, JSON.stringify({ schema: 1, asked: { ...asked, plan: plan.length, skips: Object.fromEntries(asked.skips) }, code, line, ...rest, tests, lacking, other }, null, 1));
  console.log(`REPORT: ${report}`);
  console.log(line);
  return code;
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
module.exports = { testsOf, planOf, plannedTests, readSkips, permittedSkips, readResults, judge, testsInDump, endedThere, judgeSign, gradleArgs, gradleMissing, familyOf, takeLock, holder, ownerPlays, callersFolder, uncommittedFiles, readSettings, parse, commandThere, Refused, SKIPS, SIGN, MOST, QUIET };
