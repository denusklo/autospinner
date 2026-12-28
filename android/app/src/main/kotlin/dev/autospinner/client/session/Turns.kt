package dev.autospinner.client.session

import dev.autospinner.client.net.Again
import dev.autospinner.client.net.Answers
import dev.autospinner.client.net.Auto
import dev.autospinner.client.net.Bridge
import dev.autospinner.client.net.Device
import dev.autospinner.client.net.Draft
import dev.autospinner.client.net.Enemy
import dev.autospinner.client.net.Fault
import dev.autospinner.client.net.Frame
import dev.autospinner.client.net.Go
import dev.autospinner.client.net.Judged
import dev.autospinner.client.net.Need
import dev.autospinner.client.net.Options
import dev.autospinner.client.net.Plan
import dev.autospinner.client.net.Reading
import dev.autospinner.client.net.Ruled
import dev.autospinner.client.net.Rules
import dev.autospinner.client.net.SetCell
import dev.autospinner.client.net.Settings
import dev.autospinner.client.net.WaveStep
import java.util.concurrent.locks.ReentrantLock
import kotlin.concurrent.withLock

/**
 * The state machine of the two modes. [run] is the only thread that captures, calls the service and touches; [tap] comes from any thread.
 *
 * The rules that keep a finger off the screen:
 * - There is one call of [TouchPlayer.play], in [move]. It needs a `go: true` that names this plan, its path and its events, in the answer to this confirm with this picture.
 * - The time runs on the clock of the phone from the request of the ticket, which is before the capture. Above the limit there is no DOWN.
 * - A plan is taken out before its first use. After a DOWN nothing is sent again.
 * - From the DOWN until the service has said `same` or `changed`, the wave is not known ([unsure]). The step `same` is only ever the word of the user: his tap on Plan, on Auto or on Use of the pane "Board" while the wave is known, else his Yes to "Still wave N?". There is one call of [Bridge.wave], in [step].
 * - What the service does not know about the enemy ([Enemy]) is only ever the word of the user too: "Enemy read", then the key with the answer. That step starts nothing, and no other tap makes a word:
 *   [Tap.Auto] and [Tap.Plan] carry nothing, and [Tap.Wave] cannot say "no rule".
 * - "No rule" ([icon]) is the word about ONE enemy in ONE phase (each HP bar is a phase). The app drops it at each sign that the enemy may be another one or in another phase ([doubt]): each result that
 *   is not "sure touch, settled, the same wave, the same HP bars, no stop" (a stop whose CODE is in [AFTER] says nothing about the enemy; the list is empty today), each refusal and fault that is not in
 *   [KEPT], each stop of auto in a plan or a wave step, each UNSURE and CHANGED, the step to the next wave, a new session, and each Stop of the user (he can have played by hand after it). After that no
 *   step says the word again, and the service asks again. The service of today forgets the word at each wave step (`core.wave`), so the step of Auto or Plan must say again a word that still counts.
 *   No text of the service decides here: only its codes.
 * - Stop at rest (review 137, M1): in IDLE the tap counts only while the app has such a word. It takes the word away and shows that, and it does nothing else: no picture, no call, no touch.
 *   A view that names a reason (a refusal, a stop of auto, a fault, "look at the game") stays on the bar, with the words that the word is gone in front of it (work order 150, [again]).
 * - The fold (work order 150): [Tap.Fold] counts only while the app rests without a path and without a question, and the worker itself sets [folded] at the moment it takes the tap, at the top
 *   of its loop: nothing of a turn is under way then. From there until the worker has shown the view of [Tap.Unfold], [tap] refuses every tap but Unfold and End. So no plan, no picture, no call to
 *   the PC and nothing for the helper can start while only the handle is on the screen, and auto and a move are never folded. A fold is a Stop too: the word about the enemy is gone ([doubt]).
 *   Unfold shows the view that the bar had, and starts nothing.
 * - Auto: when the service refuses a live picture and asks for another one of the same screen (`again` beside `refused`), the app takes a new ticket and a new picture, inside the number of tries that the
 *   service names ([more]). The touch needs the GO for the newest picture, as each touch. The move of a tap on Plan that nobody looks at ([NoGo.unseen]) does the same; after its last picture the path waits for Go.
 * - The rules of a wave (work order 153; DESIGN-OPTIONS sections 4 and 5). The service owns the list of what can be chosen ([options], asked at each session start and kept only here) and
 *   the rules themselves. [Tap.Rules] opens the panel ([Phase.RULES]) only at rest with a known wave. In that phase the worker waits for a tap and does nothing else: no picture, no
 *   plan, no ticket, no touch, no call. The marks of the panel ([draft]) are no rules. There is one call of [Bridge.rules], in [ruled]; it carries rules only after [Tap.Use], and the open
 *   plan is dropped BEFORE it. Use starts nothing: the next view is a rest, and Plan or Auto needs its own tap. An accepted set takes the word about the enemy away ([doubt]): that word
 *   was "no rule beside THESE rules". The bar shows only what the last answer of the service said ([rules]).
 * - A lost answer of that call ([known]): nobody on the phone knows which rules count. The set is NOT sent again. Rules, Plan and Auto then first ask the service (the same call without
 *   rules, which changes nothing), and Plan and Auto stop there: the user sees the rules of the service before a path or auto follows (the stricter reading of section 4.6).
 *   A service that numbers the Uses (`use_count`, issue #138): the read is for his eye only ([unanswered]). The lost Use can still come there after it. Only his own next Use, which the service has taken, says which rules
 *   count: it has a higher number, so the service refuses the late one. Until then no plan and no auto starts, whatever he taps, and the app never sends a set by itself: that would be his word about rules that he has
 *   perhaps to check. Only a new session ends it too. The step to the next wave does not: a rule of the lost Use that stays (2消, 轉化) can count there, and Yes was his word about the wave, not about that rule.
 * - The refusal `wave_step` of that call does NOT say that the wave changed (PROTOCOL-NOTES-154, point 4): the service sends it for each state that needs a wave step, also after an
 *   ended HP bar of the same wave, and only its text says which. The app reads no text. So after it nobody on the phone knows the wave ([unsure]): Plan and Auto ask "Still wave N?",
 *   and Next wave is open. CHANGED would leave only Next wave, which is a wrong word after an ended HP bar.
 * - The end of a battle (work order 157): the service saw a screen without a battle after the last move (`battle_over` of a result), or it refuses a plan with that code. Then the phase is
 *   [Phase.OVER], in which no tap plans or plays ([over], [battleEnds]). No rule of that battle counts any more. The way on is the step to the next wave: a new battle, which starts with no
 *   rule, and the first view of it says one time what was cleared ([begins]).
 * - The way to the strategy (work order 157): [Tap.Rules] counts in each phase of a session at rest. While the way on is the next wave ([ahead]) the panel is for that wave, and Use is the word
 *   of the user for the step to it: the step goes first, then the set. In [Phase.UNSURE] the tap only asks "Still wave N?", as Plan and Auto do. It never starts a plan or a move.
 * - The pane "Board" (work order 162; PROTOCOL-NOTES-BOARD). The owner says what a rune is, for ONE plan on ONE picture. What the app keeps for it is in [BoardMemory]. [BoardTap.Open] opens the
 *   pane ([Phase.BOARD]) only at rest with a known wave and a reading of it. In that phase the worker waits for a tap and does nothing else, as in RULES. [BoardTap.Use] is the one sender ([runes]):
 *   one `plan` on the picture that the PC has, with the WHOLE set, in preview only; Re-plan says the set of the plan on the screen again. A plan whose answer counts another set than the one that was
 *   sent is no plan ([checked]), and neither is one whose path comes on a rune that the owner set to "Don't touch". A lost answer: nothing is sent again. No plan with set cells is a plan of auto.
 * - The switch Enemy read (work order 159; [asksIcon]) goes with the session start and does not change in a session. OFF: the service asks nothing about the enemy icon, so [enemy] is only ever its
 *   question for the read of the arena, no step says "no rule", and the app does not judge the icon of a plan either ([named]). Nothing else here looks at the switch: each other stop is as with ON.
 * - "Another enemy?" (work order 162; review 159, M1): with OFF the service refuses the first plan of auto that shows another enemy while nobody tapped Next wave (`another_enemy`). That question
 *   ([strange]) is answered by the next tap on Auto, and by no other tap: only its step names the rules of the wave again ([step]), which says "they are for this enemy". When the answer of the
 *   service with the question is lost, the app does not know it: then the step names nothing, and the service asks again.
 * - The line at the top of the screen (work order 172; [Outcome]): each view has what the path clears ([View.clears]), from the path on, while the finger moves and after it. Nothing here decides from it.
 * - The switch "no Go" (work order 172; [NoGo]). NOTHING PLAYS WITHOUT A TAP ON PLAN, AND ONE TAP IS ONE MOVE AT MOST. With the switch on, [turns] plays the first path after a tap on Plan at once, through the same
 *   [move] as a Go: ticket, live picture, GO, limits, Stop. The next path comes by itself, as after a Go, and waits. Yes, Use, Re-plan and Next wave are no tap on Plan: their path waits too. So does a path that
 *   needs the eye of the user ([needsGo]): the bar says why, and only Go plays it. A touch of the game, a Stop or a Fold between the tap and the move: nothing is played.
 * - Every [Fault] and everything that is thrown ends in [rest]: no plan, auto off, a text.
 */
class Turns(private val bridge: Bridge, private val frames: FrameSource, private val player: TouchPlayer, private val clock: Clock, private val noGo: NoGo = NoGo(false, {}, { 0L }), private val screen: Screen) {
    // shared with tap()
    private val lock = ReentrantLock()
    private val tapped = lock.newCondition()
    private var phase = Phase.OFF
    private var open: String? = null // the ID of the plan on the screen
    private var asks = false // the app has an answer to the question of the service about the enemy: "Enemy read" counts
    private var keeps = false // the view on the screen is IDLE, and the app has a "no rule" of the user that counts: Stop counts there, to take it away
    private var folded = false // only the handle of the bar is on the screen: no tap counts but Unfold and End. The worker sets it in [next] and takes it back in [again]
    private var lists = false // the session has the list of the service: Rules counts
    private var marks: Draft? = null // the marks of the panel on the screen ([Phase.RULES] only): a Mark counts for a value that they take, a Use for their set
    private var reads = false // the view on the screen takes the key Board ([View.takes]): the app has a reading of this wave
    private var pane: BoardDraft? = null // the pane "Board" on the screen ([Phase.BOARD] only): its taps count for what it shows
    private var now = GoNow() // the switch "no Go" in the view on the screen: a tap on Plan in front of a path counts for what it says, and a Fold is a Stop in its [GoNow.turn]
    private var pending: Tap? = null
    private var touches = 0L // the touches of the game that the app had seen at the tap in [pending] ([NoGo.touches])
    private var stop = false
    private var end = false

    // the worker thread only
    private var session = false
    private var wave = 0
    private var limitMs = 0L
    private var serviceMode: String? = null // null: not known
    private var auto = false
    private var changed = false // the service said: another wave
    private var unsure = false // a move was played, and nobody said if it is still this wave
    private var over = false // the battle is over: only the step to the next wave opens the way, and no rule counts until its answer
    private var cleared: String? = null // the line of the rules that ended with that battle, until the next wave begins
    private var news: String? = null // the line about the strategy with which the wave of now begins: for the next view in IDLE, one time
    private var icon: String? = null // "no rule": the label of the enemy icon for which the user said it, while it counts. It is what the service has (`s.icon`) after each wave step of the app
    private var stale = false // the app dropped the word, and the service can still have it: the service forgets it at the next wave step, and no plan on a new picture is asked before that step
    private var gone = false // the word was dropped, and no view at rest has said it yet
    private var doubtful = false // a live picture of this plan was refused with a code that doubts the enemy, and the service asked for one more ([more]). Only a GO for a later picture takes this doubt away
    private var flags = emptyMap<String, String>() // the rules of this wave, as the service has them
    private var options: Options? = null // the list of the service for this session; null: the service has none, and the app has no key Strategy
    private var renew = false // the service said that its list is another one now (`options_changed`): the next tap on Rules asks for it first
    private var rules: Rules? = null // which rules count, in the words of the last answer of the service that said it
    private var known = true // false: an answer of `session/rules` with rules was lost, so the service has the old rules or the new ones
    private var unanswered = false // issue #138: a Use got no answer, and the service has taken no later one. Nobody said yes to the rules that count now, so [known] is not enough: no plan and no auto, also in the next wave. Only with `use_count`
    private var draft: Draft? = null // the marks of the panel, in RULES only
    private var uses = 0 // the taps on Use in this session (issue #138): the number of a Use, sent as `use` beside `wave` when the service has `use_count`. A number is never used two times, also when its set was not sent
    private var numbers = emptyMap<String, Int>() // the numbers that the rows of the panel showed last (work order 173): the next panel begins with them. They are no rules, and no answer changes them
    private val board = BoardMemory() // the reading of the board of this wave, and the runes that the owner set on it
    private var shut: String? = null // the plan whose confirm was refused in the move of a tap on Plan, or the path of Re-plan in its place ([WhyGo.REFUSED])
    private val outcome = Outcome() // the line at the top of the screen: what the path clears (work order 172)
    private var enemy: Enemy? = null // the open question of the service about the enemy of this wave
    private var textRead = false // the arena: the service has the read of this enemy, or perhaps has it. It then takes each icon, so [named] looks at it
    private var strange = false // the service asked "another enemy?", and the bar has said it: the next tap on Auto is the answer "the same enemy"
    private var asksIcon = true // the switch Enemy read of this session. False (OFF): the icon of the enemy is never a reason to stop or to ask, here as at the service
    private var seenAt = 0L // [touches] of the tap that the worker does
    private var plan: Plan? = null
    private var refused = emptyList<String>() // the plans that the user refused on this board
    private var question: Question? = null
    private var owed: Report? = null
    private var seen: View? = null // the view on the screen

    /** What the service must still hear about a plan that got a GO, or perhaps got one. */
    private class Report(val plan: String, val touch: String, val downToUpMs: Long? = null)

    /**
     * A wave step that waits for Yes. [turns]: the user tapped Plan or Auto, and the turns follow the step; [step] is then made anew when it is sent. [read]: the question is about the enemy, and this
     * is what the step has said. [panel]: the user tapped Strategy, and the panel follows the step. [set]: the user tapped Use in the panel for the next wave, and this set follows the step.
     * [first]: the plan that the turns begin with (work order 162).
     */
    private class Question(
        val step: WaveStep, val mode: String, val turns: Boolean, val read: String? = null, val panel: Boolean = false, val set: Map<String, String>? = null,
        val first: Next = Next(null), val use: Int? = null,
    )

    /** Go on with a plan: on the frame that the service has, or (null) on a new one. [cells]: the runes that the owner set on that frame, after Use only; null: this plan is not the one of a Use. [yes]: the user said Yes to "Still wave N? Yes makes a plan". */
    private class Next(val frame: String?, val cells: List<SetCell>? = null, val yes: Boolean = false)

    /**
     * True when the tap counts. A tap that is not for this phase or not for this plan is dropped, never kept for later.
     * Folded (work order 150): only the tap on the handle and the end of the overlay count, whatever the phase is. A Fold counts in the four phases of rest; a tap that waits for the worker, a Stop
     * and an End win against it ([next], [show]). Between a tap on Plan and its move without Go a Fold is a Stop (work order 172).
     */
    fun tap(tap: Tap): Boolean = lock.withLock {
        // the two taps that count by more than the phase ([View.takes]): without a word Stop stays dead at rest, and without a reading of this wave so does Board
        val rests = (tap == Tap.Stop && phase == Phase.IDLE && keeps) || (tap == BoardTap.Open && reads)
        val cuts = tap == Tap.Fold && now.turn // work order 172: a Stop
        val wrong = if (folded) tap != Tap.Unfold && tap != Tap.End else (tap.button !in phase.buttons && !rests && !cuts) || (tap is Tap.Go && (tap.plan != open || (tap.byPlan && !now.plays))) || (tap is Tap.Replan && tap.plan != open) || (tap == Tap.Enemy && !asks) ||
            (tap is Tap.Wave && (((phase == Phase.CHANGED || phase == Phase.OVER) && !tap.step.next) || tap.step.iconRead != null)) || // "no rule" is said with Enemy read only
            (tap == Tap.Rules && !lists) || // no list of the service, no panel
            (tap is Tap.Mark && marks?.takes(tap.id, tap.value) != true) || // a value that the list does not have, or one that cannot go with a marked value
            (tap is Tap.Count && marks?.count(tap.id, tap.number) == null) || // a number that is not beside the one that the row shows
            (tap is Tap.Use && marks?.let { it.conflict == null && it.flags() == tap.flags } != true) || // the set that the bar showed, and none that the list itself forbids
            (tap is BoardTap && tap != BoardTap.Open && pane?.takes(tap) != true) // what the pane shows: a type for the selected cell, a Use for its set
        when {
            wrong -> return false
            tap == Tap.Stop || cuts -> stop = true
            tap == Tap.End -> end = true
            pending != null -> return false
            else -> {
                pending = tap
                touches = noGo.touches()
            }
        }
        tapped.signalAll()
        true
    }

    /** The loop of the worker thread. It returns after [Tap.End]. */
    fun run() {
        show(Phase.OFF, "Not connected")
        while (true) {
            try {
                val tap = next()
                if (tap == Tap.End) break
                noGo.taken(tap, seenAt, options != null)
                handle(tap)
            } catch (f: Fault) {
                weigh(f)
                if (f.code == ENDED) battleEnds()
                if (f.code == "wave_step") changed = true
                if (f.code in STEP_FIRST) unsure = true // review 153, L9: only a wave step opens the way, and the short text says "tap Plan, then Yes"
                if (f.code == "enemy_rule" || f.code == "read_defender") enemy = f.enemy
                if (f.code == ANOTHER) strange = true
                if (options != null && !over) f.rules?.let(::counts) ?: run { rules = rules?.takeIf { f.code != CHECK } ?: rules?.copy(open = true) } // the line of the refusal; `rules_check` without one says at least that they are to check
                if (f.kind == Fault.Kind.REJECTED && f.text.startsWith("session:")) session = false // the service has another session, or none
                rest(f.text, f, look = f.kind == Fault.Kind.LOST || (f.kind == Fault.Kind.REFUSED && f.again == "look"))
            } catch (e: Throwable) { // also an Error: a worker that dies in silence leaves a dead Stop
                if (e is InterruptedException) tap(Tap.End)
                doubt() // nobody knows what the app did
                rest("Fault in the app: ${e.javaClass.simpleName}", look = true)
            }
        }
        Thread.interrupted() // it would cut the last call
        if (session) {
            try {
                bridge.stop()
            } catch (_: Throwable) {
                // the service ends an old session by itself when a new one starts
            }
        }
        show(Phase.CLOSED, "Closed")
    }

    private fun next(): Tap = lock.withLock {
        while (!end && !stop && pending == null) tapped.await()
        val tap = if (end) Tap.End else if (stop) Tap.Stop else pending!!
        stop = false
        pending = null
        seenAt = touches
        // The worker is here, at the top of its loop, and takes the Fold: no call, no picture and no touch of a turn is under way. In the same step under the lock the fold begins, so
        // no other tap can come between the Fold and its view.
        if (tap == Tap.Fold) folded = true
        tap
    }

    private fun handle(tap: Tap) = when (tap) {
        is Tap.Start -> start(tap.settings)
        Tap.Plan -> if (!rulesKnown) learn() else if (!unsure && !stale && serviceMode == PREVIEW) begin() else thisWave(PREVIEW) // stale: the step makes the service forget the word that the app dropped
        Tap.Auto -> if (!rulesKnown) learn() else thisWave(AUTO) // the service starts auto only with a wave step
        Tap.Rules -> if (unsure && !ahead) which() else panel()
        is Tap.Count -> mark(draft!!.count(tap.id, tap.number) ?: draft!!)
        is Tap.Mark -> mark(draft!!.tap(tap.id, tap.value) ?: draft!!) // [tap] took it for these marks
        Tap.NoGo -> {
            noGo.flip()
            show(Phase.RULES, if (noGo.on) NO_GO_ON else NO_GO_OFF) // the same marks
        }
        Tap.Clear -> if (board.draft != null) sketch(board.draft!!.cleared()) else mark(draft!!.cleared())
        is Tap.Use -> use()
        BoardTap.Open -> {
            draft = null // from the panel of the rules: its marks go, as with Back, and nothing was sent
            sketch(board.open()) // an open plan stays as it is: Back gives it back
        }
        is BoardTap.Use -> runes()
        is BoardTap -> sketch(board.draft!!.after(tap)) // [tap] took it for this pane
        Tap.Back -> {
            draft = null
            board.close()
            if (plan != null) ready() else rest("Wave $wave") // nothing was sent: the plan that waited for Go is the plan of the rules that count
        }
        is Tap.Go -> move()?.let(::turns) ?: Unit
        is Tap.Replan -> replan()
        is Tap.Wave -> {
            question = Question(tap.step, PREVIEW, turns = false) // the auto mode is for one wave: such a step ends in preview
            show(Phase.ASKING, (if (over) "New battle: wave ${wave + 1}?" else if (tap.step.next) "Wave ${wave + 1}?" else "Still wave $wave?") + (tap.step.defender?.let { " Read: $it" } ?: ""))
        }
        Tap.Enemy -> {
            val step = reading()!! // [tap] takes this tap only when there is one
            question = Question(step, PREVIEW, turns = false, read = step.flags?.let { "its rule is ${offered(enemy!!.rule)}" } ?: "no rule") // it starts nothing: Plan or Auto needs its own tap
            show(Phase.ASKING, words(step), look = true)
        }
        Tap.Yes -> step(question!!)
        Tap.No -> if (plan != null) ready() else rest(if (unsure) "Look at the game: is it still wave $wave?" else "Wave $wave")
        Tap.Stop -> {
            outcome.end()
            doubt() // work order 137, decision 7: after Stop the user can play by hand, and the app does not see that
            // From IDLE (a Stop at rest, which counts only for this) there is nothing more to end: the word is gone, the view says so, and nothing is sent. Work order 150, point 6 (review 137,
            // N1): a view at rest that names a reason keeps it. Before, "Stopped" came in the place of the stop text of auto, and a brown bar became a normal one.
            if (seen?.let { it.phase == Phase.IDLE && it.reasoned } == true) again() else rest("Stopped")
        }
        Tap.Fold -> {
            // A view without a reason that has the word (it can be the answer itself, "Wave 1. Enemy read: no rule") would say the opposite of what the fold does to the word: the unfold
            // then shows the plain text of a rest. A view that names a reason keeps it.
            val plain = if (icon != null && seen?.reasoned == false) "Wave $wave" else null
            outcome.end()
            doubt() // a Stop too: the user goes to the keys of the game below the bar, and the app does not see what he does there
            again(text = plain) // [next] has set [folded]
        }
        Tap.Unfold -> again(unfold = true)
        Tap.End -> Unit
    }

    /**
     * The view that is on the screen, one more time (work order 150). For the three taps that start nothing and change no phase: Fold, Unfold, and a Stop at rest on a view that names a reason.
     * The phase, the text, the code, the cells and the colour stay ([text]: another text, for a view whose own text is about the word that the tap took away). What changes: the fold, and
     * the word about the enemy ([View.word], [View.dropped]). No picture, no call to the PC and nothing for the helper is on this way.
     */
    private fun again(unfold: Boolean = false, text: String? = null) {
        val view = lock.withLock {
            val old = seen!!
            if (unfold) folded = false
            // The bar says one time that "no rule" is gone. A folded bar cannot say it: then the view of the unfold does.
            val dropped = old.dropped || (gone && !folded && old.phase != Phase.OFF)
            if (dropped) gone = false
            keeps = old.phase == Phase.IDLE && icon != null
            pending = null
            stop = false // a second Stop beside the first one: the word is gone already ([doubt] in [handle]); folded, no Stop is taken
            old.again(dropped, icon != null, folded, text).also { seen = it; reads = it.takes(Button.BOARD) }
        }
        try {
            screen.show(view)
        } catch (_: Throwable) {
            // as each view at rest ([show]): nothing follows it
        }
    }

    // ---- the calls before a turn

    private fun start(settings: Settings) {
        session = false
        owed = null
        changed = false
        unsure = false
        over = false
        cleared = null
        news = null
        icon = null
        stale = false
        gone = false
        doubtful = false
        flags = settings.flags
        options = null
        renew = false
        rules = null
        known = true
        unanswered = false
        draft = null
        uses = 0
        board.begin(false)
        enemy = null
        textRead = false
        strange = false
        asksIcon = settings.enemyRead
        serviceMode = null
        plan = null
        show(Phase.STARTING, "Connecting")
        options = bridge.options(::halted) // before the session: an answer that is not one of the bridge ends the start, and no session is open then
        board.begin(bridge.board)
        val started = bridge.start(settings, ::halted)
        session = true
        started.rules?.let(::counts)
        wave = started.wave
        limitMs = minOf(started.captureAgeMs.toLong(), LIMIT_MS)
        serviceMode = PREVIEW
        news = begins(battle = false, had = null)
        val first = "Wave $wave" + if (asksIcon) "" else ". $READ_OFF" // the first line of the session says it in full, one time. After it the head of the bar has a short word (`Presenter`)
        if (bridge.unshown) unshown("$first. ") else rest(first)
    }

    /** The PC has a list of rules that this app cannot show: a session without the key Strategy, as with a service without a list. One brown line says why, one time. */
    private fun unshown(first: String = "") = rest(first + NO_KEY, Fault(Fault.Kind.PHONE, NO_LIST, NO_KEY), look = true)

    /** Plan in preview, when the wave and the mode of the service are known. [first]: the plan of a Use of the pane "Board"; else a plan on a new picture. */
    private fun begin(first: Next = Next(null)) {
        plan = null
        show(Phase.PLANNING, "Planning")
        if (owed != null) settle() // a `not_sent` that was lost: after a move that was played the wave is not known, and the way is over the question
        turns(first)
    }

    /**
     * Plan or Auto with the step `same`. The tap itself is the word of the user while the app knows the wave and the mode of the service. If not, it asks first, and only Yes goes on.
     * The tap says nothing about the enemy: [step] says again the word that the user gave with "Enemy read", only while it still counts. [first]: as in [begin].
     */
    private fun thisWave(mode: String, first: Next = Next(null)) {
        val asks = unsure || serviceMode == null
        val q = Question(WaveStep(next = false), mode, turns = true, first = Next(first.frame, first.cells, yes = asks))
        if (!asks) return step(q)
        question = q
        show(Phase.ASKING, "Still wave $wave? " + if (mode == AUTO) "Yes starts auto" else "Yes makes a plan", look = true)
    }

    /**
     * The one answer to the question of the service about the enemy that the app can give, or null. It is never looser than the tools of the PC.
     * - The arena: the read step of `status.py`, with the name `unlisted`. The service does not say which other names it knows.
     * - An icon that the PC cannot name: "no rule" (`icon_read`). Only for this one: for an icon that the PC can name, "no rule" would be a word against its own reading.
     * - An icon with a rule that the service offers: this rule, added to the rules of the wave. Not when the wave has another value for one of its options. And not when the wave has the rule already: then the
     *   icon is one of those for which the PC always stops (`defender.py`, KINDS_STOP), and the wave is for the hand.
     */
    private fun reading(): WaveStep? {
        val e = enemy ?: return null
        return when {
            e.label == null -> WaveStep(next = false, defender = UNLISTED)
            e.label == UNKNOWN -> WaveStep(next = false, iconRead = UNKNOWN)
            e.rule.any { (name, value) -> flags[name] != null && flags[name] != value } || flags.entries.containsAll(e.rule.entries) -> null
            else -> WaveStep(next = false, flags = flags + e.rule) // an older "no rule" is not said with it: the service asked, so [icon] is null here
        }
    }

    /** Where the refusal about the icon of [enemy] leads on (issue #187). The service says it ([Enemy.asks], [Enemy.stop]). Without its word the bar has the text of the refusal and nothing else. */
    private fun iconWay(): IconWay = when {
        enemy?.asks == STOPS -> IconWay.STOP
        enemy?.asks == UNCOVERED && enemy?.stop == false && markable(enemy!!.rule) -> IconWay.MARK
        else -> IconWay.WORDS
    }

    /**
     * True when the owner can say the [rule] of the icon with marks for rune types: the panel, as it opens now, takes a tap on each type that is missing. False when one of them is grey beside another mark, when the rule is
     * another one than a set of types (a number of combos), and when the row has a mark that is no type (`most` makes a wish of `Clear a colour`): nobody on the phone knows what a type more says there.
     */
    private fun markable(rule: Map<String, String>): Boolean {
        val list = options ?: return false
        val now = Draft.of(list, flags, numbers)
        var then = now
        for ((name, value) in rule) {
            if (flags[name] == value) continue // the wave has it
            val row = list.entry(name)?.takeIf { it.set } ?: return false
            val types = value.split(row.join)
            if ((types + flags[name]?.split(row.join).orEmpty()).any { it.singleOrNull()?.let { c -> c in Reading.TYPES } != true }) return false
            for (type in types) if (!then.marked(name, type)) then = then.tap(name, type) ?: return false
        }
        return then !== now && then.conflict == null
    }

    /**
     * The enemy may be another one, or the same one in another phase (each HP bar is a phase): "no rule" does not count any more. No step says it again, the next view at rest says that it is gone
     * ([View.dropped]), and the next plan comes only after a wave step, at which the service forgets it too. Then the service judges the icon again, as in a new wave, and asks.
     * A rule that the user took ("Use rule") stays: it is a rule of the wave at the service, one more demand, and the service compares it with its own reading of the icon at each plan. The read of the
     * arena stays at the service too (the tools ask for the next one by themselves: `wave_change.unread`), and [textRead] stays: it is the stricter side.
     */
    private fun doubt() {
        if (icon == null) return
        icon = null
        stale = true
        gone = true
    }

    /** A fault before a touch. Only a reason of [KEPT] says nothing about the enemy and the game; after a touch without a judgement ([unsure]) no reason does. */
    private fun weigh(f: Fault) {
        if (unsure || f.code !in KEPT) doubt()
    }

    /**
     * The question about the enemy. It has the label of the key for Yes ([word]) and the whole sentence that a tap on it says.
     * The rules of the wave in it ("beside ...") are the line of the service ([rules]), in its words; without a list of the service the names of the options, as before work order 153.
     * The rule of the icon is in the words of the list ([offered]).
     */
    private fun words(step: WaveStep) = "Look at the game. ${step.word}: I read the enemy text, " + when {
        step.defender != null -> "it has no rule for this wave, and its dialog is closed"
        step.flags != null -> "and its rule is ${offered(enemy!!.rule)} (the PC reads ${enemy!!.label})"
        else -> "and it has no rule for this wave${if (flags.isEmpty()) "" else " beside ${rules?.line ?: line(flags)}"} (the PC cannot name the icon)"
    }

    // ---- the rules of the wave (work order 153)

    /**
     * What an answer of the service says about the rules that count. From a service that changes them by itself ([Rules.flags], work order 171) the SET goes with the line: a rule for one turn is gone after its
     * move, and the panel, Use and "Use rule" must not bring an old mark back.
     */
    private fun counts(said: Rules) {
        rules = said
        said.flags?.let { flags = it }
    }

    /** True while the way on is the step to the next wave (the battle is over, or the wave has changed): a panel that is opened then is for that wave (work order 157). */
    private val ahead get() = over || changed

    /** Strategy while nobody knows the wave: the tap only asks, as Plan and Auto do. Yes makes the step `same`, and the panel follows it ([step]). */
    private fun which() {
        question = Question(WaveStep(next = false), PREVIEW, turns = false, panel = true)
        show(Phase.ASKING, "Still wave $wave? Yes opens the strategy", look = true)
    }

    /**
     * The panel. First what the app must know for it: the list, when the service said that it has another one, and the rules, when an answer was lost ([ask]). A wave step has said them in its answer. The marks begin as
     * the rules that the service has, also when it would not take that set back as it is (a rule of an icon in another order, or one that the list does not have). An open plan stays as it is: Back gives it back.
     * For the next wave ([ahead]) only the rules that stay have a mark ([Rules.stays]; from most services, and after a battle, none): each other rule goes with this wave. Nothing is sent before Use.
     */
    private fun panel(ask: Boolean = !rulesKnown) {
        if (renew) {
            show(Phase.SENDING, "$STRATEGY: asking the PC for its list")
            options = bridge.options { ended() }
            if (board.on != bridge.board) board.begin(bridge.board)
            renew = false
            if (options == null) { // the service has no list any more: no key Strategy, as with a service from before the list
                rules = null
                known = true
                if (unanswered) { // and so no way to the Use that he owes: nothing plays in this session any more
                    session = false
                    return rest(LIST_GONE, Fault(Fault.Kind.PHONE, NO_LIST, LIST_GONE, phone = LIST_GONE), look = true)
                }
                return if (bridge.unshown) unshown() else rest("The PC has no list of rules any more")
            }
        }
        if (ask && !ahead && ruled(null) == null) return
        draft = Draft.of(options!!, if (ahead) rules?.stays.orEmpty() else flags, numbers) // (over: [battleEnds] took the rules away)
        show(Phase.RULES, choose())
    }

    private fun choose() = if (over) "New battle: $TAP_CHOICES" else if (changed) "New wave: $TAP_CHOICES" else "$STRATEGY: $TAP_CHOICES"

    /** The panel again, with other marks. Nothing is sent. */
    private fun mark(next: Draft) {
        draft = next
        numbers = next.numbers
        show(Phase.RULES, choose())
    }

    /**
     * Use: the marked set is sent as the rules of this wave. The plan is dropped BEFORE the call: the service makes its own plan void, also for the same set, and no Go for the old path
     * may be on the bar when the answer is lost. After an accepted set the word about the enemy is gone, and the open question about the enemy with it (the next plan asks again). Nothing
     * follows by itself: the view is a rest.
     *
     * The text of that rest is a text of the APP (review 153, M2). In auto-wave the service keeps a stop that was there before the set, and its answer carries that OLDER stop: "check the
     * rules, then tap Auto" after the user did that, the question about the icon, "choose the shield rule" after he chose it. None of them is the result of Use, so no code and no text
     * of such a stop goes into the view. Only the stop of the set itself (`rules_changed`) does. The text of the app promises nothing: after it, Auto can still ask about the enemy.
     *
     * In a panel for the next wave ([ahead]) this tap is also the word of the user for the step to it, as Yes after Next wave: the step goes first, and the set follows it ([step]).
     */
    private fun use() {
        val set = draft!!.flags()
        val number = ++uses // here, and not when the set is sent: after a Stop during the step to the next wave the next Use has another number (issue #138, L2)
        draft = null
        plan = null
        refused = emptyList()
        if (ahead) step(Question(WaveStep(next = true), PREVIEW, turns = false, set = set, use = number)) else put(set, number)
    }

    /** The set of [use] for the wave of now. */
    private fun put(set: Map<String, String>, number: Int) {
        val said = ruled(set, number) ?: return
        news = null // the wave has the strategy that the user chose for it
        strange = false // and it is for the enemy that stands there now
        doubt()
        enemy = null
        rest(RULES_SET, stopOf(said.auto?.takeIf { it.code == CHANGED_RULES })) // auto is off in the app in each case: only a tap on Auto starts it again
    }

    /** The rules that count are known, and no Use that is still under way can change them: Plan and Auto count. */
    private val rulesKnown get() = known && !unanswered

    /**
     * Plan, Auto or Use of the pane "Board" while nobody knows which rules count: the app asks the service, shows its answer, and stops. A path or auto needs another tap, with the rules of the service on the bar.
     * While a Use has no answer ([unanswered]) that tap is Strategy, then Use, and the bar says so. When nobody knows the wave either, each of the three keys asks for it, and Yes opens the panel ([which]): a question of
     * the service about the wave ("The same enemy: tap Plan, then Yes") is never a loop.
     */
    private fun learn() {
        if (unanswered && unsure) return which()
        if (ruled(null) != null) rest(if (unanswered) NO_ANSWER else "This is the strategy that the PC has. Tap again, or tap $STRATEGY")
    }

    // ---- the pane "Board" (work order 162)

    /** The pane, with these marks. Nothing is sent. */
    private fun sketch(next: BoardDraft) {
        board.change(next)
        show(Phase.BOARD, SET_RUNES)
    }

    /**
     * Use of the pane: one `plan` on the picture that the owner looked at, with the whole set. It goes the way of the tap on Plan: while nobody knows which rules count the app asks for them and stops;
     * a service that is in auto-wave (or that must forget a word about the enemy) gets the step `same` to preview first, and [thisWave] asks when the mode is not known. The plan on the screen is
     * dropped before that. The set stays as a proposal whatever comes back ([BoardMemory.use]).
     */
    private fun runes() {
        val sent = board.use()
        plan = null
        refused = emptyList()
        val first = Next(sent.reading.frame, sent.cells)
        if (!rulesKnown) learn() else if (!unsure && !stale && serviceMode == PREVIEW) begin(first) else thisWave(PREVIEW, first)
    }

    /**
     * Each call of `plan` goes through here: its answer replaces the reading of the board, also a refusal and the wish for more pictures. No answer (a lost one, a Stop, a fault of the phone) changes
     * nothing: the last reading is still the one of the last picture that the PC has read. So does `busy` (review 162, L4): the PC still works on an earlier request and has not looked at this one.
     */
    private fun read(call: () -> Pair<Plan?, Need?>): Pair<Plan?, Need?> = try {
        call().also { board.answered(it.first?.reading) }
    } catch (f: Fault) {
        if (f.kind == Fault.Kind.REFUSED && f.code != "busy") board.answered(f.reading)
        throw f
    }

    /** The PC does not have the picture any more on which the owner set his runes. No new picture is taken for them: he must see the runes of that one first. The bar names the two taps. */
    private fun kept(f: Fault) = if (f.code != "frame_gone") f else Fault(f.kind, f.code, OLD_PICTURE, f.again, phone = OLD_PICTURE, rules = f.rules)

    /**
     * The one call of `session/rules`. [set]: the rules of [Tap.Use], with the [number] of that Use. Null: the call only asks which rules count. It takes no picture. Stop does not cut it: nobody would know if the set
     * was taken. An answer with rules that is lost is not sent again: [known] is false until the service has said which rules count, and [unanswered] is true until it has taken a later Use. A refusal is no such answer: the
     * app cannot see if the service has written down the number of that Use (`busy` comes before it looks at the request).
     * Null: the service refused with `wave_step`, and the view of that rest is on the screen (UNSURE: the wave is not known). Each other refusal and fault is thrown.
     */
    private fun ruled(set: Map<String, String>?, number: Int? = null): Ruled? {
        show(Phase.SENDING, if (set == null) "$STRATEGY: asking the PC" else "$STRATEGY: sending")
        if (unanswered && owed?.touch == "not_sent") settle() // a move with a GO that was not played, and the service has not heard it: it takes no set before that (`result_missing`), and no tap on Plan says it now
        val said = try {
            bridge.rules(set, options!!.version, wave, number) { ended() }
        } catch (f: Fault) {
            if (f.kind == Fault.Kind.REFUSED && f.code == "wave_step") { // nothing changed at the service. Not thrown: the loop of [run] reads this code as "the wave has changed"
                f.rules?.let(::counts)
                unsure = true // [rest] takes the word about the enemy away
                rest(f.text, f, look = true)
                return null
            }
            if (f.code == "options_changed") renew = true
            if (set != null && (f.kind == Fault.Kind.LOST || f.kind == Fault.Kind.STOPPED)) { // a refusal changed nothing, and a request that was not taken (4xx) did nothing
                known = false
                unanswered = bridge.useCount
                enemy = null // its answer would name rules that nobody knows
                throw if (unanswered) Fault(f.kind, f.code, "${f.text}. $NO_ANSWER", phone = NO_ANSWER) else Fault(f.kind, f.code, "${f.text}. $NOT_KNOWN")
            }
            throw f
        }
        if (said.wave != wave || (serviceMode != null && said.mode != serviceMode) || (set != null && said.flags != set)) throw otherSession()
        flags = said.flags
        counts(said.rules) // in the form of the panel, when the service says it: two rules of `flags` can be one row there
        known = true
        if (set != null) unanswered = false // his own word, with a higher number than each Use before it
        return said
    }

    private fun line(rules: Map<String, String>) = rules.entries.joinToString(" ") { (name, value) -> "$name=$value" }

    /**
     * A rule that the PC offers and that the wave does not have yet, so the service has no line for it: the title and the label of its list. A rule that the list does not have: the name of its option.
     * When the service sends a key form from before a row was split (issue #187), look up the remaining value in the next `set` row that shares the same `join` and choices.
     */
    private fun offered(rules: Map<String, String>) = rules.entries.joinToString(", ") { (name, value) ->
        val o = options
        o?.words(name, value) ?: (o?.let { byNextRow(it, name, value) }) ?: "$name=$value"
    }

    private fun byNextRow(o: Options, name: String, value: String): String? {
        val row = o.entry(name)?.takeIf { it.set } ?: return null
        val known = row.choices.map { it.value }.toSet()
        val parts = value.split(row.join)
        val kept = parts.filter { it in known }
        if (kept.isEmpty() || kept.size == parts.size) return null
        val next = o.wave.getOrNull(o.wave.indexOf(row) + 1)?.takeIf { it.set && it.join == row.join && it.choices.map { c -> c.value }.toSet() == known } ?: return null
        return o.words(next.id, kept.joinToString(next.join))
    }

    /** The step after the word of the user, and the only call of `session/wave`. */
    private fun step(q: Question) {
        plan = null
        show(Phase.STEPPING, "Wave step")
        if (owed != null) {
            settle()?.let { said ->
                if (said.wave == "changed") changed = true
                if ((q.turns || q.panel || (ahead && !q.step.next)) && closed(said)) return
            }
            show(Phase.STEPPING, "Wave step")
        }
        // After the late judgement: it can have dropped the word. The rules of the wave only when this tap on Auto is the answer to "another enemy?"
        val step = if (q.turns) WaveStep(next = false, flags = flags.takeIf { strange && q.mode == AUTO }, iconRead = icon) else q.step
        val picture = step.defender?.let { capture() }
        val before = serviceMode
        serviceMode = null
        if (step.defender != null) textRead = true // also when no answer comes
        val said = try {
            // Stop does not cut a wave step of its own: nobody would know if it was done. A read says `same`: without an answer the service only asks again.
            bridge.wave(step, q.mode, picture) { if (q.turns || q.panel || q.read != null) halted() else ended() }
        } catch (f: Fault) {
            if (f.kind == Fault.Kind.REFUSED || f.kind == Fault.Kind.REJECTED || f.kind == Fault.Kind.PHONE) { // PHONE: not sent
                serviceMode = before // nothing was done
            } else if (step.next && f.kind != Fault.Kind.STOPPED) { // STOPPED here is End
                session = false // the number of the wave is not known any more
                throw Fault(f.kind, f.code, "${f.text}. The wave step is not sure: start again")
            } else if (options != null && step.flags != null && step.flags != flags) {
                known = false // "Use rule": the service has the rules of before, or these (review 153, L7). As after a lost Use of the panel
            }
            throw f
        }
        if (said.wave != wave + (if (step.next) 1 else 0) || said.mode != q.mode || (step.flags != null && said.flags != step.flags)) throw otherSession()
        serviceMode = q.mode
        val battle = over
        val had = had() // the rules that end with this step, when it is the one to the next wave
        wave = said.wave
        icon = step.iconRead // the service has what this step said, and nothing from a step before it
        stale = false
        flags = said.flags
        if (options != null) {
            said.rules?.let(::counts) // the rules of the wave after this step, in the words of the service
            known = true
        }
        if (step.next && step.defender == null) textRead = false
        if (step.next || step.flags != null) strange = false // answered
        if (step.next) board.forget() else if (step.defender != null) board.answered(null) // after a read the service has no picture of before (`kept` in bridge/core.py)
        enemy = null // the next plan asks again when something is still open
        changed = false
        unsure = false
        over = false
        cleared = null
        if (step.next) news = begins(battle, had)
        if (q.panel || q.set != null) {
            if (halted()) throw stopped() // a Stop during the step, which it does not cut: nothing follows. The bar has the rules of the answer
            return if (q.set == null) panel(ask = false) else put(q.set, q.use!!)
        }
        if (!q.turns) return rest("Wave $wave" + (q.read?.let { ". Enemy read: $it" } ?: ""))
        if (q.mode == AUTO && said.auto?.mayContinue != true) hold(said.auto)
        auto = q.mode == AUTO
        turns(q.first)
    }

    // ---- the turn

    /**
     * Preview: one plan on the screen. Auto: turn after turn while the service says so.
     * With the switch "no Go" on (work order 172) the first plan of a tap on Plan is played at once, and only that one: [NoGo.plays] says yes one time for a tap.
     */
    private fun turns(first: Next) {
        var next: Next? = first
        while (next != null) {
            val p = ask(next)
            plan = p
            refused = emptyList()
            if (!auto) {
                val why = needsGo(p)
                val hand = if (why == null && noGo.touched()) handCame() else null
                if (!noGo.plays(why)) return ready(hand, used = next.cells != null || next.yes)
            }
            next = move()
        }
    }

    /**
     * With the switch "no Go" on: why the path [p] needs Go all the same (work order 172), the first reason of these. Null: none, a tap on Plan is enough. What nobody knows is a reason: a warning that the PC does not
     * name as one that only informs, and an answer that names none ([Plan.infos]).
     */
    private fun needsGo(p: Plan): WhyGo? = when {
        p.runes.isNotEmpty() -> WhyGo.RUNES
        p.firstLiveKind != null -> WhyGo.FIRST_LIVE
        p.rules?.open == true || rules?.open == true -> WhyGo.STRATEGY
        enemy != null || named(p) != null -> WhyGo.ENEMY
        p.id == shut -> WhyGo.REFUSED
        p.infos == null || !bridge.strict -> WhyGo.OLD_PC
        (p.unread + p.warnings).any { it !in p.infos } -> WhyGo.WARNING
        else -> null
    }

    /** A finger was on the game between the tap on Plan and its move: the owner does something there himself. */
    private fun handCame(then: String = "") = Fault(Fault.Kind.PHONE, "touched", TOUCHED, phone = "$TOUCHED.$then")

    private fun ask(next: Next): Plan {
        show(Phase.PLANNING, "Planning")
        val (found, need) = try {
            read { if (next.frame != null) bridge.plan(next.frame, device(), emptyList(), ::halted, next.cells) else bridge.plan(listOf(capture()), noGo.unseen, ::halted) }
        } catch (f: Fault) {
            if (next.cells != null) throw kept(f)
            if (f.code != "frame_gone" || next.frame == null || auto) throw f
            read { bridge.plan(listOf(capture()), stopped = ::halted) } // the service did not keep the frame after the move
        }
        if (need == null) return checked(found!!, next)
        need.phone?.let { show(Phase.PLANNING, it, said = it) } // auto: something hides an enemy HP bar, and the service looks at more pictures
        val shots = List(need.frames) { i ->
            if (i > 0) clock.sleep(need.gapMs.toLong())
            if (halted()) throw stopped()
            capture()
        }
        val more = read { bridge.plan(shots, noGo.unseen, ::halted) }.first
        // The protocol takes no set cell together with new pictures, so this answer is not the one of the Use, and its path is never shown. The reading of these pictures is there now: the owner
        // looks at it and taps Use again. No rune of his goes to another picture without that tap.
        if (next.cells != null) throw Fault(Fault.Kind.REFUSED, "new_pictures", NEW_PICTURES, phone = NEW_PICTURES)
        return checked(more ?: throw broken("it asks for more frames again"))
    }

    /**
     * [asked]: what the request named. The runes that the plan counts must be exactly those that were sent, on the picture that was named: also none, when none was sent. After a Use the plan must say
     * it, with its reading; for each other plan a missing reading is no fault (review 162, M1: `Answers.plan`).
     */
    private fun checked(p: Plan, asked: Next = Next(null)): Plan {
        if (p.wave != wave) throw otherSession()
        if (options != null) p.rules?.let(::counts)
        if (p.runes.toSet() != asked.cells.orEmpty().toSet() || (asked.cells != null && (p.reading == null || p.frame != asked.frame))) {
            board.answered(null) // the reading is not about the runes of the owner either
            throw Fault(Fault.Kind.LOST, "other_runes", OTHER_RUNES, phone = OTHER_RUNES)
        }
        // "Don't touch" is a word about the finger: the app looks at the path itself, it does not take the word of the service for it
        if (p.runes.any { !it.touch && it.cell in p.path }) throw Fault(Fault.Kind.LOST, "touches_rune", TOUCHES, phone = TOUCHES)
        if (auto && p.auto?.mayContinue != true) hold(p.auto)
        if (!auto && p.auto != null) throw otherSession()
        // The service of today holds such a turn itself (`may_continue: false`, code `first_live_kind`), and its confirm would be refused. If it ever does not: auto still asks for no ticket.
        if (auto) p.firstLiveKind?.let { throw refusal("first_live_kind", "First live use ($it): auto does not play this board. Plan, look at the path and tap Go yourself") }
        enemy = p.enemy
        if (enemy != null) doubt() // the service has the word and asks all the same: it reads another icon now
        if (auto) named(p)?.let { throw refusal("icon_rule", "$it: auto does not play it after `no rule`. Plan, and look at each path") }
        // The service of today refuses such a plan in auto (`enemy_rule`). If it ever only warns: a plan for which it asks about the enemy is no plan for auto.
        if (auto) enemy?.let { throw refusal("icon_rule", "The PC asks about the enemy icon `${it.label}`: auto does not play this plan") }
        return p
    }

    /**
     * After a read in the arena the service takes each icon (`_icon` in bridge/core.py: "a named defender: its text was read"), also one that the PC itself reads as a rule. The tools of the PC add such a rule
     * or stop (`turn.py`). So the app looks at the icon of each plan: auto stops, and preview says it. Null: the PC sees no icon, or one that it cannot name; or Enemy read is OFF: the user reads the
     * enemy and sets the rules himself, and the icon stops nothing.
     */
    private fun named(p: Plan): String? = if (!asksIcon || !textRead || p.enemyIcon in OPEN_ICONS) null else "The enemy icon reads `${p.enemyIcon}`"

    /** The path on the screen. [used]: it is the answer to a tap in the place of Go: Use of the pane, or Yes ([View.used]). */
    private fun ready(note: Fault? = null, used: Boolean = false) {
        val p = plan!!
        val why = needsGo(p).takeIf { noGo.on && options != null }
        // The service says "read the enemy text and set the flags". The bar has a key for that, and little room.
        val hint = reading()?.let { "The enemy icon reads `${enemy!!.label}`. Auto needs Enemy read first" }
        // The rules of the wave are to check, and this is a preview plan. The service says it in a warning (PROTOCOL-NOTES-154, point 6): a sentence of 121 to 150 characters,
        // which alone would fill the line of the bar. The head of the bar says `strategy?` on a brown bar already, so a SHORT text of the app stands for that sentence, BEHIND the caution
        // of a first live use and the combos of the plan: those two are never cut away while Go is alive (review 153, M1). The service puts the sentence first, and the app also looks at its
        // words: another warning stays, also in that place (review 153 round 2, L13).
        val open = options != null && p.rules?.open == true
        // The line about the runes of the owner is not taken from the warnings: the bar makes it from what the plan counts (`Plan.runes`), in front of everything else (`ui/Runes.kt`).
        val said = if (p.runes.isEmpty()) p.warnings else p.warnings.filterNot { it.startsWith(YOUR_RUNES) }
        val rest = if (open) said.filterNot { TO_CHECK in it } else said
        val lines = (if (why == null) emptyList() else p.unread) + if (hint == null) rest else rest.filter { Answers.icon(it) == null } + hint
        val warnings = if (why == WhyGo.WARNING) lines.sortedBy { it in p.infos.orEmpty() } else lines // the end of the line of the bar can be cut: what Go is necessary for stands first
        // Directly behind the combos (review 171, M1): the path can count on that rule, and the bar cuts the end of a long text. With a warning as the reason for Go the order above says it already.
        // A chance of the path stands in front of it, whatever the reason for Go is, and the word that a rule is to check directly behind the chance: the bar keeps these two whole (`Presenter.status`, work order 179)
        val turn = if (why == WhyGo.WARNING) emptyList() else warnings.filter { ONE_TURN in it }
        // Another battle: its name stands in front of the caution of a first live use. Behind it, it was rarely whole on the bar (review REL5, L2). Behind the combos, "Check 2消": the PC names the rules that were set for the
        // battle before
        val other = said.firstOrNull { open && OTHER_BATTLE in it }?.substringAfter(OTHER_BATTLE)
        val check = other?.substringAfter(": ")?.replaceFirstChar(Char::uppercase) ?: CHECK_RULES
        val checks = listOfNotNull(check.takeIf { open })
        val behind = if (p.chances.isEmpty()) turn + checks else p.chances + checks + turn
        val texts = listOfNotNull(note?.text, "Another battle".takeIf { other != null }, p.caution, why?.text, p.brief) + behind + listOfNotNull(named(p)?.let { "$it: does the path obey its rule?" }) + (warnings - behind.toSet())
        show(Phase.READY, texts.reduce { a, b -> a + (if (a.endsWith(".")) " " else ". ") + b }, note, used = used)
    }

    private fun replan() {
        val old = plan!!
        plan = null
        if (refused.size >= MOST_REFUSED) {
            plan = old
            return ready(Fault(Fault.Kind.PHONE, "no_alternative", "No more plans for this board"))
        }
        show(Phase.PLANNING, "Another plan")
        val excluded = refused + old.id
        val asked = Next(old.frame, old.runes.ifEmpty { null }) // the service keeps no set cell: the set of the plan on the screen goes with each request again
        val (found, _) = try {
            read { bridge.plan(old.frame, device(), excluded, ::halted, asked.cells) }
        } catch (f: Fault) {
            if (f.kind != Fault.Kind.REFUSED || f.code != "no_alternative") throw if (asked.cells != null) kept(f) else f
            if (f.reading == null) board.answered(old.reading) // the plan that stays open has its own reading
            plan = old // the service keeps it open
            weigh(f)
            if (options != null) f.rules?.let(::counts) // this refusal does not come to [run]. It can be the sign that opens the rules, and then the path needs Go
            return ready(f)
        }
        plan = checked(found ?: throw broken("it asks for more frames"), asked)
        if (old.id == shut) shut = plan!!.id // another path is no answer to the question of that check (review 172, B-L2): a Go is, or a step, or new pictures
        refused = excluded
        ready()
    }

    /** The GO of the service for the newest live picture of a plan. [downBefore]: no DOWN after this time (on [Clock]). */
    private class Permit(val go: Go, val asked: Long, val downBefore: Long)

    /**
     * Ticket, live picture, confirm. Returns the GO, or null when the plan waits for another Go of the user (preview). Every other end is thrown.
     * Auto (work order 137): a refusal that has `again` beside it does not end the turns. The app waits the time that the service names, takes a NEW ticket and a NEW picture, and confirms again, as
     * often as [more] permits. The service judges each picture from zero, and only its GO for the newest one comes back from here.
     * So does the move of a tap on Plan that nobody looks at ([NoGo.unseen]). A finger on the game between two pictures ends it as a Stop does. When the last picture gets no GO, the path waits for Go ([shut]).
     */
    private fun permit(p: Plan): Permit? {
        var again: Again? = null
        var lives = 0 // the live pictures of this plan that the service has judged
        while (true) {
            show(Phase.CHECKING, again?.phone ?: "Checking: ${p.brief}", said = again?.phone) // the path is off the screen
            if (again != null) {
                clock.sleep(again.afterMs.toLong())
                if (halted()) throw stopped()
                if (noGo.touched()) throw handCame(TAP_AGAIN)
            }
            val asked = clock.now() // the 3.0 s run from the request of THIS ticket
            val ticket = bridge.ticket(p.id, ::halted)
            val live = capture() // after the ticket
            if (halted()) throw stopped()
            if (clock.now() - asked > limitMs) throw tooLate()
            owed = Report(p.id, "not_sent") // true until the first event; after a GO, or a lost answer, the service must hear it
            lives++
            try {
                val go = bridge.confirm(p.id, ticket, live, clock.now() - live.takenMs, noGo.unseen, ::halted)
                return Permit(go, asked, minOf(asked + limitMs, clock.now() + go.touchWithinMs))
            } catch (f: Fault) {
                if (f.kind != Fault.Kind.REFUSED) notSent(f)
                owed = null // no GO
                again = if (auto || noGo.unseen) more(f, lives) else null
                if (again != null) {
                    if (f.code !in KEPT) doubtful = true // until a GO: when no GO comes, the word about the enemy is gone ([rest])
                    continue
                }
                if (auto || f.again != FRESH) throw f
                weigh(f)
                if (doubtful) doubt() // an earlier picture of this plan: no GO came after it
                doubtful = false
                if (options != null) f.rules?.let(::counts) // as in [replan]
                if (noGo.unseen) shut = p.id // nobody has seen this path yet: from here on only Go plays it
                plan = p // the service keeps it open for another picture: that needs another Go of the user
                ready(f)
                return null
            }
        }
    }

    /**
     * Auto, and the move of a tap on Plan that nobody looks at: the wish of the service for one more live picture of the same plan after the refusal [f] of picture number [lives], or null: then auto ends, as before
     * work order 130, and that move waits for Go.
     * The bounds are those of the service, and the app takes none of them on trust: the refusal must say `fresh_frame`, the wish must name a reason that this app knows ([LOOKS]), its count must be the
     * count of the app, and one more picture must still be inside its number of tries, which is never above [MOST_LIVES].
     */
    private fun more(f: Fault, lives: Int): Again? {
        val wish = f.retry ?: return null
        val of = wish.of ?: return null
        return wish.takeIf { f.again == FRESH && it.code in LOOKS && it.number == lives && lives < of && of <= MOST_LIVES }
    }

    /** Ticket, picture, confirm, touch, judgement. Returns the next plan, or null when the screen already says why not. */
    private fun move(): Next? {
        val p = plan!!
        plan = null // one use
        outcome.take(p)
        val permit = permit(p) ?: return null
        val (go, asked, downBefore) = Triple(permit.go, permit.asked, permit.downBefore)
        doubtful = false // the service judged the newest picture from zero: it shows the enemy of the planning frame
        if (!go.isFor(p)) notSent(broken("the GO is for another plan"))
        show(Phase.MOVING, "MOVING: hands off")
        if (clock.now() > downBefore) notSent(tooLate())
        if (halted()) notSent(stopped())
        if (noGo.touched()) notSent(handCame(TAP_AGAIN)) // a finger that comes later than this look is one that the player sees (`ui/Moves.kt`: from before it until the DOWN)
        // From here on a Stop waits for the UP.
        owed = Report(p.id, "uncertain")
        unsure = true // until `watch` hears the wave
        val played = try {
            player.play(p.events, downBefore)
        } catch (e: Throwable) {
            Played.Uncertain(e.javaClass.simpleName)
        }
        if (played is Played.NotSent) {
            owed = Report(p.id, "not_sent")
            unsure = false
            notSent(Fault(Fault.Kind.PHONE, "not_sent", played.why))
        }
        noGo.done() // the one move of the tap on Plan
        board.forget() // the finger moved, or can have moved: the board is another one, and no rune of the owner is proposed for it
        outcome.moved()
        val sure = played is Played.Sent && played.downMs in asked..downBefore && played.upMs >= played.downMs
        if (sure) owed = Report(p.id, "sent", (played as Played.Sent).let { it.upMs - it.downMs })
        val said = watch()
        if (closed(said)) return null
        if (!sure) rest("Look at the game: the touch is not sure", stopOf(said.auto), look = true)
        else if (auto && !(said.auto?.mayContinue == true && said.same)) rest("Auto stopped: ${said.auto?.reason ?: said.why.joinToString(". ")}", stopOf(said.auto), look = true)
        // Preview: the word went with this move, or before it with this plan on the screen (the PC named another icon; issue #108). The service still has it, and a plan by itself would not ask about the
        // enemy. The next plan needs the step of a tap on Plan
        else if (stale) if (said.same) rest(NEXT_PATH) else rest("Look at the game. ${said.why.joinToString(". ")}", look = true)
        else return Next(if (said.same) said.frame else null)
        return null
    }

    private fun Go.isFor(p: Plan) = plan == p.id && path == p.path && events == p.events

    /** Nothing was injected. The service hears `not_sent` now; when it does not answer, `owed` keeps it for the next step. */
    private fun notSent(why: Fault): Nothing {
        try {
            settle()
        } catch (_: Fault) {
            // the first reason is the one to show
        }
        throw why
    }

    /** Tells the service what it must still hear. Returns the judgement of a move that was played, null when nothing was played. */
    private fun settle(): Judged? {
        val report = owed!!
        if (report.touch != "not_sent") return watch()
        try {
            bridge.result(report.plan, report.touch, null, null)
        } catch (f: Fault) {
            if (f.code != "plan_gone") throw f // plan_gone: there was no GO
            if (options != null) f.rules?.let(::counts) // this refusal does not come to [run], and it can say that the rules are to check
        }
        owed = null
        return null
    }

    /** New pictures of the board until the service has judged the move. It repeats no touch. */
    private fun watch(): Judged {
        val report = owed!!
        var shown = "Watching the board"
        show(Phase.WATCHING, shown)
        val until = clock.now() + WATCH_MS
        while (true) {
            if (ended()) throw stopped()
            val said = try {
                bridge.result(report.plan, report.touch, report.downToUpMs, capture()) { ended() }
            } catch (f: Fault) {
                if (f.code == "plan_gone") {
                    owed = null // it was judged, and that answer did not arrive
                    throw Fault(Fault.Kind.LOST, f.code, "The result of the last move is not known. Look at the game", rules = f.rules)
                }
                throw f
            }
            if (options != null) said.rules?.let(::counts) // a judgement that is not ready can leave the line out
            if (said.againMs == null) {
                owed = null
                unsure = said.wave != "changed" && (!said.settled || said.wave != "same")
                if (said.battleOver) battleEnds()
                // The word about the enemy stays only after a move that the app is sure of and that the service judged whole: settled, the same wave, the same HP bars, no other enemy to read, and in
                // auto its word to go on, or a stop whose CODE says nothing about the enemy ([AFTER]; no code is in that list today). The reason of a stop is a free text: the app does not read it,
                // and a stop without a code or with a code that is not in the list takes the word away.
                val autoStop = auto && said.auto?.mayContinue != true
                if (report.touch != "sent" || !said.same || said.battleOver || said.readDefender || (autoStop && said.auto?.code !in AFTER)) doubt()
                return said
            }
            if (clock.now() > until) throw Fault(Fault.Kind.LOST, "not_judged", "The PC did not judge the move. Look at the game")
            val waits = said.again?.phone ?: "Watching the board" // why the service is not ready: the board still moves, or something hides an enemy HP bar
            if (waits != shown) show(Phase.WATCHING, waits, said = said.again?.phone)
            shown = waits
            clock.sleep(maxOf(said.againMs, LEAST_WAIT_MS).toLong())
        }
    }

    /** True when the judgement of a move, or a Stop in the meantime, ends the turns. The screen then says why. */
    private fun closed(said: Judged): Boolean {
        val why = said.why.joinToString(". ")
        when {
            said.battleOver -> rest("The battle is over", stopOf(said.auto)) // before the wave: the picture can already show the board of the next battle
            said.wave == "changed" -> {
                changed = true
                rest("The wave has changed." + if (said.auto == null) "" else " $why", stopOf(said.auto)) // preview: [why] has words of the tools, and the bar has room for the keys instead
            }
            halted() -> {
                doubt() // as each Stop (decision 7)
                rest("Stopped")
            }
            said.readDefender -> {
                if (!unsure) enemy = Enemy(null) // in UNSURE the user first says which wave it is; then the service asks
                // The text of the app, not `auto.phone`: the bar must name the key Enemy read, and the short text of such a stop ("... then start Auto again") does not know the read of the arena.
                rest("Read the text of the enemy${if (unsure) "" else ", then tap Enemy read"}. $why", look = true)
            }
            !said.settled || said.wave != "same" -> rest(said.auto?.reason?.let { "Look at the game. $it" } ?: "Look at the game", stopOf(said.auto), look = true)
            else -> return false
        }
        return true
    }

    /**
     * The battle is over (work order 157). No rule of it counts any more: no view shows their line until the answer of the step to the next wave, and the panel starts without a mark. Their line
     * is kept for the one word about it. The question about the enemy is gone with the enemy.
     */
    private fun battleEnds() {
        if (!over && flags.isNotEmpty()) cleared = rules?.line
        over = true
        unsure = false // the wave is known: it ended
        rules = null
        enemy = null
    }

    /** The line of the rules that go with the step to the next wave: those of this wave without the ones that stay ([Rules.ends]), or all of the battle that ended. Null: there are none. */
    private fun had(): String? = if (over) cleared else rules?.let { if (it.flags != null) it.ends else it.line.takeIf { flags.isNotEmpty() } }

    /**
     * The line with which a wave begins, for its first view at rest: what was cleared ([had]: the line of the rules of the wave before, or of the [battle] before), and, for a wave without a rule, which key
     * sets a strategy. Never a rule that goes away in silence, also when another one stays (work order 171). Null: nothing went and the wave has a rule, or the service has no list (then there is no such key).
     */
    private fun begins(battle: Boolean, had: String?): String? {
        val tap = SET_ONE.takeIf { flags.isEmpty() }
        if (options == null || (tap == null && rules?.flags == null)) return null // a service whose rules never stay: these are the rules of a step that named them
        return listOfNotNull(had?.let { "${if (battle) "New battle" else "New wave"}. Cleared: $it." }, tap).joinToString(" ").ifEmpty { null }
    }

    // ---- small parts

    /** A picture from this call, on a phone that shows the game. Another picture never leaves the phone. */
    private fun capture(): Frame {
        val from = clock.now()
        val frame = try {
            frames.capture()
        } catch (e: Exception) {
            throw Fault(Fault.Kind.PHONE, "no_capture", "No picture of the screen: ${e.message ?: e.javaClass.simpleName}")
        }
        if (frame.takenMs !in from..clock.now()) throw Fault(Fault.Kind.PHONE, "old_picture", "The time stamp of the picture is not from this capture")
        mustShowGame(frame.device)
        return frame
    }

    private fun device() = frames.device().also(::mustShowGame)

    private fun mustShowGame(d: Device) {
        val why = if (!d.awake) "The phone is not awake" else if (!d.gameForeground) "The game is not in front" else if (d.display != DISPLAY) "The display is not $DISPLAY" else return
        throw Fault(Fault.Kind.PHONE, "phone_state", why)
    }

    private fun halted() = lock.withLock { stop || end }
    private fun ended() = lock.withLock { end }

    private fun stopped() = Fault(Fault.Kind.STOPPED, "stopped", "Stopped")
    private fun tooLate() = Fault(Fault.Kind.PHONE, "too_late", "Too slow: the picture is older than ${limitMs / 1000} s")
    private fun broken(why: String) = Fault(Fault.Kind.LOST, "broken_answer", "The answer of the PC is not valid: $why")
    private fun refusal(code: String, text: String) = Fault(Fault.Kind.REFUSED, code, text)

    /** Auto: an answer of the service without its word to go on. The code and the short text of its stop go to the bar; a service that names no code gets the general one. */
    private fun held(auto: Auto?) = Fault(Fault.Kind.REFUSED, auto?.code ?: "auto_stopped", auto?.reason ?: "The PC does not permit auto", phone = auto?.phone)

    /**
     * Auto: a plan or a wave step without the word of the service to go on. The word about the enemy is gone, whatever the code of the stop is (review 137, L2). The service can put each of its refusal
     * codes there (`_refused` in bridge/core.py), also one of [KEPT]: that list is for a refusal before a touch, and a stop of auto has reasons that the one code does not name.
     */
    private fun hold(auto: Auto?): Nothing {
        doubt()
        throw held(auto)
    }

    /** The stop of auto in the answer after a move, for the bar: its code and its short text. Null: preview, no stop, or a service that sends no short text (then the bar has the text of the app). */
    private fun stopOf(auto: Auto?): Fault? = auto?.takeIf { !it.mayContinue && it.phone != null }?.let(::held)
    private fun otherSession(): Fault {
        session = false
        return Fault(Fault.Kind.LOST, "other_session", "The PC has another state than the app: start again")
    }

    private fun rest(text: String, why: Fault? = null, look: Boolean = false) {
        auto = false
        plan = null
        question = null
        draft = null
        if (unsure || changed || over) board.forget() // another wave, nobody knows which one, or the battle is over
        if (why?.kind == Fault.Kind.REFUSED) board.refused(why)
        if (unsure || changed || over || doubtful) doubt()
        doubtful = false
        show(if (!session) Phase.OFF else if (over) Phase.OVER else if (changed) Phase.CHANGED else if (unsure) Phase.UNSURE else Phase.IDLE, text, why, (look && !over) || unsure) // OVER is a clear state: no brown bar
    }

    /** [said]: the short text of the service for a busy phase (its wish for another capture). A [why] brings its own. */
    private fun show(next: Phase, text: String, why: Fault? = null, look: Boolean = false, said: String? = null, used: Boolean = false) {
        val still = next == Phase.OFF || next == Phase.IDLE || next == Phase.UNSURE || next == Phase.CHANGED || next == Phase.OVER
        // One step under the lock, from the look at Stop to the new phase: a tap on Stop either came before it and is seen here, or it comes after it and is judged for the new phase.
        val view = lock.withLock {
            // Review 137, L1: a Stop that [tap] took in a busy phase, and that no part of the worker saw before this rest (the call was not cut, or its answer came first). It is a Stop of the
            // user all the same: the word about the enemy is gone, as after each Stop. Before, the flag was only cleared here, and the word stayed behind a key that is dead at rest.
            if (still && stop) {
                doubt()
                outcome.end()
            }
            val read = if (next == Phase.IDLE || next == Phase.READY) reading() else if (next == Phase.ASKING) question?.takeIf { it.read != null }?.step else null
            val panel = if (next == Phase.RULES) draft else null // the panel exists in this phase only
            if (next != Phase.BOARD) board.close() // and so does the pane
            lists = options != null
            marks = panel
            pane = board.draft
            val dropped = gone && next != Phase.OFF && next != Phase.OVER && (still || next == Phase.READY) // without a session, and after a battle, there is nothing to read again
            if (dropped || next == Phase.OVER) gone = false // one time
            val first = if (next == Phase.IDLE) news else if (panel != null && ahead) had()?.let { "Cleared: $it." } else null
            if (next == Phase.IDLE) news = null // one time
            phase = next
            open = if (next == Phase.READY) plan?.id else null
            asks = read != null
            keeps = next == Phase.IDLE && icon != null
            now = (noGo.on && options != null).let { on -> GoNow(on, on && noGo.turn && next in TURN, if (on && next == Phase.READY) needsGo(plan!!) else null) }
            pending = null
            if (still) stop = false
            // [folded] is true here only after a fault in the app while the bar is folded: the handle stays, and the view of the unfold says what happened.
            View(next, text, why?.code, why?.cells.orEmpty(), look, wave, auto, plan, read, dropped, said ?: why?.phone, icon != null, folded, options != null, rules, !known && !over, panel, panel != null && ahead, first, board.now, used, outcome.of(next, plan), now, if (why?.code == "enemy_rule") iconWay() else IconWay.WORDS, unanswered && !over).also { seen = it; reads = it.takes(Button.BOARD) }
        }
        try {
            screen.show(view)
        } catch (e: Throwable) {
            if (!still) throw e // the path can still be on the screen: no picture and no touch
        }
    }

    private companion object {
        const val PREVIEW = "preview"
        const val AUTO = "auto-wave"
        const val DISPLAY = "1080x2340"
        const val LIMIT_MS = 3_000L // bridge/PROTOCOL.md, "The age of the frame"
        const val WATCH_MS = 45_000L // the service decides after 30 s
        const val LEAST_WAIT_MS = 250
        const val MOST_REFUSED = 20 // the longest `exclude`
        const val UNLISTED = "unlisted" // "I read the text, and the list of defenders has no entry for it" (defender_list.py)
        const val UNKNOWN = "unknown" // the label of an icon that the PC cannot name (defender.py)
        const val UNCOVERED = "icon_uncovered" // `refused.icon.code` (bridge/PROTOCOL.md, "The enemy icon"): the icon has a rule, and the flags of the wave answer it
        const val STOPS = "icon_stops" // the same field: no flag and no word opens this icon
        const val READ_OFF = "Enemy read is OFF: you set the rules" // work order 159
        val OPEN_ICONS = setOf(UNKNOWN, "none")
        const val FRESH = "fresh_frame" // `refused.again`: the same plan, a new ticket and a new live frame
        const val CHECK = "rules_check" // auto-wave: the rules of the wave are to check, because the enemy may be another one (DESIGN-OPTIONS, section 4.5)
        const val CHANGED_RULES = "rules_changed" // the stop of auto-wave that an accepted set itself makes, when no stop was there before
        const val SET_RUNES = "Board: tap a rune, then its type. Then Use"
        const val OLD_PICTURE = "The picture is old. Tap Plan, then Board: your runes are kept."
        const val NEW_PICTURES = "The PC needed new pictures. Tap Board, then Use: your runes are kept."
        const val OTHER_RUNES = "The PC answered for other runes. Tap Plan again."
        const val TOUCHES = "The path comes on a rune that you set to Don't touch. Tap Plan again."
        const val YOUR_RUNES = "Your runes:" // the first words of the warning of the service about them (PROTOCOL-NOTES-BOARD, section 5)
        const val TO_CHECK = "to check (" // in the warning about rules that are open, in front of their line: "the rules of this wave are to check (never: ...): ...", or shorter (`_rules_warning` in bridge/core.py)
        const val RULES_SET = "$STRATEGY set. Tap Plan or Auto"
        const val NEXT_PATH = "The move was played. Tap Plan for the next path"
        const val CHECK_RULES = "Check it: tap $STRATEGY" // behind `strategy?` in the head. Short: with the longest line of the rules (40 characters), a first live use and the combos it is still whole on the bar
        const val OTHER_BATTLE = "another battle has begun" // in the warning of [TO_CHECK]: 2消 or 轉化 was set for the battle before (bridge/PROTOCOL.md, "Another battle that the service did not see begin")
        const val ONE_TURN = "(1 turn)" // in the warning that says what became of a rule for one turn (`TURN` in bridge/phone_texts.py)
        const val TAP_CHOICES = "tap the choices. Then Use"

        /** The words of the bar after a tap on the switch in the panel (work order 172). */
        const val NO_GO_ON = "no Go is ON: Plan plays the path at once, one move for each tap"
        const val NO_GO_OFF = "no Go is OFF: each path waits for Go"

        /** The phases from a tap on Plan to its move ([GoNow.turn]). */
        val TURN = setOf(Phase.STEPPING, Phase.PLANNING, Phase.CHECKING, Phase.MOVING)
        const val TOUCHED = "You touched the game: nothing was played"
        const val TAP_AGAIN = " Tap Plan again."
        const val NOT_KNOWN = "$STRATEGY: not known. Tap $STRATEGY"
        const val SET_ONE = "Tap $STRATEGY to set your spin strategy"
        const val NO_KEY = "The PC has a list of rules that this app cannot show: there is no key $STRATEGY"
        const val LIST_GONE = "The PC did not answer to Use, and this app has no list of rules any more. Tap Start."
        const val ENDED = "battle_over" // the refusal of a plan after the end of a battle (bridge/PROTOCOL.md, "The end of a battle")
        const val ANOTHER = "another_enemy" // the one question of auto with Enemy read OFF (bridge/PROTOCOL.md, "Enemy read OFF")

        /** The refusals of a plan after which only a wave step opens the way, although nobody knows which one: the same enemy or a new one (`hp_bar_ended`, `wave_unsure` in bridge/phone_texts.py). */
        val STEP_FIRST = setOf("hp_bar_ended", "wave_unsure")
        const val MOST_LIVES = 5 // bridge/PROTOCOL.md: "A plan takes at most 5 live frames" (`TRIES` in bridge/core.py). A wish that names more is not followed

        /** The reasons of the service for one more live picture ([more]; `again.code` of a confirm; bridge/PROTOCOL.md, "Another capture"). A wish with another code is not followed. */
        val LOOKS = setOf("bar_hidden", "picture_moves", "too_old", "grid_hidden", "grid_doubt")

        /**
         * The stops of auto AFTER a move (`auto.code` of a result, `phone_texts.STOPS` in bridge/) after which "no rule" still counts, when the service has judged the move whole (the touch is sure, settled,
         * the same wave, the same HP bars, no battle end, no read). Each other code takes the word away, also one that this app does not know, and also a stop without a code. STATES.md has the table.
         *
         * The list is EMPTY today (review 137, L3). `team_hp_low` (the HP of the team is below the floor) was in it. But `auto.code` names only the FIRST reason of the service (`_text` in
         * bridge/core.py: one `next(...)` over its list), and `team_hp_low` stands before `hard_hit` there: a turn with low HP and a hard hit comes as `team_hp_low`, and a hard hit takes the word
         * away (the enemy can have used a skill). A code goes into this list only when the service sends ALL reasons of a stop, or when no reason behind it in that list doubts the enemy.
         */
        val AFTER = emptySet<String>()

        /**
         * The reasons after which "no rule" still counts: nothing was played, and the reason says nothing about the enemy, the wave or the game. Each other code drops the word, also one that this app
         * does not know (the codes of the PC tools are an open list: `named` in bridge/core.py). The table with the reason for each code of the service is in STATES.md.
         * - The picture, its age and its way to the PC.
         * - The plan and its ticket; the search ran out of time; no other path (the earlier one stays open).
         * - The read step itself was refused: nothing was recorded.
         * - The app itself: too slow, no event was injected, no picture. Not Stop (work order 137, decision 7): after a Stop the user can play by hand, and the app does not see that.
         */
        val KEPT = setOf(
            "capture_too_old", "old_frame", "no_stamp", "bad_frame", "base_gone", "format_refused",
            "ticket", "busy", "plan_expired", "plan_gone", "frame_gone", "solver_timeout", "no_alternative",
            "read_not_recorded",
            "too_late", "not_sent", "no_capture", "old_picture", "no_format",
        )
    }
}
