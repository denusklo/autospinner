package dev.autospinner.client.net

/**
 * The service with a list for a panel that scrolls (work order 178), written by hand. Its form is the one that the two sides of the orders 177 and 178 froze on 2026-12-27: the word `long_list`, and a row of the kind `picks`.
 * No service of this tree has it yet, so nothing here is recorded. The other rows are those of the recorded list ([ByHand.NUMBER], 13 lines). The names of the new options are made up: the app reads no name.
 */
object LongList {
    const val SHAPES = "--made-shapes"
    const val NOT_FIRST = "--made-not-first"
    const val MANY = "--made-many"

    @Suppress("UNCHECKED_CAST")
    private fun map(text: String) = Json.parse(text) as Map<String, Any?>
    private const val TYPES = """["w", "水"], ["f", "火"], ["g", "木"], ["l", "光"], ["d", "暗"], ["h", "心"]"""

    @Suppress("UNCHECKED_CAST")
    private fun types(more: String = "") = (Json.parse("[$TYPES]") as List<List<String>>).joinToString(", ") { (value, label) -> """{"value": "$value", "label": "$label"$more}""" }
    private fun numbers(vararg n: Int, more: String = "") = n.joinToString(", ") { """{"value": "$it", "label": "$it"$more}""" }

    /** The row of the frozen format: the shape is the head, the number begins with 1, and the type is free and has a line of its own. */
    val ROW = """{"id": "$SHAPES", "title": "Shape alone, 1st batch", "group": "enemy", "kind": "picks", "join": ",",
        "picks": [{"id": "shape"}, {"id": "number", "begin": "1"}, {"id": "type", "free": true}],
        "choices": [{"value": "L", "label": "L", "pick": "shape"}, {"value": "T", "label": "T", "pick": "shape"}, {"value": "+", "label": "+", "pick": "shape"},
            ${numbers(1, 2, 3, more = """, "pick": "number"""")}, ${types(""", "pick": "type", "part": "rune type"""")}]}"""

    private fun set(id: String, title: String) = """{"id": "$id", "title": "$title", "group": "enemy", "kind": "set", "join": ",", "choices": [${types()}]}"""

    /** Rows as order 179 wants them: a number with a key, a set, two groups in two lines, a set, a number. */
    private val FIVE = listOf(
        """{"id": "--made-runes", "title": "Runes, first batch", "group": "enemy", "kind": "number", "before": "", "least": 3, "most": 30, "begin": 13, "join": ",", "choices": [{"value": "more", "label": "or more"}]}""",
        set("--made-white", "Enhanced rune, 1st batch"),
        """{"id": "$MANY", "title": "Many runes of a type", "group": "enemy", "kind": "picks", "join": ",", "picks": [{"id": "type"}, {"id": "number", "begin": "6"}],
            "choices": [${types(""", "pick": "type"""")}, ${numbers(5, 6, 9, 10, 12, 15, 20, 25, more = """, "pick": "number", "part": "at least"""")}]}""",
        set("--made-equal", "As many groups of each"),
        """{"id": "--made-few", "title": "Combos, at most", "group": "enemy", "kind": "number", "before": "", "least": 1, "most": 20, "begin": 4, "join": ",", "choices": []}""",
    )

    private const val ALONE = "Shapes go alone: clear the other rules first."

    /**
     * The object `options` with [lines] lines of keys. 13: the recorded list. 14: with the row "Not in 1st batch", as the service of order 177 gives it to an app that only knows turned runes. 15: for a panel that scrolls, with
     * the row [ROW] in the place of the L shapes. 21: with [FIVE]. More: rows that are made for the test.
     */
    @Suppress("UNCHECKED_CAST")
    fun of(lines: Int): String {
        val old = map(ByHand.NUMBER)["options"] as Map<String, Any?>
        val wave = (old["wave"] as List<Map<String, Any?>>).toMutableList()
        val pairs = (old["not_together"] as List<Map<String, Any?>>).toMutableList()
        if (lines >= 14) {
            wave.add(wave.indexOfFirst { it["id"] == "--keep" } + 1, map(set(NOT_FIRST, "Not in 1st batch")))
            pairs += map("""{"ids": ["--keep", "$NOT_FIRST"], "rule": "same_value", "phone": "One colour cannot be in both rows."}""")
        }
        if (lines >= 15) {
            wave[wave.indexOfFirst { it["id"] == "--l-groups" }] = map(ROW)
            pairs.replaceAll { pair -> if ("--l-groups" in pair["ids"] as List<*>) pair + mapOf("ids" to (pair["ids"] as List<*>).map { if (it == "--l-groups") SHAPES else it }, "phone" to ALONE) else pair }
            pairs += map("""{"ids": ["$SHAPES", "$NOT_FIRST"], "rule": "both", "phone": "$ALONE"}""")
        }
        if (lines >= 21) {
            wave += FIVE.map(::map)
            pairs += map("""{"ids": ["$MANY", "--keep"], "rule": "same_value", "phone": "These runes cannot clear and stay."}""")
        }
        for (n in 22..lines) wave += map("""{"id": "--made-$n", "title": "Line $n of the list", "kind": "one", "choices": [${numbers(1, 2, 3, 4, 5)}]}""")
        return Json.write(old + mapOf("version" to "made-long-$lines", "wave" to wave, "not_together" to pairs))
    }

    const val HEALTH = """{"service": "bridge", "protocol": 1, "features": ["options", "board", "twos_stay", "turned_runes", "nobody_looks", "long_list"]}"""
    const val QUERY = "options?twos_stay&turned_runes&long_list"

    /** The calls without a body, for an app that has the scroll: the list with [lines] lines. Each other query has no answer here. */
    fun get(lines: Int): (String) -> Act = { name -> if (name == "health") Act.Answer(200, HEALTH) else if (name == QUERY) Act.Answer(200, ByHand.answer(of(lines))) else Act.Answer(404, """{"error": "no such call"}""") }

    /** A service of today, whose list has 13 or 14 lines and for which the word is not known. */
    fun before(lines: Int): (String) -> Act = { name ->
        when (name) {
            "health" -> Act.Answer(200, HEALTH.replace(", \"long_list\"", ""))
            "options?twos_stay&turned_runes" -> Act.Answer(200, ByHand.answer(of(lines)))
            else -> Act.Answer(404, """{"error": "no such call"}""")
        }
    }

    /** [AnyOrder] with a memory for the rules: it takes each set, and each answer says the set that counts. In auto it always goes on. */
    class Service(private val base: AnyOrder = AnyOrder()) : (Int, Request) -> Act {
        @Volatile var set = emptyMap<String, String>()
            private set
        @Volatile private var auto = false

        @Suppress("UNCHECKED_CAST")
        override fun invoke(number: Int, r: Request): Act {
            if (r.call == "session/start" || r.fields["step"] == "next") set = emptyMap()
            if (r.call == "session/rules") {
                (r.fields["flags"] as Map<String, String>?)?.let { set = it }
                return Act.Answer(200, """{"wave": 1, "mode": "preview", "flags": ${Json.write(set)}, "rules_now": ${now()}, "auto": null}""")
            }
            r.fields["mode"]?.let { auto = it == "auto-wave" }
            return when (val said = base(number, r)) {
                is Act.Answer -> Act.Answer(said.status, said.body.replace(PLAIN, now()).replace("\"flags\": {}, \"rules_now\"", "\"flags\": ${Json.write(set)}, \"rules_now\"").let { if (auto) it.replace("\"auto\": null", "\"auto\": {\"may_continue\": true, \"reason\": null}") else it })
                else -> said
            }
        }

        private fun now() = """{"line": "${if (set.isEmpty()) "plain" else set.values.joinToString(" ")}", "open": false, "flags": ${Json.write(set)}, "stays": {}, "ends": null}"""
    }

    private val PLAIN = AnyOrder.PLAIN.substringAfter(": ")
}
