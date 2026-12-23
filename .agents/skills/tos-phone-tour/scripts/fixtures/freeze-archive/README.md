# Freeze probe archive fixtures

Test fixtures for `freeze_probe.py --archive` and its tests (`test_freeze_probe.py`, `test_drag_profiles.py`). They are copies from the local screenshot archive and describe no current turn. `285-neighbors-v1.npz` is a fixture for `285-board.png`, not a model for other boards. The archive command checks its SHA-256 before inference; a mismatch stops the audit.

`budget-cases.json` holds numbers only (work order 119): the right end of the timer bar (pixels) against the video time in ten recorded probes, the start and the end of the freeze, the route, and the figures of the three logged budget refusals. `freeze_probe.py --archive budget` prints the move time, the loss at the resume and the verdict of the budget rule for each probe.
