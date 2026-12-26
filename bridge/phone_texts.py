"""Work order 130: the short texts for the screen of the phone, by code: every refusal, every reason why auto-wave stops, every wish for another picture. No command of the PC, at most 90 characters.

Three tables, no code in two of them (test_phone_texts.py; it also reads the source of the service and of the tools, so that a new reason without a text fails there):
  core.PHONE   the refusals of the service itself. The app keeps a copy of this table (android/.../ui/Words.kt, with a test that compares the two), so its place and its form stay.
  TOOLS        the reasons that a tool gives (`name:` at the start of the text of a stop): the service sends the name as the code.
  STOPS        why auto-wave stops (`auto.code`), when the reason is no refusal.
wave_look.AGAIN has the texts of the wishes. The answers carry the text (`refused.phone`, `auto.phone`, `again.phone`): an app that shows it needs no table of its own.

Work order 138 added two tables. core.PHONE did not change (the copy of the app must not differ), so a refusal that came later has its text here and goes with the answer:
  LATER        the refusals of the service that are not in core.PHONE, and the texts of a refusal of core.PHONE for the cases in which its own text is not true (`capture_too_old`).
  ICONS        what the service must still hear about the enemy icon (`icon.code`): the refusal keeps the code `enemy_rule` of the app of work order 132, and `refused.phone` is one of these texts.
"""


def _by_code(texts):
    """{code: text} of {text: 'code code ...'}."""
    return {code: text for text, codes in texts.items() for code in codes.split()}


TOOLS = _by_code({
    'A rune is not known. Look at the red cells. Play this turn by hand.':
        'unknown_or_special_cell unknown_or_special_solver_cell cells_refused incomplete_cell_inspection incomplete_recognition',
    'The colour of a marked rune is not clear. Play this turn by hand.':
        'mark_colour_unreadable mark_colour_conflict mark_flag_conflict plan_colour_differs_under_mark shield_colour_unreadable shield_colour_differs_under_mark position_cells_differ position_other_mark',
    'An iced or a frozen rune is not clear. Play this turn by hand.': 'ice_look_unclear iced_other_mark frozen_refused',
    'A shielded rune is not clear. Play this turn by hand.': 'shield_refused',
    'A shocked rune is on the board. Play this turn by hand.':
        'shocked shocked_maybe shocked_not_seen shocked_unnamed shocked_colour shocked_colour_unreadable shocked_colour_differs shocked_too_many shocked_under_mark shocked_series_other_board '
        'shocked_series_not_fresh shocked_refused plan_shocked_cell',
    'Sticky runes are on the board. Play this turn by hand.': 'sticky_declared_not_seen sticky_under_mark sticky_with_shocked sticky_refused plan_sticky_cell',
    'A shape and a special rune are on one board. Play this turn by hand.': 'outline_with_shocked_rune outline_with_sticky_rune',
    'The shape on the board is not clear. Play this turn by hand.': 'outline_ignored_refused',
    # work order 160: the runes that the owner set in the app. (`owner_cell_mark` is in LATER: the frozen interface of the board pane names it there)
    'The board shows a shape, and you set a rune. Play this turn by hand.': 'outline_with_owner_rune',
    'The path does not keep to the runes that you set. Plan again.': 'plan_owner_cell',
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
    'The answer of the search is not complete. Plan again.': 'missing_final_dry_marker missing_or_ambiguous_total_combos total_combos_below_minimum',
    # The loop of turn.py: the service does not run it. They have a text all the same, because they are names of the same tool.
    'The game is not on a still battle screen. Look at the game.':
        'warning_or_unreadable_scan dialog_or_menu wave_transition arena_unsettled board_did_not_settle not_a_settled_start starting_scene_unverified starting_wave_unverified wave_stage_or_dialog_changed '
        'unsettled_wave_transition final_board post_release incomplete_post_observation drag_not_confirmed',
    'The enemy may be another one. Look at the game before the next move.':
        'arena_defender_changed next_wave_identity_unverified unconfirmed_wave_change unverified_wave_banner enemy_cd_limit enemy_cd_region_changed unknown_enemy_cd',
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
    'too_old_go': 'The picture was too old. Tap Go again.',
    'too_old_plan': 'The picture was too old again. This plan is closed: tap Plan.',
    'too_old_auto': 'The picture was too old. Auto has stopped: tap Auto to go on.',
    # work order 154 (the options design, section 4.5): the refusals of `session/rules`, and of a plan in auto-wave while the rules of the wave are to check. `rules_refused` names the title of
    # the rule in the answer (`The PC does not take this rule: TITLE. The rules did not change.`: core.Bridge.set_rules); this is its text for a flag that has no title
    'rules_refused': 'The PC does not take this rule. The rules did not change.',
    'options_changed': 'The list of rules on the PC is new. Tap Rules again.',
    'rules_check': 'The enemy may have changed. Check the rules of this wave, then tap Auto.',
    # work order 161 (issue #144): a rune that the owner set carries a mark that the tools name (the tool gives the code), and a picture with the square of a window of the app on it
    'owner_cell_mark': "The PC sees a mark on a rune that you set. Tap Don't touch, or play this turn by hand.",
    'owner_cell_closed': 'The PC cannot play a rune with this mark. Play this turn by hand.',   # the same refusal for a cell that has `Don't touch` already
    'overlay_on_frame': 'The board pane is on the picture. Close it, then tap Plan.',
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
    'picture_moved': 'The enemy picture changed. Is it the same enemy? Look at the game.',
    'count_stepped': 'The coin count went up: an enemy died. Look at the game.',
    'count_scene': 'The picture behind the coin count moved. Is it the same enemy? Look at the game.',
    'battle_over': 'The battle is over.',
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


class Why(str):
    """The reason of a stop: the text for the log and the answer, with its code."""

    def __new__(cls, code, text):
        out = super().__new__(cls, text)
        out.code = code
        return out
