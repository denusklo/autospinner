package dev.autospinner.client

import org.junit.Assert.assertEquals
import org.junit.Assert.assertTrue
import org.junit.Test
import java.io.File
import java.lang.reflect.Modifier

class OverlayServiceTest {
    /** New issue 4 of order 129: the guard of the test screen reads the flag on its worker thread, directly before it lets the helper play. A write of the main thread must be seen there. */
    @Test
    fun `the flag that says that the overlay runs is read by more than one thread - it is volatile`() {
        val flag = OverlayService::class.java.getDeclaredField("running")
        assertEquals(Boolean::class.javaPrimitiveType, flag.type)
        assertTrue("`running` is not @Volatile", Modifier.isVolatile(flag.modifiers))
    }

    /** Issue #112. A tripwire on the source text too: the worker is counted before it starts, and its end is told also when it ends with an exception. `TrialTest` has the rule of the test screen (`Ways`). */
    @Test
    fun `the test screen hears of the worker of the overlay from before its start until its end`() {
        val source = generateSequence(File("").absoluteFile) { it.parentFile }.map { File(it, "android/app/src/main/kotlin/dev/autospinner/client/OverlayService.kt") }.first { it.isFile }.readText()
        val worker = source.substringAfter("o.open {").substringBefore("override fun").lines().map { it.substringBefore("//").trim() }.filter { it.isNotEmpty() }.joinToString(" ")
        assertTrue(worker, worker.startsWith("val ended = Ways.app.overlay() thread(name = \"turns\") { try { c.run() } finally { ended() } Handler(Looper.getMainLooper()).post(::stopSelf) }"))
    }

    /**
     * Review 137, M2. `OverlayService.onCreate` runs on no JVM: this is a tripwire on its source text, not a proof. What the keeper does with a line (only the helper line of a move, after
     * the UP, a failed write is lost in silence) is proven in `MovesTest`, with a log that is made as this one.
     */
    @Test
    fun `the log of the overlay goes to logcat and to the keeper of the helper line - one call for each line, with the private folder of the app and the phone clock`() {
        val source = generateSequence(File("").absoluteFile) { it.parentFile }.map { File(it, "android/app/src/main/kotlin/dev/autospinner/client/OverlayService.kt") }.first { it.isFile }.readText()
        val made = source.lines().single { "Client(Bridge(" in it }.trim()
        assertTrue(made, made.endsWith(""", PhoneClock, fingers) { Log.i("autospinner", it); Moves.keep({ filesDir }, it, PhoneClock) }"""))
        assertEquals("the one use", 1, Regex("Moves\\.").findAll(source.substringAfter("class OverlayService")).count())
    }
}
