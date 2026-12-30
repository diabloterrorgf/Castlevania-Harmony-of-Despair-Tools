// Offline test of bh_art.h's per-stage sprite load (art_keep) and the registry read for its log line (art_registry):
// fake guest memory, a fake clock, the game calls recorded (OBJECT_HEAP.md section 12, Dana's request 8).
// Build: build_art.cmd; run from tools\hodproxy\tests\harness.
#include <windows.h>
#include <cstdarg>
#include <cstdint>
#include <cstdio>
#include <cstring>
#include <string>
#include <vector>

static std::string g_logtext;
static void logf(const char* fmt, ...) {
  char buf[1024];
  va_list a;
  va_start(a, fmt);
  vsnprintf(buf, sizeof buf, fmt, a);
  va_end(a);
  g_logtext += buf;
  g_logtext += '\n';
}
static uint64_t& reg(void* ctx, int n) { return ((uint64_t*)ctx)[n]; }
static uint64_t g_now;
static uint64_t fake_ticks() { return g_now; }
#define GetTickCount64 fake_ticks
#define HOD_TIE_NOW_US() (g_now * 1000)   // (bh_art.h's tie-break clock, microseconds)

namespace hub {
struct Next {   // (hubcore.h's collision handlers name it; not run here)
  int hook, pos;
  void operator()(void*, uint8_t*) const {}
};
static std::wstring data_path(const char*) { return L""; }
struct Call {
  uint32_t fn;
  uint32_t a0;
};
static std::vector<Call> calls;
static uint32_t g_found_res;   // what the sprite lookup finds (0: nothing)
static bool g_lookup_busy;     // the lookup's answer: 1 while the found resource's files are still loading
static uint8_t* g_base;
static bool call(void*, uint8_t* b, uint32_t fn, const uint64_t* args, int, uint64_t* r3 = nullptr, const double* = nullptr) {
  calls.push_back({fn, (uint32_t)args[0]});
  if (fn == 0x823D2520) {
    *(uint32_t*)(b + args[0] + 12) = _byteswap_ulong(g_found_res);
    if (r3) *r3 = g_found_res && g_lookup_busy ? 1 : 0;
  }
  return true;
}
static uint32_t block(const char*, uint32_t, void*, uint8_t*) { return 0x10010000; }
}  // namespace hub

#include "../../../../tools/hodproxy/hubcore.h"
#include "../../../../tools/hodproxy/gamecore.h"
#include "../../../../tools/hodproxy/behaviour/bh_art.h"

static int g_fail, g_pass;
#define CHECK(c, what)                                \
  do {                                                \
    if (c) g_pass++;                                  \
    else {                                            \
      g_fail++;                                       \
      printf("FAIL: %s (line %d)\n", what, __LINE__); \
    }                                                 \
  } while (0)

static uint8_t* B;
static void commit(uint32_t a, uint32_t n) { VirtualAlloc(B + (a & ~0xFFFu), n + (a & 0xFFF), MEM_COMMIT, PAGE_READWRITE); }
static void put(uint32_t a, uint32_t v) { *(uint32_t*)(B + a) = _byteswap_ulong(v); }
static int count(uint32_t fn) {
  int n = 0;
  for (auto& c : hub::calls) n += c.fn == fn;
  return n;
}
static int lines(const char* what) {
  int n = 0;
  for (size_t p = g_logtext.find(what); p != std::string::npos; p = g_logtext.find(what, p + 1)) n++;
  return n;
}

constexpr uint32_t OWNER = 0x10000000, BODY = 0x10001000, REG = 0x10020000, HEAD = 0x10021000, N1 = 0x10021100,
                   N2 = 0x10021200, N3 = 0x10021300, ENTRY = 0x10022000, SPRITE = 0x10022100, FM = 0x10023000,
                   RECS = 0x10024000, MGR1 = 0x10030000, MGR2 = 0x10031000;

static void node(uint32_t n, uint32_t left, uint32_t right, uint32_t key, uint32_t entry) {
  put(n, left), put(n + 8, right), put(n + 0xC, key), put(n + 0x10, entry), put(n + 0x14, 0);
}
// the registry's map: root N2 (key k2), left N1 (k1), right N3 (k3); the head is the nil node
static void tree(uint32_t k1, uint32_t k2, uint32_t k3) {
  put(HEAD + 4, N2), put(HEAD + 0x14, 0x00010000);   // (head: is-nil, the byte at +0x15)
  node(N1, HEAD, HEAD, k1, 0), node(N2, N1, N3, k2, ENTRY), node(N3, HEAD, HEAD, k3, 0);
  put(REG + 0x78, HEAD);
}

int main() {
  B = (uint8_t*)VirtualAlloc(nullptr, 0x100000000ull, MEM_RESERVE, PAGE_NOACCESS);
  hub::g_base = B;
  for (uint32_t a : {OWNER, BODY, REG, HEAD, ENTRY, FM, RECS, MGR1, MGR2, 0x10010000u}) commit(a, 0x1000);
  commit(0x8291D000, 0x1000);
  put(OWNER + 0x2C, BODY);

  gc::Art a{};
  a.id = "behaviour-art";
  a.rel = "data/opd/skill/rfx/p_rfx00.opd";
  for (auto& n : a.names) n = "p_rfx00";
  InitializeSRWLock(&a.lock);
  a.name_choice = -1;
  a.pkg = -1;   // (a game file: 0 would be package 0, asked of a mount callback this test has none of)
  a.on = true;
  uint32_t key = gc::fnv1("p_rfx00.opd");

  // ---- art_registry: entry, sprite object and its file record's state
  put(gc::kResourceRegistry, REG);
  tree(key - 5, key, key + 5);
  put(ENTRY, SPRITE), put(SPRITE + 4, 3), put(FM, 0x800), put(FM + 8, RECS), put(RECS + 3 * 0x34 + 0x18, 1);
  put(gc::kFileManager, FM);
  gc::ArtRegistry r = gc::art_registry(a, B);
  CHECK(r.entry && r.sprite && r.file_state == 1, "registry: entry, sprite, file state 1");
  tree(key - 5, key - 1, key + 5);   // (the hash elsewhere: not there)
  r = gc::art_registry(a, B);
  CHECK(!r.entry && !r.sprite && r.file_state == -1, "registry: no entry");
  tree(key, key + 5, key + 9);       // (in the left node, whose entry is 0)
  r = gc::art_registry(a, B);
  CHECK(r.entry && !r.sprite && r.file_state == -1, "registry: entry without a sprite object");
  tree(key - 9, key - 5, key);       // (in the right node)
  r = gc::art_registry(a, B);
  CHECK(r.entry, "registry: right node");
  put(HEAD + 4, N1), node(N1, N1, N1, key + 1, 0);   // (a loop: bounded walk)
  r = gc::art_registry(a, B);
  CHECK(!r.entry, "registry: looping tree stops");
  put(gc::kResourceRegistry, 0);
  r = gc::art_registry(a, B);
  CHECK(!r.entry, "registry: none");

  // ---- art_keep over a stage: 4 requests a second apart, the late line at 4 s, then a look every 5 s
  put(gc::kResourceRegistry, REG);
  tree(key - 5, key, key + 5);
  put(gc::kResourceManager, MGR1);
  g_now = 100000;
  gc::art_keep(a, nullptr, B, OWNER, 0.016f);
  CHECK(count(gc::kFnLoadResource) == 1, "request 1 at the stage's first update");
  for (int s = 1; s <= 3; s++) {
    g_now += 500;
    gc::art_keep(a, nullptr, B, OWNER, 0.016f);
    CHECK(count(gc::kFnLoadResource) == s, "no look within a second");
    g_now += 500;
    gc::art_keep(a, nullptr, B, OWNER, 0.016f);
    CHECK(count(gc::kFnLoadResource) == s + 1, "a request each second");
  }
  int looks = count(gc::kFnSpriteLookup);
  g_now += 1000;   // 4 s
  gc::art_keep(a, nullptr, B, OWNER, 0.016f);
  CHECK(count(gc::kFnLoadResource) == 4, "no 5th request");
  CHECK(count(gc::kFnSpriteLookup) > looks, "the 4 s look");
  CHECK(lines("not loaded 4 s into the stage (registry entry: yes, sprite object: yes, file state: 1)") == 1,
        "the late line, with the registry state");
  looks = count(gc::kFnSpriteLookup);
  for (int i = 0; i < 4; i++) {
    g_now += 1000;
    gc::art_keep(a, nullptr, B, OWNER, 0.016f);
  }
  CHECK(count(gc::kFnSpriteLookup) == looks, "no look within 5 s after the late line");
  g_now += 1000;   // 9 s
  gc::art_keep(a, nullptr, B, OWNER, 0.016f);
  CHECK(count(gc::kFnSpriteLookup) > looks, "still looking at 9 s");
  CHECK(count(gc::kFnLoadResource) == 4, "still no 5th request");
  CHECK(lines("not loaded") == 1, "the late line once");
  // (B-api-texture-find-not-ready: the lookup names the resource as soon as it is parsed, but answers 1 while its
  // palette / pages are loading; it is not found until the lookup answers 0)
  hub::g_found_res = 0x10040000, hub::g_lookup_busy = true;
  g_now += 5000;   // 14 s
  gc::art_keep(a, nullptr, B, OWNER, 0.016f);
  CHECK(a.found_for == 0, "named but still loading at 14 s: not found");
  CHECK(gc::art_resource(a, nullptr, B, OWNER) == 0 && a.name_choice < 0, "still loading: no resource, no spelling kept");
  CHECK(lines("art found as") == 0, "still loading: no found line");
  hub::g_lookup_busy = false;
  g_now += 5000;   // 19 s
  gc::art_keep(a, nullptr, B, OWNER, 0.016f);
  CHECK(a.found_for == MGR1, "found at 19 s, once ready");
  CHECK(lines("found 19 s into the stage") == 1, "the found line");
  looks = count(gc::kFnSpriteLookup);
  g_now += 60000;
  gc::art_keep(a, nullptr, B, OWNER, 0.016f);
  CHECK(count(gc::kFnSpriteLookup) == looks, "no more looks once found");

  // ---- the next stage: found on the first look, no lines
  put(gc::kResourceManager, MGR2);
  int reqs = count(gc::kFnLoadResource);
  gc::art_keep(a, nullptr, B, OWNER, 0.016f);
  CHECK(count(gc::kFnLoadResource) == reqs + 1, "request at the next stage");
  CHECK(!a.gave_up && !a.late_logged, "the next stage starts fresh");
  g_now += 1000;
  gc::art_keep(a, nullptr, B, OWNER, 0.016f);
  CHECK(a.found_for == MGR2, "found on the first look");
  CHECK(lines("not loaded") == 1 && lines("found ") == 2, "no late or found line when on time");   // (+"art found as")

  // ---- the caller's stage number (Gabriel Belmont report, 2026-12-06): the same stage played again gets the same
  // manager address back; a new stage number starts the load over anyway
  gc::art_keep(a, nullptr, B, OWNER, 0.016f, 7);
  CHECK(count(gc::kFnLoadResource) == reqs + 2, "a new stage number, same manager: requested again");
  CHECK(a.found_for == 0 && a.requested_for == MGR2, "not found yet in the new stage");
  g_now += 1000;
  gc::art_keep(a, nullptr, B, OWNER, 0.016f, 7);
  CHECK(a.found_for == MGR2 && count(gc::kFnLoadResource) == reqs + 2, "found in it, no further request");
  g_now += 60000;
  gc::art_keep(a, nullptr, B, OWNER, 0.016f, 7);
  CHECK(count(gc::kFnLoadResource) == reqs + 2, "the same stage number: nothing more");
  gc::art_keep(a, nullptr, B, OWNER, 0.016f, 8);
  CHECK(count(gc::kFnLoadResource) == reqs + 3 && a.found_for == 0, "the next stage number: requested again");

  // ---- art_resource_found (B-api-texture-early-draw, 2026-12-13): the draw routes get the resource only once art_keep
  // found it for this manager, though the game's lookup already names it (a draw before that hid the texture)
  looks = count(gc::kFnSpriteLookup);
  CHECK(gc::art_resource_found(a, nullptr, B, OWNER, 8) == 0, "draw resource: none before art_keep's find");
  CHECK(count(gc::kFnSpriteLookup) == looks, "draw resource: no lookup before the find");
  CHECK(gc::art_resource(a, nullptr, B, OWNER) == hub::g_found_res, "(the plain lookup would already answer)");
  g_now += 1000;
  gc::art_keep(a, nullptr, B, OWNER, 0.016f, 8);
  CHECK(a.found_for == MGR2, "found again");
  CHECK(gc::art_resource_found(a, nullptr, B, OWNER, 8) == hub::g_found_res, "draw resource: given once found");
  CHECK(gc::art_resource_found(a, nullptr, B, OWNER, 9) == 0, "draw resource: none for the next stage number before its find (same manager address)");
  put(gc::kResourceManager, MGR1);
  CHECK(gc::art_resource_found(a, nullptr, B, OWNER, 8) == 0, "draw resource: none under another manager");
  put(gc::kResourceManager, 0);
  CHECK(gc::art_resource_found(a, nullptr, B, OWNER, 8) == 0, "draw resource: none without a manager");
  put(gc::kResourceManager, MGR2);

  // ---- the game's file table (825B45E0: 0x800 records; 825B5568 writes record -1 when none is free): a sprite is
  // requested only while 128 records stay free (0.10.0, the sprite total 32 -> 255)
  {
    auto freelist = [](uint32_t n) {   // records 0..n-1 free, linked through +0x2C, -1 ends it
      put(FM + gc::kFileFreeHead, n ? 0 : 0xFFFFFFFFu);
      for (uint32_t i = 0; i < n; i++) put(RECS + i * 0x34 + 0x2C, i + 1 < n ? i + 1 : 0xFFFFFFFFu);
    };
    commit(RECS, 0x800 * 0x34);
    put(FM, 0x800), put(FM + 8, RECS), put(gc::kFileManager, FM);
    freelist(300);
    CHECK(gc::file_records_free(B) == 300, "file table: 300 free counted");
    freelist(0);
    CHECK(gc::file_records_free(B) == 0, "file table: none free");
    put(FM + gc::kFileFreeHead, 5), put(RECS + 5 * 0x34 + 0x2C, 5);
    CHECK(gc::file_records_free(B) == -1, "file table: a looping list is unknown");
    put(FM + gc::kFileFreeHead, 0x900);
    CHECK(gc::file_records_free(B) == -1, "file table: an index past the count is unknown");
    put(gc::kFileManager, 0);
    CHECK(gc::file_records_free(B) == -1, "file table: no table is unknown");
    put(gc::kFileManager, FM);

    gc::Art f{};
    f.id = "behaviour-art";
    f.rel = "data/opd/skill/rfy/p_rfy00.opd";
    for (auto& n : f.names) n = "p_rfy00";
    InitializeSRWLock(&f.lock);
    f.name_choice = -1;
    f.pkg = -1;
    f.on = true;
    hub::g_found_res = 0;
    put(gc::kResourceManager, MGR1);
    freelist(100);
    g_now += 100000;
    int before = count(gc::kFnLoadResource);
#ifdef HOD_FORK_HOST   // (OpenHoD's table grows: ports/filetable.h)
    freelist(0);
    gc::art_keep(f, nullptr, B, OWNER, 0.016f, 50);
    CHECK(count(gc::kFnLoadResource) == before + 1 && lines("not requested") == 0, "no record free: requested, the table grows");
#else
    gc::art_keep(f, nullptr, B, OWNER, 0.016f, 50);
    CHECK(count(gc::kFnLoadResource) == before, "nearly full (100 free): no request");
    CHECK(lines("p_rfy00.opd not requested: the game's file table has 100 records free (128 kept") == 1, "the full line");
    g_now += 1000;
    gc::art_keep(f, nullptr, B, OWNER, 0.016f, 50);
    CHECK(count(gc::kFnLoadResource) == before && lines("not requested") == 1, "still full a second later: one line");
    freelist(200);
    g_now += 1000;
    gc::art_keep(f, nullptr, B, OWNER, 0.016f, 50);
    CHECK(count(gc::kFnLoadResource) == before + 1, "room again (200 free): requested");
    CHECK(gc::g_files_free.load() == 192, "the request counted as 8 records taken");
    CHECK(f.attempts == 1, "the skipped asks were not attempts");
    {   // a burst within one table read: requests stop once the counted records reach the reserve
      freelist(150);
      g_now += 1000;
      CHECK(gc::art_files_free(B) == 192, "1 s after a request: not read again (its col and csr may still come)");
      g_now += 1000;
      gc::Art arts[5] = {};
      int was = count(gc::kFnLoadResource);
      for (auto& x : arts) {
        x.id = "behaviour-art", x.rel = "data/opd/skill/rfz/p_rfz00.opd";
        for (auto& n : x.names) n = "p_rfz00";
        InitializeSRWLock(&x.lock), x.name_choice = -1, x.pkg = -1, x.on = true;
        gc::art_keep(x, nullptr, B, OWNER, 0.016f, 51);
      }
      CHECK(count(gc::kFnLoadResource) == was + 3, "burst: 150 free, 8 each: 3 asked (150, 142, 134), then held");
    }
#endif
  }

  // draw tie-break (T-api-draw-tiebreak): the Nth draw of one (list, depth) in a burst is N float steps above it
  {
    g_now += 100000;
    float d0 = 5.0f;
    float r0 = gc::draw_tiebreak(2, d0), r1 = gc::draw_tiebreak(2, d0), r2 = gc::draw_tiebreak(2, d0);
    CHECK(r0 == d0 && r1 > r0 && r2 > r1, "tie-break: same list and depth: each draw above the one before");
    CHECK(r1 == std::nextafterf(d0, 1e9f) && r2 == std::nextafterf(r1, 1e9f), "tie-break: one float step each");
    CHECK(gc::draw_tiebreak(3, d0) == d0, "tie-break: another list starts again");
    CHECK(gc::draw_tiebreak(2, 6.0f) == 6.0f, "tie-break: another depth starts again");
    float last = r2;
    for (int i = 0; i < 40; i++) {
      float v = gc::draw_tiebreak(2, d0);
      CHECK(v > last, "tie-break: 40 more stay in order");
      last = v;
    }
    CHECK(last < 5.001f, "tie-break: 43 draws stay within 0.001 of the depth");
    g_now += 20;
    CHECK(gc::draw_tiebreak(2, d0) == d0, "tie-break: a gap of 20 ms ends the burst");
    {   // a burst of draws whose clock steps 15 ms between two of them (a coarse timer): 8 ms is not reached, 15 ms is
      g_now += 100;
      float a0 = gc::draw_tiebreak(4, 7.0f), a1 = gc::draw_tiebreak(4, 7.0f);
      CHECK(a1 > a0, "tie-break: two draws 0 ms apart ordered");
    }
    {   // (64 pairs before: a 65th one's draws went without a step)
      g_now += 100;
      int above = 0;
      for (int i = 0; i < 3000; i++) gc::draw_tiebreak(5, (float)i);
      for (int i = 0; i < 3000; i++) above += gc::draw_tiebreak(5, (float)i) > (float)i;
      CHECK(above == 3000, "tie-break: 3,000 depths in one burst, each one's second draw above its first");
      for (int k = 0; k < 100; k++) {
        g_now += 100;
        for (int i = 0; i < 100; i++) gc::draw_tiebreak(5, (float)(1000 * k + i));
      }
      CHECK(gc::g_tie_cap <= 1024, "tie-break: bursts that ended make room");
    }
    CHECK(gc::depth_steps(-1.0f, 3) == std::nextafterf(std::nextafterf(std::nextafterf(-1.0f, 0.f), 0.f), 0.f),
          "steps: negative goes toward zero");
    CHECK(gc::depth_steps(0.0f, 1) > 0.0f && gc::depth_steps(-0.0f, 2) > gc::depth_steps(-0.0f, 1), "steps: from zero");
    CHECK(std::isnan(gc::draw_tiebreak(1, NAN)), "tie-break: NaN passes through");
    CHECK(gc::depth_steps(3.4028235e38f, 5) == 3.4028235e38f, "steps: never into infinity");
  }

  printf("%d passed, %d failed\n", g_pass, g_fail);
  return g_fail ? 1 : 0;
}
