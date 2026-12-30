// OpenHoD: the identity registry, UUID <-> engine index for the running game (HoD Map Editor
// docs/research/OPENHOD_UUID_CONTENT.md §2; row T-recomp-fork-uuid-registry).
//
// Three layers: a UUID is what a thing is; an engine index (record index, item id, chapter number, character id,
// package number) is where it sits in this run; a game-file name is an install artifact. The game's code keeps its
// indexes; only the edges (the save, the few fixed-slot functions) translate through this registry.
//
// Built from, in this order (§2.3):
//   1. the official table (official.inc): official numbers get v5(NS_HOD, "official/<kind>/<number>");
//   2. each installed package's declarations: <package>\openhod_ids.json (enemies by record name) and mod.json (the
//      package's own UUID), each loaded enemy record resolved to its index by the game's own record map;
//   3. <exe folder>\hodmods\identity.txt, the numbers the tools assigned this start ("kind number uuid name" lines).
// A loaded record with no declaration gets a derived UUID: v5(package UUID, "enemy/<record name>"), or, for a package
// with no UUID at all, v5(NS_HOD, "unowned/<package>/enemy/<record name>") marked unstable (it changes if the package
// moves). Conflicts (two UUIDs on one index, one UUID on two indexes, a declared record no package loaded, an
// identity line that names an official number with another UUID) keep the first and are logged ("hodids:" lines).
//
// A Table is immutable once built; the current one is published as a whole (Publish) and readers take no lock
// (Current). It is rebuilt only when the inputs change: at boot, and when the game's record map changes (at a menu or
// a stage start, never mid-stage). The core has no game calls: ids_game.cpp feeds it.
#pragma once

#include <cstdint>
#include <filesystem>
#include <functional>
#include <map>
#include <memory>
#include <set>
#include <string>
#include <string_view>
#include <unordered_map>
#include <vector>

#include "uuid.h"

namespace hod::ids {

// ---- the official table (official.inc) ----
bool IsOfficial(Kind k, uint32_t number);
// The package number whose place (56 + (N - 1) * 10 .. + 9) an enemy record index is in (0: below 56). A package with
// more than 10 records runs on into the next places, so the registry picks the owner among installed packages.
uint32_t EnemyPackage(uint32_t record_index);

// ---- inputs ----

// A character's "equips" (src/hod/chars/equip.h): {"like": UUID, "items": [UUID...], "kinds": [kind word...]}.
struct EquipsDecl {
  bool has_like = false;
  Uuid like;
  std::vector<Uuid> items;
  uint32_t kinds = 0;  // bit t: item type t (weapon 3 .. special 14: EquipKindType)
};
// An "equips" kind word -> its item type (weapon 3, armor 4, subweapon 5, soul 6, darkmagic 7, spell 8, glyph 9,
// spirit 10, beast 11, martial 12, consumable 13, special 14: tools/hodlib itemslots.KINDS). False: not a kind word.
bool EquipKindType(std::string_view word, uint32_t* type);
// A character's "weapon_sprites" (src/hod/chars/wsprites.h): {"like": UUID}, the official character whose weapon
// sprite slot (and path forms) its weapons draw with. Explicit only: no default from "equips" "like".
struct WeaponSpritesDecl {
  bool has_like = false;
  Uuid like;
};

// A character's "module" (OPENHOD_CHAR_MODULES.md F3): the player module image it runs on.
//   {"template": "<name>"}                                  a template image data/player/dllh<name>.dll (12 names)
//   {"own": "<guest path>", "base": "0x...", "id_rva": "0x..."}  its own module ("base", its player slot, may be left out)
// Absent: the def's own module path (a Mod Loader seat module, or an official one).
struct ModuleDecl {
  enum class Kind : uint8_t { kNone, kTemplate, kOwn };
  Kind kind = Kind::kNone;
  std::string tmpl;   // kTemplate: the template's name
  std::string guest;  // kOwn: the module's guest path
  uint32_t base = 0, id_rva = 0;  // kOwn: its player slot base, its id function's rva
};
struct Declared {
  std::string key;   // enemies: the record name (+0x50); chapters: stage_dir; characters: the def path
  Uuid uuid;
  std::string name;  // for messages only
  bool hidden = false;  // characters
  // characters, items: "owner", the UUID of the mod this entry belongs to (one package may hold many mods' content:
  // OPENHOD_100_CHAR_MODS.md §5). Nil: not given, the package's own UUID stands (OwnerOf).
  Uuid owner;
  std::string mod_title;    // characters: "mod_title", the title of the mod it belongs to (another player is told it)
  bool has_equips = false;  // characters: "equips" given (a non-official character's item rule)
  EquipsDecl equips;
  bool has_weapon_sprites = false;  // characters: "weapon_sprites" given (an object)
  WeaponSpritesDecl weapon_sprites;
  ModuleDecl module;  // characters
  // characters: per-character values a template image needs (OPENHOD_CHAR_MODULES.md §2.1): "weapon_index" (Shanoa,
  // Fuma), "whip_sprite" (Julius); unknown names are kept (the module answers ask by name).
  std::map<std::string, uint32_t> host_values;
};

// openhod_ids.json "game_characters" (MODS_100_INSTALL_PLAN.md §3): changes to an official character's item rule, all
// mods' added together: {"uuid": <the game character's UUID>, "equips": {"items": [...], "kinds": [...], "rows":
// ["enchanted"]}}. `rows` names are kept as written (src/hod/chars/equip.h checks them).
struct GameCharacterDecl {
  Uuid uuid;
  EquipsDecl equips;                // "like" is not used for a game character (read, then ignored)
  std::vector<std::string> rows;
};

// mod.json "select_voice" (the Mod Loader's shared package; T-recomp-fork-mod-select-voice): {character uuid: {"bank":
// "data/sound/VX_<name>.xsb", "cue", "cue_ja"}}: what Character Select plays when the character is confirmed. The bank's
// .xwb is beside it. The Mod Loader writes each language to a bank of its own (VX_<x> and VXJ_<x>) and names the English
// one: a cue_ja VXJ_... is in the bank's VXJ_ twin (the game's own naming, sub_825912B8).
struct SelectVoiceDecl {
  std::string bank;    // the bank's file name without data/sound/ and .xsb
  std::string cue;     // English
  std::string cue_ja;  // Japanese; empty: the English one
  std::string bank_ja;  // cue_ja's bank, as `bank`; empty with no cue_ja
};

// One installed package folder.
struct PackageDecl {
  uint32_t number = 0;  // from 000info\packageNN.dat
  std::string folder;   // the content folder's name, for messages
  bool has_mod_json = false, has_ids = false;
  bool has_enemy_folder = false;  // data\enemy (its EnemyParamNN.dat gives records); set by the folder scan
  bool has_uuid = false;  // mod.json "uuid", else openhod_ids.json "package.uuid"
  Uuid uuid;
  std::vector<Declared> enemies, chapters, characters;
  // "items": [{"id": <item id>, "uuid", "name"}] (T-recomp-fork-uuid-char-seatless T-9: a host character's weapon
  // table rows, which have no UUID of their own); key is the item id in decimal, a non-official id
  std::vector<Declared> items;
  std::vector<GameCharacterDecl> game_characters;
  std::map<Uuid, SelectVoiceDecl> select_voice;
  std::vector<std::string> log;  // what was refused in its files
};

// The mod an entry of a package belongs to: its own "owner", else the package's UUID; nil when neither is given.
inline Uuid OwnerOf(const PackageDecl& p, const Declared& d) {
  return !d.owner.IsNil() ? d.owner : p.has_uuid ? p.uuid : Uuid{};
}

// Reads a package's files' text (nullptr: the file is not there).
PackageDecl ReadPackage(uint32_t number, const std::string& folder, const std::string* mod_json,
                        const std::string* openhod_ids);

// A package folder's number: 000info\package<number>.dat, any number (pkgname.h). False: none.
bool PackageNumber(const std::filesystem::path& dir, uint32_t* n);
// An official DLC's package folder: an official number, that DLC's own file in it (officialdlc.h), no mod.json, and not one
// of the HoD tools' folders (HoDMod_NN, HoDGameMod_NN, HoDEditor..., HoDMusic_NN, HoDTitles_NN), whatever number those have.
// Nor a leftover (.installing, .old, .tmp) or a name the runtime can't open (over 42 bytes): such a DLC is installed anew.
// The folder's name says nothing else: a player may have renamed the file it was installed from.
bool IsOfficialPackage(const std::filesystem::path& dir, uint32_t* number = nullptr);
// The official DLC in the content folder, one folder for each: of two folders with the same DLC (installed once under its own
// name and once under another) the one with its own name, else the first by name. HoD Tools picks the same one (officialdlc.py pick). Sorted by number.
struct OfficialFolder {
  uint32_t number = 0;
  std::string folder;
  std::vector<std::string> spare;  // the other folders with the same DLC
};
std::vector<OfficialFolder> OfficialFolders(const std::filesystem::path& content);
// The name a package file is installed under: an official DLC's own one whatever the file is called, else the file's. Empty: it
// is there already (nothing installed is ever replaced). root: the file's top hash as hex (officialdlc.h).
std::string NameToInstall(const std::filesystem::path& content, const std::vector<OfficialFolder>& have,
                          const std::string& root, const std::string& file_name);
// A text file of at most 16 MiB; false when it isn't there or can't be read.
bool ReadTextFile(const std::filesystem::path& p, std::string* out);
// Every package folder in the runtime's content folder (one with 000info\packageNN.dat): its number, mod.json,
// openhod_ids.json and whether it has data\enemy.
std::vector<PackageDecl> ScanPackages(const std::filesystem::path& content);

struct IdentityLine {
  Kind kind;
  uint32_t number;
  Uuid uuid;
  std::string name;
};
// hodmods\identity.txt: "kind number uuid name" per line ('#' comments, blank lines; the name is the rest of the line
// and may be empty). A bad line is logged and skipped.
std::vector<IdentityLine> ParseIdentity(const std::string& text, std::vector<std::string>* log);

// A record in the game's record map (enemy manager +0x2C: index -> record; its name at record +0x50).
struct LoadedRecord {
  uint32_t index;
  std::string name;
  // The package the record was loaded from, as the fork's record loader gave it its index (enemyrec.h); 0: not known,
  // the registry then takes the installed package whose places reach the index.
  uint32_t package = 0;
};

// Guest memory reads (big-endian data as the guest sees it); false for an address the host can't reach.
using ReadFn = std::function<bool(uint32_t addr, void* out, uint32_t n)>;
// The enemy manager's global (0x8291D8F4) and its record map: std::map<u32 index, record*> at manager +0x2C (head at
// +0x30, size at +0x34; node +0 left, +8 right, +0xC key, +0x10 value, +0x15 is-nil), names at record +0x50
// (16 bytes). Filled by sub_8224D090 (ENEMY_DLLS.md §5.1, §7.3).
inline constexpr uint32_t kEnemyMgrGlobal = 0x8291D8F4, kRecordMapHead = 0x30, kRecordMapSize = 0x34,
                          kRecordName = 0x50;
// Reads every record in the map. False (and *why) when there is no manager yet or the map can't be walked.
bool ReadRecordMap(const ReadFn& read, std::vector<LoadedRecord>* out, std::string* why);

struct Inputs {
  std::vector<PackageDecl> packages;
  std::vector<IdentityLine> identity;
  bool records_known = false;  // the record map was read (before the game made it: only official enemies resolve)
  std::vector<LoadedRecord> records;
  // {record name: the name its derived UUID is made from}, where that isn't the record's own (enemyruns.h's known names:
  // a record's name is this install's own choice, its UUID is in saves and the same on every PC)
  std::unordered_map<std::string, std::string> known_names;
};

// ---- the table ----

struct Entry {
  Kind kind;
  uint32_t number;
  Uuid uuid;
  bool official = false, unstable = false;
};

class Table {
 public:
  // false: not installed this run (dormant). An enemy in several packages: the lowest record (Insert).
  bool IndexOf(Kind k, const Uuid& u, uint32_t* index) const;
  bool UuidOf(Kind k, uint32_t index, Uuid* out) const;         // false: no UUID known
  bool IsUnstable(Kind k, uint32_t index) const;
  // The mod a package's content belongs to: an item's own "owner", else its package's UUID; an enemy's and a package's
  // own: the package's UUID. False: official, from identity.txt alone, or a package with no UUID. (Characters have no
  // number here: ids_game.h DeclaredCharacter.owner.)
  bool OwnerOf(Kind k, uint32_t index, Uuid* out) const;
  // FNV-1a 64 over the non-official entries in (kind, number) order: kind u8, number u32 BE, uuid[16]. For the lobby
  // (§5): two tables with the same hash number things the same way.
  uint64_t Hash() const { return hash_; }
  // Every non-official entry, in (kind, number) order (OHMT.numbers is written from it).
  std::vector<Entry> NonOfficial() const;
  size_t Count(Kind k) const;
  // Every number of the kind that has a UUID, ascending.
  std::vector<uint32_t> Numbers(Kind k) const;
  bool RecordsKnown() const { return records_known_; }
  const std::vector<std::string>& Log() const { return log_; }
  // The conflicts a player should see (a subset of Log, one short line each, naming both sides): two UUIDs on one
  // number, one UUID on two numbers, one package number in two folders. The first is kept in each case.
  // (T-recomp-fork-uuid-conflict-notice: the game shows these on the overlay.)
  const std::vector<std::string>& Conflicts() const { return conflicts_; }
  // The two sides of each conflict, in the same order: the one used, the one not used (BothUsed: both are).
  const std::vector<std::pair<std::string, std::string>>& ConflictPairs() const { return conflict_pairs_; }
  // Whether conflict i is one enemy UUID with two names: both enemies work, and share one kill count.
  bool BothUsed(size_t i) const { return both_used_.count(i) != 0; }

  // (Build's: the first entry on a number or a UUID is kept; a conflict is logged and refused.
  // An enemy may be in several packages (two chapters that use one enemy): each has a record of its own, and all of them
  // have the enemy's UUID. IndexOf then answers the first one; who needs the running stage's asks by what the stage has
  // (spawn.cpp). `package`: the package the record is from (0: not known); `title`: the enemy's name there. Two records of
  // one package are two things with one UUID: a conflict, as for every other kind. Two packages whose names for it differ
  // may be: a conflict for the player to see, and both keep it.)
  bool Insert(Kind k, uint32_t n, const Uuid& u, bool official, bool unstable, const std::string& source,
              const Uuid& owner = Uuid{}, uint32_t package = 0, const std::string& title = {});

 private:
  friend std::shared_ptr<const Table> Build(const Inputs& in);
  struct Slot {
    Uuid uuid;
    bool official = false, unstable = false;
    Uuid owner;          // the mod it belongs to (OwnerOf); nil: none known
    std::string source;  // what gave this number its UUID ("official", "package folder X", "record R of package N")
    uint32_t package = 0;  // enemies: Insert's
    std::string title;
  };
  std::map<uint32_t, Slot> by_index_[kKindCount];
  std::unordered_map<Uuid, uint32_t, UuidHash> by_uuid_[kKindCount];
  std::vector<std::string> log_;
  std::vector<std::string> conflicts_;
  std::vector<std::pair<std::string, std::string>> conflict_pairs_;
  std::set<size_t> both_used_;  // (places in conflict_pairs_)
  uint64_t hash_ = 0;
  bool records_known_ = false;
};

std::shared_ptr<const Table> Build(const Inputs& in);

// What the installed chapters, items and characters are called, for messages: the packages' declarations, then identity.txt.
using Names = std::map<std::pair<Kind, Uuid>, std::string>;
Names NamesOf(const Inputs& in);

// ---- the running game's table ----

void Publish(std::shared_ptr<const Table> t);
// The current table (never null: before the first Publish, the official table alone).
std::shared_ptr<const Table> Current();

inline bool IndexOf(Kind k, const Uuid& u, uint32_t* index) { return Current()->IndexOf(k, u, index); }
inline bool UuidOf(Kind k, uint32_t index, Uuid* out) { return Current()->UuidOf(k, index, out); }
inline uint64_t TableHash() { return Current()->Hash(); }

}  // namespace hod::ids
