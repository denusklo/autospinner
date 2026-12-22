// no-kill-by-name logic (plain CommonJS, tested offline by test-logic.js). No pi, no TUI. Work order 111, issue #76.
// The pattern list is NOT here: it is the Codex list .codex/hooks/kill-by-name.js (one source for both runtimes), found from THIS file's
// folder (never from the current folder), so the extension loads the same in the main folder and in a builder worktree.
// Failure mode (decided in work order 111): pi does not catch a throwing tool_call handler (runner.js emitToolCall has no try/catch) and its
// documentation says "tool_call errors block the tool (fail-safe)": one bug here would block EVERY tool call of the session. So the handler
// catches everything itself and FAILS OPEN with a visible warning on every bash call that went unchecked (never silent).
// A tripwire, not a sandbox: see README.md for what it cannot catch.
'use strict';
const path = require('node:path');

const SHARED_LIST = path.join(__dirname, '..', '..', '..', '.codex', 'hooks', 'kill-by-name.js');
// pi names its shell tools `bash` (and `powershell` on some setups). Every other tool passes unchanged.
const SHELL_TOOLS = new Set(['bash', 'powershell']);
const PREFIX = 'AUTOSPINNER_GUARD (pi extension no-kill-by-name)';
// Review 111 L1: some patterns of the list take time that grows with the cube of the length of ONE line, and pi runs this handler in its own process with no time limit.
// A command with a line longer than this is not checked (fail open with a visible warning, like every other failure). Real commands stay far below it (the longest real line is a few thousand characters).
const MAX_LINE = 8000;
// Review 111 L3: the way out for text that must be an ARGUMENT of a command (a commit message, an issue body, a prompt for another pane).
const FROM_FILE_HINT = 'Text that must be an argument of a command (git commit -m, gh issue create --body, herdr agent prompt): write it to a file with the write tool and give the file (git commit -F FILE, gh issue create --body-file FILE, herdr agent prompt PANE "$(cat FILE)").';

function loadList(file = SHARED_LIST) {
  try { delete require.cache[require.resolve(file)]; } catch { /* a missing file throws in require below */ }   // /reload picks up an edited list
  const list = require(file);
  if (!list || typeof list.findKillByName !== 'function' || typeof list.killReason !== 'function' || typeof list.KILL_CORRECTIVE !== 'string') {
    throw new Error(`the kill-by-name list at ${file} has an unexpected shape`);
  }
  return list;
}

// The decision: null (pass) or { block: true, reason }. Throws only when the list is broken (the handler catches that).
function decide(toolName, input, list) {
  if (!SHELL_TOOLS.has(String(toolName || '').toLowerCase())) return null;
  const command = input && input.command;
  if (typeof command !== 'string') return null;
  const label = list.findKillByName(command);
  if (!label) return null;
  return { block: true, reason: `${PREFIX}: ${list.killReason(label)}. The command did NOT run. Corrective next step: ${list.KILL_CORRECTIVE}. ${FROM_FILE_HINT}` };
}

// True when one line of the command is longer than MAX_LINE (a long single line is not checked, see above).
function hasLongLine(command) {
  if (command.length <= MAX_LINE) return false;
  return command.split(/\r\n|\r|\n/).some(line => line.length > MAX_LINE);
}

// The pi handler. `getList` returns the list (it may throw); `warn(text, ctx)` shows a visible line. Never throws, never blocks on its own error.
function makeHandler(getList, warn) {
  return async function onToolCall(event, ctx) {
    try {
      if (!event || !SHELL_TOOLS.has(String(event.toolName || '').toLowerCase())) return undefined;
      const command = event.input && event.input.command;
      if (typeof command === 'string' && hasLongLine(command)) {
        try { warn(`no-kill-by-name did NOT check this command (a line is longer than ${MAX_LINE} characters)`, ctx); } catch { /* a warning must not break the call either */ }
        return undefined;
      }
      return decide(event.toolName, event.input, getList()) || undefined;
    } catch (error) {
      try { warn(`no-kill-by-name is OFF for this command (it failed open): ${firstLine(error && error.message ? error.message : error)}`, ctx); } catch { /* a warning must not break the call either */ }
      return undefined;
    }
  };
}

// Review 111 L4: one line only (a Node load error has a long "Require stack" after the first line), at most 300 characters.
function firstLine(value) {
  const line = String(value).split(/\r\n|\r|\n/)[0];
  return line.length > 300 ? `${line.slice(0, 300)}...` : line;
}

// A visible line: the pi UI when there is one; one line on stderr only when there is no UI (pi does not catch stderr in the TUI, and a raw line would draw over the screen).
function warnVisible(text, ctx) {
  const line = `${PREFIX}: WARNING ${firstLine(text)}`;
  let shown = false;
  try { if (ctx && ctx.hasUI && ctx.ui && typeof ctx.ui.notify === 'function') { ctx.ui.notify(line, 'warning'); shown = true; } } catch { /* ignore */ }
  if (!shown) { try { process.stderr.write(line + '\n'); } catch { /* ignore */ } }
}

// Wiring: `pi` is the ExtensionAPI (only pi.on is used). The list is loaded at the first bash call, not at load time, so a broken or missing file
// can never stop the extension from loading, and a repaired file is picked up again after the next /reload.
function register(pi, options = {}) {
  const load = options.load || (() => loadList());
  const warn = options.warn || warnVisible;
  let list = null;
  const getList = () => { if (!list) list = load(); return list; };
  pi.on('tool_call', makeHandler(getList, warn));
}

module.exports = { SHARED_LIST, SHELL_TOOLS, PREFIX, MAX_LINE, FROM_FILE_HINT, loadList, hasLongLine, firstLine, decide, makeHandler, warnVisible, register };
