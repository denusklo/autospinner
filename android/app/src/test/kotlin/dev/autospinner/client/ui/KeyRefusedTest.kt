package dev.autospinner.client.ui

import dev.autospinner.client.test.Box
import dev.autospinner.client.test.KeyTap
import dev.autospinner.client.test.Looks
import dev.autospinner.client.test.TestLog
import dev.autospinner.client.test.Touch
import dev.autospinner.client.test.Ways
import dev.autospinner.client.test.Whole
import org.junit.Assert.assertEquals
import org.junit.Assert.assertFalse
import org.junit.Assert.assertTrue
import org.junit.Test
import java.io.File

/** The log line of the settings screen for a tap on the key of the test screen that opened nothing (work order 132). */
class KeyRefusedTest {
    // the numbers of the emulator, Android 10 (WholeTest has them too): the whole screen, and the smaller picture in a split screen
    private val whole = Looks(
        false, false, 1080, 2340, 1080, 2208, 2.75f, 2.75f, true, Box(0, 0, 1080, 2340), Box(0, 66, 1080, 2208), 1f, 1f,
        "{1.0 310mcc260mnc [en_US] winConfig={ mBounds=Rect(0, 0 - 1080, 2340) mAppBounds=Rect(0, 0 - 1080, 2208) mWindowingMode=fullscreen mActivityType=standard} s.5}",
    )
    private val split = whole.copy(multiWindow = true, decor = Box(587, 2404, 1667, 4744), visible = Box(587, 2470, 1667, 4612))
    private fun tap(rawX: Float, rawY: Float, x: Float, y: Float) = Touch(rawX, rawY, x, y).let { KeyTap(it, it) }
    private val good = tap(540f, 2000f, 540f, 2000f)

    @Test
    fun `the line goes into the log of the test screen with its size rule - a file that is too large becomes the one old file first`() {
        // review 132, Low: the settings screen wrote beside the rule, so a phone on which the key always refuses never turned the file
        val folder = File("build/tmp/key-refused-${System.nanoTime()}").apply { mkdirs() }
        try {
            val file = File(folder, TestLog.NAME)
            KeyRefused.write(file, "1 settings: a")
            KeyRefused.write(file, "2 settings: two\nlines")
            assertEquals(listOf("1 settings: a", "2 settings: two lines"), file.readLines())
            assertFalse(File(file.path + ".old").exists())
            file.writeBytes(ByteArray(TestLog.MOST_BYTES.toInt() + 1) { 'x'.code.toByte() })
            File(file.path + ".old").writeText("older")
            KeyRefused.write(file, "3 settings: c")
            assertEquals(TestLog.MOST_BYTES + 1, File(file.path + ".old").length())
            assertEquals(listOf("3 settings: c"), file.readLines())
        } finally {
            folder.deleteRecursively()
        }
    }

    @Test
    fun `each sign that says no is in the line, not only the first one`() {
        assertEquals(emptyList<String>(), KeyRefused.no(whole))
        val all = KeyRefused.no(split)
        assertEquals(3, all.size)
        assertEquals("the first one is the reason on the screen", Whole.why(split), all.first())
        assertTrue(all[1], "587,2404 to 1667,4744" in all[1])
        assertTrue(all[2], "587,2470 to 1667,4612" in all[2])
        // one sign at a time: each of them is found when it is the only one, with the words of `Whole`
        val one = listOf(
            whole.copy(multiWindow = true), whole.copy(pictureInPicture = true), whole.copy(displayWidth = 1000), whole.copy(displayHeight = 2000), whole.copy(attached = false), whole.copy(config = "{1.0}"),
            whole.copy(config = whole.config.replace("fullscreen", "freeform")), whole.copy(config = whole.config.replace("Rect(0, 0 - 1080, 2340)", "Rect(281, 1151 - 799, 2199)")), whole.copy(appWidth = 720),
            whole.copy(appHeight = 1000), whole.copy(density = 2f), whole.copy(scaleX = 0.5f), whole.copy(scaleY = 0.5f), whole.copy(decor = Box(1, 0, 1081, 2340)), whole.copy(visible = Box(0, 900, 1080, 2208)),
        )
        for (looks in one) assertEquals(looks.line(), listOf(Whole.why(looks)), KeyRefused.no(looks))
        val none = Looks(true, true, 1, 1, 1, 1, 1f, 2f, false, Box(9, 9, 10, 10), Box(9, 9, 10, 10), 2f, 2f, "")
        assertEquals("every sign", 10, KeyRefused.no(none).size)
    }

    @Test
    fun `the line has the reason, the signs, the tap with its distance also when nobody asked it, and every number`() {
        val why = "${Ways.SETTINGS_NOT_WHOLE}: ${Whole.why(split)}"
        val line = KeyRefused.line(why, permission = true, overlayRuns = false, looks = split, tap = tap(944f, 1688f, 271f, 400f))
        assertTrue(line, line.startsWith("the key of the test screen opened nothing: $why | overlay permission true, overlay runs false | window: ${Whole.MULTI_WINDOW}; "))
        assertTrue(line, " | tap: The tap came at 944,1688 of the screen, and the key is drawn at 271,400 of a whole screen: this window is moved or scaled (1288.0 px from the place of the key; DOWN at 944.0,1688.0 of the screen, drawn at 271.0,400.0; UP " in line)
        assertTrue(line, line.endsWith(" | ${split.line()}"))
        assertFalse("one line, and nothing of the configuration but the window", "\n" in line || "310mcc" in line)
        // the case that nobody has explained: the signs say yes, and the tap says no
        val odd = KeyRefused.line("x", permission = true, overlayRuns = false, looks = whole, tap = tap(100f, 100f, 100f, 104f))
        assertTrue(odd, "window: each sign says: the whole screen | tap: The tap came at 100,100" in odd && "(4.0 px from" in odd)
        // the other way round, and what Android did not give
        assertTrue("tap: a proof of the whole screen (0.0 px from the place of the key; " in KeyRefused.line("x", permission = false, overlayRuns = true, looks = split, tap = good))
        val nothing = KeyRefused.line("x", permission = false, overlayRuns = true, looks = null, tap = null)
        assertEquals("the key of the test screen opened nothing: x | overlay permission false, overlay runs true | window: Android did not say where this window is | tap: ${KeyTap.NOT_A_TOUCH} | no numbers", nothing)
    }

    /** `MainActivity` runs on no JVM: a tripwire, not a proof. */
    @Test
    fun `each refusal of the key goes to the log of the test screen, and it starts nothing`() {
        val main = generateSequence(File("").absoluteFile) { it.parentFile }.map { File(it, "android/app/src/main/kotlin/dev/autospinner/client/MainActivity.kt") }.first { it.isFile }.readText().replace("\r\n", "\n")
        val open = main.substringAfter("    private fun openTest() {\n").substringBefore("\n    }\n")
        assertEquals("each way out but the start", Regex("return ").findAll(open).count(), Regex("return refused\\(").findAll(open).count())
        assertEquals(2, Regex("return refused\\(").findAll(open).count())
        val refused = main.substringAfter("    private fun refused(why: String, tap: KeyTap?) {\n").substringBefore("\n    }\n")
        for (part in listOf("said.text = why", "WindowReader.looks(this)", "KeyRefused.line(why, Settings.canDrawOverlays(this), OverlayService.running, looks, tap)", "KeyRefused.write(File(filesDir, TestLog.NAME), ")) assertTrue(part, part in refused)
        assertFalse(Regex("startActivity|invite|startForegroundService").containsMatchIn(refused))
    }
}
