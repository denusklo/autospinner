package dev.autospinner.client.net

import org.junit.Assert.assertEquals
import org.junit.Assert.assertFalse
import org.junit.Assert.assertNull
import org.junit.Assert.assertThrows
import org.junit.Assert.assertTrue
import org.junit.Rule
import org.junit.Test
import org.junit.rules.Timeout
import java.io.File
import java.net.InetSocketAddress
import java.net.ServerSocket
import java.util.concurrent.CountDownLatch
import java.util.concurrent.TimeUnit

class BridgeTest {
    @get:Rule val hang: Timeout = Timeout(10, TimeUnit.MINUTES) // for a deadlock only: no test measures the time

    private val device = Device(true, true, "1080x2340")
    private fun frame(mark: Int = 1) = Frame(ByteArray(50) { mark.toByte() }, 5, device, Format.RECORDER)
    private fun rows(call: String, scene: String = "preview") = recorded(scene).filter { it.call == call }
    private val go = rows("confirm").single()
    private val plan = rows("plan").first()

    private fun fault(vararg acts: Act, limits: Limits = FakeService.SLOW, call: (Bridge) -> Any?): Fault =
        FakeService { i, _ -> acts[minOf(i, acts.lastIndex)] }.use { service -> assertThrows(Fault::class.java) { call(service.bridge(limits)) } }

    private fun confirm(b: Bridge) = b.confirm("p", "t", frame(), 7)

    @Test
    fun `the request has the token, one line of JSON and the bytes of the frames`() {
        FakeService { _, _ -> Act.Answer(200, plan.answer) }.use { service ->
            service.bridge().plan(listOf(frame(1), frame('\n'.code)))
            val r = service.seen.single()
            assertEquals(TOKEN, r.token)
            assertEquals("plan", r.call)
            assertEquals(mapOf("awake" to true, "game_foreground" to true, "display" to "1080x2340"), r.fields["device"])
            assertEquals(listOf(1, 10), r.frames.map { it[0].toInt() })
            assertEquals(listOf(50, 50), r.frames.map { it.size })
        }
    }

    @Test
    fun `every picture goes with its size, its format and its stamp`() {
        val calls = mapOf<String, (Bridge, Frame) -> Any?>(
            "plan" to { b, f -> b.plan(listOf(f)) }, "confirm" to { b, f -> b.confirm("p", "t", f, 7) }, "result" to { b, f -> b.result("p", "sent", 5, f) },
            "session/wave" to { b, f -> b.wave(WaveStep(false, defender = "unlisted"), "preview", f) },
        )
        for ((name, call) in calls) FakeService { _, _ -> Act.Die }.use { service ->
            for (format in Format.entries) assertThrows(Fault::class.java) { call(service.bridge(), Frame(ByteArray(9), 81_234_567, device, format)) } // the answer is not the matter here
            assertEquals(name, listOf("recorder", "screencap", "reduced", "png").map { mapOf("bytes" to 9L, "format" to it, "stamp" to 81_234_567_000_000L) }, service.seen.flatMap { it.heads })
            // a picture that does not say how it was made: no request at all, also when another one of the same request does
            val f = assertThrows(Fault::class.java) { call(service.bridge(), Frame(ByteArray(9), 81_234_568, device, null)) }
            assertEquals(listOf(Fault.Kind.PHONE, "no_format"), listOf(f.kind, f.code))
            assertEquals("no_format", assertThrows(Fault::class.java) { service.bridge().plan(listOf(frame(), Frame(ByteArray(9), 6, device, null))) }.code)
            assertEquals(Format.entries.size, service.seen.size)
        }
    }

    @Test
    fun `one connection serves all calls`() {
        val scene = recorded("preview")
        FakeService { i, _ -> Act.Answer(200, scene[i].answer) }.use { service ->
            val b = service.bridge()
            b.start(Settings())
            b.plan(listOf(frame()))
            b.plan("f1", device, listOf("x"))
            b.ticket("p")
            confirm(b)
            b.result("p", "sent", 5, frame())
            assertEquals(setOf(1), service.seen.map { it.connection }.toSet())
        }
    }

    @Test
    fun `only go true is a GO`() {
        FakeService { _, _ -> Act.Answer(200, go.answer) }.use { assertEquals(go.fields.text("plan"), confirm(it.bridge()).plan) }
        for ((old, new) in listOf(
            "\"go\": true" to "\"go\": false", "\"go\": true" to "\"go\": \"true\"", "\"go\": true" to "\"go\": 1", "\"go\": true" to "\"go\": null", "\"go\": true, " to "",
            "\"touch_within_ms\"" to "\"x\"", "\"touch_within_ms\": " to "\"touch_within_ms\": -", "\"path\": [\"" to "\"path\": [\"9,9\", \"", "\"go\": true" to "\"go\": true, \"go\": true",
        )) assertEquals(old + new, "broken_answer", fault(Act.Answer(200, go.replace(old, new).answer), call = ::confirm).code)
        val both = go.replace("\"go\": true", "\"go\": true, \"refused\": {\"code\": \"x\", \"text\": \"no\", \"cells\": [\"1,2\"], \"again\": \"look\"}")
        val f = fault(Act.Answer(200, both.answer), call = ::confirm)
        assertEquals(listOf(Fault.Kind.REFUSED, "x", listOf(Cell(1, 2))), listOf(f.kind, f.code, f.cells))
    }

    @Test
    fun `a touch list that is not one drag over the path is refused`() {
        // path 2,1 > 3,1 > 3,2 as fast-hold would play it, with one point for each half cell
        val good = "[0,\"d\",450,1510],[8,\"m\",540,1510],[16,\"m\",630,1510],[24,\"m\",630,1510],[32,\"m\",630,1600],[40,\"m\",630,1690],[48,\"u\"]"
        fun read(events: String, ms: Int = 48, path: String = "\"2,1\",\"3,1\",\"3,2\"") =
            Answers.go(Fields.of(Json.parse("""{"go":true,"plan":"p","path":[$path],"touch":{"profile":"fast-hold","ms":$ms,"events":[$events]},"touch_within_ms":5}"""), "answer"))
        assertEquals(7, read(good).events.size)
        assertEquals(TouchEvent(48, 'u'), read(good.replace("\"u\"", "\"u\",null,null")).events.last()) // as the service writes it
        for ((what, events) in mapOf(
            "two DOWN" to good.replace("8,\"m\"", "8,\"d\""), "no DOWN" to good.replace("\"d\"", "\"m\""), "no UP" to good.substringBeforeLast(","), "an UP in the middle" to good.replace("[24,\"m\",630,1510]", "[24,\"u\"]"),
            "time goes back" to good.replace("[40", "[30"), "starts late" to good.replace("[0,", "[1,"), "another start" to good.replace("450,1510", "270,1510"), "another cell" to good.replace("630,1690]", "630,1330]"),
            "a point off the board" to good.replace("540,1510", "540,1200"), "a point above the board, on the line of a column" to good.replace("540,1510", "450,1200"), "a point beside the line" to good.replace("540,1510", "540,1520"), "a skipped corner" to good.replace("630,1510", "600,1510"),
            "a place for the UP" to good.replace("\"u\"", "\"u\",630,1690"), "a text for a number" to good.replace("540", "\"540\""), "nothing" to "", "another kind" to good.replace("8,\"m\"", "8,\"x\""),
        )) assertThrows(what, Broken::class.java) { read(events) }
        assertThrows(Broken::class.java) { read(good, ms = 47) }
        assertThrows(Broken::class.java) { read(good.replace("[48", "[5001"), ms = 5001) }
        for (path in listOf("\"2,1\"", "\"2,1\",\"3,2\"", "\"2,1\",\"3,1\"", "\"2,1\",\"3,1\",\"3,5\"", "2,1")) assertThrows(path, Broken::class.java) { read(good, path = path) }
    }

    @Test
    fun `every recorded answer is read`() {
        val names = listOf("preview", "auto", "auto_bar_ended", "auto_bar_unreadable", "auto_board_same", "auto_text", "auto_refused", "board_changed", "too_old", "not_sent", "uncertain", "full_bar", "no_alternative", "marks", "arena", "enemy_read", "enemy_offer", "enemy_stop_icon", "enemy_text", "enemy_text_icon",
            "enemy_bar_ended", "enemy_bar_unknown", "enemy_not_same", "enemy_kept", "auto_again", "auto_again_end", "auto_again_slow", "first_live", "enemy_off", "enemy_off_arena", "rules", "rules_open", "rules_more",
            "use_lost", "use_late", "use_shield", "use_step", "use_over", "use_owed", "use_next", "use_raw", "icon_crest", "icon_words",
        )
        for (row in names.flatMap(::recorded)) {
            if (row.status == 0) continue // a request without an answer (issue #138)
            val a = row.fields
            if (a.has("refused")) continue
            when (row.call) {
                "session/start" -> assertEquals(3000, Answers.started(a, enemyRead = "enemy_read" !in row.request).captureAgeMs) // only OFF is said, and only OFF comes back
                "session/wave" -> Answers.stepped(a)
                "session/rules" -> Answers.ruled(a)
                "plan" -> if (Answers.need(a) == null) assertTrue(Answers.plan(a, "f0").path.size > 5)
                "confirm" -> assertTrue(Answers.go(a).touchWithinMs in 1..3000)
                "result" -> Answers.judged(a)
            }
        }
    }

    @Test
    fun `a time-out for each call`() {
        val calls = mapOf<String, Pair<Limits, (Bridge) -> Any?>>(
            "session/start" to (Limits(900, session = 100) to { it.start(Settings()) }), "session/wave" to (Limits(900, session = 100) to { it.wave(WaveStep(true), "preview", null) }),
            "session/stop" to (Limits(900, session = 100) to { it.stop() }), "plan" to (Limits(900, plan = 100) to { it.plan(listOf(frame())) }), "ticket" to (Limits(900, ticket = 100) to { it.ticket("p") }),
            "confirm" to (Limits(900, confirm = 100) to ::confirm), "result" to (Limits(900, result = 100) to { it.result("p", "sent", 1, frame()) }),
        )
        // With a picture the limit is 1 s, and 1 s has 20 polls of Stop at most. The limit for a wave step without a picture is hours here: with that one the polls end the call.
        var polls = 0
        assertEquals("timeout", fault(Act.Silence, limits = Limits(900, session = 20_000_000, read = 100)) { it.wave(WaveStep(false, defender = "unlisted"), "preview", frame()) { ++polls > 100 } }.code)
        for ((name, c) in calls) {
            val f = fault(Act.Silence, limits = c.first, call = c.second)
            assertEquals(name, listOf(Fault.Kind.LOST, "timeout", "The PC does not answer ($name)"), listOf(f.kind, f.code, f.text))
        }
    }

    @Test
    fun `the time-outs are those of the design`() {
        val l = Limits()
        assertEquals(listOf(1_000, 5_000, 40_000, 2_500, 10_000), listOf(l.connect, l.session, l.plan, l.confirm, l.result))
        assertEquals("the read of the arena: the service reads the text of the screen first", 15_000, l.read)
    }

    @Test
    fun `a late GO has no reader, and the next call does not get it`() {
        val release = CountDownLatch(1)
        FakeService { i, _ -> if (i == 0) Act.Late(go.answer, release) else Act.Answer(200, """{"ticket":"new"}""") }.use { service ->
            val b = service.bridge(Limits(2_900, confirm = 100, ticket = 20_000))
            assertEquals("timeout", assertThrows(Fault::class.java) { confirm(b) }.code)
            release.countDown()
            service.lateDone.await()
            assertEquals("new", b.ticket("p"))
            assertEquals(listOf("confirm", "ticket"), service.calls)
            assertEquals(listOf(1, 2), service.seen.map { it.connection }) // the cut connection is never used again
        }
    }

    @Test
    fun `a service that dies is no answer and no second request`() {
        for (act in listOf(Act.Die, Act.DieInAnswer(go.answer))) {
            FakeService { i, _ -> if (i == 0) act else Act.Answer(200, go.answer) }.use { service ->
                assertEquals(Fault.Kind.LOST, assertThrows(Fault::class.java) { confirm(service.bridge()) }.kind)
                assertEquals(listOf("confirm"), service.calls)
            }
        }
        // the same on a connection that has served a call before: the platform must not send the request again
        FakeService { i, _ -> if (i == 0) Act.Answer(200, """{"ticket":"t"}""") else if (i == 1) Act.Die else Act.Answer(200, go.answer) }.use { service ->
            val b = service.bridge()
            b.ticket("p")
            assertThrows(Fault::class.java) { confirm(b) }
            assertEquals(listOf("ticket", "confirm"), service.calls)
        }
        FakeService(dieBeforeBody = 0) { _, _ -> Act.Answer(200, go.answer) }.use { service ->
            assertEquals(Fault.Kind.LOST, assertThrows(Fault::class.java) { confirm(service.bridge()) }.kind)
            assertTrue(service.seen.isEmpty())
        }
        val closed = FakeService { _, _ -> Act.Die }.also { it.close() }
        assertEquals("no_connection", assertThrows(Fault::class.java) { confirm(closed.bridge()) }.code)
    }

    @Test
    fun `what the status of the answer means`() {
        for ((status, kind) in listOf(400 to Fault.Kind.REJECTED, 401 to Fault.Kind.REJECTED, 404 to Fault.Kind.REJECTED, 413 to Fault.Kind.REJECTED, 500 to Fault.Kind.LOST, 302 to Fault.Kind.LOST)) {
            val f = fault(Act.Answer(status, """{"error":"why"}"""), call = ::confirm)
            assertEquals("$status", kind, f.kind)
            if (status != 401) assertEquals("why", f.text)
        }
        assertEquals("The PC refuses the token", fault(Act.Answer(401, """{"error":"token"}"""), call = ::confirm).text)
        for (status in listOf(400, 500, 302)) fault(Act.Answer(status, go.answer), call = ::confirm) // a GO with another status is no GO
        for (body in listOf("", "[]", "null", "{}", "<html>", "x".repeat(1_100_000), go.answer + go.answer)) assertEquals("broken_answer", fault(Act.Answer(200, body), call = ::confirm).code)
    }

    @Test
    fun `stop cuts a call that waits`() {
        val came = CountDownLatch(1)
        FakeService { _, _ -> came.countDown(); Act.Silence }.use { service ->
            val f = assertThrows(Fault::class.java) { service.bridge().plan(listOf(frame())) { came.count == 0L } }
            assertEquals(Fault.Kind.STOPPED, f.kind)
        }
    }

    @Test
    fun `stop cuts an answer that stops in the middle`() {
        val sent = CountDownLatch(1)
        FakeService { _, _ -> Act.StopInAnswer(go.answer, sent) }.use { service ->
            var polls = 0
            // The limit is hours: only the cut can end this call. Some polls after the half body the reader is inside its read.
            val f = assertThrows(Fault::class.java) { service.bridge(Limits(20_000, confirm = 20_000_000)).confirm("p", "t", frame(), 7) { sent.count == 0L && ++polls > 4 } }
            assertEquals(Fault.Kind.STOPPED, f.kind)
        }
    }

    @Test
    fun `a long refusal starts with its part for the app`() {
        val row = rows("plan", "arena").first()
        val f = fault(Act.Answer(200, row.answer)) { it.plan(listOf(frame())) }
        assertTrue(f.text, f.text.startsWith("In the app: close the dialog of the enemy, then make the wave step") && "settled battle screen. read_defender" in f.text && f.text.length == 300)
        assertEquals("x".repeat(299) + "…", fault(Act.Answer(400, "{\"error\":\"${"x".repeat(400)}\"}")) { it.stop() }.text)
    }

    @Test
    fun `what the service does not know about the enemy - its words of today, in the refusal and in the warning of a plan`() {
        fun enemies(scene: String) = recorded(scene).filter { it.call == "plan" }.map { row ->
            val f = FakeService { _, _ -> Act.Answer(200, row.answer) }.use { service -> runCatching { service.bridge().plan(listOf(frame())) } }
            f.fold({ it.first!!.enemy }, { (it as Fault).enemy })
        }
        fun said(scene: String) = enemies(scene).map { e -> e?.let { it.label to it.rule } }
        val unnamed = "unknown" to emptyMap<String, String>()
        assertEquals(listOf(unnamed, null, unnamed), said("enemy_read"))
        assertEquals(listOf("combo_floor:5" to mapOf("--total-combos" to "5+"), null, "combo_floor:5" to mapOf("--total-combos" to "5+")), said("enemy_offer"))
        assertEquals(List(2) { "time_cut+combo_floor:6@side" to mapOf("--total-combos" to "6+") }, said("enemy_stop_icon"))
        assertEquals("the arena: no label, the text must be read", listOf(null to emptyMap<String, String>(), null, null to emptyMap(), null), said("enemy_text"))
        assertEquals("a refusal for another reason asks nothing, and the plan after the step back to preview asks again", listOf(null, unnamed), said("auto_text").takeLast(2))
        // issue #187: which question is open, and if the PC always stops for this icon. Only a refusal says it. The warning of a plan does not
        fun asks(scene: String) = enemies(scene).map { e -> e?.let { it.asks to it.stop } }
        val (stops, rule) = Pair("icon_stops" to true, "icon_uncovered" to false)
        assertEquals(listOf(stops, stops, stops, rule, rule, rule, stops), asks("icon_words"))
        assertEquals("a plan in preview", listOf(null to null, null), asks("use_shield"))
        assertEquals("the refusal of an older service", listOf(null to null, null, null to null), asks("enemy_read"))
    }

    @Test
    fun `other words about the enemy are no offer`() {
        val good = "the enemy icon reads `clear_all:w+combo_floor:6@side` (its rule: --clear-all=w --total-combos=6+) and the flags of this wave do not cover it: read the enemy text and set the flags"
        Answers.icon(good)!!.let { assertEquals("clear_all:w+combo_floor:6@side" to mapOf("--clear-all" to "w", "--total-combos" to "6+"), it.label to it.rule) }
        for ((old, new) in listOf(
            "the enemy icon reads" to "The enemy icon reads", "the enemy" to "x the enemy", "`clear_all" to "clear_all", "do not cover it" to "cover it", "--clear-all=w" to "--clear-all", "--clear-all=w" to "clear-all=w",
            "--clear-all=w" to "--clear-all=w=f", "--clear-all=w" to "--total-combos=5+", "(its rule: " to "(its rules: ",
        )) assertNull("$old > $new", Answers.icon(good.replace(old, new)))
        assertNull(Answers.enemy(Fields.of(mapOf("code" to "auto_stopped"), "refused"), good))
        // the text for the screen is cut, with its part for the app first: the offer comes from the whole text
        val long = "$good. ${"y".repeat(300)} In the app: look"
        val f = fault(Act.Answer(200, """{"refused":{"code":"enemy_rule","text":"$long","cells":[],"again":"look"},"auto":null}""")) { it.plan(listOf(frame())) }
        assertTrue(f.text, f.text.startsWith("In the app: look the enemy icon reads") && f.text.length == 300)
        assertEquals("clear_all:w+combo_floor:6@side", f.enemy!!.label)
    }

    @Test
    fun `the answer of a wave step has the rules of the wave`() {
        val row = recorded("enemy_offer").first { it.call == "session/wave" }
        FakeService { _, _ -> Act.Answer(200, row.answer) }.use { assertEquals(mapOf("--total-combos" to "5+"), it.bridge().wave(WaveStep(false), "preview", null).flags) }
        for ((old, new) in listOf("\"flags\": {" to "\"x\": {", "\"5+\"" to "5", "{\"--total-combos\": \"5+\"}" to "null")) assertEquals(new, "broken_answer", fault(Act.Answer(200, row.replace(old, new).answer)) { it.wave(WaveStep(false), "preview", null) }.code)
    }

    // ---- the short texts of the answers, the wish for another capture, the kind without a live proof (work order 137)

    private val looks = "Something is in front of an enemy HP bar. Looking again."
    private val maybe = "The enemy may be another one. Look at the game."
    private val notSame = """{"go":false,"refused":{"code":"wave_not_same","phone":"$maybe","text":"the enemy is not surely the one of the last frame","cells":[],"again":"fresh_frame"},""" +
        """"auto":{"may_continue":false,"reason":"confirm was refused: wave_not_same","code":"wave_not_same","phone":"$maybe"},"again":{"code":"bar_hidden","phone":"$looks","after_ms":400,"try":1,"of":5}}"""

    private fun String.with(old: String, new: String) = replace(old, new).also { check(it != this) { "`$old` is not in the answer" } }

    @Test
    fun `a refusal brings the short text of the service, and its wish for another capture when it has one`() {
        val f = fault(Act.Answer(200, notSame), call = ::confirm)
        assertEquals(listOf(Fault.Kind.REFUSED, "wave_not_same", "fresh_frame", maybe, Again("bar_hidden", looks, 400, 1, 5)), listOf(f.kind, f.code, f.again, f.phone, f.retry))
        val plain = fault(Act.Answer(200, """{"refused":{"code":"x","text":"no","cells":[],"again":"look"}}"""), call = ::confirm)
        assertEquals("an answer without them, as before work order 130", listOf(null, null), listOf(plain.phone, plain.retry))
        // the short text is one line for the bar: no line feed, no empty text, and never longer than the bar can show
        fun phone(text: String) = fault(Act.Answer(200, notSame.with("\"phone\":\"$maybe\",\"text\"", "\"phone\":$text,\"text\"")), call = ::confirm)
        assertEquals("Two lines", phone("\"Two\\n lines \"").phone)
        assertNull(phone("\"  \"").phone)
        assertNull(phone("null").phone)
        assertEquals(listOf(120, true), phone("\"${"x".repeat(500)}\"").phone!!.let { listOf(it.length, it.endsWith("\u2026")) })
        assertEquals("broken_answer", phone("7").code)
        // Review 137, L4: a character that shows nothing is no text (control and format characters, each separator, half of a pair). A row of them is ONE blank, and a text of them only is no
        // text: then the bar has the text of the app for the code, not an empty line in its place
        assertEquals("A B C D E", phone("\"A\\u0000B\\u2028C\\u0085\\u202eD\\u200b\\u00a0E\"").phone)
        for (nothing in listOf("\\u0000\\u0007", "\\u200b\\u202e\\ufeff", "\\u2028\\u2029\\u0085\\u00a0", "\\ud800", " \\t\\u200d ")) assertNull(nothing, phone("\"$nothing\"").phone)
        assertEquals("a sign of two halves is a sign", "ok \ud83d\ude00", phone("\"ok \\ud83d\\ude00\"").phone)
        assertEquals("the cut never leaves half of it", "x".repeat(118) + "\u2026", phone("\"${"x".repeat(118)}\\ud83d\\ude00yyy\"").phone)
        // a wish that is not as the protocol says is no wish and no refusal: nobody knows what the service means
        for ((old, new) in listOf(
            "\"after_ms\":400" to "\"after_ms\":-1", "\"after_ms\":400" to "\"after_ms\":5001", "\"after_ms\":400" to "\"after_ms\":\"400\"", "\"after_ms\":400," to "", "\"try\":1," to "", "\"try\":1" to "\"try\":0",
            ",\"of\":5" to "", "\"of\":5" to "\"of\":0", "\"code\":\"bar_hidden\"," to "", "\"code\":\"bar_hidden\"" to "\"code\":\"Bar hidden\"", "\"again\":{" to "\"again\":[],\"x\":{",
        )) assertEquals(old + new, "broken_answer", fault(Act.Answer(200, notSame.with(old, new)), call = ::confirm).code)
    }

    @Test
    fun `a result that waits says why, and the stop of auto has its code and its short text`() {
        fun judged(text: String) = Answers.judged(Fields.of(Json.parse(text), "answer"))
        val waits = """{"wave":"unknown","sub_wave":"unknown","settled":false,"board_changed":null,"why":["the enemy is not clear"],"again_ms":400,""" +
            """"again":{"code":"bar_hidden","phone":"$looks","after_ms":400,"try":1,"of":3},"auto":{"may_continue":false,"reason":"the enemy is not clear: send another frame","code":"bar_hidden","phone":"$looks"}}"""
        val said = judged(waits)
        assertEquals(listOf(400, Again("bar_hidden", looks, 400, 1, 3), Auto(false, "the enemy is not clear: send another frame", "bar_hidden", looks)), listOf(said.againMs, said.again, said.auto))
        val moves = judged(waits.with("\"code\":\"bar_hidden\",\"phone\":\"$looks\",\"after_ms\":400,\"try\":1,\"of\":3", "\"code\":\"board_moves\",\"phone\":\"The board still moves.\",\"after_ms\":1050"))
        assertEquals("a board that still moves has no number of tries", Again("board_moves", "The board still moves.", 1050, null, null), moves.again)
        assertNull("a service that does not say why", judged(waits.with("\"again\":{", "\"x\":{")).again)
        val full = "The enemy HP bar is still full. No damage: tap Auto. A NEW enemy: tap Next wave."
        val stopped = judged("""{"wave":"same","sub_wave":"unknown","settled":true,"board_changed":true,"why":["x"],"auto":{"may_continue":false,"reason":"the enemy HP bar is unknown: x","code":"no_damage","phone":"$full"}}""")
        assertEquals(listOf(null, Auto(false, "the enemy HP bar is unknown: x", "no_damage", full)), listOf(stopped.again, stopped.auto))
        // a code that is no code is no code: the app then decides as for a stop without one
        val odd = judged("""{"wave":"same","sub_wave":"same","settled":true,"why":[],"auto":{"may_continue":false,"reason":"x","code":"The team HP is low"}}""")
        assertEquals(Auto(false, "x", null, null), odd.auto)
        assertEquals("as before work order 130", Auto(true, null), judged("""{"wave":"same","sub_wave":"same","settled":true,"why":[],"auto":{"may_continue":true,"reason":null}}""").auto)
    }

    @Test
    fun `a plan names the kind of board that no live wave has proven, and a wish for more pictures has its short text`() {
        fun kind(value: String) = Answers.plan(plan.replace("\"auto\": null", "\"first_live_kind\": $value, \"auto\": null").fields, "f0")
        assertEquals(listOf("sticky+lock_glow", "First live use (sticky+lock_glow): look at the path before Go"), kind("\"sticky+lock_glow\"").let { listOf(it.firstLiveKind, it.caution) })
        assertEquals("glass_under_go_end", kind("\"glass_under_go_end\"").firstLiveKind)
        assertEquals(listOf(null, null), Answers.plan(plan.fields, "f0").let { listOf(it.firstLiveKind, it.caution) })
        for (bad in listOf("\"\"", "\"Sticky runes\"", "\"sticky+\"", "\"+sticky\"", "7", "[\"sticky\"]", "true")) assertThrows(bad, Broken::class.java) { kind(bad) }
        val need = Answers.need(Fields.of(Json.parse("""{"need":{"frames":3,"gap_ms":400,"code":"bar_hidden","phone":"$looks","why":"x"},"auto":null}"""), "answer"))!!
        assertEquals(listOf(3, 400, looks), listOf(need.frames, need.gapMs, need.phone))
        assertNull(Answers.need(Fields.of(Json.parse(recorded("marks")[1].answer), "answer"))!!.phone)
    }

    @Test
    fun `a request that is too long is not sent`() {
        FakeService { _, _ -> Act.Die }.use { service ->
            assertEquals("too_long", assertThrows(Fault::class.java) { service.bridge().start(Settings(stage = "x".repeat(17_000))) }.code)
            assertTrue(service.seen.isEmpty())
        }
    }

    /** The guard of [FakeService] itself (work order 151): a worker in a loop of the calls without a body ends too (review 153 round 2, L12). */
    @Test
    @Connections(5)
    fun `a loop of calls ends the test and each thread that waits in a call - also in health, which has no body`() {
        val service = FakeService(get = { Act.Die }) { _, _ -> Act.Die }
        val bridge = service.bridge()
        var ended = ""
        var stop = false // the brake: without the interrupt the worker would go on beside the next tests
        val worker = kotlin.concurrent.thread(isDaemon = true) {
            while (!stop) try {
                bridge.options()
            } catch (_: Fault) {
                // no connection: again
            } catch (_: InterruptedException) {
                ended = "interrupt"
                break
            }
        }
        try {
            worker.join(10_000)
        } catch (_: InterruptedException) {
            // the thread of the test gets it too
        }
        assertTrue(assertThrows(AssertionError::class.java) { service.close() }.message!!.startsWith("A loop: more than 5 connections"))
        worker.join(5_000)
        stop = true
        assertEquals("interrupt", ended)
    }

    /** Issue #189: each test left its connections behind, on the port of its service for 30 s and in the platform for 5 to 10 s. On the second machine all tests together came near the bound. */
    @Test
    fun `a service that has ended leaves no connection behind`() {
        fun open() = File("/dev/fd").list()?.size ?: 0 // Windows has no such folder: there only the port is looked at
        val before = open()
        repeat(20) {
            val service = FakeService { _, _ -> Act.Answer(200, plan.answer) }
            service.use { it.bridge().plan(listOf(frame())) }
            ServerSocket().use { next ->
                next.reuseAddress = false // then a Mac refuses a port with an ended connection
                next.bind(InetSocketAddress("127.0.0.1", service.port))
            }
        }
        assertTrue("${open() - before} more open files after 20 services", open() - before < 10)
    }

    @Test
    fun `the server settings are checked and do not show the token`() {
        for (bad in listOf<() -> Any>({ Server("", 1, TOKEN) }, { Server("10.0.0.1", 0, TOKEN) }, { Server("10.0.0.1", 1, "short") }, { Server("10.0.0.1", 1, "$TOKEN\r\nX: y") })) assertThrows(IllegalArgumentException::class.java) { bad() }
        assertFalse(Server("10.0.0.1", 1, TOKEN).toString().contains(TOKEN))
        // the token goes only to this machine or to a private network
        for (good in listOf("127.0.0.1", "10.0.0.1", "192.168.1.5") + listOf("172.16", "172.31", "100.64", "100.127").map { "$it.0.1" }) Server(good, 1, TOKEN)
        for (bad in listOf("8.8.8.8", "0.0.0.0", "localhost", "pc.example.com", "10.0.0", "10.0.0.1.example.com", "10.0.0.1/x", "user@10.0.0.1", "10.0.0.1 ", "010.0.0.1", "::1") + listOf("172.15", "172.32", "100.63", "100.128", "192.169", "10.256").map { "$it.0.1" })
            assertThrows(bad, IllegalArgumentException::class.java) { Server(bad, 1, TOKEN) }
    }
}
