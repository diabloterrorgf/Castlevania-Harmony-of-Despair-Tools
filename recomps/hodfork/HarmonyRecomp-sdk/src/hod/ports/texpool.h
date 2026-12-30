// openhod: a stage can have as many textures as a texture's handle can number, and one that can't be had is left out
// (T-recomp-fork-nolimit-textures; OPENHOD_LIMITS.md section 6 no. 2).
//
// The game's textures come from a pool made once at boot: sub_82615D30(count) makes `count` records of 116 bytes at
// [0x8291CF84]; a handle is 0x7 << 28 | 13 bits of age | 15 bits of index. The count is the renderer's config +24, 2048.
// Each texture also takes a record of the pool of memory objects (sub_8262BCD0, 64 bytes, the same 15-bit index), which
// the setup makes as big as all its users together: config +0 + +8 + +12 + 4 x +20 + +24.
// With no free record sub_826154C8 returns 0, so does the maker (sub_82615810 and its like), also when the texture's
// memory can't be had; the loaders pass the 0 on to sub_82619A18(texture, name), which reads the record of the 0 handle
// at address 8: the game crashes.
//
// sub_82619A18 makes a "material": 12 bytes {name's hash, texture handle, u16 width, u16 height}, one per loaded
// texture name, from a list of free ones; config +24 of them too. The materials have no index, so their list can grow.
//
// Here:
// - the renderer's setup (renderlists.cpp) gets Textures(): every index of the memory objects' 15 bits that the
//   setup's other users of them leave. No count of our own, and none that follows the file table's: the handle's form
//   is the only bound. 192 bytes each; with the boot config's other counts 24,256 textures, about 4.5 MiB;
// - sub_82619718 (the materials' setup) makes one more 1x1 texture after the game's own: clear. A material for a texture
//   that isn't there gets this one, so its pictures show nothing (the game's own 1x1 stand-in for an unknown name is
//   opaque magenta). The log names the file;
// - sub_82619A18 gets more free materials when they run low.
#pragma once

#include <atomic>
#include <cstdint>

namespace hod::texpool {

inline constexpr uint32_t kPool = 0x8291CF84, kCount = 0x8291CF8C, kUsed = 0x8291CF80;  // records, how many, in use
inline constexpr uint32_t kRecord = 116;
inline constexpr uint32_t kMaterialLock = 0x8291CFC4, kMaterials = 0x8291DE8C;  // the lock; -> the materials' object
inline constexpr uint32_t kGameStandIn = 0x8291DE90;  // -> the material of the game's own 1x1 texture
// the materials' object: the vector {+4 first, +8 end, +12 the room's end} of pointers to the free ones
inline constexpr uint32_t kFree = 32;
inline constexpr uint32_t kMaterial = 12;
// Fewer free than kLow: kMore are added first. Every caller comes through the port, so kLow is how many threads may be
// between that check and the game's own take.
inline constexpr uint32_t kLow = 64, kMore = 1024;

inline constexpr uint32_t kCfgTextures = 24;        // the setup's config: the count of textures (and materials)
inline constexpr uint32_t kHandles = 0x8000;        // 15 bits of index, for textures and for memory objects
inline constexpr uint32_t kFormat = 0x28280186;     // 32-bit ARGB, linear: the game's own stand-in's

// The count of textures for a setup that asks for `game`, with `others` memory objects for everything else: all that
// is left of the handles' indexes, never under the game's.
inline constexpr uint32_t Textures(uint32_t game, uint32_t others) {
  const uint32_t room = others < kHandles ? kHandles - others : 0;
  return game > room ? game : room;
}

// True when `handle` names a texture that is there (the game's own check, without its lock: the caller has a reference)
bool Live(uint8_t* base, uint32_t handle);

// The count the game's own setup asked for (renderlists.cpp); the first time more are in use one log line says so.
inline std::atomic<uint32_t> g_game_count{0};

// The stage ends: one log line with the most textures in use when that was more than the game's count, and one with the
// count when textures were left out.
void StageEnd();
uint32_t LeftOut();   // since the last StageEnd
uint32_t Most();      // the most textures in use when a material was made, since the last StageEnd
uint32_t StandIn();   // the clear texture's handle, 0 when it could not be made

}  // namespace hod::texpool
