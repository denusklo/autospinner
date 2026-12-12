"""Store the two user answers of 2026-12-12 (work order 77) in the review store, with the user's words as remarks.

The user was shown two emulator pictures (emulator tour 2, phone/screenshots/emulator/tour2: fz01.png and p01.png) and answered in the chat:

  iced (凍結): "six Light runes with white ice crystals over the lower two-thirds, the yellow top still visible; the skill text says Light runes first
  become 凍結 and at the end of the turn get 冰封. My reading: this look is 凍結 = your 'iced' (can still dissolve); 冰封 is 'frozen'." User: "correct".
  position (yellow corner brackets): "two bottom-corner runes sit inside yellow corner brackets; the skill 符石轉光 says: at the end of the turn every rune of the
  same kind as the runes at the specified positions becomes Light. I believe the brackets mark those specified positions and are only information; the
  runes inside play normally." User: "correct".

Each answer is stored the way the pane form stores it (pane_answer.prepare + save, source `user`, human_label), one for ONE cell that shows the look. One answer for any
cell names the kind (known_states.kind_handling): the handling of `iced` is `must clear`, the same as the two older iced answers of 2026-12-06 (heart:iced, fire:iced),
because the kind rule needs ONE handling per state; the code does not force the clearing (a plan note says that clearing iced runes this turn is usually wanted).
The handling of `position` is `normal (no special rule)`.

  python phone/tools/record_answers_20261212.py --review DIR [--frames DIR] [--datasets DIR] [--dry]

--frames is the folder of fz01.png and p01.png (default: the emulator tour 2 folder of the main checkout). --dry prints what would be stored. The frames must stay where they
are: the evidence of an answer is the source frame. Run it once, by the commander, against the real store; it refuses to store the same answer twice."""
import argparse
import json
from pathlib import Path
import sys

import pane_answer
import review_queue as q
from model_store import DATASETS

DEFAULT_FRAMES = Path(r'C:\Projects\autospinner\phone\screenshots\emulator\tour2')
USER_WORDS = {
    'iced': ('User, 2026-12-12, shown the emulator picture fz01.png (six Light runes, skill 凍結之光): "six Light runes with white ice crystals over the lower '
             'two-thirds, the yellow top still visible; the skill text says Light runes first become 凍結 and at the end of the turn get 冰封. My reading: this '
             "look is 凍結 = your 'iced' (can still dissolve); 冰封 is 'frozen'.\" User: \"correct\". The rune dissolves like any rune; at the end of the turn it "
             'becomes frozen when it was not dissolved (a plan note, not forced). Handling must clear = the saved answers of 2026-12-06.'),
    'position': ('User, 2026-12-12, shown the emulator picture p01.png (skill 符石轉光): "two bottom-corner runes sit inside yellow corner brackets; the skill 符石轉光 '
                 'says: at the end of the turn every rune of the same kind as the runes at the specified positions becomes Light. I believe the brackets mark those '
                 'specified positions and are only information; the runes inside play normally." User: "correct".'),
}
ANSWERS = (
    dict(frame='fz01.png', cell='4,0', base='light', states=['iced'], handling='must clear', remarks=USER_WORDS['iced']),
    dict(frame='p01.png', cell='0,4', base='dark', states=['position'], handling=q.ORDINARY, remarks=USER_WORDS['position']),
)


def main(argv=None, out=None):
    out = out or sys.stdout
    p = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    p.add_argument('--review', type=Path, default=q.REVIEW)
    p.add_argument('--datasets', type=Path, default=DATASETS)
    p.add_argument('--frames', type=Path, default=DEFAULT_FRAMES)
    p.add_argument('--dry', action='store_true')
    a = p.parse_args(argv)
    result = []
    for one in ANSWERS:
        frame = (a.frames / one['frame']).resolve()
        if a.dry:
            result.append(dict(frame=str(frame), cell=one['cell'], base=one['base'], states=one['states'], handling=one['handling'], status='dry'))
            continue
        question = pane_answer.prepare(frame, one['cell'], None, a.review)
        key = question['key']
        row = q.sheet(a.review).get(key)
        if row and row.get('who') == 'user' and row.get('source') == 'user':   # the key follows from the frame and the cell: the same question
            result.append(dict(frame=str(frame), cell=one['cell'], key=key, status='already stored', answer=dict(base=row.get('base'), state=row.get('state'), handling=row.get('handling'))))
            continue
        payload = dict(key=key, base=one['base'], states=one['states'], handling=one['handling'], remarks=one['remarks'])
        saved = pane_answer.save(payload, a.review, a.datasets, run_learn=False)
        result.append(dict(frame=str(frame), cell=one['cell'], key=key, status=saved['status'], answer=saved['answer']))
    print(json.dumps(result, ensure_ascii=False, indent=1), file=out)
    return 0


if __name__ == '__main__':
    for stream in (sys.stdout, sys.stderr):
        if hasattr(stream, 'reconfigure'):
            stream.reconfigure(encoding='utf-8')
    sys.exit(main())
