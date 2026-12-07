# Freeze probe archive fixtures

Test fixtures for `freeze_probe.py --archive` and its tests (`test_freeze_probe.py`, `test_drag_profiles.py`). They are copies from the local screenshot archive and describe no current turn. `285-neighbors-v1.npz` is a fixture for `285-board.png`, not a model for other boards. The archive command checks its SHA-256 before inference; a mismatch stops the audit.
