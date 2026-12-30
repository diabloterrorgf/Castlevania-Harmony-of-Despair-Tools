// The death of a stage's first enemy (net id 0) reaches the other PCs, and only that enemy's (B-fork-first-enemy-death-
// not-sent): the spawn's port (lr_spawn.inc) and the kill handler's port (bestiary_ports.cpp) with the game's own sender
// (8224DCE8, types 3 and 9) and receivers (8224B478, 8224B5F0) between two or three fake PCs.
#include "gen_harness.h"

#include <cstring>
#include <map>
#include <memory>
#include <set>
#include <string>
#include <utility>
#include <vector>

#define DECL(n) extern "C" REX_FUNC(n);
DECL(sub_8243F6D0) DECL(sub_8224DBE0) DECL(sub_82440F20) DECL(sub_82441518) DECL(sub_82247990)
DECL(sub_8223FFF0) DECL(sub_82240538) DECL(sub_82249098) DECL(sub_822492F8) DECL(sub_8224D008) DECL(sub_8224E0B8)
DECL(sub_8224E350) DECL(sub_82250B78) DECL(sub_82371AF8) DECL(sub_824B96F8) DECL(sub_8259B9C0) DECL(sub_825BFF28)
DECL(sub_825FC4B0) DECL(__savegprlr_19) DECL(__restgprlr_19)
#include "gen/enemy_death.inc"

// what the spawn's port asks of the fork
namespace hod::levelrules {
void BeforeHpSetter(uint8_t*, uint32_t, uint32_t, int32_t, int32_t) {}
bool RefuseEnemy(PPCContext&, uint8_t*, uint32_t) { return false; }
}  // namespace hod::levelrules
namespace hod::spawn {
uint32_t NetIdFor(uint32_t counter) { return counter; }
}  // namespace hod::spawn
void HodHook_spawn_factory_done(PPCRegister&, PPCRegister&, PPCRegister&) {}
void HodHook_standin_spawned(PPCRegister&, PPCRegister&, PPCRegister&) {}
static void Spawn(PPCContext& __restrict ctx, u8* base) {
#include "../ports/lr_spawn.inc"
}

namespace {
using gen_harness::GuestMem;
using gen_harness::NewContext;

constexpr u32 kMgr = 0x43000000, kEnt = 0x43001000, kRows = 0x43002000, kList = 0x43004000, kNodes = 0x43005000,
              kBuf3 = 0x43006000, kBuf9 = 0x43007000, kName = 0x43008000, kIn = 0x43009000;
constexpr u32 kObjs = 0x50000000, kObjStep = 0x20000, kStack = 0x70000000, kStackSize = 0x10000;
constexpr u32 kVt = 0x82010000, kFactory = 0x82400000, kNothing = 0x82400010, kDeath = 0x82400020;

struct Msg {
  u32 type;
  std::vector<u8> data;
};
struct Pc {
  GuestMem m;
  u32 made = 0;
  bool online = true;
  std::map<u32, int> deaths, drops;   // by object
  std::vector<Msg> out;
  Pc() {
    m.Map(0x82000000, 0x980000), m.Map(kMgr, 0x10000), m.Map(kObjs, 12 * kObjStep), m.Map(kStack, kStackSize);
    m.W32(0x8291D8F4, kMgr), m.W32(0x8291D9F0, kEnt), m.W32(kEnt + 172, kRows);
    m.W32(kMgr + 20, kList), m.W32(kMgr + 24, kList);
    m.W32(kMgr + 640, kBuf3), m.W32(kMgr + 644, kBuf9);
    m.W32(kMgr + 36, kNodes), m.W8(kNodes + 21, 1);   // the class map: its head, and one node, the name being spawned
    m.W32(kNodes + 4, kNodes + 0x40), m.W32(kNodes + 0x40, kNodes), m.W32(kNodes + 0x48, kNodes);
    m.W32(kNodes + 0x50, kFactory);
    for (u32 s = 0; s < 256; s += 4) m.W32(kVt + s, kNothing);
    m.W32(kVt + 92, kDeath);
    Text(0x821E1630, "x1dr00"), Text(0x821E16A4, "honeb");
  }
  void Text(u32 at, const char* s) {
    for (u32 i = 0; i <= std::strlen(s); ++i) m.W8(at + i, u8(s[i]));
  }
  u32 Make() {   // an enemy object as its constructor leaves it: a handle, net id 0
    const u32 o = kObjs + made * kObjStep, h = 0x00010001 + made;
    ++made;
    m.W32(o, kVt), m.W32(o + 4, h), m.W32(o + 548, 0xFFFFFFFF), m.W32(o + 62440, 2);
    m.W32(kRows + ((h << 4) & 0xFFFF0), h), m.W32(kRows + ((h << 4) & 0xFFFF0) + 4, o);
    return o;
  }
  void Push(u32 o) { const u32 e = m.R32(kMgr + 24); m.W32(e, m.R32(o + 4)), m.W32(kMgr + 24, e + 4); }
  u32 Id(u32 o) { return m.R32(o + 552) >> 16; }
  u32 Part(u32 id) { const u32 o = Make(); m.W32(o + 552, id << 16), Push(o); return o; }   // a form, a segment
};
Pc* g_pc = nullptr;

u32 HashAt(u32 at) {
  u32 h = 5381;
  for (; g_pc->m.R8(at); ++at) h = h * 33 + g_pc->m.R8(at);
  return h & 0x7FFFFFFF;
}
void Call(Pc& p, PPCFunc* f, u32 r3 = 0, u32 r4 = 0, u32 r5 = 0) {
  g_pc = &p;
  PPCContext c = NewContext(kStack + kStackSize - 0x1000);
  c.r3.u64 = r3, c.r4.u64 = r4, c.r5.u64 = r5;
  f(c, p.m.base());
}
u32 Place(Pc& p, const char* name) {
  g_pc = &p;
  p.Text(kName, name);
  p.m.W32(kNodes + 0x4C, HashAt(kName));
  const u32 n = p.made;
  Call(p, [](PPCContext& c, u8* b) { Spawn(c, b); }, kName, 100, 100);
  EXPECT(p.made == n + 1, "%s isn't made", name);
  return kObjs + n * kObjStep;
}
void Die(Pc& p, u32 o) {   // its class's death, vt+92 (822404D8): once
  g_pc = &p;
  if (p.m.R8(o + 466)) return;
  ++p.deaths[o];
  Call(p, &sub_82247990, o);
  p.m.W8(o + 466, 1);
}
// Every PC sends what it has marked, the others get it, until nothing is left
int Net(std::vector<Pc*> pcs) {
  int sent = 0;
  for (int round = 0; round < 4; ++round) {
    for (Pc* p : pcs) Call(*p, &gen_sub_8224DCE8, kMgr);
    for (Pc* p : pcs)
      for (const Msg& msg : std::exchange(p->out, {})) {
        ++sent;
        for (Pc* q : pcs) {
          if (q == p) continue;
          for (size_t i = 0; i < msg.data.size(); ++i) q->m.W8(kIn + u32(i), msg.data[i]);
          Call(*q, msg.type == 9 ? &gen_sub_8224B478 : &gen_sub_8224B5F0, 0, kIn, u32(msg.data.size()));
        }
      }
  }
  return sent;
}
using Dead = std::set<u32>;
void Is(Pc& p, const Dead& want, const char* what) {   // exactly these died, each once, with one drop roll
  Dead have;
  for (auto [o, n] : p.deaths) {
    have.insert(o);
    EXPECT(n == 1 && p.drops[o] == 1, "%s: object %u: %d deaths, %d drops", what, (o - kObjs) / kObjStep, n, p.drops[o]);
  }
  EXPECT(have == want, "%s: %zu dead, not %zu", what, have.size(), want.size());
}
// The same stage on n PCs; `make` places it and gives the objects (the same addresses on each)
struct Room {
  std::vector<std::unique_ptr<Pc>> pc;
  std::vector<u32> o;
  template <class F>
  Room(int n, F make) {
    for (int i = 0; i < n; ++i) pc.push_back(std::make_unique<Pc>()), o = make(*pc.back());
  }
  int Send() {
    std::vector<Pc*> all;
    for (auto& p : pc) all.push_back(p.get());
    return Net(all);
  }
  void All(const Dead& want, const char* what) {
    for (auto& p : pc) Is(*p, want, what);
  }
};

void First() {
  auto two = [](Pc& p) { return std::vector<u32>{Place(p, "zomb"), Place(p, "zomb")}; };
  for (int by = 0; by < 3; ++by) {   // the host, a guest, the third player
    Room r(3, two);
    EXPECT(r.pc[0]->Id(r.o[0]) == 0 && r.pc[0]->Id(r.o[1]) == 1, "the ids are 0 and 1");
    Die(*r.pc[by], r.o[0]), r.Send();
    r.All({r.o[0]}, "the first enemy");
    Die(*r.pc[by], r.o[1]), r.Send();
    r.All({r.o[0], r.o[1]}, "the second enemy");
  }
  Room both(2, two);   // both PCs' own blows in the same frame
  Die(*both.pc[0], both.o[0]), Die(*both.pc[1], both.o[0]), both.Send();
  both.All({both.o[0]}, "killed on both at once");
  Room off(2, two);
  for (auto& p : off.pc) p->online = false;
  Die(*off.pc[0], off.o[0]);
  EXPECT(off.pc[0]->m.R8(off.o[0] + 554) == 0, "offline nothing is marked");
  // a thing a script broke (scriptenemy/body.cpp): its object says it is dead, so the game has set +554 before the kill handler, which
  // then marks nothing. The body has: the others hear of it, and nobody twice
  for (const bool marked : {true, false}) {
    Room thing(3, two);
    Pc& p = *thing.pc[1];
    const u32 o = thing.o[0];
    p.m.W8(o + 554, 1);
    if (marked) p.m.W32(o + 556, 0), p.m.W8(o + 560, p.m.R8(o + 560) | 0x80);
    Die(p, o), thing.Send();
    if (marked) thing.All({o}, "a thing broken on one PC");
    else EXPECT(thing.pc[0]->deaths.empty(), "without the mark nobody else would hear of it");
  }
  // a spawner gives its member back: alive again, the mark taken off (82249EF8), the second death goes out too
  Room pool(2, two);
  for (int life = 0; life < 2; ++life) {
    for (auto& p : pool.pc) p->deaths.clear(), p->drops.clear(), p->m.W8(pool.o[0] + 466, 0), p->m.W8(pool.o[0] + 554, 0);
    Die(*pool.pc[1], pool.o[0]), pool.Send();
    pool.All({pool.o[0]}, life ? "its second life" : "its first life");
  }
}

// The Puppet Master: his own message first (his next update obeys it: +466, then the death entry), type 9 in between. One drop roll
void PuppetMaster() {
  Room r(2, [](Pc& p) {
    p.m.W32(kVt + 88, 0x822AF140);
    return std::vector<u32>{Place(p, "zomb"), Place(p, "zomb")};
  });
  for (const u32 o : r.o) {
    Pc &a = *r.pc[0], &b = *r.pc[1];
    Die(a, o), r.Send();
    b.m.W8(o + 466, 1), Call(b, &sub_82247990, o);
    EXPECT(b.deaths[o] == 1 && b.drops[o] == 1, "the Puppet Master, type 9 and then his own: %d drops", b.drops[o]);
    b.m.W8(o + 466, 0), b.m.W8(o + 554, 0);   // (a spawner's gives him another life; his own message alone)
    b.m.W8(o + 466, 1), Call(b, &sub_82247990, o);
    EXPECT(b.drops[o] == 2, "his next life, his own message alone: %d drops", b.drops[o]);
  }
}

void Controllers() {
  // Dracula first: his forms' ids are 0, 1 and 2, made at his first update, behind every placed enemy
  auto dracula = [](Pc& p) {
    const u32 c = Place(p, "x1dr00"), z = Place(p, "zomb"), base = p.m.R32(c + 62372);
    return std::vector<u32>{c, z, p.Part(base), p.Part(base + 1), p.Part(base + 2)};
  };
  for (int by = 0; by < 2; ++by) {
    Room r(2, dracula);
    Pc& p = *r.pc[by];
    EXPECT(p.Id(r.o[0]) == 0xFFFF && p.Id(r.o[2]) == 0 && p.Id(r.o[1]) == 3, "Dracula: ids %u %u %u", p.Id(r.o[0]), p.Id(r.o[2]), p.Id(r.o[1]));
    Die(p, r.o[2]), r.Send();
    r.All({r.o[2]}, "Dracula's form with id 0");
    Die(p, r.o[0]);
    EXPECT(r.Send() == 0, "his controller's end is each PC's own");
    // damage to id 0 (type 3) finds the form, not the controller
    float f = 5;
    u32 bits;
    std::memcpy(&bits, &f, 4);
    p.m.W32(r.o[2] + 556, bits), r.Send();
    Pc& q = *r.pc[1 - by];
    EXPECT(q.m.R32(r.o[2] + 576) == bits && q.m.R32(r.o[0] + 576) == 0, "damage to id 0: form %08X, controller %08X",
           q.m.R32(r.o[2] + 576), q.m.R32(r.o[0] + 576));
  }
  // an enemy before him: his controller's end (stock reads 0 there) doesn't kill it
  Room after(2, [](Pc& p) { return std::vector<u32>{Place(p, "zomb"), Place(p, "x1dr00"), Place(p, "zomb")}; });
  EXPECT(after.pc[0]->m.R32(after.o[1] + 62372) == 1 && after.pc[0]->Id(after.o[2]) == 4, "his forms take three ids");
  Die(*after.pc[0], after.o[1]);
  EXPECT(after.Send() == 0, "nothing goes out for a controller");
  Is(*after.pc[1], {}, "the first enemy lives");
  // the Bone Pillar: the ids of its segments
  Room pillar(2, [](Pc& p) {
    const u32 c = Place(p, "honeb"), z = Place(p, "zomb"), base = p.m.R32(c + 62464);
    return std::vector<u32>{c, z, p.Part(base), p.Part(base + 1)};
  });
  EXPECT(pillar.pc[0]->Id(pillar.o[0]) == 0xFFFF && pillar.pc[0]->Id(pillar.o[1]) == 2, "the pillar's two segments have 0 and 1");
  Die(*pillar.pc[0], pillar.o[2]), pillar.Send();
  pillar.All({pillar.o[2]}, "the pillar's first segment");
  Die(*pillar.pc[0], pillar.o[0]);
  EXPECT(pillar.Send() == 0, "nothing goes out for the pillar's controller");
  // a pillar out of a spawner: its segments count from 0 whatever ids are taken (the game's own fault): the first is kept
  // here, as in the game, or the others would lose their first enemy
  Room spawner(2, [](Pc& p) { return std::vector<u32>{Place(p, "zomb"), p.Part(1), p.Part(0)}; });
  Die(*spawner.pc[0], spawner.o[2]);
  EXPECT(spawner.Send() == 0, "a segment that only reads 0 isn't sent");
  Is(*spawner.pc[1], {}, "the first enemy lives on");
  Die(*spawner.pc[0], spawner.o[0]), spawner.Send();
  Is(*spawner.pc[1], {spawner.o[0]}, "and dies when it is beaten");
}

REX_FUNC(factory) { ctx.r3.u64 = g_pc->Make(); }
REX_FUNC(nothing) { ctx.r3.u64 = 0; }
REX_FUNC(death) { Die(*g_pc, ctx.r3.u32); }
PPCFunc* Resolve(u32 a) { return a == kFactory ? &factory : a == kDeath ? &death : &nothing; }
}  // namespace

#define FAKE(name) extern "C" REX_FUNC(name)
#define NONE(name) FAKE(name) { ctx.r3.u64 = 0; }
FAKE(sub_8243F6D0) { ctx.r3.u64 = g_pc->online; }
FAKE(sub_82440F20) { ctx.f1.f64 = 100.0; }   // (the clock: every damage is old enough to go)
FAKE(sub_82441518) {
  Msg m{ctx.r3.u32, {}};
  for (u32 i = 0; i < (ctx.r5.u32 & 0xFFFF); ++i) m.data.push_back(g_pc->m.R8(ctx.r4.u32 + i));
  g_pc->out.push_back(m);
}
FAKE(sub_82242F18) { ++g_pc->drops[ctx.r3.u32]; }
FAKE(sub_824B96F8) {
  const u32 v = ctx.r3.u32, e = g_pc->m.R32(v + 8);
  g_pc->m.W32(e, g_pc->m.R32(ctx.r4.u32)), g_pc->m.W32(v + 8, e + 4);
}
FAKE(sub_825BFF28) { g_pc->m.W32(ctx.r3.u32, HashAt(ctx.r4.u32)); }
FAKE(sub_8224E350) { ctx.r3.s64 = -1; }   // (no "DLL_" in the name)
FAKE(sub_8224E0B8) { g_pc->m.W32(ctx.r3.u32, g_pc->m.R32(ctx.r4.u32 + 4)); }   // (not in the map: its end)
FAKE(__savegprlr_19) { gen___savegprlr_19(ctx, base); }
FAKE(__restgprlr_19) { gen___restgprlr_19(ctx, base); }
NONE(sub_8224DBE0) NONE(sub_8223FFF0) NONE(sub_82240538) NONE(sub_82249098) NONE(sub_822492F8) NONE(sub_8224D008)
NONE(sub_82250B78) NONE(sub_82371AF8) NONE(sub_8259B9C0) NONE(sub_825FC4B0)
// the kill handler's and the other ports' of its file
NONE(sub_82232C78) NONE(sub_82232BA0) NONE(sub_822329C8) NONE(sub_82243248) NONE(sub_82223348) NONE(sub_8224B910)
NONE(sub_8245CD58) NONE(sub_82227480) NONE(sub_8245CCE8) NONE(sub_8228C970) NONE(sub_82281D60) NONE(sub_823F72B0)
NONE(sub_823EBF98) NONE(sub_823916C0)

int main() {
  gen_harness::g_resolve = &Resolve;
  First();
  PuppetMaster();
  Controllers();
  std::printf("first enemy's death: %d failed\n", g_fail);
  return g_fail ? 1 : 0;
}
