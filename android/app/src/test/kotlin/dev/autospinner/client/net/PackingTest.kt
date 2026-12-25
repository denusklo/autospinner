package dev.autospinner.client.net

import org.junit.Assert.assertArrayEquals
import org.junit.Assert.assertEquals
import org.junit.Assert.assertNull
import org.junit.Assert.assertThrows
import org.junit.Assert.assertTrue
import org.junit.Test
import java.io.File
import java.security.MessageDigest
import java.util.zip.Deflater
import java.util.zip.Inflater

/**
 * Work order 147: a picture goes packed, and as a difference to a picture that the service surely has. Round 2: a request without an answer does not cost these pictures, and its own pictures are bases
 * that are not sure. What the service does with the bytes is in bridge/test_bridge_frames.py.
 */
class PackingTest {
    private val device = Device(true, true, "1080x2340")

    /** A picture of the size of the recorder: stripes, with [mark] in some of them (it packs well, and two marks give two pictures). */
    private fun picture(mark: Int, format: Format? = Format.RECORDER) = Frame(ByteArray(Packing.WHOLE) { i -> (if (i % 4096 < 64) mark else i / 4096).toByte() }, 5L + mark, device, format)

    private fun noise(seed: Int) = Frame(ByteArray(Packing.WHOLE).also { java.util.Random(seed.toLong()).nextBytes(it) }, 5, device, Format.RECORDER)

    /** What the service does (bridge/frames.py, `unpack`): at most the size of the format, one whole stream, the base, then the SHA-256. */
    private fun rebuilt(w: Wired, base: ByteArray?): ByteArray {
        val inflater = Inflater()
        inflater.setInput(w.body)
        val out = ByteArray(Packing.WHOLE + 1)
        var size = 0
        while (!inflater.finished() && size < out.size) size += inflater.inflate(out, size, out.size - size).also { check(it > 0 || inflater.finished()) }
        assertTrue("one whole stream and nothing behind it", inflater.finished() && inflater.remaining == 0)
        assertEquals(Packing.WHOLE, size)
        val whole = ByteArray(Packing.WHOLE) { (out[it].toInt() xor (base?.get(it)?.toInt() ?: 0)).toByte() }
        assertEquals(w.head["sha256"], MessageDigest.getInstance("SHA-256").digest(whole).joinToString("") { "%02x".format(it) })
        return whole
    }

    private fun Packing.wire(f: Frame) = wire(f, f.format!!, f.takenMs * 1_000_000)

    @Test
    fun `a picture of the recorder goes packed, with the hash of the whole picture`() {
        val a = picture(1)
        val w = Packing().wire(a)
        assertEquals(setOf("bytes", "format", "stamp", "packed", "sha256"), w.head.keys)
        assertEquals(listOf(w.body.size, "recorder", 6_000_000L, true), listOf(w.head["bytes"], w.head["format"], w.head["stamp"], w.head["packed"]))
        assertTrue(w.body.size < a.bytes.size / 10)
        assertArrayEquals(a.bytes, rebuilt(w, null))
    }

    @Test
    fun `every other picture goes as it is`() {
        val packing = Packing()
        val plain = setOf("bytes", "format", "stamp")
        for (f in listOf(Frame(ByteArray(50) { 7 }, 5, device, Format.RECORDER), Frame(ByteArray(Packing.WHOLE - 1), 5, device, Format.RECORDER), picture(1, Format.REDUCED), picture(1, Format.SCREENCAP), picture(1, Format.PNG))) {
            val w = packing.wire(f)
            assertEquals(plain, w.head.keys)
            assertTrue(w.body === f.bytes)
            packing.answered(listOf(f), listOf("f1"), null)
        }
        assertNull("and none of them is a base", packing.wire(picture(2)).head["base"])
        val random = noise(1)
        assertEquals("noise does not get smaller: it goes whole", plain, Packing().wire(random).head.keys)
    }

    @Test
    fun `a picture is the difference to the newest one that the service has read`() {
        val packing = Packing()
        val (a, b, c) = listOf(picture(1), picture(2), picture(3))
        assertNull("the service has nothing yet", packing.wire(a).head["base"])
        assertNull("no answer yet: the service has not said that it read the first one", packing.wire(b).head["base"])
        packing.answered(listOf(a), listOf("f1"), null)
        val second = packing.wire(b)
        assertEquals("f1", second.head["base"])
        assertArrayEquals(b.bytes, rebuilt(second, a.bytes))
        assertTrue("a difference is smaller than the picture alone", second.body.size < Packing().wire(b).body.size)
        packing.answered(listOf(b), listOf("f2"), null)
        val third = packing.wire(c)
        assertEquals("f2", third.head["base"])
        assertArrayEquals(c.bytes, rebuilt(third, b.bytes))
        // several pictures of one request: the service reads none of them before it has unpacked all, so each one is a difference to a picture of an EARLIER request
        assertEquals(listOf("f2", "f2"), listOf(picture(4), picture(5)).map { packing.wire(it).head["base"] })
    }

    @Test
    fun `a base counts only while fewer than four IDs came after it`() {
        val packing = Packing()
        val a = picture(1)
        packing.answered(listOf(a), listOf("f1"), null)
        // three more pictures that the service read, in refused requests: they are no bases of the app, and f1 is still one of the last four
        for (n in 2..4) {
            assertEquals("f1", packing.wire(picture(n)).head["base"])
            packing.answered(listOf(picture(n)), listOf("f$n"), "capture_too_old")
        }
        assertEquals("f1", packing.wire(picture(5)).head["base"])
        packing.answered(listOf(picture(5)), listOf("f5"), "capture_too_old")
        assertNull("the service has f2 to f5 now: f1 is gone there", packing.wire(picture(6)).head["base"])
    }

    @Test
    fun `a refused request gives no base, and a request without IDs can only end a base early`() {
        val packing = Packing()
        val a = picture(1)
        packing.answered(listOf(a), listOf("f1"), null)
        packing.answered(listOf(picture(2)), listOf("f2"), "wave_not_same") // read, then refused: the service has it, the app does not use it
        assertEquals("f1", packing.wire(picture(3)).head["base"])
        packing.answered(listOf(picture(3), picture(4)), listOf("f3"), "bad_frame") // the second one was never read
        assertNull("the service said that a base was wrong: nothing is a base", packing.wire(picture(5)).head["base"])
        packing.answered(listOf(picture(5)), listOf("f4"), null)
        assertEquals("f4", packing.wire(picture(6)).head["base"])
        // a refusal before the service looked at the picture has no IDs: each picture still counts as one
        for (n in 1..3) packing.answered(listOf(picture(10 + n)), null, "ticket")
        assertEquals("f4", packing.wire(picture(6)).head["base"])
        packing.answered(listOf(picture(14)), null, "ticket")
        assertNull(packing.wire(picture(6)).head["base"])
        // the next answer with IDs says where the service really is
        val b = picture(7)
        packing.answered(listOf(b), listOf("f5"), null)
        assertEquals("f5", packing.wire(picture(8)).head["base"])
    }

    @Test
    fun `IDs that are not those of the request, and a new session, leave no base`() {
        for (ids in listOf(listOf("f2", "f3"), listOf("f0"), listOf("7"), listOf("f1x"), listOf(""), listOf("f12345678901"))) {
            val packing = Packing()
            packing.answered(listOf(picture(1)), listOf("f1"), null)
            packing.answered(listOf(picture(2)), ids, null)
            assertNull(ids.toString(), packing.wire(picture(3)).head["base"])
        }
        val gap = Packing()
        gap.answered(listOf(picture(1), picture(2)), listOf("f1", "f3"), null)
        assertNull("IDs that do not follow each other", gap.wire(picture(3)).head["base"])
        val packing = Packing()
        packing.answered(listOf(picture(1)), listOf("f9"), null)
        packing.answered(listOf(picture(2)), listOf("f1"), null) // the service counts from one again: it is another session
        assertEquals("f1", packing.wire(picture(3)).head["base"])
        packing.forget()
        assertNull(packing.wire(picture(3)).head["base"])
    }

    @Test
    fun `a difference to another screen that is larger than the picture alone is not sent`() {
        val packing = Packing()
        packing.answered(listOf(noise(1)), listOf("f1"), null)
        val a = picture(1)
        val w = packing.wire(a) // picture xor noise is noise
        assertNull(w.head["base"])
        assertEquals(true, w.head["packed"])
        assertArrayEquals(a.bytes, rebuilt(w, null))
    }

    // ---- through the client

    private val plan = recorded("preview").first { it.call == "plan" }.answer
    private val refusedLive = """{"go":false,"refused":{"code":"capture_too_old","phone":"x","text":"too old","cells":[],"again":"fresh_frame"},"auto":null,"frame_ids":["f2"]}"""

    private fun heads(service: FakeService) = service.seen.map { r -> r.heads.map { it["base"] } }

    @Test
    fun `the live picture of a confirm is the difference to the planning picture, also after a refused live picture`() {
        assertTrue(plan.contains("\"frame_ids\": [\"f1\"]"))
        FakeService { i, _ -> Act.Answer(200, if (i == 0) plan else refusedLive) }.use { service ->
            val bridge = service.bridge()
            val (a, b, c) = listOf(picture(1), picture(2), picture(3))
            bridge.plan(listOf(a))
            assertEquals("capture_too_old", assertThrows(Fault::class.java) { bridge.confirm("p", "t", b, 7) }.code)
            assertThrows(Fault::class.java) { bridge.confirm("p", "t", c, 7) }
            assertEquals(listOf(listOf(null), listOf("f1"), listOf("f1")), heads(service))
            val (first, live) = service.seen.map { Wired(it.heads.single(), it.frames.single()) }
            assertArrayEquals(a.bytes, rebuilt(first, null))
            assertArrayEquals(b.bytes, rebuilt(live, a.bytes))
            assertTrue("the planning picture ${first.body.size}, the live picture ${live.body.size}", live.body.size < first.body.size)
        }
    }

    @Test
    fun `after an answer that is not usable the next picture goes alone`() {
        // An answer came, and it does not say what the service has: another status (also the 400 of a session that is gone), a text that is no answer. Nothing is a base, sure or not.
        val broken = listOf<Act>(
            Act.Answer(500, """{"error":"fault of the service: no touch"}"""), Act.Answer(400, """{"error":"frames: one live frame"}"""), Act.Answer(401, """{"error":"token"}"""), Act.Answer(200, "{"),
            Act.Answer(200, """{"frame_ids":[7]}"""), Act.DieInAnswer(plan), // the last one: the status line came, and the rest did not
        )
        for (act in broken) FakeService { i, r -> if (i == 2) act else Act.Answer(200, if (r.call == "plan") plan else started) }.use { service ->
            val bridge = service.bridge()
            bridge.start(Settings())
            bridge.plan(listOf(picture(1)))
            assertThrows(Fault::class.java) { bridge.confirm("p", "t", picture(2), 7) }
            bridge.plan(listOf(picture(3)))
            bridge.plan(listOf(picture(4)))
            assertEquals(act.toString(), listOf(listOf("f1"), listOf(null), listOf("f1")), heads(service).drop(2)) // the recorded answer always says f1
        }
    }

    // ---- round 2: a request without an answer

    private val started = recorded("preview").first { it.call == "session/start" }.answer

    /** A session in which each [call] gets no answer ([act]); every other call gets its recorded answer. By the name of the call, not by a count: a request that was cut can come late or never. */
    private fun without(call: String, limits: Limits = FakeService.SLOW, act: Act = Act.Die, test: (FakeService, Bridge) -> Unit) =
        FakeService { _, r -> if (r.call == call) act else Act.Answer(200, if (r.call == "plan") plan else if (r.call == "session/start") started else """{"ticket":"t"}""") }.use { service ->
            val bridge = service.bridge(limits)
            bridge.start(Settings())
            test(service, bridge)
        }

    @Test
    fun `a Go without an answer does not cost the planning picture`() {
        // The case of the owner (2026-12-25, 18:26): the confirm gets no answer, and the next plan is 1.1 MB again. The planning picture is still one of the last four of the service.
        val ends = listOf<Triple<String, Act, Limits>>(
            Triple("the service dies after the request", Act.Die, FakeService.SLOW),
            Triple("no answer in time", Act.Silence, Limits(900, session = 20_000, plan = 20_000, confirm = 100)),
        )
        for ((name, act, limits) in ends) without("confirm", limits, act) { service, bridge ->
            val (a, b, c) = listOf(picture(1), picture(2), picture(3))
            bridge.plan(listOf(a))
            assertEquals(name, Fault.Kind.LOST, assertThrows(Fault::class.java) { bridge.confirm("p", "t", b, 7) }.kind)
            bridge.plan(listOf(c))
            assertEquals(name, listOf(listOf(null), listOf("f1"), listOf("f1")), heads(service).drop(1))
            val next = service.seen.last().let { Wired(it.heads.single(), it.frames.single()) }
            assertArrayEquals("the difference to the PLANNING picture, not to the picture of the lost confirm", c.bytes, rebuilt(next, a.bytes))
            assertTrue("${next.body.size}", next.body.size < Packing().wire(c).body.size)
        }
        without("confirm") { service, bridge -> // Stop while the call waits: the request can be on its way, or not
            bridge.plan(listOf(picture(1)))
            assertEquals("stopped", assertThrows(Fault::class.java) { bridge.confirm("p", "t", picture(2), 7) { true } }.code)
            bridge.plan(listOf(picture(3)))
            assertEquals(listOf(listOf(null), listOf("f1")), service.seen.filter { it.call == "plan" }.map { r -> r.heads.map { it["base"] } })
        }
        without("ticket") { service, bridge -> // a ticket without an answer has no picture: nothing changes
            bridge.plan(listOf(picture(1)))
            assertThrows(Fault::class.java) { bridge.ticket("p") }
            bridge.plan(listOf(picture(3)))
            assertEquals(listOf(listOf(null), emptyList(), listOf("f1")), heads(service).drop(1))
        }
    }

    @Test
    fun `each picture of a request without an answer counts as one ID, so a sure base ends early and never late`() {
        val packing = Packing()
        val a = picture(1)
        packing.answered(listOf(a), listOf("f1"), null)
        for (n in 2..4) {
            assertEquals("f1", packing.wire(picture(n)).head["base"])
            packing.lost(listOf(picture(n))) // the service read it, or not
        }
        assertEquals("f1", packing.wire(picture(5)).head["base"])
        packing.lost(listOf(picture(5)))
        assertEquals("when the service read all four, f1 is gone there: only the first of them is left, and it is not sure", "f2", packing.wire(picture(6)).head["base"])
        packing.lost(listOf(picture(6)))
        assertNull(packing.wire(picture(7)).head["base"])
        // several pictures of one request count one by one
        val many = Packing()
        many.answered(listOf(a), listOf("f1"), null)
        many.lost(listOf(picture(2), picture(3), picture(4), Frame(ByteArray(50) { 7 }, 5, device, Format.RECORDER)))
        assertEquals("f1 is gone after four IDs; the newest picture of the request that is packed", "f4", many.wire(picture(9)).head["base"])
    }

    @Test
    fun `a picture of a request without an answer is named only when no sure one is left, with the ID that the service gives it`() {
        val (a, b, c) = listOf(picture(1), picture(2), picture(3))
        val first = Packing().also { it.started() }
        first.lost(listOf(a)) // the first plan of a session got no answer
        val second = first.wire(b)
        assertEquals("f1", second.head["base"])
        assertArrayEquals(b.bytes, rebuilt(second, a.bytes))
        first.answered(listOf(b), listOf("f2"), null) // the service had it
        assertEquals("a sure picture first", "f2", first.wire(c).head["base"])
        first.lost(listOf(c))
        assertEquals("f2", first.wire(picture(4)).head["base"])

        val unknown = Packing() // the app does not know the last ID of the service: a counted ID would be wrong, so no picture is named
        unknown.lost(listOf(a))
        assertNull(unknown.wire(b).head["base"])
        unknown.answered(listOf(b), null, null) // an answer without IDs: the count goes on, and it is not the ID of the service
        unknown.lost(listOf(c))
        assertNull(unknown.wire(picture(4)).head["base"])

        val twice = Packing().also { it.started() } // two requests without an answer: only the pictures of the first one have IDs that the app can know
        twice.lost(listOf(a))
        twice.lost(listOf(b))
        assertEquals("f1", twice.wire(c).head["base"])
        assertArrayEquals(c.bytes, rebuilt(twice.wire(c), a.bytes))

        val other = Packing().also { it.started() } // a picture that is not packed is no base, sure or not
        other.lost(listOf(Frame(ByteArray(50) { 7 }, 5, device, Format.RECORDER), picture(1, Format.PNG)))
        assertNull(other.wire(b).head["base"])
        val none = Packing().also { it.started() }
        none.lost(emptyList()) // a call without a picture
        none.lost(listOf(a))
        assertEquals("f1", none.wire(b).head["base"])
    }

    @Test
    fun `a wrong guess costs one refusal, then nothing is a base`() {
        val (a, b, c) = listOf(picture(1), picture(2), picture(3))
        for (code in listOf("base_gone", "bad_frame")) { // the request never came to the service: the service gives its ID to the next picture
            val packing = Packing().also { it.started() }
            packing.lost(listOf(a))
            assertEquals("f1", packing.wire(b).head["base"])
            packing.answered(listOf(b), listOf("f1"), code)
            assertNull(code, packing.wire(c).head["base"])
            packing.lost(listOf(c)) // and the next request without an answer is a guess of its own
            assertEquals(code, "f2", packing.wire(picture(4)).head["base"])
        }
        // The answer names a later ID than the guess (a request between the two came to the service): the guess is dropped all the same, and is not named a second time
        val later = Packing().also { it.started() }
        later.lost(listOf(a))
        later.lost(listOf(b))
        assertEquals("f1", later.wire(c).head["base"])
        later.answered(listOf(c), listOf("f2"), "base_gone")
        assertNull("f1 is still one of the last four, and the service said that it is wrong", later.wire(picture(4)).head["base"])
        // Another refusal that hides the wrong base (the service names one reason): the IDs of the answer say that f1 is a picture of THIS request, so it was never the lost one
        val hidden = Packing().also { it.started() }
        hidden.lost(listOf(a))
        hidden.answered(listOf(b), listOf("f1"), "old_frame")
        assertNull(hidden.wire(c).head["base"])
        // The ID of the guess belongs to another picture at the service (the lost request never came, a later one without an answer did): `bad_frame`
        val moved = Packing()
        moved.answered(listOf(a), listOf("f1"), null)
        moved.lost(listOf(b)) // the app counts f2 for it
        moved.lost(listOf(c)) // the service gave f2 to this one
        for (n in 3..5) moved.answered(listOf(picture(10 + n)), listOf("f$n"), "capture_too_old")
        assertEquals("f1 is gone, f2 is one of the last four and not sure", "f2", moved.wire(picture(20)).head["base"])
        moved.answered(listOf(picture(20)), listOf("f6"), "bad_frame")
        assertNull(moved.wire(picture(21)).head["base"])
    }

    @Test
    fun `a refused request gives no guess either`() {
        // The service says that it refused. The protocol does not say that it kept the picture (a refusal can come before the service read it): a guess here would cost a request each time it is wrong.
        for (code in listOf("unknown_rune", "shield_decision", "enemy_rule", "capture_too_old", "ticket", "plan_gone")) {
            val packing = Packing().also { it.started() }
            packing.answered(listOf(picture(1)), listOf("f1"), code)
            assertNull(code, packing.wire(picture(2)).head["base"])
            packing.answered(listOf(picture(2)), null, code)
            assertNull(code, packing.wire(picture(3)).head["base"])
        }
        // through the client: the first plan of a session is refused, and the service names its ID. The next plan goes alone
        val refusal = """{"refused":{"code":"unknown_rune","phone":"x","text":"t","cells":["4,1"],"again":"look"},"auto":null,"frame_ids":["f1"]}"""
        FakeService { _, r -> Act.Answer(200, if (r.call == "plan") refusal else started) }.use { service ->
            val bridge = service.bridge()
            bridge.start(Settings())
            assertEquals("unknown_rune", assertThrows(Fault::class.java) { bridge.plan(listOf(picture(1))) }.code)
            assertThrows(Fault::class.java) { bridge.plan(listOf(picture(2))) }
            assertEquals(listOf(listOf(null), listOf(null)), heads(service).drop(1))
        }
    }

    @Test
    fun `a picture that is not sure is named in at most four requests, and after its refusal never again`() {
        val packing = Packing().also { it.started() }
        packing.lost(listOf(picture(1)))
        var named = 0
        for (n in 2..9) {
            val base = packing.wire(picture(n)).head["base"] ?: break
            assertEquals("no later picture is named: its ID is not known", "f1", base)
            named++
            packing.lost(listOf(picture(n))) // no answer again
        }
        assertEquals(Packing.BASES, named)
        // through the client, with a service that refuses every base: one request for each call, each with another capture, and only the first one after the lost call names a base
        val gone = """{"refused":{"code":"base_gone","phone":"x","text":"t","cells":[],"again":"fresh_frame"},"auto":null,"frame_ids":["f1"]}"""
        FakeService { i, r -> if (r.call == "session/start") Act.Answer(200, started) else if (i == 1) Act.Die else Act.Answer(200, gone) }.use { service ->
            val bridge = service.bridge()
            bridge.start(Settings())
            assertEquals(Fault.Kind.LOST, assertThrows(Fault::class.java) { bridge.plan(listOf(picture(1))) }.kind)
            for (n in 2..6) assertEquals("base_gone", assertThrows(Fault::class.java) { bridge.plan(listOf(picture(n))) }.code)
            assertEquals("the client asks one time for each call", 7, service.seen.size)
            assertEquals(listOf(listOf(null), listOf("f1"), listOf(null), listOf(null), listOf(null), listOf(null)), heads(service).drop(1))
            assertEquals("no capture went twice", 6, service.seen.drop(1).map { it.heads.single()["sha256"] }.toSet().size)
        }
    }

    @Test
    fun `a call that got no connection changes nothing and is no guess`() {
        // No byte of such a request left the phone, so the service has exactly what it had: its pictures count as no ID (four counted IDs would end the base f1), and none of them is a base that is not
        // sure (the first one would be named `f2`).
        FakeService { _, r -> Act.Answer(200, if (r.call == "plan") plan else started) }.use { service ->
            val bridge = service.bridge()
            bridge.start(Settings())
            bridge.plan(listOf(picture(1)))
            service.down()
            assertThrows(Fault::class.java) { bridge.ticket("p") } // it uses up the connection that the platform kept open
            for (n in 2..5) assertEquals("no_connection", assertThrows(Fault::class.java) { bridge.plan(listOf(picture(n))) }.code)
            service.up()
            bridge.plan(listOf(picture(6)))
            assertEquals(listOf(listOf(null), listOf("f1")), heads(service).filter { it.isNotEmpty() })
        }
    }

    /** The folder `bridge` of the repository: the tests run in `android/app`. */
    private val bridge = generateSequence(File("").absoluteFile) { it.parentFile }.map { File(it, "bridge") }.first { File(it, "core.py").isFile }

    @Test
    @Suppress("UNCHECKED_CAST")
    fun `the rule names the bases of the file that the Python copy of the rule plays too`() {
        // Review 147, L3: every replay through the real service runs the Python copy of this rule (bridge/wire_table.py, `Phone`). Both play bridge/golden/base-rule.json, so the two can not drift apart.
        val cases = (Json.parse(File(bridge, "golden/base-rule.json").readText()) as Map<String, Any?>)["cases"] as List<Map<String, Any?>>
        assertTrue(cases.size >= 11)
        var mark = 0
        fun shots(count: Long) = List(count.toInt()) { picture(++mark) }
        for (case in cases) {
            val packing = Packing()
            for ((n, step) in (case["steps"] as List<List<Any?>>).withIndex()) when (step[0]) {
                "start" -> packing.started()
                "forget" -> packing.forget()
                "lost" -> packing.lost(shots(step[1] as Long))
                "answered" -> packing.answered(shots(step[1] as Long), step[2] as List<String>?, step[3] as String?)
                "base" -> assertEquals("${case["name"]}: step $n", step[1], packing.wire(picture(++mark)).head["base"])
                else -> throw AssertionError("a step that this test does not know: $step")
            }
        }
    }

    @Test
    fun `the numbers of the app are the numbers of the service`() {
        // Review 147, L3: the rule of the app in Python (bridge/wire_table.py) is tested against the service; this ties the Kotlin numbers to the same source.
        val bases = Regex("""(?m)^BASES = (\d+)\b""").find(File(bridge, "core.py").readText())!!.groupValues[1].toInt()
        assertEquals(bases, Packing.BASES)
        val (width, height, bytes) = Regex("""SIZES = \{'recorder': (\d+) \* (\d+) \* (\d+),""").find(File(bridge, "frames.py").readText())!!.destructured.toList().map(String::toInt)
        assertEquals(width * height * bytes, Packing.WHOLE)
        val table = File(bridge, "wire_table.py").readText()
        assertTrue("the Python copy of the rule has the same two numbers", table.contains("WHOLE, BASES, ALONE_LIKELY, BROKEN = frame_heads.SIZES['recorder'], ${Packing.BASES}, ${"%,d".format(java.util.Locale.ROOT, Packing.ALONE_LIKELY).replace(',', '_')}, ('base_gone', 'bad_frame')"))
    }

    @Test
    fun `a new session starts without a base`() {
        FakeService { _, r -> Act.Answer(200, if (r.call == "plan") plan else started) }.use { service ->
            val bridge = service.bridge()
            bridge.plan(listOf(picture(1)))
            bridge.start(Settings())
            bridge.plan(listOf(picture(2)))
            bridge.plan(listOf(picture(3)))
            assertEquals(listOf(listOf(null), listOf(null), listOf("f1")), heads(service).filter { it.isNotEmpty() })
        }
    }

    /**
     * Each level of the packing gives bytes that the service can build again. It also prints the time of the packing on this JVM, for the report (no time is asserted). WIRE_FRAMES names a folder with
     * pictures of the recorder (`*.raw`, 1,895,400 bytes) in the order of their names; without it the pictures of this file are used. The phone has another processor: the report says which factor it takes.
     */
    @Test
    fun `every level of the packing can be built again, and the time of the packing is printed`() {
        val files = System.getenv("WIRE_FRAMES")?.let { dir -> File(dir).listFiles { f -> f.name.endsWith(".raw") && f.length() == Packing.WHOLE.toLong() }?.sortedBy { it.name }?.take(40) }.orEmpty()
        val frames = if (files.size >= 2) files.map { Frame(it.readBytes(), 5, device, Format.RECORDER) } else List(4) { picture(it + 1) }
        for (level in listOf(Deflater.BEST_SPEED, 6)) {
            repeat(2) { round -> // the first round warms the JVM
                val alone = ArrayList<Pair<Int, Double>>()
                val difference = ArrayList<Pair<Int, Double>>()
                for ((base, f) in frames.zipWithNext()) {
                    val one = Packing(level)
                    var t = System.nanoTime()
                    val first = one.wire(f)
                    alone += first.body.size to (System.nanoTime() - t) / 1e6
                    one.answered(listOf(base), listOf("f1"), null)
                    t = System.nanoTime()
                    val second = one.wire(f)
                    if (second.head["base"] != null) difference += second.body.size to (System.nanoTime() - t) / 1e6
                    if (round == 0) {
                        assertArrayEquals(f.bytes, rebuilt(first, null))
                        assertArrayEquals(f.bytes, rebuilt(second, if (second.head["base"] == null) null else base.bytes))
                    }
                }
                fun line(name: String, rows: List<Pair<Int, Double>>) = if (rows.isEmpty()) "$name: none" else
                    "$name: ${rows.size} pictures, bytes median ${rows.map { it.first }.sorted()[rows.size / 2]} largest ${rows.maxOf { it.first }}, " +
                        "ms median ${"%.1f".format(rows.map { it.second }.sorted()[rows.size / 2])} largest ${"%.1f".format(rows.maxOf { it.second })}"
                if (round == 1) println("PACKING level $level (${if (files.size >= 2) "recorded pictures" else "pictures of the test"}) | ${line("alone", alone)} | ${line("difference to the picture before", difference)}")
            }
        }
    }
}
