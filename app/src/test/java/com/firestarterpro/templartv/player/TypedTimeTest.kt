package com.firestarterpro.templartv.player

import org.junit.Assert.assertEquals
import org.junit.Assert.assertNull
import org.junit.Test

class TypedTimeTest {
    @Test fun digitsReadFromTheRight() {
        assertEquals(5_000L, TypedTime.parse("5"))
        assertEquals(99_000L, TypedTime.parse("99"))
        assertEquals(90_000L, TypedTime.parse("130"))
        assertEquals((3_600 + 30 * 60 + 5) * 1_000L, TypedTime.parse("13005"))
    }

    @Test fun colonsAreFineToo() = assertEquals((3_600 + 30 * 60 + 5) * 1_000L, TypedTime.parse("1:30:05"))

    @Test fun nothingUsefulIsNoTime() {
        assertNull(TypedTime.parse(""))
        assertNull(TypedTime.parse("abc"))
        assertNull(TypedTime.parse("1234567"))
    }
}
