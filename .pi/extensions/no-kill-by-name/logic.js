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
  return { block: true, reason: `${PREFIX}: ${list.killReason(label)}. The command did NOT run. Corrective next step: ${list.KILL_CORRECTIVE}` };
}

// The pi handler. `getList` returns the list (it may throw); `warn(text, ctx)` shows a visible line. Never throws, never blocks on its own error.
function makeHandler(getList, warn) {
  return async function onToolCall(event, ctx) {
    try {
      if (!event || !SHELL_TOOLS.has(String(event.toolName || '').toLowerCase())) return undefined;
      return decide(event.toolName, event.input, getList()) || undefined;
    } catch (error) {
      try { warn(`no-kill-by-name is OFF for this command (it failed open): ${error && error.message ? error.message : error}`, ctx); } catch { /* a warning must not break the call either */ }
      return undefined;
    }
  };
}

// A visible line: the pi UI when there is one, and always one line on stderr.
function warnVisible(text, ctx) {
  const line = `${PREFIX}: WARNING ${text}`;
  try { if (ctx && ctx.hasUI && ctx.ui && typeof ctx.ui.notify === 'function') ctx.ui.notify(line, 'warning'); } catch { /* ignore */ }
  try { process.stderr.write(line + '\n'); } catch { /* ignore */ }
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

module.exports = { SHARED_LIST, SHELL_TOOLS, PREFIX, loadList, decide, makeHandler, warnVisible, register };
