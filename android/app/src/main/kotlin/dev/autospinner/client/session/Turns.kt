package dev.autospinner.client.session

import dev.autospinner.client.net.Bridge
import dev.autospinner.client.net.Device
import dev.autospinner.client.net.Fault
import dev.autospinner.client.net.Frame
import dev.autospinner.client.net.Go
import dev.autospinner.client.net.Judged
import dev.autospinner.client.net.Plan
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
 * - From the DOWN until the service has said `same` or `changed`, the wave is not known ([unsure]). The step `same` is only ever the word of the user: his tap on Plan or Auto while the wave is known, else his Yes to "Still wave N?". There is one call of [Bridge.wave], in [step].
 * - Every [Fault] and everything that is thrown ends in [rest]: no plan, auto off, a text.
 */
class Turns(private val bridge: Bridge, private val frames: FrameSource, private val player: TouchPlayer, private val clock: Clock, private val screen: Screen) {
    // shared with tap()
    private val lock = ReentrantLock()
    private val tapped = lock.newCondition()
    private var phase = Phase.OFF
    private var open: String? = null // the ID of the plan on the screen
    private var pending: Tap? = null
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
    private var icon: String? = null // the enemy icon that the user read in this wave
    private var plan: Plan? = null
    private var refused = emptyList<String>() // the plans that the user refused on this board
    private var question: Question? = null
    private var owed: Report? = null

    /** What the service must still hear about a plan that got a GO, or perhaps got one. */
    private class Report(val plan: String, val touch: String, val downToUpMs: Long? = null)

    /** A wave step that waits for Yes. [turns]: the user tapped Plan or Auto, and the turns follow the step. */
    private class Question(val step: WaveStep, val mode: String, val turns: Boolean)

    /** Go on with a plan: on the frame that the service has, or (null) on a new one. */
    private class Next(val frame: String?)

    /** True when the tap counts. A tap that is not for this phase or not for this plan is dropped, never kept for later. */
    fun tap(tap: Tap): Boolean = lock.withLock {
        val wrong = tap.button !in phase.buttons || (tap is Tap.Go && tap.plan != open) || (tap is Tap.Replan && tap.plan != open) ||
            (tap is Tap.Wave && phase == Phase.CHANGED && !tap.step.next)
        when {
            wrong -> return false
            tap == Tap.Stop -> stop = true
            tap == Tap.End -> end = true
            pending != null -> return false
            else -> pending = tap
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
                handle(tap)
            } catch (f: Fault) {
                if (f.code == "wave_step") changed = true
                if (f.kind == Fault.Kind.REJECTED && f.text.startsWith("session:")) session = false // the service has another session, or none
                rest(f.text, f, look = f.kind == Fault.Kind.LOST || (f.kind == Fault.Kind.REFUSED && f.again == "look"))
            } catch (e: Throwable) { // also an Error: a worker that dies in silence leaves a dead Stop
                if (e is InterruptedException) tap(Tap.End)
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
        tap
    }

    private fun handle(tap: Tap) = when (tap) {
        is Tap.Start -> start(tap.settings)
        Tap.Plan -> if (!unsure && serviceMode == PREVIEW) begin() else thisWave(PREVIEW, null)
        is Tap.Auto -> thisWave(AUTO, tap.iconRead) // the service starts auto only with a wave step
        is Tap.Go -> move()?.let(::turns) ?: Unit
        is Tap.Replan -> replan()
        is Tap.Wave -> {
            question = Question(tap.step, PREVIEW, turns = false) // the auto mode is for one wave: such a step ends in preview
            show(Phase.ASKING, (if (tap.step.next) "Wave ${wave + 1}?" else "Still wave $wave?") + (tap.step.defender?.let { " Read: $it" } ?: ""))
        }
        Tap.Yes -> step(question!!)
        Tap.No -> if (plan != null) ready() else rest(if (unsure) "Look at the game: is it still wave $wave?" else "Wave $wave")
        Tap.Stop -> rest("Stopped")
        Tap.End -> Unit
    }

    // ---- the calls before a turn

    private fun start(settings: Settings) {
        session = false
        owed = null
        changed = false
        unsure = false
        icon = null
        serviceMode = null
        plan = null
        show(Phase.STARTING, "Connecting")
        val started = bridge.start(settings, ::halted)
        session = true
        wave = started.wave
        limitMs = minOf(started.captureAgeMs.toLong(), LIMIT_MS)
        serviceMode = PREVIEW
        rest("Wave $wave")
    }

    /** Plan in preview, when the wave and the mode of the service are known. */
    private fun begin() {
        plan = null
        show(Phase.PLANNING, "Planning")
        if (owed != null) settle() // a `not_sent` that was lost: after a move that was played the wave is not known, and the way is over the question
        turns(Next(null))
    }

    /**
     * Plan or Auto with the step `same`. The tap itself is the word of the user while the app knows the wave and the mode of the service. If not, it asks first, and only Yes goes on.
     * An icon that he read before a move with an unknown result does not count any more.
     */
    private fun thisWave(mode: String, iconRead: String?) {
        val q = Question(WaveStep(next = false, iconRead = iconRead ?: if (unsure) null else icon), mode, turns = true)
        if (!unsure && serviceMode != null) return step(q)
        question = q
        show(Phase.ASKING, "Still wave $wave? " + if (mode == AUTO) "Yes starts auto" else "Yes makes a plan", look = true)
    }

    /** The step after the word of the user, and the only call of `session/wave`. */
    private fun step(q: Question) {
        val step = q.step
        plan = null
        show(Phase.STEPPING, "Wave step")
        if (owed != null) {
            settle()?.let { said ->
                if (said.wave == "changed") changed = true
                if ((q.turns || (changed && !step.next)) && closed(said)) return
            }
            show(Phase.STEPPING, "Wave step")
        }
        val picture = step.defender?.let { capture() }
        val before = serviceMode
        serviceMode = null
        val said = try {
            bridge.wave(step, q.mode, picture) { if (q.turns) halted() else ended() } // Stop does not cut a step of its own: nobody would know if it was done
        } catch (f: Fault) {
            if (f.kind == Fault.Kind.REFUSED || f.kind == Fault.Kind.REJECTED || f.kind == Fault.Kind.PHONE) { // PHONE: not sent
                serviceMode = before // nothing was done
            } else if (step.next && f.kind != Fault.Kind.STOPPED) { // STOPPED here is End
                session = false // the number of the wave is not known any more
                throw Fault(f.kind, f.code, "${f.text}. The wave step is not sure: start again")
            }
            throw f
        }
        if (said.wave != wave + (if (step.next) 1 else 0) || said.mode != q.mode) throw otherSession()
        serviceMode = q.mode
        wave = said.wave
        icon = step.iconRead ?: if (step.next || unsure) null else icon
        changed = false
        unsure = false
        if (!q.turns) return rest("Wave $wave")
        if (q.mode == AUTO && said.auto?.mayContinue != true) throw refusal("auto_stopped", said.auto?.reason ?: "The PC does not permit auto")
        auto = q.mode == AUTO
        turns(Next(null))
    }

    // ---- the turn

    /** Preview: one plan on the screen. Auto: turn after turn while the service says so. */
    private fun turns(first: Next) {
        var next: Next? = first
        while (next != null) {
            plan = ask(next)
            refused = emptyList()
            if (!auto) return ready()
            next = move()
        }
    }

    private fun ask(next: Next): Plan {
        show(Phase.PLANNING, "Planning")
        val (found, need) = try {
            if (next.frame != null) bridge.plan(next.frame, device(), emptyList(), ::halted) else bridge.plan(listOf(capture()), ::halted)
        } catch (f: Fault) {
            if (f.code != "frame_gone" || next.frame == null || auto) throw f
            bridge.plan(listOf(capture()), ::halted) // the service did not keep the frame after the move
        }
        if (need == null) return checked(found!!)
        val shots = List(need.frames) { i ->
            if (i > 0) clock.sleep(need.gapMs.toLong())
            if (halted()) throw stopped()
            capture()
        }
        return checked(bridge.plan(shots, ::halted).first ?: throw broken("it asks for more frames again"))
    }

    private fun checked(p: Plan): Plan {
        if (p.wave != wave) throw otherSession()
        if (auto && p.auto?.mayContinue != true) throw refusal("auto_stopped", p.auto?.reason ?: "The PC does not permit auto")
        if (!auto && p.auto != null) throw otherSession()
        return p
    }

    private fun ready(note: Fault? = null) {
        val p = plan!!
        show(Phase.READY, (listOfNotNull(note?.text, brief(p)) + p.warnings).joinToString(". "), note)
    }

    private fun brief(p: Plan) = "${p.combos} combos, first ${p.firstCombos}"

    private fun replan() {
        val old = plan!!
        plan = null
        if (refused.size >= MOST_REFUSED) {
            plan = old
            return ready(Fault(Fault.Kind.PHONE, "no_alternative", "No more plans for this board"))
        }
        show(Phase.PLANNING, "Another plan")
        val excluded = refused + old.id
        val (found, _) = try {
            bridge.plan(old.frame, device(), excluded, ::halted)
        } catch (f: Fault) {
            if (f.kind != Fault.Kind.REFUSED || f.code != "no_alternative") throw f
            plan = old // the service keeps it open
            return ready(f)
        }
        plan = checked(found ?: throw broken("it asks for more frames"))
        refused = excluded
        ready()
    }

    /** Ticket, picture, confirm, touch, judgement. Returns the next plan, or null when the screen already says why not. */
    private fun move(): Next? {
        val p = plan!!
        plan = null // one use
        show(Phase.CHECKING, "Checking: ${brief(p)}") // the path is off the screen
        val asked = clock.now()
        val ticket = bridge.ticket(p.id, ::halted)
        val live = capture() // after the ticket
        if (halted()) throw stopped()
        if (clock.now() - asked > limitMs) throw tooLate()
        owed = Report(p.id, "not_sent") // true until the first event; after a GO, or a lost answer, the service must hear it
        val go = try {
            bridge.confirm(p.id, ticket, live, clock.now() - live.takenMs, ::halted)
        } catch (f: Fault) {
            if (f.kind != Fault.Kind.REFUSED) notSent(f)
            owed = null // no GO
            if (auto || f.again != "fresh_frame") throw f
            plan = p // the service keeps it open for another picture: that needs another Go of the user
            ready(f)
            return null
        }
        val downBefore = minOf(asked + limitMs, clock.now() + go.touchWithinMs)
        if (!go.isFor(p)) notSent(broken("the GO is for another plan"))
        show(Phase.MOVING, "MOVING: hands off")
        if (clock.now() > downBefore) notSent(tooLate())
        if (halted()) notSent(stopped())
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
        val sure = played is Played.Sent && played.downMs in asked..downBefore && played.upMs >= played.downMs
        if (sure) owed = Report(p.id, "sent", (played as Played.Sent).let { it.upMs - it.downMs })
        val said = watch()
        if (closed(said)) return null
        if (!sure) rest("Look at the game: the touch is not sure", look = true)
        else if (auto && !(said.auto?.mayContinue == true && said.same)) rest("Auto stopped: ${said.auto?.reason ?: said.why.joinToString(". ")}", look = true)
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
        }
        owed = null
        return null
    }

    /** New pictures of the board until the service has judged the move. It repeats no touch. */
    private fun watch(): Judged {
        val report = owed!!
        show(Phase.WATCHING, "Watching the board")
        val until = clock.now() + WATCH_MS
        while (true) {
            if (ended()) throw stopped()
            val said = try {
                bridge.result(report.plan, report.touch, report.downToUpMs, capture()) { ended() }
            } catch (f: Fault) {
                if (f.code == "plan_gone") {
                    owed = null // it was judged, and that answer did not arrive
                    throw Fault(Fault.Kind.LOST, f.code, "The result of the last move is not known. Look at the game")
                }
                throw f
            }
            if (said.againMs == null) {
                owed = null
                unsure = said.wave != "changed" && (!said.settled || said.wave != "same" || said.battleOver)
                return said
            }
            if (clock.now() > until) throw Fault(Fault.Kind.LOST, "not_judged", "The PC did not judge the move. Look at the game")
            clock.sleep(maxOf(said.againMs, LEAST_WAIT_MS).toLong())
        }
    }

    /** True when the judgement of a move, or a Stop in the meantime, ends the turns. The screen then says why. */
    private fun closed(said: Judged): Boolean {
        val why = said.why.joinToString(". ")
        when {
            said.wave == "changed" -> {
                changed = true
                rest("The wave has changed. $why")
            }
            halted() -> rest("Stopped")
            said.battleOver -> rest("The battle is over", look = true)
            said.readDefender -> rest("Read the text of the enemy, then make the wave step with its name. $why", look = true)
            !said.settled || said.wave != "same" -> rest("Look at the game. ${said.auto?.reason ?: why}", look = true)
            else -> return false
        }
        return true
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
    private fun otherSession(): Fault {
        session = false
        return Fault(Fault.Kind.LOST, "other_session", "The PC has another state than the app: start again")
    }

    private fun rest(text: String, why: Fault? = null, look: Boolean = false) {
        auto = false
        plan = null
        question = null
        show(if (!session) Phase.OFF else if (changed) Phase.CHANGED else if (unsure) Phase.UNSURE else Phase.IDLE, text, why, look || unsure)
    }

    private fun show(next: Phase, text: String, why: Fault? = null, look: Boolean = false) {
        val still = next == Phase.OFF || next == Phase.IDLE || next == Phase.UNSURE || next == Phase.CHANGED
        val view = View(next, text, why?.code, why?.cells.orEmpty(), look, wave, auto, plan)
        lock.withLock {
            phase = next
            open = if (next == Phase.READY) plan?.id else null
            pending = null
            if (still) stop = false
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
    }
}
