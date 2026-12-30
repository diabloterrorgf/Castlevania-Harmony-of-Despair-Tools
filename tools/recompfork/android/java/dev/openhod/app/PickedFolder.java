package dev.openhod.app;

import android.content.ContentResolver;
import android.content.Context;
import android.content.Intent;
import android.content.UriPermission;
import android.database.Cursor;
import android.net.Uri;
import android.os.ParcelFileDescriptor;
import android.provider.DocumentsContract;
import android.provider.DocumentsContract.Document;
import android.util.Log;

import java.io.FileInputStream;
import java.io.IOException;
import java.util.ArrayDeque;
import java.util.ArrayList;
import java.util.List;
import java.util.Locale;

/**
 * A folder the player chose once in Android's folder picker: the one with their game packages, or the one with their mods.
 * Android remembers the permission (reading only, also after a restart of the phone) until the app is removed, the
 * player takes it back or the folder goes. Files in it have no path the app may open: they are asked for one by one.
 */
final class PickedFolder {
    static final String GAME = "game_folder";
    static final String MODS = "mods_folder";
    private static final int DEEPEST = 5;
    private static final int MOST = 5000;
    private static final int MOST_PACKAGES = 100;

    static final class Item {
        final Uri uri;
        final String name;
        final long size;

        Item(Uri uri, String name, long size) {
            this.uri = uri;
            this.name = name;
            this.size = size;
        }
    }

    private final Context context;
    private final String key;

    PickedFolder(Context context, String key) {
        this.context = context.getApplicationContext();
        this.key = key;
    }

    static Intent picker() {
        return new Intent(Intent.ACTION_OPEN_DOCUMENT_TREE);
    }

    /** What the picker gave: kept for the next starts; the permission for an earlier folder is given back. */
    void keep(Uri tree) {
        ContentResolver resolver = context.getContentResolver();
        resolver.takePersistableUriPermission(tree, Intent.FLAG_GRANT_READ_URI_PERMISSION);
        Uri old = uri();
        context.getSharedPreferences("folders", Context.MODE_PRIVATE).edit().putString(key, tree.toString()).commit();
        if (old != null && !old.equals(tree) && !old.equals(new PickedFolder(context, key.equals(GAME) ? MODS : GAME).uri())) {
            try {
                resolver.releasePersistableUriPermission(old, Intent.FLAG_GRANT_READ_URI_PERMISSION);
            } catch (SecurityException e) {
                Log.i("openhodfiles", "its permission was gone already");
            }
        }
    }

    private Uri uri() {
        String kept = context.getSharedPreferences("folders", Context.MODE_PRIVATE).getString(key, null);
        return kept == null ? null : Uri.parse(kept);
    }

    /** A folder was chosen and Android still lets the app read it. */
    boolean usable() {
        Uri uri = uri();
        if (uri != null) {
            for (UriPermission p : context.getContentResolver().getPersistedUriPermissions()) {
                if (p.isReadPermission() && p.getUri().equals(uri)) {
                    return true;
                }
            }
        }
        return false;
    }

    /** Its files and those of the folders in it, five levels deep. Not on the screen's thread: a big folder takes seconds. */
    List<Item> files() throws IOException {
        Uri tree = uri();
        if (tree == null) {
            throw new IOException("no folder was chosen yet");
        }
        List<Item> out = new ArrayList<>();
        ArrayDeque<String[]> open = new ArrayDeque<>();
        open.add(new String[] {DocumentsContract.getTreeDocumentId(tree), ""});
        String[] columns = {Document.COLUMN_DOCUMENT_ID, Document.COLUMN_DISPLAY_NAME, Document.COLUMN_MIME_TYPE, Document.COLUMN_SIZE};
        while (!open.isEmpty()) {
            String[] at = open.poll();
            Uri children = DocumentsContract.buildChildDocumentsUriUsingTree(tree, at[0]);
            try (Cursor row = context.getContentResolver().query(children, columns, null, null, null)) {
                if (row == null) {
                    throw new IOException("the folder can't be read: choose it again");
                }
                while (row.moveToNext()) {
                    String name = row.getString(1);
                    if (name == null || name.startsWith(".")) {
                        continue;
                    }
                    if (Document.MIME_TYPE_DIR.equals(row.getString(2))) {
                        if (at[1].length() + 1 < DEEPEST) {
                            open.add(new String[] {row.getString(0), at[1] + "+"});
                        }
                    } else if (out.size() < MOST) {
                        out.add(new Item(DocumentsContract.buildDocumentUriUsingTree(tree, row.getString(0)), name, row.getLong(3)));
                    } else {
                        throw new IOException("it holds more than " + MOST + " files: put the packages in a folder of their own");
                    }
                }
            } catch (SecurityException | IllegalArgumentException e) {   // (taken back, or the folder is gone)
                throw new IOException("the folder can't be read any more: choose it again", e);
            }
        }
        out.sort((a, b) -> a.name.compareToIgnoreCase(b.name));
        return out;
    }

    /** An open file on its way to the Mod Loader's process. */
    static final class Opened {
        final String name;
        final long size;
        final ParcelFileDescriptor file;

        Opened(String name, long size, ParcelFileDescriptor file) {
            this.name = name;
            this.size = size;
            this.file = file;
        }
    }

    /** The files that begin like an Xbox 360 package or an archive, open. The caller closes them. */
    List<Opened> packages() throws IOException {
        List<Opened> out = new ArrayList<>();
        boolean all = false;
        try {
            for (Item item : files()) {
                ParcelFileDescriptor file;
                try {
                    file = context.getContentResolver().openFileDescriptor(item.uri, "r");
                } catch (IOException | SecurityException | IllegalArgumentException e) {
                    Log.w("openhodfiles", "can't open " + item.name, e);
                    continue;
                }
                if (file == null) {
                    continue;
                }
                if (mayBeOne(item.name, file)) {
                    if (out.size() >= MOST_PACKAGES) {
                        file.close();
                        throw new IOException("it holds more than " + MOST_PACKAGES + " packages: put the game's in a folder of their own");
                    }
                    long size = file.getStatSize();
                    out.add(new Opened(item.name, size >= 0 ? size : item.size, file));
                } else {
                    file.close();
                }
            }
            all = true;
            return out;
        } finally {
            if (!all) {
                close(out);
            }
        }
    }

    static void close(List<Opened> files) {
        for (Opened one : files) {
            try {
                one.file.close();
            } catch (IOException e) {
                Log.w("openhodfiles", "close", e);
            }
        }
    }

    private static boolean mayBeOne(String name, ParcelFileDescriptor file) {
        String low = name.toLowerCase(Locale.ROOT);
        if (low.endsWith(".zip") || low.endsWith(".rar") || low.endsWith(".7z")) {
            return true;
        }
        byte[] head = new byte[4];
        try {
            // (not closed: closing the stream would close the file. The other side reads from the start again)
            if (new FileInputStream(file.getFileDescriptor()).read(head) != 4) {
                return false;
            }
        } catch (IOException e) {
            return false;
        }
        String magic = new String(head, java.nio.charset.StandardCharsets.ISO_8859_1);
        return magic.equals("LIVE") || magic.equals("PIRS") || magic.equals("CON ");
    }
}
