// openhod: the bank of a text id, for every package number (T-recomp-fork-text-banks-64-99, T-recomp-fork-nolimit-chapters).
//
// A text id is bank[31:26] | group[25:22] | category[21:16] | index[15:0]; a package's texts are in the bank of its
// number. Six bits name banks 0-63 only, so package 77's ids showed package 13's strings. No text file of the game or
// of its DLCs has more than one group (84 files read: all have 1), so group's two upper bits are always 0 there. Here
// they are the bank's two upper bits: bank = id[31:26] | id[25:24] << 6 (0-255), group = id[23:22] (0-3). Every id with
// a bank below 64 and a group below 4 keeps its meaning. HoD Tools: hodlib/chapterpack.py wide_bank.
//
// A package above 255 has no bits left in an id. Its texts are in the bank of its number all the same (packages.h loads
// them there). The ids the game makes itself from a package number while it runs (an enemy's and an item's name and
// description) get their upper bits from a table here: a word of group 1-3, which no file uses, is given to the package
// (WordOfPackage) and the lookup takes it back to the package's bank (BankOfWord). 767 packages above 255 can have such
// words at once; then the oldest is given up, and that package gets a new one the next time a text of it is asked for.
// An id written in a file (a stage's or a track's title) can't name such a bank: those titles are texts by name
// (textkeys.h).
//
// The game's lookup takes the id's upper ten bits (id >> 22: "word" here) as one argument.
#pragma once

#include <atomic>
#include <cstdint>

namespace hod::textbank {

// The table of loaded banks has 4 bytes for every number up to the highest, in the game's memory: a package above this
// number (4 MiB) gets no text bank.
inline constexpr uint32_t kLastBank = 0xFFFFF;

inline constexpr uint32_t kWords = 0x400, kNoWord = kWords - 1;  // (0x3FF: the texts by name, textkeys.h kBase)
inline std::atomic<uint32_t> g_word_package[kWords];             // a word of group 1-3 -> its package (0: none)
inline std::atomic<uint32_t> g_word_next{0};

// The word of a package above 255: the one it has, else a free one, else the oldest's.
inline uint32_t WordAbove255(uint32_t pkg) {
  for (uint32_t w = 0; w < kNoWord; ++w)
    if ((w & 3) && g_word_package[w].load(std::memory_order_acquire) == pkg) return w;
  for (;;) {
    const uint32_t w = g_word_next.fetch_add(1, std::memory_order_relaxed) % kNoWord;
    if (!(w & 3)) continue;
    g_word_package[w].store(pkg, std::memory_order_release);
    return w;
  }
}
// The package a word was given to; 0: none, the word is an id's of a file.
inline uint32_t PackageOfWord(uint32_t word) {
  return (word & 3) && word < kNoWord ? g_word_package[word].load(std::memory_order_acquire) : 0;
}

inline uint32_t BankOfWord(uint32_t word) {
  if (const uint32_t pkg = PackageOfWord(word)) return pkg;
  return (word >> 4 & 0x3F) | (word >> 2 & 3) << 6;
}
inline uint32_t GroupOfWord(uint32_t word) { return PackageOfWord(word) ? 0 : word & 3; }
// The upper ten bits of package `pkg`'s ids of group 0 (the game: (pkg & 0x3F) << 4).
inline uint32_t WordOfPackage(uint32_t pkg) {
  return pkg > 255 && pkg <= 0x7FFFFFFFu ? WordAbove255(pkg) : (pkg & 0x3F) << 4 | (pkg >> 6 & 3) << 2;
}
// Those ids' upper bits in place (the game: pkg << 26).
inline uint32_t IdBaseOfPackage(uint32_t pkg) { return WordOfPackage(pkg) << 22; }

}  // namespace hod::textbank
