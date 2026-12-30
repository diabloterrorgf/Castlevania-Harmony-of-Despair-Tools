// OpenHoD: the character rows in the save (OHCR) and the selected character by UUID (rows.h, rows_save.h;
// OPENHOD_UUID_CONTENT.md §4.5).
#include "rows_save.h"

#include <atomic>
#include <mutex>
#include <optional>
#include <string>

#include "../ports/port_common.h"
#include "../ports/save_meta.h"
#include "../ports/savefile.h"
#include "chars.h"
#include "rowblocks.h"
#include "rows.h"

namespace hod::chars::rows {

namespace {

std::mutex g_mu;
// The selection a load left waiting for the table's build: a character's UUID, or a Mod Loader seat's id.
struct Waiting {
  Uuid uuid;
  uint32_t seat = 0;
  bool operator==(const Waiting& o) const { return uuid == o.uuid && seat == o.seat; }
};
std::optional<Waiting> g_waiting;

bool IsSeat(uint32_t id) { return id >= kSeatFirst && id <= kSeatLast; }

bool DefIdOfFn(const Uuid& u, uint32_t* def) { return chars::Global().DefIdOf(u, def); }

// ---- OHCR's steps ----

bool Reader(const savefile::Chunk& c, uint8_t*) {
  std::map<Uuid, Entry> entries;
  std::string why;
  if (!Decode(c.data.data(), c.data.size(), &entries, &why)) {
    PORT_LOG("openhod: chars: OHCR refused: %s", why.c_str());
    return false;
  }
  PORT_LOG("openhod: chars: OHCR: %zu character(s)' rows", entries.size());
  Global().Put(std::move(entries));
  return true;
}

bool Writer(savefile::Chunk* out, uint8_t* base) {
  out->data = Global().WriteChunk(base, savefile::Model());
  return !out->data.empty();
}

// Every load and the game's reset: the store from the file's chunk only (Reader); a file without OHCR may lend its
// stock rows 12-15 to their seats (rows.h).
void Loaded(bool area, uint8_t*) {
  Global().Reset(!(area && savefile::Has(savefile::Tag("OHCR"))));
  std::lock_guard lock(g_mu);
  g_waiting.reset();
}

void Finished(bool, uint8_t* base) {
  const uint32_t model = savefile::Model();
  SyncNow(base, model);
  const uint32_t id = chars::GetWideByte(base, model + kSelected);
  if (!IsSeat(id)) return;
  {
    std::lock_guard lock(g_mu);
    if (g_waiting) return;  // (OHMT names the character: that byte is another run's number)
    g_waiting = Waiting{Uuid{}, id};
  }
  ResolveSelected(base, model, 0);  // (the table built: now; the game copies the model's byte after the load)
}

// ---- the selected character (OHMT's UUID) ----

bool CharacterUuidOf(uint32_t id, Uuid* out) {
  {
    std::lock_guard lock(g_mu);
    if (g_waiting) {  // (the model's byte is not the selection yet)
      if (g_waiting->seat) return false;
      *out = g_waiting->uuid;
      return true;
    }
  }
  if (chars::Global().UuidOfRun(id, out)) return true;
  if (IsSeat(id)) return false;  // a record no package declares: the file's byte names it
  // a run id with no character behind it (stale byte): save Soma, as a load with nothing installed would pick
  *out = ids::OfficialUuid(ids::Kind::Character, 1);
  return true;
}

bool CharacterIdOf(const Uuid& u, uint32_t* id) {
  if (chars::Global().Lookup(u, id)) return true;
  if (!chars::Global().Built()) {  // (ResolveSelected, after the build)
    std::lock_guard lock(g_mu);
    g_waiting = Waiting{u, 0};
    return false;
  }
  PORT_LOG("openhod: chars: the save's selected character %s is not installed: Soma is selected", ids::Format(u).c_str());
  *id = 1;
  return true;
}

}  // namespace

void SyncNow(uint8_t* base, uint32_t model) {
  Global().Sync(base, model, chars::Global().All(), &DefIdOfFn);
}

bool ResolveSelected(uint8_t* base, uint32_t model, uint32_t game_data) {
  Waiting w;
  {
    std::lock_guard lock(g_mu);
    if (!g_waiting) return false;
    w = *g_waiting;
  }
  if (!chars::Global().Built()) return false;
  uint32_t run = 0;
  if (!w.seat) {
    chars::Global().Lookup(w.uuid, &run);
  } else if (chars::PositionOf(base, w.seat) >= 0) {
    run = w.seat;  // (a record no package declares)
  } else {
    for (const auto& [r, u] : chars::Global().All())
      if (!run && chars::Global().SeatOfRun(r) == w.seat) run = r;
  }
  if (!run) {
    PORT_LOG("openhod: chars: the save's selected character %s is not installed: Soma is selected",
             w.seat ? port::Fmt("(seat %u)", w.seat).c_str() : ids::Format(w.uuid).c_str());
    run = 1;
  }
  {
    std::lock_guard lock(g_mu);
    if (!g_waiting || !(*g_waiting == w)) return false;  // (a load since)
    g_waiting.reset();
  }
  const uint32_t old = chars::GetWideByte(base, model + kSelected);
  chars::PutWideByte(base, model + kSelected, run, chars::Narrow::kId);
  // the game copied the stale byte into the current character already (sub_822244B0): that copy follows
  if (game_data && chars::CurrentId(base, game_data) == old) {
    chars::SetCurrentId(base, game_data, run);  // (wide: current.h)
    const uint32_t colour = chars::RowEA(base, model + kSelected + run, chars::kRowColour);
    port::S8(base, game_data + chars::kCurId + 1, port::L8(base, colour));  // (GameData+4034: colour)
  }
  return true;
}

bool SelectedPending() {
  std::lock_guard lock(g_mu);
  return g_waiting.has_value();
}

void NewLaunch() {
  Global().Reset(false);
  std::lock_guard lock(g_mu);
  g_waiting.reset();
}

void ArmSave() {
  savemeta::SetCharacterResolvers(&CharacterUuidOf, &CharacterIdOf);
  savefile::SetWaitingSeat([]() -> uint32_t {
    std::lock_guard lock(g_mu);
    return g_waiting ? g_waiting->seat : 0;
  });
}

namespace {
// Not required: a build that doesn't know OHCR keeps it as it is (savefile.h) and reads the stock rows alone.
const bool g_registered = [] {
  savefile::Register(savefile::Tag("OHCR"), kChunkVersion, false, Reader, Writer, Loaded, Finished);
  return true;
}();
}  // namespace

}  // namespace hod::chars::rows
