/**
 * ask_user: ask the user a rune/decision question in the pi pane and store the answer.
 *
 * - The agent calls `ask_user` with a saved frame PNG, a cell (col,row) or 'decision', a question and options.
 * - The pane shows the crop (inline image when the terminal supports it, always the crop path; key `o` opens it
 *   in the default viewer), a form with the same fields as the review page, and returns the stored answer.
 * - Storage is phone/tools/pane_answer.py -> review_queue.human_label (source 'user'), then learn.py, so every
 *   submitted answer reaches the classifier. Without a UI (pi -p, json, rpc) the question is queued for the
 *   review page and the tool says so.
 * - This extension never sends phone input: it only runs pane_answer.py and opens a file viewer.
 * Tracked in git (.pi/extensions/ask-user, user-approved 2026-12-09). Logic lives in logic.js (tested offline).
 */
import { mkdtempSync } from "node:fs";
import { createRequire } from "node:module";
import { tmpdir } from "node:os";
import { dirname, join } from "node:path";
import { fileURLToPath } from "node:url";
import type { ExtensionAPI } from "@earendil-works/pi-coding-agent";
import * as piTui from "@earendil-works/pi-tui";
import { Type } from "typebox";

// logic.js, form.js and halfblock.js are plain CommonJS files. /reload re-reads this index.ts but pi can keep the OLD
// logic.js in its module cache (once: "receiptText is not a function" after a stored answer). So they are loaded fresh
// on every question (the cache entries are removed first), and the shared VERSION number must match this one; if it does
// not, the tool says "restart pi" instead of running half old, half new code.
const EXPECTED_VERSION = 5;
const HERE = typeof __filename === "string" ? dirname(__filename) : dirname(fileURLToPath(import.meta.url));
const nodeRequire = createRequire(join(HERE, "index.ts"));
function loadFresh(): { logic: any; makeForm: any; error?: string } {
	for (const file of ["halfblock.js", "logic.js", "form.js"]) {
		try { delete nodeRequire.cache[nodeRequire.resolve(join(HERE, file))]; } catch { /* not loaded yet */ }
	}
	const logic = nodeRequire(join(HERE, "logic.js"));
	const form = nodeRequire(join(HERE, "form.js"));
	if (logic.VERSION !== EXPECTED_VERSION || form.VERSION !== EXPECTED_VERSION) {
		return { logic, makeForm: form.makeForm, error: `The ask-user files are out of step (index.ts ${EXPECTED_VERSION}, logic.js ${logic.VERSION}, form.js ${form.VERSION}). /reload kept an old copy: restart pi.` };
	}
	return { logic, makeForm: form.makeForm };
}

interface Prepared {
	key: string;
	kind: string;
	col: number | null;
	row: number | null;
	question: string | null;
	crop: string;
	frame: string;
	summary: string;
	bases: string[];
	states: string[];
	handling: string[];
	existing_answer: unknown;
}

const Params = Type.Object({
	frame: Type.String({ description: "Path of a saved full-screen PNG (1080x2340) that shows the thing to identify" }),
	cell: Type.String({ description: "Rune position 'col,row' (col 0-5, row 0-4), or 'decision' for a free decision about the screen. With a question text the answer is free text about that cell" }),
	question: Type.Optional(Type.String({ description: "The question text. Required for 'decision'. With a rune cell it turns the question into a free-text answer about that cell" })),
	options: Type.Optional(Type.Array(Type.String(), { description: "Answer options for a question (at most 8, needs a question text); the user can also type an answer" })),
});

export default function askUser(pi: ExtensionAPI) {
	const ROOT_HINT = "pi must run from the repository root";
	let logic: any = loadFresh().logic;

	async function python(cwd: string, args: string[], signal?: AbortSignal) {
		const result = await pi.exec(logic.pythonPath(cwd), args, { cwd, signal, timeout: 120_000 });
		let json: any;
		try {
			json = JSON.parse(result.stdout.trim().split(/\r?\n/).filter(Boolean).pop() ?? "");
		} catch {
			throw new Error(`pane_answer.py gave no JSON (exit ${result.code}). ${result.stderr.trim().slice(-300)}`);
		}
		if (json.status === "error") throw new Error(json.error);
		return json;
	}

	async function ask(ctx: any, params: any, signal?: AbortSignal, sandbox?: { review: string; datasets: string }) {
		// ASK_USER_SANDBOX=<folder>: store into <folder>/review and learn in <folder> (live tests; never the real review queue)
		if (!sandbox && process.env.ASK_USER_SANDBOX) sandbox = { review: join(process.env.ASK_USER_SANDBOX, "review"), datasets: process.env.ASK_USER_SANDBOX };
		const loaded = loadFresh();
		logic = loaded.logic;
		if (loaded.error) return { content: [{ type: "text", text: `Error: ${loaded.error}` }], details: { error: loaded.error }, isError: true };
		const checked = logic.validateParams(params, ctx.cwd);
		if (!checked.ok) return { content: [{ type: "text", text: `Error: ${checked.error}` }], details: { error: checked.error }, isError: true };
		const extra = sandbox ? ["--review", sandbox.review, "--datasets", sandbox.datasets] : [];
		let prepared: Prepared;
		try {
			prepared = await python(ctx.cwd, logic.prepareArgs(checked, extra), signal);
		} catch (error) {
			const message = `Error: ${(error as Error).message} (${ROOT_HINT})`;
			return { content: [{ type: "text", text: message }], details: { error: message }, isError: true };
		}
		if (ctx.mode !== "tui" || !ctx.hasUI) {
			return { content: [{ type: "text", text: logic.fallbackText(prepared) }], details: { fallback: true, key: prepared.key } };
		}
		// A sandbox left on in the shell must never pass for a real answer: say so before and after.
		const sandboxNote = sandbox ? `TEST SANDBOX (${sandbox.datasets}): this answer is NOT stored in the real review queue and does not train the classifier. Unset ASK_USER_SANDBOX for real answers.` : "";
		if (sandboxNote) ctx.ui.notify(sandboxNote, "error");
		const form = await ctx.ui.custom<Record<string, unknown> | null>(
			(tui: any, theme: any, _kb: any, done: (v: Record<string, unknown> | null) => void) =>
				loaded.makeForm(piTui, tui, theme, done, prepared, checked.options, (file: string) => openFile(file), () => contactSheet(ctx.cwd, sandbox?.review, signal)),
			{ blocked: { kind: "question", message: prepared.question ?? "Identify this rune" } } as any,
		);
		if (form && (form as any).error) {   // the form failed internally: the question stays queued for the review page
			const text = `${logic.fallbackText(prepared)}
(The pane form failed: ${(form as any).error})`;
			return { content: [{ type: "text", text }], details: { fallback: true, formError: (form as any).error, key: prepared.key } };
		}
		if (!form) return { content: [{ type: "text", text: "User cancelled. No answer was stored. Do not continue without an answer." }], details: { cancelled: true, key: prepared.key } };
		// The save is the point of no return: logic.storeAnswer reports a later failure as "answer stored; receipt failed".
		return logic.storeAnswer(
			{ run: (args: string[]) => python(ctx.cwd, args, signal), notify: (text: string, level: string) => ctx.ui.notify(text, level) },
			prepared, form, extra, sandbox, sandboxNote,
		);
	}

	// Key [a] of the form: build ONE contact sheet PNG (all types and states with their names) on demand in the temp folder
	// and open it in the default viewer. Only runs phone/tools/state_examples.py, which reads files and writes one PNG.
	async function contactSheet(cwd: string, review: string | undefined, signal?: AbortSignal) {
		const file = join(mkdtempSync(join(tmpdir(), "ask-user-sheet-")), "contact-sheet.png");
		const result = await pi.exec(logic.pythonPath(cwd), logic.sheetArgs(file, review), { cwd, signal, timeout: 120_000 });
		if (result.code !== 0) throw new Error(`state_examples.py failed (exit ${result.code}). ${String(result.stderr).trim().slice(-200)}`);
		openFile(file);
		return file;
	}

	function openFile(file: string) {
		const [command, args] = logic.openCommand(file);
		void pi.exec(command, args, { timeout: 10_000 }).catch(() => undefined);
	}

	pi.registerTool({
		name: "ask_user",
		label: "Ask user",
		description:
			"Ask the user to identify a rune (type, states, handling) or to decide something, shown in the pi pane with the crop. " +
			"The answer is stored as a user answer and trains the classifier. Use it whenever a rune, card or state is uncertain; never guess.",
		promptSnippet: "Ask the user in the pane about an uncertain rune (frame PNG + cell) or a decision (frame PNG + 'decision' + question)",
		promptGuidelines: [
			"Use ask_user instead of guessing when a rune, card or state is uncertain; stop and wait for its result before any phone input.",
			"Use ask_user with cell 'decision' and a question for choices the user must make; give options when there are few.",
		],
		parameters: Params,
		executionMode: "sequential",
		async execute(_id, params, signal, _onUpdate, ctx) {
			return ask(ctx, params, signal);
		},
	});

	// A demo that stores into a temporary folder (nothing real changes): checks the form and the inline image.
	pi.registerCommand("ask-user-demo", {
		description: "Try the ask_user form on a saved frame; answers go to a temporary folder",
		handler: async (args, ctx) => {
			const frame = args?.trim() || "phone/screenshots/enota4-20261203-001504/pz.png";
			const directory = mkdtempSync(join(tmpdir(), "ask-user-demo-"));
			const caps = piTui.getCapabilities();
			ctx.ui.notify(`pictures: ${nodeRequire(join(HERE, "form.js")).pictureMode(caps, process.env)}; terminal images: ${caps.images ?? "none"}; TERM_PROGRAM=${process.env.TERM_PROGRAM ?? "-"}; demo data: ${directory}`, "info");
			const result: any = await ask(ctx, { frame, cell: "2,1" }, undefined, { review: join(directory, "review"), datasets: directory });
			ctx.ui.notify(result.content?.[0]?.text ?? "(no result)", result.isError ? "error" : "info");
		},
	});
}
