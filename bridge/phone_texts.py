"""Work order 130: the short texts for the screen of the phone, by code: every refusal, every reason why auto-wave stops, every wish for another picture. No command of the PC, at most 90 characters.

Three tables, no code in two of them (test_phone_texts.py; it also reads the source of the service and of the tools, so that a new reason without a text fails there):
  core.PHONE   the refusals of the service itself. The app keeps a copy of this table (android/.../ui/Words.kt, with a test that compares the two), so its place and its form stay.
  TOOLS        the reasons that a tool gives (`name:` at the start of the text of a stop): the service sends the name as the code.
  STOPS        why auto-wave stops (`auto.code`), when the reason is no refusal.
wave_look.AGAIN has the texts of the wishes. The answers carry the text (`refused.phone`, `auto.phone`, `again.phone`): an app that shows it needs no table of its own.

Work order 138 added two tables. core.PHONE did not change (the copy of the app must not differ), so a refusal that came later has its text here and goes with the answer:
  LATER        the refusals of the service that are not in core.PHONE, and the texts of a refusal of core.PHONE for the cases in which its own text is not true (`capture_too_old`).
  no_path      (a function; the owner's battle of 2026-12-26, work order 158) the text of a `no_plan` whose reason the solver has PROVEN by counting the runes of the board: it names the rule
               and the reason. Every other `no_plan` keeps the text of core.PHONE: a search that found nothing is no proof. One exception (work order 166): a search for L, T or + shapes that found nothing
               says so, and what to try.
  ICONS        what the service must still hear about the enemy icon (`icon.code`): the refusal keeps the code `enemy_rule` of the app of work order 132, and `refused.phone` is one of these texts.
"""
import re


def _by_code(texts):
    """{code: text} of {text: 'code code ...'}."""
    return {code: text for text, codes in texts.items() for code in codes.split()}


TOOLS = _by_code({
    'A rune is not known. Look at the red cells. Play this turn by hand.':
        'unknown_or_special_cell unknown_or_special_solver_cell cells_refused incomplete_cell_inspection incomplete_recognition',
    'The colour of a marked rune is not clear. Play this turn by hand.':
        'mark_colour_unreadable mark_colour_conflict mark_flag_conflict plan_colour_differs_under_mark shield_colour_unreadable shield_colour_differs_under_mark position_cells_differ position_other_mark',
    # work order 164: a board under the green grid 結界地型 (spin_one.py)
    'The PC cannot read the board under the green grid. Tap Plan again.': 'grid_unreadable',
    'A rune under the green grid is not clear. Tap Plan again, or play this turn by hand.': 'grid_cell_unread',
    'The board has the green grid and another mark. Play this turn by hand.': 'grid_with_mark',
    'Under the green grid these two combo rules cannot both hold. Tap Rules.': 'grid_first_batch',
    'An iced or a frozen rune is not clear. Play this turn by hand.': 'ice_look_unclear iced_other_mark frozen_refused',
    'A shielded rune is not clear. Play this turn by hand.': 'shield_refused',
    'A shocked rune is on the board. Play this turn by hand.':
        'shocked shocked_maybe shocked_not_seen shocked_unnamed shocked_colour shocked_colour_unreadable shocked_colour_differs shocked_too_many shocked_under_mark shocked_series_other_board '
        'shocked_series_not_fresh shocked_refused plan_shocked_cell',
    'Sticky runes are on the board. Play this turn by hand.': 'sticky_declared_not_seen sticky_under_mark sticky_with_shocked sticky_with_weathered sticky_looks_locked sticky_count_differs sticky_refused plan_sticky_cell',
    'A shape and a special rune are on one board. Play this turn by hand.': 'outline_with_shocked_rune outline_with_sticky_rune',
    'The shape on the board is not clear. Play this turn by hand.': 'outline_ignored_refused',
    # work order 160: the runes that the owner set in the app. The tools have two such stops (`owner_cell_mark` is in LATER: the frozen interface of the board pane names it there)
    'The PC cannot use the runes that you set. Set them again.': 'owner_cell_board',
    'The start or the end mark is not clear. Look at the game, then plan again.':
        'go_mark_without_end_mark end_mark_without_go_mark start_end_marks_not_seen start_end_marks_moved typed_start_differs_from_the_mark typed_end_differs_from_the_mark plan_not_go_to_end',
    'Some runes have the no-entry sign, and no path is safe. Play this turn by hand.':
        'no_entry_sign_on_some_runes_only plan_does_not_block_marked_colour plan_clears_blocked_colour_in_first_batch',
    'Locked runes are on the board, and the plan does not say what it clears. Play by hand.': 'plan_does_not_report_locked_runes_cleared',
    'The enemy has a rule that the PC does not play. Play this wave by hand.':
        'defender_skill defender_skill_conflict defender_list_conflict',
    'The PC cannot plan for this team. Choose another team, or play by hand.': 'team team_profile hand_route',
    'A list on the PC has a fault. Play this wave by hand.': 'defenders',
    'The path is too long for the move time. Plan again.': 'route_too_slow max_moves_exceeded max_path_exceeded',
    'The PC counted the combos of this path two times, and the counts differ. Plan again.': 'two_match_count',   # work order 168 (spin_one.py): a plan with 2消
    'The second count of this path does not keep the runes that you keep. Plan again.': 'keep_count',   # work order 170 (spin_one.py): a plan with --keep
    'The PC counted the runes of this path two times, and the counts differ. Plan again.': 'prefer_count',   # and one with --prefer
    # work order 173 (turned_runes.py, spin_one.py): a plan in which the first touched runes turn (轉化)
    'The PC counted the runes that turn two times, and the counts differ. Plan again.': 'turned_count',
    'A rune that turns has a mark that the PC does not know. Play this turn by hand.': 'turned_mark',
    'A shape is on the board, and runes turn in this move. Play this turn by hand.': 'turned_with_outline',
    'The PC counted the shapes of this path two times, and the counts differ. Plan again.': 'shape_count',   # work order 177 (shape_groups.py): a plan for the shapes L, T or +
    'The PC counted this path two times for the shield, and the counts differ. Plan again.': 'shield_count',   # work order 179 (shield_counts.py): a plan for a shield that counts runes, groups or combos
    'The answer of the search is not complete. Plan again.': 'missing_final_dry_marker missing_or_ambiguous_total_combos total_combos_below_minimum',
    # The loop of turn.py: the service does not run it. They have a text all the same, because they are names of the same tool.
    'The game is not on a still battle screen. Look at the game.':
        'warning_or_unreadable_scan dialog_or_menu wave_transition arena_unsettled board_did_not_settle not_a_settled_start starting_scene_unverified starting_wave_unverified wave_stage_or_dialog_changed '
        'unsettled_wave_transition final_board post_release incomplete_post_observation drag_not_confirmed',
    'The enemy may be another one. Look at the game before the next move.':
        'arena_defender_changed next_wave_identity_unverified unconfirmed_wave_change unverified_wave_banner enemy_cd_limit enemy_cd_region_changed unknown_enemy_cd preview_enemy_changed preview_enemy_bar_changed',
    'The HP of the team is low, or it cannot be read. Look at the game.': 'low_team_hp unknown_team_hp hp_hud_changed hp_reading_changed_without_pixels',
    'The plan of this stage needs you. Play this wave by hand.': 'plan_handoff max_turns skill_rules aura spirit flow mech_read_not_needed mech_read_without_mechanics',
})

LATER = {
    # point 11: after a result or a frame on which an enemy HP bar ended, the user says which enemy stands there (a wave step) before the next plan, in preview and in auto-wave.
    # Review 138, L5: the text names the two keys of the app (in its state `Still wave N?` the keys Plan and Auto ask, and Yes sends the step `same`)
    'hp_bar_ended': 'The HP bar ended. The same enemy: tap Plan, then Yes. A new enemy: tap Next wave.',
    # review 138, M1: the same fence after a frame after a move on which the service did not read `the same wave` (no battle screen, a bar that it cannot read, a picture between the limits)
    'wave_unsure': 'The enemy is not clear. The same enemy: tap Plan, then Yes. A new enemy: tap Next wave.',
    # point 12: a living enemy whose HP bar reads empty. Auto-wave does not play it; the code is also the reason of the stop after the move that emptied the bar
    'last_hit': 'The HP bar is empty and the enemy still stands: give the last hit with Go.',
    # review 137: `capture_too_old` of core.PHONE says `Capturing again.` That is true only while the service asks for another capture and the app takes it by itself (auto-wave, `again` beside
    # the refusal). In every other case the refusal keeps its code and carries one of these texts (core.Bridge.confirm): what the user must tap
    # issue #151 (review 168B, L2): `no_plan` when its time ended the search: that says nothing about the rules. The sentence of core.PHONE stays for a search that looked at all that it can look at
    'no_plan_time': 'No path found in the time. Tap Plan again.',
    'not_first_count': 'The second count of this path does not hold "Not in 1st batch". Plan again.',   # issue #191
    'too_old_go': 'The picture was too old. Tap Go again.',
    'too_old_plan': 'The picture was too old again. This plan is closed: tap Plan.',
    'too_old_auto': 'The picture was too old. Auto has stopped: tap Auto to go on.',
    # work order 166: `board_changed` of a live picture that does not show the green grid of the plan. The plan stays open for ONE more live picture (core.Bridge._grid_go)
    'grid_go': 'The picture did not show the green grid. Tap Go again.',
    'grid_doubt_go': 'A rune was not clear under the green grid. Tap Go again.',   # the same for a plain rune that the reader flags on this picture (review 166, M1)
    # review 174, F1: the two in auto-wave. The app of today takes no other picture for these two reasons (LOOKS in Turns.kt), so auto has ended and Go is dead. An app that takes it shows `again.phone`
    'grid_go_auto': 'The picture did not show the green grid. Auto has stopped: tap Auto to go on.',
    'grid_doubt_auto': 'A rune was not clear under the green grid. Auto has stopped: tap Auto to go on.',
    # work order 154 (the options design, section 4.5): the refusals of `session/rules`, and of a plan in auto-wave while the rules of the wave are to check. `rules_refused` names the title of
    # the rule in the answer (`The PC does not take this rule: TITLE. The rules did not change.`: core.Bridge.set_rules); this is its text for a flag that has no title
    'rules_refused': 'The PC does not take this rule. The rules did not change.',
    'options_changed': 'The list of rules on the PC is new. Tap Rules again.',
    'rules_check': 'The enemy may have changed. Check the rules of this wave, then tap Auto.',
    # work order 157: after a move the screen shows no battle any more (VICTORY, a black screen, the result and the reward screens). The code is also the reason of the stop of auto-wave. No plan comes
    # before the wave step `next`, in both modes, and that wave starts with no rule. The app of that work order shows a text of its own, because it knows which of its keys are alive
    'battle_over': 'The battle is over. On the board of the next battle: tap Next wave.',
    # work order 162 (review 159, M1): the ONE question of auto-wave with Enemy read OFF, when a planning frame shows another enemy and nobody made the wave step `next` (core.Bridge._other_enemy)
    'another_enemy': 'Another enemy? New battle or wave: tap Next wave. The same enemy: tap Auto again.',
    # work order 172, the switch "no Go" of the app: the confirm of a move that nobody looks at, for a plan that needs the eye of the user
    'look_first': 'Look at the path first. Then tap Go.',
    # work order 161 (issue #144): a rune that the owner set carries a mark that the tools name (the tool gives the code), and a picture with the square of a window of the app on it
    'owner_cell_mark': "The PC sees a mark on a rune that you set. Tap Don't touch, or play this turn by hand.",
    'owner_cell_closed': 'The PC cannot play a rune with this mark. Play this turn by hand.',   # the same refusal for a cell that has `Don't touch` already, and for a mark that this box does not open (board_pane.box_helps)
    'unknown_closed': 'The PC cannot play this rune. Tap Plan again. Still so? Play this turn by hand.',   # issue #153: `unknown_rune` at a rune that the owner cannot set (board_pane.no_word_helps, core.Bridge._by_lock)
    'owner_cell_grid': 'Under the green grid the PC takes no rune that you set. Clear them, then tap Plan.',   # `grid_with_mark` of the tools (work order 164) for a plan with set cells
    'owner_cell_lock': 'A rune beside a locked one cannot be set. Clear it, then tap Plan.',   # issue #194: the light of a locked rune moves over it
    'overlay_on_frame': 'The board pane is on the picture. Close it, then tap Plan.',
    'line_on_frame': 'The line at the top of the screen is on the picture. Tap Plan again.',   # work order 172: the same code, for the line of what a plan clears (plan_result.square)
}

ICONS = {
    'icon_unnamed': 'The PC cannot name the enemy icon. Read the enemy text: has it a rule?',
    'icon_uncovered': 'The enemy icon has a rule that the settings do not have. Read it and set the rule.',
    'icon_stops': 'Auto does not play an enemy with this icon. Plan each turn, or play by hand.',
}

STOPS = {
    'fault': 'The PC could not do the last request. Auto has stopped.',
    'not_played': 'The last path was not played. Auto has stopped.',
    'first_live_kind': 'A rare kind of board. Look at the path and tap Go yourself.',
    'board_unsettled': 'The board did not come to rest. Look at the game.',
    'touch_unsure': 'The phone is not sure of the last touch. Look at the game.',
    'board_same': 'The board did not change. Was the move played? Look at the game.',
    'time_unknown': 'The phone did not measure the last move. Look at the game.',
    'time_wrong': 'The last move was too short or too long. Look at the game.',
    'wave_changed': 'The wave changed. Read the enemy, then tap Next wave.',
    'wave_unknown': 'It is not clear if this is still the same enemy. Look at the game.',
    # review 137 (for issue #120): the text named Auto only. After a kill the NEXT enemy can stand there, and then the right key is Next wave
    'bar_ended': 'An enemy HP bar ended. The same enemy: tap Auto. A new enemy: tap Next wave.',
    'bar_unreadable': 'An effect hides an enemy HP bar. Auto cannot see it end.',
    'bar_unclear': 'An enemy HP bar is not where it was, or it rose. Look at the game.',
    # review 138 round 2 (R2-M1): a kill in ONE move with the next enemy behind it (the same bar place, a small picture) looks like a move without damage. The text names both readings and both keys
    'no_damage': 'The enemy HP bar is still full. No damage: tap Auto. A NEW enemy: tap Next wave.',
    'shield_held': 'The HP bar did not fall. Does the shield still hold? Check Strategy, then tap Auto.',   # issue #173: a rule for L, T or + shapes, or for a shield that counts runes, groups or combos (work order 179)
    'picture_moved': 'The enemy picture changed. Is it the same enemy? Look at the game.',
    'count_stepped': 'The coin count went up: an enemy died. Look at the game.',
    'count_scene': 'The picture behind the coin count moved. Is it the same enemy? Look at the game.',
    'no_battle_screen': 'The game does not show the battle. Look at the game.',
    'wave_banner': 'The next wave comes. Read the enemy, then tap Next wave.',
    'team_hp_unread': 'The HP of the team cannot be read. Look at the game.',
    'team_hp_low': 'The HP of the team is low. Auto has stopped.',
    'hard_hit': 'The last hit was hard. Auto has stopped.',
    # work order 154: an accepted `session/rules` in auto-wave. Only a wave step starts auto-wave again, as after every stop
    'rules_changed': 'The rules of this wave were set. Tap Auto to go on.',
}


# Review 138 round 2 (R2-M1): the last line of `warnings` of the first preview plan after a move that read `the same wave` with an HP bar that was full before and after it (core.make_plan). No
# code: it is a warning, not a refusal and not a stop. test_phone_texts.py holds it to the rules of the short texts.
STILL_FULL = 'The enemy HP bar is still full: no damage, or a NEW enemy. A new enemy: tap Next wave.'
WAS_FULL = 'The HP bar was full after the last move: no damage, or a NEW enemy. New: tap Next wave.'   # issue #137, R3-L1: the same line when each bar of the planning picture is surely lower: he played by hand since then
# Issue #152. HP_BEFORE (L2): the words of the stop `hard_hit` after the first move of a battle: the HP that the service compares with is from the battle before, perhaps from another team. OLD_RULES (L9): a line of
# `warnings` of the first plan after a read of the arena that followed the end of a battle: that step keeps the rules. `{}` is their line, as in `rules_now`.
HP_BEFORE = 'The team HP is much lower than in the battle before. Look at it, then tap Auto.'
OLD_RULES = 'The battle before is over. Its rules still count: {}.'
# Work order 172: a line of `unread` in a preview plan, for the switch "no Go" of the app: another enemy than before stands there, and nobody made the wave step (core.Bridge._other_enemy). Auto-wave asks
# `another_enemy` there. test_phone_texts.py holds it to the rules of the short texts.
OTHER_ENEMY = 'Another enemy? New battle or wave: tap Next wave. The same enemy: tap Go.'
# The same switch: lines of `unread` in the plan of a move that nobody looks at (core.Bridge._as_auto), and the words of `wave_not_same` when the live picture of such a move does not surely show the enemy of the plan:
# the plan waits for Go (SAME_GO), or it is closed (SAME_PLAN).
NO_BAR = 'No enemy HP bar can be read. The same enemy: tap Go. A new one: tap Next wave.'
SAME_GO = 'Is it still the same enemy? The same one: tap Go. A new one: tap Next wave.'
SAME_PLAN = 'Another enemy? New battle or wave: tap Next wave. The same enemy: tap Plan.'
# Review 173P, L5: the words of the stop `first_live_kind` when the kind comes from a rule that the owner set himself (core.Bridge._planned). The text of the code speaks of a board, and of a path that is not on the screen then.
NOT_YET = 'Auto does not play with {} yet. Tap Plan, look at the path, then tap Go.'
OWN_KINDS = (('two_match', '2\u6d88'), ('turned_', '\u8f49\u5316'), ('t_shape', 'T shapes'), ('plus_shape', '+ shapes'),   # how the names in first_live.HELD begin, and the rule
             ('rune_count', 'a rune number'), ('enhanced_runes', 'enhanced runes'), ('type_runes', 'many of a colour'), ('equal_groups', 'equal groups'), ('most_combos', 'few combos'))   # work order 179


def not_yet(kinds):
    """The words for the phone when auto-wave holds for KINDS (first_live.kinds), or None: none of them comes from a rule of the owner. More rules than the line has room for are `these rules` (work order 179)."""
    own = [rule for begin, rule in OWN_KINDS if any(kind.startswith(begin) for kind in kinds)]
    said = NOT_YET.format(' and '.join(own))
    return None if not own else said if len(said) <= 90 else NOT_YET.format('these rules')


# Work order 171: a line of `warnings` of each plan after the move that used 2消 for one turn up (`over`; `back`: the one of the battle counts again), or after a move that nobody saw played (`kept`):
# twos.Twos.says. OTHER_BATTLE: the words of `rules_check` when 2消 was set for another battle.
TURN = dict(kept='Was the last move played? 2\u6d88 (1 turn) still counts.', over='2\u6d88 (1 turn) is over.',
            back='2\u6d88 (1 turn) is over: the 2\u6d88 of the battle counts again.')
OTHER_BATTLE = 'Another battle has begun. Check 2\u6d88 (tap Strategy, then Use), then tap Auto.'
# Issue #138, L3: the words of `rules_refused` for a set of rules that is not the newest word of the user (core.set_rules).
LATE_USE = 'That Use came late or was for another wave: it changed no rule. Check the rules.'


def _both(two, turned):
    """Work order 173: the line for 2消 and 轉化, which were for ONE turn together. TWO, TURNED: their words (twos.Team.says)."""
    names, back = '2\u6d88 and \u8f49\u5316', [name for name, word in (('2\u6d88', two), ('\u8f49\u5316', turned)) if word == 'back']
    if 'kept' not in (two, turned):
        return f'{names} (1 turn) are over' + ('.' if not back else ': those of the battle count again.' if len(back) == 2 else f': the {back[0]} of the battle counts again.')
    if two == turned:
        return TURN['kept'].replace('2\u6d88', names).replace('still counts', 'still count')   # (the sentence of one rule, so a change of its words is a change of these)
    return TURN['kept' if two == 'kept' else '+kept']   # (one move judges both, so no move gives this pair: the word that needs his eye counts)


# Work order 173: the same words for 轉化 (`+over`), and one line in the place of two when a move ended both (`over+back`): the room of the bar is small.
TURN |= {f'+{word}': text.replace('2\u6d88', '\u8f49\u5316') for word, text in TURN.items()}
TURN |= {f'{two}+{turned}': _both(two, turned) for two in ('kept', 'over', 'back') for turned in ('kept', 'over', 'back')}


def pairs_left(signs):
    """Issue #151 (review 168A, M1): the line of `warnings` when runes of the colours SIGNS lie side by side on the board at rest after a move, and 2消 says that they clear in twos in the later batches too
    (core.Bridge._pairs_left). test_phone_texts.py holds it to the rules of the short texts."""
    return f'Pairs of {signs} did not clear. Does 2\u6d88 count in the 1st batch only? Tap Strategy.'


def pairs_fit(clear, three):
    """Issue #179: the line of `warnings` when the boards after the last moves do not fit the 2消 of the rules (core.Bridge._pairs_fit). CLEAR: the signs of the types that surely clear in twos. THREE: those of the
    rules that surely do not. test_phone_texts.py holds it to the rules of the short texts."""
    return f'The board fits pairs of {clear}{", not of " + three if three else ""}. Tap Strategy.' if clear else f'The board does not fit pairs of {three}. Tap Strategy.'


# Work order 157: `again.phone` of a `result` while the screen after a move shows no board (dark, or one flat colour). The code of the wish stays `board_moves`; its own text says that the board
# still moves, which is not true there. test_phone_texts.py holds it to the rules of the short texts.
NO_BOARD = 'No board is on the screen. Is the battle over? Looking again.'


# Work order 167: `again.phone` of a `result` while an enemy HP bar still falls on a board that stands still. The code of the wish stays `board_moves`: an app waits and sends the next picture.
# test_phone_texts.py holds it to the rules of the short texts.
BAR_MOVES = 'An enemy HP bar still moves. Looking again.'


TAP_RULES = 'Tap Rules.'   # the name of the key of the app that opens the panel
_COLOUR = '(Water|Fire|Wood|Light|Dark|Heart)'


def _runes(number, colour):
    return f'{number} {colour} rune{"" if number == "1" else "s"}'


def _colours(rule, found, one, more):
    """RULE cannot be met for the colours FOUND [(colour, number of runes)]: the sentence ONE for one colour; for more of them MORE with each number, or only their names when that is longer than
    90 characters."""
    names, numbers = ', '.join(colour for colour, _ in found), ', '.join(f'{number} {colour}' for colour, number in found)
    if len(found) == 1:
        return f'{rule} {names} is not possible: {one(*found[0])}. {TAP_RULES}'
    texts = f'{rule} is not possible: {more(numbers)}. {TAP_RULES}', f'{rule} {names} is not possible: too few runes. {TAP_RULES}', f'{rule} is not possible: too few runes. {TAP_RULES}'
    return next(text for text in texts if len(text) <= 90)


def _too_few(found):
    """FOUND: [(colour, how many can clear, how many are necessary)]: 3, or 2 for a colour that clears in twos (work order 168)."""
    wants = ' or '.join(sorted({need for _, _, need in found}))
    return _colours('Must clear', [(colour, number) for colour, number, _ in found], lambda colour, number: f'{_runes(number, colour)} can clear, {wants} are necessary',
                    lambda some: f'only {some} can clear ({wants} are necessary)' if len(wants) == 1 else f'only {some} can clear ({wants} needed)')


# (the line of autospin.js that proves it, the text from its match). The colours and the numbers are those of the line. test_phone_texts.py reads autospin.js: a new proof there needs its text here.
def _other_limit(steps):
    """What to try when the search for the shapes (the numbers are those of L; work order 177: T and + were found on each of 180 boards with no limit) found no path of at most STEPS steps (work order 166). It has the same budget for each limit, and a shorter one looks at other paths: of 120 random boards with runes for
    three L shapes it found 117 with no limit (120 steps), 114 with `Move time` 2.5 s (57 steps), 97 with 2 s and 40 with 1.5 s. The 2.5 s found all three boards that no limit finds, and 2 s none of the six that
    2.5 s does not find. So 2.5 s is the only advice, and never a LONGER time than the one that is set: an enemy can cut the move time, and a team can have a limit of its own."""
    return 'Try Move time 2.5 s, or play by hand.' if steps > 57 else 'Play this turn by hand.'


def _shape(m):
    """The shape that a line of phone/mech-search.js is about: T or +, or the L, whose lines name none."""
    return m['shape'] or 'L'


def _shapes(number, m):
    return f'{number} {_shape(m)} shape{"" if number == "1" else "s"}'


def _few_shapes(m):
    """The runes of the board are not enough for the shapes: M says how many shapes they make at most (`most`), of which type (`of`), and the runes of the board (`has`)."""
    if m['of'] == 'any colour':
        return f'This board has runes for {_shapes(m["most"], m)} at most.' if m['most'] != '0' else f'This board has runes for no {_shape(m)} shape: it needs five of one colour.'
    if m['most'] != '0':
        return f'This board has {m["of"]} runes for {_shapes(m["most"], m)} at most.'
    return f'This board has {_runes(re.search(m["of"] + r" (\d+)", m["has"])[1], m["of"])}, and {"an" if _shape(m) == "L" else "a"} {_shape(m)} shape needs five.'


def _few_groups(found):
    """Work order 179: the same number of groups cannot be, because of the colours FOUND [(colour, number of runes)]: they have too few runes for one group."""
    texts = ([f'only {_runes(found[0][1], found[0][0])} can clear'] if len(found) == 1 else [f'only {", ".join(f"{number} {colour}" for colour, number in found)} can clear', f'too few {", ".join(colour for colour, _ in found)} runes', 'too few of these runes'])
    return next(text for text in (f'Equal groups: {said}. {TAP_RULES}' for said in texts) if len(text) <= 90)


_SHAPE = r'ABORT=mech-not-found (?:(?P<shape>[T+]) shape: )?'
PROOFS = (
    (rf'CLEAR_ALL_INFEASIBLE=({_COLOUR}=\d+(?:,{_COLOUR}=\d+)*)', lambda m: _colours('Clear ALL', re.findall(rf'{_COLOUR}=(\d+)', m[1]), lambda colour, number: f'the board has {_runes(number, colour)}',
                                                                                 lambda some: f'the board has only {some}')),
    (rf'FIRST_WAVE_HAVE_INFEASIBLE=.*?{_COLOUR}=\d+ dissolvable', lambda m: _too_few(re.findall(rf'{_COLOUR}=(\d+) dissolvable \(need (\d)\)', m.string))),
    (rf'ABORT=first-wave-have-too-few .*?need \d {_COLOUR}, board has \d+', lambda m: _too_few([(colour, number, need) for need, colour, number in re.findall(rf'need (\d) {_COLOUR}, board has (\d+)', m.string)])),
    (rf'ABORT=first-wave-have-enhanced-impossible no enhanced {_COLOUR} rune', lambda m: f'Must clear enhanced {m[1]} is not possible: the PC sees no such rune. {TAP_RULES}'),
    (rf'ABORT=first-wave-have-enhanced-impossible only (\d+) {_COLOUR} runes', lambda m: f'Must clear enhanced {m[2]} is not possible: the board has {_runes(m[1], m[2])}. {TAP_RULES}'),
    (r'ABORT=first-attr-combos-infeasible only (\d+) attribute', lambda m: f'So many non-Heart combos are not possible: with these rules {m[1]} at most. {TAP_RULES}'),
    # work order 173: the first touched runes turn (轉化). The first one is a count, the others say what nobody has seen
    (r'ABORT=convert-count at most (\d+) combo\(s\) (in the first batch|in all batches) with (\d+) turned', lambda m: f'With {m[3]} turned rune{"" if m[3] == "1" else "s"} this board can make {m[1]} combo{"" if m[1] == "1" else "s"}'
     f'{" in the 1st batch" if "first" in m[2] else ""} at most. {TAP_RULES}'),
    (r'ABORT=convert-no-start ', lambda m: 'Runes turn, and no plain rune is there to start on. Play this turn by hand.'),
    (r'ABORT=convert-replay ', lambda m: TOOLS['turned_count']),   # (no proof: the last look of the solver at its own plan found another count, as `turned_count` of the tools does)
    (r'ABORT=convert-start-marked ', lambda m: 'The start rune has a mark: the PC does not know what turns there. Play this turn by hand.'),
    # work order 170: the rune types that stay on the board (`Never clear`). Work order 177: the types of `Not in 1st batch` count in each of these lines too, so the words are true for one row and for both
    (r'ABORT=keep-all ', lambda m: f'No path: all six types are marked, so no rune can clear. {TAP_RULES}'),
    (r'ABORT=(?:keep-too-few|first-wave-no-too-few) ', lambda m: f'No path: the runes that can clear in the 1st batch are too few for a combo. {TAP_RULES}'),   # (the second one is the service itself: core.Bridge._clears)
    # work order 179: the shields that count runes, groups or combos (phone/shield-demands.js). A number of runes in the first batch is a line of autospin.js from before
    (rf'ABORT=type-runes-count (?P<want>\d+) {_COLOUR} runes must clear, and (?P<can>\d+) can at most(?P<by> with \d+ turned runes?)?', lambda m: f'{m[2]} >= {m["want"]} is not possible: '
     + (f'{m["can"]} can clear at most{m["by"]}' if m['by'] else f'only {_runes(m["can"], m[2])} can clear') + f'. {TAP_RULES}'),   # (issue #205, L3: some runes of the board cannot clear, as the shielded ones with `clear none`)
    (rf'ABORT=equal-groups-too-few .*?need \d {_COLOUR}, board has \d+', lambda m: _few_groups(re.findall(rf'need \d {_COLOUR}, board has (\d+)', m.string))),
    (r'ABORT=most-combos-count --\S+ asks for (\d+) combos, and at most (\d+) may come', lambda m: f'{m[2]} combo{"" if m[2] == "1" else "s"} at most, and another rule asks for {m[1]}. {TAP_RULES}'),
    (r'ABORT=most-combos-count (\d) types must clear in the first batch .*? at most (\d+) combo', lambda m: f'{m[1]} colours must clear: that is {m[1]} combos at least, and {m[2]} may come. {TAP_RULES}'),
    (r'ABORT=most-combos-count ', lambda m: f'As many combos as possible, and few combos: both are not possible. {TAP_RULES}'),   # (a call of before: the panel does not let the user mark the two)
    (rf'ABORT=demand-conflict ({_COLOUR}(?:,{_COLOUR})*) cannot be both --\S+ and --no-solvable', lambda m: f'No-entry sign: {m[1].replace(",", ", ")} cannot clear now. {TAP_RULES}'),
    (rf'ABORT=demand-conflict ({_COLOUR}(?:,{_COLOUR})*) cannot be both', lambda m: f'{m[1].replace(",", ", ")} cannot stay and clear in one move. {TAP_RULES}'),
    (r'ABORT=first-runes .*?cannot be met: at most (\d+) runes can clear', lambda m: f'So many runes are not possible: {m[1]} can clear in the 1st batch at most. {TAP_RULES}'),
    (r'ABORT=first-runes .*?cannot be met: a group needs (\d)', lambda m: f'So few runes are not possible: a combo needs {m[1]}. {TAP_RULES}'),
    (r'ABORT=keep-count at most (\d+) combo\(s\) (in the first batch|in all batches)', lambda m: f'With these rules only {m[1]} combo{"" if m[1] == "1" else "s"}{" in the 1st batch" if "first" in m[2] else ""} are possible at most. {TAP_RULES}' if m[1] != '1'
     else f'With these rules only 1 combo{" in the 1st batch" if "first" in m[2] else ""} is possible. {TAP_RULES}'),
    (rf'ABORT=keep-conflict ({_COLOUR}(?:,{_COLOUR})*) cannot be both --keep and --shield-rule', lambda m: f'Shielded {m[1].replace(",", ", ")} runes must clear, and you keep them. {TAP_RULES}'),
    (rf'ABORT=first-wave-no-conflict ({_COLOUR}(?:,{_COLOUR})*) cannot be both --shield-rule', lambda m: next(text for text in (   # issue #191, L3: the same beside `Not in 1st batch`
        f'Shielded {m[1].replace(",", ", ")} runes must clear in the 1st batch, and you keep them out. {TAP_RULES}', f'Shielded runes must clear in the 1st batch, and you keep their types out. {TAP_RULES}') if len(text) <= 90)),
    (rf'ABORT=keep-conflict ({_COLOUR}(?:,{_COLOUR})*) cannot be both', lambda m: f'{m[1].replace(",", ", ")} cannot stay and clear in one move. {TAP_RULES}'),   # a call of before (the panel does not let the user mark the two)
    (r'ABORT=total-combos-infeasible at most (\d+) combo', lambda m: f'So many combos are not possible: this board can make {m[1]} at most. {TAP_RULES}'),
    # the shapes of five runes L, T and + (work orders 158 and 177). A type that he marked is named
    (rf'{_SHAPE}count: the board holds (?P<has>.*?): at most (?P<most>\d+) group\(s\) of 5 runes of (?P<of>any colour|{_COLOUR})', _few_shapes),
    # (work order 166, review 158 M1: these two are no proof. The search looked at the cheapest places for the shapes only, or ran out of room: `_other_limit`)
    (rf'{_SHAPE}no configuration of (?P<number>\d) separate', lambda m: f'The PC found no places for {_shapes(m["number"], m)} on this board. Play this turn by hand.'),
    (rf'{_SHAPE}no exact route within (?P<steps>\d+) moves', lambda m: f'The PC found no path with so many {_shape(m)} shapes. {_other_limit(int(m["steps"]))}'),
    (r'ABORT=mech-(?:unknown-cell|combined) (?:(?P<shape>[T+]) shape: )?', lambda m: f'The PC cannot make {_shape(m)} shapes on a board with these marks. Play this turn by hand.'),   # a rune with a mark, or an option that a mark brings (--start of a GO tag)
    (rf'ABORT=no-solvable-conflict ({_COLOUR}(?:,{_COLOUR})*) cannot be both --2-match', lambda m: f'No-entry sign: {m[1].replace(",", ", ")} cannot clear in twos now. {TAP_RULES}'),   # work order 168: the sign stands on every rune of the colour
    (r'ABORT=shield-rule-keep-impossible keep (\d+) shielded runes, the board has (\d+)', lambda m: f'Keep {m[1]} shielded runes is not possible: the board has {m[2]}. {TAP_RULES}'),
)


def own(code, text):
    """The short text that a refusal brings in its own TEXT (core.Refusal.answer), or None: the words of a pair of rules that cannot go together (`rules_refused`: options.NOT_TOGETHER, ALONE), or
    the reason of a `no_plan` (`no_path`)."""
    if code == 'rules_refused':
        pair = re.search(r'cannot go together \(\w+\): (.{1,89}\.)\. Nothing changed', text)
        return pair[1] if pair else None
    return no_path(code, text)


def no_path(code, text):
    """The short text of a refusal `no_plan` whose TEXT is a line of the solver that proves by counting that a rule of the wave cannot be met on this board: it names the rule and the reason. (Or the
    line of a search for the shapes L, T or + that found none: the text says that the PC found none, never that there is none.) None: another code, or no proof (the search found nothing: another board, a longer
    search or a longer path can meet the rules)."""
    if code == 'no_plan':
        for pattern, words in PROOFS:
            found = re.search(pattern, text)
            if found:
                return words(found)
    return None


class Why(str):
    """The reason of a stop: the text for the log and the answer, with its code."""

    def __new__(cls, code, text):
        out = super().__new__(cls, text)
        out.code = code
        return out
