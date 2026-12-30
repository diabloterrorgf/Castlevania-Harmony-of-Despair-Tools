// bh_panel.h: the script debug panel (spec v0.71; T-api-debug-panel), included by bh_events.h inside namespace bh after
// bh_loader.h. The engine's own screen-space text block that shows one Debug mod at a time, live: its handlers' CPU in
// the last complete global frame, its log ring (errors, stops, limits, reload results), its event ring and its watch
// values (hod.watch / hod.debug.watch). Only mods whose Debug switch is on; nothing mod-specific: it reads the counters
// every mod has (bh_dbgstats.h).
//   - panel_frame_step (ev_global_frame, once a global frame under g_global_lk): a start with no Debug mod stops at one
//     relaxed load. Otherwise reads CTRL + INSERT (the game's window in front; the keys' held bit, its own edge: never
//     hod.key's tap bit) and both stick clicks held together 60 frames on one pad this copy reads; each open steps
//     closed -> the first Debug mod -> the next -> ... -> closed.
//   - panel_publish (ev_draws_publish, the end of a player's update): once a global frame (the first player index to
//     publish in it), formats the selected mod (its records under a try of its lock, the rings under their own locks)
//     into a snapshot; drawn while the mod is off too.
//   - panel_snapshot (the proxy's overlay layer, ovl_d3d12.h, at present time): the snapshot, drawn by the proxy itself
//     into the back buffer at a whole-number scale (B-api-screen-text-zoom: the game's zoomed sprite route garbled
//     the 5x7 letters). Its own 5x7 font (ovl_raster.h), not the debug-font art.
// Local only: nothing here is sent or read from a peer.
#pragma once
// (included by bh_events.h inside namespace bh)

static const int kPanelLines = 24, kPanelCols = 50;
static const int kPanelPadHold = 60, kPanelWatchDim = 60;
static const int kPanelShowLog = 6, kPanelShowEvents = 4, kPanelShowHandlers = 5, kPanelShowWatches = 8;

static std::atomic<int> g_panel_state{0};      // 0 not looked at this start, 1 no Debug mod (nothing more), 2 some
static std::atomic<int> g_panel_sel{-1};       // the mod shown (its g_mods index), -1 closed
static std::atomic<uint32_t> g_panel_frame{0}; // the global frame the panel was last queued in
static SRWLOCK g_panel_lk = SRWLOCK_INIT;      // the snapshot's lock
static bool g_panel_kb_was;                    // (the frame step only: under g_global_lk)
static int g_panel_pad_n;
// The input reads (tests replace them): the keyboard combo held with the game's window in front; the pad combo held
static bool panel_kb_now() {
  if (dv_test_key(0x11, false) && dv_test_key(0x2D, false)) return true;   // (a host's test start: both held by the test)
  if (!dv_user32()) return false;
  return (g_dv_async(0x11) & 0x8000) && (g_dv_async(0x2D) & 0x8000) && dv_focused();   // (CTRL, INSERT)
}
static bool panel_pad_now() {
  if (!dv_xinput()) return false;
  for (DWORD i = 0; i < 4; i++) {
    if (!::padmap::reads(i)) continue;
    DvPadState st = {};
    if (g_dv_pad(i, &st) == 0 && (st.buttons & 0xC0) == 0xC0) return true;   // (both stick clicks on this pad)
  }
  return false;
}
static bool (*g_panel_kb)() = panel_kb_now;
static bool (*g_panel_pad)() = panel_pad_now;

// Closed, and the Debug check made again (the tests' new starts; load_mods runs once a process, so the engine's
// first frame after it makes the check)
static void panel_reset() {
  int s = g_panel_sel.exchange(-1);
  if (s >= 0 && s < g_nmods && g_mods[s]) g_mods[s]->mod.dstats.panel_shown.store(false);
  g_panel_state.store(0);
  g_panel_kb_was = false;
  g_panel_pad_n = 0;
}

// The next Debug mod after index cur (-1: the first), or -1 (closed)
static int panel_next(int cur) {
  for (int i = cur + 1; i < g_nmods; i++)
    if (g_mods[i] && g_mods[i]->mod.debug) return i;
  return -1;
}
// One open press: step to the next Debug mod, or closed
static void panel_step() {
  int cur = g_panel_sel.load(), nx = panel_next(cur);
  if (cur >= 0 && cur < g_nmods && g_mods[cur]) g_mods[cur]->mod.dstats.panel_shown.store(false);
  if (nx >= 0) g_mods[nx]->mod.dstats.panel_shown.store(true);
  g_panel_sel.store(nx);
}

// Once a global frame (ev_global_frame, under g_global_lk)
static void panel_frame_step() {
  int st = g_panel_state.load(std::memory_order_relaxed);
  if (st == 1) return;
  if (st == 0) {
    st = panel_next(-1) >= 0 ? 2 : 1;
    g_panel_state.store(st);
    if (st == 1) return;
  }
  bool kb = g_panel_kb();
  bool step = kb && !g_panel_kb_was;
  g_panel_kb_was = kb;
  if (g_panel_pad()) {
    if (++g_panel_pad_n == kPanelPadHold) step = true;   // (once a hold: release to step again)
  } else {
    g_panel_pad_n = 0;
  }
  if (step) panel_step();
}

// ---- the text
struct PanelText {
  int n;
  char line[kPanelLines][kPanelCols + 1];
  uint32_t color[kPanelLines];
};
static const uint32_t kPanelWhite = 0xFFFFFFFFu, kPanelGrey = 0xFFA0A0A0u, kPanelDim = 0xFF707070u,
                      kPanelRed = 0xFFFF5050u, kPanelYellow = 0xFFFFD040u, kPanelCyan = 0xFF60E0FFu;
static void panel_add(PanelText& t, uint32_t col, const char* fmt, ...) {
  if (t.n >= kPanelLines) return;
  va_list ap;
  va_start(ap, fmt);
  vsnprintf(t.line[t.n], sizeof t.line[0], fmt, ap);
  va_end(ap);
  t.color[t.n++] = col;
}
static uint32_t panel_kind_color(uint8_t k) {
  return k == PN_ERROR ? kPanelRed : k == PN_STOP ? kPanelYellow : k == PN_RELOAD ? kPanelCyan
                                                                   : k == PN_EVENT ? kPanelGrey : kPanelWhite;
}
// The newest `show` entries of a ring, oldest first (under the ring's lock)
static void panel_ring_lines(PanelText& t, PanelRing& g, int show) {
  PanelEntry e[kPanelRing];
  AcquireSRWLockShared(&g.lk);
  uint32_t n = g.n, k = n < (uint32_t)show ? n : (uint32_t)show;
  for (uint32_t i = 0; i < k; i++) e[i] = g.e[(n - k + i) % kPanelRing];
  ReleaseSRWLockShared(&g.lk);
  for (uint32_t i = 0; i < k; i++) {
    e[i].text[kPanelText - 1] = 0;
    if (e[i].count > 1)
      panel_add(t, panel_kind_color(e[i].kind), "t=%u %s x%u", e[i].frame, e[i].text, e[i].count);
    else
      panel_add(t, panel_kind_color(e[i].kind), "t=%u %s", e[i].frame, e[i].text);
  }
}
// The selected mod's panel (its lock held): frame f is the current global frame (the last complete one: f - 1)
static void panel_format(LoadedMod& lm, uint32_t f, PanelText& t) {
  Mod& m = lm.mod;
  DebugStats& s = m.dstats;
  t.n = 0;
  uint32_t last = f - 1;
  int of = 0, at = 0;
  for (int i = 0; i < g_nmods; i++)
    if (g_mods[i] && g_mods[i]->mod.debug) {
      of++;
      if (g_mods[i] == &lm) at = of;
    }
  // the handlers' CPU in the last complete frame (and the costliest 5)
  int top[kPanelShowHandlers], ntop = 0;
  float topc[kPanelShowHandlers];
  float sum = 0;
  for (int i = 0; i < s.nrows && i < kStatRows; i++) {
    float c;
    uint32_t calls;
    dstats_frame(s.rows[i], last, &c, &calls);
    if (!calls) continue;
    sum += c;
    int k = ntop < kPanelShowHandlers ? ntop++ : kPanelShowHandlers;   // (insertion into the top 5)
    while (k > 0 && topc[k - 1] < c) {
      if (k < kPanelShowHandlers) top[k] = top[k - 1], topc[k] = topc[k - 1];
      k--;
    }
    if (k < kPanelShowHandlers) top[k] = i, topc[k] = c;
  }
  const char* rt = lm.lua && lm.nwasm ? "lua+wasm" : lm.lua ? "lua" : lm.nwasm ? "wasm" : "-";
  bool off = m.off.load(std::memory_order_relaxed);
  panel_add(t, off ? kPanelYellow : kPanelWhite, "%.24s [%s] %d/%d cpu %.2f ms %s", m.id, rt, at, of, sum,
            off ? "OFF" : "on");
  panel_ring_lines(t, s.log, kPanelShowLog);
  panel_ring_lines(t, s.events, kPanelShowEvents);
  for (int k = 0; k < ntop; k++) {
    const HandlerStat& r = s.rows[top[k]];
    float c;
    uint32_t calls;
    dstats_frame(r, last, &c, &calls);
    char name[kStatLabel + 8];
    if (r.key != kStatNoKey && stat_rank(r.key) > 0)
      snprintf(name, sizeof name, "%s#%u", r.label, (unsigned)stat_rank(r.key) + 1);
    else
      snprintf(name, sizeof name, "%s", r.label);
    panel_add(t, kPanelWhite, "%-16s %6.2f ms max %6.2f x%u", name, c, r.cpu_max, calls);
  }
  for (int w = 0; w < m.nwatch && w < kPanelShowWatches && w < kPanelWatchRows; w++) {
    bool fresh = s.wframe[w] && f - s.wframe[w] <= (uint32_t)kPanelWatchDim;
    panel_add(t, fresh ? kPanelWhite : kPanelDim, "%s: %s", m.watch[w], s.wframe[w] ? s.wval[w] : "-");
  }
}

// ---- the snapshot the proxy's overlay layer draws (B-api-screen-text-zoom, 2026-12-12: ovl_d3d12.h copies it into
// the swap chain's back buffer at present time, at a whole-number scale of the back buffer's size; no game sprites)
static PanelText g_panel_snap;                 // (under g_panel_lk)
static uint64_t g_panel_snap_at;               // (GetTickCount64 of its publish; 0: none)
static std::atomic<bool> g_panel_have{false};  // (a snapshot is there: the closed panel's one relaxed load)
static const uint64_t kPanelSnapStale = 1000;  // (ms: no publish for that long, e.g. out of a stage: not drawn)
static uint64_t (*g_panel_now)() = GetTickCount64;   // (tests replace it)

// The end of player index's update (ev_draws_publish, no mod lock held): once a global frame, the selected mod's text
// becomes the snapshot (the first player to publish in a frame does it)
static void panel_publish(int index, uint32_t frame) {
  (void)index;
  int sel = g_panel_sel.load(std::memory_order_relaxed);
  if (sel < 0) {
    if (g_panel_have.load(std::memory_order_relaxed)) {   // (closed: the snapshot goes)
      AcquireSRWLockExclusive(&g_panel_lk);
      g_panel_snap.n = 0, g_panel_snap_at = 0;
      g_panel_have.store(false);
      ReleaseSRWLockExclusive(&g_panel_lk);
    }
    return;
  }
  uint32_t was = g_panel_frame.load(std::memory_order_relaxed);
  if (was == frame || !g_panel_frame.compare_exchange_strong(was, frame)) return;   // (once a frame)
  if (sel >= g_nmods || !g_mods[sel]) return;
  LoadedMod& lm = *g_mods[sel];
  PanelText t;   // (on the stack: two publishes of neighbouring frames may overlap)
  if (modlock_acquire(lm.mod.lock, &lm.mod, WAIT_TRY) != LOCK_OK) return;   // (busy: last frame's panel stays)
  panel_format(lm, frame, t);
  modlock_release(lm.mod.lock);
  AcquireSRWLockExclusive(&g_panel_lk);
  memcpy(&g_panel_snap, &t, sizeof t);
  g_panel_snap_at = g_panel_now();
  g_panel_have.store(true);
  ReleaseSRWLockExclusive(&g_panel_lk);
}
// The overlay's read (any thread, at present time): false when the panel is closed or its snapshot is stale
static bool panel_snapshot(PanelText* out) {
  if (!g_panel_have.load(std::memory_order_relaxed)) return false;
  AcquireSRWLockShared(&g_panel_lk);
  bool ok = g_panel_snap_at && g_panel_snap.n > 0 && g_panel_now() - g_panel_snap_at <= kPanelSnapStale;
  if (ok) memcpy(out, &g_panel_snap, sizeof *out);
  ReleaseSRWLockShared(&g_panel_lk);
  return ok;
}
