// openhod: Shanoa's / Fuma's per-character weapon index (src/hod/chars/modules.h E-3; OPENHOD_CHAR_MODULES.md E-3;
// T-recomp-fork-uuid-char-modules), offline:
//   - the value a port takes for a player (Host::HostValue): a bound character's declared value, else the fallback
//     (unbound, no declaration value, an official character);
//   - the check of a loaded template image against the plain module's words (CheckPort);
//   - the copy-ports (charmod_ports.inc) against the codegen's originals (gen/charmod_fuma.inc, charmod_shanoa.inc):
//     the same memory, registers and calls with the stock values; the declared value where the stock one was;
//   - the five functions of Shanoa's own module (chars/shanoa/dllshanoa.cpp; items/glyphw.h) against the originals:
//     every official weapon the same; a mod's glyph as Lapiste 133 and a mod's plain weapon as Confodere 15, with the
//     weapon's own index in the cast and the voice call. The template copy's three states the same way.
#include <cstdio>
#include <map>
#include <string>
#include <vector>

#include "gen_harness.h"

#include "../chars/modules.h"
#include "../chars/shanoa/shanoa_port.h"

namespace mod = hod::chars::modules;
using hod::ids::Uuid;
using namespace gen_harness;

// ---- the ports and the originals ----

static mod::PortParams g_params;
static u32 g_ctrl_asked = 0;
#define CHARMOD_PORT(t, name) extern "C" REX_FUNC(port_##t##_##name)
#define CHARMOD_PARAMS(t, ctrl) (g_ctrl_asked = (ctrl), g_params)
#define CHARMOD_WEAPON(index) AsWeapon((index), p.value)
// (items/glyphw.h AsIndex for the test's weapons: 0x201 a glyph, 0x202 a plain one, any other its own index)
static u32 AsWeapon(u32 index, u32 plain) { return index == 0x201 ? 133 : index == 0x202 ? plain : index; }
extern "C" REX_FUNC(__savegprlr_29);
extern "C" REX_FUNC(__restgprlr_29);
#include "../chars/charmod_ports.inc"

// Every call a port or an original makes: the callee (an image rva, or a fake vtable word) and its arguments.
struct Call {
  u32 id, r3, r4, r5, r6, r7;
  bool operator==(const Call&) const = default;
};
static std::vector<Call> g_calls;
static u32 g_img = 0;  // the image base the calls are relative to
static u32 g_next = 0;
static void Fake(PPCContext& ctx, u32 id) {
  g_calls.push_back({id, ctx.r3.u32, ctx.r4.u32, ctx.r5.u32, ctx.r6.u32, ctx.r7.u32});
  ctx.r3.u64 = id ^ 0x5A5A0000u;  // (a result the code passes on)
}
static void FakeNext(PPCContext& ctx, uint8_t*) { Fake(ctx, g_next); }
static PPCFunc* ResolveFake(u32 a) {
  g_next = a - g_img < 0x80000 ? a - g_img : a;  // (the image's functions by rva; the fake vtables' words as they are)
  return &FakeNext;
}
// The originals' direct calls (the generated callees, by the plain rva each stands for: charmod_ports.inc)
#define FAKE(name, rva) \
  extern "C" REX_FUNC(name) { Fake(ctx, rva); }
FAKE(sub_8364C148, 0x1C148)
FAKE(sub_8364CCA0, 0x1CCA0)
FAKE(sub_8364C488, 0x1C488)
FAKE(sub_8364BDF0, 0x1BDF0)
FAKE(sub_83259FE0, 0x19F38)
FAKE(sub_8325A340, 0x1A298)
FAKE(sub_8325A668, 0x1A5C0)
FAKE(sub_8325AC90, 0x1ABE8)
FAKE(sub_8325B908, 0x1B888)
FAKE(sub_8325B9B8, 0x1B938)
#include "gen/charmod_fuma.inc"
#include "gen/charmod_shanoa.inc"
// (her own module's ports, chars/shanoa/dllshanoa.cpp)
extern "C" REX_FUNC(sub_83251310);
extern "C" REX_FUNC(sub_832513A8);
extern "C" REX_FUNC(sub_83251680);
extern "C" REX_FUNC(sub_832518D8);
extern "C" REX_FUNC(sub_83251BA0);
extern "C" REX_FUNC(__savegprlr_29) { gen___savegprlr_29(ctx, base); }
extern "C" REX_FUNC(__restgprlr_29) { gen___restgprlr_29(ctx, base); }

static int g_checks = 0;
#define CHECK(c)                                                \
  do {                                                          \
    ++g_checks;                                                 \
    if (!(c)) {                                                 \
      std::printf("FAIL %s:%d: %s\n", __FILE__, __LINE__, #c);  \
      ++g_fail;                                                 \
    }                                                           \
  } while (0)

// ---- the world: a state object S, its ctrl C, the weapon W, an object O, their vtables, the image's data ----

constexpr u32 kStack = 0x70000000, kS = 0x40000000, kC = 0x40001000, kW = 0x40002000, kO = 0x40003000;
constexpr u32 kVtS = 0x40004000, kVtC = 0x40005000, kVtO = 0x40006000;

static void Fw(GuestMem& m, u32 a, float f) {
  u32 v;
  std::memcpy(&v, &f, 4);
  m.W32(a, v);
}

static void Build(GuestMem& m, u32 img, u32 weapon, u32 state, float charge) {
  m.Map(0, 0x10000);  // (a null object's fields read as 0)
  m.Map(kStack - 0x10000, 0x20000);
  m.Map(kS, 0x10000);
  m.Map(img, 0x80000);
  for (u32 k = 0; k < 0x600; k += 4) {  // (three fake vtables: their words name the entry)
    m.W32(kVtS + k, 0xA0000000 + k);
    m.W32(kVtC + k, 0xA1000000 + k);
    m.W32(kVtO + k, 0xA2000000 + k);
  }
  m.W32(kS, kVtS), m.W32(kS + 4, kC), m.W32(kS + 44, kW);
  m.W32(kC, kVtC), m.W32(kC + 184, kO), m.W32(kO, kVtO);
  m.W32(kC + 308, 2);  // (the air mode vt 261 reads)
  m.W32(kC + 312, weapon);
  m.W32(kC + 556, 1), m.W32(kC + 580, 0), m.W32(kC + 608, state), m.W32(kC + 592, 1);
  m.W32(kC + 752, 7);
  Fw(m, kC + 564, 0.05f);
  Fw(m, kW + 840, charge);
  for (u32 k = 0; k < 0x4000; k += 4) Fw(m, img + 0x1000 + k, 0.1f + static_cast<float>(k) * 1e-5f);  // (data)
}

static PPCContext Ctx(u32 r3, u32 r4) {
  PPCContext c = NewContext(kStack);
  c.r3.u64 = r3;
  c.r4.u64 = r4;
  c.lr = 0x82200000;
  for (int i = 13; i <= 31; ++i) (&c.r13)[i - 13].u64 = 0x1300000000ull + i;
  c.fpscr.InitHost();
  return c;
}

static bool SameRegs(const PPCContext& a, const PPCContext& b, std::string* why) {
  for (int i = 0; i <= 31; ++i) {
    const PPCRegister& x = i == 3 ? a.r3 : (i < 3 ? (&a.r0)[i] : (&a.r4)[i - 4]);
    const PPCRegister& y = i == 3 ? b.r3 : (i < 3 ? (&b.r0)[i] : (&b.r4)[i - 4]);
    if (x.u64 != y.u64) return *why = "r" + std::to_string(i), false;
  }
  for (int i = 0; i <= 31; ++i)
    if ((&a.f0)[i].u64 != (&b.f0)[i].u64) return *why = "f" + std::to_string(i), false;
  if (a.lr != b.lr) return *why = "lr", false;
  if (a.ctr.u64 != b.ctr.u64) return *why = "ctr", false;
  if (a.cr0.GetRaw() != b.cr0.GetRaw() || a.cr6.GetRaw() != b.cr6.GetRaw()) return *why = "cr", false;
  return true;
}

using Fn = void (*)(PPCContext&, uint8_t*);

struct Run {
  PPCContext ctx;
  std::vector<Call> calls;
};

static Run RunOne(GuestMem& m, Fn f, u32 img, u32 r3, u32 r4) {
  g_calls.clear();
  g_img = img;
  g_resolve = &ResolveFake;
  Run r{Ctx(r3, r4), {}};
  f(r.ctx, m.base());
  r.calls = g_calls;
  return r;
}

// The port and the original on the same world with the stock values: the same in everything.
static void Same(const char* what, Fn gen, Fn port, u32 img, u32 stock, bool vt261, u32 weapon, u32 state,
                 float charge) {
  GuestMem a, b;
  Build(a, img, weapon, state, charge);
  Build(b, img, weapon, state, charge);
  const u32 r3 = vt261 ? kC : kS, r4 = vt261 ? weapon : 0;
  const Run ra = RunOne(a, gen, img, r3, r4);
  g_params = {img, stock, false, 0};
  g_ctrl_asked = 0;
  const Run rb = RunOne(b, port, img, r3, r4);
  std::string why;
  EXPECT(SameRegs(ra.ctx, rb.ctx, &why), "%s weapon %u state %u: register %s differs", what, weapon, state,
         why.c_str());
  EXPECT(ra.calls == rb.calls, "%s weapon %u state %u: the calls differ (%zu / %zu)", what, weapon, state,
         ra.calls.size(), rb.calls.size());
  for (u32 at : {kS, kStack - 0x10000u, img})
    EXPECT(GuestMem::FirstDiff(a, b, at, at == img ? 0x80000u : 0x10000u) == 0, "%s weapon %u state %u: memory differs",
           what, weapon, state);
  EXPECT(g_ctrl_asked == kC, "%s: the port asked for ctrl %08X", what, g_ctrl_asked);
  ++g_checks;
}

// ---- value selection ----

static Uuid U(const char* text) {
  Uuid u;
  hod::ids::Parse(text, &u);
  return u;
}
static const Uuid kA = U("1a2b3c4d-0000-4000-8000-000000000001"), kB = U("00ab00cd-0000-4000-8000-000000000002");
static bool UuidOf(uint32_t run, Uuid* out) {
  if (run == 40) return *out = kA, true;
  if (run == 41) return *out = kB, true;
  return false;  // (official ids, unknown runs)
}

static void TestValues() {
  mod::Host h;
  mod::Host::HostValues v;
  v[kA]["weapon_index"] = 0x9C;
  v[kA]["whip_sprite"] = 0x1C;
  v[kB]["whip_sprite"] = 3;  // (no weapon index)
  h.SetHostValues(v);
  h.Bind(0x1000, 40), h.Bind(0x2000, 41), h.Bind(0x3000, 6);  // (6: Shanoa, official)
  CHECK(h.HostValue(0x1000, "weapon_index", 15, &UuidOf) == 0x9C);  // bound, declared
  CHECK(h.HostValue(0x1000, "whip_sprite", 0, &UuidOf) == 0x1C);
  CHECK(h.HostValue(0x2000, "weapon_index", 15, &UuidOf) == 15);   // bound, no value: the image's
  CHECK(h.HostValue(0x3000, "weapon_index", 144, &UuidOf) == 144);  // an official character
  CHECK(h.HostValue(0x4000, "weapon_index", 15, &UuidOf) == 15);   // unbound
  CHECK(h.HostValue(0, "weapon_index", 15, &UuidOf) == 15);
  CHECK(h.HostValue(0x1000, "weapon_index", 15, nullptr) == 15);
  CHECK(h.HostValue(0x1000, "other", 7, &UuidOf) == 7);
  h.SetPending(40);  // (inside the player constructor: a ctrl not bound yet is the pending character)
  CHECK(h.HostValue(0x4000, "weapon_index", 15, &UuidOf) == 0x9C);
  CHECK(h.HostValue(0x2000, "weapon_index", 15, &UuidOf) == 15);  // (a bound one stays its own)
  h.SetPending(0);
  h.Unbind(0x1000);
  CHECK(h.HostValue(0x1000, "weapon_index", 15, &UuidOf) == 15);
  h.Bind(0x1000, 40);
  h.SetHostValues({});
  CHECK(h.HostValue(0x1000, "weapon_index", 15, &UuidOf) == 15);
  h.SetHostValues(v);
  h.Reset();
  CHECK(h.HostValue(0x1000, "weapon_index", 15, &UuidOf) == 15);
}

// ---- the image check ----

static std::map<u32, u32> g_words;
static u32 Read(u32 a, void*) {
  const auto it = g_words.find(a);
  return it == g_words.end() ? 0 : it->second;
}

// The ports' defs over made-up code: the game's own words are not in our source, only their sum.
static u32 Code(const mod::PortDef& d, u32 k) { return 0x60000000u + d.rva * 7 + k * 0x10003; }
static const std::vector<mod::PortDef>& Defs() {
  static const std::vector<mod::PortDef> defs = [] {
    size_t n = 0;
    const mod::PortDef* real = mod::PortDefs(&n);
    std::vector<mod::PortDef> out(real, real + n);
    for (mod::PortDef& d : out) {
      d.sum = mod::kPortSumStart;
      for (u32 k = 0, next = 0; k < d.count; ++k) {
        if (next < d.word_count && d.words[next].index == k) ++next;
        else d.sum = mod::PortSum(d.sum, Code(d, k));
      }
    }
    return out;
  }();
  return defs;
}

// The words a template image at `img` holds for the defs of `tmpl`: compares `imm`, the word patches made or not.
static void Image(const char* tmpl, u32 img, u32 imm, bool patched, bool move_lis = true) {
  g_words.clear();
  const auto& defs = Defs();
  for (size_t i = 0; i < defs.size(); ++i) {
    if (std::string(defs[i].tmpl) != tmpl) continue;
    for (u32 k = 0; k < defs[i].count; ++k) g_words[img + defs[i].rva + 4 * k] = Code(defs[i], k);
    for (u32 k = 0; k < defs[i].word_count; ++k) {
      const mod::PortWord& w = defs[i].words[k];
      u32 x = w.word;
      if (w.kind == mod::kPortImm) x = (x & 0xFFFF0000) | imm;
      if (w.kind == mod::kPortWord && patched) x = w.alt;
      if (w.kind == mod::kPortLis && move_lis) x = (x & 0xFFFF0000) | (((x & 0xFFFF) - (defs[i].plain_base >> 16) + (img >> 16)) & 0xFFFF);
      g_words[img + defs[i].rva + 4 * w.index] = x;
    }
  }
}

static bool CheckAll(const char* tmpl, u32 img, mod::PortImage* f, std::string* why) {
  const auto& defs = Defs();
  *f = {};
  for (size_t i = 0; i < defs.size(); ++i)
    if (std::string(defs[i].tmpl) == tmpl && !mod::CheckPort(defs[i], img, &Read, nullptr, f, why)) return false;
  return true;
}

static void TestCheck() {
  size_t n = 0;
  const mod::PortDef* defs = mod::PortDefs(&n);
  CHECK(n == 7);
  CHECK(mod::PortTemplateIndex("fuma") == mod::kPort_fuma && mod::PortTemplateIndex("shanoa") == mod::kPort_shanoa);
  CHECK(mod::PortTemplateIndex("simon") == -1);
  for (size_t i = 0; i < n; ++i) {
    u32 imms = 0;
    for (u32 k = 0; k < defs[i].word_count; ++k) {
      imms += defs[i].words[k].kind == mod::kPortImm;
      CHECK(defs[i].words[k].index < defs[i].count && (!k || defs[i].words[k - 1].index < defs[i].words[k].index));
    }
    CHECK(defs[i].sum != 0 && defs[i].sum != Defs()[i].sum);
    CHECK(imms >= 1 && imms <= 2);  // (every port holds the compares it was made for)
  }
  CHECK(mod::PortSum(mod::kPortSumStart, 0x01020304) == 0xBE7A5E775165785Dull);  // (as gen_charmod_ports.py word_sum)
  mod::PortImage f;
  std::string why;
  const u32 img = 0x836C0000;
  Image("fuma", img, 144, true);
  CHECK(CheckAll("fuma", img, &f, &why) && f.img == img && f.imm == 144 && f.wave_li && f.wave == 144);
  Image("fuma", img, 144, false);  // (a stock image: the request loads the index)
  CHECK(CheckAll("fuma", img, &f, &why) && !f.wave_li);
  Image("fuma", img, 0x9C, true);  // (one value every character on the image shares, baked in by the tools)
  CHECK(CheckAll("fuma", img, &f, &why) && f.imm == 0x9C);
  Image("shanoa", 0x89380000, 15, false);
  CHECK(CheckAll("shanoa", 0x89380000, &f, &why) && f.imm == 15 && !f.has_word && f.img == 0x89380000);
  // refusals
  Image("fuma", img, 144, true);
  g_words[img + 0x1149C] = 0x2B0A009C;  // (one compare differs from the others)
  CHECK(!CheckAll("fuma", img, &f, &why) && why.find("hold") != std::string::npos);
  Image("fuma", img, 144, true);
  g_words[img + 0x11704] = 0x808B0138;  // (a word patch made at some places only)
  CHECK(!CheckAll("fuma", img, &f, &why));
  Image("shanoa", img, 15, false);
  g_words[img + 0x117B8] = 0x2B040088;  // (other code: e.g. title update 2's)
  CHECK(!CheckAll("shanoa", img, &f, &why) && why.find("code is not the plain module's") != std::string::npos);
  Image("fuma", img, 144, true, false);  // (the lis words not moved with the image)
  CHECK(!CheckAll("fuma", img, &f, &why) && why.find("not the plain module's") != std::string::npos);
  Image("fuma", 0x83630000, 144, true, false);  // (at the plain base they are the plain words)
  CHECK(CheckAll("fuma", 0x83630000, &f, &why));
  Image("fuma", img, 144, true);
  CHECK(!CheckAll("fuma", img + 0x1000, &f, &why));  // (not 64 KiB aligned)
}

// ---- the ports against the originals ----

static void TestPorts() {
  // Fuma (the generated module is the plain one, base 0x83630000)
  const u32 fb = 0x83630000;
  for (u32 w : {0u, 144u, 145u, 0x9Cu}) {
    for (float ch : {0.0f, 0.5f}) {
      Same("fuma st23", &gen_sub_83641438, &port_fuma_st23, fb, 144, false, w, 0, ch);
      Same("fuma st24", &gen_sub_83641668, &port_fuma_st24, fb, 144, false, w, 0, ch);
      Same("fuma st25", &gen_sub_83641810, &port_fuma_st25, fb, 144, false, w, 0, ch);
    }
    Same("fuma vt261", &gen_sub_836412F0, &port_fuma_vt261, fb, 144, true, w, 0, 0.0f);
  }
  // Shanoa (the generated module is title update 2's: it also counts weapons 137-138, which the plain image doesn't;
  // the same for every other index)
  const u32 sb = 0x83240000;
  for (u32 w : {0u, 15u, 0x50u, 121u, 132u, 133u, 134u}) {
    for (u32 st : {0u, 1u, 2u, 3u, 6u}) {
      Same("shanoa st23", &gen_sub_83251680, &port_shanoa_st23, sb, 15, false, w, st, 0.0f);
      Same("shanoa st24", &gen_sub_832518D8, &port_shanoa_st24, sb, 15, false, w, st, 0.0f);
      Same("shanoa st25", &gen_sub_83251BA0, &port_shanoa_st25, sb, 15, false, w, st, 0.0f);
    }
  }
  // the character's value in the compares, at another image base
  const u32 img = 0x836C0000;
  {  // Fuma state 23 with a package weapon 0x9C and the template's li r4,144: the wave is requested (144)
    GuestMem m;
    Build(m, img, 0x9C, 0, 0.5f);
    g_params = {img, 0x9C, true, 144};
    const Run r = RunOne(m, &port_fuma_st23, img, kS, 0);
    CHECK(r.calls.size() == 2 && r.calls[0].id == 0x1C148 && r.calls[1].id == 0x1CCA0 && r.calls[1].r4 == 144 &&
          r.calls[1].r5 == 1 && r.calls[1].r6 == 7);
    CHECK(m.R8(kW + 844) == 1);
    GuestMem m2;
    Build(m2, img, 0x9C, 0, 0.5f);
    g_params = {img, 144, true, 144};  // (the stock index: the package weapon doesn't fire it)
    const Run r2 = RunOne(m2, &port_fuma_st23, img, kS, 0);
    CHECK(r2.calls.size() == 1 && r2.calls[0].id == 0x1C148 && m2.R8(kW + 844) == 0);
    // its first data read is the image's (lfs f0,0x1C94(r11) at the image moved to img), stored at S+40
    CHECK(m.R32(kS + 40) == m.R32(img + 0x1C94));
  }
  {  // Fuma vt 261: the weapon object asks with the package index
    GuestMem m;
    Build(m, img, 0, 0, 0.0f);
    g_params = {img, 0x9C, true, 144};
    CHECK(RunOne(m, &port_fuma_vt261, img, kC, 0x9C).ctx.r3.u32 == 1);  // (ctrl+308 2 -> 1)
    m.W32(kC + 308, 1);
    CHECK(RunOne(m, &port_fuma_vt261, img, kC, 0x9C).ctx.r3.u32 == 2);  // (ctrl+308 1 -> 2)
    CHECK(RunOne(m, &port_fuma_vt261, img, kC, 144).ctx.r3.u32 == 0);   // (Getsu's sword: no wave on this host)
  }
  {  // Shanoa state 23, standing (state 1): the character's index gives Confodere's motions 115/119
    GuestMem m;
    Build(m, img, 0xA0, 1, 0.0f);
    g_params = {img, 0xA0, false, 0};
    const Run r = RunOne(m, &port_shanoa_st23, img, kS, 0);
    bool rapier = false;
    for (const Call& c : r.calls) rapier |= c.id == 0xA0000014 && c.r4 == 115 && c.r5 == 119;
    CHECK(rapier);
    GuestMem m2;
    Build(m2, img, 0xA0, 1, 0.0f);
    g_params = {img, 15, false, 0};  // (the stock 15: the generic motion 79)
    const Run r2 = RunOne(m2, &port_shanoa_st23, img, kS, 0);
    bool generic = false;
    for (const Call& c : r2.calls) generic |= c.id == 0xA0000014 && c.r4 == 79 && c.r5 == 0;
    CHECK(generic);
  }
  for (u32 st : {0u, 1u}) {  // Shanoa states 24 and 25 (their four compares)
    for (Fn fn : {static_cast<Fn>(&port_shanoa_st24), static_cast<Fn>(&port_shanoa_st25)}) {
      GuestMem m, m2;
      Build(m, img, 0xA0, st, 0.0f);
      Build(m2, img, 0xA0, st, 0.0f);
      g_params = {img, 0xA0, false, 0};
      const Run r = RunOne(m, fn, img, kS, 0);
      g_params = {img, 15, false, 0};
      const Run r2 = RunOne(m2, fn, img, kS, 0);
      u32 a = 0, b = 0;
      for (const Call& c : r.calls) a = c.id == 0xA0000014 ? c.r4 : a;
      for (const Call& c : r2.calls) b = c.id == 0xA0000014 ? c.r4 : b;
      CHECK(a != 0 && b != 0 && a != b);  // (the character's index picks Confodere's motion, the stock one doesn't)
    }
  }
}

// ---- Shanoa's weapons: her own module's five functions, and a mod's weapon in both ----

constexpr u32 kModGlyph = 0x201, kModPlain = 0x202;  // (AsWeapon's two)
constexpr u32 kCast = 0x1ABE8, kVoice = 0xA1000000 + 1116;

static u32 OwnAs(u32 index) { return AsWeapon(index, 15); }

// A state's enter with a mod's weapon `mod` does what the original does with `as`, but every call carries `mod`.
static void AsStock(const char* what, Fn port, Fn gen, u32 mod, u32 as, u32 state) {
  const u32 sb = 0x83240000;
  GuestMem a, b;
  Build(a, sb, as, state, 0.0f);
  Build(b, sb, mod, state, 0.0f);
  const Run ra = RunOne(a, gen, sb, kS, 0);
  g_params = {sb, 15, false, 0};
  Run rb = RunOne(b, port, sb, kS, 0);
  bool cast = false, own = true;
  for (Call& c : rb.calls) {
    if (c.id == kCast) cast = true, own = own && c.r4 == mod;
    if (c.id == kVoice) own = own && c.r5 == mod;
    for (u32* r : {&c.r3, &c.r4, &c.r5, &c.r6, &c.r7})
      if (*r == mod) *r = as;
  }
  EXPECT(own, "%s weapon %X state %u: a cast or a voice call without the weapon's own index", what, mod, state);
  EXPECT(ra.calls == rb.calls, "%s weapon %X state %u: not the calls of %u", what, mod, state, as);
  if (state <= 1) EXPECT(cast == (mod == kModGlyph), "%s weapon %X state %u: cast %d", what, mod, state, cast);
  b.W32(kC + 312, as);
  EXPECT(GuestMem::FirstDiff(a, b, kS, 0x10000) == 0, "%s weapon %X state %u: not the memory of %u", what, mod, state,
         as);
  ++g_checks;
}

static PPCContext Small(Fn f, u32 r4, u32 r5) {
  GuestMem m;
  m.Map(kStack - 0x10000, 0x20000);
  PPCContext c = Ctx(kC, r4);
  c.r5.u64 = r5;
  f(c, m.base());
  return c;
}

static void TestOwnModule() {
  openhod_shanoa::g_test_as = &OwnAs;
  const u32 sb = 0x83240000;
  struct {
    const char* name;
    Fn gen, own, copy;
  } const states[3] = {{"st23", &gen_sub_83251680, &sub_83251680, &port_shanoa_st23},
                       {"st24", &gen_sub_832518D8, &sub_832518D8, &port_shanoa_st24},
                       {"st25", &gen_sub_83251BA0, &sub_83251BA0, &port_shanoa_st25}};
  for (const auto& s : states) {
    for (u32 st : {0u, 1u, 2u, 3u, 6u}) {
      for (u32 w = 0; w < 145; ++w) {  // every official weapon
        GuestMem a, b;
        Build(a, sb, w, st, 0.0f);
        Build(b, sb, w, st, 0.0f);
        const Run ra = RunOne(a, s.gen, sb, kS, 0), rb = RunOne(b, s.own, sb, kS, 0);
        std::string why;
        EXPECT(SameRegs(ra.ctx, rb.ctx, &why), "own %s weapon %u state %u: register %s differs", s.name, w, st,
               why.c_str());
        EXPECT(ra.calls == rb.calls, "own %s weapon %u state %u: the calls differ", s.name, w, st);
        EXPECT(GuestMem::FirstDiff(a, b, kS, 0x10000) == 0, "own %s weapon %u state %u: memory differs", s.name, w, st);
        ++g_checks;
      }
      for (Fn port : {s.own, s.copy}) {
        AsStock(s.name, port, s.gen, kModGlyph, 133, st);
        AsStock(s.name, port, s.gen, kModPlain, 15, st);
      }
    }
  }
  for (u32 w = 0; w < 145; ++w) {
    std::string why;
    CHECK(SameRegs(Small(&gen_sub_83251310, w, 0), Small(&sub_83251310, w, 0), &why));
    for (u32 kind = 0; kind < 8; ++kind)
      CHECK(SameRegs(Small(&gen_sub_832513A8, kind, w), Small(&sub_832513A8, kind, w), &why));
  }
  CHECK(Small(&sub_83251310, 15, 0).r3.u32 == 1 && Small(&sub_83251310, 133, 0).r3.u32 == 0);
  CHECK(Small(&sub_83251310, kModGlyph, 0).r3.u32 == 0);  // no swing
  CHECK(Small(&sub_83251310, kModPlain, 0).r3.u32 == 1);  // a melee hit box
  CHECK(Small(&sub_832513A8, 1, 133).r3.u32 == 30 && Small(&sub_832513A8, 1, 134).r3.u32 == 31);
  CHECK(Small(&sub_832513A8, 1, kModGlyph).r3.u32 == 30);
  CHECK(Small(&sub_832513A8, 1, kModPlain).r3.u32 == Small(&gen_sub_832513A8, 1, 15).r3.u32);
  // a cast kind that isn't a weapon's: r5 is no weapon index and stays
  CHECK(Small(&sub_832513A8, 6, kModGlyph).r5.u32 == kModGlyph);
  openhod_shanoa::g_test_as = nullptr;
}

int main() {
  TestValues();
  TestCheck();
  TestPorts();
  TestOwnModule();
  std::printf("test_charmod_ports: %d checks, %d failed\n", g_checks, g_fail);
  return g_fail ? 1 : 0;
}
