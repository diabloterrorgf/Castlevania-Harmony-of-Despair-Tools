// openhod: packages with any number (T-recomp-fork-nolimit-chapters step 5; HoD Tools docs/research/
// OPENHOD_NOLIMIT_CHAPTERS.md sections 6 and 9).
//
// The game takes a package's number from two digits of a file name and refuses what is not 1-99, writes the names of a
// package's files into buffers made for two digits, and keeps a package's texts in a bank of 8 bits. The ports in
// packages.cpp and enemyrec_loader.cpp:
//   8259AF90  a package's number from its 000info file: the game's own reading, then ids/pkgname.h's for the names it
//             doesn't know;
//   8259B5E8  the scan for a package that came while the game runs: the same reader;
//   8259A170  the package's text file goes to the bank of its whole number (textbank.h);
//   825B36A8, 825B3350  that bank and the file's name by the whole number;
//   82594168  the stage list: room for the file's name, and one chapter for a number (OneForEach);
//   82599A20  the music list, 8224D090 the enemy records: room for the file's name.
// Nothing changes for packages 1-99.
#pragma once

#include <cstddef>
#include <cstdint>
#include <functional>
#include <vector>

namespace hod::packages {

// More bytes for a file name's buffer than the game asks for: its own size holds two digits, a number has ten at most.
inline constexpr uint32_t kNameExtra = 16;

// The game's package list: { +4 begin, +8 end } of 36-byte records, +0 the drive's name, +8 flags, +32 the number.
inline constexpr uint32_t kListGlobal = 0x8291D9D4, kRecordBytes = 36, kRecordNumber = 32;

// One entry of the stage list: a chapter's number and the package it is from (0: the game itself).
struct Stage {
  uint32_t number = 0, package = 0;
};
// Which entry stays for each number, when several packages bring a chapter with it: the game's own or an official
// package's for an official number, else the one from preferred(number) (the package whose UUID the identity registry
// has for it), else the first. Gives the positions that stay, in their order: all of them when no number comes twice.
std::vector<size_t> OneForEach(const std::vector<Stage>& list, const std::function<bool(uint32_t)>& official_chapter,
                               const std::function<bool(uint32_t)>& official_package,
                               const std::function<uint32_t(uint32_t)>& preferred);

}  // namespace hod::packages
