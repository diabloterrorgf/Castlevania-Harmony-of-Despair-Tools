// ledge_test.py: what hodai_game.h's ledge_ahead says, the one rule of every engine (hodai_engine.cpp, hodai_exe.h, hodai_dlc.h and
// OpenHoD's script enemies). stdin: rooms and questions as numbers; stdout: a 0 or 1 for each question.
#include <cstdio>
#include <vector>

#include "hodai_game.h"

struct Room final : hodgame::Query {
  int w = 0, h = 0;   // px
  std::vector<int> floors, codes;
  bool wall(int, int32_t, int32_t, int32_t* push) override { return *push = 0, true; }
  bool floor(int32_t x, int32_t y, int32_t* push) override {
    if (x < 0 || y < 0 || x >= w || y >= h) return false;
    return *push = floors[size_t(y) * w + x], true;
  }
  int cell(int32_t x, int32_t y) override { return x < 0 || y < 0 || x >= w || y >= h ? 3 : codes[size_t(y / 16) * (w / 16) + x / 16]; }
};

int main() {
  int rooms = 0;
  if (std::scanf("%d", &rooms) != 1) return 1;
  while (rooms--) {
    Room r;
    int asked = 0;
    if (std::scanf("%d %d %d", &r.w, &r.h, &asked) != 3) return 1;
    r.floors.resize(size_t(r.w) * r.h), r.codes.resize(size_t(r.w / 16) * (r.h / 16));
    for (int& v : r.floors)
      if (std::scanf("%d", &v) != 1) return 1;
    for (int& v : r.codes)
      if (std::scanf("%d", &v) != 1) return 1;
    while (asked--) {
      double x, y;
      int d, l, t, rr, b, stand, rising;
      if (std::scanf("%lf %lf %d %d %d %d %d %d %d", &x, &y, &d, &l, &t, &rr, &b, &stand, &rising) != 9) return 1;
      const hodgame::Points p = hodgame::box_points(l, t, rr, b);
      double line = 0;
      const bool has = hodgame::feet_line(p, &line);
      std::putchar(hodgame::ledge_ahead(r, x, y, d, p, has, line, stand != 0, rising != 0) ? '1' : '0');
    }
  }
  return 0;
}
