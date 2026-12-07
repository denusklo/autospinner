# Equipped teams and candidate teams

Earlier lineup and demo-draft tables were removed as dated history. An old screenshot is never a current team.

## Refresh the equipped team

Open 隊伍 only for an approved inspection. Capture each team page. Do not press member-replacement, copy, delete, share or save. `teams.py screen IMAGE` reads the team number, CD positions and HP/Recovery, and never fills names from CD or portrait similarity. Bind each name to a separately verified card detail at the same visible position; otherwise mark it unknown and ask the user. Mark an empty slot empty only after visual inspection. A helper portrait is not an inventory slot. Do not mix edit-screen stats with battle HP after helper and leader effects. Keep one dated entry per team.

## Candidates from one inventory snapshot

- `teams.py candidate inventory.csv demo` ranks by low base ATK, then high HP. It is a relative comparison within a possibly partial scan; it does not prove low final damage or enough defense. For a defensive demo verify the leader's effect first, use `--leader-slot`, and compare HP with the stage's largest hit, recovery, cost, race limits and forced damage. If evidence is missing, leave the draft unapproved.
- 蒼壁 request: the exact name is **卿雲護庇・蒼璧** (璧). `candidate ... dragon` returns `2` on the shipped sample. Do not substitute a similar name; if the user means another form, ask for the full title and card number.
- Exclude unresolved names, materials, copies without relevant stats and helpers. Never borrow a member from another snapshot. Check each candidate's conditions. A recommendation is not approval to equip it.
