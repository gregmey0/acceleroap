package fr.lapec.actipochelab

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
    /** Part du temps couverte par des mesures sur la dernière heure (-1 : pas encore calculée). */
    val lastHourCoverage = MutableStateFlow(-1.0)
    /** Test de fiabilité en cours (pas de données enregistrées). */
    val testMode = MutableStateFlow(false)
    /** Relances du capteur par le contrôle automatique pendant l'enregistrement en cours. */
    val sensorRelaunches = MutableStateFlow(0)
    /** Incrémenté à la fin de chaque test, pour rafraîchir l'écran. */
    val testFinished = MutableStateFlow(0L)
}
