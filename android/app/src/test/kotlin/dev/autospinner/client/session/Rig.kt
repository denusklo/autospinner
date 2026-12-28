package dev.autospinner.client.session

import dev.autospinner.client.net.Act
import dev.autospinner.client.net.Device
import dev.autospinner.client.net.FakeService
import dev.autospinner.client.net.Format
import dev.autospinner.client.net.Frame
import dev.autospinner.client.net.Limits
import dev.autospinner.client.net.Request
import dev.autospinner.client.net.Row
import dev.autospinner.client.net.TouchEvent
import dev.autospinner.client.net.WaveStep
import org.junit.Assert.assertEquals
import org.junit.Assert.assertNull
import org.junit.Assert.assertTrue

/**
 * Everything around [Turns], without a phone: a clock that only the test moves, pictures of 8 bytes, a finger that writes down what it plays, a user with a list of taps.
 * [get]: the answers to the calls without a body; without it the service has no list of options, as the service of the recorded conversations.
 * [noGo]: the switch "no Go" (work order 172), OFF in each test that does not name it.
 */
class Rig(private val limits: Limits = FakeService.SLOW, dieBeforeBody: Int = -1, get: (String) -> Act = FakeService.OLD, private val noGo: NoGo = NoGo(false, {}, { 0L }), private val act: (Int, Request) -> Act) : AutoCloseable {
    val clock = FakeClock()

    /** Review 153, L2: the list of the service is asked at a start, and at the tap on Strategy after `options_changed`. No other phase and no other tap has such a call: not the panel, and not Back. */
    private val ask = { name: String ->
        val phase = views.lastOrNull()?.phase
        if (phase != Phase.STARTING && !(phase == Phase.SENDING && tapped == Tap.Rules && renews)) wrong += "$name in $phase after ${tapped?.button}"
        if (name.startsWith("options")) renews = false
        get(name)
    }
    @Volatile private var renews = false // the bar has shown `options_changed`, and the list was not asked for since then
    val service = FakeService(dieBeforeBody, ask) { i, r ->
        if (r.call == "session/start") {
            noRule = null
            held = false
            another = false
            unanswered = false
            number = 0
        }
        // Issue #138: while a Use has no answer nothing leaves the app that leads to a path, and a Use names a number that none before it had
        if (unanswered && (r.call in setOf("plan", "ticket", "confirm") || r.fields["mode"] == "auto-wave")) wrong += "${r.call} ${r.fields["mode"] ?: ""} while a Use has no answer"
        (r.fields["use"] as Long?)?.let { if (it <= number) wrong += "Use $it after Use $number" else number = it }
        // Work order 153: `session/rules` carries rules only as the set of the tap on Use that is being done, one time. Without rules it only asks, and only after Rules, Plan or Auto.
        if (r.call == "session/rules") {
            val set = r.fields["flags"]
            val tap = tapped
            if (views.lastOrNull()?.phase != Phase.SENDING) wrong += "session/rules in ${views.lastOrNull()?.phase}"
            if (set != null && !(tap is Tap.Use && tap.flags == set)) wrong += "session/rules with $set, and the last tap was ${tap?.button}"
            if (set == null && tap != Tap.Rules && tap != Tap.Plan && tap != Tap.Auto && tap !is BoardTap.Use) wrong += "session/rules that only asks, after ${tap?.button}"
            if (sent) wrong += "a second session/rules for one tap"
            sent = true
            if (set != null) another = false
        } else if (unanswered && r.call == "result" && r.fields["touch"] == "not_sent" && views.lastOrNull()?.phase == Phase.SENDING) Unit // a word that was lost too: the service takes no set before it
        else if (r.call != "session/stop" && views.lastOrNull()?.phase in setOf(Phase.RULES, Phase.SENDING, Phase.BOARD)) wrong += "${r.call} in ${views.last().phase}" // End closes the session from each phase
        // Work order 162: set cells go only with `plan`, together with the ID of a picture that the service has, never with a new one, and only in preview
        if ("cells" in r.fields && (r.call != "plan" || "frame" !in r.fields || r.frames.isNotEmpty() || auto)) wrong += "set cells in ${r.call} ${r.fields.keys} with ${r.frames.size} pictures, auto: $auto"
        if (r.call == "session/wave") {
            if (!word) wrong += "a wave step without the word of the user"
            word = false
            auto = r.fields["mode"] == "auto-wave"
            // Work order 132 round 2: "no rule" comes from the key of the question about the enemy. Another step can only say that same word again, in the same wave, and only as long as no step
            // between left it out: a word that the app dropped once never comes back by itself.
            val icon = r.fields["icon_read"]
            if (r.fields["step"] == "next" || (answer == null && icon == null)) noRule = null
            if (answer != null) noRule = icon as String?
            if (icon != noRule) wrong += "a wave step says `$icon` about the enemy icon, and the word of the user is `$noRule`"
            // Work order 162 round 2: the step of a tap on Auto names the rules of the wave exactly when the bar has shown "Another enemy?" and nobody has answered it: that is the answer "the same enemy".
            val again = answer == null && r.fields["step"] == "same" && auto && another
            if (again && "flags" !in r.fields) wrong += "auto goes on, and nobody has answered `another enemy?`"
            if (answer == null && ("defender" in r.fields || "flags" in r.fields) && !asked && !again) wrong += "a wave step with a read or a rule, without the question for it"
            if (r.fields["step"] == "next" || again) another = false
            answer = null
            asked = false
            held = icon != null
        }
        act(i, r).also { said ->
            val taken = said is Act.Answer && said.status == 200 && "\"refused\": {" !in said.body
            if (r.call == "session/rules" && "use" in r.fields) unanswered = !taken && (unanswered || said !is Act.Answer || said.status >= 500) // a refusal is no answer that opens the way
            if (r.call == "session/wave" && r.fields["step"] == "next" && taken) unanswered = false
        }
    }
    @Volatile private var word = false // the last tap permits ONE wave step: Yes, Use in a panel for the next wave, or Auto (or Plan, to leave auto, or to make the service forget a word about the enemy) while the wave is known
    @Volatile private var auto = false // the service is in auto
    @Volatile private var held = false // the service has a word about the enemy icon: the last wave step said one
    @Volatile private var noRule: String? = null // what the user said about the icon of this wave, with the key of the question about the enemy
    @Volatile private var answer: WaveStep? = null // the last tap was that key: this is what its step says
    @Volatile private var asked = false // the last tap was Yes on a question that the test made with a wave step of its own (Tap.Wave)
    @Volatile private var another = false // the bar has shown the question "Another enemy?" (`another_enemy`), and no step has answered it
    @Volatile private var tapped: Tap? = null // the last tap of the user that the state machine took
    @Volatile private var sent = false // that tap has had its `session/rules`
    @Volatile private var unanswered = false // issue #138: a Use with a number got no answer, and none after it was taken, in this wave
    @Volatile private var number = 0L // the highest number of a Use in this session
    private var moved = false // that tap has had its move
    val views = ArrayList<View>()
    val phases get() = views.map { it.phase }.let { all -> all.filterIndexed { i, p -> i == 0 || p != all[i - 1] } } // a phase that is shown again counts once
    val last get() = views[views.size - 2] // the last one is CLOSED

    class FakeClock : Clock {
        @Volatile private var time = 1_000_000L
        override fun now() = time
        override fun sleep(ms: Long) = pass(ms)
        fun pass(ms: Long) {
            time += ms
        }
    }

    var phone = Device(true, true, "1080x2340")

    /** Made anew for each capture; the default is a good picture that takes 130 ms. */
    var picture: (Int) -> Frame = { i -> Frame(byteArrayOf(0, 0, 0, 0, 0, 0, 0, i.toByte()), clock.now(), phone, Format.RECORDER).also { clock.pass(130) } }
    var captures = 0

    private val frames = object : FrameSource {
        override fun capture(): Frame = fails {
            assertTrue("a capture in ${views.last().phase}", views.last().phase in setOf(Phase.PLANNING, Phase.CHECKING, Phase.WATCHING, Phase.STEPPING)) // so: never in RULES, SENDING or BOARD
            assertNull(views.last().path)
            assertNull("a capture with the panel of the rules on the screen", views.last().panel)
            assertNull("a capture with the pane `Board` on the screen", views.last().pane)
            picture(++captures)
        }

        override fun device() = phone
    }

    class Play(val events: List<TouchEvent>, val downBeforeMs: Long, val atMs: Long)

    val plays = ArrayList<Play>()
    private val wrong = java.util.Collections.synchronizedList(ArrayList<String>()) // Turns catches everything that comes out of the player
    var played: (Play) -> Played = { p ->
        clock.pass(p.events.last().ms.toLong())
        Played.Sent(p.atMs, clock.now())
    }

    private val player = object : TouchPlayer {
        override fun play(events: List<TouchEvent>, downBeforeMs: Long): Played {
            if (views.last().phase != Phase.MOVING) wrong += "a touch in ${views.last().phase}"
            // Work order 172: in preview a move is the word of ONE tap: Go, or Plan with the switch "no Go" on. Nothing else plays, and one tap plays one time at most
            val word = tapped is Tap.Go || (tapped == Tap.Plan && noGo.on)
            if (!views.last().auto && (!word || moved)) {
                wrong += (if (word) "a second touch for one tap on" else "a touch in preview after a tap on") + " ${tapped?.button}"
                turns.tap(Tap.End) // a machine that plays by itself would play for ever
            }
            moved = true
            return played(Play(events, downBeforeMs, clock.now()).also(plays::add))
        }
    }

    /** Called for each view before the next tap of the list. */
    var onView: (View) -> Unit = {}

    /** Called for each view that waits for the user, directly after the tap of the list for it: that tap still waits for the worker (work order 150). */
    var afterTap: (View) -> Unit = {}
    private var taps = ArrayDeque<(View) -> Tap>()
    val turns: Turns = Turns(service.bridge(limits), frames, player, clock, noGo) { view -> fails { show(view) } }

    private fun show(view: View) {
        if (view.panel != null && view.phase != Phase.RULES) throw AssertionError("a panel of the rules in ${view.phase}")
        if ((view.pane != null) != (view.phase == Phase.BOARD) || (view.phase == Phase.BOARD && view.path != null)) throw AssertionError("the pane `Board` in ${view.phase}, or a path beside it")
        if (view.phase == Phase.OVER && (view.rules != null || view.auto || view.plan != null || view.read != null)) throw AssertionError("OVER with rules, with auto, with a plan or with a question about the enemy") // work order 157
        if (view.phase == Phase.RULES && (view.panel == null || view.path != null || !view.listed)) throw AssertionError("RULES without its panel, with a path, or without a list")
        views += view
        if (view.code == "another_enemy") another = true
        if (view.code == "options_changed") renews = true
        onView(view)
        // one tap of the list for each view that waits for the user; End when the list is empty
        if (view.phase in WAITING) {
            taps.removeFirstOrNull().let { tap -> tap?.invoke(view)?.let { turnsTap(it) } ?: turnsTap(Tap.End) }
            afterTap(view)
        }
    }

    /** [Turns] goes on after everything that a part throws. So a failed check in a part is kept here, and it ends the run. */
    private fun <T> fails(part: () -> T): T = try {
        part()
    } catch (e: Throwable) {
        if (e is AssertionError || e is NullPointerException) { // the second one: a tap on a plan that is not there
            failure = failure ?: e
            turns.tap(Tap.End)
        }
        throw e
    }
    private var failure: Throwable? = null

    private fun turnsTap(tap: Tap) {
        word = tap == Tap.Yes || (views.last().phase != Phase.UNSURE && (tap == Tap.Auto || ((tap == Tap.Plan || tap is BoardTap.Use) && (auto || held)))) ||
            (tap is Tap.Use && views.last().ahead) // work order 157: Use in the panel for the next wave is the word for the step to it; work order 162: Use of the pane goes the way of Plan
        answer = if (tap == Tap.Yes) views.last().read else null
        asked = tap == Tap.Yes && views.last().read == null
        tapped = tap
        sent = false
        moved = false
        assertTrue("${tap.button} in ${views.last().phase}: ${views.last().text}", turns.tap(tap))
    }

    fun run(vararg user: (View) -> Tap): Rig {
        taps.addAll(user)
        turns.run()
        failure?.let { throw it }
        assertEquals(emptyList<String>(), wrong)
        assertEquals("taps that nobody could do", 0, taps.size)
        assertEquals(Phase.CLOSED, views.last().phase)
        return this
    }

    override fun close() = service.close()

    companion object {
        val WAITING = setOf(Phase.OFF, Phase.IDLE, Phase.UNSURE, Phase.CHANGED, Phase.OVER, Phase.READY, Phase.ASKING, Phase.RULES, Phase.BOARD)

        /** Answers with the rows in their order. A request that is not the recorded one is an error of the app. A row with the status 0 is a request that got no answer (issue #138): the connection dies. */
        fun follow(rows: List<Row>, errors: MutableList<String>, change: (Int, Row) -> Act = { _, row -> Act.Answer(row.status, row.answer) }): (Int, Request) -> Act = { i, r ->
            val row = rows.getOrNull(i)
            val difference = if (row == null) "one call more" else difference(row, r)
            if (difference != null) {
                errors += "call $i ${r.call}: $difference"
                Act.Die
            } else if (row!!.status == 0) {
                Act.Die
            } else {
                change(i, row)
            }
        }

        private fun difference(row: Row, r: Request): String? {
            val mine = r.fields.toMutableMap()
            val its = row.request.toMutableMap()
            if (r.call == "confirm") {
                its.remove("captured_ms_ago")
                if (mine.remove("captured_ms_ago") != 130L) return "captured_ms_ago"
            }
            return if (r.call != row.call || mine != its || r.frames.size != row.frames) "sent $mine with ${r.frames.size} frames, recorded ${row.call} $its with ${row.frames}" else null
        }
    }
}
