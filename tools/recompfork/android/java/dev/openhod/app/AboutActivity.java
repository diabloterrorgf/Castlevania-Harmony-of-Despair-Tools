package dev.openhod.app;

import android.app.Activity;
import android.content.Context;
import android.content.Intent;
import android.os.Bundle;
import android.text.util.Linkify;
import android.util.Log;
import android.widget.TextView;

import java.io.ByteArrayOutputStream;
import java.io.IOException;
import java.io.InputStream;
import java.nio.charset.StandardCharsets;

/** "About and licences": the version, the Terms of Service and the Privacy Policy, whose work the app holds, and each licence's text on a page of its own (extra "file"). */
public class AboutActivity extends Activity {
    private static final String FILE = "file";
    private static final String NAME = "name";

    @Override
    protected void onCreate(Bundle savedInstanceState) {
        super.onCreate(savedInstanceState);
        Page page = new Page(this);
        String file = getIntent().getStringExtra(FILE);
        try {
            if (file != null) {
                page.heading(getIntent().getStringExtra(NAME), 22);
                for (String piece : Licenses.pieces(read(this, file), 4000)) {
                    TextView t = page.text(piece);
                    t.setTextIsSelectable(true);
                }
                return;
            }
            Licenses all = new Licenses(read(this, "index.json"));
            page.heading("About OpenHoD", 28);
            Linkify.addLinks(page.text(all.about()), Linkify.WEB_URLS);
            if (!all.texts.isEmpty()) {
                page.text("By using the app you accept the Terms of Service. The Privacy Policy says what it stores and sends.");
            }
            for (Licenses.Part text : all.texts) {
                page.button(text.name, v -> startActivity(text(this, text)));
            }
            page.heading("What is in this app", 20);
            for (Licenses.Part part : all.parts) {
                page.text(part.name + ": " + part.what + (part.address.isEmpty() ? "" : "\n" + part.address));
                page.button(part.licence, v -> startActivity(new Intent(this, AboutActivity.class)
                        .putExtra(FILE, part.file).putExtra(NAME, part.name))).setContentDescription(part.name + ", licence: " + part.licence);
            }
        } catch (IOException e) {
            Log.w("openhodfiles", "licences", e);
            page.text("The licences can't be read: " + e.getMessage());
        }
    }

    /** The page with one of our own texts. */
    static Intent text(Context context, Licenses.Part text) {
        return new Intent(context, AboutActivity.class).putExtra(FILE, text.file).putExtra(NAME, text.name);
    }

    static boolean there(Context context) {
        try (InputStream in = context.getAssets().open("licenses/index.json")) {
            return in != null;
        } catch (IOException e) {   // (the test app has none)
            return false;
        }
    }

    static String read(Context context, String name) throws IOException {
        try (InputStream in = context.getAssets().open("licenses/" + name)) {
            ByteArrayOutputStream out = new ByteArrayOutputStream();
            byte[] part = new byte[1 << 16];
            for (int n; (n = in.read(part)) > 0; ) {
                out.write(part, 0, n);
            }
            return new String(out.toByteArray(), StandardCharsets.UTF_8);
        }
    }
}
