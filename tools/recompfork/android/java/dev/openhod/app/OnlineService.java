package dev.openhod.app;

import android.app.Notification;
import android.app.NotificationChannel;
import android.app.NotificationManager;
import android.app.PendingIntent;
import android.app.Service;
import android.content.Context;
import android.content.Intent;
import android.net.wifi.WifiManager;
import android.os.IBinder;
import android.util.Log;

/**
 * While the game is in an online room: Android stops an app a few seconds after the player looks at another one, and the room
 * would lose this player after ten (to send the direct code, the host has to leave the game's screen). With this
 * service and its notice the game goes on. It also asks for the Wi-Fi's quick mode.
 */
public class OnlineService extends Service {
    private static final int NOTICE = 2;
    private static final String CHANNEL = "online";
    private WifiManager.WifiLock wifi;

    static void start(Context context) {
        try {
            context.startForegroundService(new Intent(context, OnlineService.class));
        } catch (RuntimeException e) {   // (Android refused: the game plays online all the same while it is in front)
            Log.w("openhodonline", "no notice", e);
        }
    }

    static void stop(Context context) {
        context.stopService(new Intent(context, OnlineService.class));
    }

    /** join: what others join with, for the host; else empty. */
    static void show(Context context, String text, String join) {
        if (running) {
            context.getSystemService(NotificationManager.class).notify(NOTICE, notice(context, text, join));
        }
    }

    private static volatile boolean running;

    private static Notification notice(Context context, String text, String join) {
        Intent game = new Intent(context, GameActivity.class).addFlags(Intent.FLAG_ACTIVITY_NEW_TASK);
        Notification.Builder out = new Notification.Builder(context, CHANNEL)
                .setSmallIcon(Page.noticeIcon(context))
                .setContentTitle("OpenHoD plays online")
                .setContentText(text)
                .setStyle(new Notification.BigTextStyle().bigText(text))
                .setOnlyAlertOnce(true)
                .setContentIntent(PendingIntent.getActivity(context, 1, game, PendingIntent.FLAG_IMMUTABLE))
                .setOngoing(true);
        if (!join.isEmpty()) {
            Intent send = OnlineLink.send(join).addFlags(Intent.FLAG_ACTIVITY_NEW_TASK);
            out.addAction(new Notification.Action.Builder(null, "Send", PendingIntent.getActivity(context, 2, send,
                    PendingIntent.FLAG_IMMUTABLE | PendingIntent.FLAG_UPDATE_CURRENT)).build());
        }
        return out.build();
    }

    @Override
    public void onCreate() {
        super.onCreate();
        getSystemService(NotificationManager.class).createNotificationChannel(
                new NotificationChannel(CHANNEL, "Playing online", NotificationManager.IMPORTANCE_LOW));
        WifiManager manager = getApplicationContext().getSystemService(WifiManager.class);
        if (manager != null) {
            wifi = manager.createWifiLock(WifiManager.WIFI_MODE_FULL_LOW_LATENCY, "openhod:online");
            wifi.setReferenceCounted(false);
            wifi.acquire();
        }
    }

    @Override
    public int onStartCommand(Intent intent, int flags, int startId) {
        startForeground(NOTICE, notice(this, "The game is starting.", ""));
        running = true;
        if (!GameActivity.running) {   // (closed again before Android came to this)
            stopSelf();
        }
        return START_NOT_STICKY;
    }

    @Override
    public void onDestroy() {
        running = false;
        if (wifi != null) {
            wifi.release();
        }
        super.onDestroy();
    }

    @Override
    public IBinder onBind(Intent intent) {
        return null;
    }
}
