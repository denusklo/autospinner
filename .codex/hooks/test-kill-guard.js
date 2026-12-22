/*
Status: COMPLETE
Purpose: Dry test (work order 99, issue #69) of the refusal of a kill by image name or by a pattern in pre-tool-use-guard.js. The command texts are only
         given to the guard as text; nothing is executed. It does not depend on the repository folder, so it also runs in a builder worktree.
Usage: node .codex/hooks/test-kill-guard.js
Readers: Harness maintainers and independent reviewers.
Source of truth: KILL_BY_NAME in kill-by-name.js (moved there in work order 111); the table of command texts is kill-guard-cases.js.
*/
'use strict';

const assert = require('assert');
const path = require('path');
const { spawnSync } = require('child_process');
const guard = require('./pre-tool-use-guard.js');

const payload = command => ({ hook_event_name: 'PreToolUse', cwd: process.cwd(), tool_name: 'Bash', tool_input: { command } });
const denied = command => {
  const result = guard.evaluate(payload(command));
  return result && result.hookSpecificOutput && result.hookSpecificOutput.permissionDecision === 'deny' ? result.hookSpecificOutput.permissionDecisionReason : null;
};

const { REFUSED, ALLOWED } = require('./kill-by-name.js').cases();   // the same table for the pi extension test (work order 111)

let failures = 0;
const check = (name, fn) => {
  try { fn(); console.log(`ok   ${name}`); } catch (error) { failures += 1; console.log(`FAIL ${name}: ${error.message}`); }
};

for (const command of REFUSED) {
  check(`refused: ${command}`, () => {
    const reason = denied(command);
    assert.ok(reason, 'the guard let the command through');
    assert.match(reason, /Corrective next step:.*process ID that you started/);
    assert.match(reason, /issue 69/);
    assert.match(reason, /only NAMES one of these words .* is refused too/);   // review 99: the text says that a grep or an echo is refused too
    assert.match(reason, /look first \(a list of processes is one command\), then send the kill by number as a second command, never in the same command as the list/);   // work order 109: the text says what to do instead
  });
}
for (const command of ALLOWED) {
  check(`allowed: ${command}`, () => {
    const reason = denied(command);
    assert.strictEqual(reason, null, `refused: ${reason}`);
  });
}

check('end to end: the hook process denies a kill by image name and lets a kill by process ID pass', () => {
  const run = command => spawnSync(process.execPath, [path.join(__dirname, 'pre-tool-use-guard.js')], { input: JSON.stringify(payload(command)), encoding: 'utf8' });
  const bad = run('taskkill /F /IM node.exe');
  assert.strictEqual(bad.status, 0);
  assert.strictEqual(JSON.parse(bad.stdout).hookSpecificOutput.permissionDecision, 'deny');
  const good = run('taskkill /PID 1234 /T /F');
  assert.strictEqual(good.status, 0);
  assert.strictEqual(good.stdout.trim(), '');
});

check('the list names every form of the issue: taskkill /IM, pkill, killall, Stop-Process -Name, wmic delete', () => {
  const labels = guard.KILL_BY_NAME.map(([label]) => label).join('|');
  for (const word of ['taskkill by image name', 'pkill or killall', 'Stop-Process by name', 'wmic process delete']) assert.ok(labels.includes(word), word);
});

console.log(failures ? `KILL_GUARD_TESTS FAIL ${failures}` : `KILL_GUARD_TESTS PASS ${REFUSED.length + ALLOWED.length + 2}`);
process.exit(failures ? 1 : 0);
