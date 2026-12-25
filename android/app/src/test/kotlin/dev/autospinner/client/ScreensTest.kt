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

    @Test
    fun `no wake lock - no such permission, and no code that takes one`() {
        val manifest = File(main, "AndroidManifest.xml").readText()
        assertEquals("the three permissions of the app", listOf("INTERNET", "SYSTEM_ALERT_WINDOW", "FOREGROUND_SERVICE"), Regex("""uses-permission android:name="android\.permission\.([A-Z_]+)"""").findAll(manifest).map { it.groupValues[1] }.toList())
        val sources = File(main, "kotlin").walkTopDown().filter { it.extension == "kt" }.toList()
        assertTrue(sources.size > 30)
        for (file in sources) assertFalse(file.name, Regex("WakeLock|WAKE_LOCK|PowerManager").containsMatchIn(file.readText()))
    }
}
