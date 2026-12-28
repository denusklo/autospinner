"""Look up a rune rule in saved user answers. This module sends no game input."""
import argparse
from collections import defaultdict
from dataclasses import asdict, dataclass
from datetime import datetime
from functools import lru_cache
import json
import os
from pathlib import Path
import sys

import cv2
import numpy as np

from labelled import RUNE_PAGE, catalogue, image, require_item_evidence, sample_key, sha
from review_queue import (BASES, HANDLING, ORDINARY, REVIEW, QuestionIndex, canonical_states, item,
                          rune_label, sheet, state_hold, state_names)
from rune_data import cells, frame

HOLD_FILE = Path(__file__).resolve().with_name('learn-hold.json')   # the same file as learn.HOLD_FILE
REVIEW = Path(os.environ.get('TOS_REVIEW') or REVIEW)   # the answers that the checks read: a copy that the caller names (issue #176, as board_answers.py), else the folder of this checkout


def is_held(line):
    """learn.is_held without the import of learn (it pulls in the model code, onnxruntime, OCR; review 62 L): with a Python that lacks
    those packages a plain answer lookup must still work. When learn is already loaded it answers (patches of learn.load_hold apply)."""
    learn = sys.modules.get('learn')
    if learn is not None:
        return learn.is_held(line) or _state_held(line)
    try:
        hold = json.loads(HOLD_FILE.read_text(encoding='utf-8')).get('items', {}) if HOLD_FILE.is_file() else {}
    except (OSError, ValueError):
        return True   # an unreadable hold file fails closed: nothing opens a rule
    entry = hold.get(line.get('id'))
    if entry and line.get('who') == 'user' and line.get('time') == entry.get('answer_time'):
        return True
    return _state_held(line)


def _state_held(line):
    """Work order 86: the rule of the state names (the same as learn.state_hold_reason): a free-text new state opens no rule of the gate."""
    return bool(line.get('who') == 'user' and not line.get('answer') and line.get('state') and state_hold(line.get('state'), line.get('handling')))


KINDS_FILE = Path(__file__).resolve().with_name('known-kinds.json')   # work order 85: kinds that a standing rule of the user covers (data with its source)


def known_kind(name):
    """The rule of a kind that the user's standing rules cover without a per-pixel answer (phone/tools/known-kinds.json, work order 85), or None.
    The first entry is race_badge (enhanced race rune, the eye badge): plays as its base colour, handling normal, source docs/game/rune-states.md. A rule that
    sets user_answer_needed goes back to the answer store (kind_handling). phone/badge-runes.js (the one reader) and the gates read the same file."""
    try:
        return json.loads(KINDS_FILE.read_text(encoding='utf-8'))['kinds'].get(name)
    except (OSError, ValueError, KeyError):
        return None   # an unreadable policy opens nothing


COLORS = dict(water='w', fire='f', wood='g', light='l', dark='d', heart='h')
ORDINARY_STATES = {'normal', 'enhanced', 'elf_mark', 'race_mark', 'disaster_mark'}
CONTACT_ONLY_STATES = ORDINARY_STATES | {'weathered'}


@dataclass(frozen=True)
class Rule:
    token: str | None = None  # None means stop. '!' is a suffix, not a standalone board token.
    base: str = ''
    states: tuple = ()
    handling: str = ''
    reason: str = ''


def label_of(record):
    return rune_label(record['base'], ';'.join(record['states']))


def crop_hash(raw):
    if (not raw.startswith(b'\x89PNG\r\n\x1a\n\x00\x00\x00\rIHDR') or
            raw[16:24] != (180).to_bytes(4, 'big') * 2):
        raise ValueError('Expected a 180x180 cell PNG.')
    crop = cv2.imdecode(np.frombuffer(raw, np.uint8), cv2.IMREAD_UNCHANGED)
    if crop is None or crop.shape != (180, 180, 3) or crop.dtype != np.uint8:
        raise ValueError('Expected one 180x180 RGB cell.')
    return sha(crop.tobytes())


def user_answers(review, public, portable, skipped=None, crops=None, provisional=None, provisional_out=None, places=None):
    """Yield (sample, time, pixels, base, state, handling) of every valid local and portable user answer.

    Work order 76: PROVISIONAL is a list of (record, row) from judge_store.usable (the judge answers that the policy lets count on this
    device class). Such an answer is read like a user answer, but only for a sample that has no user answer at all, never as an exemplar
    (CROPS does not get its pixels) and never held. PROVISIONAL_OUT (a dict, optional) receives {sample: record} of the ones yielded.

    Work order 62: one local answer whose evidence is unusable (the source frame changed or is missing, the crop does not
    match the frame, an inconsistent row) is skipped ALONE. It is appended to SKIPPED as (key, reason) and its sample is
    blocked, so no older answer of the same cell takes its place. The other answers stay usable. (Before, one overwritten
    source frame, found live as arena-t1/f2.png, made the whole store invalid and every drag was refused.)
    CROPS (a dict, optional) receives {pixel hash: PNG bytes} of every answer that is yielded: the exemplars of the kinds.
    PLACES (a dict, optional, work order 155 round 2) receives {pixel hash: (frame path, col, row)} of every local answer of the user whose crop is in CROPS: where its picture was cut from."""
    @lru_cache(maxsize=4)
    def source_pixels(path, frame_hash):
        return tuple(sha(cell.tobytes()) for cell in cells(frame(Path(path), True)))

    questions = QuestionIndex(review)
    local, blocked = [], set()
    entries = list(sheet(review).items())
    if provisional:
        import judge_store
        entries += judge_store.provisional_entries(review, entries, provisional, portable)
    for key, r in entries:
        sample = None
        prov = r.get('_provisional')
        try:
            meta = item(review, key)
            if meta['kind'] != 'cells':
                continue
            sample = sample_key(meta)
            if not questions.recognition(key, meta):
                if questions.open_question(key, meta, r):
                    continue   # work order 89: an unanswered free-text question blocks nothing (the position answer of 2026-12-12 never reached the gate)
                # A portable row has no local question ID. Do not let it bypass a block.
                blocked.add(sample)
                continue
            if r.get('answer') or (not prov and (r.get('source') != 'user' or r.get('who') != 'user')):
                continue
            if not prov and is_held(r):
                # Work order 62 round 2 (review M1): an answer on hold (learn-hold.json) opens no rule, no kind and no exemplar,
                # and no older answer of the cell takes its place (the same rule as board_answers.recent).
                blocked.add(sample)
                continue
            base, state, handling = (r.get(k) or '' for k in ('base', 'state', 'handling'))
            if base not in BASES or handling not in HANDLING or rune_label(base, state) != r['label']:
                raise ValueError('Inconsistent local rune answer.')
            require_item_evidence(review, meta, r.get('evidence'))
            pixels = crop_hash((review / 'items' / key / 'crop.png').read_bytes())
            if pixels != meta['crop_hash'] or not (0 <= meta['col'] < 6 and 0 <= meta['row'] < 5):
                raise ValueError('Local rune evidence changed.')
            if pixels != source_pixels(meta['files']['pre'], meta['frame'])[6 * meta['row'] + meta['col']]:
                raise ValueError('Crop does not match the cited cell.')
            if datetime.fromisoformat(r.get('time') or '').utcoffset() is None:   # a bad time skips this answer alone (review 62 L)
                raise ValueError('Missing user answer time offset.')
            local.append((sample, r['time'], pixels, base, state, handling))
            if prov and provisional_out is not None:
                provisional_out[sample] = prov
            if crops is not None and not prov:   # a provisional answer is never an exemplar
                crops[pixels] = (review / 'items' / key / 'crop.png').read_bytes()
                if places is not None:
                    places[pixels] = str(meta['files']['pre']), meta['col'], meta['row']
        except (OSError, ValueError, KeyError, TypeError, cv2.error) as error:
            if sample is not None:
                blocked.add(sample)
            if skipped is not None:
                skipped.append((key, str(error) or type(error).__name__))
    yield from (answer for answer in local if answer[0] not in blocked)
    for sample, r in portable.items():
        # Legacy 'user-verified' does not distinguish a page answer from chat.
        if sample in blocked or r['source'] != RUNE_PAGE:
            continue
        if state_hold(r['state'], r['handling']):   # work order 86: a held state name opens no rule, no kind and no exemplar of the gate
            continue
        raw = image(public, r)
        pixels = crop_hash(raw)
        if pixels != r['pixel_hash']:
            raise ValueError('Portable rune pixels changed.')
        if crops is not None:
            crops[pixels] = raw
        yield sample, r['time'], pixels, r['type'], r['state'], r['handling']


class KnownStates:
    def __init__(self, review=REVIEW, public=None, provisional='auto', context=None, notify=None, serial=None):
        """PROVISIONAL (work order 76): 'auto' reads the judge answers that judge-policy.json lets count on this device class (on a real phone only a plain
        normal answer with the colour that the reader confirms); None or [] reads none; a list of (record, row) is used as given (tests). Such an answer opens a rule like a user
        answer, never teaches (no exemplar), and every use prints one line and is logged (judge_store.log_use) with CONTEXT (run, turn);
        NOTIFY(line) receives the line too. SERIAL: the serial of the device that gets the input (None: TOS_SERIAL), for the device class.
        A provisional answer never changes what the user answers say (work order 76 round 2): it is added only where it does not conflict.
        Work order 148: a provisional answer `normal` or `enhanced` is judged by the mark guard first (mark_guard.verdict: the picture of the cell must look like a clean rune
        of that colour and state that the USER confirmed). A refused record counts nowhere in this object: no cover, no kind, no lookup. `guard_refused` has the reasons.
        Work order 155: this object is store-wide (equal pixels on every later board, the kinds, the lookups): it knows no board, so the guard asks BOTH edge forms here,
        as before (mark_guard.verdict with no board state). Only rule b of turn.ordinary gives the state of its board (board_answers.recent)."""
        review = Path(review)
        self.review = review
        self.by_state = defaultdict(set)
        self.by_crop = defaultdict(set)
        self.conflicts = set()
        self.skipped = []   # (item key, reason) of every local answer that was skipped alone (work order 62)
        self._crops = {}    # pixel hash -> PNG bytes of the answered crops (the exemplars of the kinds)
        self._places = {}   # work order 155 round 2: pixel hash -> (frame path, col, row) of the local answers in _crops (clean_places)
        self.device_class = ''
        self.provisional_notes = []   # one line per provisional answer that was used
        self._context, self._notify, self._noted = context, notify, set()
        self._prov_crops, self._prov_keys, self._user_crops, self._user_keys = {}, defaultdict(list), set(), set()
        self._crop_handlings = defaultdict(set)   # work order 148: pixel hash -> the handlings of the user's own answers for these pixels (clean_exemplars)
        self.guard_refused = {}                   # work order 148: pixel hash -> why the mark guard refused the provisional answer for these pixels
        self._refused_state = defaultdict(set)    # round 2: (type, states) -> the handlings of the provisional answers that master took and the mark guard refused (witnesses)
        if provisional == 'auto':
            try:
                import judge_store
                provisional, self.device_class = judge_store.current(review, serial=serial)
            except (OSError, ValueError, KeyError, TypeError) as error:   # a broken provisional store counts nothing
                print(f'warning: provisional judge answers are not used: {error}', file=sys.stderr)
                provisional = []
        if provisional and not self.device_class:
            import judge_policy
            self.device_class = judge_policy.device_class(None, serial)
        versions = defaultdict(dict)
        public = Path(public) if public is not None else review.parent / 'labelled'
        portable = catalogue(public)
        used = {}
        extra = []   # the provisional answers: added after the user answers, only where they do not conflict
        for sample, when, pixels, base, state, handling in user_answers(review, public, portable, self.skipped, self._crops, provisional or None, used, self._places):
            stamp = datetime.fromisoformat(when or '')
            if stamp.utcoffset() is None:
                raise ValueError('Missing user answer time offset.')
            key = base, tuple(sorted(canonical_states(state_names(state))))   # work order 74: the old name shield is the state blessed
            if sample in used:
                extra.append((stamp, pixels, key, handling, used[sample]))
                continue
            versions[sample].setdefault(stamp, set()).add((pixels, key, handling))
            self._user_crops.add(pixels)
            self._user_keys.add(key)
        for sample, history in versions.items():
            stamp = max(history)
            latest = history[stamp]
            old = portable.get(sample)
            if old and old['source'] == 'user-verified' and old['type'] != 'portrait' and datetime.fromisoformat(old['time']) >= stamp:
                # An ambiguous newer or tied export can veto stale evidence, never supply a rule.
                legacy = (old['pixel_hash'], (old['type'], tuple(sorted(canonical_states(state_names(old['state']))))), old['handling'])
                if latest != {legacy}:
                    self.conflicts.update(key for _, key, _ in latest)
            for pixels, key, handling in latest:
                self.by_crop[pixels].add(key)
                self.by_state[key].add(handling)
                self._crop_handlings[pixels].add(handling)
                if len(latest) > 1:
                    self.conflicts.add(key)
        for keys in self.by_crop.values():
            if len(keys) > 1:
                self.conflicts.update(keys)
        extra.sort(key=lambda e: (e[0], e[4]['key']))
        # Work order 148 (issue #125): the mark guard, before anything else. It does not ask who wrote the record. It reads the user's clean runes of THIS object
        # (the loops above are done: every user answer is in by_crop; no provisional answer is in _crops). No answer of the guard is a refusal.
        for stamp, pixels, key, handling, record in extra:
            try:
                import mark_guard
                fine, why = mark_guard.verdict(review, record, self.clean_exemplars)
            except Exception as error:   # the guard itself cannot run: the record does not count
                fine, why = False, f'mark guard: it cannot run ({type(error).__name__}: {str(error)[:120]})'
            if not fine:
                line = (f'PROVISIONAL answer {record["key"][:12]} ({label_of(record)} by {record.get("who")}) REFUSED: {why}. It counts nowhere; the cell is asked as an unknown rune')
                print(line, file=sys.stderr)
                self.provisional_notes.append(line)
                if self._notify:
                    self._notify(line)
                self.guard_refused.setdefault(pixels, why)
        # Round 2 (review 148, M2): a refused record is never an ANSWER, but it stays a WITNESS. The clash rule below reads the tables as master had them (`seen_crop`,
        # `seen_state`: the user's answers and EVERY provisional answer that master took, refused or not), so each provisional record is kept or dropped exactly as on master.
        # Only a record that the guard did not refuse, for pixels that have no refused record at all (the stricter option, as in board_answers.recent), goes into the tables
        # that answer (by_crop, by_state). What master took from a refused record and these tables do not have is in `_refused_state`: kind_handling reads it as a vote against.
        seen_crop = {pixels: set(keys) for pixels, keys in self.by_crop.items()} if extra else {}
        seen_state = {key: set(handlings) for key, handlings in self.by_state.items()} if extra else {}
        for stamp, pixels, key, handling, record in extra:
            # Work order 76 round 2: the user's answers decide first. A provisional answer that disagrees with them (the same pixels with another
            # type or states, or the same type and states with another handling), or with an earlier provisional one, is dropped with one line.
            clash = (pixels in seen_crop and seen_crop[pixels] != {key}) or (key in seen_state and seen_state[key] != {handling}) or key in self.conflicts
            if not clash and len(key[1]) == 1 and key[1] != ('normal',):
                # Work order 79 (review 76 round 2, M2 a): kind_handling joins the handlings of ALL types with this state. A provisional answer for
                # another type with another handling would remove the user's kind and blame the user's answers. The user's handling for the
                # single state decides: such an answer is dropped, with the same line. The same holds against a provisional answer that was
                # accepted earlier in this loop (the older one stays).
                known = set().union(*(handlings for k, handlings in seen_state.items() if k[1] == key[1]), set())
                clash = bool(known) and known != {handling}
            if clash:
                line = (f'PROVISIONAL judge answer {record["key"][:12]} ({label_of(record)} / {record["handling"]}) dropped: it disagrees with a saved answer '
                        f'for the same pixels or the same type and states; the saved answers are unchanged')
                print(line, file=sys.stderr)
                self.provisional_notes.append(line)
                if self._notify:
                    self._notify(line)
                continue
            seen_state.setdefault(key, {handling})
            seen_crop.setdefault(pixels, set()).add(key)
            if pixels in self.guard_refused:
                self._refused_state[key].add(handling)   # the witness: it opens nothing
                continue
            self._prov_crops[pixels] = record
            self._prov_keys[key].append(record)
            if key not in self.by_state:
                self.by_state[key].add(handling)
            self.by_crop[pixels].add(key)

    def _use(self, records, what):
        """One line (printed, logged) for each provisional answer in RECORDS that decided something just now (once per answer and object)."""
        import judge_store
        for record in records:
            mark = (record['key'], what)
            if mark in self._noted:
                continue
            self._noted.add(mark)
            line = judge_store.log_use(self.review, record, self.device_class or 'unknown', what, self._context)
            self.provisional_notes.append(line)
            if self._notify:
                self._notify(line)

    def _prov_of_keys(self, keys):
        """The provisional records behind the answers for KEYS, when no user answer names the same type and states."""
        return [r for k in keys if k not in self._user_keys for r in self._prov_keys.get(k, ())]

    def kind_handling(self, state):
        """(handling, '') or (None, reason): the handling the user gave for the rune state STATE (work order 62).

        One answer for ANY cell names the kind: the state is known and its handling was given. Only answers whose state set
        is exactly {STATE} count (a combination says nothing about one state alone). Several handlings, a conflict or the
        handling 'unknown' give no rule."""
        keys = [k for k in self.by_state if k[1] == (state,)]
        if not keys:
            return None, f'no user answer for the state {state}'
        if any(k in self.conflicts for k in keys):
            return None, f'conflicting user answers for the state {state}'
        handlings = set().union(*(self.by_state[k] for k in keys))
        # Work order 148 round 2: a provisional answer that the mark guard refused names nothing, but its handling still speaks against the others, as it did on master.
        handlings |= set().union(*(given for k, given in self._refused_state.items() if k[1] == (state,)), set())
        if len(handlings) != 1:
            return None, f'the user answers for the state {state} give different handling: {sorted(handlings)}'
        handling, = handlings
        if handling == 'unknown':
            return None, f'the user answer for the state {state} has no handling rule'
        self._use(self._prov_of_keys(keys), f'it names the state {state} ({handling})')
        return handling, ''

    def _plays_as_base(self, state, key):
        """Review 62: enhanced crops teach only if the user gave the handling `normal` (the old `fire / enhanced / unknown` does not)."""
        return state != 'enhanced' or self.by_state.get(key) == {ORDINARY}

    def exemplars_with_base(self, state):
        """[(base, BGR 180x180 crop)] of the answered cells of STATE: the user's answer teaches the kind (work order 62)."""
        out = []
        for pixels, keys in self.by_crop.items():
            if len(keys) == 1 and pixels in self._crops:
                (base, states), = keys
                if states == (state,) and (base, states) not in self.conflicts and self._plays_as_base(state, (base, states)):
                    crop = cv2.imdecode(np.frombuffer(self._crops[pixels], np.uint8), cv2.IMREAD_COLOR)
                    if crop is not None and crop.shape == (180, 180, 3):
                        out.append((base, crop))
        return out

    def clean_exemplars(self, state):
        """[(base, BGR 180x180 crop)] of the CLEAN runes of STATE for the mark guard (work order 148): the user's own answers whose state set is exactly {STATE}, for a rune
        colour, whose own handling is the normal one (an answer `normal / unknown` or `normal / do not touch` is no clean example), without a conflict. Never a provisional
        answer: _crops holds the pixels of user answers only."""
        return [(base, crop) for base, crop, _ in self.clean_places(state)]

    def clean_places(self, state):
        """clean_exemplars with the place of each picture: [(base, BGR 180x180 crop, (pixel hash, frame path, col, row))]; None in the place of an answer that has no local
        item (a portable row of the catalogue: its crop is all there is). Work order 155 round 2: mark_guard.Clean.live reads the cell of that frame in the form of the live
        board."""
        out = []
        for pixels, keys in self.by_crop.items():
            if len(keys) != 1 or pixels not in self._crops or self._crop_handlings.get(pixels) != {ORDINARY}:
                continue
            (base, states), = keys
            if states != (state,) or base not in COLORS or (base, states) in self.conflicts:
                continue
            crop = cv2.imdecode(np.frombuffer(self._crops[pixels], np.uint8), cv2.IMREAD_COLOR)
            if crop is not None and crop.shape == (180, 180, 3):
                out.append((base, crop, (pixels, *self._places[pixels]) if pixels in self._places else None))
        return out

    def exemplars(self, state):
        """[BGR 180x180 crop] of the answered cells of STATE (see exemplars_with_base)."""
        return [crop for _, crop in self.exemplars_with_base(state)]

    def skipped_lines(self):
        """One warning line per local answer that was skipped alone (work order 62)."""
        return [f'warning: saved answer {key[:12]} skipped alone ({reason}); the other answers stay in use; '
                f'list them with known_states.py --audit' for key, reason in self.skipped]

    def lookup(self, base, state):
        """Use the independently identified base and all marks, not a model guess."""
        key = base, tuple(sorted(canonical_states(state_names(state))))   # work order 74: shield reads as blessed
        answers = self.by_state.get(key, set())
        if key in self.conflicts or len(answers) > 1:
            return Rule(reason='conflicting user answers')
        if not answers:
            gone = f'; {len(self.skipped)} saved answer(s) skipped alone, first: {self.skipped[0][1]}' if self.skipped else ''
            return Rule(reason='no user answer for this base and state set' + gone)
        handling, = answers
        self._use(self._prov_of_keys([key]), f'it names {base} / {state}')
        names = set(key[1])
        token = None
        if base in COLORS:
            if handling == 'do not touch' and names <= CONTACT_ONLY_STATES:
                token = COLORS[base] + '!'
            elif handling == ORDINARY and names <= ORDINARY_STATES:
                token = COLORS[base]
        return Rule(token, base, key[1], handling, '' if token else 'unknown or unsupported rule')

    def covered(self, png):
        """(True, '') if one unconflicted user answer names a rune type for exactly these pixels.

        For a cell that a reader already called unknown or special; it gives no token and no handling
        rule (use lookup for that). Same evidence rules as the other lookups."""
        png_hash = crop_hash(png)
        keys = self.by_crop.get(png_hash, set())
        if len(keys) != 1:
            if not keys and png_hash in self.guard_refused:   # work order 148: say why the provisional answer for these very pixels does not count
                return False, f'a provisional answer for these pixels was refused: {self.guard_refused[png_hash]}'
            return False, 'no unique user answer for these pixels'
        key, = keys
        if key in self.conflicts or len(self.by_state.get(key, ())) != 1:
            return False, 'conflicting user answers'
        base, = (key[0],)
        handling, = self.by_state[key]
        if base not in COLORS:
            return False, 'the answer does not name a rune color'
        if handling == 'unknown':
            return False, 'the answer has no handling rule'
        if png_hash in self._prov_crops and png_hash not in self._user_crops:
            self._use([self._prov_crops[png_hash]], 'it covers an unknown or special cell')
        return True, ''

    def lookup_crop(self, png, *, disguise_ruled_out=False):
        """The caller must exclude disguise for this cell independently of its pixels."""
        if disguise_ruled_out is not True:
            return Rule(reason='current disguise not independently ruled out')
        keys = self.by_crop.get(crop_hash(png), set())
        if len(keys) != 1:
            return Rule(reason='no unique user answer for these pixels')
        base, names = next(iter(keys))
        return self.lookup(base, ';'.join(names))



def user_only(review):
    """KnownStates of REVIEW with the answers of the user alone: no provisional answer is read. Work order 148: the source of the clean runes that the mark guard compares a
    provisional answer with (mark_guard.Clean, for board_answers.recent). It is NOT a reader of the gate: a check that asks "is there an answer" builds KnownStates itself
    (test_judge_79.OneGate keeps `provisional=None` out of every other file)."""
    return KnownStates(review, provisional=None)


def audit(review=REVIEW):
    """(lines, skipped): one line per saved review answer with its status (ok / skipped and why), then a summary.
    Read-only. A skipped answer is listed with the cited source frame so that it can be repaired or moved to
    labels-quarantine.csv. Work order 62."""
    review = Path(review)
    rules = KnownStates(review)
    bad = dict(rules.skipped)
    lines = []
    for key, r in sheet(review).items():
        try:
            meta = item(review, key)
            where = f"{meta.get('files', {}).get('pre', '?')} cell {meta.get('col')},{meta.get('row')}"
        except (OSError, ValueError, KeyError, TypeError):
            where = 'item unreadable'
        status = f'SKIPPED ({bad[key]})' if key in bad else 'ok'
        lines.append(f"{key[:12]} {r.get('label') or '-'} / {r.get('handling') or '-'} / {where}: {status}")
    lines.append(f'{len(bad)} of {len(lines)} saved answers skipped; the rest is in use.')
    return lines, len(bad)


def _help(topic):
    import sys
    for stream in (sys.stdout, sys.stderr):
        if hasattr(stream, 'reconfigure'):
            stream.reconfigure(encoding='utf-8', errors='replace')
    return (Path(__file__).resolve().parents[2]/'.agents/skills/tos-phone-tour/scripts/help'/f'{topic}.txt').read_text(encoding='utf-8')


def main(args=None):
    parser = argparse.ArgumentParser(epilog=_help('states'), formatter_class=argparse.RawDescriptionHelpFormatter, description=__doc__)
    group = parser.add_mutually_exclusive_group(required=True)
    group.add_argument('--audit', action='store_true',
                       help='list every saved answer and the ones that are skipped alone (changed or missing source frame); exit 1 if any')
    group.add_argument('--cell', nargs=2, metavar=('BASE', 'STATES'))
    group.add_argument('--crop', type=Path)
    parser.add_argument('--review', type=Path, default=REVIEW)
    parser.add_argument('--disguise-ruled-out', action='store_true',
                        help='Independent current evidence excludes disguise for this cell.')
    a = parser.parse_args(args)
    if a.audit:
        import sys
        for stream in (sys.stdout, sys.stderr):
            if hasattr(stream, 'reconfigure'):
                stream.reconfigure(encoding='utf-8', errors='replace')
        lines, skipped = audit(a.review)
        print(chr(10).join(lines))
        return int(skipped > 0)
    if a.disguise_ruled_out and a.crop is None:
        parser.error('--disguise-ruled-out requires --crop.')
    try:
        rules = KnownStates(a.review)
        rule = rules.lookup(*a.cell) if a.cell else rules.lookup_crop(a.crop.read_bytes(), disguise_ruled_out=a.disguise_ruled_out)
    except (OSError, ValueError, KeyError, TypeError, cv2.error) as exc:
        rule = Rule(reason=f'invalid evidence: {exc}')
    print(json.dumps(asdict(rule), ensure_ascii=True))
    return int(rule.token is None)


if __name__ == '__main__':
    raise SystemExit(main())
