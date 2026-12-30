// OpenHoD: Character Select's voice for mod characters (src/hod/chars/selvoice.h): the bank loaded for the character
// under a resting cursor, a confirm played once its bank is ready, a loader without memory, the unloads and what a full or slow loader
// does. The fake loader behaves as the game's: a request takes effect at Work(), in order.
#include <cstdio>
#include <deque>
#include <set>
#include <string>
#include <vector>

#include "../chars/selvoice.h"

using namespace hod::chars::selvoice;

static int g_fail = 0;
#define CHECK(c, ...)                             \
  do {                                            \
    if (!(c)) {                                   \
      ++g_fail;                                   \
      std::printf("FAIL line %d: ", __LINE__);    \
      std::printf(__VA_ARGS__);                   \
      std::printf("\n");                          \
    }                                             \
  } while (0)

struct Fake : Game {
  std::deque<std::string> ring;  // queued paths; "-" an unload
  std::set<std::string> lists, broken;
  std::vector<std::string> played, queued, logs;
  size_t fits = 1000;  // the banks of ours that there is memory for
  int kicks = 0, unloads = 0, room = 1000;
  bool playing = false, unload_room = true, cut = false;
  std::string Path(const Bank& b) override {
    return b.package == 99 ? "" : "DLC" + std::to_string(b.package) + ":\\data\\sound\\" + b.name;
  }
  bool Queue(uint32_t kind, const std::string& path) override {
    size_t files = lists.size();
    for (const std::string& r : ring) files = r == "-" ? 0 : files + 1;
    if (room <= 0 || files >= 2 * fits) return false;
    --room;
    CHECK(path.substr(path.size() - 4) == (kind == 1 ? ".xsb" : ".xwb"), "kind %u: %s", kind, path.c_str());
    ring.push_back(path);
    queued.push_back(path);
    return true;
  }
  void Kick() override { ++kicks; }
  bool Unload() override {
    if (!unload_room) return false;
    ++unloads;
    cut = cut || playing;  // (the loader would stop every sound)
    ring.push_back("-");
    return true;
  }
  bool Loaded(const std::string& p) override { return lists.count(p + ".xsb") && lists.count(p + ".xwb"); }
  bool Idle() override { return ring.empty(); }
  bool VoicePlaying() override { return playing; }
  void Play(const std::string& cue) override { played.push_back(cue); }
  void Log(const std::string& l) override { logs.push_back(l); }
  bool Logged(const std::string& part) const {
    for (const std::string& l : logs)
      if (l.find(part) != std::string::npos) return true;
    return false;
  }
  void Work() {
    for (; !ring.empty(); ring.pop_front()) {
      if (ring.front() == "-") lists.clear();
      else if (!broken.count(ring.front())) lists.insert(ring.front());
    }
  }
};

static Bank B(int i) { return {30, "VX_K" + std::to_string(i)}; }

static void TestCursor() {
  Fake g;
  Player p;
  uint64_t t = 1000;
  const Bank a = B(1), b = B(2);
  for (int i = 0; i < 5; ++i) p.Tick(g, true, &a, t += 16);
  CHECK(g.queued.empty(), "a passing cursor loads nothing");
  for (int i = 0; i < 5; ++i) p.Tick(g, true, &b, t += 16);
  CHECK(g.queued.empty(), "another character starts the rest again");
  for (int i = 0; i < 10; ++i) p.Tick(g, true, &b, t += 16);
  CHECK(g.queued.size() == 2 && g.queued[0] == "DLC30:\\data\\sound\\VX_K2.xsb" && g.kicks == 1, "the resting one, once");
  g.Work();
  p.Tick(g, true, &b, t += 16);
  p.Confirm(b, "VX_K2_SELECT", t);
  p.Tick(g, true, &b, t += 16);
  CHECK(g.played.size() == 1 && g.played[0] == "VX_K2_SELECT", "a loaded bank plays at the next frame");
  CHECK(g.logs == std::vector<std::string>({"select voice: VX_K2 loaded (1 kept)"}),
        "the load is said once; whether the cue played is Play's to say");
  for (int i = 0; i < 10; ++i) p.Tick(g, true, &b, t += 16);
  CHECK(g.played.size() == 1 && g.queued.size() == 2, "once");
  p.Tick(g, true, nullptr, t += 1000);
  CHECK(g.queued.size() == 2, "a character with no voice loads nothing");
}

static void TestConfirmWaits() {
  Fake g;
  Player p;
  uint64_t t = 1000;
  const Bank a = B(1);
  p.Confirm(a, "CUE", t);
  p.Tick(g, true, &a, t += 16);
  CHECK(g.queued.size() == 2 && g.played.empty(), "a confirm loads at once and waits");
  p.Tick(g, false, nullptr, t += 16);
  CHECK(g.played.empty(), "still on its way");
  g.Work();
  p.Tick(g, false, nullptr, t += 16);
  CHECK(g.played.size() == 1, "played after the select closed");
  // a confirm whose bank never comes
  p.Confirm(B(2), "LATE", t);
  g.broken = {"DLC30:\\data\\sound\\VX_K2.xsb"};
  for (int i = 0; i < 300; ++i) p.Tick(g, true, nullptr, t += 16), g.Work();
  CHECK(g.played.size() == 1 && g.Logged("LATE not played"), "dropped, and said so");
  p.Confirm(a, "CUE", t);
  p.Tick(g, true, nullptr, t += 16);
  CHECK(g.played.size() == 2, "the next confirm plays");
  // a package that isn't mounted
  p.Confirm({99, "X"}, "X", t);
  p.Tick(g, true, nullptr, t += 16);
  p.Tick(g, true, nullptr, t += 16);
  CHECK(g.played.size() == 2 && g.queued.size() == 4, "nothing to load");
  // two confirms: the newer one
  p.Confirm(B(3), "OLD", t);
  p.Confirm(a, "NEW", t);
  p.Tick(g, true, nullptr, t += 16);
  CHECK(g.played.back() == "NEW", "the newer confirm");
}

static void TestFullAndClose(size_t fits) {
  Fake g;
  g.fits = fits;
  Player p;
  uint64_t t = 1000;
  for (int i = 0; i < int(fits); ++i) {
    const Bank b = B(i);
    for (int k = 0; k < 12; ++k) p.Tick(g, true, &b, t += 16), g.Work();
  }
  CHECK(p.Count() == fits && g.unloads == 0 && g.lists.size() == 2 * fits, "kept while there is memory");
  const Bank last = B(int(fits) - 1), more = B(5000);
  p.Confirm(last, "LAST", t);
  p.Tick(g, true, &last, t += 16);
  g.playing = true;  // (its voice)
  for (int k = 0; k < 100; ++k) p.Tick(g, true, &more, t += 16), g.Work();
  CHECK(g.unloads == 0 && g.lists.size() == 2 * fits, "no unload while a voice plays");
  g.playing = false;
  for (int k = 0; k < 3; ++k) p.Tick(g, true, &more, t += 16);
  CHECK(g.unloads == 1 && g.ring.size() == 3, "then all go and the new one is loaded behind them: %zu", g.ring.size());
  g.Work();
  p.Confirm(more, "MORE", t);
  p.Tick(g, true, &more, t += 16);
  CHECK(g.played.back() == "MORE" && p.Count() == 1 && g.Logged(std::to_string(fits) + " bank(s) unloaded"), "ready after the unload");
  // the select closes
  for (int k = 0; k < 50; ++k) p.Tick(g, false, nullptr, t += 16);
  CHECK(g.unloads == 1, "kept for a moment");
  g.unload_room = false;
  for (int k = 0; k < 20; ++k) p.Tick(g, false, nullptr, t += 16);
  CHECK(g.unloads == 1 && p.Busy(), "no room: tried again");
  g.unload_room = true;
  p.Tick(g, false, nullptr, t += 16);
  CHECK(g.unloads == 2 && !p.Busy(), "closed: all go");
  // reopened before the loader did it: the old entries are still listed
  p.Confirm(more, "AGAIN", t);
  p.Tick(g, true, &more, t += 16);
  p.Tick(g, true, &more, t += 16);
  CHECK(g.played.back() == "MORE", "an entry on its way out is not ready");
  g.Work();
  p.Tick(g, true, &more, t += 16);
  CHECK(g.played.back() == "AGAIN" && !g.cut, "loaded again behind the unload");
}

static void TestRoomAndLoss() {
  Fake g;
  Player p;
  uint64_t t = 1000;
  const Bank a = B(1);
  g.room = 1;  // (the .xsb only)
  p.Confirm(a, "CUE", t);
  for (int k = 0; k < 5; ++k) p.Tick(g, true, &a, t += 16), g.Work();
  CHECK(g.queued.size() == 1 && g.played.empty() && g.kicks == 1, "half queued");
  g.room = 10;
  p.Tick(g, true, &a, t += 16);
  CHECK(g.queued.size() == 2 && g.queued[1].ends_with(".xwb"), "the other half only");
  g.Work();
  p.Tick(g, true, &a, t += 16);
  CHECK(g.played.size() == 1, "then it plays");
  // half queued beside another of ours: both go, then the whole bank is loaded
  {
    Fake h;
    Player q;
    const Bank b = B(2);
    q.Confirm(a, "A", t);
    q.Tick(h, true, &a, t += 16);
    h.Work();
    q.Tick(h, true, &a, t += 16);
    h.room = 1;
    q.Confirm(b, "B", t += 1000);
    for (int k = 0; k < 2; ++k) q.Tick(h, true, &b, t += 16), h.Work();
    CHECK(h.unloads == 1 && h.lists.empty() && h.played.size() == 1, "half queued: ours are unloaded");
    h.room = 10;
    q.Tick(h, true, &b, t += 16);
    h.Work();
    q.Tick(h, true, &b, t += 16);
    CHECK(h.played.size() == 2 && q.Count() == 1, "then it loads whole and plays");
  }
  // the game unloads the group itself
  g.lists.clear();
  p.Confirm(a, "CUE2", t);
  p.Tick(g, true, &a, t += 16);
  CHECK(g.played.size() == 1 && g.queued.size() == 4, "lost: loaded again");
  g.Work();
  p.Tick(g, true, &a, t += 16);
  CHECK(g.played.size() == 2, "and played");
  // no memory and none of ours loaded: nothing to unload, the confirm waits
  Fake full;
  Player q;
  full.fits = 0;
  q.Confirm(a, "FULL", t);
  for (int k = 0; k < 5; ++k) q.Tick(full, true, &a, t += 16);
  CHECK(full.unloads == 0 && full.queued.empty(), "full, none of ours");
  full.fits = 1;
  q.Tick(full, true, &a, t += 16);
  full.Work();
  q.Tick(full, true, &a, t += 16);
  CHECK(full.played.size() == 1, "room again: loaded and played");
  // a stage
  p.Confirm(a, "CUE3", t);
  p.Forget();
  CHECK(!p.Busy(), "a stage: nothing left");
  p.Tick(g, false, nullptr, t += 16);
  CHECK(g.played.size() == 2 && g.unloads == 0, "nothing played");
}

int main() {
  TestCursor();
  TestConfirmWaits();
  TestFullAndClose(1);
  TestFullAndClose(6);
  TestFullAndClose(40);
  TestFullAndClose(200);  // (more than the game's 64 banks)
  TestRoomAndLoss();
  std::printf(g_fail ? "selvoice: %d FAILED\n" : "selvoice: ok\n", g_fail);
  return g_fail ? 1 : 0;
}
