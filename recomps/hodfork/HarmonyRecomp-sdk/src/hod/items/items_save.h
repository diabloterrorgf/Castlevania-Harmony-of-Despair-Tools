// OpenHoD: non-official items in the save by UUID (HoD Map Editor docs/research/OPENHOD_UUID_CONTENT.md §4.2-4.3,
// OPENHOD_MOVE_SLOTS.md §3.2 and §4.3; row T-recomp-fork-uuid-items). Two required chunks of the save's extension
// area (src/hod/ports/savefile.h):
//
//   OHIT v1: per item: uuid[16], inventory byte u8, pad[3], mastery count u8, {character uuid[16], points u32} x n.
//     Every non-official item id with a UUID this run and a non-zero inventory byte: stock ids below 8331 (their byte
//     at save model + 0x3E8 + id) and extension ids (their byte in items::inv), and every such item with mastery in
//     items::mastery (owned or not). The mastery list is the item's mastery per character UUID (items_mastery.h: every
//     mod item with a UUID keeps its mastery there, never in a stock word): the reader puts the entries of characters
//     installed this run (ids 1-16) into the store and keeps the others, written back with the item. Loaded clears
//     the store (every load and the game's reset).
//   OHEQ v2: per equipped word: character uuid[16], slot u16, pad[2], item uuid[16]. A slot 0-14 word of a character
//     with a UUID (save model + 0x28 + (id - 1) * 60, 15 u32) holding a non-official item with a UUID. The reader
//     also takes v1 (slot u8, pad[3]). Slots past 14 (the extra slots, T-recomp-fork-moveslots-layout) are kept as
//     read and written back.
//
// Load: Loaded clears the extension store. When the file has OHIT it also clears every stock non-official inventory
// byte whose item has a UUID this run, and when it has OHEQ every such equipped word in the row of a character with a
// UUID (the rows the writer saves): those were the numbering of the run that wrote the file, and the chunks hold them
// by UUID (§4.3 step 2, as CHUU does for chapters). A stock save, or an area without the chunk (written before it
// existed, or with nothing to hold), keeps them at their numbers. An equipped extension id is cleared on every load
// (its number means nothing outside the run that wrote it). The readers put each entry whose UUIDs resolve this run
// back (the byte through inv::Set or the stock byte; an equipped item into an empty slot, or one holding a stale
// number: a non-official id with no UUID this run); the others stay dormant and are written back unchanged, so an
// item whose mod is off comes back, equipped, when the mod is on again.
//
// With OHMT (save_meta.h: the save's own numbering; §4.3 step 7), Loaded first holds by UUID what the stock block has
// at numbers OHMT names: each non-official inventory byte below 8331 whose old id has a UUID there ("legacy item"), and
// each equipped word (slots 0-14) holding a non-official old id with a UUID there, in the row of a character that is
// official or whose old id has a UUID there ("legacy equip"), and clears exactly those bytes and words (and extension
// ids, as always). A number OHMT does not name had no UUID when the file was written, so the game read it at its
// number: it stays there, whether or not it has a UUID this run (a chunk entry for that UUID still lands as without
// OHMT). Finished (after the readers) applies the legacy entries no OHIT entry (same item UUID) or OHEQ entry (same
// character UUID and slot) stood for, as the chunks' entries are applied: resolved this run, the byte / the slot (OHEQ's
// rules; a slot that holds another item keeps the entry dormant); not resolved, kept dormant and written back in
// OHIT / OHEQ (a legacy entry has no mastery: the stock words hold none for mod items).
// A mod's character with an entry in OHCR (chars/rows.h) wears what that says: its legacy equips (the stock block's row of its
// seat is an old copy), and OHEQ's entries for the slots that entry has something in, are dropped.
#pragma once

#include <cstdint>
#include <vector>

#include "../ids/uuid.h"

namespace hod::items::save {

inline constexpr uint16_t kOhitVersion = 1;
inline constexpr uint16_t kOheqVersion = 2;
inline constexpr uint32_t kOhitHead = 21;   // uuid, byte, pad[3], mastery count
inline constexpr uint32_t kMasteryEntry = 20;
inline constexpr uint32_t kOheqEntry = 36;  // character uuid, slot + pad (4), item uuid
inline constexpr uint32_t kEquipOffset = 0x28;
inline constexpr uint32_t kEquipRow = 60;
inline constexpr uint32_t kEquipSlots = 15;
inline constexpr uint32_t kEquipChars = 16;  // character ids 1-16

// The steps, on the save model at `model` (guest address) in `base` (savefile's hooks call these; tests call them).
// `numbered`: the save has OHMT (save_meta.h); its numbering is read through savemeta::OldUuid.
void OnLoaded(bool has_ohit, bool has_oheq, uint8_t* base, uint32_t model, bool numbered = false);
// After every reader: the legacy entries Loaded held (OHMT only), and OHEQ's entries that OHCR stands for.
void OnFinished(uint8_t* base, uint32_t model);
bool ReadOhit(const std::vector<uint8_t>& data, uint8_t* base, uint32_t model);
bool ReadOheq(const std::vector<uint8_t>& data, uint16_t version, uint8_t* base, uint32_t model);
std::vector<uint8_t> WriteOhit(uint8_t* base, uint32_t model);
std::vector<uint8_t> WriteOheq(uint8_t* base, uint32_t model);
// The item kept for a slot of one of the game's own characters because its mod is off (nil: none), taken out; and one put
// there (false: not such a character, or a slot past 14). As chars/rows.h TakePending / PutPending for the others.
ids::Uuid TakeKeptEquip(const ids::Uuid& character, uint32_t slot);
bool KeepEquip(const ids::Uuid& character, uint32_t slot, const ids::Uuid& item);
// The title starts again in this process: nothing of the last save is left (the extension ids' inventory bytes and the
// mod items' mastery of the save model at `model`, the kept entries), as at start-up.
void NewLaunch(uint32_t model);
// Entries kept for items or characters not installed this run (tools, tests).
size_t DormantItems();
size_t DormantEquips();

}  // namespace hod::items::save
