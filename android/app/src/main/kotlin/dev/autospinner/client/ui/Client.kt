package dev.autospinner.client.ui

import dev.autospinner.client.net.Bridge
import dev.autospinner.client.net.Fault
import dev.autospinner.client.session.Clock
import dev.autospinner.client.session.NoGo
import dev.autospinner.client.session.Phase
import dev.autospinner.client.session.Tap
import dev.autospinner.client.session.Turns
import dev.autospinner.client.session.View

/**
 * Ties the state machine to the overlay, the root helper and the service on the PC. [run] is the worker thread: it captures, calls the PC, waits for the display and touches. All other functions are for the main
 * thread and never block. [log] gets times, phases, codes and the reason of the helper for a move that was not sent or is not sure: no text of the service, no address, no token.
 *
 * The finger is [Moves]: the windows go away for each move, a real finger on the bar stops it, and with NO TOUCH ([Form.noTouch]) nothing is ever played.
 *
 * The fold (work order 150) is a tap as each other one: [Tap.Fold] from the key of the bar, [Tap.Unfold] from the handle. The state machine decides, and its view says what the overlay shows
 * ([View.folded]): this class keeps no state of the fold.
 *
 * The rules of a wave (work order 153) are taps too: [Tap.Rules] and the keys of the panel. This class keeps no rule and no mark: the state machine has them, and its view says what the
 * bar and the panel show. The log gets no rule and no text of the list. The runes that the owner sets (work order 162) are the same: taps of the pane "Board", and nothing of them is kept here.
 *
 * [noGo]: the switch "no Go" as it was stored, and [keep] stores it anew (work order 172; [NoGo]). The state machine has it; this class gives it the touches of the game that [fingers] sees, because one of them
 * ends a path without Go.
 */
class Client(private val bridge: Bridge, private val form: Form, private val windows: Windows, private val helpers: Helpers, clock: Clock, fingers: Fingers = Fingers(clock), noGo: Boolean = false, keep: (Boolean) -> Unit = {}, private val log: (String) -> Unit = {}) {
    private val presenter = Presenter(clock)
    private val moves = Moves(windows, fingers, helpers, clock, { form.noTouch }, log)
    private val turns = Turns(bridge, HiddenFrames(windows, helpers, clock, log), moves, clock, ::show, NoGo(noGo, keep, fingers::game))
    private var started = false

    /** Returns after [close]. The helper ends after the UP of a touch that is under way. */
    fun run() = synchronized(ONE) { // the worker of an overlay that was closed can still finish its move
        try {
            turns.run()
        } finally {
            helpers.close()
        }
    }

    fun tap(tap: Tap): Boolean {
        val counts = turns.tap(tap)
        if ((tap == Tap.Stop || tap == Tap.Fold) && counts) helpers.cancel() // the phone can still ask for root. A Fold can be a Stop (work order 172), and at rest nothing asks
        return counts
    }

    /** The overlay goes away. */
    fun close() {
        turns.tap(Tap.End)
        helpers.cancel()
    }

    private fun show(view: View) {
        if (view.phase == Phase.CLOSED) return // the last view: the windows have gone, or go now
        log("${view.phase} wave ${view.wave} ${view.plan?.id ?: ""} ${view.code ?: ""}" + (if (view.go.turn) " NO GO" else "") + if (view.folded) " FOLDED" else "")
        if (view.phase == Phase.MOVING) return moves.ready() // the bar stays as it is, with Stop, until the move itself takes both windows away
        if (view.phase in NEW_STEP) moves.forget()
        // The Start that "Start overlay" owes belongs to the FIRST view of the overlay, and to no other (review 150, L4). The flag is set before the display is asked: when the display does
        // not follow that view, no later view in OFF starts a session by itself (the view of an unfold must start nothing). The bar then has its key Start.
        val first = view.phase == Phase.OFF && !started
        if (first) started = true
        windows.show(presenter.bar(view, form, moves.doubt), Presenter.drawing(view))
        if (view.phase == Phase.STARTING) {
            try {
                helpers.renew()
            } catch (e: Exception) {
                throw Fault(Fault.Kind.PHONE, "no_helper", e.message ?: "The root helper did not start")
            }
        }
        if (first) turns.tap(Tap.Start(form.settings())) // the user tapped "Start overlay", and the display shows the bar
    }

    private companion object {
        val ONE = Any()
        val NEW_STEP = setOf(Phase.STARTING, Phase.PLANNING, Phase.STEPPING)
    }
}
