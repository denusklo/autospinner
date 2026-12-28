"""Work order 127 round 2 (review 127, Medium 2; the commander's decision): the kinds of board that the tools plan and that NO live wave has proven.

Work order 127 opened four kinds in spin_one.run, and so in this service, with no option: a board with the no-entry sign, a board with the lock glow, a board with sticky runes, and a GO or
END mark on a glass rune. They were replay-proven only, as the shocked-rune paths still are. In auto-wave nobody looks at a plan before the touch, so:

  * a plan that rests on one of the kinds of HELD says so in its answer: `first_live_kind` (the name; several names are joined with `+`), and a line in `warnings`;
  * in auto-wave the service stops for such a turn: `auto.may_continue` is false with the reason `first_live_kind: NAME ...`, and a confirm of that plan is refused (`auto_stopped`).
    The user changes to preview (a wave step), looks at the path and taps Go himself.

HELD is the ONE place that names the kinds that hold. An entry is removed ONLY after its live proof: one supervised live wave of that kind that the tools played without a wrong move, recorded in
REPORT.md with its run folder. A replay, a fixture or a test is never a reason to remove an entry. The ordinary board is in no entry: it is not marked.

Work order 174 (issue #171): the kinds that left HELD stand in PROVEN, each with its live proof. That table is the ONLY way out: a kind that stands in neither table holds auto-wave as before, and so
does a kind that stands in both (HELD wins: an entry that comes back after a wrong live move holds at once, also when its row is still there).
golden/live-proofs.json has the boards of these moves, and test_first_live.py plays them again with a replay of its own against the board that the game showed after the move.
"""
from collections import namedtuple
import re

# name -> (how the kind is found in a plan, the text for the screen of the phone). The order of the names in `first_live_kind` is the one of `signs`.
HELD = {
    'lock_spark': ('the plan was made on another picture, because on the first one a spark of a locked rune lay over the rune beside it (issue #185). The live moves of `lock_glow` had no spark', 'a spark of a locked rune'),
    # 2026-12-28 (issue #169): two whole routes with `spin.sh --sticky` landed on such boards (op-20261228/7 go3 and 7w go1: 6 Light runes, 3 Water ones). It stays here: this service has no such option. It plays a board
    # with sticky runes only when each of them looks like one that the user answered, and nobody played a plan of that way. That reading named every sticky rune on 12 of 15 pictures of the Water board, and on 2 of
    # them one rune less than the board has (the gate refused each route through it). What proves the kind here: a move of the app on such a board with Go
    'sticky': ('the plan has sticky cells: the route keeps out of them (work order 127, issue #3). Proven with the option --sticky of spin.sh alone, which this service does not have', 'sticky runes'),
    'shocked_series': ('the shocked cells of the plan come from a series of captures (work orders 101 and 105; no series comes over HTTP today: the entry holds the path for the day it does)',
                       'shocked runes read from a series'),
    'shocked_cell': ('the plan has a named shocked cell, --dissolve-later (work order 90; replay-proven only as the others. It names a cell, so it can come in preview only: the entry marks it)',
                     'a shocked rune'),
    # work order 168 (2消, the colours that the team clears in twos: --2-match). The three kinds of batch are three entries: a live wave of one of them proves nothing about the other two
    'two_match': ('the solver got --2-match: the colours of 2消 clear in twos in every batch (replay-proven only; the owner sets it with the rule of the panel)', 'a rule for runes that clear in twos'),
    'two_match_first': ('the solver got --2-match with --2-match-when=first: in the first batch only (replay-proven only)', 'a rule for runes that clear in twos in the first batch only'),
    'two_match_later': ('the solver got --2-match with --2-match-when=later: in every batch but the first (replay-proven only)', 'a rule for runes that clear in twos after the first batch'),
    # work order 173 (轉化: --convert=start:N). The rule is replay-proven on the recorded moves of one team (work order 131): N 10, a start on Wood, Light or Dark. No path of the PC with turned runes was ever played, so
    # each such plan has the first name. The other two stay until live moves proved ANOTHER number than 10, and a start on Water, Fire or Heart. What proves one of the three (review 173, L1): THREE moves of that kind
    # whose line `turned runes` in actions.log says `the board fits N turned runes, and not ...`, and none that says `does NOT fit`. One line alone can be chance: new runes clear on their way too
    'turned_runes': ('the solver got --convert=start:N: the first N touched runes turn into the type of the start rune (replay-proven only; the owner sets it with the rule of the panel)', 'runes that turn'),
    'turned_number': ('the same with another N than 10: no recording has one', 'a number of runes that turn that was never seen'),
    'turned_start': ('the same with a route that starts on Water, Fire or Heart (the line CONVERT_RESULT of the plan log): no recording has one', 'a start rune of a type that was never seen'),
    # work order 179 (issue #183): the shields that count runes, groups or combos. Five entries: a live move of one of them proves nothing about the others. What proves one: ONE move of the app at an enemy with that
    # shield, whose line `shield` in actions.log says `met by the plan` and `the runes that stay are where the plan has them`, and the HP bar of the enemy fell, or he died by it (a shield that holds makes the damage 1). For
    # `most_combos` the number of combos that came must also be read on the screen: the runes that fall in count too, and no line can say it (issue #205, L1)
    'rune_count': ('the solver got --first-runes: exactly N runes in the first batch, or N at least (ONE live move, with spin.sh: 2026-12-28, op-20261228/10b g1, 13 runes at 首消13粒數盾, and the enemy did not hit back. A row of PROVEN has two)',
                   'a rule for the number of runes'),
    'enhanced_runes': ('the solver got --first-wave-have-enhanced: the first batch clears an enhanced rune of each of these types (replay-proven only)', 'a rule for enhanced runes'),
    'type_runes': ('the solver got --type-runes: N runes of one type at least (replay-proven only)', 'a rule for many runes of one colour'),
    'equal_groups': ('the solver got --equal-groups: the first batch has the same number of groups of each of these types (replay-proven only)', 'a rule for the same number of groups'),
    'most_combos': ('the solver got --most-combos: N combos at most in the whole move (replay-proven only)', 'a rule for few combos'),
    'owner_cells': ('the owner set the colour of a rune in the app for this plan (work order 161, issue #144; preview only: the service takes no set cell in auto-wave. ONE live move of the app: 2026-12-28, t011 of the run FREE, a Light rune that got its own type. No move yet with a rune that the PC does not know)', 'runes that you set'),
}

# The kinds whose live proof stands in a line of actions.log after the move (core.Bridge._demands_after), by the word of that line. Only for a kind that still needs its proof: the look at the board comes before the next
# search and takes up to a second there (issue #195, L2)
AFTER = {'shapes': ('t_shape', 'plus_shape'), 'shield': ('rune_count', 'enhanced_runes', 'type_runes', 'equal_groups', 'most_combos')}

# name -> its live proof (work order 174). `found`: how the kind is found in a plan. `day`, `runs` (below phone/screenshots of the main folder) and `moves` (their names in golden/live-proofs.json): where the
# proof is. `shows`: what the moves show, and what no live move showed yet. A new row needs all of it; a row goes only with a live move that a plan of this kind got wrong, and its entry is back in HELD then.
Proof = namedtuple('Proof', 'found day runs moves shows')
BATTLE = ('tailscale-test-20261225/runs/20261226-154419-db26', 'tailscale-test-20261225/runs/20261226-155227-4504', 'tailscale-test-20261225/runs/20261226-160002-ba23',
          'tailscale-test-20261225/runs/20261226-160807-7329')
L_AND_GRID = ('L1', 'L2', 'L3', 'L4', 'L5', 'L6', 'L7', 'L8', 'L9', 'L10')
FREE = 'tailscale-test-20261225/runs/20261228-120411-b796'   # moves of the app on the free custom stage
PROVEN = {
    'no_entry_sign': Proof(
        'the solver got --no-solvable: every rune of one colour carries the no-entry sign (the slashed-Water path, 消水禁咒; work order 127, issue #6 and decision 1 of 2026-12-22)',
        '2026-12-27', ('op-20261227/4',), ('n2', 'm2'),
        'both boards after the move are right in each cell that can be known (12 and 11), and no signed Water rune went, also not three side by side. The tools know the sign on Water only: on another '
        'type they stop'),
    'glass_under_go_end': Proof(
        'the GO or the END cell of the plan is a glass-shield cell (SHIELD_CELLS; work order 127, issue #79)',
        '2026-12-27', ('op-20261227/7',), ('h2', 'h4'),
        'h2: GO on a glass Water rune, h4: END on one. The banner of the first batch has the combos of the plan (6 and 5), the damage is not 0. Water and the rule keep_one only; the other types are '
        'replay-proven'),
    'l_shield': Proof(
        'the solver got --l-groups: the first batch must make L shapes (work order 75; the owner sets it with the rule of the panel, work order 158)',
        '2026-12-26', BATTLE, L_AND_GRID,
        'ten moves at 【L字限盾 (≥3 組)】 with --l-groups=3: three L of five in each first batch, the three L of the enemy were gone after it, and never the damage 1 of a shield that holds. In L1 the '
        'finger lost a corner of the route outside of the three L. All ten under the green grid: without it a cascade can follow, which does not count. Planned by an earlier form of the search for '
        'more combos than the one of today'),
    'grid': Proof(
        'drag.execute_plan got overlay = grid_board.PLANNED: a board under the green grid 結界地型, planned and judged on the picture with the grid taken out (work order 164, issue #145)',
        '2026-12-26', BATTLE, L_AND_GRID,
        'the same ten moves: each board read right, and only the first batch cleared (lines of three stood after three of them, with a living enemy). They were played by the first form of the reader of '
        'the grid (order 164, with a patch of that day). The one of today (order 166) reads the recorded pictures of these boards right and has no live move. Nor has a grid without an L shield, or a '
        'plan of the search for the most first-batch combos'),
    'lock_glow': Proof(
        'the solver got --avoid-clear: runes with the lock glow, the plan may clear none (work order 127, decision 2 of 2026-12-22; order 175, issue #168)',
        '2026-12-28', (FREE, 'op-20261228/4'), ('t013', 'a3'),
        't013, a move of the app: it named the three locked Wood runes by itself, and no batch of the plan took one; then a new Wood fell between two of them. a3, with spin.sh: seven locked runes, and all seven '
        'stood where the plan has them after it. Neither move had the refusal that the board changed after planning. Wood only; the other types are replay-proven'),
    # work order 177 (issue #180). A shield that holds makes the damage 1. Before these moves each T that was ever played stood upright
    't_shape': Proof(
        'the solver got --shape-groups=T,N: the first batch must make T shapes (the owner sets it with the rule of the panel)',
        '2026-12-28', (FREE,), ('t002', 't003'),
        'two moves of the app at 【T字限盾 (≥1 組)】: a T of Water on its side and one upside down, and the enemy lost 38 percent and died. On the picture at the release each rune that can be read is the one of the '
        'plan. A third one stood upright: its shield fell too, but the finger had lost three corners of the route. One group; two and three are replay-proven, and so is a rule with no type'),
    'plus_shape': Proof(
        'the solver got --shape-groups=+,N: the first batch must make + shapes (the owner sets it with the rule of the panel)',
        '2026-12-28', (FREE,), ('t005', 't006'),
        'two moves of the app at 【十字限盾 (≥1 組)】, one + of Water each: the bar fell from 100 to 95 percent and from 95 to 12. On the picture at the release each rune that can be read is the one of the plan. '
        'One group; two and three are replay-proven, and so is a rule with no type'),
}


def _value(options, name):
    return next((o.partition('=')[2] for o in options if o.partition('=')[0] == name), None)


def signs(call, options, log):
    """{name: does this plan rest on it} for every kind, with a live proof or without. CALL: the arguments of drag.execute_plan as spin_one.run made them (animated = the shocked and
    the sticky cells, shocked, shocked_series, overlay), with the cells that the owner set and the spark of a locked rune (owner_cells, spark: core.py adds them). OPTIONS: the options that the solver got. LOG: the text of the
    plan log."""
    names = {o.partition('=')[0] for o in options}
    shocked = {tuple(c) for c in call.get('shocked') or ()}
    shields = re.search(r'^\[TOS\] SHIELD_CELLS=((?:[0-5],[0-4] ?)+)', log or '', re.M)
    ends = {_value(options, '--start'), _value(options, '--end')} - {None}
    return {
        'no_entry_sign': '--no-solvable' in names,
        'lock_glow': bool(names & {'--avoid-clear', '--avoid-clear-penalty'}),
        'lock_spark': bool(call.get('spark')),
        'sticky': bool({tuple(c) for c in call.get('animated') or ()} - shocked),
        'glass_under_go_end': bool(shields and ends & set(shields[1].split())),
        'shocked_series': bool(call.get('shocked_series')),
        'shocked_cell': bool(shocked) and not call.get('shocked_series'),
        'l_shield': '--l-groups' in names,
        'two_match': '--2-match' in names and _value(options, '--2-match-when') in (None, 'all'),
        'two_match_first': _value(options, '--2-match-when') == 'first',
        'two_match_later': _value(options, '--2-match-when') == 'later',
        'turned_runes': '--convert' in names,
        'turned_number': '--convert' in names and _value(options, '--convert') != 'start:10',
        'turned_start': '--convert' in names and not re.search(r'^\[TOS\] CONVERT_RESULT=start:\d+ (?:Wood|Light|Dark) from ', log or '', re.M),
        't_shape': (_value(options, '--shape-groups') or '').startswith('T'),
        'plus_shape': (_value(options, '--shape-groups') or '').startswith('+'),
        'rune_count': '--first-runes' in names,
        'enhanced_runes': '--first-wave-have-enhanced' in names,
        'type_runes': '--type-runes' in names,
        'equal_groups': '--equal-groups' in names,
        'most_combos': '--most-combos' in names,
        'grid': call.get('overlay') == 'grid',
        'owner_cells': bool(call.get('owner_cells')),
    }


def kinds(call, options, log):
    """The names without a live proof that this plan rests on (`signs`); [] for every other plan. A name counts until PROVEN has it: an entry that only left HELD holds auto-wave as before. A name in both
    tables counts too."""
    return [name for name, found in signs(call, options, log).items() if found and (name in HELD or name not in PROVEN)]


def _words(names):
    return ' and '.join(HELD[n][1] if n in HELD else 'a mark without a live proof' for n in names)


MOST_NAMES = 8   # Answers.kt (KINDS): the app takes no more names in one answer. Since work order 179 a wave of rules can have nine


def label(names):
    """The value of `first_live_kind` in a plan answer: the names, eight at most. (The turn holds and the user looks for one name as for all of them, and `kinds` in the log has each one.)"""
    return '+'.join(names[:MOST_NAMES])


def reason(names):
    """Why auto-wave stops for this turn. It goes to the screen of the phone: no command of the PC in it."""
    return (f'first_live_kind: {label(names)}: this board has {_words(names)}. No live wave has proven how the PC plays that. '
            'Auto holds this turn: change to preview, look at the path and tap Go yourself')


def warning(names):
    """The line for `warnings` (the app shows them beside a plan in preview)."""
    return f'first live use ({label(names)}): this board has {_words(names)}. No live wave has proven how the PC plays that: look at the path before Go'
