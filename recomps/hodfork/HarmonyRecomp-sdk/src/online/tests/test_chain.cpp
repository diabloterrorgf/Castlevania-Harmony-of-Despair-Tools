// A cleared chapter leads the whole room into another: messages and steps (chain.h).
#include <cstdio>

#include "../game/chain.h"

using namespace online::game::chain;
static int g_ok = 0, g_bad = 0;
#define CHECK(x) ((x) ? (void)++g_ok : (void)(++g_bad, std::printf("FAIL line %d: %s\n", __LINE__, #x)))

int main() {
  hod::ids::Uuid u{{1, 2, 3}};
  for (const Msg& m : {Msg{What::kGo, u, ""}, Msg{What::kOff, {}, ""}, Msg{What::kLacks, u, "Ana"}}) {
    auto w = Encode(m);
    Msg b;
    CHECK(Decode(w.data(), w.size(), &b) && b == m);
    for (size_t n = 0; n < w.size(); n++) CHECK(!Decode(w.data(), n, &b));
    w.push_back(0);
    CHECK(!Decode(w.data(), w.size(), &b));
  }
  Msg b;
  auto w = Encode({What::kGo, {}, ""});
  CHECK(!Decode(w.data(), w.size(), &b));                    // go where?
  w = Encode({What::kLacks, u, std::string(63, 'a') + "\xC3\xA9z"});
  CHECK(Decode(w.data(), w.size(), &b) && b.who == std::string(63, 'a'));
  w[0] = 9;
  CHECK(!Decode(w.data(), w.size(), &b));

  // the host: choose, ready, wait for all, start
  Host h;
  View v{.now = 1000, .page = 5, .host = true};
  CHECK(h.Step(v, true) == Do::kNothing && !h.On());         // no chain
  h.Begin(1000);
  CHECK(h.Step(v, true) == Do::kNothing);                    // the page is still opening
  v.idle = true;
  CHECK(h.Step(v, true) == Do::kChoose);
  v.chosen = true;
  CHECK(h.Step(v, true) == Do::kNothing);                    // the session is still ending
  v.lobby = true;
  CHECK(h.Step(v, true) == Do::kReady);
  v.ready = true;
  CHECK(h.Step(v, true) == Do::kNothing);
  v.all_ready = true;
  const auto wait = [&](uint64_t ms, bool by_itself = true) {   // (a step every 100 ms) what came
    Do d = Do::kNothing;
    for (uint64_t t = 0; t < ms && d == Do::kNothing; t += 100) v.now += 100, d = h.Step(v, by_itself);
    return d;
  };
  CHECK(h.Step(v, true) == Do::kNothing && wait(kBeforeStart - 100) == Do::kNothing);   // (time to take it back)
  v.all_ready = false;
  CHECK(wait(200) == Do::kNothing);                          // a guest says it again: a blink, the time goes on, no start in it
  v.all_ready = true;
  CHECK(h.Step(v, false) == Do::kNothing && h.Step(v, true) == Do::kStart);
  v.all_ready = false;
  CHECK(wait(kBlink + 200) == Do::kNothing);                 // a guest takes it back
  v.all_ready = true;
  CHECK(wait(kBeforeStart - 200) == Do::kNothing && wait(400) == Do::kStart);
  CHECK(wait(kBeforeStart * 2, false) == Do::kNothing);
  v.admitting = true;                                        // somebody is let in: another page, not ready, the chapter stepped back
  CHECK(h.Step(v, true) == Do::kNothing);
  v.now += kHostLimit * 2, v.page = 6, v.ready = v.all_ready = v.chosen = false;
  CHECK(h.Step(v, true) == Do::kChoose);
  v.chosen = true;
  CHECK(h.Step(v, true) == Do::kNothing);
  v.admitting = false;
  CHECK(h.Step(v, true) == Do::kReady);
  v.ready = true;
  CHECK(h.Step(v, true) == Do::kNothing && h.On());
  v.ready = false;
  CHECK(h.Step(v, true) == Do::kDrop && !h.On());            // the host takes it back
  h.Begin(v.now);
  v.ready = true;
  CHECK(h.Step(v, true) == Do::kNothing);
  for (uint64_t t = 0; t + 100 < kHostLimit; t += 100) v.now += 100, CHECK(h.Step(v, true) == Do::kNothing);
  v.now += 100;
  CHECK(h.Step(v, true) == Do::kDrop && !h.On());            // one never came back
  h.Begin(v.now);                                            // everybody ready just before the limit: it still starts
  CHECK(h.Step(v, true) == Do::kNothing && wait(kHostLimit - 1'000) == Do::kNothing);
  v.all_ready = true;
  CHECK(wait(kBeforeStart + 200) == Do::kStart);
  v.all_ready = false;
  // the host was away longer than that, and the new page has the old one's address
  h.Begin(v.now);
  CHECK(h.Step(v, true) == Do::kNothing);
  v.now += kHostLimit * 2, v.ready = false;
  CHECK(h.Step(v, true) == Do::kReady && h.On());
  v.ready = true;
  CHECK(h.Step(v, true) == Do::kNothing);
  h.Begin(v.now);
  v.host = false;
  CHECK(h.Step(v, true) == Do::kDrop && !h.On());

  // a guest: ready once the session is open, again while it waits, and the player's word counts
  Guest g;
  View p{.now = 1000, .page = 7, .idle = true};
  CHECK(g.Step(p) == Do::kNothing);
  g.Begin(1000);
  CHECK(g.Step(p) == Do::kNothing);
  p.lobby = true;
  CHECK(g.Step(p) == Do::kReady);
  p.ready = true;
  CHECK(g.Step(p) == Do::kNothing);
  for (int i = 1; i < 30; i++) p.now += kAgain / 30, CHECK(g.Step(p) == Do::kNothing);
  p.now += kAgain / 30;
  CHECK(g.Step(p) == Do::kAgain && g.Step(p) == Do::kNothing);
  p.page = 8, p.ready = false;                               // (character select and back)
  CHECK(g.Step(p) == Do::kReady);
  p.ready = true;
  CHECK(g.Step(p) == Do::kNothing);
  p.now += 200, p.ready = false;                             // (A again, still from the results)
  CHECK(g.Step(p) == Do::kReady && g.On());
  p.ready = true;
  for (int i = 0; i < 4; i++) CHECK(g.Step(p) == Do::kNothing), p.now += kHabit / 4;
  p.ready = false;
  CHECK(g.Step(p) == Do::kNothing && !g.On());               // the player means it
  g.Begin(p.now);                                            // A twice within a moment: only the first was habit
  CHECK(g.Step(p) == Do::kReady);
  p.ready = true;
  CHECK(g.Step(p) == Do::kNothing);
  p.now += 200, p.ready = false;
  CHECK(g.Step(p) == Do::kReady);
  p.ready = true;
  CHECK(g.Step(p) == Do::kNothing);
  p.now += 200, p.ready = false;
  CHECK(g.Step(p) == Do::kNothing && !g.On());
  g.Begin(p.now);                                            // B at once: never habit
  CHECK(g.Step(p) == Do::kReady);
  p.ready = true;
  CHECK(g.Step(p) == Do::kNothing);
  p.now += 100, p.back = true;
  CHECK(g.Step(p) == Do::kNothing && !g.On());
  p.back = p.ready = false;
  CHECK(g.Step(p) == Do::kNothing);
  g.Begin(p.now);                                            // (B while not ready is the page's own: it asks about leaving)
  p.back = true;
  CHECK(g.Step(p) == Do::kReady && g.On());
  p.back = false;
  g.Begin(p.now);
  p.now += kGuestLimit;
  CHECK(g.Step(p) == Do::kNothing && !g.On());
  std::printf("test_chain: %d ok, %d failed\n", g_ok, g_bad);
  return g_bad != 0;
}
