package com.maos.launcher;

import android.app.Activity;
import android.graphics.Color;
import android.graphics.drawable.GradientDrawable;
import android.os.Bundle;
import android.util.Log;
import android.view.Gravity;
import android.view.KeyEvent;
import android.view.MotionEvent;
import android.view.View;
import android.widget.FrameLayout;
import android.widget.LinearLayout;
import android.widget.TextView;

import androidx.lifecycle.Lifecycle;
import androidx.lifecycle.LifecycleOwner;
import androidx.lifecycle.LifecycleRegistry;

import com.swordfish.libretrodroid.GLRetroView;
import com.swordfish.libretrodroid.GLRetroViewData;

import java.io.File;
import java.io.FileInputStream;
import java.io.FileOutputStream;
import java.io.IOException;
import java.io.InputStream;
import java.io.OutputStream;
import java.net.HttpURLConnection;
import java.net.URL;
import java.util.zip.ZipEntry;
import java.util.zip.ZipInputStream;

/**
 * A retro game, inside maOS (docs/EMULATORS.md): LibretroDroid's GLRetroView
 * runs a libretro core on the game, full screen; maOS's touch controls
 * (GamePad) on top; a pause menu in maOS's look; saves kept per profile.
 *
 * Extras:
 *   core     libretro core (gambatte, fceumm, genesis_plus_gx, melonds)
 *   game     game file name (in maOS's games folder, or the old /sdcard/maOS/roms)
 *   profile  whose saves (maOS profile id)
 *   title    the game's name, for the pause menu
 *   url      optional: where to download the game if it is not there (tests)
 *
 * Storage: games in Android/data/com.maos.launcher/files/roms (no permission
 * needed, visible over a USB cable); saves in files/saves/<profile>/<game>.srm
 * (the game's own saves) and .state (the pause menu's save); cores in
 * private storage (files/cores), downloaded once.
 */
public class GameActivity extends Activity implements LifecycleOwner {

    static final String CORES_URL = "https://buildbot.libretro.com/nightly/android/latest/";

    private final LifecycleRegistry lifecycle = new LifecycleRegistry(this);
    private FrameLayout root;
    private TextView message;
    private GLRetroView retro;
    private GamePad pad;
    private View pauseMenu;
    private final java.util.List<TextView> menuItems = new java.util.ArrayList<>();
    private int menuIndex;
    private File srm, state;
    private String title;

    @Override
    public Lifecycle getLifecycle() {
        return lifecycle;
    }

    @Override
    protected void onCreate(Bundle saved) {
        super.onCreate(saved);
        CrashLog.install(this, "game");
        running = true;
        generation++;                          // a game ending just before keeps the process for this one
        Pads.look(this);
        Pads.hold(true);                       // everyone keeps their seat until it ends
        ((android.hardware.input.InputManager) getSystemService(INPUT_SERVICE)).registerInputDeviceListener(padListener, null);
        Games.home = getExternalFilesDir(null);   // its own process: maOS's folder is set here too
        lifecycle.setCurrentState(Lifecycle.State.CREATED);
        root = new FrameLayout(this);
        root.setBackgroundColor(Color.BLACK);
        message = new TextView(this);
        message.setTextColor(Color.WHITE);
        message.setTextSize(20);
        message.setGravity(Gravity.CENTER);
        message.setText("Préparation du jeu…");
        root.addView(message, new FrameLayout.LayoutParams(-1, -1));
        setContentView(root);
        hideSystemUi();

        final String core = getIntent().getStringExtra("core");
        final String game = getIntent().getStringExtra("game");
        final String url = getIntent().getStringExtra("url");
        String profile = getIntent().getStringExtra("profile");
        title = getIntent().getStringExtra("title");
        if (title == null) title = game;
        if (!Games.safeName(core) || !Games.safeName(game) || (profile != null && !Games.safeName(profile))) {
            cannot("Ce jeu ne peut pas être lancé");
            return;
        }
        File saves = dir("saves/" + (profile == null ? "default" : profile));
        String base = game.contains(".") ? game.substring(0, game.lastIndexOf('.')) : game;
        srm = new File(saves, base + ".srm");
        state = new File(saves, base + ".state");
        // A game played with RetroArch before (older consoles): its own save
        // has the same format, so it carries over the first time.
        File old = new File(Games.maosDir(), "saves/" + (profile == null ? "default" : profile) + "/" + base + ".srm");
        if (!srm.isFile() && old.canRead()) {
            try {
                byte[] b = SaveFile.read(old);
                if (b != null) SaveFile.write(srm, b);
            } catch (IOException e) { /* plays without it */ }
        }

        new Thread(() -> {
            try {
                File coreFile = core(core);
                File gameFile = find(game);
                if (gameFile == null) {
                    gameFile = new File(dir("roms"), game);
                    download(url, gameFile);
                }
                final File g = gameFile;
                byte[] own = SaveFile.read(srm);
                // A DS game saved with the old melonds core, which kept its own "<game>.sav"
                // (same bytes): melonDS DS gets it through maOS, as .srm from now on.
                if (own == null && core.startsWith("melonds")) own = SaveFile.read(new File(srm.getParentFile(), srm.getName().replaceAll("\\.srm$", ".sav")));
                final byte[] ram = own;
                runOnUiThread(() -> {
                    if (!isFinishing() && !isDestroyed()) start(core, coreFile, g, ram);   // left meanwhile
                });
            } catch (SaveFile.Unreadable e) {
                Log.w("maOS", "game: its save: " + e);
                runOnUiThread(() -> cannot("La sauvegarde de ce jeu ne peut pas être lue.\nPour ne pas la perdre, le jeu n'est pas lancé."));
            } catch (Exception e) {
                Log.w("maOS", "game: " + e);
                runOnUiThread(() -> cannot(e instanceof IOException && e.getMessage() != null && e.getMessage().startsWith("adresse")
                        ? "Ce jeu n'est pas sur la console" : "Ce jeu ne peut pas démarrer. La console a-t-elle internet ?"));
            }
        }, "maos-game").start();
    }

    /** The game does not start: why, and the way back to maOS. */
    private void cannot(String why) {
        message.setText(why + "\n\nTouchez l'écran pour revenir à maOS");
        message.setOnClickListener(v -> finish());
    }

    /** maOS's games folder first, then the old shared one (consoles set up by cable). */
    private File find(String game) {
        File f = new File(dir("roms"), game);
        if (f.isFile()) return f;
        File old = new File(Games.maosDir(), "roms/" + game);
        return old.canRead() ? old : null;
    }

    private File dir(String name) {
        File d = new File(getExternalFilesDir(null), name);
        d.mkdirs();
        return d;
    }

    /** A libretro core in private storage (loaded from there), downloaded once:
     *  the build maOS pinned (Cores), checked; one already there is kept. */
    private File core(String name) throws IOException {
        File dir = new File(getFilesDir(), "cores");
        dir.mkdirs();
        File so = new File(dir, name + "_libretro_android.so");
        if (so.isFile()) return so;
        runOnUiThread(() -> message.setText("Première fois : préparation de la console de jeu…"));
        String abi = android.os.Build.SUPPORTED_ABIS[0].startsWith("arm64") ? "arm64-v8a" : "armeabi-v7a";
        File zip = new File(getCacheDir(), name + ".zip");
        // The build maOS pinned (Cores), else libretro's nightly one: also
        // when the pinned copy cannot be fetched, so the game still starts.
        Cores.Pin pin = Cores.pinned(this, name, abi);
        String nightly = CORES_URL + abi + "/" + name + "_libretro_android.so.zip";
        if (pin != null) {
            try {
                download(pin.url, zip);
            } catch (IOException e) {
                Log.w("maOS", "cores: pinned " + name + " unavailable (" + e.getMessage() + "), nightly instead");
                pin = null;
            }
        }
        if (pin == null) download(nightly, zip);
        if (pin != null && !Cores.matches(zip, pin.sha256)) {
            zip.delete();
            throw new IOException("cœur " + name + " différent de celui attendu");
        }
        try (ZipInputStream in = new ZipInputStream(new FileInputStream(zip))) {
            for (ZipEntry e; (e = in.getNextEntry()) != null; ) {
                if (!e.getName().endsWith(".so")) continue;
                File tmp = new File(dir, so.getName() + ".part");
                try (OutputStream out = new FileOutputStream(tmp)) { copy(in, out); }
                if (!tmp.renameTo(so)) throw new IOException("cœur illisible");
                break;
            }
        } finally {
            zip.delete();
        }
        if (!so.isFile()) throw new IOException("cœur " + name + " introuvable");
        return so;
    }

    private void start(String core, File coreFile, File gameFile, byte[] ram) {
        GLRetroViewData data = new GLRetroViewData(this);
        data.setCoreFilePath(coreFile.getAbsolutePath());
        data.setGameFilePath(gameFile.getAbsolutePath());
        data.setSystemDirectory(dir("system").getAbsolutePath());
        data.setSavesDirectory(srm.getParentFile().getAbsolutePath());
        // Low-latency sound, except for the DS: a heavier game, a bigger buffer
        // smooths the sound when a frame comes late.
        data.setPreferLowLatencyAudio(!core.startsWith("melonds"));
        if (core.startsWith("melonds")) {          // melonds, melondsds (melonDS DS)
            // The DS: its two screens one above the other in the middle (the
            // controls stay on the sides), the lower one touched with a finger,
            // started straight into the game (no DS BIOS or firmware needed).
            // Values as the core spells them: "enabled", not "Enabled" (else off).
            data.setVariables(new com.swordfish.libretrodroid.Variable[] {
                new com.swordfish.libretrodroid.Variable("melonds_screen_layout", "Top/Bottom", ""),
                new com.swordfish.libretrodroid.Variable("melonds_touch_mode", "Touch", ""),
                new com.swordfish.libretrodroid.Variable("melonds_boot_directly", "enabled", ""),
                new com.swordfish.libretrodroid.Variable("melonds_jit_enable", "enabled", ""),
                new com.swordfish.libretrodroid.Variable("melonds_threaded_renderer", "enabled", ""),
                new com.swordfish.libretrodroid.Variable("melonds_language", "French", ""),   // games in several languages: French
            });
        }
        if (ram != null) data.setSaveRAMState(ram);       // the game's own save, this profile's
        retro = new GLRetroView(this, data);
        lifecycle.addObserver(retro);
        // What the core really offers (its options and their values), in the log:
        // adb logcat -s maOS. Reading them right away is too early (the core loads first).
        root.postDelayed(() -> {
            try {
                for (com.swordfish.libretrodroid.Variable v : retro.getVariables()) Log.i("maOS", "core option " + v.getKey() + " = " + v.getValue());
            } catch (Exception e) { Log.i("maOS", "core options: " + e); }
        }, 8000);
        root.removeAllViews();
        root.addView(retro, new FrameLayout.LayoutParams(-1, -1));
        pad = new GamePad(this, core, new GamePad.Listener() {
            @Override public void key(int keyCode, boolean down) {
                retro.sendKeyEvent(down ? KeyEvent.ACTION_DOWN : KeyEvent.ACTION_UP, keyCode, 0);
            }
            @Override public void pause() { openPause(); }
        });
        root.addView(pad, new FrameLayout.LayoutParams(-1, -1));
        lastRam = ram;
        root.postDelayed(ramTimer, LOOK_MS);
    }

    // -------------------------------------------------------------- Saves --

    /** The game's own save (SRAM), written whenever the game stops or pauses. */
    private void saveRam() { lookRam(true); }

    /**
     * Looks at the game's own save. Changed, and the same for two looks (or the
     * game stops, settled): the player saved, it is written and said. A game
     * that writes there all the time never settles: written every 30 s, without
     * a word. (dock/maos-play.py, look: the same rule.)
     */
    private synchronized void lookRam(boolean settled) {
        if (retro == null) return;
        try {
            byte[] ram = retro.serializeSRAM(true);
            if (ram == null || ram.length == 0) return;
            boolean stopping = settled, first = lookedRam == null;
            settled |= java.util.Arrays.equals(ram, lookedRam);
            lookedRam = ram;
            if (first) knownRam = ram;                  // what the game had, or made by itself
            boolean fresh = settled && !java.util.Arrays.equals(ram, knownRam);
            boolean due = stopping || ++looks % KEEP_LOOKS == 0;
            if (!due && (!fresh || failed)) return;     // after a failure: tried again every 30 s only
            if (!java.util.Arrays.equals(ram, lastRam)) {
                failed = true;
                SaveFile.write(srm, ram);
                lastRam = ram;
                failed = false;
            }
            if (!fresh) return;
            knownRam = ram;
            long now = android.os.SystemClock.elapsedRealtime();
            if (saidAt != 0 && now - saidAt < SAY_GAP_MS) return;
            saidAt = now;
            showSaved();
        } catch (Exception e) {
            Log.w("maOS", "save ram: " + e);
            notSaved();
        }
    }

    private static final int LOOK_MS = 2000, KEEP_LOOKS = 15, SAY_GAP_MS = 120000;
    private byte[] lookedRam, knownRam;       // as last looked at; as the player knows it (at the start, or said saved)
    private int looks;
    private long saidAt;
    private boolean failed;

    /** "Sauvegarde" and a green check, at the top for a moment: the
     *  interface's save pill (ui/js/core.js, showSave). */
    private void showSaved() {
        runOnUiThread(() -> {
            if (savedPill != null) root.removeView(savedPill);
            LinearLayout pill = new LinearLayout(this);
            pill.setGravity(Gravity.CENTER_VERTICAL);
            pill.setPadding(dp(13), 0, dp(9), 0);
            pill.setBackground(round(Color.WHITE, dp(16)));
            pill.setElevation(dp(6));                   // over the pause menu too
            TextView text = new TextView(this);
            text.setText("Sauvegarde");
            text.setTextColor(0xff1d2028);
            text.setTextSize(android.util.TypedValue.COMPLEX_UNIT_PX, dp(14));
            text.setTypeface(android.graphics.Typeface.create("sans-serif-medium", android.graphics.Typeface.NORMAL));
            pill.addView(text);
            LinearLayout.LayoutParams at = new LinearLayout.LayoutParams(dp(18), dp(18));
            at.leftMargin = dp(6);
            pill.addView(new Check(this), at);
            FrameLayout.LayoutParams lp = new FrameLayout.LayoutParams(-2, dp(32), Gravity.TOP | Gravity.CENTER_HORIZONTAL);
            lp.topMargin = dp(12);
            root.addView(pill, lp);
            savedPill = pill;
            pill.setAlpha(0);
            pill.setTranslationY(-dp(12));
            pill.animate().alpha(1).translationY(0).setDuration(250);
            root.postDelayed(() -> {
                if (savedPill != pill) return;
                pill.animate().alpha(0).setDuration(200).withEndAction(() -> {
                    root.removeView(pill);
                    if (savedPill == pill) savedPill = null;
                });
            }, 2200);
        });
    }
    private View savedPill;

    /** The green check of the save pill, on the interface's 24-unit grid. */
    private static final class Check extends View {
        private final android.graphics.Paint paint = new android.graphics.Paint(android.graphics.Paint.ANTI_ALIAS_FLAG);
        private final android.graphics.Path tick = new android.graphics.Path();

        Check(android.content.Context c) {
            super(c);
            tick.moveTo(7.4f, 12.4f);
            tick.lineTo(10.5f, 15.5f);
            tick.lineTo(16.7f, 8.9f);
            paint.setStrokeWidth(2.4f);
            paint.setStrokeCap(android.graphics.Paint.Cap.ROUND);
            paint.setStrokeJoin(android.graphics.Paint.Join.ROUND);
        }

        @Override protected void onDraw(android.graphics.Canvas c) {
            c.scale(getWidth() / 24f, getHeight() / 24f);
            paint.setStyle(android.graphics.Paint.Style.FILL);
            paint.setColor(0xff34c27a);
            c.drawCircle(12, 12, 10.5f, paint);
            paint.setStyle(android.graphics.Paint.Style.STROKE);
            paint.setColor(Color.WHITE);
            c.drawPath(tick, paint);
        }
    }

    private void notSaved() {
        runOnUiThread(() -> android.widget.Toast.makeText(this, "Sauvegarde impossible", android.widget.Toast.LENGTH_LONG).show());
    }
    private byte[] lastRam;

    // The game's own save is also looked at while it plays: a game closed abruptly
    // (an update, a crash, an empty battery) keeps its in-game saves. Not behind
    // the pause menu: the game is frozen, its save cannot be asked for.
    private final Runnable ramTimer = new Runnable() {
        @Override public void run() {
            if (retro == null) return;
            if (lifecycle.getCurrentState() == Lifecycle.State.RESUMED) {
                new Thread(() -> lookRam(false), "maos-save-ram").start();
            }
            root.postDelayed(this, LOOK_MS);
        }
    };

    // ---------------------------------------------------------- Pause menu --
    // In maOS's look: a white rounded card over the frozen game.

    private void openPause() {
        if (retro == null || pauseMenu != null) return;
        pad.releaseAll();
        saveRam();
        lifecycle.setCurrentState(Lifecycle.State.STARTED);   // the game freezes

        FrameLayout dim = new FrameLayout(this);
        dim.setBackgroundColor(0x99000000);
        dim.setClickable(true);
        LinearLayout card = new LinearLayout(this);
        card.setOrientation(LinearLayout.VERTICAL);
        card.setPadding(dp(28), dp(24), dp(28), dp(24));
        card.setBackground(round(0xfff4f5f8, dp(28)));
        TextView name = new TextView(this);
        name.setText(title);
        name.setTextColor(0xff1d2028);
        name.setTextSize(22);
        name.setGravity(Gravity.CENTER);
        name.setPadding(0, 0, 0, dp(16));
        card.addView(name);
        menuItems.clear();
        card.addView(menuButton("Reprendre", true, v -> closePause(null)));
        card.addView(menuButton("Sauvegarder la partie", false, v -> saveState()));
        if (state.isFile()) card.addView(menuButton("Reprendre la sauvegarde", false, v -> loadState()));
        card.addView(menuButton("Quitter le jeu", false, v -> quit()));
        dim.addView(card, new FrameLayout.LayoutParams(dp(360), -2, Gravity.CENTER));
        pauseMenu = dim;
        root.addView(dim, new FrameLayout.LayoutParams(-1, -1));
        menuIndex = 0;
        if (pad == null || pad.getVisibility() != View.VISIBLE) selectMenu(0);   // played with a controller: show where it is
    }

    private void loadState() {
        byte[] s = null;
        try { s = SaveFile.read(state); } catch (IOException e) { Log.w("maOS", "load state: " + e); }
        if (s == null) android.widget.Toast.makeText(this, "Sauvegarde illisible", android.widget.Toast.LENGTH_LONG).show();
        else closePause(s);
    }

    private void closePause(final byte[] load) {
        if (pauseMenu == null) return;
        root.removeView(pauseMenu);
        pauseMenu = null;
        menuNav.stop();
        lifecycle.setCurrentState(Lifecycle.State.RESUMED);   // the game runs again
        hideSystemUi();
        if (load != null) new Thread(() -> {
            synchronized (this) {
                retro.unserializeState(load, true);
                lookedRam = null;                       // another moment of the game: nothing the player saved
            }
        }).start();
    }

    /** The pause menu's save: the whole game as it is now, this profile's. */
    private void saveState() {
        // The emulation is frozen while the menu shows: run it for this, then freeze again.
        lifecycle.setCurrentState(Lifecycle.State.RESUMED);
        new Thread(() -> {
            try {
                byte[] s = retro.serializeState(true);
                if (s == null) throw new IOException("no state");
                SaveFile.write(state, s);
                runOnUiThread(() -> {
                    lifecycle.setCurrentState(Lifecycle.State.STARTED);
                    showSaved();
                    // The menu now offers to resume it.
                    root.removeView(pauseMenu);
                    pauseMenu = null;
                    openPauseAgain();
                });
            } catch (Exception e) {
                Log.w("maOS", "save state: " + e);
                notSaved();
                runOnUiThread(() -> lifecycle.setCurrentState(Lifecycle.State.STARTED));
            }
        }).start();
    }

    private void openPauseAgain() {
        lifecycle.setCurrentState(Lifecycle.State.RESUMED);
        openPause();
    }

    private void quit() {
        if (pauseMenu != null) root.removeView(pauseMenu);
        pauseMenu = null;
        lifecycle.setCurrentState(Lifecycle.State.RESUMED);
        new Thread(() -> {
            saveRam();
            runOnUiThread(this::finish);                     // back to maOS
        }).start();
    }

    private TextView menuButton(String label, boolean main, View.OnClickListener click) {
        TextView b = new TextView(this);
        b.setText(label);
        b.setTextSize(17);
        b.setGravity(Gravity.CENTER);
        b.setTextColor(main ? Color.WHITE : 0xff1d2028);
        b.setBackground(round(main ? 0xff36b9e8 : 0xffffffff, dp(26)));
        b.setOnClickListener(click);
        menuItems.add(b);
        LinearLayout.LayoutParams lp = new LinearLayout.LayoutParams(-1, dp(52));
        lp.topMargin = dp(8);
        b.setLayoutParams(lp);
        return b;
    }

    private static GradientDrawable round(int color, int radius) {
        GradientDrawable d = new GradientDrawable();
        d.setColor(color);
        d.setCornerRadius(radius);
        return d;
    }

    @Override
    public void onBackPressed() {
        if (retro == null) finish();                    // getting ready, or it cannot start
        else if (pauseMenu != null) closePause(null);
        else openPause();
    }

    // -------------------------------------------------------- Controllers --
    // A physical controller (Pads): its buttons and sticks go to the game, the
    // touch controls step aside until the screen is touched again. PS / Home
    // opens the pause menu, where the cross moves and the bottom button
    // chooses.

    private final Pads.Repeater menuNav = new Pads.Repeater(word -> {
        if (word.equals("up")) selectMenu(menuIndex - 1);
        else if (word.equals("down")) selectMenu(menuIndex + 1);
    });

    private void usingController() {
        if (pad != null && pad.getVisibility() == View.VISIBLE) {
            pad.releaseAll();
            pad.setVisibility(View.GONE);
        }
    }

    @Override
    public boolean dispatchTouchEvent(MotionEvent e) {
        if (pad != null && e.getActionMasked() == MotionEvent.ACTION_DOWN && pad.getVisibility() != View.VISIBLE) {
            pad.setVisibility(View.VISIBLE);            // touched: the touch controls come back
        }
        return super.dispatchTouchEvent(e);
    }

    @Override
    public boolean dispatchKeyEvent(KeyEvent e) {
        if (retro == null && Pads.isPad(e.getSource()) && e.getKeyCode() != KeyEvent.KEYCODE_BACK) {
            String w = e.getAction() == KeyEvent.ACTION_DOWN ? Pads.menuWord(e.getKeyCode()) : null;
            if ("back".equals(w) || "home".equals(w)) finish();
            return true;
        }
        if (retro == null || !Pads.isPad(e.getSource()) || e.getKeyCode() == KeyEvent.KEYCODE_BACK) return super.dispatchKeyEvent(e);
        int key = e.getKeyCode();
        boolean down = e.getAction() == KeyEvent.ACTION_DOWN;
        if (pauseMenu != null) {
            if (!down || e.getRepeatCount() > 0 && key != KeyEvent.KEYCODE_DPAD_UP && key != KeyEvent.KEYCODE_DPAD_DOWN) return true;
            String w = Pads.menuWord(key);
            if ("up".equals(w)) selectMenu(menuIndex - 1);
            else if ("down".equals(w)) selectMenu(menuIndex + 1);
            else if ("ok".equals(w) && menuIndex < menuItems.size()) menuItems.get(menuIndex).performClick();
            else if ("back".equals(w) || "home".equals(w)) closePause(null);
            return true;
        }
        if (key == KeyEvent.KEYCODE_BUTTON_MODE) {     // PS / Home: the pause menu
            if (down && e.getRepeatCount() == 0) openPause();
            return true;
        }
        usingController();
        int port = Pads.port(e.getDeviceId());
        if (e.getRepeatCount() == 0 && port >= 0) {
            java.util.Set<Integer> keys = pushed.computeIfAbsent(e.getDeviceId(), k -> new java.util.HashSet<>());
            if (down) keys.add(Pads.retroKey(key)); else keys.remove(Pads.retroKey(key));
            retro.sendKeyEvent(e.getAction(), Pads.retroKey(key), port);
        }
        return true;
    }

    // Per controller, what the game was told is down: let go when it leaves.
    private final java.util.Map<Integer, java.util.Set<Integer>> pushed = new java.util.HashMap<>();
    private final android.hardware.input.InputManager.InputDeviceListener padListener =
            new android.hardware.input.InputManager.InputDeviceListener() {
        @Override public void onInputDeviceAdded(int id) { Pads.look(GameActivity.this); }
        @Override public void onInputDeviceChanged(int id) { }
        @Override public void onInputDeviceRemoved(int id) {
            java.util.Set<Integer> keys = pushed.remove(id);
            int port = Pads.port(id);
            if (retro == null || port < 0) return;
            if (keys != null) for (int k : keys) retro.sendKeyEvent(KeyEvent.ACTION_UP, k, port);
            for (int source : new int[] { GLRetroView.MOTION_SOURCE_DPAD, GLRetroView.MOTION_SOURCE_ANALOG_LEFT, GLRetroView.MOTION_SOURCE_ANALOG_RIGHT }) {
                retro.sendMotionEvent(source, 0, 0, port);
            }
        }
    };

    @Override
    public boolean dispatchGenericMotionEvent(MotionEvent e) {
        if (retro == null || !Pads.isPad(e.getSource()) || e.getAction() != MotionEvent.ACTION_MOVE) return super.dispatchGenericMotionEvent(e);
        if (pauseMenu != null) { menuNav.motion(e); return true; }
        int port = Pads.port(e.getDeviceId());
        if (port < 0) return true;
        int[] d = Pads.direction(e);                    // the cross, or the left stick as a cross (8-bit games have no stick)
        if (d[0] != 0 || d[1] != 0) usingController();
        retro.sendMotionEvent(GLRetroView.MOTION_SOURCE_DPAD, d[0], d[1], port);
        retro.sendMotionEvent(GLRetroView.MOTION_SOURCE_ANALOG_LEFT, e.getAxisValue(MotionEvent.AXIS_X), e.getAxisValue(MotionEvent.AXIS_Y), port);
        retro.sendMotionEvent(GLRetroView.MOTION_SOURCE_ANALOG_RIGHT, e.getAxisValue(MotionEvent.AXIS_Z), e.getAxisValue(MotionEvent.AXIS_RZ), port);
        return true;
    }

    /** The pause menu's button the controller is on: a blue ring around it. */
    private void selectMenu(int i) {
        if (menuItems.isEmpty()) return;
        menuIndex = Math.max(0, Math.min(menuItems.size() - 1, i));
        for (int k = 0; k < menuItems.size(); k++) {
            TextView b = menuItems.get(k);
            GradientDrawable bg = round(k == 0 ? 0xff36b9e8 : 0xffffffff, dp(26));
            if (k == menuIndex) bg.setStroke(dp(3), k == 0 ? 0xff1d7fa6 : 0xff36b9e8);
            b.setBackground(bg);
        }
    }

    private int dp(int v) {
        return Math.round(v * getResources().getDisplayMetrics().density);
    }

    // ---------------------------------------------------------- Lifecycle --

    @Override
    protected void onStart() {
        super.onStart();
        lifecycle.setCurrentState(Lifecycle.State.STARTED);
    }

    @Override
    protected void onResume() {
        super.onResume();
        if (pauseMenu == null) lifecycle.setCurrentState(Lifecycle.State.RESUMED);
        hideSystemUi();
    }

    @Override
    protected void onPause() {
        // Leaving (screen off, home): keep the game's save first, while it still runs.
        if (pauseMenu == null) saveRam();
        lifecycle.setCurrentState(Lifecycle.State.STARTED);
        super.onPause();
    }

    @Override
    protected void onStop() {
        lifecycle.setCurrentState(Lifecycle.State.CREATED);
        super.onStop();
    }

    @Override
    protected void onDestroy() {
        lifecycle.setCurrentState(Lifecycle.State.DESTROYED);
        ((android.hardware.input.InputManager) getSystemService(INPUT_SERVICE)).unregisterInputDeviceListener(padListener);
        super.onDestroy();
        // The game's process ends with the game: a libretro core loaded a second
        // time in the same process keeps state from the first (melonDS: the
        // cartridge, and Pokémon SoulSilver's "erreur de communication"). Two
        // seconds first, for the core to close and write its own save (.sav);
        // a game started meanwhile keeps the process.
        running = false;
        final int mine = generation;
        new android.os.Handler(android.os.Looper.getMainLooper()).postDelayed(() -> {
            if (generation == mine && !running) android.os.Process.killProcess(android.os.Process.myPid());
        }, 2000);
    }

    private static int generation;           // games started in this process
    private static boolean running;          // a game screen is open

    private void hideSystemUi() {
        getWindow().getDecorView().setSystemUiVisibility(View.SYSTEM_UI_FLAG_FULLSCREEN
                | View.SYSTEM_UI_FLAG_HIDE_NAVIGATION | View.SYSTEM_UI_FLAG_IMMERSIVE_STICKY
                | View.SYSTEM_UI_FLAG_LAYOUT_STABLE | View.SYSTEM_UI_FLAG_LAYOUT_FULLSCREEN
                | View.SYSTEM_UI_FLAG_LAYOUT_HIDE_NAVIGATION);
    }

    // ----------------------------------------------------------- Network --

    private static void download(String url, File dest) throws IOException {
        if (url == null || !url.startsWith("https://")) throw new IOException("adresse du jeu manquante");
        HttpURLConnection c = (HttpURLConnection) new URL(url).openConnection();
        c.setConnectTimeout(15000);
        c.setReadTimeout(60000);
        c.setRequestProperty("User-Agent", "maOS");
        if (c.getResponseCode() != 200) throw new IOException("téléchargement refusé (" + c.getResponseCode() + ")");
        File tmp = new File(dest.getPath() + ".part");
        try (InputStream in = c.getInputStream(); OutputStream out = new FileOutputStream(tmp)) { copy(in, out); }
        if (!tmp.renameTo(dest)) throw new IOException("écriture impossible");
    }

    private static void copy(InputStream in, OutputStream out) throws IOException {
        byte[] buf = new byte[64 * 1024];
        for (int n; (n = in.read(buf)) > 0; ) out.write(buf, 0, n);
    }
}
