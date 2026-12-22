package fr.lapec.acceleroap

import android.content.Context
import android.hardware.Sensor
import android.hardware.SensorManager
import android.util.Base64
import androidx.work.BackoffPolicy
import androidx.work.Constraints
import androidx.work.CoroutineWorker
import androidx.work.ExistingWorkPolicy
import androidx.work.NetworkType
import androidx.work.OneTimeWorkRequestBuilder
import androidx.work.WorkManager
import androidx.work.WorkerParameters
import kotlinx.coroutines.Dispatchers
import kotlinx.coroutines.withContext
import java.io.File
import java.io.IOException
import java.net.HttpURLConnection
import java.net.URL
import java.net.URLEncoder
import java.time.Instant
import java.time.LocalDate
import java.time.ZoneId
import java.time.format.DateTimeFormatter
import java.util.concurrent.TimeUnit

/** Résultat d'un envoi. */
sealed class UploadOutcome {
    object Ok : UploadOutcome()
    /** Problème de réglage (lien, mot de passe) : inutile de réessayer. */
    data class Fatal(val message: String) : UploadOutcome()
    /** Problème passager (réseau, serveur) : on réessaiera. */
    data class Transient(val message: String) : UploadOutcome()
}

/**
 * Envoi vers un lien de partage Nextcloud en mode « dépôt de fichiers »
 * (les participants peuvent déposer mais ne voient rien du dossier).
 *  - Nextcloud ≥ 29 : PUT /public.php/dav/files/<jeton>/<fichier>
 *    (authentification « anonymous » + mot de passe du partage s'il y en a un) ;
 *  - versions plus anciennes : PUT /public.php/webdav/<fichier> (jeton + mot de passe).
 */
object Uploader {
    data class Share(val base: String, val token: String)

    private val SHARE = Regex("""^(https://[^?#]+?)(?:/index\.php)?/s/([A-Za-z0-9]+)(?:[/?#].*)?$""")

    fun parseShare(url: String): Share? {
        val m = SHARE.find(url.trim()) ?: return null
        return Share(m.groupValues[1].trimEnd('/'), m.groupValues[2])
    }

    fun upload(file: File, name: String, share: Share, password: String): UploadOutcome {
        val enc = URLEncoder.encode(name, "UTF-8").replace("+", "%20")
        val first = put("${share.base}/public.php/dav/files/${share.token}/$enc", file,
            "anonymous", password, password.isNotEmpty())
        if (first in 200..299) return UploadOutcome.Ok
        if (first == 404 || first == 405 || first == 501) {
            // serveur plus ancien : ancienne adresse WebDAV publique
            val second = put("${share.base}/public.php/webdav/$enc", file, share.token, password, true)
            if (second in 200..299) return UploadOutcome.Ok
            return classify(second)
        }
        return classify(first)
    }

    private fun classify(code: Int): UploadOutcome = when {
        code == -1 -> UploadOutcome.Transient("pas de connexion au serveur")
        code == 401 || code == 403 -> UploadOutcome.Fatal("le serveur refuse le dépôt (mot de passe du lien changé, ou dépôt non autorisé)")
        code == 404 -> UploadOutcome.Fatal("le lien d'envoi n'existe plus (expiré ou supprimé)")
        code == 413 -> UploadOutcome.Fatal("fichier refusé par le serveur (trop volumineux)")
        code == 507 -> UploadOutcome.Fatal("espace de stockage plein")
        code >= 500 -> UploadOutcome.Transient("erreur du serveur ($code)")
        else -> UploadOutcome.Fatal("réponse inattendue du serveur ($code)")
    }

    private fun put(url: String, file: File, user: String, password: String, auth: Boolean): Int {
        var c: HttpURLConnection? = null
        return try {
            c = URL(url).openConnection() as HttpURLConnection
            c.requestMethod = "PUT"
            c.doOutput = true
            c.connectTimeout = 20_000
            c.readTimeout = 180_000
            c.setFixedLengthStreamingMode(file.length())
            c.setRequestProperty("Content-Type", "application/octet-stream")
            c.setRequestProperty("X-Requested-With", "XMLHttpRequest")
            if (auth) {
                val token = Base64.encodeToString("$user:$password".toByteArray(Charsets.UTF_8), Base64.NO_WRAP)
                c.setRequestProperty("Authorization", "Basic $token")
            }
            file.inputStream().use { input -> c.outputStream.use { input.copyTo(it) } }
            c.responseCode
        } catch (e: IOException) {
            -1
        } finally {
            c?.disconnect()
        }
    }

    /** Envoie un petit fichier texte pour vérifier le lien et le mot de passe. */
    fun test(context: Context, prefs: Prefs): UploadOutcome {
        val share = parseShare(prefs.dropUrl)
            ?: return UploadOutcome.Fatal("lien invalide : il doit ressembler à https://…/s/AbCd1234")
        val stamp = DateTimeFormatter.ofPattern("yyyyMMdd-HHmmss").format(
            Instant.now().atZone(ZoneId.systemDefault()))
        val name = "test_connexion_${safeId(prefs.participant)}_$stamp.txt"
        val f = File(context.cacheDir, name)
        f.writeText("Test de connexion AccéléroAP – participant ${prefs.participant} – $stamp\n")
        return try {
            upload(f, name, share, prefs.dropPassword)
        } finally {
            f.delete()
        }
    }

    fun safeId(id: String): String = id.ifBlank { "sans_identifiant" }.replace(Regex("[^A-Za-z0-9_-]"), "_")
}

/** File d'attente des envois (WorkManager : réessaie seul quand le réseau revient). */
object UploadQueue {
    private const val WORK = "envoi-acceleroap"

    fun enqueue(context: Context, days: Collection<String>) {
        val prefs = Prefs(context)
        if (Uploader.parseShare(prefs.dropUrl) == null || days.isEmpty()) return
        prefs.pendingDays = prefs.pendingDays + days
        prefs.uploadRefused = false
        launch(context, prefs, ExistingWorkPolicy.APPEND_OR_REPLACE)
    }

    /** À l'ouverture de l'appli : relance un envoi resté en attente (sauf refus du serveur). */
    fun resume(context: Context) {
        val prefs = Prefs(context)
        if (prefs.pendingDays.isEmpty() || prefs.uploadRefused || Uploader.parseShare(prefs.dropUrl) == null) return
        launch(context, prefs, ExistingWorkPolicy.KEEP)
    }

    private fun launch(context: Context, prefs: Prefs, policy: ExistingWorkPolicy) {
        val constraints = Constraints.Builder()
            .setRequiredNetworkType(if (prefs.wifiOnly) NetworkType.UNMETERED else NetworkType.CONNECTED)
            .build()
        val request = OneTimeWorkRequestBuilder<UploadWorker>()
            .setConstraints(constraints)
            .setBackoffCriteria(BackoffPolicy.EXPONENTIAL, 1, TimeUnit.MINUTES)
            .build()
        WorkManager.getInstance(context).enqueueUniqueWork(WORK, policy, request)
    }

    /** Après un enregistrement : jours couverts par la session. */
    fun afterRecording(context: Context, startMs: Long, endMs: Long) {
        val prefs = Prefs(context)
        if (!prefs.autoUpload) return
        val zone = ZoneId.systemDefault()
        var d = Instant.ofEpochMilli(startMs).atZone(zone).toLocalDate()
        val last = Instant.ofEpochMilli(endMs).atZone(zone).toLocalDate()
        val days = ArrayList<String>()
        while (!d.isAfter(last)) {
            days.add(d.toString()); d = d.plusDays(1)
        }
        enqueue(context, days)
    }
}

class UploadWorker(context: Context, params: WorkerParameters) : CoroutineWorker(context, params) {
    override suspend fun doWork(): Result = withContext(Dispatchers.IO) {
        val ctx = applicationContext
        val prefs = Prefs(ctx)
        val storage = Storage(ctx)
        val share = Uploader.parseShare(prefs.dropUrl) ?: return@withContext Result.failure()
        val sm = ctx.getSystemService(Context.SENSOR_SERVICE) as SensorManager
        val sensor: Sensor? = sm.getDefaultSensor(Sensor.TYPE_ACCELEROMETER)
        val dir = File(ctx.cacheDir, "envois").apply { mkdirs() }
        var retry = false
        for (date in prefs.pendingDays.sorted()) {
            if (!File(storage.root, date).isDirectory) {
                prefs.pendingDays = prefs.pendingDays - date
                continue
            }
            val stamp = DateTimeFormatter.ofPattern("yyyyMMdd-HHmmss").format(
                Instant.now().atZone(ZoneId.systemDefault()))
            val name = "AcceleroAP_${Uploader.safeId(storage.dayParticipant(date) ?: prefs.participant)}_${date}_$stamp.zip"
            // ce qui sera écrit après cet instant n'est pas dans l'archive
            val preparedAt = System.currentTimeMillis()
            val file = File(dir, name)
            val outcome = try {
                storage.buildZip(prefs, listOf(date), sensor, file)
                Uploader.upload(file, name, share, prefs.dropPassword)
            } catch (e: Exception) {
                UploadOutcome.Transient("préparation de l'archive : ${e.message}")
            } finally {
                file.delete()
            }
            when (outcome) {
                is UploadOutcome.Ok -> {
                    prefs.markSent(date, preparedAt)
                    prefs.lastUploadError = ""
                    prefs.uploadRefused = false
                }
                is UploadOutcome.Fatal -> {
                    prefs.lastUploadError = outcome.message
                    prefs.uploadRefused = true
                    return@withContext Result.failure()
                }
                is UploadOutcome.Transient -> {
                    prefs.lastUploadError = outcome.message
                    retry = true
                }
            }
        }
        if (retry) Result.retry() else Result.success()
    }
}

/** Date du jour au format AAAA-MM-JJ. */
fun todayString(): String = LocalDate.now().toString()
