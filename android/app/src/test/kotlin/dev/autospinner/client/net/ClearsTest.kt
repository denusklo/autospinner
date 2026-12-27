package dev.autospinner.client.net

import dev.autospinner.client.ui.ResultLine
import org.junit.Assert.assertEquals
import org.junit.Assert.assertNotNull
import org.junit.Assert.assertNull
import org.junit.Test

/** The answer of a plan with the field `clears` for the tests that need one line for each plan: [n] is the number of the plan, and its first batch has the rune type number [n]. The numbers are those of the plan. */
fun Row.withClears(n: Int): Row {
    val first = fields.fields("first_batch").int("combos")
    fun part(type: Char, groups: Int) = if (groups == 0) "[]" else """[{"base": "$type", "groups": [${List(groups) { 3 }.joinToString(", ")}]}]"""
    return replace("\"first_batch\": ", "\"clears\": {\"first\": ${part(Reading.TYPES[n % 6], first)}, \"later\": ${part('h', fields.int("combos") - first)}}, \"first_batch\": ")
}

/** Work order 172, issue #165: the field `clears` of a plan answer. A fault in it costs the line and never the plan. */
class ClearsTest {
    private val good = """{"first": [{"base": "g", "groups": [4]}, {"base": "f", "groups": [3]}], "later": [{"base": "d", "groups": [3]}, {"base": "h", "groups": [2, 5]}]}"""

    private fun of(clears: String, first: Int = 2, combos: Int = 5) = Clears.of(Fields.of(Json.parse("""{"clears": $clears}"""), "answer"), first, combos)

    @Test
    fun `the groups by batch and rune type, in the words of the owner`() {
        assertEquals("首消: 木4 火3 | 之後: 暗3 心2+5", ResultLine.text(of(good)!!))
        assertEquals("nothing clears later", "首消: 木4 火3 | 之後: –", ResultLine.text(of("""{"first": [{"base": "g", "groups": [4]}, {"base": "f", "groups": [3]}], "later": []}""", combos = 2)!!))
        assertNotNull("the green grid: the PC counts later batches, and none of them clears", of("""{"first": [{"base": "g", "groups": [4, 3]}], "later": []}""", combos = 5))
    }

    @Test
    fun `no field, or one that is not as the protocol says or not as the plan says - no line`() {
        assertNull("an older service", Clears.of(Fields.of(Json.parse("{}"), "answer"), 2, 5))
        for (bad in listOf(
            "[]", "7", "{}", """{"first": []}""", good.replace("\"g\"", "\"x\""), good.replace("\"g\"", "\"gf\""), good.replace("\"g\"", "\"\""), good.replace("[4]", "[]"), good.replace("[4]", "[1]"), good.replace("[4]", "[31]"),
            good.replace("[4]", "[\"4\"]"), good.replace("[4]", "4"), good.replace("\"f\"", "\"g\""), good.replace("[2, 5]", "[2, 25]"),
        )) assertNull(bad, of(bad))
        assertNull("one group less in the first batch than the plan has combos", of(good, first = 3))
        assertNull("one group less in all than the plan has combos", of(good, combos = 6))
    }

    @Test
    fun `the plan of the recorded service has its line, and with a fault in the field it is the same plan without one`() {
        val row = recorded("clears").first { it.call == "plan" }
        val plan = Answers.plan(row.fields, null)
        val said = plan.clears!!
        assertEquals("each combo of the first batch is one group", plan.firstCombos, said.first.sumOf { it.groups.size })
        assertEquals(plan.combos, (said.first + said.later).sumOf { it.groups.size })
        assertEquals("each rune of the first batch is in one group", row.fields.fields("first_batch").texts("cells").size, said.first.sumOf { it.groups.sum() })
        val broken = Answers.plan(row.replace("\"clears\": {", "\"clears\": {\"first\": 7, \"x\": ").fields.let { Fields.of(Json.parse(row.answer.replaceFirst("\"later\"", "\"late\"")), "answer") }, null)
        assertNull(broken.clears)
        assertEquals(listOf(plan.id, plan.path, plan.combos), listOf(broken.id, broken.path, broken.combos))
        assertNull("the recorded plans of before this order", Answers.plan(recorded("preview").first { it.call == "plan" }.fields, null).clears)
    }
}
