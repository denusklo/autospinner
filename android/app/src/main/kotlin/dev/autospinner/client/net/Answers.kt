package dev.autospinner.client.net

/** What the phone says about itself at a capture. */
data class Device(val awake: Boolean, val gameForeground: Boolean, val display: String)

/** How a picture was made: the word for the service (bridge/PROTOCOL.md, "Formats"). It takes only [RECORDER] for a plan and a confirm. */
enum class Format(val label: String) {
    /** 540x1170 RGB, made smaller by the recorder of the phone: `screenrecord --size 540x1170 --output-format=raw-frames`. */
    RECORDER("recorder"),

    /** A raw `screencap` file in the size of the screen. */
    SCREENCAP("screencap"),

    /** 540x1170 RGB, the average of 2x2 pixels. It has the size of [RECORDER], and nobody can see the difference in the bytes. */
    REDUCED("reduced"),
    PNG("png"),
}

/**
 * One picture. [takenMs] is the time stamp of the PICTURE (the start of its capture) on the steady clock of the phone, not the time when somebody read it.
 * [device] was read for this capture. [format] comes from the program that made the picture, never from a guess by its size; null: not known, and [Bridge] does not send the picture.
 */
class Frame(val bytes: ByteArray, val takenMs: Long, val device: Device, val format: Format?)

/** A cell of the board: column 0 to 5, row 0 to 4. The centre is in screen pixels. */
data class Cell(val column: Int, val row: Int) {
    val x get() = X0 + SIZE * column
    val y get() = Y0 + SIZE * row

    companion object {
        const val X0 = 90
        const val Y0 = 1330
        const val SIZE = 180
        private val FORM = Regex("([0-5]),([0-4])")

        fun of(text: String): Cell = FORM.matchEntire(text)?.destructured?.let { (c, r) -> Cell(c.toInt(), r.toInt()) } ?: throw Broken("`$text` is no cell")
    }
}

/** One event: [kind] is 'd', 'm' or 'u'; [ms] after the DOWN. An UP has no place ([x] and [y] are -1). */
data class TouchEvent(val ms: Int, val kind: Char, val x: Int = -1, val y: Int = -1)

/**
 * auto-wave: what the service says about the next turn. `null` in preview. After a stop: [code] names the reason (`phone_texts.STOPS` and the refusal codes of bridge/core.py), and [phone] is its short text
 * for the bar. [reason] is a free text for the log: nothing in the app decides from it.
 */
data class Auto(val mayContinue: Boolean, val reason: String?, val code: String? = null, val phone: String? = null)

/**
 * The service wants another capture of the same screen (bridge/PROTOCOL.md, "Another capture"): [code] says what it saw, [phone] is the short text for the bar, [afterMs] the wait before the capture.
 * [number] of [of]: which try this was and how many there are; both null for a board that still moves (`result` only: the service decides after 30 s).
 */
data class Again(val code: String, val phone: String?, val afterMs: Int, val number: Int?, val of: Int?)

/** [rules]: the line of the rules of wave 1, from a service that has the list of options ([Bridge.options]); null from another one. */
class Started(val session: String, val wave: Int, val captureAgeMs: Int, val rules: Rules? = null)

/** [flags]: the rules of the wave, as the service has them after the step. [rules]: their line, as in [Started]. */
class Stepped(val wave: Int, val mode: String, val flags: Map<String, String>, val auto: Auto?, val rules: Rules? = null)

/**
 * What the service does not know about the enemy of this wave: a person must read its text. [label]: how the PC reads the skill icon (`unknown`: it cannot name it); null: the arena, where the service first
 * wants to hear that the user read the text. [rule]: the solver options that this icon asks for, as the service offers them.
 * [asks]: which question of the service is open, by its code (`refused.icon.code`: `icon_uncovered`, `icon_stops`, `icon_unnamed`). [stop]: the PC always stops for this kind of icon (`refused.icon.stop`). Null: the answer does
 * not say it (the warning of a plan, an older service).
 */
class Enemy(val label: String?, val rule: Map<String, String> = emptyMap(), val asks: String? = null, val stop: Boolean? = null)

/** The service wants [frames] captures of the same board, [gapMs] apart (GO and END marks; in auto-wave also an enemy HP bar that something hides: then [phone] is the short text for the bar). */
class Need(val frames: Int, val gapMs: Int, val phone: String? = null)

/**
 * A plan. [frame] is the ID of its planning frame. [events] was checked: it plays exactly [path] and does not leave the board.
 * [firstLiveKind]: the plan rests on a kind of board that no live wave has proven (`first_live_kind`: the names of bridge/first_live.py, joined with `+`). The user must see it before Go, and auto
 * never plays such a plan. [rules]: the line of the rules that this plan was made with, as in [Started].
 * [reading]: how the PC reads the board of this plan, with the runes of the owner that it counts (work order 162); from a service with the feature `board` only. Null: it does not say it, and the
 * plan has no rune of the owner.
 * [clears]: what the path clears, by batch and rune type (work order 172). Null: the PC does not say it, and there is no line at the top of the screen.
 * The switch "no Go" (work order 172). [infos]: the lines of [warnings] that only inform: each other line needs the eye of the user. Null: the PC does not say it. [unread]: what an earlier plan said about the last
 * move, when its answer was lost or cut before anybody could read it.
 */
class Plan(
    val id: String, val wave: Int, val frame: String, val path: List<Cell>, val events: List<TouchEvent>, val firstCombos: Int, val combos: Int,
    val warnings: List<String>, val enemyHp: String?, val enemyIcon: String?, val auto: Auto?, val firstLiveKind: String? = null, val rules: Rules? = null,
    val reading: Reading? = null, val clears: Clears? = null, val infos: List<String>? = null, val unread: List<String> = emptyList(),
) {
    /** The runes of the owner in this plan, as the service counted them. The screen draws these, and never what the owner tapped. */
    val runes: List<SetCell> get() = reading?.cells.orEmpty()

    /** Preview: the service made the path, and it says that the rules of this wave do not cover the icon of the enemy. */
    val enemy: Enemy? = warnings.firstNotNullOfOrNull(Answers::icon)

    /** The plan in a few words for the status line. */
    val brief: String get() = "$combos combos, first $firstCombos"

    /**
     * The chances of this path against the runes that fall in, as the PC says them in [warnings] (bridge/PROTOCOL.md): `火 stays 93%` for what never clears, `<= 4 holds 97%` for a number of combos. The bar keeps them
     * whole, directly behind the combos (work order 179).
     */
    val chances: List<String> = warnings.filter(CHANCE::matches)

    /**
     * What stands beside the plan before Go when no live wave has proven its kind of board, in the words of the service ("first live use (NAME)"). It goes in front: the end of a long line can be cut.
     * With runes of the owner the bar begins with them ("Your runes: ..."), so their own kind ([OWNER]) is not named a second time, and another
     * kind has shorter words.
     */
    val caution: String? get() = firstLiveKind?.let { kinds ->
        val named = if (runes.isEmpty()) kinds else kinds.split('+').filter { it != OWNER }.joinToString("+")
        if (named.isEmpty()) "Look at the path before Go" else "First live use ($named): look at the path" + if (runes.isEmpty()) " before Go" else ""
    }

    private companion object {
        const val OWNER = "owner_cells" // `first_live.HELD` of the service: the board has runes that the owner set
        val CHANCE = Regex("(?:[\\u2E80-\\uFFFF]{1,6} stays?|<= \\d{1,2} holds) \\d{1,3}%") // `_rune_lines` in bridge/core.py
    }
}

/** `go: true`. The caller compares it with its own plan. */
class Go(val plan: String, val path: List<Cell>, val events: List<TouchEvent>, val touchWithinMs: Int)

/** The judgement after a move. [againMs]: not judged yet, send another frame after this time; [again] then says why the service waits. [rules]: the line of the rules after this move, as in [Started]. */
class Judged(
    val settled: Boolean, val againMs: Int?, val wave: String, val subWave: String, val why: List<String>, val frame: String?, val auto: Auto?,
    val battleOver: Boolean, val readDefender: Boolean, val again: Again? = null, val rules: Rules? = null,
) {
    val same get() = settled && wave == "same" && subWave == "same"
}

/** The answers of bridge/PROTOCOL.md, field by field. Everything that is not as written there is [Broken]. */
internal object Answers {
    private const val LONGEST_MS = 5_000 // the move time of the game: no list can be longer
    private val STATES = setOf("same", "changed", "unknown")
    private val SUB_STATES = setOf("same", "ended", "unknown")
    private val ICON = Regex("the enemy icon reads `([^`]{1,80})`(?: \\(its rule: ([^()]*)\\))? and the flags of this wave do not cover it")
    private val OPTION = Regex("(--[a-z-]+)=([^=]+)")
    private val CODE = Regex("[a-z][a-z0-9_]{0,59}")
    private val KINDS = Regex("[a-z][a-z_]{0,39}(\\+[a-z][a-z_]{0,39}){0,7}")
    private const val MAX_PHONE = 120 // the service promises 90 characters; the status line has two lines
    private const val MAX_LINE = 72 // DESIGN-OPTIONS, section 4.4: the line of the rules has 40 letters at most. Only 2消, 轉化 and the shield rule together make it longer, 65 signs at most (work orders 171 and 173: none of them is hidden behind `+N`)

    /**
     * What is no visible sign of a short text: white space, each separator (also the line and the paragraph separator, the blank that does not break), control characters, format characters (zero
     * width, the marks that turn the direction of a text), and what is no character at all (half of a pair, not assigned, private use). A row of them is ONE blank (review 137, L4).
     */
    private val BLANKS = Regex("[\\s\\p{Z}\\p{C}]+")

    /**
     * [listed] in each reader: the service has the list of options, so this answer must say which rules count (work order 153). From another service the field is not read at all.
     * [enemyRead]: the switch Enemy read as the app sent it. The service says `enemy_read: false` back for OFF, and nothing for ON: the bar must never name a mode that the service does not have.
     */
    fun started(a: Fields, listed: Boolean = false, enemyRead: Boolean = true): Started {
        if (a.text("mode") != "preview") throw Broken("the session is not in preview")
        if ((a.flagOrNull("enemy_read") ?: true) != enemyRead) throw Broken("Enemy read is ${if (enemyRead) "ON" else "OFF"} in the app and not on the PC")
        return Started(id(a, "session"), a.int("wave"), positive(a.fields("limits"), "capture_age_ms"), must(a, listed))
    }

    fun stepped(a: Fields, listed: Boolean = false) = Stepped(a.int("wave"), a.text("mode"), a.fields("flags").all(), auto(a), must(a, listed))

    /** The answer of `session/rules`. The call exists only at a service with the list, so its line of the rules is never left out. */
    fun ruled(a: Fields) = Ruled(a.int("wave"), a.text("mode"), a.fields("flags").all(), must(a, true)!!, auto(a))

    /**
     * Which rules count, in the words of the service: the object `rules_now` (`line` and `open`; DESIGN-OPTIONS, section 4.4), or null: the answer does not say it.
     * The name (PROTOCOL-NOTES-154, point 1): `rules_now` is in each answer that says it. The service puts the same object under `rules` too, but not in a plan answer, where `rules` is
     * the long list of the solver options. So the app reads `rules_now` and nothing else, and an object `rules` beside it that says another thing is no answer.
     * [Rules.line] is one line of visible signs, as [phone]; a longer one than the service promises is cut with a mark. So is [Rules.ends].
     */
    fun rules(a: Fields): Rules? {
        fun line(text: String) = word(text, MAX_LINE).ifEmpty { throw Broken("the line of the rules is empty") }
        fun read(r: Fields) = Rules(line(r.text("line")), r.flag("open"), r.fieldsOrNull("flags")?.all(), r.fieldsOrNull("stays")?.all().orEmpty(), r.textOrNull("ends")?.let(::line))
        val now = a.fieldsOrNull("rules_now")?.let(::read)
        val twin = if (a.has("rules")) try { a.fields("rules") } catch (_: Broken) { null } else null // no object: the long list of a plan answer
        if (now != null && twin != null && read(twin) != now) throw Broken("`rules` and `rules_now` say two things")
        return now
    }

    /** The field `reading` of an answer of `plan` ([Reading]); null: the PC could not read the board of this picture. */
    fun reading(a: Fields): Reading? = a.fieldsOrNull("reading")?.let(Reading::of)

    /** One line of visible signs, as [phone]. A text that is longer than [most] is cut with a mark. */
    fun word(text: String, most: Int) = text.replace(BLANKS, " ").trim().let { if (it.length <= most) it else it.take(most - 1).dropLastWhile(Char::isHighSurrogate) + "\u2026" }

    private fun must(a: Fields, listed: Boolean): Rules? = if (!listed) null else rules(a) ?: throw Broken("the answer does not say which rules count")

    /** The question of the service about the enemy, in the refusal [r] with its whole [text]. */
    fun enemy(r: Fields, text: String): Enemy? = when (r.text("code")) {
        "read_defender" -> Enemy(null)
        "enemy_rule" -> icon(text)?.let { said(it, r) }
        else -> null
    }

    /** [e] with what the object `icon` of the refusal [r] says about it. An object of another form says nothing: the bar then has the words of the refusal, and that is no fault of the answer. */
    private fun said(e: Enemy, r: Fields): Enemy = try {
        r.fieldsOrNull("icon")?.let { Enemy(e.label, e.rule, it.textOrNull("code"), it.flagOrNull("stop")) } ?: e
    } catch (_: Broken) {
        e
    }

    /**
     * The words of `_icon` in bridge/core.py: the refusal `enemy_rule` and the warning of a preview plan begin with them. The label and the rule come from here, also from a service without the object `icon`.
     * Null: other words. Then the app offers no answer, and the wave stays closed for auto.
     */
    fun icon(text: String): Enemy? {
        val (label, rule) = ICON.matchAt(text, 0)?.destructured ?: return null
        val options = rule.split(' ').filter(String::isNotEmpty).map { OPTION.matchEntire(it)?.destructured ?: return null }
        val flags = options.associate { (name, value) -> name to value }
        return if (flags.size == options.size) Enemy(label, flags) else null
    }

    /**
     * The short text of the service for the bar (`refused.phone`, `auto.phone`, `again.phone`, `need.phone`): one line, at most [MAX_PHONE] characters. Null: the answer has none (an older service),
     * or one that shows nothing ([BLANKS] only), and the app shows its own text for the code.
     */
    fun phone(a: Fields): String? = a.textOrNull("phone")?.replace(BLANKS, " ")?.trim()?.takeIf { it.isNotEmpty() }?.let { if (it.length <= MAX_PHONE) it else it.take(MAX_PHONE - 1).dropLastWhile(Char::isHighSurrogate) + "…" } // the cut never leaves half of a pair

    /** `again` of an answer: beside `refused` (a confirm in auto-wave) or beside `again_ms` (a result). Null: the service does not ask for another capture. */
    fun again(a: Fields): Again? = a.fieldsOrNull("again")?.let {
        val again = Again(code(it), phone(it), it.int("after_ms"), it.intOrNull("try"), it.intOrNull("of"))
        if (again.afterMs !in 0..5_000) throw Broken("`again.after_ms` is out of range")
        if ((again.number == null) != (again.of == null) || (again.number != null && (again.number < 1 || again.of!! < 1))) throw Broken("`again.try` and `again.of` are not a number of tries")
        again
    }

    private fun code(a: Fields) = a.text("code").also { if (!CODE.matches(it)) throw Broken("`code` is no code") }

    fun need(a: Fields): Need? = a.fieldsOrNull("need")?.let {
        val need = Need(it.int("frames"), it.int("gap_ms"), phone(it))
        if (need.frames !in 2..5 || need.gapMs !in 0..2_000) throw Broken("`need` is out of range")
        need
    }

    /**
     * [boards]: the service has the feature `board`. Then the plan says how the PC reads its board, and that reading must be of the picture of this plan. From another service the field is not read at all.
     * A plan without the field is a plan all the same (review 162, M1): the service leaves it out on purpose when only its reader for the pane has a fault. The key Board is grey then. For a request
     * with the runes of the owner such an answer is no path, because nothing in it says that they count (`Turns.checked`).
     */
    fun plan(a: Fields, named: String?, listed: Boolean = false, boards: Boolean = false): Plan {
        val path = path(a)
        if (a.int("moves") != path.size - 1) throw Broken("`moves` is not the length of the path")
        val frame = a.textsOrNull("frame_ids")?.firstOrNull() ?: named ?: throw Broken("the planning frame has no ID")
        val reading = if (boards) reading(a) else null
        if (reading != null && reading.frame != frame) throw Broken("the reading is of another picture than the plan")
        val first = a.fields("first_batch").int("combos")
        val unread = if (a.has("unread")) known(a, "unread") else emptyList()
        return Plan(
            id(a, "plan"), a.int("wave"), frame, path, events(a, path),
            first, a.int("combos"), a.textsOrNull("warnings").orEmpty(), a.textOrNull("enemy_hp"), a.textOrNull("enemy_icon"), auto(a),
            a.textOrNull("first_live_kind")?.also { if (!KINDS.matches(it)) throw Broken("`first_live_kind` is no name of a kind") }, must(a, listed), reading, Clears.of(a, first, a.int("combos")), known(a, "infos").takeIf { unread != null }, unread.orEmpty(),
        )
    }

    /** `infos` or `unread` of a plan. Null: it is not there, or it has another form than the one of the protocol. That is no fault of the plan: with the switch "no Go" such a path waits for Go. */
    private fun known(a: Fields, name: String): List<String>? = try {
        a.textsOrNull(name)
    } catch (_: Broken) {
        null
    }

    fun go(a: Fields): Go {
        if (!a.flag("go")) throw Broken("no GO and no refusal")
        val path = path(a)
        return Go(id(a, "plan"), path, events(a, path), positive(a, "touch_within_ms"))
    }

    /**
     * The line of the rules must be in the judgement of a move that was played ([played]) from a service with the list. A judgement that is not ready (`again_ms`) can leave it out: the
     * service has not judged the move yet. The answer to `not_sent` can leave it out too: nothing was played, so nothing about the enemy changed. Where it is there, it is read.
     */
    fun judged(a: Fields, listed: Boolean = false, played: Boolean = true): Judged {
        val wave = a.text("wave")
        val sub = a.text("sub_wave")
        if (wave !in STATES || sub !in SUB_STATES) throw Broken("`wave` or `sub_wave` has another value")
        val settled = a.flag("settled")
        val wait = if (settled) null else a.intOrNull("again_ms")
        if (wait != null && wait !in 0..5_000) throw Broken("`again_ms` is out of range")
        return Judged(
            settled, wait, wave, sub, a.textsOrNull("why").orEmpty(), a.textsOrNull("frame_ids")?.lastOrNull(), auto(a),
            a.flagOrNull("battle_over") ?: false, a.flagOrNull("read_defender") ?: false, if (wait == null) null else again(a),
            if (!listed) null else if (wait == null && played) must(a, true) else rules(a),
        )
    }

    private fun id(a: Fields, name: String) = a.text(name).ifBlank { throw Broken("`$name` is empty") }

    private fun positive(a: Fields, name: String) = a.int(name).also { if (it <= 0) throw Broken("`$name` is not positive") }

    private fun auto(a: Fields): Auto? = a.fieldsOrNull("auto")?.let { Auto(it.flag("may_continue"), it.textOrNull("reason"), it.textOrNull("code")?.takeIf(CODE::matches), phone(it)) }

    private fun path(a: Fields): List<Cell> {
        val path = a.texts("path").map(Cell::of)
        val steps = path.zipWithNext { p, q -> Math.abs(p.column - q.column) + Math.abs(p.row - q.row) }
        if (path.size < 2 || steps.any { it != 1 }) throw Broken("`path` is no route over neighbours")
        return path
    }

    /** One DOWN first, one UP last, the time never goes back, every point between two cell centres of the board, and the centres in their order are the path that the user sees. */
    private fun events(a: Fields, path: List<Cell>): List<TouchEvent> {
        val touch = a.fields("touch")
        val events = touch.list("events").map { event(it) }
        val centres = ArrayList<Cell>()
        for (e in events.dropLast(1)) {
            if (e.x !in Cell(0, 0).x..Cell(5, 0).x || e.y !in Cell(0, 0).y..Cell(0, 4).y) throw Broken("a point of the touch is not on the board")
            val x = e.x - Cell.X0
            val y = e.y - Cell.Y0
            if (x % Cell.SIZE != 0 && y % Cell.SIZE != 0) throw Broken("a point of the touch is on no line between two cells")
            if (x % Cell.SIZE == 0 && y % Cell.SIZE == 0) Cell(x / Cell.SIZE, y / Cell.SIZE).let { if (centres.lastOrNull() != it) centres += it }
        }
        val good = events.size >= 3 && events.first().kind == 'd' && events.first().ms == 0 && events.last().kind == 'u' &&
            events.subList(1, events.size - 1).all { it.kind == 'm' } && events.zipWithNext().all { (p, q) -> p.ms <= q.ms }
        if (!good) throw Broken("the touch is not one DOWN, the moves and one UP")
        if (events.last().ms != touch.int("ms") || events.last().ms > LONGEST_MS) throw Broken("the time of the touch is wrong")
        if (centres != path) throw Broken("the touch does not play the path")
        return events
    }

    private fun event(value: Any?): TouchEvent {
        val e = value as? List<*> ?: throw Broken("an event is no list")
        fun number(i: Int) = (e[i] as? Long)?.takeIf { it in 0..10_000 }?.toInt() ?: throw Broken("an event has a wrong number")
        return when {
            e.size == 4 && (e[1] == "d" || e[1] == "m") -> TouchEvent(number(0), (e[1] as String)[0], number(2), number(3))
            e.size in 2..4 && e[1] == "u" && e.drop(2).all { it == null } -> TouchEvent(number(0), 'u')
            else -> throw Broken("an event has another form")
        }
    }
}
