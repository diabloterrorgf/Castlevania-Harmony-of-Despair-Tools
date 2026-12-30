// OpenHoD: a script enemy moves as today's enemies made from scratch do. enemy_host_trace.txt (HoD Tools
// hodlib/scratch/hosttrace.py) holds what such an enemy's compiled module got and did, frame by frame, in rooms with walls,
// ledges and slopes. The same frames are given to OpenHoD's own body (scriptenemy/body.cpp), the same AI bytecode drives the
// script side's host (behaviour/bh_enemybrain.h BodyHost), the map answers with the game's own code
// (gen/scriptenemy_map.inc), and everything the enemy sets has to be the same, bit for bit.
// Then 64 and 200 of them at once: what a frame costs.
#include "gen_harness.h"

#include <algorithm>
#include <bit>
#include <chrono>
#include <fstream>
#include <sstream>

#include "enemybrain_env.h"

#include "../ids/registry.h"
#include "../scriptenemy/body.h"
#include "../scriptenemy/kinds.h"

using gen_harness::GuestMem;
using gen_harness::NewContext;
namespace se = hod::scriptenemy;

namespace {
constexpr u32 kHeap = 0x40000000, kStage = 0x44000000, kStack = 0x70000000, kText = 0x42000000, kStandin = 0x43000000;
constexpr u32 kStagePtr = 0x8291D918;
struct World {
  GuestMem m;
  u32 next = kHeap;
  std::vector<PPCContext> saved;
  World() {
    m.Map(kHeap, 0x800000), m.Map(kStage, 0x100000), m.Map(kStack, 0x20000), m.Map(kText, 0x1000), m.Map(kStandin, 0x1000);
    m.Map(0x82900000, 0x40000), m.Map(0x828F5000, 0x1000);
  }
};
World* g_w = nullptr;
PPCRegister& GR(PPCContext& c, int n) { return n == 3 ? c.r3 : (n < 3 ? (&c.r0)[n] : (&c.r4)[n - 4]); }
}  // namespace

#define SAVE(n)                                                       \
  extern "C" REX_FUNC(__savegprlr_##n) { g_w->saved.push_back(ctx); } \
  extern "C" REX_FUNC(__restgprlr_##n) {                              \
    PPCContext s = g_w->saved.back();                                 \
    g_w->saved.pop_back();                                            \
    for (int i = n; i <= 31; ++i) GR(ctx, i) = GR(s, i);              \
    ctx.lr = s.r12.u64;                                               \
  }
SAVE(14) SAVE(23) SAVE(25) SAVE(29)
extern "C" REX_FUNC(sub_82441500) {
  const u32 at = g_w->next;
  g_w->next += (ctx.r3.u32 + 31) & ~15u;
  ctx.r3.u64 = at;
}
extern "C" REX_FUNC(sub_8245BE70) {}
extern "C" REX_FUNC(sub_823C3F30) { ctx.r3.u64 = 0; }   // (things that stand in the way: none here)
#define NEVER(f)                                                         \
  extern "C" REX_FUNC(f) {                                               \
    std::printf("FAIL: " #f " is called, which no case here asks for\n"); \
    std::abort();                                                        \
  }
NEVER(sub_823C44D0) NEVER(sub_823C4708)
NEVER(sub_823C2340) NEVER(sub_825C0818) NEVER(sub_82250AD8) NEVER(sub_82239218)
NEVER(sub_825912B8) NEVER(sub_8259B9C0) NEVER(sub_82486F58) NEVER(sub_8222DD18) NEVER(sub_8223F8C8) NEVER(sub_822328E8) NEVER(sub_82543130)
extern "C" REX_FUNC(HodWallProbeL_Enemy);
extern "C" REX_FUNC(HodWallProbeR_Enemy);
extern "C" REX_FUNC(HodFloorProbe_Enemy);
extern "C" REX_FUNC(HodCellRead_Enemy);
extern "C" REX_FUNC(sub_823C3D40) { ctx.r3.u64 = 0; }   // (things in the line's way: none here)
#include "gen/scriptenemy_map.inc"
namespace {
std::vector<std::string> g_shots;   // the requests of this frame's shots, as the trace has them
}
extern "C" REX_FUNC(sub_825FC4B0) { ctx.r3.u64 = kText + 0x200; }
extern "C" REX_FUNC(sub_8248DB90) {
  std::string t;
  for (u32 i = 0; i < 15; ++i) {
    char w[16];
    const u32 v = REX_LOAD_U32(ctx.r5.u32 + 4 * i);
    std::snprintf(w, sizeof w, "%s%08X", i ? " " : "", i == 4 || i == 5 || v == 0x80000000 ? 0 : v);   // (-0 is 0)
    t += w;
  }
  g_shots.push_back(t);
  EXPECT(ctx.r4.u32 == 0x00010007, "its enemy is the owner");
}
// (the redirects of the game's build lead to the game's own probes where a stage has no shapes of its own: collision.cpp)
extern "C" REX_FUNC(HodWallProbeL_Enemy) { gen_sub_823C2468(ctx, base); }
extern "C" REX_FUNC(HodWallProbeR_Enemy) { gen_sub_823C2720(ctx, base); }
extern "C" REX_FUNC(HodFloorProbe_Enemy) { gen_sub_823C2D80(ctx, base); }
extern "C" REX_FUNC(HodCellRead_Enemy) { gen_sub_823C31D8(ctx, base); }
extern "C" REX_FUNC(sub_8225B080) { gen_sub_8225B080(ctx, base); }
extern "C" REX_FUNC(sub_8225B0C8) { gen_sub_8225B0C8(ctx, base); }
extern "C" REX_FUNC(sub_8225B150) { gen_sub_8225B150(ctx, base); }
extern "C" REX_FUNC(sub_823C2178) { gen_sub_823C2178(ctx, base); }
extern "C" REX_FUNC(sub_822438F0) {}   // (no shot here comes after a player)
extern "C" REX_FUNC(sub_8224E890) { gen_sub_8224E890(ctx, base); }
extern "C" REX_FUNC(sub_82454930) { gen_sub_82454930(ctx, base); }
extern "C" REX_FUNC(sub_823C37D0) { gen_sub_823C37D0(ctx, base); }
extern "C" REX_FUNC(sub_823C3150) { gen_sub_823C3150(ctx, base); }
extern "C" REX_FUNC(sub_823C31D8) { gen_sub_823C31D8(ctx, base); }
extern "C" REX_FUNC(sub_824F19D0) { gen_sub_824F19D0(ctx, base); }

namespace {

struct Case {
  std::string name;
  std::vector<uint8_t> ai;
  se::Box box;
  int w = 0, h = 0;
  std::vector<uint8_t> cells;
  std::vector<std::vector<std::string>> frames;   // 9 values before the think, 10 after
  std::string data;
  std::map<size_t, std::vector<std::string>> shots;   // by frame
  std::map<size_t, std::string> attack_part;
};

std::vector<Case> Read(const char* path) {
  std::vector<Case> out;
  std::ifstream f(path);
  std::string line;
  int rows = 0;
  while (std::getline(f, line)) {
    if (!line.empty() && line.back() == '\r') line.pop_back();
    std::istringstream s(line);
    std::string word;
    if (rows) {
      Case& c = out.back();
      --rows;
      if (line == "=") {
        c.cells.insert(c.cells.end(), c.cells.end() - c.w, c.cells.end());
        continue;
      }
      while (s >> word) c.cells.insert(c.cells.end(), std::stoul(word.substr(3)), static_cast<uint8_t>(std::stoul(word.substr(0, 2), nullptr, 16)));
      continue;
    }
    s >> word;
    if (word == "case") {
      out.emplace_back().name = line.substr(5);
    } else if (word == "ai") {
      s >> word;
      for (size_t i = 0; i < word.size(); i += 2) out.back().ai.push_back(static_cast<uint8_t>(std::stoul(word.substr(i, 2), nullptr, 16)));
    } else if (word == "box") {
      se::Box& b = out.back().box;
      s >> b.l >> b.t >> b.r >> b.b;
    } else if (word == "data") {
      out.back().data = line.substr(5);
    } else if (word == "s") {
      std::string t = line.substr(2);
      for (size_t at; (at = t.find("80000000")) != std::string::npos;) t[at] = '0';
      out.back().shots[out.back().frames.size() - 1].push_back(t);
    } else if (word == "g") {
      out.back().attack_part[out.back().frames.size() - 1] = line.substr(2);
    } else if (word == "grid") {
      s >> out.back().w >> out.back().h;
      rows = out.back().h;
    } else if (word == "f") {
      std::vector<std::string> v;
      while (s >> word)
        if (word != ">") v.push_back(word);
      auto& frames = out.back().frames;
      for (size_t i = 0; i < v.size(); ++i)
        if (v[i] == ".") v[i] = frames.back()[i];
      frames.push_back(std::move(v));
    }
  }
  return out;
}

// Today's bytecode names an own shot by its module's key ("11:24581:spit"), a script by its name
struct Host : bh::BodyHost {
  using bh::BodyHost::BodyHost;
  void shoot(const char* key, double speed, double degrees) override {
    const char* own = "11:24581:";
    bh::BodyHost::shoot(strncmp(key, own, strlen(own)) ? key : ("own:" + std::string(key + strlen(own))).c_str(), speed, degrees);
  }
};

// The bytecode in place of a Lua state: the host is the script side's own
struct VmBrain : se::Brain {
  hodai::Program prg;
  bh::EnemyScript es;
  std::atomic<uint64_t> said{0};
  struct One {
    hodai::State vm;
    bh::BodyMoves moves;
  };
  std::map<uint64_t, One> all;
  bool touch = true;
  void Prepare(std::shared_ptr<const se::Kind>) override {}
  void Start(se::Body& b) override { hodai::start(prg, all[b.instance()].vm); }
  void Think(se::Body& b, float dt) override {
    One& o = all[b.instance()];
    Host host(b, o.moves, es, said, dt > 0 && dt < 1 ? static_cast<double>(dt) : 1.0 / 60);
    hodai::step(prg, o.vm, host);
    host.apply();
    touch = b.touch();
  }
  void Hurt(se::Body&) override {}
  void Died(se::Body&) override {}
  void Gone(uint64_t) override {}
};

void SetStage(World& w, const Case& c) {
  const u32 header = kStage + 0x100, cells = kStage + 0x200;
  w.m.W32(kStagePtr, kStage), w.m.W32(kStage + 0x10, header), w.m.W32(kStage + 0x14, cells), w.m.W32(kStage + 0x18, 0);
  w.m.W32(header + 4, static_cast<u32>(c.w) << 16 | static_cast<u32>(c.h));
  for (size_t i = 0; i < c.cells.size(); ++i) w.m.W8(cells + 2 * static_cast<u32>(i), 1), w.m.W8(cells + 2 * static_cast<u32>(i) + 1, c.cells[i]);
}

void SetKind(const se::Box& box, const std::string& data = "{}") {
  const std::string t = R"({"v": 1, "enemies": [{"uuid": "11111111-2222-4333-8444-555555555555", "id": "t", "sprite": "data/enemy/t/p_t.opd",
    "anims": [{"name": "a"}, {"name": "b"}, {"name": "c"}, {"name": "d"}], "gravity": true, "script": {}, )" + (data.size() > 2 ? data.substr(1, data.size() - 2) + ", " : "") + R"("box": [)" +
                        std::to_string(box.l) + "," + std::to_string(box.t) + "," + std::to_string(box.r) + "," + std::to_string(box.b) + "]}]}";
  std::vector<std::string> log;
  se::SetKinds(se::ReadKinds(20, "T", t, &log), &log);
  hod::ids::Inputs in;
  hod::ids::PackageDecl p;
  p.number = 20, p.folder = "T", p.has_ids = p.has_enemy_folder = true;
  hod::ids::Declared d;
  d.key = "DLL_T", hod::ids::Parse("11111111-2222-4333-8444-555555555555", &d.uuid), p.enemies.push_back(d);
  in.packages.push_back(p), in.records_known = true, in.records = {{56 + 19 * 10, "DLL_T", 20}};
  se::SetRecords(in.records, in.packages, &log);
  EXPECT(log.empty() && se::KindOf("DLL_T"), "the test's kind: %s", log.empty() ? "" : log[0].c_str());
}

struct Enemy {
  World& w;
  u32 o = 0;
  Enemy(World& w_) : w(w_) {
    PPCContext c = NewContext(kStack + 0x10000);
    const char path[] = "DLC20:\\dll\\enemy\\DLL_T.dll";
    std::memcpy(w.m.At(kText), path, sizeof path);
    w.m.W32(kStandin + 232, std::bit_cast<u32>(1.0f));
    o = se::Make(c, w.m.base(), kStandin, kText);
    EXPECT(o, "it is made");
    Slot(2);
  }
  void Slot(int n, double f1 = 0) {
    PPCContext c = NewContext(kStack + 0x10000);
    c.r3.u64 = o, c.f1.f64 = f1;
    se::SlotForTest(n)(c, w.m.base());
    EXPECT(c.r1.u32 == kStack + 0x10000, "the stack is elsewhere afterwards");
  }
  u32 Part() const { return w.m.R32(o + 696); }
  void Give(const std::vector<std::string>& v) {
    static constexpr u32 kAt[] = {164, 168, 172, 176, 67, 553, 188, 156, 160};
    for (int i = 0; i < 9; ++i) {
      if (kAt[i] == 67 || kAt[i] == 553) w.m.W8(o + kAt[i], static_cast<u8>(std::stoul(v[i])));
      else w.m.W32(o + kAt[i], static_cast<u32>(std::stoul(v[i], nullptr, 16)));
    }
  }
};

// Where the script is right and the compiled engine isn't. The first three: a step of one cell from a px in the floor (of 41,130 answers
// in the recordings 40 are others now, all there). The others: edges on both sides, or an edge and a wall: it stands, or goes back
// to the foot that stands; the compiled one turns
const std::vector<std::string> kBetter = {"patrol in rough room 21 59", "jumps in rough room 26 67", "jumps in rough room 34 91",
                                          "patrol in rough room 5 1", "patrol in rough room 15 1", "jumps in rough room 28 1", "faster than the game allows 304"};
void SameFrames(const std::vector<Case>& cases) {
  size_t frames = 0, fired = 0, better = 0;
  for (const Case& c : cases) {
    World w;
    g_w = &w;
    SetStage(w, c);
    SetKind(c.box, c.data);
    se::Install([](PPCFunc*) -> uint32_t { return 0x8C000000; });
    w.m.W32(kStandin + 4, 0x00010007), w.m.W32(0x828F5778 + 44, 1);
    VmBrain brain;
    EXPECT(brain.prg.load(c.ai.data(), static_cast<uint32_t>(c.ai.size())), "%s: its bytecode", c.name.c_str());
    se::SetBrain(&brain);
    Enemy e(w);
    e.Give(c.frames[0]);
    e.Slot(3);
    bool walls = w.m.R8(e.o + 688) != 0;
    EXPECT(walls, "%s: it asks for its box", c.name.c_str());
    w.m.W8(e.o + 688, 0);
    w.m.W32(e.o + 496, std::bit_cast<u32>(12.0f));   // (its attack, as the game hands it over)
    const u32 p = e.Part();
    w.m.W8(p + 28, 0);
    for (size_t n = 0; n < c.frames.size(); ++n) {
      const auto& v = c.frames[n];
      e.Give(v);
      e.Slot(7, static_cast<float>(1.0 / 60));
      if (w.m.R8(e.o + 688)) walls = true, w.m.W8(e.o + 688, 0);
      if (w.m.R8(e.o + 689)) walls = false, w.m.W8(e.o + 689, 0);
      char got[160];
      std::snprintf(got, sizeof got, "%08X %08X %08X %08X %d %u %u %d %d %d", w.m.R32(e.o + 164), w.m.R32(e.o + 168), w.m.R32(e.o + 172),
                    w.m.R32(e.o + 176), w.m.R8(e.o + 553), w.m.R32(p + 48), w.m.R32(p), w.m.R8(p + 28), walls, brain.touch);
      w.m.W8(p + 28, 0);
      if (const auto a = c.attack_part.find(n); a != c.attack_part.end()) {
        const u32 q = p + 132;
        char g[64];
        std::snprintf(g, sizeof g, "%u %u %d %d", w.m.R32(q), w.m.R32(q + 48), w.m.R8(q + 41), w.m.R8(q + 28));
        w.m.W8(q + 28, 0);
        EXPECT(w.m.R32(e.o + 700) == q + 132 && a->second == g, "%s, frame %zu: the part with its attack boxes: today %s, script %s", c.name.c_str(), n + 1,
               a->second.c_str(), g);
      }
      // the game asks for the shots at the start of the enemy's next frame
      g_shots.clear();
      e.Slot(21);
      const auto shots = c.shots.find(n);
      const std::vector<std::string> none;
      const auto& asked = shots == c.shots.end() ? none : shots->second;
      EXPECT(asked == g_shots, "%s, frame %zu: %zu shots (today %zu):\n  today  %s\n  script %s", c.name.c_str(), n + 1, g_shots.size(), asked.size(),
             asked.empty() ? "" : asked[0].c_str(), g_shots.empty() ? "" : g_shots[0].c_str());
      fired += g_shots.size();
      std::string want;
      for (size_t i = 9; i < v.size(); ++i) want += (i > 9 ? " " : "") + v[i];
      ++frames;
      if (want != got && std::count(kBetter.begin(), kBetter.end(), c.name + " " + std::to_string(n + 1))) {
        ++better;
        break;
      }
      EXPECT(want == got, "%s, frame %zu (at %g, %g):\n  today  %s\n  script %s", c.name.c_str(), n + 1,
             std::bit_cast<float>(static_cast<u32>(std::stoul(v[0], nullptr, 16))), std::bit_cast<float>(static_cast<u32>(std::stoul(v[1], nullptr, 16))),
             want.c_str(), got);
      if (want != got) break;
    }
    se::SetBrain(nullptr);
  }
  std::printf("%zu cases, %zu frames compared, %zu shots\n", cases.size(), frames, fired);
  EXPECT(fired > 20, "the cases shoot");
  EXPECT(better == kBetter.size(), "the places where the script does better: %zu", better);
}

// Walking down a slope the game leaves an enemy in the air for a frame or a few: up to 8 pixels over a floor it still sees a
// ledge (hodai_game.h kNearGround), higher, or on its way up, it doesn't
void NearGround(const std::vector<Case>& cases) {
  const auto c = std::find_if(cases.begin(), cases.end(), [](const Case& k) { return k.name == "patrol on ledge"; });
  EXPECT(c != cases.end(), "the room with a ledge is there");
  if (c == cases.end()) return;
  World w;
  g_w = &w;
  SetStage(w, *c);
  SetKind(c->box);
  se::Install([](PPCFunc*) -> uint32_t { return 0x8C000000; });
  struct Look : se::Brain {
    bool ledge = false;
    void Start(se::Body&) override {}
    void Think(se::Body& b, float) override { ledge = b.LedgeAhead(b.facing()); }
    void Hurt(se::Body&) override {}
    void Died(se::Body&) override {}
    void Gone(uint64_t) override {}
  } look;
  se::SetBrain(&look);
  Enemy e(w);
  // (where today's enemy turned around: the ledge is right ahead)
  size_t at = 1;
  while (at < c->frames.size() && c->frames[at][14] == c->frames[at - 1][14]) ++at;
  EXPECT(at < c->frames.size(), "it turns at the ledge");
  if (at >= c->frames.size()) return;
  auto v = c->frames[at];
  v[6] = c->frames[at - 1][14] == "2" ? "3F800000" : "BF800000";   // (it looks at the ledge)
  e.Give(v), e.Slot(3);
  const float floor = std::bit_cast<float>(static_cast<u32>(std::stoul(v[1], nullptr, 16)));
  const auto sees = [&](float over, bool air, float vy) {
    e.Give(v);
    w.m.W32(e.o + 168, std::bit_cast<u32>(floor - over)), w.m.W8(e.o + 67, air), w.m.W32(e.o + 176, std::bit_cast<u32>(vy));
    e.Slot(7, 1 / 60.f);
    return look.ledge;
  };
  EXPECT(sees(0, false, 0), "on the floor it sees the ledge");
  for (const float over : {1.f, 3.f, 5.f, 6.f}) EXPECT(sees(over, true, 30), "%g pixels over the floor it still does", over);
  for (const float over : {9.f, 12.f, 40.f}) EXPECT(!sees(over, true, 30), "%g pixels over the floor it doesn't", over);
  EXPECT(!sees(3, true, -30), "nor on its way up");
  se::SetBrain(nullptr);
}

// A step down ahead, seen from the floor's top (y 240) and from a px in it, where the game often leaves an enemy: one cell and more
// is a ledge, half a cell and a slope are none (B-fork-ledge-one-cell: from a px in it, one cell was 15 px and none)
void Steps() {
  struct Look : se::Brain {
    bool ledge = false, floor = false;
    void Start(se::Body&) override {}
    void Think(se::Body& b, float) override { ledge = b.LedgeAhead(b.facing()), floor = b.OnFloor(); }
    void Hurt(se::Body&) override {}
    void Died(se::Body&) override {}
    void Gone(uint64_t) override {}
  };
  struct Room {
    const char* what;
    int from, to;        // the columns where the floor is another one
    int row;             // its row (15: as the rest)
    uint8_t code;        // of its first row
    bool right, left;    // a ledge for one that stands before them and looks right; behind them, left
  };
  const Room rooms[] = {{"flat", 20, 20, 15, 3, false, false},
                        {"a gap one cell deep, two wide", 20, 21, 16, 3, true, true},
                        {"one cell down, on and on", 20, 39, 16, 3, true, false},
                        {"two cells down", 20, 39, 17, 3, true, false},
                        {"no floor at all", 20, 39, 20, 3, true, false},
                        {"half a cell down", 20, 39, 15, 0x33, false, false},
                        {"45 degrees down", 20, 39, 0, 0x41, false, false}};   // (its cells one lower in each column)
  for (const Room& r : rooms)
    for (const se::Box& box : {se::Box{-9, -35, 9, 1}, se::Box{-6, -8, 6, 7}, se::Box{-17, -13, 17, 16}, se::Box{-4, -29, 4, 0}})
      for (const bool right : {true, false}) {
        World w;
        g_w = &w;
        Case c;
        c.box = {box.l, box.t, box.r, box.b}, c.w = 40, c.h = 20, c.cells.assign(800, 0);
        for (int y = 0; y < 20; ++y)
          for (int x = 0; x < 40; ++x) {
            const bool other = x >= r.from && x <= r.to;
            const int top = !other ? 15 : r.row ? r.row : 15 + x - r.from;
            c.cells[static_cast<size_t>(y * 40 + x)] = y == top ? (other ? r.code : 3) : y > top ? 3 : 0;
          }
        SetStage(w, c);
        SetKind(c.box);
        se::Install([](PPCFunc*) -> uint32_t { return 0x8C000000; });
        Look look;
        se::SetBrain(&look);
        Enemy e(w);
        e.Slot(3);
        const auto sees = [&](float x, float in, float top = 240) {
          w.m.W32(e.o + 164, std::bit_cast<u32>(x)), w.m.W32(e.o + 168, std::bit_cast<u32>(top - static_cast<float>(box.b) + in));
          w.m.W32(e.o + 188, std::bit_cast<u32>(right ? 1.f : -1.f)), w.m.W8(e.o + 67, 0), w.m.W32(e.o + 176, 0);
          e.Slot(3), e.Slot(7, 1 / 60.f);
          EXPECT(look.floor, "it stands");
          return look.ledge;
        };
        const float edge = right ? static_cast<float>(r.from * 16) - 5 : static_cast<float>((r.to + 1) * 16) + 5, away = right ? edge - 40 : edge + 40;
        if (away < 620)
          for (const float in : {0.f, 1.f}) {
            EXPECT(sees(edge, in) == (right ? r.right : r.left), "%s, a body to %d, looking %s, %g px in the floor: %s", r.what, box.b, right ? "right" : "left", in,
                   look.ledge ? "a ledge" : "none");
            EXPECT(!sees(away, in), "%s: far from it, %g px in: none", r.what, in);
            for (int x = 324; !r.row && x < 380; ++x) EXPECT(!sees(static_cast<float>(x), in, static_cast<float>(x - 80)), "down the slope at %d, %g px in: none", x, in);
          }
        se::SetBrain(nullptr);
      }
}

// The script side's own patrol (bh_enemybrain.h) on a stair with steps on both sides: one cell wide it stands, wider it goes to and fro
// and never turns in every frame
void Stairs(const std::vector<Case>& cases) {
  const auto c0 = std::find_if(cases.begin(), cases.end(), [](const Case& k) { return k.name == "patrol on flat"; });
  EXPECT(c0 != cases.end(), "a patrol is there");
  if (c0 == cases.end()) return;
  for (const int wide : {1, 2, 3, 6})
    for (const int high : {1, 2})
      for (const float in : {0.f, 1.f}) {
        World w;
        g_w = &w;
        Case c;
        c.box = c0->box, c.w = 40, c.h = 20, c.cells.assign(800, 0);
        for (int x = 0; x < 40; ++x)
          for (int y = x >= 20 && x < 20 + wide ? 15 - high : 15; y < 20; ++y) c.cells[static_cast<size_t>(y * 40 + x)] = 3;
        SetStage(w, c);
        SetKind(c.box);
        se::Install([](PPCFunc*) -> uint32_t { return 0x8C000000; });
        VmBrain brain;
        EXPECT(brain.prg.load(c0->ai.data(), c0->ai.size()), "its program");
        se::SetBrain(&brain);
        Enemy e(w);
        const float top = 240.f - 16 * static_cast<float>(high) - static_cast<float>(c.box.b);
        float x = 320 + 8 * static_cast<float>(wide);
        const float from = x;
        w.m.W32(e.o + 164, std::bit_cast<u32>(x)), w.m.W32(e.o + 168, std::bit_cast<u32>(top + in)), w.m.W32(e.o + 188, std::bit_cast<u32>(1.f));
        e.Slot(3);
        u32 flip = w.m.R32(e.Part() + 48);
        int turns = 0, last = -100, least = 1000;
        float far_left = x, far_right = x;
        for (int i = 0; i < 400; ++i) {
          w.m.W32(e.o + 164, std::bit_cast<u32>(x)), w.m.W32(e.o + 168, std::bit_cast<u32>(top + in)), w.m.W8(e.o + 67, 0);
          e.Slot(7, 1 / 60.f);
          x += std::bit_cast<float>(w.m.R32(e.o + 172)) / 60;
          if (const u32 now = w.m.R32(e.Part() + 48); now != flip) flip = now, ++turns, least = std::min(least, i - last), last = i;
          far_left = std::min(far_left, x), far_right = std::max(far_right, x);
        }
        EXPECT(far_left > 318 && far_right < 322 + 16 * static_cast<float>(wide), "%d wide, %d high, %g px in: it stays on its stair (%g to %g)", wide, high, in, far_left, far_right);
        EXPECT(wide == 1 ? !turns && x == from : turns > 3 && least > 3, "%d wide, %d high, %g px in: %d turns, %d frames apart at the least, from %g to %g", wide, high, in, turns, least, from, x);
        se::SetBrain(nullptr);
      }
}

// The end of a slope with a step of one cell right behind it: its middle past the edge, its rear foot still on the slope. Both sides
// are ledges, but there is a way back: it takes it, and doesn't stand there for good
void SlopeEnd(const std::vector<Case>& cases) {
  const auto c0 = std::find_if(cases.begin(), cases.end(), [](const Case& k) { return k.name == "patrol on flat"; });
  if (c0 == cases.end()) return;
  for (const bool right : {true, false}) {
    World w;
    g_w = &w;
    Case c;
    c.box = {-16, -35, 16, 1}, c.w = 40, c.h = 30, c.cells.assign(1200, 0);
    const auto set = [&](int x, int y, uint8_t code) { c.cells[static_cast<size_t>(y * 40 + x)] = code; };
    for (int x = 0; x < 40; ++x)
      for (int y = x < 24 ? 20 : 19; y < 30; ++y) set(x, y, 3);
    const uint8_t up[] = {0xA5, 0x85, 0xA5, 0x85};   // (22.5 degrees up, columns 20 to 23)
    for (int i = 0; i < 4; ++i) set(20 + i, 19 - i / 2, up[i]);
    for (int i = 2; i < 4; ++i) set(20 + i, 19, 3);
    SetStage(w, c);
    SetKind(c.box);
    se::Install([](PPCFunc*) -> uint32_t { return 0x8C000000; });
    VmBrain brain;
    EXPECT(brain.prg.load(c0->ai.data(), static_cast<uint32_t>(c0->ai.size())), "its program");
    se::SetBrain(&brain);
    Enemy e(w);
    w.m.W32(e.o + 164, std::bit_cast<u32>(399.f)), w.m.W32(e.o + 168, std::bit_cast<u32>(288.5f)), w.m.W32(e.o + 188, std::bit_cast<u32>(right ? 1.f : -1.f)), w.m.W8(e.o + 67, 0);
    e.Slot(3), e.Slot(7, 1 / 60.f);
    EXPECT(std::bit_cast<float>(w.m.R32(e.o + 172)) < 0, "looking %s: back to the slope, %g", right ? "right" : "left", std::bit_cast<float>(w.m.R32(e.o + 172)));
    se::SetBrain(nullptr);
  }
}

// sees_player on the game's own line test: a flat room 40 cells wide, its floor at y 240, the enemy at x 300
struct Looks : se::Brain {
  bool saw = false;
  void Prepare(std::shared_ptr<const se::Kind>) override {}
  void Start(se::Body&) override {}
  void Think(se::Body& b, float) override { saw = b.SeesTarget(); }
  void Hurt(se::Body&) override {}
  void Died(se::Body&) override {}
  void Gone(uint64_t) override {}
};
void Sight() {
  struct Look {
    const char* what;
    float x, y;
    std::vector<std::pair<int, int>> solid;   // cells beside the floor
    bool sees;
    float ex = 300, ey = 239;   // the enemy
    uint8_t code = 3;           // the cells' collision code
    bool low = false;           // a body 8 px high
  };
  // (45 degrees up to the right from column 18: the line test takes a slope's cell for a whole one)
  std::vector<std::pair<int, int>> stair;
  for (int c = 18; c < 30; ++c) stair.push_back({c, 14 - (c - 18)});
  const auto wall = [](int col) { return std::vector<std::pair<int, int>>{{col, 10}, {col, 11}, {col, 12}, {col, 13}, {col, 14}}; };
  const Look looks[] = {{"on the flat floor, right", 500, 239, {}, true},
                        {"on the flat floor, left", 60, 239, {}, true},
                        {"a wall between, right", 500, 239, wall(25), false},
                        {"a wall between, left", 60, 239, wall(10), false},
                        {"a wall behind the player", 500, 239, wall(34), true},
                        {"a wall behind the enemy", 500, 239, wall(10), true},
                        {"above it, in the air", 300, 100, {}, true},
                        {"above it, on a platform", 300, 159, {{17, 10}, {18, 10}, {19, 10}}, false},
                        {"on its spot", 300, 239, {}, true},
                        {"up a stair", 396, 111.5f, stair, true, 300.4f, 226.4f, 0x45},
                        {"up a stair, low", 396, 111.5f, stair, true, 300.4f, 226.4f, 0x45, true},
                        {"in a one-way floor's cell", 500, 219.5f, {{18, 14}}, true, 300, 235, 0x21, true},
                        {"in a one-way floor's cell, a wall between", 500, 219.5f, {{18, 14}, {25, 10}, {25, 11}, {25, 12}, {25, 13}, {25, 14}}, false, 300, 235, 0x21, true},
                        {"wholly inside a wall", 500, 219.5f, {{18, 11}, {18, 12}, {18, 13}, {18, 14}}, false, 300, 235}};
  for (const Look& l : looks) {
    World w;
    g_w = &w;
    // the image's numbers the line test reads: how long the line is made, 1/2, 1 and 0
    w.m.Map(0x820E7000, 0x1000), w.m.Map(0x82103000, 0x1000), w.m.Map(0x821F8000, 0x2000), w.m.Map(0x828F5000, 0x1000);
    for (u32 i = 0; i < 4; ++i) {
      w.m.W32(0x821F91C0 + 4 * i, std::bit_cast<u32>(4096.0f)), w.m.W32(0x821F88C0 + 4 * i, std::bit_cast<u32>(0.5f));
      w.m.W32(0x820E7D30 + 4 * i, std::bit_cast<u32>(1.0f)), w.m.W32(0x828F5D90 + 4 * i, 0);
    }
    Case c;
    c.box = {-9, l.low ? -7 : -35, 9, 1}, c.w = 40, c.h = 20, c.cells.assign(800, 0);
    for (int i = 15 * 40; i < 800; ++i) c.cells[static_cast<size_t>(i)] = 3;
    for (const auto& [x, y] : l.solid) c.cells[static_cast<size_t>(y * 40 + x)] = l.code;
    SetStage(w, c);
    SetKind(c.box);
    se::Install([](PPCFunc*) -> uint32_t { return 0x8C000000; });
    Looks brain;
    se::SetBrain(&brain);
    Enemy e(w);
    e.Slot(3);
    w.m.W32(e.o + 164, std::bit_cast<u32>(l.ex)), w.m.W32(e.o + 168, std::bit_cast<u32>(l.ey));
    w.m.W32(e.o + 156, std::bit_cast<u32>(l.x)), w.m.W32(e.o + 160, std::bit_cast<u32>(l.y));
    brain.saw = !l.sees;
    e.Slot(7, static_cast<float>(1.0 / 60));
    EXPECT(brain.saw == l.sees, "sees the player %s: %d, want %d", l.what, brain.saw, l.sees);
    se::SetBrain(nullptr);
  }
}

// What the body and its moves cost: all of them pace, so each asks for walls and ledges every frame
void Cost(const std::vector<Case>& cases) {
  const auto c = std::find_if(cases.begin(), cases.end(), [](const Case& k) { return k.name == "patrol on pit"; });
  EXPECT(c != cases.end(), "the case to time is there");
  if (c == cases.end()) return;
  for (const int count : {1, 64, 200}) {
    World w;
    g_w = &w;
    SetStage(w, *c);
    SetKind(c->box);
    se::Install([](PPCFunc*) -> uint32_t { return 0x8C000000; });
    VmBrain brain;
    brain.prg.load(c->ai.data(), static_cast<uint32_t>(c->ai.size()));
    se::SetBrain(&brain);
    std::vector<std::unique_ptr<Enemy>> all;
    for (int i = 0; i < count; ++i) {
      all.push_back(std::make_unique<Enemy>(w));
      all.back()->Give(c->frames[static_cast<size_t>(i)]);
      all.back()->Slot(3);
    }
    double best = 1e9;
    for (int f = 0; f < 200; ++f) {
      const auto t = std::chrono::steady_clock::now();
      for (int i = 0; i < count; ++i) {
        all[static_cast<size_t>(i)]->Give(c->frames[static_cast<size_t>(f + i) % c->frames.size()]);
        all[static_cast<size_t>(i)]->Slot(7, static_cast<float>(1.0 / 60));
      }
      best = std::min(best, std::chrono::duration<double, std::milli>(std::chrono::steady_clock::now() - t).count());
    }
    std::printf("%d enemies that pace: %.3f ms a frame (body, moves, map; no script)\n", count, best);
    EXPECT(best < 20, "%d enemies take %.2f ms a frame (about 0.1 on the PC this was written on)", count, best);
    se::SetBrain(nullptr);
  }
}

}  // namespace

// test_enemyhost TRACE.txt
int main(int argc, char** argv) {
  const auto cases = Read(argc > 1 ? argv[1] : "enemy_host_trace.txt");
  EXPECT(cases.size() >= 30, "the recorded cases are there (%zu)", cases.size());
  if (cases.empty()) return 1;
  SameFrames(cases);
  NearGround(cases);
  Steps();
  Stairs(cases);
  SlopeEnd(cases);
  Sight();
  Cost(cases);
  std::printf("test_enemyhost: %d failed\n", g_fail);
  return g_fail ? 1 : 0;
}
