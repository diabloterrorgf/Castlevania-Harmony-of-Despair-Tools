// nathan.h: the Nathan port's proxy feature "nathan-dss" (docs/research/NATHAN_PORT.md section 4), ported from
// DanaCrysalis's CVHDmods (mods/nathan/src/nathan_dss_damage.cpp and the guest headers it uses; with Dana's
// permission). Hub builds (-DHOD_FEATURE_HUB=1) only. Nathan himself is data (his package, built by the Mod Loader)
// plus his own game module (Simon's, rebased, with Dana's overrides: built on the player's machine by the clone kit).
// The module runs the Dual Set-up System and keeps its state in Nathan's player block; the proxy adds only what the
// exe must do for him and reads that block at Dana's offsets (below), so the module keeps Dana's layout.
//
// Settings: <HOD_FEATURE_DATA>\nathan-dss\nathan-dss.txt (the glyphs.h format: "key number" lines, decimal; written by
// the Mod Loader from the manifest, with the numbers where its package put things). Missing file or a required key
// missing or out of range: the feature does nothing (one log line says why). Keys:
//   player_vtable      Nathan's player vtable (Dana: 0x836C28E8 = 2204903656)             required, 0x80000000..0x9FFFFFFF whole
//   character_id       his character number (Dana: 12)                                    required, 1..16 whole (save slots)
//   whip_item          the Hunter Whip's item id (Dana: 0xC4 = 196)                       required, 1..65535 whole
//   mercury_item       the Mercury card's item id (Dana: 0x6CD = 1741)                    required, 1..65535 whole
//   venus_item         the first of the other nine Action cards, in Venus, Jupiter, Mars, Diana, Apollo, Neptune,
//                      Saturn, Uranus, Pluto order (Dana: 0x6D9 = 1753)                    required, 1..65535 whole
//   salamander_item    the first of the ten Attribute cards (Dana: 0x6CE = 1742)          required, 1..65535 whole
//   pair_text_first    the text id of pair (Mercury, Salamander)'s description; pair (a, b) is it + 10 a + b, a 0 for
//                      Mercury and 1..9 in venus_item order (Dana: 0x440E0000 + 20 = 1141768212: high byte = his
//                      package x 4)                                                       required, 0..0xFFFFFF9B whole
//   martial_art        the Tackle's Martial Art index (Dana: 11; item 0x8AD + it)          required, 11..63 whole (0-10: base arts)
//   net_tag_a, net_tag_b   the online event tags (Dana: "NA" 0x4E41 = 20033, "TH" 0x5448 = 21576)   0..65535, default Dana's
//   bonus_at_max       a stat bonus's growth at pair level 9 (Dana's bonus_at_max: 2.0)    1..10, default 2
//   mastery_bonus      Pluto + Mandragora's extra sub-weapon mastery (Dana: 0.2)           0..10, default 0.2
//   heart_mp_multiplier  Venus + Manticore's heart MP (Dana: 2)                            1..10, default 2
//   (batch 2) whip_weapon the Hunter Whip's WEPN row (Dana: 0x91 = 145) 1..65535, default 145; card_render_list the
//   Card Swap cards' render list (Dana: 6) 0..10, default 6; card_depth their depth (60000) 0..1e6, default 60000;
//   healing_at_max a DSS heal's growth at pair level 9 (Dana's healing_at_max: 2.0) 1..10, default 2
// Data: <HOD_FEATURE_DATA>\nathan-dss\nathan-dss.dat (little-endian; every count and index checked at load; a bad file:
// the feature does nothing). Made by the Mod Loader from Dana's config and the DSS art build:
//   char[8] "HODNTD1\0"; u32 section count, then per section: u32 id, u32 byte length, its bytes. Unknown ids are
//   skipped. Known:
//     1 pair menu MP     100 x u16: Action card a (0 Mercury, 1..9 venus_item order) x 10 + Attribute card b
//     2 crash costs      7 x f32: Item Crash MP by family (dagger, axe, holy water, cross, rock, bible, javelin order
//                        of Dana's CrashFamily: 0x60F..0x614 -> 0..5, 0x61B 6, 0x61C 3, 0x61D 2, 0x61E 1, 0x61F 0)
//     3..15 the DSS art (Dana's generated tables, every array whole in header order; all 13 or none: without them the
//       frame remap, layers and whip clips are not hooked, the rest runs): 3 constants 14 x u32 (kBaseFrames, kGoldPalette,
//       kWhitePalette, kCostumePalette, kGoldLevels, kWhiteLevels, kCastSlot, kAllDssFirst, kAllDssBodyFirst,
//       kAllDssEnd, kSalamanderArtFirst, kCardArtFirst, kSummonBeamFrame, kSummonEffectFrames) + f32 kSummonOpacity;
//       4 kBodyTintable kBaseFrames x u8; 5 kBodyEffects kBaseFrames x u32 (0xFFFFFFFF none); 6 SalamanderBody u32 n +
//       n x u32; 7 pose lists u32 count + (u32 id, u32 n, n x (frame, ticks)), ids 1..28 = kJupiterFire, kDianaFire,
//       kApolloBomb, kApolloBlast, kSaturnBat, kSaturnBatAttack, kSaturnFire, kNeptuneFire, kFireImpact, kApolloBody,
//       kCrashBody, kMarsBody0, kMarsFire0, kMarsBody1, kMarsFire1, kMarsBody2, kMarsFire2, kCrashKnife, kCrashAxe,
//       kCrashCross, kCrashBible, kCrashJavelin, kCrashHoly, kCrashRock, kSummonEnter, kSummonFloat, kSummonExit,
//       kBlackDogAura; 8 kAllPoses (frame, ticks); 9 kAllSequences (offset, count, ticks); 10 kAllFx and 11 kAllBody rows
//       of 16 u32; 12 kWindSlashes[3][4][4] + kWindChargeFrames[4]; 13 kSummonEffects[10] + kMovingShieldFrames[3];
//       14 kBlackDogAuraBounds n x 4 i32; 15 kSummonCores[10][448] x (u32 frame, i32 x, i32 y, u32 sx, u32 sy)
//
// What it does (Dana's handlers; the game's own functions for every action):
//   E1  8244CA98 spawn event (order 10): another machine's Nathan's DSS event (kind 11 / sub 1, r9/r10 the net tags)
//       is queued on this machine's copy of him (the module replays it); the native call then continues.
//   E5  8245BCA8 heart pickup: Venus + Manticore (attribute 5) active: the MP the pickup gave, again through the game's
//       MP gain 8244E3C8 with the heart path's own flags (Dana scoped 8244E3C8 itself with a thread_local; one hook
//       here). A whole-MP gain: the game's gain drops a fraction below 1.
//   E7  823C90C0 item description: an Attribute card's text is its pair with the equipped Action card.
//   E8  823E4AB0 menu footer: Attribute cards show "LV. n" (the pair level) and "MP n" (the pair's menu MP; Pluto +
//       Salamander: the equipped B sub-weapon's Item Crash cost).
//   E9  823ED2E0 Martial Arts page: the Tackle's input row (down, down-forward, forward + whip attack), set on the
//       entry's two text widgets through their own vtable entry 2 (the exe table covers 11 base arts only).
//   E11 8245D008 mastery award: Pluto + Mandragora: + mastery_bonus of each sub-weapon award (fractions carried).
//   E12 8245D9A0 status summary (order 10): the DSS's DEF/ATK/STR/INT/LCK effects on the menu's numbers.
//   E13 8244BF10 incoming damage (order 20): Neptune resistances, Jupiter shields, Pluto invulnerability, the moving
//       shield, and a DSS heal taken once per rectangle.
//   X2  82451AA8 physical DEF (order 10) / X3 82452658 attack value (order 62, after Arma Custos): the DSS's DEF
//       and attack multipliers on the game's whole value (not foldable into the module's getters: the exe adds
//       terms after them).
//   E2  824476B8 owner draw (order 10; only with the art): Nathan's body sprite in scope while his owner draws.
//   E3  823D2648 sprite frame draw (only with the art): for his body in scope, the DSS frame remap (summon body, Mars
//       and skeleton frames), the gold/white pulse and costume palette rows, and every extra layer Dana draws there
//       (summon beam, core and effect, body effects, moving shield, Mars, Neptune, Black Dog's aura, the projectiles,
//       Pluto's shadow echo, the Card Swap cards), each through the game's own sprite draw.
//   E6  824699B8 / 82469D18 weapon animation start and collision query put the whip's owner in scope; 823D31C8 /
//       823D4098 then play the pair's clip 2..31 (32 for Mars and Pluto + Black Dog) for clips 0/1 (only with the art:
//       those clips are in the art build's whip sprite).
//   E10 82484918 contact callback: Pluto + Cockatrice ignores contact; a DSS shot that struck a hurt box is marked;
//       Uranus + Black Dog's contacts heal him once per target per wave (the game's recovery 8244E268). Without the
//       art no aura contact is recorded, so the module spawns none of Black Dog's follow-up aura hits either.
//   The player handlers first check that the player's vtable is Nathan's, so other characters run native code; the
//   menu handlers (E7, E8, E9) decide by item id and Nathan's own save equipment, as Dana's.
// Fixes from Dana's, by the design review: Alive tests HP > 0 (stats +308 is not death); no thread_local (the draw
// and weapon scopes: plain globals tagged with the drawing thread's id); one heart hook; Black Dog's heal through the
// game's recovery, on the caster's machine only.
//   E4  82412880 Character Select / 823D7170 palette lookup (only with the art): his costume 8 at the costume rows
//       (kCostumePalette) in the preview and the portraits, as in the stage.
#pragma once

#include <algorithm>
#include <array>
#include <atomic>
#include <cmath>
#include <vector>

#include "hubcore.h"
#include "gamecore.h"   // (the settings reader, the guest helpers: audit A1)

namespace nathan {

using hubcore::rd;
using hubcore::rd8;
using hubcore::rdf;
using hubcore::wr;
using hubcore::wr8;
using hubcore::wrf;
static uint64_t& r(void* ctx, int n) { return reg(ctx, n); }
static double& f1(void* ctx) { return *(double*)((uint8_t*)ctx + 0x158); }

constexpr uint32_t kEntityManager = 0x8291D9F0, kFnGame = 0x82223348, kFnLocalPlayer = 0x8245CCE8, kFnMpGain = 0x8244E3C8,
                   kMartialItems = 0x8AD, kSubweaponItems = 0x60F;
// Dana's player block (the module's: Simon's 844 bytes, then Nathan's 8192-byte extension)
constexpr uint32_t kOriginalSize = 844, kDss = kOriginalSize, kAttribute = 1016, kAction = 1056, kProgress = 1536,
                   kPairLevel = 1580, kMasteryCarry = 1600, kMoving = 1564, kProjControl = 2752, kAllState = 3136,
                   kNet = 7744, kNetQueue = 16;
constexpr uint32_t kActionMercury = 0, kActionVenus = 1, kActionUranus = 2, kActionJupiter = 3, kActionPluto = 4,
                   kActionUnavailable = 5, kActionDiana = 6, kActionApollo = 7, kActionSaturn = 8, kActionMars = 9,
                   kActionNeptune = 10;
// (venus_item order -> action: Venus, Jupiter, Mars, Diana, Apollo, Neptune, Saturn, Uranus, Pluto)
constexpr uint32_t kActionOfCard[9] = {kActionVenus, kActionJupiter, kActionMars, kActionDiana, kActionApollo,
                                       kActionNeptune, kActionSaturn, kActionUranus, kActionPluto};
// Dana's numbers from CotM's tables (nathan_dss_state.h)
constexpr uint32_t kMercuryElements[10] = {0x100, 0x200, 0, 0, 0x8000, 0x2000, 0, 0x400, 0x800, 0x1000};
constexpr unsigned kVenusStrength[10] = {112, 100, 100, 100, 100, 100, 100, 100, 71, 141};
constexpr unsigned kCardCopyCap = 9;

// ---- settings and data
const char* const kKeys[] = {"player_vtable", "character_id", "whip_item", "mercury_item", "venus_item", "salamander_item",
                             "pair_text_first", "martial_art", "net_tag_a", "net_tag_b", "bonus_at_max", "mastery_bonus",
                             "heart_mp_multiplier", "whip_weapon", "card_render_list", "card_depth", "healing_at_max"};
constexpr int kNumKeys = (int)(sizeof kKeys / sizeof kKeys[0]);
struct Config {
  uint32_t vtable, character, whip, mercury, venus, salamander, pair_text, martial, tag_a, tag_b;
  float bonus_at_max, mastery_bonus, heart_mult;
  uint32_t whip_weapon, card_list;
  float card_depth, healing_at_max;
  uint16_t menu_mp[100];
  float crash_cost[7];
};
static Config g_cfg;
static gc::Settings g_set;
static SRWLOCK g_set_lock = SRWLOCK_INIT;
static std::atomic<bool> g_ok;   // (set last, after the values: the unlocked readers see them whole)

// ---- the DSS art's numbers (nathan-dss.dat sections 3-15: Dana's generated tables, from the art build)
struct Pose {
  uint32_t frame, ticks;
};
struct Seq {
  uint32_t offset, count, ticks;
};
struct Core {
  uint32_t frame;
  int32_t x, y;
  uint32_t sx, sy;
};
enum : uint32_t { kListJupiterFire = 1, kListDianaFire, kListApolloBomb, kListApolloBlast, kListSaturnBat,
                  kListSaturnBatAttack, kListSaturnFire, kListNeptuneFire, kListFireImpact, kListApolloBody, kListCrashBody,
                  kListMarsBody0, kListMarsFire0, kListMarsBody1, kListMarsFire1, kListMarsBody2, kListMarsFire2,
                  kListCrashKnife, kListCrashAxe, kListCrashCross, kListCrashBible, kListCrashJavelin, kListCrashHoly,
                  kListCrashRock, kListSummonEnter, kListSummonFloat, kListSummonExit, kListBlackDogAura, kNumLists };
enum : int { kCBaseFrames, kCGoldPalette, kCWhitePalette, kCCostumePalette, kCGoldLevels, kCWhiteLevels, kCCastSlot,
             kCAllDssFirst, kCAllDssBodyFirst, kCAllDssEnd, kCSalamanderFirst, kCCardArtFirst, kCSummonBeam,
             kCSummonEffectFrames, kNumConstants };
constexpr uint32_t kSummonCoreRows = 10, kSummonCoreTicks = 448;
struct ArtData {
  uint32_t c[kNumConstants];
  float summon_opacity;
  std::vector<uint8_t> tintable;
  std::vector<uint32_t> effects, salamander;
  std::vector<Pose> lists[kNumLists], all_poses;
  std::vector<Seq> seqs;
  std::vector<std::array<uint32_t, 16>> fx, body;
  uint32_t wind[3][4][4], wind_charge[4], summon_effects[10], shield[3];
  std::vector<std::array<int32_t, 4>> aura_bounds;
  std::vector<Core> cores;
  uint32_t have;   // (bit per section 3..15)
};
static ArtData* g_art;           // (made at boot; null until the art sections are read)
static std::atomic<bool> g_art_ok;   // (every art section there and checked)

// one art section into g_art (made here); false: refused (logged by the caller)
static bool art_section(uint32_t sid, const uint8_t* p, size_t len, const char** why) {
  if (!g_art) g_art = new ArtData();
  ArtData& a = *g_art;
  if (sid >= 3 && sid <= 15 && (a.have & (1u << sid))) return *why = "an art section is there twice", false;
  auto u32 = [&](size_t o) { return (uint32_t)p[o] | (uint32_t)p[o + 1] << 8 | (uint32_t)p[o + 2] << 16 | (uint32_t)p[o + 3] << 24; };
  auto need = [&](bool ok, const char* w) { return ok || (*why = w, false); };
  switch (sid) {
    case 3:
      if (!need(len == 4 * kNumConstants + 4, "section 3 is not 60 bytes")) return false;
      for (int k = 0; k < kNumConstants; k++) a.c[k] = u32(4 * k);
      memcpy(&a.summon_opacity, p + 4 * kNumConstants, 4);
      break;
    case 4:
      a.tintable.assign(p, p + len);
      break;
    case 5:
      if (!need(len % 4 == 0, "section 5 is not whole u32s")) return false;
      a.effects.resize(len / 4);
      for (size_t k = 0; k < len / 4; k++) a.effects[k] = u32(4 * k);
      break;
    case 6: {
      if (!need(len >= 4 && (len - 4) % 4 == 0 && u32(0) == (len - 4) / 4, "section 6's count does not fit")) return false;
      a.salamander.resize(u32(0));
      for (size_t k = 0; k < a.salamander.size(); k++) a.salamander[k] = u32(4 + 4 * k);
      std::sort(a.salamander.begin(), a.salamander.end());
      break;
    }
    case 7: {
      if (!need(len >= 4, "section 7 is empty")) return false;
      size_t at = 4;
      for (uint32_t i = 0, n = u32(0); i < n; i++) {
        if (!need(at + 8 <= len, "section 7 ends inside a list header")) return false;
        uint32_t id = u32(at), count = u32(at + 4);
        at += 8;
        if (!need(id >= 1 && id < kNumLists && count >= 1 && count <= 4096 && count * 8 <= len - at, "section 7 has a bad list"))
          return false;
        a.lists[id].resize(count);
        for (uint32_t k = 0; k < count; k++) a.lists[id][k] = {u32(at + 8 * k), u32(at + 8 * k + 4)};
        at += 8 * count;
      }
      break;
    }
    case 8:
      if (!need(len % 8 == 0, "section 8 is not whole poses")) return false;
      a.all_poses.resize(len / 8);
      for (size_t k = 0; k < len / 8; k++) a.all_poses[k] = {u32(8 * k), u32(8 * k + 4)};
      break;
    case 9:
      if (!need(len % 12 == 0, "section 9 is not whole sequences")) return false;
      a.seqs.resize(len / 12);
      for (size_t k = 0; k < len / 12; k++) a.seqs[k] = {u32(12 * k), u32(12 * k + 4), u32(12 * k + 8)};
      break;
    case 10:
    case 11: {
      if (!need(len % 64 == 0, "section 10/11 is not whole rows of 16")) return false;
      auto& rows = sid == 10 ? a.fx : a.body;
      rows.resize(len / 64);
      for (size_t k = 0; k < rows.size(); k++)
        for (int j = 0; j < 16; j++) rows[k][j] = u32(64 * k + 4 * j);
      break;
    }
    case 12:
      if (!need(len == 52 * 4, "section 12 is not 52 u32s")) return false;
      for (int k = 0; k < 48; k++) (&a.wind[0][0][0])[k] = u32(4 * k);
      for (int k = 0; k < 4; k++) a.wind_charge[k] = u32(4 * (48 + k));
      break;
    case 13:
      if (!need(len == 13 * 4, "section 13 is not 13 u32s")) return false;
      for (int k = 0; k < 10; k++) a.summon_effects[k] = u32(4 * k);
      for (int k = 0; k < 3; k++) a.shield[k] = u32(4 * (10 + k));
      break;
    case 14:
      if (!need(len % 16 == 0, "section 14 is not whole bounds")) return false;
      a.aura_bounds.resize(len / 16);
      for (size_t k = 0; k < a.aura_bounds.size(); k++)
        for (int j = 0; j < 4; j++) a.aura_bounds[k][j] = (int32_t)u32(16 * k + 4 * j);
      break;
    case 15:
      if (!need(len == kSummonCoreRows * kSummonCoreTicks * 20, "section 15 is not 10 x 448 cores")) return false;
      a.cores.resize(kSummonCoreRows * kSummonCoreTicks);
      for (size_t k = 0; k < a.cores.size(); k++)
        a.cores[k] = {u32(20 * k), (int32_t)u32(20 * k + 4), (int32_t)u32(20 * k + 8), u32(20 * k + 12), u32(20 * k + 16)};
      break;
    default:
      return true;
  }
  a.have |= 1u << sid;
  return true;
}
// every art section there, every frame inside the sprite (frames < kAllDssEnd; 0xFFFFFFFF "none" in body effects, 0
// "no core" in the cores), every sequence inside kAllPoses: then the art handlers draw
static bool art_check(const char** why) {
  if (!g_art) return *why = "no art sections", false;
  const ArtData& a = *g_art;
  for (uint32_t s = 3; s <= 15; s++)
    if (!(a.have & (1u << s))) return *why = "an art section is missing", false;
  uint32_t end = a.c[kCAllDssEnd];
  auto frame_ok = [&](uint64_t f) { return f < end; };
  auto sum = [&](int i, int j) { return (uint64_t)a.c[i] + a.c[j]; };
  if (!(end > 0 && end < 65536 && a.c[kCBaseFrames] && a.c[kCBaseFrames] <= end && a.c[kCAllDssFirst] <= a.c[kCAllDssBodyFirst] &&
        a.c[kCAllDssBodyFirst] <= end && a.c[kCGoldLevels] >= 1 && a.c[kCGoldLevels] <= 255 && a.c[kCWhiteLevels] >= 1 &&
        a.c[kCWhiteLevels] <= 255 && sum(kCGoldPalette, kCGoldLevels) <= 256 && sum(kCWhitePalette, kCWhiteLevels) <= 256 &&
        a.c[kCCostumePalette] + (std::max)(sum(kCGoldPalette, kCGoldLevels), sum(kCWhitePalette, kCWhiteLevels)) <= 256 &&
        a.c[kCSummonEffectFrames] >= 1 && a.c[kCSummonEffectFrames] <= kSummonCoreTicks &&
        frame_ok(a.c[kCSummonBeam]) && frame_ok((uint64_t)a.c[kCCardArtFirst] + 39) && std::isfinite(a.summon_opacity) &&
        a.summon_opacity >= 0 && a.summon_opacity <= 1))
    return *why = "section 3's numbers are out of range", false;
  if (a.tintable.size() != a.c[kCBaseFrames] || a.effects.size() != a.c[kCBaseFrames]) return *why = "sections 4/5 are not kBaseFrames long", false;
  for (uint32_t f : a.effects)
    if (f != 0xFFFFFFFFu && !frame_ok(f)) return *why = "a body effect frame is outside the sprite", false;
  for (uint32_t f : a.salamander)
    if (!frame_ok(f)) return *why = "a Salamander body frame is outside the sprite", false;
  for (uint32_t id = 1; id < kNumLists; id++) {
    if (a.lists[id].empty()) return *why = "a pose list is missing", false;
    for (const Pose& q : a.lists[id])
      if (!frame_ok(q.frame)) return *why = "a pose list frame is outside the sprite", false;
  }
  for (const Pose& q : a.all_poses)
    if (!frame_ok(q.frame)) return *why = "a kAllPoses frame is outside the sprite", false;
  for (const Seq& q : a.seqs)
    if (q.count && ((uint64_t)q.offset + q.count > a.all_poses.size())) return *why = "a sequence runs past kAllPoses", false;
  // (fx/body rows name sequences: one outside kAllSequences draws nothing, as Dana's AllSequenceFrame)
  for (const auto& w : a.wind)
    for (const auto& x : w)
      for (uint32_t f : x)
        if (!frame_ok(f)) return *why = "a wind frame is outside the sprite", false;
  for (uint32_t f : a.wind_charge)
    if (!frame_ok(f)) return *why = "a wind charge frame is outside the sprite", false;
  for (uint32_t f : a.summon_effects)
    if (!frame_ok((uint64_t)f + a.c[kCSummonEffectFrames] - 1)) return *why = "a summon effect runs outside the sprite", false;
  for (uint32_t f : a.shield)
    if (!frame_ok(f)) return *why = "a moving shield frame is outside the sprite", false;
  if (a.aura_bounds.size() < a.lists[kListBlackDogAura].size() || a.lists[kListBlackDogAura].size() < 7)
    return *why = "the Black Dog aura needs 7 poses and their bounds", false;
  for (const Core& q : a.cores)
    if (q.frame && !frame_ok(q.frame)) return *why = "a summon core frame is outside the sprite", false;
  return true;
}

// the data file's sections into g_cfg (and the art's into g_art); false (logged) on anything out of shape in 1-2
static bool read_data(const char* id) {
  std::wstring dir = hub::data_path(id);
  if (dir.empty()) return false;
  FILE* f = _wfopen((dir + L"\\nathan-dss.dat").c_str(), L"rb");
  if (!f) return logf("nathan-dss: no data file nathan-dss.dat: the feature does nothing"), false;
  std::vector<uint8_t> d;
  uint8_t buf[4096];
  for (size_t n; (n = fread(buf, 1, sizeof buf, f)) > 0 && d.size() < (1u << 22);) d.insert(d.end(), buf, buf + n);
  fclose(f);
  auto u32 = [&](size_t o) { return (uint32_t)d[o] | (uint32_t)d[o + 1] << 8 | (uint32_t)d[o + 2] << 16 | (uint32_t)d[o + 3] << 24; };
  if (d.size() < 12 || memcmp(d.data(), "HODNTD1\0", 8)) return logf("nathan-dss: nathan-dss.dat is not a HODNTD1 file: the feature does nothing"), false;
  uint32_t count = u32(8);
  size_t at = 12;
  bool have_mp = false, have_crash = false;
  const char* art_bad = nullptr;
  for (uint32_t i = 0; i < count; i++) {
    if (at + 8 > d.size()) return logf("nathan-dss: nathan-dss.dat ends inside its section table: the feature does nothing"), false;
    uint32_t sid = u32(at), len = u32(at + 4);
    at += 8;
    if (len > d.size() - at) return logf("nathan-dss: nathan-dss.dat section %u runs past the file: the feature does nothing", (unsigned)sid), false;
    if ((sid == 1 && have_mp) || (sid == 2 && have_crash))
      return logf("nathan-dss: nathan-dss.dat has section %u twice: the feature does nothing", (unsigned)sid), false;
    if (sid == 1) {
      if (len != 200) return logf("nathan-dss: nathan-dss.dat section 1 is %u bytes, not 200", (unsigned)len), false;
      for (int k = 0; k < 100; k++) g_cfg.menu_mp[k] = (uint16_t)(d[at + 2 * k] | d[at + 2 * k + 1] << 8);
      have_mp = true;
    } else if (sid == 2) {
      if (len != 28) return logf("nathan-dss: nathan-dss.dat section 2 is %u bytes, not 28", (unsigned)len), false;
      for (int k = 0; k < 7; k++) {
        uint32_t v = u32(at + 4 * k);
        memcpy(&g_cfg.crash_cost[k], &v, 4);
        if (!std::isfinite(g_cfg.crash_cost[k]) || g_cfg.crash_cost[k] < 0 || g_cfg.crash_cost[k] > 999)
          return logf("nathan-dss: nathan-dss.dat crash cost %d is not in 0..999", k), false;
      }
      have_crash = true;
    } else if (sid >= 3 && sid <= 15) {
      const char* why = nullptr;
      if (!art_section(sid, d.data() + at, len, &why)) art_bad = why;
    }
    at += len;
  }
  if (!have_mp || !have_crash) return logf("nathan-dss: nathan-dss.dat lacks section %d: the feature does nothing", have_mp ? 2 : 1), false;
  // the art (sections 3-15): its handlers draw only with all of it (the others run without)
  if (!art_bad) art_check(&art_bad);
  if (art_bad) logf("nathan-dss: no DSS art (%s): the frame remap, the layers and the whip clips do nothing", art_bad);
  else g_art_ok = true;
  return true;
}
static bool ready() {
  AcquireSRWLockExclusive(&g_set_lock);
  if (!g_set.loaded) {
    g_set.loaded = true;
    const char* id = "nathan-dss";
    using gc::need;
    using gc::opt;
    const gc::Settings& s = g_set;
    if (gc::read_settings(id, kKeys, kNumKeys, g_set) && need(id, s, kKeys, 0, 0x80000000u, 0x9FFFFFFFu, true) &&
        need(id, s, kKeys, 1, 1, 16, true) && need(id, s, kKeys, 2, 1, 65535, true) && need(id, s, kKeys, 3, 1, 65535, true) &&
        need(id, s, kKeys, 4, 1, 65535, true) && need(id, s, kKeys, 5, 1, 65535, true) &&
        need(id, s, kKeys, 6, 0, 4294967295.0 - 100, true) && need(id, s, kKeys, 7, 11, 63, true) && read_data(id)) {
      g_cfg.vtable = (uint32_t)s.v[0];
      g_cfg.character = (uint32_t)s.v[1];
      g_cfg.whip = (uint32_t)s.v[2];
      g_cfg.mercury = (uint32_t)s.v[3];
      g_cfg.venus = (uint32_t)s.v[4];
      g_cfg.salamander = (uint32_t)s.v[5];
      g_cfg.pair_text = (uint32_t)s.v[6];
      g_cfg.martial = (uint32_t)s.v[7];
      g_cfg.tag_a = (uint32_t)opt(id, s, kKeys, 8, 0, 65535, 0x4E41, true);
      g_cfg.tag_b = (uint32_t)opt(id, s, kKeys, 9, 0, 65535, 0x5448, true);
      g_cfg.bonus_at_max = (float)opt(id, s, kKeys, 10, 1, 10, 2);
      g_cfg.mastery_bonus = (float)opt(id, s, kKeys, 11, 0, 10, 0.2);
      g_cfg.heart_mult = (float)opt(id, s, kKeys, 12, 1, 10, 2);
      g_cfg.whip_weapon = (uint32_t)opt(id, s, kKeys, 13, 1, 65535, 0x91, true);
      g_cfg.card_list = (uint32_t)opt(id, s, kKeys, 14, 0, 10, 6, true);
      g_cfg.card_depth = (float)opt(id, s, kKeys, 15, 0, 1e6, 60000);
      g_cfg.healing_at_max = (float)opt(id, s, kKeys, 16, 1, 10, 2);
      // (the card ranges and the whip must not overlap: the menu handlers decide by item id alone)
      auto in = [](uint32_t x, uint32_t first, uint32_t n) { return x >= first && x < first + n; };
      bool clash = in(g_cfg.mercury, g_cfg.venus, 9) || in(g_cfg.mercury, g_cfg.salamander, 10) ||
                   in(g_cfg.whip, g_cfg.venus, 9) || in(g_cfg.whip, g_cfg.salamander, 10) || g_cfg.whip == g_cfg.mercury ||
                   in(g_cfg.venus, g_cfg.salamander, 10) || in(g_cfg.salamander, g_cfg.venus, 9);
      if (clash) {
        logf("nathan-dss: settings: the whip, Mercury, the Action and the Attribute card ids overlap: the feature does nothing");
        ReleaseSRWLockExclusive(&g_set_lock);
        return false;
      }
      logf("nathan-dss: character %u, player vtable %08X, whip item %u, cards %u/%u/%u", (unsigned)g_cfg.character,
           (unsigned)g_cfg.vtable, (unsigned)g_cfg.whip, (unsigned)g_cfg.mercury, (unsigned)g_cfg.venus,
           (unsigned)g_cfg.salamander);
      g_set.ok = true;
      g_ok = true;
    }
  }
  bool ok = g_set.ok;
  ReleaseSRWLockExclusive(&g_set_lock);
  return ok;
}

// ---- Dana's guest helpers (nathan_dss_guest.h, nathan_progress_guest.h), on hubcore's SEH accesses
struct DssState {   // (player +844, 52 bytes, plus attribute +1016, hold +1020, action +1056)
  uint32_t enabled, previous_rb, motion_table, paid_swing;
  float pulse_time, cast_remaining, fade_remaining;
  uint32_t drawn_frame, canonical_frame, draw_count, attribute;
  float hold_time;
  uint32_t action;
  uint32_t Element() const { return kMercuryElements[attribute < 10 ? attribute : 0]; }
  float Defense() const { return attribute == 1 ? 1.25f : attribute == 8 ? 2.0f : attribute == 9 ? .5f : 1.0f; }
};
static DssState load(uint8_t* b, uint32_t p) {
  uint32_t q = p + kDss;
  return {rd(b, q), rd(b, q + 4), rd(b, q + 8), rd(b, q + 12), rdf(b, q + 16), rdf(b, q + 20), rdf(b, q + 24),
          rd(b, q + 28), rd(b, q + 32), rd(b, q + 36), rd(b, p + kAttribute), rdf(b, p + 1020), rd(b, p + kAction)};
}
static uint32_t entity(uint8_t* b, uint32_t handle) { return hubcore::entity_of(b, handle); }
static uint32_t player_of(uint8_t* b, uint32_t owner) { return owner && (rd(b, owner + 8) & 2) ? rd(b, owner + 0x924) : 0; }
// Nathan's player component (0 for anyone else)
static uint32_t nathan_player(uint8_t* b, uint32_t owner) {
  uint32_t p = player_of(b, owner);
  return p && rd(b, p) == g_cfg.vtable ? p : 0;
}
// an enemy's position: in game (v0.6.0, 2026-11-24) the objects with type flag 4 keep it at +0x58/+0x5C (+0x40, a
// player's position, which Dana read for enemies, holds 0 for them); +0x40 when +0x58 holds nothing (the module's
// EnemyPosition, tools/nathanmodule)
static bool enemy_position(uint8_t* b, uint32_t enemy, float* x, float* y) {
  *x = rdf(b, enemy + 0x58), *y = rdf(b, enemy + 0x5C);
  if (*x == 0 && *y == 0) *x = rdf(b, enemy + 0x40), *y = rdf(b, enemy + 0x44);
  return std::isfinite(*x) && std::isfinite(*y) && !(*x == 0 && *y == 0);
}
static uint32_t owner_of(uint8_t* b, uint32_t p) {   // (the motion table callback's owner + 0x74, as Dana's Owner)
  uint32_t table = rd(b, p + kDss + 8);
  if (table < 0x74) return 0;
  uint32_t owner = table - 0x74;
  return player_of(b, owner) == p ? owner : 0;
}
static bool local_player(uint8_t* b, uint32_t p) {
  uint32_t owner = owner_of(b, p);
  return !owner || rd(b, owner + 0x930) == 1;
}
static bool alive(uint8_t* b, uint32_t p) {   // (HP > 0; Dana's also tested stats +308, which is not death)
  uint32_t stats = rd(b, p + 88);
  return stats && rdf(b, stats + 4) > 0;
}
static uint32_t action_of(uint8_t* b, uint32_t p) {
  if (!local_player(b, p)) return rd(b, p + kNet + 72);   // (a copy plays the pair its owner announced)
  uint32_t owner = owner_of(b, p), e = owner ? rd(b, owner + 0x9C8) : 0;
  if (!e || rd(b, e) != g_cfg.whip) return kActionUnavailable;
  uint32_t card = rd(b, e + 48);
  if (card == g_cfg.mercury) return kActionMercury;
  return card >= g_cfg.venus && card < g_cfg.venus + 9 ? kActionOfCard[card - g_cfg.venus] : kActionUnavailable;
}
static uint32_t attribute_of(uint8_t* b, uint32_t p) {
  if (action_of(b, p) == kActionUnavailable) return 10;
  if (!local_player(b, p)) {
    uint32_t a = rd(b, p + kNet + 76);
    return a < 10 ? a : 10;
  }
  uint32_t card = rd(b, rd(b, owner_of(b, p) + 0x9C8) + 52);
  return card >= g_cfg.salamander && card < g_cfg.salamander + 10 ? card - g_cfg.salamander : 10;
}
static bool active_dss(uint8_t* b, uint32_t p, const DssState& s) {
  return s.enabled && s.action == action_of(b, p) && s.attribute < 10 && s.attribute == attribute_of(b, p);
}
static bool active_progress(uint8_t* b, uint32_t p, const DssState& s) { return active_dss(b, p, s) && alive(b, p); }
static float pair_level(uint8_t* b, uint32_t p) {
  float level = rdf(b, p + kPairLevel);
  return level >= 1 && level <= kCardCopyCap ? level : 1;
}
static float pair_growth(uint8_t* b, uint32_t p, float at_max) { return 1 + (at_max - 1) * (pair_level(b, p) - 1) / (kCardCopyCap - 1); }
static float pair_bonus(uint8_t* b, uint32_t p, float m) { return m > 1 ? 1 + (m - 1) * pair_growth(b, p, g_cfg.bonus_at_max) : m; }
static double pair_percent(uint8_t* b, uint32_t p, unsigned percent) {
  return percent > 100 ? 100 + (percent - 100) * (double)pair_growth(b, p, g_cfg.bonus_at_max) : percent;
}
static float card_bonus(uint8_t* b, uint32_t p) { return (std::min)(20u, rd(b, p + kProgress)) * .02f; }
static float time_bonus(uint8_t* b, uint32_t p) {
  float t = (std::max)(0.0f, rdf(b, p + kProgress + 4) + rdf(b, p + kProgress + 8));
  return (std::min)(20u, std::isfinite(t) ? (unsigned)(std::min)(t / 360, 1e6f) : 0u) * .01f;
}
static float attack_bonus(uint8_t* b, uint32_t p, const DssState& s) {
  if (!active_progress(b, p, s) || s.attribute != 7) return 1;
  return pair_bonus(b, p, s.action == kActionVenus ? 1 + card_bonus(b, p) : s.action == kActionPluto ? 1 + time_bonus(b, p) : 1);
}
static float dss_defense(uint8_t* b, uint32_t p, const DssState& s) {
  if (s.action == kActionVenus) return pair_bonus(b, p, s.attribute == 3 ? 1 + card_bonus(b, p) : s.Defense());
  return pair_bonus(b, p, s.action == kActionPluto && s.attribute == 4 ? 1 + time_bonus(b, p) : 1);
}
static bool active_pluto(uint8_t* b, uint32_t p, unsigned a) {
  DssState s = load(b, p);
  return s.action == kActionPluto && s.attribute == a && active_dss(b, p, s) && alive(b, p);
}
static bool moving_shield(uint8_t* b, uint32_t p) {   // (Jupiter + Golem while walking: Dana's MovingShield)
  if (!p || !(rd(b, p + kMoving) & 1)) return false;
  DssState s = load(b, p);
  uint32_t state = rd(b, p + 0x60), input = state ? rd(b, state + 12) : 0, horizontal = input ? rd(b, input) & 3 : 0;
  return s.action == kActionJupiter && s.attribute == 6 && active_progress(b, p, s) && horizontal && horizontal != 3;
}
// the save model (GameData +0x1018: the game's own in-memory 3B00 save; inventory bytes at +0x3E8, count in the high nibble)
static uint32_t inventory(void* ctx, uint8_t* b) {
  uint64_t a[1] = {0}, g = 0;
  return hub::call(ctx, b, kFnGame, a, 1, &g) && (uint32_t)g ? (uint32_t)g + 0x1018 : 0;
}
static unsigned card_copies(uint8_t* b, uint32_t save, uint32_t item) {
  return save && item < 0x208B ? (std::min)(kCardCopyCap, (unsigned)(rd8(b, save + 0x3E8 + item) >> 4)) : 0;
}
static float pair_level_for(unsigned a, unsigned c) {
  return std::clamp(((std::min)(a, kCardCopyCap) + (std::min)(c, kCardCopyCap)) * .5f, 1.0f, (float)kCardCopyCap);
}
static unsigned crash_family(uint32_t item) {   // (Dana's: the B slot's sub-weapon chooses the Item Crash)
  if (item >= kSubweaponItems && item <= kSubweaponItems + 5) return item - kSubweaponItems;
  switch (item) {
    case 0x61B: return 6;
    case 0x61C: return 3;
    case 0x61D: return 2;
    case 0x61E: return 1;
    case 0x61F: return 0;
    default: return 7;
  }
}
// the equipped Action card as a pair row (0 Mercury, 1..9 venus_item order; 10 none)
static unsigned action_row(uint32_t card) {
  return card == g_cfg.mercury ? 0 : card >= g_cfg.venus && card < g_cfg.venus + 9 ? card - g_cfg.venus + 1 : 10;
}
// Nathan's equipment slots in the save model (character character_id - 1's 15 slots)
static uint32_t save_equipment(uint32_t save) { return save + 0x28 + (g_cfg.character - 1) * 15 * 4; }

// ---- E1 8244CA98 spawn event (owner r3, id r4, kind r5, sub r6, tags r9/r10): queue a remote Nathan's DSS event
static void spawn_event(const hub::Next& next, void* ctx, uint8_t* b) {
  uint32_t owner = (uint32_t)r(ctx, 3);
  if (g_ok.load(std::memory_order_acquire) && owner && (uint32_t)r(ctx, 5) == 11 && (int32_t)r(ctx, 6) == 1 &&
      ((uint32_t)r(ctx, 9) & 0xFFFF) == g_cfg.tag_a && ((uint32_t)r(ctx, 10) & 0xFFFF) == g_cfg.tag_b) {
    uint32_t p = nathan_player(b, owner);
    if (p && rd(b, owner + 0x930) != 1) {   // (not this machine's Nathan: his copy here replays it)
      uint32_t id = (uint32_t)r(ctx, 4) & 0xFFFF, written = rd(b, p + kNet), read = rd(b, p + kNet + 4);
      if (written - read >= kNetQueue) wr(b, p + kNet + 4, written - kNetQueue + 1);   // (full: drop the oldest)
      wr(b, p + kNet + 8 + (written % kNetQueue) * 4, id);
      wr(b, p + kNet, written + 1);
    }
  }
  next(ctx, b);
}

// ---- E5 8245BCA8 heart pickup (r3 the pickup; its +0x68 the collector's handle): Venus + Manticore doubles the MP
static void heart_pickup(const hub::Next& next, void* ctx, uint8_t* b) {
  uint32_t owner = g_ok.load(std::memory_order_acquire) ? entity(b, rd(b, (uint32_t)r(ctx, 3) + 0x68)) : 0;
  uint32_t p = owner ? nathan_player(b, owner) : 0, stats = p ? rd(b, p + 88) : 0;
  float before = stats ? rdf(b, stats + 8) : 0;
  next(ctx, b);
  if (!stats) return;
  DssState s = load(b, p);
  if (!(s.action == kActionVenus && s.attribute == 5 && active_dss(b, p, s) && alive(b, p))) return;
  double gain = (double)(rdf(b, stats + 8) - before) * (g_cfg.heart_mult - 1);
  if (!(gain > 0) || !std::isfinite(gain)) return;
  uint64_t a[4] = {owner, 0, 0, 0};   // (flags as the heart path's own call at 8245BD60: r5 0, r6 0)
  hub::call(ctx, b, kFnMpGain, a, 4, nullptr, &gain, nullptr);   // (the game's own MP gain and its clamp)
}

// ---- E7 823C90C0 item description (item r3) -> text id r3: an Attribute card's pair with the equipped Action card
static void item_text(const hub::Next& next, void* ctx, uint8_t* b) {
  uint32_t item = (uint32_t)r(ctx, 3);
  next(ctx, b);
  if (!g_ok.load(std::memory_order_acquire) || item < g_cfg.salamander || item >= g_cfg.salamander + 10) return;
  uint32_t save = inventory(ctx, b), e = save ? save_equipment(save) : 0;
  if (!e || rd(b, e) != g_cfg.whip) return;
  unsigned row = action_row(rd(b, e + 12 * 4));
  if (row < 10) r(ctx, 3) = g_cfg.pair_text + row * 10 + (item - g_cfg.salamander);
}

// ---- E8 823E4AB0 menu footer (item r3, left/right value r4/r5, show left/right r6/r7) -> layout r3
static void menu_footer(const hub::Next& next, void* ctx, uint8_t* b) {
  uint32_t item = (uint32_t)r(ctx, 3), left = (uint32_t)r(ctx, 4), right = (uint32_t)r(ctx, 5), show_left = (uint32_t)r(ctx, 6),
           show_right = (uint32_t)r(ctx, 7);
  next(ctx, b);
  if (!g_ok.load(std::memory_order_acquire) || item < g_cfg.salamander || item >= g_cfg.salamander + 10) return;
  uint64_t kind = r(ctx, 3);
  uint32_t save = inventory(ctx, b);
  r(ctx, 3) = kind;   // (hub::call restores the context; kept explicit)
  uint32_t e = save ? save_equipment(save) : 0;
  if (!e || rd(b, e) != g_cfg.whip) return;
  uint32_t action = rd(b, e + 48);
  unsigned a = action_row(action), c = item - g_cfg.salamander;
  if (a >= 10) return;
  unsigned mp = g_cfg.menu_mp[a * 10 + c];
  if (a == 9 && c == 0) {   // (Pluto + Salamander: Item Crash, the equipped B sub-weapon's cost)
    unsigned family = crash_family(rd(b, e + 8 * 4));
    mp = family < 7 ? (unsigned)g_cfg.crash_cost[family] : 0;
  }
  wr(b, left, (uint32_t)pair_level_for(card_copies(b, save, action), card_copies(b, save, item)));
  wr8(b, show_left, 1);
  wr(b, right, mp);
  wr8(b, show_right, mp != 0);
  r(ctx, 3) = 1;   // ("LV. n" left, "MP n" right)
}

// ---- E9 823ED2E0 Martial Arts page (page r3): the Tackle's input row on its two text widgets
constexpr uint32_t kScrBytes = 0x400;   // (the feature's guest block: the row text now, sprite copies with the art)
constexpr uint32_t kMartialRowWidgets[2] = {0x821D34B4u, 0x821D356Cu};
constexpr uint8_t kButtonGlyph[9] = {0x41, 0x42, 0x58, 0x59, 0x5F, 0x60, 0x5D, 0x5E, 0x3C};
static void martial_page(const hub::Next& next, void* ctx, uint8_t* b) {
  uint32_t page = (uint32_t)r(ctx, 3);
  next(ctx, b);
  if (!g_ok.load(std::memory_order_acquire) || !page) return;
  uint32_t count = rd(b, page + 0xB8);
  for (uint32_t k = 0; k < count && k < 5; k++) {
    if (rd(b, page + 0xC4 + k * 4) != kMartialItems + g_cfg.martial) continue;
    uint32_t save = inventory(ctx, b), s = hub::block("nathan-dss", kScrBytes, ctx, b);
    if (!s) return;
    uint8_t button = save ? rd8(b, save) : 2;
    const uint8_t row[5] = {'3', '4', '5', button <= 8 ? kButtonGlyph[button] : (uint8_t)' ', 0};
    for (int i = 0; i < 5; i++) b[s + i] = row[i];   // (our own guest block)
    for (uint32_t table : kMartialRowWidgets) {
      uint32_t widget = rd(b, page + rd(b, table + k * 4) * 4);
      uint32_t holder = widget ? rd(b, widget + 0x10) : 0, label = holder ? rd(b, holder) : 0, fn = label ? rd(b, rd(b, label) + 8) : 0;
      if (!fn) continue;
      uint64_t a[3] = {label, s, 1};
      hub::call(ctx, b, fn, a, 3);   // (the widget's own set-text, vtable entry 2)
    }
  }
}

// ---- E11 8245D008 mastery award (handle r3, type r4, local index r5): Pluto + Mandragora adds mastery_bonus of it
static void mastery(const hub::Next& next, void* ctx, uint8_t* b) {
  uint32_t handle = (uint32_t)r(ctx, 3), type = (uint32_t)r(ctx, 4), local = (uint32_t)r(ctx, 5);
  uint32_t owner = g_ok.load(std::memory_order_acquire) ? entity(b, handle) : 0, p = owner ? nathan_player(b, owner) : 0;
  bool nathan = p && type == 1 && local < 50 && local_player(b, p);   // (mastery lives in this machine's save)
  uint32_t save = nathan ? inventory(ctx, b) : 0;
  uint32_t at = save ? save + 0x98E * 4 + ((g_cfg.character - 1) * 50 + local) * 4 : 0;
  uint32_t before = at ? rd(b, at) : 0;
  next(ctx, b);
  if (!at) return;
  DssState s = load(b, p);
  uint32_t after = rd(b, at);
  if (s.action != kActionPluto || s.attribute != 2 || !active_progress(b, p, s) || after <= before) return;
  // (Dana: + 20 % as fifths with the remainder carried; any mastery_bonus: hundredths carried)
  unsigned hundredths = (unsigned)std::lround(g_cfg.mastery_bonus * 100);
  unsigned scaled = (after - before) * hundredths + rd8(b, p + kMasteryCarry + local);
  wr8(b, p + kMasteryCarry + local, (uint8_t)(scaled % 100));
  wr(b, at, (std::min)(99999u, after + scaled / 100));
}

// ---- E12 8245D9A0 status summary (character r3, out r4): the DSS's effects on the menu's numbers
static void status_summary(const hub::Next& next, void* ctx, uint8_t* b) {
  uint32_t character = (uint32_t)r(ctx, 3), out = (uint32_t)r(ctx, 4);
  next(ctx, b);
  if (!g_ok.load(std::memory_order_acquire) || !out || (character != 0 && character != g_cfg.character)) return;
  uint64_t none[1] = {0}, h = 0;
  if (!hub::call(ctx, b, kFnLocalPlayer, none, 0, &h)) return;
  uint32_t p = nathan_player(b, entity(b, (uint32_t)h));
  if (!p) return;
  DssState s = load(b, p);
  if (!active_progress(b, p, s)) return;
  wrf(b, out + 0x18, rdf(b, out + 0x18) * dss_defense(b, p, s));
  float atk = attack_bonus(b, p, s);
  wrf(b, out + 0x10, rdf(b, out + 0x10) * atk);
  wrf(b, out + 0x14, rdf(b, out + 0x14) * atk);
  if (s.action != kActionVenus) return;
  wrf(b, out + 0x1C, (float)std::floor((double)rdf(b, out + 0x1C) * pair_percent(b, p, kVenusStrength[s.attribute]) / 100));
  if (s.attribute == 6) wrf(b, out + 0x20, (float)std::floor(rdf(b, out + 0x20) * 1.25));
  if (s.attribute == 2) wrf(b, out + 0x2C, (float)std::floor(rdf(b, out + 0x2C) * 1.25));
}

// ---- X2 82451AA8 physical DEF (owner r3 -> f1) and X3 82452658 attack value (owner r3 -> f1): the DSS's defence and
// attack multipliers on the whole value. Dana's exe hooks; the port's plan (NATHAN_PORT.md 2.3) was to fold them into
// the module's vtable getters (836D3700 at +0x314, 836D3670 at +0x30C), but the exe adds other terms after those:
// 82451AA8 = buff x (armour + c x (getter +0x314 + getter +0x2CC)), 82452658 = getter +0x30C + getter +0x2C4. So the
// multiplier stays here, after the native call, as Dana's (without his diagnostic counters at +1060..1068).
static void physical_defense(const hub::Next& next, void* ctx, uint8_t* b) {
  uint32_t owner = (uint32_t)r(ctx, 3);
  next(ctx, b);
  if (!g_ok.load(std::memory_order_acquire)) return;
  uint32_t p = nathan_player(b, owner);
  if (!p) return;
  DssState s = load(b, p);
  if (active_progress(b, p, s) && (s.action == kActionVenus || s.action == kActionPluto)) f1(ctx) *= dss_defense(b, p, s);
}
static void attack_value(const hub::Next& next, void* ctx, uint8_t* b) {
  uint32_t owner = (uint32_t)r(ctx, 3);
  next(ctx, b);
  if (!g_ok.load(std::memory_order_acquire)) return;
  uint32_t p = nathan_player(b, owner);
  if (p) f1(ctx) *= attack_bonus(b, p, load(b, p));
}

// ---- E13 8244BF10 incoming damage (owner r3, f1 power: negative heals, r7 damage type bits, r9 the attacker's handle)
// -> r3 (0 none, -1 refused): DSS defences, a DSS heal rectangle taken once per player
struct Seen {
  uint32_t owner, source;
};
static Seen g_heal_seen[8];
static uint32_t g_heal_next;
static SRWLOCK g_heal_lock = SRWLOCK_INIT;
static bool repeat_heal(uint32_t owner, uint32_t source) {
  AcquireSRWLockExclusive(&g_heal_lock);
  bool repeat = false, found = false;
  for (Seen& e : g_heal_seen)
    if (!found && e.owner == owner) {
      found = true;
      repeat = e.source == source;
      e.source = source;
    }
  if (!found) g_heal_seen[g_heal_next++ % 8] = {owner, source};
  ReleaseSRWLockExclusive(&g_heal_lock);
  return repeat;
}
constexpr uint32_t kColliderTable = 512;   // (Nathan's summon colliders carry their own vtable copy there, as Dana's)
// Whether src (a guest object) is one of Nathan's own colliders, whose heals E13 below takes once per (player, source):
// the behaviour engine's damage-rule absorb (v0.47) turns no hit from one into a heal, so that de-dup never sees a heal
// it didn't make
static bool own_collider(uint8_t* b, uint32_t source) {
  return g_ok.load(std::memory_order_acquire) && source && rd(b, source) == source + kColliderTable &&
         nathan_player(b, entity(b, rd(b, source + 0xA4)));
}
static void incoming(const hub::Next& next, void* ctx, uint8_t* b) {
  if (!g_ok.load(std::memory_order_acquire)) return next(ctx, b);
  uint32_t owner = (uint32_t)r(ctx, 3), p = nathan_player(b, owner);
  if (f1(ctx) < 0 && (uint32_t)r(ctx, 9)) {   // (a heal: one per DSS heal rectangle; any player)
    uint32_t source = entity(b, (uint32_t)r(ctx, 9));
    if (source && rd(b, source) == source + kColliderTable && nathan_player(b, entity(b, rd(b, source + 0xA4))) &&
        repeat_heal(owner, (uint32_t)r(ctx, 9))) {   // (a collider of Nathan's own: other features' carry +512 too)
      r(ctx, 3) = 0;
      return;
    }
  }
  if (!p) return next(ctx, b);
  uint32_t stats = rd(b, p + 88);
  float hp_before = stats ? rdf(b, stats + 4) : 0;
  DssState s = load(b, p);
  bool active = stats && active_dss(b, p, s) && alive(b, p) && s.cast_remaining <= 0;
  if (active && f1(ctx) >= 0) {
    if ((s.action == kActionPluto && s.attribute == 8) ||
        (s.action == kActionJupiter && s.attribute == 3 && rdf(b, p + kAllState + 48) > 0)) {
      r(ctx, 3) = (uint64_t)-1;
      return;
    }
    if (s.action == kActionNeptune) {   // (every Neptune pair: 50 % against its damage type)
      uint32_t a = s.attribute, physical = a == 2 ? 0x20 : a == 3 ? 0x40 : a == 6 ? 0x80 : 0, type = (uint32_t)r(ctx, 7);
      if (physical && (type & physical)) {
        f1(ctx) *= .5;
      } else if (s.Element() && (type & s.Element())) {
        f1(ctx) *= .5;
        if (rdf(b, p + kProjControl + 24) <= 0) wrf(b, p + kProjControl + 24, .5f);   // (the Neptune flash)
      }
    }
    if (s.action == kActionJupiter && s.attribute == 4) r(ctx, 7) = (uint32_t)r(ctx, 7) & ~0x8000u;
    if (s.action == kActionJupiter && s.attribute == 7) f1(ctx) *= .5;
    if (s.action == kActionPluto && s.attribute == 9) f1(ctx) = 1000000;
  }
  if (f1(ctx) >= 0 && moving_shield(b, p)) {
    wr(b, p + 1568, rd(b, p + 1568) + 1);
    r(ctx, 3) = (uint64_t)-1;
    return;
  }
  next(ctx, b);
  if (active && s.action == kActionJupiter && s.attribute == 3 && rdf(b, stats + 4) < hp_before) wrf(b, p + kAllState + 48, 4);
}

// ================================================================================ batch 2: drawing, whip clips, contact
// Dana's art helpers (nathan_dss_state.h, nathan_uranus_guest.h, nathan_projectiles_guest.h, nathan_dss_combinations.h,
// nathan_card_swap_guest.h), on the tables of nathan-dss.dat
constexpr float kCotmHz = 59.72750057f, kPulseSeconds = 128.0f / kCotmHz, kFadeSeconds = 32.0f / kCotmHz;
constexpr uint32_t kFnSpriteDraw = 0x823D2648, kFnSpriteLookup = 0x823D2520, kFnRecover = 0x8244E268;
constexpr uint32_t kCardSprite = 1088, kSpriteBytes = 192, kSwapHeld = 1032, kCardDrawCount = 1052, kSummonData = 1280,
                   kSummonSprite = 1344, kFxLookupSprite = 2816, kFxResource = 3008, kShadowHistory = 3328,
                   kProjData = 1728, kProjCount = 16, kProjBytes = 64, kSummonContacts = 7856, kSummonContactCount = 8,
                   kSummonContactBytes = 40, kWhipFlags = 1024, kWhipDamage = 1028;
constexpr uint32_t kProjNone = 0, kProjCrash = 7, kProjSticky = 11, kFaceLeft = 4, kWasHit = 2, kDieOnHit = 1;
constexpr uint32_t kProjTag = 0x44535350, kSummonParticleTag = 0x44535355, kSummonContactTag = 0x44535343;

static uint32_t pose_frame(const std::vector<Pose>& poses, uint32_t tick, bool loop) {
  uint64_t total = 0;
  for (const Pose& p : poses) total += p.ticks;
  if (loop && total) tick = (uint32_t)(tick % total);
  for (const Pose& p : poses) {
    if (tick < p.ticks) return p.frame;
    tick -= p.ticks;
  }
  return poses.empty() ? 0 : poses.back().frame;
}
static uint32_t ticks_of(float age) {   // (in float, as Dana's and the module's unsigned(age * kCotmHz))
  float t = (std::max)(0.0f, std::isfinite(age) ? age : 0.0f) * kCotmHz;
  return t < 4e9f ? (uint32_t)t : 4000000000u;
}
static uint32_t dss_frame(uint32_t list, float age, bool loop = true) { return pose_frame(g_art->lists[list], ticks_of(age), loop); }
static float dss_seconds(uint32_t list) {
  uint64_t total = 0;
  for (const Pose& p : g_art->lists[list]) total += p.ticks;
  return (float)(total / kCotmHz);
}
static uint32_t all_sequence_frame(uint32_t seq, float age, bool loop = true) {
  const ArtData& a = *g_art;
  if (seq >= a.seqs.size()) return 0;
  const Seq& s = a.seqs[seq];
  if (!s.count) return 0;
  uint32_t tick = ticks_of(age);
  if (loop && s.ticks) tick %= s.ticks;
  for (uint32_t n = 0; n < s.count; n++) {
    const Pose& p = a.all_poses[s.offset + n];
    if (tick < p.ticks) return p.frame;
    tick -= p.ticks;
  }
  return a.all_poses[s.offset + s.count - 1].frame;
}
static uint32_t fx_sequence(uint32_t resource, uint32_t phase = 0) {
  return resource >= 10 && resource - 10 < g_art->fx.size() ? g_art->fx[resource - 10][(std::min)(phase, 15u)] : 0;
}
// a projectile's art id (Dana's ProjectileArt enum; the high bit names a kAllSequences entry)
static uint32_t art_frame(uint32_t art, float age) {
  if (art & 0x80000000u) return all_sequence_frame(art & 0x7FFFFFFFu, age);
  switch (art) {
    case 1: return dss_frame(kListJupiterFire, age);
    case 2: return dss_frame(kListApolloBomb, age);
    case 3: return dss_frame(kListApolloBlast, age, false);
    case 4: return dss_frame(kListSaturnBat, age);
    case 5: return dss_frame(kListSaturnBatAttack, age, false);
    case 6: return dss_frame(kListSaturnFire, age);
    case 7: return dss_frame(kListFireImpact, age, false);
    case 8: return dss_frame(kListCrashKnife, age);
    case 9: return dss_frame(kListCrashAxe, age);
    case 10: return dss_frame(kListCrashHoly, age);
    case 11: return dss_frame(kListCrashCross, age);
    case 12: return dss_frame(kListCrashRock, age);
    case 13: return dss_frame(kListCrashBible, age);
    case 14: return dss_frame(kListCrashJavelin, age);
    default: return dss_frame(kListDianaFire, age);
  }
}
static bool salamander_body(uint32_t f) { return std::binary_search(g_art->salamander.begin(), g_art->salamander.end(), f); }
static bool all_dss_body(uint32_t f) { return f >= g_art->c[kCAllDssBodyFirst] && f < g_art->c[kCAllDssEnd]; }
static unsigned level(const DssState& s) {   // (the gold pulse / white fade palette level)
  const ArtData& a = *g_art;
  if (s.action == kActionUranus) return 0;
  if (s.fade_remaining > 0) return (unsigned)std::ceil((std::min)(s.fade_remaining / kFadeSeconds, 1.0f) * a.c[kCWhiteLevels]);
  if (!s.enabled || s.cast_remaining > 0 || !std::isfinite(s.pulse_time)) return 0;
  float phase = std::fmod((std::max)(0.0f, s.pulse_time), kPulseSeconds) / kPulseSeconds;
  return (unsigned)std::round((phase < 0.5f ? phase * 2 : (1 - phase) * 2) * a.c[kCGoldLevels]);
}
static unsigned palette_offset(const DssState& s, uint32_t frame) {
  const ArtData& a = *g_art;
  unsigned lv = level(s);
  bool tint = (frame < a.c[kCBaseFrames] && a.tintable[frame]) || salamander_body(frame) || all_dss_body(frame);
  return tint && lv ? (s.fade_remaining > 0 ? a.c[kCWhitePalette] : a.c[kCGoldPalette]) + lv - 1 : 0;
}
static bool summoning(uint8_t* b, uint32_t p, const DssState& s) {
  return s.action == kActionUranus && s.cast_remaining > 0 && active_dss(b, p, s) && alive(b, p);
}
static uint32_t summon_body(const DssState& s) {
  if (s.pulse_time < .5f) return dss_frame(kListSummonEnter, s.pulse_time, false);
  if (s.cast_remaining < .5f) return dss_frame(kListSummonExit, .5f - s.cast_remaining, false);
  return dss_frame(kListSummonFloat, s.pulse_time - .5f, true);
}
static float summon_lift(const DssState& s) {
  float u = (std::max)(0.0f, (std::min)(1.0f, (std::min)(s.pulse_time, s.cast_remaining) / .5f));
  return 60 * u * u * (3 - 2 * u);
}
static uint32_t summon_backdrop(const DssState& s) {
  return s.attribute == 8 && s.pulse_time >= .35f && s.pulse_time < 5.2f ? g_art->c[kCSummonBeam] : 0;
}
static uint32_t summon_effect(const DssState& s) {
  uint32_t n = g_art->c[kCSummonEffectFrames];
  if (s.pulse_time < 0 || s.attribute >= 10 || s.pulse_time >= n / kCotmHz) return 0;
  return g_art->summon_effects[s.attribute] + (std::min)(n - 1, ticks_of(s.pulse_time));
}
static uint32_t summon_tick_index(const DssState& s) { return (std::min)(g_art->c[kCSummonEffectFrames] - 1, ticks_of(s.pulse_time)); }
static unsigned contact_pose(float age) {
  uint32_t ticks = ticks_of(age);
  const auto& aura = g_art->lists[kListBlackDogAura];
  for (unsigned n = 0; n < 7; n++) {
    if (ticks < aura[n].ticks) return n;
    ticks -= aura[n].ticks;
  }
  return 7;
}
static bool whip_state(uint8_t* b, uint32_t p) {
  uint32_t state = rd(b, p + 572), motion = rd(b, p + 584);
  return ((state >= 23 && state <= 25) || (state >= 11 && state <= 16)) && motion >= 187 && motion <= 192;
}
static bool mars_swing(uint8_t* b, uint32_t p, const DssState& s) {
  return rd(b, p + 584) < 191 && s.action == kActionMars && s.paid_swing && active_dss(b, p, s) && whip_state(b, p) && alive(b, p);
}
static unsigned mars_pose(uint8_t* b, uint32_t p) {
  uint32_t m = rd(b, p + 584);
  return m == 188 ? 1 : m == 189 ? 2 : 0;
}
static uint32_t body_row(uint32_t row) { return row < g_art->body.size() ? g_art->body[row][0] : 0; }
static uint32_t mars_body_frame(uint8_t* b, uint32_t p, uint32_t canonical) {
  DssState s = load(b, p);
  float special = rdf(b, p + kProjControl + 48);
  bool crash = rd(b, p + kProjControl + 52) != 0;
  if (special > 0 && alive(b, p) && active_dss(b, p, s) && s.action == (crash ? kActionPluto : kActionApollo))
    return crash ? dss_frame(kListCrashBody, .5f - special, false) : dss_frame(kListApolloBody, dss_seconds(kListApolloBody) - special, false);
  if (s.action == kActionMars && s.attribute == 6 && rd(b, p + kAllState + 132)) return all_sequence_frame(body_row(112 - 94), 0, false);
  if (!mars_swing(b, p, s)) return canonical;
  float age = rdf(b, p + kProjControl + 12);
  if (s.attribute > 0) {
    static const unsigned rows[10] = {91, 94, 97, 100, 103, 106, 109, 115, 118, 121};
    return all_sequence_frame(body_row(rows[s.attribute] + mars_pose(b, p) - 94), age, false);
  }
  unsigned pose = mars_pose(b, p);
  return dss_frame(pose == 1 ? kListMarsBody1 : pose == 2 ? kListMarsBody2 : kListMarsBody0, age, false);
}
static uint32_t mars_effect_frame(uint8_t* b, uint32_t p) {
  float age = rdf(b, p + kProjControl + 12);
  DssState s = load(b, p);
  unsigned pose = mars_pose(b, p);
  if (s.attribute == 6) {
    float charge = rdf(b, p + kAllState + 80);
    unsigned lv = (std::min)(3u, std::isfinite(charge) && charge > 0 ? (unsigned)(std::min)(charge / .75f, 3.0f) : 0u);
    if (rd(b, p + kAllState + 132)) return g_art->wind_charge[lv];
    uint32_t t = ticks_of(age), phase = t < 14 ? 0 : t < 20 ? 1 : t < 28 ? 2 : 3;
    return g_art->wind[pose == 1 ? 2 : pose == 2 ? 1 : 0][lv][phase];
  }
  if (s.attribute > 0 && s.attribute < 10)
    return all_sequence_frame(fx_sequence(30 + s.attribute, s.attribute == 9 ? (pose == 1 ? 3 : pose == 2 ? 2 : 1) : (pose == 1 ? 2 : pose == 2 ? 1 : 0)), age, false);
  return dss_frame(pose == 1 ? kListMarsFire1 : pose == 2 ? kListMarsFire2 : kListMarsFire0, age, false);
}
static uint32_t skeleton_frame(uint8_t* b, uint32_t p, uint32_t ordinary) {
  if (!active_pluto(b, p, 9) || load(b, p).cast_remaining > 0) return ordinary;
  float age = rdf(b, p + kAllState + 96);
  if (whip_state(b, p)) return all_sequence_frame(fx_sequence(99, rd(b, p + 584) == 188 ? 4 : 1), age, false);
  uint32_t state = rd(b, p + 572);
  if (state >= 11 && state <= 16) return all_sequence_frame(fx_sequence(99), 0);
  return all_sequence_frame(fx_sequence(99), rd(b, p + kAllState + 76) & 3 ? load(b, p).pulse_time : 0);
}
static uint32_t card_art(uint32_t item, bool attribute) {   // (CotM's illustrations: ten Action, then ten Attribute cards)
  uint32_t first = g_art->c[kCCardArtFirst];
  if (attribute && item >= g_cfg.salamander && item < g_cfg.salamander + 10) return first + 20 + 2 * (item - g_cfg.salamander) + 1;
  if (!attribute && item == g_cfg.mercury) return first;
  if (!attribute && item >= g_cfg.venus && item < g_cfg.venus + 9) return first + 2 + 2 * (item - g_cfg.venus);
  return 0;
}

// ---- E2 824476B8 owner draw (owner r3, order 10): Nathan's body sprite is in scope while his owner draws, so E3
// touches only his draws (Dana's thread_local draw target: here one global with the drawing thread's id)
struct DrawScope {
  uint32_t body, player;
  DWORD thread;
};
static DrawScope g_draw;   // (written and read by the drawing thread; another thread's draws see another id)
static void owner_draw(const hub::Next& next, void* ctx, uint8_t* b) {
  if (!g_ok.load(std::memory_order_acquire) || !g_art_ok.load(std::memory_order_acquire)) return next(ctx, b);
  uint32_t owner = (uint32_t)r(ctx, 3), p = nathan_player(b, owner);
  DrawScope prev = g_draw;
  if (p && owner_of(b, p) == owner) g_draw = {rd(b, owner + 0x2C), p, GetCurrentThreadId()};
  else g_draw = {0, 0, 0};
  next(ctx, b);
  g_draw = prev;
}
// (one read of the scope into a local: another thread's owner draw can't mix two scopes in one check)
static bool in_scope(uint32_t body, DrawScope* out) {
  if (!body || g_draw.body != body) return false;
  DrawScope d = g_draw;
  if (d.body != body || d.thread != GetCurrentThreadId() || !d.player) return false;
  *out = d;
  return true;
}

// the game's sprite draw (r3 sprite, r4 frame, r5/r6 position, r7 flags, r8 colour, r9): one of the extra layers
static void sprite_draw(void* ctx, uint8_t* b, uint32_t sprite, uint32_t frame, uint32_t x, uint32_t y, uint32_t flags, uint32_t colour,
                        uint32_t r9) {
  uint64_t a[7] = {sprite, frame, x, y, flags, colour, r9};
  hub::call(ctx, b, kFnSpriteDraw, a, 7);
}
// a layer's sprite instance: Nathan's body copied into his block's scratch sprite, its palettes and cache reset
static bool layer_sprite(uint8_t* b, uint32_t sprite, uint32_t body, uint8_t palette = 0) {
  if (!hubcore::gcopy(b, sprite, body, kSpriteBytes)) return false;
  wr8(b, sprite + 0x54, 0), wr8(b, sprite + 0x55, palette);
  wr(b, sprite + 0xA0, 0), wr8(b, sprite + 0xA4, 1);
  return true;
}
// a layer at a world position: the draw's r5/r6 move by the offset from the body's draw origin (owner +64/+68),
// zoomed for the zoomed render lists (Dana's PlaceAt)
static void place_at(uint8_t* b, uint32_t owner, uint32_t body, float x, float y, uint32_t* r5, uint32_t* r6) {
  float zoom = 1;
  uint32_t mode = rd(b, body + 0x78);
  if (mode >= 7 && mode <= 10) {
    float unit = rdf(b, owner + 72);
    if (unit > 0) zoom = fabsf(rdf(b, body + 0x28)) / unit;
  }
  if (!std::isfinite(zoom) || zoom <= 0) zoom = 1;
  float dx = (x - rdf(b, owner + 64)) * zoom, dy = (y - rdf(b, owner + 68)) * zoom;
  if (!std::isfinite(dx) || !std::isfinite(dy) || fabsf(dx) > 1e6f || fabsf(dy) > 1e6f) return;
  *r5 = (uint32_t)((int32_t)*r5 + (int32_t)std::lround(dx));
  *r6 = (uint32_t)((int32_t)*r6 + (int32_t)std::lround(dy));
}
// the extra effect layers use the invisible weapon's own palette (p_wpf0's COL): a per-player copy of the resource
// with its palette pointer changed, nothing shared mutated (Dana's EffectPalette); false: not ready yet
static bool effect_palette(void* ctx, uint8_t* b, uint32_t p, uint32_t sprite, uint32_t frame) {
  if (frame < g_art->c[kCAllDssFirst] || frame >= g_art->c[kCAllDssBodyFirst]) return true;
  uint32_t lookup = p + kFxLookupSprite;
  if (!rd(b, p + kAllState)) {
    if (!hubcore::gcopy(b, lookup, sprite, kSpriteBytes)) return false;
    wr8(b, lookup, 1);
    wr(b, lookup + 8, ::fnv1("p_wpf0")), wr(b, lookup + 12, 0), wr(b, lookup + 0xA0, 0);
    uint64_t a[1] = {lookup};
    hub::call(ctx, b, kFnSpriteLookup, a, 1);
    uint32_t res = rd(b, lookup + 12), palette = res ? rd(b, res + 0x24) : 0;
    if (!palette) {
      uint32_t misses = rd(b, p + kAllState + 4) + 1;
      wr(b, p + kAllState + 4, misses);
      if (misses == 600) logf("nathan-dss: the effect palette (p_wpf0's) is still not loaded: the DSS effect layers are not drawn");
      return false;
    }
    wr(b, p + kAllState, palette);
  }
  uint32_t res = rd(b, sprite + 12);
  if (!res || !hubcore::gcopy(b, p + kFxResource, res, 112)) return false;
  wr(b, p + kFxResource + 0x24, rd(b, p + kAllState));
  wr(b, sprite + 12, p + kFxResource);
  return true;
}

// ---- E3 823D2648 sprite frame draw (r3 sprite, r4 frame, r5/r6, r7 flags, r8 colour, r9): for Nathan's body in
// scope: the DSS frame remap (summon body, Mars and skeleton frames), the gold/white pulse and costume palette rows,
// and every extra layer Dana draws with it. Every other draw: one comparison, then the game's.
// ---- E4 his costume 8 in the menus: Dana's art keeps costume 8's palette at the costume rows (kCostumePalette, 96)
// instead of the native row 7. Character Select draws one preview sprite with rows 0..7 (82412880: the preview of
// a record whose character is his, in scope while it draws); portraits and player lists go through the palette lookup
// 823D7170 (his body sprite, named p_nathan, by its name hash at +8)
static DrawScope g_select;   // (body only: no player; Dana's draw target with palette and no player)
static void select_draw(const hub::Next& next, void* ctx, uint8_t* b) {
  if (!g_ok.load(std::memory_order_acquire) || !g_art_ok.load(std::memory_order_acquire)) return next(ctx, b);
  uint32_t menu = (uint32_t)r(ctx, 3), index = rd(b, menu + 0x138), manager = rd(b, 0x8291D968);
  DrawScope prev = g_select, target = {0, 0, 0};
  if (manager && index < 32) {
    uint32_t first = rd(b, manager + 4), end = rd(b, manager + 8), record = first + index * 0x328;
    if (first && record < end && rd(b, record) == g_cfg.character) target = {rd(b, menu + (index + 0x38) * 4), 0, GetCurrentThreadId()};
  }
  g_select = target;
  next(ctx, b);
  g_select = prev;
}
static uint32_t g_body_hash;   // (fnv1("p_nathan"): his body sprite's name, as the art build names it)
static void palette_lookup(const hub::Next& next, void* ctx, uint8_t* b) {
  uint32_t sprite = (uint32_t)r(ctx, 3);
  if (!sprite || !g_art_ok.load(std::memory_order_acquire) || rd(b, sprite + 8) != g_body_hash || rd8(b, sprite + 0x55) != 7)
    return next(ctx, b);
  wr8(b, sprite + 0x55, (uint8_t)g_art->c[kCCostumePalette]);
  next(ctx, b);
  wr8(b, sprite + 0x55, 7);
}

static void frame_draw(const hub::Next& next, void* ctx, uint8_t* b) {
  uint32_t body = (uint32_t)r(ctx, 3);
  DrawScope scope;
  if (body && g_select.body == body && g_select.thread == GetCurrentThreadId()) {   // (his Character Select preview)
    uint8_t native = rd8(b, body + 0x55);
    if (native != 7) return next(ctx, b);
    wr8(b, body + 0x55, (uint8_t)g_art->c[kCCostumePalette]);
    next(ctx, b);
    wr8(b, body + 0x55, native);
    return;
  }
  if (!in_scope(body, &scope)) return next(ctx, b);
  const ArtData& A = *g_art;
  uint32_t p = scope.player, owner = owner_of(b, p);
  uint32_t o4 = (uint32_t)r(ctx, 4), o5 = (uint32_t)r(ctx, 5), o6 = (uint32_t)r(ctx, 6), o7 = (uint32_t)r(ctx, 7),
           o8 = (uint32_t)r(ctx, 8), o9 = (uint32_t)r(ctx, 9);
  uint32_t sprite = p + kSummonSprite;
  DssState s = load(b, p);
  bool summon = summoning(b, p, s);
  if (summon && summon_backdrop(s) && layer_sprite(b, sprite, body)) {   // (the Thunderbird beam behind him)
    wr8(b, sprite + 0x1C, 0);
    float alpha = std::clamp((std::min)((s.pulse_time - .35f) / .55f, (5.2f - s.pulse_time) / .5f), 0.0f, 1.0f);
    wrf(b, sprite + 80, alpha * .65f), wr8(b, sprite + 140, 1);
    sprite_draw(ctx, b, sprite, summon_backdrop(s), o5, o6, o7 & ~3u, 0xFFFFFFFFu, 0);
  }
  uint32_t canonical = o4, frame = summon ? summon_body(s) : skeleton_frame(b, p, mars_body_frame(b, p, canonical));
  uint32_t x = o5, y = o6;
  if (summon && owner) place_at(b, owner, body, rdf(b, owner + 64), rdf(b, owner + 68) - summon_lift(s), &x, &y);
  wr(b, p + 872, frame), wr(b, p + 876, canonical), wr(b, p + 880, s.draw_count + 1);
  uint32_t original_resource = rd(b, body + 12);
  bool transformed = frame >= A.c[kCAllDssFirst] && frame < A.c[kCAllDssBodyFirst];
  if (transformed) {
    wr(b, p + kAllState + 188, rd8(b, body + 0x55));
    wr8(b, body + 0x55, 0), wr(b, body + 0xA0, 0), wr8(b, body + 0xA4, 1);
  }
  uint8_t native_palette = rd8(b, body + 0x55);
  bool alternate = native_palette == 7;   // (his costume 8: the costume rows; Dana's draw target "palette")
  unsigned shade = transformed ? 0 : palette_offset(s, frame);
  if (alternate || shade) wr8(b, body + 0x55, (uint8_t)((alternate ? A.c[kCCostumePalette] : native_palette) + shade));
  wr(b, p + 1072, rd8(b, body + 0x55));
  r(ctx, 4) = frame, r(ctx, 5) = x, r(ctx, 6) = y;
  if (!transformed || effect_palette(ctx, b, p, body, frame)) {
    next(ctx, b);
  } else {   // (the effect palette can lag the first draw: draw him as he is meanwhile)
    r(ctx, 4) = o4;
    wr(b, body + 12, original_resource);
    wr8(b, body + 0x55, (uint8_t)rd(b, p + kAllState + 188));
    next(ctx, b);
  }
  if (transformed) wr(b, body + 12, original_resource), wr8(b, body + 0x55, (uint8_t)rd(b, p + kAllState + 188));
  if (alternate || shade) wr8(b, body + 0x55, native_palette);
  // the layers
  s = load(b, p);
  summon = summoning(b, p, s);
  uint32_t selected = summon ? summon_body(s) : skeleton_frame(b, p, mars_body_frame(b, p, o4));
  if (selected < A.c[kCBaseFrames] && A.effects[selected] != 0xFFFFFFFFu && layer_sprite(b, sprite, body)) {
    uint32_t f = A.effects[selected];   // (the body's effect layer: its own palette, exact pixel priority)
    if (effect_palette(ctx, b, p, sprite, f)) sprite_draw(ctx, b, sprite, f, o5, o6, o7, o8, o9);
    wr(b, p + 1076, rd(b, p + 1076) + 1);
  }
  if (summon && s.attribute < 10) {   // (the summon's core)
    const Core& core = A.cores[s.attribute * kSummonCoreTicks + summon_tick_index(s)];
    if (core.frame && core.sx && core.sy && layer_sprite(b, sprite, body)) {
      wr8(b, sprite + 0x1C, 0), wr(b, sprite + 116, 0);   // (no mirror pivot)
      wrf(b, sprite + 80, A.summon_opacity), wr8(b, sprite + 140, 0);
      wrf(b, sprite + 0x28, fabsf(rdf(b, body + 0x28)) * 256 / core.sx);
      wrf(b, sprite + 0x2C, fabsf(rdf(b, body + 0x2C)) * 256 / core.sy);
      uint32_t cx = o5, cy = o6;
      if (owner) place_at(b, owner, body, rdf(b, p + kSummonData) + core.x, rdf(b, p + kSummonData + 4) + core.y, &cx, &cy);
      sprite_draw(ctx, b, sprite, core.frame, cx, cy, 0, 0xFFFFFFFFu, 0);
    }
  }
  float shield_t = std::isfinite(s.pulse_time) ? (std::min)((std::max)(0.0f, s.pulse_time) * 20, 4e9f) : 0;
  uint32_t f = summon ? summon_effect(s) : moving_shield(b, p) ? A.shield[(uint32_t)shield_t % 3] : 0;
  if (f && layer_sprite(b, sprite, body)) {
    wr8(b, sprite + 0x1C, 0);
    uint32_t c8 = o8, c9 = o9;
    if (summon) wr(b, sprite + 116, 0), wrf(b, sprite + 80, A.summon_opacity), wr8(b, sprite + 140, 0), c8 = 0xFFFFFFFFu, c9 = 0;
    if (effect_palette(ctx, b, p, sprite, f)) sprite_draw(ctx, b, sprite, f, o5, o6, o7 & ~3u, c8, c9);
  }
  if ((mars_swing(b, p, s) || (s.action == kActionMars && s.attribute == 6 && rd(b, p + kAllState + 132))) && layer_sprite(b, sprite, body)) {
    uint32_t mf = mars_effect_frame(b, p);
    if (effect_palette(ctx, b, p, sprite, mf)) sprite_draw(ctx, b, sprite, mf, o5, o6, o7, o8, o9);
  }
  if (rdf(b, p + kProjControl + 24) > 0 && layer_sprite(b, sprite, body)) {   // (the Neptune flash)
    uint32_t nf = dss_frame(kListNeptuneFire, .5f - rdf(b, p + kProjControl + 24));
    if (effect_palette(ctx, b, p, sprite, nf)) sprite_draw(ctx, b, sprite, nf, o5, o6, o7, o8, o9);
  }
  if (summon && s.attribute == 9 && owner)   // (Black Dog's aura on the enemies it touched)
    for (uint32_t n = 0; n < kSummonContactCount; n++) {
      uint32_t at = p + kSummonContacts + n * kSummonContactBytes;
      if (!rd(b, at)) continue;
      unsigned pose = contact_pose(s.pulse_time - rdf(b, at + 12));
      if (pose >= 7) continue;
      float ax = rdf(b, at + 4), ay = rdf(b, at + 8), dx = ax - rdf(b, p + kSummonData), dy = ay - rdf(b, p + kSummonData + 4);
      if (!(dx >= -160 && dx <= 160 && dy >= -180 && dy <= 12) || !layer_sprite(b, sprite, body)) continue;
      wr8(b, sprite + 0x1C, 0), wrf(b, sprite + 80, A.summon_opacity), wr8(b, sprite + 140, 0);
      uint32_t cx = o5, cy = o6;
      place_at(b, owner, body, ax, ay, &cx, &cy);
      sprite_draw(ctx, b, sprite, A.lists[kListBlackDogAura][pose].frame, cx, cy, 0, 0xFFFFFFFFu, 0);
    }
  if (owner)   // (the DSS projectiles: shots, bombs, orbiting shields, familiars)
    for (uint32_t i = 0; i < kProjCount; i++) {
      uint32_t a = p + kProjData + i * kProjBytes, kind = rd(b, a);
      if (kind == kProjNone || kind == kProjCrash || !layer_sprite(b, sprite, body)) continue;
      uint32_t flags = rd(b, a + 60);
      wr8(b, sprite + 0x1C, (flags & kFaceLeft) ? 1 : 0);
      if (flags & 16) wrf(b, sprite + 0x28, rdf(b, body + 0x28) * 2), wrf(b, sprite + 0x2C, rdf(b, body + 0x2C) * 2);
      uint32_t pf = art_frame(rd(b, a + 52), rdf(b, a + 20)), cx = o5, cy = o6;
      place_at(b, owner, body, rdf(b, a + 4), rdf(b, a + 8), &cx, &cy);
      if (effect_palette(ctx, b, p, sprite, pf)) sprite_draw(ctx, b, sprite, pf, cx, cy, o7 & ~3u, o8, o9);
    }
  wr(b, p + kAllState + 92, o4);
  if (active_pluto(b, p, 3) && owner) {   // (Pluto + attribute 3: his shadow echo, 9 frames behind)
    uint32_t at = p + kShadowHistory + ((rd(b, p + kAllState + 112) + 48 - 9) % 48) * 16;
    uint32_t ef = rd(b, at + 8);
    if (ef < A.c[kCAllDssEnd] && layer_sprite(b, sprite, body, 1)) {
      wr8(b, sprite + 0x1C, rd(b, at + 12) != 0);
      uint32_t cx = o5, cy = o6;
      place_at(b, owner, body, rdf(b, at), rdf(b, at + 4), &cx, &cy);
      sprite_draw(ctx, b, sprite, ef, cx, cy, o7 & ~3u, o8, o9);
    }
  }
  // Card Swap: both equipped cards over him while held (render list card_render_list, depth card_depth)
  if (!rd(b, p + kSwapHeld) || !alive(b, p) || !owner) return;
  uint32_t e = rd(b, owner + 0x9C8);
  if (!e) return;
  for (int side = 0; side < 2; side++) {
    uint32_t cf = card_art(rd(b, e + (12 + side) * 4), side != 0), card = p + kCardSprite;
    if (!cf || !layer_sprite(b, card, body)) continue;
    wrf(b, card + 0x28, rdf(b, body + 0x28) * .5f), wrf(b, card + 0x2C, rdf(b, body + 0x2C) * .5f);
    wr8(b, card + 0x1C, 0);
    wr(b, card + 0x78, g_cfg.card_list), wrf(b, card + 0x60, g_cfg.card_depth);
    sprite_draw(ctx, b, card, cf, o5, o6, o7 & ~3u, o8, o9);
    wr(b, p + kCardDrawCount, rd(b, p + kCardDrawCount) + 1);
  }
}

// ---- E6 the whip's DSS clips: the weapon's animation start 824699B8 and collision query 82469D18 (component r3) put
// the whip's owner in scope; 823D31C8 / 823D4098 (clip r4) then play the pair's clip 2..31 for clips 0/1
struct WeaponScope {
  uint32_t player;
  DWORD thread;
};
static WeaponScope g_weapon;
static void weapon_scope(const hub::Next& next, void* ctx, uint8_t* b) {
  if (!g_ok.load(std::memory_order_acquire)) return next(ctx, b);
  WeaponScope prev = g_weapon;
  g_weapon = {0, 0};
  uint32_t weapon = entity(b, rd(b, (uint32_t)r(ctx, 3) + 72));
  if (weapon && rd(b, weapon + 0x88) == g_cfg.whip_weapon && rd(b, weapon + 0x8C) == 1) {
    uint32_t p = nathan_player(b, entity(b, rd(b, weapon + 0x2C)));
    DssState s = p ? load(b, p) : DssState{};
    bool fire = s.action == kActionMercury && s.enabled && s.paid_swing;   // (Dana's Fire(): ActivePair)
    if (p && alive(b, p) &&
        ((active_dss(b, p, s) && fire) || (s.action == kActionDiana && s.attribute == 5 && active_dss(b, p, s)) ||
         (s.action == kActionMars && active_dss(b, p, s)) || active_pluto(b, p, 9)))
      g_weapon = {p, GetCurrentThreadId()};
  }
  next(ctx, b);
  g_weapon = prev;
}
static void whip_clip(const hub::Next& next, void* ctx, uint8_t* b) {
  uint32_t clip = (uint32_t)r(ctx, 4);
  WeaponScope w = g_weapon;   // (one read)
  if (w.player && clip <= 1 && w.thread == GetCurrentThreadId()) {
    uint32_t p = w.player;
    DssState s = load(b, p);
    if (s.action == kActionMars || (s.action == kActionPluto && s.attribute == 9)) {
      r(ctx, 4) = 32;   // (the sword attack replaces the inherited whip geometry)
    } else if (s.attribute < 10) {
      uint32_t m = rd(b, p + 584);
      r(ctx, 4) = 2 + s.attribute * 3 + ((m == 188 || m == 192) ? 1 : m == 189 ? 2 : 0);
    }
  }
  next(ctx, b);
}

// ---- E10 82484918 contact callback (hit r3, pair r5): Pluto + Cockatrice ignores contact; a DSS projectile that
// struck a hurt box is marked; Uranus + Black Dog's contacts heal Nathan once per target per wave
static bool hurt_record(uint32_t flags) { return (flags & 0x18) && !(flags & 2); }
static bool nathan_collider(uint8_t* b, uint32_t hit) { return hit && rd(b, hit) == hit + kColliderTable; }
static void mark_projectile_hit(uint8_t* b, uint32_t p, uint32_t slot, uint32_t generation, uint32_t target) {
  if (slot >= kProjCount) return;
  uint32_t a = p + kProjData + slot * kProjBytes, flags = rd(b, a + 60);
  if (!rd(b, a) || (flags >> 16) != generation) return;
  if (flags & 32) {   // (a sticky one stays on its target)
    wr(b, a, kProjSticky), wr(b, a + 56, target), wr(b, a + 60, flags & ~(kWasHit | kDieOnHit));
    wrf(b, a + 12, 0), wrf(b, a + 16, 0);
  } else {
    wr(b, a + 60, flags | kWasHit);
  }
}
static void contact(const hub::Next& next, void* ctx, uint8_t* b) {
  if (!g_ok.load(std::memory_order_acquire)) return next(ctx, b);
  uint32_t hit = (uint32_t)r(ctx, 3), pair = (uint32_t)r(ctx, 5);
  uint32_t attacker = nathan_player(b, entity(b, rd(b, hit + 0xA4)));
  if (attacker && active_pluto(b, attacker, 8)) return;   // (Pluto + Cockatrice: no contact at all)
  bool summon = nathan_collider(b, hit) && attacker;
  next(ctx, b);
  if (!summon || !pair || rd8(b, pair + 12) || rd8(b, pair + 13)) return;
  uint32_t first = rd(b, pair), second = rd(b, pair + 4), own = rd(b, hit + 4);
  uint32_t other = first && second ? (rd(b, first + 0x10) == own ? second : rd(b, second + 0x10) == own ? first : 0) : 0;
  if (!other || !hurt_record(rd(b, other + 4))) return;
  if (rd(b, hit + 0x190) == kProjTag) return mark_projectile_hit(b, attacker, rd(b, hit + 0x194), rd(b, hit + 0x184), rd(b, other + 0x14));
  if (rd(b, hit + 0x180) != 9) return;
  uint32_t target = rd(b, other + 0x14);
  if (!target || target == rd(b, hit + 0xA4)) return;
  for (uint32_t i = 0; i < 32; i++) {   // (the request's owner: a boss's several hurt boxes give one heal per wave)
    uint32_t at = hit + 0x2A0 + i * 4, seen = rd(b, at);
    if (seen == target) return;
    if (!seen) {
      wr(b, at, target);
      break;
    }
    if (i == 31) return;
  }
  DssState s = load(b, attacker);
  if (!summoning(b, attacker, s)) return;
  wr(b, attacker + 1296, rd(b, attacker + 1296) + 1);
  if (rd(b, hit + 0x190) == kSummonParticleTag && g_art_ok.load(std::memory_order_acquire)) {   // (a new aura contact: Dana's SummonContact; its poses come with the art)
    unsigned slot = kSummonContactCount;
    bool known = false;
    for (unsigned n = 0; n < kSummonContactCount && !known; n++) {
      uint32_t at = attacker + kSummonContacts + n * kSummonContactBytes;
      unsigned pose = contact_pose(s.pulse_time - rdf(b, at + 12));
      if (rd(b, at) == target && pose < 7) known = true;
      else if (!rd(b, at) || pose == 7) slot = n;
    }
    uint32_t enemy = entity(b, target);
    if (!known && slot < kSummonContactCount && enemy) {
      uint32_t at = attacker + kSummonContacts + slot * kSummonContactBytes;
      float ex, ey;
      if (enemy_position(b, enemy, &ex, &ey)) {   // (no position: no aura record, but the heal below still runs)
        wr(b, at, target), wrf(b, at + 4, ex), wrf(b, at + 8, ey - 20);
        wrf(b, at + 12, s.pulse_time), wr(b, at + 16, 1);
      }
    }
  }
  // the heal: 1 % of max HP (at least 1) x the pair's healing growth, through the game's recovery (Dana wrote HP)
  uint32_t stats = rd(b, attacker + 88), aowner = owner_of(b, attacker);
  if (!stats || !aowner || !local_player(b, attacker) || !alive(b, attacker)) return;
  float mx = rdf(b, stats + 16) + rdf(b, stats + 28), hp = rdf(b, stats + 4);
  double amount = (std::max)(1.0f, std::floor(mx * .01f)) * pair_growth(b, attacker, g_cfg.healing_at_max);
  double room = std::ceil(mx - hp);
  if (!(room > 0) || !std::isfinite(amount)) return;
  double heal = (std::min)(std::ceil(amount), room);
  uint64_t a[1] = {aowner};
  hub::call(ctx, b, kFnRecover, a, 1, nullptr, &heal, nullptr);
}

// hub Spec::when of the draw and whip-clip hooks: installed only with the art (823D2648 is the game's hottest
// function: without the art it isn't hooked at all; the whip's clips 2..32 come with the art build). Reads the settings
// itself (ready()), so the table order doesn't matter.
static bool art_when() {
  g_body_hash = ::fnv1("p_nathan");
  return ready() && g_art_ok.load(std::memory_order_acquire);
}

// the settings are read at boot (hub Spec::when on the spawn event hook, always true: the feature's own state)
static bool boot_settings() {
  ready();
  return true;
}

}  // namespace nathan
