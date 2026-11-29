package ch.deskdash.app.data

import org.junit.Assert.assertEquals
import org.junit.Assert.assertNull
import org.junit.Assert.assertTrue
import org.junit.Test

class ProtocolTest {
    @Test
    fun parsesScreenAndIgnoresUnknownFields() {
        val screen = Protocol.parse(
            """
            {"type":"screen","id":"github","title":"GitHub","columns":2,"rev":7,"pinned":true,"future":1,
             "tiles":[{"id":"0","label":"Repo","icon":"📦","span":2,"enabled":true,"extra":"x"},
                      {"id":"1.err","label":"broken"}],
             "screens":[{"id":"github","title":"GitHub"},{"id":"home"}]}
            """.trimIndent()
        )!!
        assertEquals("github", screen.id)
        assertEquals(2, screen.columns)
        assertEquals(7, screen.rev)
        assertTrue(screen.pinned)
        assertEquals(Tile(id = "0", label = "Repo", icon = "📦", span = 2, enabled = true), screen.tiles[0])
        assertEquals(false, screen.tiles[1].enabled)
        assertEquals(listOf("github", "home"), screen.screens.map { it.id })
    }

    @Test
    fun rejectsOtherMessages() {
        assertNull(Protocol.parse("""{"type":"other"}"""))
        assertNull(Protocol.parse("not json"))
    }

    @Test
    fun buildsOutgoingMessages() {
        assertEquals("""{"type":"press","tile":"2.1","rev":3}""", Protocol.press(Tile(id = "2.1"), 3))
        assertEquals("""{"type":"pin","screen":"home"}""", Protocol.pin("home"))
        assertEquals("""{"type":"pin","screen":null}""", Protocol.pin(null))
    }
}
