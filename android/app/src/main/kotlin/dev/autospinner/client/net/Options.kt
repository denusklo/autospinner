package dev.autospinner.client.net

/**
 * The rules of a wave as the service has them (work order 153; DESIGN-OPTIONS section 4.4): [line] is its one line for the bar ("plain" for no rule), made by the service. [open]: the rules
 * are to check, because the enemy may be another one. The app makes neither of them.
 */
data class Rules(
    val line: String, val open: Boolean,
    /**
     * Work order 171: the whole SET that counts, as the panel marks it; null from a service that never changes the rules by itself. One with [Bridge.stays] does: a rule for one turn is used up by a move, and
     * a rule for the battle stays after the step to the next wave.
     */
    val flags: Map<String, String>? = null,
    /** With [flags]: the rules that the step to the next wave leaves there. */
    val stays: Map<String, String> = emptyMap(),
    /** With [flags]: the line of the rules that go with that step; null: none goes. */
    val ends: String? = null,
)

/** The answer of `session/rules`: the wave, the mode, the rules of the wave and their line, as the service has them after the call. */
class Ruled(val wave: Int, val mode: String, val flags: Map<String, String>, val rules: Rules, val auto: Auto?)

/**
 * One value that the user can choose. [value] goes to the service as it came. [part]: the word in front of a group of choices of one row ("at least", "exactly"). [short]: its text in a label of a preset.
 * [pick]: the group of this choice, in a row of the kind `picks` only ([Pick]).
 */
class Choice(val value: String, val label: String, val part: String?, val short: String?, val pick: String? = null)

/**
 * One group of the choices of a row of the kind `picks` (work order 178): one of them has the mark. The FIRST group is the head of its row: without a mark there the row counts nothing, and no other key of it takes a tap.
 * [begin]: this value gets its mark together with the first mark of the head, and from then on one value of this group always has one. Null, and not the head: the group is free, it can stay without a mark.
 */
class Pick(val id: String, val begin: String?, val choices: List<Choice>)

/**
 * One rule of a wave: one row of the panel. [id] is the name of the option for the service; the app never reads it. [set]: each choice is its own switch, and the values go joined with
 * [join] in the order of the list. Not [set]: one value, or none. [count]: the row has ONE number (work order 173), and each choice is a switch behind it.
 * [picks]: the row has groups of choices (work order 178), and its value is one choice of each group, in their order, joined with [join].
 */
class Entry(val id: String, val title: String, val set: Boolean, val join: String, val short: String?, val choices: List<Choice>, val count: Count? = null, val picks: List<Pick>? = null) {
    /** The lines of keys of this row: the choices in their order, a new line where [Choice.part] changes. */
    val lines: List<List<Choice>> = ArrayList<MutableList<Choice>>().also { all -> for (c in choices) if (all.isEmpty() || all.last().last().part != c.part) all += mutableListOf(c) else all.last() += c }

    /** How many lines of the panel this row needs, and the most keys in one of them. A number has one line: the keys for less and more, the number between them, and the choices (`ui/NumberRow.kt`). */
    val height: Int get() = if (count == null) lines.size else 1
    val width: Int get() = if (count == null) lines.maxOf { it.size } else choices.size + 3

    /** The choices that [value] names in a row of the kind `picks`, or null: it is no value of this row. One choice of each group, in the order of the groups; only a free group can be missing. */
    fun picked(value: String): List<Choice>? {
        val said = value.split(join).map { v -> choices.firstOrNull { it.value == v } ?: return null }
        return said.takeIf { it.map { c -> c.pick } == picks!!.filterIndexed { i, p -> i == 0 || p.begin != null || it.any { c -> c.pick == p.id } }.map { p -> p.id } }
    }
}

/**
 * The number of a row of the kind `number` (work order 173). The user changes it with the keys for less and more, from [least] to [most], and [begin] is there before he has set one. The value of the rule is [before] and
 * the number.
 */
class Count(val before: String, val least: Int, val most: Int, val begin: Int) {
    fun value(number: Int) = "$before$number"

    /** The number of this [value], or null: it is no value of this row. */
    fun of(value: String): Int? = (least..most).firstOrNull { value(it) == value }
}

/** Two rows that cannot both hold ([same]: they cannot share a value; else: they cannot both be set). [phone]: the words of the service for it. */
class Apart(val first: String, val second: String, val same: Boolean, val phone: String?)

/** One choice of a session (the team, the search, the HP floor), for the settings screen. A value is null, a text or a whole number, as the service sent it. */
class Field(val id: String, val title: String, val choices: List<Pair<Any?, String>>, val default: Any?)

/**
 * The list of the service: what the app can offer (`GET /v1/options`). The service owns it. The app keeps it in memory for one session, draws it in its order and sends back only values
 * that it holds: no name of an option, no value and no title is in the code of the app.
 * Everything of the rules of a wave that is not as section 4.2 says is [Broken], and so is a list that the panel cannot show whole: then the session has no key Strategy ([Bridge.options]).
 * [session]: the choices of a session (the team, the search, the HP floor), for the settings screen of a later order. Nothing uses them yet, so a fault in that part never ends a start
 * (review 153, M3): the part is then null, "no session part", and the rules of a wave are read as always.
 */
class Options(val version: String, val session: List<Field>?, val wave: List<Entry>, val apart: List<Apart>) {
    fun entry(id: String) = wave.firstOrNull { it.id == id }

    /** The rule [id] = [value] in the words of the list: the title of its row and its choices ("Combos, whole move: at least 5"). Null: the list does not have this rule. */
    fun words(id: String, value: String): String? {
        val entry = entry(id) ?: return null
        val said = if (entry.picks != null) entry.picked(value)?.map { it.label } ?: return null else (if (entry.set || entry.count != null) value.split(entry.join) else listOf(value)).map { v ->
            entry.count?.of(v)?.toString() ?: entry.choices.firstOrNull { it.value == v }?.let { listOfNotNull(it.part, it.label).joinToString(" ") } ?: return null
        }
        return "${entry.title}: " + said.joinToString(", ")
    }

    companion object {
        /**
         * The room of the panel: lines of keys, keys in one line, and the length of a text. A list above them is not shown. Since work order 178 the rows scroll, so the number of lines is no question of the height of the
         * panel any more (`ui/PanelPlace.kt`): it is what he can still look through. An app from before it has the room for 14.
         */
        const val MOST_LINES = 40
        const val MOST_KEYS = 8
        const val MOST_TITLE = 60
        const val MOST_LABEL = 40
        const val MOST_NUMBER = 99
        private val ONE_LINE = Regex("[\\s\\p{Z}\\p{C}]+")

        /** [Broken] when [a] is no answer of the bridge. */
        fun ours(a: Fields) {
            if (a.text("service") != "bridge" || a.int("protocol") != 1) throw Broken("another service or protocol")
        }

        fun of(a: Fields): Options {
            ours(a)
            val o = a.fields("options")
            val wave = o.list("wave").map { entry(Fields.of(it, "wave")) }
            if (wave.map { it.id }.toSet().size != wave.size) throw Broken("two rows of the list have one name")
            if (wave.sumOf { it.height } > MOST_LINES) throw Broken("the list has more rows than the panel can show")
            val apart = (if (o.has("not_together")) o.list("not_together") else emptyList()).mapNotNull { apart(Fields.of(it, "not_together"), wave) }
            if (o.has("presets")) o.list("presets") // version 1 of the service gives none, and section 4.2 does not say what one looks like: its entries are not read
            val session = try {
                o.list("session").map { field(Fields.of(it, "session")) }
            } catch (_: Broken) {
                null // a part that is missing, or that has a text that the settings screen could not show (a team label of 48 characters): no session part
            }
            return Options(text(o, "version", 64), session, wave, apart)
        }

        /** A text for the screen: one line of visible signs, not empty and not longer than [most]. A cut text could say another thing. */
        private fun text(a: Fields, name: String, most: Int) = a.text(name).replace(ONE_LINE, " ").trim().also { if (it.isEmpty() || it.length > most) throw Broken("`$name` is empty or too long") }

        private fun entry(e: Fields): Entry {
            val set = when (e.text("kind")) {
                "one" -> false
                "set" -> true
                "number" -> false
                "picks" -> false
                else -> throw Broken("`kind` is not `one`, `set`, `number` or `picks`")
            }
            val groups = e.text("kind") == "picks"
            val count = if (e.text("kind") == "number") count(e) else null
            val join = if (set || count != null || groups) e.text("join").also { if (it.isEmpty()) throw Broken("`join` is empty") } else ""
            val choices = e.list("choices").map {
                Fields.of(it, "choices").let { c -> Choice(c.text("value"), text(c, "label", MOST_LABEL), c.textOrNull("part")?.let { text(c, "part", MOST_LABEL) }, c.textOrNull("short"), if (groups) c.text("pick") else null) }
            }
            if ((choices.isEmpty() && count == null) || choices.map { it.value }.toSet().size != choices.size || choices.any { it.value.isEmpty() || (join.isNotEmpty() && join in it.value) || count?.of(it.value) != null }) throw Broken("the choices of a row are not distinct values")
            return Entry(e.text("id").also { if (it.isEmpty()) throw Broken("`id` is empty") }, text(e, "title", MOST_TITLE), set, join, e.textOrNull("short"), choices, count, if (groups) picks(e, choices) else null).also {
                if (it.width > MOST_KEYS) throw Broken("a row has more choices than the panel can show")
            }
        }

        /**
         * The groups of a row of the kind `picks`. The [choices] stand in the order of the groups, all of one group together. The first group is the head: it has no `begin` and is not `free`. Each other group has exactly one
         * of the two: else nobody could say what the row is without a mark there.
         */
        private fun picks(e: Fields, choices: List<Choice>): List<Pick> {
            val picks = e.list("picks").mapIndexed { i, it ->
                val p = Fields.of(it, "picks")
                val begin = p.textOrNull("begin")
                val free = p.flagOrNull("free") == true
                if (if (i == 0) begin != null || free else (begin != null) == free) throw Broken("a group of choices must be the head, begin with a value or be free")
                val pick = Pick(p.text("id"), begin, choices.filter { c -> c.pick == p.text("id") })
                if (pick.choices.isEmpty() || (begin != null && pick.choices.none { c -> c.value == begin })) throw Broken("a group has no choice, or it begins with a value that it does not have")
                pick
            }
            if (picks.isEmpty() || picks.map { it.id }.toSet().size != picks.size || picks.flatMap { it.choices } != choices) throw Broken("the choices of a row do not stand in the order of its groups")
            return picks
        }

        private fun count(e: Fields): Count {
            val count = Count(e.text("before"), e.int("least"), e.int("most"), e.int("begin"))
            if (count.least < 0 || count.most > MOST_NUMBER || count.begin !in count.least..count.most) throw Broken("the number of a row is out of range")
            if (e.text("join").let { join -> (count.least..count.most).any { join in count.value(it) } }) throw Broken("the number of a row has the `join` in it")
            return count
        }

        /** Null: the pair names a row that the list does not have. The panel cannot make such a pair, and the service refuses it. */
        private fun apart(p: Fields, wave: List<Entry>): Apart? {
            val ids = p.texts("ids")
            if (ids.size != 2 || ids[0] == ids[1]) throw Broken("`not_together` is no pair")
            val same = when (p.text("rule")) {
                "same_value" -> true
                "both" -> false
                else -> throw Broken("`not_together` has another rule")
            }
            return if (ids.all { id -> wave.any { it.id == id } }) Apart(ids[0], ids[1], same, Answers.phone(p)) else null
        }

        private fun field(f: Fields): Field {
            fun value(a: Fields, name: String): Any? = if (!a.has(name)) null else try {
                a.text(name)
            } catch (_: Broken) {
                a.int(name) // a text or a whole number, and nothing else
            }
            val choices = f.list("choices").map { Fields.of(it, "choices").let { c -> value(c, "value") to text(c, "label", MOST_LABEL) } }
            if (choices.isEmpty() || choices.map { it.first }.toSet().size != choices.size) throw Broken("the choices of a session field are not distinct values")
            return Field(f.text("id"), text(f, "title", MOST_TITLE), choices, value(f, "default"))
        }
    }
}

/**
 * The marks of the panel: a set of values that is NOT a rule yet. It becomes the rules of the wave only when the service has accepted it (`session/rules`), and the bar shows only what the
 * service then says. It never changes: each tap makes a new one.
 * [marks]: for each row its marked values, in the order of the list. [unlisted]: rules that the wave has at the service and that this list cannot show (another option, or a value that is
 * no choice). The panel says how many they are; the set of [flags] does not hold them, so Use takes them away, and the line of the service then shows what counts.
 * [numbers] (work order 173): the number that each row with a number shows. It is no mark: a row without a mark counts nothing, and its number stays there for the next time. The marks of such a row are its number
 * first, and then its choices.
 */
class Draft private constructor(val options: Options, private val marks: Map<String, List<String>>, val unlisted: Map<String, String>, val numbers: Map<String, Int>) {
    fun marked(id: String, value: String) = marks[id]?.contains(value) == true

    val empty: Boolean get() = marks.isEmpty()

    /** The pair of the list that forbids to mark [value] in the row [id] now, or null. A marked value is never forbidden: a tap takes its mark away. */
    fun blocked(id: String, value: String): Apart? {
        if (marked(id, value) || !offers(id, value)) return null
        return breaks(id, tapped(id, value))
    }

    /** The first pair of the row [id] that the marks [after] break, or null. */
    private fun breaks(id: String, after: Draft): Apart? = options.apart.firstOrNull { (it.first == id || it.second == id) && after.broken(it) }

    /** The list has a key for [value] in the row [id] now: a choice, or the number that the row shows. In a row with groups only the head has keys while it has no mark (work order 178). */
    private fun offers(id: String, value: String) = options.entry(id)?.let { e ->
        (if (e.picks == null || id in marks) e.choices else e.picks.first().choices).any { it.value == value } || e.count?.value(numbers.getValue(id)) == value
    } == true

    /** The first pair of the list that the marks break, or null. Only rules that came from the service can do it: a tap cannot ([blocked]). */
    val conflict: Apart? get() = options.apart.firstOrNull(::broken)

    private fun broken(pair: Apart): Boolean {
        val a = marks[pair.first].orEmpty()
        val b = marks[pair.second].orEmpty()
        return if (pair.same) a.any { it in b } else a.isNotEmpty() && b.isNotEmpty()
    }

    /** True when a tap on this value counts: the list has it, and no pair forbids it. */
    fun takes(id: String, value: String): Boolean = offers(id, value) && blocked(id, value) == null

    /** After a tap on [value] of the row [id]: a second tap takes the mark away; a row of one value moves its mark. Null: the tap does not count ([takes]). */
    fun tap(id: String, value: String): Draft? = if (takes(id, value)) tapped(id, value) else null

    private fun tapped(id: String, value: String): Draft {
        val entry = options.entry(id)!!
        val old = marks[id].orEmpty()
        val number = entry.count?.value(numbers.getValue(id))
        val new = when {
            entry.picks != null -> picked(entry.picks, old, value)
            number == null -> if (value in old) old - value else if (entry.set) entry.choices.map { it.value }.filter { it == value || it in old } else listOf(value)
            value == number -> if (old.isEmpty()) listOf(number) else emptyList() // the mark of the whole row
            else -> listOf(number) + entry.choices.map { it.value }.filter { (it == value) != (it in old) } // a choice behind the number marks the number too
        }
        return Draft(options, if (new.isEmpty()) marks - id else marks + (id to new), unlisted, numbers)
    }

    /**
     * The marks of a row with the groups [picks] after a tap on [value]: it gets the mark of its group. A second tap takes the mark of the head away, and with it each other mark of the row; it takes the mark of a free group
     * away; in each other group it changes nothing, because one value there always has the mark.
     */
    private fun picked(picks: List<Pick>, old: List<String>, value: String): List<String> {
        val at = picks.first { p -> p.choices.any { it.value == value } }
        return if (value !in old) picks.mapNotNull { p -> if (p === at) value else p.choices.firstOrNull { it.value in old }?.value ?: p.begin }
        else if (at === picks.first()) emptyList() else if (at.begin == null) old - value else old
    }

    /**
     * After a tap on the key for less or for more of the row [id]: the row shows [number] now, and it has a mark, with the choices that were marked behind it. Null: the tap does not count (no such row; not the number
     * beside the one of now, so a tap that comes late changes nothing; the end of the range; a pair of the list forbids the row).
     */
    fun count(id: String, number: Int): Draft? {
        val count = options.entry(id)?.count ?: return null
        if (number !in count.least..count.most || Math.abs(number - numbers.getValue(id)) != 1) return null
        val after = Draft(options, marks + (id to listOf(count.value(number)) + marks[id].orEmpty().drop(1)), unlisted, numbers + (id to number))
        return after.takeIf { breaks(id, it) == null }
    }

    /** No mark: the plain wave, when Use sends it. The numbers stay where they are. */
    fun cleared() = Draft(options, emptyMap(), unlisted, numbers)

    /** The WHOLE set for `session/rules`, in the order of the list. */
    fun flags(): Map<String, String> = options.wave.filter { it.id in marks }.associate { it.id to marks.getValue(it.id).joinToString(it.join) }

    /** Each marked row in the words of the list ([Options.words]), in its order: what the head of the panel says about rows that he does not see (work order 178). */
    fun words(): List<String> = flags().map { (id, value) -> options.words(id, value)!! }

    companion object {
        /** The marks for the rules [flags] that the service has. [numbers]: the numbers that the user has set before, for the rows without a mark. */
        fun of(options: Options, flags: Map<String, String>, numbers: Map<String, Int> = emptyMap()): Draft {
            val marks = LinkedHashMap<String, List<String>>()
            val unlisted = LinkedHashMap<String, String>()
            val shown = LinkedHashMap<String, Int>()
            for (e in options.wave) e.count?.let { shown[e.id] = numbers[e.id]?.takeIf { n -> n in it.least..it.most } ?: it.begin }
            for ((id, value) in flags) {
                val entry = options.entry(id)
                if (entry?.picks != null) {
                    entry.picked(value)?.let { marks[id] = it.map { c -> c.value } } ?: unlisted.put(id, value) // as below: a value that this row does not have marks nothing
                    continue
                }
                val values = if (entry == null) null else if (entry.set || entry.count != null) value.split(entry.join) else listOf(value)
                val count = entry?.count
                val number = count?.of(values!!.first()) // a row with a number has it first, or the list cannot show the rule
                val known = listOfNotNull(values?.first().takeIf { number != null }) + entry?.choices?.map { it.value }.orEmpty()
                // a value that the list does not have, or one that comes twice: the panel cannot show this rule as it is, so it marks nothing of it. The order of a set is that of the list
                if (values == null || values.any { it !in known } || values.toSet().size != values.size || (count != null && number == null)) unlisted[id] = value else {
                    marks[id] = known.filter { it in values }
                    if (number != null) shown[id] = number
                }
            }
            return Draft(options, marks, unlisted, shown)
        }
    }
}
