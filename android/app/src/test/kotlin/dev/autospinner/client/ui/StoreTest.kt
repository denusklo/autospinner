package dev.autospinner.client.ui

import android.content.ContextWrapper
import android.content.SharedPreferences
import org.junit.Assert.assertEquals
import org.junit.Assert.assertFalse
import org.junit.Assert.assertTrue
import org.junit.Test
import java.lang.reflect.InvocationHandler
import java.lang.reflect.Proxy

/** Work order 159: the settings of the app are stored and come back, with the switch Enemy read. The storage of Android is a stand-in with the same rules (a name, a type, the value when there is none). */
class StoreTest {
    private val saved = HashMap<String, Any?>()

    private inline fun <reified T> stand(crossinline call: (name: String, args: List<Any?>, self: Any) -> Any?): T =
        Proxy.newProxyInstance(T::class.java.classLoader, arrayOf(T::class.java), InvocationHandler { self, method, args -> call(method.name, args.orEmpty().toList(), self) }) as T

    private fun prefs(): SharedPreferences = stand { name, args, _ ->
        val new = HashMap<String, Any?>()
        when (name) {
            "getString", "getBoolean" -> if (args[0] in saved) saved[args[0]] else args[1]
            "edit" -> stand<SharedPreferences.Editor> { what, value, self ->
                when (what) {
                    "putString", "putBoolean" -> self.also { new[value[0] as String] = value[1] }
                    "apply" -> null.also { saved += new } // nothing is stored before it
                    else -> throw AssertionError(what)
                }
            }
            else -> throw AssertionError(name)
        }
    }

    private fun store() = Store(object : ContextWrapper(null) {
        override fun getSharedPreferences(name: String?, mode: Int) = prefs().also { assertEquals(listOf("settings", MODE_PRIVATE), listOf(name, mode)) }
    })

    private fun all(f: Form) = listOf(f.host, f.port, f.token, f.team, f.stage, f.fast, f.noTouch, f.enemyRead)

    @Test
    fun `each setting comes back, each switch in its own place`() {
        assertEquals("a fresh install", all(Form()), all(store().read()))
        for (fast in listOf(true, false)) for (noTouch in listOf(true, false)) for (enemyRead in listOf(true, false)) {
            val f = Form("10.0.0.1", "1", "t".repeat(24), "water-1", "tower 3", fast, noTouch, enemyRead)
            store().write(f)
            assertEquals(all(f), all(store().read()))
        }
    }

    @Test
    fun `the switch no Go is OFF until he switches it on, it has a place of its own, and the settings screen that writes the other settings does not change it`() {
        assertFalse("a fresh install, and an app from before the switch", store().noGo())
        for (on in listOf(true, false, true)) {
            store().noGo(on)
            assertEquals(on, store().noGo())
            store().write(Form("10.0.0.1", "1", "t".repeat(24), noTouch = false)) // MainActivity.onPause, also while the overlay runs
            assertEquals("the switch stays", on, store().noGo())
        }
        assertEquals("one entry, beside the ones of the form", setOf("no_go"), saved.keys - setOf("host", "port", "token", "team", "stage", "fast", "no_touch", "enemy_read"))
    }

    @Test
    fun `the settings of an app from before the switch - Enemy read is ON`() {
        saved += mapOf("host" to "10.0.0.1", "port" to "1", "token" to "t", "team" to "", "stage" to "", "fast" to true, "no_touch" to false)
        val f = store().read()
        assertTrue(f.enemyRead)
        assertFalse(f.noTouch)
        store().write(f)
        assertTrue(store().read().enemyRead)
    }
}
