"""Work order 127 round 2 (review 127, Medium 2; the commander's decision): the kinds of board that the tools plan and that NO live wave has proven.

Work order 127 opened four kinds in spin_one.run, and so in this service, with no option: a board with the no-entry sign, a board with the lock glow, a board with sticky runes, and a GO or
END mark on a glass rune. They are replay-proven only. The shocked-rune paths are replay-proven only too. In auto-wave nobody looks at a plan before the touch, so:

  * a plan that rests on one of the kinds of HELD says so in its answer: `first_live_kind` (the name; several names are joined with `+`), and a line in `warnings`;
  * in auto-wave the service stops for such a turn: `auto.may_continue` is false with the reason `first_live_kind: NAME ...`, and a confirm of that plan is refused (`auto_stopped`).
    The user changes to preview (a wave step), looks at the path and taps Go himself.

HELD is the ONE place that names the kinds. An entry is removed ONLY after its live proof: one supervised live wave of that kind that the tools played without a wrong move, recorded in
REPORT.md with its run folder. A replay, a fixture or a test is never a reason to remove an entry. The ordinary board is in no entry: it is not marked.
"""
import re

# name -> (how the kind is found in a plan, the text for the screen of the phone). The order is the order of the names in `first_live_kind`.
HELD = {
    'no_entry_sign': ('the solver got --no-solvable: every rune of one colour carries the no-entry sign (the slashed-Water path, 消水禁咒; work order 127, issue #6 and decision 1 of 2026-12-22)',
                      'runes with the no-entry sign'),
    'lock_glow': ('the solver got --avoid-clear: runes with the lock glow, the plan may clear none (work order 127, decision 2 of 2026-12-22)', 'locked runes'),
    'sticky': ('the plan has sticky cells: the route keeps out of them (work order 127, issue #3)', 'sticky runes'),
    'glass_under_go_end': ('the GO or the END cell of the plan is a glass-shield cell (SHIELD_CELLS; work order 127, issue #79)', 'a GO or END mark on a glass rune'),
    'shocked_series': ('the shocked cells of the plan come from a series of captures (work orders 101 and 105; no series comes over HTTP today: the entry holds the path for the day it does)',
                       'shocked runes read from a series'),
    'shocked_cell': ('the plan has a named shocked cell, --dissolve-later (work order 90; replay-proven only as the others. It names a cell, so it can come in preview only: the entry marks it)',
                     'a shocked rune'),
    'l_shield': ('the solver got --l-groups: the first batch must make L shapes (work order 75; replay-proven only; the owner sets it with the rule of the panel, work order 158)', 'a rule for L shapes'),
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
    'grid': ('drag.execute_plan got overlay = grid_board.PLANNED: a board under the green grid 結界地型, planned and judged on the picture with the grid taken out (work order 164, issue #145)',
             'the green grid over it'),
    'owner_cells': ('the owner set the colour of a rune in the app for this plan (work order 161, issue #144; preview only: the service takes no set cell in auto-wave)', 'runes that you set'),
}


def _value(options, name):
    return next((o.partition('=')[2] for o in options if o.partition('=')[0] == name), None)


def kinds(call, options, log):
    """The names of HELD that this plan rests on, in the order of HELD; [] for every other plan. CALL: the arguments of drag.execute_plan as spin_one.run made them (animated = the shocked and
    the sticky cells, shocked, shocked_series, overlay), with the cells that the owner set (owner_cells: core.py keeps them with the call). OPTIONS: the options that the solver got. LOG: the text of the
    plan log."""
    names = {o.partition('=')[0] for o in options}
    shocked = {tuple(c) for c in call.get('shocked') or ()}
    shields = re.search(r'^\[TOS\] SHIELD_CELLS=((?:[0-5],[0-4] ?)+)', log or '', re.M)
    ends = {_value(options, '--start'), _value(options, '--end')} - {None}
    found = {
        'no_entry_sign': '--no-solvable' in names,
        'lock_glow': bool(names & {'--avoid-clear', '--avoid-clear-penalty'}),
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
        'grid': call.get('overlay') == 'grid',
        'owner_cells': bool(call.get('owner_cells')),
    }
    return [name for name in HELD if found[name]]


def label(names):
    """The value of `first_live_kind` in a plan answer."""
    return '+'.join(names)


def reason(names):
    """Why auto-wave stops for this turn. It goes to the screen of the phone: no command of the PC in it."""
    return (f'first_live_kind: {label(names)}: this board has {" and ".join(HELD[n][1] for n in names)}. No live wave has proven how the PC plays that. '
            'Auto holds this turn: change to preview, look at the path and tap Go yourself')


def warning(names):
    """The line for `warnings` (the app shows them beside a plan in preview)."""
    return f'first live use ({label(names)}): this board has {" and ".join(HELD[n][1] for n in names)}. No live wave has proven how the PC plays that: look at the path before Go'
