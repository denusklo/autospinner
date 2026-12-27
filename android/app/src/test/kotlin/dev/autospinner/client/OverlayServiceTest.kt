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

    /** Issue #109. A tripwire on the source text: NO TOUCH reaches the finger only when these lines are as they are. What the app does with them is proven in `ClientTest`, `MovesTest` and `StoreTest`. */
    @Test
    fun `the overlay plays with the stored settings, and one Fingers sees the windows and stops the moves`() {
        val main = generateSequence(File("").absoluteFile) { it.parentFile }.map { File(it, "android/app/src/main/kotlin/dev/autospinner/client") }.first { it.isDirectory }
        val service = File(main, "OverlayService.kt").readText().substringAfter("override fun onCreate()").substringBefore("override fun").lines().map { it.substringBefore("//").trim() }
        for (line in listOf("val store = Store(this)", "val form = store.read()", "val fingers = Fingers(PhoneClock)", "val o = Overlay(this, fingers, onTap = { c.tap(it) })")) assertEquals(line, 1, service.count { it == line })
        assertEquals("the settings are made at one place", listOf(1, 1), listOf(service.count { "Form(" in it || "form =" in it }, service.count { "Store(" in it }))
        assertTrue(service.single { "Client(Bridge(" in it }.startsWith("c = Client(Bridge(form.server()), form, o, Helpers {"))
        assertTrue("the switch `no Go` comes from the store, and a tap on it goes back there (work order 172)", ", fingers, store.noGo(), { store.noGo(it) }) {" in service.single { "Client(Bridge(" in it })
        val start = File(main, "MainActivity.kt").readText().substringAfter("private fun startOverlay()").substringBefore("private fun").lines().map { it.trim() }
        assertTrue("the boxes and the fields of the screen are stored before the start", start.indexOf("val form = valid() ?: return") in 0 until start.indexOf("Store(this).write(form)"))
        assertTrue(start.indexOf("Store(this).write(form)") < start.indexOfFirst { it.startsWith("startForegroundService(") })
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
        assertTrue(made, made.endsWith(""", PhoneClock, fingers, store.noGo(), { store.noGo(it) }) { Log.i("autospinner", it); Moves.keep({ filesDir }, it, PhoneClock) }"""))
        assertEquals("the one use", 1, Regex("Moves\\.").findAll(source.substringAfter("class OverlayService")).count())
    }
}
