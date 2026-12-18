package fr.lapec.trailpoche

import android.content.Context
import android.content.Intent
import android.os.Build
import androidx.core.content.FileProvider
import org.json.JSONArray
import org.json.JSONObject
import java.io.BufferedWriter
import java.io.File
import java.io.FileInputStream
import java.io.FileOutputStream
import java.io.OutputStreamWriter
import java.time.Instant
import java.time.ZoneId
import java.time.format.DateTimeFormatter
import java.util.zip.Deflater
import java.util.zip.GZIPOutputStream
import java.util.zip.ZipEntry
import java.util.zip.ZipOutputStream

/** Réglages de l'appli. */
class Prefs(ctx: Context) {
    private val sp = ctx.getSharedPreferences("trailpoche", Context.MODE_PRIVATE)
    var emplacement: String
        get() = sp.getString("emplacement", "poche_arriere") ?: "poche_arriere"
        set(v) = sp.edit().putString("emplacement", v).apply()
    var accHz: Int
        get() = sp.getInt("acc_hz", 100)
        set(v) = sp.edit().putInt("acc_hz", v).apply()
    /** 0 = GPS coupé (on couplera le GPX de la montre au PC). */
    var gpsIntervalleS: Int
        get() = sp.getInt("gps_s", 1)
        set(v) = sp.edit().putInt("gps_s", v).apply()
    var baroHz: Int
        get() = sp.getInt("baro_hz", 25)
        set(v) = sp.edit().putInt("baro_hz", v).apply()
    /** Sortie en cours (dossier), pour reprendre si le système a fermé l'appli. */
    var sortieEnCours: String
        get() = sp.getString("en_cours", "") ?: ""
        set(v) = sp.edit().putString("en_cours", v).apply()
    var debutEnCours: Long
        get() = sp.getLong("debut_en_cours", 0L)
        set(v) = sp.edit().putLong("debut_en_cours", v).apply()
}

/**
 * Fichier CSV compressé (gzip) écrit au fil de l'eau :
 *   # trailpoche <type> v1 t0_ms=<t0> …
 *   en-tête
 *   t_ms relatif à t0, valeurs…
 * Le flux est vidé toutes les 5 s : un arrêt brutal ne fait perdre que quelques secondes
 * (le moteur d'analyse lit un fichier tronqué jusqu'à la coupure). Avec rotationHoraire,
 * un nouveau fichier est ouvert chaque heure.
 */
class FichierCsvGz(
    private val dossier: File,
    private val type: String,
    private val enTete: String,
    private val infos: String,
    private val rotationHoraire: Boolean,
) {
    private var w: BufferedWriter? = null
    private var t0 = 0L
    private var finFichier = Long.MAX_VALUE
    private var dernierVidage = 0L
    private val sb = StringBuilder(128)
    val fichiers = ArrayList<String>()

    @Synchronized
    fun ecrire(t: Long, valeurs: String) {
        if (w == null || t >= finFichier) ouvrir(t)
        val out = w ?: return
        sb.setLength(0)
        sb.append(t - t0).append(',').append(valeurs).append('\n')
        out.write(sb.toString())
        if (t - dernierVidage > 5000) {
            out.flush()
            dernierVidage = t
        }
    }

    private fun ouvrir(t: Long) {
        fermer()
        t0 = t
        finFichier = if (rotationHoraire) t + 3_600_000L else Long.MAX_VALUE
        val nom = "${type}_$t.csv.gz"
        val gz = GZIPOutputStream(FileOutputStream(File(dossier, nom)), 65536, true)
        val out = BufferedWriter(OutputStreamWriter(gz, Charsets.UTF_8), 65536)
        out.write("# trailpoche $type v1 t0_ms=$t $infos\n")
        out.write(enTete + "\n")
        w = out
        fichiers.add(nom)
        dernierVidage = t
    }

    @Synchronized
    fun vider() { try { w?.flush() } catch (_: Exception) {} }

    @Synchronized
    fun fermer() {
        try { w?.flush(); w?.close() } catch (_: Exception) {}
        w = null
    }
}

data class ResumeSortie(
    val id: String,
    val debutMs: Long,
    val finMs: Long,
    val distance: Double,
    val dplus: Double,
    val dmoins: Double,
    val emplacement: String,
    val tailleOctets: Long,
    val enCours: Boolean,
)

/** Les sorties sont rangées dans Android/data/fr.lapec.trailpoche/files/sorties/<id>/. */
object Sorties {
    private val FMT_ID = DateTimeFormatter.ofPattern("yyyyMMdd-HHmmss").withZone(ZoneId.systemDefault())

    fun racine(ctx: Context): File =
        File(ctx.getExternalFilesDir(null) ?: ctx.filesDir, "sorties").apply { mkdirs() }

    fun nouvelId(t: Long): String = FMT_ID.format(Instant.ofEpochMilli(t))

    fun dossier(ctx: Context, id: String): File {
        val d = File(racine(ctx), id)
        require(d.canonicalPath.startsWith(racine(ctx).canonicalPath + File.separator)) { "identifiant invalide" }
        return d
    }

    fun fichiers(ctx: Context, id: String): List<String> =
        dossier(ctx, id).listFiles()?.filter { it.isFile && (it.name.endsWith(".csv.gz") || it.name == "session.json") }
            ?.map { it.name }?.sorted() ?: emptyList()

    fun lireSession(ctx: Context, id: String): JSONObject? = try {
        JSONObject(File(dossier(ctx, id), "session.json").readText())
    } catch (_: Exception) { null }

    fun ecrireSession(ctx: Context, id: String, json: JSONObject) {
        val d = dossier(ctx, id).apply { mkdirs() }
        val tmp = File(d, "session.json.tmp")
        tmp.writeText(json.toString(1))
        tmp.renameTo(File(d, "session.json"))
    }

    fun liste(ctx: Context, enCours: String): List<ResumeSortie> =
        (racine(ctx).listFiles()?.filter { it.isDirectory } ?: emptyList()).mapNotNull { d ->
            val j = lireSession(ctx, d.name)
            val r = j?.optJSONObject("resume")
            ResumeSortie(
                id = d.name,
                debutMs = j?.optLong("debut_ms", d.lastModified()) ?: d.lastModified(),
                finMs = j?.optLong("fin_ms", 0L) ?: 0L,
                distance = r?.optDouble("distance_m", Double.NaN) ?: Double.NaN,
                dplus = r?.optDouble("dplus_m", Double.NaN) ?: Double.NaN,
                dmoins = r?.optDouble("dmoins_m", Double.NaN) ?: Double.NaN,
                emplacement = j?.optString("emplacement", "") ?: "",
                tailleOctets = d.listFiles()?.sumOf { it.length() } ?: 0L,
                enCours = d.name == enCours,
            )
        }.sortedByDescending { it.debutMs }

    fun supprimer(ctx: Context, id: String) { dossier(ctx, id).deleteRecursively() }

    /** ZIP de la sortie dans le cache, prêt à partager. */
    fun zip(ctx: Context, id: String): File {
        val dir = File(ctx.cacheDir, "exports").apply { mkdirs() }
        dir.listFiles()?.forEach { if (it.name.endsWith(".zip")) it.delete() }
        val out = File(dir, "TrailPoche_$id.zip")
        ZipOutputStream(FileOutputStream(out)).use { z ->
            z.setLevel(Deflater.BEST_SPEED)
            for (nom in fichiers(ctx, id)) {
                z.putNextEntry(ZipEntry(nom))
                FileInputStream(File(dossier(ctx, id), nom)).use { it.copyTo(z, 65536) }
                z.closeEntry()
            }
        }
        return out
    }

    fun partager(ctx: Context, f: File, type: String, titre: String) {
        val uri = FileProvider.getUriForFile(ctx, ctx.packageName + ".fileprovider", f)
        val envoi = Intent(Intent.ACTION_SEND).apply {
            this.type = type
            putExtra(Intent.EXTRA_STREAM, uri)
            putExtra(Intent.EXTRA_SUBJECT, f.name)
            addFlags(Intent.FLAG_GRANT_READ_URI_PERMISSION)
        }
        ctx.startActivity(Intent.createChooser(envoi, titre).addFlags(Intent.FLAG_ACTIVITY_NEW_TASK))
    }

    fun appareilJson(): JSONObject = JSONObject().apply {
        put("fabricant", Build.MANUFACTURER)
        put("modele", Build.MODEL)
        put("android", Build.VERSION.SDK_INT)
    }

    fun tableau(l: List<String>): JSONArray = JSONArray().apply { l.forEach { put(it) } }
}
