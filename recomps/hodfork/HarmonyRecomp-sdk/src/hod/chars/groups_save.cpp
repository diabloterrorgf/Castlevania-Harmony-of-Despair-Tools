// OpenHoD: the slot groups in the save (groups.h): the OHGR chunk of the save's extension area (savefile.h), version
// groups::kChunkVersion, required (a build that doesn't know it would drop the stored items and read a group item in the
// stock slot as the slot's own, so it refuses the file instead).
//
// Loaded (every load and the game's reset, before the readers) empties the store; the reader fills it. A malformed
// chunk keeps what was read before the fault and is logged; the save is not refused for it. The writer leaves the
// chunk out while no ring has a front other than the stock slot, a stored item or a dormant item.
#include "../ports/port_common.h"
#include "../ports/savefile.h"
#include "groups.h"

namespace hod::chars::groups {
namespace {

bool Reader(const savefile::Chunk& c, uint8_t*) {
  if (!Decode(c.data.data(), c.data.size(), c.version))
    PORT_LOG("openhod: save: chunk OHGR malformed (%zu bytes): the slot groups after the fault are not read",
             c.data.size());
  PORT_LOG("openhod: save: OHGR read: %zu character(s) with slot groups", Characters().size());
  return true;
}

bool Writer(savefile::Chunk* out, uint8_t*) {
  if (!NeedsChunk()) return false;
  out->data = Encode(&out->version);  // (version 1 while it can: an older build reads the save)
  return true;
}

void Loaded(bool, uint8_t*) { Clear(); }

const bool g_registered = [] {
  savefile::Register(savefile::Tag("OHGR"), kChunkVersion, true, Reader, Writer, Loaded);
  return true;
}();

}  // namespace
}  // namespace hod::chars::groups
