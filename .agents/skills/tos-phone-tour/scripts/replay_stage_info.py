"""Work order 97: replay the READING side of a recorded run of stage_info.py on its saved frames (no phone, no input).

  replay_stage_info.py RUN_DIR [--out DIR] [--swipe 400] [--stage NAME]

RUN_DIR holds `progress.json` and `frames/` of a live run (the sections of progress.json name their views `frames` and their number frames `sticky_frames`). Every section is read again with the
CURRENT reading code: the scroll between two views is measured by `stage_reader.shift` and, when the views overlap too little (the live run swiped 400 px, which scrolls 417 px), taken from the
swipe (`SCROLL_GAIN`, work order 97); the text is read by the OCR and the known-text step, the names by the known names. The result is written as STAGE-INFO.json and STAGE-INFO.md in OUT.
It does not replay the WALK (taps and captures): the live run saved only the frames that its readings needed (39 of 206 looks).
"""
import argparse
import json
from pathlib import Path
import sys

import stage_info as S
import stage_reader as R


def section_of(run_dir, bar, swipe_len):
    """The `section` dict that `Reader.read_section` takes, from a bar of progress.json: views with offsets (measured, else from the swipe), the number frames."""
    frames = Path(run_dir) / 'frames'
    names = bar['frames']
    shots, offset, prev = [], 0, None
    expected = round(S.SCROLL_GAIN * swipe_len)
    for k, name in enumerate(names):
        frame = R.load(frames / name)
        if prev is not None:
            dy = R.shift(prev, frame)
            offset += dy if dy is not None else expected
        shots.append(dict(id=int(name[:3]), offset=offset))
        prev = frame
    return dict(shots=shots, sticky=[int(x[:3]) for x in bar['sticky_frames']], bar=bar.get('bar'), flags=[])


def replay(run_dir, swipe_len=400, known=None, names=None, say=print):
    """The waves of a recorded run, read again: [{label, index, enemies: [{index, bars: [bar]}]}] in the form of progress.json."""
    run_dir = Path(run_dir)
    progress = json.loads((run_dir / 'progress.json').read_text(encoding='utf-8'))
    reader = S.Reader(known if known is not None else R.load_known(S.SEED), names=names)
    out = []
    for w in progress['waves']:
        wave = dict(label=w['label'], index=w['index'], enemies=[], flags=[])
        for e in w['enemies']:
            enemy = dict(index=e['index'], bars=[], flags=[])
            for bar in e['bars']:
                section = section_of(run_dir, bar, swipe_len)
                ids = {sh['id'] for sh in section['shots']} | set(section['sticky'])
                frames = {i: R.load(run_dir / 'frames' / f'{i:03d}.png') for i in ids}
                section['label'], section['enemy'] = w['label'], e['index']
                section['future'] = reader.submit(reader.read_section, section, frames)
                enemy['bars'].append(S.Walker.resolve_section(None, section) | dict(frames=bar['frames']))
                say(f'  {w["label"]} enemy {e["index"]} bar {bar.get("bar")}: {len(section["shots"])} view(s)')
            wave['enemies'].append(enemy)
        wave['enemy_count'] = len(wave['enemies'])
        out.append(wave)
    return out


def main(argv=None):
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument('run_dir', type=Path)
    ap.add_argument('--out', type=Path)
    ap.add_argument('--swipe', type=int, default=400, help='the length of the inner swipe of the recorded run in px (live run of 2026-12-18: 400)')
    ap.add_argument('--stage', default='recorded run')
    a = ap.parse_args(argv)
    waves = replay(a.run_dir, a.swipe)
    out = a.out or a.run_dir / 'replay'
    (out / 'frames').mkdir(parents=True, exist_ok=True)
    for f in (a.run_dir / 'frames').glob('*.png'):   # the crops are cut from the frames of the folder
        if not (out / 'frames' / f.name).exists():
            (out / 'frames' / f.name).write_bytes(f.read_bytes())
    S.write_outputs(out, a.stage, waves, ['replay of a recorded run: the reading side only (work order 97)'])
    print(f'written {out / "STAGE-INFO.md"}')
    return 0


if __name__ == '__main__':
    sys.stdout.reconfigure(encoding='utf-8')
    sys.exit(main())
