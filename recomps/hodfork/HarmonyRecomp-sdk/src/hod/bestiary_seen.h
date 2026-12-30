// OpenHoD: the Monster Compendium's "seen" flag (HoD Map Editor docs/research/OPENHOD_UUID_CONTENT.md §3.2; row
// T-recomp-fork-uuid-bestiary-seen).
//
// An enemy record is seen once an enemy of it is alive in a room a local player is in. The check runs at the end of
// the stage task's update (hook stage_update_end) every kEvery frames, through the game model (src/hod/api/model:
// the entity table, the player list, the map's room cells), and marks the record in the Compendium table
// (bestiary::MarkSeen). The record index comes from the enemy's record name through the game's own record map (the
// same map sub_8224B910 looks names up in), read once per stage and again when a name is missing.
//
// This is wider than "spawned while a local player is in its room": an enemy that walks into the player's room, or a
// player who walks into a room whose enemies spawned earlier, counts too, which is what the player saw.
#pragma once

#include <cstdint>
#include <functional>
#include <string>
#include <vector>

namespace hod::api::model {
class Model;
}

namespace hod::bestiary_seen {

inline constexpr uint32_t kEvery = 8;  // stage frames between checks

// The core (no game calls; the unit test runs it): the record indexes of live enemies standing in a room that a local
// player stands in, each once. `index_of(name, &index)`: the record index of a record name (false: unknown).
std::vector<uint32_t> SeenNow(const api::model::Model& m,
                              const std::function<bool(const std::string& name, uint32_t* index)>& index_of);

// The game side: subscribes the stage hooks (title update 2 only, as the ids registry). Once per start.
void Arm(bool title_update);

}  // namespace hod::bestiary_seen
