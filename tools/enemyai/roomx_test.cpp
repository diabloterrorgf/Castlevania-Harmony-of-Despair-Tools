// hodgame::room_x_word / kRoomX (hodai_game.h), the values hodai_engine.cpp's RoomXScope writes into a Ryukotsuki
// clone's stage x words for one think (B-em-ryukotsu-room-x-rain-no-rocks). Built and run by roomx_test.py.
#include <cmath>
#include <cstdint>
#include <cstdio>
#include <initializer_list>
#include "hodai_game.h"

static int fails = 0;
static void expect(const char* what, double got, double want, double tol = 1e-3) {
  if (!(std::fabs(got - want) <= tol)) { std::printf("FAIL %s: %.4f, want %.4f\n", what, got, want); fails++; }
}
static void expect_exact(const char* what, float got, float want) {
  if (got != want) { std::printf("FAIL %s: %.6f, want exactly %.6f\n", what, got, want); fails++; }
}

int main() {
  using namespace hodgame;
  const RoomXKind& k = kRoomX[0];
  // the table: seven words, the bands and the pick scale, the two vanish spots shift
  expect("n", k.n, 7);
  const bool scales[7] = {true, true, true, false, false, true, true};
  for (int i = 0; i < 7; i++) expect("scale bit", (k.scale >> i) & 1, scales[i]);
  // the stock room: every word its stock value
  for (int i = 0; i < k.n; i++) expect_exact("stock room", room_x_kind_word(k, i, 3664.0f, 4288.0f), k.stock[i]);
  // a room of the stock width elsewhere (and a few more): exactly the old shift, stock + (centre - 3976)
  const float ls[4] = {960.0f, 0.0f, 5008.0f, 16.0f};
  for (float l : ls) {
    const float r = l + 624.0f, dx = (l + r) * 0.5f - (k.room_l + k.room_r) * 0.5f;
    for (int i = 0; i < k.n; i++) expect_exact("stock width = shift", room_x_kind_word(k, i, l, r), k.stock[i] + dx);
  }
  // the run 154935 room, x 960-2816 (1856 px): the bands cover the same share of the room as in stock
  const float l = 960.0f, r = 2816.0f, s = (r - l) / (k.room_r - k.room_l);
  for (int i = 0; i < k.n; i++) {
    const float got = room_x_kind_word(k, i, l, r);
    if ((k.scale >> i) & 1)
      expect("wide room: same share", (got - l) / (r - l), (k.stock[i] - k.room_l) / (k.room_r - k.room_l), 1e-5);
    else
      expect("wide room: spot shifted", got, k.stock[i] + (l + r) * 0.5f - 3976.0f);
  }
  expect("rain left", room_x_kind_word(k, 5, l, r), l + 46.0 * s);    // ~1096.8 (shifted only: 1622)
  expect("rain right", room_x_kind_word(k, 6, l, r), l + 516.0 * s);  // ~2494.8 (shifted only: 2092)
  expect("steps left", room_x_kind_word(k, 1, l, r), l + 216.0 * s);  // ~1602.5
  expect("steps right", room_x_kind_word(k, 2, l, r), l + 506.0 * s); // ~2465.0
  expect("pick", room_x_kind_word(k, 0, l, r), l + 391.0 * s);        // ~2123.0
  // the players at the run's five rains (x 1112, 1078, 1078, 1148, 1177): inside the mapped rain band now
  const float px[5] = {1112, 1078, 1078, 1148, 1177};
  for (float p : px) {
    bool any = false;   // (8BF15210: a rock at p + k x 60, k = -4..4, only inside the band)
    for (int kk = -4; kk <= 4; kk++) {
      const float x = p + kk * 60.0f;
      any = any || (x >= room_x_kind_word(k, 5, l, r) && x <= room_x_kind_word(k, 6, l, r));
    }
    expect("a rock falls near the player", any, 1);
  }
  // order kept: rain left < steps left < pick < steps right < rain right, all inside the room
  const float w[5] = {room_x_kind_word(k, 5, l, r), room_x_kind_word(k, 1, l, r), room_x_kind_word(k, 0, l, r),
                      room_x_kind_word(k, 2, l, r), room_x_kind_word(k, 6, l, r)};
  for (int i = 0; i < 5; i++) expect("inside the room", w[i] > l && w[i] < r, 1);
  for (int i = 0; i < 4; i++) expect("order", w[i] < w[i + 1], 1);
  // a narrower room (320 px, x 100-420): the bands shrink with it and stay inside
  for (int i = 0; i < k.n; i++)
    if ((k.scale >> i) & 1) {
      const float v = room_x_kind_word(k, i, 100.0f, 420.0f);
      expect("narrow room inside", v > 100.0f && v < 420.0f, 1);
    }
  if (!fails) std::printf("roomx_test: all passed\n");
  return fails ? 1 : 0;
}
