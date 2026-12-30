// OpenHoD: the saved custom palettes: the OHPL chunk of the save's extension area (palette.h, savefile.h), not required: a
// build that doesn't know it keeps it. Its version stays 1 for ever (a build that knows a lower one refuses the whole save).
//
// Loaded (every load and the game's reset, before the readers) empties the store; the reader fills it. What can't be read is
// kept as it is and written back, never a reason to refuse the save.
#include "../ports/port_common.h"
#include "../ports/savefile.h"
#include "palette_game.h"

namespace hod::chars::palette {
namespace {

bool Reader(const savefile::Chunk& c, uint8_t*) {
  size_t kept = 0;
  Change([&](Set& s) { kept = s.store.Decode(c.data.data(), c.data.size()); });
  if (kept) PORT_LOG("openhod: save: chunk OHPL: %zu piece(s) can't be read; they are kept as they are", kept);
  return true;
}

bool Writer(savefile::Chunk* out, uint8_t*) {
  bool any = false;
  Read([&](const Set& s) {
    any = !s.store.Empty();
    if (any) out->data = s.store.Encode();
  });
  return any;
}

void Loaded(bool, uint8_t*) {
  Change([](Set& s) { s.store.Clear(); });
}

const bool g_registered = [] {
  savefile::Register(savefile::Tag("OHPL"), kChunkVersion, false, Reader, Writer, Loaded);
  return true;
}();

}  // namespace
}  // namespace hod::chars::palette
