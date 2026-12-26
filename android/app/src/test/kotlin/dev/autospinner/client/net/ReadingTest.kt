package dev.autospinner.client.net

import org.junit.Assert.assertEquals
import org.junit.Assert.assertFalse
import org.junit.Assert.assertNull
import org.junit.Assert.assertThrows
import org.junit.Assert.assertTrue
import org.junit.Test

/** Work order 162: the field `reading`, the field `cells` of a plan, and the word `board` in `features` (PROTOCOL-NOTES-BOARD, sections 1 to 3). The answers are written by hand from the notes ([HandBoard]). */
class ReadingTest {
    private fun read(text: String) = Reading.of(Fields.of(Json.parse(text), "reading"))
    private val device = Device(true, true, "1080x2340")
    private fun frame(n: Int = 1) = Frame(byteArrayOf(0, 0, n.toByte()), 1_000L * n, device, Format.RECORDER)
    private val turn = recorded("uncertain")

    @Test
    fun `the reading of the notes is read as it is - the rows, the marks, the runes that count and the proposals`() {
        val r = read(
            """{"frame": "f7", "rows": ["wfgldh", "fhw?ll", "gdfwhl", "wwgfdl", "hldgf?"], "marks": {"3,1": "?", "0,4": "frozen"},
            "cells": [{"cell": "3,1", "base": "h", "touch": true}, {"cell": "0,4", "base": "w", "touch": false}], "known": [{"cell": "5,4", "base": "d"}]}""",
        )
        assertEquals("f7", r.frame)
        assertEquals(listOf('w', 'h', null, null), listOf(Cell(0, 0), Cell(5, 0), Cell(3, 1), Cell(5, 4)).map { r.base(it) })
        assertEquals(mapOf(Cell(3, 1) to "?", Cell(0, 4) to "frozen"), r.marks)
        assertEquals(listOf(SetCell(Cell(3, 1), 'h', true), SetCell(Cell(0, 4), 'w', false)), r.cells)
        assertEquals(mapOf(Cell(5, 4) to 'd'), r.known)
        assertEquals("a `?` is a cell without a colour, or one with a mark that the PC cannot name", listOf(Cell(3, 1), Cell(5, 4)), Reading.CELLS.filter(r::asks))
        assertTrue("a colour and an unnamed mark together are a `?` too", read(HandBoard.reading(marks = mapOf("0,0" to "?"))).asks(Cell(0, 0)))
        assertEquals("the 30 cells, row by row", listOf(30, Cell(0, 0), Cell(5, 0), Cell(0, 1), Cell(5, 4)), Reading.CELLS.let { listOf(it.size, it[0], it[5], it[6], it[29]) })
        // a proposal for a cell that the PC reads itself is no proposal
        assertEquals(mapOf(Cell(3, 1) to 'h'), read(HandBoard.reading(known = listOf(HandBoard.cell("0,0", 'd', null), HandBoard.cell("3,1", 'h', null)))).known)
        // the word of a mark is one line of 12 characters at most; an empty one is "not named"
        val words = read(HandBoard.reading(marks = mapOf("0,0" to "a word that is long", "1,0" to " \\u200b ", "2,0" to "twelve chars"))).marks.values.toList()
        assertEquals(listOf("a word that\u2026", "?", "twelve chars"), words)
    }

    @Test
    fun `a reading that is not as the notes say is no reading - each of its five parts must be there, with cells of the board and letters of the protocol`() {
        val good = HandBoard.reading(cells = listOf(HandBoard.cell("3,1", 'h')), known = listOf(HandBoard.cell("3,1", 'h', null)))
        read(good)
        val bad = mapOf(
            "no frame" to good.replace("\"frame\": \"f1\", ", ""), "an empty frame" to good.replace("\"f1\"", "\" \""), "four rows" to good.replace("\"wfgldh\", ", ""), "a short row" to good.replace("wfgldh", "wfgld"),
            "another letter" to good.replace("wfgldh", "wfgldx"), "a capital" to good.replace("wfgldh", "Wfgldh"), "no marks" to good.replace("\"marks\"", "\"signs\""), "a mark on no cell" to good.replace("\"marks\": {\"3,1\"", "\"marks\": {\"6,1\""),
            "a mark that is no text" to good.replace("\"3,1\": \"?\"", "\"3,1\": 1"), "no cells" to good.replace("\"cells\"", "\"runes\""), "a set cell outside" to good.replace("\"cells\": [{\"cell\": \"3,1\"", "\"cells\": [{\"cell\": \"3,5\""),
            "another type" to good.replace("\"base\": \"h\", \"touch\"", "\"base\": \"heart\", \"touch\""), "a `?` as a type" to good.replace("\"base\": \"h\", \"touch\"", "\"base\": \"?\", \"touch\""), "no touch" to good.replace(", \"touch\": true", ""),
            "touch is no boolean" to good.replace("\"touch\": true", "\"touch\": \"true\""), "no known" to good.replace("\"known\"", "\"old\""), "known without a type" to good.replace("\"known\": [{\"cell\": \"3,1\", \"base\": \"h\"}]", "\"known\": [{\"cell\": \"3,1\"}]"),
            "a set cell twice" to HandBoard.reading(cells = listOf(HandBoard.cell("3,1", 'h'), HandBoard.cell("3,1", 'w'))), "a known cell twice" to HandBoard.reading(known = listOf(HandBoard.cell("3,1", 'h', null), HandBoard.cell("3,1", 'w', null))),
        )
        for ((name, text) in bad) {
            assertFalse(name, text == good)
            assertThrows(name, Broken::class.java) { read(text) }
        }
    }

    @Test
    fun `two pictures of one board - a cell that one of them cannot read says nothing, and one cell with two colours is another board`() {
        val a = read(HandBoard.reading())
        assertTrue(a.sameBoard(a))
        assertTrue("the PC reads 3,1 now, and it does not read 0,0 any more", a.sameBoard(read(HandBoard.reading(rows = listOf("?fgldh", "fhwhll", "gdfwhl", "wwgfdl", "hldgfw")))))
        assertFalse("0,0 was Water and is Fire", a.sameBoard(read(HandBoard.reading(rows = listOf("ffgldh", "fhw?ll", "gdfwhl", "wwgfdl", "hldgfw")))))
    }

    @Test
    fun `the word board in features - only then the answers of a plan are read for a reading and a plan can carry the runes of the owner, and options and board do not need each other`() {
        for ((get, list, board) in listOf(
            Triple(FakeService.OLD, false, false), Triple(FakeService.listing(ByHand.LIST), true, false), Triple(HandBoard.get(), true, true), Triple(HandBoard.get(null), false, true),
        )) {
            val plan = HandBoard.with(ByHand.with(turn[1].answer), HandBoard.reading(cells = listOf(HandBoard.cell("3,1", 'h'))))
            FakeService(get = get) { _, r -> Act.Answer(200, if (r.call == "session/start") ByHand.with(turn[0].answer) else plan) }.use { service ->
                val bridge = service.bridge()
                assertFalse("before the question nothing is known", bridge.board)
                assertEquals(list, bridge.options() != null)
                assertEquals(board, bridge.board)
                bridge.start(Settings())
                val p = bridge.plan(listOf(frame())).first!!
                assertEquals("features: options $list, board $board", if (board) listOf(SetCell(Cell(3, 1), 'h', true)) else emptyList(), p.runes)
                assertEquals(board, p.reading != null)
                // without the word the app never sends a set cell: such a call is a fault of the app, and nothing leaves the phone
                val sent = service.seen.size
                if (board) bridge.plan("f1", device, emptyList(), cells = p.runes) else assertThrows(IllegalStateException::class.java) { bridge.plan("f1", device, emptyList(), cells = p.runes) }
                assertEquals(sent + (if (board) 1 else 0), service.seen.size)
            }
        }
    }

    @Test
    fun `the field cells - the whole set in the order of the board beside the ID of the picture, also an empty one, and no field when the request is not about the runes`() {
        FakeService(get = HandBoard.get()) { _, r ->
            Act.Answer(200, if (r.call == "session/start") ByHand.with(turn[0].answer) else HandBoard.with(ByHand.with(turn[1].answer.replace("\"frame_ids\": [\"f1\"], ", "")), HandBoard.reading("f7")))
        }.use { service ->
            val bridge = service.bridge()
            bridge.options()
            bridge.start(Settings())
            bridge.plan("f7", device, emptyList(), cells = listOf(SetCell(Cell(0, 4), 'w', false), SetCell(Cell(3, 1), 'h', true)))
            bridge.plan("f7", device, listOf("p1"), cells = emptyList())
            bridge.plan("f7", device, emptyList())
            val seen = service.seen.drop(1)
            assertEquals(listOf(0, 0, 0), seen.map { it.frames.size })
            assertEquals(
                mapOf(
                    "session" to "b8e879daa7ecce29", "device" to mapOf("awake" to true, "game_foreground" to true, "display" to "1080x2340"), "frame" to "f7",
                    "cells" to listOf(mapOf("cell" to "3,1", "base" to "h", "touch" to true), mapOf("cell" to "0,4", "base" to "w", "touch" to false)),
                ),
                seen[0].fields,
            )
            assertEquals("`[]`: no set cell any more", listOf(emptyList<Any>(), listOf("p1")), listOf(seen[1].fields["cells"], seen[1].fields["exclude"]))
            assertFalse("a plan that is not about the runes has no such field", "cells" in seen[2].fields)
        }
    }

    @Test
    fun `a plan of such a service must say how the PC reads the board of ITS picture - and a refusal brings the reading when the PC had one`() {
        val plan = ByHand.with(turn[1].answer)
        for ((name, answer) in mapOf(
            "no reading" to plan, "null" to HandBoard.with(plan, "null"), "no object" to HandBoard.with(plan, "[]"), "of another picture" to HandBoard.with(plan, HandBoard.reading("f9")), "not whole" to HandBoard.with(plan, "{\"frame\": \"f1\"}"),
        )) FakeService(get = HandBoard.get()) { _, _ -> Act.Answer(200, answer) }.use { service ->
            val bridge = service.bridge()
            bridge.options()
            assertEquals(name, "broken_answer", assertThrows(Fault::class.java) { bridge.plan(listOf(frame())) }.code)
        }
        for ((reading, answer) in listOf("f1" to HandBoard.refused("unknown_rune", HandBoard.UNKNOWN, listOf("3,1")), null to HandBoard.refused("bad_frame", "x", reading = null))) {
            FakeService(get = HandBoard.get()) { _, _ -> Act.Answer(200, answer) }.use { service ->
                val bridge = service.bridge()
                bridge.options()
                val fault = assertThrows(Fault::class.java) { bridge.plan(listOf(frame())) }
                assertEquals(listOf(Fault.Kind.REFUSED, reading), listOf(fault.kind, fault.reading?.frame))
            }
        }
        // a wish for more pictures has no reading, and none is wanted
        FakeService(get = HandBoard.get()) { _, _ -> Act.Answer(200, "{\"need\": {\"frames\": 5, \"gap_ms\": 200}, \"auto\": null}") }.use { service ->
            val bridge = service.bridge()
            bridge.options()
            assertEquals(5, bridge.plan(listOf(frame())).second!!.frames)
        }
    }

    @Test
    fun `the caution of a plan with runes of the owner - their own kind is not named, each other kind is`() {
        fun plan(kind: String?, runes: Boolean) = Plan("p", 1, "f1", emptyList(), emptyList(), 1, 2, emptyList(), null, null, null, kind, reading = read(HandBoard.reading(cells = if (runes) listOf(HandBoard.cell("3,1", 'h')) else emptyList())))
        assertEquals("Look at the path before Go", plan("owner_cells", true).caution)
        assertEquals("First live use (no_entry_sign): look at the path before Go", plan("owner_cells+no_entry_sign", true).caution)
        assertEquals("First live use (sticky+lock_glow): look at the path before Go", plan("sticky+lock_glow", true).caution)
        assertNull(plan(null, true).caution)
        assertEquals("without runes of the owner the words of the service stand", "First live use (owner_cells): look at the path before Go", plan("owner_cells", false).caution)
    }
}
