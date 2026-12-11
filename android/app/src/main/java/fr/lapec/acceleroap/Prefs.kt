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

    var exportedDays: Set<String>
        get() = p.getStringSet("exported", emptySet()) ?: emptySet()
        set(v) { p.edit().putStringSet("exported", HashSet(v)).apply() }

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

    var lastUploadError: String
        get() = p.getString("upload_error", "") ?: ""
        set(v) { p.edit().putString("upload_error", v).apply() }

    fun sentAt(date: String): Long? =
        sentDays.firstOrNull { it.startsWith("$date|") }?.substringAfter('|')?.toLongOrNull()

    @Synchronized
    fun markSent(date: String, whenMs: Long) {
        sentDays = sentDays.filterNot { it.startsWith("$date|") }.toSet() + "$date|$whenMs"
        pendingDays = pendingDays - date
        exportedDays = exportedDays + date
    }

    companion object {
        val PLACEMENTS = listOf(
            "poche_avant" to "Poche avant du pantalon (recommandé)",
            "poche_arriere" to "Poche arrière du pantalon",
            "ceinture" to "Ceinture / clip / brassard",
            "veste" to "Poche de veste ou de blouse",
            "sac" to "Sac",
            "main" to "Variable / dans la main",
        )
    }
}
