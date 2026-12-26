package dev.autospinner.client.net

/**
 * Answers of a service that takes the runes of the owner, WRITTEN BY HAND from PROTOCOL-NOTES-BOARD.md (work order 162). The service of those notes is order 161, built at the same time: no answer here
 * was recorded. The other answers of each conversation are recorded ones of the service of today with the field `reading` put in ([with]).
 */
object HandBoard {
    /** The service: `health` with the word `board`, and the list of options [list] (null: a service that has no list). */
    fun get(list: String? = ByHand.LIST): (String) -> Act = { name ->
        when {
            name == "health" -> Act.Answer(200, """{"service": "bridge", "protocol": 1, "features": [${if (list == null) "" else "\"options\", "}"board"]}""")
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
