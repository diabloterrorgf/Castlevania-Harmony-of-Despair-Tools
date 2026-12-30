// openhod: the Monster Compendium in the save (OPENHOD_UUID_CONTENT.md §4.3; row T-recomp-fork-uuid-bestiary): the
// OHEN chunk of the save's extension area (savefile.h), required, version bestiary::kOhenVersion.
//
// Load: Loaded (every load and the game's reset of the model, before the readers) seeds the table from the stock
// block's kill array (bestiary::LoadBegin); the OHEN reader takes the chunk's entries (LoadChunk); Finished (after
// every reader; also after a stock load and a reset) claims the stock block's non-official slots by their old numbers
// when the save has OHMT (save_meta.h: each enemy number below 256 to LoadLegacy; an OHEN entry of the same UUID wins),
// keeps every slot no OHMT number claimed at its number (with OHMT: the writing run had no UUID for it, so the game
// read it there; without: a stock save, the proxy route's reading), and rebuilds the array (LoadEnd). A reset's array is zero, so Loaded + Finished leave an empty table.
// Write: the writer runs before the ported write puts the stock block in the file (savefile::PrepareWrite), so the
// array it rebuilds from the table (RebuildStock) is what the stock block holds; the chunk carries every entry with any
// state. An empty table writes no chunk (a save with nothing else to add stays a stock file).
#include <map>

#include "../bestiary.h"
#include "../ids/registry.h"
#include "save_meta.h"
#include "savefile.h"

namespace hod::bestiary {
namespace {

uint32_t Array() { return savefile::Model() + kKillsOffset; }

bool Reader(const savefile::Chunk& c, uint8_t*) { return LoadChunk(c.data.data(), c.data.size()); }

bool Writer(savefile::Chunk* out, uint8_t* base) {
  RebuildStock(base, Array());
  out->data = EncodeChunk();
  return !out->data.empty();
}

void Loaded(bool, uint8_t* base) { LoadBegin(base, Array()); }

void Finished(bool, uint8_t* base) {
  const bool numbered = savemeta::Numbered();
  if (numbered)
    for (const savemeta::Number& n : savemeta::Numbers())
      if (n.kind == ids::Kind::Enemy && n.number < kStockSlots) LoadLegacy(n.number, n.uuid);
  if (numbered) {
    // Is the package a slot belongs to the one it was when the save was written? A package has the ten places its number
    // gives, and runs on into the next numbers' when it has more records (nothing else is there then): the nearest number
    // at or below with a package, then or now.
    std::map<uint32_t, ids::Uuid> was;
    for (const savemeta::Number& n : savemeta::Numbers())
      if (n.kind == ids::Kind::Package) was.emplace(n.number, n.uuid);
    const auto same = [&was](uint32_t p) {
      for (; p; --p) {
        if (ids::IsOfficial(ids::Kind::Package, p)) return true;
        ids::Uuid now;
        const bool is = ids::UuidOf(ids::Kind::Package, p, &now);
        const auto it = was.find(p);
        if (is || it != was.end()) return is && it != was.end() && now == it->second;
      }
      return false;
    };
    for (uint32_t slot = 0; slot < kStockSlots; ++slot)
      if (const uint32_t p = ids::EnemyPackage(slot); p && !same(p)) LoadMoved(slot);
  }
  LoadEnd(base, Array(), numbered);
}

const bool g_registered = [] {
  savefile::Register(savefile::Tag("OHEN"), kOhenVersion, true, Reader, Writer, Loaded, Finished);
  return true;
}();

}  // namespace
}  // namespace hod::bestiary
