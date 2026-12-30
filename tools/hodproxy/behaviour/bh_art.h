// bh_art.h: the sprite loader and draw the engine's hod.draw path uses (audit A1, 2026-12-01: moved here unchanged
// from glyphs.h, whose art still uses it). A sprite the Mod Loader serves as a game file (redirects.h), or one in a
// HoD package (2026-12-05, the Order of Shadows game check GT-1b: a mod's package sprite was "not there"), loaded with
// the game's own resource preload, found with its sprite lookup and drawn with its sprite draw on a scratch copy of a
// body sprite instance. Base-game functions only.
#pragma once

#include <algorithm>
#include <atomic>
#include <cmath>
#include <cstring>

#include "../gamecore.h"

namespace gc {

constexpr uint32_t kFnSpriteLookup = 0x823D2520, kFnSpriteDraw = 0x823D2648, kFnLoadResource = 0x82486F58;
constexpr uint32_t kResourceManager = 0x8291D920, kResourceRegistry = 0x8291D9C4;
constexpr uint32_t kSpriteBytes = 192, kScrLookup = 0, kScrSprite = 0xC0, kScrPath = 0x180, kScrBytes = 0x280;

struct Art {
  const char* id;          // the feature (logs, its guest block)
  const char* rel;         // the game path, "data/opd/skill/<x>/p_<x>00.opd"
  const char* names[4];    // the resource names the lookup may know it by (Dana's spellings, in her order)
  std::atomic<bool> on;    // decided at boot
  uint32_t frames;         // the file's frame count
  SRWLOCK lock;            // the guest block and the load state below
  int name_choice;         // the spelling that resolved (-1: none yet)
  uint32_t requested_for, found_for, attempts;   // resource manager of the last request, of the find; requests sent
  uint64_t since_ms;       // when the last request was sent or the last late look made (GetTickCount64: one clock,
                           // however many players update)
  uint64_t stage_ms;       // when the first request for this manager was sent
  bool gave_up;            // (4 requests sent for this manager, none found: only looked for, every kArtLateLookMs)
  bool late_logged;        // (the "not loaded" line is written for this manager)
  // A sprite in a HoD package rather than the game's data: the caller's finder (set before art_check) gives the one
  // package that holds the file, and its mount (the game's name for the package's device, "DLC14") is asked for at
  // the first request. The preload then gets "DLC14:data/..." as the game's own resource paths are written
  // ("%s:data/enemy/dictionary/enemy_%03d.dds"; a bare "data/..." reaches only D:, and the "DLCnn:\data\..." form
  // crashed the loader in Dana's Glyphs, refectio.cpp RequestLoad). The resource is keyed by its bare file name
  // either way (ENEMY_DLLS.md section 8), so the lookup is unchanged.
  int (*find_pkg)(const char* rel, std::wstring& host);           // -> package number (host: its file), else -1
  bool (*mount)(void* ctx, uint8_t* b, int pkg, char* out, size_t n);   // the package's mount name; false: none
  int pkg;                 // the package that holds it (-1: a game file)
  char device[0x24];       // its mount name, once known
  bool mount_told;         // (the "not mounted" line is written)
  uint32_t stage_for;      // the caller's stage number the load state above belongs to (0: the caller has none)
  bool full_told;          // (the "file table nearly full" line is written for this manager)
};
constexpr uint64_t kArtLateLookMs = 5000;   // how often art not found after the 4th request is looked for again
constexpr uint32_t kFileManager = 0x8291D9E8;   // the file records (825B5568): count at +0, 0x34-byte records at +8
// The game's file table is fixed: 825B45E0 makes it with 0x800 records (count at +0), and 825B5568 takes a record from
// its free list (head at +0x78, linked through record +0x2C, -1 ends it). With none free it writes record -1, which
// corrupts memory. Every file a stage loads shares the table (each opd, its col and csr pages, textures, sounds), so a
// mod's sprite load is asked for only while kArtFileReserve records stay free for the game's own later loads.
// OpenHoD's table grows, and without memory for more it refuses a file and writes nothing (ports/filetable.h): there
// nothing is kept free. A file's number can be far above the table's count there, too.
constexpr uint32_t kFileFreeHead = 0x78, kFileRecBytes = 0x34, kFileRecNextFree = 0x2C, kArtFileReserve = 128;
// the records one sprite request is counted as until the table is read again (its opd, col and csr pages, which the
// parse takes later: a stage's first update asks for every sprite at once)
constexpr int64_t kArtRequestRecords = 8;
// The free records: a bounded walk of the free list, read without its lock (guest reads never fault; a load racing
// the walk moves the answer by one). -1: unknown (no table, or a list that doesn't end within the table's count)
static int64_t file_records_free(uint8_t* b) {
  uint32_t fm = rd(b, kFileManager);
  if (!fm) return -1;
  uint32_t cap = rd(b, fm), recs = rd(b, fm + 8), i = rd(b, fm + kFileFreeHead);
  if (!recs || !cap || cap > 0x10000) return -1;
  int64_t n = 0;
  for (; i != 0xFFFFFFFFu; i = rd(b, recs + i * kFileRecBytes + kFileRecNextFree))
    if (i >= cap || ++n > cap) return -1;
  return n;
}
// ... read at most once per 50 ms, and not again until kArtQuietMs after the last request (the parse takes a request's
// col and csr records later, so a read soon after a burst would miss them); each request sent since the read counts
// kArtRequestRecords more records taken
constexpr uint64_t kArtQuietMs = 2000;
static std::atomic<uint64_t> g_files_ms{0};    // (0: never read; else the read's time + 1)
static std::atomic<uint64_t> g_files_req{0};   // (the last request's time + 1; 0: none)
static std::atomic<int64_t> g_files_free{-1};
static int64_t art_files_free(uint8_t* b) {
#ifdef HOD_FORK_HOST
  (void)b;
  return -1;   // (not asked: it grows)
#else
  uint64_t now = GetTickCount64(), last = g_files_ms.load(std::memory_order_relaxed),
           req = g_files_req.load(std::memory_order_relaxed);
  bool quiet = !req || now + 1 - req >= kArtQuietMs || g_files_free.load() < 0 || now + 1 - last >= 10000;   // (10 s at most)
  if (!last || (now + 1 - last >= 50 && quiet))
    g_files_free.store(file_records_free(b)), g_files_ms.store(now + 1);
  return g_files_free.load();
#endif
}
// at boot: is the art there, with every frame `last` names? (logs the answer)
static bool art_check(Art& a, uint32_t last, bool layout_ok) {
  InitializeSRWLock(&a.lock);
  a.name_choice = -1;
  a.pkg = -1;
  a.device[0] = 0;
  a.mount_told = false;
  a.stage_for = 0;
  a.full_told = false;
  std::wstring host;
  bool have = false;
#ifdef HOD_FEATURE_REDIRECTS
  have = redirects::game_file(a.rel, host);
#endif
  if (!layout_ok) return logf("%s: art settings refused: nothing is drawn", a.id), false;
  if (!have && a.find_pkg && a.mount) {
    a.pkg = a.find_pkg(a.rel, host);
    have = a.pkg >= 0;
  }
  if (!have) return logf("%s: no art (%s is not there): nothing is drawn", a.id, a.rel), false;
  a.frames = opd_frames(host);
  if (!a.frames) return logf("%s: art %s is not a sprite file: nothing is drawn", a.id, a.rel), false;
  if (last >= a.frames)
    return logf("%s: art %s has %u frames, its layout needs %u: nothing is drawn", a.id, a.rel, (unsigned)a.frames,
                (unsigned)last + 1), false;
  if (a.pkg >= 0) logf("%s: art %s (%u frames, from package %02d)", a.id, a.rel, (unsigned)a.frames, a.pkg);
  else logf("%s: art %s (%u frames)", a.id, a.rel, (unsigned)a.frames);
  a.on = true;
  return true;
}
static uint32_t art_scratch(Art& a, void* ctx, uint8_t* b) { return hub::block(a.id, kScrBytes, ctx, b); }
static uint32_t fnv1(const char* s) {   // (825BFF28: FNV-1 of a resource name, case-sensitive)
  uint32_t h = 0x811C9DC5u;
  for (; *s; s++) h = (h * 0x01000193u) ^ (uint8_t)*s;
  return h;
}
// The sprite lookup 823D2520 (r3: a sprite instance with +0 = 1 and the resource's FNV-1 at +8) returns 1 while the
// sprite is still loading and 0 once it is ready, but it fills +12 with the resource as soon as the parse put it in the
// manager's map, before its own files are loaded (B-api-texture-find-not-ready, read from the recomp 2026-12-13):
// - it first checks the instance's file record (+4: a copy of a body's, settled) and returns 1 unless its state (file
//   manager record +0x18) is 0, 5 or 7;
// - then, with +12 set, 823CCCE0(resource) returns 1 while any of the resource's own files is unsettled: the palette
//   (.col) object at +0x24 (823CEAE0, its file record at +0), every page (.csr) object in +0x28[*(+0x34)] (823CEBD0),
//   and, unless byte +0x20 is set, the file records at +0x5C and +0x64. Once all are settled it fills the resource's
//   +0x60 and +0x68 (the texture and per-frame rect table 823D2648 draws with) and the palette object's +8, and
//   823D2520 returns 0.
// The game's own sprite instances wait for that 0 before they draw. A resource is used only on a 0 return.
// the loaded sprite resource, or 0 (a.lock held)
static uint32_t art_resource(Art& a, void* ctx, uint8_t* b, uint32_t body) {
  uint32_t s = art_scratch(a, ctx, b);
  if (!s || !body) return 0;
  int first = a.name_choice >= 0 ? a.name_choice : 0, last = a.name_choice >= 0 ? a.name_choice + 1 : 4;
  for (int k = first; k < last; k++) {
    uint32_t lookup = s + kScrLookup;
    if (!gcopy(b, lookup, body, kSpriteBytes)) return 0;
    b[lookup] = 1;   // (the scratch block is our own guest memory)
    wr(b, lookup + 8, fnv1(a.names[k]));
    wr(b, lookup + 12, 0);
    wr(b, lookup + 0xA0, 0);
    uint64_t args[1] = {lookup}, busy = 1;
    if (!hub::call(ctx, b, kFnSpriteLookup, args, 1, &busy)) return 0;
    if (uint32_t res = (uint32_t)busy ? 0 : rd(b, lookup + 12)) {   // (only on a 0 return: above)
      if (a.name_choice < 0) logf("%s: art found as \"%s\"", a.id, a.names[k]);
      a.name_choice = k;
      return res;
    }
  }
  return 0;
}
// the resource to draw with, or 0: only once art_keep found it for the current resource manager in this stage (stage:
// the caller's stage number, as art_keep's; a.lock or the caller's art lock held). The game's lookup names a resource
// as soon as it is registered; a draw made before art_keep's find left a mod texture invisible for the rest of the
// stage (game runs 2026-12-13, B-api-texture-early-draw), so every draw route asks here, never art_resource directly.
// The stage check: the same stage played again can get the last run's manager address back (art_keep's note), and a
// draw before this stage's first art_keep would pass on the old find
static uint32_t art_resource_found(Art& a, void* ctx, uint8_t* b, uint32_t body, uint32_t stage) {
  uint32_t manager = rd(b, kResourceManager);
  return manager && a.found_for == manager && a.stage_for == stage ? art_resource(a, ctx, b, body) : 0;
}
// ask the game to load the sprite (its skill-resource preload, by its game path: the base data root, where the
// Mod Loader serves it, or its package's device) for the current resource manager (a.lock held)
static void art_request(Art& a, void* ctx, uint8_t* b) {
  uint32_t manager = rd(b, kResourceManager), s = art_scratch(a, ctx, b);
  if (!manager || !rd(b, kResourceRegistry) || !s) return;
  uint64_t now = GetTickCount64();
  if (a.requested_for != manager)
    a.attempts = 0, a.gave_up = false, a.late_logged = false, a.full_told = false, a.stage_ms = now;
  a.requested_for = manager;
  a.since_ms = now;
  int64_t left = art_files_free(b);
  if (left >= 0 && left < (int64_t)kArtFileReserve) {   // (not an attempt: asked again each second while there's no room)
    if (!a.full_told)
      a.full_told = true, logf("%s: art %s not requested: the game's file table has %d records free (%u kept for the "
                               "stage's own loads)", a.id, a.rel, (int)left, (unsigned)kArtFileReserve);
    return;
  }
  a.attempts++;
  char path[kScrBytes - kScrPath];
  if (a.pkg >= 0 && !a.device[0] && !a.mount(ctx, b, a.pkg, a.device, sizeof a.device)) {
    a.device[0] = 0;
    if (!a.mount_told)
      a.mount_told = true, logf("%s: art %s: package %02d is not mounted: not loaded", a.id, a.rel, a.pkg);
    return;
  }
  int n = a.pkg >= 0 ? snprintf(path, sizeof path, "%s:%s", a.device, a.rel) : snprintf(path, sizeof path, "%s", a.rel);
  if (n <= 0 || (size_t)n >= sizeof path) return;
  memcpy(b + s + kScrPath, path, (size_t)n + 1);
  uint64_t args[2] = {s + kScrPath, 0};
  hub::call(ctx, b, kFnLoadResource, args, 2);
  if (left > 0) g_files_free.fetch_sub(kArtRequestRecords);
  g_files_req.store(GetTickCount64() + 1);
  logf("%s: art requested (attempt %u)%s%s", a.id, (unsigned)a.attempts, a.pkg >= 0 ? " as " : "",
       a.pkg >= 0 ? path : "");
}
// what the game's preload registry holds for the sprite's file (82486F58: a std::map at registry+0x74 keyed by the
// FNV-1 of the path's file name, head node at +0x78; nodes {+0 left, +8 right, +0xC hash, +0x10 entry, +0x15 is-nil},
// entry {+0 sprite object, +4 file id}; the sprite object's file record (823D2280) is the file manager's record +4).
// Read without the registry's lock, for a log line only: guest reads never fault, and the walk is bounded
struct ArtRegistry {
  bool entry, sprite;
  int file_state;   // the file record's state (+0x18: 1 queued; 823D2520 treats 0, 5 and 7 as settled), -1: none
};
static ArtRegistry art_registry(Art& a, uint8_t* b) {
  ArtRegistry r{false, false, -1};
  uint32_t reg = rd(b, kResourceRegistry);
  if (!reg) return r;
  const char* name = strrchr(a.rel, '/');
  uint32_t key = fnv1(name ? name + 1 : a.rel), head = rd(b, reg + 0x78), node = head ? rd(b, head + 4) : 0, low = head;
  for (int i = 0; node && i < 256; i++) {
    if (rd(b, node + 0x14) >> 16 & 0xFF) break;   // (is-nil, the byte at +0x15 of the big-endian word at +0x14)
    if (rd(b, node + 0xC) < key) node = rd(b, node + 8);
    else low = node, node = rd(b, node);
  }
  if (!head || low == head || rd(b, low + 0xC) != key) return r;
  r.entry = true;
  uint32_t entry = rd(b, low + 0x10), sprite = entry ? rd(b, entry) : 0;
  r.sprite = sprite != 0;
  uint32_t fm = rd(b, kFileManager), id = sprite ? rd(b, sprite + 4) : 0xFFFFFFFFu;
#ifdef HOD_FORK_HOST
  const bool there = id != 0xFFFFFFFFu;
#else
  const bool there = fm && id < rd(b, fm);
#endif
  if (fm && there && rd(b, fm + 8)) r.file_state = (int)rd(b, rd(b, fm + 8) + id * 0x34 + 0x18);
  return r;
}
// once per player update while the glyph is equipped or its effect is up: load the sprite with the stage, and look for
// it once a second after a request until it is found (at most 4 requests a stage: a request sent while the stage is
// still loading can be dropped, Dana's KeepLoaded; one that got into the registry makes the next ones no-ops). Not
// found after the 4th: logged once (with what the registry holds), then looked for every kArtLateLookMs for the rest of
// the stage, since a busy stage's loader can still be reading it (OBJECT_HEAP.md section 12). stage (the caller's
// stage number, bumped at every stage start and end; 0: none): a new one starts the load over even when the resource
// manager's address is the last stage's (the Gabriel Belmont report, 2026-12-06: the same stage played twice got the
// first run's manager address back, so the second run sent no request and drew nothing)
// body: the sprite instance the lookup copies (a player's body sprite *(owner +0x2C) in a stage; a menu's own sprite
// instance on the menus, hod.menu_draw)
static void art_keep(Art& a, void* ctx, uint8_t* b, uint32_t body, float /*dt*/, uint32_t stage = 0) {
  if (!a.on.load(std::memory_order_relaxed)) return;
  AcquireSRWLockExclusive(&a.lock);
  if (stage != a.stage_for) a.stage_for = stage, a.requested_for = a.found_for = 0;
  uint32_t manager = rd(b, kResourceManager);
  if (manager && a.found_for != manager) {
    uint64_t now = GetTickCount64();
    if (a.requested_for != manager) {
      art_request(a, ctx, b);
    } else if (now - a.since_ms >= (a.gave_up ? kArtLateLookMs : 1000)) {
      if (art_resource(a, ctx, b, body)) {
        a.found_for = manager;
        if (a.late_logged)
          logf("%s: art %s found %u s into the stage", a.id, a.rel, (unsigned)((now - a.stage_ms) / 1000));
      } else if (a.attempts < 4) {
        art_request(a, ctx, b);
      } else {
        if (!a.late_logged) {
          ArtRegistry r = art_registry(a, b);
          char st[16] = "none";
          if (r.file_state >= 0) snprintf(st, sizeof st, "%d", r.file_state);
          logf("%s: art %s not loaded %u s into the stage (registry entry: %s, sprite object: %s, file state: %s): "
               "still looking every %u s", a.id, a.rel, (unsigned)((now - a.stage_ms) / 1000), r.entry ? "yes" : "no",
               r.sprite ? "yes" : "no", st, (unsigned)(kArtLateLookMs / 1000));
          a.late_logged = true;
        }
        a.gave_up = true;
        a.since_ms = now;
      }
    }
  }
  ReleaseSRWLockExclusive(&a.lock);
}
// one frame on a scratch copy (scr: a kScrBytes guest block) of the sprite instance `body`, its resource swapped for
// res (0: the instance's own, a body sprite's frames: Familiars G1), pivot at the frame origin; depth (NaN: the
// instance's own) is kept at or above the instance's own, list (0xFF: the instance's own) only raises the instance's
// own render list (Familiars G2); list | kListAbsolute (hod.draw's layer, v0.47) sets the list exactly, lower than the
// instance's too, and depth as given (NaN: the instance's own); palette_row (-1: row 0) is the instance's palette row
// byte +0x55 (the compiled Nathan's layer_sprite). The game's draw skips a frame past the resource's count (823D1660).
// Returns the draw's packet (its 4 vertices at +424), or 0
// Draws at one depth in one render list keep their call order (T-api-draw-tiebreak, docs/research/DRAW_TIEBREAK_RE.md):
// the game sorts each list by the float depth at packet +0x19C alone (MSVC introsort: stable only up to 32 entries), so
// the Nth draw of one (list, depth) within a burst is raised by N float steps. A burst ends when the same pair has not
// been drawn for kTieGapUs (a frame is 16 ms apart; one pass's draws follow within a few ms).
static const uint64_t kTieGapUs = 8000;   // (the fine clock: GetTickCount64 steps by ~15.6 ms, which would cut a burst in two)
struct TieSlot {
  uint32_t list, bits, count;   // (count 0: a place nothing took yet)
  uint64_t last;
};
static bool tie_live(const TieSlot& t, uint64_t now) { return t.count && now - t.last < kTieGapUs; }
#ifndef HOD_TIE_NOW_US
static uint64_t tie_now_us() {
  static LARGE_INTEGER f = [] { LARGE_INTEGER q; QueryPerformanceFrequency(&q); return q; }();
  LARGE_INTEGER c;
  QueryPerformanceCounter(&c);
  return (uint64_t)((double)c.QuadPart * 1e6 / (double)f.QuadPart);
}
#define HOD_TIE_NOW_US() tie_now_us()
#endif
// Open addressing with linear probes; doubled when half full, the bursts that ended left out then (so it follows what is drawn)
static TieSlot* g_tie;
static uint32_t g_tie_cap, g_tie_used;
static TieSlot* tie_at(TieSlot* t, uint32_t cap, uint32_t list, uint32_t bits) {   // (its place, or the free one it would take)
  uint32_t i = (uint32_t)((((uint64_t)list << 32 | bits) * 0x9E3779B97F4A7C15ull) >> 32) & (cap - 1);
  while (t[i].count && (t[i].list != list || t[i].bits != bits)) i = (i + 1) & (cap - 1);
  return &t[i];
}
static bool tie_room(uint64_t now) {   // (false: no memory and no place left)
  if ((g_tie_used + 1) * 2 <= g_tie_cap) return true;
  uint32_t live = 0, cap = 128;
  for (uint32_t i = 0; i < g_tie_cap; i++) live += tie_live(g_tie[i], now);
  while (cap < (live + 1) * 4) cap *= 2;
  TieSlot* t = static_cast<TieSlot*>(calloc(cap, sizeof(TieSlot)));
  if (!t) return g_tie_used + 1 < g_tie_cap;
  for (uint32_t i = 0; i < g_tie_cap; i++)
    if (tie_live(g_tie[i], now)) *tie_at(t, cap, g_tie[i].list, g_tie[i].bits) = g_tie[i];
  free(g_tie);
  g_tie = t, g_tie_cap = cap, g_tie_used = live;
  return true;
}
static SRWLOCK g_tie_lock = SRWLOCK_INIT;
// depth raised by k representable steps (positive: toward larger values, through zero)
static float depth_steps(float d, uint32_t k) {
  if (!k || !std::isfinite(d)) return d;
  uint32_t u;
  memcpy(&u, &d, 4);
  if (u >> 31) {                         // negative: fewer magnitude steps, then past zero
    uint32_t mag = u & 0x7FFFFFFFu;
    if (k <= mag) u = 0x80000000u | (mag - k);
    else u = k - mag;                    // (just above +0)
  } else {
    u += k;
    if (u >= 0x7F800000u) u = 0x7F7FFFFFu;   // (never into infinity)
  }
  float r;
  memcpy(&r, &u, 4);
  return r;
}
// the depth of the next draw at (list, d): d itself for the first of a burst, then one more step each
static float draw_tiebreak(uint32_t list, float d) {
  if (!std::isfinite(d)) return d;
  uint32_t bits;
  memcpy(&bits, &d, 4);
  AcquireSRWLockExclusive(&g_tie_lock);
  uint64_t now = HOD_TIE_NOW_US();   // (read under the lock: another thread's later reading never comes before an earlier slot time)
  uint32_t k = 0;
  if (tie_room(now)) {   // (else this draw goes without a step)
    TieSlot* s = tie_at(g_tie, g_tie_cap, list, bits);
    if (tie_live(*s, now)) {
      k = s->count++;
      s->last = now;
    } else {
      g_tie_used += !s->count;
      *s = {list, bits, 1, now};
    }
  }
  ReleaseSRWLockExclusive(&g_tie_lock);
  return depth_steps(d, k);
}
static const uint32_t kListAbsolute = 0x100;
static uint32_t copy_draw(void* ctx, uint8_t* b, uint32_t scr, uint32_t body, uint32_t res, uint32_t frame, float x,
                          float y, float sx, float sy, float opacity, bool additive, float rotation = 0, bool flip = false,
                          uint32_t rgb = 0xFFFFFF, int16_t pivot_x = 0, int16_t pivot_y = 0, float depth = NAN,
                          uint32_t list = 0xFF, int palette_row = -1) {
  if (!scr || !std::isfinite(x) || !std::isfinite(y) || !std::isfinite(sx) || !std::isfinite(sy) || !std::isfinite(rotation))
    return 0;
  double rx = std::round((double)x), ry = std::round((double)y);
  if (rx < INT32_MIN || rx > INT32_MAX || ry < INT32_MIN || ry > INT32_MAX) return 0;
  uint32_t spr = scr + kScrSprite;
  if (!gcopy(b, spr, body, kSpriteBytes)) return 0;
  if (res) wr(b, spr + 12, res);
  if (!rd(b, spr + 12)) return 0;
  b[spr + 0x54] = b[spr + 0x55] = 0;
  if (palette_row > 0 && palette_row <= 255) b[spr + 0x55] = (uint8_t)palette_row;
  wr(b, spr + 0xA0, 0);
  b[spr + 0xA4] = 1;
  b[spr + 0x1C] = flip ? 1 : 0;
  hubcore::wr16(b, spr + 116, (uint16_t)pivot_x);   // (pivot shifts, subtracted by the renderer: 0 = the frame origin;
  hubcore::wr16(b, spr + 118, (uint16_t)pivot_y);   //  the behaviour engine's pivot_x / pivot_y, shieldrod.h's art)
  wrf(b, spr + 0x28, sx);
  wrf(b, spr + 0x2C, sy);
  wrf(b, spr + 80, 1);
  b[spr + 140] = additive ? 1 : 0;
  wrf(b, spr + 48, 0);
  wrf(b, spr + 52, 0);
  wrf(b, spr + 56, rotation);
  if (list != 0xFF && (list & kListAbsolute)) {   // (layer, v0.47: exactly that list and depth; [guess] a list 0 / 2
    //  draw made inside the characters pass's build lands on that list: the game check decides)
    if (std::isfinite(depth)) wrf(b, spr + 0x60, depth);
    wr(b, spr + 0x78, list & 0xFF);
  } else {
    if (std::isfinite(depth) && depth > rdf(b, spr + 0x60)) wrf(b, spr + 0x60, depth);   // (the draw's depth, f32)
    if (list != 0xFF && rd(b, spr + 0x78) < list) wr(b, spr + 0x78, list);   // (its render list, familiars.h's rule)
  }
  wrf(b, spr + 0x60, draw_tiebreak(rd(b, spr + 0x78), rdf(b, spr + 0x60)));   // (the game's sort ties at equal depth)
  // (823D2648 copies r8 to each vertex, RRGGBBAA: the blend shader takes its opacity from the low byte; r7 2 = mirrored)
  uint32_t alpha = (uint32_t)std::lround(255 * std::clamp(opacity, 0.0f, 1.0f));
  uint64_t args[7] = {spr, frame, (uint32_t)(int32_t)rx, (uint32_t)(int32_t)ry, flip ? 2u : 0u, (rgb & 0xFFFFFF) << 8 | alpha, 0},
           r3 = 0;
  return hub::call(ctx, b, kFnSpriteDraw, args, 7, &r3) ? (uint32_t)r3 : 0;
}
// one frame of the art at a world position (a.lock held): the body's sprite instance copied, its resource swapped,
// pivot at the frame origin; returns the draw's packet (its 4 vertices at +424), or 0
static uint32_t art_draw(Art& a, void* ctx, uint8_t* b, uint32_t body, uint32_t res, uint32_t frame, float x, float y,
                         float sx, float sy, float opacity, bool additive, float rotation = 0, bool flip = false,
                         uint32_t rgb = 0xFFFFFF, int16_t pivot_x = 0, int16_t pivot_y = 0, float depth = NAN,
                         uint32_t list = 0xFF, int palette_row = -1) {
  if (frame >= a.frames || !res) return 0;
  return copy_draw(ctx, b, art_scratch(a, ctx, b), body, res, frame, x, y, sx, sy, opacity, additive, rotation, flip, rgb,
                   pivot_x, pivot_y, depth, list, palette_row);
}

}  // namespace gc
