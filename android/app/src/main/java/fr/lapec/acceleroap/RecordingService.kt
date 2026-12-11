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
import java.time.ZoneId
import kotlin.math.abs
import kotlin.math.roundToInt
import kotlin.math.sqrt

/**
 * Service au premier plan (type « santé ») qui enregistre l'accéléromètre
 * à ~50 Hz, écrit le signal brut et calcule les minutes au fil de l'eau.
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
    private var thread: HandlerThread? = null
    private var handler: Handler? = null
    private val mainHandler = Handler(Looper.getMainLooper())
    private var wakeLock: PowerManager.WakeLock? = null
    @Volatile private var running = false
    private var sessionStart = 0L
    private var clockOffset = 0L
    private var clockChecked = false
    private var lastHw = -1.0
    private var lastUi = 0L

    private val autoStop = Runnable { stopRecording() }

    override fun onBind(intent: Intent?): IBinder? = null

    override fun onStartCommand(intent: Intent?, flags: Int, startId: Int): Int {
        if (intent?.action == ACTION_STOP) {
            stopRecording()
            return START_NOT_STICKY
        }
        if (!running) startRecording(resumed = intent == null)
        return START_STICKY
    }

    private fun startRecording(resumed: Boolean) {
        prefs = Prefs(this)
        storage = Storage(this)
        zone = ZoneId.systemDefault()
        val now = System.currentTimeMillis()
        if (resumed && prefs.recordingUntil <= now) {
            // relance par le système après la fin prévue : rien à faire
            stopSelf()
            return
        }
        if (!resumed) {
            prefs.recordingSince = now
            prefs.recordingUntil = now + prefs.maxHours * 3_600_000L
        }
        createChannel()
        val type = if (Build.VERSION.SDK_INT >= 34) ServiceInfo.FOREGROUND_SERVICE_TYPE_HEALTH else 0
        try {
            ServiceCompat.startForeground(this, NOTIF_ID, buildNotification(prefs.recordingSince), type)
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
        LiveState.todayDate.value = today
        LiveState.today.value = storage.readEpochs(today)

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
        val latencyUs = if (acc.isWakeUpSensor) 5_000_000 else 0
        sm.registerListener(this, acc, SAMPLING_US, latencyUs, h)
        val stepCounter = sm.getDefaultSensor(Sensor.TYPE_STEP_COUNTER)
        val stepAllowed = Build.VERSION.SDK_INT < 29 ||
            ContextCompat.checkSelfPermission(this, android.Manifest.permission.ACTIVITY_RECOGNITION) ==
            PackageManager.PERMISSION_GRANTED
        if (stepCounter != null && stepAllowed) {
            sm.registerListener(this, stepCounter, SensorManager.SENSOR_DELAY_NORMAL, 0, h)
        }
        storage.writeSession(sessionStart,
            Storage.sessionJson(sessionStart, null, acc, useWakeLock, emptyList(), clockOffset), zone)

        running = true
        LiveState.recording.value = true
        LiveState.since.value = prefs.recordingSince
        LiveState.until.value = prefs.recordingUntil
        LiveState.error.value = ""
        mainHandler.removeCallbacks(autoStop)
        mainHandler.postDelayed(autoStop, prefs.recordingUntil - now)
    }

    private fun onMinute(r: MinuteRecord) {
        storage.appendEpoch(r, zone)
        val date = storage.dateOf(r.startMs, zone)
        if (date != LiveState.todayDate.value) {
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
                val x = e.values[0] / G * 1000.0
                val y = e.values[1] / G * 1000.0
                val z = e.values[2] / G * 1000.0
                writer?.write(t, x.roundToInt(), y.roundToInt(), z.roundToInt())
                resampler?.add(t, x / 1000.0, y / 1000.0, z / 1000.0)
                if (t - lastUi > 2000) {
                    LiveState.lastSampleMs.value = t
                    lastUi = t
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

    private fun stopRecording() {
        mainHandler.removeCallbacks(autoStop)
        if (!running) {
            stopForegroundCompat()
            stopSelf()
            return
        }
        running = false
        sensorManager?.unregisterListener(this)
        val h = handler
        val finish = Runnable {
            aggregator?.flush()
            writer?.close()
            val end = System.currentTimeMillis()
            storage.writeSession(sessionStart,
                Storage.sessionJson(sessionStart, end, accSensor,
                    wakeLock != null, writer?.files ?: emptyList(), clockOffset), zone)
            // envoi automatique de la (des) journée(s) au laboratoire
            try {
                UploadQueue.afterRecording(applicationContext, sessionStart, end)
            } catch (_: Exception) {
            }
            mainHandler.post {
                try { wakeLock?.let { if (it.isHeld) it.release() } } catch (_: Exception) {}
                wakeLock = null
                thread?.quitSafely()
                prefs.recordingUntil = 0L
                LiveState.recording.value = false
                stopForegroundCompat()
                stopSelf()
            }
        }
        if (h != null) h.post(finish) else finish.run()
    }

    override fun onDestroy() {
        // arrêt inattendu : on enregistre ce qui peut l'être
        if (running) {
            running = false
            sensorManager?.unregisterListener(this)
            try {
                aggregator?.flush()
                writer?.close()
            } catch (_: Exception) {}
            thread?.quitSafely()
            try { wakeLock?.let { if (it.isHeld) it.release() } } catch (_: Exception) {}
            LiveState.recording.value = false
        }
        mainHandler.removeCallbacks(autoStop)
        super.onDestroy()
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

    private fun buildNotification(since: Long): Notification {
        val open = PendingIntent.getActivity(this, 0, Intent(this, MainActivity::class.java),
            PendingIntent.FLAG_IMMUTABLE or PendingIntent.FLAG_UPDATE_CURRENT)
        val stop = PendingIntent.getService(this, 1,
            Intent(this, RecordingService::class.java).setAction(ACTION_STOP),
            PendingIntent.FLAG_IMMUTABLE or PendingIntent.FLAG_UPDATE_CURRENT)
        return NotificationCompat.Builder(this, CHANNEL)
            .setSmallIcon(R.drawable.ic_notification)
            .setContentTitle("Enregistrement de l'activité en cours")
            .setContentText("Gardez le téléphone sur vous.")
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
        const val ACTION_STOP = "fr.lapec.acceleroap.STOP"
        const val CHANNEL = "enregistrement"
        const val NOTIF_ID = 1
        const val SAMPLING_US = 20_000 // 50 Hz demandés
        const val G = 9.80665

        fun start(ctx: Context) {
            ContextCompat.startForegroundService(ctx,
                Intent(ctx, RecordingService::class.java).setAction(ACTION_START))
        }

        fun stop(ctx: Context) {
            ctx.startService(Intent(ctx, RecordingService::class.java).setAction(ACTION_STOP))
        }
    }
}
