/*
Status: COMPLETE
Purpose: Dry test (work order 99, issue #69) of the refusal of a kill by image name or by a pattern in pre-tool-use-guard.js. The command texts are only
         given to the guard as text; nothing is executed. It does not depend on the repository folder, so it also runs in a builder worktree.
Usage: node .codex/hooks/test-kill-guard.js
Readers: Harness maintainers and independent reviewers.
Source of truth: KILL_BY_NAME in pre-tool-use-guard.js.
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

const REFUSED = [
  'taskkill //F //IM node.exe',
  'taskkill /F /IM node.exe',
  'taskkill.exe /im python.exe /f',
  'taskkill -f -im node.exe',
  'taskkill /F /FI "IMAGENAME eq node.exe"',
  'cmd /c "taskkill /F /IM node.exe"',
  'npm test; taskkill /f /im node.exe',
  'pkill node',
  'pkill -f run-tests',
  'killall node',
  'Stop-Process -Name node -Force',
  'Stop-Process -n node',
  'powershell -Command "Get-Process node | Stop-Process -Force"',
  'gps node | kill',
  'wmic process where "name=\'node.exe\'" delete',
  'wmic process where "commandline like \'%pi%\'" call terminate',
  'Get-CimInstance Win32_Process -Filter "name=\'node.exe\'" | Invoke-CimMethod -MethodName Terminate',
  'kill $(pgrep node)',
  'kill -9 `pidof node`',
  'pgrep -f node | xargs kill',
  // review 99: ordinary spellings that the first list let through
  'Get-Process node | ForEach-Object { Stop-Process -Id $_.Id -Force }',
  'Stop-Process -Id (Get-Process node).Id -Force',
  '(Get-Process node).Kill()',
  'Stop-Process -ProcessName node',
  'Stop-Process -InputObject (Get-Process node)',
  'ps node | kill',
  '$p = Get-Process node\n$p | Stop-Process',
  'Get-Process | Where-Object { $_.Name -eq "node" } | Stop-Process',
  "Get-CimInstance Win32_Process | Where-Object { $_.Name -eq 'node.exe' } | ForEach-Object { Stop-Process -Id $_.ProcessId }",
  "ps aux | grep node | awk '{print $2}' | xargs kill -9",
  'for p in $(pgrep node); do kill $p; done',
  'pids=$(pgrep -f node); kill $pids',
  'pgrep node | while read p; do kill $p; done',
  "tasklist | grep node | awk '{print $2}' | xargs taskkill //F //PID",
  'tskill node',
  'npx fkill node',
  'npx kill-port 3000',
  'taskkill /F "/IM" node.exe',
  'python -c "import psutil; [p.kill() for p in psutil.process_iter() if p.name() == \'node.exe\']"',
  // work order 109 (issue 72, review 99 round 2): a process ID taken from a pipeline variable, and a command substitution of a task list
  'Get-Process | Where-Object { $_.Name -eq "node" } | ForEach-Object { Stop-Process -Id $_.Id -Force }',
  'Get-Process | ? Name -eq node | % { Stop-Process -Id $_.Id }',
  'Get-Process | Where-Object { $_.Name -eq "node" } | % { Stop-Process -Id $_.Id -Force }',
  'Stop-Process -Id (Get-Process | ? Name -eq node).Id',
  'Stop-Process -Id (Get-Process -Name node).Id',
  'gps | where Name -eq node | foreach { kill $_.Id }',
  'kill $(tasklist | grep node | awk \'{print $2}\')',
  "taskkill //F //PID $(tasklist | grep node | awk '{print $2}')",
  "for p in $(ps aux | grep node | awk '{print $2}'); do kill -9 $p; done",
  "ps -W | grep node | awk '{print $1}' | while read p; do taskkill //PID $p //F; done",
  "wmic process where \"name='node.exe'\" get processid | xargs -n1 taskkill /F /PID",
  'npx fkill-cli node',
  "python -c \"import os,subprocess; [os.kill(int(l.split()[1]),9) for l in subprocess.check_output('tasklist').decode().splitlines() if 'node' in l]\"",
  // review 109 L6: same class, still passed before
  'tasklist /FO CSV | ConvertFrom-Csv | % { Stop-Process -Id $_.PID }',
  'tasklist | ForEach-Object { taskkill /PID 1 }',
  'for /f "tokens=2" %a in (\'tasklist\') do taskkill /PID %a /F',
  "python -c \"import subprocess; subprocess.run(['taskkill','/F','/IM','node.exe'])\""
];

const ALLOWED = [
  'taskkill /PID 1234 /T /F',
  'taskkill //PID 1234 //T //F',
  'Stop-Process -Id 1234',
  'Get-Process -Id 1234 | Stop-Process',
  'kill 1234',
  'kill -9 1234',
  'wmic process where "processid=1234" delete',
  'wmic process where "name=\'node.exe\'" get commandline',
  'Get-Process node',
  'tasklist /FI "IMAGENAME eq node.exe"',
  'node docs/shared-harness/run-tests.js --changed',
  'git status --short',
  'ps aux | grep node',
  'pgrep -fl node',
  'tskill 1234',
  'npx fkill 1234',
  'Get-CimInstance Win32_Process -Filter "ProcessId=1234"',
  'Get-CimInstance Win32_Process | Select-Object ProcessId,CommandLine',
  'Get-Process -Name node | Select-Object Id,Path',
  'python -c "import psutil; print(psutil.cpu_count())"',
  'git log --oneline',
  // work order 109: the ways to look and to kill by number that the wider patterns must not catch
  'Get-Process -Id 1234 | Stop-Process',
  'Get-Process -Id 1234; Stop-Process -Id 1234',
  'Stop-Process -Id $childPid',
  'Stop-Process -Id 1234 -Force',
  'tasklist | grep node; taskkill //PID 1234 //T //F',
  'tasklist | findstr node',
  'ps -W | grep node',
  'ps aux | grep node | awk \'{print $2}\'',
  "wmic process where \"name='node.exe'\" get processid",
  'kill $(cat child.pid)',
  'npx fkill-cli 1234',
  'python -c "import os; os.kill(1234, 9)"',
  // review 109 L6: look first and kill by number in ONE command with a word that only looks like a loop or a list
  'echo "$(ps -p 1234 -o args=)"; kill 1234',
  'ps -ef | grep run-tests; kill 1234; while kill -0 1234 2>/dev/null; do sleep 1; done',
  'tasklist | grep node; echo "wait for the end"; taskkill //PID 1234 //F',
  "python -c \"import subprocess; subprocess.run(['taskkill','/PID','1234','/F'])\"",
  'for /f %a in (pids.txt) do taskkill /PID %a /F'
];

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
