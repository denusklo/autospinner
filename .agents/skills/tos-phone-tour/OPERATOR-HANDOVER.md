# Hand-over template (phone operator to the next session)

Copy this file to the run folder as `HANDOVER-YYYYMMDD.md`, fill every line, and keep it under 120 lines. Write it when the context of the session is at about 90% (a worker is then closed and replaced by a fresh session that reads this file; [LESSONS.md](LESSONS.md) lesson 21). Rules of the operator: [LESSONS.md](LESSONS.md) lesson 19. No account numbers, serials or mails in a file that goes to Git; the local run folder may have them.

## 0. The notice
- [ ] The direct notice was sent as the last command (commander pane read from the file of the watchdog, not a fixed id): the line sent: `<first word and text>`; time of the notice: `<hh:mm>`.

## 1. Now
- Screen (its label, read with `screen.py`): `<label>`; battle state: `<none | stage, wave n of m, bar>`; the pending question or refusal, with its frame: `<text>`.
- Resources the next session must not spend: `<stamina budget, stones: none unless the user said>`.

## 2. What was played (one table)
| Stage | Result | Moves | Stops (STOP, HAND, WAIT lines) | Notes (what differed from the sheet) |
|---|---|---|---|---|

## 3. Facts proven (phone) and what is only text
- Proven, with the move or frame: `<fact>`; text only: `<fact>`.

## 4. Left of the order and the user's rules in force
- `<list>`; the rules of LESSONS 19 that applied (retries used: a refusal retried n times, a new reference used once).

## 5. Tools and logs
- Pinned device: `<TOS_SERIAL>`; run folders; the logs (`actions.log` per folder); helpers that need a fix before reuse.

## 6. Open questions
- `<question, who must answer, what waits on it>`
