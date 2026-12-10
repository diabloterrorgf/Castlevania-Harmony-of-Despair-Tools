// test_lastrects.cpp: Menace copies' online player rects (lastrects.h), and the proxy's use of it (checked by source:
// hodproxy.cpp publishes in last_vt6c and implies the feature; features.h hooks 822ABC00). Run from
// tools\hodproxy\tests\harness (it reads ..\..\hodproxy.cpp and ..\..\features.h).
#include <cstdio>
#include <cstring>
#include <fstream>
#include <sstream>
#include <string>

#include "../../lastrects.h"

static int g_fail, g_n;
#define CHECK(c)                                                    \
  do {                                                              \
    g_n++;                                                          \
    if (!(c)) {                                                     \
      g_fail++;                                                     \
      std::printf("FAIL line %d: %s\n", __LINE__, #c);              \
    }                                                               \
  } while (0)

// A guest context as the proxy sees it: r3 [0], r15 [15], lr +0x100, f0.. at +0x150
struct Ctx {
  uint64_t q[80];
};
static uint8_t g_mem[64];
static float bef(const uint8_t* p) {
  uint32_t u = (uint32_t)p[0] << 24 | (uint32_t)p[1] << 16 | (uint32_t)p[2] << 8 | p[3];
  float f;
  std::memcpy(&f, &u, 4);
  return f;
}
static void put_be(uint8_t* p, float f) {
  uint32_t u;
  std::memcpy(&u, &f, 4);
  p[0] = u >> 24, p[1] = u >> 16, p[2] = u >> 8, p[3] = (uint8_t)u;
}
// The game's 822ABC00 (a model): point at r3, rect in f1-f4, inclusive; it changes f0 (and never f1-f4)
static double g_seen[4];
static int g_calls;
static void game_test(void* c, uint8_t* b) {
  Ctx* x = (Ctx*)c;
  double* f = lastr::ctx_f1(c);
  for (int j = 0; j < 4; j++) g_seen[j] = f[j];
  const float px = bef(b + (uint32_t)x->q[0]), py = bef(b + (uint32_t)x->q[0] + 4);
  f[-1] = py;   // (f0)
  x->q[0] = px >= f[0] && px <= f[2] && py >= f[1] && py <= f[3];
  g_calls++;
}
struct Next {
  void operator()(void* c, uint8_t* b) const { game_test(c, b); }
};
static Ctx make(uint32_t lr, uint32_t obj, const float r[4], float px, float py) {
  Ctx c{};
  c.q[0] = 16;
  c.q[15] = obj;
  *(uint64_t*)((uint8_t*)&c + 0x100) = lr;
  double* f = lastr::ctx_f1(&c);
  for (int j = 0; j < 4; j++) f[j] = r[j];
  put_be(g_mem + 16, px);
  put_be(g_mem + 20, py);
  return c;
}
static uint64_t run(Ctx& c) {
  lastr::hook(Next{}, &c, g_mem);
  return c.q[0];
}

static std::string slurp(const char* p) {
  std::ifstream f(p, std::ios::binary);
  std::stringstream s;
  s << f.rdbuf();
  return s.str();
}

int main() {
  using namespace lastr;
  // the stock rects and call sites, as read in sub_822AB0C0 (and the floats in default_image.bin)
  CHECK(site(0x822AB388) == 0 && site(0x822AB420) == 1 && site(0x822AB4E4) == 2 && site(0x822AB4F8) == 3);
  CHECK(site(0x8229EBA8) == -1 && site(0x8226B0B0) == -1 && site(0) == -1);
  CHECK(kStock[1][0] == 550 && kStock[1][1] == 1250 && kStock[1][2] == 900 && kStock[1][3] == 1800);

  // a copy shifted by (+1040, -576): x from the left edge, y from the bottom
  const float dx = 1040, dy = -576;
  auto map = [&](float v, char axis) { return axis == 'x' ? v + dx : v + dy; };
  const uint32_t obj = 0x40123450, other = 0x40999990;
  float ledge_stock[4];
  for (int j = 0; j < 4; j++) ledge_stock[j] = kStock[1][j];

  // nothing published: every call runs as it is
  {
    Ctx c = make(0x822AB420, obj, ledge_stock, 700, 1500);
    CHECK(run(c) == 1 && g_seen[0] == 550 && g_seen[3] == 1800);
  }
  const int slot = publish(obj, map);
  CHECK(slot >= 0);
  // the copy's ledge: a player on the copy's ledge (700 + dx, 1500 + dy) is inside; the stock one is not
  {
    Ctx c = make(0x822AB420, obj, ledge_stock, 700 + dx, 1500 + dy);
    CHECK(run(c) == 1);
    CHECK(g_seen[0] == 550 + dx && g_seen[1] == 1250 + dy && g_seen[2] == 900 + dx && g_seen[3] == 1800 + dy);
    double* f = lastr::ctx_f1(&c);   // (f1-f4 back as the caller loaded them: the pick reuses f2 and f4)
    CHECK(f[0] == 550 && f[1] == 1250 && f[2] == 900 && f[3] == 1800);
    Ctx d = make(0x822AB420, obj, ledge_stock, 700, 1500);
    CHECK(run(d) == 0);
  }
  // the floor and both rooms above, with mixed incoming values (570 / 1800 / 2930 come in mapped already)
  {
    const float in[4] = {570 + dx, 1800 + dy, 2930 + dx, 2000};
    Ctx c = make(0x822AB388, obj, in, 1500 + dx, 1990 + dy);
    CHECK(run(c) == 1 && g_seen[3] == 2000 + dy);
    const float up[4] = {2189, 270, 2625, 450};
    Ctx u = make(0x822AB4E4, obj, up, 2300 + dx, 300 + dy);
    CHECK(run(u) == 1 && g_seen[0] == 2189 + dx && g_seen[3] == 450 + dy);
    const float ul[4] = {1460, 270, 1615, 450};
    Ctx v = make(0x822AB4F8, obj, ul, 1500 + dx, 300 + dy);
    CHECK(run(v) == 1 && g_seen[0] == 1460 + dx && g_seen[2] == 1615 + dx);
  }
  // another object, or another call site (Brauner's, Menace's vt+0x1C): as it is
  {
    Ctx c = make(0x822AB420, other, ledge_stock, 700 + dx, 1500 + dy);
    CHECK(run(c) == 0 && g_seen[0] == 550);
    Ctx d = make(0x8226B4F0, obj, ledge_stock, 700 + dx, 1500 + dy);
    CHECK(run(d) == 0 && g_seen[0] == 550);
  }
  // cleared: as it is again; slots are reused; a full table publishes nothing (counted)
  clear(slot);
  {
    Ctx c = make(0x822AB420, obj, ledge_stock, 700 + dx, 1500 + dy);
    CHECK(run(c) == 0);
  }
  int s[kSlots];
  for (int i = 0; i < kSlots; i++) s[i] = publish(0x40000000 + 0x10 * (uint32_t)i, map);
  bool all = true;
  for (int i = 0; i < kSlots; i++) all = all && s[i] >= 0;
  CHECK(all);
  const uint32_t full0 = g_full.load();
  CHECK(publish(0x41000000, map) == -1 && g_full.load() == full0 + 1);
  CHECK(publish(0, map) == -1);
  for (int i = 0; i < kSlots; i++) clear(s[i]);
  clear(-1);
  clear(kSlots);
  CHECK(publish(obj, map) >= 0);
  for (int i = 0; i < kSlots; i++) clear(i);

  // the proxy's use (source): last_vt6c publishes and clears around the call; the hook row and the implied feature
  const std::string cpp = slurp("..\\..\\hodproxy.cpp"), feat = slurp("..\\..\\features.h");
  CHECK(!cpp.empty() && !feat.empty());
  const size_t v6 = cpp.find("static void last_vt6c(");
  const size_t v6e = cpp.find("\n}\n", v6);
  const std::string body = v6 != std::string::npos && v6e != std::string::npos ? cpp.substr(v6, v6e - v6) : "";
  const size_t pub = body.find("lastr::publish("), call = body.find("g_lv6c.o(ctx, base);"), clr = body.find("lastr::clear(");
  CHECK(pub != std::string::npos && call != std::string::npos && clr != std::string::npos && pub < call && call < clr);
  CHECK(body.find("const int slot = s.mapped && session ? lastr::publish(obj, [&](float v, char a) { return s.map(v, a, "
                  "a == 'x' ? 'L' : 'B'); }) : -1;") != std::string::npos);
  CHECK(body.find("const bool session = gok(base, kSessionObj, 4) && ld32(base, kSessionObj);") != std::string::npos);
  CHECK(cpp.find("\n#include \"lastrects.h\"") != std::string::npos);
  // (the implied id is added in hub_implied's own body, not only named in a comment)
  const size_t hi = cpp.find("static const char* hub_implied() {");
  const size_t hie = hi == std::string::npos ? hi : cpp.find("\n}\n", hi);
  const std::string himp = hie != std::string::npos ? cpp.substr(hi, hie - hi) : "";
  CHECK(himp.find("\n  if (GetFileAttributesW((std::wstring(g_dir) + L\"hodmods\\\\baseclones.txt\").c_str()) != "
                  "INVALID_FILE_ATTRIBUTES)\n    add += \",menace-rects\";") != std::string::npos);
  CHECK(himp.find("\n  if (add.empty()) return base;\n  s = base ? std::string(base) + add : add.substr(1);\n  return "
                  "s.c_str();") != std::string::npos);
  // (the row hooks 822ABC00 with menace_rects under that id, and menace_rects runs lastr::hook)
  CHECK(feat.find("\n    {\"menace-rects\", 0x822ABC00, 0x7C0, 0x4FB8026099D185BAull, 50, &menace_rects,") !=
        std::string::npos);
  CHECK(feat.find("\nstatic void menace_rects(const hub::Next& next, void* c, uint8_t* b) { lastr::hook(next, c, b); }") !=
        std::string::npos);

  std::printf("%s: %d of %d checks passed\n", g_fail ? "FAIL" : "PASS", g_n - g_fail, g_n);
  return g_fail ? 1 : 0;
}
