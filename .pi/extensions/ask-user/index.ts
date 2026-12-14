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
const EXPECTED_VERSION = 8;
const HERE = typeof __filename === "string" ? dirname(__filename) : dirname(fileURLToPath(import.meta.url));
const nodeRequire = createRequire(join(HERE, "index.ts"));
function loadFresh(): { logic: any; makeForm: any; makeConfirm?: any; error?: string } {
	for (const file of ["halfblock.js", "logic.js", "form.js"]) {
		try { delete nodeRequire.cache[nodeRequire.resolve(join(HERE, file))]; } catch { /* not loaded yet */ }
	}
	const logic = nodeRequire(join(HERE, "logic.js"));
	const form = nodeRequire(join(HERE, "form.js"));
	if (logic.VERSION !== EXPECTED_VERSION || form.VERSION !== EXPECTED_VERSION) {
		return { logic, makeForm: form.makeForm, makeConfirm: form.makeConfirm, error: `The ask-user files are out of step (index.ts ${EXPECTED_VERSION}, logic.js ${logic.VERSION}, form.js ${form.VERSION}). /reload kept an old copy: restart pi.` };
	}
	return { logic, makeForm: form.makeForm, makeConfirm: form.makeConfirm };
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
	judge_line?: string;
}

const Params = Type.Object({
	frame: Type.Optional(Type.String({ description: "Path of a saved full-screen PNG (1080x2340) that shows the thing to identify. Not needed with cell 'confirm'" })),
	cell: Type.String({ description: "Rune position 'col,row' (col 0-5, row 0-4), or 'decision' for a free decision about the screen, or 'confirm' to let the user confirm the provisional answers of the judge model. With a question text the answer is free text about that cell" }),
	serial: Type.Optional(Type.String({ description: "Serial of the device that gets the input after this question (emulator-5554, or a phone serial; the extension never sends input itself). It decides the device class and so the judge mode and what a judge answer may open. Not given = a real phone (the strict class)" })),
	enemy_skill: Type.Optional(Type.String({ description: "The enemy skill text of the wave. Only the judge model reads it (judge mode), to explain a mark that it can see" })),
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

	async function ask(ctx: any, params: any, signal?: AbortSignal, sandbox?: { review: string; datasets: string }, judgeOff = false) {
		// ASK_USER_SANDBOX=<folder>: store into <folder>/review and learn in <folder> (live tests; never the real review queue)
		if (!sandbox && process.env.ASK_USER_SANDBOX) sandbox = { review: join(process.env.ASK_USER_SANDBOX, "review"), datasets: process.env.ASK_USER_SANDBOX };
		const loaded = loadFresh();
		logic = loaded.logic;
		if (loaded.error) return { content: [{ type: "text", text: `Error: ${loaded.error}` }], details: { error: loaded.error }, isError: true };
		const checked = logic.validateParams(params, ctx.cwd);
		if (!checked.ok) return { content: [{ type: "text", text: `Error: ${checked.error}` }], details: { error: checked.error }, isError: true };
		const extra = sandbox ? ["--review", sandbox.review, "--datasets", sandbox.datasets] : [];
		if (checked.kind === "confirm") return confirmFlow(ctx, loaded, checked, signal, sandbox, extra);
		let prepared: Prepared;
		try {
			prepared = await python(ctx.cwd, logic.prepareArgs(checked, extra), signal);
		} catch (error) {
			const message = `Error: ${(error as Error).message} (${ROOT_HINT})`;
			return { content: [{ type: "text", text: message }], details: { error: message }, isError: true };
		}
		// The judge (work order 76): its answer is PROVISIONAL (not a user answer, no learning). Work order 79: the MODE (off | first | after:SECONDS) comes
		// from judge-policy.json for the device class of the device that gets the input (checked.serial, else TOS_SERIAL of this pi process, none = phone).
		// The environment variable ASK_USER_JUDGE of THIS process still overrides it (the shell of the operator is another process, so it does not count).
		// pane_answer.py judge-mode resolves it and says why; the line is shown at the bottom of the form.
		// judgeOff: the normal form after the user called a judge answer wrong: the judge is not asked again (a parameter, not the environment).
		const canJudge = !judgeOff && logic.judgeable(checked, prepared);
		let mode: any = { kind: "off", seconds: 0, line: "Judge mode: off" };
		if (canJudge) {
			try {
				mode = logic.modeFromInfo(await python(ctx.cwd, logic.modeArgs(checked.serial), signal));
			} catch (error) {   // the resolver failed: only the environment of this process counts, else off; the line says so
				const fallback = logic.judgeMode(process.env.ASK_USER_JUDGE);
				mode = { ...fallback, line: `Judge mode: ${fallback.kind} (the policy could not be read: ${(error as Error).message}; only the environment variable ASK_USER_JUDGE of this process was used)` };
			}
		}
		prepared.judge_line = logic.footerLine(mode, canJudge, judgeOff);
		const judgeRun = () => python(ctx.cwd, logic.judgeArgs(prepared.key, extra, { model: process.env.ASK_USER_JUDGE_MODEL, enemySkill: checked.enemySkill, serial: checked.serial }), signal);
		if (ctx.mode !== "tui" || !ctx.hasUI) {
			if (mode.kind === "first" && canJudge) {    // nobody can answer in this mode: the judge answers at once
				try {
					const judged = await judgeRun();
					if (judged.status === "provisional") return { content: [{ type: "text", text: logic.judgeText(judged, mode) }], details: { judge: judged, key: prepared.key } };
				} catch { /* the question stays queued for the review page */ }
			}
			return { content: [{ type: "text", text: logic.fallbackText(prepared) }], details: { fallback: true, key: prepared.key } };
		}
		if (mode.warning) ctx.ui.notify(mode.warning, "warning");
		// A sandbox left on in the shell must never pass for a real answer: say so before and after.
		const sandboxNote = sandbox ? `TEST SANDBOX (${sandbox.datasets}): this answer is NOT stored in the real review queue and does not train the classifier. Unset ASK_USER_SANDBOX for real answers.` : "";
		if (sandboxNote) ctx.ui.notify(sandboxNote, "error");
		const showForm = (afterMs: number | null) => ctx.ui.custom<Record<string, unknown> | null>(
			(tui: any, theme: any, _kb: any, done: (v: Record<string, unknown> | null) => void) => {
				// after:N is an IDLE timer: the first key press of the user stops it for good (logic.idleTimer, logic.watchKeys), so the judge never
				// takes the question from a half-filled form.
				const idle = logic.idleTimer(afterMs ?? 0, () => done({ timeout: true }));
				const finish = (value: Record<string, unknown> | null) => { idle.stop(); done(value); };
				const component = loaded.makeForm(piTui, tui, theme, finish, prepared, checked.options, (file: string) => openFile(file), () => contactSheet(ctx.cwd, sandbox?.review, signal));
				if (!afterMs) return component;
				idle.start();
				return logic.watchKeys(component, idle);
			},
			{ blocked: { kind: "question", message: prepared.question ?? "Identify this rune" } } as any,
		);
		const flow = await logic.askFlow({ showForm, judge: judgeRun, note: (text: string) => ctx.ui.notify(text, "info") }, mode, canJudge);
		if (flow.type === "judge") {
			ctx.ui.notify(`Judge answer stored as PROVISIONAL (item ${prepared.key.slice(0, 12)}). Confirm it later: ask_user with cell 'confirm'.`, "info");
			return { content: [{ type: "text", text: `${sandboxNote ? sandboxNote + "\n" : ""}${logic.judgeText(flow.judge, mode)}` }], details: { judge: flow.judge, key: prepared.key } };
		}
		const form = flow.form;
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

	// Cell 'confirm': the user settles the provisional answers of the judge model one by one (correct / wrong / skip). Correct becomes a user answer
	// through the normal save and learn path; wrong stops the answer at once, lists the moves that used it and opens the normal form.
	async function confirmFlow(ctx: any, loaded: any, _checked: any, signal: AbortSignal | undefined, sandbox: any, extra: string[]) {
		const text = (value: string, isError = false) => ({ content: [{ type: "text", text: value }], details: { confirm: true }, isError });
		let listed: any;
		try { listed = await python(ctx.cwd, logic.pendingArgs(extra), signal); } catch (error) { return text(`Error: ${(error as Error).message} (${ROOT_HINT})`, true); }
		const items: any[] = listed.items || [];
		if (!items.length) return text(logic.confirmSummary([], 0));
		if (ctx.mode !== "tui" || !ctx.hasUI) {
			return text(`${items.length} provisional judge answer(s) wait for the user. No interactive UI in this pi mode: the user confirms them on http://127.0.0.1:8765/provisional or with: python phone/tools/ask_user.py confirm`);
		}
		const entries: { key: string; verdict: string; text: string }[] = [];
		for (const [n, item] of items.entries()) {
			const verdict: any = await ctx.ui.custom<any>(
				(tui: any, theme: any, _kb: any, done: (v: any) => void) => loaded.makeConfirm(piTui, tui, theme, done, { ...item, position: { n: n + 1, total: items.length } }, (file: string) => openFile(file)),
				{ blocked: { kind: "question", message: "Confirm the judge answer" } } as any,
			);
			if (!verdict || verdict === "quit") break;
			if (verdict.error) return text(`The confirm view failed: ${verdict.error}. The answers stay provisional; use the review page (http://127.0.0.1:8765/provisional).`, true);
			if (verdict === "skip") continue;
			try {
				const settled = await python(ctx.cwd, logic.confirmArgs(item.key, verdict, extra, item.stamp), signal);
				if (verdict === "correct") {
					ctx.ui.notify(logic.receiptText(settled), "info");
					entries.push({ key: item.key, verdict, text: `correct: now the user's answer (${logic.receiptText(settled)})` });
				} else {
					const flagged = (settled.flagged || []).length;
					const answered: any = await ask(ctx, { frame: item.frame, cell: `${item.col},${item.row}` }, signal, sandbox, true);   // the normal form, the judge off
					entries.push({ key: item.key, verdict, text: `wrong${flagged ? `; ${flagged} move(s) that used it are listed for the commander` : ""}; the user's own answer: ${answered.content?.[0]?.text ?? "(none)"}` });
				}
			} catch (error) {
				entries.push({ key: item.key, verdict, text: `could not settle: ${(error as Error).message}` });
			}
		}
		return text(logic.confirmSummary(entries, items.length));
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
			"The answer is stored as a user answer and trains the classifier. Use it whenever a rune, card or state is uncertain; never guess. " +
			"A judge model may answer a plain rune question first (mode off | first | after:SECONDS from judge-policy.json for the device class of the optional serial: emulator and fake phone first, a real phone after:90; the environment variable ASK_USER_JUDGE of the pi process overrides it): the result is then a PROVISIONAL answer, " +
			"not a user answer (it trains nothing; the pre-touch policy of the device class decides what it may open). cell 'confirm' lets the user confirm those provisional answers.",
		promptSnippet: "Ask the user in the pane about an uncertain rune (frame PNG + cell) or a decision (frame PNG + 'decision' + question)",
		promptGuidelines: [
			"Use ask_user instead of guessing when a rune, card or state is uncertain; stop and wait for its result before any phone input.",
			"Use ask_user with cell 'decision' and a question for choices the user must make; give options when there are few.",
			"A result that says PROVISIONAL is a judge model's reading, never the user's answer: do not report it as an answer of the user, and do not act on it unless it says the policy lets it count.",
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
