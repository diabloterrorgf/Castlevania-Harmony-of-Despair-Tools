// OpenHoD game API 6: the identity registry, the Compendium by UUID, the mod host's state and the game's settings
// (HoD Map Editor docs/research/OPENHOD_GAME_API.md §4.5; rows T-recomp-fork-uuid-api, T-modloader-openhod-api).
//
// The handlers (api_ext.cpp) stay game-free like the rest of the core: what they answer comes from sources the game
// glue gives at boot, as online.members does (SetMembers):
//   - IdsSource: the identity registry (src/hod/ids) and the Compendium table (src/hod/bestiary.h), with the dormant
//     OHIT / OHEQ counts (src/hod/items/items_save.h); api_ids_source.cpp builds it from those (no game calls);
//   - ModsSource: the mod host's inputs at this start (src/hod/host.cpp);
//   - SettingsSource: the SDK's settings registry (api_game.cpp).
// A source not given makes its functions answer {"error": "unavailable", "detail": "<source>"}.
// Every source function runs on the drain's game thread under the API lock: quick, no API calls back, no game lock.
#pragma once

#include <cstdint>
#include <functional>
#include <map>
#include <optional>
#include <string>
#include <vector>

#include "api.h"
#include "json.h"

namespace hod::api {

// ids::Kind's order (src/hod/ids/uuid.h): the names the API takes and answers.
inline constexpr const char* kIdKinds[] = {"enemy", "item", "chapter", "character", "package", "clone_class"};
inline constexpr int kIdKindCount = 6;
// The kind's number for a name; -1 for none.
int IdKindOf(const std::string& name);

// Guest memory reads, as the identity registry's record map walk wants them (big-endian bytes as the guest has them).
using GuestRead = std::function<bool(uint32_t addr, void* out, uint32_t n)>;

struct IdEntry {
  int kind = 0;
  uint32_t index = 0;
  std::string uuid;
  bool unstable = false;
};

struct BestiaryEntry {
  std::string uuid;
  uint32_t kills = 0, flags = 0, first_kill_time = 0;
  bool resolved = false;  // the UUID has a record this run (record is its index)
  uint32_t record = 0;
};
inline constexpr uint32_t kBestiarySeen = 1u << 0, kBestiaryHard = 1u << 1;  // (bestiary.h kFlagSeen, kFlagHard)

struct IdsSource {
  // 1: installed (*index set), 0: not installed this run or unknown, -1: not a UUID's text.
  int (*lookup)(int kind, const std::string& uuid, uint32_t* index) = nullptr;
  bool (*uuid_of)(int kind, uint32_t index, std::string* uuid) = nullptr;
  // A UUID's text in the registry's own form (the form uuid_of, list and bestiary give); false: not a UUID.
  bool (*canon)(const std::string& text, std::string* out) = nullptr;
  std::vector<IdEntry> (*list)() = nullptr;     // every non-official entry, (kind, index) order
  uint64_t (*hash)() = nullptr;
  bool (*records_known)() = nullptr;
  std::vector<std::string> (*conflicts)() = nullptr;
  std::vector<BestiaryEntry> (*bestiary)() = nullptr;  // the Compendium table, table order
  size_t (*dormant_items)() = nullptr;
  size_t (*dormant_equips)() = nullptr;
  // The game's enemy record map: index -> record name (empty when there is no manager yet).
  std::vector<std::pair<uint32_t, std::string>> (*records)(const GuestRead& read) = nullptr;
};
void SetIdsSource(const IdsSource* s);  // nullptr: none (the functions answer "unavailable")
const IdsSource* GetIdsSource();
// The registry over src/hod/ids and src/hod/bestiary.h (api_ids_source.cpp); the dormant counts are the glue's
// (src/hod/items/items_save.h DormantItems / DormantEquips; null: 0). The first call's counts are kept.
const IdsSource* RegistryIdsSource(size_t (*dormant_items)(), size_t (*dormant_equips)());

struct ModsInfo {
  std::string state;  // "stock" (no Mod Loader inputs), "inputs", "off_proxy" (the HoD proxy is next to the game)
  std::vector<std::string> features;       // HOD_FEATURES
  std::vector<std::string> vars;           // the HOD_* variables set (names)
  std::vector<std::string> hodmods_files;  // <exe>\hodmods's files
  std::vector<std::string> modules;        // the registered module files (hodmods\modules.txt), lower case
  std::string feature_data;                // HOD_FEATURE_DATA, the folder of the engine kinds' files (empty: none)
};
void SetModsSource(ModsInfo (*mods)());

struct SettingInfo {
  std::string name, value, default_value, layer, mode;
  bool restart_pending = false, frozen = false, no_save = false;
};
struct SettingsSource {
  // A full name gives that setting, a scope every setting under it ("remap" -> "remap.*"), "" all; empty: none.
  std::vector<SettingInfo> (*get)(const std::string& name) = nullptr;
  // Sets at the runtime layer; false with *why ("not found", or the setting's refusal).
  bool (*set)(const std::string& name, const std::string& value, std::string* why) = nullptr;
  // After a set that went through: what the game shows follows the new value (the FPS line).
  void (*changed)() = nullptr;
};
void SetSettingsSource(const SettingsSource* s);

// text.key / text.missing (API 12; src/hod/textkeys.h): the mod text table's ids and the ids the game had no string for.
struct TextMissInfo {
  uint32_t id = 0, code = 0, caller = 0, caller2 = 0;
  uint64_t count = 0;
};
struct TextSource {
  uint32_t (*id_of)(const std::string& mod, const std::string& key) = nullptr;  // 0: no such key
  std::vector<TextMissInfo> (*misses)() = nullptr;                               // first seen first
  uint64_t (*dropped)() = nullptr;  // failed lookups of ids past the kept list
};
void SetTextSource(const TextSource* s);  // nullptr: none (the functions answer "unavailable")

// An "id" argument (api.toml type id) of kind `kind`: an int as it is, or a UUID's text resolved through the registry
// (IdsSource::lookup). False with *error / *detail set: "bad args" (not a UUID's text), "dormant" (a UUID not installed
// this run), "unavailable" (no registry).
bool ResolveIdArg(int kind, const json::Value& v, int64_t* out, std::string* error, std::string* detail);

// The argument `name` of `args` (api.toml type id) as an index of kind `kind` (kIdKinds' order): ResolveIdArg's answer as an
// error Result ("bad args" / "dormant" / "unavailable"), nullopt when *out is set. The arg must be there (the dispatcher
// checked it); an optional one is looked up by the caller first.
std::optional<Result> IdArgOf(int kind, const json::Value& args, const char* name, int64_t* out);

// An item id the commands and reads take: stock 0-8330, or an extension id (items.h). One shape check for both
// (ItemArg in api_commands.cpp adds the guest row lookup, ReadItem in api_reads.cpp is this).
bool IsItemId(int64_t item);

// The UUID text of index `index` of kind `kind` (kIdKinds' order), or null when there is none (no registry, a record
// with no UUID, a negative or too large index). Answers carry it beside each number (API 21).
json::Value UuidOrNull(int kind, int64_t index);
// An answer's {number, uuid} pair as two fields of `o`: `name` = the number (or null), `name`_uuid = UuidOrNull.
void SetWithUuid(json::Value& o, const char* name, int kind, const json::Value& number);
// The character a player plays, by the player object's own id field (+2328): its constructor sub_824457B8 stores there what
// the module's id function (ctrl vtable entry 144) answered, a mod character's own number included. Not decoded from that
// function's code: a mod character's image is its template's, so the code names the template. nullopt when not readable.
std::optional<int> PlayerCharacterRead(const Ctx& c, uint32_t player);
// The chapter number of the stage manager's list entry `stage_index` (stage.list's "chapter"), nullopt when not readable.
std::optional<uint32_t> StageChapterAt(Ctx& c, uint32_t stage_index);

// The cleared bytes of the chapters past the save model's 32 (src/hod/ports/chapters.h: the fork's own section, saved
// beside the game's). Without a source (an offline test) there are none.
struct ChapterClears {
  uint32_t (*last)() = nullptr;   // the last chapter number it answers for now (99 at least, more with more chapters)
  uint8_t (*get)(uint32_t chapter, uint32_t difficulty) = nullptr;
  void (*set)(uint32_t chapter, uint32_t difficulty, uint8_t v) = nullptr;
};
void SetChapterClears(const ChapterClears* s);   // (kept by address)
uint32_t LastClearChapter();   // 32 without a source
// A chapter's byte wherever it is (difficulty 0 Normal, 1 Hard); nullopt / false where it can't be read or written.
std::optional<uint8_t> ClearedRead(const Ctx& c, uint32_t chapter, uint32_t difficulty);
bool ClearedWrite(const Ctx& c, uint32_t chapter, uint32_t difficulty, uint8_t v);

// The message box state game.scene and menu.screen give: the msgbox global's (-2 while a box is up), and -2 too while the
// main menu shows its own box (API 32).
std::optional<int32_t> MsgboxState(const model::Model& m);

// ---- API 9 (T-sense-fork-char-select-menu): menu.screen, menu.char_select. The model gives the menu book, the page
// data's cursor words and the select object (fields.toml "API 9"); the START window comes from uiwin.h (noted by the
// stage machine's copy-port); the select's rows and its last notice come from chars/select (the game glue sets this
// source in chars/select_game.cpp Arm).
struct SelectRowInfo {
  std::string uuid;      // "" : a table record with no UUID
  std::string name;      // the display name ("" : none known)
  bool official = false;
  bool loaded = false;   // the character has a record in the table now
  uint32_t run = 0;      // its id in the table now (0: not loaded)
};
struct MenuSource {
  // The rows of select object `obj` in list order; false: no session for that object.
  bool (*select_rows)(uint32_t obj, std::vector<SelectRowInfo>* rows, bool* identity) = nullptr;
  // The select's last player notice: its number this run (0: none yet) and text.
  uint32_t (*select_notice)(std::string* text) = nullptr;
};
void SetMenuSource(const MenuSource* s);  // nullptr: none (menu.char_select answers rows null)

// API 10 (T-recomp-fork-api-sound-play): the game's own cue calls, given by the behaviour engine's glue (bh_host.cpp:
// the proxy's features.h behaviour_game_sound_h / stop_sound / sound_alive, as hod.sound / hod.stop_sound call them),
// on the drain's game thread. A source not given makes sound.* answer {"error": "unavailable", "detail": "sound"}.
struct SoundSource {
  // Plays cue (checked: [A-Za-z0-9_], 1-63) at world (x, y) in a stage, without a position outside one. 1 played and a
  // loaded bank has it, 0 played but the bank check couldn't be made (*gh set) or not played (no loaded bank has it:
  // *gh 0xFFFFFFFF), -1 no call could be made. *gh: the game's cue handle when played, else 0xFFFFFFFF.
  int (*play)(const char* cue, double x, double y, uint32_t* gh) = nullptr;
  int (*stop)(uint32_t gh) = nullptr;    // the game's stop at once: 1 sent, -1 no call
  int (*alive)(uint32_t gh) = nullptr;   // the game's generation-checked state test: 1 playing, 0 not, -1 no call
};
void SetSoundSource(const SoundSource* s);

// API 10 (T-recomp-fork-api-mod-store): a loaded behaviour mod's hod.store, read-only, given by the glue (bh_host.cpp:
// the proxy's bh_store.h maps under each store's own lock). Quick: no file reads, no game calls.
struct StoreInfo {
  std::string id, uuid;    // the mod's id; its store's 32-hex UUID ("" when it has no store)
  std::string status;      // hod.store.status()'s name, or "none" (no store)
  bool ready = false, writable = false;
  int32_t version = 0;     // data_version (0 while not ready)
  uint32_t bytes = 0;      // the serialized data's size (0 while not ready)
  int count = 0;           // keys (0 while not ready)
};
struct StoreSource {
  // mod: a loaded behaviour mod's id, or its store's UUID (32 hex digits, dashes and case ignored). False: none.
  bool (*info)(const std::string& mod, StoreInfo* out) = nullptr;
  // key's value as canonical JSON text; false: no such mod or key, or the store not ready.
  bool (*value)(const std::string& mod, const std::string& key, std::string* json) = nullptr;
  std::vector<std::string> (*keys)(const std::string& mod) = nullptr;   // sorted ([] not ready / no such mod)
};
void SetStoreSource(const StoreSource* s);

// ---- API 31 (T-recomp-fork-enemy-grab step 6): an enemy's size and grab state for entity.get, so Game-sense reads
// them. Given by the behaviour engine's glue (bh_host.cpp: src/hod/grab InfoOf and its table, bh_boxes.h size_of, the
// same answers as hod.enemy_info's). Without a source the fields are null.
struct EnemyGrabInfo {
  bool has_size = false;   // w, h: the middle of its hurt shapes over the last 60 frames (recorded while a mod asks)
  double w = 0, h = 0;
  bool has_box = false;    // l, t, r, b: its hurt rectangle now, px from its position
  double l = 0, t = 0, r = 0, b = 0;
  bool grabbable = false;
  std::string why;         // hod.enemy_info's why ("" when grabbable)
  std::string allow;       // the authors' "Can be grabbed" as it applies: "default", "yes", "no"
  int held = 0;            // 0 free, 1 held, 2 thrown
  uint32_t holder = 0;     // held / thrown: the player's handle
  bool remote = false;     // held / thrown by another PC's player (this PC's copy of that grab)
};
struct EnemyGrabSource {
  bool (*of)(uint32_t obj, EnemyGrabInfo* out) = nullptr;   // false: no live enemy there
};
void SetEnemyGrabSource(const EnemyGrabSource* s);
const EnemyGrabSource* GetEnemyGrabSource();

// ---- API 17 (T-sense-replay-menu): replay.state, menu.replays, ui.notices. The model gives the replay object, its
// header and the replay pages (fields.toml "API 17"); the OHRP chunk (replays by UUID) comes from src/hod/play's game
// glue (replay_ids_game.cpp Arm sets this source), and the notices from the app's notice call (NoteNotice).
struct ReplayChunkNumber {
  int kind = 0;            // ids::Kind (kIdKinds' order)
  uint32_t number = 0;     // the number as the chunk holds it (the recording run's until the playback start rewrites it)
  std::string uuid;
  bool required = false;
};
struct ReplayChunkInfo {
  int state = 0;           // 0 no chunk, 1 read, -1 bad (why says)
  std::string why;
  bool partial = false;
  uint64_t table_hash = 0;
  std::vector<ReplayChunkNumber> numbers;
  size_t inventory = 0, mastery = 0;
};
struct ReplaySource {
  // The chunk in the header area at `header` (guest address), read through `read`; false: none could be read.
  bool (*chunk)(const GuestRead& read, uint32_t header, ReplayChunkInfo* out) = nullptr;
  // API 29: the UUID of the look the replay was recorded with; "" none.
  std::string (*look)(const GuestRead& read, uint32_t header) = nullptr;
};
void SetReplaySource(const ReplaySource* s);  // nullptr: none (replay.state answers chunk null)

// ---- API 29 (T-recomp-fork-looks): looks (chars/looks.h), given by chars/looks_api.cpp. UUIDs as the registry writes
// them; "" for none. A source not given: looks.list answers {"error": "unavailable", "detail": "looks"}, the other
// reads' look fields null.
// A custom palette's color (chars/palette.h): the row of the character's palette, the color 1-15 in it, "#rrggbb".
struct LookColor {
  int row = 0, index = 0;
  std::string rgb;
};
struct LookInfo {
  std::string uuid, character, owner;
  std::string name;                          // English
  std::map<std::string, std::string> names;  // by language
  bool sprite = false;                       // own pictures (else a palette)
  int base = 0;
  uint32_t package = 0;
  std::string body;                          // its body .opd in the package
  // A custom palette made in the game (a run-time look; its uuid is the content UUID, of version 8): no package and no
  // body. palette: the UUID of this PC's saved palette with these colors ("": another player's or a replay's).
  bool custom = false;
  std::string palette;
  std::vector<LookColor> colors;
};
struct LooksSource {
  std::vector<LookInfo> (*list)() = nullptr;   // every installed one, picker order, then the custom palettes known here
  bool (*find)(const std::string& uuid, LookInfo* out) = nullptr;   // false: not installed
  // The open color picker of a character with looks: its entries ("": one of the 8 colors; "custom": the Custom entry
  // that makes a palette). False: none open, or the character has no looks.
  bool (*picker)(uint32_t* entry, std::vector<std::string>* entries) = nullptr;
  // What this PC's player wears as `character` with the game's color; the stated one is always installed here.
  std::string (*chosen)(const std::string& character, int colour) = nullptr;   // an uninstalled one too
  std::string (*stated)(const std::string& character, int colour) = nullptr;   // as the lobby's messages carry it
  std::string (*member)(uint32_t member) = nullptr;     // another lobby member's, as its messages state it
  bool (*player)(uint32_t slot, LookInfo* out) = nullptr;   // the stage's player in this slot; false: a color
};
void SetLooksSource(const LooksSource* s);
const LooksSource* GetLooksSource();
// {look_uuid, look_installed, palette_uuid, colors} of `o`: installed means for this character (look "": all null);
// palette_uuid and colors only for a custom palette known here.
void SetLook(json::Value& o, const std::string& look, const std::string& character);

// An overlay notice the app posted (any thread): kept for ui.notices (the last 32, numbered from 1 this run).
void NoteNotice(const std::string& text);

// API 31 (T-sense-player-hp): player.hurt's damage, given by the behaviour engine's glue (bh_host.cpp: the proxy's
// features.h behaviour_hurt_self, the very call hod.hurt_self makes: the game's incoming damage sub_8244BF10 with no
// attacker, as the stage hazards and the poison tick call it), on the drain's game thread. Not given: player.hurt
// answers {"error": "unavailable", "detail": "hurt"}.
struct HurtSource {
  // opts: hod.hurt_self's bits (1 reaction, 2 lethal, 4 from behind); amount > 0. 1 called (*answer: the game's r3, 0
  // applied, < 0 refused), 0 refused before any call (not this machine's live player, a self-hurt already running, no
  // guest block now), -1 no call could be made (no game thread).
  int (*hurt)(uint32_t player, double amount, uint32_t opts, int32_t* answer) = nullptr;
  // The HP clamp hook a non-lethal reaction hit needs (installed at boot only when a mod names hod.hurt_self).
  bool (*clamp_on)() = nullptr;
};
void SetHurtSource(const HurtSource* s);
const HurtSource* GetHurtSource();

}  // namespace hod::api
