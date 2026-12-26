package dev.autospinner.client

import org.junit.Assert.assertEquals
import org.junit.Assert.assertTrue
import org.junit.Test
import java.io.File

/**
 * The compiler writes one file for each class, and a local object or a lambda in a test has the name of the test in the name of its file. Windows takes no `"`, `|`, `?` and `*` in a file name (Kotlin itself
 * refuses each other sign that Windows refuses). Two tests had a `"`: on the Mac each test ran, and on Windows, where the merge check runs, NO test compiled.
 */
class NamesTest {
    @Test
    fun `the name of each test can be the name of a file on Windows`() {
        val tests = generateSequence(File("").absoluteFile) { it.parentFile }.map { File(it, "android/app/src/test/kotlin") }.first { it.isDirectory }.walkTopDown().filter { it.extension == "kt" }
        val names = tests.flatMap { file -> Regex("fun `([^`]+)`").findAll(file.readText()).map { file.name to it.groupValues[1] } }.toList()
        assertTrue("${names.size} names", names.size > 400)
        assertEquals(emptyList<Pair<String, String>>(), names.filter { (_, name) -> name.any { it in "\"|?*" } })
    }
}
