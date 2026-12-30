// openhod: the fork's controller bindings in the save (controls.h): the OHCB chunk of the save's extension area
// (savefile.h), version controls::kChunkVersion, not required (an older build drops nothing: it keeps the chunk as an
// unknown one and writes it back).
//
// Loaded (every load and the game's reset of the model, before the readers) puts every binding back to its default;
// the reader then takes the chunk's. A malformed chunk keeps the defaults for what it could not read and is logged;
// the save is not refused. The writer leaves the chunk out while every binding is at its default and no unknown
// action's entry is kept (a save with nothing else to add stays a stock file; its load gives the defaults again).
#include "../controls.h"
#include "port_common.h"
#include "savefile.h"

namespace hod::controls {
namespace {

bool Reader(const savefile::Chunk& c, uint8_t*) {
  if (!Decode(c.data.data(), c.data.size()))
    PORT_LOG("openhod: save: chunk OHCB malformed (%zu bytes): the controls it could not read stay at their defaults",
             c.data.size());
  PORT_LOG("openhod: save: OHCB read: Next skill set = %u", unsigned(Binding(Action::kNextSkillSet)));
  return true;
}

bool Writer(savefile::Chunk* out, uint8_t*) {
  if (!NeedsChunk()) return false;
  out->data = Encode();
  PORT_LOG("openhod: save: OHCB written: Next skill set = %u", unsigned(Binding(Action::kNextSkillSet)));
  return true;
}

void Loaded(bool, uint8_t*) { Clear(); }

const bool g_registered = [] {
  savefile::Register(savefile::Tag("OHCB"), kChunkVersion, false, Reader, Writer, Loaded);
  return true;
}();

}  // namespace
}  // namespace hod::controls
