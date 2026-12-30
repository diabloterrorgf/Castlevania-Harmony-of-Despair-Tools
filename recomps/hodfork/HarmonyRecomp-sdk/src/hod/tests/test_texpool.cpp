// openhod: textures without the game's cap of 2048 (src/hod/ports/texpool.cpp): the game's own texture pool and
// materials (gen/texpool.inc) with the ports in front. Faked: the maker of a texture (it takes its record with the
// game's code), the allocator, the sort and the name table.
#include "gen_harness.h"

#include <algorithm>
#include <map>
#include <set>
#include <string>
#include <vector>

#include "../ports/filetable.h"
#include "../ports/texpool.h"

#define DECL(f) extern "C" REX_FUNC(f);
DECL(sub_822269F0) DECL(sub_82226B70) DECL(sub_82227048) DECL(sub_82227110) DECL(sub_82371AF8) DECL(sub_825B7338)
DECL(sub_825B8688) DECL(sub_825B8B58) DECL(sub_826151C0) DECL(sub_82615228) DECL(sub_82615810) DECL(sub_82616260)
DECL(sub_82616390) DECL(sub_82619FC8) DECL(sub_82621490) DECL(sub_82621B98) DECL(sub_826239D0) DECL(sub_8262B730)
DECL(sub_82755080) DECL(sub_827658F0) DECL(sub_82615138)

#include "gen/texpool.inc"

// the ports
DECL(sub_82619718) DECL(sub_82619A18) DECL(sub_825B7DE8)
// the game's code that makes materials, calling the port of sub_82619A18 as in the game
DECL(sub_82616180) DECL(sub_82619C68) DECL(sub_82619D78) DECL(sub_82621AC8)
DECL(__imp__RtlEnterCriticalSection) DECL(__imp__RtlLeaveCriticalSection)
DECL(__savegprlr_25) DECL(__savegprlr_27) DECL(__restgprlr_25) DECL(__restgprlr_27)
#include "gen/texpool_callers.inc"

using gen_harness::GuestMem;
using gen_harness::NewContext;
namespace tp = hod::texpool;

namespace {

constexpr u32 kGlobals = 0x8291C000, kGlobalsSize = 0x3000;
constexpr u32 kHeap = 0x40000000, kHeapSize = 0x2000000;
constexpr u32 kStack = 0x70000000, kStackSize = 0x10000;
constexpr u32 kNames = 0x60000000;          // the name table's object
constexpr u32 kHashFn = 0x82FF0000;         // the renderer's name hash, [0x8291CF6C]
constexpr u32 kText = kStack + 0x8000;
constexpr u32 kOwn = 2048, kAll = tp::Textures(kOwn, 64 + 768 + 1024 + 1024 + 4 * 1408);

struct World {
  GuestMem m;
  u32 top = kHeap;
  bool no_memory = false, no_textures = false;
  std::set<u32> freed;
  std::map<u32, u32> slots;  // a name's hash -> its entry {.., +4 material, +8 uses, ..}
  World() {
    m.Map(kGlobals, kGlobalsSize);
    m.Map(kHeap, kHeapSize);
    m.Map(kStack, kStackSize);
    m.Map(kNames, 0x1000);
    m.Map(0x821F6000, 0x1000);  // the name of the game's own 1x1 texture (left zero)
    m.W32(0x8291CF6C, kHashFn);
    m.W32(0x8291D9EC, kNames);
    m.W32(0x8291DE98, kNames + 0x800);  // (sub_82632080's first half: another list, empty)
  }
  u8* base() { return m.base(); }
  u32 R(u32 a) { return m.R32(a); }
  u32 Alloc(u32 n) {
    const u32 a = top;
    top += (n + 15) & ~15u;
    if (top > kHeap + kHeapSize) std::printf("FAIL: the test's heap is full\n"), std::abort();
    std::memset(base() + a, 0xCD, n);
    return a;
  }
  u32 Rec(u32 handle) { return R(tp::kPool) + (handle & 0x7FFF) * tp::kRecord; }
  u32 Refs(u32 handle) { return R(Rec(handle) + 112); }
  u32 Free() { return (R(R(tp::kMaterials) + tp::kFree + 8) - R(R(tp::kMaterials) + tp::kFree + 4)) / 4; }
};
World* g_w = nullptr;

u32 Call(void (*f)(PPCContext&, u8*), u32 r3 = 0, u32 r4 = 0, u32 r5 = 0, u32 r6 = 0, u32 r7 = 0) {
  PPCContext c = NewContext(kStack + 0x7F00);
  c.r3.u64 = r3;
  c.r4.u64 = r4;
  c.r5.u64 = r5;
  c.r6.u64 = r6;
  c.r7.u64 = r7;
  for (auto* r : {&c.r24, &c.r29, &c.r31}) r->u64 = 0x3131;
  const u32 sp = c.r1.u32;
  f(c, g_w->base());
  EXPECT(c.r1.u32 == sp && c.r24.u64 == 0x3131 && c.r29.u64 == 0x3131 && c.r31.u64 == 0x3131, "registers not kept");
  return c.r3.u32;
}

u32 Hash(const char* s, size_t n) {
  u32 h = 0x811C9DC5;
  for (size_t i = 0; i < n; i++) h = (h ^ u8(s[i])) * 0x01000193;
  return h;
}
REX_FUNC(FakeHash) { ctx.r3.u64 = Hash(reinterpret_cast<const char*>(base + ctx.r3.u32), ctx.r4.u32); }
PPCFunc* Resolve(u32 a) { return a == kHashFn ? &FakeHash : nullptr; }

// as the loader does (sub_825BCA10): the texture is made, becomes its name's material, its own reference goes
u32 Load(const std::string& name, u32 w = 64, u32 h = 32, void (*named)(PPCContext&, u8*) = &sub_825B7DE8) {
  const u32 texture = Call(sub_82615810, w, h, 1, tp::kFormat);
  std::memcpy(g_w->base() + kText, name.c_str(), name.size() + 1);
  const u32 material = Call(named, texture, kText, 7);
  Call(gen_sub_82616180, texture);
  return material;
}

void Boot(World& w, u32 textures, void (*materials)(PPCContext&, u8*) = &sub_82619718) {
  g_w = &w;
  Call(gen_sub_82615D30, textures);
  Call(materials, textures);
}

// true when the call reads or writes memory that isn't there, as the game's crash
bool Faults(void (*f)(PPCContext&, u8*), u32 r3, u32 r4) {
  PPCContext c = NewContext(kStack + 0x7F00);
  c.r3.u64 = r3;
  c.r4.u64 = r4;
  __try {
    f(c, g_w->base());
  } __except (GetExceptionCode() == EXCEPTION_ACCESS_VIOLATION ? EXCEPTION_EXECUTE_HANDLER : EXCEPTION_CONTINUE_SEARCH) {
    return true;
  }
  return false;
}

}  // namespace

#define FAKE(f) extern "C" REX_FUNC(f)
#define NEVER(f) \
  FAKE(f) { std::printf("FAIL: %s called\n", #f), std::abort(); }
NEVER(sub_822269F0) NEVER(sub_82226B70) NEVER(sub_82227048) NEVER(sub_82227110) NEVER(sub_82371AF8)
NEVER(sub_82621490) NEVER(sub_82621B98) NEVER(sub_827658F0)
#define REAL(f) \
  FAKE(f) { gen_##f(ctx, base); }
REAL(sub_82616180) REAL(sub_82619C68) REAL(sub_82619D78) REAL(sub_82621AC8)
REAL(__savegprlr_25) REAL(__savegprlr_27) REAL(__restgprlr_25) REAL(__restgprlr_27)
FAKE(__imp__RtlEnterCriticalSection) {}  // (of the name table)
FAKE(__imp__RtlLeaveCriticalSection) {}
FAKE(sub_82615138) { gen_sub_82615138(ctx, base); }
FAKE(__imp__sub_82619718) { gen_sub_82619718(ctx, base); }
FAKE(__imp__sub_82619A18) { gen_sub_82619A18(ctx, base); }
FAKE(__imp__sub_825B7DE8) { gen_sub_825B7DE8(ctx, base); }
FAKE(sub_826239D0) {}  // (waits for the GPU and gives released records back: none here)
FAKE(sub_8262B730) { ctx.r3.u64 = g_w->Alloc(ctx.r3.u32); }
FAKE(sub_826151C0) { ctx.r3.u64 = g_w->no_memory ? 0 : g_w->Alloc(ctx.r3.u32); }
FAKE(sub_82615228) { EXPECT(g_w->freed.insert(ctx.r3.u32).second, "block %08X given back twice", ctx.r3.u32); }
FAKE(sub_82755080) { std::memmove(base + ctx.r3.u32, base + ctx.r5.u32, ctx.r6.u32); }  // memmove_s
FAKE(sub_82619FC8) {  // sort [r3, r4) by the materials' first word
  std::vector<u32> v;
  for (u32 a = ctx.r3.u32; a != ctx.r4.u32; a += 4) v.push_back(g_w->R(a));
  std::sort(v.begin(), v.end(), [](u32 a, u32 b) { return g_w->R(a) < g_w->R(b); });
  for (size_t i = 0; i < v.size(); i++) g_w->m.W32(ctx.r3.u32 + u32(i) * 4, v[i]);
}
// a texture: the record from the game's own code, filled as sub_82615698 does
FAKE(sub_82615810) {
  const u32 w = ctx.r3.u32, h = ctx.r4.u32;
  PPCContext c = ctx;
  c.r1.u64 = ctx.r1.u32 - 240;
  const bool none = g_w->no_textures;
  constexpr u32 kPoolLock = 0x8291CF88;  // (the maker holds it: the take opens and closes it when the pool is full)
  EXPECT(g_w->R(kPoolLock) == 0, "the pool's lock was left closed");
  g_w->m.W32(kPoolLock, 1);
  if (!none) gen_sub_826154C8(c, base);
  g_w->m.W32(kPoolLock, 0);
  const u32 rec = none ? 0 : c.r3.u32;
  ctx.r3.u64 = 0;
  if (rec == 0) return;
  static u32 age = 0;
  const u32 handle = 0x70000000 | (++age & 0x1FFF) << 15 | (g_w->R(rec + 96) & 0x7FFF);
  g_w->m.W32(rec, handle);
  g_w->m.W32(rec + 8, w << 16 | h);
  g_w->m.W32(rec + 112, 1);
  g_w->m.W32(rec + 100, g_w->Alloc(16));  // (its picture: one pixel of 0xCDCDCDCD)
  const u32 in_use = 0x8291CF78;          // the list of records in use
  const u32 last = g_w->R(in_use + 4);
  g_w->m.W32(rec + 36, in_use);
  g_w->m.W32(rec + 40, last);
  g_w->m.W32(last, rec + 36);
  g_w->m.W32(in_use + 4, rec + 36);
  ctx.r3.u64 = handle;
}
FAKE(sub_82616260) {
  const u32 h = ctx.r3.u32, out = ctx.r4.u32;
  g_w->m.W32(out, h ? 4 : 0);
  g_w->m.W32(out + 4, h ? g_w->R(g_w->Rec(h) + 100) : 0);
}
FAKE(sub_82616390) {}
// the name table: a map of hash -> entry; +120 of its object is the end
FAKE(sub_825B7338) {
  const char* s = reinterpret_cast<const char*>(base + ctx.r4.u32);
  const size_t n = std::strlen(s);
  base[ctx.r3.u32] = u8(n);
  std::memcpy(base + ctx.r3.u32 + 1, s, n + 1);
}
FAKE(sub_825B8B58) {
  const auto it = g_w->slots.find(g_w->R(ctx.r5.u32));
  g_w->m.W32(ctx.r3.u32, it == g_w->slots.end() ? g_w->R(kNames + 120) : it->second - 16);
}
FAKE(sub_825B8688) {
  u32& e = g_w->slots[g_w->R(ctx.r4.u32)];
  if (e == 0) e = g_w->Alloc(48) + 16;
  ctx.r3.u64 = e;
}

int main() {
  std::setvbuf(stdout, nullptr, _IONBF, 0);
  gen_harness::g_resolve = &Resolve;
  // ---- the size
  EXPECT(kAll == 0x8000 - (64 + 768 + 1024 + 1024 + 4 * 1408) && kAll >= kOwn + hod::filetable::kRecords,
         "every index the others leave, more than the files and the game's own (%u)", kAll);
  EXPECT(tp::Textures(2048, 0x7000) == 0x1000 && tp::Textures(2048, 0x7F00) == 2048, "never past a handle's 15 bits, "
         "never under the game's");
  // ---- the game without the fix: no texture is a crash
  {
    World w;
    Boot(w, kOwn, &gen_sub_82619718);
    EXPECT(Faults(gen_sub_82619A18, 0, 1), "the game's own sub_82619A18 should fault on no texture");
  }
  // ---- a texture that is there: the same bytes as the game's
  {
    World a;
    Boot(a, kOwn);
    const u32 t = Call(sub_82615810, 640, 480);
    World b;
    b.m.CopyFrom(a.m);
    b.top = a.top;
    const u32 ma = Call(sub_82619A18, t, 0x1234);
    g_w = &b;
    const u32 mb = Call(gen_sub_82619A18, t, 0x1234);
    EXPECT(ma == mb && ma != 0, "the same material (%08X, the game's %08X)", ma, mb);
    EXPECT(GuestMem::FirstDiff(a.m, b.m, kGlobals, kGlobalsSize) == 0 && GuestMem::FirstDiff(a.m, b.m, kHeap, 0x200000) == 0,
           "the same memory");
    EXPECT(a.R(ma) == 0x1234 && a.R(ma + 4) == t && a.R(ma + 8) == (640u << 16 | 480), "  name, texture and size");
  }
  // ---- every file has its texture; the next ones get the clear stand-in
  {
    World w;
    Boot(w, kAll);
    tp::g_game_count = kOwn;
    const u32 clear = tp::StandIn(), magenta = w.R(w.R(tp::kGameStandIn) + 4);
    EXPECT(clear != 0 && clear != magenta, "a stand-in of our own");
    EXPECT(w.R(w.R(w.Rec(clear) + 100)) == 0, "  clear");
    EXPECT(w.R(w.R(w.Rec(magenta) + 100)) == 0xFFFF00FF, "  the game's is magenta");
    const u32 files = kAll - w.R(tp::kUsed);
    EXPECT(files >= hod::filetable::kRecords, "room for every file (%u)", files);
    std::set<u32> seen;
    bool own = true;
    for (u32 i = 0; i < files; i++) {
      const u32 m = Load("art/file" + std::to_string(i) + ".dds");
      own &= m != 0 && seen.insert(w.R(m + 4)).second && w.R(m + 8) == (64u << 16 | 32);
    }
    EXPECT(own && tp::LeftOut() == 0, "each file its own texture, none left out (%u)", tp::LeftOut());
    EXPECT(w.R(tp::kUsed) == kAll && tp::Most() == kAll, "the pool is full (%u at the most)", tp::Most());
    const u32 refs = w.Refs(clear);
    std::set<u32> materials;
    bool good = true;
    for (u32 i = 0; i < 3000; i++) {  // (more than there were materials left)
      const u32 m = Load("more/file" + std::to_string(i) + ".dds");
      good &= m != 0 && materials.insert(m).second && w.R(m + 4) == clear && w.R(m + 8) == (1u << 16 | 1);
    }
    EXPECT(good && tp::LeftOut() == 3000, "3000 more: the clear texture, a material of its own each (%u)", tp::LeftOut());
    EXPECT(w.Refs(clear) == refs + 3000, "  a reference each");
    EXPECT(w.Free() >= tp::kLow - 1, "  the materials grew (%u free)", w.Free());
    EXPECT(Load("more/file5.dds") != 0 && w.Refs(clear) == refs + 3000, "a name asked for twice has one material");
    // the stage ends: the materials go, the stand-in stays
    const u32 was_free = w.Free();
    for (u32 m : materials) Call(gen_sub_82619B80, m);
    // (sub_82632080's second half: the released materials give their textures back and are free again)
    Call(gen_sub_82632080);
    EXPECT(w.Refs(clear) == refs && tp::Live(w.base(), clear), "the stand-in stays (%u references)", w.Refs(clear));
    EXPECT(w.Free() == was_free + 3000, "  the materials are free again (%u)", w.Free());
    tp::StageEnd();
    EXPECT(tp::LeftOut() == 0 && tp::Most() == 0, "the next stage counts from 0");
  }
  // ---- no memory for a texture (the pool has room), and a caller without a name
  {
    World w;
    Boot(w, kAll);
    w.no_textures = true;
    const u32 m = Call(sub_82619A18, 0, 0x77);
    EXPECT(m && w.R(m) == 0x77 && w.R(m + 4) == tp::StandIn(), "the clear texture");
    const u32 old = Call(sub_82619A18, 0x70008000 | 5, 0x78);  // a handle whose texture is gone
    EXPECT(old && w.R(old + 4) == tp::StandIn(), "  a stale handle too");
    w.no_textures = false;
    EXPECT(w.R(Load("later.dds") + 8) == (64u << 16 | 32), "the next one with memory is itself");
    tp::StageEnd();
  }
  // ---- no memory for more materials: the free ones are used up, then none, as the game
  {
    World w;
    Boot(w, 200);
    w.no_memory = true;
    const u32 t = Call(sub_82615810, 8, 8), left = w.Free();
    u32 made = 0;
    while (made < 1000 && Call(sub_82619A18, t, made) != 0) ++made;
    EXPECT(made == left, "every free one used (%u of %u)", made, left);
    w.no_memory = false;
    EXPECT(Call(sub_82619A18, t, 5000) != 0, "with memory again they grow");
    EXPECT(w.R(tp::kMaterialLock) == 0, "the lock is open");
  }
  // ---- our stand-in could not be made: the game's
  {
    World w;
    Boot(w, 1);
    EXPECT(tp::StandIn() == 0, "no room for ours");
    const u32 m = Call(sub_82619A18, 0, 9);
    EXPECT(m && w.R(m + 4) == w.R(w.R(tp::kGameStandIn) + 4), "the game's own texture");
    w.m.W32(tp::kGameStandIn, 0);
    EXPECT(Call(sub_82619A18, 0, 9) == 0, "not even that: no material, no crash");
    tp::StageEnd();
  }
  std::printf("%s: textures (%d failures)\n", g_fail ? "FAIL" : "PASS", g_fail);
  return g_fail ? 1 : 0;
}
