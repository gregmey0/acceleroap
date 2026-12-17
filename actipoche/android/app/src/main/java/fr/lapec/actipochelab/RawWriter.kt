package fr.lapec.actipochelab

import java.io.BufferedWriter
import java.io.File
import java.io.FileOutputStream
import java.io.OutputStreamWriter
import java.time.Instant
import java.time.ZoneId
import java.time.temporal.ChronoUnit
import java.util.zip.GZIPOutputStream

/**
 * Écrit le signal brut en mg, un fichier .csv.gz par heure (heure locale) :
 *   # acceleroap raw v1 t0_ms=<t0> unites=mg
 *   t_ms,x,y,z            (t_ms relatif à t0)
 * Le flux gzip est vidé toutes les 5 s : en cas d'arrêt brutal, on ne perd
 * que les dernières secondes.
 */
class RawWriter(private val root: File, private val zone: ZoneId) {
    private var writer: BufferedWriter? = null
    private var t0 = 0L
    private var hourEnd = 0L
    private var lastFlush = 0L
    val files = ArrayList<String>()

    fun write(t: Long, xMg: Int, yMg: Int, zMg: Int) {
        if (writer == null || t >= hourEnd) open(t)
        val w = writer ?: return
        w.write((t - t0).toString())
        w.write(','.code); w.write(xMg.toString())
        w.write(','.code); w.write(yMg.toString())
        w.write(','.code); w.write(zMg.toString())
        w.write('\n'.code)
        if (t - lastFlush > 5000) {
            w.flush()
            lastFlush = t
        }
    }

    private fun open(t: Long) {
        close()
        val zdt = Instant.ofEpochMilli(t).atZone(zone)
        val date = zdt.toLocalDate().toString()
        val dayDir = File(root, date).apply { mkdirs() }
        hourEnd = zdt.truncatedTo(ChronoUnit.HOURS).plusHours(1).toInstant().toEpochMilli()
        t0 = t
        val name = "raw_$t.csv.gz"
        val gz = GZIPOutputStream(FileOutputStream(File(dayDir, name)), 65536, true)
        val w = BufferedWriter(OutputStreamWriter(gz, Charsets.UTF_8), 65536)
        w.write("# acceleroap raw v1 t0_ms=$t unites=mg\n")
        w.write("t_ms,x,y,z\n")
        writer = w
        files.add("$date/$name")
        lastFlush = t
    }

    fun close() {
        try {
            writer?.flush()
            writer?.close()
        } catch (_: Exception) {
        }
        writer = null
    }
}
