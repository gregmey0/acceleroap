package fr.lapec.actipochelab

import android.app.ActivityManager
import android.app.AlarmManager
import android.app.PendingIntent
import android.app.usage.UsageStatsManager
import android.content.BroadcastReceiver
import android.content.ComponentName
import android.content.Context
import android.content.Intent
import android.content.pm.PackageManager
import android.net.Uri
import android.os.Build
import android.os.PowerManager
import android.os.SystemClock
import android.provider.Settings
import androidx.core.app.NotificationManagerCompat
import androidx.core.content.ContextCompat
import org.json.JSONArray
import org.json.JSONObject

/*
 * Fiabilité de l'enregistrement sur les téléphones des différentes marques :
 *  - contrôles automatiques de l'état du téléphone (optimisation de batterie, économie d'énergie…) ;
 *  - réglages propres à chaque marque, que l'appli ne peut pas vérifier (liste à cocher) ;
 *  - mesure de la couverture (part du temps où des mesures arrivent) ;
 *  - alarme de contrôle qui relance le capteur ou l'enregistrement.
 */

// ----------------------------------------------------------------------------- état du téléphone
object DeviceCheck {

    fun ignoringBatteryOptimizations(ctx: Context): Boolean {
        val pm = ctx.getSystemService(Context.POWER_SERVICE) as PowerManager
        return pm.isIgnoringBatteryOptimizations(ctx.packageName)
    }

    fun powerSaveMode(ctx: Context): Boolean {
        val pm = ctx.getSystemService(Context.POWER_SERVICE) as PowerManager
        return pm.isPowerSaveMode
    }

    /** Restriction « en arrière-plan » posée par l'utilisateur (Android 9+), sinon null. */
    fun backgroundRestricted(ctx: Context): Boolean? =
        if (Build.VERSION.SDK_INT >= 28) {
            (ctx.getSystemService(Context.ACTIVITY_SERVICE) as ActivityManager).isBackgroundRestricted
        } else null

    /** Catégorie de mise en veille de l'appli (Android 9+). */
    fun standbyBucket(ctx: Context): String? {
        if (Build.VERSION.SDK_INT < 28) return null
        val usm = ctx.getSystemService(Context.USAGE_STATS_SERVICE) as UsageStatsManager
        return when (val b = usm.appStandbyBucket) {
            UsageStatsManager.STANDBY_BUCKET_ACTIVE -> "active"
            UsageStatsManager.STANDBY_BUCKET_WORKING_SET -> "working_set"
            UsageStatsManager.STANDBY_BUCKET_FREQUENT -> "frequent"
            UsageStatsManager.STANDBY_BUCKET_RARE -> "rare"
            45 -> "restricted"
            else -> b.toString()
        }
    }

    fun notificationsEnabled(ctx: Context): Boolean =
        NotificationManagerCompat.from(ctx).areNotificationsEnabled()

    fun activityRecognitionGranted(ctx: Context): Boolean =
        Build.VERSION.SDK_INT < 29 || ContextCompat.checkSelfPermission(
            ctx, android.Manifest.permission.ACTIVITY_RECOGNITION) == PackageManager.PERMISSION_GRANTED

    /** Fenêtre système « Autoriser l'appli à toujours s'exécuter en arrière-plan ? » (un geste). */
    fun requestIgnoreBatteryOptimizations(ctx: Context) {
        val tries = listOf(
            Intent(Settings.ACTION_REQUEST_IGNORE_BATTERY_OPTIMIZATIONS,
                Uri.parse("package:${ctx.packageName}")),
            Intent(Settings.ACTION_IGNORE_BATTERY_OPTIMIZATION_SETTINGS),
            appDetails(ctx),
        )
        Brand.startFirst(ctx, tries)
    }

    fun appDetails(ctx: Context): Intent =
        Intent(Settings.ACTION_APPLICATION_DETAILS_SETTINGS, Uri.fromParts("package", ctx.packageName, null))

    fun notificationSettings(ctx: Context): Intent =
        if (Build.VERSION.SDK_INT >= 26) {
            Intent(Settings.ACTION_APP_NOTIFICATION_SETTINGS)
                .putExtra(Settings.EXTRA_APP_PACKAGE, ctx.packageName)
        } else appDetails(ctx)

    /** Tout ce qui peut être vérifié automatiquement, pour l'archive (traçabilité). */
    fun statusJson(ctx: Context, prefs: Prefs): JSONObject = JSONObject().apply {
        put("optimisation_batterie_retiree", ignoringBatteryOptimizations(ctx))
        put("economie_energie_active", powerSaveMode(ctx))
        backgroundRestricted(ctx)?.let { put("restriction_arriere_plan", it) }
        standbyBucket(ctx)?.let { put("categorie_veille", it) }
        put("notifications_autorisees", notificationsEnabled(ctx))
        put("podometre_autorise", activityRecognitionGranted(ctx))
        put("famille_marque", Brand.family())
        put("reglages_marque_coches", JSONArray(Brand.steps().filter { it.id in prefs.setupDone }.map { it.id }))
        put("reglages_marque_total", Brand.steps().size)
        if (prefs.lastTestEndMs > 0) put("dernier_test", prefs.lastTestJson())
    }
}

// ----------------------------------------------------------------------------- réglages par marque
data class BrandStep(
    val id: String,
    val title: String,
    val detail: String,
    /** Écrans à essayer dans l'ordre (le premier qui s'ouvre) ; vide = pas de raccourci. */
    val screens: (Context) -> List<Intent> = { emptyList() },
)

object Brand {

    fun family(): String {
        val m = (Build.MANUFACTURER + " " + Build.BRAND).lowercase()
        return when {
            "samsung" in m -> "samsung"
            "xiaomi" in m || "redmi" in m || "poco" in m -> "xiaomi"
            "honor" in m -> "honor"
            "huawei" in m -> "huawei"
            "oneplus" in m -> "oneplus"
            "oppo" in m -> "oppo"
            "realme" in m -> "realme"
            "vivo" in m || "iqoo" in m -> "vivo"
            "google" in m -> "google"
            "motorola" in m || "lenovo" in m -> "motorola"
            "sony" in m -> "sony"
            "nothing" in m -> "nothing"
            else -> "autre"
        }
    }

    fun label(): String = when (family()) {
        "samsung" -> "Samsung"
        "xiaomi" -> "Xiaomi / Redmi / POCO"
        "honor" -> "Honor"
        "huawei" -> "Huawei"
        "oneplus" -> "OnePlus"
        "oppo" -> "Oppo"
        "realme" -> "Realme"
        "vivo" -> "Vivo"
        "google" -> "Google Pixel"
        "motorola" -> "Motorola"
        "sony" -> "Sony"
        "nothing" -> "Nothing"
        else -> Build.MANUFACTURER.replaceFirstChar { it.uppercase() }
    }

    private fun cmp(pkg: String, cls: String): Intent =
        Intent().setComponent(ComponentName(pkg, cls)).addFlags(Intent.FLAG_ACTIVITY_NEW_TASK)

    private val lockRecents = BrandStep(
        "recents",
        "Appli verrouillée dans les applis récentes",
        "Ouvrez l'écran des applis récentes, puis verrouillez l'aperçu d'AccéléroAP " +
            "(glisser vers le bas, ou appui long puis cadenas / « Garder ouvert »).",
    )

    fun steps(): List<BrandStep> = when (family()) {
        "samsung" -> listOf(
            BrandStep("samsung_batterie", "Batterie de l'appli : Non restreinte",
                "Infos sur l'appli > Batterie > Non restreinte.") { listOf(DeviceCheck.appDetails(it)) },
            BrandStep("samsung_veille", "Appli jamais en veille",
                "Paramètres > Batterie > Limites d'utilisation en arrière-plan : désactivez « Mettre les " +
                    "applis inutilisées en veille » et ajoutez AccéléroAP aux « Applis jamais en veille ».") {
                listOf(cmp("com.samsung.android.lool", "com.samsung.android.sm.battery.ui.BatteryActivity"),
                    cmp("com.samsung.android.sm", "com.samsung.android.sm.battery.ui.BatteryActivity"),
                    Intent(Intent.ACTION_POWER_USAGE_SUMMARY))
            },
            BrandStep("samsung_adaptative", "Batterie adaptative désactivée",
                "Paramètres > Batterie > Plus de paramètres de batterie > Batterie adaptative.") {
                listOf(Intent(Intent.ACTION_POWER_USAGE_SUMMARY))
            },
            lockRecents,
        )
        "xiaomi" -> listOf(
            BrandStep("xiaomi_autostart", "Démarrage automatique activé",
                "Infos sur l'appli > Démarrage automatique (ou Autorisations > Démarrage automatique).") {
                listOf(cmp("com.miui.securitycenter", "com.miui.permcenter.autostart.AutoStartManagementActivity"),
                    DeviceCheck.appDetails(it))
            },
            BrandStep("xiaomi_economiseur", "Économiseur de batterie : Aucune restriction",
                "Infos sur l'appli > Économiseur de batterie > Aucune restriction.") { c ->
                listOf(cmp("com.miui.powerkeeper", "com.miui.powerkeeper.ui.HiddenAppsConfigActivity")
                    .putExtra("package_name", c.packageName)
                    .putExtra("package_label", "AccéléroAP"),
                    DeviceCheck.appDetails(c))
            },
            lockRecents,
        )
        "honor", "huawei" -> listOf(
            BrandStep("huawei_lancement", "Lancement des applications : gestion manuelle",
                "Paramètres > recherche « Lancement » : désactivez « Gérer automatiquement » pour " +
                    "AccéléroAP, puis activez Lancement automatique, Lancement secondaire et Exécution en " +
                    "arrière-plan.") {
                listOf(cmp("com.hihonor.systemmanager", "com.hihonor.systemmanager.startupmgr.ui.StartupNormalAppListActivity"),
                    cmp("com.huawei.systemmanager", "com.huawei.systemmanager.startupmgr.ui.StartupNormalAppListActivity"),
                    cmp("com.huawei.systemmanager", "com.huawei.systemmanager.appcontrol.activity.StartupAppControlActivity"),
                    cmp("com.huawei.systemmanager", "com.huawei.systemmanager.optimize.process.ProtectActivity"),
                    DeviceCheck.appDetails(it))
            },
            lockRecents,
            BrandStep("huawei_reseau", "Rester connecté pendant la veille (facultatif)",
                "Paramètres > recherche « Rester connecté » : activez-le pour que la journée parte au " +
                    "laboratoire écran éteint."),
        )
        "oppo", "oneplus", "realme" -> listOf(
            BrandStep("coloros_arriere_plan", "Activité en arrière-plan et démarrage automatique autorisés",
                "Infos sur l'appli > Utilisation de la batterie : activez « Autoriser l'activité en " +
                    "arrière-plan » et, s'il existe, « Autoriser le démarrage automatique ».") {
                listOf(DeviceCheck.appDetails(it),
                    cmp("com.coloros.safecenter", "com.coloros.safecenter.permission.startup.StartupAppListActivity"),
                    cmp("com.coloros.safecenter", "com.coloros.safecenter.startupapp.StartupAppListActivity"),
                    cmp("com.oplus.safecenter", "com.oplus.safecenter.permission.startup.StartupAppListActivity"))
            },
            BrandStep("coloros_veille", "Optimisations de veille désactivées",
                "Paramètres > Batterie > recherche « optimisation » : désactivez l'optimisation pendant la " +
                    "veille et l'optimisation avancée ou approfondie si elles existent.") {
                listOf(Intent(Intent.ACTION_POWER_USAGE_SUMMARY))
            },
            lockRecents,
        )
        "vivo" -> listOf(
            BrandStep("vivo_arriere_plan", "Consommation élevée en arrière-plan autorisée",
                "Paramètres > Batterie > recherche « arrière-plan » : autorisez AccéléroAP.") {
                listOf(cmp("com.iqoo.secure", "com.iqoo.secure.ui.phoneoptimize.AddWhiteListActivity"),
                    cmp("com.vivo.permissionmanager", "com.vivo.permissionmanager.activity.BgStartUpManagerActivity"),
                    Intent(Intent.ACTION_POWER_USAGE_SUMMARY))
            },
            BrandStep("vivo_batterie", "Batterie de l'appli : Sans restriction",
                "Infos sur l'appli > Batterie > Sans restriction.") { listOf(DeviceCheck.appDetails(it)) },
            lockRecents,
        )
        else -> buildList {
            add(BrandStep("android_batterie", "Batterie de l'appli : Sans restriction",
                "Infos sur l'appli > Utilisation de la batterie par l'appli : autorisez l'utilisation en " +
                    "arrière-plan et choisissez « Sans restriction ».") { listOf(DeviceCheck.appDetails(it)) })
            add(BrandStep("android_inutilisee", "Appli jamais suspendue",
                "Infos sur l'appli : désactivez « Suspendre l'activité de l'appli si elle n'est pas " +
                    "utilisée ».") { listOf(DeviceCheck.appDetails(it)) })
            if (family() == "sony") add(BrandStep("sony_stamina", "Mode STAMINA désactivé",
                "Paramètres > Batterie : n'activez ni le mode STAMINA ni « Privilégier l'autonomie de la " +
                    "batterie » les jours de mesure.") { listOf(Intent(Intent.ACTION_POWER_USAGE_SUMMARY)) })
        }
    }

    /** Ouvre le premier écran qui existe sur ce téléphone. Renvoie faux si aucun ne s'ouvre. */
    fun startFirst(ctx: Context, intents: List<Intent>): Boolean {
        for (i in intents) {
            try {
                ctx.startActivity(Intent(i).addFlags(Intent.FLAG_ACTIVITY_NEW_TASK))
                return true
            } catch (_: Exception) {
            }
        }
        return false
    }
}

// ----------------------------------------------------------------------------- couverture
/**
 * Part du temps couverte par des mesures : nombre de secondes contenant au moins une
 * mesure, interruptions (> 2 s, > 1 min), et couverture sur la dernière heure.
 */
class Coverage(val startMs: Long) {
    var coveredSec = 0L
    var lastT = startMs
    var gapsOver1Min = 0
    var maxGapMs = 0L
    var gapTotalMs = 0L
    private var lastSec = -1L
    private val perMinute = ArrayDeque<LongArray>() // [minute, secondes couvertes]

    fun onSample(t: Long) {
        if (t > lastT) {
            account(t - lastT)
            lastT = t
        }
        val sec = Math.floorDiv(t, 1000L)
        if (sec != lastSec) {
            lastSec = sec
            coveredSec++
            val minute = Math.floorDiv(sec, 60L)
            val last = perMinute.lastOrNull()
            if (last != null && last[0] == minute) last[1]++ else perMinute.addLast(longArrayOf(minute, 1))
            while (perMinute.size > 61) perMinute.removeFirst()
        }
    }

    private fun account(gap: Long) {
        if (gap > 2000) gapTotalMs += gap
        if (gap > 60_000) gapsOver1Min++
        if (gap > maxGapMs) maxGapMs = gap
    }

    /** À appeler à la fin : compte l'interruption finale éventuelle. */
    fun finish(endMs: Long) {
        if (endMs > lastT) account(endMs - lastT)
        lastT = maxOf(lastT, endMs)
    }

    fun fraction(endMs: Long): Double {
        val dur = (endMs - startMs) / 1000.0
        return if (dur <= 0) 0.0 else (coveredSec / dur).coerceIn(0.0, 1.0)
    }

    /** Part des secondes couvertes sur les 60 dernières minutes (ou depuis le début). */
    fun lastHourFraction(nowMs: Long): Double? {
        val nowMin = Math.floorDiv(nowMs, 60_000L)
        val from = maxOf(nowMin - 59, Math.floorDiv(startMs, 60_000L))
        val elapsedSec = ((nowMs - maxOf(startMs, from * 60_000L)) / 1000.0)
        if (elapsedSec < 60) return null
        val covered = perMinute.filter { it[0] >= from }.sumOf { it[1] }
        return (covered / elapsedSec).coerceIn(0.0, 1.0)
    }

    fun json(endMs: Long): JSONObject = JSONObject().apply {
        put("couverture", Math.round(fraction(endMs) * 1000) / 1000.0)
        put("interruptions_sup_1min", gapsOver1Min)
        put("interruption_max_s", maxGapMs / 1000)
        put("temps_sans_mesure_s", gapTotalMs / 1000)
    }
}

// ----------------------------------------------------------------------------- alarme de contrôle
/**
 * Alarme toutes les ~5 minutes pendant un enregistrement. Elle réveille l'appli si le
 * téléphone l'a mise en pause, relance le capteur s'il ne donne plus rien, et relance
 * l'enregistrement si le système l'a fermé.
 */
object Watchdog {
    const val PERIOD_MS = 5 * 60_000L

    private fun pending(ctx: Context): PendingIntent =
        PendingIntent.getBroadcast(ctx, 20, Intent(ctx, WatchdogReceiver::class.java),
            PendingIntent.FLAG_IMMUTABLE or PendingIntent.FLAG_UPDATE_CURRENT)

    fun schedule(ctx: Context) {
        val am = ctx.getSystemService(Context.ALARM_SERVICE) as AlarmManager
        val at = SystemClock.elapsedRealtime() + PERIOD_MS
        val pi = pending(ctx)
        try {
            if (Build.VERSION.SDK_INT < 31 || am.canScheduleExactAlarms()) {
                am.setExactAndAllowWhileIdle(AlarmManager.ELAPSED_REALTIME_WAKEUP, at, pi)
            } else {
                am.setAndAllowWhileIdle(AlarmManager.ELAPSED_REALTIME_WAKEUP, at, pi)
            }
        } catch (_: Exception) {
            am.setAndAllowWhileIdle(AlarmManager.ELAPSED_REALTIME_WAKEUP, at, pi)
        }
    }

    fun cancel(ctx: Context) {
        val am = ctx.getSystemService(Context.ALARM_SERVICE) as AlarmManager
        am.cancel(pending(ctx))
    }
}

class WatchdogReceiver : BroadcastReceiver() {
    override fun onReceive(ctx: Context, intent: Intent) {
        val prefs = Prefs(ctx)
        if (prefs.recordingUntil <= System.currentTimeMillis()) return
        prefs.watchdogAlarms = prefs.watchdogAlarms + 1
        try {
            ContextCompat.startForegroundService(ctx,
                Intent(ctx, RecordingService::class.java).setAction(RecordingService.ACTION_CHECK))
        } catch (_: Exception) {
            // démarrage refusé par le système : l'alarme suivante réessaiera
            Watchdog.schedule(ctx)
        }
    }
}
