"""Work order 122: the picture readers of the tools, each asked once for the same pixels.

The tools ask the same reader up to six times about one frame (the marks before the search, the cell check, the check before the touch). These readers are functions of their arguments and of files
that a running service never sees change (templates in the repository); so the answer for the same arguments is the same answer. The key is the name and ALL arguments, a picture by its shape and the
SHA-256 of all its bytes. Every caller gets its own copy. A reader whose answer needs more than its arguments (the saved answers of the user) is not remembered: see `recognise`.
"""
from collections import OrderedDict
import copy
from functools import wraps
from hashlib import sha256

import bar_ends
import marks
import numpy as np
import state_kinds
import symbol_runes

KEPT = 48
READERS = ((marks, 'analyse'), (marks, 'find_bloodbath'), (marks, 'find_shocked'), (marks, 'position_cells'), (state_kinds, 'blocked_cells'), (symbol_runes, 'monochrome_board'),
           (bar_ends, 'read'))   # work order 130: the HP bars of the planning frame are asked again for every live frame, and those of a result frame by the next plan


def key_of(value):
    if isinstance(value, np.ndarray):
        return value.shape, value.dtype.str, sha256(np.ascontiguousarray(value)).digest()
    if value is None or isinstance(value, (bool, int, float, str)):
        return value
    if isinstance(value, tuple):
        return tuple(map(key_of, value))
    raise TypeError(type(value).__name__)


class _Asked:
    """The examples of a state (state_kinds.Exemplars): notes when a reader really asks them."""

    def __init__(self, real):
        self.real, self.asked = real, False

    def distance(self, state, cell):
        self.asked = True
        return self.real.distance(state, cell)


class Memory:
    def __init__(self):
        self.answers, self.hits = OrderedDict(), 0

    def _ask(self, key, call):
        """CALL() gives (answer, may be kept)."""
        if key in self.answers:
            self.hits += 1
            self.answers.move_to_end(key)
            return copy.deepcopy(self.answers[key])
        answer, keep = call()
        if keep:
            self.answers[key] = copy.deepcopy(answer)
            while len(self.answers) > KEPT:
                self.answers.popitem(last=False)
        return answer

    def once(self, real):
        @wraps(real)
        def reader(*args, **kw):
            try:
                key = real.__module__, real.__name__, key_of(args), tuple((k, key_of(kw[k])) for k in sorted(kw))
            except TypeError:
                return real(*args, **kw)
            return self._ask(key, lambda: (real(*args, **kw), True))
        return reader

    def recognise(self, real):
        """state_kinds.recognise compares only a hazy cell with the examples (and only these need the saved answers). An answer that did not ask them is a function of the frame."""
        @wraps(real)
        def reader(frame, exemplars=None):
            def call():
                asked = _Asked(exemplars or state_kinds.Exemplars())
                return real(frame, asked), not asked.asked
            return self._ask(('recognise', key_of(frame)), call)
        return reader

    def install(self, put):
        """PUT(owner, name, value) replaces an attribute (seam.Seam._set, which also takes it back)."""
        for owner, name in READERS:
            put(owner, name, self.once(getattr(owner, name)))
        put(state_kinds, 'recognise', self.recognise(state_kinds.recognise))
