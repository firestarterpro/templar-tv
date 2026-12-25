package com.firestarterpro.templartv.player

/** A time typed as digits, read from the right: 130 is 1:30 and 13005 is 1:30:05. */
object TypedTime {
    fun parse(text: String): Long? {
        val digits = text.filter { it != ':' && it != ' ' }
        if (digits.isEmpty() || digits.length > 6 || digits.any { it !in '0'..'9' }) return null
        val padded = digits.padStart(6, '0')
        val hours = padded.substring(0, 2).toLong()
        val minutes = padded.substring(2, 4).toLong()
        val seconds = padded.substring(4, 6).toLong()
        return (hours * 3_600 + minutes * 60 + seconds) * 1_000L
    }
}
