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
            "the key: the lock first, then the start",
            "        Ways.app.invite(OverlayService.running)?.let { return said.setText(it) }\n        startActivity(Intent(this, TestActivity::class.java))\n" in settings,
        )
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
        assertEquals(listOf("Lists.kt", "TestActivity.kt", "Trail.kt", "Trial.kt"), files.map { it.name }.sorted())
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
