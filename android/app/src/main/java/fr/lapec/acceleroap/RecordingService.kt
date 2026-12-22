package fr.lapec.acceleroap

import android.app.Notification
import android.app.NotificationChannel
import android.app.NotificationManager
import android.app.PendingIntent
import android.app.Service
import android.content.Context
import android.content.Intent
import android.content.pm.PackageManager
import android.content.pm.ServiceInfo
import android.hardware.Sensor
import android.hardware.SensorEvent
import android.hardware.SensorEventListener
import android.hardware.SensorManager
import android.os.Build
import android.os.Handler
import android.os.HandlerThread
import android.os.IBinder
import android.os.Looper
import android.os.PowerManager
import android.os.SystemClock
import androidx.core.app.NotificationCompat
import androidx.core.app.ServiceCompat
import androidx.core.content.ContextCompat
import org.json.JSONObject
import java.time.ZoneId
import kotlin.math.abs
import kotlin.math.roundToInt
import kotlin.math.sqrt

/**
 * Service au premier plan (type « santé ») qui enregistre l'accéléromètre
 * à ~50 Hz, écrit le signal brut et calcule les minutes au fil de l'eau.
 *
 * Fiabilité : un contrôle toutes les 30 s (et une alarme toutes les ~5 min, qui réveille
 * l'appli si le téléphone l'a mise en pause) relance le capteur s'il ne donne plus rien
 * depuis 1 min, et l'enregistrement s'il a été fermé par le système. La couverture
 * (part du temps avec des mesures) est notée dans le fichier de session.
 *
 * Mode test : même enregistrement, mais aucune donnée écrite ; seule la couverture est
 * mesurée, puis affichée dans l'onglet Fiabilité.
 */
class RecordingService : Service(), SensorEventListener {

    private lateinit var prefs: Prefs
    private lateinit var storage: Storage
    private lateinit var zone: ZoneId
    private var writer: RawWriter? = null
    private var aggregator: MinuteAggregator? = null
    private var detector: StepDetector? = null
    private var resampler: Resampler? = null
    private var sensorManager: SensorManager? = null
    private var accSensor: Sensor? = null
    private var latencyUs = 0
    private var thread: HandlerThread? = null
    private var handler: Handler? = null
    private val mainHandler = Handler(Looper.getMainLooper())
    private var wakeLock: PowerManager.WakeLock? = null
    @Volatile private var running = false
    private var testMode = false
    private var participant = ""
    private var resumedSession = false
    private var sessionStart = 0L
    private var clockOffset = 0L
    private var clockChecked = false
    private var lastHw = -1.0
    private var lastUi = 0L
    private var lastCoverageUi = 0L
    private var coverage: Coverage? = null
    @Volatile private var lastSampleWall = 0L
    private var relaunches = 0
    private var testRestarts = 0
    private var flushPending = false
    private var lastSessionWrite = 0L
    private var startStatus: JSONObject? = null

    private val autoStop = Runnable { stopRecording() }
    private val periodicCheck = object : Runnable {
        override fun run() {
            check()
            handler?.postDelayed(this, CHECK_MS)
        }
    }

    override fun onBind(intent: Intent?): IBinder? = null

    override fun onStartCommand(intent: Intent?, flags: Int, startId: Int): Int {
        when (intent?.action) {
            ACTION_STOP -> {
                stopRecording()
                return START_NOT_STICKY
            }
            ACTION_CHECK -> {
                if (running) {
                    // appelé par l'alarme (startForegroundService) : on reconfirme le premier plan
                    refreshForeground()
                    handler?.post { check() }
                    Watchdog.schedule(this)
                } else {
                    // l'enregistrement a été fermé par le système : on le reprend
                    startRecording(resumed = true, test = false, minutes = 0)
                }
            }
            ACTION_START_TEST -> if (!running) {
                startRecording(resumed = false, test = true, minutes = intent.getIntExtra(EXTRA_MINUTES, 30))
            }
            else -> if (!running) startRecording(resumed = intent == null, test = false, minutes = 0)
        }
        return START_STICKY
    }

    private fun startRecording(resumed: Boolean, test: Boolean, minutes: Int) {
        prefs = Prefs(this)
        storage = Storage(this)
        zone = ZoneId.systemDefault()
        val now = System.currentTimeMillis()
        val isTest = if (resumed) prefs.testMode else test
        createChannel()
        val type = if (Build.VERSION.SDK_INT >= 34) ServiceInfo.FOREGROUND_SERVICE_TYPE_HEALTH else 0
        if (resumed && prefs.recordingUntil <= now) {
            // relance après la fin prévue : on clôt un éventuel test, puis on s'arrête
            try {
                ServiceCompat.startForeground(this, NOTIF_ID, buildNotification(now, isTest), type)
            } catch (_: Exception) {
            }
            if (prefs.testMode) finishTestAfterKill()
            prefs.recordingUntil = 0L
            Watchdog.cancel(this)
            stopForegroundCompat()
            stopSelf()
            return
        }
        if (!resumed) {
            prefs.recordingSince = now
            prefs.watchdogAlarms = 0
            if (isTest) {
                prefs.testMode = true
                prefs.testStartMs = now
                prefs.clearTestCoverage()
                prefs.recordingUntil = now + minutes.coerceIn(1, 120) * 60_000L
            } else {
                prefs.testMode = false
                prefs.recordingUntil = now + prefs.maxHours * 3_600_000L
            }
        }
        testMode = isTest
        resumedSession = resumed
        // code de la personne mesurée : fixé au début, gardé en cas de reprise
        participant = storage.dayParticipant(storage.dateOf(prefs.recordingSince.takeIf { it > 0 } ?: now, zone))
            ?.takeIf { resumed } ?: prefs.participant
        try {
            ServiceCompat.startForeground(this, NOTIF_ID, buildNotification(prefs.recordingSince, isTest), type)
        } catch (e: Exception) {
            LiveState.error.value = "Impossible de démarrer l'enregistrement : ${e.message}"
            stopSelf()
            return
        }

        val sm = getSystemService(Context.SENSOR_SERVICE) as SensorManager
        val wake = sm.getDefaultSensor(Sensor.TYPE_ACCELEROMETER, true)
        val acc = wake ?: sm.getDefaultSensor(Sensor.TYPE_ACCELEROMETER)
        if (acc == null) {
            LiveState.error.value = "Ce téléphone n'a pas d'accéléromètre."
            stopForegroundCompat()
            stopSelf()
            return
        }
        sensorManager = sm
        accSensor = acc
        LiveState.sensorInfo.value = "${acc.name} (${acc.vendor}) · réveil : " +
            (if (acc.isWakeUpSensor) "oui" else "non") +
            (if (acc.minDelay > 0) " · max ${1_000_000 / acc.minDelay} Hz" else "")

        sessionStart = now
        clockOffset = now - SystemClock.elapsedRealtime()
        clockChecked = false
        lastHw = -1.0
        relaunches = 0
        lastSampleWall = now
        LiveState.sensorRelaunches.value = 0
        LiveState.lastHourCoverage.value = -1.0
        val cov = Coverage(if (isTest) prefs.testStartMs else now)
        if (isTest && resumed) {
            prefs.restoreTestCoverage(cov)
            testRestarts = prefs.testRestarts + 1
        } else if (isTest) {
            testRestarts = 0
        }
        coverage = cov

        if (!isTest) {
            writer = RawWriter(storage.root, zone)
            val agg = MinuteAggregator(Params.FS, ::onMinute)
            val det = StepDetector(Params.FS.toDouble()) { t -> agg.addStep(t) }
            aggregator = agg
            detector = det
            resampler = Resampler(Params.FS, Params.MAX_GAP_MS,
                { t, x, y, z ->
                    agg.addSample(t, x, y, z)
                    det.add(t, sqrt(x * x + y * y + z * z) - 1.0)
                },
                { det.reset() })
            // minutes déjà enregistrées aujourd'hui
            val today = storage.dateOf(now, zone)
            storage.bindDay(today, participant)
            LiveState.todayDate.value = today
            LiveState.today.value = storage.readEpochs(today)
        } else {
            writer = null
            aggregator = null
            detector = null
            resampler = null
        }

        val ht = HandlerThread("acceleroap-capteurs").apply { start() }
        thread = ht
        val h = Handler(ht.looper)
        handler = h
        val useWakeLock = !acc.isWakeUpSensor
        if (useWakeLock) {
            val pm = getSystemService(Context.POWER_SERVICE) as PowerManager
            wakeLock = pm.newWakeLock(PowerManager.PARTIAL_WAKE_LOCK, "AcceleroAP:enregistrement").apply {
                setReferenceCounted(false)
                acquire(prefs.recordingUntil - now + 600_000L)
            }
        }
        // capteur « réveil » : le téléphone peut dormir, les mesures sont regroupées (5 s)
        latencyUs = if (acc.isWakeUpSensor) 5_000_000 else 0
        sm.registerListener(this, acc, SAMPLING_US, latencyUs, h)
        if (!isTest) {
            val stepCounter = sm.getDefaultSensor(Sensor.TYPE_STEP_COUNTER)
            val stepAllowed = Build.VERSION.SDK_INT < 29 ||
                ContextCompat.checkSelfPermission(this, android.Manifest.permission.ACTIVITY_RECOGNITION) ==
                PackageManager.PERMISSION_GRANTED
            if (stepCounter != null && stepAllowed) {
                sm.registerListener(this, stepCounter, SensorManager.SENSOR_DELAY_NORMAL, 0, h)
            }
        }
        startStatus = try { DeviceCheck.statusJson(this, prefs) } catch (_: Exception) { null }
        if (!isTest) writeSession(null)

        running = true
        LiveState.recording.value = true
        LiveState.testMode.value = isTest
        LiveState.since.value = prefs.recordingSince
        LiveState.until.value = prefs.recordingUntil
        LiveState.error.value = ""
        mainHandler.removeCallbacks(autoStop)
        mainHandler.postDelayed(autoStop, prefs.recordingUntil - now)
        h.postDelayed(periodicCheck, CHECK_MS)
        Watchdog.schedule(this)
    }

    /** Fichier de session : description, état du téléphone, couverture et relances. */
    private fun writeSession(endMs: Long?) {
        if (testMode) return
        val now = endMs ?: System.currentTimeMillis()
        val extra = JSONObject().apply {
            put("participant", participant)
            put("reprise_apres_fermeture", resumedSession)
            startStatus?.let { put("etat_telephone", it) }
            coverage?.let { put("fiabilite", it.json(now)) }
            put("relances_capteur", relaunches)
            put("alarmes_controle", prefs.watchdogAlarms)
            put("mise_a_jour_ms", now)
        }
        try {
            storage.writeSession(sessionStart,
                Storage.sessionJson(sessionStart, endMs, accSensor, wakeLock != null,
                    writer?.files ?: emptyList(), clockOffset, extra), zone)
        } catch (_: Exception) {
        }
        lastSessionWrite = System.currentTimeMillis()
    }

    /** Contrôle périodique (sur le fil des capteurs). */
    private fun check() {
        if (!running) return
        val now = System.currentTimeMillis()
        val sm = sensorManager
        val acc = accSensor
        if (sm != null && acc != null && now - lastSampleWall > STALL_MS && !flushPending) {
            // plus de mesures depuis 1 min : on vide d'abord la file du capteur, puis on relance
            flushPending = true
            try { sm.flush(this) } catch (_: Exception) {}
            handler?.postDelayed({
                flushPending = false
                if (running && System.currentTimeMillis() - lastSampleWall > STALL_MS) {
                    try {
                        sm.unregisterListener(this, acc)
                        sm.registerListener(this, acc, SAMPLING_US, latencyUs, handler)
                    } catch (_: Exception) {
                    }
                    relaunches++
                    lastSampleWall = System.currentTimeMillis()
                    LiveState.sensorRelaunches.value = relaunches
                }
            }, 3000L)
        }
        wakeLock?.let {
            if (!it.isHeld) try {
                it.acquire(maxOf(prefs.recordingUntil - now, 60_000L) + 600_000L)
            } catch (_: Exception) {
            }
        }
        coverage?.let { LiveState.lastHourCoverage.value = it.lastHourFraction(now) ?: -1.0 }
        if (testMode) {
            coverage?.let { prefs.saveTestCoverage(it, testRestarts) }
        } else if (now - lastSessionWrite > SESSION_WRITE_MS) {
            writeSession(null)
        }
    }

    private fun onMinute(r: MinuteRecord) {
        storage.appendEpoch(r, zone)
        val date = storage.dateOf(r.startMs, zone)
        if (date != LiveState.todayDate.value) {
            storage.bindDay(date, participant)     // enregistrement qui passe minuit
            LiveState.todayDate.value = date
            LiveState.today.value = listOf(r)
        } else {
            LiveState.today.value = LiveState.today.value + r
        }
    }

    override fun onSensorChanged(e: SensorEvent) {
        if (!running) return
        if (!clockChecked) {
            // horodatage des événements : normalement elapsedRealtimeNanos ; sinon on recale
            val diffMs = abs(e.timestamp / 1_000_000L - SystemClock.elapsedRealtime())
            if (diffMs > 10_000L) clockOffset = System.currentTimeMillis() - e.timestamp / 1_000_000L
            clockChecked = true
        }
        val t = clockOffset + e.timestamp / 1_000_000L
        when (e.sensor.type) {
            Sensor.TYPE_ACCELEROMETER -> {
                lastSampleWall = System.currentTimeMillis()
                coverage?.onSample(t)
                if (!testMode) {
                    val x = e.values[0] / G * 1000.0
                    val y = e.values[1] / G * 1000.0
                    val z = e.values[2] / G * 1000.0
                    writer?.write(t, x.roundToInt(), y.roundToInt(), z.roundToInt())
                    resampler?.add(t, x / 1000.0, y / 1000.0, z / 1000.0)
                }
                if (t - lastUi > 2000) {
                    LiveState.lastSampleMs.value = t
                    lastUi = t
                }
                if (t - lastCoverageUi > 15_000) {
                    coverage?.let { LiveState.lastHourCoverage.value = it.lastHourFraction(t) ?: -1.0 }
                    lastCoverageUi = t
                }
            }
            Sensor.TYPE_STEP_COUNTER -> {
                val v = e.values[0].toDouble()
                storage.appendHwSteps(t, v, zone)
                if (lastHw >= 0 && v >= lastHw) aggregator?.addHwSteps(t, (v - lastHw).roundToInt())
                lastHw = v
            }
        }
    }

    override fun onAccuracyChanged(sensor: Sensor?, accuracy: Int) {}

    /** Résultat du test : affiché dans l'onglet Fiabilité et noté dans les archives suivantes. */
    private fun storeTestResult(cov: Coverage, endMs: Long, restarts: Int) {
        cov.finish(endMs)
        prefs.lastTestEndMs = endMs
        prefs.lastTestMinutes = ((endMs - cov.startMs) / 60_000L).toInt()
        prefs.lastTestCoverage = cov.fraction(endMs).toFloat()
        prefs.lastTestGaps = cov.gapsOver1Min
        prefs.lastTestMaxGapS = cov.maxGapMs / 1000
        prefs.lastTestLostS = cov.gapTotalMs / 1000
        prefs.lastTestRestarts = restarts
        prefs.testMode = false
        prefs.clearTestCoverage()
        LiveState.testFinished.value = endMs
    }

    /** Test dont la fin prévue est passée pendant que l'appli était fermée par le système. */
    private fun finishTestAfterKill() {
        val cov = Coverage(prefs.testStartMs)
        prefs.restoreTestCoverage(cov)
        storeTestResult(cov, prefs.recordingUntil, prefs.testRestarts + 1)
    }

    private fun stopRecording() {
        mainHandler.removeCallbacks(autoStop)
        Watchdog.cancel(this)
        if (!running) {
            stopForegroundCompat()
            stopSelf()
            return
        }
        running = false
        sensorManager?.unregisterListener(this)
        val h = handler
        h?.removeCallbacks(periodicCheck)
        val finish = Runnable {
            val end = System.currentTimeMillis()
            if (testMode) {
                coverage?.let { storeTestResult(it, minOf(end, prefs.recordingUntil.takeIf { u -> u > 0 } ?: end), testRestarts) }
            } else {
                aggregator?.flush()
                writer?.close()
                coverage?.finish(end)
                writeSession(end)
                // envoi automatique de la (des) journée(s) au laboratoire
                try {
                    UploadQueue.afterRecording(applicationContext, sessionStart, end)
                } catch (_: Exception) {
                }
            }
            mainHandler.post {
                try { wakeLock?.let { if (it.isHeld) it.release() } } catch (_: Exception) {}
                wakeLock = null
                thread?.quitSafely()
                prefs.recordingUntil = 0L
                prefs.testMode = false
                LiveState.recording.value = false
                LiveState.testMode.value = false
                stopForegroundCompat()
                stopSelf()
            }
        }
        if (h != null) h.post(finish) else finish.run()
    }

    override fun onDestroy() {
        // arrêt inattendu : on enregistre ce qui peut l'être ; l'alarme de contrôle reste
        // programmée et relancera l'enregistrement si sa fin n'est pas atteinte
        if (running) {
            running = false
            sensorManager?.unregisterListener(this)
            try {
                if (testMode) {
                    coverage?.let { prefs.saveTestCoverage(it, testRestarts) }
                } else {
                    aggregator?.flush()
                    writer?.close()
                    writeSession(null)
                }
            } catch (_: Exception) {}
            handler?.removeCallbacks(periodicCheck)
            thread?.quitSafely()
            try { wakeLock?.let { if (it.isHeld) it.release() } } catch (_: Exception) {}
            LiveState.recording.value = false
            LiveState.testMode.value = false
        }
        mainHandler.removeCallbacks(autoStop)
        super.onDestroy()
    }

    private fun refreshForeground() {
        val type = if (Build.VERSION.SDK_INT >= 34) ServiceInfo.FOREGROUND_SERVICE_TYPE_HEALTH else 0
        try {
            ServiceCompat.startForeground(this, NOTIF_ID, buildNotification(prefs.recordingSince, testMode), type)
        } catch (_: Exception) {
        }
    }

    private fun stopForegroundCompat() {
        ServiceCompat.stopForeground(this, ServiceCompat.STOP_FOREGROUND_REMOVE)
    }

    private fun createChannel() {
        if (Build.VERSION.SDK_INT >= 26) {
            val nm = getSystemService(NotificationManager::class.java)
            nm.createNotificationChannel(
                NotificationChannel(CHANNEL, "Enregistrement", NotificationManager.IMPORTANCE_LOW)
                    .apply { description = "Notification affichée pendant l'enregistrement" })
        }
    }

    private fun buildNotification(since: Long, test: Boolean): Notification {
        val open = PendingIntent.getActivity(this, 0, Intent(this, MainActivity::class.java),
            PendingIntent.FLAG_IMMUTABLE or PendingIntent.FLAG_UPDATE_CURRENT)
        val stop = PendingIntent.getService(this, 1,
            Intent(this, RecordingService::class.java).setAction(ACTION_STOP),
            PendingIntent.FLAG_IMMUTABLE or PendingIntent.FLAG_UPDATE_CURRENT)
        return NotificationCompat.Builder(this, CHANNEL)
            .setSmallIcon(R.drawable.ic_notification)
            .setContentTitle(if (test) "Test de fiabilité en cours" else "Enregistrement de l'activité en cours")
            .setContentText(if (test) "Téléphone en poche, écran éteint, sans y toucher." else "Gardez le téléphone sur vous.")
            .setColor(0xFF0B6470.toInt())
            .setWhen(since)
            .setUsesChronometer(true)
            .setOngoing(true)
            .setContentIntent(open)
            .addAction(0, "Arrêter", stop)
            .setForegroundServiceBehavior(NotificationCompat.FOREGROUND_SERVICE_IMMEDIATE)
            .build()
    }

    companion object {
        const val ACTION_START = "fr.lapec.acceleroap.START"
        const val ACTION_START_TEST = "fr.lapec.acceleroap.START_TEST"
        const val ACTION_STOP = "fr.lapec.acceleroap.STOP"
        const val ACTION_CHECK = "fr.lapec.acceleroap.CHECK"
        const val EXTRA_MINUTES = "minutes"
        const val CHANNEL = "enregistrement"
        const val NOTIF_ID = 1
        const val SAMPLING_US = 20_000 // 50 Hz demandés
        const val G = 9.80665
        const val CHECK_MS = 30_000L
        const val STALL_MS = 60_000L
        const val SESSION_WRITE_MS = 5 * 60_000L

        /** Raison de ne pas démarrer, à montrer à la personne ; null si tout est prêt. */
        fun blocker(prefs: Prefs, storage: Storage): String? {
            if (!StudyCode.PARTICIPANT.matches(prefs.participant))
                return "Le code d'anonymat doit comporter 3 lettres puis 3 chiffres. Scannez votre code ou saisissez-le dans Réglages."
            val owner = storage.dayParticipant(storage.dateOf(System.currentTimeMillis()))
            if (owner != null && owner != prefs.participant)
                return "Une mesure a déjà été faite aujourd'hui sur ce téléphone pour $owner. Le code ${prefs.participant} pourra être utilisé demain."
            return null
        }

        fun start(ctx: Context) {
            ContextCompat.startForegroundService(ctx,
                Intent(ctx, RecordingService::class.java).setAction(ACTION_START))
        }

        fun startTest(ctx: Context, minutes: Int) {
            ContextCompat.startForegroundService(ctx,
                Intent(ctx, RecordingService::class.java).setAction(ACTION_START_TEST)
                    .putExtra(EXTRA_MINUTES, minutes))
        }

        fun stop(ctx: Context) {
            ctx.startService(Intent(ctx, RecordingService::class.java).setAction(ACTION_STOP))
        }
    }
}
