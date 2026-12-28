package dev.autospinner.client.ui

import dev.autospinner.client.net.Cell
import dev.autospinner.client.net.Clears
import dev.autospinner.client.net.Draft
import dev.autospinner.client.net.Plan
import dev.autospinner.client.net.SetCell
import dev.autospinner.client.net.WaveStep
import dev.autospinner.client.session.Clock
import dev.autospinner.client.session.IconWay
import dev.autospinner.client.session.NO_ANSWER
import dev.autospinner.client.session.NO_LIST
import dev.autospinner.client.session.Phase
import dev.autospinner.client.session.STRATEGY
import dev.autospinner.client.session.Tap
import dev.autospinner.client.session.View
import dev.autospinner.client.session.WhyGo
import dev.autospinner.client.session.word

/** LOOK: the user must look at the game before the next tap. MOVING: hands off. */
enum class Tone { NORMAL, LOOK, MOVING }

/**
 * One key of the bar. [tap] null: the key is grey and does nothing. [restMs]: how long it takes no tap after it came alive (`KeyRest`).
 * [live]: this key can move runes in this overlay, because NO TOUCH is off: `BarView` draws the word [LIVE] below its label (issue #109).
 * [grey]: while it was grey, with the same label, it was this key already, so it keeps its time when it comes alive (`KeyRest`). For the panel of the rules, whose labels say the value and its mark ([Panel.rests]).
 */
class Key(val label: String, val tap: Tap?, val restMs: Long = KeyRest.DEAD_MS, val live: Boolean = false, val grey: Boolean = false) {
    companion object {
        const val LIVE = "LIVE"
    }
}

/**
 * What the control bar shows: one status line and eight key places in a row (work order 153): the six [keys], then [rules], then [enemy] or [board].
 * [rules]: the key Strategy (work order 157; "Rules" before it), in the seventh place; null: the service of this session has no list of options, and the place is empty.
 * [enemy]: the key "Enemy read", in the eighth place, only while the app has an answer to give.
 * [board]: the key Board (work order 162), in the eighth place while "Enemy read" is not there; null: the service of this session takes no runes of the owner, and the place is empty then.
 * [fold]: the key at the end of the status line that folds the bar to its handle (work order 150); null: this bar has no such key (the test screen).
 * [folded]: the bar is NOT on the screen. Only its handle is, and nothing of the app is above the board ([Handle], `Panes`).
 * [panel]: the panel of the rules, above the team and the board; null in each phase but RULES. [pad]: the pane "Board" at the same place; null in each phase but BOARD.
 * [result]: what the path clears, for the line at the top of the screen (work order 172, [ResultLine]); null: there is no such line. It is no part of the bar: it has a window of its own.
 */
class Bar(
    val status: String, val tone: Tone, val keys: List<Key>, val enemy: Key? = null, val fold: Key? = null, val folded: Boolean = false,
    val rules: Key? = null, val panel: Panel? = null, val board: Key? = null, val pad: Pad? = null, val result: Clears? = null,
) {
    /**
     * The eight places of the row of keys, in their order: the six [keys], Strategy, Enemy read (or Board). A place without a key is a dead key without a label, so each key keeps its place and its
     * number for the half second (`KeyRest`). Empty for a bar without keys (the test screen).
     */
    val places: List<Key> get() = if (keys.isEmpty()) emptyList() else keys + listOf(rules ?: NONE, enemy ?: board ?: NONE)

    private companion object {
        val NONE = Key("", null)
    }
}

/** One value of the panel. [tap] null: grey, it cannot go with a marked value. [on]: it has a mark. */
class PanelKey(val label: String, val tap: Tap?, val on: Boolean)

/** One line of keys of a row. [part]: the word in front of it ("at least", "exactly"), or null. [groups]: the numbers of the keys with which another group begins (a row of the kind `picks`): there is a gap in front of them. */
class PanelLine(val part: String?, val keys: List<PanelKey>, val groups: List<Int> = emptyList())

/** One rule: its title and its lines of keys. */
class PanelRow(val title: String, val lines: List<PanelLine>)

/**
 * The panel of the rules as the overlay draws it (work order 153): one row for each entry of the list of the service, in its order, with the texts of the service. [head]: whose rules
 * these are and which rules count now (the line of the service). [note]: what the user must know before Use, or null.
 * [noGo]: the switch at the right end of the head (work order 172). It is no rule: the one tap changes it at once.
 * [marks]: each marked row in the words of the list ("Shape alone, 1st batch: T, 2, \u6C34"). [short]: the [head] without the words about the search. The two make the text of the head ([headline]).
 */
class Panel(val head: String, val note: String?, val rows: List<PanelRow>, val noGo: Boolean = false, val marks: List<String> = emptyList(), private val short: String = head) {
    /** Each key in the order of the panel: the place of a key in this list is its number for the half second (`KeyRest`). */
    val keys: List<PanelKey> = rows.flatMap { row -> row.lines.flatMap { it.keys } }

    /** What a tap on the key with this number does, by the numbers of [rests]: the switch "no Go" has the last one. Null: nothing. */
    fun tap(number: Int): Tap? = if (number == keys.size) Tap.NoGo else keys.getOrNull(number)?.tap

    /**
     * The text of the head (work order 178): [head], and below it EVERY mark, also one in a row that he cannot see at this moment. [fits]: the view has the room for this text. When it has none for all of it, first the words
     * about the search give way (a mark stands in their place), then the last marks: `+2` says how many are not named. A mark is never cut in the middle, and never one is left out in silence.
     */
    fun headline(fits: (String) -> Boolean): String {
        fun text(front: String, named: Int) =
            "$front\n${Presenter.MARKED} " + if (marks.isEmpty()) "nothing" else (marks.take(named) + listOfNotNull("+${marks.size - named}".takeIf { named < marks.size })).joinToString(" \u00B7 ")
        val all = listOf(text(head, marks.size)) + (marks.size downTo 0).map { text(short, it) }
        return all.firstOrNull(fits) ?: all.last()
    }

    /**
     * [keys] for the half second: the name of a key says if it has a mark, so a value waits its half second after each tap that changed its mark, and each other value takes the next tap at once. The second
     * tap of a double tap would take away the mark that the first one made (issue #134; review 153, L5). The switch "no Go" is the last one, in the same way, so no other key changes its number.
     * A key that was only grey is no new key ([Key.grey]): the numbers come alive with the shape, and "T, 2" as two quick taps must give T, 2 (review 178, L4).
     */
    val rests: List<Key> get() = keys.map { Key("${it.label} ${it.on}", it.tap, grey = true) } + Key("${Presenter.NO_GO} $noGo", Tap.NoGo)
}

/** What is above the board: the route that waits for Go, the cells that a refusal names, and the runes of the owner that the plan of this route counts (never those that he only tapped). */
class Drawing(val route: List<Cell>, val red: List<Cell>, val runes: List<SetCell> = emptyList())

/** From the [View] of the state machine to the overlay, without an Android class. */
class Presenter(private val clock: Clock) {
    private var began: Long? = null
    private var planMs: Long? = null

    /**
     * Called for each view in its order: it also measures the plan time, from the first picture to the plan. [doubt]: one word that says why the last touch is not sure ([Moves.doubt]).
     * The bar of MOVING is not on the screen: both windows are away while the finger moves.
     */
    fun bar(view: View, form: Form, doubt: String? = null): Bar {
        when (view.phase) {
            Phase.PLANNING -> began = began ?: clock.now() // a second view of the same plan (the service looks at more pictures) does not start the time again
            Phase.READY, Phase.CHECKING -> began?.let { planMs = clock.now() - it }.also { began = null }
            else -> began = null
        }
        // Brown also while the rules of the wave are to check or not known: the user looks at them before the next tap (DESIGN-OPTIONS, section 3.4). Not in the panel for the next wave: it has none yet.
        val tone = if (view.phase == Phase.MOVING) Tone.MOVING else if (view.look || (view.listed && !view.ahead && (view.unknown || toCheck(view)))) Tone.LOOK else Tone.NORMAL
        // The key Fold is alive only when the state machine takes its tap: while the app rests without a path and without a question, and as a Stop between a tap on Plan and its move without Go (work order
        // 172). Folded, no key of the bar is alive ([View.takes]).
        val fold = Key(FOLD, Tap.Fold.takeIf { view.phase != Phase.MOVING && view.takes(it.button) })
        // The key Strategy exists only with a list of the service, and it is alive only when the state machine takes its tap: in each phase of a session at rest (work order 157).
        val rules = if (view.listed) Key(STRATEGY, Tap.Rules.takeIf { view.phase != Phase.MOVING && view.takes(it.button) }) else null
        return Bar(status(view, doubt, form), tone, keys(view, form), enemy = enemy(view), fold = fold, folded = view.folded, rules = rules, panel = panel(view, form), board = Runes.key(view), pad = Runes.pad(view), result = view.clears)
    }

    /** The eighth place has this key while the app can answer, else the key Board (`Runes.key`) or nothing. In the question about the enemy it is gone again: a second tap there answers nothing. */
    private fun enemy(v: View): Key? = if (v.read != null && v.takes(Tap.Enemy.button)) Key("Enemy read", Tap.Enemy) else null

    /**
     * The panel, in RULES only: each entry of the list in its order, each choice with the label of the service. No name of an option is in this code. A value that cannot go with a
     * marked one has no tap. The head names the rules that COUNT (the line of the service); the marks are only marks until Use. A panel for the next wave says so: that wave starts with none, or with the
     * rules that stay, and only these have a mark (work order 171).
     */
    private fun panel(v: View, form: Form): Panel? {
        val draft = v.panel?.takeIf { v.phase == Phase.RULES && !v.folded } ?: return null
        val rows = draft.options.wave.map { entry ->
            entry.count?.let { PanelRow(entry.title, listOf(NumberRow.line(entry, it, draft))) } ?:
            PanelRow(entry.title, entry.lines.map { line ->
                PanelLine(line.first().part, line.map { c -> PanelKey(c.label, Tap.Mark(entry.id, c.value).takeIf { draft.takes(entry.id, c.value) }, draft.marked(entry.id, c.value)) }, line.indices.drop(1).filter { line[it].pick != line[it - 1].pick })
            })
        }
        val counts = v.rules?.let { (if (toCheck(v)) "$CHECK " else "") + it.line } ?: "?"
        val whose = if (v.ahead) "$STRATEGY for the next wave (${v.wave + 1}): " + (if (v.rules?.stays.isNullOrEmpty()) "it starts with none" else "what stays is marked") else "$STRATEGY of wave ${v.wave} | counts now: $counts"
        val head = "$whose | search: ${if (form.fast) "Fast" else "Full"}" + if (form.team.isEmpty()) "" else ", team ${form.team}"
        val short = "$whose | \u2026"
        val note = draft.conflict?.let { it.phone ?: APART } ?: draft.unlisted.size.takeIf { it > 0 }?.let { "$it of the rules that count ${if (it == 1) "is" else "are"} not in this list: Use takes ${if (it == 1) "it" else "them"} away." } ?: v.news.takeIf { v.ahead }
        return Panel(head, note, rows, v.go.on, draft.words(), short)
    }

    /**
     * The status line: the wave, then the rules of the wave as the LAST answer of the service said them ([View.rules]; never a mark of the panel), then the text of the view.
     * Without a list of the service the line is the one of before work order 153. The whole line has [STATUS_MOST] letters at most ([letters]): a longer one first loses words in front of its text that
     * say nothing new ([fronted]), then the end of its text, with a mark, and never its front, the word about the touch or the plan time.
     * A chance of the path ([Plan.chances]) is never cut (work order 179: he must always see it). The names of the kinds of a first live use go for it, then ": tap Strategy" behind "Check it" ([fitted]). With the longest
     * lines of the rules in front the end of that line gives way, with a mark, and never the word that a rule is to check.
     * The switches that change what a tap does stand in front of each line: NO TOUCH, [NO_ER] while Enemy read is OFF (work order 159), and [NO_GO] while the switch of the panel Strategy is ON (work order 172).
     */
    private fun status(v: View, doubt: String?, form: Form): String {
        val no = (if (form.noTouch) "NO TOUCH | " else "") + (if (form.enemyRead) "" else "$NO_ER | ") + if (v.go.on) "$NO_GO | " else ""
        if (v.phase == Phase.MOVING) return no + "MOVING: hands off"
        // The short text that the answer of the service had (`refused.phone`, `auto.phone`, `again.phone`). The table of the app is only for a code that came without one (an older service).
        val short = (NAMED[v.code]?.takeIf { v.listed && v.said?.startsWith(OTHER_BATTLE) != true } ?: v.said ?: Words.of(v.code))?.let { atRest(it, v.phase) }?.let { if (v.listed) it.replace(OLD_NAME, "ap $STRATEGY") else it }
        var text = when {
            v.phase == Phase.STARTING -> "Starting. Allow root when the phone asks"
            short != null && v.phase == Phase.READY -> listOfNotNull(v.plan!!.caution?.plus("."), v.go.why?.text?.plus("."), short, (listOf(v.plan.brief) + v.plan.chances).joinToString(". ")).joinToString(" ")
            // The ONE code with a text of the app in the place of the text of the answer. The short text of `enemy_rule` says "has a rule" also when the PC only cannot name the icon. Then the answer
            // of the app is "No rule", and the bar must not say the opposite.
            v.code == "enemy_rule" && v.read?.iconRead != null -> "$UNNAMED $THEN_TAP"
            // Issue #187: only by the word of the service about this icon. In front of [MARK_IN] its longer words have no room
            v.code == "enemy_rule" && v.icon == IconWay.STOP -> short.orEmpty()
            v.code == "enemy_rule" && v.icon == IconWay.MARK && v.read == null -> MARK_IN
            v.code in ENEMY -> if (v.read != null) "$short $THEN_TAP" else if (v.listed) short.orEmpty() else "$short $BY_HAND"
            short != null -> short
            v.code != null -> "${v.text} [${v.code}]"
            else -> v.text
        } + Runes.hint(v)
        // With the rules in front ("W2 · plain") the text of a rest does not name the wave a second time.
        var head = head(v)
        if (head != null) text = text.removePrefix("Wave ${v.wave}").let { if (it.isEmpty() || it.startsWith(". ")) it.removePrefix(". ") else text }
        val tail = (if (v.look && doubt != null) " (touch: $doubt)" else "") + planMs?.takeIf { v.phase == Phase.READY || v.phase == Phase.CHECKING }?.let { " | %d.%d s".format(it / 1000, it % 1000 / 100) }.orEmpty()
        fun front(text: String) = no + when {
            head != null -> "W${v.wave} \u00B7 $head" + if (text.isEmpty()) "" else " | "
            v.wave > 0 && v.phase != Phase.OFF && !text.startsWith("Wave ") -> "W${v.wave} | "
            else -> ""
        }
        // With NO TOUCH and another switch in front some lines of the test need a third line at this length: their capitals are wide. Two letters less for each of the others, only there
        val most = STATUS_MOST - (if (form.noTouch) 2 * listOf(!form.enemyRead, v.go.on).count { it } else 0) - letters(tail)
        val all = fronted(v, way(v, text)).let { if (v.go.on) it + it.last().replace(AT_THE_PATH, "") else it }
        // Issue #138: the one way on is never cut for the line of the rules in front of it. What stands behind it can go
        if (v.phase == Phase.IDLE && v.unanswered && head != null && letters(front(all.last())) + upTo(USE_FIRST, all.last()) > most) head = UNKNOWN
        text = all.firstOrNull { letters(front(it)) + letters(it) <= most } ?: all.last()
        text = fitted(v, text, most - letters(front(text)))
        val sure = v.plan?.takeIf { p -> v.phase == Phase.READY && p.chances.any { it in text } }
        if (sure != null) {
            val rules = head.orEmpty()
            val spare = maxOf(0, letters(rules) - letters(CHECK) - 2) // so much of the line of the rules can go
            // with the word that a rule is to check behind the chances, else without it: `strategy?` in front says it too, and so does this reason for Go
            val lack = listOf(true, false).filter { !it || v.go.why != WhyGo.STRATEGY }.map { least(sure, text, it) + (if (sure.runes.isEmpty()) 0 else RUNES) + letters(front(text)) - most }.firstOrNull { it <= spare }
            if (lack == null) text = sure.chances.fold(text) { said, chance -> said.replaceFirst(". $chance", "") } // half of a number is worse than none
            else if (lack > 0) head = cut(rules, letters(rules) - lack - 1).trimEnd() + "\u2026"
        }
        val front = front(text)
        val room = most - letters(front)
        text = Runes.first(v, text, room, v.plan?.let { least(it, text, true) } ?: 0) // the runes of the owner that this plan counts come first of all
        return front + (if (letters(text) <= room) text else cut(text, room - 1) + "\u2026") + tail
    }

    /**
     * [said] with the words that stand in front of it, the longest first; the bar takes the first one that fits, else the last one. The end of a text names the key to tap ("... then tap Auto."), and a line
     * that is too long loses its end (review 153, L6). So what the bar says in another way goes first: "Look at the game." (the bar is brown), then the second half of [UNREAD] (the next Auto asks).
     */
    private fun fronted(v: View, said: String): List<String> {
        val look = if (v.look && v.code != NO_LIST && !said.contains("look at the game", ignoreCase = true)) "Look at the game. " else ""
        return (if (v.dropped) listOf("$look$UNREAD ", "$UNREAD ", "$GONE ") else listOf(look, "")).map { (it + said).trim() }
    }

    /**
     * Work order 173: a path can rest on four kinds that nobody has played ("First live use (two_match_first+turned_runes+turned_number+turned_start): look at the path before Go"). The bar breaks no word, so such a long
     * one left a hole in its two lines, and the combos were lost behind them. More than [MOST_NAMES] letters of names: the first one, and how many more. When what he must do, the combos and the word about a rule for
     * one turn behind them ([ONE_TURN]; review 173P, L2) are still not whole in [room], no name: the line of the rules in front has the rules themselves. With NO TOUCH it is the same (L3).
     * With a chance of the path (work order 179) it must be whole too, and the word that a rule is to check directly behind it: for these two "Check it: tap Strategy" gets shorter, after the names.
     */
    private fun fitted(v: View, text: String, room: Int): String {
        val plan = v.plan?.takeIf { v.phase == Phase.READY } ?: return text
        val names = KINDS.find(text)?.groupValues?.get(1)
        if (names == null && plan.chances.isEmpty()) return text
        val kinds = names.orEmpty().split('+')
        val some = if (names == null || names.length <= MOST_NAMES || kinds.size == 1) text else text.replaceFirst("($names)", "(${kinds[0]} + ${kinds.size - 1} more)")
        fun caution(words: String) = KINDS.find(some)?.let { some.replaceRange(it.range, words) } ?: some
        fun short(said: String): String {
            val from = end(plan, said, turn = false, check = false)
            val to = end(plan, said, turn = false)
            return if (to > from) said.replaceRange(from, to, ". $CHECK_IT") else said // "Check it: tap Strategy", or "Check 2消 and 轉化" when another battle has begun
        }
        val steps = listOf(some, caution(SHORT_CAUTION), short(caution(SHORT_CAUTION)), short(caution(LAST_CAUTION))) // the last one: with "no Go" and "no ER" in front, runes of the owner, and the longest line
        fun whole(said: String, turn: Boolean): Boolean {
            val end = end(plan, said, turn)
            // what stands behind it is cut with a mark, and the line about his runes comes in front
            return letters(said.take(end)) + (if (said.length > end) 1 else 0) + (if (plan.runes.isEmpty()) 0 else RUNES) <= room
        }
        return steps.firstOrNull { whole(it, true) } ?: steps.takeIf { plan.chances.isNotEmpty() }?.firstOrNull { whole(it, false) } ?: steps.last()
    }

    /**
     * Where the words end that the bar keeps of the text [said] of a path: the combos, the chances behind them, the word that a rule is to check behind the chances ([check]); with [turn] the word about a rule for one turn
     * too. A text without the combos: the caution of a first live use, else all of it.
     */
    private fun end(plan: Plan, said: String, turn: Boolean, check: Boolean = true): Int {
        val combos = said.indexOf(plan.brief)
        if (combos < 0) return if (turn) KINDS.find(said)?.let { it.range.last + 1 } ?: said.length else said.length
        fun close(from: Int, vararg marks: Char) = said.indexOfAny(marks, from).let { if (it < 0) said.length else it }
        var end = combos + plan.brief.length
        for (chance in plan.chances) if (said.startsWith(". $chance", end)) end += 2 + chance.length
        if (check && plan.chances.isNotEmpty() && said.startsWith(". Check ", end)) end = close(end + 2, '.')
        val word = if (turn) said.indexOf(ONE_TURN, combos) else -1 // "轉化 (1 turn) is over", "Was the last move played? 2消 (1 turn) still counts"
        return if (word < 0) end else maxOf(end, close(word, '.', ':'))
    }

    /** The letters of [text] up to the end of [words] in it, with the mark of a cut behind them. All of it when it does not have them. */
    private fun upTo(words: String, text: String) = text.indexOf(words).let { if (it < 0) text.length else it + words.length }.let { letters(text.take(it)) + if (text.length > it) 1 else 0 }

    /** The letters of [text] up to that place, with the mark of a cut behind them. */
    private fun least(plan: Plan, text: String, check: Boolean) = end(plan, text, turn = false, check).let { letters(text.take(it)) + if (text.length > it) 1 else 0 }

    /**
     * The room of [text] in the status line, in letters: a Chinese sign is as wide as two (work order 169: the line of the rules has a sign for each rune type). The service counts the line of the rules in
     * the same way (`_room` in bridge/options.py). Before, the app counted a sign as one, and some lines needed a third line of the bar, which has two: their end was lost without a mark (review 162, L1).
     */
    private fun letters(text: String) = text.length + text.count(::sign)

    private fun sign(c: Char) = c > '\u2E80'

    /** The beginning of [text] with at most [most] letters. */
    private fun cut(text: String, most: Int): String {
        var used = 0
        return text.takeWhile { c -> used += if (sign(c)) 2 else 1; used <= most }.dropLastWhile(Char::isHighSurrogate)
    }

    /**
     * Work order 157: in the phases in which a key that the user looks for is dead, the bar says why and names the keys that lead on; and a wave begins with one line about its strategy ([View.news]).
     * - OVER: the battle is over, in each view of that phase. A later reason (the PC is busy) stands behind it.
     * - CHANGED (review 137, L5): the bar must say why in each view. The service names the FIRST reason of its stop only (a touch that is not sure stands before the wave), and a later text in this
     *   phase (the PC is busy, Stopped) says nothing about the wave. The text of the app for the change itself begins with these words already.
     * - The names of the keys only in a session with the list: there the key Strategy is alive in these phases. In UNSURE it is for the same enemy, as Plan. A text that names a tap already is not made longer.
     * - IDLE while a Use has no answer ([View.unanswered], issue #138): each text says the one way on, behind its own reason. In UNSURE the wave comes first: Plan, Auto and Strategy ask for it, and Yes opens the strategy.
     */
    private fun way(v: View, text: String): String {
        if (v.phase == Phase.OVER) return if (v.code == null || v.code == ENDED) "$OVER ${if (v.listed) NEW_BATTLE else ONLY_NEXT}" else join(OVER, text)
        var said = if (v.phase == Phase.CHANGED && v.code !in WAVE && !text.startsWith(CHANGED)) "$CHANGED $text".trim() else text
        if (!v.listed) return said
        if (v.phase == Phase.CHANGED) said = said.replace("tap Next wave", "tap $STRATEGY or Next wave")
        if (!said.contains("tap ", ignoreCase = true)) said = when (v.phase) {
            Phase.CHANGED -> join(said, NEW_WAVE)
            Phase.UNSURE -> join(said, if (v.unknown) WHICH_PLAN else WHICH)
            else -> said
        }
        if (v.phase == Phase.IDLE && v.unanswered && !said.contains("ap $STRATEGY")) said = join(said, if (v.code == null) NO_ANSWER else USE_FIRST) // with a code the text has its own reason: perhaps the PC did answer the last Use, and said no
        return if (v.phase == Phase.IDLE && v.news != null) join(said, v.news) else said
    }

    /** Two sentences in one line. */
    private fun join(a: String, b: String) = if (a.isEmpty()) b else if (b.isEmpty()) a else a + (if (a.last() in ".?!") " " else ". ") + b

    /**
     * The rules of the wave for the status line, in the words of the last answer of the service; null: the service has no list, there is no session, or no wave, the battle is over (none counts), or the
     * panel is for the next wave (the rules of this one are not its rules).
     */
    private fun head(v: View): String? = when {
        !v.listed || v.wave <= 0 || v.phase == Phase.OFF || v.phase == Phase.OVER || v.ahead -> null
        v.unknown -> UNKNOWN
        v.rules == null -> null
        toCheck(v) -> "$CHECK ${v.rules.line}"
        else -> v.rules.line
    }

    /** The rules of this wave are to check before a path or auto: the service says it ([dev.autospinner.client.net.Rules.open]), or a Use without an answer can still change them ([View.unanswered]). */
    private fun toCheck(v: View) = v.rules?.open == true || v.unanswered

    /**
     * Work order 150, point 4. Some short texts end with "Capturing again." (the table `PHONE` of the service, for a picture that was too old or could not be used). The app takes another picture
     * by itself only inside a busy phase of auto, and there the service sends another text ("... Looking again."). A view at rest waits for a tap, and nothing captures: the bar then says the
     * key in the place of these two words. In preview the path waits for another Go; at rest without a path Plan and Auto are alive. In the other phases of rest only the first sentence stays.
     */
    private fun atRest(text: String, phase: Phase): String {
        if (phase !in RESTS || !text.endsWith(CAPTURING)) return text
        val first = text.removeSuffix(CAPTURING).trimEnd()
        return when (phase) {
            Phase.READY -> "$first $GO_AGAIN"
            Phase.IDLE -> "$first $PLAN_AGAIN"
            else -> first
        }
    }

    /**
     * A key is alive only when the state machine takes its tap with this view ([View.takes]). While the finger moves, no key is. At rest (IDLE) Stop is alive only while the user has a "no rule" that
     * counts: one tap takes it away (review 137, M1).
     * NO TOUCH stays as the user left it, also on the next day. While it is off, the two keys that lead to a touch say so ([Key.live]): before, a live overlay was only one without the words NO TOUCH.
     * With the switch "no Go" on Plan is a third one (work order 172).
     */
    private fun keys(v: View, form: Form): List<Key> {
        val asking = v.phase == Phase.ASKING
        fun key(label: String, tap: Tap?, restMs: Long = KeyRest.DEAD_MS, live: Boolean = false) = Key(label, tap?.takeIf { v.phase != Phase.MOVING && v.takes(it.button) }, restMs, live)
        // The panel of the rules: Use and Clear in the places of Go and Re-plan, Back in the place of Stop, and each other place empty (the place of Auto is for Save, a later order).
        // No key of the panel is in the place of Plan, Auto, Next wave or Strategy: a second tap on the key that opened the panel does nothing. Use is dead while the list itself forbids
        // the marked set (two rules of the service that cannot go together), and Clear while there is no mark. The pane "Board" has its keys in the same places (`Runes.keys`).
        if (v.phase == Phase.BOARD) return Runes.keys(v)
        if (v.phase == Phase.RULES) {
            val draft = v.panel
            return listOf(Key("", null), key(USE, draft?.takeIf { it.conflict == null }?.let { Tap.Use(it.flags()) }), key(CLEAR, Tap.Clear.takeIf { draft?.empty == false }), Key("", null), Key("", null), key(BACK, Tap.Back))
        }
        // Work order 172: with "no Go" on, a tap on Plan is one move. While a path waits on the screen (the one that came by itself after a move, or after Yes or Re-plan) it plays THAT path, and the tap names it. A
        // path that needs the eye of the user leaves this key dead: Go is the way, and the bar says why.
        val plan = if (v.path == null) Tap.Plan else Tap.Go(v.plan!!.id, byPlan = true).takeIf { v.go.plays }
        return listOf(
            if (v.phase == Phase.OFF) key("Start", Tap.Start(form.settings())) else key("Plan", plan, live = v.go.on && !form.noTouch),
            // Yes and No are not in the places of Plan, Auto and Next wave: a second tap there must not answer the question.
            // In the question about the enemy they have other names, so that nobody answers it as one of the usual questions.
            // Go waits longer when the path is the answer to Use of the pane "Board" or to Yes: both have the same place, and a second tap for them ("did it count?") must never be a Go (review 162, L6; R2-L1)
            if (asking) key(v.read?.word ?: "Yes", Tap.Yes) else key("Go", v.path?.let { Tap.Go(v.plan!!.id) }, if (v.used) AFTER_USE_MS else KeyRest.DEAD_MS, live = !form.noTouch),
            if (asking) key(if (v.read == null) "No" else "Back", Tap.No) else key("Re-plan", v.path?.let { Tap.Replan(v.plan!!.id) }),
            // The question "Another enemy?" comes after a tap on Auto, and the next tap on Auto is the answer "the same enemy": a second tap for "did it count?" must not be it (review 159 round 2, R2-L3)
            key("Auto", Tap.Auto, if (v.code == ANOTHER) AFTER_USE_MS else KeyRest.DEAD_MS, live = !form.noTouch),
            key("Next wave", Tap.Wave(WaveStep(next = true))),
            key("Stop", Tap.Stop),
        )
    }

    companion object {
        /** The refusals that ask about the enemy, and what the user can do: there is the key "Enemy read", or no answer of the app fits. */
        private val ENEMY = setOf("enemy_rule", "read_defender")
        const val THEN_TAP = "Then tap Enemy read."
        const val BY_HAND = "No answer of the app fits: play this wave by hand."
        const val MARK_IN = "Tap $STRATEGY and mark the type."
        const val UNNAMED = "The PC cannot name the enemy icon. Read the enemy text."

        /** [View.dropped]: the "no rule" of the user does not count any more. The next Auto asks again. [GONE]: the short form for a line that is too long. */
        const val UNREAD = "Enemy read is gone: read the enemy again."
        const val GONE = "Enemy read is gone."

        /** In front of each text in CHANGED whose code does not say it. The text of the app for the change itself begins with the same words (`Turns.closed`). */
        const val CHANGED = "The wave has changed."

        /** Work order 157: in front of each text in OVER, and what leads on there: with the key Strategy, and without it (a service without the list). */
        const val OVER = "The battle is over."
        const val NEW_BATTLE = "New battle: tap $STRATEGY or Next wave."
        const val ONLY_NEXT = "New battle: tap Next wave."

        /** What leads on in CHANGED and in UNSURE, behind a text that names no key. In UNSURE Plan, Auto and Strategy ask "Still wave N?" first. */
        const val NEW_WAVE = "New wave: tap $STRATEGY or Next wave."
        const val WHICH = "Same enemy: tap Plan or $STRATEGY. New enemy: tap Next wave."
        const val WHICH_PLAN = "Same enemy: tap Plan. New enemy: tap Next wave." // behind [UNKNOWN], which names the key Strategy already: with the longer text the longest line needs a third line

        /** The caution of a plan with the names of its kinds (`Plan.caution`), the most letters of names, and the shortest line about the runes of the owner ("Runes: 30. "): [unnamed]. */
        private val KINDS = Regex("First live use \\(([^)]*)\\): look(?: at the path)?(?: before Go)?")
        private const val MOST_NAMES = 18 // 19 and 20 letters ("lock_glow+two_match") are one long word too: some lines then had three rows (review REL5, L1)
        private const val RUNES = 11

        /** The code of the end of a battle (bridge/PROTOCOL.md): the stop of auto after a move, and the refusal of a plan. */
        private const val ENDED = "battle_over"

        /**
         * The refusals whose short text sends the user to the panel and does not name its key. In a session with the list the bar has these texts of the app: the owner tapped Auto three times on
         * "Check the rules of this wave, then tap Auto" (2026-12-26).
         */
        private val NAMED = mapOf(
            "rules_check" to "The enemy may have changed. Tap $STRATEGY, then Use, then Auto.",
            "shield_decision" to "Shielded runes: tap $STRATEGY and choose the shield rule.",
        )

        /** How the text of the service for `rules_check` begins when another battle has begun and 2消 was set for the one before: it names its reason and the key itself (review 171, L1). */
        private const val OTHER_BATTLE = "Another battle"

        /**
         * How a text of the service names the key of the panel ("Tap Rules.", `TAP_RULES` in bridge/phone_texts.py): the name of before work order 157. Only the app knows the name of its key, so the
         * bar has the name of today in the place of this one.
         */
        private const val OLD_NAME = "ap Rules"

        /** The codes whose short text says that the wave changed (`wave_step` in the table `PHONE` of bridge/core.py; `wave_changed`, `wave_banner` in `phone_texts.STOPS`). */
        private val WAVE = setOf("wave_changed", "wave_step", "wave_banner")

        /** In front of the status line while Enemy read is OFF: the PC does not ask about the enemy icon, and the user sets the rules. */
        const val NO_ER = "no ER"

        /** In front of the status line, and on the switch in the head of the panel (work order 172): a tap on Plan plays its path at once. */
        const val NO_GO = "no Go"

        /** With [NO_GO] in front a long line has no room for all words of a caution ("look at the path before Go"): then these go ("look before Go"). The combos behind it stay whole, and more of a warning. */
        private const val AT_THE_PATH = " at the path"

        /** In the word about a rule for one turn, which `Turns.ready` puts directly behind the combos. */
        private const val ONE_TURN = "(1 turn)"

        /** The caution of a first live use without the names of its kinds, and the shortest one ([fitted]). */
        private const val SHORT_CAUTION = "First live use: look before Go"
        private const val LAST_CAUTION = "Look before Go"

        /** The shortest form of the word that a rule is to check, when a chance of the path needs the room ([fitted]; the long ones: `check` in `Turns.ready`). */
        private const val CHECK_IT = "Check it"

        /** So long takes the key Go no tap after a path came that is the answer to Use of the pane "Board" or to Yes ([View.used]), and the key Auto after the question "Another enemy?" came. */
        const val AFTER_USE_MS = 1_500L
        private const val ANOTHER = "another_enemy" // the one question of auto with Enemy read OFF (bridge/PROTOCOL.md, "Enemy read OFF")

        /** The label of the key that folds the bar. */
        const val FOLD = "Fold"

        /** The keys of the bar while the panel of the rules is open (work order 153). The key that opens it: [STRATEGY]. */
        const val USE = "Use"
        const val CLEAR = "Clear"

        /** In the head of the panel, in front of its marks: they count only after [USE]. */
        const val MARKED = "Marked:"
        const val BACK = "Back"

        /** In the status line, in front of the line of the rules: they are to check ([toCheck]). */
        const val CHECK = "strategy?"

        /** The end of [NO_ANSWER], alone behind a text with a reason of its own. */
        const val USE_FIRST = "Tap $STRATEGY, then Use."

        /** In the status line, in the place of the line of the rules, after a lost answer of `session/rules` ([View.unknown]). */
        const val UNKNOWN = "not known: tap $STRATEGY"

        /** The note of the panel for two marked rules that the list forbids together, when the service sent no words for the pair. */
        const val APART = "Two of the marked rules cannot go together."

        /**
         * The longest status line, in letters (a Chinese sign counts as two: [letters]). The line has 905 pixels (1080 less the lamp and the key Fold) and two lines of text at 20 pixels or more.
         * With an upper bound for the width of each class of character (a model of the usual font of Android: the font of the phone is not measured), each text of the table of the service and of
         * this order fits in two lines at this length, with each front, each line of the rules and each end that the bar can add (`PresenterTest`, `the status line with the longest texts ...`:
         * 56,320 lines, the widest one has 1,771 of the 1,810 pixels of two lines).
         */
        const val STATUS_MOST = 170

        /** The last words of a short text that promise a picture ([atRest]), and what the bar says in their place while the app rests. */
        const val CAPTURING = "Capturing again."
        const val GO_AGAIN = "Tap Go again."
        const val PLAN_AGAIN = "Tap Plan or Auto again."

        /** The phases in which the worker waits for a tap: nothing captures by itself. */
        private val RESTS = setOf(Phase.OFF, Phase.IDLE, Phase.UNSURE, Phase.CHANGED, Phase.OVER, Phase.READY, Phase.ASKING, Phase.RULES, Phase.BOARD)

        /** Null: nothing of the app may be above the board. The red cells stay only while the app rests. Folded: nothing, in each phase. */
        fun drawing(v: View): Drawing? {
            if (v.folded) return null
            val rests = v.phase in setOf(Phase.OFF, Phase.IDLE, Phase.UNSURE, Phase.CHANGED, Phase.OVER, Phase.READY)
            val red = if (rests) v.cells else emptyList()
            return if (v.path == null && red.isEmpty()) null else Drawing(v.path.orEmpty(), red, if (v.path == null) emptyList() else v.plan!!.runes)
        }
    }
}
