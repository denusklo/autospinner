package dev.autospinner.client.net

import java.io.ByteArrayOutputStream
import java.security.MessageDigest
import java.util.zip.Deflater

/** One picture as it goes into a request: its entry in `frames`, and its bytes in the body. */
internal class Wired(val head: Map<String, Any?>, val body: ByteArray)

/**
 * Work order 147: fewer bytes for each picture (bridge/PROTOCOL.md, "The body" and "Differences"). A whole picture of the recorder has 1,895,400 bytes. Packed alone it has about 1,090,000, and as the
 * difference to a picture of the same board about 76,000 (27 moves of this app, 2026-12-25).
 *
 * Nothing here changes a picture. The service builds the whole picture again and compares its SHA-256 with the one that goes in the entry: a difference to a wrong picture, a base that the service does not
 * have and broken bytes are refused (`bad_frame`, `base_gone`), never read. So a fault here costs one capture and can not make a GO.
 *
 * Which pictures the service has (its bases): the last [BASES] pictures that it could read in this session, by their IDs `f1`, `f2`, ... It gives one ID to each picture that it tries to read, and
 * `frame_ids` of the answer names them. The app takes a picture as a base only from an answer without a refusal that names its ID: a refusal can come before or after the service read the picture.
 * [newest] is the last ID that the service has given, or a larger number. A base is used only while fewer than [BASES] IDs came after it: then at most 3 pictures that the service read are newer.
 *
 * A request that left the phone and got NO answer ([lost]; round 2 of the work order: on a weak line this is the usual end of a Go, and the next picture must not be 1.1 MB again). The service read each
 * picture of it, or some, or none. So each of them counts as one ID, which can only end a base early, and the sure bases stay. The pictures themselves are bases that are NOT sure ([maybe]), with the IDs that
 * they have when the service read them. Such a picture is named only when no sure one is left. When it is wrong, the service says `base_gone` or `bad_frame`; then nothing is a base, and the next picture
 * goes alone. After an answer that came and is not usable (another status, a broken text) nobody knows what the service is, and nothing is a base ([forget]).
 *
 * Only a picture with the format of the recorder and with its size is packed. Every other picture goes as it is, as before.
 * Use it from one thread at a time, as [Bridge]. The bytes of a [Frame] must not change after its send.
 */
internal class Packing(private val level: Int = Deflater.BEST_SPEED) {
    private val held = LinkedHashMap<Long, ByteArray>() // the number of the ID -> the whole bytes of a picture that the service has read
    private val maybe = LinkedHashMap<Long, ByteArray>() // the same for the pictures of a request without an answer: the service has them or not
    private var newest = 0L // no ID of this session has a higher number
    private var exact = false // [newest] IS the last ID that the service has given. Only then a counted ID is the ID that the service gives

    /** Nobody knows what the service has. */
    fun forget() {
        held.clear()
        maybe.clear()
        newest = 0
        exact = false
    }

    /** The answer to `session/start` came: this session of the service has given no ID yet. */
    fun started() {
        forget()
        exact = true
    }

    /**
     * The request with [frames] left the phone, and no answer came (a timeout, a dead connection, Stop). A picture of it is a base that is not sure only when the app knew the last ID of the service: after a
     * second request without an answer the app does not know which IDs the service gave, and a base with a wrong ID is always refused.
     */
    fun lost(frames: List<Frame>) {
        if (frames.isEmpty()) return
        if (exact) frames.forEachIndexed { i, frame -> if (frame.format == Format.RECORDER && frame.bytes.size == WHOLE) maybe[newest + i + 1] = frame.bytes }
        newest += frames.size
        exact = false
        trim()
    }

    /** The entry and the bytes of [f] for the request. [stamp]: of its capture, in nanoseconds. */
    fun wire(f: Frame, format: Format, stamp: Long): Wired {
        val plain = linkedMapOf<String, Any?>("bytes" to f.bytes.size, "format" to format.label, "stamp" to stamp)
        if (format != Format.RECORDER || f.bytes.size != WHOLE) return Wired(plain, f.bytes)
        val name = newestOf(held) ?: newestOf(maybe) // a sure picture first
        val difference = name?.let { deflate(xor(f.bytes, held[it] ?: maybe[it]!!)) }
        // A difference to another screen can be larger than the picture alone (the next wave, the result screen): then the smaller one goes.
        val alone = if (difference == null || difference.size > ALONE_LIKELY) deflate(f.bytes) else null
        val (body, base) = if (difference != null && (alone == null || difference.size <= alone.size)) difference to name else alone!! to null
        if (body.size >= f.bytes.size) return Wired(plain, f.bytes) // noise: packing does not help
        val head = linkedMapOf<String, Any?>("bytes" to body.size, "format" to format.label, "stamp" to stamp, "packed" to true, "sha256" to hex(MessageDigest.getInstance("SHA-256").digest(f.bytes)))
        if (base != null) head["base"] = "f$base"
        return Wired(head, body)
    }

    /**
     * An answer with the status 200 for the request that had [frames]. [ids]: its `frame_ids`, or null. [refused]: the code of its refusal, or null.
     * With IDs the last one is the newest ID of the service. Without them the service says that it read no picture; the app still counts one ID for each picture, which can only end a base early.
     * A refused request gives no base, sure or not: the service says that it refused, and the protocol does not say that it kept the picture.
     */
    fun answered(frames: List<Frame>, ids: List<String>?, refused: String?) {
        val numbers = ids.orEmpty().map { ID.matchEntire(it)?.groupValues?.get(1)?.toLongOrNull() ?: return forget() }
        if (numbers.size > frames.size || numbers.zipWithNext().any { (a, b) -> b != a + 1 }) return forget() // not the IDs of the pictures of this request
        if (refused in BROKEN) { // the service says that the app is wrong about a base
            held.clear()
            maybe.clear()
        }
        if (numbers.isNotEmpty()) {
            newest = numbers.last()
            exact = true
            maybe.keys.removeAll { it >= numbers.first() } // the service gave these IDs to the pictures of THIS request
        } else if (frames.isNotEmpty()) {
            newest += frames.size
            exact = false
        }
        if (refused == null && numbers.size == frames.size) {
            for ((number, frame) in numbers.zip(frames)) if (frame.format == Format.RECORDER && frame.bytes.size == WHOLE) held[number] = frame.bytes
        }
        trim()
    }

    private fun newestOf(pictures: Map<Long, ByteArray>) = pictures.keys.filter { newest - it < BASES && pictures[it]!!.size == WHOLE }.maxOrNull()

    private fun trim() {
        held.keys.removeAll { newest - it >= BASES || it > newest }
        val sure = held.keys.maxOrNull() ?: 0L
        maybe.keys.removeAll { newest - it >= BASES || it > newest || it < sure } // a picture that is not sure is never named while a newer sure one is there
    }

    private fun xor(a: ByteArray, b: ByteArray) = ByteArray(a.size) { (a[it].toInt() xor b[it].toInt()).toByte() }

    private fun deflate(data: ByteArray): ByteArray {
        val packer = Deflater(level)
        try {
            packer.setInput(data)
            packer.finish()
            val out = ByteArrayOutputStream(data.size / 8)
            val part = ByteArray(1 shl 16)
            while (!packer.finished()) out.write(part, 0, packer.deflate(part))
            return out.toByteArray()
        } finally {
            packer.end()
        }
    }

    private fun hex(bytes: ByteArray) = bytes.joinToString("") { "%02x".format(it) }

    companion object {
        /** The bytes of a whole picture of the recorder: 540 x 1170 pixels, 3 bytes each (bridge/frames.py, SIZES). */
        const val WHOLE = 540 * 1170 * 3

        /** How many pictures the service keeps as bases (bridge/core.py, BASES; PROTOCOL.md, "Differences"). */
        const val BASES = 4

        /** Above this size a difference is perhaps not smaller than the picture alone (it packs to 0.9 to 1.2 MB): both are made then. */
        const val ALONE_LIKELY = 800_000
        private val ID = Regex("f([1-9][0-9]{0,8})")
        private val BROKEN = setOf("base_gone", "bad_frame")
    }
}
