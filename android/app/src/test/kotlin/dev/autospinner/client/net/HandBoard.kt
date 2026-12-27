package dev.autospinner.client.net

/**
 * Answers of a service that takes the runes of the owner, WRITTEN BY HAND from PROTOCOL-NOTES-BOARD.md (work order 162). The service of those notes is order 161, built at the same time: no answer here
 * was recorded. The other answers of each conversation are recorded ones of the service of today with the field `reading` put in ([with]).
 *
 * [REAL] has the real answers of the service of order 161: a copy of its file `bridge/golden/board-answers.json` (`resources/bridge/board161.json`). The tests play them where one stands for a thing of the
 * notes. The hand-written ones stay for what that file does not have: a service that answers for other runes, two unknown runes, another board, a wish for more pictures.
 */
object HandBoard {
    /** One case of that file: the request (without the session) with the number of its pictures, and the text of the answer. */
    class Case(val name: String, val call: String, val request: Map<String, Any?>, val pictures: Int, val status: Int, val answer: String)

    @Suppress("UNCHECKED_CAST")
    val REAL: List<Case> by lazy {
        fun text(v: Any?): String = when (v) { // `Json.write` knows no broken number: the app never sends one
            is Map<*, *> -> v.entries.joinToString(", ", "{", "}") { (name, value) -> "${Json.write(name)}: ${text(value)}" }
            is List<*> -> v.joinToString(", ", "[", "]", transform = ::text)
            is Double -> "$v"
            else -> Json.write(v)
        }
        (Json.parse(HandBoard::class.java.getResourceAsStream("/bridge/board161.json")!!.reader().readText()) as List<Map<String, Any?>>).map { c ->
            Case(c["case"] as String, c["call"] as String, c["request"] as Map<String, Any?>, (c["pictures"] as Long).toInt(), (c["status"] as Long).toInt(), text(c["answer"]))
        }
    }

    /** The case whose name is [name]. */
    fun real(name: String) = REAL.single { it.name == name }

    /** The service: `health` with the word `board`, and the list of options [list] (null: a service that has no list). */
    fun get(list: String? = ByHand.LIST): (String) -> Act = { name ->
        when {
            name == "health" -> Act.Answer(200, """{"service": "bridge", "protocol": 1, "features": [${if (list == null) "" else "\"options\", "}"board", "nobody_looks"]}""")
            name == "options" && list != null -> Act.Answer(200, """{"service": "bridge", "protocol": 1, "options": $list}""")
            else -> Act.Answer(404, """{"error": "no such call"}""")
        }
    }

    /** The rows of section 2 of the notes: one cell that the PC cannot read, 3,1. */
    val ROWS = listOf("wfgldh", "fhw?ll", "gdfwhl", "wwgfdl", "hldgfw")

    /** One entry of `cells` or `known`. */
    fun cell(at: String, base: Char, touch: Boolean? = true) = """{"cell": "$at", "base": "$base"${touch?.let { ", \"touch\": $it" } ?: ""}}"""

    /** The object `reading`. [marks]: cell to word. */
    fun reading(frame: String = "f1", rows: List<String> = ROWS, marks: Map<String, String> = mapOf("3,1" to "?"), cells: List<String> = emptyList(), known: List<String> = emptyList()) =
        """{"frame": "$frame", "rows": [${rows.joinToString(", ") { "\"$it\"" }}], "marks": {${marks.entries.joinToString(", ") { (cell, word) -> "\"$cell\": \"$word\"" }}}, "cells": [${cells.joinToString(", ")}], "known": [${known.joinToString(", ")}]}"""

    /** [answer] with the field `reading`. */
    fun with(answer: String, reading: String): String {
        check(answer.startsWith("{") && "\"reading\"" !in answer)
        return "{\"reading\": $reading, " + answer.drop(1)
    }

    /** A refusal of `plan` that names [cells], with its reading (null: none, the PC could not read the board). */
    fun refused(code: String, phone: String, cells: List<String> = emptyList(), reading: String? = reading(), again: String = "look", line: String? = "plain", auto: String = "null"): String {
        val body = """{"refused": {"code": "$code", "text": "$code: a text of the tools", "cells": [${cells.joinToString(", ") { "\"$it\"" }}], "again": "$again", "phone": "$phone"}, """ +
            line?.let { ByHand.now(it, twin = false) + ", " }.orEmpty() + "\"auto\": $auto}"
        return if (reading == null) body else with(body, reading)
    }

    const val UNKNOWN = "A rune is not known. Look at the red cells."
    const val MARK = "The PC sees a mark on a rune that you set. Tap Don't touch, or play this turn by hand."
    const val PANE = "The board pane is on the picture. Close it, then tap Plan."
}
