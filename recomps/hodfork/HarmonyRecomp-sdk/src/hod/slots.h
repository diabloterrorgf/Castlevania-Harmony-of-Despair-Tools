// hodfork: the clone slot allocator (RECOMP_FORK_PLAN.md §3 B; phase F4).
//
// A clone module (an enemy, shot or player module the Mod Loader builds from the player's own DLC) is an image rebased
// to one guest address: a "slot" of 1 MiB (image up to 0x80000, the AI area at +0x80000, its indirect-call table at
// +0xA0000). The guest memory map stays the HoD proxy route's, so every clone, library entry and mod that names a
// slot keeps working: 64 slots in two runs of 32, slots 0-31 at 0x86000000 and 32-63 at 0x89F00000
// (HoD Map Editor tools/hodlib/enemyclone.py SLOT_RUNS, docs/research/ENEMY_DLLS.md §6.4; vendor/modlines.h).
//
// The proxy only checked the slot field of each modules.txt line. Here the mod host owns the slots: a module built for
// one fixed address claims its slot at launch, and a slot is never handed out twice. Thread-safe (one mutex; claims
// happen at launch and at stage changes, never per frame).
//
// A module built to run at any address (modules.h, "any") needs no slot: the SDK takes free guest memory for it at each
// load. The addresses no fixed module uses are given to the SDK for that (FreeRanges).
// 0x90000000-0x9FFFFFFF is not more room: it shows the same bytes as 0x80000000-0x8FFFFFFF (B-fork-module-over-image).
#pragma once

#include <cstdint>
#include <string>
#include <vector>

namespace hod::slots {

inline constexpr uint32_t kSlotSize = 0x100000;
inline constexpr uint32_t kRun0 = 0x86000000, kRun1 = 0x89F00000, kPerRun = 32;
inline constexpr int kCount = 64;
inline constexpr uint32_t kAiOffset = 0x80000, kAiSize = 0x10000, kTableOffset = 0xA0000;

// The image base of slot `index` (0-63), else 0.
uint32_t BaseOf(int index);
// The index (0-63) of the slot whose image base is `base`, else -1.
int IndexOf(uint32_t base);
// The slot whose 1 MiB holds guest address `addr`, as an index, else -1.
int SlotOfAddress(uint32_t addr);

enum class Claim { kOk, kSame, kTaken, kNotASlot, kBadName };

struct Entry {
  int index;
  uint32_t base;
  std::string owner;  // who claimed it ("module dll/enemy/dll_abcde.dll", ...)
};

// Claims the slot at image base `base` for `owner` (a non-empty name). kSame: `owner` already holds it (not an error).
Claim ClaimAt(uint32_t base, const std::string& owner);
// Lets go of every slot `owner` holds; the number let go.
int Release(const std::string& owner);
// Who holds slot `index` ("" when free or not a slot).
std::string OwnerOf(int index);
// Every claimed slot, lowest index first.
std::vector<Entry> Claimed();
int FreeCount();

struct Range {
  uint32_t low, high;  // (the first and the last address)
};
// Below the game's own image: no module of the game, of its DLC or of the Mod Loader is built there.
inline constexpr Range kBelowGame{0x80100000, 0x81FFFFFF};
// What modules that run at any address may use: kBelowGame, then every run of unclaimed slots, lowest first. With
// `slots_known` false (a fixed module that doesn't say where it is built) the slots are left out.
std::vector<Range> FreeRanges(bool slots_known);
// Forgets every claim, clone and player slots (a new launch; tests).
void Reset();

const char* Text(Claim c);

// ---- player slots (OPENHOD_CHAR_MODULES.md §3, F1) ----
// A player module image (a template image shared by any number of template characters, or a character's own module)
// runs at any address (its modules.txt line says "any": the SDK picks one at each load, and no slot is claimed), or
// is built at one of 11 fixed bases the tools pick (the line's slot field). The fork claims the slot when
// the image loads and lets go when its last reference is unloaded, so two installed images may share a base as long
// as one stage never loads both (U-2 (b)). P0 (1.25 MB, up to dllshotregionfire at 0x83800000) and P10 (1.5 MB, up
// to clone run 1 at 0x89F00000) are small; P1-P9 are 2 MB.
inline constexpr int kPlayerCount = 11;
inline constexpr uint32_t kPlayerSlotSize = 0x200000;

// The image base of player slot `index` (0-10), else 0.
uint32_t PlayerBaseOf(int index);
// The size of player slot `index` (0x140000, 0x200000 or 0x180000), else 0.
uint32_t PlayerSizeOf(int index);
// The index (0-10) of the player slot whose base is `base`, else -1.
int PlayerIndexOf(uint32_t base);
// The player slot that holds guest address `addr`, as an index, else -1.
int PlayerSlotOf(uint32_t addr);

enum class PlayerClaim { kOk, kSame, kTaken, kNotASlot, kTooBig, kBadName };

// Claims the player slot at `base` for `owner` ("tmpl:<name>" or "char:<uuid32>") for an image (and its call table)
// of `bytes` bytes. kSame: `owner` already holds it. kTooBig: the image does not fit the slot (P0 and P10).
PlayerClaim ClaimPlayer(uint32_t base, uint32_t bytes, const std::string& owner);
// Lets go of the player slot `owner` holds; the number let go (0 or 1).
int ReleasePlayer(const std::string& owner);
// Who holds player slot `index` ("" when free or not a slot).
std::string PlayerOwnerOf(int index);
const char* Text(PlayerClaim c);

}  // namespace hod::slots
