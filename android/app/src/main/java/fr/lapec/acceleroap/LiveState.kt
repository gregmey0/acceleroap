package fr.lapec.acceleroap

import kotlinx.coroutines.flow.MutableStateFlow

/** État partagé entre le service d'enregistrement et l'interface. */
object LiveState {
    val recording = MutableStateFlow(false)
    val since = MutableStateFlow(0L)
    val until = MutableStateFlow(0L)
    val lastSampleMs = MutableStateFlow(0L)
    /** Minutes du jour en cours, mises à jour par le service. */
    val today = MutableStateFlow<List<MinuteRecord>>(emptyList())
    val todayDate = MutableStateFlow("")
    val sensorInfo = MutableStateFlow("")
    val error = MutableStateFlow("")
}
