package dev.openhod.app;

import java.io.BufferedReader;
import java.io.IOException;
import java.io.InputStream;
import java.io.InputStreamReader;
import java.io.OutputStream;
import java.nio.charset.StandardCharsets;
import java.util.Map;
import java.util.concurrent.LinkedBlockingQueue;
import java.util.function.Consumer;

/**
 * The lines between the running game's live link and the Mod Loader's room (tools/modloader/phone_room.py). The game is never
 * kept waiting: its lines queue here. Only messages for other players' Mod Loaders go from there to the game. No Android
 * classes here: tools/recompfork/test_phone_room.py runs it on the PC.
 */
final class RoomRelay {
    /** Far more than comes at once (roomshare.py: two pieces of a file under way). Full: the Mod Loader hangs, and is let go. */
    private static final int MOST = 64;
    private static final String END = "";

    private final InputStream in;
    private final OutputStream out;
    private final Consumer<String> game;
    private final Consumer<Map<?, ?>> room;
    private final LinkedBlockingQueue<String> lines = new LinkedBlockingQueue<>();

    /** game: takes a line for the game. room: what the page shows, whenever it changed. Both are called on a thread of this. */
    RoomRelay(InputStream in, OutputStream out, Consumer<String> game, Consumer<Map<?, ?>> room) {
        this.in = in;
        this.out = out;
        this.game = game;
        this.room = room;
    }

    void start() {
        new Thread(this::write, "openhod-room-out").start();
        new Thread(this::read, "openhod-room-in").start();
    }

    /** A line of the game's, or what the page asks for. Never waits. */
    void line(String line) {
        if (lines.size() >= MOST) {
            end();
        } else if (!line.isEmpty()) {
            lines.add(line);
        }
    }

    /** What was handed in before still goes out; then the Mod Loader sees the end. */
    void end() {
        lines.add(END);
    }

    private void write() {
        try {
            for (String line; !(line = lines.take()).equals(END); ) {
                out.write((line + "\n").getBytes(StandardCharsets.UTF_8));
                out.flush();
            }
        } catch (IOException | InterruptedException e) {
            // (the Mod Loader's process is gone)
        } finally {
            close(out);
            close(in);
        }
    }

    private void read() {
        try (BufferedReader from = new BufferedReader(new InputStreamReader(in, StandardCharsets.UTF_8))) {
            for (String line; (line = from.readLine()) != null; ) {
                if (line.startsWith("{\"ctl\":")) {
                    game.accept(line);
                    continue;
                }
                Object read;
                try {
                    read = Json.read(line);
                } catch (IOException e) {
                    continue;
                }
                Object now = read instanceof Map ? ((Map<?, ?>) read).get("room") : null;
                if (now instanceof Map) {
                    room.accept((Map<?, ?>) now);
                }
            }
        } catch (IOException e) {
            // (as above)
        } finally {
            end();
        }
    }

    private static void close(java.io.Closeable one) {
        try {
            one.close();
        } catch (IOException e) {
            // (nothing is left to do with it)
        }
    }
}
