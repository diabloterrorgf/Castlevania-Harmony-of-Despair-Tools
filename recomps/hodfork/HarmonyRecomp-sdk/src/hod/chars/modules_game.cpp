// OpenHoD: player modules by UUID, the game side (modules.h; OPENHOD_CHAR_MODULES.md F4).
//
// One template image (data/player/dllh<template>.dll, a modules.txt player line) serves every template
// character of that template. What differs per character is answered here, per player object:
//   - sub_826565F0 (the module load, r3 the path): a load of a registered player image runs at the address
//     the SDK picks ("any" line), or claims the player slot it was built for (slots.h ClaimPlayer; refused when another
//     image holds that base in this stage, U-2 (b)) and, on its first live
//     reference, installs the answers: the image's ctrl vtable entries 143/144 (id), 152 (body sprite), 274 (voice
//     bank), 276 (voice cue), 264/265 (capability bits: what the character's behaviour mod adds and takes away),
//     112 / 283 (may a cast start: a class that another template casts for the character),
//     266 (whether one of those is at work now: mech/active.h) and 150 (may it dive kick: the behaviour engine's
//     can_kick, asked at the image's own TryJumpKick: modules.h IsKickCall) are read from the loaded image (base + the
//     template's vtable rva + 4 * entry: a read) and each function gets an answer for every caller, the exe's bctrl
//     above all (guestfn::Set: the SDK's GuestAddressSpace::SetFunction alone reaches only calls made inside the
//     module; no guest bytes are written). An own module (dllc<TAG>) gets the id answer only, at its declaration's
//     id_rva: its can_kick (and every other entry) is not answered (no vtable rva is known for it).
//   - sub_82656530 (the unload, r3 the handle): the image's last live reference takes its answers away and
//     releases its slot, if it has one.
//   - sub_824457B8 (the player constructor, r4 = record+5): the record's run id is pending while it runs (vt 144 is
//     called inside it), then the new ctrl (player+2340) is bound to that run id.
//   - sub_82445C68 (the player destructor body): the ctrl is unbound after it (the ctrl's own destructor runs inside
//     it, before the module unload, and may still ask).
//   - E-3: a Shanoa / Fuma template image's weapon compares (modules.h): each loaded image is checked against the plain
//     module's words of the ported functions (charmod_ports_words.inc: a read), then the copy-ports
//     (modules_ports_game.cpp) are registered over its functions; they ask ParamsFor for the image's base and the
//     player's weapon index (the declaration's host_values "weapon_index", else the image's own immediate). Shanoa's
//     two small functions that go by the weapon's index (ctrl entries 263 and 279) are answered with them: the image's
//     own function runs on the index a mod's weapon is compared as (items/glyphw.h).
// Each answer runs the image's original function first (its stores, e.g. the body function's vt 147 flag at *r4, are
// kept), then, for a ctrl bound to a non-official character, replaces r3: the run id, or a guest string built from the
// character's tag (modules.h Names), allocated once per text.
#include <cstring>
#include <format>
#include <mutex>
#include <string>
#include <unordered_map>

#include <rex/kernel/guest_memory.h>
#include <rex/kernel/heap.h>
#include <rex/kernel/memory_view.h>
#include <rex/kernel/title_runtime.h>
#include <rex/logging/log_category.h>
#include <rex/ppc/context.h>
#include <rex/ppc/hook.h>
#include <rex/ppc/recompiled_code.h>

#include "../behaviour/bh_charports.h"  // (the behaviour engine's answers over the same functions: unwrap)
#include "../guestaddr.h"
#include "../behaviour/bh_charuuid.h"   // (g_char_caps / g_char_kick: the engine's capability bits and can_kick)
#include "../enemyruns.h"
#include "../scriptenemy/dlccopy.h"
#include "../guestfn.h"
#include "../ids/ids_game.h"
#include "../ids/registry.h"
#include "../items/glyphw_game.h"
#include "../items/weapon_files.h"
#include "../moduleof.h"
#include "../slots.h"
#include "chars.h"
#include "mech/active.h"
#include "modules.h"

namespace hod::chars::modules {

namespace {

constexpr int kEntries = static_cast<int>(Entry::kCount);

// The ctrl vtable's rva in each template image (tools/charhost/templates/<name>.json "module.vtable_rva"; the
// vendored behaviour engine's charhost_templates.h kTemplates holds the same values), and the id of the official
// character it was made from (base_id there).
struct TemplateVt {
  const char* name;
  uint32_t vtable_rva;
  uint32_t base_id;
};
constexpr TemplateVt kVt[] = {
    {"simon", 0x28E8, 10},  {"soma", 0x2E50, 1},      {"maria", 0x2CA8, 9},    {"charlotte", 0x2EA0, 7},
    {"shanoa", 0x2D50, 6},  {"julius", 0x2E40, 4},    {"jonathan", 0x2E18, 3}, {"richter", 0x2DA8, 5},
    {"alucard", 0x2DA0, 2}, {"axearmor", 0x26C0, 16}, {"fuma", 0x2890, 11},    {"yoko", 0x2CB0, 8},
};

// base_id_sites (the vendored engine's charhost_templates.h; tools/charhost template.py): the exe call sites of ctrl
// vtable entry 144 that ask "is this the template's own character" (their return addresses). On the proxy a host seat's
// id word pointed at the engine's char_id thunk, which answered the template's id there and the seat elsewhere; here the
// id answer does the same (F5: the engine reads the character from the ctrl's binding, so it needs no id thunk). Keyed
// by the image's template (Install records it per image): an own module or another template's image never
// matches, whatever its vtable's address.
struct IdSites {
  const char* tmpl;
  uint32_t base_id;  // the template's own character id (charhost_templates.h base_id)
  uint32_t sites[6];
};
constexpr IdSites kIdSites[] = {
    {"axearmor", 16, {0x8244A8B4, 0x8244A024, 0x8246295C, 0x82462F98, 0x82463748, 0x8246FBB0}},  // (id 16)
    {"fuma", 11, {0x8244D518, 0x8244D5E4}},                                                    // (id 11)
};

std::mutex g_mu;
// What a loaded image's answers need, by the image's number (Host::At).
struct Answers {
  PPCFunc* orig[kEntries] = {};       // per entry: the image's own function
  const IdSites* id_sites = nullptr;  // its template's base_id_sites (none: nullptr)
  uint32_t base_id = 0;               // its template's own id (no template image: 0)
};
std::unordered_map<int, Answers> g_answers;  // (an entry only while its image is loaded)
// Shanoa's plain image: ctrl entry 263 (has weapon r4 a melee swing) and entry 279 (the voice of a use: r4 the cast
// kind, r5 the item's index). `word`: the function's first instruction in the plain image.
struct SmallFn {
  uint32_t rva, word;
};
constexpr SmallFn kShanoaSmall[2] = {{0x11310, 0x2B040079}, {0x11398, 0x2F040001}};
PPCFunc* g_shanoa_small[2] = {};  // the loaded image's own two functions
// Every original seen at an answered address, kept across unloads (review r2 M-B): SetFunction is never reverted, so a
// reload whose module stayed registered finds our answer there; its original is this one. A module that registers
// again puts its own function back in the table, which then replaces this entry at the next Install.
std::unordered_map<uint32_t, PPCFunc*> g_orig_at;

uint32_t L32(uint8_t* base, uint32_t a) {
  uint32_t v;
  std::memcpy(&v, ::hod::GuestAt(base, a), 4);
  return __builtin_bswap32(v);
}

// The template's own id when lr is one of the base_id_sites of image `number`'s template, or the image's own code asking
// entry 287 for its jump kick's voice (modules.h AsksVoiceIndex), else 0.
uint32_t BaseIdAt(uint8_t* base, int number, uint32_t lr) {
  if (number < 0) return 0;
  const IdSites* t = nullptr;
  uint32_t base_id = 0;
  {
    std::lock_guard lock(g_mu);
    const auto it = g_answers.find(number);
    if (it == g_answers.end()) return 0;
    t = it->second.id_sites;
    base_id = it->second.base_id;
  }
  if (t)
    for (uint32_t s : t->sites)
      if (s && s == lr) return t->base_id;
  // (lr in this image: its code is in guest memory, so the words before the return address are too)
  if (base_id && GlobalHost().At(lr) == number && GlobalHost().At(lr - 12) == number &&
      AsksVoiceIndex(L32(base, lr - 12)))
    return base_id;
  return 0;
}

// The loaded image a ctrl belongs to (its number): its vtable lies in the image.
int ImageOfCtrl(uint8_t* base, uint32_t ctrl) {
  if (!ctrl) return -1;
  return GlobalHost().At(L32(base, ctrl));
}

PPCFunc* Original(int number, Entry e) {
  std::lock_guard lock(g_mu);
  const auto it = g_answers.find(number);
  return it == g_answers.end() ? nullptr : it->second.orig[static_cast<int>(e)];
}

// The non-official character a ctrl answers for.
bool CharacterOf(uint32_t ctrl, uint32_t* run, Uuid* u) {
  if (!GlobalHost().RunOf(ctrl, run)) return false;
  if (IsOfficialId(*run)) return false;
  return Global().UuidOfRun(*run, u);
}

uint32_t AllocGuest(uint32_t bytes, void*) {
  auto* runtime = REX_RUNTIME();
  return runtime ? runtime->GetGuestHeap().SystemHeapAlloc(bytes) : 0;
}

void WriteGuest(uint32_t g, const std::string& text, void* user) {
  auto* base = static_cast<uint8_t*>(user);
  std::memcpy(base + g, text.c_str(), text.size() + 1);
}

uint32_t Text(uint8_t* base, const std::string& s) { return GlobalHost().GuestText(s, &AllocGuest, base, &WriteGuest); }

// A non-official character's UUID by its run id (the E-3 host values are by UUID).
bool NonOfficialUuid(uint32_t run, Uuid* u) { return !IsOfficialId(run) && Global().UuidOfRun(run, u); }

// Runs the original; false when there is none (the image's answers were never installed: leave r3 as it is).
bool RunOriginal(PPCContext& ctx, uint8_t* base, Entry e, uint32_t ctrl) {
  PPCFunc* f = Original(ImageOfCtrl(base, ctrl), e);
  if (!f) return false;
  f(ctx, base);
  return true;
}

// Runs the original of the answered address `a`; false when no answer was ever installed there.
bool RunOriginalAt(PPCContext& ctx, uint8_t* base, uint32_t a) {
  PPCFunc* f = nullptr;
  {
    std::lock_guard lock(g_mu);
    const auto it = g_orig_at.find(a);
    if (it != g_orig_at.end()) f = it->second;
  }
  if (!f) return false;
  f(ctx, base);
  return true;
}

// Whether this call is the ctrl's template image's TryJumpKick asking entry 150 (modules.h IsKickCall). The return
// address first (a call from outside a player image reads nothing), then the image's own code word, and only at the
// kick's call the ctrl (r3 of the stub's other callers need not be an object).
bool AtKickCall(uint8_t* base, uint32_t ctrl, uint32_t lr) {
  const int in = GlobalHost().At(lr);
  if (in < 0 || GlobalHost().At(lr - 12) != in) return false;
  const uint32_t word = L32(base, lr - 12);
  if (!AsksCanKick(word)) return false;
  return IsKickCall(ImageOfCtrl(base, ctrl), in, in, word);
}

// Entry 150 at the TryJumpKick: the stub's own answer (the function the bctrl called, which is in ctr), then the
// engine's can_kick answer for this ctrl this update, when it has one (-1: the stub's stands).
void AnswerKick(PPCContext& ctx, uint8_t* base) {
  const uint32_t ctrl = ctx.r3.u32;
  if (!RunOriginalAt(ctx, base, ctx.ctr.u32) && !RunOriginal(ctx, base, Entry::kKick150, ctrl)) {
    ctx.r3.u64 = 0;  // (cannot happen: "no kick", never the ctrl's address)
    return;
  }
  if (bhfork::g_char_kick) ctx.r3.u64 = KickAnswer(bhfork::g_char_kick(ctrl), ctx.r3.u64);
}

// Every answer starts with this: the function it was installed on may be entry 150's stub too (one answer per
// address; modules.h IsKickCall), so the kick call is answered as the kick whatever entry the answer is for.
#define OPENHOD_KICK_FIRST(ctx, base)                                                             \
  if (::hod::chars::modules::AtKickCall(base, (ctx).r3.u32, static_cast<uint32_t>((ctx).lr))) { \
    ::hod::chars::modules::AnswerKick(ctx, base);                                                \
    return;                                                                                      \
  }

void AnswerId(PPCContext& ctx, uint8_t* base, Entry e) {
  OPENHOD_KICK_FIRST(ctx, base);
  const uint32_t ctrl = ctx.r3.u32;
  uint32_t run = 0;
  Uuid u;
  const bool mine = CharacterOf(ctrl, &run, &u);
  const uint32_t lr = static_cast<uint32_t>(ctx.lr);  // (the caller's return address: read before the original runs)
  if (!RunOriginal(ctx, base, e, ctrl) && !mine) return;
  // (not only for e == kId144: every template has one function on entries 143 and 144, answered once, as 143. The
  //  sites are return addresses of entry 144's calls, so no call of 143 matches one; Julius's and Jonathan's function
  //  is also entry 287's)
  const uint32_t own = mine ? BaseIdAt(base, ImageOfCtrl(base, ctrl), lr) : 0;
  if (mine) ctx.r3.u64 = own ? own : run;  // (at a base_id_site: the template's own id, as the proxy's char_id thunk)
}

// Julius's whip components (the chain and the Magnes swing, made once at the player's setup by sub_82464070) ask entry
// 152 with r5 != 0 for their .opd; the module answers his p_wpa9.opd. A mod character on his template whose start
// weapon (the def's slot 0, +728 of his table record) has .opd files of its own gets the first one, when it holds the
// clips the components draw by index. The path has its drive, so *flag is 0: the caller (sub_824481B0) puts the drive of
// the character's package in front only when that byte is set. 0: the module's own answer stands.
uint32_t WhipArt(uint8_t* base, uint32_t ctrl, uint32_t flag) {
  constexpr uint32_t kStartWeapon = 728;
  if (GlobalHost().TemplateOf(ImageOfCtrl(base, ctrl)) != "julius") return 0;
  uint32_t run;
  Uuid u;
  if (!CharacterOf(ctrl, &run, &u)) return 0;
  const int at = PositionOf(base, run);
  if (at < 0) return 0;
  const uint32_t record = L32(base, TableObject(base) + kBegin) + static_cast<uint32_t>(at) * kRecBytes;
  uint32_t package = 0;
  std::string file, path, opd;
  if (!items::weapon_files::FirstFile(base, L32(base, record + kStartWeapon), &package, &file, &path)) return 0;
  if (!ids::ReadPackageFile(package, file, &opd) || !items::weapon_files::DrawsAsWhip(opd)) {
    REXLOG_INFO("openhod: char modules: {}: not the whip's kind of sprite (9 animations, 2 frames): the chain keeps "
                "Julius's", path);
    return 0;
  }
  const uint32_t g = Text(base, path);
  if (g && flag) base[flag] = 0;
  return g;
}

// The only asker of entry 152 with r5 != 0: sub_824481B0's bctrl, with the player in r31.
constexpr uint32_t kWhipAskLr = 0x824481E4;

// The module's own whip art (`path`, r3 after it ran) of a mod character whose package lacks the file: without the
// package's drive, so from the game's files (modules.h WhipFromGame). `player`: the asking player's object, 0 when not
// known. Once per player, at its setup.
void WhipDrive(uint8_t* base, uint32_t ctrl, uint32_t flag, uint32_t path, uint32_t player) {
  constexpr uint32_t kPlayerCtrl = 2340, kPlayerPackage = 2344;
  uint32_t run;
  Uuid u;
  if (!base[flag] || !path || !CharacterOf(ctrl, &run, &u)) return;
  const char* s = reinterpret_cast<const char*>(base + path);
  const std::string own(s, strnlen(s, 128));
  // (the package whose drive the exe puts in front: the player's, not any that declares the character)
  const auto may_have = [&](const std::string& file) {
    uint32_t package = 0;
    std::string opd;
    if (!player || L32(base, player + kPlayerCtrl) != ctrl ||
        !items::weapon_files::PackageAt(base, L32(base, player + kPlayerPackage), &package)) {
      REXLOG_WARN("openhod: char modules: {}: the asking player's package is not known: read from there as answered", file);
      return true;
    }
    return ids::ReadPackageFile(package, file, &opd);
  };
  if (!WhipFromGame(base[flag], own, may_have)) return;
  base[flag] = 0;
  REXLOG_INFO("openhod: char modules: {}: not in the character's package: the game's own", own);
}

}  // namespace

PPCFunc* PortFunction(size_t i);  // modules_ports_game.cpp

// E-3: what a port uses at a call (CHARMOD_PARAMS): the image's base and its word patch, and the weapon index of the
// character the ctrl answers for (its declaration's host_values "weapon_index"), else the image's own immediate.
// On Shanoa a character's own weapon that is a glyph is not her rapier (items/glyphw_game.h PlainOf).
PortParams ParamsFor(const PPCContext& ctx, uint8_t* base, int tmpl, uint32_t ctrl) {
  const PortImage f = GlobalHost().Port(tmpl);
  PortParams p;
  p.img = f.img, p.wave_li = f.wave_li, p.wave = f.wave;
  p.value = GlobalHost().HostValue(ctrl, "weapon_index", f.imm, &NonOfficialUuid);
  if (tmpl == kPort_shanoa) p.value = items::glyphw::PlainOf(ctx, base, p.value, f.imm);
  return p;
}

// Shanoa's template image, entries 263 and 279: its own function, on the index a mod's weapon is compared as.
PPCFunc* ShanoaSmall(int k) {
  std::lock_guard lock(g_mu);
  return g_shanoa_small[k];
}
extern "C" REX_FUNC(openhod_charmod_swing263) {
  PPCFunc* f = ShanoaSmall(0);
  if (!f) {
    ctx.r3.u64 = 0;  // (only after a reload whose original was never seen: "no", never the object's address)
    return;
  }
  ctx.r4.u64 = items::glyphw::As(ctx, base, ctx.r4.u32, ParamsFor(ctx, base, kPort_shanoa, ctx.r3.u32).value);
  f(ctx, base);
}
extern "C" REX_FUNC(openhod_charmod_voice279) {
  PPCFunc* f = ShanoaSmall(1);
  if (!f) {
    ctx.r3.u64 = 0;  // (as above)
    return;
  }
  if (ctx.r4.u32 == 1)  // (a weapon's use: the other kinds' r5 is no weapon)
    ctx.r5.u64 = items::glyphw::As(ctx, base, ctx.r5.u32, ParamsFor(ctx, base, kPort_shanoa, ctx.r3.u32).value);
  f(ctx, base);
}

// The answers (one host function per entry: the image comes from the ctrl's vtable).
extern "C" REX_FUNC(openhod_charmod_id143) { hod::chars::modules::AnswerId(ctx, base, Entry::kId143); }
extern "C" REX_FUNC(openhod_charmod_id144) { hod::chars::modules::AnswerId(ctx, base, Entry::kId144); }

extern "C" REX_FUNC(openhod_charmod_body152) {
  const uint32_t ctrl = ctx.r3.u32;
  const uint32_t flag = ctx.r4.u32;
  const bool whip = ctx.r5.u32 != 0;
  const uint32_t player = static_cast<uint32_t>(ctx.lr) == kWhipAskLr ? ctx.r31.u32 : 0;  // (before the original runs)
  OPENHOD_KICK_FIRST(ctx, base);
  if (!RunOriginal(ctx, base, Entry::kBody152, ctrl)) return;
  if (whip) {
    if (const uint32_t g = WhipArt(base, ctrl, flag))
      ctx.r3.u64 = g;
    else
      WhipDrive(base, ctrl, flag, ctx.r3.u32, player);
    return;
  }
  uint32_t run;
  Uuid u;
  if (!CharacterOf(ctrl, &run, &u)) return;
  if (const uint32_t g = Text(base, NamesOf(u).body)) ctx.r3.u64 = g;
}

// Entry 266: the module's own answer, then the character's mechanic groups'.
extern "C" REX_FUNC(openhod_charmod_active266) {
  OPENHOD_KICK_FIRST(ctx, base);  // (Yoko's template: 266 and 150 are one function, installed as 266)
  const uint32_t ctrl = ctx.r3.u32, bits = ctx.r4.u32, lr = static_cast<uint32_t>(ctx.lr);
  // (on six templates this is the module's shared "li r3,0; blr", which up to twenty other ctrl entries and many state
  //  objects hold too. So only the exe's 266 calls are answered, and a call for an object whose vtable is in no player
  //  image still runs the original: the one seen at the called address, which the bctrl left in ctr)
  if (!RunOriginal(ctx, base, Entry::kActive266, ctrl) && !RunOriginalAt(ctx, base, ctx.ctr.u32)) {
    ctx.r3.u64 = 0;  // (cannot happen: "no", never the object's address)
    return;
  }
  if (!hod::chars::mech::IsActiveSite(lr) || (ctx.r3.u32 & 0xFF)) return;
  uint32_t run = 0;
  if (bhfork::g_char_active && GlobalHost().RunOf(ctrl, &run) && !IsOfficialId(run) &&
      bhfork::g_char_active(static_cast<int>(run), base, ctrl, bits))
    ctx.r3.u64 = 1;
}

extern "C" REX_FUNC(openhod_charmod_bank274) {
  const uint32_t ctrl = ctx.r3.u32;
  const bool ja = ctx.r4.u32 != 0;
  OPENHOD_KICK_FIRST(ctx, base);
  if (!RunOriginal(ctx, base, Entry::kBank274, ctrl)) return;
  uint32_t run;
  Uuid u;
  if (!CharacterOf(ctrl, &run, &u)) return;
  const auto n = NamesOf(u);
  if (const uint32_t g = Text(base, ja ? n.bank_ja : n.bank_en)) ctx.r3.u64 = g;
}

extern "C" REX_FUNC(openhod_charmod_cue276) {
  OPENHOD_KICK_FIRST(ctx, base);
  const uint32_t ctrl = ctx.r3.u32;
  if (!RunOriginal(ctx, base, Entry::kCue276, ctrl)) return;
  uint32_t run;
  Uuid u;
  if (!CharacterOf(ctrl, &run, &u) || !ctx.r3.u32) return;
  const char* s = reinterpret_cast<const char*>(base + ctx.r3.u32);
  const std::string cue(s, strnlen(s, 64));
  if (const uint32_t g = Text(base, CueOf(NamesOf(u), cue))) ctx.r3.u64 = g;
}

namespace {

// The capability bits the character a ctrl answers for adds and takes away (its behaviour mod's, bh_host.cpp). From the
// player's creation on: the ctrl is pending there (RunOf), and the exe builds the bits' effect objects in it. Remote
// copies too (every player object's ctrl is bound).
Caps CapsOf(uint32_t ctrl) {
  Caps c;
  uint32_t run = 0;
  if (bhfork::g_char_caps && GlobalHost().RunOf(ctrl, &run) && !IsOfficialId(run))
    bhfork::g_char_caps(static_cast<int>(run), &c.set, &c.clear);
  return c;
}

}  // namespace

extern "C" REX_FUNC(openhod_charmod_caps264) {
  OPENHOD_KICK_FIRST(ctx, base);
  const uint32_t ctrl = ctx.r3.u32;
  if (!RunOriginal(ctx, base, Entry::kCaps264, ctrl)) return;
  const Caps c = CapsOf(ctrl);
  if (c.set | c.clear) ctx.r3.u64 = CapsWord(ctx.r3.u32, c);
}

extern "C" REX_FUNC(openhod_charmod_caps265) {
  OPENHOD_KICK_FIRST(ctx, base);
  const uint32_t ctrl = ctx.r3.u32, mask = ctx.r4.u32;
  if (!RunOriginal(ctx, base, Entry::kCaps265, ctrl)) return;
  const Caps c = CapsOf(ctrl);
  if (c.set | c.clear) ctx.r3.u64 = (CapsWord(L32(base, ctrl + 528), c) & mask) != 0;
}

namespace {
// The ctrl whose entry 112 runs on this thread for another template's cast (0: none)
thread_local uint32_t t_foreign_cast = 0;
}  // namespace

// Entry 112 (modules.h CastAsk). A template character with no behaviour mod, and every class no cast group of the character
// has, runs the module's own function as before.
extern "C" REX_FUNC(openhod_charmod_attack112) {
  OPENHOD_KICK_FIRST(ctx, base);
  const uint32_t ctrl = ctx.r3.u32;
  uint32_t run = 0;
  CastAsk ask;
  if (bhfork::g_cast_ask && GlobalHost().RunOf(ctrl, &run) && !IsOfficialId(run))
    ask = CastAskOf(bhfork::g_cast_ask(base, ctrl, ctx.r4.u32, ctx.r5.u32, ctx.r6.u32, L32(base, ctrl + kGroundAt) > 1));
  if (!AnswerAttack(ask, ctrl, t_foreign_cast, [&] {
        if (!RunOriginal(ctx, base, Entry::kAttack112, ctrl)) ctx.r3.u64 = 0;  // (cannot happen: no cast, never the ctrl's address)
      }))
    ctx.r3.u64 = 0;
}

extern "C" REX_FUNC(openhod_charmod_rule283) {
  OPENHOD_KICK_FIRST(ctx, base);
  const uint32_t ctrl = ctx.r3.u32;
  if (RuleLeftOut(ctrl, t_foreign_cast)) {
    ctx.r3.u64 = 1;
    return;
  }
  if (!RunOriginal(ctx, base, Entry::kRule283, ctrl)) ctx.r3.u64 = 1;  // (cannot happen: the eight templates' answer)
}

// Entry 150 (B-fork-template-dive-kick): the kick at the image's TryJumpKick; any other call of the stub (other entries
// and state objects may hold it: e.g. Charlotte's li r3,0 is on ten ctrl entries) runs it as it is.
extern "C" REX_FUNC(openhod_charmod_kick150) {
  OPENHOD_KICK_FIRST(ctx, base);
  if (!RunOriginalAt(ctx, base, ctx.ctr.u32) && !RunOriginal(ctx, base, Entry::kKick150, ctx.r3.u32))
    ctx.r3.u64 = 0;  // (cannot happen: a constant stub, never the object's address)
}

namespace {

PPCFunc* const kAnswer[kEntries] = {&openhod_charmod_id143, &openhod_charmod_id144, &openhod_charmod_body152,
                                    &openhod_charmod_bank274, &openhod_charmod_cue276, &openhod_charmod_caps264,
                                    &openhod_charmod_caps265, &openhod_charmod_active266, &openhod_charmod_kick150,
                                    &openhod_charmod_attack112, &openhod_charmod_rule283};

// The own module's id function rva, from the declaration whose "module.own" names this image's file.
bool OwnIdRva(const Image& im, uint32_t* rva) {
  for (const auto& d : ids::DeclaredCharacters()) {
    if (d.decl.module.kind != ids::ModuleDecl::Kind::kOwn) continue;
    std::string f = d.decl.module.guest;
    const size_t cut = f.find_last_of("/\\:");
    if (cut != std::string::npos) f = f.substr(cut + 1);
    for (char& c : f) c = c >= 'A' && c <= 'Z' ? static_cast<char>(c + 32) : c;
    if (f == im.file) {
      *rva = d.decl.module.id_rva;
      return true;
    }
  }
  return false;
}

uint32_t ReadImageWord(uint32_t addr, void* user) { return L32(static_cast<uint8_t*>(user), addr); }

// Answers a loaded Shanoa image's entries 263 and 279 (after its ports were checked and installed).
void InstallShanoaSmall(uint8_t* base, rex::kernel::TitleRuntime& runtime, const Image& im) {
  PPCFunc* const ours[2] = {&openhod_charmod_swing263, &openhod_charmod_voice279};
  for (int k = 0; k < 2; ++k) {
    const uint32_t a = im.base + kShanoaSmall[k].rva;
    const auto table = runtime.FindFunction(a);
    PPCFunc* f = table && *table ? reinterpret_cast<PPCFunc*>(bhports::unwrap(a, reinterpret_cast<void*>(*table))) : nullptr;
    {
      std::lock_guard lock(g_mu);
      // (a reload whose module stayed registered finds our answer: its original is the one seen before, as Install's)
      if (f == ours[k]) {
        const auto it = g_orig_at.find(a);
        f = it == g_orig_at.end() ? nullptr : it->second;
      } else if (f) {
        g_orig_at[a] = f;
      }
      g_shanoa_small[k] = f;
    }
    if (!f || L32(base, a) != kShanoaSmall[k].word || !guestfn::Set(runtime, a, ours[k]))
      REXLOG_WARN("openhod: char modules: {}: 0x{:08X} is not Shanoa's weapon function: mods' weapons keep its own "
                  "answer there", im.file, a);
  }
}

// E-3: the copy-ports of a Shanoa / Fuma template image, after the image's words are checked (all or none).
void InstallPorts(uint8_t* base, rex::kernel::TitleRuntime& runtime, const Image& im) {
  const int t = PortTemplateIndex(im.tmpl);
  if (t < 0) return;
  // (review r2 M-A: the ports read one image per template; a second image of the same template while the first is
  //  loaded is refused here, so neither image's ports ever see the other's base or img 0. A launch's Reset empties it)
  if (const uint32_t old = GlobalHost().Port(t).img; old && old != im.base) {
    REXLOG_WARN("openhod: char modules: {}: its template's weapon compares are ported for the image at 0x{:08X}: "
                "not ported here (one image per ported template)", im.file, old);
    return;
  }
  size_t n = 0;
  const PortDef* defs = PortDefs(&n);
  PortImage facts;
  std::string why;
  for (size_t i = 0; i < n; ++i) {
    const PortDef& d = defs[i];
    if (im.tmpl != d.tmpl) continue;
    if (!PortFunction(i)) why = std::string(d.tmpl) + " " + d.name + ": no port function";
    if (why.empty()) CheckPort(d, im.base, &ReadImageWord, base, &facts, &why);
    for (uint32_t k = 0; why.empty() && k <= d.callee_count; ++k) {
      const uint32_t a = im.base + (k < d.callee_count ? d.callees[k] : d.rva);
      const auto found = runtime.FindFunction(a);
      if (!found || !*found)
        why = std::string(d.tmpl) + " " + d.name + ": 0x" + std::format("{:08X}", a) + " is no recompiled function";
    }
    if (!why.empty()) break;
  }
  if (!why.empty()) {
    REXLOG_WARN("openhod: char modules: {}: its weapon compares are not ported (each character uses the image's "
                "own index): {}", im.file, why);
    return;
  }
  // (the declarations' host values, by UUID: read again at each load of a ported image)
  Host::HostValues values;
  for (const auto& d : ids::DeclaredCharacters()) {
    if (d.decl.host_values.empty()) continue;
    auto& v = values[d.decl.uuid];
    for (const auto& [k, x] : d.decl.host_values) v[k] = x;
  }
  GlobalHost().SetHostValues(std::move(values));
  if (!GlobalHost().SetPort(t, facts)) return;
  int set = 0;
  for (size_t i = 0; i < n; ++i)
    if (im.tmpl == defs[i].tmpl && guestfn::Set(runtime, im.base + defs[i].rva, PortFunction(i))) ++set;
  REXLOG_INFO("openhod: char modules: {}: {} weapon-compare port(s) installed (the image's own index {}{})", im.file,
              set, facts.imm, facts.wave_li ? ", the template's wave request" : "");
  if (t == kPort_shanoa) InstallShanoaSmall(base, runtime, im);
}

void Install(uint8_t* base, const Image& im) {
  auto* runtime = REX_RUNTIME();
  if (!runtime) return;
  const int number = GlobalHost().At(im.base);
  if (number < 0) {
    REXLOG_WARN("openhod: char modules: {}: where it is loaded is not known: its characters get no answers", im.file);
    return;
  }
  uint32_t addr[kEntries] = {};
  {
    std::lock_guard lock(g_mu);
    Answers& mine = g_answers[number] = Answers{};
    for (const auto& t : kIdSites)
      if (im.tmpl == t.tmpl) mine.id_sites = &t;
    for (const auto& t : kVt)
      if (im.tmpl == t.name) mine.base_id = t.base_id;
  }
  if (!im.tmpl.empty()) {
    uint32_t vt = 0;
    for (const auto& t : kVt) vt = im.tmpl == t.name ? t.vtable_rva : vt;
    if (!vt) return;
    for (int k = 0; k < kEntries; ++k) {
      const uint32_t a = L32(base, im.base + vt + 4u * static_cast<uint32_t>(kEntryIndex[k]));
      if (a && !Answerable(static_cast<Entry>(k), L32(base, a), L32(base, a + 4))) {
        REXLOG_INFO("openhod: char modules: {}: entry {} -> 0x{:08X} returns a constant (the template has no voice, or no "
                    "rule of its own): kept", im.file, kEntryIndex[k], a);
        continue;
      }
      addr[k] = a;
    }
  } else {
    uint32_t rva = 0;
    if (!OwnIdRva(im, &rva)) {
      REXLOG_WARN("openhod: char modules: {}: no declaration names it as an own module: its id is not answered",
                  im.file);
      return;
    }
    addr[static_cast<int>(Entry::kId143)] = addr[static_cast<int>(Entry::kId144)] = im.base + rva;
  }
  int set = 0;
  for (int k = 0; k < kEntries; ++k) {
    if (!addr[k]) continue;
    const uint32_t a = addr[k];
    // (one function on two entries, e.g. every module's 143 and 144: installed once, at the first; that answer runs
    //  the shared original and answers the run id for both, and the template's own id at the base_id_sites)
    int first = -1;
    for (int j = 0; j < k && first < 0; ++j)
      if (addr[j] == a) first = j;
    if (first >= 0) {
      std::lock_guard lock(g_mu);
      Answers& mine = g_answers[number];
      mine.orig[k] = mine.orig[first];
      continue;
    }
    const auto table = runtime->FindFunction(a);
    // (the behaviour engine's answer over it, bh_charports.h: e.g. the voice cue while a player is muted; what runs
    //  under that answer is what this table entry holds for us: never the engine's answer as our original, which
    //  would call itself through it)
    PPCFunc* const held = table && *table ? reinterpret_cast<PPCFunc*>(bhports::unwrap(a, reinterpret_cast<void*>(*table)))
                                          : nullptr;
    const auto* found = held ? &held : nullptr;
    if (!found || !*found) {
      REXLOG_WARN("openhod: char modules: {}: entry {} -> 0x{:08X} is no recompiled function: not answered", im.file,
                  kEntryIndex[k], a);
      continue;
    }
    // (already one of our answers, e.g. a reload at the same base whose module stayed registered: never keep an
    //  answer as its own original, which would call itself; the original seen at this address before is reused)
    bool ours = false;
    for (PPCFunc* f : kAnswer) ours = ours || *found == f;
    if (ours) {
      std::lock_guard lock(g_mu);
      const auto it = g_orig_at.find(a);
      if (it == g_orig_at.end() || !it->second) {
        REXLOG_WARN("openhod: char modules: {}: entry {} -> 0x{:08X} is already answered and its original is not "
                    "known: not answered", im.file, kEntryIndex[k], a);
        continue;
      }
      g_answers[number].orig[k] = it->second;
      ++set;  // (the answer is still in the table)
      continue;
    }
    {
      std::lock_guard lock(g_mu);
      g_answers[number].orig[k] = *found;
      g_orig_at[a] = *found;
    }
    if (guestfn::Set(*runtime, a, kAnswer[k])) ++set;
  }
  REXLOG_INFO("openhod: char modules: {} at 0x{:08X}: {} answer(s) installed", im.file, im.base, set);
  if (!im.tmpl.empty()) InstallPorts(base, *runtime, im);
}

void Uninstall(int number, const Image& im, uint32_t size) {
  // (the behaviour engine's answers on it go first, over ours: bh_charports.h)
  if (size) bhports::forget(im.base, im.base + size);
  std::lock_guard lock(g_mu);
  g_answers.erase(number);
  GlobalHost().DropPort(PortTemplateIndex(im.tmpl), im.base);
}

}  // namespace

}  // namespace hod::chars::modules

// The module load (r3 the guest path, r4 a flag; r3 on return the handle, 0 on failure).
REX_EXTERN(__imp__sub_826565F0);
REX_HOOK_RAW(sub_826565F0) {
  using namespace hod::chars::modules;
  const hod::scriptenemy::dlccopy::ModulePath copy(ctx, base);   // (a copy of a DLC enemy: the official module)
  if (copy.refused()) {
    ctx.r3.u64 = 0;
    return;
  }
  const uint32_t path = ctx.r3.u32;
  const hod::enemyruns::PathSwap runs(base, path);
  const Image* im = nullptr;
  if (path) {
    const char* s = reinterpret_cast<const char*>(base + path);
    im = GlobalHost().ImageOfPath(std::string(s, strnlen(s, 260)));
  }
  if (im && im->base) {
    const auto claim = hod::slots::ClaimPlayer(im->base, 0, im->owner);
    if (claim != hod::slots::PlayerClaim::kOk && claim != hod::slots::PlayerClaim::kSame) {
      REXLOG_WARN("openhod: char modules: {} not loaded: its player slot 0x{:08X} is {}", im->file, im->base,
                  hod::slots::Text(claim));
      ctx.r3.u64 = 0;
      return;
    }
  }
  __imp__sub_826565F0(ctx, base);
  if (!im) return;
  const uint32_t handle = ctx.r3.u32;
  if (!handle) {
    if (!im->base) {
      REXLOG_WARN("openhod: char modules: {} not loaded (no free memory for it, or its library is not whole)", im->file);
    } else if (!GlobalHost().Refs(im->file)) {
      hod::slots::ReleasePlayer(im->owner);
    }
    return;
  }
  // (where it is: its slot, or what the SDK picked: moduleof.h)
  Image at = *im;
  uint32_t size = 0;
  if (im->base) {
    size = hod::slots::PlayerSizeOf(hod::slots::PlayerIndexOf(im->base));
  } else {
    hod::moduleof::Module m;
    if (hod::moduleof::OfHandle(base + handle, &m)) at.base = m.base, size = m.size;
  }
  if (GlobalHost().Loaded(handle, *im, at.base, size)) Install(base, at);
}

// The game's other module load (the same arguments and answer): a custom enemy's record runs its line's module here too.
REX_EXTERN(__imp__sub_826565A8);
REX_HOOK_RAW(sub_826565A8) {
  const hod::scriptenemy::dlccopy::ModulePath copy(ctx, base);
  if (copy.refused()) {
    ctx.r3.u64 = 0;
    return;
  }
  const hod::enemyruns::PathSwap runs(base, ctx.r3.u32);
  __imp__sub_826565A8(ctx, base);
}

// The module unload (r3 the handle).
REX_EXTERN(__imp__sub_82656530);
REX_HOOK_RAW(sub_82656530) {
  using namespace hod::chars::modules;
  const uint32_t handle = ctx.r3.u32;
  // (its answers go before the unload: the memory may be another module's right after. Its slot goes after it)
  Image im;
  uint32_t size = 0;
  const int number = GlobalHost().Unloaded(handle, &im, &size);
  if (number >= 0) Uninstall(number, im, size);
  __imp__sub_82656530(ctx, base);
  if (number < 0) return;
  if (hod::slots::ReleasePlayer(im.owner)) {
    REXLOG_INFO("openhod: char modules: {} unloaded: player slot 0x{:08X} free", im.file, im.base);
  } else {
    REXLOG_INFO("openhod: char modules: {} unloaded from 0x{:08X}", im.file, im.base);
  }
}

// The player constructor (r3 the player, r4 the record + 5, r5 the player index).
REX_EXTERN(__imp__sub_824457B8);
REX_HOOK_RAW(sub_824457B8) {
  using namespace hod::chars::modules;
  const uint32_t player = ctx.r3.u32;
  const uint32_t run = ctx.r4.u32 >= 5 ? L32(base, ctx.r4.u32 - 5) : 0;
  GlobalHost().SetPending(run);
  __imp__sub_824457B8(ctx, base);
  GlobalHost().SetPending(0);
  // (the new ctrl's address may be a freed ctrl's whose destructor this hook never saw: its old binding goes first,
  //  then the new one when the record has a run id)
  const uint32_t ctrl = player ? L32(base, player + 2340) : 0;
  if (ctrl) GlobalHost().Unbind(ctrl);
  if (ctrl && run) GlobalHost().Bind(ctrl, run);
}

// The player destructor body (r3 the player).
REX_EXTERN(__imp__sub_82445C68);
REX_HOOK_RAW(sub_82445C68) {
  using namespace hod::chars::modules;
  const uint32_t ctrl = ctx.r3.u32 ? L32(base, ctx.r3.u32 + 2340) : 0;
  if (ctrl && bhfork::g_player_gone) bhfork::g_player_gone(ctrl);
  __imp__sub_82445C68(ctx, base);
  if (ctrl) GlobalHost().Unbind(ctrl);
}
