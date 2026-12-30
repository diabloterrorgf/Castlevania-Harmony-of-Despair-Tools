// OpenHoD: the kinds of script enemies (brain.h), read from each package's openhod_enemies.json, beside its
// openhod_ids.json:
//
//   {"v": 1, "enemies": [
//     {"uuid": "...", "id": "snort", "name": "Snort",
//      "sprite": "data/enemy/<folder>/p_<stem>.opd",
//      "anims": [{"name": "stand", "loop": true}, ...],     in the sprite file's order, the first at the start
//      "record": "DLL_Snort",                              its enemy record's name in the package (left out: the record with its UUID)
//      "box": [l, t, r, b], "gravity": true,                 left out: no box, no gravity
//      "touch": true, "faces": "left" | "right",
//      "object": true | {...},                              a thing, no enemy: its end counts nowhere as a kill (not with "boss"). {...}: its
//                                                            numbers, for HoD Tools' script (hodlib/things.py); nothing here reads them
//      "death_anim": "break",                               one of its animations, shown once when it dies (left out: it is gone at once). Not the first,
//                                                            not for a boss. It never loops then, alive neither. It stays where it died, in the air too
//      "script": {...}}]}                                    the script side's (left out: it only stands)
//
// "id" is what its script calls it, hod.enemy("snort"): two enemies of one level, by two authors, may have the same.
//
// Its stats, drops, texts and portrait are its EnemyParam record's, as every enemy's. Record and kind meet by UUID: the
// identity registry (ids/registry.h) knows each record's. A bad entry is refused with a line that says why; the others stay.
//
// No game headers: unit-tested natively (tests/test_scriptenemy.cpp).
#pragma once

#include <cstdint>
#include <functional>
#include <memory>
#include <string>
#include <vector>

#include "../ids/registry.h"
#include "brain.h"

namespace hod::scriptenemy {

inline constexpr const char* kFile = "openhod_enemies.json";
inline constexpr int kFormat = 1;

// One file's kinds. What was refused, in *log.
std::vector<std::shared_ptr<const Kind>> ReadKinds(uint32_t package, const std::string& folder, const std::string& text,
                                                   std::vector<std::string>* log);
// The packages' kinds of this run, all together. One enemy may be in several packages (two levels that use it): each keeps
// its own; twice in one package, the first is kept.
void SetKinds(std::vector<std::shared_ptr<const Kind>> kinds, std::vector<std::string>* log);
// The game's records (made anew whenever the record map or the identity table is): which one is which kind, told inside each
// package alone: by the kind's "record", else by the UUID the package's own ids give the record. In *log: kinds without a
// record, and two packages whose enemies differ but have one record name: the game's own map of names keeps the first, so a
// level of the other shows that one.
void SetRecords(const std::vector<ids::LoadedRecord>& records, const std::vector<ids::PackageDecl>& packages, std::vector<std::string>* log);
// The kind of a record's name (null: no script enemy). When several packages have a record of the name, is_it is asked which
// of them is meant (none: no script enemy, the game loads the module it finds). Any thread.
std::shared_ptr<const Kind> KindOf(const std::string& record_name, const std::function<bool(uint32_t package)>& is_it = {});
// The record name in the module path the game makes for a DLC-style enemy ("DLC20:\dll\enemy\DLL_Snort.dll": "DLL_Snort").
std::string RecordOfPath(const std::string& path);

}  // namespace hod::scriptenemy
