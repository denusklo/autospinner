package dev.autospinner.client.session

import dev.autospinner.client.net.Clears
import dev.autospinner.client.net.Plan

/**
 * What the line at the top of the screen says ([View.clears]; work order 172, issue #165): what the path clears, by batch and rune type. The worker thread only.
 *
 * The owner: "show the result until drag finish". So the line comes with the path, stays while the finger moves and after it, and ends with the next plan, a step of the wave, a Stop, a Fold, the end of the
 * battle and the end of the session. A plan that leaves without a move takes its line with it: a line at rest is always about a move that was played, or can have been.
 */
internal class Outcome {
    private var line: Clears? = null
    private var played = false

    /** The path of [plan] is on its way to the finger: it is off the screen from here on ([Phase.CHECKING]), and in auto it was never there. */
    fun take(plan: Plan) {
        line = plan.clears
        played = false
    }

    /** The finger moved, or can have moved. */
    fun moved() {
        played = true
    }

    /** A Stop or a Fold: the user turns to something else. */
    fun end() {
        line = null
        played = false
    }

    /** The line for the view of [phase]. [open]: the plan on the screen. */
    fun of(phase: Phase, open: Plan?): Clears? {
        when (phase) {
            Phase.READY -> take(open!!) // each path that is on the screen brings its own line, also the one that a refused Re-plan leaves there
            Phase.OFF, Phase.STARTING, Phase.PLANNING, Phase.STEPPING, Phase.SENDING, Phase.CLOSED -> end()
            Phase.OVER -> end() // review 172, A-L1: the battle is over, and the game draws the header of its result page there
            Phase.IDLE, Phase.UNSURE, Phase.CHANGED -> if (!played) end()
            // the plan is on its way or was played, or a question or a panel stands in front of it: nothing changed
            Phase.CHECKING, Phase.MOVING, Phase.WATCHING, Phase.ASKING, Phase.RULES, Phase.BOARD -> Unit
        }
        return line
    }
}
