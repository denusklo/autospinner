package dev.autospinner.client.net

import org.junit.Assert.assertEquals
import org.junit.Assert.assertFalse
import org.junit.Assert.assertNull
import org.junit.Assert.assertThrows
import org.junit.Assert.assertTrue
import org.junit.Rule
import org.junit.Test
import org.junit.rules.Timeout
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
        val names = listOf("preview", "auto", "auto_bar_ended", "auto_bar_unreadable", "auto_board_same", "auto_text", "auto_refused", "board_changed", "too_old", "not_sent", "uncertain", "full_bar", "no_alternative", "marks", "arena", "enemy_read", "enemy_offer", "enemy_stop_icon", "enemy_text", "enemy_text_icon")
        for (row in names.flatMap(::recorded)) {
            val a = row.fields
            if (a.has("refused")) continue
            when (row.call) {
                "session/start" -> assertEquals(3000, Answers.started(a).captureAgeMs)
                "session/wave" -> Answers.stepped(a)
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
        fun said(scene: String) = recorded(scene).filter { it.call == "plan" }.map { row ->
            val f = FakeService { _, _ -> Act.Answer(200, row.answer) }.use { service -> runCatching { service.bridge().plan(listOf(frame())) } }
            f.fold({ it.first!!.enemy }, { (it as Fault).enemy })
        }.map { e -> e?.let { it.label to it.rule } }
        val unnamed = "unknown" to emptyMap<String, String>()
        assertEquals(listOf(unnamed, null, unnamed), said("enemy_read"))
        assertEquals(listOf("combo_floor:5" to mapOf("--total-combos" to "5+"), null, "combo_floor:5" to mapOf("--total-combos" to "5+")), said("enemy_offer"))
        assertEquals(List(2) { "time_cut+combo_floor:6@side" to mapOf("--total-combos" to "6+") }, said("enemy_stop_icon"))
        assertEquals("the arena: no label, the text must be read", listOf(null to emptyMap<String, String>(), null, null to emptyMap(), null), said("enemy_text"))
        assertEquals("a refusal for another reason asks nothing, and the plan after the step back to preview asks again", listOf(null, unnamed), said("auto_text").takeLast(2))
    }

    @Test
    fun `other words about the enemy are no offer`() {
        val good = "the enemy icon reads `clear_all:w+combo_floor:6@side` (its rule: --clear-all=w --total-combos=6+) and the flags of this wave do not cover it: read the enemy text and set the flags"
        Answers.icon(good)!!.let { assertEquals("clear_all:w+combo_floor:6@side" to mapOf("--clear-all" to "w", "--total-combos" to "6+"), it.label to it.rule) }
        for ((old, new) in listOf(
            "the enemy icon reads" to "The enemy icon reads", "the enemy" to "x the enemy", "`clear_all" to "clear_all", "do not cover it" to "cover it", "--clear-all=w" to "--clear-all", "--clear-all=w" to "clear-all=w",
            "--clear-all=w" to "--clear-all=w=f", "--clear-all=w" to "--total-combos=5+", "(its rule: " to "(its rules: ",
        )) assertNull("$old > $new", Answers.icon(good.replace(old, new)))
        assertNull(Answers.enemy("auto_stopped", good))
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

    @Test
    fun `a request that is too long is not sent`() {
        FakeService { _, _ -> Act.Die }.use { service ->
            assertEquals("too_long", assertThrows(Fault::class.java) { service.bridge().start(Settings(stage = "x".repeat(17_000))) }.code)
            assertTrue(service.seen.isEmpty())
        }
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
