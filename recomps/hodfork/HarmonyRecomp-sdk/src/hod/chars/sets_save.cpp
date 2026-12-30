// OpenHoD: the skill sets in the save (sets.h): the OHSK chunk of the save's extension area (savefile.h), version
// sets::kChunkVersion, required (a build that doesn't know it would read the stock skill words as set 0 and drop the
// stored sets, so it refuses the file instead).
//
// Loaded (every load and the game's reset, before the readers) empties the store; the reader fills it. A malformed
// chunk keeps what was read before the fault and is logged; the save is not refused for it. The writer leaves the
// chunk out while no character has a set other than 0 active, a stored set or a dormant item (a save that never
// switched stays as it was).
#include "../ports/port_common.h"
#include "../ports/savefile.h"
#include "sets.h"

namespace hod::chars::sets {
namespace {

bool Reader(const savefile::Chunk& c, uint8_t*) {
  if (!Decode(c.data.data(), c.data.size(), c.version))
    PORT_LOG("openhod: save: chunk OHSK malformed (%zu bytes): the skill sets after the fault are not read",
             c.data.size());
  PORT_LOG("openhod: save: OHSK read: %zu character(s) with skill sets", Characters().size());
  return true;
}

bool Writer(savefile::Chunk* out, uint8_t*) {
  if (!NeedsChunk()) return false;
  out->data = Encode(&out->version);  // (version 1 while it can: an older build reads the save)
  return true;
}

void Loaded(bool, uint8_t*) { Clear(); }

const bool g_registered = [] {
  savefile::Register(savefile::Tag("OHSK"), kChunkVersion, true, Reader, Writer, Loaded);
  return true;
}();

}  // namespace
}  // namespace hod::chars::sets
