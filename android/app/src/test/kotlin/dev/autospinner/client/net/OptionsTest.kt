package dev.autospinner.client.net

import org.junit.Assert.assertEquals
import org.junit.Assert.assertFalse
import org.junit.Assert.assertNull
import org.junit.Assert.assertThrows
import org.junit.Assert.assertTrue
import org.junit.Rule
import org.junit.Test
import org.junit.rules.Timeout
import java.util.concurrent.TimeUnit

/**
 * Work order 153: the list of the service (`GET /v1/options`), the marks of the panel, the call `session/rules`, and the line of the rules in the answers. The answers of the service are
 * those of [ByHand]: written from DESIGN-OPTIONS section 4, not recorded.
 */
class OptionsTest {
    @get:Rule val hang: Timeout = Timeout(10, TimeUnit.MINUTES) // for a deadlock only: no test measures the time

    private fun fields(text: String) = Fields.of(Json.parse(text), "answer")
    private fun list(text: String = ByHand.LIST) = Options.of(fields(ByHand.answer(text)))
    private val options = list()
    private fun broken(text: String) = assertThrows(text, Broken::class.java) { list(text) }

    // ---- the list

    @Test
    fun `the list of section 4_2 is read as it is - each row, each choice and each pair, in the order of the service`() {
        assertEquals("9c1f0a2b7d3e", options.version)
        assertEquals(listOf("Combos, first batch", "Combos, whole move", "Must clear, 1st batch", "Never in 1st batch", "Clear ALL of a colour", "Shielded runes", "Shorter path"), options.wave.map { it.title })
        assertEquals(listOf(false, false, true, true, true, false, false), options.wave.map { it.set })
        val first = options.wave[0]
        assertEquals(listOf("4+", "5+", "6+", "7+", "8+", "4", "5", "6", "7", "8"), first.choices.map { it.value })
        assertEquals("a row with parts has one line of keys for each part", listOf("at least" to 5, "exactly" to 5), first.lines.map { it.first().part to it.size })
        assertEquals(listOf("at least" to 6, null to 1), options.wave[1].lines.map { it.first().part to it.size })
        assertEquals(listOf(listOf("Water", "Fire", "Wood", "Light", "Dark", "Heart")), options.wave[3].lines.map { line -> line.map { it.label } })
        assertEquals(listOf(",", "never"), options.wave[3].let { listOf(it.join, it.short) })
        assertEquals(listOf("first 5+", "shield: keep 1"), listOf(first.choices[1].short, options.wave[5].choices[1].short))
        assertEquals(listOf(Triple("--first-wave-have", "--first-wave-no", true), Triple("--clear-all", "--first-wave-no", true)), options.apart.map { Triple(it.first, it.second, it.same) })
        assertEquals("One colour cannot be 'must clear' and 'never' in the first batch.", options.apart[0].phone)
        // the choices of a session, for the settings screen of a later order: a value is null, a text or a whole number
        assertEquals(listOf("team", "speed", "hp_floor"), options.session!!.map { it.id })
        assertEquals(listOf<Any?>(null, "1-28"), options.session!![0].choices.map { it.first })
        assertEquals(listOf<Any?>(listOf(35, 40, 50, 60, 70), 35, "full"), listOf(options.session!![2].choices.map { it.first }, options.session!![2].default, options.session!![1].default))
        assertEquals(9, options.wave.sumOf { it.lines.size })
    }

    @Test
    fun `a list that is not as the protocol says is no list - and so is one that the panel cannot show whole`() {
        fun row(more: String = "", kind: String = "one", choices: String = """{"value": "a", "label": "A"}""", id: String = "x", title: String = "T") =
            """{"id": "$id", "title": "$title", "kind": "$kind", "choices": [$choices]$more}"""
        fun made(rows: String, apart: String = "") = """{"version": "v", "session": [], "wave": [$rows], "not_together": [$apart]}"""
        assertEquals(1, list(made(row())).wave.size) // the control: this form is read
        broken(made(row(kind = "stepper"))) // a kind that the app cannot draw
        broken(made(row(kind = "set"))) // a set without `join`
        assertEquals(true, list(made(row(kind = "set", more = ", \"join\": \",\""))).wave[0].set) // the control for the next two
        broken(made(row(kind = "set", more = ", \"join\": \"\""))) // an empty `join`
        broken(made(row(kind = "set", more = ", \"join\": \",\"", choices = """{"value": "a,b", "label": "A"}"""))) // a value that the join would cut
        broken(made(row(choices = ""))) // no choice
        broken(made(row(choices = """{"value": "a", "label": "A"}, {"value": "a", "label": "B"}"""))) // one value two times
        broken(made(row(choices = """{"value": "", "label": "A"}"""))) // an empty value
        broken(made(row(choices = """{"value": 5, "label": "A"}"""))) // a rule value is a text
        broken(made(row(choices = """{"value": "a", "label": " \n "}"""))) // a label that shows nothing
        broken(made(row(choices = """{"value": "a", "label": "${"x".repeat(Options.MOST_LABEL + 1)}"}"""))) // a label that the key cannot show: a cut one could say another thing
        broken(made(row(title = "x".repeat(Options.MOST_TITLE + 1))))
        broken(made(row(id = "")))
        broken(made(row() + ", " + row())) // two rows with one name: which one counts?
        broken(made(row(), """{"ids": ["x"], "rule": "both"}""")) // no pair
        broken(made(row(), """{"ids": ["x", "x"], "rule": "both"}"""))
        broken(made(row() + ", " + row(id = "y"), """{"ids": ["x", "y"], "rule": "never_on_sunday"}""")) // a rule that the app does not know: it could not say which keys are grey
        broken("""{"session": [], "wave": []}""") // no version
        broken("""{"version": "", "session": [], "wave": []}""")
        // Review 153, M3: the part `session` is for the settings screen of a later order, and this order uses it for nothing. A fault in it never makes the list of the rules void:
        // the part is then null ("no session part"). Missing; a team label of 48 characters (the service takes such an ID); a value that is no text and no whole number
        for (part in listOf("", """"session": [{"id": "team", "title": "Team", "choices": [{"value": "a", "label": "${"t".repeat(48)}"}], "default": null}], """, """"session": [{"id": "team", "title": "Team", "choices": [{"value": true, "label": "x"}]}], """, """"session": {}, """)) {
            val read = list("""{"version": "v", ${part}"wave": [${row()}]}""")
            assertEquals(part, listOf(null, 1), listOf(read.session, read.wave.size))
        }
        broken("""{"version": "v", "session": [], "wave": [], "presets": {}}""") // `presets` is a list
        // the room of the panel: 40 lines of keys, which scroll (work order 178; before, 14), 8 keys in a line
        assertEquals(40, list(ByHand.made(40)).wave.size)
        broken(ByHand.made(41))
        assertEquals(8, list(ByHand.made(8, most = 8)).wave.last().choices.size)
        broken(ByHand.made(9, most = 9))
        val parts = (1..21).joinToString(", ") { """{"value": "a$it", "label": "A", "part": "p$it"}""" } // one row with 21 parts is 21 lines
        assertEquals(21, list(made(row(choices = parts))).wave[0].lines.size)
        broken(made(row(choices = parts) + ", " + row(id = "y", choices = parts)))
        // another service, or another protocol
        for (head in listOf(""""service": "other", "protocol": 1""", """"service": "bridge", "protocol": 2""")) assertThrows(Broken::class.java) { Options.of(fields("""{$head, "options": ${ByHand.LIST}}""")) }
        // what the list can leave out or add: a pair that names a row of another list is not for this panel, a field that the app does not know is no error, and a text is one line
        val loose = list(made(row(more = """, "group": "a new group", "later": 1""", title = " Two \\n words "), """{"ids": ["x", "--not-here"], "rule": "both"}"""))
        assertEquals(listOf("Two words", 0), listOf(loose.wave[0].title, loose.apart.size))
        assertEquals("an empty list is a list: the panel then has no row", 0, list(ByHand.made(0)).wave.size)
    }

    // ---- the marks of the panel

    private fun draft(vararg flags: Pair<String, String>) = Draft.of(options, mapOf(*flags))

    @Test
    fun `the marks - one value or a set, a second tap takes a mark away, and the set that Use sends is in the order of the list`() {
        var d = draft()
        assertTrue(d.empty)
        assertEquals(emptyMap<String, String>(), d.flags())
        d = d.tap("--first-combos", "5+")!!
        assertEquals(mapOf("--first-combos" to "5+"), d.flags())
        d = d.tap("--first-combos", "6")!! // a row of one value: the mark moves, also from "at least" to "exactly"
        assertEquals(listOf(mapOf("--first-combos" to "6"), true, false), listOf(d.flags(), d.marked("--first-combos", "6"), d.marked("--first-combos", "5+")))
        d = d.tap("--first-combos", "6")!! // a second tap on the same value
        assertTrue(d.empty)
        // a set: each colour is its own switch, and the values go joined in the order of the LIST, not of the taps
        for (colour in listOf("d", "w", "f")) d = d.tap("--first-wave-no", colour)!!
        assertEquals(mapOf("--first-wave-no" to "w,f,d"), d.flags())
        d = d.tap("--first-wave-no", "f")!!
        assertEquals(mapOf("--first-wave-no" to "w,d"), d.flags())
        // the whole set, in the order of the rows
        d = d.tap("--max-moves", "16")!!.tap("--shield-rule", "keep_one")!!.tap("--total-combos", "max")!!
        assertEquals(listOf("--total-combos" to "max", "--first-wave-no" to "w,d", "--shield-rule" to "keep_one", "--max-moves" to "16"), d.flags().toList())
        assertEquals("Clear: the plain wave", emptyMap<String, String>(), d.cleared().flags())
        assertFalse("each tap makes a new set of marks: the one on the screen does not change", draft().also { it.tap("--max-moves", "16") }.marked("--max-moves", "16"))
        // a tap that the list does not have is no tap
        for ((id, value) in listOf("--beam" to "800", "--first-combos" to "9+", "--first-combos" to "", "" to "5+", "--first-wave-no" to "w,f")) {
            assertNull("$id=$value", d.tap(id, value))
            assertFalse("$id=$value", d.takes(id, value))
        }
    }

    @Test
    fun `two rows that cannot go together - the value that would break the pair takes no tap, and each other value does`() {
        var d = draft().tap("--first-wave-have", "f")!!
        // `same_value`: Fire is "must clear", so Fire cannot be "never". Each other colour can
        assertEquals("One colour cannot be 'must clear' and 'never' in the first batch.", d.blocked("--first-wave-no", "f")!!.phone)
        assertNull(d.tap("--first-wave-no", "f"))
        assertEquals(listOf("w", "g", "l", "d", "h"), options.entry("--first-wave-no")!!.choices.map { it.value }.filter { d.takes("--first-wave-no", it) })
        assertTrue("a row that is in no pair with it is free", d.takes("--clear-all", "f"))
        d = d.tap("--first-wave-no", "w")!!
        assertFalse("and the other direction", d.takes("--first-wave-have", "w") || d.takes("--clear-all", "w"))
        assertNull(d.conflict)
        d = d.tap("--first-wave-have", "f")!! // the mark goes: Fire is free again
        assertTrue(d.takes("--first-wave-no", "f"))
        // `both`: the two rows cannot both be set at all
        val both = Options.of(fields(ByHand.answer(ByHand.made(3).replace(""""not_together": []""", """"not_together": [{"ids": ["id-2", "id-3"], "rule": "both"}]"""))))
        val one = Draft.of(both, emptyMap()).tap("id-2", "v2.1")!!
        assertEquals(listOf(false, false, false, true, true), listOf(one.takes("id-3", "v3.1"), one.takes("id-3", "v3.2"), one.takes("id-3", "v3.3"), one.takes("id-2", "v2.2"), one.takes("id-1", "v1.1")))
        assertNull("a pair without words of the service", one.blocked("id-3", "v3.1")!!.phone)
        // a set that came from the service and breaks a pair (the tools take such a pair today): the panel shows it, names the pair, and a tap can only take a mark away
        val had = draft("--first-wave-have" to "f,d", "--first-wave-no" to "f")
        assertEquals(options.apart[0], had.conflict)
        assertTrue("a marked value is never grey", had.takes("--first-wave-no", "f") && had.takes("--first-wave-have", "f"))
        assertFalse("one more mark in a broken pair", had.takes("--first-wave-no", "w"))
        assertNull(had.tap("--first-wave-no", "f")!!.conflict)
    }

    @Test
    fun `the marks begin as the rules of the service - and a rule that the list cannot show is counted, not marked and not sent`() {
        val d = draft("--first-wave-no" to "d,w", "--shield-rule" to "keep:2", "--first-combos" to "3+", "--first-attr-combos" to "5+", "--clear-all" to "f,x", "--first-wave-have" to "l,l")
        // what the list has is marked, a set in the order of the list
        assertEquals(mapOf("--first-wave-no" to "w,d", "--shield-rule" to "keep:2"), d.flags())
        assertTrue(d.marked("--first-wave-no", "w") && d.marked("--first-wave-no", "d") && d.marked("--shield-rule", "keep:2"))
        // a value that is no choice, a row that the list does not have, a set with a value that is no choice, a value two times: nothing of such a rule is marked
        assertEquals(mapOf("--first-combos" to "3+", "--first-attr-combos" to "5+", "--clear-all" to "f,x", "--first-wave-have" to "l,l"), d.unlisted)
        assertFalse(d.marked("--clear-all", "f") || d.marked("--first-wave-have", "l"))
        assertEquals("the taps do not change what the list cannot show", d.unlisted, d.tap("--max-moves", "12")!!.cleared().unlisted)
        assertEquals(emptyMap<String, String>(), draft("--max-moves" to "32").unlisted)
    }

    // ---- a row with a number (work order 173)

    private val turned = Options.of(fields(ByHand.NUMBER))
    private val convert = "--convert"

    @Test
    fun `a row with a number - it is read from the list of the service, it has one line, and what is no number of this form is no list`() {
        val row = turned.entry(convert)!!
        assertEquals(listOf<Any?>("start:", 1, 30, 5, ",", false, listOf("turn")), row.count!!.let { listOf(it.before, it.least, it.most, it.begin, row.join, row.set, row.choices.map { c -> c.value }) })
        assertEquals(listOf(1, 4), listOf(row.height, row.width))
        assertTrue("no other row has one", turned.wave.all { (it.count != null) == (it.id == convert) })
        assertEquals("First runes turn (\u8F49\u5316): 5, 1 turn", turned.words(convert, "start:5,turn"))
        for (value in listOf("start:0", "start:31", "start:05", "turn:5", "5", "start:5,later", "")) assertNull(value, turned.words(convert, value))
        fun made(before: String = "\"n\"", least: String = "1", most: String = "9", begin: String = "5", more: String = ", \"join\": \",\"", choices: String = """{"value": "turn", "label": "T"}""") =
            """{"version": "v", "wave": [{"id": "x", "title": "T", "kind": "number", "before": $before, "least": $least, "most": $most, "begin": $begin, "choices": [$choices]$more}]}"""
        assertEquals("n5", list(made()).wave[0].count!!.value(5)) // the control: this form is read
        assertEquals("a number alone", listOf(0, 1, 3), list(made(choices = "")).wave[0].let { listOf(it.choices.size, it.height, it.width) })
        assertEquals("a number without words in front", 7, list(made(before = "\"\"")).wave[0].count!!.of("7"))
        broken(made(before = "5"))
        broken(made(before = "null"))
        broken(made(least = "\"1\""))
        broken(made(least = "null"))
        broken(made(least = "-1"))
        broken(made(least = "6")) // begins below its range
        broken(made(begin = "10")) // and above it
        broken(made(least = "9", most = "1"))
        broken(made(most = "100"))
        broken(made(more = "")) // no `join`
        broken(made(more = ", \"join\": \"\""))
        broken(made(before = "\"a,b\"")) // the join would cut the number
        broken(made(more = ", \"join\": \"5\""))
        broken(made(choices = """{"value": "n7", "label": "7"}""")) // a choice that is a number of the row
        broken(made(choices = """{"value": "a", "label": "A"}, {"value": "a", "label": "B"}"""))
        fun choices(n: Int) = (1..n).joinToString(", ") { """{"value": "v$it", "label": "L"}""" }
        assertEquals("eight keys", 8, list(made(choices = choices(5))).wave[0].width)
        broken(made(choices = choices(6)))
        // 40 lines: this row is one of them
        val rows = ByHand.made(40).replace(Regex("""\{"id": "id-40".*?]}"""), """{"id": "id-40", "title": "T", "kind": "number", "before": "n", "least": 1, "most": 9, "begin": 5, "join": ",", "choices": []}""")
        assertEquals(listOf(40, 40), list(rows).wave.let { listOf(it.size, it.sumOf { e -> e.height }) })
        broken(rows.replace("\"wave\": [", "\"wave\": [{\"id\": \"one more\", \"title\": \"T\", \"kind\": \"one\", \"choices\": [{\"value\": \"a\", \"label\": \"A\"}]}, "))
    }

    @Test
    fun `the marks of a number - less and more mark it, a tap on it takes the mark away, and the number stays there without counting`() {
        fun Draft.at() = numbers.getValue(convert)
        var d = Draft.of(turned, emptyMap())
        assertEquals("off, with the number of the list", listOf<Any?>(5, true, emptyMap<String, String>()), listOf(d.at(), d.empty, d.flags()))
        d = d.tap(convert, "start:5")!!
        assertEquals(mapOf(convert to "start:5"), d.flags())
        d = d.count(convert, 6)!!.count(convert, 7)!!
        assertEquals(listOf<Any?>(7, mapOf(convert to "start:7")), listOf(d.at(), d.flags()))
        assertTrue(d.marked(convert, "start:7") && !d.marked(convert, "start:5") && !d.marked(convert, "turn"))
        d = d.tap(convert, "turn")!!
        assertEquals(mapOf(convert to "start:7,turn"), d.flags())
        d = d.count(convert, 6)!!
        assertEquals("another number keeps `1 turn`", mapOf(convert to "start:6,turn"), d.flags())
        assertEquals("`1 turn` alone goes: the battle", mapOf(convert to "start:6"), d.tap(convert, "turn")!!.flags())
        d = d.tap(convert, "start:6")!!
        assertEquals("the mark of the number is the mark of the row", listOf<Any?>(6, true, emptyMap<String, String>()), listOf(d.at(), d.empty, d.flags()))
        assertEquals("the number without a mark counts nothing, also beside another rule", mapOf("--total-combos" to "5+"), d.tap("--total-combos", "5+")!!.flags())
        assertEquals("`1 turn` marks the row", mapOf(convert to "start:6,turn"), d.tap(convert, "turn")!!.flags())
        assertEquals("Clear takes the mark, and not the number", listOf<Any?>(8, true), d.count(convert, 7)!!.count(convert, 8)!!.cleared().let { listOf(it.at(), it.empty) })
        // the taps that do not count
        for (number in listOf(6, 4, 8, 0, -1, 31, 99)) assertNull("$number beside 6", d.count(convert, number))
        for (id in listOf("--2-match", "--beam", "")) assertNull(id, d.count(id, 7))
        for (value in listOf("start:5", "start:7", "start:", "5", "6", "")) assertFalse(value, d.takes(convert, value))
        val (low, high) = listOf("start:1", "start:30").map { Draft.of(turned, mapOf(convert to it)) }
        assertEquals(listOf(null, 2, 29, null), listOf(low.count(convert, 0), low.count(convert, 2), high.count(convert, 29), high.count(convert, 31)).map { it?.at() })
        // the L shapes go alone
        val alone = d.tap("--l-groups", "2")!!
        assertEquals(List(3) { null }, listOf(alone.count(convert, 7), alone.count(convert, 5), alone.tap(convert, "start:6")))
        assertNull(alone.tap(convert, "turn"))
        assertEquals("L shapes go alone: clear the other rules first.", alone.blocked(convert, "start:6")!!.phone)
        assertNull(d.count(convert, 7)!!.tap("--l-groups", "2"))
        val both = Draft.of(turned, mapOf("--l-groups" to "2", convert to "start:6")) // from the service: a tap can only take a mark away
        assertEquals(listOf(true, false, null), listOf(both.conflict != null, both.tap(convert, "start:6") == null, both.count(convert, 7)))
    }

    @Test
    fun `the number of the panel begins as the rule of the service, else as he left it, and a number that the row does not have is counted and not marked`() {
        fun at(flags: Map<String, String>, numbers: Map<String, Int> = emptyMap()) = Draft.of(turned, flags, numbers).let { listOf(it.numbers[convert], it.flags(), it.unlisted) }
        val none = emptyMap<String, String>()
        assertEquals(listOf(8, mapOf(convert to "start:8"), none), at(mapOf(convert to "start:8"), mapOf(convert to 6)))
        assertEquals(listOf(8, mapOf(convert to "start:8,turn"), none), at(mapOf(convert to "start:8,turn")))
        assertEquals(listOf(6, none, none), at(none, mapOf(convert to 6)))
        for (gone in listOf(0, 31, -5)) assertEquals("another list with another range", listOf(5, none, none), at(none, mapOf(convert to gone)))
        for (other in listOf("start:31", "start:0", "start:05", "turn", "turn,start:5", "start:5,start:6", "start:5,turn,turn", "start:5,later", "wood:10", "")) assertEquals(other, listOf(6, none, mapOf(convert to other)), at(mapOf(convert to other), mapOf(convert to 6)))
        assertEquals("a list without such a row has no number", emptyMap<String, Int>(), Draft.of(options, emptyMap(), mapOf(convert to 6)).numbers)
    }

    // ---- a row with groups of choices (work order 178; the format of TASK-177, "The list")

    private val long = list(LongList.of(21))
    private val shapes = LongList.SHAPES

    @Test
    fun `a row of the kind picks - it is read as the two sides froze it, a new line begins where the part changes, and each other form is no list`() {
        val row = long.entry(shapes)!!
        assertEquals(listOf("shape" to null, "number" to "1", "type" to null), row.picks!!.map { it.id to it.begin })
        assertEquals(listOf(listOf("L", "T", "+"), listOf("1", "2", "3"), listOf("w", "f", "g", "l", "d", "h")), row.picks.map { pick -> pick.choices.map { it.value } })
        assertEquals(listOf(null to 6, "rune type" to 6), row.lines.map { it.first().part to it.size })
        assertEquals(listOf<Any>(2, 6, ",", false), listOf(row.height, row.width, row.join, row.set))
        assertTrue("only a row of this kind has groups", long.wave.all { (it.picks != null) == (it.id in setOf(shapes, LongList.MANY)) } && long.wave.all { e -> e.choices.all { (it.pick != null) == (e.picks != null) } })
        fun made(picks: String = """{"id": "a"}, {"id": "b", "begin": "1"}, {"id": "c", "free": true}""", choices: String = """"L:a", "T:a", "1:b", "2:b", "w:c", "f:c"""", more: String = ", \"join\": \",\"") =
            """{"version": "v", "wave": [{"id": "x", "title": "T", "kind": "picks", "picks": [$picks], "choices": [${Regex("\"(.+?):(.*?)\"").findAll(choices).joinToString(", ") { """{"value": "${it.groupValues[1]}", "label": "A", "pick": "${it.groupValues[2]}"}""" }}]$more}]}"""
        assertEquals("the control: this form is read", 3, list(made()).wave[0].picks!!.size)
        assertEquals("what says nothing may be there", 3, list(made("""{"id": "a", "free": false, "begin": null}, {"id": "b", "begin": "2", "free": false}, {"id": "c", "begin": null, "free": true, "later": 1}""")).wave[0].picks!!.size)
        assertEquals("a head alone", 1, list(made("""{"id": "a"}""", """"L:a", "T:a"""")).wave[0].picks!!.size)
        broken(made(more = "")) // no `join`
        broken(made(more = ", \"join\": \"\""))
        broken(made(more = ", \"join\": \"w\"")) // a value has the join in it
        broken(made(choices = """"L:a", "1:b", "T:a", "w:c"""")) // the choices of a group do not stand together
        broken(made(choices = """"1:b", "L:a", "w:c"""")) // not in the order of the groups
        broken(made(choices = """"L:a", "1:b", "w:c", "z:z"""")) // a choice of no group
        broken(made(choices = """"L:a", "1:b"""")) // a group without a choice
        broken(made(choices = """"L:a", "1:b", "L:c"""")) // one value two times: nobody could say which group it is
        broken(made(choices = ""))
        broken(made(picks = ""))
        broken(made(picks = """{"id": "a"}, {"id": "a", "free": true}"""))
        broken(made(picks = """{"id": "a", "begin": "L"}, {"id": "b", "begin": "1"}, {"id": "c", "free": true}""")) // the head begins with nothing
        broken(made(picks = """{"id": "a", "free": true}, {"id": "b", "begin": "1"}, {"id": "c", "free": true}""")) // and it is not free
        broken(made(picks = """{"id": "a"}, {"id": "b"}, {"id": "c", "free": true}""")) // neither of the two: what is the row without a mark there?
        broken(made(picks = """{"id": "a"}, {"id": "b", "begin": "1", "free": true}, {"id": "c", "free": true}""")) // both
        broken(made(picks = """{"id": "a"}, {"id": "b", "begin": "w"}, {"id": "c", "free": true}""")) // a value of another group
        broken(made(picks = """{"id": "a"}, {"id": "b", "begin": 1}, {"id": "c", "free": true}"""))
        broken(made(picks = """{"id": "a"}, {"id": "b", "begin": "1"}, {"id": "c", "free": "yes"}"""))
        broken(made(picks = """{"id": "a"}, {"begin": "1"}, {"id": "c", "free": true}"""))
        broken(made().replace("\"picks\": [", "\"other\": ["))
        broken(made().replaceFirst(", \"pick\": \"a\"", ""))
        assertEquals("eight keys in a line", 8, list(made("""{"id": "a"}""", (1..8).joinToString(", ") { "\"$it:a\"" })).wave[0].width)
        broken(made("""{"id": "a"}""", (1..9).joinToString(", ") { "\"$it:a\"" }))
        assertEquals("an app from before does not know the kind: the control for its installed classes is in the report", listOf(15, 40), listOf(15, 40).map { n -> list(LongList.of(n)).wave.sumOf { it.height } })
    }

    @Test
    fun `the marks of a row with groups - nothing without its head, the number comes with it and always stays, the type can stay away, and the value has the order of the groups`() {
        var d = Draft.of(long, emptyMap())
        val row = long.entry(shapes)!!
        fun alive() = row.choices.map { it.value }.filter { d.takes(shapes, it) }
        assertEquals("grey while the head has no mark", listOf("L", "T", "+"), alive())
        for (value in listOf("1", "2", "3", "w", "h")) assertNull(value, d.tap(shapes, value))
        d = d.tap(shapes, "T")!!
        assertEquals("the number begins with 1", mapOf(shapes to "T,1"), d.flags())
        assertEquals("each key takes a tap now", row.choices.map { it.value }, alive())
        d = d.tap(shapes, "2")!!
        assertEquals("T,2", d.flags()[shapes])
        d = d.tap(shapes, "w")!!
        assertEquals("T,2,w", d.flags()[shapes])
        assertEquals(listOf("T", "2", "w"), row.choices.map { it.value }.filter { d.marked(shapes, it) })
        d = d.tap(shapes, "h")!!
        assertEquals("one type", "T,2,h", d.flags()[shapes])
        assertEquals("another shape keeps the number and the type", "+,2,h", d.tap(shapes, "+")!!.flags()[shapes])
        assertEquals("one value of the number always has the mark: a second tap on it changes nothing", "T,2,h", d.tap(shapes, "2")!!.flags()[shapes])
        assertEquals("a second tap takes the type away", "T,2", d.tap(shapes, "h")!!.flags()[shapes])
        d = d.tap(shapes, "T")!!
        assertEquals("a second tap on the head takes the whole row away", listOf<Any?>(true, emptyMap<String, String>()), listOf(d.empty, d.flags()))
        assertEquals(listOf("L", "T", "+"), alive())
        assertEquals("and the next first mark begins with 1 again", "L,1", d.tap(shapes, "L")!!.flags()[shapes])
        assertTrue(d.tap(shapes, "L")!!.cleared().empty)
        for (value in listOf("", "4", "T,1", "x")) assertNull(value, d.tap(shapes, "L")!!.tap(shapes, value))
        assertNull("no number to count", d.tap(shapes, "L")!!.count(shapes, 2))
        // the order of the rows is that of the list
        assertEquals(listOf("--shield-rule" to "keep_one", "--move-time-ms" to "2500"), Draft.of(long, emptyMap()).tap("--move-time-ms", "2500")!!.tap("--shield-rule", "keep_one")!!.flags().toList())
    }

    @Test
    fun `the value of a row with groups and the way back - each value that the keys can make, its words, and what the row does not have is counted and not marked`() {
        // each way of the taps, against the list of all values in other words: a shape, a number, and a type or none
        val all = listOf("L", "T", "+").flatMap { s -> listOf("1", "2", "3").flatMap { n -> (listOf(null) + listOf("w", "f", "g", "l", "d", "h")).map { t -> listOfNotNull(s, n, t).joinToString(",") } } }
        assertEquals(63, all.size)
        for (value in all) {
            var d = Draft.of(long, emptyMap())
            for (v in value.split(",").let { if (it[1] == "1") it - "1" else it }) d = d.tap(shapes, v)!!
            assertEquals(mapOf(shapes to value), d.flags())
            val back = Draft.of(long, d.flags())
            assertEquals(value, listOf(d.flags(), emptyMap<String, String>()), listOf(back.flags(), back.unlisted))
            assertEquals(value.split(","), long.entry(shapes)!!.choices.map { it.value }.filter { back.marked(shapes, it) })
        }
        assertEquals(listOf("Shape alone, 1st batch: T, 2, \u6C34", "Shape alone, 1st batch: +, 1"), listOf("T,2,w", "+,1").map { long.words(shapes, it) })
        assertEquals("the words of the marks", listOf("Never clear: \u706B", "Shape alone, 1st batch: L, 3", "Many runes of a type: \u5FC3, 6"), Draft.of(long, mapOf(LongList.MANY to "h,6", shapes to "L,3", "--keep" to "f")).words())
        for (other in listOf("", "T", "2", "w", "T,w", "T,2,w,h", "T,L,2", "2,T", "T,w,2", "T,2,2", "T,4", "T,2,", ",T,2", "T,2,x", "t,2", "T, 2", "max")) {
            val d = Draft.of(long, mapOf(shapes to other, "--keep" to "f"))
            assertEquals("`$other`", listOf(mapOf("--keep" to "f"), mapOf(shapes to other)), listOf(d.flags(), d.unlisted))
            assertNull("`$other`", long.words(shapes, other))
        }
    }

    @Test
    fun `a row with groups and the pairs of the list - the whole row waits for the other one, and one value cannot be in two rows`() {
        val none = Draft.of(long, emptyMap())
        // `both`: the shapes go alone
        val fire = none.tap("--keep", "f")!!
        assertEquals("Shapes go alone: clear the other rules first.", fire.blocked(shapes, "T")!!.phone)
        assertTrue(long.entry(shapes)!!.choices.none { fire.takes(shapes, it.value) })
        val shape = none.tap(shapes, "T")!!
        for (id in listOf("--keep", "--first-combos", LongList.NOT_FIRST, "--convert")) assertTrue(id, long.entry(id)!!.choices.none { shape.takes(id, it.value) })
        assertTrue("a row in no pair with it", shape.takes("--move-time-ms", "2500"))
        // from the service both can be there: a tap can only take a mark away
        val had = Draft.of(long, mapOf("--keep" to "f", shapes to "T,2"))
        assertTrue(had.conflict != null)
        assertEquals(listOf("T", "2"), long.entry(shapes)!!.choices.map { it.value }.filter { had.takes(shapes, it) })
        assertNull(had.tap(shapes, "T")!!.conflict)
        // `same_value`: a type that must stay cannot be the type of which many clear
        val many = LongList.MANY
        assertFalse(fire.takes(many, "f"))
        assertEquals("These runes cannot clear and stay.", fire.blocked(many, "f")!!.phone)
        val heart = fire.tap(many, "h")!!
        assertEquals(mapOf("--keep" to "f", many to "h,6"), heart.flags())
        assertFalse(heart.takes(many, "f") || heart.takes("--keep", "h"))
        assertTrue(heart.takes(many, "w") && heart.takes(many, "9") && heart.takes("--keep", "w"))
        // the value that comes with the head can break a pair too: then the head takes no tap
        val begins = list(LongList.of(21).replace("\"--made-few\"", "\"--made-few-x\"").replace("\"not_together\":[", "\"not_together\":[{\"ids\":[\"$many\",\"--move-time-ms\"],\"rule\":\"same_value\"},").replace("\"value\":\"4500\"", "\"value\":\"6\""))
        val six = Draft.of(begins, emptyMap()).tap("--move-time-ms", "6")!!
        assertTrue(begins.entry(many)!!.choices.none { six.takes(many, it.value) })
    }

    @Test
    fun `the word long_list - the app asks for the long list and says the word at the start only when the service has it, and a list that it cannot show is as before`() {
        fun asked(features: String, list: String = LongList.of(21)): Triple<List<String>, Map<String, Any?>, Bridge> {
            FakeService(get = { name -> if (name == "health") Act.Answer(200, """{"service": "bridge", "protocol": 1, "features": [$features]}""") else Act.Answer(200, ByHand.answer(list)) }, act = LongList.Service()).use { service ->
                val bridge = service.bridge()
                bridge.options()
                bridge.start(Settings())
                return Triple(service.asked.toList(), service.seen[0].fields - listOf("mode", "stage", "flags", "arena", "use_team_ignores"), bridge)
            }
        }
        val all = """"options", "board", "twos_stay", "turned_runes", "nobody_looks", "long_list""""
        val true3 = mapOf("twos_stay" to true, "turned_runes" to true, "long_list" to true)
        assertEquals(listOf("health", "options?twos_stay&turned_runes&long_list") to true3, asked(all).let { it.first to it.second })
        assertEquals("the order of the words of `health` says nothing", true3, asked(""""long_list", "turned_runes", "twos_stay", "options"""").second)
        assertEquals("a service of today", listOf("health", "options?twos_stay&turned_runes") to true3 - "long_list", asked(all.replace(", \"long_list\"", ""), LongList.of(13)).let { it.first to it.second })
        assertEquals("the word alone is no word that this app can say", listOf("health", "options?twos_stay") to mapOf("twos_stay" to true), asked(all.replace("\"turned_runes\", ", ""), LongList.of(13)).let { it.first to it.second })
        for (list in listOf(LongList.of(41), LongList.of(21).replace("\"kind\":\"picks\"", "\"kind\":\"wheel\""))) {
            val (calls, said, bridge) = asked(all, list)
            assertEquals("no key Strategy, and the session starts without a word", listOf(2, emptyMap<String, Any?>(), true), listOf(calls.size, said, bridge.unshown))
        }
        assertEquals(40, list(LongList.of(40)).wave.sumOf { it.height })
    }

    /** The names of the fields of a JSON object. */
    private fun names(text: String) = (Json.parse(text) as Map<*, *>).keys

    @Test
    fun `the answers that are written by hand have the form of the recorded ones - the list, a set, a refusal, and the texts`() {
        // Issue #134: the service of today, recorded. The list has more rows than the one of the design, and the app reads each of them
        val real = Options.of(fields(ByHand.RECORDED))
        val rows = fields(ByHand.RECORDED).fields("options").list("wave").map { it as Map<*, *> }
        assertEquals(listOf(11, 11), listOf(rows.size, real.wave.size))
        assertEquals(listOf("team", "speed", "hp_floor"), real.session!!.map { it.id })
        assertEquals(names(ByHand.LIST), names(Json.write((Json.parse(ByHand.RECORDED) as Map<*, *>)["options"])))
        fun of(rows: List<Map<*, *>>) = rows.flatMap { it.keys }.toSet() to rows.flatMap { row -> (row["choices"] as List<*>).flatMap { (it as Map<*, *>).keys } }.toSet()
        assertEquals("the fields of a row and of a choice", of(fields(ByHand.answer()).fields("options").list("wave").map { it as Map<*, *> }), of(rows))
        assertEquals("each choice of the list has its words", real.wave.sumOf { it.choices.size }, real.wave.sumOf { e -> e.choices.count { real.words(e.id, it.value) != null } })
        // the answers of `session/rules`, and the refusal of a plan
        val set = recorded("rules")[1].answer
        assertEquals(names(set), names(ByHand.ruled(mapOf("a" to "b"), "x")))
        val refusals = recorded("rules_more").filter { it.call == "session/rules" && it.fields.has("refused") }
        assertEquals(listOf("options_changed", "rules_refused", "wave_step"), refusals.map { it.fields.fields("refused").text("code") })
        for (row in refusals) {
            assertEquals(row.answer, names(row.answer), names(ByHand.refused("x", "y")))
            val mine = (Json.parse(ByHand.refused("x", "y")) as Map<*, *>)["refused"] as Map<*, *>
            assertTrue(row.answer, ((Json.parse(row.answer) as Map<*, *>)["refused"] as Map<*, *>).keys.containsAll(mine.keys))
            assertTrue("the app reads it", Answers.phone(row.fields.fields("refused"))!!.isNotEmpty() && Answers.rules(row.fields) != null)
        }
        assertEquals("the text about a new list", ByHand.CHANGED, Answers.phone(refusals[0].fields.fields("refused")))
        val open = recorded("rules_open")
        assertEquals("the text about rules to check", ByHand.CHECK, Answers.phone(open.first { it.fields.has("refused") }.fields.fields("refused")))
        val warned = open.first { it.call == "plan" && it.fields.fields("rules_now").flag("open") }.fields
        assertEquals("the sentence of a preview plan", listOf(ByHand.warning(warned.fields("rules_now").text("line"))), warned.texts("warnings"))
        assertTrue("a plan answer has the long list `rules`, and `rules_now`", warned.list("rules").isNotEmpty())
    }

    @Test
    fun `a rule in the words of the list - the title of its row and its choices`() {
        assertEquals("Combos, whole move: at least 5", options.words("--total-combos", "5+"))
        assertEquals("Shielded runes: keep 1", options.words("--shield-rule", "keep_one"))
        assertEquals("Never in 1st batch: Water, Dark", options.words("--first-wave-no", "w,d"))
        for ((id, value) in listOf("--total-combos" to "4+", "--beam" to "800", "--first-wave-no" to "w,x", "--first-wave-no" to "")) assertNull("$id=$value", options.words(id, value))
    }

    // ---- the calls

    @Test
    fun `a service without the feature has no list - one call of health, no call of options, and the answers are read as before`() {
        // the service of today, and a `features` without `options`
        for (health in listOf(FakeService.HEALTH, """{"service": "bridge", "protocol": 1, "features": ["answers"]}""")) {
            FakeService(get = { name -> if (name == "health") Act.Answer(200, health) else Act.Die }) { _, _ -> Act.Answer(200, recorded("preview")[0].answer) }.use { service ->
                val bridge = service.bridge()
                assertNull(bridge.options())
                assertEquals(listOf("health"), service.asked)
                assertNull("no line of the rules is asked of such a service", bridge.start(Settings()).rules)
                assertEquals(listOf("session/start"), service.calls)
            }
        }
    }

    @Test
    fun `a service with the feature gives its list - and each answer that names the rules must then say which rules count`() {
        val start = recorded("preview")[0].answer
        val plan = recorded("preview")[1].answer
        val step = recorded("enemy_offer").first { it.call == "session/wave" }.answer
        val result = recorded("preview").last { it.call == "result" }.answer
        val waits = recorded("uncertain")[4].answer
        val frame = Frame(ByteArray(50), 5, Device(true, true, "1080x2340"), Format.RECORDER)
        val answers = ArrayList<String>()
        FakeService(get = FakeService.listing(ByHand.LIST)) { i, _ -> Act.Answer(200, answers[i]) }.use { service ->
            val bridge = service.bridge()
            assertEquals(ByHand.VERSION, bridge.options()!!.version)
            assertEquals(listOf("health", "options"), service.asked)
            // each answer with its line
            answers += listOf(ByHand.with(start), ByHand.with(plan, "never: Fire", open = true), ByHand.with(step, "total 5+"), ByHand.with(result, "never: Fire"), waits, ByHand.with(waits, "x", open = true))
            assertEquals(Rules("plain", false), bridge.start(Settings()).rules)
            assertEquals("a plan has the long list `rules`, and the line beside it", Rules("never: Fire", true), bridge.plan(listOf(frame)).first!!.rules)
            assertEquals(Rules("total 5+", false), bridge.wave(WaveStep(false), "preview", null).rules)
            assertEquals(Rules("never: Fire", false), bridge.result("p", "sent", 5, frame).rules)
            assertNull("a judgement that is not ready can leave it out", bridge.result("p", "sent", 5, frame).rules)
            assertEquals(Rules("x", true), bridge.result("p", "sent", 5, frame).rules)
            answers += listOf(result, ByHand.with(result, "y"))
            assertNull("nothing was played: the answer to `not_sent` can leave it out", bridge.result("p", "not_sent", null, null).rules)
            assertEquals("and where it is there, it is read", Rules("y", false), bridge.result("p", "not_sent", null, null).rules)
            // the same answers without the line: the answer is not valid, and it is no plan, no step and no judgement
            val from = answers.size
            answers += listOf(start, plan, step, result)
            val faults = listOf<() -> Any?>({ bridge.start(Settings()) }, { bridge.plan(listOf(frame)) }, { bridge.wave(WaveStep(false), "preview", null) }, { bridge.result("p", "sent", 5, frame) }).map { assertThrows(Fault::class.java) { it() } }
            assertEquals(List(4) { listOf(Fault.Kind.LOST, "broken_answer", "The answer of the PC is not valid: the answer does not say which rules count") }, faults.map { listOf(it.kind, it.code, it.text) })
            assertEquals(from + 4, service.seen.size)
        }
    }

    @Test
    fun `the line of the rules - the object rules_now with line and open, one line of signs, and never beside an object rules that says another thing`() {
        fun rules(text: String) = Answers.rules(fields(text))
        assertEquals(Rules("never: Fire \u00B7 shield: keep 1", false), rules("""{"rules_now": {"line": "never: Fire \u00B7 shield: keep 1", "open": false}}"""))
        assertEquals(Rules("plain", true), rules("""{"rules_now": {"line": "plain", "open": true}}"""))
        // a plan answer: `rules` is the long list of the solver options, and it is not the line
        assertEquals(Rules("a", false), rules("""{"rules": [{"rule": "--x", "value": "1", "source": "s"}], "rules_now": {"line": "a", "open": false}}"""))
        assertNull(rules("""{"rules": [{"rule": "--x", "value": "1", "source": "s"}]}"""))
        assertNull(rules("""{"wave": 1}"""))
        // each other answer of the service has the same object under `rules` too: the app reads `rules_now`, and the two must say one thing
        assertEquals(Rules("a", false), rules("""{"rules": {"line": "a", "open": false}, "rules_now": {"line": "a", "open": false}}"""))
        assertNull("the name of the line is `rules_now`: an object `rules` alone is not read", rules("""{"rules": {"line": "a", "open": false}}"""))
        for (bad in listOf(
            """{"rules": {"line": "a", "open": false}, "rules_now": {"line": "b", "open": false}}""", """{"rules": {"line": "a", "open": false}, "rules_now": {"line": "a", "open": true}}""",
            """{"rules": {"line": "a"}, "rules_now": {"line": "a", "open": false}}""",
            """{"rules_now": {"line": "a"}}""", """{"rules_now": {"open": true}}""", """{"rules_now": {"line": " \n\t ", "open": true}}""", """{"rules_now": {"line": 5, "open": true}}""", """{"rules_now": {"line": "a", "open": "true"}}""",
            """{"rules_now": "plain"}""", """{"rules_now": ["plain"]}""",
        )) assertThrows(bad, Broken::class.java) { rules(bad) }
        assertEquals("one line", "a b", rules("""{"rules_now": {"line": " a \n b ", "open": false}}""")!!.line)
        // the service promises 40 characters, and 65 with the three rules that it always names (work orders 171 and 173). A longer line is cut with a mark; the mark says that something is not shown
        assertEquals("x".repeat(72), rules("""{"rules_now": {"line": "${"x".repeat(72)}", "open": false}}""")!!.line)
        assertEquals("x".repeat(71) + "\u2026", rules("""{"rules_now": {"line": "${"x".repeat(73)}", "open": false}}""")!!.line)
        // work order 171: a service that changes the rules by itself says the whole set too, what the next wave step leaves of it, and the line of what goes
        assertEquals(Rules("a \u00B7 b", false, mapOf("--x" to "1", "--y" to "2"), mapOf("--x" to "1"), "b"), rules("""{"rules_now": {"line": "a \u00B7 b", "open": false, "flags": {"--x": "1", "--y": "2"}, "stays": {"--x": "1"}, "ends": " b "}}"""))
        assertEquals(Rules("plain", false, emptyMap(), emptyMap(), null), rules("""{"rules_now": {"line": "plain", "open": false, "flags": {}, "stays": {}, "ends": null}}"""))
        for (bad in listOf("\"flags\": 1", "\"flags\": {\"--x\": 1}", "\"flags\": {}, \"stays\": []", "\"flags\": {}, \"ends\": 5", "\"flags\": {}, \"ends\": \" \""))
            assertThrows(bad, Broken::class.java) { rules("""{"rules_now": {"line": "a", "open": false, $bad}}""") }
        // an answer that must say it and has only the object `rules`: no answer
        assertThrows(Broken::class.java) { Answers.started(fields(recorded("preview")[0].answer.replaceFirst("{", "{\"rules\": {\"line\": \"plain\", \"open\": false}, ")), listed = true) }
    }

    @Test
    fun `session rules - the request has the session, the version of the list and the whole set, or no set at all - and the answer is read whole`() {
        val set = mapOf("--first-wave-no" to "f", "--shield-rule" to "keep_one")
        FakeService(get = FakeService.listing(ByHand.LIST)) { i, r ->
            Act.Answer(200, when {
                r.call == "session/start" -> ByHand.with(recorded("preview")[0].answer)
                i == 1 -> ByHand.ruled(set, "never: Fire \u00B7 shield: keep 1")
                i == 2 -> ByHand.ruled(emptyMap(), "plain")
                i == 3 -> ByHand.ruled(set, "never: Fire", mode = "auto-wave", open = true, auto = """{"may_continue": false, "reason": "the rules changed", "code": "rules_changed", "phone": "The rules changed. Tap Auto."}""")
                else -> ByHand.refused("rules_refused", ByHand.REFUSED, line = "never: Fire", more = """, "option": "--shield-rule"""")
            })
        }.use { service ->
            val bridge = service.bridge()
            val version = bridge.options()!!.version
            val session = bridge.start(Settings()).session
            val said = bridge.rules(set, version)
            assertEquals(mapOf("session" to session, "options" to ByHand.VERSION, "flags" to set), service.seen[1].fields)
            assertEquals("no picture goes with it", 0, service.seen[1].frames.size)
            assertEquals(listOf(1, "preview", set, Rules("never: Fire \u00B7 shield: keep 1", false), null), listOf(said.wave, said.mode, said.flags, said.rules, said.auto))
            bridge.rules(emptyMap(), version) // the plain wave is an empty set, not a missing one
            assertEquals(mapOf("session" to session, "options" to ByHand.VERSION, "flags" to emptyMap<String, String>()), service.seen[2].fields)
            val stopped = bridge.rules(null, version) // only asks
            assertEquals(mapOf("session" to session, "options" to ByHand.VERSION), service.seen[3].fields)
            assertEquals(listOf("auto-wave", Rules("never: Fire", true), Auto(false, "the rules changed", "rules_changed", "The rules changed. Tap Auto.")), listOf(stopped.mode, stopped.rules, stopped.auto))
            // a refusal: its short text, and the line of the rules that still count
            val f = assertThrows(Fault::class.java) { bridge.rules(set, version) }
            assertEquals(listOf(Fault.Kind.REFUSED, "rules_refused", ByHand.REFUSED, Rules("never: Fire", false)), listOf(f.kind, f.code, f.phone, f.rules))
            assertEquals(listOf("session/start", "session/rules", "session/rules", "session/rules", "session/rules"), service.calls)
        }
        // an answer of `session/rules` without the line is no answer, and a service without the call (404) did nothing
        for ((status, body, kind) in listOf(Triple(200, """{"wave": 1, "mode": "preview", "flags": {}, "rules": {"line": "plain", "open": false}, "auto": null}""", Fault.Kind.LOST), Triple(404, """{"error": "no such call"}""", Fault.Kind.REJECTED))) {
            FakeService { _, _ -> Act.Answer(status, body) }.use { service -> assertEquals(kind, assertThrows(Fault::class.java) { service.bridge().rules(emptyMap(), "v") }.kind) }
        }
    }

    @Test
    fun `a service that says it has a list and gives none is a fault - and the calls for the list touch no picture and no session`() {
        fun fault(get: (String) -> Act) = FakeService(get = get) { _, _ -> Act.Die }.use { service -> assertThrows(Fault::class.java) { service.bridge().options() }.also { assertEquals(emptyList<String>(), service.calls) } }
        val has = """{"service": "bridge", "protocol": 1, "features": ["options"]}"""
        assertEquals(listOf(Fault.Kind.REJECTED, "status_404"), fault { if (it == "health") Act.Answer(200, has) else Act.Answer(404, """{"error": "no such call"}""") }.let { listOf(it.kind, it.code) })
        // an answer to `options` that is not one of the bridge
        for (other in listOf("""{"service": "other", "protocol": 1, "options": ${ByHand.LIST}}""", """{"options": ${ByHand.LIST}}""", "[]", "no JSON")) assertEquals(other, "broken_answer", fault { if (it == "health") Act.Answer(200, has) else Act.Answer(200, other) }.code)
        assertEquals(Fault.Kind.LOST, fault { if (it == "health") Act.Answer(200, has) else Act.DieInAnswer(ByHand.answer()) }.kind)
        assertEquals("no_connection", fault { Act.Die }.code)
        assertEquals("broken_answer", fault { Act.Answer(200, """{"service": "other", "protocol": 1, "features": ["options"]}""") }.code)
        assertEquals("broken_answer", fault { Act.Answer(200, """{"service": "bridge", "protocol": 1, "features": "options"}""") }.code)
        assertEquals(listOf(Fault.Kind.REJECTED, "token"), fault { Act.Answer(401, "{}") }.let { listOf(it.kind, it.code) })
        // Issue #134 (review 153, M3): an answer of the bridge with a list that this app cannot read or show is no fault. For this app the service is one without a list, and `unshown` says why
        for (list in listOf("""{"version": "v", "session": [], "wave": [{"id": "x"}]}""", ByHand.made(41), "[]")) {
            var health = has
            FakeService(get = { if (it == "health") Act.Answer(200, health) else Act.Answer(200, ByHand.answer(list)) }) { _, _ -> Act.Answer(200, ByHand.with(recorded("preview")[0].answer, "never: Fire")) }.use { service ->
                val bridge = service.bridge()
                assertFalse("before the first look", bridge.unshown)
                assertNull(bridge.options())
                assertTrue(bridge.unshown)
                assertNull("the line of the rules is not read: the app has no place for it", bridge.start(Settings()).rules)
                health = FakeService.HEALTH
                assertNull(bridge.options())
                assertFalse("a service without the feature has no list", bridge.unshown)
            }
        }
        // a time-out and a Stop end the call as each call
        FakeService(get = { Act.Silence }) { _, _ -> Act.Die }.use { service ->
            assertEquals("timeout", assertThrows(Fault::class.java) { service.bridge(Limits(300, 100)).options() }.code)
            assertEquals("stopped", assertThrows(Fault::class.java) { service.bridge().options { true } }.code)
        }
        // After a list the answers must have the line. A later look that fails leaves that as it was; a later service without the feature ends it
        var health = has
        var list: Act = Act.Answer(200, ByHand.answer())
        FakeService(get = { if (it == "health") Act.Answer(200, health) else list }) { _, _ -> Act.Answer(200, recorded("preview")[0].answer) }.use { service ->
            val bridge = service.bridge()
            bridge.options()
            assertEquals("broken_answer", assertThrows(Fault::class.java) { bridge.start(Settings()) }.code)
            list = Act.Answer(500, "{}")
            assertThrows(Fault::class.java) { bridge.options() }
            assertEquals("still a service with a list", "broken_answer", assertThrows(Fault::class.java) { bridge.start(Settings()) }.code)
            health = FakeService.HEALTH
            assertNull(bridge.options())
            assertNull(bridge.start(Settings()).rules)
        }
    }

    @Test
    fun `session rules sends wave and use only when health has use_count`() {
        val set = mapOf("--first-wave-no" to "f")
        val withUseCount: (String) -> Act = { name ->
            when (name) {
                "health" -> Act.Answer(200, """{"service": "bridge", "protocol": 1, "features": ["options", "use_count"]}""")
                "options" -> Act.Answer(200, """{"service": "bridge", "protocol": 1, "options": ${ByHand.LIST}}""")
                else -> Act.Answer(404, """{"error": "no such call"}""")
            }
        }
        FakeService(get = withUseCount) { _, r ->
            Act.Answer(200, if (r.call == "session/start") ByHand.with(recorded("preview")[0].answer) else ByHand.ruled(set, "never: Fire"))
        }.use { service ->
            val bridge = service.bridge()
            val version = bridge.options()!!.version
            val session = bridge.start(Settings()).session
            bridge.rules(set, version, wave = 2, use = 3)
            assertEquals(mapOf("session" to session, "options" to version, "flags" to set, "wave" to 2L, "use" to 3L), service.seen[1].fields)
            bridge.rules(null, version, wave = 2, use = 4) // no flags: never sends wave or use
            assertEquals(mapOf("session" to session, "options" to version), service.seen[2].fields)
        }
        FakeService(get = FakeService.listing(ByHand.LIST)) { _, r ->
            Act.Answer(200, if (r.call == "session/start") ByHand.with(recorded("preview")[0].answer) else ByHand.ruled(set, "never: Fire"))
        }.use { service ->
            val bridge = service.bridge()
            val version = bridge.options()!!.version
            val session = bridge.start(Settings()).session
            bridge.rules(set, version, wave = 2, use = 3) // service without use_count: exact request of before
            assertEquals(mapOf("session" to session, "options" to version, "flags" to set), service.seen[1].fields)
        }
    }
}
