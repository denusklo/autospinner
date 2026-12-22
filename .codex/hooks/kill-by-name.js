/*
Status: COMPLETE
Purpose: The ONE list of commands that end a process by image name or by a pattern (work order 99, issue #69; work order 111, issue #76), read by the Codex hook
         (pre-tool-use-guard.js) and by the pi extension .pi/extensions/no-kill-by-name. It has no dependency and no side effect.
Readers: Codex hook runtime, pi extension, harness maintainers, and reviewers.
Source of truth: this file. Tests: test-kill-guard.js (Codex hook) and .pi/extensions/no-kill-by-name/test-logic.js (the same table of refused and allowed commands).
*/
'use strict';

// Work order 99 (issue #69). On 2026-12-20 a builder ended every process with the image name of the JavaScript runtime and with it every agent session on the
// machine. An agent ends only a process ID that it started in this session, after reading its command line; never by image name or by a pattern that can match
// another agent. The text of the whole command is checked, so a command that only talks about these words (an echo, a grep) is refused too: a known false positive.
const NOT_BY_ID = '(?![^\\r\\n]*\\bprocessid\\s*=)';
// Pieces of the patterns below. A Get-Process (or gps) with a NAME is any Get-Process whose first argument is not an option except -Name or -ProcessName; a verb is any way to end a process.
const PS_BY_NAME = '\\b(?:get-process|gps)\\s+(?:-(?:name|processname)\\s+)?[^\\s|;&()\\-]';
const PS_VERB = '(?:\\b(?:stop-process|spps|kill|taskkill)\\b|\\.\\s*kill\\s*\\()';
const KILL_BY_NAME = [
  ['taskkill by image name (/IM)', /\btaskkill(?:\.exe)?\b[^\r\n;&|]*(?:^|\s)["']?[/\\-]{1,2}im["']?(?=\s|$)/i],
  ['taskkill by filter (/FI)', /\btaskkill(?:\.exe)?\b[^\r\n;&|]*(?:^|\s)["']?[/\\-]{1,2}fi["']?(?=\s|$)/i],
  ['pkill or killall (they match by name or pattern)', /\b(?:pkill|killall)(?:\.exe)?\b/i],
  ['tskill, fkill or kill-port by name or port', /\b(?:tskill(?:\.exe)?|fkill(?:-cli)?)\s+(?!\d+\b)\S|\bkill-port\b/i],
  ['kill of a pgrep, pidof, ps, tasklist or wmic result (command substitution)', /\b(?:kill|taskkill(?:\.exe)?)\b[^\r\n;&|]*(?:\$\(|`)\s*(?:pgrep|pidof|ps|tasklist|wmic|get-process)\b/i],
  ['task list in a command substitution together with kill or taskkill (loop over a list of processes)', /^(?=[\s\S]*(?:\$\(|`)\s*(?:pgrep|pidof|ps(?!\s+-p\s+\d)|tasklist|wmic|get-process|gps)\b)[\s\S]*\b(?:kill|taskkill)\b/i],
  ['ps, tasklist or wmic list piped into a loop or xargs that ends processes (work order 109)', /\b(?:ps|tasklist|wmic)\b[^\r\n]*\|[^\r\n]*\b(?:while\s+read|xargs|for\s+\w+\s+in|foreach(?:-object)?)\b[\s\S]*\b(?:kill|taskkill)\b/i],
  ['tasklist, ps or wmic list piped into ForEach-Object or % that stops processes (review 109 L6)', /\b(?:ps|tasklist|wmic)\b[^\r\n]*\|[^\r\n]*(?:foreach(?:-object)?|%)\s*\{[^}]*\b(?:stop-process|spps|kill|taskkill)\b/i],
  ['cmd for /f over a task list that runs taskkill (review 109 L6)', /\bfor\s+\/f\b[^\r\n]*\bin\s*\(\s*['"`]?\s*(?:tasklist|wmic|ps|get-process)\b[^\r\n]*\bdo\b[^\r\n]*\btaskkill\b/i],
  ['taskkill by image name in an argument list (python subprocess, review 109 L6)', /['"]taskkill(?:\.exe)?['"]\s*,[^\]\r\n]*['"][/\\-]{1,2}(?:im|fi)['"]/i],
  ['os.kill or Process.Kill over a task list (python, node)', /^(?=[\s\S]*\b(?:tasklist|pgrep|psutil|get-process)\b)[\s\S]*\bos\.kill\s*\(/i],
  ['pgrep or pidof together with kill (pipe, loop or variable)', /^(?=[\s\S]*\b(?:pgrep|pidof)\b)[\s\S]*\bkill\b/i],
  ['ps, tasklist or grep result piped to kill or taskkill', /\b(?:ps|tasklist)\b[^\r\n;&]*\|[^\r\n;&]*\b(?:kill|taskkill)\b/i],
  ['Stop-Process by name (-Name or -ProcessName)', /\b(?:stop-process|spps)\b[^\r\n;&|]*\s-(?:n(?:a(?:m(?:e)?)?)?|pr\w*)\b/i],
  ['Get-Process with a name together with Stop-Process, kill or .Kill()', new RegExp(`^(?=[\\s\\S]*${PS_BY_NAME})[\\s\\S]*${PS_VERB}`, 'i')],
  // Work order 109 (issue #72): the old exception (any ` -id` in the text) opened `Get-Process | Where-Object {...} | ForEach-Object { Stop-Process -Id $_.Id }` and
  // `Stop-Process -Id (Get-Process | ? Name -eq node).Id`: a process ID taken from a pipeline variable is a kill by name. Now only a Get-Process that is itself asked
  // by ID (`Get-Process -Id 1234`) is exempt; every other Get-Process (a name, no argument, a pipe) together with a verb is refused.
  ['Get-Process (not asked by -Id) together with Stop-Process, kill or .Kill()', /^(?=[\s\S]*\b(?:get-process|gps)\b(?!\s+-id\b))[\s\S]*(?:\b(?:stop-process|spps|kill)\b|\.\s*kill\s*\()/i],
  ['ps alias with a name piped to kill', /\bps\s+[^\s|;&\-][^\r\n;&]*\|[^\r\n;&]*\bkill\b/i],
  ['wmic process delete or terminate by condition', new RegExp(`\\bwmic\\b[^\\r\\n]*\\bwhere\\b${NOT_BY_ID}[^\\r\\n]*\\b(?:delete|call\\s+terminate)\\b`, 'i')],
  ['CIM or WMI process listed and ended (Terminate, Remove-CimInstance, Stop-Process, kill)', new RegExp(`^(?=[\\s\\S]*\\b(?:get-ciminstance|get-wmiobject|gcim|gwmi)\\b[^\\r\\n]*\\bwin32_process\\b)(?![\\s\\S]*\\bprocessid\\s*=)[\\s\\S]*(?:\\b(?:remove-ciminstance|remove-wmiobject|invoke-cimmethod|invoke-wmimethod|terminate|stop-process|spps|kill|taskkill)\\b|\\.\\s*kill\\s*\\()`, 'i')],
  ['psutil process listed and killed or terminated', /^(?=[\s\S]*\bpsutil\b)[\s\S]*\.\s*(?:kill|terminate)\s*\(/i]
];
const KILL_CORRECTIVE = 'kill only a process ID that you started in this session, after reading its command line (for example taskkill /PID n /T /F or kill n); look first (a list of processes is one command), then send the kill by number as a second command, never in the same command as the list; a hung test waits for its own time limit. A command that only NAMES one of these words (a grep, an echo, a commit message) is refused too: write such text with the write tool, or split the word';

// Work order 111, round 2 (review 111 M1): ONE named exception. The phone operator stops the screen recorder ON THE DEVICE with
//   adb [-s SERIAL] shell pkill -2 screenrecord      (also -INT and -SIGINT; also the quoted form adb shell "pkill -2 screenrecord")
// That process runs on the phone, so it cannot be another agent of this machine. ONLY this exact argument of one adb shell call is removed from the text before the
// patterns run; the rest of the command is checked as before. So `adb shell pkill -2 screenrecord; pkill node`, a pkill on the PC, `adb shell pkill -f x`, `adb shell
// "pkill -2 screenrecord; pkill x"` and every other kill by name inside adb shell stay refused. Only blanks and tabs may stand between the words (a newline would make
// pkill a command of the PC); after the recorder name only the end of the command, a separator (; & | newline) or a redirect to /dev/null or 2>&1 may follow.
const ADB_SERIAL = '[\\w.:$\\{\\}"\'-]+';
const ADB_RECORDER_STOP = new RegExp(
  `(?<![\\w.-])adb(?:\\.exe)?(?:[ \\t]+-s[ \\t]+${ADB_SERIAL})?[ \\t]+shell[ \\t]+(?:pkill[ \\t]+-(?:2|INT|SIGINT)[ \\t]+screenrecord|(["'])[ \\t]*pkill[ \\t]+-(?:2|INT|SIGINT)[ \\t]+screenrecord[ \\t]*\\1)` +
  '(?:[ \\t]+(?:2>/dev/null|>/dev/null|2>&1))*(?=[ \\t]*(?:$|[;&|\\r\\n]))', 'g');

// The first label that matches the whole command text (less the one exception above), or null.
function findKillByName(command) {
  if (typeof command !== 'string') return null;
  // A word, not a blank (review 111 L1; work order 115): a pattern that needs a word after its program name (`fkill`, `tskill`) must still see an argument when the
  // exception text is the ONLY argument of that program (`fkill adb -s node shell ...` is a kill of every `node` process).
  const text = command.replace(ADB_RECORDER_STOP, ' RECORDER_STOP_OK ');
  for (const [label, pattern] of KILL_BY_NAME) if (pattern.test(text)) return label;
  return null;
}

// The reason text without a prefix: what is refused and why (the Codex hook and the pi extension add their own prefix).
function killReason(label) {
  return `${label} is never allowed (a process is ended by its process ID only; issue 69)`;
}

// The table of command texts that the list must refuse and must let pass (kill-guard-cases.js): read by BOTH tests. Loaded on the first call, never by the hook.
function cases() {
  return require('./kill-guard-cases.js');
}

module.exports = { KILL_BY_NAME, KILL_CORRECTIVE, findKillByName, killReason, cases };
