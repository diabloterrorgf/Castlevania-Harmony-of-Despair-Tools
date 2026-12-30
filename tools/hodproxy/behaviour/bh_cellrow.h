// bh_cellrow.h: the stage's cells read a piece of a row at a time (T-recomp-fork-cell-reads-by-row, 2026-12-29), for the
// calls that look at many (hod.cells, cell_runs, rooms, room_at, ray_cell). Off Windows each guarded read asks the system
// first whether the memory is there (sehmem.h), and one cell by itself takes some 14 such questions (the stage's header
// again each time): a phone's view cost 25 to 60 ms, more than the 20 ms a handler has. Same answers as bh_game.h
// GameBridge::cell for SOLID_READ and SOLID_ROOM. Plain C++: the tests drive it with their own functions.
#pragma once
#include <cstdint>

namespace bh {

using CellFn = int (*)(uint8_t* base, int op, int32_t cx, int32_t cy, uint32_t* stamp);
using CellRowFn = int (*)(uint8_t* base, int op, int32_t cx, int32_t cy, int32_t n, uint8_t* out);

struct CellReader {
  static constexpr int32_t kMost = 256;
  CellFn cell;
  CellRowFn row;        // (null: a host without it, each cell by itself)
  uint8_t* base;
  int op;
  int32_t step;         // cells a piece, a power of two up to kMost: wide for an area, short for a walk
  int32_t x0 = 0, y0 = 0;
  bool have = false;
  uint8_t got[kMost];
  CellReader(CellFn c, CellRowFn r, uint8_t* b, int o, int32_t s) : cell(c), row(r), base(b), op(o), step(s) {}
  int operator()(int32_t cx, int32_t cy) {   // -1: no stage map
    if (!row) {
      uint32_t stamp = 0;
      return cell(base, op, cx, cy, &stamp);
    }
    const int32_t at = cx & ~(step - 1);
    if (!have || cy != y0 || at != x0) {
      have = row(base, op, at, cy, step, got) >= 0;
      if (!have) return -1;
      x0 = at, y0 = cy;
    }
    return got[cx - at];
  }
};

}  // namespace bh
