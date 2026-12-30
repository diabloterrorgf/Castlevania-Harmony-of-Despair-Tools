package dev.openhod.app;

import java.io.EOFException;
import java.io.File;
import java.io.FileInputStream;
import java.io.FileOutputStream;
import java.io.FilterInputStream;
import java.io.IOException;
import java.io.InputStream;
import java.io.OutputStream;
import java.util.Arrays;
import java.util.function.ObjLongConsumer;
import java.util.zip.ZipEntry;
import java.util.zip.ZipInputStream;
import java.util.zip.ZipOutputStream;

/**
 * The zip of "Export saves" and "Bring saves in", which may also hold the game (HoD Tools' zip for a phone). Everything is unpacked into
 * a folder of its own first; what then happens to the saves is SaveChange's.
 */
final class SaveZip {
    static final String ASSETS = "assets";
    private static final String SAVES = OldNames.SAVES;
    private static final String CACHE = SAVES + "/cache";
    /** Beside the saves in a zip of this app: its files have the times they were saved at. In those of apps before 1.0.0 all have the time of the export. */
    private static final String TIMES = "openhod_saves.txt";

    /** What a zip held. */
    boolean game;
    int count;
    long bytes;
    /** Its files' times are the times they were saved at. */
    boolean times;

    /** progress: files so far, bytes so far; now and then. */
    static SaveZip unpack(InputStream in, File work, ObjLongConsumer<Integer> progress) throws IOException {
        try {
            return read(in, work, progress);
        } catch (EOFException e) {
            throw new IOException(CUT, e);
        }
    }

    private static final String CUT = "the zip is not whole: copy or export it again";

    private static SaveZip read(InputStream in, File work, ObjLongConsumer<Integer> progress) throws IOException {
        SaveZip found = new SaveZip();
        Tail tail = new Tail(in);
        byte[] buffer = new byte[1 << 16];
        String root = work.getCanonicalPath() + File.separator;
        ZipInputStream zip = new ZipInputStream(tail);
        for (ZipEntry entry; (entry = zip.getNextEntry()) != null; ) {
            String name = inside(entry.getName());
            if (entry.getName().equals(TIMES)) {
                found.times = true;
            }
            if (name == null || entry.isDirectory()) {
                continue;
            }
            File target = new File(work, name);
            if (!target.getCanonicalPath().startsWith(root)) {
                continue;   // a name that climbs out of the folder
            }
            File parent = target.getParentFile();
            if (parent != null && !parent.isDirectory() && !parent.mkdirs()) {
                throw new IOException("can't make " + parent);
            }
            try (OutputStream out = new FileOutputStream(target)) {
                for (int n; (n = zip.read(buffer)) > 0; ) {
                    out.write(buffer, 0, n);
                    found.bytes += n;
                }
            }
            if (name.startsWith(SAVES + "/") && entry.getTime() > 0) {
                target.setLastModified(entry.getTime());
            }
            if (++found.count % 100 == 0) {
                progress.accept(found.count, found.bytes);
            }
        }
        while (tail.read(buffer) > 0) {
            // (to its end: what stands there says whether the zip is whole)
        }
        if (!tail.whole()) {   // (else one that was cut off between two files would look like a smaller one)
            throw new IOException(found.count == 0 ? "it is not a zip" : CUT);
        }
        File assets = new File(work, ASSETS);
        found.game = new File(assets, "default.xex").isFile();
        if (!found.game && assets.exists()) {
            throw new IOException("its assets folder has no default.xex");
        }
        if (!found.game && !new File(work, SAVES).isDirectory()) {
            throw new IOException("it holds neither the game's assets folder nor saves (OpenHoD folder)");
        }
        found.times |= found.game;   // (made on a PC, which keeps the files' times)
        return found;
    }

    /** The entry's name below the zip's top, or null when it lies outside assets/ and the save folder. The zip may hold everything inside one
     *  top folder; the folder that holds assets/ or OpenHoD/ (the saves; harmonyrecomp/ in a zip from before 1.0.0) counts as its top. */
    static String inside(String name) {
        name = name.replace('\\', '/');
        String[] parts = name.split("/");
        for (int i = 0; i < parts.length - 1; i++) {
            // (a folder called OpenHoD may also be the one that holds both)
            boolean old = parts[i].equals(OldNames.OLD_SAVES);
            if (parts[i].equals(ASSETS) || old || parts[i].equals(SAVES) && !parts[i + 1].equals(ASSETS)
                    && !parts[i + 1].equals(OldNames.OLD_SAVES)) {
                if (old) {
                    parts[i] = SAVES;
                }
                String rest = String.join("/", Arrays.copyOfRange(parts, i, parts.length));
                return rest.startsWith(CACHE + "/") || rest.contains("..") ? null : rest;
            }
        }
        return null;
    }

    /** The saves, without the cache, into a zip. -> how many files */
    static int write(OutputStream out, File saves) throws IOException {
        int[] count = {0};
        ZipOutputStream zip = new ZipOutputStream(out);
        zip.putNextEntry(new ZipEntry(TIMES));
        zip.write("The saves of OpenHoD for Android. Each file has the time it was saved at.\n".getBytes(java.nio.charset.StandardCharsets.US_ASCII));
        zip.closeEntry();
        add(zip, saves, SAVES, count);
        zip.finish();
        return count[0];
    }

    private static void add(ZipOutputStream zip, File file, String name, int[] count) throws IOException {
        if (name.equals(CACHE)) {
            return;
        }
        if (file.isDirectory()) {
            File[] list = file.listFiles();
            for (File f : list == null ? new File[0] : list) {
                add(zip, f, name + "/" + f.getName(), count);
            }
            return;
        }
        ZipEntry entry = new ZipEntry(name);
        entry.setTime(file.lastModified());
        zip.putNextEntry(entry);
        try (InputStream in = new FileInputStream(file)) {
            byte[] buffer = new byte[1 << 16];
            for (int n; (n = in.read(buffer)) > 0; ) {
                zip.write(buffer, 0, n);
            }
        }
        zip.closeEntry();
        count[0]++;
    }

    /** Looks for the mark at a zip's end (PK 5 6, at most a comment behind it) in what is read. */
    private static final class Tail extends FilterInputStream {
        private int last;
        private long at;
        private long found = -1;

        Tail(InputStream in) {
            super(in);
        }

        boolean whole() {
            return found >= 0 && at - found <= 22 + 65535;
        }

        private void look(int b) {
            last = last << 8 | b & 255;
            at++;
            if (last == 0x504B0506) {
                found = at - 4;
            }
        }

        @Override
        public int read() throws IOException {
            int b = in.read();
            if (b >= 0) {
                look(b);
            }
            return b;
        }

        @Override
        public int read(byte[] to, int from, int most) throws IOException {
            int n = in.read(to, from, most);
            for (int i = 0; i < n; i++) {
                look(to[from + i]);
            }
            return n;
        }
    }
}
