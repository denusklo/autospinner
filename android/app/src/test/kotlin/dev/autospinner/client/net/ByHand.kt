package dev.autospinner.client.net

/**
 * Answers of the service with the list of options, WRITTEN BY HAND from DESIGN-OPTIONS-20261225.md, section 4 (work order 153). The service of that section is a later order: no answer
 * here was recorded. After that order: record real ones (../../../../../../record/record_answers.py, the scenes `rules...`), and put them in the place of these texts.
 * The names and values of [LIST] are those of the design text, where it gives them; a colour value that the text does not give is made up.
 */
object ByHand {
    private const val COLOURS = """{"value": "w", "label": "Water"}, {"value": "f", "label": "Fire"}, {"value": "e", "label": "Wood"}, {"value": "l", "label": "Light"}, {"value": "d", "label": "Dark"}, {"value": "h", "label": "Heart"}"""
    private val FIRST = (4..8).joinToString(", ") { """{"value": "$it+", "label": "$it", "part": "at least", "short": "first $it+"}""" } + ", " + (4..8).joinToString(", ") { """{"value": "$it", "label": "$it", "part": "exactly", "short": "first =$it"}""" }
    private val TOTAL = (5..10).joinToString(", ") { """{"value": "$it+", "label": "$it", "part": "at least", "short": "total $it+"}""" } + """, {"value": "max", "label": "most", "short": "total max"}"""

    const val VERSION = "9c1f0a2b7d3e"

    /** The object `options` of section 4.2, with the seven rows of section 3.2 and the two pairs that cannot go together. */
    val LIST = """{"version": "$VERSION",
        "session": [
          {"id": "team", "title": "Team", "choices": [{"value": null, "label": "No profile"}, {"value": "1-28", "label": "1-28"}], "default": null},
          {"id": "speed", "title": "Search", "choices": [{"value": "fast", "label": "Fast"}, {"value": "full", "label": "Full"}], "default": "full"},
          {"id": "hp_floor", "title": "Auto stops below", "choices": [{"value": 35, "label": "35 %"}, {"value": 40, "label": "40 %"}], "default": 35}],
        "wave": [
          {"id": "--first-combos", "title": "Combos, first batch", "group": "enemy", "kind": "one", "choices": [$FIRST]},
          {"id": "--total-combos", "title": "Combos, whole move", "group": "enemy", "kind": "one", "choices": [$TOTAL]},
          {"id": "--first-wave-have", "title": "Must clear, 1st batch", "group": "enemy", "kind": "set", "join": ",", "short": "must", "choices": [$COLOURS]},
          {"id": "--first-wave-no", "title": "Never in 1st batch", "group": "enemy", "kind": "set", "join": ",", "short": "never", "choices": [$COLOURS]},
          {"id": "--clear-all", "title": "Clear ALL of a colour", "group": "enemy", "kind": "set", "join": ",", "short": "all", "choices": [$COLOURS]},
          {"id": "--shield-rule", "title": "Shielded runes", "group": "enemy", "kind": "one", "choices": [
            {"value": "clear_all", "label": "clear all", "short": "shield: clear all"}, {"value": "keep_one", "label": "keep 1", "short": "shield: keep 1"}, {"value": "keep:2", "label": "keep 2", "short": "shield: keep 2"},
            {"value": "keep:3", "label": "keep 3", "short": "shield: keep 3"}, {"value": "clear_none", "label": "clear none", "short": "shield: clear none"}]},
          {"id": "--max-moves", "title": "Shorter path", "group": "path", "kind": "one", "choices": [
            {"value": "12", "label": "12", "short": "path 12"}, {"value": "16", "label": "16", "short": "path 16"}, {"value": "24", "label": "24", "short": "path 24"}, {"value": "32", "label": "32", "short": "path 32"}, {"value": "48", "label": "48", "short": "path 48"}]}],
        "not_together": [
          {"ids": ["--first-wave-have", "--first-wave-no"], "rule": "same_value", "phone": "One colour cannot be 'must clear' and 'never' in the first batch."},
          {"ids": ["--clear-all", "--first-wave-no"], "rule": "same_value", "phone": "One colour cannot be 'clear all' and 'never' in the first batch."}],
        "presets": []}"""

    /**
     * A list that is made for a test: [rows] rows with names that mean nothing, so a test that uses it proves that no name of an option is in the code of the app.
     * Row n has n choices, at most [most]; each third row is a set.
     */
    fun made(rows: Int, most: Int = 6) = """{"version": "made-$rows", "session": [], "wave": [""" + (1..rows).joinToString(", ") { n ->
        val choices = (1..minOf(n, most)).joinToString(", ") { c -> """{"value": "v$n.$c", "label": "label $n.$c"}""" }
        """{"id": "id-$n", "title": "Title of row $n", "group": "enemy", "kind": "${if (n % 3 == 0) "set" else "one"}", "join": "+", "choices": [$choices]}"""
    } + """], "not_together": [], "presets": []}"""

    /** The whole answer of `GET /v1/options` for the object [list]. */
    fun answer(list: String = LIST) = """{"service": "bridge", "protocol": 1, "options": $list}"""

    /** `rules` of an answer (section 4.4). */
    fun rules(line: String, open: Boolean = false) = """{"line": "$line", "open": $open}"""

    /**
     * The recorded [answer] of the service of today, with the new field of section 4.4 that says which rules count. An answer that has the long list `rules` of a plan gets the other name
     * of that section, `rules_now`.
     */
    fun with(answer: String, line: String = "plain", open: Boolean = false): String {
        check(answer.startsWith("{") && "\"rules_now\"" !in answer)
        val name = if ("\"rules\": [" in answer) "rules_now" else "rules".also { check("\"rules\"" !in answer) }
        return "{\"$name\": ${rules(line, open)}, " + answer.drop(1)
    }

    private fun flags(flags: Map<String, String>) = flags.entries.joinToString(", ", "{", "}") { (name, value) -> "\"$name\": \"$value\"" }

    /** The answer of `session/rules` (section 4.3). */
    fun ruled(flags: Map<String, String>, line: String, wave: Int = 1, mode: String = "preview", open: Boolean = false, auto: String = "null") =
        """{"wave": $wave, "mode": "$mode", "flags": ${flags(flags)}, "rules": ${rules(line, open)}, "auto": $auto}"""

    /** A refusal of section 4.5, with the line of the rules that count after it. [more]: other fields of `refused`. */
    fun refused(code: String, phone: String, line: String? = "plain", open: Boolean = false, more: String = "") =
        """{"refused": {"code": "$code", "text": "$code: a text of the tools", "cells": [], "again": "look", "phone": "$phone"$more}, ${line?.let { "\"rules\": ${rules(it, open)}, " }.orEmpty()}"auto": null}"""

    const val REFUSED = "The PC does not take this rule: Shielded runes. The rules did not change."
    const val CHANGED = "The list of rules on the PC is new. Tap Rules again."
    const val CHECK = "The enemy may have changed. Check the rules of this wave, then tap Auto."
}
