// openhod: an old save read by its own numbers (row B-openhod-exe-reads-old-save-by-own-numbers).
//
// A save of the old game (no OHSV area) holds mods' things by the numbers of the install that wrote it. HoD Tools keeps
// those numbers beside it, by UUID: <save root>/hodmods/_profiles/<profile>/numbers.json (tools/hodlib/saveremap.py). The
// Mod Loader converts such a save before the game starts. When the game is started without it, this file does: from the
// record it makes the chunks the tools' conversion makes (saveconvert.py), and savefile.h reads them as if they had been
// in the file:
//   OHMT  the numbering, the last level, the selected character (save_meta.h);
//   OHIT  each mod item with copies or mastery, the mastery from the block's words, which the game never reads by itself;
//   OHCR  the characters of the seats 12-15, under the UUIDs the record names for them (chars/rows.h);
//   OHRN  empty, not required, no reader: every build writes it back, and HoD Tools sees by it that the numbers were
//         right although the save's are others now.
// What HoD Tools keeps in other files (levels 33-99, what "To stock" put aside, characters with no seat) its next start
// brings in: the record stays where it is.
//
// The save hash in the record is of the last start, before the old game saved: another one says nothing. It counts only
// for a change that was under way (pending). A record that can't be read is as none.
//
// The old game can give a seat to another character while it runs. The record is of the last start then; characters.json
// beside it has the seats of the save whose hash it names. One of another save that is newer than the record and has
// somebody else at a seat in use: nobody can say whose rows those are (kUnsure).
//
// Not converted, and not loaded by this start's numbers either (kUnsure: the save is refused, its file untouched), when
// something in the block is at a number that a thing of this start has and the record does not name it, or names (items) a
// thing this start doesn't know there. The Mod Loader's next start settles it. A level this start knows neither by
// its UUID nor by its number stays at that number, unnamed: without the Mod Loader's identity.txt the game still has it there,
// the player may go on with it, and HoD Tools names it later (saveconvert.by_record). An item is always named: one with no
// table row in this start would be taken off whoever wears it, and only its UUID keeps it (chars/offitems.h).
#pragma once

#include <cstddef>
#include <cstdint>
#include <map>
#include <string>
#include <utility>

#include "../ids/uuid.h"
#include "savefile.h"
#include "sha256.h"

namespace hod::saverecord {

// {(kind, number): UUID} in the save's terms: items by item id, levels 12-32, enemy records, packages, seats 12-15.
using Numbers = std::map<std::pair<ids::Kind, uint32_t>, ids::Uuid>;

// numbers.json's text for a save with this hash. False (and *why): no numbering to go by.
bool ReadRecord(const std::string& text, const std::string& save_sha, Numbers* out, std::string* why);

// characters.json: {seat: character} as the old game last saved them. False: damaged. *of: the hash of the save it is of.
bool ReadSeats(const std::string& text, std::map<uint32_t, ids::Uuid>* seats, std::string* of);

// `stock`: the 15,104 bytes. kNumbered: *out has the chunks.
savefile::OldSave Convert(const uint8_t* stock, const savefile::Beside& beside, savefile::Area* out, std::string* why);

// Whether the 15,104 bytes hold anything of a mod by its number (what Convert needs a record for).
bool HoldsMods(const uint8_t* stock);

}  // namespace hod::saverecord
