package dev.openhod.app;

import java.io.ByteArrayOutputStream;
import java.io.File;
import java.io.FileOutputStream;
import java.io.IOException;
import java.io.InputStream;
import java.io.OutputStream;
import java.math.BigDecimal;
import java.net.HttpURLConnection;
import java.net.URL;
import java.nio.charset.StandardCharsets;
import java.util.LinkedHashMap;
import java.util.List;
import java.util.Map;
import java.util.function.BooleanSupplier;
import java.util.function.LongConsumer;

/**
 * Fetches what the Mod Loader asks for when the player looks for newer versions of mods: its own Python has no encrypted
 * connections. What is asked, which hosts it may be sent on to and what an answer means is said by tools/modloader/phone_extras.py and
 * modupdates.py; here nothing is judged. No Android classes here: test_android_settings.py runs it on the PC.
 */
final class ModFetch {
    private static final int REDIRECTS = 5;

    /** Opens a connection; the tests' own server stands behind another one. */
    interface Door {
        HttpURLConnection open(URL url) throws IOException;
    }

    private final Door door;
    private final List<?> hosts;
    private final BooleanSupplier stop;

    /** hosts: where an answer may be sent on to. stop: true when the player pressed Stop. */
    ModFetch(Door door, List<?> hosts, BooleanSupplier stop) {
        this.door = door;
        this.hosts = hosts;
        this.stop = stop;
    }

    /**
     * One answer as phone_extras.py reads it: status, headers and body, or error, or elsewhere. to: the body goes into this file, which is
     * whole or not there; null: it is a text. most: what is read of it, and one byte more. Null: stopped.
     */
    Map<String, Object> get(String address, Map<?, ?> headers, long most, File to, int patience, LongConsumer got) {
        Map<String, Object> out = new LinkedHashMap<>();
        boolean whole = false;
        try {
            URL url = new URL(address);
            for (int n = 0; ; n++) {
                if (!url.getProtocol().equals("https") || !hosts.contains(url.getHost()) || n > REDIRECTS) {
                    out.put("elsewhere", url.toString());
                    return out;
                }
                HttpURLConnection line = door.open(url);
                try {
                    line.setInstanceFollowRedirects(false);
                    line.setConnectTimeout(patience);
                    line.setReadTimeout(patience);
                    line.setUseCaches(false);
                    for (Map.Entry<?, ?> h : headers.entrySet()) {
                        line.setRequestProperty(String.valueOf(h.getKey()), String.valueOf(h.getValue()));
                    }
                    line.setRequestProperty("Accept-Encoding", "identity");   // (Android would pack it, and hide its length)
                    int status = line.getResponseCode();
                    String next = line.getHeaderField("Location");
                    if (status >= 301 && status <= 308 && status != 304 && next != null) {
                        url = new URL(url, next);
                        continue;
                    }
                    out.put("status", new BigDecimal(status));
                    Map<String, Object> said = new LinkedHashMap<>();
                    for (String name : new String[] {"X-RateLimit-Remaining", "X-RateLimit-Reset"}) {
                        if (line.getHeaderField(name) != null) {
                            said.put(name, line.getHeaderField(name));
                        }
                    }
                    out.put("headers", said);
                    if (status != 200) {
                        return out;
                    }
                    ByteArrayOutputStream text = new ByteArrayOutputStream();
                    long count;
                    try (InputStream in = line.getInputStream(); OutputStream into = to == null ? text : new FileOutputStream(to)) {
                        count = copy(in, into, most, got);
                    }
                    if (count < 0) {
                        return null;
                    }
                    long full = line.getContentLengthLong();
                    if (full >= 0 && count <= most && count != full) {
                        throw new IOException("the download broke off");
                    }
                    if (to == null) {
                        out.put("body", new String(text.toByteArray(), StandardCharsets.UTF_8));
                    } else {
                        out.put("file", to.getPath());
                    }
                    whole = true;
                    return out;
                } finally {
                    line.disconnect();
                }
            }
        } catch (IOException | RuntimeException e) {
            out.clear();
            out.put("error", e.getMessage() == null ? e.getClass().getSimpleName() : e.getMessage());
            return out;
        } finally {
            if (to != null && !whole) {
                to.delete();
            }
        }
    }

    /** What was read, at most one byte more than most; -1: stopped. */
    private long copy(InputStream in, OutputStream out, long most, LongConsumer got) throws IOException {
        byte[] buffer = new byte[1 << 15];
        long count = 0;
        while (count <= most) {
            if (stop.getAsBoolean()) {
                return -1;
            }
            int n = in.read(buffer, 0, (int) Math.min(buffer.length, most + 1 - count));
            if (n < 0) {
                break;
            }
            out.write(buffer, 0, n);
            count += n;
            got.accept(count);
        }
        return count;
    }

    /** Every question of a look, one after the other: {address: answer}. After no connection or GitHub's limit the others are left. Null: stopped. */
    Map<String, Object> all(List<?> ask, long most, int patience, LongConsumer got) {
        Map<String, Object> out = new LinkedHashMap<>();
        for (Object o : ask) {
            Map<?, ?> one = (Map<?, ?>) o;
            if (stop.getAsBoolean()) {
                return null;
            }
            got.accept(out.size());
            Map<String, Object> answer = get(String.valueOf(one.get("url")), (Map<?, ?>) one.get("headers"), most, null, patience, n -> { });
            if (answer == null) {
                return null;
            }
            out.put(String.valueOf(one.get("url")), answer);
            Object status = answer.get("status");
            if (answer.containsKey("error") || status instanceof BigDecimal && (((BigDecimal) status).intValue() == 403 || ((BigDecimal) status).intValue() == 429)) {
                break;
            }
        }
        return out;
    }
}
