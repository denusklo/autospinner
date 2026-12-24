package dev.autospinner.client.test

import org.junit.Assert.assertEquals
import org.junit.Assert.assertFalse
import org.junit.Assert.assertTrue
import org.junit.Test
import org.w3c.dom.Element
import java.io.File
import javax.xml.parsers.DocumentBuilderFactory

/**
 * The rules of the test screen that are in the manifest and in the form of the sources, read as text: what the APK may do, how the screen can be opened, and what its package does not know.
 * The Android classes themselves (`TestActivity`, `MainActivity`) run on no JVM: these checks are a tripwire for a change, not a proof of what the screen does.
 */
class RulesTest {
    private val main: File = generateSequence(File("").absoluteFile) { it.parentFile }.map { File(it, "android/app/src/main") }.first { File(it, "AndroidManifest.xml").isFile }
    private val kotlin = File(main, "kotlin/dev/autospinner/client")
    private val manifest = DocumentBuilderFactory.newInstance().newDocumentBuilder().parse(File(main, "AndroidManifest.xml")).documentElement

    private fun elements(name: String): List<Element> = manifest.getElementsByTagName(name).let { nodes -> List(nodes.length) { nodes.item(it) as Element } }
    private fun Element.name() = getAttribute("android:name")

    @Test
    fun `the manifest - the test screen is not exported and has no intent filter, and the permissions are the three of before`() {
        assertEquals(
            listOf("android.permission.INTERNET", "android.permission.SYSTEM_ALERT_WINDOW", "android.permission.FOREGROUND_SERVICE"),
            elements("uses-permission").map { it.name() },
        )
        assertEquals(listOf(".MainActivity", ".test.TestActivity"), elements("activity").map { it.name() })
        val test = elements("activity").single { it.name() == ".test.TestActivity" }
        assertEquals("false", test.getAttribute("android:exported"))
        assertEquals("portrait", test.getAttribute("android:screenOrientation"))
        assertEquals("no split screen and no free-form window by the rules of Android", "false", test.getAttribute("android:resizeableActivity"))
        assertEquals(
            "and the settings screen too: it is the root of the task, and Android 10 asks the root",
            "false", elements("activity").single { it.name() == ".MainActivity" }.getAttribute("android:resizeableActivity"),
        )
        assertFalse("nothing above them permits it again", (manifest.getElementsByTagName("application").item(0) as Element).hasAttribute("android:resizeableActivity"))
        assertFalse("no picture-in-picture, and no change that the screen handles itself", test.hasAttribute("android:supportsPictureInPicture") || test.hasAttribute("android:configChanges"))
        assertEquals("no intent filter and nothing else inside it", 0, test.getElementsByTagName("*").length)
        assertFalse("it stays in the task of the settings screen", test.hasAttribute("android:taskAffinity") || test.hasAttribute("android:launchMode"))
        assertEquals("only the settings screen can be started from outside", listOf(".MainActivity"), (elements("activity") + elements("service") + elements("receiver") + elements("provider")).filter { it.getAttribute("android:exported") != "false" }.map { it.name() })
        assertEquals(0, elements("activity-alias").size)
    }

    @Test
    fun `only the key of the settings screen starts the test screen, behind both locks`() {
        val sources = kotlin.walkTopDown().filter { it.extension == "kt" }.toList()
        val starts = sources.filter { "TestActivity::class" in it.readText() }
        assertEquals("one place names the class of the test screen", listOf("MainActivity.kt"), starts.map { it.name })
        val settings = File(kotlin, "MainActivity.kt").readText().replace("\r\n", "\n")
        assertEquals(1, Regex("""TestActivity::class""").findAll(settings).count())
        assertTrue(
            "the key: the lock first (the overlay, the whole screen, the tap as its proof), then the start",
            "        val tap = testTap() // taken one time and before each judgement: the log has it also when another sign says no first\n" +
                "        if (!Settings.canDrawOverlays(this)) return refused(getString(R.string.no_permission), tap)\n" +
                "        Ways.app.invite(OverlayService.running, WindowReader.why(this) ?: KeyTap.why(tap))?.let { return refused(it, tap) }\n" +
                "        startActivity(Intent(this, TestActivity::class.java))\n" in settings,
        )
        assertTrue("the tap of the proof is the tap on this key", "        test = button(\"\") { openTest() }\n        testTap = WindowReader.taps(test)\n" in settings)
        assertTrue(
            "Start overlay: the lock is its first line",
            "    private fun startOverlay() {\n        Ways.app.whyNoOverlay()?.let { return said.setText(it) }" in settings,
        )
        assertEquals("nothing else starts the overlay", 1, sources.sumOf { Regex("""startForegroundService\(|startService\(""").findAll(it.readText()).count() })
        val screen = File(kotlin, "test/TestActivity.kt").readText().replace("\r\n", "\n")
        assertTrue(
            "the screen: the first thing after the start is the lock, and a screen that may not open ends",
            "        super.onCreate(savedInstanceState)\n        entered = Ways.app.enter(self, OverlayService.running)\n        if (!entered) return finish()\n" in screen,
        )
        assertTrue("the guard reads the state of the overlay itself", "Guard({ OverlayService.running }, this)" in screen)
    }

    @Test
    fun `the whole screen - the screen asks Android at each look, each key gives its tap as the proof, and the reader reads each sign`() {
        val screen = File(kotlin, "test/TestActivity.kt").readText().replace("\r\n", "\n")
        assertTrue("the guard asks at the moment of its look, not at the last layout", "    override fun whole() = WindowReader.why(this)\n" in screen)
        assertTrue("each key of the screen", "        val taps = WindowReader.taps(this)\n        setOnClickListener { click(taps()) }\n" in screen)
        assertEquals("no key with another click", 1, Regex("""setOnClickListener""").findAll(screen).count())
        assertTrue("the list key: the tap goes to the desk", "lists = Lists.entries.map { list -> key(\"\${list.label}: \${list.ms} ms\") { tap -> ask(list, tap) } }" in screen)
        assertTrue("        if (!desk.ask(list, tap)) return refused()\n" in screen)
        assertTrue("Yes: the tap goes to the desk", "yes = key(\"Yes, play it one time\") { tap -> yes(tap) }" in screen)
        assertTrue("        val list = desk.yes(tap) ?: return refused()\n        val still = desk.still()\n" in screen)
        assertTrue("a pause makes a Yes that waits void", "        desk.paused()" in screen && "trial.play(list, still)" in screen)
        val reader = File(kotlin, "test/WindowReader.kt").readText()
        for (sign in listOf(
            "activity.isInMultiWindowMode", "activity.isInPictureInPictureMode", "display::getRealSize", "display::getSize", "display::getRealMetrics", "decor::getLocationOnScreen",
            "decor::getWindowVisibleDisplayFrame", "decor.isAttachedToWindow", "decor.scaleX", "decor.scaleY", "activity.resources.configuration.toString()", "e.rawX, e.rawY", "key.getLocationInWindow(at)",
        )) assertTrue(sign, sign in reader)
        assertTrue("an answer that Android does not give is a no", Regex("""catch \(e: Throwable\) \{\s+"Android did not say""").containsMatchIn(reader))
    }

    @Test
    fun `the package of the test screen knows no PC, no network, no token and no settings`() {
        val allowed = setOf(
            "dev.autospinner.client.OverlayService", // only its flag `running`
            "dev.autospinner.client.net.Cell", "dev.autospinner.client.net.Device", "dev.autospinner.client.net.TouchEvent", // three value classes
            "dev.autospinner.client.root.RootHelper", "dev.autospinner.client.root.Timing",
            "dev.autospinner.client.session.Clock", "dev.autospinner.client.session.PhoneClock", "dev.autospinner.client.session.Played", "dev.autospinner.client.session.TouchPlayer",
            "dev.autospinner.client.ui.Bar", "dev.autospinner.client.ui.Fingers", "dev.autospinner.client.ui.Hand", "dev.autospinner.client.ui.Helpers", "dev.autospinner.client.ui.KeyRest",
            "dev.autospinner.client.ui.Moves", "dev.autospinner.client.ui.Overlay", "dev.autospinner.client.ui.Tone", "dev.autospinner.client.ui.Windows",
        )
        val files = File(kotlin, "test").listFiles()!!.filter { it.extension == "kt" }
        assertEquals(listOf("Lists.kt", "TestActivity.kt", "Trail.kt", "Trial.kt", "Whole.kt", "WindowReader.kt"), files.map { it.name }.sorted())
        for (file in files) {
            val lines = file.readLines()
            val imports = lines.filter { it.startsWith("import ") }.map { it.removePrefix("import ").trim() }
            assertEquals("${file.name}: classes of the app that it may use", emptyList<String>(), imports.filter { it.startsWith("dev.autospinner.") && it !in allowed })
            assertEquals("${file.name}: no network class", emptyList<String>(), imports.filter { Regex("""^(java\.net|javax\.net|android\.net|android\.webkit|java\.nio\.channels|android\.content\.SharedPreferences)\b""").containsMatchIn(it) })
            val code = lines.filterNot { line -> line.startsWith("import ") || line.startsWith("package ") || listOf("*", "/*", "//").any { line.trim().startsWith(it) } }.joinToString("\n") // without the comment lines
            assertFalse("${file.name}: a class by its full name, past the list of imports", Regex("""\b(dev\.autospinner|java\.net|javax\.net|android\.net|android\.webkit)\.""").containsMatchIn(code))
            assertFalse("${file.name}: the stored settings", Regex("""\b(Store|Form|getSharedPreferences|noTouch)\b""").containsMatchIn(code))
            assertFalse("${file.name}: another start of a program or of the helper by name", Regex("""\b(ProcessBuilder|Runtime\.getRuntime|HelperFactory|Class\.forName)\b""").containsMatchIn(code))
        }
    }
}
