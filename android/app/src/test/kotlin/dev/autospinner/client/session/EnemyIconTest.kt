package dev.autospinner.client.session

import dev.autospinner.client.net.Act
import dev.autospinner.client.net.ByHand
import dev.autospinner.client.net.FakeService
import dev.autospinner.client.net.LongList
import dev.autospinner.client.net.Settings
import dev.autospinner.client.net.recorded
import dev.autospinner.client.ui.Form
import dev.autospinner.client.ui.Presenter
import org.junit.Assert.assertEquals
import org.junit.Assert.assertFalse
import org.junit.Assert.assertNull
import org.junit.Assert.assertTrue
import org.junit.Rule
import org.junit.Test
import org.junit.rules.Timeout
import java.util.concurrent.TimeUnit

/**
 * Issue #187: auto stops at an enemy icon, and the bar says "Tap Strategy and mark the type." only when that leads on. The service says if a rule opens the icon (`refused.icon`), and the panel says if its key takes a tap. In each
 * other case the bar keeps the words of the service. The conversations `icon_crest` and `icon_words` are recorded with the real service (../../../../../../record/record_answers.py) and have the examples of the reviews of 2026-12-28
 * (M2, R2-M4, R2-L1).
 */
class EnemyIconTest {
    @get:Rule val hang: Timeout = Timeout(10, TimeUnit.MINUTES) // for a deadlock only: no test measures the time

    private val errors = java.util.Collections.synchronizedList(ArrayList<String>())
    private val never = "--keep"
    private val notFirst = "--first-wave-no"
    private val stops = "Auto does not play an enemy with this icon. Plan each turn, or play by hand."
    private val uncovered = "The enemy icon has a rule that the settings do not have. Read it and set the rule."
    private val markIn = "Tap Strategy and mark the type."

    private fun play(scene: String, vararg user: (View) -> Tap): Rig {
        val rows = recorded(scene)
        return Rig(get = ByHand.USES, act = Rig.follow(rows, errors)).use { rig ->
            rig.run(*user)
            assertEquals(emptyList<String>(), errors)
            assertEquals(rows.map { it.call }, rig.service.calls)
            rig
        }
    }

    private val start = { _: View -> Tap.Start(Settings()) }
    private val auto = { _: View -> Tap.Auto }
    private val strategy = { _: View -> Tap.Rules }
    private val clear = { _: View -> Tap.Clear }
    private val use = { v: View -> Tap.Use(v.panel!!.flags()) }
    private fun mark(id: String, value: String) = { v: View -> Tap.Mark(id, value).also { assertTrue("$id=$value in ${v.phase}", v.panel!!.takes(id, value)) } }

    private fun bar(v: View) = Presenter(object : Clock {
        override fun now() = 0L
        override fun sleep(ms: Long) = Unit
    }).bar(v, Form(noTouch = false))

    /** Auto stopped at the icon: the bar has the line of the rules and [said]. */
    private fun stopped(v: View, line: String, said: String, case: String = "") {
        assertEquals(case, listOf(Phase.IDLE, "enemy_rule", false), listOf(v.phase, v.code, v.auto))
        assertEquals(case, "W1 \u00B7 $line | Look at the game. $said", bar(v).status)
    }

    @Test
    fun `the real service - the crest of Wood beside two rows with a mark - mark the type is the way, and then auto plays`() {
        val rig = play("icon_crest", start, strategy, mark(never, "f"), mark(notFirst, "w"), use, auto, { v ->
            stopped(v, "keep: \u706B \u00B7 never 1st: \u6C34", markIn)
            assertEquals("no key Enemy read: no name of this rule is free", listOf(null, IconWay.MARK), listOf(bar(v).enemy, v.icon))
            Tap.Fold
        }, { Tap.Unfold }, { v ->
            stopped(v, "keep: \u706B \u00B7 never 1st: \u6C34", markIn) // the same view after the fold
            Tap.Rules
        }, mark(notFirst, "g"), use, auto)
        assertEquals(listOf(Phase.CHANGED, 1), listOf(rig.last.phase, rig.plays.size))
    }

    @Test
    fun `the real service - an icon that marking a type does not open - the words of the service stay, whole and alone`() {
        play("icon_words", start, auto, { v ->
            stopped(v, "plain", stops) // sticky runes
            Tap.Rules
        }, mark(never, "f"), mark(notFirst, "w"), use, auto, { v ->
            // R2-M4: sticky runes and the crest of Wood, one below the other, with the marks of the test above. Wood can be marked, and it opens nothing
            stopped(v, "keep: \u706B \u00B7 never 1st: \u6C34", stops)
            assertEquals(listOf(null, IconWay.STOP), listOf(v.read, v.icon))
            Tap.Rules
        }, mark(notFirst, "g"), use, auto, { v ->
            stopped(v, "keep: \u706B \u00B7 never 1st: \u6C34\u6728", stops) // he marked it all the same
            Tap.Rules
        }, mark(notFirst, "g"), mark("--first-wave-have", "g"), use, auto, { v ->
            // R2-L1: Wood must clear in the first batch, so its key in `Not in 1st batch` is grey
            stopped(v, "must: \u6728 \u00B7 keep: \u706B \u00B7 never 1st: \u6C34", uncovered)
            Tap.Rules
        }, { v ->
            assertFalse("the key is grey", v.panel!!.takes(notFirst, "g"))
            Tap.Clear
        }, mark("--total-combos", "5+"), use, auto, { v ->
            stopped(v, "total 5+", uncovered) // M2: 8 combos and more against 5 and more. That is no type
            Tap.Rules
        }, clear, mark("--clear-all", "w"), mark("--clear-all", "most"), use, auto, { v ->
            stopped(v, "most: \u6C34", uncovered) // `most` makes a wish of the row: Fire beside it is still no rule for the PC
            Tap.Rules
        }, clear, use, auto, { v ->
            stopped(v, "plain", stops) // the two icons in a plain wave: the key Enemy read can add the rule of the crest, and the bar does not promise that this opens auto
            assertEquals(mapOf(notFirst to "g"), v.read!!.flags)
            assertEquals(Tap.Enemy, bar(v).enemy!!.tap)
            Tap.End
        })
    }

    @Test
    fun `only the word of the service leads to mark the type - an answer without it, with a stop or with another form keeps the words of the service`() {
        // the rows of this list have names that are made for the tests: no name of an option is in the app
        val first = LongList.NOT_FIRST
        val list = LongList.of(14).let { all -> all.replaceFirst(""",{"value":"first","label":"1st only"}""", "").also { check(it != all) } }
        val session = ByHand.with(recorded("uncertain")[0].answer)
        val goes = """{"wave": 1, "mode": "auto-wave", "flags": {"--keep": "f", "$first": "w"}, "auto": {"may_continue": true, "reason": null}, ${ByHand.now("a line")}}"""
        fun said(icon: String, rule: String = "$first=g") = """{"refused": {"code": "enemy_rule", "text": "the enemy icon reads `crest` (its rule: $rule) and the flags of this wave do not cover it", "cells": [], "again": "look", "phone": "$uncovered"$icon}, ${ByHand.now("a line")}, "auto": null}"""
        fun shown(answer: String): View {
            val answers = listOf("session/start" to session, "session/rules" to ByHand.ruled(mapOf("--keep" to "f", first to "w"), "a line"), "session/wave" to goes, "plan" to answer, "session/stop" to "{}")
            val rig = Rig(get = FakeService.listing(list)) { i, r -> answers[i].let { (call, body) -> assertEquals(call, r.call); Act.Answer(200, body) } }
            rig.use { it.run(start, strategy, mark("--keep", "f"), mark(first, "w"), use, auto) }
            return rig.last.also { assertNull("no key Enemy read", it.read) }
        }
        fun icon(more: String) = """, "icon": {"label": "crest", "flags": {"$first": "g"}, "phone": null$more}"""
        val good = icon(""", "stop": false, "code": "icon_uncovered"""")
        stopped(shown(said(good)), "a line", markIn) // the control
        for ((case, more) in mapOf(
            "no object (an older service)" to "", "no word" to icon(""), "no code" to icon(""", "stop": false, "code": null"""), "no word about a stop" to icon(""", "code": "icon_uncovered""""),
            "it always stops" to icon(""", "stop": true, "code": "icon_uncovered""""), "another question" to icon(""", "stop": false, "code": "icon_of_next_year""""), "another form" to """, "icon": "crest"""",
            "a code that is no text" to icon(""", "stop": false, "code": 5"""), "a stop that is no yes or no" to icon(""", "stop": "no", "code": "icon_uncovered""""),
        )) stopped(shown(said(more)), "a line", uncovered, case)
        // the word is there, and the panel cannot do it: a row that the list does not have, a type that it does not have, a second demand that is a number, a demand that has its mark already
        for (rule in listOf("--made-up=g $first=g", "$first=x", "$first=g --total-combos=8+", "$first=w --keep=f")) stopped(shown(said(good, rule)), "a line", uncovered, rule)
        // two types, and a second row: each one has a key that takes a tap
        for (rule in listOf("$first=g,l", "$first=g --clear-all=d", "$first=w,g --keep=f")) stopped(shown(said(good, rule)), "a line", markIn, rule)
        // one type in two rows that cannot share it: after the first mark the second key is grey
        stopped(shown(said(good, "$first=g --keep=g")), "a line", uncovered)
    }
}
