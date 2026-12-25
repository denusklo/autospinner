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

/** Work order 147: a picture goes packed, and as a difference only to a picture that the service surely has. What the service does with the bytes is in bridge/test_bridge_frames.py. */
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
    fun `after a call without a usable answer the next picture goes alone`() {
        val broken = listOf<Act>(Act.Die, Act.Answer(500, """{"error":"fault of the service: no touch"}"""), Act.Answer(400, """{"error":"frames: one live frame"}"""), Act.Answer(200, "{"), Act.Answer(200, """{"frame_ids":[7]}"""))
        for (act in broken) FakeService { i, _ -> if (i == 1) act else Act.Answer(200, plan) }.use { service ->
            val bridge = service.bridge()
            bridge.plan(listOf(picture(1)))
            assertThrows(Fault::class.java) { bridge.confirm("p", "t", picture(2), 7) }
            bridge.plan(listOf(picture(3)))
            bridge.plan(listOf(picture(4)))
            assertEquals(act.toString(), listOf(listOf("f1"), listOf(null), listOf("f1")), heads(service).drop(1)) // the recorded answer always says f1
        }
    }

    @Test
    fun `a new session starts without a base`() {
        val started = recorded("preview").first { it.call == "session/start" }.answer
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
