// OpenHoD: characters of other players that this PC hasn't got (notinstalled.h): the part that knows the game's own by UUID (apart,
// because the identity registry comes with it).
#include "../ids/officialdlc.h"
#include "../ids/registry.h"
#include "notinstalled.h"

namespace hod::chars::notinstalled {

uint32_t PairId(uint32_t number) {
  Uuid u;
  if (!UuidOf(number, &u)) return number;
  for (const auto& d : ids::kCharacterDlc)
    if (ids::OfficialUuid(ids::Kind::Character, d.character) == u) return d.character;
  return number;
}

}  // namespace hod::chars::notinstalled
