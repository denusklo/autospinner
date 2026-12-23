package dev.autospinner.client.net

import org.junit.Assert.assertEquals
import org.junit.Assert.assertThrows
import org.junit.Test

class JsonTest {
    @Test
    fun `reads what the service writes`() {
        val a = Fields.of(Json.parse(""" {"a": [1, -2.5, "x\"\n\u706b", true, null], "b": {"c": 0}, "d": 1e3} """), "answer")
        assertEquals(listOf(1L, -2.5, "x\"\n火", true, null), a.list("a"))
        assertEquals(0, a.fields("b").int("c"))
    }

    @Test
    fun `refuses everything that is no strict JSON`() {
        for (text in listOf("", "{", "{}x", "{'a':1}", "{\"a\":1,}", "[1,]", "{\"a\":1,\"a\":2}", "NaN", "01", "+1", "tru", "\"a", "\"\\x\"", "\"\\u12\"", "\"a\nb\"", "[1 2]", "99999999999999999999", "[".repeat(5000)))
            assertThrows(text.take(20), Broken::class.java) { Json.parse(text) }
    }

    @Test
    fun `a field has its exact type`() {
        val a = Fields.of(Json.parse("""{"go":"true","n":1.0,"t":1,"z":null,"big":9999999999}"""), "answer")
        for (read in listOf<() -> Any?>({ a.flag("go") }, { a.int("n") }, { a.text("t") }, { a.text("z") }, { a.int("big") }, { a.flag("no") }, { a.flagOrNull("go") }, { Fields.of(1L, "x") }))
            assertThrows(Broken::class.java) { read() }
        assertEquals(null, a.textOrNull("z"))
    }

    @Test
    fun `writes one line that it can read again`() {
        val value = mapOf("a" to listOf(1, 2L, true, null), "b" to "line\nfeed \"q\" \\ 火", "c" to mapOf("d" to ""))
        val text = Json.write(value)
        assertEquals(-1, text.indexOf('\n'))
        assertEquals(mapOf("a" to listOf(1L, 2L, true, null), "b" to value["b"], "c" to value["c"]), Json.parse(text))
    }
}
