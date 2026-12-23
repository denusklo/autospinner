package dev.autospinner.client

import org.junit.Assert.assertEquals
import org.junit.Test

class StartLineTest {
    @Test
    fun `shows the name and the version`() {
        assertEquals("Autospinner 0.1", startLine("Autospinner", "0.1"))
    }

    @Test
    fun `shows the name only when the version is missing`() {
        assertEquals("Autospinner", startLine("Autospinner", null))
        assertEquals("Autospinner", startLine("Autospinner", " "))
    }
}
