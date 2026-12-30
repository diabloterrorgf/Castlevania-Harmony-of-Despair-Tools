// openhod: the setting "Character voices" (src/hod/ports/voices.h, voices.cpp): the hooks around fakes of the game's two play
// functions, on guest memory with the sound engine's slots, a bank list and a sound bank in the game's own form.
//
// test_voices.exe [folder]: with a folder of the game's .xsb files, also prints for each how many of its cues have the
// distance block (HoD Tools' hodlib/xact.py says the same).
#include "gen_harness.h"

#include <cmath>
#include <filesystem>
#include <fstream>
#include <iterator>
#include <string>
#include <vector>

#include "../ports/soundcues.h"
#include "../ports/voices.h"

using gen_harness::GuestMem;
using gen_harness::NewContext;
namespace v = hod::voices;
namespace sc = hod::soundcues;

extern "C" REX_FUNC(port_sub_82453960);
extern "C" REX_FUNC(port_sub_82239218);

namespace {

int g_failed = 0, g_checks = 0;
void Check(bool ok, const char* what) {
  ++g_checks;
  if (!ok) ++g_failed, std::printf("FAIL %s\n", what);
}

constexpr u32 kStack = 0x70000000, kSlots = 0x40000000, kBankList = 0x40100000, kBank = 0x40110000, kFile = 0x40120000,
              kWho = 0x40200000, kNameAt = 0x40210000;
GuestMem* g_m = nullptr;
int g_held[2] = {0, 0}, g_locked = 0, g_loader = 0;
bool g_busy = false;    // the loader is at work
u32 g_name = 0;         // the name the game was told to play
u32 g_next = 0;         // the handle the fake play gives (0xFFFFFFFF: none)
bool g_quiet = false;   // the character has no such line: the handle stays
struct Order {
  std::string name;     // "volume"
  u32 handle;
  float value;
};
struct Place {
  int x, y;
  bool operator==(const Place&) const = default;
};
std::vector<Place> g_at;  // where the game was told to play
std::vector<Order> g_orders;

u32 Bits(float f) {
  u32 u;
  std::memcpy(&u, &f, 4);
  return u;
}
void Text(u32 at, const std::string& s) { std::memcpy(g_m->base() + at, s.c_str(), s.size() + 1); }

// a bank as HoD Tools and the game's makers write it: simple cues, then complex ones, each on a sound of its own
struct Line {
  std::string name;
  u8 flags;             // the sound's (2: the distance block)
  bool complex = false;
  u16 category = 24;    // (Player1)
};
std::vector<u8> Bank(const std::vector<Line>& lines) {
  std::vector<u8> b(202);
  const auto put = [&](size_t at, u32 v, int n) {
    if (b.size() < at + n) b.resize(at + n);
    for (int i = 0; i < n; ++i) b[at + i] = static_cast<u8>(v >> 8 * (n - 1 - i));
  };
  std::vector<Line> in_order;
  for (const auto& l : lines) if (!l.complex) in_order.push_back(l);
  const u32 simple = static_cast<u32>(in_order.size());
  for (const auto& l : lines) if (l.complex) in_order.push_back(l);
  const u32 n = static_cast<u32>(in_order.size());
  std::vector<u32> sound;
  for (const auto& l : in_order) {
    sound.push_back(static_cast<u32>(b.size()));
    b.push_back(l.flags), b.push_back(static_cast<u8>(l.category >> 8)), b.push_back(static_cast<u8>(l.category));
    b.resize(b.size() + 9 + (l.flags & 2 ? 23 : 0));
  }
  const u32 cues = static_cast<u32>(b.size()), complex = cues + 5 * simple, index = complex + 15 * (n - simple);
  for (u32 i = 0; i < n; ++i) {
    const u32 at = i < simple ? cues + 5 * i : complex + 15 * (i - simple);
    put(at, 4, 1), put(at + 1, sound[i], 4);
  }
  u32 text = index + 6 * n;
  for (u32 i = 0; i < n; ++i) {
    put(index + 6 * i, text, 4), put(index + 6 * i + 4, 0xFFFF, 2);
    b.resize(text);
    for (const char c : in_order[i].name) b.push_back(static_cast<u8>(c));
    b.push_back(0);
    text = static_cast<u32>(b.size());
  }
  put(0, 0x4B424453, 4), put(0x13, simple, 2), put(0x15, n - simple, 2), put(0x19, n, 2);
  put(0x22, simple ? cues : 0xFFFFFFFF, 4), put(0x26, n > simple ? complex : 0xFFFFFFFF, 4), put(0x42, index, 4);
  return b;
}

void Slot(u32 slot, u32 generation, const std::string& cue) {
  const u32 at = kSlots + slot * sc::kSlotBytes;
  g_m->W32(at + 4, generation << 16);
  Text(at + 6, cue);
}

// A character at (x, y) says `cue`: the orders that came after the game's own play.
std::vector<Order> Say(const std::string& cue, float x, float y) {
  static u32 generation = 0;
  const u32 slot = 5;
  Slot(slot, ++generation, cue);
  g_next = generation << 16 | slot;
  g_m->W32(kWho + 0x8EC, Bits(x)), g_m->W32(kWho + 0x8F0, Bits(y));
  g_orders.clear(), g_at.clear();
  PPCContext c = NewContext(kStack + 0xF000);
  c.r3.u64 = kWho, c.r4.u64 = 3, c.r31.u64 = 77;
  const u32 sp = c.r1.u32;
  port_sub_82453960(c, g_m->base());
  Check(c.r1.u32 == sp && c.r31.u64 == 77 && g_held[0] == 0 && g_held[1] == 0, "the stack and the locks are as before");
  return g_orders;
}
Place Script(const std::string& cue, int x = 5000, int y = 500) {
  Slot(9, 3, cue);
  g_next = 3u << 16 | 9;
  Text(kNameAt, cue);
  g_orders.clear(), g_at.clear(), g_locked = 0;
  PPCContext c = NewContext(kStack + 0xF000);
  c.r3.u64 = kNameAt, c.r4.s64 = x, c.r5.s64 = y, c.r6.u64 = 1;
  port_sub_82239218(c, g_m->base());
  Check(c.r3.u32 == g_next && c.r6.u64 == 1 && g_orders.empty() && g_at.size() == 1 && g_loader == 0 && g_name == kNameAt,
        "hod.sound's play still gets its name and gives its handle, with no lock held");
  return g_at.at(0);
}
bool Volume(const std::vector<Order>& o, float gain) {
  return o.size() == 1 && o[0].name == "volume" && o[0].handle == g_next && std::fabs(o[0].value - gain) < 0.002f;
}
// "everywhere": a character at (x, y) is heard from there, with no order after the game's own
bool Heard(const std::string& cue, float x, float y, Place from) { return Say(cue, x, y).empty() && g_at == std::vector<Place>{from}; }

void Rules() {
  using v::ToEverybody;
  for (const char* s : {"CHAT_01", "CHAT_09", "HAMR", "HAMR2", "YOKO", "SUBTITLE", "SUBTITLE1", "TITLE", "ANSWER_WAZA", "START_WAZA", "SELECT"})
    Check(ToEverybody(s), s);
  for (const char* s : {"ATK1", "DAM4", "WAZA12", "OUT1", "CONDITION", "REVIV_TO", "CHAT_1", "CHATTER", "SOMA12", "", "1"})
    Check(!ToEverybody(s), s);
  Check(v::Split("VX_SOM4_ATK1").tag == "SOM4" && v::Split("VXJ_SOM_REVIV_TO").line == "REVIV_TO", "a cue's name in its parts");
  for (const char* s : {"SE_PL_JUMP1", "VX_", "VX__A", "VX_SOM_", "VX_SOM", "", "VXJ_"}) Check(v::Split(s).line.empty(), s);
  Check(v::ModTag("CBA2008951") && v::ModTag("CBA200895") && !v::ModTag("CIM1") && !v::ModTag("CBA20089512") && !v::ModTag("CBA20089X"),
        "a mod character's tag");
  Check(v::ScriptTag("K0123ABCD") && !v::ScriptTag("K0123ABC") && !v::ScriptTag("KOK1"), "the tag of a script's own bank");
  Check(v::ChoiceOf("local") == v::Choice::kLocal && v::ChoiceOf("everywhere") == v::Choice::kEverywhere &&
            v::ChoiceOf("default") == v::Choice::kDefault && v::ChoiceOf("x") == v::Choice::kDefault, "the setting's words");
  for (u32 zoom = 7; zoom <= 11; ++zoom) {
    Check(v::Gain(zoom, 0) == 1 && v::Gain(zoom, -5) == 1, "close by: as loud as it is");
    float last = 1;
    for (float d = 0; d < 6000; d += 7) {
      const float g = v::Gain(zoom, d);
      if (g > last + 1e-6f || g < 0) Check(false, "a curve goes up");
      last = g;
    }
    Check(zoom == 11 ? last > 0.6f : last == 0, "far away: silent, in full-screen view with Play All SFX still heard");
  }
  // the game's own numbers: the curve at sqrt(d^2 + depth^2), less what it takes close by
  Check(std::fabs(v::FadeDb(8, 500) + 8.51f) < 0.02f && std::fabs(v::FadeDb(8, 415.33f) + 3.10f) < 0.02f && v::FadeDb(8, 1600) < -90,
        "the curve of zoom Normal, 500 px deep");
  Check(v::FadeDb(7, 190) == 0 && v::FadeDb(9, 1000) < -4.5f && v::FadeDb(9, 1000) > -4.6f && v::FadeDb(10, 600) == 0, "the other zooms' depths");
  for (int a = 0; a < 360; a += 5) {
    const int x = 1000 + int(4000 * std::cos(a * 0.01745f)), y = -500 + int(4000 * std::sin(a * 0.01745f));
    const v::Spot s = v::Beside(x, y, 1000, -500);
    const float away = std::hypot(s.x - 1000.0f, s.y + 500.0f), turn = std::atan2(s.y + 500.0f, s.x - 1000.0f) - std::atan2(y + 500.0f, x - 1000.0f);
    Check(away <= 201.5f && away > 198 && std::fabs(std::remainder(turn, 6.2831853f)) < 0.02f, "beside the listener, on the same side");
    for (u32 zoom = 7; zoom <= 11; ++zoom) Check(v::FadeDb(zoom, away) > -1, "and as loud as close by");
  }
  const v::Spot by = v::Beside(1100, 600, 1000, 500), odd = v::Beside(7, 8, NAN, 0);
  Check(by.x == 1100 && by.y == 600 && odd.x == 7 && odd.y == 8, "close by, or no listener: its own place");
  Check(v::Gain(0, 5000) == 1 && v::Gain(12, 5000) == 1 && v::Gain(8, NAN) == 1, "no zoom, no place: left alone");
}

void Hooks() {
  const std::vector<u8> bank = Bank({{"VX_YOK2_ATK1", 0}, {"VX_YOK2_CHAT_01", 0}, {"VX_SOM2_ATK1", 2}, {"VX_YOK2_DAM1", 0, true},
                                     {"VX_CBA2008951_ATK1", 0}, {"VX_YOK2_ATK", 2},
                                     {"VX_NAT_S418", 2, false, 23}, {"VX_NAT_S101", 2, false, 9}, {"VXJ_MOD_CRY", 2, false, 23},
                                     {"VX_DRA_CHANGE1", 2, false, 21}, {"VX_EN_CERB_HOWL", 2, false, 7}, {"SE_VOICE", 2, false, 23}});
  std::memcpy(g_m->base() + kFile, bank.data(), bank.size());
  constexpr float kHere = 1000, kFar = 1000 + 500, kGone = 1000 + 4000;  // (the listener stands at 1000, 500)

  v::SetChoice("default");
  for (const char* cue : {"VX_YOK2_ATK1", "VX_SOM2_ATK1", "VX_YOK2_CHAT_01"})
    Check(Heard(cue, kGone, 500, {5000, 500}), "default: the game's own play, nothing else");
  Check(Script("VX_K0123ABCD_ROAR") == Place{5000, 500}, "default: nothing for a script's line");

  v::SetChoice("local");
  Check(Volume(Say("VX_YOK2_ATK1", kFar, 500), std::pow(10.0f, -8.51f / 20.0f)), "local: a line without the block, 500 px away: -8.5 dB");
  Check(Volume(Say("VX_YOK2_ATK1", kGone, 500), 0), "local: far away: silent");
  Check(Volume(Say("VX_YOK2_ATK1", 1000, 500 - 4000), 0), "local: up counts as well");
  Check(Say("VX_YOK2_ATK1", kHere, 500).empty(), "local: close by nothing is changed");
  Check(Volume(Say("VX_YOK2_DAM1", kGone, 500), 0), "local: a complex cue");
  Check(Say("VX_SOM2_ATK1", kGone, 500).empty() && Say("VX_YOK2_ATK", kGone, 500).empty(), "local: a line with the block goes by it");
  Check(Say("VX_YOK2_CHAT_01", kGone, 500).empty(), "local: chat stays for everybody");
  Check(Say("VX_CBA2008951_ATK1", kGone, 500).empty(), "local: a mod's line its author wants everybody to hear");
  Check(Say("VX_YOK2_NONE", kGone, 500).empty(), "local: a cue in no bank");
  Check(Script("VX_K0123ABCD_ROAR") == Place{5000, 500}, "local: nothing for a script's line");
  Check(Say("VX_YOK2_ATK1", kFar, 500).size() == 1 && g_at == std::vector<Place>{{1500, 500}}, "local: played at its own place");
  g_m->W32(0x8291CB80, 11);
  Check(Volume(Say("VX_YOK2_ATK1", kGone, 500), std::pow(10.0f, -3 / 20.0f)), "local, full-screen view with Play All SFX: still heard");
  g_m->W32(0x8291CB80, 10);
  Check(Volume(Say("VX_YOK2_ATK1", 1000 + 4600, 500), 0), "local, full-screen view without it: silent far away");
  g_m->W32(0x8291CB80, 8);

  v::SetChoice("everywhere");
  for (const char* cue : {"VX_SOM2_ATK1", "VX_YOK2_ATK1", "VX_SOM2_START_WAZA", "VX_CBA2008951_ATK1"})
    Check(Heard(cue, kGone, 500, {1200, 500}) && Heard(cue, -3000, 500, {800, 500}), "everywhere: heard from close by, on its side");
  Check(Heard("VX_SOM2_ATK1", 1100, 550, {1100, 550}), "everywhere: close by at its own place");
  Check(Script("VX_K0123ABCD_ROAR") == Place{1200, 500}, "everywhere: a mod character's line from its script");
  Check(Script("VX_NAT_S418") == Place{1200, 500} && Script("VX_YOK2_ATK1") == Place{1200, 500}, "everywhere: a script's cue in the players' voices");
  Check(Script("VX_MOD_CRY") == Place{1200, 500}, "everywhere: only the other language's bank is loaded");
  for (const char* cue : {"VX_NAT_S101", "VX_DRA_CHANGE1", "VX_EN_CERB_HOWL", "SE_VOICE", "SE_PL_JUMP1", "VX_NONE_ATK1"})
    Check(Script(cue) == Place{5000, 500}, "everywhere: effects, bosses, enemies and cues in no bank are left alone");
  Check((Script("SE_PL_JUMP1"), g_locked == 0), "everywhere: no lock for an effect");
  g_busy = true;
  Check(Script("VX_NAT_S418") == Place{5000, 500}, "everywhere: the loader is at work: its own place");
  g_busy = false;
  g_m->W32(0x8291CCF8, 0);
  Check(Script("VX_NAT_S418") == Place{5000, 500}, "everywhere: no bank list: its own place");
  g_m->W32(0x8291CCF8, kBankList);
  v::SetChoice("local");
  g_quiet = true;
  Check(Say("VX_SOM2_ATK1", kGone, 500).empty(), "no line for it: the last one is not touched");
  g_quiet = false;
  // an old handle: the slot is another sound's by now
  g_m->W32(kWho + 0xB28, 1);
  g_orders.clear();
  Slot(5, 0x700, "VX_SOM2_ATK1");
  g_next = 0x6FFu << 16 | 5;
  PPCContext c = NewContext(kStack + 0xF000);
  c.r3.u64 = kWho;
  port_sub_82453960(c, g_m->base());
  Check(g_orders.empty(), "an old handle: nothing");
  g_next = 0xFFFFFFFF;
  port_sub_82453960((c = NewContext(kStack + 0xF000), c.r3.u64 = kWho, c), g_m->base());
  Check(g_orders.empty(), "not played: nothing");

  // banks that can't be read
  g_m->W32(kBank, 0x82001234);
  Check(Say("VX_YOK2_ATK1", kGone, 500).empty(), "an object that is no sound bank: left alone");
  g_m->W32(kBank, 0x821F5620), g_m->W32(kFile, 0);
  Check(Say("VX_YOK2_ATK1", kGone, 500).empty(), "no sound bank's file: left alone");
  g_m->W32(0x8291CCF8, 0);
  Check(Say("VX_YOK2_ATK1", kGone, 500).empty(), "no bank list: left alone");
  v::SetChoice("default");
}

int Folder(const char* path) {
  for (const auto& e : std::filesystem::recursive_directory_iterator(path)) {
    if (e.path().extension() != ".xsb") continue;
    std::ifstream f(e.path(), std::ios::binary);
    const std::vector<char> b((std::istreambuf_iterator<char>(f)), {});
    const auto byte = [&](u32 o) { return o < b.size() ? static_cast<u8>(b[o]) : u8{0}; };
    const auto u32at = [&](u32 o) { return u32{byte(o)} << 24 | u32{byte(o + 1)} << 16 | u32{byte(o + 2)} << 8 | byte(o + 3); };
    const u32 n = (byte(0x13) << 8 | byte(0x14)) + (byte(0x15) << 8 | byte(0x16)), index = u32at(0x42);
    int has = 0, none = 0;
    for (u32 i = 0; i < n; ++i) {
      std::string name;
      for (u32 o = u32at(index + 6 * i); byte(o); ++o) name += static_cast<char>(byte(o));
      const int r = v::FindSound(byte, name).has;
      has += r == 1, none += r < 0;
    }
    std::printf("bank %s %d %u %d\n", e.path().filename().string().c_str(), has, n, none);
  }
  return 0;
}

}  // namespace

#define FAKE(name) extern "C" REX_FUNC(name)
FAKE(__imp__sub_82453960) {
  if (g_quiet) return;
  const u32 who = ctx.r3.u32;
  float at[2];
  for (u32 k = 0; k < 2; ++k) {
    const u32 u = REX_LOAD_U32(who + 0x8EC + 4 * k);
    std::memcpy(&at[k], &u, 4);
  }
  ctx.r3.u64 = kNameAt, ctx.r4.s64 = static_cast<i32>(at[0]), ctx.r5.s64 = static_cast<i32>(at[1]);  // (as the game cuts them)
  port_sub_82239218(ctx, base);
  REX_STORE_U32(who + 0xB28, ctx.r3.u32);
}
FAKE(__imp__sub_82239218) {
  g_at.push_back({ctx.r4.s32, ctx.r5.s32}), g_name = ctx.r3.u32;
  ctx.r3.u64 = g_next;
}
FAKE(sub_82657AA8) {
  if (ctx.r3.u32 == 0x72) {  // the loader's
    Check(ctx.r4.s32 == 4 && g_held[0] == 0 && g_held[1] == 0, "the loader's lock: a short wait, with none of the engine's held");
    ++g_locked, g_loader += !g_busy;
    ctx.r3.u64 = g_busy ? 0x102 : 0, ctx.r4.u64 = 0, ctx.r5.u64 = 0, ctx.r6.u64 = 0;  // (as any call may leave them)
    return;
  }
  const u32 k = ctx.r3.u32 - 0x70;
  Check(k < 2 && ctx.r4.s32 == -1 && !(k == 0 && g_held[1] > 0), "the locks in the engine's order, the ring's first");
  ++g_held[k & 1], ++g_locked;
}
FAKE(sub_82657AB0) {
  if (ctx.r3.u32 == 0x72) return void(--g_loader);
  --g_held[(ctx.r3.u32 - 0x70) & 1];
}
FAKE(sub_825CCDE0) {
  Check(g_held[0] > 0 && ctx.r3.u32 >= ctx.r1.u32 + 0x50 && REX_LOAD_U32(ctx.r1.u32) > ctx.r1.u32, "an order lies in a stack frame");
  Check(REX_LOAD_U32(ctx.r3.u32) == 0x80000005, "the engine's order for one sound's volume");
  const u32 u = REX_LOAD_U32(ctx.r3.u32 + 0x98);
  float f;
  std::memcpy(&f, &u, 4);
  g_orders.push_back({"volume", REX_LOAD_U32(ctx.r3.u32 + 4), f});
  ctx.r3.u64 = 0;
}

int main(int argc, char** argv) {
  if (argc > 1) return Folder(argv[1]);
  GuestMem m;
  g_m = &m;
  m.Map(0x82900000, 0x40000);
  m.Map(kStack, 0x10000);
  m.Map(kSlots, 0x20000);
  m.Map(kBankList, 0x30000);
  m.Map(kWho, 0x20000);
  m.W32(sc::kRingMutex, 0x70), m.W32(sc::kSlotMutex, 0x71), m.W32(0x82930B10, 0x72);
  m.W32(sc::kSlots, kSlots), m.W32(sc::kSlotCount, 96);
  m.W32(0x8291CCF8, kBankList), m.W32(0x8291CCF4, 3);
  m.W32(kBankList + 0x10C + 0x100, kBank), m.W32(kBank, 0x821F5620), m.W32(kBank + 0x108, kFile);  // (the list's second place)
  m.W32(0x8291CB80, 8), m.W32(0x82930B14, Bits(1000)), m.W32(0x82930B18, Bits(500));
  Rules();
  Hooks();
  std::printf("test_voices: %d checks, %d failed\n", g_checks, g_failed);
  return g_failed != 0;
}
