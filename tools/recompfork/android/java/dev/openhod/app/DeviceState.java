package dev.openhod.app;

import android.app.ActivityManager;
import android.content.Context;
import android.content.Intent;
import android.content.IntentFilter;
import android.os.BatteryManager;
import android.os.PowerManager;
import android.util.Log;

import java.io.File;
import java.io.IOException;
import java.math.BigDecimal;
import java.util.LinkedHashMap;
import java.util.List;
import java.util.Map;

/**
 * What can make a build slow: heat, a low battery, power saving, an app nobody looks at. While LoaderService builds it is
 * written into a file every few seconds; phone_code.py puts it into the build report. The page warns before a build.
 */
final class DeviceState implements AutoCloseable {
    static final String FILE = ".build_device";
    private static final int EVERY = 10000;   // (ms; phone_code.py takes nothing older than a minute)
    private static final int LOW = 20;

    private final Context context;
    private final Thread thread;

    DeviceState(Context context) {
        this.context = context;
        thread = new Thread(this::watch, "openhod-device");
        thread.setDaemon(true);
        thread.start();
    }

    private void watch() {
        File file = new File(context.getFilesDir(), FILE);
        try {
            while (true) {
                try {
                    TomlFile.write(file, Json.write(now(context)));
                } catch (IOException | RuntimeException e) {   // (the build goes on without it)
                    Log.w("openhodloader", "device state", e);
                }
                Thread.sleep(EVERY);
            }
        } catch (InterruptedException e) {
            file.delete();
        }
    }

    @Override
    public void close() {
        thread.interrupt();
        try {
            thread.join(2000);
        } catch (InterruptedException e) {
            Thread.currentThread().interrupt();
        }
    }

    private static Map<String, Object> now(Context context) {
        Map<String, Object> out = new LinkedHashMap<>();
        PowerManager power = context.getSystemService(PowerManager.class);
        out.put("heat", new BigDecimal(power.getCurrentThermalStatus()));
        int[] battery = battery(context);
        if (battery != null) {
            out.put("battery", new BigDecimal(battery[0]));
            out.put("charging", battery[1] != 0);
        }
        out.put("saving", power.isPowerSaveMode());
        out.put("seen", power.isInteractive() && inFront(context));
        return out;
    }

    /** The process of the app's screens is the one the player looks at. (Android names only this app's own processes here.) */
    private static boolean inFront(Context context) {
        List<ActivityManager.RunningAppProcessInfo> all = context.getSystemService(ActivityManager.class).getRunningAppProcesses();
        if (all != null) {
            for (ActivityManager.RunningAppProcessInfo one : all) {
                if (one.processName.equals(context.getPackageName())) {
                    return one.importance <= ActivityManager.RunningAppProcessInfo.IMPORTANCE_FOREGROUND;
                }
            }
        }
        return false;
    }

    /** {percent, whether a charger is in}, null when Android doesn't say. */
    private static int[] battery(Context context) {
        Intent now = context.registerReceiver(null, new IntentFilter(Intent.ACTION_BATTERY_CHANGED));
        int level = now == null ? -1 : now.getIntExtra(BatteryManager.EXTRA_LEVEL, -1);
        int scale = now == null ? 0 : now.getIntExtra(BatteryManager.EXTRA_SCALE, 0);
        return level < 0 || scale <= 0 ? null : new int[] {level * 100 / scale, now.getIntExtra(BatteryManager.EXTRA_PLUGGED, 0)};
    }

    /** What the player should know before a long build, "" when nothing speaks against it. */
    static String warning(Context context) {
        int[] battery = battery(context);
        return warning(battery == null ? 100 : battery[0], battery != null && battery[1] != 0,
                context.getSystemService(PowerManager.class).isPowerSaveMode());
    }

    static String warning(int percent, boolean charger, boolean saving) {
        String out = "";
        if (percent < LOW) {
            out += "\n\nThe battery is at " + percent + " %. " + (charger ? "Leave the charger in, or let it charge first."
                    : "Plug in the charger before you build: it takes long and uses much power.");
        }
        return saving ? out + "\n\nPower saving is on. It can make the device slower: turn it off for the build." : out;
    }
}
