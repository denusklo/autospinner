"""Read a saved team screen or rank five distinct copies in one inventory snapshot."""
import argparse
import json
from pathlib import Path
import re
import sys

from glossary import accepted
from inventory import digest, identified, name_key, normalize, screen, unique

DRAGON = name_key('卿雲護庇・蒼璧')


def team_screen(path, reader):
    image = screen.read_frame(path)
    h, w = image.shape[:2]
    if abs(w / h - 1080 / 2340) > .002:
        raise ValueError('Use a full team screen.')
    rows = [(t, x / w, y / h) for t, s, x, y in screen.rows(reader, image) if s >= .78]
    def at(box, pattern):
        x, y, X, Y = box
        return unique(m[1] for t, a, b in rows if x <= a <= X and y <= b <= Y
                      if (m := re.fullmatch(pattern, normalize(t.replace('-', '至')))))
    team = at((.06, .164, .35, .195), r'[队隧]伍(\d+至\d+)').replace('至', '-')
    if not team or not at((.69, .105, .97, .15), r'(分享[队隧]伍)'):
        raise ValueError('Cannot identify the edit-team screen and team number.')
    cds = [at((i / 5, .235, (i + 1) / 5, .261), r'cd(\d+)') or None for i in range(5)]
    return dict(team=team, slots=[dict(role='leader' if i == 0 else 'member', name=None, cd=cd)
                                  for i, cd in enumerate(cds)],
                hp=at((.53, .388, .66, .414), r'(\d+)') or None,
                recovery=at((.85, .388, .97, .414), r'(\d+)') or None,
                image=path.name, sha256=digest(path.read_bytes()))


def candidate(rows, purpose, leader_slot=None):
    def stat(r, k):
        return int(r[k]) if re.fullmatch(r'[0-9]+', r.get(k, '')) else 0
    pool = [r for r in rows if identified(r) and r.get('race') and '素材' not in r['race']
            and stat(r, 'hp') and stat(r, 'attack')]
    # Favor lower base attack, then more HP. Do not assign an undocumented leader multiplier.
    pool.sort(key=lambda r: (stat(r, 'attack'), -stat(r, 'hp'), int(r['slot'])))
    if purpose == 'dragon':
        choices = [r for r in pool if name_key(r['name']) == DRAGON]
        pool = [r for r in pool if normalize(r['race']) == normalize('龍類')]
        choices = [r for r in choices if r in pool]
    else:
        choices = pool
    if leader_slot is not None:
        choices = [r for r in choices if r['slot'] == str(leader_slot)]
    if not choices or len(pool) < 5:
        return None
    leader = choices[0]
    picks = [leader] + [r for r in pool if r['slot'] != leader['slot']][:4]
    return dict(snapshot=leader['snapshot'], purpose=purpose,
                slots=[dict(role='leader' if i == 0 else 'member', slot=r['slot'], name=r['name'])
                       for i, r in enumerate(picks)],
                base_hp=sum(stat(r, 'hp') for r in picks), base_attack=sum(stat(r, 'attack') for r in picks),
                base_recovery=sum(stat(r, 'recovery') for r in picks) if all(r.get('recovery') for r in picks) else None,
                caveat='Base stats only. Review skills, level, cost, helper and stage before use. Not an equipped team.')


def _help(topic):
    import sys
    for stream in (sys.stdout, sys.stderr):
        if hasattr(stream, 'reconfigure'):
            stream.reconfigure(encoding='utf-8', errors='replace')
    return (Path(__file__).resolve().parents[4]/'.agents/skills/tos-phone-tour/scripts/help'/f'{topic}.txt').read_text(encoding='utf-8')


def main():
    p = argparse.ArgumentParser(epilog=_help('inventory'), formatter_class=argparse.RawDescriptionHelpFormatter, description=__doc__)
    sub = p.add_subparsers(dest='cmd', required=True)
    s = sub.add_parser('screen'); s.add_argument('image', type=Path)
    s = sub.add_parser('candidate'); s.add_argument('inventory', type=Path); s.add_argument('purpose', choices=('demo', 'dragon'))
    s.add_argument('--leader-slot', type=int, help='Keep a specific owned leader after review of its skills.')
    a = p.parse_args()
    result = team_screen(a.image, screen.engine()) if a.cmd == 'screen' else candidate(accepted(a.inventory), a.purpose, a.leader_slot)
    if not result:
        print('No supported five-slot candidate in this snapshot.'); return 2
    print(json.dumps(result, ensure_ascii=False, indent=2)); return 0


if __name__ == '__main__':
    sys.stdout.reconfigure(encoding='utf-8')
    sys.exit(main())
