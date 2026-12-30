// OpenHoD: a mod's copy of one of the game's skills is cast as its original (HoD Map Editor KNOWN_BUGS.md
// B-fork-copy-shot-not-tied; the copies themselves: shotcopies.h).
//
// [code] A cast goes through the caster's module. The skill button (sub_82450C88) asks the ctrl for it (vtable +448: the
// slot's kind, the item's index in its type, its class), and the ctrl refuses or keeps class and index at +316 / +312. Its cast
// states then decide by that index, as numbers in their code: which motion, whether it works in the air, whether the shot is
// held, and whether the cast is tied to the state (Soma's souls 28 and 34, Charlotte's spell 9, Maria's beast 4,
// Alucard's dark magic 0). They queue the shot as a 44-byte record at ctrl+424..+428, which the player's late update
// (sub_8244CE88) hands to the cast sub_8244CA98 and ends when the state does. A copy's index is none of those numbers.
//
// So the module is given the original's index, wherever the game hands it one:
//   - the button, and another player's attack pose (vtable +460, sub_824626F0): ctrl+312;
//   - the guardian soul the player holds (vtable +556, sub_824501D0): ctrl+760, which Soma's states compare with 36, 47, 67;
//   - the voice of a guardian soul that comes out (vtable +1116, sub_824501D0 and sub_824504F0).
// Outside the modules only sub_82445D78 reads such an index back (vtable +560, the held soul's price). The records the module
// queued for the original become the copy's before sub_8244CE88 takes them, so the cast, its power, level, cost,
// mastery and what the other players get stay the copy's. A tied shot's index and kind stay with the player (+2584, +2604),
// and sub_82448600 asks there for dark magic 0 (blood heals): asked for the copy's original. The lines in the game's functions
// are gen_items_walks.py's GATE.
//
// Alucard's held Hellfire queues another skill's shot: soul 3's, with that soul's row. A copy's cast makes the same shot
// with its own row: the record becomes the copy's, and its word +28 names the shot (kOther). sub_8244CA98 gets that word as r10, uses it
// for tie slot 4 alone and sends its low 16 bits to the other players, so they make the same shot. Such a pair is a number in the
// modules' code: kinds 2-8 and an index below 2048 fit.
//
// The class is the game's number at 0x821D48E0 (2 sub-weapon, 3 soul, 4 dark magic, 5 spell, 6 glyph, 7 spirit, 8
// beast), which is the record's kind too. Weapons (1) are left alone: items/glyphw.h.
#pragma once

#include <cstdint>

namespace hod::items::castas {

inline constexpr uint32_t kIndexAt = 312, kClassAt = 316;             // in the ctrl: the cast asked for
inline constexpr uint32_t kHeldTypeAt = 756, kHeldAt = 760;           // the held guardian soul: item type (6) and index
inline constexpr uint32_t kQueueAt = 424, kQueueEndAt = 428;          // its queued shots
// a record: +0 index, +4 kind, +16 the tie slot, +28 tie slot 4's second motion, +40 the attack's slot kind
inline constexpr uint32_t kRecordBytes = 44, kRecordTie = 16, kRecordWord = 28, kRecordSlotKind = 40;
inline constexpr uint32_t kPlayerCtrl = 2340;
inline constexpr uint32_t kSoulClass = 3, kSoulType = 6;

// The other shot a copy's cast makes, in a record's word +28: bit 15, the kind in bits 11-14, the index below.
inline constexpr uint32_t kOther = 0x8000, kOtherShift = 11, kOtherIndexes = 1u << kOtherShift;
constexpr uint32_t OtherWord(uint32_t kind, uint32_t index) { return kOther | kind << kOtherShift | index; }

// The index the caster's module gets for (class, index): a copy's original, else itself.
uint32_t ForModule(uint32_t item_class, uint32_t index);
// The ctrl took the cast (class, index): its shots are the copy's from now on, or nobody's when the item is no copy.
void Taken(uint32_t ctrl, uint32_t item_class, uint32_t index);
// The ctrl is told of the guardian soul `index` the player holds: what its module gets.
uint32_t Held(uint32_t ctrl, uint32_t index);
// The item a module's answer (item type, index) about the held soul means: the copy's index for its original's.
uint32_t HeldItem(uint32_t ctrl, uint32_t item_type, uint32_t index);
// The shots `ctrl`'s module queued for the original of the copy it casts, or holds, become the copy's.
void ResolveQueue(uint8_t* base, uint32_t ctrl);

void ResetForTest();

}  // namespace hod::items::castas
