package dev.openhod.app;

import android.app.Activity;
import android.os.Bundle;
import android.util.Log;
import android.view.WindowManager;

import java.io.BufferedReader;
import java.io.File;
import java.io.FileWriter;
import java.io.IOException;
import java.io.InputStreamReader;
import java.nio.charset.StandardCharsets;
import java.nio.file.Files;
import java.util.ArrayList;
import java.util.LinkedHashMap;
import java.util.List;
import java.util.Map;
import java.util.concurrent.ExecutorService;
import java.util.concurrent.Executors;
import java.util.concurrent.Future;
import java.util.concurrent.TimeUnit;
import java.util.regex.Matcher;
import java.util.regex.Pattern;

/**
 * Only in the test app of test_android_build.py: runs the programs that came in the app as an ordinary app may, and says
 * for each how it ended, how long it took and how much memory it needed. files/b1/job.json: a list of groups, the steps of
 * one group run side by side. A step is {"name", "args"} (a program, "in" its folder) or {"name", "load"} (a library this process loads).
 * {lib} is the folder of the app's own libraries, {b1} the test's folder. Answers: files/b1/result.jsonl.
 */
public class BuildTest extends Activity {
    private static final Pattern PID = Pattern.compile("pid=(\\d+)");
    private static final Pattern PEAK = Pattern.compile("VmHWM:\\s+(\\d+) kB");
    private File b1;

    @Override
    protected void onCreate(Bundle saved) {
        super.onCreate(saved);
        getWindow().addFlags(WindowManager.LayoutParams.FLAG_KEEP_SCREEN_ON);
        b1 = new File(getFilesDir(), "b1");
        new Thread(this::all, "b1").start();
    }

    private void all() {
        try (FileWriter out = new FileWriter(new File(b1, "result.jsonl"), false)) {
            ExecutorService side = Executors.newFixedThreadPool(getIntent().getIntExtra("jobs", 4));
            Object job = Json.read(new String(Files.readAllBytes(new File(b1, "job.json").toPath()), StandardCharsets.UTF_8));
            for (Object group : (List<?>) job) {
                List<Future<Map<String, Object>>> running = new ArrayList<>();
                for (Object step : (List<?>) group) {
                    running.add(side.submit(() -> one((Map<?, ?>) step)));
                }
                for (Future<Map<String, Object>> f : running) {
                    String line = Json.write(f.get()).replace("\n", " ");
                    out.write(line + "\n");
                    out.flush();
                    Log.i("b1", line);
                }
            }
            side.shutdown();
            out.write("{\"name\": \"end\"}\n");
        } catch (Exception e) {
            Log.e("b1", "broke off", e);
        }
        Log.i("b1", "end");
    }

    private String path(Object text) {
        return String.valueOf(text).replace("{lib}", getApplicationInfo().nativeLibraryDir).replace("{b1}", b1.getPath());
    }

    private Map<String, Object> one(Map<?, ?> step) {
        Map<String, Object> said = new LinkedHashMap<>();
        said.put("name", step.get("name"));
        long start = System.nanoTime();
        try {
            if (step.get("load") != null) {
                File library = new File(path(step.get("load")));
                said.put("read_only", library.setReadOnly() && !library.canWrite());
                System.load(library.getPath());
                said.put("exit", "0");
            } else {
                run(step, said);
            }
        } catch (IOException | LinkageError | InterruptedException | SecurityException e) {
            said.put("exit", "none");
            said.put("text", e.toString());
        }
        said.put("ms", String.valueOf((System.nanoTime() - start) / 1000000));
        return said;
    }

    private void run(Map<?, ?> step, Map<String, Object> said) throws IOException, InterruptedException {
        List<String> args = new ArrayList<>();
        for (Object a : (List<?>) step.get("args")) {
            args.add(path(a));
        }
        ProcessBuilder make = new ProcessBuilder(args).redirectErrorStream(true);
        make.directory(new File(path(step.get("in") != null ? step.get("in") : "{b1}")));
        make.environment().put("LD_LIBRARY_PATH", getApplicationInfo().nativeLibraryDir);
        make.environment().put("TMPDIR", getCacheDir().getPath());
        make.environment().put("HOME", b1.getPath());
        Process p = make.start();
        StringBuilder text = new StringBuilder();
        Thread reader = new Thread(() -> {
            try (BufferedReader in = new BufferedReader(new InputStreamReader(p.getInputStream(), StandardCharsets.UTF_8))) {
                for (String line; (line = in.readLine()) != null; ) {
                    text.append(line).append('\n');
                }
            } catch (IOException e) {
                text.append(e);
            }
        });
        reader.start();
        Matcher pid = PID.matcher(p.toString());
        File status = new File("/proc/" + (pid.find() ? pid.group(1) : "none") + "/status");
        long peak = 0;
        while (!p.waitFor(100, TimeUnit.MILLISECONDS)) {
            try {
                Matcher m = PEAK.matcher(new String(Files.readAllBytes(status.toPath()), StandardCharsets.UTF_8));
                peak = m.find() ? Math.max(peak, Long.parseLong(m.group(1))) : peak;
            } catch (IOException e) {
                // (ended just now)
            }
        }
        reader.join(5000);
        said.put("exit", String.valueOf(p.exitValue()));
        said.put("peak_kb", String.valueOf(peak));
        said.put("text", text.length() > 6000 ? text.substring(0, 2000) + "\n...\n" + text.substring(text.length() - 4000) : text.toString());
    }
}
