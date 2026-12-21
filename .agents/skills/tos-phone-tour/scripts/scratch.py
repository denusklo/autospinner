"""Test support (work order 106, issue #74): folders that a test module makes with tempfile.mkdtemp() are removed when the module ends.

Use in a test file that makes folders with a bare tempfile.mkdtemp() and never removes them:

    import scratch
    setUpModule, tearDownModule = scratch.module_fixtures()

Only the folders that this module made (the list of the patched mkdtemp) are removed, never a folder by a pattern. A folder with a file that is
still held (Windows: a scanner holds a new file for a moment, WinError 32) is tried again, then named on stderr and left to the temp root of run-tests.js.
"""
import os
import shutil
import sys
import tempfile
import time
from pathlib import Path
from unittest import mock


def remove_tree(path, attempts=40, delay=0.25):
    """Remove a folder; True when it is gone. Retries on OSError (a file still held), then removes what it can and reports the rest."""
    path = Path(path)
    for _ in range(attempts):
        try:
            shutil.rmtree(path)
        except FileNotFoundError:
            return True
        except OSError:
            time.sleep(delay)
        else:
            return True
    shutil.rmtree(path, ignore_errors=True)
    if path.exists():
        print(f'WARNING scratch: could not remove {path} (a file is still held); left for the temp root of the runner', file=sys.stderr)
    return not path.exists()


class Scratch:
    def __init__(self, children=False):
        self.made = []
        self.patcher = None
        self.children = children   # True: the programs that the tests start (live tools, unchanged) also get a scratch temp folder
        self.saved_env = None

    def start(self):
        real = tempfile.mkdtemp
        if self.children:
            folder = real(prefix='scratch-children-')
            self.made.append(folder)
            self.saved_env = {name: os.environ.get(name) for name in ('TEMP', 'TMP', 'TMPDIR')}
            os.environ.update(TEMP=folder, TMP=folder, TMPDIR=folder)

        def tracked(*args, **kwargs):
            folder = real(*args, **kwargs)
            self.made.append(folder)
            return folder
        self.patcher = mock.patch.object(tempfile, 'mkdtemp', tracked)
        self.patcher.start()

    def stop(self):
        if self.saved_env is not None:
            for name, value in self.saved_env.items():
                if value is None:
                    os.environ.pop(name, None)
                else:
                    os.environ[name] = value
            self.saved_env = None
        if self.patcher:
            self.patcher.stop()
            self.patcher = None
        gone = [remove_tree(folder) for folder in self.made]
        self.made = []
        return all(gone)


def module_fixtures(children=False):
    """(setUpModule, tearDownModule) for a test module. children=True: the environment (TEMP, TMP, TMPDIR) of the programs that the tests
    start points to a folder that is removed at the end (a live tool that makes a run folder in the temp folder and never removes it)."""
    state = Scratch(children=children)
    return state.start, state.stop
