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
 *   donnees/AAAA-MM-JJ/participant.txt     code de la personne mesurée ce jour-là
 *
 * Le code est noté au moment de la mesure : changer le code dans l'appli n'attribue jamais à une
 * autre personne les journées déjà enregistrées.
 */
class Storage(private val context: Context) {
    val root: File = File(context.getExternalFilesDir(null) ?: context.filesDir, "donnees").apply { mkdirs() }

    fun dayDir(date: String): File = File(root, date).apply { mkdirs() }

    fun dateOf(tMs: Long, zone: ZoneId = ZoneId.systemDefault()): String =
        Instant.ofEpochMilli(tMs).atZone(zone).toLocalDate().toString()

    fun appendEpoch(r: MinuteRecord, zone: ZoneId) {
        val f = File(dayDir(dateOf(r.startMs, zone)), "epochs_60s.csv")
        // un fichier commencé par une version antérieure garde ses colonnes
        val header = if (f.exists()) f.bufferedReader().use { it.readLine() } else null
        f.appendText((if (header == null) MinuteRecord.HEADER + "\n" else "") + r.toCsv(sd = header == null || header == MinuteRecord.HEADER) + "\n")
    }

    /** Taille du fichier des minutes : change à chaque nouvelle minute. */
    fun epochsBytes(date: String): Long = File(File(root, date), "epochs_60s.csv").length()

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

    /** Code de la personne mesurée ce jour-là, null si la journée n'en a pas encore. */
    fun dayParticipant(date: String): String? {
        val dir = File(root, date)
        File(dir, OWNER).takeIf { it.exists() }?.readText()?.trim()?.ifBlank { null }?.let { return it }
        return dir.listFiles()?.filter { it.name.startsWith("session_") }?.firstNotNullOfOrNull { f ->
            try { JSONObject(f.readText()).optString("participant", "").ifBlank { null } } catch (_: Exception) { null }
        }
    }

    /** Attache la journée à une personne ; sans effet si c'est déjà fait. */
    fun bindDay(date: String, participant: String) {
        val f = File(dayDir(date), OWNER)
        if (!f.exists() && participant.isNotBlank()) f.writeText(participant)
    }

    /** Dernière écriture de mesures dans la journée. */
    fun lastDataMs(date: String): Long =
        File(root, date).listFiles()?.filter { it.name != OWNER }?.maxOfOrNull { it.lastModified() } ?: 0L

    fun daySizeBytes(date: String): Long =
        File(root, date).listFiles()?.sumOf { it.length() } ?: 0L

    fun writeSession(startMs: Long, json: JSONObject, zone: ZoneId) {
        File(dayDir(dateOf(startMs, zone)), "session_$startMs.json").writeText(json.toString(2))
    }

    fun deleteDays(days: Collection<String>) {
        for (d in days) File(root, d).deleteRecursively()
    }

    private fun metaJson(prefs: Prefs, sensor: Sensor?, participant: String): JSONObject {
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
            put("participant", participant)
            put("emplacement_telephone", prefs.placement)
            put("fuseau", ZoneId.systemDefault().id)
            put("unites", "mg")
            put("convention_axes", "android")
            put("frequence_demandee_hz", 50)
            if (sensor != null) put("capteur", sensorJson(sensor))
            put("etat_telephone", DeviceCheck.statusJson(context, prefs))
            put("export_le", ZonedDateTime.now().format(DateTimeFormatter.ISO_OFFSET_DATE_TIME))
        }
    }

    /** Crée l'archive d'export (dans le cache) et renvoie le fichier. */
    fun export(prefs: Prefs, days: List<String>, sensor: Sensor?): File {
        val dir = File(context.cacheDir, "exports").apply { mkdirs() }
        dir.listFiles()?.forEach { it.delete() }
        val sorted = days.sorted()
        val pid = sorted.map { Uploader.safeId(dayParticipant(it) ?: prefs.participant) }.distinct().singleOrNull() ?: "plusieurs"
        val name = "AcceleroAP_${pid}_${sorted.firstOrNull() ?: ""}_${sorted.lastOrNull() ?: ""}.zip"
        val out = File(dir, name)
        buildZip(prefs, sorted, sensor, out)
        return out
    }

    /**
     * Écrit dans `out` l'archive des jours demandés : pour chaque personne mesurée, un dossier
     * avec son meta.json et ses jours.
     */
    fun buildZip(prefs: Prefs, days: List<String>, sensor: Sensor?, out: File) {
        ZipOutputStream(FileOutputStream(out)).use { zip ->
            for ((participant, owned) in days.sorted().groupBy { dayParticipant(it) ?: prefs.participant }) {
                val rootName = "AcceleroAP_${Uploader.safeId(participant)}"
                zip.putNextEntry(ZipEntry("$rootName/meta.json"))
                zip.write(metaJson(prefs, sensor, participant).toString(2).toByteArray(Charsets.UTF_8))
                zip.closeEntry()
                for (d in owned) for (f in File(root, d).listFiles()?.sortedBy { it.name } ?: emptyList()) {
                    if (!f.isFile || f.name == OWNER) continue
                    val entry = ZipEntry("$rootName/$d/${f.name}")
                    // fichier .gz en cours d'écriture : on fige sa taille au moment de la lecture
                    val bytes = f.readBytes()
                    if (f.name.endsWith(".gz")) {
                        // déjà compressé : stocké tel quel (plus rapide)
                        val crc = java.util.zip.CRC32()
                        crc.update(bytes)
                        entry.method = ZipEntry.STORED
                        entry.size = bytes.size.toLong()
                        entry.compressedSize = bytes.size.toLong()
                        entry.crc = crc.value
                    }
                    zip.putNextEntry(entry)
                    zip.write(bytes)
                    zip.closeEntry()
                }
            }
        }
    }

    companion object {
        private const val OWNER = "participant.txt"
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
                        files: List<String>, clockOffsetMs: Long,
                        extra: JSONObject? = null): JSONObject = JSONObject().apply {
            put("debut_ms", startMs)
            put("fin_ms", endMs ?: JSONObject.NULL)
            put("frequence_demandee_hz", 50)
            put("verrou_reveil", wakeLock)
            put("decalage_horloge_ms", clockOffsetMs)
            if (sensor != null) put("capteur", sensorJson(sensor))
            put("fichiers", JSONArray(files))
            // état du téléphone, couverture, relances (fiabilité de l'enregistrement)
            if (extra != null) for (k in extra.keys()) put(k, extra.get(k))
        }
    }
}
