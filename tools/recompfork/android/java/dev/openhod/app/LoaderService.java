package dev.openhod.app;

import android.app.Notification;
import android.app.NotificationChannel;
import android.app.NotificationManager;
import android.app.PendingIntent;
import android.app.Service;
import android.content.Intent;
import android.content.res.AssetManager;
import android.os.Bundle;
import android.os.Handler;
import android.os.HandlerThread;
import android.os.IBinder;
import android.os.Message;
import android.os.Messenger;
import android.os.ParcelFileDescriptor;
import android.os.PowerManager;
import android.os.RemoteException;
import android.system.ErrnoException;
import android.system.OsConstants;
import android.util.Log;

import java.io.BufferedInputStream;
import java.io.File;
import java.io.FileNotFoundException;
import java.io.FileOutputStream;
import java.io.IOException;
import java.io.InputStream;
import java.io.OutputStream;
import java.math.BigDecimal;
import java.nio.charset.StandardCharsets;
import java.util.ArrayList;
import java.util.LinkedHashMap;
import java.util.List;
import java.util.Map;
import java.util.concurrent.atomic.AtomicInteger;
import java.util.zip.ZipEntry;
import java.util.zip.ZipInputStream;

/**
 * The Mod Loader: the PC's Python code (tools/modloader/phone.py) in a process of its own, away from the game, whose
 * library has to be the first to load the shared C++ library. LoaderClient asks, this answers with phone.py's JSON.
 * Python and the tools come in the app as zips (android_app.py) and are unpacked once for each version of the app.
 */
public class LoaderService extends Service {
    static final String COMMAND = "command";
    static final String ARGUMENT = "argument";
    static final String ANSWER = "answer";
    /** Open files of the player's folder (PickedFolder) for phone_game.py, with their names and sizes; OnlineRoom's link. */
    static final String FILES = "files";
    static final String NAMES = "names";
    static final String SIZES = "sizes";
    private static final String TAG = "openhodloader";

    /** Python's thread. It stays when the service ends, for the next one in this process: Python can't be started twice. */
    private static HandlerThread thread;
    /** Whether the thread is at work whose answer isn't sent yet. */
    private static volatile boolean working;
    private static final Handler LATER = new Handler(android.os.Looper.getMainLooper());
    private static final Runnable END = () -> android.os.Process.killProcess(android.os.Process.myPid());
    /**
     * How long the process waits for the next question before it ends. It ended at once until 2026-12-26: whoever asked in that moment
     * (a prepare right after an online start) had asked a dying process, and Android started no other: the page waited for ever.
     */
    private static final long STAYS = 3000;
    private Messenger messenger;
    /** Builds asked for and not over yet, and whether the notice is there (that one only on the main thread). */
    private final AtomicInteger builds = new AtomicInteger();
    private volatile boolean mods;   // (the build is of the mods, not of the game)
    private boolean noticed;

    private static native String python(String home, String tools, String folder, String command, String argument);

    @Override
    public void onCreate() {
        super.onCreate();
        LATER.removeCallbacks(END);
        if (thread == null) {
            thread = new HandlerThread("openhod-python", android.os.Process.THREAD_PRIORITY_DEFAULT);
            thread.start();
        }
        messenger = new Messenger(new Handler(thread.getLooper(), this::handle));
    }

    /**
     * A build takes many minutes. The service starts itself for it (building) and has a notice then: Android doesn't end it and
     * its compilers as background work when the player looks at another app. Android wants the notice after every such start,
     * also when the build is over by then.
     */
    @Override
    public int onStartCommand(Intent intent, int flags, int startId) {
        NotificationManager notices = getSystemService(NotificationManager.class);
        notices.createNotificationChannel(new NotificationChannel("build", "Building the game", NotificationManager.IMPORTANCE_LOW));
        Intent open = new Intent().setClassName(this, "dev.openhod.app.Files")
                .addFlags(Intent.FLAG_ACTIVITY_NEW_TASK | Intent.FLAG_ACTIVITY_CLEAR_TOP | Intent.FLAG_ACTIVITY_SINGLE_TOP);   // (the page that is there)
        startForeground(1, new Notification.Builder(this, "build")
                .setSmallIcon(Page.noticeIcon(this))
                .setContentTitle(mods ? "OpenHoD gets your mods ready" : OwnProgram.before(this) ? "OpenHoD updates your game" : "OpenHoD builds your game")
                .setContentText("Tap to see how far it is.")
                .setContentIntent(PendingIntent.getActivity(this, 0, open, PendingIntent.FLAG_IMMUTABLE))
                .setOngoing(true).build());
        noticed = true;
        endNotice();
        return START_NOT_STICKY;
    }

    private void endNotice() {
        if (noticed && builds.get() == 0) {
            noticed = false;
            stopForeground(STOP_FOREGROUND_REMOVE);
            stopSelf();
        }
    }

    /** A build of the game: also known to a later process of the app's screens (Building). */
    private boolean build(Message message) {
        try (Building.Mark mark = Building.begin(getFilesDir())) {
            return longWork(message);
        }
    }

    /** What may take minutes: with the notice, and with the processor awake while the screen is off. */
    private boolean longWork(Message message) {
        mods = "prepare".equals(message.getData().getString(COMMAND));
        builds.incrementAndGet();
        PowerManager.WakeLock awake = getSystemService(PowerManager.class).newWakeLock(PowerManager.PARTIAL_WAKE_LOCK, "openhod:build");
        awake.setReferenceCounted(false);
        try {
            awake.acquire(6 * 3600 * 1000L);
            try {
                startForegroundService(new Intent(this, LoaderService.class));
            } catch (RuntimeException e) {   // (Android refused: the build runs all the same while the app is open)
                Log.w(TAG, "no notice", e);
            }
            try (DeviceState state = new DeviceState(this)) {
                return answer(message);
            }
        } finally {
            awake.release();
            builds.decrementAndGet();
            new Handler(getMainLooper()).post(this::endNotice);
        }
    }

    @Override
    public IBinder onBind(Intent intent) {
        return messenger.getBinder();
    }

    /** Nobody waits for an answer any more. What still runs then (a room whose game is over) ends with the process. */
    @Override
    public void onDestroy() {
        super.onDestroy();
        if (working) {
            END.run();
        } else {
            LATER.postDelayed(END, STAYS);
        }
    }

    private boolean handle(Message message) {
        working = true;
        try {
            return work(message);
        } finally {
            working = false;
        }
    }

    private boolean work(Message message) {
        String command = message.getData().getString(COMMAND);
        if ("prepare".equals(command) && OwnProgram.needed(this)) {   // (it may build a character's program part: phone.py)
            return longWork(message);
        }
        return "game_build".equals(command) ? build(message) : answer(message);
    }

    private boolean answer(Message message) {
        Bundle asked = message.getData();
        String answer;
        try {
            File home = ready();
            TomlFile.write(new File(home, "app.json"),   // (phone.py: another folder after each installation)
                    Json.write(java.util.Collections.singletonMap("lib", getApplicationInfo().nativeLibraryDir)));
            long start = System.nanoTime();
            answer = python(home.getPath(), new File(home, "tools/modloader").getPath(), getFilesDir().getPath(),
                    asked.getString(COMMAND, ""), argument(asked, new File(home, "kit")));
            Log.i(TAG, asked.getString(COMMAND) + " took " + (System.nanoTime() - start) / 1000000 + " ms"
                    + ("online_start".equals(asked.getString(COMMAND)) || "take_rom".equals(asked.getString(COMMAND)) ? "" : ": " + answer));   // (a room's key; names of the player's files)
        } catch (IOException | LinkageError e) {
            Log.w(TAG, "loader", e);
            answer = "{\"ok\": false, \"text\": " + quoted("the Mod Loader could not start: " + e.getMessage()) + "}";
        }
        if ("game_build".equals(asked.getString(COMMAND))) {
            Building.said(getFilesDir(), answer);
        }
        Message out = Message.obtain();
        Bundle data = new Bundle();
        data.putString(ANSWER, answer);
        out.setData(data);
        working = false;   // (the page may ask the next thing as soon as it has the answer)
        try {
            message.replyTo.send(out);
        } catch (RemoteException e) {
            Log.w(TAG, "nobody waits for the answer any more, or it is too large (" + answer.length() + " characters)");
            data.putString(ANSWER, "{\"ok\": false, \"text\": \"There is too much to show here.\"}");   // (too large for Android's messages: the page would wait for ever)
            try {
                message.replyTo.send(out);
            } catch (RemoteException gone) {
                Log.w(TAG, "nobody waits for the answer any more");
            }
        }
        return true;
    }

    /** Files go to Python as numbers; it closes them. When Python can't start they end with this process. */
    @SuppressWarnings("deprecation")
    private String argument(Bundle asked, File kit) {
        List<ParcelFileDescriptor> files = asked.getParcelableArrayList(FILES);
        List<String> names = asked.getStringArrayList(NAMES);
        long[] sizes = asked.getLongArray(SIZES);
        if (files == null || names == null || sizes == null || !asked.getString(COMMAND, "").startsWith("game_")
                && !"online_room".equals(asked.getString(COMMAND))) {
            return asked.getString(ARGUMENT, "");
        }
        List<Object> list = new ArrayList<>();
        for (int i = 0; i < files.size(); i++) {
            Map<String, Object> one = new LinkedHashMap<>();
            one.put("name", names.get(i));
            one.put("fd", new BigDecimal(files.get(i).detachFd()));
            one.put("size", new BigDecimal(sizes[i]));
            list.add(one);
        }
        Map<String, Object> all = new LinkedHashMap<>();
        all.put("files", list);
        if (kit.isDirectory()) {
            all.put("kit", kit.getPath());
            all.put("lib", getApplicationInfo().nativeLibraryDir);
        }
        return Json.write(all);
    }

    private static String quoted(String text) {
        return Json.write(text).trim();
    }

    /** The folder with Python and the tools of this version of the app, unpacked when it isn't there yet. */
    private File ready() throws IOException {
        AssetManager assets = getAssets();
        String version;
        try (InputStream in = assets.open("loader/version.txt")) {
            version = new String(readAll(in), StandardCharsets.US_ASCII).trim();
        } catch (FileNotFoundException e) {
            throw new IOException("this app was built without it", e);
        }
        File all = new File(getFilesDir(), "loader");
        File home = new File(all, version);
        if (!home.isDirectory()) {
            deleteAll(all);   // (another version's, or one that broke off)
            new File(getFilesDir(), "modloader/problems.json").delete();   // (what an older one couldn't run: ModList.java)
            new File(getFilesDir(), "modloader/options.json").delete();
            new File(getFilesDir(), "modloader/built_in.json").delete();
            File fresh = new File(all, version + ".part");
            try {
                for (String zip : new String[] {"loader/python.zip", "loader/tools.zip"}) {
                    try (InputStream in = assets.open(zip)) {
                        unpack(in, fresh);
                    }
                }
                if (OwnProgram.needed(this)) {   // (what making the game's program takes)
                    try (InputStream in = assets.open("loader/kit.zip")) {
                        unpack(in, new File(fresh, "kit"));
                    }
                }
            } catch (IOException e) {
                boolean full = full(e) || getFilesDir().getUsableSpace() < 1 << 20;   // (a folder that can't be made gives no cause)
                deleteAll(all);   // (a half one would take the last space, which the game needs for its saves)
                throw full ? new IOException("the device has no free space left. Free some (it needs about "
                        + (OwnProgram.needed(this) ? 200 : 100) + " MB) and try again", e) : e;
            }
            if (!fresh.renameTo(home)) {
                throw new IOException("its files can't be put in place");
            }
        }
        try (InputStream in = assets.open("loader/openhod.json")) {   // (what this build of the game can do)
            TomlFile.write(new File(getFilesDir(), "openhod.json"), new String(readAll(in), StandardCharsets.UTF_8));
        }
        System.loadLibrary("openhodpython");
        return home;
    }

    private static boolean full(Throwable e) {
        for (; e != null; e = e.getCause()) {
            if (e instanceof ErrnoException && ((ErrnoException) e).errno == OsConstants.ENOSPC) {
                return true;
            }
        }
        return false;
    }

    private static void unpack(InputStream from, File to) throws IOException {
        byte[] buffer = new byte[1 << 16];
        String top = to.getCanonicalPath() + File.separator;
        ZipInputStream zip = new ZipInputStream(new BufferedInputStream(from, 1 << 16));
        for (ZipEntry entry; (entry = zip.getNextEntry()) != null; ) {
            File target = new File(to, entry.getName());
            if (entry.isDirectory()) {
                continue;
            }
            if (!target.getCanonicalPath().startsWith(top)) {
                throw new IOException("a file outside its folder: " + entry.getName());
            }
            File parent = target.getParentFile();
            if (!parent.isDirectory() && !parent.mkdirs()) {
                throw new IOException("can't make " + parent);
            }
            try (OutputStream out = new FileOutputStream(target)) {
                for (int n; (n = zip.read(buffer)) > 0; ) {
                    out.write(buffer, 0, n);
                }
            }
        }
    }

    private static byte[] readAll(InputStream in) throws IOException {
        java.io.ByteArrayOutputStream out = new java.io.ByteArrayOutputStream();
        byte[] buffer = new byte[1 << 14];
        for (int n; (n = in.read(buffer)) > 0; ) {
            out.write(buffer, 0, n);
        }
        return out.toByteArray();
    }

    private static void deleteAll(File file) {
        File[] list = file.listFiles();
        if (list != null) {
            for (File f : list) {
                deleteAll(f);
            }
        }
        file.delete();
    }
}
