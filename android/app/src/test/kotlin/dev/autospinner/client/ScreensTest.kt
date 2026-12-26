package dev.autospinner.client

import org.junit.Assert.assertEquals
import org.junit.Assert.assertFalse
import org.junit.Assert.assertTrue
import org.junit.Test
import java.io.File

/**
 * Work order 150, point 5: the settings screen and the test screen keep the display on while they are in front. An activity runs on no JVM: these are tripwires on the source text, not
 * a proof. The proof is the phone (android/README.md, part B: the display stays on for longer than its time-out).
 */
class ScreensTest {
    private val main = generateSequence(File("").absoluteFile) { it.parentFile }.map { File(it, "android/app/src/main") }.first { it.isDirectory }
    private val flag = "window.addFlags(WindowManager.LayoutParams.FLAG_KEEP_SCREEN_ON)"

    /** The code of `onCreate` of the activity in [path], without its comments. */
    private fun onCreate(path: String) = File(main, "kotlin/dev/autospinner/client/$path").readText().substringAfter("override fun onCreate(").substringBefore("\n    }").lines().joinToString("\n") { it.substringBefore("//") }

    @Test
    fun `the settings screen and the test screen set the flag of their window that keeps the display on`() {
        val settings = onCreate("MainActivity.kt")
        assertEquals("one time, in onCreate", 1, settings.split(flag).size - 1)
        val test = onCreate("test/TestActivity.kt")
        assertEquals(1, test.split(flag).size - 1)
        assertTrue("only a test screen that may open keeps the display on", test.indexOf("if (!entered) return finish()") in 0 until test.indexOf(flag))
        // The overlay is a window above the game, not a screen of the app: the game decides about the display there. No window of the overlay has the flag.
        for (other in listOf("OverlayService.kt", "ui/Overlay.kt", "ui/Panes.kt", "ui/BarView.kt", "ui/HandleView.kt")) assertFalse(other, "KEEP_SCREEN_ON" in File(main, "kotlin/dev/autospinner/client/$other").readText())
    }

    /** Work order 159: the box Enemy read. A tripwire too: the box shows the stored switch, goes into the form, is grey while the overlay runs, and says in few words what OFF does not cover. */
    @Test
    fun `the settings screen has the box Enemy read, as the box NO TOUCH`() {
        val source = File(main, "kotlin/dev/autospinner/client/MainActivity.kt").readText().replace("\r\n", "\n")
        val box = onCreate("MainActivity.kt").lines().single { "enemyRead = CheckBox(this)" in it }
        assertTrue(box, "isChecked = f.enemyRead" in box && box.trimEnd().endsWith(".also(page::addView)"))
        val text = box.substringAfter("text = \"").substringBefore("\"")
        assertEquals("Enemy read: the PC asks about the enemy icon. Off: it does not ask, and Auto plays at once with the strategy on the bar (plain = none). The arena still asks", text)
        // where the other box stands, this one stands too
        assertTrue("noTouch.isChecked, enemyRead.isChecked)" in source.substringAfter("private fun form()").substringBefore("\n"))
        val name = source.substringAfter("private fun name(running: Boolean) {").substringBefore("\n    }")
        for (part in listOf("noTouch.isEnabled = !running", "enemyRead.isEnabled = !running", "noTouch.isChecked = it.noTouch; enemyRead.isChecked = it.enemyRead")) assertTrue(part, part in name)
    }

    /** Issue #112. A tripwire on the source text: the page itself is seen on the phone only. */
    @Test
    fun `the settings screen has its keys and boxes above the fields, and free room for the bar at its end`() {
        val code = onCreate("MainActivity.kt")
        val parts = listOf("overlay = button(", "fast = CheckBox(", "noTouch = CheckBox(", "enemyRead = CheckBox(", "\"Test connection\"", "\"Ask for root\"", "\"Overlay permission\"", "test = button(", "host = field(", "port = field(", "token = field(", "team = field(", "stage = field(")
        val places = parts.map { part -> code.indexOf(part).also { assertTrue(part, it >= 0) } }
        assertEquals("each part of the page is added where it is made", places.sorted(), places)
        assertTrue("the bar of a running overlay covers the end of the screen", "setPadding(40, 0, 40, 40 + Place.BAR_HEIGHT)" in code)
    }

    @Test
    fun `no wake lock - no such permission, and no code that takes one`() {
        val manifest = File(main, "AndroidManifest.xml").readText()
        assertEquals("the three permissions of the app", listOf("INTERNET", "SYSTEM_ALERT_WINDOW", "FOREGROUND_SERVICE"), Regex("""uses-permission android:name="android\.permission\.([A-Z_]+)"""").findAll(manifest).map { it.groupValues[1] }.toList())
        val sources = File(main, "kotlin").walkTopDown().filter { it.extension == "kt" }.toList()
        assertTrue(sources.size > 30)
        for (file in sources) assertFalse(file.name, Regex("WakeLock|WAKE_LOCK|PowerManager").containsMatchIn(file.readText()))
    }
}
