# Lessons before a battle (live runs of 2026-12-13)

Facts: [enemy skills](../../../docs/game/enemy-skills.md), [teams](../../../docs/game/preset-teams.md), [relics](../../../docs/game/relics.md), [cards](../../../docs/game/cards.md). Rules here add to the safety card in [SKILL.md](SKILL.md); they do not replace it.

1. **Read the team text in full before the first move.** Use the numbered procedure in [preset-teams.md](../../../docs/game/preset-teams.md). A missed page said "no rune changes" for a team that rewrites the board on every touch.
2. **Keep the preset leader.** A skill that swaps the leader (華生 靈魂重生) removes the leader's team skill. Swap back before the kill.
3. **Selection prompt after an active.** Signs: a pointing hand, gold or red grid lines, STATUS `board=special:puzzle`. The game waits for ONE column tap and the tap names the member. Capture after every cast. Do not plan a move while the prompt is open. A move planned then wastes the turn.
4. **Survival first.** User: "as long as team will not die, we can keep spining and deal damage to the enemy". After each enemy turn read our HP. A hit over 40 percent of max HP: heal or reduce damage before the next move. Below 35 percent with no heal ready: stop and tell the commander. What stops the loop: a turn limit (回合上限), enemy healing or HP reset per turn, a damage cap, a growing enemy ATK, and zeroing rules (damage becomes 1, team ATK 0). Read them in the wave text.
5. **Unclear shield result.** Record a video of the move (`screenrecord`). The label "1st Batch: n Combo" and the damage numbers show in it (`combo_video.py`).
6. **Questions.** Do not wait on `ask_user` for more than 3 minutes: tell the commander and take the stricter option (one wait of 15 minutes happened). Never tap the phone while the user holds it: ask first.
7. **Hand-off line.** When only a known state blocks the tool (an eye-badge rune), write one line `HAND: <frame>, rows r0..r4` (or a plan file). Wait at most 3 minutes, then say it again.
