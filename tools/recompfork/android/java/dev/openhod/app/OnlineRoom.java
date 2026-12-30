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
import android.system.ErrnoException;
import android.system.Os;
import android.system.OsConstants;
import android.util.Log;

import java.io.IOException;
import java.util.ArrayList;
import java.util.Collections;
import java.util.Map;
import java.util.function.Consumer;

/**
 * The Mod Loader's room beside a running online game: the other players' setups, and the host's files (phone_room.py, in
 * LoaderService's process until the game ends). OnlineLink hands it the game's lines; OnlineActivity shows what it says. It doesn't take
 * FilesActivity.RUNNING: whatever else asks the Mod Loader is refused while the game runs.
 */
final class OnlineRoom implements ServiceConnection {
    private static final String TAG = "openhodonline";
    /** A process that Android ended is started again, but not for ever. */
    private static final int TRIES = 3;
    private static volatile OnlineRoom current;

    private final Context app;
    private final Consumer<String> game;
    private final Runnable changed;
    private final Handler main = new Handler(Looper.getMainLooper());
    private volatile Map<?, ?> now = Collections.emptyMap();
    private RoomRelay relay;   // (this and the four below: with the lock)
    private String online;
    private boolean asked;
    private boolean over;
    private int tries;

    /** game: takes a line for the game, on any thread. changed: called on the screen's thread. */
    OnlineRoom(Context context, Consumer<String> game, Runnable changed) {
        this.app = context.getApplicationContext();
        this.game = game;
        this.changed = changed;
        current = this;
    }

    /** What the page shows (phone_room.py view); empty while there is nothing. */
    static Map<?, ?> shown() {
        OnlineRoom room = current;
        return room == null ? Collections.emptyMap() : room.now;
    }

    /** From the page: {"do": ...}. */
    static void ask(Map<String, Object> what) {
        OnlineRoom room = current;
        if (room != null) {
            room.pass(Json.write(what).replace("\n", ""));
        }
    }

    Map<?, ?> now() {
        return now;
    }

    /** A line of the game's. The Mod Loader is started with the first one that tells of a room. */
    void line(String line) {
        boolean begin = false;
        synchronized (this) {
            if (line.startsWith("{\"online\"")) {
                online = line;   // (the game tells it again only when it changed)
                begin = !asked && !over;
                asked = true;
            }
        }
        if (begin) {
            main.post(this::bind);
        }
        pass(line);
    }

    private synchronized void pass(String line) {
        if (relay != null) {
            relay.line(line);
        }
    }

    private void bind() {
        synchronized (this) {
            if (over) {
                return;
            }
        }
        if (!app.bindService(new Intent(app, LoaderService.class), this, Context.BIND_AUTO_CREATE)) {
            Log.w(TAG, "the Mod Loader could not start: no setups, no files");
            unbind();
        }
    }

    /** With the game's screen. */
    void end() {
        synchronized (this) {
            over = true;
        }
        stopped();
        unbind();
        if (current == this) {
            current = null;
        }
    }

    private void unbind() {
        try {
            app.unbindService(this);
        } catch (IllegalArgumentException e) {
            // (it wasn't bound)
        }
    }

    private void stopped() {
        synchronized (this) {
            if (relay != null) {
                relay.end();
                relay = null;
            }
        }
        now = Collections.emptyMap();
        main.post(changed);
    }

    @Override
    public void onServiceConnected(ComponentName name, IBinder binder) {
        ParcelFileDescriptor[] pair;
        synchronized (this) {
            if (over || ++tries > TRIES) {
                return;
            }
        }
        try {
            pair = ParcelFileDescriptor.createSocketPair();
        } catch (IOException e) {
            Log.w(TAG, "no link to the Mod Loader", e);
            return;
        }
        Message message = Message.obtain();
        Bundle data = new Bundle();
        data.putString(LoaderService.COMMAND, "online_room");
        data.putParcelableArrayList(LoaderService.FILES, new ArrayList<>(Collections.singletonList(pair[1])));
        data.putStringArrayList(LoaderService.NAMES, new ArrayList<>(Collections.singletonList("room")));
        data.putLongArray(LoaderService.SIZES, new long[1]);
        message.setData(data);
        message.replyTo = new Messenger(new Handler(Looper.getMainLooper(), answer -> {
            stopped();
            boolean early;
            synchronized (this) {
                early = !over;
            }
            if (early) {   // (it could not start, or broke off)
                take(Collections.singletonMap("text", "The Mod Loader stopped: the others' setups and the host's files can't be shown in this game."));
            }
            return true;
        }));
        boolean sent = true;
        try {
            new Messenger(binder).send(message);
        } catch (RemoteException e) {
            sent = false;   // (onServiceDisconnected comes)
        }
        try {
            pair[1].close();   // (the other process has its own now)
            if (!sent) {
                pair[0].close();
                return;
            }
        } catch (IOException e) {
            Log.w(TAG, "close", e);
        }
        RoomRelay made;
        try {   // (a stream each: closing one must not take the other's number from it)
            made = new RoomRelay(new ParcelFileDescriptor.AutoCloseInputStream(pair[0].dup()),
                    new Ending(pair[0]), game, this::take);
        } catch (IOException e) {
            Log.w(TAG, "no link to the Mod Loader", e);
            return;
        }
        synchronized (this) {
            relay = made;
            if (online != null) {
                made.line(online);
            }
            if (over) {
                made.end();
            }
        }
        made.start();
    }

    /** Closing it ends both directions, also for a thread that waits in the other stream. */
    private static final class Ending extends ParcelFileDescriptor.AutoCloseOutputStream {
        private final ParcelFileDescriptor pair;

        Ending(ParcelFileDescriptor pair) {
            super(pair);
            this.pair = pair;
        }

        @Override
        public void close() throws IOException {
            try {
                if (pair.getFileDescriptor().valid()) {
                    Os.shutdown(pair.getFileDescriptor(), OsConstants.SHUT_RDWR);
                }
            } catch (ErrnoException | IllegalStateException e) {
                // (the other end is gone, or this one is closed already)
            }
            super.close();
        }
    }

    private void take(Map<?, ?> room) {
        now = room;
        main.post(changed);
    }

    /** Android ended its process; it is started again, and onServiceConnected comes once more. */
    @Override
    public void onServiceDisconnected(ComponentName name) {
        Log.w(TAG, "the Mod Loader's process is gone");
        stopped();
    }

    @Override
    public void onNullBinding(ComponentName name) {
        unbind();
    }
}
