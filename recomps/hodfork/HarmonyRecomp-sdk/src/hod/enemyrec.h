// OpenHoD: enemy record indexes past a package's 10 places (HoD Map Editor docs/research/OPENHOD_LIMITS.md E1; row
// T-recomp-fork-limit-enemy-records).
//
// The enemy manager's record loader (sub_8224D090, ported as a copy-port: ports/enemyrec_loader.cpp) gives package N's
// record at position `pos` of its EnemyParamNN.dat the index 56 + (N - 1) * 10 + pos. A package with more than 10
// records runs into the next package's places, and a record whose place is already taken is lost (the record map keeps
// the first, and the name map then points the record's name at the other package's record).
//
// The port takes each record's index from Assign:
//   - its stock place when that place is free and either pos < 10 or the package is an official DLC (Origins and Legend
//     of Fuma run on into the next places in the stock game, and keep doing so): every index the stock game gives a
//     loaded record stays the same, so official records, the tools' numbers (hodmods\identity.txt) and portraits named
//     by index are unchanged;
//   - otherwise (a mod's 11th record and on, or a place already taken) the next free index from kOverflowFirst (1046,
//     past every stock place: 56 + 98 * 10 + 9 = 1045). These indexes are a run's layout: they depend on which packages
//     are installed. Nothing keyed by them is saved: the Compendium counts by UUID (OHEN), and the identity registry
//     knows these records by their name (openhod_ids.json).
// A mod's record past its 10 places asks for its portrait as enemy_<1000000 + package * 1000 + pos>.dds in its package
// (PortraitNumber; HoD Tools customenemies.own_portrait_number), a name no other package has: the game keeps pictures by
// their bare file name (B-tools-portrait-past-10th-enemy). A level installed before the tools wrote that name has
// enemy_<10000 + pos>.dds only, and that is asked for then. Every other record keeps enemy_<stock place>.dds, also when
// its place was taken and it got an overflow index.
//
// Owner tells which package and position an index came from, for readers that would otherwise derive the package from
// the index (the identity registry, the clone registry). The table is rebuilt at each run of the loader (Begin, then
// one Assign per record), on the game thread; readers on other threads take the lock.
#pragma once

#include <cstddef>
#include <cstdint>
#include <string>

namespace hod::enemyrec {

inline constexpr uint32_t kFirstDlc = 56, kPerPackage = 10, kPackages = 99;
inline constexpr uint32_t kOverflowFirst = kFirstDlc + kPackages * kPerPackage;  // 1046
inline constexpr uint32_t kPortraitOverflow = 10000;
inline constexpr uint32_t kPortraitOwn = 1000000, kPortraitOwnPackage = 1000;
// The loader allocates the portrait path with the EnemyParam path's size, strlen(drive) + 30, while
// "%s:data/enemy/dictionary/enemy_%03d.dds" needs strlen(drive) + 37 with 3 digits (+41 with 7): the port adds this.
inline constexpr uint32_t kPortraitPathExtra = 16;

// The stock place of package `package`'s record `pos` (0 for package 0).
inline constexpr uint32_t StockIndex(uint32_t package, uint32_t pos) {
  return package ? kFirstDlc + (package - 1) * kPerPackage + pos : 0;
}

// Where the allocator's lines go (an overflow index given, a place found taken); none by default. The game build's
// loader port sets the runtime log.
void SetLog(void (*sink)(const std::string& line));

// Called when a run of the loader has ended: the manager's maps are whole (on the thread the game loads on, before the
// game goes on). The identity registry reads the record map there (ids_game.cpp), so a mod enemy has its UUID from the
// main menu on, not only after the first stage start. nullptr: none.
void SetLoadedSink(void (*sink)());
// The loader port, after each run: calls the sink.
void Loaded();

// The loader starts its package pass: indexes below `base_count` are the base game's records (EnemyParam.dat).
void Begin(uint32_t base_count);
// The index of package `package`'s record `pos` (called in package order, records in file order).
uint32_t Assign(uint32_t package, uint32_t pos);
// How to ask whether a game path ("<drive>:\\data\\...", as the runtime takes it) names a file; none by default (no file is found then). host.cpp
// sets the title's file system.
void SetHasFile(bool (*has_file)(const std::string& path));
// The number in a record's portrait name (enemy_%03d.dds): the index on a stock place, else kPortraitOwn + package *
// kPortraitOwnPackage + pos when the package (its drive: `drive`) has that file, else kPortraitOverflow + pos.
uint32_t PortraitNumber(uint32_t index, const char* drive);

struct Owner {
  uint32_t package = 0, pos = 0;
  bool overflow = false;  // not on its stock place
};
// Which package record an index holds (false: a base record, or not assigned in the last pass).
bool OwnerOf(uint32_t index, Owner* out);
// Records on overflow indexes in the last pass.
size_t OverflowCount();

}  // namespace hod::enemyrec
