"""Look up a rune rule in saved user answers. This module sends no game input."""
import argparse
from collections import defaultdict
from dataclasses import asdict, dataclass
from datetime import datetime
from functools import lru_cache
import json
from pathlib import Path

import cv2
import numpy as np

from labelled import RUNE_PAGE, catalogue, image, require_item_evidence, sample_key, sha
from review_queue import (BASES, HANDLING, ORDINARY, REVIEW, QuestionIndex, item,
                          rune_label, sheet, state_names)
from rune_data import cells, frame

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


def user_answers(review, public, portable):
    @lru_cache(maxsize=4)
    def source_pixels(path, frame_hash):
        return tuple(sha(cell.tobytes()) for cell in cells(frame(Path(path), True)))

    questions = QuestionIndex(review)
    local, blocked = [], set()
    for key, r in sheet(review).items():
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
        base, state, handling = (r.get(k) or '' for k in ('base', 'state', 'handling'))
        if base not in BASES or handling not in HANDLING or rune_label(base, state) != r['label']:
            raise ValueError('Inconsistent local rune answer.')
        require_item_evidence(review, meta, r.get('evidence'))
        pixels = crop_hash((review / 'items' / key / 'crop.png').read_bytes())
        if pixels != meta['crop_hash'] or not (0 <= meta['col'] < 6 and 0 <= meta['row'] < 5):
            raise ValueError('Local rune evidence changed.')
        if pixels != source_pixels(meta['files']['pre'], meta['frame'])[6 * meta['row'] + meta['col']]:
            raise ValueError('Crop does not match the cited cell.')
        local.append((sample, r['time'], pixels, base, state, handling))
    yield from (answer for answer in local if answer[0] not in blocked)
    for sample, r in portable.items():
        # Legacy 'user-verified' does not distinguish a page answer from chat.
        if sample in blocked or r['source'] != RUNE_PAGE:
            continue
        pixels = crop_hash(image(public, r))
        if pixels != r['pixel_hash']:
            raise ValueError('Portable rune pixels changed.')
        yield sample, r['time'], pixels, r['type'], r['state'], r['handling']


class KnownStates:
    def __init__(self, review=REVIEW, public=None):
        review = Path(review)
        self.by_state = defaultdict(set)
        self.by_crop = defaultdict(set)
        self.conflicts = set()
        versions = defaultdict(dict)
        public = Path(public) if public is not None else review.parent / 'labelled'
        portable = catalogue(public)
        for sample, when, pixels, base, state, handling in user_answers(review, public, portable):
            stamp = datetime.fromisoformat(when or '')
            if stamp.utcoffset() is None:
                raise ValueError('Missing user answer time offset.')
            key = base, tuple(sorted(state_names(state)))
            versions[sample].setdefault(stamp, set()).add((pixels, key, handling))
        for sample, history in versions.items():
            stamp = max(history)
            latest = history[stamp]
            old = portable.get(sample)
            if old and old['source'] == 'user-verified' and old['type'] != 'portrait' and datetime.fromisoformat(old['time']) >= stamp:
                # An ambiguous newer or tied export can veto stale evidence, never supply a rule.
                legacy = (old['pixel_hash'], (old['type'], tuple(sorted(state_names(old['state'])))), old['handling'])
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

    def lookup(self, base, state):
        """Use the independently identified base and all marks, not a model guess."""
        key = base, tuple(sorted(state_names(state)))
        answers = self.by_state.get(key, set())
        if key in self.conflicts or len(answers) > 1:
            return Rule(reason='conflicting user answers')
        if not answers:
            return Rule(reason='no user answer for this base and state set')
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



def _help(topic):
    import sys
    for stream in (sys.stdout, sys.stderr):
        if hasattr(stream, 'reconfigure'):
            stream.reconfigure(encoding='utf-8', errors='replace')
    return (Path(__file__).resolve().parents[2]/'.agents/skills/tos-phone-tour/scripts/help'/f'{topic}.txt').read_text(encoding='utf-8')


def main(args=None):
    parser = argparse.ArgumentParser(epilog=_help('states'), formatter_class=argparse.RawDescriptionHelpFormatter, description=__doc__)
    group = parser.add_mutually_exclusive_group(required=True)
    group.add_argument('--cell', nargs=2, metavar=('BASE', 'STATES'))
    group.add_argument('--crop', type=Path)
    parser.add_argument('--review', type=Path, default=REVIEW)
    parser.add_argument('--disguise-ruled-out', action='store_true',
                        help='Independent current evidence excludes disguise for this cell.')
    a = parser.parse_args(args)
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
