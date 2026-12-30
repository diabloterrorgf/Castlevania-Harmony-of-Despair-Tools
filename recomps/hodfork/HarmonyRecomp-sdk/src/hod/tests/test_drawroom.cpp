// openhod: memory for a mod's draws (behaviour/bh_drawroom.h, T-recomp-fork-draws-memory) on a made-up heap: a mod that
// draws without end never takes the last of it, other mods lose nothing by it, and it draws again when some is back. And
// on a made-up renderer: the pictures a frame has no vertex or command list room for are never drawn at all
// (B-fork-draw-flood-drops-others).
#include "../behaviour/bh_drawroom.h"

#include <cstdio>

using bhfork::DrawRoom;
using bhfork::FrameRoom;

static int g_fail = 0;
#define CHECK(c, what) ((c) ? (void)0 : (void)(++g_fail, std::printf("FAIL: %s (line %d)\n", what, __LINE__)))

constexpr uint64_t kMiB = 1u << 20;

struct World {
  DrawRoom room;
  uint64_t free, before = 0;  // before: the last frame's pictures, given back at the next frame's end
  uint64_t now = 0, least = ~0ull;
  uint32_t frame = 0;
  int looks = 0;

  void Frame() {
    free += before, before = now, now = 0, ++frame;
  }
  // a list of n pictures: how many were drawn
  uint32_t List(uint32_t n) {
    uint32_t at = 0;
    while (at < n && room.Ask(frame, at, [&] { return ++looks, FrameRoom{free}; })) {
      ++at;
      if (free < DrawRoom::kPicture) return CHECK(false, "a draw without memory: the game would crash"), at;
      free -= DrawRoom::kPicture, now += DrawRoom::kPicture;
      least = free < least ? free : least;
    }
    return at;
  }
};

// A frame as the renderer records it: 8 MiB of vertex buffers; two sets of command lists that take turns, each with 7 MiB
// of its own and more from free pages, which the pictures' heap (it holds some pages already) takes from too.
struct Frames {
  uint64_t heap, pages, vertices = 8 * kMiB, lists[2] = {7 * kMiB, 7 * kMiB};
  uint32_t game;  // the game's own pictures
  DrawRoom room{};
  uint32_t frame = 0, mods = 0;
  uint64_t asked = 0, lost = 0;
  static constexpr uint64_t kLeave = 48 * kMiB;

  void Take(uint64_t n) {
    const uint64_t from_heap = n < heap ? n : heap;
    heap -= from_heap, pages -= n - from_heap < pages ? n - from_heap : pages;
  }
  uint32_t List(uint32_t n) {
    uint32_t at = 0;
    while (at < n && room.Ask(frame, at, [&] {
      const uint64_t ready = lists[0] < lists[1] ? lists[0] : lists[1];
      return FrameRoom{heap + pages, DrawRoom::FramePictures(vertices, ready, pages, kLeave), asked};
    }))
      ++at, Take(DrawRoom::kPicture);
    mods += at;
    return at;
  }
  // The frame is recorded: what has no room is lost, whoever drew it. The pictures' memory goes back to the heap
  void Record() {
    const uint64_t all = mods + game, need = all * DrawRoom::kCommands;
    uint64_t& set = lists[frame & 1];
    while (set < need && pages >= 8 * kMiB + 32 * kMiB) pages -= 8 * kMiB, set += 7 * kMiB;
    const uint64_t shown = std::min(set / DrawRoom::kCommands, vertices / DrawRoom::kVertices);
    lost += all > shown ? all - shown : 0;
    asked = std::min(all, set / DrawRoom::kCommands) * DrawRoom::kVertices;
    heap += mods * DrawRoom::kPicture, mods = 0, ++frame;
  }
};

int main() {
  {  // one mod without end, small ones before it, after it and in the pass behind
    World w{{}, 400 * kMiB};
    uint32_t most = 0;
    for (int f = 0; f < 200; ++f) {
      w.Frame();
      CHECK(w.List(10) == 10, "a small mod before it");
      const uint32_t n = w.List(3000000);
      most = n > most ? n : most;
      CHECK(n >= 4096, "it goes on with some in every frame");
      CHECK(w.List(300) == 300 && w.List(10) == 10, "small mods after it");
    }
    CHECK(most > 200000, "no low fixed number");
    CHECK(w.least > DrawRoom::kFloor - 4 * kMiB, "the game keeps some");
  }
  {  // it stops: the next frames are as before
    World w{{}, 400 * kMiB};
    for (int f = 0; f < 20; ++f) w.Frame(), w.List(3000000);
    w.Frame(), w.Frame(), w.Frame();
    CHECK(w.List(100000) == 100000, "a big list again");
  }
  {  // a stage with little left: ordinary mods draw everything, and seldom ask when there is much
    World w{{}, 40 * kMiB};
    for (int f = 0; f < 1000; ++f) w.Frame(), CHECK(w.List(200) == 200, "an ordinary list");
    World big{{}, 600 * kMiB};
    for (int f = 0; f < 1000; ++f) big.Frame(), CHECK(big.List(200) == 200, "an ordinary list");
    CHECK(big.looks <= 1000 * 200 / 4096 + 1, "seldom looked at");
  }
  {  // many small lists with nearly nothing left end too
    World w{{}, 30 * kMiB};
    w.Frame();
    for (int i = 0; i < 100; ++i) w.List(4096);
    CHECK(w.least > DrawRoom::kFloor - 4 * kMiB, "together they stop at the floor");
  }
  {  // a flood with memory for all of it: it ends where the frame is full, and nobody's picture is lost
    for (const uint32_t game : {550u, 30000u}) {
      Frames f{24 * kMiB, 589 * kMiB};
      f.game = game;
      f.Record();   // (a frame without mods)
      for (int i = 0; i < 100; ++i) {
        const bool first = i & 1;
        if (first) CHECK(f.List(512) == 512, "another mod before it");
        const uint32_t n = f.List(450560);
        CHECK(n < 450560 && f.room.full, "the flood is told no, for the frame's room");
        CHECK(n > (game == 550 ? 80000u : 50000u), "it still gets most of the frame");
        if (!first) CHECK(f.List(512) == 512, "another mod after it");
        CHECK(f.List(5000) == 5000, "a third one, with 5,000");
        f.Record();
      }
      CHECK(f.lost == 0, "no picture that was answered yes is lost");
      f.Record(), f.Record();
      CHECK(f.List(5000) == 5000 && f.List(3072) == 3072, "after it: as before");
    }
  }
  {  // the heap holds much, the free pages are few: the command lists end first
    Frames f{600 * kMiB, 60 * kMiB};
    f.game = 550;
    f.Record();
    for (int i = 0; i < 50; ++i) {
      const uint32_t n = f.List(450560);
      CHECK(n > 8000 && n < 60000 && f.room.full, "it ends where the command lists do");
      CHECK(f.List(512) == 512 && f.List(1000) == 1000, "the others draw");
      f.Record();
    }
    CHECK(f.lost == 0, "none lost");
  }
  {  // honest mods: 5,000 a frame with hardly a free page, 60,000 alone, many beside each other
    Frames f{200 * kMiB, 20 * kMiB};
    f.game = 1000;
    f.Record();
    for (int i = 0; i < 20; ++i) CHECK(f.List(5000) == 5000 && f.List(5000) == 5000, "5,000 each"), f.Record();
    Frames big{24 * kMiB, 589 * kMiB};
    big.game = 550;
    big.Record();
    for (int i = 0; i < 20; ++i) CHECK(big.List(60000) == 60000 && big.List(20000) == 20000, "60,000 and 20,000"), big.Record();
    Frames many{24 * kMiB, 589 * kMiB};
    many.game = 550;
    many.Record();
    for (int i = 0; i < 20; ++i) {
      if (i) many.List(450560);
      for (int k = 0; k < 11; ++k) CHECK(many.List(4096) == 4096, "eleven mods behind a flood, from its second frame");
      many.Record();
    }
    CHECK(f.lost + big.lost + many.lost == 0, "none lost");
  }
  {  // mods that begin to draw while the flood goes on: room for all of them from the next frame on (in the game each of
     // them gets back to its full list in some 17 frames: bh_drawlist.h drawlist_low)
    Frames f{24 * kMiB, 589 * kMiB};
    f.game = 550;
    f.Record();
    for (int i = 0; i < 10; ++i) f.List(450560), f.Record();
    for (int i = 0; i < 10; ++i) {
      f.List(450560);
      for (int k = 0; k < 4; ++k) CHECK(f.List(8000) == 8000 || i == 0, "four mods with 8,000, new behind a flood");
      f.Record();
    }
    CHECK(f.lost == 0, "none lost");
  }
  {  // the renderer's numbers not known: as if only memory counted
    CHECK(DrawRoom::FramePictures(0, 7 * kMiB, 589 * kMiB, 48 * kMiB) > 500000, "no vertex pool");
    CHECK(DrawRoom::FramePictures(8 * kMiB, 7 * kMiB, 589 * kMiB, 48 * kMiB) == 104857, "four buffers of 2 MiB");
  }
  std::printf("%s: memory for a mod's draws (%d failures)\n", g_fail ? "FAIL" : "PASS", g_fail);
  return g_fail ? 1 : 0;
}
