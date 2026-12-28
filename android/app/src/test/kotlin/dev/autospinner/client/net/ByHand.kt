package dev.autospinner.client.net

/**
 * Answers of the service with the list of options, written by hand (work order 153): a test makes from them the cases that a recording does not have (another wave, another mode, a list of 13 rows).
 * The REAL answers are recorded (issue #134; `rules`, `rules_open`, `rules_more` and `options.json` of ../../../../../../record/record_answers.py): `RulesTurnsTest` plays the two conversations, and
 * `OptionsTest`, `the answers that are written by hand have the form of the recorded ones ...`, compares each form of this file with them. So a change of the service that a new recording shows cannot stay unseen here.
 * The object `rules_now` is in each answer that says which rules count, and the same object is under `rules` too, but not in the answers of a plan. [LIST] is the list of the design: the service of today has
 * more rows and other titles, and the app has none of them in its code.
 */
object ByHand {
    private const val COLOURS = """{"value": "w", "label": "Water"}, {"value": "f", "label": "Fire"}, {"value": "g", "label": "Wood"}, {"value": "l", "label": "Light"}, {"value": "d", "label": "Dark"}, {"value": "h", "label": "Heart"}"""
    private val FIRST = (4..8).joinToString(", ") { """{"value": "$it+", "label": "$it", "part": "at least", "short": "first $it+"}""" } + ", " + (4..8).joinToString(", ") { """{"value": "$it", "label": "$it", "part": "exactly", "short": "first =$it"}""" }
    private val TOTAL = (5..10).joinToString(", ") { """{"value": "$it+", "label": "$it", "part": "at least", "short": "total $it+"}""" } + """, {"value": "max", "label": "most", "short": "total max"}"""

    const val VERSION = "9c1f0a2b7d3e"

    /** The object `options` of section 4.2, with the seven rows of section 3.2 and the two pairs that cannot go together. */
    val LIST = """{"version": "$VERSION",
        "session": [
          {"id": "team", "title": "Team", "choices": [{"value": null, "label": "No profile"}, {"value": "1-28", "label": "1-28"}], "default": null},
          {"id": "speed", "title": "Search", "choices": [{"value": "fast", "label": "Fast"}, {"value": "full", "label": "Full"}], "default": "full"},
          {"id": "hp_floor", "title": "Auto stops below", "choices": [{"value": 35, "label": "35 %"}, {"value": 40, "label": "40 %"}, {"value": 50, "label": "50 %"}, {"value": 60, "label": "60 %"}, {"value": 70, "label": "70 %"}], "default": 35}],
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

    /** The two fields of an answer that say which rules count: `rules_now`, and the same object under `rules` ([twin]; not in a plan answer). */
    fun now(line: String, open: Boolean = false, twin: Boolean = true) = "\"rules_now\": ${rules(line, open)}" + if (twin) ", \"rules\": ${rules(line, open)}" else ""

    /**
     * The recorded [answer] of a service from before the list, with what the service of the list adds to it: `rules_now`, and `rules` with the same object. A plan answer has the long list `rules`
     * of the solver options: it keeps that list and gets `rules_now` only.
     */
    fun with(answer: String, line: String = "plain", open: Boolean = false): String {
        check(answer.startsWith("{") && "\"rules_now\"" !in answer)
        val plan = "\"rules\": [" in answer
        check(plan || "\"rules\"" !in answer)
        return "{${now(line, open, twin = !plan)}, " + answer.drop(1)
    }

    private fun flags(flags: Map<String, String>) = flags.entries.joinToString(", ", "{", "}") { (name, value) -> "\"$name\": \"$value\"" }

    /** The answer of `session/rules` (section 4.3). */
    fun ruled(flags: Map<String, String>, line: String, wave: Int = 1, mode: String = "preview", open: Boolean = false, auto: String = "null") =
        """{"wave": $wave, "mode": "$mode", "flags": ${flags(flags)}, ${now(line, open)}, "auto": $auto}"""

    /** A refusal of section 4.5, with the line of the rules that count after it. [more]: other fields of `refused`. */
    fun refused(code: String, phone: String, line: String? = "plain", open: Boolean = false, more: String = "") =
        """{"refused": {"code": "$code", "text": "$code: a text of the tools", "cells": [], "again": "look", "phone": "$phone"$more}, ${line?.let { now(it, open) + ", " }.orEmpty()}"auto": null}"""

    /**
     * A REAL answer of the service of order 154 (`resources/bridge/real154.txt`: the commit and the way are in its head), by its name there. These are no conversations of the app:
     * the service made them in process, and round 2 of this order plays them where a hand-written answer was not what the service sends.
     */
    fun real(name: String): String = ByHand::class.java.getResourceAsStream("/bridge/real154.txt")!!.reader().readLines().filter { !it.startsWith("#") }
        .single { it.substringBefore('\t') == name }.substringAfter('\t')

    /** The whole answer of `GET /v1/options` of the service of today, recorded with the scene `rules`. */
    val RECORDED: String = ByHand::class.java.getResourceAsStream("/bridge/options.json")!!.reader().readText()

    /** The calls without a body of the service of today: the words of its `health`, and [RECORDED]. */
    val TODAY: (String) -> Act = { name -> if (name == "health") Act.Answer(200, """{"service": "bridge", "protocol": 1, "features": ["options"]}""") else Act.Answer(200, RECORDED) }

    /** As [TODAY], for an app that knows how long 2消 counts (work order 171): the list with the key `1 turn`, recorded with the scenes `twos_*` and `no_go*`. */
    val STAYS: (String) -> Act = { name ->
        when (name) {
            "health" -> Act.Answer(200, """{"service": "bridge", "protocol": 1, "features": ["options", "twos_stay", "nobody_looks"]}""")
            "options?twos_stay" -> Act.Answer(200, ByHand::class.java.getResourceAsStream("/bridge/options_twos.json")!!.reader().readText())
            else -> Act.Answer(404, """{"error": "no such call"}""")
        }
    }

    /** The calls without a body of the service of today (issue #138): each word of its `health`, and the list for a panel that scrolls, recorded with the scenes `use_*` and `icon_*`. */
    val USES: (String) -> Act = { name ->
        when (name) {
            "health" -> Act.Answer(200, LongList.HEALTH.replace("\"long_list\"", "\"long_list\", \"use_count\""))
            LongList.QUERY -> Act.Answer(200, ByHand::class.java.getResourceAsStream("/bridge/options_long.json")!!.reader().readText())
            else -> Act.Answer(404, """{"error": "no such call"}""")
        }
    }

    /** The first warning of a preview plan of that service while the rules [line] are to check (`_rules_warning` in bridge/core.py, the short words of issue #138). `OptionsTest` compares it with the recorded one. */
    fun warning(line: String) = "rules to check ($line): the enemy may have changed"

    /** The same sentence from a service of before issue #138 (order 154 at fc1bbb7): 110 characters and the line. */
    fun longWarning(line: String) = "the rules of this wave are to check ($line): the enemy may be another one, or in another phase, since they were set"

    const val REFUSED = "The PC does not take this rule: Shielded runes. The rules did not change."
    const val CHANGED = "The list of rules on the PC is new. Tap Rules again."
    const val CHECK = "The enemy may have changed. Check the rules of this wave, then tap Auto."

    /** The calls without a body of the service of work order 173, for an app that has the room for the row with the number: recorded with the scenes `turned_*`. */
    val TURNED: (String) -> Act = { name ->
        when (name) {
            "health" -> Act.Answer(200, """{"service": "bridge", "protocol": 1, "features": ["options", "twos_stay", "turned_runes"]}""")
            "options?twos_stay&turned_runes" -> Act.Answer(200, NUMBER)
            else -> Act.Answer(404, """{"error": "no such call"}""")
        }
    }

    /** The whole answer of `GET /v1/options?twos_stay&turned_runes`: the list with the row that has a number. */
    val NUMBER: String get() = ByHand::class.java.getResourceAsStream("/bridge/options_turned.json")!!.reader().readText()
}
