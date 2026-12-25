package dev.autospinner.client

import org.junit.Assert.assertEquals
import org.junit.Assert.assertTrue
import org.junit.Test
import java.lang.reflect.Modifier

class OverlayServiceTest {
    /** New issue 4 of order 129: the guard of the test screen reads the flag on its worker thread, directly before it lets the helper play. A write of the main thread must be seen there. */
    @Test
    fun `the flag that says that the overlay runs is read by more than one thread - it is volatile`() {
        val flag = OverlayService::class.java.getDeclaredField("running")
        assertEquals(Boolean::class.javaPrimitiveType, flag.type)
        assertTrue("`running` is not @Volatile", Modifier.isVolatile(flag.modifiers))
    }
}
