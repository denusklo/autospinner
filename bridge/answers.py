"""Work order 120: the saved answers of the user, read once and read again only when a file changed.

The tools read the whole answer store for every check (`known_states.KnownStates`: 1 to 5 s with about 100 answers, because each answer is compared with the picture that it came
from). A process that ends after one move has no other way; the bridge stays. `Store` keeps the object that the real class made, together with the time and the size of EVERY
file that it can depend on (the review folder, the portable answers, the pictures that the answers cite, the JSON rules in phone/tools). One difference, and the real class reads
everything again. This is the rule that board_answers.pre_cell_hash has for the same pictures.
"""
import copy
import os
from pathlib import Path

import board_answers
import cv2
import known_states
import rune_data

TOOLS = Path(known_states.__file__).resolve().parent


def _stat(path):
    try:
        found = os.stat(path)
        return found.st_mtime_ns, found.st_size
    except OSError:
        return None


class Store:
    def __init__(self):
        self.real, self.real_same = known_states.KnownStates, board_answers.same_board
        self.known = {}                    # (review folder, serial) -> (the object, the files that it was made from)
        self.cited = ()                    # the pictures that its answers cite
        self.cells = {}                    # (path, time, size) -> 30 small cells (board_answers.same_board)

    def files(self, review):
        """{path: (time, size)} of everything that an answer depends on (about 600 files, 10 to 50 ms)."""
        out = {str(p): _stat(p) for p in (*TOOLS.glob('*.json'), *self.cited)}
        todo = [str(review), str(review.parent / 'labelled')]
        while todo:
            try:
                with os.scandir(todo.pop()) as entries:
                    for entry in entries:
                        if entry.is_dir(follow_symlinks=False):
                            todo.append(entry.path)
                        else:
                            found = entry.stat()
                            out[entry.path] = found.st_mtime_ns, found.st_size
            except FileNotFoundError:
                pass
        return out

    def KnownStates(self, review=known_states.REVIEW, public=None, provisional='auto', context=None, notify=None, serial=None):
        """In the place of known_states.KnownStates."""
        if public is not None or provisional != 'auto':
            return self.real(review, public, provisional, context, notify, serial)
        review = Path(review)
        known, seen = self.known.get((review, serial), (None, None))
        if known is None or seen != self.files(review):
            read, cited = known_states.frame, set()

            def frame(path, *more):
                cited.add(str(path))
                return read(path, *more)
            before = self.files(review)
            known_states.frame = frame
            try:
                known = self.real(review, serial=serial)
            finally:
                known_states.frame = read
            self.cited = tuple(sorted(cited.union(self.cited)))
            after = self.files(review)
            if all(after.get(k) == v for k, v in before.items()):   # a file that changed while it was read: the next call reads again
                self.known[review, serial] = known, after
        out = copy.copy(known)
        out._context, out._notify, out._noted, out.provisional_notes = context, notify, set(), list(known.provisional_notes)
        for line in out.provisional_notes:
            if notify:
                notify(line)
        return out

    def at_hand(self, review):
        """Work order 161, for the memory of the board pane: the saved answers of REVIEW as this process read them last, when no sheet of the user's answers changed since then; else None. It looks at three
        files and reads no answer (a new reading takes 1 to 5 s, and the next plan that comes to the check before the touch makes it anyway). A service that has read nothing yet reads now."""
        review = Path(review)
        if not any(folder == review for folder, _ in self.known):
            self.KnownStates(review)
        sheets = review / 'labels.csv', review.parent / 'labelled' / 'labels.csv', known_states.HOLD_FILE
        now = {str(path): _stat(path) for path in sheets}
        return next((known for (folder, _), (known, files) in self.known.items() if folder == review and all(files.get(path) == seen for path, seen in now.items())), None)

    def same_board(self, board, meta, similar, cache, skip=()):
        """In the place of board_answers.same_board: its small cells of a saved picture are kept (0.7 MB for each picture; it reads up to 100 PNG files for a plan)."""
        try:
            path = Path(meta['files']['pre'])
            if path not in cache:
                key = str(path), _stat(path)
                if key not in self.cells:
                    self.cells[key] = [cv2.resize(c, (90, 90), interpolation=cv2.INTER_AREA) for c in rune_data.cells(rune_data.frame(path, True))]   # the line of the real function
                cache[path] = self.cells[key], {}
        except (OSError, ValueError, KeyError, TypeError, cv2.error):
            pass   # the real function meets the same fault and answers False
        return self.real_same(board, meta, similar, cache, skip)
