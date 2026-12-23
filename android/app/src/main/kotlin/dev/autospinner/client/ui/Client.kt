package dev.autospinner.client.ui

import dev.autospinner.client.net.Bridge
import dev.autospinner.client.net.Fault
import dev.autospinner.client.session.Clock
import dev.autospinner.client.session.Phase
import dev.autospinner.client.session.Tap
import dev.autospinner.client.session.Turns
import dev.autospinner.client.session.View

/**
 * Ties the state machine to the overlay, the root helper and the service on the PC. [run] is the worker thread: it captures, calls the PC, waits for the display and touches. All other functions are for the main
 * thread and never block. [log] gets times, phases and codes only: no text, no address, no token.
 */
class Client(private val bridge: Bridge, @Volatile private var form: Form, private val windows: Windows, private val helpers: Helpers, clock: Clock, private val log: (String) -> Unit = {}) {
    private val presenter = Presenter(clock)
    private val turns = Turns(bridge, HiddenFrames(windows, helpers, clock, log), helpers, clock, ::show)
    private var started = false
    @Volatile private var speedFree = false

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
        if (tap == Tap.Stop && counts) helpers.cancel() // the phone can still ask for root
        return counts
    }

    /** The switch fast/full. The speed belongs to the session, so the switch starts a new one. Returns the new choice, or null when it is not free now. */
    fun speed(): Boolean? {
        if (!speedFree) return null
        speedFree = false
        form = form.withSpeed(!form.fast)
        turns.tap(Tap.Start(form.settings()))
        return form.fast
    }

    /** The overlay goes away. */
    fun close() {
        turns.tap(Tap.End)
        helpers.cancel()
    }

    private fun show(view: View) {
        if (view.phase == Phase.CLOSED) return // the last view: the windows have gone, or go now
        speedFree = Presenter.speedFree(view)
        log("${view.phase} wave ${view.wave} ${view.plan?.id ?: ""} ${view.code ?: ""}")
        windows.show(presenter.bar(view, form), Presenter.drawing(view))
        if (view.phase == Phase.STARTING) {
            try {
                helpers.renew()
            } catch (e: Exception) {
                throw Fault(Fault.Kind.PHONE, "no_helper", e.message ?: "The root helper did not start")
            }
        }
        if (view.phase == Phase.OFF && !started) {
            started = true // the user tapped "Start overlay"
            turns.tap(Tap.Start(form.settings()))
        }
    }

    private companion object {
        val ONE = Any()
    }
}
