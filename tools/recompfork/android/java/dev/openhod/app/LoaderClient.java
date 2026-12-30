package dev.openhod.app;

import android.content.ComponentName;
import android.content.Context;
import android.content.Intent;
import android.content.ServiceConnection;
import android.os.Bundle;
import android.os.Handler;
import android.os.IBinder;
import android.os.Looper;
import android.os.Message;
import android.os.Messenger;
import android.os.ParcelFileDescriptor;
import android.os.RemoteException;
import android.os.SystemClock;
import android.util.Log;

import java.io.IOException;
import java.util.ArrayList;
import java.util.Arrays;
import java.util.Collections;
import java.util.List;
import java.util.Map;

/**
 * Asks LoaderService one thing and gives the answer on the screen's thread. While it works FilesActivity.RUNNING is
 * taken, so the game isn't started and no zip is brought in meanwhile. The screen may go away: the work goes on.
 */
final class LoaderClient implements ServiceConnection {
    interface Done {
        void done(boolean ok, String text);
    }

    /** The whole answer: text as above, and what else the command tells. */
    interface Told {
        void told(boolean ok, String text, Map<?, ?> all);
    }

    private final Context app;
    private final String command;
    private final String argument;
    private final Told done;
    private List<PickedFolder.Opened> files = Collections.emptyList();
    private Map<?, ?> all = Collections.emptyMap();
    private boolean over;
    /** Android may never start a service whose process ended just as it was asked for (a Galaxy Z Fold4, 2026-12-26): then it is asked anew. */
    private static final int TRIES = 3;
    private static final String STOPPED = "The Mod Loader stopped before it was done. Try again.";
    private static final long CONNECTS = 10000;   // (ms)
    private static final long EARLY = 5000;       // (ms; a process that ends later than this ended at its work)
    /** What can be asked twice. */
    private static final List<String> AGAIN = Arrays.asList("prepare", "list", "online", "online_start", "save_records");
    private final Handler main = new Handler(Looper.getMainLooper());
    private final Runnable late = () -> again("The Mod Loader could not start. Close the app and try again.");
    private int tries;
    private long asked;

    private LoaderClient(Context context, String command, String argument, Told done) {
        this.app = context.getApplicationContext();
        this.command = command;
        this.argument = argument;
        this.done = done;
    }

    /** False when something else is running: nothing was asked then. The text has the answer's notes, too. */
    static boolean ask(Context context, String command, String argument, Done done) {
        if (!FilesActivity.RUNNING.compareAndSet(false, true)) {
            return false;
        }
        new LoaderClient(context, command, argument, (ok, text, all) -> {
            String notes = ContentList.notes(all);
            done.done(ok, notes.isEmpty() ? text : text + "\n" + notes);
        }).start();
        return true;
    }

    /** As ask, with open files, which are closed here once the other process has its own. The caller has taken RUNNING. */
    static void ask(Context context, String command, List<PickedFolder.Opened> files, Told done) {
        LoaderClient client = new LoaderClient(context, command, "", done);
        client.files = files;
        client.start();
    }

    /** As ask with files, without any. The caller has taken RUNNING. */
    static void ask(Context context, String command, String argument, Told done) {
        new LoaderClient(context, command, argument, done).start();
    }

    private void start() {
        tries++;
        if (app.bindService(new Intent(app, LoaderService.class), this, Context.BIND_AUTO_CREATE)) {
            main.postDelayed(late, CONNECTS);
        } else {
            main.post(() -> end(false, "The Mod Loader could not start."));
        }
    }

    /** The service didn't come, or went before it can have done anything: another one, without Android's own waiting time. */
    private void again(String why) {
        main.removeCallbacks(late);
        if (over) {
            return;
        }
        if (tries >= TRIES) {
            end(false, why);
            return;
        }
        Log.w("openhodloader", command + ": asked again");
        app.unbindService(this);
        start();
    }

    @Override
    public void onServiceConnected(ComponentName name, IBinder binder) {
        main.removeCallbacks(late);
        if (over) {
            return;
        }
        asked = SystemClock.elapsedRealtime();
        Message message = Message.obtain();
        Bundle data = new Bundle();
        data.putString(LoaderService.COMMAND, command);
        data.putString(LoaderService.ARGUMENT, argument);
        ArrayList<ParcelFileDescriptor> open = new ArrayList<>();
        ArrayList<String> names = new ArrayList<>();
        long[] sizes = new long[files.size()];
        for (PickedFolder.Opened one : files) {
            sizes[open.size()] = one.size;
            open.add(one.file);
            names.add(one.name);
        }
        data.putParcelableArrayList(LoaderService.FILES, open);
        data.putStringArrayList(LoaderService.NAMES, names);
        data.putLongArray(LoaderService.SIZES, sizes);
        message.setData(data);
        message.replyTo = new Messenger(new Handler(Looper.getMainLooper(), answer -> {
            String json = answer.getData().getString(LoaderService.ANSWER, "");
            try {
                Object value = Json.read(json);
                all = value instanceof Map ? (Map<?, ?>) value : Collections.emptyMap();
            } catch (IOException e) {
                all = Collections.emptyMap();
            }
            Object text = all.get("text");
            end(Boolean.TRUE.equals(all.get("ok")), text instanceof String ? (String) text : "The Mod Loader gave no answer.");
            return true;
        }));
        try {
            new Messenger(binder).send(message);
        } catch (RemoteException e) {
            onServiceDisconnected(name);
        }
        closeFiles();
    }

    private void closeFiles() {
        PickedFolder.close(files);
        files = Collections.emptyList();
    }

    /** Its process died before it answered (Android needed the memory, or it crashed). */
    @Override
    public void onServiceDisconnected(ComponentName name) {
        if (!over && AGAIN.contains(command) && SystemClock.elapsedRealtime() - asked < EARLY) {
            again(STOPPED);
            return;
        }
        end(false, STOPPED);
    }

    @Override
    public void onNullBinding(ComponentName name) {
        end(false, "The Mod Loader could not start.");
    }

    private void end(boolean ok, String text) {
        if (over) {
            return;
        }
        over = true;
        main.removeCallbacks(late);
        closeFiles();
        app.unbindService(this);
        FilesActivity.RUNNING.set(false);
        done.told(ok, text.isEmpty() ? text : Character.toUpperCase(text.charAt(0)) + text.substring(1), all);
    }
}
