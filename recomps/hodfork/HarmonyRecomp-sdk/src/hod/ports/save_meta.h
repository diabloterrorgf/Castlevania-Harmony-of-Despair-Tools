// openhod: the save's meta chunk OHMT (OPENHOD_UUID_CONTENT.md §4.2-4.3; row T-recomp-fork-uuid-save-container): the
// numbering of the stock block written beside it, so a later run reads the stock block's non-official numbers back to
// their UUIDs (§4.3 step 7) whatever numbers that run gives them.
//
// OHMT v1, required, big-endian (savefile.h's extension area):
//   stamp length u16, then that many bytes of UTF-8: the writing build (OPENHOD_VERSION, the release the fork
//     was built as; at most 255 bytes written);
//   last chapter uuid[16]: the chapter at save model +0x36FC (u8), all zero when it has no UUID;
//   selected character uuid[16]: the character at save model +0x32C8 (chars/current.h: a run id, kept wide beside the
//     byte), all zero when it has no UUID. The stock block itself never holds a run id (savefile.h FileSelected);
//   table hash u64: ids::TableHash() of the writing run;
//   numbers count u32, then count x {kind u8 (ids::Kind), number u32, uuid[16]} (21 bytes): every non-official entry
//     of the writing run's identity table (Table::NonOfficial).
// The decoder refuses short data, a count that does not fit, a kind past ids::kKindCount and trailing bytes; the same
// (kind, number) twice keeps the first.
//
// Write: the writer runs before the ported write puts the stock block in the file (savefile::PrepareWrite), so the
// numbering it records is the stock block's. It writes the chunk only when the table has non-official entries or the
// selected character is a mod's (a run with no mod content keeps its saves stock), and savefile leaves out an area
// holding OHMT alone, unless a mod character is selected (only OHMT names it).
//
// Load: savefile hands the chunk to this file's early reader (savefile::RegisterEarly) after the area's checks and
// before any module's Loaded hook, so those hooks can hold their old non-official bytes by UUID (Numbered, OldUuid)
// before they clear them. Forgotten at the start of every load, at the game's reset and when a load is refused. The
// chunk's normal reader (first of the readers) puts the last chapter and the selected character back at this run's
// numbers when their UUIDs resolve; when one does not, the stock byte stays (the game falls back, sub_822244B0). The
// Compendium's legacy slots are claimed by bestiary_save's Finished hook (Numbers), the items' and chapters' by their
// own hooks (items_save.cpp, chapters.cpp).
#pragma once

#include <cstddef>
#include <cstdint>
#include <string>
#include <vector>

#include "../ids/uuid.h"

namespace hod::savemeta {

inline constexpr uint16_t kVersion = 1;
inline constexpr uint32_t kLastChapter = 0x36FC;         // save model: the last chapter played (u8)
inline constexpr uint32_t kSelectedCharacter = 0x32C8;   // save model: the selected character id (u8)
inline constexpr uint32_t kNumberBytes = 21;             // kind u8, number u32, uuid[16]
inline constexpr size_t kMaxStamp = 255;

struct Number {
  ids::Kind kind;
  uint32_t number;
  ids::Uuid uuid;
};

struct Meta {
  std::string stamp;
  ids::Uuid last_chapter, selected_character;
  uint64_t table_hash = 0;
  std::vector<Number> numbers;
};

// The codec. Decode keeps the first of two numbers with the same (kind, number).
std::vector<uint8_t> Encode(const Meta& m);
bool Decode(const uint8_t* p, size_t n, Meta* out, std::string* why);

// ---- the last load (for the other modules' Loaded, reader and Finished hooks)

// This load's area had OHMT (false after a stock load, an area without it, a reset or a refusal).
bool Numbered();
// The UUID the save's numbering gave `old_number` of kind `k` (false: not in OHMT, or no OHMT).
bool OldUuid(ids::Kind k, uint32_t old_number, ids::Uuid* out);
// The save's numbers, in the chunk's order (duplicates dropped); empty without OHMT.
std::vector<Number> Numbers();
// The decoded chunk (default values without OHMT).
Meta Last();

// ---- characters: numbered by hod::chars (run ids, chars.h), not by the identity table

// The selected character's UUID <-> id go through these when set (the game sets hod::chars'; null: the identity
// table, which numbers official characters only). uuid_of false: no UUID, written as all zero; id_of false: the byte
// stays for now (the table is not built yet: rows_save.h sets it then).
using CharacterUuidOf = bool (*)(uint32_t id, ids::Uuid* out);
using CharacterIdOf = bool (*)(const ids::Uuid& u, uint32_t* id);
void SetCharacterResolvers(CharacterUuidOf uuid_of, CharacterIdOf id_of);

// ---- the chunk's steps (registered with savefile at start-up; tests call them)

// The early reader: nullptr forgets; a chunk is decoded (false: malformed).
bool Early(const std::vector<uint8_t>* data);
// The normal reader's step: the last chapter and the selected character into the model at `model`.
void Apply(uint8_t* base, uint32_t model);
// The writer's data; empty when the table has no non-official entry.
std::vector<uint8_t> Write(uint8_t* base, uint32_t model);

}  // namespace hod::savemeta
