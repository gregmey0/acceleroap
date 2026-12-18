package fr.lapec.trailpoche

import android.Manifest
import android.annotation.SuppressLint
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
import android.location.Location
import android.location.LocationListener
import android.location.LocationManager
import android.os.Build
import android.os.Bundle
import android.os.Handler
import android.os.HandlerThread
import android.os.IBinder
import android.os.Looper
import android.os.PowerManager
import android.os.SystemClock
import androidx.core.app.NotificationCompat
import androidx.core.app.ServiceCompat
import androidx.core.content.ContextCompat
import kotlinx.coroutines.flow.MutableStateFlow
import org.json.JSONArray
import org.json.JSONObject
import java.io.File
import java.util.Locale
import kotlin.math.roundToInt

/** État partagé entre le service et l'écran. */
object Direct {
    val etat = MutableStateFlow(EtatDirect())
}

/**
 * Service au premier plan : accéléromètre (100 Hz par défaut), baromètre et GPS, écrits
 * au fil de l'eau dans le dossier de la sortie, écran éteint. Si le système ferme l'appli
 * pendant la course, le service redémarre (START_STICKY) et reprend la même sortie dans de
 * nouveaux fichiers.
 */
class RecordingService : Service(), SensorEventListener, LocationListener {

    private lateinit var prefs: Prefs
    private var id = ""
    private var dossier: File? = null
    private var acc: FichierCsvGz? = null
    private var baro: FichierCsvGz? = null
    private var gps: FichierCsvGz? = null
    private var sm: SensorManager? = null
    private var capteurAcc: Sensor? = null
    private var capteurBaro: Sensor? = null
    private var lm: LocationManager? = null
    private var fil: HandlerThread? = null
    private var h: Handler? = null
    private val principal = Handler(Looper.getMainLooper())
    private var verrou: PowerManager.WakeLock? = null
    private var decalageHorloge = 0L
    private var horlogeVerifiee = false
    private var calcul = CalculDirect()
    private var pas: DetecteurPas? = null
    @Volatile private var actif = false
    private var debut = 0L
    private val reperes = JSONArray()
    private var altitudeMsl = false
    private var convertisseur: Any? = null
    private var dernierAcc = 0L
    private var relances = 0

    private val rafraichir = object : Runnable {
        override fun run() {
            if (!actif) return
            val now = System.currentTimeMillis()
            Direct.etat.value = calcul.instantane(Direct.etat.value, now)
            h?.postDelayed(this, 1000)
        }
    }
    private val controle = object : Runnable {
        override fun run() {
            if (!actif) return
            val now = System.currentTimeMillis()
            // accéléromètre muet depuis 30 s : on le relance
            val s = sm; val c = capteurAcc
            if (s != null && c != null && now - dernierAcc > 30_000) {
                try {
                    s.unregisterListener(this@RecordingService, c)
                    s.registerListener(this@RecordingService, c, 1_000_000 / prefs.accHz, 1_000_000, h)
                } catch (_: Exception) {}
                relances++
                dernierAcc = now
            }
            verrou?.let { if (!it.isHeld) try { it.acquire(36L * 3600_000L) } catch (_: Exception) {} }
            acc?.vider(); baro?.vider(); gps?.vider()
            ecrireSession(null)
            h?.postDelayed(this, 60_000)
        }
    }

    override fun onBind(intent: Intent?): IBinder? = null

    override fun onStartCommand(intent: Intent?, flags: Int, startId: Int): Int {
        prefs = Prefs(this)
        when (intent?.action) {
            ACTION_STOP -> { arreter(); return START_NOT_STICKY }
            ACTION_REPERE -> {
                if (actif) repere(intent.getStringExtra(EXTRA_NOM)) else stopSelf()
                return if (actif) START_STICKY else START_NOT_STICKY
            }
            else -> if (!actif) {
                val reprise = intent == null || intent.action == null
                if (reprise && prefs.sortieEnCours.isEmpty()) { stopSelf(); return START_NOT_STICKY }
                demarrer(reprise)
            }
        }
        return START_STICKY
    }

    private fun locOk(): Boolean =
        ContextCompat.checkSelfPermission(this, Manifest.permission.ACCESS_FINE_LOCATION) == PackageManager.PERMISSION_GRANTED

    private fun premierPlan() {
        creerCanal()
        val avecGps = prefs.gpsIntervalleS > 0 && locOk()
        val sante = if (Build.VERSION.SDK_INT >= 34) ServiceInfo.FOREGROUND_SERVICE_TYPE_HEALTH else 0
        val loc = if (Build.VERSION.SDK_INT >= 29 && avecGps) ServiceInfo.FOREGROUND_SERVICE_TYPE_LOCATION else 0
        try {
            ServiceCompat.startForeground(this, NOTIF_ID, notification(), sante or loc)
        } catch (e: Exception) {
            // relance en arrière-plan : le type « position » peut être refusé
            ServiceCompat.startForeground(this, NOTIF_ID, notification(), sante)
        }
    }

    @SuppressLint("MissingPermission")
    private fun demarrer(reprise: Boolean) {
        val now = System.currentTimeMillis()
        if (reprise) {
            id = prefs.sortieEnCours
            debut = prefs.debutEnCours.takeIf { it > 0 } ?: now
            Sorties.lireSession(this, id)?.optJSONArray("reperes")?.let { for (i in 0 until it.length()) reperes.put(it.get(i)) }
        } else {
            id = Sorties.nouvelId(now)
            debut = now
            prefs.sortieEnCours = id
            prefs.debutEnCours = now
        }
        try { premierPlan() } catch (e: Exception) {
            Direct.etat.value = EtatDirect(message = "Impossible de démarrer : ${e.message}")
            prefs.sortieEnCours = ""
            stopSelf(); return
        }
        val d = Sorties.dossier(this, id).apply { mkdirs() }
        dossier = d
        decalageHorloge = now - SystemClock.elapsedRealtime()
        horlogeVerifiee = false
        calcul = CalculDirect()

        val s = getSystemService(Context.SENSOR_SERVICE) as SensorManager
        sm = s
        capteurAcc = s.getDefaultSensor(Sensor.TYPE_ACCELEROMETER)
        capteurBaro = s.getDefaultSensor(Sensor.TYPE_PRESSURE)
        val hz = prefs.accHz
        acc = FichierCsvGz(d, "acc", "t_ms,x,y,z", "unites=mg", true)
        if (capteurBaro != null) baro = FichierCsvGz(d, "baro", "t_ms,p_hpa", "unites=hPa", false)
        val avecGps = prefs.gpsIntervalleS > 0 && locOk()
        if (avecGps) gps = FichierCsvGz(d, "gps", "t_ms,lat,lon,alt,precision_h,vitesse,cap,precision_v", "altitude=" + (if (Build.VERSION.SDK_INT >= 34) "msl_si_possible" else "ellipsoide"), false)
        pas = DetecteurPas(hz.toDouble()) { t -> calcul.pas(t) }

        val ht = HandlerThread("trailpoche-capteurs").apply { start() }
        fil = ht
        val handler = Handler(ht.looper)
        h = handler
        val pm = getSystemService(Context.POWER_SERVICE) as PowerManager
        verrou = pm.newWakeLock(PowerManager.PARTIAL_WAKE_LOCK, "TrailPoche:course").apply {
            setReferenceCounted(false)
            acquire(36L * 3600_000L)
        }
        capteurAcc?.let { s.registerListener(this, it, 1_000_000 / hz, 1_000_000, handler) }
        capteurBaro?.let { s.registerListener(this, it, 1_000_000 / prefs.baroHz, 1_000_000, handler) }
        if (avecGps) {
            val l = getSystemService(Context.LOCATION_SERVICE) as LocationManager
            lm = l
            try {
                l.requestLocationUpdates(LocationManager.GPS_PROVIDER, prefs.gpsIntervalleS * 1000L, 0f, this, ht.looper)
            } catch (e: Exception) {
                Direct.etat.value = Direct.etat.value.copy(message = "GPS indisponible : ${e.message}")
            }
        }
        actif = true
        dernierAcc = now
        Direct.etat.value = EtatDirect(enregistrement = true, debutMs = debut, baro = capteurBaro != null,
            gps = avecGps, nbReperes = reperes.length(),
            message = if (reprise) "Enregistrement repris après une fermeture par le système." else "")
        ecrireSession(null)
        handler.postDelayed(rafraichir, 1000)
        handler.postDelayed(controle, 60_000)
    }

    private fun temps(e: SensorEvent): Long {
        if (!horlogeVerifiee) {
            val ecart = kotlin.math.abs(e.timestamp / 1_000_000L - SystemClock.elapsedRealtime())
            if (ecart > 10_000L) decalageHorloge = System.currentTimeMillis() - e.timestamp / 1_000_000L
            horlogeVerifiee = true
        }
        return decalageHorloge + e.timestamp / 1_000_000L
    }

    override fun onSensorChanged(e: SensorEvent) {
        if (!actif) return
        val t = temps(e)
        when (e.sensor.type) {
            Sensor.TYPE_ACCELEROMETER -> {
                dernierAcc = System.currentTimeMillis()
                val x = e.values[0] / G
                val y = e.values[1] / G
                val z = e.values[2] / G
                acc?.ecrire(t, "${(x * 1000).roundToInt()},${(y * 1000).roundToInt()},${(z * 1000).roundToInt()}")
                pas?.ajouter(t, x, y, z)
            }
            Sensor.TYPE_PRESSURE -> {
                val p = e.values[0].toDouble()
                baro?.ecrire(t, String.format(Locale.ROOT, "%.4f", p))
                calcul.pression(t, p)
            }
        }
    }

    override fun onAccuracyChanged(sensor: Sensor?, accuracy: Int) {}

    override fun onLocationChanged(loc: Location) {
        if (!actif) return
        val t = decalageHorloge + loc.elapsedRealtimeNanos / 1_000_000L
        var alt = if (loc.hasAltitude()) loc.altitude else Double.NaN
        var altMer = Double.NaN
        if (Build.VERSION.SDK_INT >= 34 && loc.hasAltitude()) {
            try {
                val c = (convertisseur as? android.location.altitude.AltitudeConverter)
                    ?: android.location.altitude.AltitudeConverter().also { convertisseur = it }
                c.addMslAltitudeToLocation(this, loc)
                if (loc.hasMslAltitude()) { altMer = loc.mslAltitudeMeters; alt = altMer; altitudeMsl = true }
            } catch (_: Exception) {}
        }
        val prec = if (loc.hasAccuracy()) loc.accuracy.toDouble() else Double.NaN
        val vit = if (loc.hasSpeed()) loc.speed.toDouble() else Double.NaN
        val cap = if (loc.hasBearing()) loc.bearing.toDouble() else Double.NaN
        val precV = if (loc.hasVerticalAccuracy()) loc.verticalAccuracyMeters.toDouble() else Double.NaN
        gps?.ecrire(t, listOf(
            String.format(Locale.ROOT, "%.7f", loc.latitude), String.format(Locale.ROOT, "%.7f", loc.longitude),
            nombre(alt, 1), nombre(prec, 1), nombre(vit, 2), nombre(cap, 1), nombre(precV, 1),
        ).joinToString(","))
        calcul.position(t, loc.latitude, loc.longitude, if (prec.isNaN()) 99.0 else prec, vit, altMer, precV)
    }

    // déclarées explicitement : ces méthodes n'ont pas d'implémentation par défaut avant Android 11
    @Deprecated("Deprecated in Java")
    override fun onStatusChanged(provider: String?, status: Int, extras: Bundle?) {}
    override fun onProviderEnabled(provider: String) {}
    override fun onProviderDisabled(provider: String) {}

    private fun nombre(v: Double, d: Int): String = if (v.isNaN()) "" else String.format(Locale.ROOT, "%.${d}f", v)

    private fun repere(nom: String?) {
        val t = System.currentTimeMillis()
        reperes.put(JSONObject().apply { put("t_ms", t); put("nom", nom ?: "Repère ${reperes.length() + 1}") })
        Direct.etat.value = Direct.etat.value.copy(nbReperes = reperes.length())
        h?.post { ecrireSession(null) }
    }

    private fun ecrireSession(fin: Long?) {
        val id = id.takeIf { it.isNotEmpty() } ?: return
        val ancien = Sorties.lireSession(this, id)
        val fichiers = (Sorties.fichiers(this, id) - "session.json")
        val j = JSONObject().apply {
            put("format", "trailpoche-1")
            put("id", id)
            put("debut_ms", debut)
            if (fin != null) put("fin_ms", fin) else ancien?.optLong("fin_ms")?.takeIf { it > 0 }?.let { put("fin_ms", it) }
            put("emplacement", prefs.emplacement)
            put("appareil", Sorties.appareilJson())
            put("capteurs", JSONObject().apply {
                capteurAcc?.let { c -> put("acc", JSONObject().apply {
                    put("nom", c.name); put("fournisseur", c.vendor); put("hz_demande", prefs.accHz)
                    if (c.minDelay > 0) put("hz_max", 1_000_000 / c.minDelay)
                    put("relances", relances)
                }) }
                capteurBaro?.let { c -> put("baro", JSONObject().apply {
                    put("nom", c.name); put("fournisseur", c.vendor); put("resolution_hpa", c.resolution.toDouble()); put("hz_demande", prefs.baroHz)
                }) }
            })
            put("gps", JSONObject().apply {
                put("intervalle_s", if (gps != null) prefs.gpsIntervalleS else 0)
                put("altitude", if (altitudeMsl) "msl" else "ellipsoide")
            })
            put("reperes", reperes)
            put("resume", JSONObject().apply {
                put("distance_m", calcul.distance)
                put("dplus_m", calcul.dplus)
                put("dmoins_m", calcul.dmoins)
                put("duree_s", ((fin ?: System.currentTimeMillis()) - debut) / 1000)
            })
            put("fichiers", Sorties.tableau(fichiers))
        }
        try { Sorties.ecrireSession(this, id, j) } catch (_: Exception) {}
    }

    private fun arreter() {
        if (!actif) {
            prefs.sortieEnCours = ""
            ServiceCompat.stopForeground(this, ServiceCompat.STOP_FOREGROUND_REMOVE)
            stopSelf(); return
        }
        actif = false
        sm?.unregisterListener(this)
        try { lm?.removeUpdates(this) } catch (_: Exception) {}
        val handler = h
        val fin = Runnable {
            acc?.fermer(); baro?.fermer(); gps?.fermer()
            ecrireSession(System.currentTimeMillis())
            principal.post {
                try { verrou?.let { if (it.isHeld) it.release() } } catch (_: Exception) {}
                fil?.quitSafely()
                prefs.sortieEnCours = ""
                Direct.etat.value = Direct.etat.value.copy(enregistrement = false, message = "Sortie enregistrée.")
                ServiceCompat.stopForeground(this, ServiceCompat.STOP_FOREGROUND_REMOVE)
                stopSelf()
            }
        }
        if (handler != null) { handler.removeCallbacksAndMessages(null); handler.post(fin) } else fin.run()
    }

    override fun onDestroy() {
        // fermeture inattendue : on sauve ce qui peut l'être ; START_STICKY relancera
        if (actif) {
            actif = false
            sm?.unregisterListener(this)
            try { lm?.removeUpdates(this) } catch (_: Exception) {}
            acc?.fermer(); baro?.fermer(); gps?.fermer()
            ecrireSession(null)
            fil?.quitSafely()
            try { verrou?.let { if (it.isHeld) it.release() } } catch (_: Exception) {}
            Direct.etat.value = Direct.etat.value.copy(enregistrement = false)
        }
        super.onDestroy()
    }

    private fun creerCanal() {
        val nm = getSystemService(NotificationManager::class.java)
        nm.createNotificationChannel(NotificationChannel(CANAL, "Enregistrement de la sortie", NotificationManager.IMPORTANCE_LOW))
    }

    private fun notification(): Notification {
        val ouvrir = PendingIntent.getActivity(this, 0, Intent(this, MainActivity::class.java),
            PendingIntent.FLAG_IMMUTABLE or PendingIntent.FLAG_UPDATE_CURRENT)
        val rep = PendingIntent.getService(this, 2, Intent(this, RecordingService::class.java).setAction(ACTION_REPERE),
            PendingIntent.FLAG_IMMUTABLE or PendingIntent.FLAG_UPDATE_CURRENT)
        return NotificationCompat.Builder(this, CANAL)
            .setSmallIcon(R.drawable.ic_notification)
            .setContentTitle("Sortie en cours d'enregistrement")
            .setContentText("Accéléromètre, baromètre" + (if (prefs.gpsIntervalleS > 0) " et GPS" else ""))
            .setWhen(prefs.debutEnCours.takeIf { it > 0 } ?: System.currentTimeMillis())
            .setUsesChronometer(true)
            .setOngoing(true)
            .setContentIntent(ouvrir)
            .addAction(0, "Repère", rep)
            .setForegroundServiceBehavior(NotificationCompat.FOREGROUND_SERVICE_IMMEDIATE)
            .build()
    }

    companion object {
        const val ACTION_START = "fr.lapec.trailpoche.START"
        const val ACTION_STOP = "fr.lapec.trailpoche.STOP"
        const val ACTION_REPERE = "fr.lapec.trailpoche.REPERE"
        const val EXTRA_NOM = "nom"
        const val CANAL = "course"
        const val NOTIF_ID = 7
        const val G = 9.80665

        fun demarrer(ctx: Context) {
            ContextCompat.startForegroundService(ctx, Intent(ctx, RecordingService::class.java).setAction(ACTION_START))
        }

        fun arreter(ctx: Context) {
            ctx.startService(Intent(ctx, RecordingService::class.java).setAction(ACTION_STOP))
        }

        fun repere(ctx: Context, nom: String? = null) {
            ctx.startService(Intent(ctx, RecordingService::class.java).setAction(ACTION_REPERE).putExtra(EXTRA_NOM, nom))
        }
    }
}
