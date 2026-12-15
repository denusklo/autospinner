"""Play a board that carries the outline of a shape shield as an ordinary board (work order 90, item 1). No device, no input.

A wave of 指定形狀盾 (a defender that wants a shape filled) draws a silver outline on the board. The tools stopped on it (`ABORT=puzzle_outline` or `puzzle_outline_uncertain`) although
team 1-28 ignores the shape shield: on 2026-12-14 and 2026-12-15 the commander sent a plain solver move by hand each time and the wave died (six sends on 12-15).

The decision (`decide`) is made when ALL of this holds:
  1. the run asked for the PROVEN ignores of the team (`--use-team-ignores`, with `--team`): the strict demand stays the default;
  2. the team profile has `outline_play` and its `ignore_key` is a PROVEN ignore (teams/ID.json; the validator checks it);
  3. the defender of this wave is the shape rule: the operator NAMED it (`--defender NAME`, an entry of the defender list that has a `shape_variant`) and the profile has phone evidence
     for that variant (variant text, date, frames, the move that was sent), or the icon is the GREYED shape plate with the library mark `proven` (defender.py: `puzzle:proven`; only side
     marks of combo floors may stand next to it). The icon cannot tell the loose variant from the strict one, so on the icon path EVERY variant of the profile needs the evidence;
  4. nothing contradicts it: an icon that reads sticky, shock or time cut is another rule (stop), and a named shape defender needs an icon that reads `puzzle` or `unknown`.
What the decision does NOT do: it lifts no other refusal. The node reader (`--outline-ignored`) reads the cells of the board under the border; every cell must pass its OWN check as on any
other board (a cell that is unknown, shocked, refused as a badge of unsure colour or flagged by the reader stops the move as before: the outline border must not hide a rune). A partial or
ambiguous border (`puzzle_outline_uncertain`) passes only when the variant has a partial case in the profile; its cells must read with confidence like those of a complete outline. The
other side rules of the wave still bind: the flags of the icon reading (a side mark of at least N combos gives --total-combos=N+) are merged as always and the plan must meet them.
"""
import re

import defender_list
import team_profile

ALLOWED_MARKS = re.compile(r'combo_floor:[0-9]+@side')   # the only marks that may stand next to the greyed plate
CONTRADICTING = ('sticky', 'shock', 'time_cut')            # another rule that stops: an outline decision never covers it
NODE_FLAG = '--outline-ignored'
SEEN = re.compile(r'^\[TOS\] OUTLINE_SEEN=(complete|uncertain)', re.M)


class Refusal(ValueError):
    """The board has an outline that the decision does not cover."""


class Decision:
    def __init__(self, team_id, variants, via, defender=None, name=None, flags=()):
        self.team_id, self.variants, self.via, self.defender, self.name = team_id, variants, via, defender, name
        self.flags = tuple(flags)   # the flags of the icon reading (a side mark of at least N combos): spin_one merges them, the plan must meet them (review 90 round 1, M)

    @property
    def partial_ok(self):
        """A partial or ambiguous border passes only when EVERY variant that could be on the board has a partial case."""
        return all(any(c['outline'] == 'partial' for c in v['evidence']) for v in self.variants)

    def check(self, seen):
        """SEEN is what the node reader saw (`complete`, `uncertain` or None). Raises Refusal for a border that the evidence does not cover."""
        if seen == 'uncertain' and not self.partial_ok:
            raise Refusal(f'outline_ignored_refused: the border is partial or ambiguous (puzzle_outline_uncertain) and the profile {self.team_id} has no partial case for the variant '
                          + '/'.join(v['id'] for v in self.variants) + ' (only a complete outline is covered): the commander plays this board')

    def line(self, seen=None):
        evidence = '; '.join(f'{v["id"]}: ' + ', '.join(f'{c["date"]} {c["where"]} [{c["outline"]} outline]' for c in v['evidence']) for v in self.variants)
        who = (f'defender {self.name!r} named by the operator' + (f' ({self.defender["key"]}, variant {self.defender.get("shape_variant")})' if self.defender else '')
               if self.via == 'name' else 'the icon is the greyed shape plate with the mark proven (defender.py)')
        return (f'OUTLINE_IGNORED by profile {self.team_id}, evidence {evidence}; {who}; outline seen: {seen or "none on this frame"}; '
                'the outline plays as an ordinary board, every cell passed its own check')


def plain_unknown(frame):
    """(True, '') when a reading that is `unknown` can only be the greyed plate that has no template (木法沙): the slot did not match any template (not a side strip that no
    template explains, not two CD labels, not a conflict of marks), ONE CD label, a quiet strip at the left edge with no side mark, and no second icon behind the first
    (defender.add_second_icon does not read a second icon behind an unknown first one). Review 90 round 1 (High): c1w5 (a strict shape with the side mark of 7 combos) read
    `unknown` with no marks and no flags and the name path granted the decision. Without the frame: refused."""
    if frame is None:
        return False, 'an unknown icon needs the frame for the side strip and the second icon'
    import defender
    x, _ = defender.locate_cd(frame)
    if x is None:
        return False, 'no single CD label on the frame'
    marks, issue = defender.read_side(frame)
    if issue or marks:
        return False, 'the strip at the left edge is not quiet or holds a side mark (' + (issue or marks[0].marks[0]) + ')'
    if defender.read_second(frame) is not None:
        return False, 'a second icon is under the first one'
    return True, ''


def decide(profile, use_ignores, reading=None, name=None, frame=None):
    """(Decision, '') when the outline of this wave may be played as an ordinary board, else (None, the reason). See the module text. NAME is the --defender of the operator."""
    if not (use_ignores and profile):
        return None, 'the strict demand stands (needs --team and --use-team-ignores)'
    play = profile.get('outline_play')
    if not play:
        return None, f'the profile {profile["id"]} has no outline_play'
    if play['ignore_key'] not in [e['key'] for e in profile['ignores']['proven']]:
        return None, f'the ignore {play["ignore_key"]} is not proven in the profile {profile["id"]}'
    variants = team_profile.outline_variants(profile)
    if reading is not None and reading.kind in CONTRADICTING:
        return None, f'the icon reads {reading.kind}: another rule than the shape'
    if name and defender_list.normal(name) != defender_list.UNLISTED:
        entry = defender_list.lookup(name)   # a name that no entry has is a ListError for the caller
        if entry is None:
            return None, f'--defender {name!r} names no entry'
        variant = entry.get('shape_variant')
        if variant is None:
            return None, f'the defender {entry["key"]} is not a shape rule'
        if variant not in variants:
            return None, f'the profile {profile["id"]} has no phone evidence for the variant {variant}'
        if reading is not None and reading.kind not in ('puzzle', 'unknown'):
            return None, f'the name says shape rule but the icon reads {reading.kind}'
        if reading is not None and not all(ALLOWED_MARKS.fullmatch(m) for m in reading.marks):
            return None, 'the icon shows other marks than a combo side mark'
        if reading is not None and reading.kind == 'puzzle' and tuple(reading.ignored) != (team_profile.GREY_PROVEN['puzzle'],):
            return None, 'the plate is not greyed with the mark proven: the game does not say that the team ignores it (a bright plate or a weaker sign)'   # review 90 r1 (M)
        if reading is not None and reading.kind == 'unknown':
            ok, why = plain_unknown(frame)
            if not ok or not str(reading.why).startswith('best '):
                return None, 'the icon is unknown and ' + (why or f'not a plate without a template ({str(reading.why)[:80]})')
        return Decision(profile['id'], [variants[variant]], 'name', entry, name, reading.flags if reading is not None else ()), ''
    if reading is None:
        return None, 'no icon reading and no --defender'
    if reading.kind != 'puzzle' or tuple(reading.ignored) != (team_profile.GREY_PROVEN['puzzle'],):
        return None, f'the icon is {reading.label}, not the greyed shape plate (name the defender with --defender NAME if it is a shape rule)'
    if not all(ALLOWED_MARKS.fullmatch(m) for m in reading.marks):
        return None, 'the plate shows other marks than a combo side mark'
    return Decision(profile['id'], list(variants.values()), 'icon', flags=reading.flags), ''


def outline_seen(plan_text):
    """`complete`, `uncertain` or None: what the node reader logged (OUTLINE_SEEN=) for the frame of this plan."""
    m = SEEN.search(plan_text or '')
    return m[1] if m else None
