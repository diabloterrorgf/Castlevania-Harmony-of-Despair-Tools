// Lua/WASM parity test module (test_bh_parity.cpp): calls each import that was Lua-only before 2026-12-03 and keeps
// the results in its memory for the test to read back through small getters. Built by build_parity.cmd.
#define HOD(name) __attribute__((import_module("hod"), import_name(#name)))
HOD(key) int hod_key(const char* name, int len);
HOD(collision_boxes) int hod_collision_boxes(double* dst, int max);
HOD(cells) int hod_cells(double x0, double y0, double x1, double y1, unsigned char* dst, int max, int* rect);
HOD(cell_runs) int hod_cell_runs(double x0, double y0, double x1, double y1, const unsigned char* cls, int* dst, int max);
HOD(cell_mask) int hod_cell_mask(double x, double y, int* rows);
HOD(ceiling_push) double hod_ceiling_push(double x, double y);
HOD(ray_cell) int hod_ray_cell(double x0, double y0, double x1, double y1, const unsigned char* cls, int use, double* out);

static double boxes[20 * 8];
static unsigned char cells[64];
static int rect[4];
static unsigned char cls[256];
static int runs[4 * 32];
static int rows[16];
static double ray[5];

__attribute__((export_name("t_key"))) int t_key(int which) {
  if (which == 0) return hod_key("F5", 2);
  if (which == 1) return hod_key("PAD_A", 5);
  return hod_key("NOPE", 4);   // (traps)
}
__attribute__((export_name("t_boxes"))) int t_boxes(int max) { return hod_collision_boxes(boxes, max); }
__attribute__((export_name("t_box"))) double t_box(int i) { return boxes[i]; }
__attribute__((export_name("t_cells"))) int t_cells(double x0, double y0, double x1, double y1, int max) {
  return hod_cells(x0, y0, x1, y1, cells, max, rect);
}
__attribute__((export_name("t_cell"))) int t_cell(int i) { return cells[i]; }
__attribute__((export_name("t_rect"))) int t_rect(int i) { return rect[i]; }
__attribute__((export_name("t_runs"))) int t_runs(double x0, double y0, double x1, double y1, int max) {
  for (int c = 0; c < 256; c++) cls[c] = c == 0 ? 0 : c == 1 ? 1 : 200;   // (1 merges, 2 one run per cell)
  return hod_cell_runs(x0, y0, x1, y1, cls, runs, max);
}
__attribute__((export_name("t_run"))) int t_run(int i) { return runs[i]; }
__attribute__((export_name("t_mask"))) int t_mask(double x, double y) { return hod_cell_mask(x, y, rows); }
__attribute__((export_name("t_row"))) int t_row(int i) { return rows[i]; }
__attribute__((export_name("t_ray"))) int t_ray(double x0, double y0, double x1, double y1, int use) {
  for (int c = 0; c < 256; c++) cls[c] = c == 1;   // (use 1: code 1 stops the ray)
  return hod_ray_cell(x0, y0, x1, y1, cls, use, ray);
}
__attribute__((export_name("t_rayo"))) double t_rayo(int i) { return ray[i]; }
__attribute__((export_name("t_ceil"))) double t_ceil(double x, double y) { return hod_ceiling_push(x, y); }
__attribute__((export_name("t_cells_oob"))) int t_cells_oob(void) {   // (dst past the memory's end: traps)
  return hod_cells(0, 0, 63, 47, (unsigned char*)0x7FFFFFF0, 64, rect);
}
