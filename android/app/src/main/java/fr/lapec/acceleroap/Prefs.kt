package fr.lapec.acceleroap

import android.content.Context

/** Réglages de l'appli (SharedPreferences). */
class Prefs(context: Context) {
    private val p = context.applicationContext.getSharedPreferences("acceleroap", Context.MODE_PRIVATE)

    var participant: String
        get() = p.getString("participant", "") ?: ""
        set(v) { p.edit().putString("participant", v.trim()).apply() }

    /** poche_avant, poche_arriere, ceinture, veste, sac, main */
    var placement: String
        get() = p.getString("placement", "poche_avant") ?: "poche_avant"
        set(v) { p.edit().putString("placement", v).apply() }

    var stepGoal: Int
        get() = p.getInt("step_goal", 7500)
        set(v) { p.edit().putInt("step_goal", v).apply() }

    /** Durée maximale d'un enregistrement (arrêt automatique), en heures. */
    var maxHours: Int
        get() = p.getInt("max_hours", 11)
        set(v) { p.edit().putInt("max_hours", v.coerceIn(1, 24)).apply() }

    /** Faux en « mode étude » : le participant ne voit pas ses résultats. */
    var showResults: Boolean
        get() = p.getBoolean("show_results", true)
        set(v) { p.edit().putBoolean("show_results", v).apply() }

    var reminderEnabled: Boolean
        get() = p.getBoolean("reminder", false)
        set(v) { p.edit().putBoolean("reminder", v).apply() }

    var reminderHour: Int
        get() = p.getInt("reminder_h", 8)
        set(v) { p.edit().putInt("reminder_h", v.coerceIn(0, 23)).apply() }

    var reminderMinute: Int
        get() = p.getInt("reminder_m", 30)
        set(v) { p.edit().putInt("reminder_m", v.coerceIn(0, 59)).apply() }

    var reminderWeekdaysOnly: Boolean
        get() = p.getBoolean("reminder_weekdays", true)
        set(v) { p.edit().putBoolean("reminder_weekdays", v).apply() }

    /** Enregistrement en cours (pour reprendre si le système relance le service). */
    var recordingSince: Long
        get() = p.getLong("rec_since", 0L)
        set(v) { p.edit().putLong("rec_since", v).apply() }

    var recordingUntil: Long
        get() = p.getLong("rec_until", 0L)
        set(v) { p.edit().putLong("rec_until", v).apply() }

    /** Accueil guidé terminé (une installation existante, déjà réglée, ne le revoit pas). */
    var onboarded: Boolean
        get() = p.getBoolean("onboarded", participant.isNotBlank())
        set(v) { p.edit().putBoolean("onboarded", v).apply() }

    /** Code de l'espace investigateur ; vide = pas de code. Protège des changements par erreur. */
    var pin: String
        get() = p.getString("pin", "") ?: ""
        set(v) { p.edit().putString("pin", v).apply() }

    /** Journées remises à la main et confirmées, sous la forme "AAAA-MM-JJ|horodatage_ms". */
    private var deliveredDays: Set<String>
        get() = p.getStringSet("delivered", emptySet()) ?: emptySet()
        set(v) { p.edit().putStringSet("delivered", HashSet(v)).apply() }

    fun deliveredAt(date: String): Long? =
        deliveredDays.firstOrNull { it.startsWith("$date|") }?.substringAfter('|')?.toLongOrNull()

    @Synchronized
    fun markDelivered(dates: Collection<String>, whenMs: Long) {
        deliveredDays = deliveredDays.filterNot { d -> dates.any { d.startsWith("$it|") } }.toSet() + dates.map { "$it|$whenMs" }
        pendingDays = pendingDays - dates.toSet()
    }

    // ---------------------------------------------------------------- envoi au laboratoire
    /** Lien de partage Nextcloud en mode « dépôt de fichiers » (https://…/s/<jeton>). */
    var dropUrl: String
        get() = p.getString("drop_url", "") ?: ""
        set(v) { p.edit().putString("drop_url", v.trim()).apply() }

    var dropPassword: String
        get() = p.getString("drop_password", "") ?: ""
        set(v) { p.edit().putString("drop_password", v).apply() }

    /** Envoi automatique de la journée à la fin de chaque enregistrement. */
    var autoUpload: Boolean
        get() = p.getBoolean("auto_upload", true)
        set(v) { p.edit().putBoolean("auto_upload", v).apply() }

    var wifiOnly: Boolean
        get() = p.getBoolean("wifi_only", false)
        set(v) { p.edit().putBoolean("wifi_only", v).apply() }

    var pendingDays: Set<String>
        get() = p.getStringSet("pending", emptySet()) ?: emptySet()
        set(v) { p.edit().putStringSet("pending", HashSet(v)).apply() }

    /** Jours envoyés, sous la forme "AAAA-MM-JJ|horodatage_ms". */
    private var sentDays: Set<String>
        get() = p.getStringSet("sent", emptySet()) ?: emptySet()
        set(v) { p.edit().putStringSet("sent", HashSet(v)).apply() }

    /** Vrai si le serveur a refusé le dernier envoi : réessayer seul ne sert à rien. */
    var uploadRefused: Boolean
        get() = p.getBoolean("upload_refused", false)
        set(v) { p.edit().putBoolean("upload_refused", v).apply() }

    var lastUploadError: String
        get() = p.getString("upload_error", "") ?: ""
        set(v) { p.edit().putString("upload_error", v).apply() }

    // ---------------------------------------------------------------- fiabilité
    /** Réglages de la marque cochés par la personne qui installe l'appli. */
    var setupDone: Set<String>
        get() = p.getStringSet("setup_done", emptySet()) ?: emptySet()
        set(v) { p.edit().putStringSet("setup_done", HashSet(v)).apply() }

    /** Alarmes de contrôle reçues pendant l'enregistrement en cours. */
    var watchdogAlarms: Int
        get() = p.getInt("wd_alarms", 0)
        set(v) { p.edit().putInt("wd_alarms", v).apply() }

    /** Test de fiabilité en cours (l'enregistrement n'écrit alors aucune donnée). */
    var testMode: Boolean
        get() = p.getBoolean("test_mode", false)
        set(v) { p.edit().putBoolean("test_mode", v).apply() }

    var testStartMs: Long
        get() = p.getLong("test_start", 0L)
        set(v) { p.edit().putLong("test_start", v).apply() }

    /** État de la mesure de couverture du test, conservé si le système ferme l'appli. */
    fun saveTestCoverage(c: Coverage, restarts: Int) {
        p.edit().putLong("test_cov_sec", c.coveredSec).putLong("test_last_t", c.lastT)
            .putInt("test_gaps", c.gapsOver1Min).putLong("test_max_gap", c.maxGapMs)
            .putLong("test_gap_total", c.gapTotalMs).putInt("test_restarts", restarts).apply()
    }

    fun restoreTestCoverage(c: Coverage) {
        c.coveredSec = p.getLong("test_cov_sec", 0L)
        c.lastT = p.getLong("test_last_t", c.startMs)
        c.gapsOver1Min = p.getInt("test_gaps", 0)
        c.maxGapMs = p.getLong("test_max_gap", 0L)
        c.gapTotalMs = p.getLong("test_gap_total", 0L)
    }

    val testRestarts: Int get() = p.getInt("test_restarts", 0)

    fun clearTestCoverage() {
        p.edit().remove("test_cov_sec").remove("test_last_t").remove("test_gaps")
            .remove("test_max_gap").remove("test_gap_total").remove("test_restarts").apply()
    }

    // résultat du dernier test
    var lastTestEndMs: Long
        get() = p.getLong("lt_end", 0L)
        set(v) { p.edit().putLong("lt_end", v).apply() }
    var lastTestMinutes: Int
        get() = p.getInt("lt_min", 0)
        set(v) { p.edit().putInt("lt_min", v).apply() }
    var lastTestCoverage: Float
        get() = p.getFloat("lt_cov", 0f)
        set(v) { p.edit().putFloat("lt_cov", v).apply() }
    var lastTestGaps: Int
        get() = p.getInt("lt_gaps", 0)
        set(v) { p.edit().putInt("lt_gaps", v).apply() }
    var lastTestMaxGapS: Long
        get() = p.getLong("lt_maxgap", 0L)
        set(v) { p.edit().putLong("lt_maxgap", v).apply() }
    var lastTestLostS: Long
        get() = p.getLong("lt_lost", 0L)
        set(v) { p.edit().putLong("lt_lost", v).apply() }
    var lastTestRestarts: Int
        get() = p.getInt("lt_restarts", 0)
        set(v) { p.edit().putInt("lt_restarts", v).apply() }

    /** Test réussi : au moins 10 min, 95 % du temps couvert et aucune interruption de plus de 2 min. */
    val lastTestPassed: Boolean
        get() = lastTestEndMs > 0 && lastTestMinutes >= 10 && lastTestCoverage >= 0.95f && lastTestMaxGapS <= 120

    fun lastTestJson(): org.json.JSONObject = org.json.JSONObject().apply {
        put("fin_ms", lastTestEndMs)
        put("duree_min", lastTestMinutes)
        put("couverture", Math.round(lastTestCoverage * 1000) / 1000.0)
        put("interruptions_sup_1min", lastTestGaps)
        put("interruption_max_s", lastTestMaxGapS)
        put("temps_sans_mesure_s", lastTestLostS)
        put("fermetures_par_le_systeme", lastTestRestarts)
        put("reussi", lastTestPassed)
    }

    fun sentAt(date: String): Long? =
        sentDays.firstOrNull { it.startsWith("$date|") }?.substringAfter('|')?.toLongOrNull()

    @Synchronized
    fun markSent(date: String, whenMs: Long) {
        sentDays = sentDays.filterNot { it.startsWith("$date|") }.toSet() + "$date|$whenMs"
        pendingDays = pendingDays - date
    }

    /** Oublie l'état d'envoi des journées effacées du téléphone. */
    @Synchronized
    fun forgetDays(dates: Collection<String>) {
        sentDays = sentDays.filterNot { d -> dates.any { d.startsWith("$it|") } }.toSet()
        deliveredDays = deliveredDays.filterNot { d -> dates.any { d.startsWith("$it|") } }.toSet()
        pendingDays = pendingDays - dates.toSet()
    }

    fun placementLabel(): String = PLACEMENTS.firstOrNull { it.first == placement }?.second ?: placement

    companion object {
        val PLACEMENTS = listOf(
            "poche_avant" to "Poche avant du pantalon",
            "poche_arriere" to "Poche arrière du pantalon",
            "ceinture" to "Ceinture, clip ou brassard",
            "veste" to "Poche de veste ou de blouse",
            "sac" to "Sac",
            "main" to "Variable, ou dans la main",
        )
    }
}
