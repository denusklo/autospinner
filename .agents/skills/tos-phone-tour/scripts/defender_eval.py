"""Offline tool of work order 72: build the icon library of defender.py from recorded frames, and judge the reader on every recorded arena wave.

  defender_eval.py build            cut the templates of LABELS from the recorded frames into fixtures/defender/ (needs the recordings)
  defender_eval.py table [--md F]   every recorded arena wave: the frame, the kind that defender.py reads, what the live operator played, agree or not
  defender_eval.py frames           cut the strips of the test pictures into fixtures/defender/frames/ (test_defender.py reads them)
  defender_eval.py loo              leave-one-out: each template is taken out and its own frame is read again (how far the reading generalises)

The recordings are read from the main folder (read only; TOS_SHOTS wins), like replay_session.py does. The labels are what the live
operator did on that wave (the spin options in actions.log, the reports ARENA-1209-REPORT.md and ARENA.md, the user's answers quoted in them).
"""
import argparse
import json
import sys
from pathlib import Path

import cv2
import numpy as np

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))
sys.path.insert(0, str(HERE.parents[3] / 'phone' / 'tools'))

import defender
import drag

# id -> (session, frame name as parse_actions gives it, kind, param, why that label)
LABELS = {
    # ---- arena-1209 (tower 欸不是, battles 1 to 3; tower 鄧肯, battles 4 and 5) ------------------------------------------------------
    'hourglass': ('arena-1209', 't1', 'time_cut', '', 'report: "1 time-cut hourglass"; played plain with the user floor 5+'),
    'combo5': ('arena-1209', 't3', 'combo_floor', '5', 'report: wave 2 ">=5 combo"; live --first-combos=5+; c3a at 6+ with no damage: the shield is real'),
    'combo5_glow': ('arena-1209', 'q7', 'combo_floor', '5', 'battle 4 wave 3 ">=5 combo", fire glow behind the marker; live 6+/7+'),
    'combo5_purple': ('arena-t1', 't3', 'combo_floor', '5', 'tower 1 wave 2 ">=5 combo" on a purple effect; live --first-combos=5+'),
    'puzzle': ('arena-1209', 'b1w3', 'puzzle', '', 'report: wave 3 puzzle shape; played by hand with --puzzle'),
    'cross': ('arena-1209', 't4', 'none', 'gold cross', 'report: wave 4 "Kamen Rider Light icon", user: no shield, 5+'),
    'orb': ('arena-1209', 'z7', 'none', 'orange orb', 'report: battle 4 wave 2 "orange orb icon", user: no shield; live 7+'),
    'shield3': ('arena-1209', 't6', 'five_colour', '', 'report: wave 5 Himiko five-colour; live --first-wave-have=w,f,g,l,d'),
    'shield_dl': ('arena-1209', 'x7', 'colour_shield', 'd,l', 'report: battle 4 wave 1 Dark+Light shield; live --first-wave-have=d,l'),
    'flame': ('arena-1209', 'p7', 'clear_all', 'f', 'report: battle 4 wave 4 red flame icon: user first-clear-all Fire; live --clear-all=f'),
    # ---- arena-t1 (battles 1 to 5, five towers) -------------------------------------------------------------------------------------
    'shield_dl_b': ('arena-t1', 't5', 'colour_shield', 'd,l', 'live --first-wave-have=d,l (Dark+Light shield)'),
    'shield4': ('arena-t1', 'q4', 'five_colour', '', 'live --first-wave-have=w,f,g,l,d'),
    'whirl': ('arena-t1', 't9', 'start_end', '', 'live --start=5,4 --end=3,2 (GO and END tags)'),
    'six': ('arena-t1', 'u1', 'combo_exact', '6', 'live --first-combos=6 (exact)'),
    'swap_w': ('arena-t1', 'v1', 'clear_all', 'w', 'live --clear-all=w'),
    'swap_w_b': ('arena-t1', 'p2', 'clear_all', 'w', 'live --clear-all=w'),
    'lock_g': ('arena-t1', 'v2', 'lock', 'g', 'skill text: locks Wood runes before each move, a locked rune cleared = team attack -20%'),
    'crest_g': ('arena-t1', 'w1', 'first_no', 'g', 'live --first-wave-no=g'),
    'crest_f': ('arena-t1', 'q3', 'first_no', 'f', 'live --first-wave-no=f'),
    'star10': ('arena-t1', 'q1', 'unknown', 'star with a number', 'star with a number (10, 7, 4, 3 on the same wave): the live operator mixed --clear-all=w and --first-combos=5+; meaning not established'),
    'star4': ('arena-t1', 'q2', 'unknown', 'star with a number', 'same wave, number 4'),
    'star7': ('arena-t1', 'g5', 'unknown', 'star with a number', 'same wave, number 7'),
    'star3': ('arena-t1', 'g6', 'unknown', 'star with a number', 'same wave, number 3'),
    # ---- clean backdrops and enemy art, played plain -------------------------------------------------------------------------------
    'none_panda': ('arena-1209', 't7', 'none', 'backdrop', 'report: wave 5 "panda no icon"; live 7+'),
    'none_cloud': ('arena-t1', 't1', 'none', 'backdrop', 'live --dry, plain'),
    'none_t4': ('arena-t1', 't4', 'none', 'backdrop', 'live --dry, plain'),
    'none_disc': ('arena-t1', 'u2', 'none', 'backdrop', 'no icon; the skill shows as no-entry signs on the board (marks.py)'),
    'none_armour': ('arena-t1', 'p1', 'none', 'backdrop', 'live --first-combos=6+, plain'),
}
DIGIT_BOX = {'combo5': (16, 5, 30, 26), 'combo5_glow': (16, 5, 30, 26), 'combo5_purple': (16, 5, 30, 26), 'six': (12, 8, 25, 29)}   # x0, y0, x1, y1 in the slot
GLYPH_BOX = {i: (8, 8, 32, 28) for i in ('shield3', 'shield_dl', 'shield_dl_b', 'shield4')}   # the dots of a shield
GLYPH_BOX.update({i: (9, 10, 27, 30) for i in ('flame', 'swap_w', 'swap_w_b')})          # the symbol inside the plate
EXTRA = {   # frames with no actions.log entry: id -> (path under the recordings, kind, param, why)
    'head_sword': ('arena-dec07-0052/b2/drag-gate-1796582318765861500.raw', 'unknown', 'head and sword',
                   'a plate with a head and a sword (高階 arena, dec 7): no label in any report'),
}


def shots():
    import replay_session as rs
    rs.use_main_folder_data()
    return rs.data_root()


def load(path):
    path = Path(path)
    if path.suffix == '.raw':
        return drag.raw_frame(path.read_bytes())
    image = cv2.imread(str(path), cv2.IMREAD_COLOR)
    if image is None:
        raise FileNotFoundError(path)
    return defender.small(image)


def turn_frame(root, session, name):
    import replay_session as rs
    for t in rs.parse_actions(root / session):
        if t.name == name and (root / session / t.ref).is_file():
            return load(root / session / t.ref), root / session / t.ref
    raise KeyError(f'{session}/{name}')


def build(out=defender.FIXTURES):
    root = shots()
    out.mkdir(parents=True, exist_ok=True)
    cd = cv2.imread(str(out / 'cd.png'), cv2.IMREAD_GRAYSCALE)
    entries = []
    sources = {}
    for ident, (session, name, kind, param, why) in LABELS.items():
        frame, path = turn_frame(root, session, name)
        sources[ident] = (frame, f'{session}/{path.name}', kind, param, why)
    for ident, (rel, kind, param, why) in EXTRA.items():
        sources[ident] = (load(root / rel), rel, kind, param, why)
    if cd is None:   # the label template comes from arena-1209 t1 (see defender.CD_TEMPLATE)
        frame = sources['hourglass'][0]
        y0, y1, x0, x1 = defender.CD_TEMPLATE
        cd = defender.redness(frame)[y0:y1, x0:x1]
        cv2.imwrite(str(out / 'cd.png'), cd)
    for ident, (frame, source, kind, param, why) in sources.items():
        x, score = defender.locate_cd(frame)
        if x is None:
            raise SystemExit(f'{ident}: no CD label in {source} (score {score:.2f})')
        cv2.imwrite(str(out / f'{ident}.png'), defender.window(frame, x))
        entry = dict(id=ident, file=f'{ident}.png', kind=kind, param=param, source=source, why=why)
        if kind == 'none' and param:
            entry['note'] = param
        if ident in GLYPH_BOX:
            entry['glyph_box'] = list(GLYPH_BOX[ident])
        if ident in DIGIT_BOX:
            entry['digit_box'] = list(DIGIT_BOX[ident])
        entries.append(entry)
    (out / 'library.json').write_text(json.dumps(dict(version=1, slot=[defender.SLOT_TOP, defender.SLOT_H, defender.SLOT_LEFT, defender.SLOT_W],
                                                      margin=defender.MARGIN, entries=entries), indent=1, ensure_ascii=False), encoding='utf-8')
    print(f'{len(entries)} templates in {out}')


# ---- test frames --------------------------------------------------------------------------------------------------------------------
# name -> (recorded frame under the recordings, the label that defender.py must read). Native captures of OTHER moments (and other towers where
# there is one) than the templates were cut from; test_defender.py reads them (no recording needed at test time).
TEST_FRAMES = {
    'hourglass': ('arena-1209/b2w1.png', 'time_cut'),
    'combo5': ('arena-run-20261203-193524/b3/w1.png', 'combo_floor:5'),
    'puzzle': ('arena-dec07-0052/b2/t4-puzzle.png', 'puzzle'),
    'shield_dl': ('arena-1209/b4w1.png', 'colour_shield:d,l'),
    'shield3': ('arena-1209/t5after.png', 'five_colour'),
    'shield4': ('arena-t1/f0.png', 'five_colour'),
    'flame': ('arena-dec07-0052/b1/inspect-fire-after.png', 'clear_all:f'),
    'swap_w': ('arena-t1/c.png', 'clear_all:w'),
    'crest_f': ('arena-t1/g8.png', 'first_no:f'),
    'crest_g': ('arena-t1/c5.png', 'first_no:g'),
    'whirl': ('arena-t1/b-now.png', 'start_end'),
    'six': ('arena-t1/b2w1.png', 'combo_exact:6'),
    'lock': ('arena-t1/v2-now.png', 'lock:g'),
    'orb': ('arena-1209/c2w2.png', 'none'),
    'backdrop': ('arena-run-20261203-193524/b3/t4.png', 'none'),
    'star': ('arena-t1/j2.png', 'unknown'),
}
FRAME_DIR = defender.FIXTURES / 'frames'


def make_test_frames():
    """Cut the strip of each TEST_FRAMES picture (rows 220 to 310, columns 60 to 250 of the 540x1170 reduction; the rest black) into fixtures/defender/frames/."""
    root = shots()
    FRAME_DIR.mkdir(parents=True, exist_ok=True)
    for name, (rel, label) in TEST_FRAMES.items():
        frame = load(root / rel)
        out = np.zeros_like(frame)
        out[220:310, 60:250] = frame[220:310, 60:250]
        got = defender.read(out).label
        if got != label:
            raise SystemExit(f'{name}: {rel} reads {got}, expected {label}')
        cv2.imwrite(str(FRAME_DIR / f'{name}.png'), out)
    (FRAME_DIR / 'labels.json').write_text(json.dumps({n: dict(source=r, label=l) for n, (r, l) in TEST_FRAMES.items()}, indent=1), encoding='utf-8')
    print(f'{len(TEST_FRAMES)} test frames in {FRAME_DIR}')


# ---- the table ----------------------------------------------------------------------------------------------------------------------
def live_constraints(options):
    """The shield rules in the live options: dict of colour sets and counts. A combo floor is the user's wish on a plain wave as well."""
    out = dict(have=set(), no=set(), clear=set(), start=False, floor=None, exact=None)
    for o in options:
        key, _, value = o[2:].partition('=')
        if key == 'first-wave-have':
            out['have'] |= set(value.split(','))
        elif key == 'first-wave-no':
            out['no'] |= set(value.split(','))
        elif key == 'clear-all':
            out['clear'] |= set(value.split(','))
        elif key in ('start', 'end'):
            out['start'] = True
        elif key == 'first-combos':
            if value.endswith('+'):
                out['floor'] = max(out['floor'] or 0, int(value[:-1]))
            elif value.isdigit():
                out['exact'] = int(value)
    return out


def agree(reading, options, played):
    """(verdict, text): `agree` the reading asks for what the live operator did; `stricter` it stops where the operator played; `LOOSER`
    the reading would let the wave be played with less than the live operator asked for (a finding); `n/a` no live ordinary move."""
    live = live_constraints(options)
    kind = reading.kind
    have_all = set('wfgld')
    if not played:
        return ('agree' if kind == 'puzzle' else 'n/a'), 'played by hand (no spin move): ' + ('puzzle' if kind == 'puzzle' else 'no option to compare')
    if kind in KINDS_STOP:
        return 'stricter', f'turn.py stops (plan_handoff:defender_skill:{kind}); live played with {" ".join(options) or "no option"}'
    if kind == 'none':
        extra = live['have'] | live['no'] | live['clear'] | ({'start'} if live['start'] else set())
        return ('agree' if not extra else 'LOOSER'), ('no colour rule played live' if not extra else f'live also played {" ".join(options)}')
    if kind == 'combo_floor':
        ok = (live['floor'] or 0) >= reading.floor or (live['exact'] or 0) >= reading.floor
        return ('agree' if ok else 'LOOSER'), f'live floor {live["floor"] or live["exact"]}'
    if kind == 'combo_exact':
        return ('agree' if live['exact'] == reading.floor else 'LOOSER'), f'live exact {live["exact"]}'
    if kind in ('colour_shield', 'five_colour'):
        want = set(reading.flags[0].partition('=')[2].split(','))
        return ('agree' if want <= live['have'] else 'LOOSER'), f'live have {",".join(sorted(live["have"])) or "none"}'
    if kind == 'clear_all':
        want = set(reading.flags[0].partition('=')[2].split(','))
        return ('agree' if want <= live['clear'] else 'LOOSER'), f'live clear-all {",".join(sorted(live["clear"])) or "none"}'
    if kind == 'first_no':
        want = set(reading.flags[0].partition('=')[2].split(','))
        return ('agree' if want <= live['no'] else 'LOOSER'), f'live first-wave-no {",".join(sorted(live["no"])) or "none"}'
    if kind == 'lock':
        return ('agree' if not (live['have'] or live['no'] or live['clear']) else 'LOOSER'), 'no colour rule played live (lock handled by the board marks)'
    return 'n/a', ''


KINDS_STOP = defender.KINDS_STOP


BOARD_MARKS = {('arena-t1', 2, 2): 'no icon: the skill (Water cannot be cleared) shows as grey no-entry signs on the Water runes; turn.py reads them (marks.py, --no-solvable=w), '
                                   'the live --first-wave-no=w asked for the same'}


def asked_options(battle, moves, waves):
    """{wave: options or None} of one recorded battle: everything the live operator asked for on that wave (every spin of it, a dry try that was
    never sent included: it belongs to the wave of the next sent move). None: the wave was played by hand (no spin at all)."""
    sent = [(t.order, w, t) for (t, _), w in zip(moves, waves)]
    asked = {w: None for _, w, _ in sent}
    for w in asked:
        spins = [t for _, ww, t in sent if ww == w and t.kind == 'spin']
        if spins:
            asked[w] = []
    for t in battle:
        if t.kind != 'spin':
            continue
        later = [w for o, w, _ in sent if o >= t.order]
        w = later[0] if later else sent[-1][1]
        asked[w] = (asked[w] or []) + [o for o in t.options if o != '--dry' and o not in (asked[w] or [])]
    return asked


def recorded_waves(session):
    """[(battle, wave, turn names, planning frame path, options of the last spin of the wave or None)] of a recorded arena session."""
    import replay_session as rs
    import turn_replay as tr
    root = shots()
    folder = root / session
    turns = rs.parse_actions(folder)
    out = []
    for number, battle in enumerate(tr.split_battles(folder, turns), 1):
        moves = tr.moves_of(folder, battle)
        if not moves:
            continue
        waves = tr.wave_numbers(folder, moves)
        by_wave = {}
        for (t, _), w in zip(moves, waves):
            by_wave.setdefault(w, []).append(t)
        asked = asked_options(battle, moves, waves)
        for w, ts in sorted(by_wave.items()):
            out.append((number, w, [t.name for t in ts], folder / ts[0].ref, asked[w]))
    return out


def table(sessions=('arena-1209', 'arena-t1'), md=None, crops=None):
    rows = []
    for session in sessions:
        for battle, wave, names, path, options in recorded_waves(session):
            frame = load(path)
            reading = defender.read(frame)
            verdict, text = agree(reading, options or [], options is not None)
            if verdict == 'LOOSER' and (session, battle, wave) in BOARD_MARKS:
                verdict, text = 'agree', BOARD_MARKS[(session, battle, wave)]
            crop_file = ''
            if crops:   # the icon slot, with the label above it, enlarged 4 times
                x, _ = defender.locate_cd(frame)
                if x is not None:
                    Path(crops).mkdir(parents=True, exist_ok=True)
                    crop_file = f'{session}-b{battle}w{wave}-{Path(path.name).stem}.png'.replace('.ref', '')
                    piece = frame[222:297, max(0, x - 8):x + 56]
                    cv2.imwrite(str(Path(crops) / crop_file), cv2.resize(piece, None, fx=4, fy=4, interpolation=cv2.INTER_CUBIC))
            rows.append((session, battle, wave, names, path.name, reading, options, verdict, text, crop_file))
    lines = ['| session | battle | wave | turns | frame | icon crop | kind read | flags | score/next | live options | verdict |', '|---|---|---|---|---|---|---|---|---|---|---|']
    counts = {}
    for session, battle, wave, names, frame, r, options, verdict, text, crop_file in rows:
        counts[verdict] = counts.get(verdict, 0) + 1
        lines.append(f'| {session} | {battle} | {wave} | {",".join(names)} | {frame} | {crop_file or "-"} | {r.label} | {" ".join(r.flags) or "-"} | '
                     f'{r.score:.2f}/{r.rival:.2f} | {" ".join(options) if options else ("by hand" if options is None else "none")} | {verdict}: {text} |')
    text = '\n'.join(lines) + '\n\n' + ', '.join(f'{k}: {v}' for k, v in sorted(counts.items())) + '\n'
    if md:
        Path(md).write_text(text, encoding='utf-8')
    print(text)
    return rows


def loo():
    """Each template out of the library, its own frame read again: kind read (is it the label? unknown is the safe answer)."""
    root = shots()
    full = defender.library()
    result = []
    for ident, entry, _, _ in list(full):
        defender._LIBRARY = [t for t in full if t[0] != ident]
        if entry['file'] and ident in LABELS:
            session, name = LABELS[ident][:2]
            frame, _ = turn_frame(root, session, name)
        else:
            frame = load(root / EXTRA[ident][0])
        r = defender.read(frame)
        label = (entry['kind'], entry.get('param', ''))
        same = (r.kind == label[0] and (not r.detail or r.detail == label[1]))
        verdict = 'same kind' if same else ('unknown (safe)' if r.kind == 'unknown' else ('WRONG' if not (label[0] == 'none' and r.kind == 'none') else 'same kind'))
        result.append((ident, entry['kind'], r.label, round(r.score, 2), verdict))
    defender._LIBRARY = full
    for row in result:
        print(' | '.join(map(str, row)))
    return result


def main(argv=None):
    p = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    p.add_argument('cmd', choices=('build', 'table', 'loo', 'frames'))
    p.add_argument('--md', help='write the table to this file')
    p.add_argument('--crops', help='write the icon crop of every row into this folder')
    p.add_argument('--sessions', default='arena-1209,arena-t1')
    a = p.parse_args(argv)
    if a.cmd == 'build':
        build()
    elif a.cmd == 'frames':
        make_test_frames()
    elif a.cmd == 'table':
        table(tuple(a.sessions.split(',')), a.md, a.crops)
    else:
        loo()
    return 0


if __name__ == '__main__':
    sys.stdout.reconfigure(encoding='utf-8')
    sys.exit(main())
