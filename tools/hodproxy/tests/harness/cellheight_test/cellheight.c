// cell_height game check (WASM_LOADTIME_COMPILE.md §17.1): two cell_height pure functions for the dev-only test mod
// make_cellheight_test.py builds. (i32 x 0-15) -> i32 top 0-16: the column's body is rows top..15.
//   step(x):   columns 0-7 top 3 (seen full), 8-15 top 10 (seen bottom half): a body the v2 rules take
//   toolow(x): top 14 everywhere (2 body rows: seen empty with a body): the proxy refuses it, the cell reads stock
// Pure profile: no imports, no memory growth, MVP.

__attribute__((export_name("step"))) int step(int x) { return x < 8 ? 3 : 10; }

__attribute__((export_name("toolow"))) int toolow(int x) { return x >= 0 ? 14 : 15; }
