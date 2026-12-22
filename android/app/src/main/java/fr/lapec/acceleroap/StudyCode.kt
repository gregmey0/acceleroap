package fr.lapec.acceleroap

import android.util.Base64
import org.json.JSONObject

/**
 * Code QR de réglage créé par le logiciel PC (page « Préparer les téléphones »).
 *
 * Format : « ACCELEROAP1: » suivi d'un JSON compact encodé en base64 (alphabet URL, sans « = »).
 * Même description et mêmes contrôles dans analyse/acceleroap/codeqr.py ; un exemple commun est
 * vérifié par les tests des deux côtés.
 */
data class StudyCode(
    val participant: String?,
    val dropUrl: String?,
    val dropPassword: String?,
    val hideResults: Boolean?,
    val maxHours: Int?,
    val wifiOnly: Boolean?,
    val stepGoal: Int?,
    val reminder: Pair<Int, Int>?,
    val weekdaysOnly: Boolean?,
    val placement: String?,
    val pin: String?,
) {
    /** Serveur qui recevra les données, montré avant d'accepter le code. */
    val server: String?
        get() = dropUrl?.let { Regex("^https://([^/]+)").find(it)?.groupValues?.get(1) }

    fun apply(prefs: Prefs) {
        participant?.let { prefs.participant = it }
        dropUrl?.let {
            prefs.dropUrl = it
            prefs.dropPassword = dropPassword ?: ""
            prefs.autoUpload = true
        }
        hideResults?.let { prefs.showResults = !it }
        maxHours?.let { prefs.maxHours = it }
        wifiOnly?.let { prefs.wifiOnly = it }
        stepGoal?.let { prefs.stepGoal = it }
        reminder?.let { (h, m) -> prefs.reminderHour = h; prefs.reminderMinute = m; prefs.reminderEnabled = true }
        weekdaysOnly?.let { prefs.reminderWeekdaysOnly = it }
        placement?.let { prefs.placement = it }
        pin?.let { prefs.pin = it }
    }

    companion object {
        const val PREFIX = "ACCELEROAP1:"
        val PARTICIPANT = Regex("^[A-Z]{3}[0-9]{3}$")

        /** Lit un code ; lève IllegalArgumentException avec un message à montrer tel quel. */
        fun parse(text: String): StudyCode {
            val t = text.trim()
            require(t.startsWith(PREFIX)) { "Ce code n'est pas un code AccéléroAP." }
            val j = try {
                JSONObject(String(Base64.decode(t.removePrefix(PREFIX), Base64.URL_SAFE), Charsets.UTF_8)).also { check(it.length() > 0) }
            } catch (e: Exception) {
                throw IllegalArgumentException("Ce code est abîmé ou incomplet. Demandez-en un nouveau.")
            }
            fun str(k: String) = j.optString(k, "").ifBlank { null }
            fun int(k: String) = if (j.has(k)) j.optInt(k) else null
            fun flag(k: String) = int(k)?.let { it == 1 }
            val participant = str("c")
            require(participant == null || PARTICIPANT.matches(participant)) { "Le code du participant est mal formé." }
            val url = str("u")
            require(url == null || Uploader.parseShare(url) != null) { "Le lien d'envoi de ce code est mal formé." }
            val reminder = str("r")?.let { r ->
                Regex("^([01]\\d|2[0-3]):([0-5]\\d)$").find(r)?.let { it.groupValues[1].toInt() to it.groupValues[2].toInt() }
            }
            return StudyCode(
                participant, url, str("p"), flag("e"), int("h")?.coerceIn(1, 24), flag("w"),
                int("o")?.coerceIn(500, 50_000), reminder, flag("j"),
                str("l")?.takeIf { l -> Prefs.PLACEMENTS.any { it.first == l } },
                str("k")?.takeIf { Regex("^\\d{4,8}$").matches(it) },
            )
        }
    }
}
