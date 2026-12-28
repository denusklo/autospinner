package dev.autospinner.client.session

/**
 * Why a path waits for the key Go although the switch "no Go" is on (work order 172, issue #166). [text]: the words of the bar in front of the path. Null: the bar says it already, in the words of the path
 * ("First live use (NAME): look at the path before Go", "Your runes: ...").
 */
enum class WhyGo(val text: String?) {
    /** The path counts a rune that the owner set (the pane "Board"). */
    RUNES(null),

    /** No live wave has proven this kind of board or rule. */
    FIRST_LIVE(null),

    /** The rules of the wave are to check: another enemy can stand there, or another battle has begun. */
    STRATEGY("Check the strategy before Go"),

    /** The PC asks about the enemy, or his icon has a rule that the app does not know in the rules of the wave. */
    ENEMY("Read the enemy before Go"),

    /** The last check refused the move of a tap on Plan, and the path is still open: only his look and his Go play it. (A tap on Plan in front of it would say that he looked, and the PC would compare nothing.) So does each path that Re-plan brings for this board. */
    REFUSED("Look, then tap Go"),

    /** The PC warns, and it does not name that line as one that only informs: also a line that this app or that PC does not know. */
    WARNING("Read the warning before Go"),

    /** The answer does not say which of its lines only inform: a PC service from before work order 172. */
    OLD_PC("No Go needs a newer PC service: look at the path before Go"),
}

/**
 * The switch "no Go" in a [View]. [on]: it is on, and it counts in this session. [turn]: a tap on Plan is on its way to its one move, from the tap until the finger is up. [why], in [Phase.READY] only: why the path on
 * the screen needs Go all the same.
 */
class GoNow(val on: Boolean = false, val turn: Boolean = false, val why: WhyGo? = null) {
    /** In [Phase.READY]: a tap on Plan plays the path on the screen, as Go does. */
    val plays: Boolean get() = on && why == null
}

/**
 * The switch "no Go" of the panel Strategy (work order 172, issue #166; the owner: "at strategy can we have option to no 'go'?"), and the ONE move of a tap on Plan. OFF until he switches it on.
 *
 * **Nothing plays without a tap on Plan, and one tap is one move at most.** A tap on Plan is the word for one move. [taken] keeps that word, and [plays] spends it before the move, also when its answer is no. Each
 * tap begins anew there, so no other tap finds a word of an earlier one. What comes without that tap never plays: the next path after a move, the path after Yes, Use or Re-plan.
 *
 * [keep] stores the switch. [touches]: how often a real finger has touched the game until now (`Fingers.game`): with one more since the tap nothing is played ([touched]). [touches] is for each thread, everything
 * else for the worker thread.
 */
class NoGo(on: Boolean, private val keep: (Boolean) -> Unit, val touches: () -> Long) {
    /** It stays until the owner changes it: over waves, battles and a new start of the overlay. */
    var on = on
        private set

    /** The tap on Plan is on its way to its move. */
    var turn = false
        private set

    /** Nobody sees the path before its move: the tap was on Plan, and no path was on the screen. The PC must know it, and it is as strict then as with auto (`Bridge.strict`). False for a tap in front of a path: he saw that one. */
    var unseen = false
        private set
    private var left = false // the word of that tap is not spent
    private var mark = 0L // [touches] at that tap

    fun flip() {
        on = !on
        keep(on)
    }

    /**
     * The worker takes [tap]; [at]: [touches] at the moment of the tap. [counts]: this session has the panel with the switch. Without it the owner could not switch it off, so it is as OFF.
     * A tap on Plan in front of a path ([Tap.Go.byPlan]) is the word for that path: nothing is left for another one.
     */
    fun taken(tap: Tap, at: Long, counts: Boolean) {
        left = counts && on && tap == Tap.Plan
        unseen = left
        turn = left || (counts && on && tap is Tap.Go && tap.byPlan)
        mark = at
    }

    /** A path has come. True: it is the one move of the tap on Plan. [why]: why it needs Go all the same. */
    fun plays(why: WhyGo?): Boolean {
        turn = left && why == null && !touched()
        unseen = turn
        left = false
        return turn
    }

    /** A real finger has touched the game since the tap on Plan. */
    fun touched() = turn && touches() != mark

    /** The finger was down and is up again: that tap is done. */
    fun done() {
        turn = false
        unseen = false
    }
}
