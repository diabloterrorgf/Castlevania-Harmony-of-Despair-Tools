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
};
constexpr uint64_t kArtLateLookMs = 5000;   // how often art not found after the 4th request is looked for again
constexpr uint32_t kFileManager = 0x8291D9E8;   // the file records (825B5568): count at +0, 0x34-byte records at +8
// at boot: is the art there, with every frame `last` names? (logs the answer)
static bool art_check(Art& a, uint32_t last, bool layout_ok) {
  InitializeSRWLock(&a.lock);
  a.name_choice = -1;
  a.pkg = -1;
  a.device[0] = 0;
  a.mount_told = false;
  a.stage_for = 0;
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
    uint64_t args[1] = {lookup};
    if (!hub::call(ctx, b, kFnSpriteLookup, args, 1)) return 0;
    if (uint32_t res = rd(b, lookup + 12)) {
      if (a.name_choice < 0) logf("%s: art found as \"%s\"", a.id, a.names[k]);
      a.name_choice = k;
      return res;
    }
  }
  return 0;
}
// ask the game to load the sprite (its skill-resource preload, by its game path: the base data root, where the
// Mod Loader serves it, or its package's device) for the current resource manager (a.lock held)
static void art_request(Art& a, void* ctx, uint8_t* b) {
  uint32_t manager = rd(b, kResourceManager), s = art_scratch(a, ctx, b);
  if (!manager || !rd(b, kResourceRegistry) || !s) return;
  uint64_t now = GetTickCount64();
  if (a.requested_for != manager) a.attempts = 0, a.gave_up = false, a.late_logged = false, a.stage_ms = now;
  a.requested_for = manager;
  a.since_ms = now;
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
  if (fm && id < rd(b, fm) && rd(b, fm + 8)) r.file_state = (int)rd(b, rd(b, fm + 8) + id * 0x34 + 0x18);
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
static const int kTieSlots = 64;
struct TieSlot {
  uint32_t list, bits, count;
  uint64_t last;
};
#ifndef HOD_TIE_NOW_US
static uint64_t tie_now_us() {
  static LARGE_INTEGER f = [] { LARGE_INTEGER q; QueryPerformanceFrequency(&q); return q; }();
  LARGE_INTEGER c;
  QueryPerformanceCounter(&c);
  return (uint64_t)((double)c.QuadPart * 1e6 / (double)f.QuadPart);
}
#define HOD_TIE_NOW_US() tie_now_us()
#endif
static TieSlot g_tie[kTieSlots];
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
  TieSlot* s = nullptr;
  TieSlot* free_slot = nullptr;
  for (TieSlot& t : g_tie) {
    if (t.count && now - t.last >= kTieGapUs) t.count = 0;
    if (t.count && t.list == list && t.bits == bits) s = &t;
    else if (!t.count && !free_slot) free_slot = &t;
  }
  uint32_t k = 0;
  if (s) {
    k = s->count++;
    s->last = now;
  } else if (free_slot) {
    *free_slot = {list, bits, 1, now};
  }   // (all slots busy: this draw goes without a step)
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
