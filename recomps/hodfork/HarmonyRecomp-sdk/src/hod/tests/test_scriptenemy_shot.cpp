// OpenHoD: the object of a script enemy's shot (scriptenemy/shot.cpp), two ways:
// 1. every entry that an official shot library answers itself, beside that library's recompiled code (gen/scriptenemy_shotlib.inc,
//    from the bone shot): the same random object, parts and arguments, the same answer and memory;
// 2. the lives of today's own shots, recorded call by call from their compiled module (enemy_shot_trace.txt, HoD Tools
//    hodlib/scratch/shottrace.py): made, set up, moved, ended by time, map, probe or hit. The same calls, and every word
//    the module changed has to change to the same, and no other.
// Its birth through the game's own constructor: test_scriptenemy_shotgame.cpp.
#include "gen_harness.h"

#include <bit>
#include <fstream>
#include <map>
#include <random>
#include <sstream>

#include "../scriptenemy/kinds.h"
#include "../scriptenemy/shot.h"

using gen_harness::GuestMem;
using gen_harness::NewContext;
namespace se = hod::scriptenemy;

namespace {
constexpr u32 kHeap = 0x40000000, kObj = 0x41000000, kParts = 0x41010000, kArgs = 0x7F000000, kStack = 0x70000000, kWrapper = 0x42000000;
struct World {
  GuestMem m;
  u32 next = kHeap;
  std::map<u32, u32> live;
  std::vector<PPCContext> saved;
  World() {
    m.Map(kHeap, 0x100000), m.Map(kObj, 0x20000), m.Map(kArgs, 0x1000), m.Map(kStack, 0x20000), m.Map(kWrapper, 0x1000);
    m.Map(0x828F5000, 0x1000);
    m.W32(0x828F5778 + 44, 0x1234);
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
SAVE(26) SAVE(28) SAVE(29)
extern "C" REX_FUNC(sub_82441500) {
  const u32 at = g_w->next, n = ctx.r3.u32;
  g_w->next += (n + 0x1F) & ~0xFu;
  std::memset(g_w->m.At(at), 0xCD, n);
  g_w->live[at] = n;
  ctx.r3.u64 = at;
}
extern "C" REX_FUNC(sub_8245BE70) {
  EXPECT(g_w->live.erase(ctx.r3.u32), "%08X is freed and was not allocated", ctx.r3.u32);
}
extern "C" REX_FUNC(sub_825FC4B0) { ctx.r3.u64 = kWrapper; }
// (a mod's shot, modshots.cpp: not here)
extern "C" REX_FUNC(sub_822438F0) {}   // (no shot here comes after a player)
extern "C" REX_FUNC(sub_8259B9C0) { ctx.r3.u64 = 0; }
extern "C" REX_FUNC(sub_82486F58) {}
namespace {
u32 g_made = 0, g_entry = 0, g_owner = 0;
u32 g_request[15];
}  // namespace
// (the game's constructor, as far as this test needs it: it asks for the object and the entry)
extern "C" REX_FUNC(sub_8248DB90) {
  g_owner = ctx.r4.u32;
  for (u32 i = 0; i < 15; ++i) g_request[i] = REX_LOAD_U32(ctx.r5.u32 + 4 * i);
  EXPECT(!se::MakeShot(ctx, base, kWrapper + 4) && !se::ShotEntry(base, kWrapper + 4), "another wrapper is not ours");
  g_made = se::MakeShot(ctx, base, kWrapper), g_entry = se::ShotEntry(base, kWrapper);
}
#define NEVER(f)                                                                    \
  extern "C" REX_FUNC(f) {                                                          \
    std::printf("FAIL: the library called " #f ", which this test never gets to\n"); \
    std::abort();                                                                   \
  }
NEVER(sub_83A93668) NEVER(sub_83A96838) NEVER(sub_83A96FD0)
extern "C" REX_FUNC(sub_83A9A7B0) { std::memmove(g_w->m.At(ctx.r3.u32), g_w->m.At(ctx.r4.u32), ctx.r5.u32); }   // (the library's memmove)
#include "gen/scriptenemy_shotlib.inc"

namespace {
struct Ref {
  int slot;
  PPCFunc* fn;
  const char* args;
};
#define X(n, f, a) {n, &gen_##f, a},
const Ref kLib[] = {
#include "scriptenemy_shotlib_slots.inc"
};
#undef X
u32 Bits(float f) { return std::bit_cast<u32>(f); }

void SameAsLibrary() {
  std::mt19937 rng(20261223);
  World a, b;
  size_t calls = 0, slots = 0;
  for (const Ref& r : kLib) {
    // (the recorded lives have these: two grow a list with the library's own allocator, one reads a table of its image)
    if (r.slot == 179 || r.slot == 180 || r.slot == 333) continue;
    ++slots;
    for (int round = 0; round < 200 && g_fail < 20; ++round) {
      const auto word = [&] {
        u32 v = rng();
        return (v & 0x7F800000) == 0x7F800000 ? v ^ 0x40000000 : v;   // (no signalling NaN)
      };
      for (u32 o = 0; o < 0x340; o += 4) a.m.W32(kObj + o, word());
      for (u32 o = 0; o < 0x1000; o += 4) a.m.W32(kParts + o, word()), a.m.W32(kArgs + (o & 0x3FC), word());
      u32 at = kParts + 0x800;
      for (const auto& [v, size] : std::map<u32, u32>{{0x114, 12}, {0x124, 12}, {0x1B4, 0x24}, {0x1C8, 0x20}, {0x1DC, 0x34}}) {
        const u32 n = rng() % 4;
        a.m.W32(kObj + v + 4, at), a.m.W32(kObj + v + 8, at + n * size), a.m.W32(kObj + v + 12, at + 4 * size), at += 4 * size + 16;
      }
      for (const u32 c : {0x1C4u, 0x1D8u, 0x1ECu}) a.m.W32(kObj + c, rng() % 5);
      for (const u32 l : {0x254u, 0x264u}) {
        const u32 first = kParts + (l == 0x254 ? 0 : 0x400);
        a.m.W32(kObj + l + 4, first), a.m.W32(kObj + l + 8, first + (2 + rng() % 3) * 132), a.m.W32(kObj + l + 12, first + 5 * 132);
      }
      if (rng() & 1)
        for (const u32 o : {0x248u, 0x24Cu, 0x250u, 0x28Cu, 0x290u, 0x294u}) a.m.W32(kObj + o, 0);
      if (rng() & 1) a.m.W32(kObj + 0x298, 0xFFFFFFFF);
      b.m.CopyFrom(a.m);
      PPCContext c = NewContext(kStack + 0x10000);
      const bool swapped = r.args[0] == 'O';
      c.r3.u64 = swapped ? kArgs + 0x100 : kObj;
      for (u32 i = 0; i < 7; ++i) {
        const char kind = swapped ? "OIN"[std::min(i, 2u)] : i < 4 ? r.args[i] : 'N';
        (&c.r4)[i].u64 = kind == 'O' ? kObj : kind == 'P' ? kArgs + 0x40 * i : kind == 'I' ? rng() % 2 : rng();
      }
      c.f1.f64 = static_cast<float>(static_cast<i32>(rng()) / 1024.0), c.f2.f64 = static_cast<float>(static_cast<i32>(rng()) / 512.0);
      PPCContext x = c, y = c;
      g_w = &a, se::ShotSlotForTest(r.slot)(x, a.m.base());
      g_w = &b, r.fn(y, b.m.base());
      ++calls;
      const u32 d = GuestMem::FirstDiff(a.m, b.m, kObj, 0x11000), e = GuestMem::FirstDiff(a.m, b.m, kArgs, 0x400);
      EXPECT(!d && !e, "entry %d leaves other memory at %08X", r.slot, d ? d : e);
      EXPECT(r.args[std::strlen(r.args) - 1] == '-' || x.r3.u32 == y.r3.u32, "entry %d answers %08X, the library %08X", r.slot, x.r3.u32, y.r3.u32);
      EXPECT(x.f1.f64 == y.f1.f64, "entry %d answers %g, the library %g", r.slot, x.f1.f64, y.f1.f64);
    }
  }
  std::printf("%zu entries, %zu calls the same as the official library\n", slots, calls);
}

std::shared_ptr<const se::Kind> KindOf(const std::string& shots) {
  std::vector<std::string> log;
  const auto k = se::ReadKinds(20, "T", R"({"v": 1, "enemies": [{"uuid": "11111111-2222-4333-8444-555555555555", "id": "t", "sprite": "data/enemy/t/p_t.opd",
    "anims": [{"name": "a"}, {"name": "b"}, {"name": "c"}], "shots": )" + shots + "}]}", &log);
  EXPECT(k.size() == 1 && log.empty(), "the shots' data: %s", log.empty() ? "" : log[0].c_str());
  return k.empty() ? nullptr : k[0];
}
void Install() {
  u32 n = 0;
  se::InstallShots([&](PPCFunc*) -> uint32_t { return 0x8C000000 + 4 * n++; });
}

void Lives(const char* path) {
  std::ifstream f(path);
  std::string line, name;
  World* w = nullptr;
  size_t cases = 0, calls = 0;
  u32 obj = 0;
  std::map<std::string, std::string> words;   // what the module's memory holds: where -> word
  bool skip = false;
  const auto address = [&](const std::string& at) {
    const u32 o = static_cast<u32>(std::stoul(at.substr(1), nullptr, 16));
    return at[0] == 'o' ? obj + o : at[0] == 'b' ? kArgs + o : w->m.R32(obj + 0x258) + o;
  };
  const auto compare = [&](const std::string& what, std::istringstream& s, const std::string& call) {
    std::string t;
    while (s >> t) {
      const size_t eq = t.find('=');
      words[t.substr(0, eq)] = t.substr(eq + 1);
    }
    // the whole of it: every word the module has, and nothing else set
    std::map<std::string, u32> ours;
    const auto look = [&](char where, u32 bytes, u32 from) {
      for (u32 o = from; o < bytes; o += 4) {
        char k[16];
        std::snprintf(k, sizeof k, "%c%X", where, o);
        ours[k] = w->m.R32(address(k));
      }
    };
    look('o', 0x318, 4), look('b', 0x400, 0), look('p', w->m.R32(obj + 0x25C) - w->m.R32(obj + 0x258), 0);
    for (const auto& [k, v] : ours) {
      const auto it = words.find(k);
      const std::string want = it == words.end() ? "0" : it->second;
      const bool same = want == "*" ? v != 0 : v == std::stoul(want, nullptr, 16);
      EXPECT(same, "%s, %s: %s is %X, today's module has %s", what.c_str(), call.c_str(), k.c_str(), v, want.c_str());
      if (!same) {
        skip = true;
        break;
      }
    }
  };
  while (std::getline(f, line)) {
    if (!line.empty() && line.back() == '\r') line.pop_back();
    std::istringstream s(line);
    std::string word;
    s >> word;
    if (word == "case") {
      delete w;
      g_w = w = new World;
      name = line.substr(5), words.clear(), skip = false, ++cases;
      Install();
    } else if (word == "data") {
      size_t index = 0;
      s >> index;
      std::string json;
      std::getline(s, json);
      const auto kind = KindOf(json);
      se::ShotOrder o;
      o.shot = index, o.x = 100, o.y = 200, o.vx = 240, o.vy = -30, o.power = 14, o.second = 2;
      PPCContext c = NewContext(kStack + 0x10000);
      g_made = 0;
      se::Fire(c, w->m.base(), kind, "DLC20", 0x00010007, o);
      obj = g_made;
      EXPECT(obj && c.r1.u32 == kStack + 0x10000 && g_owner == 0x00010007, "%s: it is made, its enemy the owner", name.c_str());
      const u32 want[] = {Bits(100), Bits(200), Bits(240), Bits(-30), 11, w->m.R32(g_entry + 4), 0, 0, static_cast<u32>(index), Bits(14), 0x4000002A, Bits(2), 0, 0, 0};
      EXPECT(!std::memcmp(want, g_request, sizeof want), "%s: the request", name.c_str());
      EXPECT(!std::strcmp(reinterpret_cast<const char*>(w->m.At(g_entry + 341)), "DLC20:") && w->m.R8(g_entry + 340) == 6 && !w->m.R8(g_entry + 412),
             "%s: its entry: the package's drive, no spell to learn", name.c_str());
      if (!obj) return;
    } else if (skip) {
      continue;
    } else if (word == "made") {
      s >> word;
      compare(name, s, "made");
    } else if (word == "w") {
      std::string at, v;
      s >> at >> v;
      w->m.W32(address("b" + at), static_cast<u32>(std::stoul(v, nullptr, 16)));
      words["b" + at] = v;
    } else if (word == "c" || word == "C") {
      int slot = 0;
      std::string a[7], f1, arrow, answer, bar;
      s >> slot;
      for (auto& x : a) s >> x;
      s >> f1 >> arrow >> answer >> bar;
      PPCContext c = NewContext(kStack + 0x10000);
      const bool swapped = word == "C";
      c.r3.u64 = swapped ? kArgs + 0x180 : obj;
      for (int i = 0; i < 7; ++i) (&c.r4)[i].u64 = a[i] == "O" ? obj : std::stoul(a[i], nullptr, 16);
      c.f1.f64 = std::bit_cast<float>(static_cast<u32>(std::stoul(f1, nullptr, 16)));
      se::ShotSlotForTest(slot)(c, w->m.base());
      ++calls;
      const std::string call = "call " + std::to_string(slot);
      EXPECT(answer == "-" || (answer == "*" ? c.r3.u32 != 0 : c.r3.u32 == std::stoul(answer, nullptr, 16)), "%s, %s answers %X, today's module %s", name.c_str(),
             call.c_str(), c.r3.u32, answer.c_str());
      compare(name, s, call);
    } else if (word == "left") {
      EXPECT(se::ShotsAlive() == 1, "it lives until the game takes it");
      PPCContext c = NewContext(kStack + 0x10000);
      c.r3.u64 = obj;
      se::ShotSlotForTest(0)(c, w->m.base());
      // (left: this launch's table and the kind's entry)
      EXPECT(!se::ShotsAlive() && w->live.size() == 2, "%s: %zu blocks left", name.c_str(), w->live.size());
    }
    if (g_fail > 20) break;
  }
  delete w;
  EXPECT(cases >= 80, "the recorded lives are there (%zu)", cases);
  std::printf("%zu recorded lives, %zu calls the same as today's shot module\n", cases, calls);
}
}  // namespace

// test_scriptenemy_shot TRACE.txt
int main(int argc, char** argv) {
  SameAsLibrary();
  Lives(argc > 1 ? argv[1] : "enemy_shot_trace.txt");
  std::printf("test_scriptenemy_shot: %d failed\n", g_fail);
  return g_fail ? 1 : 0;
}
