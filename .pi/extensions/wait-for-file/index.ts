/**
 * wait-for-file: a `read` in the same assistant message as a bash command that creates (or rewrites) the file
 * no longer fails with ENOENT / reads old content. pi runs the tool calls of one message in parallel (all
 * preflights first, then all executions), so a wait inside a `tool_call` handler would only delay the bash call.
 * Therefore `read` is registered again under its own name (built-in definition, renderer and prompt kept) and its
 * execute() waits first. Shell calls are tracked with tool_execution_start / tool_execution_end.
 * An EXISTING file is waited for only when it is an image or another binary target (review 55 M4); a text log is read at once.
 * With no bash in flight nothing waits. Any failure of the wait falls back to the plain built-in read.
 * Never touches another tool. Tracked in git (.pi/extensions/wait-for-file, user-approved 2026-12-09).
 */
import { createRequire } from "node:module";
import { dirname, join } from "node:path";
import { fileURLToPath } from "node:url";
import { createReadToolDefinition, type ExtensionAPI } from "@earendil-works/pi-coding-agent";

const HERE = typeof __filename === "string" ? dirname(__filename) : dirname(fileURLToPath(import.meta.url));
const nodeRequire = createRequire(join(HERE, "index.ts"));
function loadLogic(): any {
	const file = join(HERE, "logic.js");
	try { delete nodeRequire.cache[nodeRequire.resolve(file)]; } catch { /* ignore */ }
	return nodeRequire(file);
}

export default function (pi: ExtensionAPI) {
	let logic: any = null;
	let tracker: any = null;
	try { logic = loadLogic(); tracker = logic.createTracker(); } catch { logic = null; }

	pi.on("tool_execution_start", async (event: any) => {
		try { tracker?.start(event.toolCallId, event.toolName, event.args); } catch { /* ignore */ }
	});
	pi.on("tool_execution_end", async (event: any) => {
		try { tracker?.end(event.toolCallId); } catch { /* ignore */ }
	});

	const base: any = createReadToolDefinition(process.cwd());
	pi.registerTool({
		...base,
		execute: logic
			? logic.makeExecute((...a: any[]) => base.execute(...a), tracker, () => logic)
			: base.execute,
	});
}
