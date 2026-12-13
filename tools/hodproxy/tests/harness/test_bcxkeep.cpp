// Offline test of which base-game copies keep their baseclones.txt settings (tools/hodproxy/bcxkeep.h;
// B-em-copy-sound-only-dropped: a copy whose only setting was its own sounds was dropped, so it got the stock factory
// and its bank was never loaded), plus a source check of hodproxy.cpp and bcx.h (its bcx code, plan 9g): the path a
// kept sound-only copy takes
//   - bcx_read_settings drops copies through bcxkeep::kept only;
//   - bcx_read_sound takes the line whatever the copy's mode (no AI needed);
//   - bcx_want gives our factory to any copy with settings (no mode or sprites test);
//   - bcx_think_in loads its bank (bcx_snd_think) before the "no AI" branch, which runs the class's own think.
// Build: build_bcxkeep.cmd; run from tools\hodproxy\tests\harness (the source check reads ..\..\hodproxy.cpp and
// ..\..\bcx.h).
#include <cstdio>
#include <fstream>
#include <regex>
#include <sstream>
#include <string>

#include "../../bcxkeep.h"

static int g_fail = 0, g_pass = 0;
#define CHECK(c)                                                       \
  do {                                                                 \
    if (c) {                                                           \
      g_pass++;                                                        \
    } else {                                                           \
      g_fail++;                                                        \
      printf("FAIL %s:%d: %s\n", __FILE__, __LINE__, #c);              \
    }                                                                  \
  } while (0)

struct Cfg {   // (the fields of hodproxy.cpp's BcxCfg that bcxkeep::kept reads, as their defaults)
  int mode = 0;
  bool sprites = false;
  float gravity = 1.0f;
  int boss = -1;
  bool fall_done = false;
  int snd_n = 0;
};

static void t_kept() {
  Cfg none;
  CHECK(!bcxkeep::kept(none, false));   // (nothing of its own: data only)
  Cfg snd;
  snd.snd_n = 1;
  CHECK(bcxkeep::kept(snd, false));     // (B-em-copy-sound-only-dropped: its sounds alone keep it)
  snd.snd_n = 16;
  CHECK(bcxkeep::kept(snd, false));
  Cfg c;
  c.mode = 1;
  CHECK(bcxkeep::kept(c, false));
  c = Cfg();
  c.mode = 2;
  CHECK(bcxkeep::kept(c, false));
  c = Cfg();
  c.sprites = true;
  CHECK(bcxkeep::kept(c, false));
  c = Cfg();
  c.gravity = 0.5f;
  CHECK(bcxkeep::kept(c, false));
  c = Cfg();
  c.boss = 0;
  CHECK(bcxkeep::kept(c, false));
  c = Cfg();
  c.boss = 1;
  CHECK(bcxkeep::kept(c, false));
  c = Cfg();
  c.fall_done = true;
  CHECK(bcxkeep::kept(c, false));
  CHECK(bcxkeep::kept(none, true));     // (a Dracula copy, always)
}

// the text of `name`'s definition in src: from "static <ret> name(" to the first "\n}\n" after it
static std::string fn_body(const std::string& src, const std::string& head) {
  size_t a = src.find(head);
  if (a == std::string::npos) return "";
  size_t b = src.find("\n}\n", a);
  return b == std::string::npos ? "" : src.substr(a, b - a + 3);
}

static void t_source() {
  std::ifstream f("..\\..\\hodproxy.cpp", std::ios::binary);
  CHECK(f.good());
  if (!f.good()) return;
  std::stringstream ss;
  ss << f.rdbuf();
  std::ifstream fb("..\\..\\bcx.h", std::ios::binary);   // (bcx_read_settings, bcx_read_sound, bcx_think_in)
  ss << fb.rdbuf();
  const std::string src = ss.str();
  CHECK(src.find("#include \"bcxkeep.h\"") != std::string::npos);

  // bcx_read_settings: its drop loop asks bcxkeep::kept, and nothing else erases a copy
  const std::string rs = fn_body(src, "static void bcx_read_settings(uint8_t* base) {");
  CHECK(!rs.empty());
  CHECK(rs.find("bcxkeep::kept(cf, ") != std::string::npos);
  size_t erases = 0;
  for (size_t p = rs.find("cfg.erase("); p != std::string::npos; p = rs.find("cfg.erase(", p + 1)) erases++;
  CHECK(erases == 1);

  // bcx_read_sound: no test of the copy's mode or sprites (a sound line needs no AI)
  const std::string rd = fn_body(src, "static void bcx_read_sound(const std::string& line, int lineno) {");
  CHECK(!rd.empty());
  CHECK(rd.find(".mode") == std::string::npos && rd.find(".sprites") == std::string::npos);
  CHECK(rd.find("g_bcx.cfg[i].snd_n = n;") != std::string::npos);

  // bcx_want: our factory for any copy with settings (cfg >= 0), whatever they are
  const std::string bw = fn_body(src, "static uint32_t bcx_want(int c, int cfg) {");
  CHECK(!bw.empty());
  CHECK(bw.find("(cfg < 0 && !room_table_of(c))") != std::string::npos);
  CHECK(bw.find("mode") == std::string::npos && bw.find("sprites") == std::string::npos);

  // bcx_think_in: the bank load (its only gate: settings with sounds, the game's sound code checked) comes before the
  // "no AI" branch, and that branch runs the class's own think
  const std::string th = fn_body(src, "static void bcx_think_in(int c, void* ctx, uint8_t* base, uint32_t obj) {");
  CHECK(!th.empty());
  const size_t snd = th.find("if (cf && cf->snd_n && g_bcx.snd_ok) bcx_snd_think(");
  const size_t noai = th.find("if (!cf || !cf->mode) {");
  CHECK(snd != std::string::npos && noai != std::string::npos && snd < noai);
  CHECK(snd == std::string::npos || th.rfind("return", snd) == std::string::npos);   // (nothing returns before it)
  CHECK(noai == std::string::npos || th.find("g_bcx.o_think[c](ctx, base);", noai) != std::string::npos);
}

int main() {
  t_kept();
  t_source();
  printf("bcxkeep: %d passed, %d failed\n", g_pass, g_fail);
  return g_fail ? 1 : 0;
}
