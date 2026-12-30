// openhod: what the running stage holds and what is still free, for the game API's stage.capacity (T-recomp-fork-enemy-
// list-past-500). Numbers only: the parts that count them (levelrules/admit, ports/entitytable, objheap, guestroom,
// listchain) are the game build's; the API asks through one function pointer, so its tests build without them.
#pragma once

#include <cstdint>

namespace hod::capacity {

struct Stage {
  // the enemies' admission (levelrules/admit.h). by_room: made while there is room (a mod chapter offline), else a limit
  bool by_room = false;
  uint32_t made = 0, refused = 0, needed = 0, needed_made = 0, needed_refused = 0;
  const char* why = "";  // the first refusal's reason; "" without one
  // the rows of the game's object table, each a live object's
  uint32_t rows_live = 0, rows_free = 0;
  // guest memory, bytes: the object heap's blocks; free outside the game's own range; free in that range (all of it, and
  // the pieces big enough for a block); what of it stays the game's; its budget's rest (UINT32_MAX: none)
  uint64_t heap = 0, outside = 0, game = 0, game_pieces = 0;
  uint32_t heap_blocks = 0, heap_objects = 0, floor = 0, budget = 0;
  // the frame last recorded: pictures of the layers, the most bytes their commands take; the further command lists of the
  // two sets and their bytes; pictures left out of the stage's frames
  uint32_t pictures = 0, lists[2] = {};
  uint64_t commands = 0, list_bytes = 0, left_out = 0;
};

// Set once at boot by the game build; null in the tests
inline bool (*g_look)(Stage* out) = nullptr;

}  // namespace hod::capacity
