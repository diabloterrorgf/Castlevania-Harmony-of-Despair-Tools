// OpenHoD: the chosen looks in the save (looks.h): the OHLK chunk of the save's extension area (savefile.h), not
// required: a build that doesn't know it keeps it as it is and shows the base color.
//
// Loaded (every load and the game's reset, before the readers) empties the store; the reader fills it. A malformed chunk
// is dropped with a log line, never a reason to refuse the save. A look whose mod is gone keeps its entry.
#include "../ports/port_common.h"
#include "../ports/savefile.h"
#include "looks.h"

namespace hod::chars::looks {
namespace {

bool Reader(const savefile::Chunk& c, uint8_t*) {
  if (!Decode(c.data.data(), c.data.size()))
    PORT_LOG("openhod: save: chunk OHLK malformed (%zu bytes): the chosen looks are not read", c.data.size());
  return true;
}

bool Writer(savefile::Chunk* out, uint8_t*) {
  if (!HasChoices()) return false;
  out->data = Encode();
  return true;
}

void Loaded(bool, uint8_t*) { ClearChoices(); }

const bool g_registered = [] {
  savefile::Register(savefile::Tag("OHLK"), kChunkVersion, false, Reader, Writer, Loaded);
  return true;
}();

}  // namespace
}  // namespace hod::chars::looks
