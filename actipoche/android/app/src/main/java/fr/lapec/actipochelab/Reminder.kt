package fr.lapec.actipochelab

import android.app.AlarmManager
import android.app.NotificationChannel
import android.app.NotificationManager
import android.app.PendingIntent
import android.content.BroadcastReceiver
import android.content.Context
import android.content.Intent
import android.content.pm.PackageManager
import android.os.Build
import androidx.core.app.NotificationCompat
import androidx.core.app.NotificationManagerCompat
import androidx.core.content.ContextCompat
import java.time.DayOfWeek
import java.time.LocalDate
import java.time.LocalDateTime
import java.time.ZoneId

/** Rappel quotidien « pensez à lancer l'enregistrement ». */
object Reminder {
    private const val CHANNEL = "rappel"
    private const val NOTIF_ID = 2

    private fun pending(ctx: Context): PendingIntent =
        PendingIntent.getBroadcast(ctx, 10, Intent(ctx, ReminderReceiver::class.java),
            PendingIntent.FLAG_IMMUTABLE or PendingIntent.FLAG_UPDATE_CURRENT)

    /** (Re)programme le rappel selon les réglages ; l'annule s'il est désactivé. */
    fun schedule(ctx: Context) {
        val prefs = Prefs(ctx)
        val am = ctx.getSystemService(AlarmManager::class.java)
        am.cancel(pending(ctx))
        if (!prefs.reminderEnabled) return
        val zone = ZoneId.systemDefault()
        var next = LocalDate.now(zone).atTime(prefs.reminderHour, prefs.reminderMinute)
        if (!next.isAfter(LocalDateTime.now(zone))) next = next.plusDays(1)
        val first = next.atZone(zone).toInstant().toEpochMilli()
        // alarme non exacte (aucune autorisation spéciale), répétée chaque jour
        am.setInexactRepeating(AlarmManager.RTC_WAKEUP, first, AlarmManager.INTERVAL_DAY, pending(ctx))
    }

    fun notify(ctx: Context) {
        val prefs = Prefs(ctx)
        if (!prefs.reminderEnabled || LiveState.recording.value || prefs.recordingUntil > System.currentTimeMillis()) return
        val dow = LocalDate.now().dayOfWeek
        if (prefs.reminderWeekdaysOnly && (dow == DayOfWeek.SATURDAY || dow == DayOfWeek.SUNDAY)) return
        if (Build.VERSION.SDK_INT >= 33 &&
            ContextCompat.checkSelfPermission(ctx, android.Manifest.permission.POST_NOTIFICATIONS) !=
            PackageManager.PERMISSION_GRANTED) return
        if (Build.VERSION.SDK_INT >= 26) {
            ctx.getSystemService(NotificationManager::class.java).createNotificationChannel(
                NotificationChannel(CHANNEL, "Rappel quotidien", NotificationManager.IMPORTANCE_DEFAULT))
        }
        val open = PendingIntent.getActivity(ctx, 0, Intent(ctx, MainActivity::class.java),
            PendingIntent.FLAG_IMMUTABLE or PendingIntent.FLAG_UPDATE_CURRENT)
        val n = NotificationCompat.Builder(ctx, CHANNEL)
            .setSmallIcon(R.drawable.ic_notification)
            .setContentTitle("AccéléroAP")
            .setContentText("Pensez à lancer l'enregistrement de la journée.")
            .setContentIntent(open)
            .setAutoCancel(true)
            .build()
        try {
            NotificationManagerCompat.from(ctx).notify(NOTIF_ID, n)
        } catch (_: SecurityException) {
        }
    }
}

class ReminderReceiver : BroadcastReceiver() {
    override fun onReceive(context: Context, intent: Intent) {
        Reminder.notify(context)
    }
}

class BootReceiver : BroadcastReceiver() {
    override fun onReceive(context: Context, intent: Intent) {
        if (intent.action != Intent.ACTION_BOOT_COMPLETED) return
        Reminder.schedule(context)
        // redémarrage du téléphone pendant un enregistrement : on le reprend
        if (Prefs(context).recordingUntil > System.currentTimeMillis()) {
            try {
                ContextCompat.startForegroundService(context,
                    Intent(context, RecordingService::class.java).setAction(RecordingService.ACTION_CHECK))
            } catch (_: Exception) {
            }
        }
    }
}
