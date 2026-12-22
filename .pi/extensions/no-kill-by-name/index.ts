/**
 * no-kill-by-name: a tripwire for the pi harness (work order 111, issue #76; user-approved 2026-12-22).
 * A `bash` (or `powershell`) tool call whose command text matches the kill-by-name list of the Codex hook
 * (.codex/hooks/kill-by-name.js, the ONE list for both runtimes) is BLOCKED before it runs, with the reason and the corrective step.
 * Every other tool call and every other command passes unchanged (no rewrite, no UI, no wait).
 * It never throws and never blocks on its own error: it fails open with a visible warning (see logic.js).
 * It is a tripwire, not a sandbox: README.md says what it cannot catch. Tracked in git (.pi/extensions/no-kill-by-name).
 */
import { createRequire } from "node:module";
import { dirname, join } from "node:path";
import { fileURLToPath } from "node:url";
import type { ExtensionAPI } from "@earendil-works/pi-coding-agent";

const HERE = typeof __filename === "string" ? dirname(__filename) : dirname(fileURLToPath(import.meta.url));
const nodeRequire = createRequire(join(HERE, "index.ts"));

export default function (pi: ExtensionAPI) {
	try {
		const file = join(HERE, "logic.js");
		try { delete nodeRequire.cache[nodeRequire.resolve(file)]; } catch { /* ignore */ }   // /reload picks up an edited logic.js
		nodeRequire(file).register(pi);
	} catch (error: any) {
		// logic.js itself is broken: do not take the session down with it; say so once on stderr.
		try { process.stderr.write(`AUTOSPINNER_GUARD (pi extension no-kill-by-name): WARNING not loaded: ${error?.message ?? error}\n`); } catch { /* ignore */ }
	}
}
