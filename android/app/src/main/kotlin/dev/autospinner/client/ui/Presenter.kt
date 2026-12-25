package dev.autospinner.client.ui

import dev.autospinner.client.net.Cell
import dev.autospinner.client.net.WaveStep
import dev.autospinner.client.session.Clock
import dev.autospinner.client.session.Phase
import dev.autospinner.client.session.Tap
import dev.autospinner.client.session.View
import dev.autospinner.client.session.word

/** LOOK: the user must look at the game before the next tap. MOVING: hands off. */
enum class Tone { NORMAL, LOOK, MOVING }

/** One key of the bar. [tap] null: the key is grey and does nothing. */
class Key(val label: String, val tap: Tap?)

/** What the control bar shows: one status line, six keys in fixed places, and the switch for the speed. [enemy]: the key "Enemy read", in the place of the switch, only while the app has an answer to give. */
class Bar(val status: String, val tone: Tone, val keys: List<Key>, val fast: Boolean, val speedFree: Boolean, val enemy: Key? = null)

/** What is above the board: the route that waits for Go, and the cells that a refusal names. */
class Drawing(val route: List<Cell>, val red: List<Cell>)

/** From the [View] of the state machine to the overlay, without an Android class. */
class Presenter(private val clock: Clock) {
    private var began: Long? = null
    private var planMs: Long? = null

    /**
     * Called for each view in its order: it also measures the plan time, from the first picture to the plan. [doubt]: one word that says why the last touch is not sure ([Moves.doubt]).
     * The bar of MOVING is not on the screen: both windows are away while the finger moves.
     */
    fun bar(view: View, form: Form, doubt: String? = null): Bar {
        when (view.phase) {
            Phase.PLANNING -> began = began ?: clock.now() // a second view of the same plan (the service looks at more pictures) does not start the time again
            Phase.READY, Phase.CHECKING -> began?.let { planMs = clock.now() - it }.also { began = null }
            else -> began = null
        }
        val tone = if (view.phase == Phase.MOVING) Tone.MOVING else if (view.look) Tone.LOOK else Tone.NORMAL
        return Bar((if (form.noTouch) "NO TOUCH | " else "") + status(view, doubt), tone, keys(view, form), form.fast, speedFree(view), enemy(view))
    }

    /**
     * The switch for the speed is dead in a session, so its place is free. In the question about the enemy this place shows the speed again: a second tap there answers nothing.
     */
    private fun enemy(v: View): Key? = if (v.read != null && Tap.Enemy.button in v.phase.buttons) Key("Enemy read", Tap.Enemy) else null

    private fun status(v: View, doubt: String?): String {
        if (v.phase == Phase.MOVING) return "MOVING: hands off"
        // The short text that the answer of the service had (`refused.phone`, `auto.phone`, `again.phone`). The table of the app is only for a code that came without one (an older service).
        val short = v.said ?: Words.of(v.code)
        var text = when {
            v.phase == Phase.STARTING -> "Starting. Allow root when the phone asks"
            short != null && v.phase == Phase.READY -> listOfNotNull(v.plan!!.caution?.plus("."), short, v.plan.brief).joinToString(" ")
            // The ONE code with a text of the app in the place of the text of the answer. The short text of `enemy_rule` says "has a rule" also when the PC only cannot name the icon. Then the answer
            // of the app is "No rule", and the bar must not say the opposite.
            v.code == "enemy_rule" && v.read?.iconRead != null -> "$UNNAMED $THEN_TAP"
            v.code in ENEMY -> "$short ${if (v.read == null) BY_HAND else THEN_TAP}"
            short != null -> short
            v.code != null -> "${v.text} [${v.code}]"
            else -> v.text
        }
        // Review 137, L5: in CHANGED only Next wave is alive, and the bar must say why in each of its views. The service names the FIRST reason of its stop only (a touch that is not sure stands
        // before the wave), and a later text in this phase (the PC is busy, Stopped) says nothing about the wave. The text of the app for the change itself begins with these words already.
        if (v.phase == Phase.CHANGED && v.code !in WAVE && !text.startsWith(CHANGED)) text = "$CHANGED $text"
        if (v.dropped) text = "$UNREAD $text" // in front: the end of a long text can be cut
        if (v.look && !text.contains("look at the game", ignoreCase = true)) text = "Look at the game. $text"
        if (v.look && doubt != null) text += " (touch: $doubt)"
        val time = planMs?.takeIf { v.phase == Phase.READY || v.phase == Phase.CHECKING }?.let { " | %d.%d s".format(it / 1000, it % 1000 / 100) }.orEmpty()
        return (if (v.wave > 0 && v.phase != Phase.OFF && !text.startsWith("Wave ")) "W${v.wave} | " else "") + text + time
    }

    /**
     * A key is alive only when the state machine takes its tap with this view ([View.takes]). While the finger moves, no key is. At rest (IDLE) Stop is alive only while the user has a "no rule" that
     * counts: one tap takes it away (review 137, M1).
     */
    private fun keys(v: View, form: Form): List<Key> {
        val asking = v.phase == Phase.ASKING
        fun key(label: String, tap: Tap?) = Key(label, tap?.takeIf { v.phase != Phase.MOVING && v.takes(it.button) })
        return listOf(
            if (v.phase == Phase.OFF) key("Start", Tap.Start(form.settings())) else key("Plan", Tap.Plan),
            // Yes and No are not in the places of Plan, Auto and Next wave: a second tap there must not answer the question.
            // In the question about the enemy they have other names, so that nobody answers it as one of the usual questions.
            if (asking) key(v.read?.word ?: "Yes", Tap.Yes) else key("Go", v.path?.let { Tap.Go(v.plan!!.id) }),
            if (asking) key(if (v.read == null) "No" else "Back", Tap.No) else key("Re-plan", v.path?.let { Tap.Replan(v.plan!!.id) }),
            key("Auto", Tap.Auto),
            key("Next wave", Tap.Wave(WaveStep(next = true))),
            key("Stop", Tap.Stop),
        )
    }

    companion object {
        /** The refusals that ask about the enemy, and what the user can do: there is the key "Enemy read", or no answer of the app fits. */
        private val ENEMY = setOf("enemy_rule", "read_defender")
        const val THEN_TAP = "Then tap Enemy read."
        const val BY_HAND = "No answer of the app fits: play this wave by hand."
        const val UNNAMED = "The PC cannot name the enemy icon. Read the enemy text."

        /** [View.dropped]: the "no rule" of the user does not count any more. The next Auto asks again. */
        const val UNREAD = "Enemy read is gone: read the enemy again."

        /** In front of each text in CHANGED whose code does not say it. The text of the app for the change itself begins with the same words (`Turns.closed`). */
        const val CHANGED = "The wave has changed."

        /** The codes whose short text says that the wave changed (`wave_step` in the table `PHONE` of bridge/core.py; `wave_changed`, `wave_banner` in `phone_texts.STOPS`). */
        private val WAVE = setOf("wave_changed", "wave_step", "wave_banner")

        /** The service takes the speed only with a new session, and a new session counts from wave 1. So the switch is free only while there is no session; in a session the key shows the speed. */
        fun speedFree(v: View) = v.phase == Phase.OFF

        /** Null: nothing of the app may be above the board. The red cells stay only while the app rests. */
        fun drawing(v: View): Drawing? {
            val rests = v.phase in setOf(Phase.OFF, Phase.IDLE, Phase.UNSURE, Phase.CHANGED, Phase.READY)
            val red = if (rests) v.cells else emptyList()
            return if (v.path == null && red.isEmpty()) null else Drawing(v.path.orEmpty(), red)
        }
    }
}
