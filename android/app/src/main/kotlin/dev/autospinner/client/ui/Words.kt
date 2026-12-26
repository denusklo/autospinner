package dev.autospinner.client.ui

/**
 * The short texts of the service for its refusals, by code: the table `PHONE` of bridge/core.py. The service sends its text with each answer (`refused.phone`), and the bar shows THAT text
 * (`View.said`, work order 137). This table is only for an answer that came without one. `PresenterTest` compares the two tables ("the short texts are those of the service").
 */
object Words {
    /** Null for a reason of the app itself, or one that this table does not know. */
    fun of(code: String?): String? = TABLE[code]

    internal val TABLE = mapOf(
        "capture_too_old" to "The picture was too old. Capturing again.",
        "old_frame" to "The phone sent an old picture. Capturing again.",
        "no_stamp" to "The picture has no time stamp.",
        "bad_frame" to "The picture could not be read. Capturing again.",
        "base_gone" to "The PC needs a whole picture. Capturing again.",
        "format_refused" to "The PC does not accept this kind of picture.",
        "ticket" to "The permission for this picture is gone. Capturing again.",
        "busy" to "The PC is still busy.",
        "plan_expired" to "The plan is too old. Plan again.",
        "plan_gone" to "This plan is not open any more. Plan again.",
        "frame_gone" to "The PC does not have this picture any more. Plan again.",
        "board_changed" to "The board changed. Plan again.",
        "solver_timeout" to "The search took too long. Plan again.",
        "no_plan" to "No path meets the rules of this wave.",
        "no_alternative" to "There is no other path. The last one is still open.",
        "preview_only" to "Another path is possible in preview only.",
        "same_move" to "The same move again: look at the game first.",
        "phone_state" to "The game is not in front, or the screen is off.",
        "unknown_rune" to "A rune is not known. Look at the red cells.",
        "answer_missing" to "A rune state needs your answer on the PC.",
        "shield_decision" to "Shielded runes: choose the shield rule of this wave.",
        "shape_outline" to "The board shows a shape. Play this turn by hand.",
        "selection_prompt" to "A skill waits for your choice. Choose first.",
        "selection_prompt_maybe" to "A skill may be waiting for your choice. Look at the game.",
        "read_defender" to "New enemy: read its text, close the dialog, then confirm the read.",
        "read_not_recorded" to "The read did not count. Close the dialog, wait for the battle screen, then try again.",
        "result_missing" to "The last move has no result yet. Look at the game.",
        "wave_step" to "The wave changed. Read the enemy, then tap Next wave.",
        "wave_not_same" to "The enemy may be another one. Look at the game.",
        "enemy_bar_unreadable" to "The enemy HP bar cannot be read. Auto has stopped.",
        "enemy_rule" to "The enemy has a rule that the settings do not cover. Read it.",
        "auto_flags" to "Auto uses the rules of the wave only.",
        "auto_stopped" to "Auto has stopped. Look at the game.",
        "gate_refused" to "The last check refused the move. Look at the game.",
        "sticky_look_unnamed" to "A rune glows and the PC cannot tell why. Read the enemy, then play this turn by hand.",
        "sticky_colour_unreadable" to "The colour of a sticky rune cannot be read. Play this turn by hand.",
        "sticky_looks_shocked" to "A glowing rune looks shocked. Play this turn by hand.",
        "sticky_too_many" to "Too many glowing runes. Play this turn by hand.",
        "locked_runes_cleared" to "No path keeps every locked rune. Play this turn by hand.",
        "defender_list" to "The PC does not play this defender from the app. Play this wave by hand.",
    )
}
