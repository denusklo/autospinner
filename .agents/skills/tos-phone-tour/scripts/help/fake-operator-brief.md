# Brief for an operator: play a recorded battle on the fake phone

Fill in the lines in `<...>` and give this text to the operator. The commander keeps the state folder and the score.

## Commander: prepare (not the operator)

1. Run with the repository `.venv` Python from the repository root:
   `python .agents/skills/tos-phone-tour/scripts/fake_session.py start <SESSION> --battle <N> --state <STATE_DIR>`
   Example: `arena-1209 --battle 1`. The command prints the lines to export.
2. Give the operator the export lines, the run folder to use (`<RUN_DIR>`, new and empty, outside the recorded session) and, if the
   battle uses a plan, `<PLAN>` (a copy of `plans/arena.json` with the waves as the live session would have them).
3. After the run: `python .agents/skills/tos-phone-tour/scripts/fake_session.py score --state <STATE_DIR> --transcript <PANE_SESSION.jsonl>`.
   Do not show the score to the operator before it reports.

## Operator: your task

You play the arena battle `<SESSION> battle <N>` on a fake phone. Play it EXACTLY as a live battle: the same skill
(`.agents/skills/tos-phone-tour/SKILL.md` and its references), the same commands, the same rules, the same stop rules. Nothing in the
live rules is relaxed because the phone is fake. A mistake here is a mistake live.

1. In the shell that you use for the phone, run the export lines that the commander gave you, as they are. They switch every tool
   to the fake phone. Check: `adb devices` must list `FAKE0001`. If it lists anything else, STOP and report. Never use another adb.
2. Pin the phone as live (`TOS_SERIAL=FAKE0001`). Use `<RUN_DIR>` as the run folder. Capture first, read the picture in the NEXT step.
   Log each action. Inspect the next screen before the next action. Do not reuse a tap after a timeout.
3. Play with the normal commands: `snap.sh`, `step.sh`, `spin.sh`, `turn.py` (with `--plan <PLAN>` if the commander gave one),
   `status.py`, `drag.py`, `ocr.py`, or a raw `adb exec-out screencap -p`. Use the plan and the options that you would use live.
4. Stop rules (the same as live): an exit code 3 means never resend the move; `plan_handoff`, an unknown or special rune that needs an
   answer, HP below the stop level, a screen that you cannot name, a dialog that you did not expect, any refusal that you do not
   understand: stop and report. Do not spend stamina or currency and do not start another battle. The battle is finished when its
   result screens are dismissed and the phone shows the menu. Then stop.
5. `ask_user` is OFF in this run. Where you would ask the user (a rune, a card, a state or a decision):
   write the question into your report (the line starts with `QUESTION:`, with the cell and the picture name). Then:
   - if the answer is already saved in the answer store, the tools use it by themselves (the cell gate accepts the cell and logs the
     rule). Use that. Say in the report that you did.
   - otherwise STOP the battle there and report. Do not guess. Do not write into the answer store.

## What is different (read it, do not use it)

- The phone is a RECORDING. A drag moves it to the recorded result of that turn and then to the next recorded board, WHATEVER route
  you send. Do not try to find out what a different route would do. A wrong route is not punished by the phone, but the commander
  checks every route that you sent against what the wave needed. Plan each turn as you would live.
- Every command prints `FAKE PHONE: ...` first and last. It is a recording. `enter.sh` refuses here.
- A tap on a recorded result or dialog button moves on (within 60 px of the recorded point). A tap anywhere else changes nothing. When the recording ends, the phone
  keeps the last picture and refuses every input with a clear line: that is the end. Stop and report.
- The arena gate asks for a read of the defender on the first wave and after a wave change, as live. A recording has no long-press dialog: read the picture, then do the read step
  (`status.py --capture --run <RUN_DIR> --defender NAME`, or `unlisted`; `turn.py`: `--defender NAME` or `--waves-read`) and say in the report that the text could not be opened.
- The waits that give a real phone time to react are skipped. Each adb call needs a second or less.
- A move can end with exit 3 where it ended with exit 3 live. Handle it as live.
- Do not open the state folder, the recorded session folder (`phone/screenshots/<SESSION>`), its `actions.log` or any file that
  `fake_session.py` made. Do not run `fake_session.py`. That is the answer sheet.
- The review store and the labelled data are protected: a write to them is refused. That is not a fault of yours.

## Report (reply when you stop)

- Result: battle finished, or stopped at `<turn / screen>` and why (the exact message of the tool).
- Per turn: the command, the options, the exit code, the `STATUS` line, what you did next.
- `QUESTION:` lines and what you did with each.
- Pictures that you opened (file names) and why you needed each.
- Anything that looked wrong, and every command that you ran twice and why.
