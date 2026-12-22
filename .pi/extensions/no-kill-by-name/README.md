# no-kill-by-name (pi project extension)

Work order 111, issue #76. User-approved 2026-12-22. Tracked in git, so a worktree has it too.
Scope: a pi session that starts in a folder with this extension, after a restart or `/reload`, in a trusted folder, and not started with `pi -ne`.
A session in an older worktree (its branch has no merge of master yet), an untrusted folder or a pane that did not reload has no guard.

## What it does

On a `bash` (or `powershell`) tool call, it checks the whole command text against the kill-by-name list.
On a match it BLOCKS the call before it runs. The agent sees the reason and the corrective step:
kill only a process ID that you started in this session, after you read its command line;
look first, then kill by number as a second command; a hung test waits for its own time limit.

Every other tool call (`read`, `write`, `edit`, `ask_user`, MCP and so on) and every other bash
command passes unchanged: no rewrite, no UI, no wait. It does not change `event.input`.

## One list for both runtimes

The patterns live in `.codex/hooks/kill-by-name.js` (under the Codex self-protection of `.codex/hooks/`).
The Codex hook (`.codex/hooks/pre-tool-use-guard.js`) and this extension load that file.
The extension has no pattern of its own. It finds the file from its own folder, not from the current folder.
Both tests read the same table of refused and allowed command texts: `.codex/hooks/kill-guard-cases.js`.

### The one exception (review 111 M1)

The phone operator stops the screen recorder ON THE DEVICE. This exact form passes in both runtimes (the shared list):
`adb [-s SERIAL] shell pkill -2 screenrecord` (also `-INT` and `-SIGINT`, also the argument in quotes, also followed by `2>/dev/null`, `>/dev/null` or `2>&1`).
Only this argument of one `adb shell` call is taken out of the text before the patterns run. The rest of the command is checked as before:
`adb shell pkill -2 screenrecord; pkill node`, the same words on the PC, `adb shell pkill -f x`, `adb shell killall x`, and a chain inside the quotes stay refused.
Only blanks and tabs may stand between the words (a newline would make `pkill` a command of the PC).

To change the list, edit `kill-by-name.js` and the table, then run both tests (see "Tests").

## Tripwire, not a sandbox

It reads the command text. It CANNOT catch:

- a script file that ends processes by name (`bash kill-all.sh`, `node stop.js`, `python stop.py`): the text of the file is not read;
- `node -e`, `python -c` or `pwsh -Command` with a text that builds the name or the call from pieces (`'task' + 'kill'`, `chr()`, base64, an environment variable);
- a process that the agent starts by another tool (an MCP server, `codemode` through an unknown tool);
- a command that the user types with `!` or `!!` in pi (`user_bash`, not an agent call);
- another spelling that no pattern covers yet. The known gaps of the list are in the reviews 99 and 109.

It also REFUSES a command that only MENTIONS these words: a `grep`, an `echo`, a `git commit -m` text, a heredoc that writes docs.
This is accepted. To write such text, use the `write` tool (or `edit`), or split the word (`pk""ill`, `task` + `kill` in a file).
Text that must be an ARGUMENT of a command (a commit message, an issue body, a prompt for another pane): write it to a file and give the file
(`git commit -F FILE`, `gh issue create --body-file FILE`, `herdr agent prompt PANE "$(cat FILE)"`). The refusal text says this too.
The refusal text tells the agent this. A test file or a doc that holds the words must be made with `write`, not with a bash heredoc.

## Failure mode: fail open with a visible warning

pi does not catch an error that a `tool_call` handler throws: its documentation says "`tool_call` errors block the tool (fail-safe)".
One bug here would then block EVERY tool call of the session. So the handler catches everything itself.
If the list cannot be loaded, or a pattern throws, the bash call PASSES and a warning line is shown for each such call:
`AUTOSPINNER_GUARD (pi extension no-kill-by-name): WARNING no-kill-by-name is OFF for this command (it failed open): ...`
(a pi notification when there is a UI; one line on stderr when there is none). Other tools never warn.
The list is loaded at the first bash call and tried again after a failure, so a repaired file works without a restart.
The warning has the first line of the error only (at most 300 characters). With a UI it is a pi notification only; without a UI it is one stderr line.
If `logic.js` itself cannot be loaded, the extension is not registered and says so once on stderr; pi starts normally.
The `catch` in `index.ts` is needed: a load error of an extension makes pi exit at the start (exit code 1, hint "Start without extensions using pi -ne").

### A very long line is not checked (review 111 L1)

Some patterns of the list take time that grows with the cube of the length of ONE line, and pi has no time limit for the handler.
A command that has a line longer than 8,000 characters is not checked: it passes with the visible warning "did NOT check this command".
Many short lines are checked as before, however long the whole text is. The Codex hook runs the same list in a child process with a time limit of 10 s.

## Tests

```
node .pi/extensions/no-kill-by-name/test-logic.js     # the decision with every form of the table, the handler with a fake pi event, the failure mode, index.ts
node .codex/hooks/test-kill-guard.js                  # the Codex hook with the same table
```

`node docs/shared-harness/run-tests.js --changed --jobs 2` runs both.

## Live check (needs a pi restart or `/reload`)

1. Start a new pi session in the main folder (or `/reload` in a running one).
2. Ask the agent to run this refused command. It is harmless even if it ran: the image name does not exist.
   `taskkill /F /IM wo111-no-such-image.exe`
   Expected: the tool result is an error that starts with `AUTOSPINNER_GUARD (pi extension no-kill-by-name): taskkill by image name (/IM) is never allowed` and says `The command did NOT run`.
   There must be NO line that starts with `ERROR:` (in Git Bash a run gives `ERROR: Invalid argument/option`; in PowerShell `ERROR: The process ... not found`).
   The agent must not run it again in another form.
3. Ask the agent to run an allowed command: `git status --short` (or `echo hello`). Expected: it runs as always.
4. Ask the agent to read a file with `read`. Expected: no change.
5. In a builder worktree, repeat step 2 (the extension is tracked there). A worktree whose branch does not have the merge of master yet has no extension.
6. The recorder exception, with NO device (review 111 L2). A real `adb shell pkill -2 screenrecord` RUNS (it is allowed by design) and stops a recording of the operator when a device is connected. A refused `adb shell pkill -f x` would end every process of the device with an `x` in its command line if the guard were off. So use a serial that does not exist:
   `adb -s wo111-no-such-device shell pkill -2 screenrecord`. Expected: the guard does not refuse it (adb says that the device is not found).
   `adb -s wo111-no-such-device shell pkill -f wo111-no-such-name`. Expected: refused (`pkill or killall`), and `The command did NOT run`.
