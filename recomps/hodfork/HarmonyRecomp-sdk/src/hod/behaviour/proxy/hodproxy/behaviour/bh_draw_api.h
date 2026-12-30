// bh_draw_api.h: the cast art (spec §5.7; the proof's second part, spec step 3), included by bh_api.h inside
// namespace bh after bh_game_api.h. Draws are queued by a player's own handlers into its (mod, player) draw list
// (bh_drawlist.h), published at the end of that player's update and drawn by the proxy in that player's owner draw
// (features.h, 824476B8) with the game's sprite draw on a scratch copy of the player's body sprite, as glyphs.h draws
// the compiled glyphs' art. Lua:
//   hod.sprite(path [, {names = {...}}]) -> sprite: a sprite file the game loads by its game path ("data/....opd",
//     lower-case letters, digits, _ - . /; ≤95 bytes), e.g. one the Mod Loader serves. Only while the mod loads
//     (64 per mod, 255 in all; two mods asking for the same file share it; each is
//     loaded only while the game's file table keeps 128 records free: bh_art.h kArtFileReserve; OpenHoD's grows). names: the resource names the game's
//     sprite lookup may know it by (1-4, ≤31 bytes each); default the file's stem, its upper case, the stem + ".opd"
//     and the stem without "p_" (glyphs.h's order). Whether the file is there is decided at boot (the owner-draw
//     hook's check: one log line); a missing file draws nothing, its sprite_ready stays false.
//   hod.sprite_ready(sprite) -> bool: loaded for this stage (the proxy loads every sprite with the stage, as glyphs.h).
//   hod.frame_rect(sprite, frame) -> x, y, w, h or nil: the frame's rectangle in its own pixels (y down, from its
//     origin), learned from the game's own draw of that frame (nil until it was drawn once at scale 1, unflipped and
//     unrotated: a draw with opacity 0 teaches it unseen).
//   hod.draw(sprite, frame, x, y [, {relative, blend, scale_x, scale_y, angle, opacity, flip, tint}]) -> bool: one
//     frame at world (x, y) (pixels; the player's own position is p.x / p.y); relative "after_body" (default; "world"
//     is the same here) or "before_body"; blend "alpha" (default) or "add"; scale_x / scale_y 1/64..64 (the body's
//     own scale is p.scale_x / p.scale_y); angle in radians; opacity 0..1; flip mirrors it; tint 0xRRGGBB. false when
//     the list is full (512 draws a frame; OpenHoD: only when the game's memory runs low) or no buffer was free this frame (a dropped frame, v0.9).
//   hod.draw_quads{source = {sprite, frame} or {texture = id} (v0.52, bh_texture.h), verts = {{x, y, u, v,
//     color}, ...} [, blend, relative]} -> bool: quads of
//     that frame's texture, 4 vertices each (top-left, top-right, bottom-right, bottom-left), x/y world pixels, u/v
//     0..1 across the frame's own texture, color 0xAARRGGBB (default white); 2048 vertices a frame.
//   space (both; v0.66) "world" (default) or "screen": x / y and the quads' x / y are pixels of this machine's view as a
//   1280x720 screen (0, 0 its top-left) and hod.draw's scale is texels per such pixel; the owner draw makes them world
//   pixels with the camera of that moment, each draw (a quad: its first corner) on a whole pixel of the back buffer, so
//   a HUD-like draw stays still and sharp while the view scrolls (a draw made world-space from hod.camera in the update
//   lags the camera the game draws with, and lands between pixels). The game's shake is taken off again (v0.67): a
//   screen-space draw stays put while the view shakes.
//   snap (hod.draw; v0.67) true: a world draw's origin is put on a whole back buffer pixel and its scale on a whole
//   number of back buffer pixels a texel, with the camera the owner draw has, so small point-sampled text keeps its
//   shape while the view scrolls (rounding in the update, against hod.camera, lands differently each frame).
//   pivot_x / pivot_y (hod.draw: whole frame pixels, -4096..4096) shift the frame's pivot (the renderer subtracts them,
//   as the compiled Shield Rod's art does; 0 = the frame's own origin).
//   depth (both; -1e6..1e6) and list (both; 0-6) place the draw (Familiars G2): the draw's depth is the larger of
//   depth and the body sprite's own (it never goes below the player's layer base, as the compiled familiars'), and
//   its render list is list only where the body's own list is lower (raised, never lowered: the compiled familiars'
//   list 5 rule). Left out, both stay the body's own (as before). Lists 7-10 are not offered: the game's sprite draw
//   flips the mirror flag on them. layer (both; v0.47) = "far" | "bg" | "characters" | "front" | "front_pers" (lists
//   0, 2, 3, 5, 6) puts the draw on exactly that list, lower than the body's too, with depth as given (left out: the
//   body's own); not with list.
//   palette (both; 0-255) draws with that palette row of the sprite's palette table (the sprite instance's row byte,
//   as the compiled Nathan's layers: his shadow echo is his body's row 1); left out, row 0 (as before). palette_of
//   (both; a resource name, 1-31 printable bytes) takes the palette table of that game resource instead of the
//   sprite's own: the resource must be loaded (the game's sprite lookup by name, as the compiled Nathan's effect layers
//   use the invisible weapon "p_wpf0"'s); until it is, the draw is made with the sprite's own palette at row 0 (the
//   proxy logs it once; a missing palette never makes a draw invisible).
//   hod.body_sprite(p) -> sprite or nil (Familiars G1): a sprite value meaning "p's own body sprite as it is when the
//     draw is made": hod.draw, hod.draw_quads, hod.frame_rect and hod.sprite_ready take it like a hod.sprite one; the
//     draw copies p's body sprite instance with its own resource (no resource swap, as the compiled familiars' frames
//     appended to the body file). The frame is any number 0..65535: the game's sprite draw skips one past the file's
//     frame count (823D1660 checks it against the count at resource +0x38), so nothing is drawn for it. Ready while p
//     has a body sprite (its last update saw one). nil when p is stale or can't be read (not a player handle: raises). frame_rect: learned
//     from this machine's draws of that body (frames 0-1023; forgotten when its resource changes or the stage ends).
//     The value is p's player number + 1000, the same for every mod; it means whoever has that number when drawn.
//   Draws need a player's update: its frame, tick, before/after_update, equip, anim and cast handlers (elsewhere they
//   raise). A stopped entry's draws go (v0.14); each frame's list replaces the last (none queued: nothing drawn).
// WASM: draw_sprite, sprite_ready, frame_rect, draw, draw_quads, body_sprite, draw_placed, draw_quads_placed,
// draw_palette, draw_quads_palette, draw_layer, draw_quads_layer (v0.47) (below; the same rules).
#pragma once
// (included by bh_api.h inside namespace bh)

// (0.10.0: 32 -> 255 in all, 16 -> 64 per mod, the M-308 Gunner author's notes. T-recomp-fork-sprite-table: no table of
// fixed size. The engine's table grows in blocks of kSpriteBlock that never move (readers index it without a lock while
// a load adds to it), up to kMaxSprites, past what any game's file table can load (2048 records stock, 8192 with the
// file table raise, no count on OpenHoD but one texture each, about 24,000; each sprite takes at least one, bh_art.h guards it); a mod's ids are a list that
// grows too, up to kMaxModSprites, the values below the body sprites' kBodySpriteId.)
static const int kSpriteBlockBits = 8, kSpriteBlock = 1 << kSpriteBlockBits, kSpriteBlocks = 256;
static const int kMaxSprites = kSpriteBlock * kSpriteBlocks;
#ifdef HOD_FORK_HOST   // (a frame's number has 16 bits; the rectangles' memory follows the frames that were drawn)
static const int kMaxSpriteFrames = 65536, kBodyRectFrames = 65536;
#else
static const int kMaxSpriteFrames = 256, kBodyRectFrames = 1024;
#endif
// A frame's learned rectangle. set: the count (BodyRects::set) it was learned under + 1; 0 not known
struct FrameRect {
  float v[4];
  uint32_t set;
};
static const int kDrawCost = 16;   // instructions per draw (quads: + 2 per vertex)
// Body sprites (G1): the mods' value kBodySpriteId + owner slot (owner_of_number); the engine index kBodyAsset + it
static const int kBodySpriteId = 1000, kBodyAsset = kMaxSprites;
static const int kMaxModSprites = kBodySpriteId - 1;
static const int kMaxDrawList = 6;   // the highest render list a draw may ask for (7-10: the sprite draw flips them)
static inline bool sprite_is_body(int g) { return g >= kBodyAsset && g < kBodyAsset + kDrawOwners; }
static_assert(kMaxSprites <= kBodyAsset, "engine sprite indices stay below the body sprites'");
static_assert(kMaxModSprites <= 32767, "bh_mod.h ModTex::sprite (int16_t) holds a mod's sprite id");

// Set at load when a mod names hod.body_sprite (Lua source or WASM import): the owner-draw hook and the lists'
// publishing are wanted even with no hod.sprite file
static std::atomic<bool> g_wants_body_art{false};
// Per player number: whether its last update saw a body sprite (sprite_ready), set by ev_player_update
static std::atomic<bool> g_body_live[kDrawOwners];
// Per player number: the body frames' rectangles learned from this machine's draws of that body (the proxy's draw:
// body_learn), for the resource they were learned from (another resource: the table starts again)
struct BodyRects {
  SRWLOCK lk;
  uint32_t res;
  uint32_t set;   // grows when the table starts again
  Stable<FrameRect> rect;
};
static BodyRects g_body_rects[kDrawOwners];   // (zero-initialised: SRWLOCK_INIT is all zeros)
static void body_learn(int number, uint32_t res, uint32_t frame, float x, float y, float w, float h) {
  if (number < 0 || number >= kDrawOwners || !res || frame >= (uint32_t)kBodyRectFrames || !std::isfinite(x) ||
      !std::isfinite(y) || !std::isfinite(w) || !std::isfinite(h) || !(w >= 0) || !(h >= 0))
    return;
  BodyRects& t = g_body_rects[number];
  AcquireSRWLockExclusive(&t.lk);
  if (t.res != res) t.set++, t.res = res;
  if (FrameRect* f = t.rect.at(frame); f && f->set != t.set + 1) *f = {{x, y, w, h}, t.set + 1};   // (no memory: not known)
  ReleaseSRWLockExclusive(&t.lk);
}
static bool body_rect(int number, int64_t frame, float out[4]) {
  if (number < 0 || number >= kDrawOwners || frame < 0 || frame >= kBodyRectFrames) return false;
  BodyRects& t = g_body_rects[number];
  AcquireSRWLockShared(&t.lk);
  const FrameRect* f = t.rect.get((size_t)frame);
  const bool ok = f && f->set == t.set + 1;
  if (ok) memcpy(out, f->v, sizeof f->v);
  ReleaseSRWLockShared(&t.lk);
  return ok;
}
// The stage ended (ev_players_release): every body forgotten
static void body_art_clear() {
  for (int i = 0; i < kDrawOwners; i++) {
    g_body_live[i].store(false);
    AcquireSRWLockExclusive(&g_body_rects[i].lk);
    g_body_rects[i].set++;
    g_body_rects[i].res = 0;
    ReleaseSRWLockExclusive(&g_body_rects[i].lk);
  }
}

struct SpriteAsset {
  char path[96];
  char names[4][32];
  int nnames;
  std::atomic<int> state;          // 0 not checked yet, 1 on (the file is there), 2 off
  std::atomic<uint32_t> frames;    // the file's frame count (state 1)
  std::atomic<bool> ready;         // loaded for this stage (the proxy's keep)
  SRWLOCK lk;                      // the learned rectangles
  Stable<FrameRect> rect;
};
// The table's blocks (made as it grows, never moved or freed) and its size; sprite_at(i) for i < g_nsprites
static std::atomic<SpriteAsset*> g_sprite_blocks[kSpriteBlocks];
static std::atomic<int> g_nsprites{0};   // (grows only while mods load: published after the entry is made)
static inline SpriteAsset& sprite_at(int i) {
  return g_sprite_blocks[i >> kSpriteBlockBits].load(std::memory_order_acquire)[i & (kSpriteBlock - 1)];
}

static bool sprite_path_ok(const char* p, size_t n) {
  if (n < 10 || n > 95 || memcmp(p, "data/", 5) || memcmp(p + n - 4, ".opd", 4)) return false;
  for (size_t i = 0; i < n; i++) {
    char c = p[i];
    bool ok = (c >= 'a' && c <= 'z') || (c >= '0' && c <= '9') || c == '_' || c == '-' || c == '.' || c == '/';
    if (!ok || (c == '/' && (p[i + 1] == '/' || p[i + 1] == '.')) || (c == '.' && p[i + 1] == '.')) return false;
  }
  return true;
}
static bool sprite_name_ok(const char* s, size_t n) {
  if (n < 1 || n > 31) return false;
  for (size_t i = 0; i < n; i++)
    if ((unsigned char)s[i] <= 0x20 || (unsigned char)s[i] >= 0x7F) return false;
  return true;
}
// The sprite id (1-based, the mod's own) of path for mod m, made or shared; 0 when the tables are full. Load only.
static int sprite_add(Mod& m, const char* path, size_t n, const char (*names)[32], int nnames) {
  char dn[4][32] = {};
  if (!nnames) {   // (the default names: the stem, its upper case, stem.opd, the stem without "p_")
    const char* s = path + n;
    while (s > path && s[-1] != '/') s--;
    size_t sl = (size_t)(path + n - 4 - s);
    if (sl < 1 || sl > 27) return -1;
    memcpy(dn[0], s, sl);
    for (size_t i = 0; i < sl; i++) dn[1][i] = (char)toupper((unsigned char)s[i]);
    memcpy(dn[2], s, sl + 4);
    nnames = 3;
    if (sl > 2 && !memcmp(s, "p_", 2)) memcpy(dn[nnames++], s + 2, sl - 2);
    names = dn;
  }
  int g = -1, ng = g_nsprites.load();
  for (int i = 0; i < ng && g < 0; i++) {
    const SpriteAsset& a = sprite_at(i);
    bool same = strlen(a.path) == n && !memcmp(a.path, path, n) && a.nnames == nnames;
    for (int k = 0; same && k < nnames; k++) same = !strcmp(a.names[k], names[k]);
    if (same) g = i;
  }
  for (int k = 0; k < m.nsprites; k++)
    if (m.sprites[k] == g) return k + 1;   // (asked twice: the same id)
  if (m.nsprites >= kMaxModSprites) return 0;
  if (m.nsprites >= m.sprites_cap) {   // (the mod's list grows; freed with the mod, bh_loader.h)
    int cap = m.sprites_cap ? (m.sprites_cap * 2 < kMaxModSprites ? m.sprites_cap * 2 : kMaxModSprites) : 16;
    int32_t* p = (int32_t*)realloc(m.sprites, sizeof(int32_t) * (size_t)cap);
    if (!p) return 0;
    m.sprites = p, m.sprites_cap = cap;
  }
  if (g < 0) {
    if (ng >= kMaxSprites) return 0;
    std::atomic<SpriteAsset*>& blk = g_sprite_blocks[ng >> kSpriteBlockBits];
    if (!blk.load(std::memory_order_acquire)) {
      SpriteAsset* nb = new (std::nothrow) SpriteAsset[kSpriteBlock]();
      if (!nb) return 0;
      blk.store(nb, std::memory_order_release);
    }
    SpriteAsset& a = sprite_at(ng);
    memset(a.path, 0, sizeof a.path);
    memcpy(a.path, path, n);
    memset(a.names, 0, sizeof a.names);
    for (int k = 0; k < nnames; k++) strcpy(a.names[k], names[k]);
    a.nnames = nnames;
    a.state.store(0);
    a.frames.store(0);
    a.ready.store(false);
    InitializeSRWLock(&a.lk);
    a.rect.reset();
    g = ng;
    g_nsprites.store(ng + 1, std::memory_order_release);
  }
  m.sprites[m.nsprites++] = g;
  return m.nsprites;
}
// The engine-wide index of mod m's sprite id, or -1
static int sprite_of(const Mod& m, int64_t id) { return id >= 1 && id <= m.nsprites ? m.sprites[id - 1] : -1; }
// ... or of a body sprite value (G1: kBodyAsset + the player number)
static int sprite_index(const Mod& m, int64_t id) {
  return id >= kBodySpriteId && id < kBodySpriteId + kDrawOwners ? kBodyAsset + (int)(id - kBodySpriteId) : sprite_of(m, id);
}

// The proxy, at boot (the owner-draw hook's check): the file's verdict
static void sprite_set_state(int i, bool on, uint32_t frames) {
  if (i < 0 || i >= g_nsprites.load()) return;
  sprite_at(i).frames.store(on ? frames : 0);
  sprite_at(i).state.store(on ? 1 : 2);
}
// The proxy, at each keep and draw: whether the game found it this stage
static void sprite_set_ready(int i, bool ready) {
  if (i >= 0 && i < g_nsprites.load() && sprite_at(i).ready.load(std::memory_order_relaxed) != ready)
    sprite_at(i).ready.store(ready);
}
// The proxy, after drawing a frame unflipped and unrotated: its rectangle (frame pixels, y down)
static void sprite_learn(int i, uint32_t frame, float x, float y, float w, float h) {
  if (i < 0 || i >= g_nsprites.load() || frame >= (uint32_t)kMaxSpriteFrames || !std::isfinite(x) || !std::isfinite(y) ||
      !std::isfinite(w) || !std::isfinite(h) || !(w >= 0) || !(h >= 0))
    return;
  SpriteAsset& a = sprite_at(i);
  AcquireSRWLockExclusive(&a.lk);
  if (FrameRect* f = a.rect.at(frame); f && !f->set) *f = {{x, y, w, h}, 1};   // (learned once; no memory: not known)
  ReleaseSRWLockExclusive(&a.lk);
}
static bool sprite_rect(int i, int64_t frame, float out[4]) {
  if (i < 0 || i >= g_nsprites.load() || frame < 0 || frame >= kMaxSpriteFrames) return false;
  SpriteAsset& a = sprite_at(i);
  AcquireSRWLockShared(&a.lk);
  const FrameRect* f = a.rect.get((size_t)frame);
  const bool ok = f && f->set;
  if (ok) memcpy(out, f->v, sizeof f->v);
  ReleaseSRWLockShared(&a.lk);
  return ok;
}

// sprite_ready of an engine index
static bool sprite_ready_now(int g) {
  if (sprite_is_body(g)) return g_body_live[g - kBodyAsset].load(std::memory_order_relaxed);
  return sprite_at(g).state.load() == 1 && sprite_at(g).ready.load();
}
// frame_rect of an engine index
static bool sprite_rect_any(int g, int64_t frame, float out[4]) {
  return sprite_is_body(g) ? body_rect(g - kBodyAsset, frame, out) : sprite_rect(g, frame, out);
}

// --- the per-(mod, player) lists (the writer: the owning mod, under its lock) ------------------------------------------

// This entry's list: the running player's (its owner scope), or null outside a player's update
static DrawList* draw_list_here(Mod& m) {
  int o = ts()->owner_scope;
  return o >= 0 && o < kDrawOwners ? &m.draws[o] : nullptr;
}
// Phase 2 of a draw: queued into this player's list (false: full, or no buffer free this frame)
static bool draw_queue(Mod& m, DrawList* d, const DrawCmd& c, const QuadVert* v = nullptr, uint32_t nv = 0) {
  DrawBuf* b = drawlist_back(*d, g_frame_no.load(std::memory_order_relaxed));
  if (b && drawbuf_pictures(b) >= d->room.load(std::memory_order_relaxed)) {   // (the last pass ran out of the game's memory there)
    mod_limit(m, LIM_DRAWS, kDrawsLow);
    return false;
  }
  bool ok = v ? drawlist_add_quads(b, c, v, nv) : drawlist_add(b, c);
  if (!ok) {
    if (b) mod_limit(m, LIM_DRAWS, kMaxDraws == INT32_MAX ? "draws: no memory for more this frame: later draws refused"
                                                          : "draws: a player's list is full this frame (512 draws, 2048 quad corners): later draws refused");
    else mod_limit(m, LIM_DRAW_FRAME, "draws: no free buffer this frame (the frame's draws dropped; the renderer was behind)");
  }
  return ok;
}

// FNV-1 of a resource name (the game's 825BFF28, case-sensitive: bh_art.h's fnv1)
static uint32_t draw_name_hash(const char* s, size_t n) {
  uint32_t h = 0x811C9DC5u;
  for (size_t i = 0; i < n; i++) h = (h * 0x01000193u) ^ (uint8_t)s[i];
  return h;
}

// A DrawCmd's defaults
static DrawCmd draw_cmd(int sprite, uint32_t frame, double x, double y) {
  DrawCmd c = {};
  c.sprite = (uint32_t)sprite, c.frame = frame;
  c.x = (float)x, c.y = (float)y;
  c.scale_x = c.scale_y = c.opacity = 1;
  c.tint = 0xFFFFFFFFu;
  c.palette = -1;
  c.depth = std::nanf("");
  c.list = 0xFF;
  c.relative = 2;
  return c;
}
// The frame check: a known frame count bounds it (not checked yet: up to the table's size)
static bool draw_frame_ok(int g, int64_t frame) {
  if (sprite_is_body(g)) return frame >= 0 && frame <= 65535;   // (the game's draw skips frames past the file's count)
  uint32_t n = sprite_at(g).frames.load(std::memory_order_relaxed);
  return frame >= 0 && frame <= 65535 && (!n || frame < (int64_t)n);
}
static bool draw_finite(double v, double lim) { return std::isfinite(v) && std::fabs(v) <= lim; }

// --- Lua -----------------------------------------------------------------------------------------------------------------

static int api_sprite(lua_State* L) {
  const char* fn = "hod.sprite";
  LuaMod* lm = lm_of(L);
  if (!lm->mod->loading) return luaL_error(L, "%s: only while the mod loads", fn);
  size_t n = 0;
  const char* path = lua_type(L, 1) == LUA_TSTRING ? lua_tolstring(L, 1, &n) : nullptr;
  if (!path || !sprite_path_ok(path, n))
    return luaL_error(L, "%s: the path must be a game path \"data/....opd\" (a-z 0-9 _ - . /, at most 95 bytes)", fn);
  char names[4][32] = {};
  int nn = 0;
  if (!lua_isnoneornil(L, 2)) {
    luaL_checktype(L, 2, LUA_TTABLE);
    static const char* const kOk[] = {"names", nullptr};
    rl_keys(L, 2, fn, kOk, nullptr);
    if (lua_getfield(L, 2, "names") != LUA_TNIL) {
      if (lua_type(L, -1) != LUA_TTABLE) return luaL_error(L, "%s: names must be a list of 1-4 strings", fn);
      lua_Integer len = luaL_len(L, -1);
      if (len < 1 || len > 4) return luaL_error(L, "%s: names must be a list of 1-4 strings", fn);
      for (lua_Integer k = 1; k <= len; k++) {
        lua_geti(L, -1, k);
        size_t sl = 0;
        const char* s = lua_type(L, -1) == LUA_TSTRING ? lua_tolstring(L, -1, &sl) : nullptr;
        if (!s || !sprite_name_ok(s, sl)) return luaL_error(L, "%s: a name is 1-31 printable bytes, no spaces", fn);
        memcpy(names[nn++], s, sl);
        lua_pop(L, 1);
      }
    }
    lua_pop(L, 1);
  }
  int id = sprite_add(*lm->mod, path, n, names, nn);
  if (id < 0) return luaL_error(L, "%s: the file's name must be 1-27 bytes before .opd", fn);
  if (!id) return luaL_error(L, "%s: no sprite left (%d per mod, %d in all)", fn, kMaxModSprites, kMaxSprites);
  lua_pushinteger(L, id);
  return 1;
}

static int lua_sprite_arg(lua_State* L, int idx, const char* fn) {
  int isint = 0;
  lua_Integer id = lua_tointegerx(L, idx, &isint);
  int g = isint ? sprite_index(*lm_of(L)->mod, id) : -1;
  if (g < 0) luaL_error(L, "%s: not one of this mod's sprites (hod.sprite's or hod.body_sprite's result)", fn);
  return g;
}

static int api_sprite_ready(lua_State* L) {
  int g = lua_sprite_arg(L, 1, "hod.sprite_ready");
  lua_pushboolean(L, sprite_ready_now(g));
  return 1;
}

static int api_frame_rect(lua_State* L) {
  const char* fn = "hod.frame_rect";
  int g = lua_sprite_arg(L, 1, fn);
  int isint = 0;
  lua_Integer f = lua_tointegerx(L, 2, &isint);
  if (!isint || !draw_frame_ok(g, f)) return luaL_error(L, "%s: frame must be one of the sprite's frames", fn);
  lm_charge(L, kGetCost);
  float r[4];
  bh_engine_enter(L);
  bool ok = sprite_rect_any(g, f, r);
  bh_engine_leave(L);
  if (!ok) {
    lua_pushnil(L);
    return 1;
  }
  for (float v : r) lua_pushnumber(L, v);
  return 4;
}

// The body sprite value of player handle h: kBodySpriteId + its owner slot (owner_of_number of its player number; 0:
// stale, unreadable, or no slot)
static int64_t body_sprite_id(uint64_t h) {
  uint32_t g = player_guest(h);
  double n = -1;
  if (!g || !game_field(g, PF_NUMBER, &n) || !(n >= 0 && n <= INT32_MAX)) return 0;
  int o = owner_of_number((int32_t)n);
  return o >= 0 && o < kDrawOwners ? kBodySpriteId + o : 0;
}
static int api_body_sprite(lua_State* L) {
  uint64_t h = lm_to_handle(L, 1, K_PLAYER);
  if (!h) return luaL_error(L, "hod.body_sprite: the argument must be a player");
  lm_charge(L, kGetCost);
  bh_engine_enter(L);
  int64_t id = body_sprite_id(h);
  bh_engine_leave(L);
  if (id) lua_pushinteger(L, id);
  else lua_pushnil(L);
  return 1;
}

static int texture_find(const Mod& m, const char* s, size_t n, uint32_t* frame);   // (bh_texture.h)

// The shared options of draw and draw_quads (the table at t)
static void lua_draw_opts(lua_State* L, int t, const char* fn, DrawCmd& c, bool quads) {
  static const struct {
    const char* name;
    uint8_t list;
  } kLayers[] = {{"far", 0}, {"bg", 2}, {"characters", 3}, {"front", 5}, {"front_pers", 6}};   // (v0.47)
  if (lua_getfield(L, t, "relative") != LUA_TNIL) {
    const char* s = lua_type(L, -1) == LUA_TSTRING ? lua_tostring(L, -1) : "";
    if (!strcmp(s, "world") || !strcmp(s, "after_body")) c.relative = 2;
    else if (!strcmp(s, "before_body")) c.relative = 1;
    else luaL_error(L, "%s: relative is \"world\", \"after_body\" or \"before_body\"", fn);
  }
  lua_pop(L, 1);
  if (lua_getfield(L, t, "blend") != LUA_TNIL) {
    const char* s = lua_type(L, -1) == LUA_TSTRING ? lua_tostring(L, -1) : "";
    if (!strcmp(s, "add")) c.blend = 1;
    else if (strcmp(s, "alpha")) luaL_error(L, "%s: blend is \"alpha\" or \"add\"", fn);
  }
  lua_pop(L, 1);
  if (lua_getfield(L, t, "snap") != LUA_TNIL) {   // (v0.67: hod.draw only; a world draw on whole pixels at the draw)
    if (lua_type(L, -1) != LUA_TBOOLEAN) luaL_error(L, "%s: snap is true or false", fn);
    c.snap = lua_toboolean(L, -1) ? 1 : 0;
  }
  lua_pop(L, 1);
  if (lua_getfield(L, t, "space") != LUA_TNIL) {   // (v0.66: screen pixels, placed with the camera of the draw)
    const char* s = lua_type(L, -1) == LUA_TSTRING ? lua_tostring(L, -1) : "";
    if (!strcmp(s, "screen")) c.screen = 1;
    else if (strcmp(s, "world")) luaL_error(L, "%s: space is \"world\" or \"screen\"", fn);
  }
  lua_pop(L, 1);
  double v = 0;
  if (rl_num(L, t, "depth", -1e6, 1e6, fn, &v)) c.depth = (float)v;   // (G2: at least the body's own, at the draw)
  lua_Integer li = 0;
  bool has_list = rl_int(L, t, "list", 0, kMaxDrawList, fn, &li);
  if (has_list) c.list = (uint8_t)li;
  if (lua_getfield(L, t, "layer") != LUA_TNIL) {   // (layer, v0.47: exactly that list, lower than the body's too)
    int found = -1;
    for (const auto& k : kLayers)
      if (lua_type(L, -1) == LUA_TSTRING && !strcmp(lua_tostring(L, -1), k.name)) found = k.list;
    if (found < 0) luaL_error(L, "%s: layer is \"far\", \"bg\", \"characters\", \"front\" or \"front_pers\"", fn);
    if (has_list) luaL_error(L, "%s: one of layer and list", fn);
    c.list = (uint8_t)found, c.layer_abs = 1;
  }
  lua_pop(L, 1);
  if (rl_int(L, t, "palette", 0, 255, fn, &li)) c.palette = (int32_t)li;
  if (lua_getfield(L, t, "palette_of") != LUA_TNIL) {
    size_t sl = 0;
    const char* s = lua_type(L, -1) == LUA_TSTRING ? lua_tolstring(L, -1, &sl) : nullptr;
    if (!s || !sprite_name_ok(s, sl)) luaL_error(L, "%s: palette_of is a resource name, 1-31 printable bytes, no spaces", fn);
    c.palette_of = draw_name_hash(s, sl);
  }
  lua_pop(L, 1);
  if (quads) return;
  if (rl_num(L, t, "scale_x", 1.0 / 64, 64, fn, &v)) c.scale_x = (float)v;
  if (rl_num(L, t, "scale_y", 1.0 / 64, 64, fn, &v)) c.scale_y = (float)v;
  if (rl_num(L, t, "angle", -1e6, 1e6, fn, &v)) c.angle = (float)v;
  if (rl_num(L, t, "opacity", 0, 1, fn, &v)) c.opacity = (float)v;
  lua_Integer pv = 0;   // (the frame's pivot shift in its own pixels: the renderer subtracts it; quads take none)
  if (rl_int(L, t, "pivot_x", -4096, 4096, fn, &pv)) c.pivot_x = (float)pv;
  if (rl_int(L, t, "pivot_y", -4096, 4096, fn, &pv)) c.pivot_y = (float)pv;
  lua_Integer tint = 0;
  if (rl_int(L, t, "tint", 0, 0xFFFFFF, fn, &tint)) c.tint = 0xFF000000u | (uint32_t)tint;
  lua_getfield(L, t, "flip");
  c.flip = lua_toboolean(L, -1) ? 1 : 0;
  lua_pop(L, 1);
}

static DrawList* lua_draw_list(lua_State* L, const char* fn) {
  DrawList* d = draw_list_here(*lm_of(L)->mod);
  if (!d)
    luaL_error(L, "%s: only in a player's update (its frame, tick, before/after_update, equip, anim or cast handlers)",
               fn);
  return d;
}

static int api_draw(lua_State* L) {
  const char* fn = "hod.draw";
  static const char* const kOk[] = {"relative", "blend", "scale_x", "scale_y", "angle", "opacity", "flip", "tint",
                                    "layer", "depth", "list", "palette", "palette_of", "pivot_x", "pivot_y", "space",
                                    "snap", nullptr};
  int g = lua_sprite_arg(L, 1, fn);
  int isint = 0, nx = 0, ny = 0;
  lua_Integer f = lua_tointegerx(L, 2, &isint);
  if (!isint || !draw_frame_ok(g, f)) return luaL_error(L, "%s: frame must be one of the sprite's frames", fn);
  double x = lua_tonumberx(L, 3, &nx), y = lua_tonumberx(L, 4, &ny);
  if (!nx || !ny || !draw_finite(x, 1e7) || !draw_finite(y, 1e7)) return luaL_error(L, "%s: x and y must be numbers", fn);
  DrawCmd c = draw_cmd(g, (uint32_t)f, x, y);
  if (!lua_isnoneornil(L, 5)) {
    luaL_checktype(L, 5, LUA_TTABLE);
    rl_keys(L, 5, fn, kOk, nullptr);
    lua_draw_opts(L, 5, fn, c, false);
  }
  DrawList* d = lua_draw_list(L, fn);
  lm_charge(L, kDrawCost);
  bh_engine_enter(L);
  bool ok = draw_queue(*lm_of(L)->mod, d, c);
  bh_engine_leave(L);
  lua_pushboolean(L, ok);
  return 1;
}

static int api_draw_quads(lua_State* L) {
  const char* fn = "hod.draw_quads";
  static const char* const kOk[] = {"source", "verts", "relative", "blend", "layer", "depth", "list", "palette",
                                    "palette_of", "space", nullptr};   // (pivot_x / pivot_y: hod.draw only; an unknown key here)
  luaL_checktype(L, 1, LUA_TTABLE);
  rl_keys(L, 1, fn, kOk, nullptr);
  if (lua_getfield(L, 1, "source") != LUA_TTABLE)
    return luaL_error(L, "%s: source = {sprite, frame} or {texture = id} is required", fn);
  int g = -1, isint = 0;
  lua_Integer f = 0;
  if (lua_getfield(L, -1, "texture") != LUA_TNIL) {   // (assets.textures, v0.52: bh_texture.h)
    size_t n = 0;
    const char* s = lua_type(L, -1) == LUA_TSTRING ? lua_tolstring(L, -1, &n) : nullptr;
    uint32_t tf = 0;
    int id = s ? texture_find(*lm_of(L)->mod, s, n, &tf) : 0;
    if (!id) return luaL_error(L, "%s: source.texture is not one of this mod's textures (its assets.textures ids)", fn);
    if (lua_geti(L, -2, 1) != LUA_TNIL || lua_geti(L, -3, 2) != LUA_TNIL)
      return luaL_error(L, "%s: source is {sprite, frame} or {texture = id}, not both", fn);
    lua_pop(L, 2);
    g = sprite_of(*lm_of(L)->mod, id), f = tf;
    if (g < 0 || !draw_frame_ok(g, f)) return luaL_error(L, "%s: the texture's frame is not in its sprite file", fn);
  } else {
    lua_geti(L, -2, 1);
    g = lua_sprite_arg(L, -1, fn);
    lua_pop(L, 1);
    lua_geti(L, -2, 2);
    f = lua_tointegerx(L, -1, &isint);
    if (!isint || !draw_frame_ok(g, f)) return luaL_error(L, "%s: the source's frame must be one of the sprite's frames", fn);
    lua_pop(L, 1);
  }
  lua_pop(L, 2);
  DrawCmd c = draw_cmd(g, (uint32_t)f, 0, 0);
  lua_draw_opts(L, 1, fn, c, true);
  if (lua_getfield(L, 1, "verts") != LUA_TTABLE) return luaL_error(L, "%s: verts = {{x, y, u, v, color}, ...} is required", fn);
  lua_Integer n = luaL_len(L, -1);
  if (n < 4 || n % 4 || n > (lua_Integer)kMaxQuadVerts)
    return luaL_error(L, "%s: verts must hold 4, 8, ... vertices (at most %d)", fn, (int)kMaxQuadVerts);
  lm_charge(L, kDrawCost + 2 * (size_t)n);   // (before the walk over them)
  QuadVert* v = (QuadVert*)lua_newuserdatauv(L, sizeof(QuadVert) * (size_t)n, 0);   // (freed by the collector)
  int vt = lua_gettop(L) - 1;
  for (lua_Integer i = 1; i <= n; i++) {
    if (lua_geti(L, vt, i) != LUA_TTABLE) return luaL_error(L, "%s: vertex %d must be {x, y, u, v [, color]}", fn, (int)i);
    double e[4];
    for (int k = 0; k < 4; k++) {
      lua_geti(L, -1, k + 1);
      int isnum = 0;
      e[k] = lua_tonumberx(L, -1, &isnum);
      if (!isnum || !draw_finite(e[k], k < 2 ? 1e7 : 1) || (k >= 2 && e[k] < 0))
        return luaL_error(L, "%s: vertex %d: x, y numbers, u and v 0..1", fn, (int)i);
      lua_pop(L, 1);
    }
    uint32_t col = 0xFFFFFFFFu;
    if (lua_geti(L, -1, 5) != LUA_TNIL) {
      lua_Integer cv = lua_tointegerx(L, -1, &isint);
      if (!isint || cv < 0 || cv > 0xFFFFFFFFll) return luaL_error(L, "%s: vertex %d: color 0xAARRGGBB", fn, (int)i);
      col = (uint32_t)cv;
    }
    lua_pop(L, 2);
    v[i - 1] = {(float)e[0], (float)e[1], (float)e[2], (float)e[3], col};
  }
  DrawList* d = lua_draw_list(L, fn);
  bh_engine_enter(L);
  bool ok = draw_queue(*lm_of(L)->mod, d, c, v, (uint32_t)n);
  bh_engine_leave(L);
  lua_pushboolean(L, ok);
  return 1;
}

// --- WebAssembly ---------------------------------------------------------------------------------------------------------
// sprite(path ptr, len) -> i32 id (only in hod_init; names: the defaults; 0 when no sprite is left)
// sprite_ready(id) -> i32; frame_rect(id, frame, out ptr) -> i32 (1: 4 f32 x, y, w, h written; 0 not known yet)
// draw(id, frame, f64 x, f64 y, f64 scale_x, f64 scale_y, f64 angle, f64 opacity, i32 flags, i32 tint) -> i32
//   flags: bit 0 additive, bit 1 flipped, bit 2 before the body, bit 3 screen space (v0.66), bit 4 snap (v0.67); tint
//   0xRRGGBB
// draw_quads(id, frame, verts ptr, i32 count, i32 flags) -> i32: count vertices of 20 bytes (f32 x, y, u, v; u32 color
//   0xAARRGGBB), a multiple of 4 (the older proxy: ≤2048); flags: bit 0 additive, bit 2 before the body, bit 3 screen space (v0.66)
// body_sprite(p) -> i32: the body sprite value of player p (0 when p is stale or can't be read; not a player: traps)
// draw_placed(the draw's arguments, f64 depth, i32 list) / draw_quads_placed(the draw_quads' arguments, f64 depth,
//   i32 list) -> i32: with G2's depth (NaN: the body's own) and list (-1: the body's own; else 0-6)
// draw_palette(draw_placed's arguments, i32 palette, palette_of ptr, i32 len) / draw_quads_palette(draw_quads_placed's
//   arguments, i32 palette, ptr, i32 len) -> i32: palette -1 (row 0) or a row 0-255; len 0 = no palette_of (ptr
//   ignored), else the resource name (1-31 printable bytes)
// draw_pivot(draw_palette's arguments, i32 pivot_x, i32 pivot_y) -> i32: hod.draw's pivot_x / pivot_y (whole frame
//   pixels, -4096..4096; out of range traps). draw_quads has no pivot (neither has Lua's). (parity 2c)
// A bad id or frame, a value out of range or a draw outside a player's update traps (as the Lua calls raise).

static int wd_sprite(WasmMod* wm, int32_t id) { return sprite_index(*wm->mod, id); }

m3ApiRawFunction(wapi_sprite) {
  m3ApiReturnType(int32_t);
  m3ApiGetArgMem(const char*, p);
  m3ApiGetArg(int32_t, len);
  WasmMod* wm = (WasmMod*)m3_GetUserData(runtime);
  if (!wm->mod->loading) m3ApiTrap("hod.sprite: only in hod_init");
  if (len < 0 || len > 95) m3ApiTrap("hod.sprite: a game path of at most 95 bytes");
  m3ApiCheckMem(p, (size_t)len);
  char path[96];
  memcpy(path, p, (size_t)len);
  path[len] = 0;
  if (!sprite_path_ok(path, (size_t)len)) m3ApiTrap("hod.sprite: the path must be a game path \"data/....opd\"");
  int id = sprite_add(*wm->mod, path, (size_t)len, nullptr, 0);
  if (id < 0) m3ApiTrap("hod.sprite: the file's name must be 1-27 bytes before .opd");
  m3ApiReturn(id);
}

m3ApiRawFunction(wapi_sprite_ready) {
  m3ApiReturnType(int32_t);
  m3ApiGetArg(int32_t, id);
  int g = wd_sprite((WasmMod*)m3_GetUserData(runtime), id);
  if (g < 0) m3ApiTrap("hod.sprite_ready: not one of this mod's sprites");
  m3ApiReturn(sprite_ready_now(g) ? 1 : 0);
}

m3ApiRawFunction(wapi_frame_rect) {
  m3ApiReturnType(int32_t);
  m3ApiGetArg(int32_t, id);
  m3ApiGetArg(int32_t, frame);
  m3ApiGetArgMem(float*, out);
  m3ApiCheckMem(out, sizeof(float) * 4);
  int g = wd_sprite((WasmMod*)m3_GetUserData(runtime), id);
  if (g < 0 || !draw_frame_ok(g, frame)) m3ApiTrap("hod.frame_rect: not one of this mod's sprites and frames");
  if (!wm_pay(runtime, kGetCost)) m3ApiTrap(wm_pay_trap(runtime));
  float r[4];
  if (!sprite_rect_any(g, frame, r)) m3ApiReturn(0);
  memcpy(out, r, sizeof r);   // (the module's memory: unaligned stores are fine on x86)
  m3ApiReturn(1);
}

// The shared halves of draw / draw_placed and draw_quads / draw_quads_placed: nullptr, or the trap's text (*ok the result)
static const char* wd_draw(IM3Runtime runtime, int32_t id, int32_t frame, double x, double y, double sx, double sy,
                           double angle, double opacity, int32_t flags, int32_t tint, double depth, int32_t list,
                           int32_t* ok, int32_t palette = -1, uint32_t palette_of = 0, int32_t pivot_x = 0,
                           int32_t pivot_y = 0, bool layer_abs = false) {
  WasmMod* wm = (WasmMod*)m3_GetUserData(runtime);
  int g = wd_sprite(wm, id);
  if (g < 0 || !draw_frame_ok(g, frame)) return "hod.draw: not one of this mod's sprites and frames";
  if (pivot_x < -4096 || pivot_x > 4096 || pivot_y < -4096 || pivot_y > 4096)
    return "hod.draw_pivot: pivot_x and pivot_y are whole frame pixels, -4096..4096";
  if (!draw_finite(x, 1e7) || !draw_finite(y, 1e7) || !(sx >= 1.0 / 64 && sx <= 64) || !(sy >= 1.0 / 64 && sy <= 64) ||
      !draw_finite(angle, 1e6) || !(opacity >= 0 && opacity <= 1) || (flags & ~31) || tint < 0 || tint > 0xFFFFFF ||
      !(depth != depth || draw_finite(depth, 1e6)) || list < -1 || list > kMaxDrawList || palette < -1 || palette > 255)
    return "hod.draw: a value out of range";
  DrawList* d = draw_list_here(*wm->mod);
  if (!d) return "hod.draw: only in a player's update";
  if (!wm_pay(runtime, kDrawCost)) return wm_pay_trap(runtime);
  DrawCmd c = draw_cmd(g, (uint32_t)frame, x, y);
  c.scale_x = (float)sx, c.scale_y = (float)sy, c.angle = (float)angle, c.opacity = (float)opacity;
  c.blend = flags & 1, c.flip = (flags >> 1) & 1, c.relative = (flags & 4) ? 1 : 2, c.screen = (flags >> 3) & 1;
  c.snap = (flags >> 4) & 1;
  c.tint = 0xFF000000u | (uint32_t)tint;
  if (depth == depth) c.depth = (float)depth;
  if (list >= 0) c.list = (uint8_t)list, c.layer_abs = layer_abs ? 1 : 0;
  c.palette = palette, c.palette_of = palette_of;
  if (pivot_x) c.pivot_x = (float)pivot_x;   // (as lua_draw_opts: 0 is the frame's own origin)
  if (pivot_y) c.pivot_y = (float)pivot_y;
  *ok = draw_queue(*wm->mod, d, c) ? 1 : 0;
  return nullptr;
}

m3ApiRawFunction(wapi_draw) {
  m3ApiReturnType(int32_t);
  m3ApiGetArg(int32_t, id);
  m3ApiGetArg(int32_t, frame);
  m3ApiGetArg(double, x);
  m3ApiGetArg(double, y);
  m3ApiGetArg(double, sx);
  m3ApiGetArg(double, sy);
  m3ApiGetArg(double, angle);
  m3ApiGetArg(double, opacity);
  m3ApiGetArg(int32_t, flags);
  m3ApiGetArg(int32_t, tint);
  int32_t ok = 0;
  if (const char* e = wd_draw(runtime, id, frame, x, y, sx, sy, angle, opacity, flags, tint, std::nan(""), -1, &ok))
    m3ApiTrap(e);
  m3ApiReturn(ok);
}

m3ApiRawFunction(wapi_draw_placed) {
  m3ApiReturnType(int32_t);
  m3ApiGetArg(int32_t, id);
  m3ApiGetArg(int32_t, frame);
  m3ApiGetArg(double, x);
  m3ApiGetArg(double, y);
  m3ApiGetArg(double, sx);
  m3ApiGetArg(double, sy);
  m3ApiGetArg(double, angle);
  m3ApiGetArg(double, opacity);
  m3ApiGetArg(int32_t, flags);
  m3ApiGetArg(int32_t, tint);
  m3ApiGetArg(double, depth);
  m3ApiGetArg(int32_t, list);
  int32_t ok = 0;
  if (const char* e = wd_draw(runtime, id, frame, x, y, sx, sy, angle, opacity, flags, tint, depth, list, &ok))
    m3ApiTrap(e);
  m3ApiReturn(ok);
}

static const char* wd_draw_quads(IM3Runtime runtime, int32_t id, int32_t frame, const uint8_t* vp, int32_t n,
                                 int32_t flags, double depth, int32_t list, int32_t* ok, int32_t palette = -1,
                                 uint32_t palette_of = 0, bool layer_abs = false) {
  WasmMod* wm = (WasmMod*)m3_GetUserData(runtime);
  int g = wd_sprite(wm, id);
  if (g < 0 || !draw_frame_ok(g, frame)) return "hod.draw_quads: not one of this mod's sprites and frames";
  if (n < 4 || n % 4 || n > (int32_t)kMaxQuadVerts || (flags & ~13)) return kMaxQuadVerts == INT32_MAX ? "hod.draw_quads: 4, 8, ... vertices" : "hod.draw_quads: 4, 8, ... vertices, at most 2048";
  if (!(depth != depth || draw_finite(depth, 1e6)) || list < -1 || list > kMaxDrawList || palette < -1 || palette > 255)
    return "hod.draw_quads: a value out of range";
  DrawList* d = draw_list_here(*wm->mod);
  if (!d) return "hod.draw_quads: only in a player's update";
  if (!wm_pay(runtime, kDrawCost + 2 * (uint64_t)n)) return wm_pay_trap(runtime);
  static_assert(sizeof(QuadVert) == 20, "QuadVert is the ABI's 20 bytes");
  for (int32_t i = 0; i < n; i++) {   // (checked in the module's memory, which nothing else changes during the call)
    QuadVert q;
    memcpy(&q, vp + 20 * (size_t)i, sizeof q);
    if (!draw_finite(q.x, 1e7) || !draw_finite(q.y, 1e7) || !(q.u >= 0 && q.u <= 1) || !(q.v >= 0 && q.v <= 1))
      return "hod.draw_quads: a vertex out of range (x, y finite, u and v 0..1)";
  }
  DrawCmd c = draw_cmd(g, (uint32_t)frame, 0, 0);
  c.blend = flags & 1, c.relative = (flags & 4) ? 1 : 2, c.screen = (flags >> 3) & 1;
  if (depth == depth) c.depth = (float)depth;
  if (list >= 0) c.list = (uint8_t)list, c.layer_abs = layer_abs ? 1 : 0;
  c.palette = palette, c.palette_of = palette_of;
  *ok = draw_queue(*wm->mod, d, c, (const QuadVert*)vp, (uint32_t)n) ? 1 : 0;   // (copied by memcpy: unaligned is fine)
  return nullptr;
}

m3ApiRawFunction(wapi_draw_quads) {
  m3ApiReturnType(int32_t);
  m3ApiGetArg(int32_t, id);
  m3ApiGetArg(int32_t, frame);
  m3ApiGetArgMem(const uint8_t*, vp);
  m3ApiGetArg(int32_t, n);
  m3ApiGetArg(int32_t, flags);
  if (n >= 4 && n <= (int32_t)kMaxQuadVerts) m3ApiCheckMem(vp, (size_t)n * 20);
  int32_t ok = 0;
  if (const char* e = wd_draw_quads(runtime, id, frame, vp, n, flags, std::nan(""), -1, &ok)) m3ApiTrap(e);
  m3ApiReturn(ok);
}

m3ApiRawFunction(wapi_draw_quads_placed) {
  m3ApiReturnType(int32_t);
  m3ApiGetArg(int32_t, id);
  m3ApiGetArg(int32_t, frame);
  m3ApiGetArgMem(const uint8_t*, vp);
  m3ApiGetArg(int32_t, n);
  m3ApiGetArg(int32_t, flags);
  m3ApiGetArg(double, depth);
  m3ApiGetArg(int32_t, list);
  if (n >= 4 && n <= (int32_t)kMaxQuadVerts) m3ApiCheckMem(vp, (size_t)n * 20);
  int32_t ok = 0;
  if (const char* e = wd_draw_quads(runtime, id, frame, vp, n, flags, depth, list, &ok)) m3ApiTrap(e);
  m3ApiReturn(ok);
}

// The palette_of argument of draw_palette / draw_quads_palette: false = a bad name (*hash 0 when len is 0)
static bool wd_palette_of(const char* p, int32_t len, uint32_t* hash) {
  *hash = 0;
  if (!len) return true;
  if (len < 0 || len > 31 || !sprite_name_ok(p, (size_t)len)) return false;
  *hash = draw_name_hash(p, (size_t)len);
  return true;
}

m3ApiRawFunction(wapi_draw_palette) {
  m3ApiReturnType(int32_t);
  m3ApiGetArg(int32_t, id);
  m3ApiGetArg(int32_t, frame);
  m3ApiGetArg(double, x);
  m3ApiGetArg(double, y);
  m3ApiGetArg(double, sx);
  m3ApiGetArg(double, sy);
  m3ApiGetArg(double, angle);
  m3ApiGetArg(double, opacity);
  m3ApiGetArg(int32_t, flags);
  m3ApiGetArg(int32_t, tint);
  m3ApiGetArg(double, depth);
  m3ApiGetArg(int32_t, list);
  m3ApiGetArg(int32_t, palette);
  m3ApiGetArgMem(const char*, np);
  m3ApiGetArg(int32_t, nlen);
  if (nlen > 0 && nlen <= 31) m3ApiCheckMem(np, (size_t)nlen);
  uint32_t hash = 0;
  if (!wd_palette_of(np, nlen, &hash)) m3ApiTrap("hod.draw: palette_of is a resource name, 1-31 printable bytes");
  int32_t ok = 0;
  if (const char* e = wd_draw(runtime, id, frame, x, y, sx, sy, angle, opacity, flags, tint, depth, list, &ok, palette, hash))
    m3ApiTrap(e);
  m3ApiReturn(ok);
}

m3ApiRawFunction(wapi_draw_pivot) {
  m3ApiReturnType(int32_t);
  m3ApiGetArg(int32_t, id);
  m3ApiGetArg(int32_t, frame);
  m3ApiGetArg(double, x);
  m3ApiGetArg(double, y);
  m3ApiGetArg(double, sx);
  m3ApiGetArg(double, sy);
  m3ApiGetArg(double, angle);
  m3ApiGetArg(double, opacity);
  m3ApiGetArg(int32_t, flags);
  m3ApiGetArg(int32_t, tint);
  m3ApiGetArg(double, depth);
  m3ApiGetArg(int32_t, list);
  m3ApiGetArg(int32_t, palette);
  m3ApiGetArgMem(const char*, np);
  m3ApiGetArg(int32_t, nlen);
  m3ApiGetArg(int32_t, pivot_x);
  m3ApiGetArg(int32_t, pivot_y);
  if (nlen > 0 && nlen <= 31) m3ApiCheckMem(np, (size_t)nlen);
  uint32_t hash = 0;
  if (!wd_palette_of(np, nlen, &hash)) m3ApiTrap("hod.draw: palette_of is a resource name, 1-31 printable bytes");
  int32_t ok = 0;
  if (const char* e = wd_draw(runtime, id, frame, x, y, sx, sy, angle, opacity, flags, tint, depth, list, &ok, palette, hash,
                              pivot_x, pivot_y))
    m3ApiTrap(e);
  m3ApiReturn(ok);
}

m3ApiRawFunction(wapi_draw_quads_palette) {
  m3ApiReturnType(int32_t);
  m3ApiGetArg(int32_t, id);
  m3ApiGetArg(int32_t, frame);
  m3ApiGetArgMem(const uint8_t*, vp);
  m3ApiGetArg(int32_t, n);
  m3ApiGetArg(int32_t, flags);
  m3ApiGetArg(double, depth);
  m3ApiGetArg(int32_t, list);
  m3ApiGetArg(int32_t, palette);
  m3ApiGetArgMem(const char*, np);
  m3ApiGetArg(int32_t, nlen);
  if (n >= 4 && n <= (int32_t)kMaxQuadVerts) m3ApiCheckMem(vp, (size_t)n * 20);
  if (nlen > 0 && nlen <= 31) m3ApiCheckMem(np, (size_t)nlen);
  uint32_t hash = 0;
  if (!wd_palette_of(np, nlen, &hash)) m3ApiTrap("hod.draw_quads: palette_of is a resource name, 1-31 printable bytes");
  int32_t ok = 0;
  if (const char* e = wd_draw_quads(runtime, id, frame, vp, n, flags, depth, list, &ok, palette, hash)) m3ApiTrap(e);
  m3ApiReturn(ok);
}

// draw_layer / draw_quads_layer (v0.47): as draw_placed / draw_quads_placed, but the list is a layer: exactly that
// render list, lower than the body's too (0 far, 2 bg, 3 characters, 5 front, 6 front_pers; -1 the body's own), and
// depth as given (NaN: the body's own)
static bool wd_layer_ok(int32_t layer) { return layer == -1 || layer == 0 || layer == 2 || layer == 3 || layer == 5 || layer == 6; }
m3ApiRawFunction(wapi_draw_layer) {
  m3ApiReturnType(int32_t);
  m3ApiGetArg(int32_t, id);
  m3ApiGetArg(int32_t, frame);
  m3ApiGetArg(double, x);
  m3ApiGetArg(double, y);
  m3ApiGetArg(double, sx);
  m3ApiGetArg(double, sy);
  m3ApiGetArg(double, angle);
  m3ApiGetArg(double, opacity);
  m3ApiGetArg(int32_t, flags);
  m3ApiGetArg(int32_t, tint);
  m3ApiGetArg(double, depth);
  m3ApiGetArg(int32_t, layer);
  if (!wd_layer_ok(layer)) m3ApiTrap("hod.draw_layer: layer 0 far, 2 bg, 3 characters, 5 front, 6 front_pers, -1 none");
  int32_t ok = 0;
  if (const char* e = wd_draw(runtime, id, frame, x, y, sx, sy, angle, opacity, flags, tint, depth, layer, &ok, -1, 0, 0, 0, true))
    m3ApiTrap(e);
  m3ApiReturn(ok);
}
m3ApiRawFunction(wapi_draw_quads_layer) {
  m3ApiReturnType(int32_t);
  m3ApiGetArg(int32_t, id);
  m3ApiGetArg(int32_t, frame);
  m3ApiGetArgMem(const uint8_t*, vp);
  m3ApiGetArg(int32_t, n);
  m3ApiGetArg(int32_t, flags);
  m3ApiGetArg(double, depth);
  m3ApiGetArg(int32_t, layer);
  if (!wd_layer_ok(layer)) m3ApiTrap("hod.draw_quads_layer: layer 0 far, 2 bg, 3 characters, 5 front, 6 front_pers, -1 none");
  if (n >= 4 && n <= (int32_t)kMaxQuadVerts) m3ApiCheckMem(vp, (size_t)n * 20);
  int32_t ok = 0;
  if (const char* e = wd_draw_quads(runtime, id, frame, vp, n, flags, depth, layer, &ok, -1, 0, true)) m3ApiTrap(e);
  m3ApiReturn(ok);
}

m3ApiRawFunction(wapi_body_sprite) {
  m3ApiReturnType(int32_t);
  m3ApiGetArg(int32_t, wh);
  uint64_t h = wh ? handle_of_wasm(wh) : 0;
  if (wh && !h) m3ApiReturn(0);   // (stale: nil, as Lua's)
  if (!h || handle_kind(h) != K_PLAYER) m3ApiTrap("hod.body_sprite: the argument must be a player");
  if (!wm_pay(runtime, kGetCost)) m3ApiTrap(wm_pay_trap(runtime));
  m3ApiReturn((int32_t)body_sprite_id(h));
}
