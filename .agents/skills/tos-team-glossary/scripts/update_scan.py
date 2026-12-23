"""Update scan of the ordinary backpack (read-only): scan_backpack.py --update RUN_OLD RUN_NEW.

Walks the grid ONCE (same inputs, gates and rules as the full scan: long-press of one portrait, scroll swipe,
BACK, one chat-room X recovery). Every visible portrait is compared with the saved crops of RUN_OLD (tolerant
compare of work order 46b, `crop_score`). Only a card whose portrait matches no old crop is opened and recorded in
RUN_NEW. The walk never assumes where new cards are and never stops early: the list is complete when every slot of
the new count has a decision (matched to an old crop, or opened).

Counts, not copies: copies of one card look the same, so the walk can only compare counts per card. Old rows are
grouped by card number (rows without one: alone); a group that has more matches than old rows adds `copy` rows
(identity copied from the old row, status `copy`: NOT confirmed, level and skill unknown); a group with fewer matches
leaves old rows without a partner. A leftover old row is `removed` unless a newly opened card of the same number covers
it (portrait changed: `reread`). Which copy of a group was added or removed is not known (`copy_not_identified`).

A card that was opened and has the SAME detail page and the SAME portrait as an earlier opened card of this run is a copy of
it (work order 117, issue #34): the record refuses a second slot with a byte-equal detail capture, so the walk decides it
as kind `copy` (identity copied from the opened card, status `copy`, NOT confirmed) instead of a refusal. A detail page that
is equal but a portrait that is not stays refused.

Nothing in RUN_OLD is changed. `update.json` and `update_walk.json` are written in RUN_NEW. The export
(`export_merged`, `inventory.csv` with the columns update, old_slot, note) merges old and new rows and marks removed rows
with status `removed` (never counted as owned by `identified`).
"""
import csv
import io
import json
from pathlib import Path

import cv2
import numpy as np

import scan_backpack as sb
import inventory as inv
from card_identity import atomic, identified

WALK = 'update_walk.json'
PLAN = 'update.json'
THUMB = 10          # side of the coarse thumbnail used to rank old crops
MAX_FAILS = 4       # verified non-matching candidates before a portrait counts as new
UPDATE_FIELDS = inv.FIELDS + ('update', 'old_slot', 'note')
DUPLICATE_REFUSAL = 'already belongs to another slot'   # the text of inventory.record for a detail capture that another slot owns
DECIDED = ('matched', 'copy')   # walk kinds that need no press


def thumb(crop):
    """Coarse, blurred thumbnail of a portrait: a cheap pre-filter, never the decision."""
    small = cv2.resize(cv2.GaussianBlur(crop, (0, 0), 3), (THUMB, THUMB), interpolation=cv2.INTER_AREA)
    return small.astype(np.int16).ravel()


def group_key(row):
    """Copies of one card share the card number; a row without a number stands alone."""
    card_id = str(row.get('card_id') or '').strip()
    return f'id{card_id}' if card_id else f"slot{row['slot']}"


class OldIndex:
    """Read-only view of RUN_OLD: rows, saved crops, coarse thumbnails."""

    def __init__(self, old_run, allow_pending=False):
        self.run = Path(old_run).resolve()
        if not (self.run / 'progress.json').is_file():
            raise ValueError(f'{self.run} has no progress.json: not an inventory run.')
        state = inv.load(self.run)
        self.scan_id, self.anchor = state['scan_id'], state.get('anchor')
        self.rows = {int(k): r for k, r in state['rows'].items()}
        if not self.rows:
            raise ValueError('The old run has no saved slots.')
        pending = sorted(s for s, r in self.rows.items() if not identified(r))
        if pending and not allow_pending:
            raise ValueError(f'The old run has {len(pending)} unresolved slots (first {pending[0]}); resolve them or use '
                             '--allow-pending-old (matching then uses their portraits, their identity stays unresolved).')
        self.slots, self.crops, vectors, missing = [], {}, [], []
        for slot in sorted(self.rows):
            row = self.rows[slot]
            path = self.run / row['crop'] if row.get('crop') else None
            crop = cv2.imread(str(path)) if path and path.is_file() else None
            if crop is None or crop.shape[:2] != (2 * sb.portraits.HALF, 2 * sb.portraits.HALF):
                missing.append(slot)
                continue
            self.slots.append(slot)
            self.crops[slot] = crop
            vectors.append(thumb(crop))
        if missing:
            raise ValueError(f'The old run has no readable portrait crop for {len(missing)} slots (first {missing[0]}); '
                             'no card is guessed. Scan again or restore the crops.')
        self.matrix = np.array(vectors, dtype=np.int16)

    def rank(self, vector):
        """Old slots, nearest thumbnail first."""
        distance = np.abs(self.matrix - vector).sum(1)
        return [self.slots[i] for i in np.argsort(distance, kind='stable')]


def sort_difference(old_anchor, new_anchor):
    """Why the sort of the phone differs from the old run, or ''. anchor = [count, sort label, arrow digest]."""
    if not old_anchor or not new_anchor:
        return 'the sort order of one run is unknown'
    if list(old_anchor[1:2]) != list(new_anchor[1:2]):
        return f'sort label {new_anchor[1]!r} now, {old_anchor[1]!r} in the old run'
    if len(old_anchor) > 2 and len(new_anchor) > 2 and old_anchor[2] != new_anchor[2]:
        return f'sort label {new_anchor[1]!r} is the same, but the direction arrow differs from the old run'
    return ''


# ---------------------------------------------------------------- the plan (pure data, no phone)

def plan_update(old_rows, walk, new_rows, total):
    """Decide what changed. old_rows {slot: row}; walk {slot: {kind: matched|new, old_slot}}; new_rows {slot: row} of the cards
    that were opened. Returns a dict; every old row and every walked slot is accounted for exactly once."""
    walk = {int(s): d for s, d in walk.items()}
    problems = []
    undecided = sorted(set(range(1, total + 1)) - set(walk))
    if undecided:
        problems.append(f'{len(undecided)} slots have no decision (first {undecided[0]})')
    groups, walked = {}, {}
    for slot, row in sorted(old_rows.items()):
        groups.setdefault(group_key(row), []).append(slot)
    for slot, d in sorted(walk.items()):
        if d['kind'] == 'matched':
            walked.setdefault(group_key(old_rows[d['old_slot']]), []).append(slot)
    kept, copies, leftover, new_copies = [], [], {}, []
    for key, old_slots in groups.items():
        free, slots = list(old_slots), walked.get(key, [])
        pairs, rest = [], []
        for slot in slots:                      # the old row the portrait matched, when it is still free
            hit = walk[slot]['old_slot']
            if hit in free:
                free.remove(hit)
                pairs.append((slot, hit))
            else:
                rest.append(slot)
        for slot in rest:                       # the next free old row of the same card
            if free:
                pairs.append((slot, free.pop(0)))
            else:
                copies.append(dict(slot=slot, key=key, like=old_slots[0], group_size=len(old_slots)))
        kept += [dict(slot=s, old_slot=o) for s, o in pairs]
        if free:
            leftover[key] = free
    for key in walked:
        if key not in groups:                   # cannot happen: a match always names an old row
            problems.append(f'walk names a card {key} that is not in the old run')
    for slot, d in sorted(walk.items()):         # a copy of a card that this run opened (same detail page, same portrait)
        if d['kind'] == 'copy':
            like = int(d.get('like') or 0)
            if like in new_rows and like != slot and walk.get(like, {}).get('kind') == 'new':
                new_copies.append(dict(slot=slot, like=like))
            else:
                problems.append(f'slot {slot} is a copy of slot {like}, which is not an opened and recorded card of this run')
    new, reread, removed = [], [], []
    opened = {s: new_rows.get(s) for s, d in walk.items() if d['kind'] == 'new'}
    for slot, row in sorted(opened.items()):
        if row is None:
            problems.append(f'slot {slot} was opened but not recorded (scan again to resume)')
            continue
        key = group_key(row) if identified(row) else None
        if key and leftover.get(key):
            reread.append(dict(slot=slot, old_slot=leftover[key].pop(0)))
        else:
            new.append(dict(slot=slot))
    for key, olds in leftover.items():
        for old in olds:
            removed.append(dict(old_slot=old, key=key, group_size=len(groups[key])))
    accounted = len(kept) + len(copies) + len(new) + len(reread) + len(new_copies)
    if accounted != len(walk):
        problems.append(f'accounted {accounted} slots but the walk has {len(walk)}')
    old_accounted = len(kept) + len(reread) + len(removed)
    if old_accounted != len(old_rows):
        problems.append(f'accounted {old_accounted} old rows but the old run has {len(old_rows)}')
    return dict(kept=kept, copies=copies, new_copies=new_copies, new=new, reread=reread, removed=removed, problems=problems,
                complete=not undecided and not problems, total=total, old_total=len(old_rows),
                unresolved_new=sorted(s for s, r in opened.items() if r is not None and not identified(r)))


def describe(plan, old_rows, new_rows):
    """update.json: the plan with the names, for a person."""
    def name(row):
        return dict(card_id=row.get('card_id'), name=row.get('name', ''))
    return dict(
        complete=plan['complete'], problems=plan['problems'], new_total=plan['total'], old_total=plan['old_total'],
        matched=len(plan['kept']) + len(plan['copies']),
        copies_of_new=[dict(slot=e['slot'], like_slot=e['like'], copy_not_identified=True, **name(new_rows[e['like']]))
                       for e in plan['new_copies']],
        new=[dict(slot=e['slot'], status=new_rows[e['slot']]['status'], **name(new_rows[e['slot']])) for e in plan['new']],
        reread=[dict(slot=e['slot'], old_slot=e['old_slot'], **name(new_rows[e['slot']])) for e in plan['reread']],
        copies_added=[dict(slot=e['slot'], like_old_slot=e['like'], copy_not_identified=True, **name(old_rows[e['like']]))
                      for e in plan['copies']],
        removed=[dict(old_slot=e['old_slot'], copy_not_identified=e['group_size'] > 1, **name(old_rows[e['old_slot']]))
                 for e in plan['removed']],
        unresolved_new=plan['unresolved_new'])


# ---------------------------------------------------------------- the walk

class UpdateScanner(sb.Scanner):
    def __init__(self, device, run, reader, index, *, allow_sort_change=False, **kw):
        super().__init__(device, run, reader, **kw)
        self.index, self.allow_sort_change = index, allow_sort_change
        self.walk, self.complete = {}, False
        self.copies = {}    # {slot: slot of the opened card it copies}; set by the worker thread, merged into the walk by save_walk

    # --- checkpoint of the walk
    def load_walk(self):
        path = self.run / WALK
        if not path.is_file():
            return
        data = json.loads(path.read_text(encoding='utf-8'))
        if data.get('old_scan_id') != self.index.scan_id or data.get('old_run') != str(self.index.run):
            raise sb.ScanStop('This run directory belongs to another old run (scan ID or path differ). Use a new RUN_NEW.')
        self.walk = {int(s): d for s, d in data['walk'].items()}

    def save_walk(self):
        for slot, like in dict(self.copies).items():
            self.walk[slot] = dict(kind='copy', like=like)
        data = dict(old_run=str(self.index.run), old_scan_id=self.index.scan_id, total=self.total, walk=self.walk)
        atomic(self.run / WALK, (json.dumps(data, indent=1, ensure_ascii=False) + '\n').encode())

    # --- start: the sort of the phone must be the sort of the old run
    def start(self):
        frame, anchor = super().start()
        why = sort_difference(self.index.anchor, anchor)
        if why and not self.allow_sort_change:
            self.stop_with(f'The sort differs from the old run: {why}. Set the old sort again, or use --allow-sort-change')
        if why:
            self.say(f'WARNING: {why}; continuing because of --allow-sort-change (the walk does not use positions)')
        return frame, anchor

    def crop_of(self, slot):
        if slot in self.crops:
            return self.crops[slot]
        d = self.walk.get(slot)
        if d and d['kind'] == 'matched':
            return self.index.crops[d['old_slot']]
        return super().crop_of(slot)

    # --- one portrait against the old crops
    def classify(self, frame, slot, col, cy, hint):
        """('matched', old_slot, (dy, dx)) or ('new',). No input."""
        row_index = round((cy - sb.FIRST_Y) / sb.GEO['row_pitch'])
        crop = sb.portraits.portrait(frame, col, row_index, cy)
        self.crops[slot] = crop
        fails = 0
        for old in self.index.rank(thumb(crop)):
            score = sb.crop_score(frame, col, cy, self.index.crops[old], hint)
            if sb.crop_ok(score):
                return 'matched', old, (score[2], score[3])
            fails += 1
            if fails >= MAX_FAILS:
                break
        return ('new',)

    def _scan(self, t0):
        frame, anchor = self.start()
        self.say(f'update scan: backpack {anchor[0]} sorted by {anchor[1]}; old run {self.index.run.name} has {len(self.index.rows)} rows; '
                 f'{len(self.recorded)} opened cards already in this run')
        self.load_walk()
        self.save_state(anchor=anchor, total=self.total, mode='update', old_run=str(self.index.run))
        self.start_worker()
        try:
            frame = self.to_top(frame)
            data, offset, hint = None, 0, (0, 0)
            while True:
                if data is None:
                    frame, data = self.grab()
                frame, data = self.settle_grid(frame, data, 'update walk')
                rows = self.rows_of(frame, offset)
                self.verify_overlap(frame, rows)
                todo = []
                for r in rows:                       # pass 1: compare every unseen portrait, no input
                    if not r['usable']:
                        continue
                    for col, cx in r['cells'].items():
                        slot = 5 * r['abs'] + col + 1
                        if slot > self.total or slot in self.attempted:
                            continue
                        known = self.walk.get(slot)
                        if known and known['kind'] in DECIDED:
                            continue
                        if known and known['kind'] == 'new' and slot in self.recorded:
                            continue
                        got = self.classify(frame, slot, col, r['cy'], hint)
                        if got[0] == 'matched':
                            hint = got[2]
                            self.walk[slot] = dict(kind='matched', old_slot=got[1])
                        else:
                            self.walk[slot] = dict(kind='new')
                            todo.append((slot, col, cx, r['cy']))
                self.save_walk()
                for slot, col, cx, cy in todo:       # pass 2: open only the cards no old crop matches
                    if self.max_slots is not None and self.new_count >= self.max_slots:
                        return self.finish(t0, self.new_count, 'max-slots reached')
                    row_index = round((cy - sb.FIRST_Y) / sb.GEO['row_pitch'])
                    frame, data = self.do_slot(frame, data, slot, col, cx, cy, row_index)
                    self.new_count += 1
                    self.save_state(total=self.total, last_slot=slot, offset=offset, attempted=len(self.attempted),
                                    refused=self.refused, serial=self.dev.serial, walked=len(self.walk),
                                    transport='wifi' if getattr(self.dev, 'allow_wifi', False) else 'usb')
                if all(s in self.walk and (self.walk[s]['kind'] in DECIDED or s in self.attempted or s in self.recorded)
                       for s in range(1, self.total + 1)):
                    return self.finish(t0, self.new_count, 'all slots decided')
                frame, data, shift = self.scroll(frame, offset)
                if shift <= 2:
                    missing = [s for s in range(1, self.total + 1) if s not in self.walk]
                    self.end_of_list_stop(missing, 'have no decision')
                if shift < 500:
                    frame, data, more = self.scroll(frame, offset + shift)
                    if more > 2:
                        self.stop_with(f'Short scroll ({shift} px) but the list moved again ({more} px): shift unreliable')
                offset += shift
                self.save_state(offset=offset)
        finally:
            self.finish_worker()

    def report_early_stop(self, t0):
        super().report_early_stop(t0)      # joins the worker first: its copy decisions are final
        if self.copies:                    # a stopped run keeps them, so the resume does not open those slots again
            self.save_walk()               # (only then: a run that stopped in start() has not read the saved walk and must not replace it)

    # --- a refused slot that is a copy of an opened card
    def refusal_handled(self, slot, job, exc):
        """Worker thread. The record refused slot `slot` because its detail capture is byte-equal to the one of another recorded
        slot. That is a copy of one card (copies show the same page) only when the PORTRAIT also matches that slot's saved portrait
        (the tolerant compare of the walk); then the slot is a decided copy. Anything else stays a refusal."""
        if DUPLICATE_REFUSAL not in str(exc):
            return False
        try:
            like = self.copy_of(slot, job)
        except (OSError, ValueError, KeyError):
            return False
        if like is None:
            return False
        self.copies[slot] = like
        self.results[slot] = dict(status='copy', like=like)
        self.say(f'slot {slot}: same detail page and same portrait as slot {like} (opened in this run): decided as a copy, not a refusal')
        return True

    def copy_of(self, slot, job):
        digest = inv.digest((self.run / job['detail']).read_bytes())
        rows = inv.load(self.run)['rows']
        owners = [int(k) for k, r in rows.items() if r.get('detail_sha256') == digest and int(k) != slot]
        if len(owners) != 1:
            return None
        row = rows[str(owners[0])]
        saved, frame = cv2.imread(str(self.run / row['crop'])), cv2.imread(str(self.run / job['grid']))
        if saved is None or frame is None or not sb.crop_ok(sb.crop_score(frame, job['col'], job['cy'], saved)):
            return None
        return owners[0]

    # --- end
    def finish(self, t0, count, reason):
        result = super().finish(t0, count, reason)
        self.complete = reason == 'all slots decided'
        self.save_walk()
        plan = write_plan(self.run, self.index)
        self.say(f'UPDATE: matched {plan["matched"]}, new {len(plan["new"])}, copies of a new card {len(plan["copies_of_new"])}, reread {len(plan["reread"])}, copies added '
                 f'{len(plan["copies_added"])}, removed {len(plan["removed"])}; complete {plan["complete"]}')
        return dict(result, update=dict(matched=plan['matched'], new=len(plan['new']), reread=len(plan['reread']),
                                        copies_of_new=len(plan['copies_of_new']), copies_added=len(plan['copies_added']), removed=len(plan['removed']),
                                        complete=plan['complete'], problems=plan['problems']))


def load_walk_file(new_run):
    path = Path(new_run) / WALK
    if not path.is_file():
        raise ValueError(f'{path} not found: run scan_backpack.py --update first.')
    return json.loads(path.read_text(encoding='utf-8'))


def write_plan(new_run, index):
    """Recompute update.json from RUN_NEW (walk and records) and the old index."""
    new_run = Path(new_run)
    walk = load_walk_file(new_run)
    state = inv.load(new_run)
    new_rows = {int(k): r for k, r in state['rows'].items()}
    plan = plan_update(index.rows, walk['walk'], new_rows, int(walk['total']))
    text = describe(plan, index.rows, new_rows)
    text.update(old_run=str(index.run), old_scan_id=index.scan_id, new_scan_id=state['scan_id'])
    atomic(new_run / PLAN, (json.dumps(text, indent=1, ensure_ascii=False) + '\n').encode())
    return text


# ---------------------------------------------------------------- export

def merged_rows(old_run, new_run, *, allow_pending_old=False):
    """[(row dict, crop source run)] of the merged list, in new-list order, then the removed rows."""
    index = OldIndex(old_run, allow_pending=allow_pending_old)
    walk = load_walk_file(new_run)
    if walk.get('old_scan_id') != index.scan_id:
        raise ValueError('RUN_NEW was walked against another old run (scan ID differs).')
    state = inv.load(Path(new_run))
    new_rows = {int(k): r for k, r in state['rows'].items()}
    plan = plan_update(index.rows, walk['walk'], new_rows, int(walk['total']))
    if not plan['complete']:
        raise ValueError('The update is not complete: ' + '; '.join(plan['problems'] or ['unknown']))
    old_run, new_run = Path(old_run).resolve(), Path(new_run).resolve()
    out = []
    for e in plan['kept']:
        r = dict(index.rows[e['old_slot']], slot=str(e['slot']), update='kept', old_slot=str(e['old_slot']), note='')
        out.append((e['slot'], r, old_run))
    for e in plan['copies']:
        like = index.rows[e['like']]
        r = {k: like.get(k, '') for k in ('snapshot', 'scan_id', 'name', 'card_id', 'attribute', 'race', 'rarity', 'crop')}
        note = (f'copy added by count: identity copied from old slot {e["like"]} by portrait, not opened; level, skill and '
                'stats unknown' + ('; which copy is new is not known' if e['group_size'] > 1 else ''))
        r.update(slot=str(e['slot']), status='copy', update='copy', old_slot='', note=note, source='')
        out.append((e['slot'], r, old_run))
    for e in plan['new']:
        r = dict(new_rows[e['slot']], update='new', old_slot='', note='')
        out.append((e['slot'], r, new_run))
    for e in plan['new_copies']:
        like = new_rows[e['like']]
        r = {k: like.get(k, '') for k in ('snapshot', 'scan_id', 'name', 'card_id', 'attribute', 'race', 'rarity', 'crop')}
        r.update(slot=str(e['slot']), status='copy', update='copy', old_slot='', source='',
                 note=f'copy added by count: same detail page and same portrait as the card opened at slot {e["like"]}; not recorded of its own; '
                      'level, skill and stats unknown')
        out.append((e['slot'], r, new_run))
    for e in plan['reread']:
        old = index.rows[e['old_slot']]
        r = dict(new_rows[e['slot']], update='reread', old_slot=str(e['old_slot']),
                 note=f'portrait of old slot {e["old_slot"]} changed; the card was opened again')
        out.append((e['slot'], r, new_run))
    out.sort(key=lambda t: t[0])
    rows = [(r, src) for _, r, src in out]
    for e in sorted(plan['removed'], key=lambda e: e['old_slot']):
        old = index.rows[e['old_slot']]
        note = 'not in the backpack any more'
        if e['group_size'] > 1:
            note += f'; one of {e["group_size"]} copies in the old run, which copy is not known'
        rows.append((dict(old, slot='', status='removed', update='removed', old_slot=str(e['old_slot']), note=note), old_run))
    return rows, plan


def crop_bytes(run, row):
    data = inv.saved(run, row['crop']).read_bytes()
    if row['crop'] != f'crops/{inv.digest(data)}.png':
        raise ValueError(f'Portrait of {row.get("name", "")} (slot {row.get("old_slot") or row.get("slot")}) changed.')
    return data


def export_merged(old_run, new_run, dest, *, allow_pending_old=False, queue=inv.review_queue.REVIEW):
    """Merge the old list and the update into dest/inventory.csv (immutable like inventory.export)."""
    dest = Path(dest)
    rows, plan = merged_rows(old_run, new_run, allow_pending_old=allow_pending_old)
    inv.check_export_answers(Path(new_run).resolve(), inv.load(Path(new_run).resolve())['rows'], queue)
    buf = io.StringIO(newline='')
    writer = csv.DictWriter(buf, UPDATE_FIELDS, extrasaction='ignore', lineterminator='\n')
    writer.writeheader()
    for r, run in rows:
        r = dict(r)
        r['source'] = r.get('source') or (inv.note_sources(r) if r.get('review_notes') else '')
        writer.writerow(r)
    data = buf.getvalue().encode()
    target = dest / 'inventory.csv'
    if target.exists() and target.read_bytes() != data:
        raise ValueError('Archive the previous snapshot first or export to a new directory.')
    for r, run in rows:
        inv.publish(dest / r['crop'], crop_bytes(run, r))
    inv.publish(target, data)
    return plan


def main(argv=None):
    import argparse
    import sys
    for stream in (sys.stdout, sys.stderr):
        if hasattr(stream, 'reconfigure'):
            stream.reconfigure(encoding='utf-8', errors='replace')
    p = argparse.ArgumentParser(description='Merge an update scan into one list (no phone, no network).')
    sub = p.add_subparsers(dest='cmd', required=True)
    e = sub.add_parser('export', help='Write DEST/inventory.csv (old rows + update, removed rows marked) and DEST/crops.')
    e.add_argument('old', type=Path)
    e.add_argument('new', type=Path)
    e.add_argument('dest', type=Path)
    e.add_argument('--allow-pending-old', action='store_true')
    s = sub.add_parser('plan', help='Recompute and print update.json of RUN_NEW.')
    s.add_argument('old', type=Path)
    s.add_argument('new', type=Path)
    s.add_argument('--allow-pending-old', action='store_true')
    a = p.parse_args(argv)
    try:
        if a.cmd == 'plan':
            print(json.dumps(write_plan(a.new, OldIndex(a.old, allow_pending=a.allow_pending_old)), ensure_ascii=False, indent=1))
        else:
            plan = export_merged(a.old, a.new, a.dest, allow_pending_old=a.allow_pending_old)
            print(f'exported {a.dest / "inventory.csv"}: new list {plan["total"]} slots, removed {len(plan["removed"])}')
    except (ValueError, OSError) as exc:
        print(f'STOPPED: {exc}', file=sys.stderr)
        return 2
    return 0


if __name__ == '__main__':
    import sys
    sys.exit(main())
