package dev.autospinner.client.session

import android.os.SystemClock
import dev.autospinner.client.net.Cell
import dev.autospinner.client.net.Device
import dev.autospinner.client.net.Frame
import dev.autospinner.client.net.Plan
import dev.autospinner.client.net.TouchEvent

/** The one clock of the app: milliseconds since the start of the phone, with the time asleep. The root helper must use the same one (`SystemClock.elapsedRealtime`). */
interface Clock {
    fun now(): Long
    fun sleep(ms: Long)
}

object PhoneClock : Clock {
    override fun now() = SystemClock.elapsedRealtime()
    override fun sleep(ms: Long) = SystemClock.sleep(ms)
}

/** The capture (a later order: the root helper). Both functions block. An exception means: no picture. */
interface FrameSource {
    /**
     * A NEW picture, taken during this call. [Frame.takenMs] is the time stamp of the picture itself on [Clock]. For a program that makes the picture (`screencap`): the time directly
     * before its start. For a buffer of a queue: the stamp of the buffer; empty the queue first. [Turns] refuses a stamp from outside this call.
     *
     * [Frame.format] names the command that made THIS picture. The service cannot check it: a picture of the 2x2 average with the name RECORDER got a GO on boards that the tools refuse
     * (bridge/PROTOCOL.md, "The label is a claim"). So the helper captures with the scaling of the recorder and nothing else, and it alone sets the format. Not known: null, and nothing is sent.
     */
    fun capture(): Frame

    /** The state of the phone now, without a picture. */
    fun device(): Device
}

/** The finger (a later order: the root helper). */
interface TouchPlayer {
    /**
     * Plays the finished list one time and blocks until the UP. No DOWN after [downBeforeMs] (on [Clock]): then the answer is [Played.NotSent].
     * A list that has started always runs to its UP. An exception counts as [Played.Uncertain].
     */
    fun play(events: List<TouchEvent>, downBeforeMs: Long): Played
}

sealed class Played {
    /** Only when NO event was injected. */
    class NotSent(val why: String) : Played()

    /** The whole list was injected; the measured times of the DOWN and the UP on [Clock]. */
    class Sent(val downMs: Long, val upMs: Long) : Played()

    /** Everything else. */
    class Uncertain(val why: String) : Played()
}

/** The overlay (a later order). */
fun interface Screen {
    /**
     * Called on the worker thread for each change. It must return only when the display shows [view]: a capture or the touch can follow at once.
     * Without [View.path] and without [View.panel] nothing of the app may be above the enemy, the team or the board. Without [View.panel] there is no panel of the rules: a view of
     * another phase than [Phase.RULES] never has one. The pane "Board" is the same: it is there exactly while [View.pane] is set, in [Phase.BOARD] only (work order 162).
     */
    fun show(view: View)
}

/** The last six are the pane "Board" (work order 162): the key that opens it, a cell, a rune type, the box "Don't touch", the key Remove, and its key Use. NO_GO: the switch in the head of the panel of the rules (work order 172). */
enum class Button { START, PLAN, GO, REPLAN, AUTO, WAVE, ENEMY, YES, NO, STOP, END, FOLD, UNFOLD, RULES, NO_GO, MARK, USE, CLEAR, BACK, BOARD, CELL, TYPE, HOLD, REMOVE, USE_RUNES }

/** What the user taps. A tap that belongs to a plan names it, so a late tap never counts for a newer plan. The taps of the pane "Board" are in `Board.kt` ([BoardTap]). */
sealed class Tap(val button: Button) {
    class Start(val settings: dev.autospinner.client.net.Settings) : Tap(Button.START)

    /** A path for the board of now. With the switch "no Go" on it is also the word for ONE move ([NoGo]): that path is played at once. */
    object Plan : Tap(Button.PLAN)

    /**
     * Plays the path [plan] that is on the screen. [byPlan]: the tap was on the key Plan, which does the same while the switch "no Go" is on (work order 172). It counts only when that path needs no look of the user
     * ([GoNow.plays]).
     */
    class Go(val plan: String, val byPlan: Boolean = false) : Tap(Button.GO)
    class Replan(val plan: String) : Tap(Button.REPLAN)

    /**
     * Starts auto for this wave. In [Phase.UNSURE], or when the mode of the service is not known, it asks "Still wave N?" first, and [Yes] starts it. It carries nothing: this tap is the word of the user
     * for the wave, never for the enemy. What he read about the enemy he says with [Enemy].
     */
    object Auto : Tap(Button.AUTO)

    /** Asks for a wave step; [Yes] does it. Only a real tap of the user on the question may send [Yes]. A step that names an icon (`iconRead`) is dropped: [Enemy] is the one way to say "no rule". */
    class Wave(val step: dev.autospinner.client.net.WaveStep) : Tap(Button.WAVE)

    /**
     * "Enemy read": the user looked at the enemy, and he can answer the question of the service. It counts only while [View.read] has an answer, and it only asks: [Yes] says it to the service, for this
     * wave. It carries nothing: [Turns] itself has the words of the service, so the screen cannot send another icon or another rule.
     */
    object Enemy : Tap(Button.ENEMY)
    object Yes : Tap(Button.YES)
    object No : Tap(Button.NO)

    /**
     * Back to rest. A move that has started runs to its UP and is judged. It also takes the "no rule" of the user away: after a Stop he can play by hand, and the app does not see that.
     * At rest ([Phase.IDLE]) it counts only while the app has such a word ([View.word]), and it does only that: the word is gone. No picture, no call to the PC, nothing for the helper.
     */
    object Stop : Tap(Button.STOP)

    /**
     * Folds the bar to its handle (work order 150), so that the user can reach the keys of the game below the bar. It counts only while the app rests ([Phase.OFF], [Phase.IDLE], [Phase.UNSURE],
     * [Phase.CHANGED]): never in a busy phase, so auto and a move are never folded (Stop first), and never with a path or a question on the screen. From the moment the worker takes it, no tap counts
     * but [Unfold] and [End]: no plan, no picture, no call to the PC and nothing for the helper can start. It is a Stop too: the "no rule" of the user is gone, because he does something in the game
     * that the app does not see.
     * One case more (work order 172): between a tap on Plan and its move without Go ([GoNow.turn]) this tap is a [Stop], so nothing is played. The bar does not fold then: the next tap folds it.
     */
    object Fold : Tap(Button.FOLD)

    /** The tap on the handle. It counts only while the bar is folded. The bar comes back with the view that it had, and nothing starts. */
    object Unfold : Tap(Button.UNFOLD)

    /**
     * The key Strategy: opens the panel of the rules (work order 153). It counts at rest and only in a session whose service gave its list of options ([View.listed]). It sends no rule, and
     * it never starts a plan or a move:
     * - [Phase.IDLE], [Phase.READY]: the panel with the rules of this wave. After a lost answer it first asks the service which rules count. While a Use has no answer ([View.unanswered]) this tap is the one way on.
     * - [Phase.OVER], [Phase.CHANGED] (work order 157): the panel for the NEXT wave ([View.ahead]), without a mark: each wave starts with no rule. Nothing is sent before [Use].
     * - [Phase.UNSURE] (work order 157): nobody knows the wave, so the tap only asks "Still wave N?", as [Plan] and [Auto] do there. [Yes] makes that step and opens the panel.
     */
    object Rules : Tap(Button.RULES)

    /** The switch "no Go" in the head of the panel (work order 172; [NoGo]). It changes at once and is stored. It is no rule of a wave: nothing goes to the PC, Use is not necessary, and Back keeps it. */
    object NoGo : Tap(Button.NO_GO)

    /** A tap on one value of the panel: the row [id] and the [value], as the list of the service has them. It changes only the marks of the panel ([View.panel]); nothing is sent. */
    class Mark(val id: String, val value: String) : Tap(Button.MARK)

    /** A tap on the key for less or for more of a row with a number (work order 173): the row [id] shows [number] now, and it has a mark. It names the number and not the step, so a tap that comes late changes nothing. As [Mark]: nothing is sent. */
    class Count(val id: String, val number: Int) : Tap(Button.MARK)

    /**
     * Sends the marked set as the rules of this wave: the one way to `session/rules` with rules. [flags] is the set that the bar showed with the key; a tap for another set than the marks
     * of now is dropped. It starts nothing: no plan, no auto, no picture.
     * In a panel for the next wave ([View.ahead]) it is also the word of the user "the next wave": the step `next` (preview) goes first, and the set follows it.
     */
    class Use(val flags: Map<String, String>) : Tap(Button.USE)

    /** Takes every mark of the panel (or of the pane "Board") away. Nothing is sent: the plain wave counts only after [Use]. */
    object Clear : Tap(Button.CLEAR)

    /** Leaves the panel (or the pane "Board"). Nothing was sent, and the rules are those of before; a path that waited for Go is back. */
    object Back : Tap(Button.BACK)

    /** Ends the session and [Turns.run]. */
    object End : Tap(Button.END)
}

/**
 * The label of the key that opens the panel of the rules (work order 157: the owner calls the rules of a wave his "spin strategy"; before, the key said "Rules"). One name for the key and for each
 * text of the app that names it.
 */
const val STRATEGY = "Strategy"

/** Issue #138: the bar while a Use has no answer ([View.unanswered]): what happened, and the one way on. */
const val NO_ANSWER = "The PC did not answer to Use. Tap $STRATEGY, then Use."

/**
 * Where the refusal `enemy_rule` leads on (issue #187). The service says it (`refused.icon` of bridge/PROTOCOL.md, "The enemy icon"), and the app guesses nothing: an answer without that field is [WORDS].
 */
enum class IconWay {
    /** The bar has the words of the service, and nothing in their place. */
    WORDS,

    /** A rule of rune types opens the icon, and the panel of the rules takes a tap on each type that is missing: mark it there. */
    MARK,

    /** The PC always stops for this kind of icon, whatever the rules are. The words of the service stand alone: the key "Enemy read" does not open it either. */
    STOP,
}

/** The code of the first view of a session whose service has a list of rules that this app cannot show (issue #134): there is no key [STRATEGY]. Its brown bar is not about the game. */
const val NO_LIST = "list_unshown"

/** The label of the key that says this answer about the enemy ([View.read]). The question has the same words. */
val dev.autospinner.client.net.WaveStep.word: String get() = if (flags != null) "Use rule" else "No rule"

private val BUSY = setOf(Button.STOP, Button.END)

/**
 * [buttons]: the taps that count in this phase. [Turns] drops every other tap. One tap more counts by the view and not by the phase alone: Stop in [IDLE] while the user has a "no rule" ([View.takes]).
 * While the bar is folded ([View.folded]) this list does not count: only [Button.UNFOLD] and [Button.END] do. [Button.FOLD] is in the list of the four phases in which the app rests without a path
 * and without a question. [Button.BOARD] is in no list: it counts by the view too, in [IDLE], [READY] and [RULES] while the app has a reading of this wave.
 */
enum class Phase(val buttons: Set<Button>) {
    /** No session. */
    OFF(setOf(Button.START, Button.FOLD, Button.END)),
    STARTING(BUSY),

    /** A session, no plan. Stop is not in this list: it counts here only while [View.word] is set (review 137, M1). Rules counts only with a list of the service ([View.listed]). */
    IDLE(setOf(Button.START, Button.PLAN, Button.AUTO, Button.WAVE, Button.ENEMY, Button.FOLD, Button.RULES, Button.END)),

    /**
     * After a move whose result is not known: nobody can say if the wave has changed. Closed as [CHANGED], but the user can also say that it is still this wave: Plan, Auto and Strategy only
     * ask "Still wave N?" here. The user must look at the game.
     */
    UNSURE(setOf(Button.START, Button.PLAN, Button.AUTO, Button.WAVE, Button.FOLD, Button.RULES, Button.END)),

    /** As [IDLE], but the wave has changed: only the step to the next wave opens the way, with the key Next wave or with Use in the panel for that wave (Strategy). */
    CHANGED(setOf(Button.START, Button.WAVE, Button.FOLD, Button.RULES, Button.END)),

    /**
     * The battle is over (work order 157): the service saw a screen without a battle after the last move (VICTORY, a black screen, the result and the reward screens). No key that plans or plays
     * counts: no Plan, no Go, no Re-plan, no Auto, no Enemy read. No rule of that battle counts any more. The way on is the step to the next wave, as in [CHANGED]: the next board is a new battle.
     */
    OVER(setOf(Button.START, Button.WAVE, Button.FOLD, Button.RULES, Button.END)),
    PLANNING(BUSY),

    /** Preview: the path is on the screen and waits for Go. Rules as in [IDLE]. */
    READY(setOf(Button.GO, Button.REPLAN, Button.AUTO, Button.WAVE, Button.ENEMY, Button.STOP, Button.RULES, Button.END)),

    /** Ticket, live picture, confirm. */
    CHECKING(BUSY),

    /** The finger is down: hands off. */
    MOVING(BUSY),

    /** After the UP, until the service has judged the board. */
    WATCHING(BUSY),

    /** The question before a step to the next wave, "Still wave N?" when nobody knows it, and the question about the enemy. */
    ASKING(setOf(Button.YES, Button.NO, Button.STOP, Button.END)),
    STEPPING(BUSY),

    /**
     * The panel of the rules is on the screen, above the team and the board (work order 153). The worker waits for a tap and does nothing: this phase has no way to a picture, to a plan,
     * to a ticket or to the finger, and no call to the PC. It is never the phase before [MOVING]. No Stop, no Fold, no Auto: Back first.
     */
    RULES(setOf(Button.MARK, Button.USE, Button.CLEAR, Button.BACK, Button.NO_GO, Button.END)),

    /** `session/rules` is under way (after Use, or to ask which rules count after a lost answer). The panel is off the screen. A Stop does not cut the call: nobody would know if it was done. */
    SENDING(BUSY),

    /**
     * The pane "Board" is on the screen, above the team and the board, WITHOUT a veil over the board (work order 162). As in [RULES] the worker waits for a tap and does nothing: this phase has no
     * way to a picture, to a ticket or to the finger, and no call to the PC. [BoardTap.Use] leaves it for [PLANNING], with a plan on the picture that the PC has; it is never the phase before
     * [MOVING]. No Stop, no Fold, no Auto, no Plan: Back first.
     */
    BOARD(setOf(Button.CELL, Button.TYPE, Button.HOLD, Button.REMOVE, Button.USE_RUNES, Button.CLEAR, Button.BACK, Button.END)),
    CLOSED(emptySet()),
}

/**
 * What the overlay shows. [look]: the user must look at the game before the next tap. [cells]: the cells that a refusal names. [read]: the one answer about the enemy of this wave that the app can give to
 * the service: in [Phase.IDLE] and [Phase.READY] the key "Enemy read" asks for it, and in [Phase.ASKING] it is what [Tap.Yes] says. Null: the service asks nothing, or no answer of the app fits.
 * [dropped]: with this view the "no rule" of the user does not count any more, because the enemy may be another one or in another phase. The app does not say it again; the service asks again.
 * [code]: the code of a refusal or of a fault, and also the code of the stop of auto after a move (`auto.code`), when the service named one.
 * [said]: the short text of the service for this view (`refused.phone`, `auto.phone`, `again.phone`), as the answer had it. The bar shows it; the table of the app is only for a code without it.
 * [word]: the app has a "no rule" of the user that still counts. In [Phase.IDLE] the key Stop is alive then, and one tap on it takes the word away.
 * [folded]: the bar is folded to its handle (work order 150). Everything else of the view is what the bar had when it was folded and what it shows again after [Tap.Unfold]; the overlay draws
 * only the handle, and nothing above the board.
 *
 * The rules of a wave (work order 153). [listed]: the service of this session gave its list of options, so the bar has the key Strategy. [rules]: which rules count, in the words of the LAST
 * answer of the service that said it; null without a list. [unknown]: an answer of `session/rules` was lost, so nobody on the phone knows which rules count; [rules] is then what counted
 * before, and the bar does not show it. [panel]: the marks of the panel, in [Phase.RULES] only. They are no rules: the bar never shows them as rules.
 * [unanswered] (issue #138, a service that numbers the Uses): a Use got no answer, and no later one was taken. That Use can still come there and change the rules, also after the app has read [rules] again. No plan and no
 * auto starts: the way on is the key Strategy, then Use.
 *
 * Work order 157. [ahead]: this panel is for the NEXT wave (it was opened in [Phase.OVER] or [Phase.CHANGED]): Use makes the step to it. [news]: one line about the strategy with which a wave
 * begins (what was cleared, and which key sets a new one), one time, at the first rest of that wave; in a panel for the next wave: what is cleared. In [Phase.OVER] [rules] is null: no rule of the
 * battle that ended counts.
 *
 * The board (work order 162). [board]: the service of this session takes the runes of the owner, so the bar has the key Board; null: it does not, and there is no key.
 * [used]: this path is the answer to a tap on Use of the pane, or on Yes ("Still wave 2? Yes makes a plan"). Use, Yes and Go have the same place on the bar, so Go waits longer there (review 162, L6,
 * and round 2, R2-L1: `Presenter.AFTER_USE_MS`).
 *
 * [clears] (work order 172): what the path of this view clears, or the path that is on its way or was played last ([Outcome]): the line at the top of the screen, the one thing of the app that is also there
 * while the finger moves. Null: no line. It is never on a folded bar: a fold ends it.
 *
 * [go] (work order 172): the switch "no Go", if a tap on Plan is on its way to its move, and why a path needs Go all the same.
 * [icon]: where the refusal `enemy_rule` leads on ([IconWay]). It says something only beside that [code].
 */
class View(
    val phase: Phase, val text: String, val code: String?, val cells: List<Cell>, val look: Boolean, val wave: Int, val auto: Boolean, val plan: Plan?,
    val read: dev.autospinner.client.net.WaveStep? = null, val dropped: Boolean = false, val said: String? = null, val word: Boolean = false, val folded: Boolean = false,
    val listed: Boolean = false, val rules: dev.autospinner.client.net.Rules? = null, val unknown: Boolean = false, val panel: dev.autospinner.client.net.Draft? = null,
    val ahead: Boolean = false, val news: String? = null,
    val board: BoardNow? = null, val used: Boolean = false, val clears: dev.autospinner.client.net.Clears? = null, val go: GoNow = GoNow(), val icon: IconWay = IconWay.WORDS,
    val unanswered: Boolean = false,
) {
    /**
     * True when [Turns] takes a tap on [button] while this view is on the screen (a tap that names a plan, an answer or a value of the panel has its own checks more). The bar asks this
     * for each key. Folded: only the handle and the end of the overlay. Rules: only with a list of the service. Board: at rest with a known wave or from the panel of the rules, and only with a
     * reading of this wave. Fold: also between a tap on Plan and its move without Go ([Tap.Fold]).
     */
    fun takes(button: Button) = when {
        folded -> button == Button.UNFOLD || button == Button.END
        button == Button.RULES -> listed && button in phase.buttons
        button == Button.BOARD -> board?.reading != null && (phase == Phase.IDLE || phase == Phase.READY || phase == Phase.RULES)
        else -> button in phase.buttons || (button == Button.STOP && phase == Phase.IDLE && word) || (button == Button.FOLD && go.turn)
    }

    /** The path to draw, in [Phase.READY] only. */
    val path: List<Cell>? get() = if (phase == Phase.READY) plan?.path else null

    /** The pane "Board", in [Phase.BOARD] only. Its marks are no word of the owner before Use: the bar and the path never show them. */
    val pane: BoardDraft? get() = board?.draft

    /** This view one more time, after a tap that starts nothing (Fold, Unfold, a Stop at rest): the same phase, code and cells, with what that tap changed. [text] null: the same text. Without [clears]: a Fold and a Stop end that line. */
    fun again(dropped: Boolean, word: Boolean, folded: Boolean, text: String? = null) = View(phase, text ?: this.text, code, cells, look, wave, auto, plan, read, dropped, said, word, folded, listed, rules, unknown, panel, ahead, news, board, used, go = go, icon = icon, unanswered = unanswered)

    /** True when this view names a reason: a refusal, a stop of auto, a fault, or "look at the game". A Stop at rest keeps such a view on the bar (work order 150, point 6). */
    val reasoned: Boolean get() = code != null || said != null || look
}
