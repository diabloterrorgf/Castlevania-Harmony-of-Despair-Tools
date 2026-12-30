// OpenHoD: every custom palette this PC knows, as looks (OPENHOD_CUSTOM_PALETTES.md sections 1 and 2): the saved ones, what
// other players sent, and the replay's. All that isn't the game: palette_game.h owns the one set and its lock.
//
// A palette becomes a run-time look whose UUID is its content UUID. Two palettes with equal contents are one look, and both
// saved ones lead to it; taking one away leaves the other as it is.
//
// No SDK headers: unit-tested natively (src/hod/tests/test_palette_set.cpp). Not locked.
#pragma once

#include <cstdint>
#include <map>
#include <memory>
#include <optional>
#include <set>
#include <string>
#include <string_view>
#include <utility>
#include <vector>

#include "looks.h"
#include "palette.h"

namespace hod::chars::palette {

class Set {
 public:
  Store store;
  Received received;
  std::optional<Shared> replay;  // the playing replay's own palette

  // Where a palette came from: this PC's (saved, or the playing replay's), or a sender's (Received's key).
  struct Whence {
    bool own = false;
    uint64_t sender = 0;
  };
  // The palette with this content, from anywhere; nullopt: not known. *from: where it came from.
  std::optional<Shared> Content(const Uuid& content, Whence* from = nullptr) const;
  // The content UUID of a character's saved palette; nil: no such palette, or another character's.
  Uuid ContentOf(const Uuid& character, const Uuid& palette) const;
  // The installed looks, then one run-time look per content.
  looks::List Looks(const looks::List& installed) const;
};

// How many palettes that aren't this PC's own get files made (palette_game.cpp). Those files stay for the launch (the game
// keeps a body's path, so they can't be taken away while it runs), so a player who keeps sending new palettes must not make
// every other PC build and lay a new set each time. Counts contents, once each; Clear at every launch.
class Budget {
 public:
  static constexpr size_t kPerSender = 6;  // a few palettes per player
  static constexpr size_t kTotal = 64;     // and a bound for the launch (senders come back with new keys)
  enum class Say { Ok, SenderFull, AllFull };
  // Ok: `content` may be made for `sender` (counted the first time; one already counted is Ok again without counting).
  Say Take(uint64_t sender, const Uuid& content);
  size_t Used() const { return taken_.size(); }
  void Clear() { taken_.clear(), per_.clear(); }

 private:
  std::set<Uuid> taken_;
  std::map<uint64_t, size_t> per_;
};

// When to try again what failed: `first_ms` after the first failure, then twice as long each time up to `max_ms`; after
// `max_tries` failures never again (0: no end).
struct Retry {
  uint64_t first_ms = 0, max_ms = 0;
  int max_tries = 0;
  int failed = 0;
  uint64_t wait_ms = 0, next_ms = 0;
  bool Due(uint64_t now_ms) const { return !GaveUp() && now_ms >= next_ms; }
  bool GaveUp() const { return max_tries && failed >= max_tries; }
  void Fail(uint64_t now_ms) {
    ++failed;
    wait_ms = !wait_ms ? first_ms : (wait_ms > max_ms / 2 ? max_ms : wait_ms * 2);
    if (wait_ms > max_ms) wait_ms = max_ms;
    next_ms = now_ms + wait_ms;
  }
  void Reset() { failed = 0, wait_ms = 0, next_ms = 0; }
};

// The one way the player's saved palettes change (OPENHOD_CUSTOM_PALETTES.md section 2). The saved choice (OHLK, looks.h)
// names a palette by its own UUID, so whoever wears an edited palette wears its new colors at once, by its new content UUID.
//
// Save: `p`, new or edited. An edited palette keeps the base it was made with, so neither the game's color byte nor OHLK's
// base ever follows an edit. False: not valid, nothing changed.
bool Save(Set& set, Palette p);
// Delete: when the character's saved choice names the palette, the choice goes and its base color is worn. False: no such
// palette, nothing changed.
bool Delete(Set& set, const Uuid& palette);

// "package12:data/opd/player/c/p_c1.opd" -> "package12:", "data\opd\player\c"; without a drive "game:". False: no folder, or
// a part that is "." or "..".
bool SplitBody(const std::string& path, std::string* drive, std::string* folder);

// A read-only tree that holds some files in one folder: what the file system asks an overlay.
class Tree {
 public:
  using File = std::pair<std::string, std::shared_ptr<const std::vector<uint8_t>>>;  // name, bytes
  Tree(const std::string& folder, std::vector<File> files);  // folder: "data\opd\player\c"
  enum class Kind { None, Folder, File };
  struct Entry {
    Kind kind = Kind::None;
    std::string name, path;  // as the tree spells them
    const std::vector<uint8_t>* bytes = nullptr;
  };
  Entry Find(std::string_view path) const;  // either separator, any case
  std::vector<Entry> Children(std::string_view path) const;  // empty: no such folder

 private:
  std::vector<std::string> folder_;
  std::vector<File> files_;
};

}  // namespace hod::chars::palette
