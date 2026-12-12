"""Look up a rune rule in saved user answers. This module sends no game input."""
import argparse
from collections import defaultdict
from dataclasses import asdict, dataclass
from datetime import datetime
from functools import lru_cache
import json
from pathlib import Path
import sys

import cv2
import numpy as np

from labelled import RUNE_PAGE, catalogue, image, require_item_evidence, sample_key, sha
from review_queue import (BASES, HANDLING, ORDINARY, REVIEW, QuestionIndex, canonical_states, item,
                          rune_label, sheet, state_names)
from rune_data import cells, frame

HOLD_FILE = Path(__file__).resolve().with_name('learn-hold.json')   # the same file as learn.HOLD_FILE


def is_held(line):
    """learn.is_held without the import of learn (it pulls in the model code, onnxruntime, OCR; review 62 L): with a Python that lacks
    those packages a plain answer lookup must still work. When learn is already loaded it answers (patches of learn.load_hold apply)."""
    learn = sys.modules.get('learn')
    if learn is not None:
        return learn.is_held(line)
    try:
        hold = json.loads(HOLD_FILE.read_text(encoding='utf-8')).get('items', {}) if HOLD_FILE.is_file() else {}
    except (OSError, ValueError):
        return True   # an unreadable hold file fails closed: nothing opens a rule
    entry = hold.get(line.get('id'))
    return bool(entry and line.get('who') == 'user' and line.get('time') == entry.get('answer_time'))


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


def crop_hash(raw):
    if (not raw.startswith(b'\x89PNG\r\n\x1a\n\x00\x00\x00\rIHDR') or
            raw[16:24] != (180).to_bytes(4, 'big') * 2):
        raise ValueError('Expected a 180x180 cell PNG.')
    crop = cv2.imdecode(np.frombuffer(raw, np.uint8), cv2.IMREAD_UNCHANGED)
    if crop is None or crop.shape != (180, 180, 3) or crop.dtype != np.uint8:
        raise ValueError('Expected one 180x180 RGB cell.')
    return sha(crop.tobytes())


def user_answers(review, public, portable, skipped=None, crops=None):
    """Yield (sample, time, pixels, base, state, handling) of every valid local and portable user answer.

    Work order 62: one local answer whose evidence is unusable (the source frame changed or is missing, the crop does not
    match the frame, an inconsistent row) is skipped ALONE. It is appended to SKIPPED as (key, reason) and its sample is
    blocked, so no older answer of the same cell takes its place. The other answers stay usable. (Before, one overwritten
    source frame, found live as arena-t1/f2.png, made the whole store invalid and every drag was refused.)
    CROPS (a dict, optional) receives {pixel hash: PNG bytes} of every answer that is yielded: the exemplars of the kinds."""
    @lru_cache(maxsize=4)
    def source_pixels(path, frame_hash):
        return tuple(sha(cell.tobytes()) for cell in cells(frame(Path(path), True)))

    questions = QuestionIndex(review)
    local, blocked = [], set()
    for key, r in sheet(review).items():
        sample = None
        try:
            meta = item(review, key)
            if meta['kind'] != 'cells':
                continue
            sample = sample_key(meta)
            if not questions.recognition(key, meta):
                # A portable row has no local question ID. Do not let it bypass a block.
                blocked.add(sample)
                continue
            if r.get('source') != 'user' or r.get('who') != 'user' or r.get('answer'):
                continue
            if is_held(r):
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
            if crops is not None:
                crops[pixels] = (review / 'items' / key / 'crop.png').read_bytes()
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
        raw = image(public, r)
        pixels = crop_hash(raw)
        if pixels != r['pixel_hash']:
            raise ValueError('Portable rune pixels changed.')
        if crops is not None:
            crops[pixels] = raw
        yield sample, r['time'], pixels, r['type'], r['state'], r['handling']


class KnownStates:
    def __init__(self, review=REVIEW, public=None):
        review = Path(review)
        self.by_state = defaultdict(set)
        self.by_crop = defaultdict(set)
        self.conflicts = set()
        self.skipped = []   # (item key, reason) of every local answer that was skipped alone (work order 62)
        self._crops = {}    # pixel hash -> PNG bytes of the answered crops (the exemplars of the kinds)
        versions = defaultdict(dict)
        public = Path(public) if public is not None else review.parent / 'labelled'
        portable = catalogue(public)
        for sample, when, pixels, base, state, handling in user_answers(review, public, portable, self.skipped, self._crops):
            stamp = datetime.fromisoformat(when or '')
            if stamp.utcoffset() is None:
                raise ValueError('Missing user answer time offset.')
            key = base, tuple(sorted(canonical_states(state_names(state))))   # work order 74: the old name shield is the state blessed
            versions[sample].setdefault(stamp, set()).add((pixels, key, handling))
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
                if len(latest) > 1:
                    self.conflicts.add(key)
        for keys in self.by_crop.values():
            if len(keys) > 1:
                self.conflicts.update(keys)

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
        if len(handlings) != 1:
            return None, f'the user answers for the state {state} give different handling: {sorted(handlings)}'
        handling, = handlings
        if handling == 'unknown':
            return None, f'the user answer for the state {state} has no handling rule'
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
        keys = self.by_crop.get(crop_hash(png), set())
        if len(keys) != 1:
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
