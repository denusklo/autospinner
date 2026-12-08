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
import { mkdtempSync, readFileSync, rmSync, writeFileSync } from "node:fs";
import { tmpdir } from "node:os";
import { join } from "node:path";
import type { ExtensionAPI } from "@earendil-works/pi-coding-agent";
import * as piTui from "@earendil-works/pi-tui";
import { Type } from "typebox";
import { makeForm } from "./form.js";
import logic from "./logic.js";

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
				makeForm(piTui, tui, theme, done, prepared, checked.options, (file: string) => openFile(file)),
			{ blocked: { kind: "question", message: prepared.question ?? "Identify this rune" } } as any,
		);
		if (form && (form as any).error) {   // the form failed internally: the question stays queued for the review page
			const text = `${logic.fallbackText(prepared)}
(The pane form failed: ${(form as any).error})`;
			return { content: [{ type: "text", text }], details: { fallback: true, formError: (form as any).error, key: prepared.key } };
		}
		if (!form) return { content: [{ type: "text", text: "User cancelled. No answer was stored. Do not continue without an answer." }], details: { cancelled: true, key: prepared.key } };
		const directory = mkdtempSync(join(tmpdir(), "ask-user-"));
		try {
			const file = join(directory, "payload.json");
			writeFileSync(file, JSON.stringify(logic.buildPayload(prepared, form)), "utf8");
			const saved = await python(ctx.cwd, logic.saveArgs(file, extra), signal);
			const receipt = logic.receiptText(saved);
			ctx.ui.notify(receipt, "info"); // a one-line receipt in the pane
			const text = `${sandboxNote ? `${sandboxNote}\n` : ""}${logic.resultText(saved)}\n${receipt}`;
			return { content: [{ type: "text", text }], details: sandbox ? { ...saved, sandbox: sandbox.datasets } : saved };
		} catch (error) {
			const message = `Error: the answer was not stored: ${(error as Error).message}`;
			return { content: [{ type: "text", text: message }], details: { error: message }, isError: true };
		} finally {
			rmSync(directory, { recursive: true, force: true });
		}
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
			ctx.ui.notify(`terminal images: ${caps.images ?? "none"}; TERM_PROGRAM=${process.env.TERM_PROGRAM ?? "-"}; demo data: ${directory}`, "info");
			const result: any = await ask(ctx, { frame, cell: "2,1" }, undefined, { review: join(directory, "review"), datasets: directory });
			ctx.ui.notify(result.content?.[0]?.text ?? "(no result)", result.isError ? "error" : "info");
		},
	});
}
