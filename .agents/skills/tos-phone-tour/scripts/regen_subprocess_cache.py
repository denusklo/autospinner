"""Regenerate fixtures/freeze-live/subprocess-cache.json by running test_freeze_live.py once with the real helpers.

Run after you change phone/autospin.js, phone/tools/shadow_board.py, a saved board or a test that adds a solver call.
Records the Node and Python helper output (subprocess-cache.json) and the guard-script results from a real sh on WSL (guard-shell-cache.json). Needs Node, the repository venv and WSL; takes a few minutes. Each file keeps only the entries that run used.
"""
import os
import subprocess
import sys
from pathlib import Path

HERE = Path(__file__).resolve().parent
env = dict(os.environ, FREEZE_CACHE='record', PYTHONIOENCODING='utf-8')
sys.exit(subprocess.run([sys.executable, '-B', '-m', 'unittest', 'test_freeze_live'], cwd=HERE, env=env).returncode)
