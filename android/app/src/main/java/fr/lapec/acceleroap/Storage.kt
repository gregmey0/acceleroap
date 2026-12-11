package fr.lapec.acceleroap

import android.content.Context
import android.hardware.Sensor
import android.os.Build
import org.json.JSONArray
import org.json.JSONObject
import java.io.File
import java.io.FileOutputStream
import java.time.Instant
import java.time.ZoneId
import java.time.ZonedDateTime
import java.time.format.DateTimeFormatter
import java.util.zip.ZipEntry
import java.util.zip.ZipOutputStream

/**
 * Organisation des fichiers sur le téléphone (dossier de l'appli, visible en
 * USB sous Android/data/fr.lapec.acceleroap/files/donnees) :
 *
 *   donnees/AAAA-MM-JJ/raw_<t0>.csv.gz     signal brut
 *   donnees/AAAA-MM-JJ/epochs_60s.csv      calculs par minute
 *   donnees/AAAA-MM-JJ/pas_compteur.csv    podomètre du téléphone (cumul)
 *   donnees/AAAA-MM-JJ/session_<t>.json    description de chaque enregistrement
 */
class Storage(private val context: Context) {
    val root: File = File(context.getExternalFilesDir(null) ?: context.filesDir, "donnees").apply { mkdirs() }

    fun dayDir(date: String): File = File(root, date).apply { mkdirs() }

    fun dateOf(tMs: Long, zone: ZoneId = ZoneId.systemDefault()): String =
        Instant.ofEpochMilli(tMs).atZone(zone).toLocalDate().toString()

    fun appendEpoch(r: MinuteRecord, zone: ZoneId) {
        val f = File(dayDir(dateOf(r.startMs, zone)), "epochs_60s.csv")
        val newFile = !f.exists()
        f.appendText((if (newFile) MinuteRecord.HEADER + "\n" else "") + r.toCsv() + "\n")
    }

    fun appendHwSteps(tMs: Long, cumul: Double, zone: ZoneId) {
        val f = File(dayDir(dateOf(tMs, zone)), "pas_compteur.csv")
        val newFile = !f.exists()
        f.appendText((if (newFile) "t_ms,cumul\n" else "") + "$tMs,${cumul.toLong()}\n")
    }

    fun readEpochs(date: String): List<MinuteRecord> {
        val f = File(File(root, date), "epochs_60s.csv")
        if (!f.exists()) return emptyList()
        return f.readLines().drop(1).mapNotNull { MinuteRecord.fromCsv(it) }
    }

    fun listDays(): List<String> =
        root.listFiles()?.filter { it.isDirectory && DATE.matches(it.name) }?.map { it.name }
            ?.sortedDescending() ?: emptyList()

    fun daySizeBytes(date: String): Long =
        File(root, date).listFiles()?.sumOf { it.length() } ?: 0L

    fun writeSession(startMs: Long, json: JSONObject, zone: ZoneId) {
        File(dayDir(dateOf(startMs, zone)), "session_$startMs.json").writeText(json.toString(2))
    }

    fun deleteDays(days: Collection<String>) {
        for (d in days) File(root, d).deleteRecursively()
    }

    private fun metaJson(prefs: Prefs, sensor: Sensor?): JSONObject {
        val version = try {
            context.packageManager.getPackageInfo(context.packageName, 0).versionName ?: ""
        } catch (e: Exception) {
            ""
        }
        return JSONObject().apply {
            put("format_version", 1)
            put("appli", "AccéléroAP")
            put("appli_version", version)
            put("plateforme", "android")
            put("fabricant", Build.MANUFACTURER)
            put("modele", Build.MODEL)
            put("version_os", Build.VERSION.RELEASE)
            put("participant", prefs.participant)
            put("emplacement_telephone", prefs.placement)
            put("fuseau", ZoneId.systemDefault().id)
            put("unites", "mg")
            put("convention_axes", "android")
            put("frequence_demandee_hz", 50)
            if (sensor != null) put("capteur", sensorJson(sensor))
            put("export_le", ZonedDateTime.now().format(DateTimeFormatter.ISO_OFFSET_DATE_TIME))
        }
    }

    /** Crée l'archive d'export (dans le cache) et renvoie le fichier. */
    fun export(prefs: Prefs, days: List<String>, sensor: Sensor?): File {
        val dir = File(context.cacheDir, "exports").apply { mkdirs() }
        dir.listFiles()?.forEach { it.delete() }
        val pid = prefs.participant.ifBlank { "sans_identifiant" }
            .replace(Regex("[^A-Za-z0-9_-]"), "_")
        val sorted = days.sorted()
        val name = "AcceleroAP_${pid}_${sorted.firstOrNull() ?: ""}_${sorted.lastOrNull() ?: ""}.zip"
        val out = File(dir, name)
        val rootName = "AcceleroAP_$pid"
        ZipOutputStream(FileOutputStream(out)).use { zip ->
            zip.putNextEntry(ZipEntry("$rootName/meta.json"))
            zip.write(metaJson(prefs, sensor).toString(2).toByteArray(Charsets.UTF_8))
            zip.closeEntry()
            for (d in sorted) {
                val files = File(root, d).listFiles() ?: continue
                for (f in files.sortedBy { it.name }) {
                    if (!f.isFile) continue
                    val entry = ZipEntry("$rootName/$d/${f.name}")
                    if (f.name.endsWith(".gz")) {
                        // déjà compressé : on stocke tel quel (plus rapide)
                        entry.method = ZipEntry.STORED
                        entry.size = f.length()
                        entry.compressedSize = f.length()
                        entry.crc = crc32(f)
                    }
                    zip.putNextEntry(entry)
                    f.inputStream().use { it.copyTo(zip) }
                    zip.closeEntry()
                }
            }
        }
        return out
    }

    private fun crc32(f: File): Long {
        val crc = java.util.zip.CRC32()
        f.inputStream().use { input ->
            val buf = ByteArray(65536)
            while (true) {
                val n = input.read(buf)
                if (n < 0) break
                crc.update(buf, 0, n)
            }
        }
        return crc.value
    }

    companion object {
        val DATE = Regex("""\d{4}-\d{2}-\d{2}""")

        fun sensorJson(s: Sensor): JSONObject = JSONObject().apply {
            put("nom", s.name)
            put("fabricant", s.vendor)
            put("reveil", s.isWakeUpSensor)
            put("resolution_mg", s.resolution / 9.80665 * 1000.0)
            put("plage_g", s.maximumRange / 9.80665)
            put("delai_min_us", s.minDelay)
            put("fifo_max", s.fifoMaxEventCount)
        }

        fun sessionJson(startMs: Long, endMs: Long?, sensor: Sensor?, wakeLock: Boolean,
                        files: List<String>, clockOffsetMs: Long): JSONObject = JSONObject().apply {
            put("debut_ms", startMs)
            put("fin_ms", endMs ?: JSONObject.NULL)
            put("frequence_demandee_hz", 50)
            put("verrou_reveil", wakeLock)
            put("decalage_horloge_ms", clockOffsetMs)
            if (sensor != null) put("capteur", sensorJson(sensor))
            put("fichiers", JSONArray(files))
        }
    }
}
