package dev.autospinner.client.net

/** An answer that is not what bridge/PROTOCOL.md says. It is never a GO. */
class Broken(text: String) : Exception(text)

/**
 * A small strict JSON reader and writer. `org.json` of Android is not used: a JVM test cannot run it, and it reads the text "true" as true.
 * Values: Map, List, String, Long, Double, Boolean, null.
 */
object Json {
    private const val DEPTH = 20
    private val NUMBER = Regex("-?(0|[1-9][0-9]*)(\\.[0-9]+)?([eE][+-]?[0-9]+)?")

    fun parse(text: String): Any? = Reader(text).all()

    /** One line of JSON (a line feed in a text is escaped). */
    fun write(value: Any?): String = StringBuilder().also { put(it, value) }.toString()

    private fun put(out: StringBuilder, value: Any?) {
        when (value) {
            null, is Boolean, is Int, is Long -> out.append(value)
            is String -> quote(out, value)
            is Map<*, *> -> {
                out.append('{')
                value.entries.forEachIndexed { i, (key, v) ->
                    if (i > 0) out.append(',')
                    quote(out, key as String)
                    out.append(':')
                    put(out, v)
                }
                out.append('}')
            }
            is List<*> -> {
                out.append('[')
                value.forEachIndexed { i, v ->
                    if (i > 0) out.append(',')
                    put(out, v)
                }
                out.append(']')
            }
            else -> throw IllegalArgumentException("no JSON value: ${value.javaClass.name}")
        }
    }

    private fun quote(out: StringBuilder, text: String) {
        out.append('"')
        for (c in text) {
            if (c == '"' || c == '\\') out.append('\\').append(c)
            else if (c < ' ' || c.isSurrogate()) out.append("\\u").append(c.code.toString(16).padStart(4, '0'))
            else out.append(c)
        }
        out.append('"')
    }

    private class Reader(private val text: String) {
        private var at = 0

        fun all(): Any? = value(0).also {
            blank()
            if (at != text.length) broken()
        }

        private fun broken(): Nothing = throw Broken("no valid JSON at $at")

        private fun blank() {
            while (at < text.length && text[at] in " \t\r\n") at++
        }

        private fun take(c: Char): Boolean {
            blank()
            return (at < text.length && text[at] == c).also { if (it) at++ }
        }

        private fun need(c: Char) {
            if (!take(c)) broken()
        }

        private fun value(depth: Int): Any? {
            if (depth > DEPTH) broken()
            blank()
            if (at >= text.length) broken()
            return when (text[at]) {
                '{' -> map(depth)
                '[' -> list(depth)
                '"' -> string()
                't' -> word("true", true)
                'f' -> word("false", false)
                'n' -> word("null", null)
                else -> number()
            }
        }

        private fun word(word: String, value: Any?): Any? {
            if (!text.startsWith(word, at)) broken()
            at += word.length
            return value
        }

        private fun number(): Any {
            val found = NUMBER.matchAt(text, at) ?: broken()
            at = found.range.last + 1
            val whole = found.groupValues[2].isEmpty() && found.groupValues[3].isEmpty()
            return if (whole) found.value.toLongOrNull() ?: broken() else found.value.toDouble()
        }

        private fun map(depth: Int): Map<String, Any?> {
            need('{')
            val out = LinkedHashMap<String, Any?>()
            if (take('}')) return out
            do {
                blank()
                val key = string()
                need(':')
                if (key in out) broken() // two values for one name: which one counts?
                out[key] = value(depth + 1)
            } while (take(','))
            need('}')
            return out
        }

        private fun list(depth: Int): List<Any?> {
            need('[')
            val out = ArrayList<Any?>()
            if (take(']')) return out
            do out += value(depth + 1) while (take(','))
            need(']')
            return out
        }

        private fun string(): String {
            if (at >= text.length || text[at++] != '"') broken()
            val out = StringBuilder()
            while (true) {
                if (at >= text.length) broken()
                val c = text[at++]
                when {
                    c == '"' -> return out.toString()
                    c < ' ' -> broken()
                    c != '\\' -> out.append(c)
                    else -> out.append(escape())
                }
            }
        }

        private fun escape(): Char {
            if (at >= text.length) broken()
            return when (val c = text[at++]) {
                '"', '\\', '/' -> c
                'b' -> '\b'
                'f' -> '\u000C'
                'n' -> '\n'
                'r' -> '\r'
                't' -> '\t'
                'u' -> {
                    val hex = text.substring(at, minOf(at + 4, text.length))
                    if (hex.length != 4 || !hex.all { it in '0'..'9' || it in 'a'..'f' || it in 'A'..'F' }) broken()
                    at += 4
                    hex.toInt(16).toChar()
                }
                else -> broken()
            }
        }
    }
}

/** The fields of one JSON object, each with its exact type. A missing field or another type is [Broken]. */
class Fields(private val map: Map<String, Any?>) {
    fun has(name: String) = map[name] != null

    private inline fun <reified T> get(name: String): T = map[name] as? T ?: throw Broken("`$name` is missing or has another type")

    private fun <T> maybe(name: String, read: (String) -> T): T? = if (has(name)) read(name) else null

    fun text(name: String): String = get(name)
    fun flag(name: String): Boolean = get(name)
    fun int(name: String): Int = get<Long>(name).let { if (it in Int.MIN_VALUE..Int.MAX_VALUE) it.toInt() else throw Broken("`$name` is too large") }
    fun list(name: String): List<Any?> = get(name)
    fun texts(name: String): List<String> = list(name).map { it as? String ?: throw Broken("`$name` holds no texts") }
    fun fields(name: String): Fields = of(map[name], name)

    /** Every field of the object. Each one must be a text. */
    fun all(): Map<String, String> = map.mapValues { (name, value) -> value as? String ?: throw Broken("`$name` is no text") }

    fun textOrNull(name: String) = maybe(name, ::text)
    fun intOrNull(name: String) = maybe(name, ::int)
    fun flagOrNull(name: String) = maybe(name, ::flag)
    fun textsOrNull(name: String) = maybe(name, ::texts)
    fun fieldsOrNull(name: String) = maybe(name, ::fields)

    companion object {
        @Suppress("UNCHECKED_CAST") // Json makes maps with text keys only
        fun of(value: Any?, name: String): Fields = Fields(value as? Map<String, Any?> ?: throw Broken("`$name` is no object"))
    }
}
