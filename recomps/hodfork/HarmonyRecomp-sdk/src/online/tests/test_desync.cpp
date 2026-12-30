// OpenHoD online: R1 step 1 desync fingerprint, the pure part (game/desync.h): wire round trip and the checker's
// rules. Run by src/online/tests/run_tests.cmd.
#include <chrono>
#include <cstdio>
#include <limits>
#include <string>
#include <vector>

#include "../game/desync.h"

using namespace online::game::desync;

static int g_failures = 0;
#define CHECK(cond)                                               \
  do {                                                            \
    if (!(cond)) {                                                \
      std::printf("FAIL %s:%d: %s\n", __FILE__, __LINE__, #cond); \
      ++g_failures;                                               \
    }                                                             \
  } while (0)

static Fingerprint Fp(uint32_t frame) {
  Fingerprint fp;
  fp.frame = frame;
  fp.seed = 0x1234ABCD;
  fp.chapter = 3;
  fp.difficulty = 1;
  for (uint16_t id = 1; id <= 3; ++id) {
    Enemy e;
    e.net_id = id;
    e.cls = 0x821E1500 + id * 0x100;
    e.alive = true;
    e.active = true;
    e.hp = 100.f;
    fp.enemies.push_back(e);
  }
  fp.players.push_back(Player{0, true, true, 300.f});
  fp.players.push_back(Player{1, true, false, 250.f});
  return fp;
}

static Fingerprint Mirror(Fingerprint fp) {  // the other PC's view: the local flags swap
  for (auto& p : fp.players) p.local = !p.local;
  return fp;
}

static bool Has(const std::vector<Alert>& a, const std::string& key) {
  for (const auto& x : a)
    if (x.key == key) return true;
  return false;
}

// Runs both PCs for `seconds`, one FP each per 60 frames; `edit` changes the remote FP before it is sent.
template <typename Edit>
// `records`: the peer's player records keep arriving (stamped at each FP's frame); else they stopped.
static std::vector<Alert> Run(Checker& c, uint32_t start, int seconds, Edit edit, bool records = true) {
  std::vector<Alert> all;
  for (int i = 0; i < seconds; ++i) {
    const uint32_t f = start + 60 * i;
    Fingerprint mine = Fp(f), theirs = Mirror(Fp(f));
    edit(f, mine, theirs);
    c.Local(mine);
    c.Remote(7, theirs);
    if (records) c.PlayerRecord(7, f);
    for (auto& a : c.Check(f)) all.push_back(a);
  }
  return all;
}

// ---- any number of enemies: what a Sender sends, through the wire, into a Checker
static Fingerprint Big(uint32_t frame, uint32_t n) {
  Fingerprint fp = Fp(frame);
  fp.enemies.clear();
  for (uint32_t id = 0; id < n; ++id) {
    Enemy e;
    e.net_id = static_cast<uint16_t>(id);
    e.cls = 0x821E1500 + id % 93;
    e.alive = true;
    e.active = id % 40 == 0;
    e.hp = 100.f;
    fp.enemies.push_back(e);
  }
  return fp;
}

struct Wire {
  Sender sender;
  uint16_t seq = 0;
  size_t messages = 0, bytes = 0, largest = 0;
  bool bad = false;
  // Sends `fp` to `c` as peer 7; `lose`: this second's messages do not arrive.
  void Send(Checker& c, const Fingerprint& fp, bool lose = false) {
    for (const auto& m : sender.Messages(fp, &seq)) {
      ++messages;
      bytes += m.size();
      largest = std::max(largest, m.size());
      Fingerprint got;
      if (!Decode(m.data(), m.size(), &got, nullptr)) {
        bad = true;
        continue;
      }
      if (!lose) c.Remote(7, got);
    }
  }
};

// `seconds` FPs of both PCs from frame `start`; `edit` changes both lists before they are noted and sent.
template <typename Edit>
static std::vector<Alert> RunBig(Checker& c, Wire& w, uint32_t n, uint32_t start, int seconds, Edit edit,
                                 int lose_at = -1) {
  std::vector<Alert> all;
  for (int i = 0; i < seconds; ++i) {
    const uint32_t f = start + 60 * i;
    Fingerprint mine = Big(f, n), theirs = Mirror(Big(f, n));
    edit(f, mine, theirs);
    c.Local(mine);
    w.Send(c, theirs, i == lose_at);
    for (auto& a : c.Check(f)) all.push_back(a);
  }
  return all;
}

static void BigStages() {
  const uint32_t kN = 18616;                                   // Chapter 1 with 200 of every enemy
  const int kRound = static_cast<int>((kN + kPartEnemies - 1) / kPartEnemies);  // FPs for all windows
  const auto same = [](uint32_t, Fingerprint&, Fingerprint&) {};
  // equal lists: no alert, small messages, every one well-formed
  {
    Checker c;
    Wire w;
    const auto t0 = std::chrono::steady_clock::now();
    auto a = RunBig(c, w, kN, 60, kRound * 2, same);
    const double ms = std::chrono::duration<double, std::milli>(std::chrono::steady_clock::now() - t0).count();
    CHECK(a.empty() && !w.bad);
    CHECK(w.messages == static_cast<size_t>(kRound) * 2 && w.largest < 7000);
    std::printf("desync: %u enemies: %zu messages, %zu bytes a second, largest %zu; %.2f ms a second of both PCs' work\n",
                kN, w.messages, w.bytes / (kRound * 2), w.largest, ms / (kRound * 2));
  }
  // the last enemies of the list are compared too: a class, a death, an HP, an enemy only there
  {
    Checker c;
    Wire w;
    auto a = RunBig(c, w, kN, 60, kRound + 2, [](uint32_t, Fingerprint&, Fingerprint& t) { t.enemies[18000].cls = 1; });
    CHECK(a.size() == 1 && a[0].key == "roster" && a[0].text.find("enemy 18000 ") != std::string::npos);
    CHECK(a[0].text.find("18616 enemies here, 18616 there") != std::string::npos);
  }
  {
    Checker c;
    Wire w;
    CHECK(RunBig(c, w, kN, 60, kRound + 2, same).empty());
    const uint32_t f0 = 60 + 60 * (kRound + 2);
    // a change reaches the other PC in the same second, whatever window is due
    auto a = RunBig(c, w, kN, f0, 8, [](uint32_t, Fingerprint&, Fingerprint& t) {
      t.enemies[18615].alive = false;
      t.enemies[9000].hp = 40.f;
    });
    CHECK(Has(a, "alive 18615") && Has(a, "hp 9000") && a.size() == 2);
    // an enemy that comes and one that goes on both PCs, anywhere in the list: no alert
    auto b = RunBig(c, w, kN, f0 + 480, 20, [](uint32_t, Fingerprint& m, Fingerprint& t) {
      for (Fingerprint* fp : {&m, &t}) {
        Enemy e = fp->enemies[5];
        e.net_id = 60000;
        fp->enemies.push_back(e);
        fp->enemies.erase(fp->enemies.begin() + 12345);
      }
    });
    CHECK(b.empty());
    // gone on one PC only: reported after the long hold
    auto d = RunBig(c, w, kN, f0 + 480 + 1200, 14,
                    [](uint32_t, Fingerprint&, Fingerprint& t) { t.enemies.erase(t.enemies.begin() + 77); });
    CHECK(d.size() == 1 && d[0].key == "alive 77" && d[0].text.find("not listed there") != std::string::npos);
  }
  // a lost second (the receiver was between stages): no false alert, and the list is whole again a round later
  {
    Checker c;
    Wire w;
    const auto half = [](uint32_t f, Fingerprint& m, Fingerprint& t) {
      if (f < 60 + 60 * 50) return;
      for (Fingerprint* fp : {&m, &t})
        for (size_t i = 0; i < fp->enemies.size(); i += 2) fp->enemies[i].alive = false;
    };
    CHECK(RunBig(c, w, kN, 60, 140, half, 50).empty());
    auto a = RunBig(c, w, kN, 60 + 60 * 140, 6, [&](uint32_t f, Fingerprint& m, Fingerprint& t) {
      half(f, m, t);
      t.enemies[18601].alive = false;
    });
    CHECK(a.size() == 1 && a[0].key == "alive 18601");
    CHECK(!w.bad);
  }
  // everything wrong at once: a few named, the rest counted, none lost
  {
    Checker c;
    Wire w;
    RunBig(c, w, kN, 60, kRound + 2, same);
    auto a = RunBig(c, w, kN, 60 + 60 * (kRound + 2), 5, [](uint32_t, Fingerprint&, Fingerprint& t) {
      for (auto& e : t.enemies) e.alive = false;
    });
    CHECK(a.size() == kEnemyAlerts + 1 && a.back().key == "enemies");
    CHECK(a.back().text == std::to_string(kN - kEnemyAlerts) + " more enemies differ");
    CHECK(!w.bad && w.largest < 7000);
  }
  // around one message's size, and at the net id's width
  for (uint32_t n : {uint32_t{kPartEnemies}, uint32_t{kPartEnemies + 1}, 65535u}) {
    Checker c;
    Wire w;
    const int round = static_cast<int>((n + kPartEnemies - 1) / kPartEnemies);
    CHECK(RunBig(c, w, n, 60, round + 2, same).empty() && !w.bad);
    auto a = RunBig(c, w, n, 60 + 60 * (round + 2), 5,
                    [&](uint32_t, Fingerprint&, Fingerprint& t) { t.enemies[n - 1].alive = false; });
    CHECK(a.size() == 1 && a[0].key == "alive " + std::to_string(n - 1));
  }
  // a stage that grows past one message, and shrinks again
  {
    Checker c;
    Wire w;
    CHECK(RunBig(c, w, 400, 60, 5, same).empty());
    CHECK(RunBig(c, w, 3000, 360, 20, same).empty());
    CHECK(RunBig(c, w, 400, 1560, 5, same).empty());
  }
}

int main() {
  BigStages();
  // Wire round trip.
  {
    Fingerprint fp = Fp(600);
    fp.enemies[1].pending = true;
    fp.enemies[2].alive = false;
    uint16_t seq = 0;
    Fingerprint back;
    const auto msg = Encode(fp, 42);
    CHECK(Decode(msg.data(), msg.size(), &back, &seq));
    CHECK(seq == 42 && back.frame == 600 && back.seed == fp.seed && back.chapter == 3 && back.difficulty == 1);
    CHECK(back.enemies.size() == 3 && back.enemies[1].pending && !back.enemies[2].alive && back.enemies[0].active);
    CHECK(back.enemies[0].cls == fp.enemies[0].cls && back.enemies[0].hp == 100.f);
    CHECK(back.players.size() == 2 && back.players[0].local && !back.players[1].local && back.players[1].hp == 250.f);
    CHECK(back.RosterHash() == fp.RosterHash());
    // Truncated, wrong kind or version: refused.
    CHECK(!Decode(msg.data(), msg.size() - 1, &back, &seq));
    auto bad = msg;
    bad[1] = 2;  // (another kind)
    CHECK(!Decode(bad.data(), bad.size(), &back, &seq));
    bad = msg;
    bad[0] = 9;
    CHECK(!Decode(bad.data(), bad.size(), &back, &seq));
    // Out of range: a player slot past the last, health that is no number.
    Fingerprint odd = fp;
    odd.players[1].slot = 6;
    auto w = Encode(odd, 1);
    CHECK(!Decode(w.data(), w.size(), &back, &seq));
    odd = fp;
    odd.players[0].hp = std::numeric_limits<float>::quiet_NaN();
    w = Encode(odd, 1);
    CHECK(!Decode(w.data(), w.size(), &back, &seq));
    odd = fp;
    odd.enemies[0].hp = std::numeric_limits<float>::infinity();
    w = Encode(odd, 1);
    CHECK(!Decode(w.data(), w.size(), &back, &seq));
  }

  // A quiet run with equal FPs: no alerts at all; positions are not even in the FP.
  {
    Checker c;
    auto a = Run(c, 60, 60, [](uint32_t, Fingerprint&, Fingerprint&) {});
    CHECK(a.empty());
    CHECK(c.Peers() == 1);
  }

  // Stage differs: one alert, once.
  {
    Checker c;
    auto a = Run(c, 60, 10, [](uint32_t, Fingerprint&, Fingerprint& t) {
      t.seed = 1;
      t.enemies[0].alive = false;  // (nothing else is compared with a peer in another stage)
    });
    CHECK(a.size() == 1 && a[0].key == "stage" && a[0].peer == 7);
  }

  // Roster: a class differs at one net id (once, naming it); an extra enemy only there.
  {
    Checker c;
    auto a = Run(c, 60, 5, [](uint32_t, Fingerprint&, Fingerprint& t) { t.enemies[1].cls = 0xDEAD; });
    CHECK(Has(a, "roster") && a[0].text.find("enemy 2") != std::string::npos);
    int n = 0;
    for (auto& x : a) n += x.key == "roster";
    CHECK(n == 1);
    Checker c2;
    auto b = Run(c2, 60, 2, [](uint32_t, Fingerprint&, Fingerprint& t) {
      Enemy e;
      e.net_id = 9;
      e.alive = true;
      e.hp = 5.f;
      t.enemies.push_back(e);
    });
    CHECK(Has(b, "roster") && b[0].text.find("enemy 9") != std::string::npos &&
          b[0].text.find("only there") != std::string::npos);
  }

  // Alive: dead here, alive there. A short difference (2 s, e.g. a death message in flight) is not reported; a long
  // one (over 3 s) is, once a minute.
  {
    Checker c;
    auto a = Run(c, 60, 3, [](uint32_t, Fingerprint& m, Fingerprint&) { m.enemies[0].alive = false; });
    CHECK(!Has(a, "alive 1"));
    auto b = Run(c, 240, 2, [](uint32_t, Fingerprint&, Fingerprint&) {});  // agrees again: the hold restarts
    CHECK(b.empty());
    auto d = Run(c, 360, 10, [](uint32_t, Fingerprint& m, Fingerprint&) { m.enemies[0].alive = false; });
    int n = 0;
    for (auto& x : d) n += x.key == "alive 1";
    CHECK(n == 1);
    // An enemy gone from one PC's list counts as dead there, after the longer hold (10 s: spawns and removals reach
    // each PC at their own pace).
    Checker c2;
    auto e = Run(c2, 60, 8, [](uint32_t f, Fingerprint&, Fingerprint& t) {
      if (f >= 120) t.enemies.erase(t.enemies.begin() + 2);
    });
    CHECK(!Has(e, "alive 3"));
    auto e2 = Run(c2, 540, 5, [](uint32_t, Fingerprint&, Fingerprint& t) { t.enemies.erase(t.enemies.begin() + 2); });
    CHECK(Has(e2, "alive 3"));
  }

  // HP: differs while damage is pending on one side: no alert; once both are quiet for 2 s: alert.
  {
    Checker c;
    auto a = Run(c, 60, 10, [](uint32_t, Fingerprint&, Fingerprint& t) {
      t.enemies[1].hp = 80.f;
      t.enemies[1].pending = true;
    });
    CHECK(!Has(a, "hp 2"));
    auto b = Run(c, 660, 2, [](uint32_t, Fingerprint&, Fingerprint& t) { t.enemies[1].hp = 80.f; });
    CHECK(!Has(b, "hp 2"));  // quiet only 1 s so far
    auto d = Run(c, 780, 3, [](uint32_t, Fingerprint&, Fingerprint& t) { t.enemies[1].hp = 80.f; });
    CHECK(Has(d, "hp 2"));
    // Within the tolerance (1 HP): never.
    Checker c2;
    auto e = Run(c2, 60, 10, [](uint32_t, Fingerprint&, Fingerprint& t) { t.enemies[0].hp = 99.5f; });
    CHECK(e.empty());
    // HP still changing on one side (hits landing): no alert.
    Checker c3;
    auto g = Run(c3, 60, 10, [](uint32_t f, Fingerprint& m, Fingerprint&) { m.enemies[0].hp = 100.f - f / 60; });
    CHECK(!Has(g, "hp 1"));
  }

  // Player: its own HP against our copy. A blip is not reported; a lasting difference is.
  {
    Checker c;
    auto a = Run(c, 60, 2, [](uint32_t, Fingerprint&, Fingerprint& t) { t.players[1].hp = 200.f; });
    CHECK(!Has(a, "player 1"));
    auto b = Run(c, 180, 4, [](uint32_t, Fingerprint&, Fingerprint& t) { t.players[1].hp = 200.f; });
    CHECK(Has(b, "player 1"));
    // Our own player's copy elsewhere is the other PC's business (it alerts there): not compared here.
    Checker c2;
    auto d = Run(c2, 60, 8, [](uint32_t, Fingerprint&, Fingerprint& t) { t.players[0].hp = 1.f; });
    CHECK(!Has(d, "player 0"));
    // The alert text names the record age.
    for (const auto& x : b)
      if (x.key == "player 1") CHECK(x.text.find("newest player record 0 frames old") != std::string::npos);
  }

  // Player: HP that moves all the time. Player 1's HP on its own PC and our copy 6 frames behind, both seen every frame
  // as the game does; `own` gives the HP at a frame, `copy` what our copy shows of it.
  {
    const auto live = [](int seconds, auto own, auto copy, uint32_t start = 60) {
      Checker c;
      HpMoves here, there;
      std::vector<Alert> all;
      for (uint32_t f = start; f < start + 60u * seconds; ++f) {
        Fingerprint mine = Fp(f), theirs = Mirror(Fp(f));
        theirs.players[1].hp = own(f);
        mine.players[1].hp = copy(f);
        for (Fingerprint* fp : {&mine, &theirs})
          for (Player& p : fp->players) p.alive = p.hp > 0.f;
        here.See(mine.players);
        there.See(theirs.players);
        if (f % kEveryFrames) continue;
        here.Stamp(&mine.players);
        there.Stamp(&theirs.players);
        c.Local(mine);
        c.PlayerRecord(7, f);
        for (auto& a : c.Check(f)) all.push_back(a);  // (the game checks at its own FP and at each one that comes)
        const auto msg = Encode(theirs, 1);
        Fingerprint got;
        CHECK(Decode(msg.data(), msg.size(), &got, nullptr) && got.players[1].moved == theirs.players[1].moved);
        c.Remote(7, got);
        for (auto& a : c.Check(f)) all.push_back(a);
      }
      return all;
    };
    const auto behind = [](auto own) { return [own](uint32_t f) { return own(f - 6); }; };
    // A hit just before every FP, healed right after it: the same two values each time (303 there, 300 here).
    const auto locked = [](uint32_t f) { return f % 60 >= 57 || f % 60 < 3 ? 303.f : 300.f; };
    CHECK(live(120, locked, behind(locked)).empty());
    // The same with a period of its own, and an HP that is another one every second.
    for (const uint32_t period : {7u, 23u, 47u, 59u, 61u, 90u}) {
      const auto beat = [period](uint32_t f) { return f % period < period / 2 ? 300.f : 212.f; };
      CHECK(live(300, beat, behind(beat)).empty());
    }
    const auto drain = [](uint32_t f) { return 5000.f - static_cast<float>((f + 3) / 60) * 40.f; };
    CHECK(live(100, drain, behind(drain)).empty());
    // Real ones, all reported while the HP goes on moving. Our copy stands still:
    CHECK(Has(live(8, locked, [](uint32_t) { return 250.f; }), "player 1"));
    CHECK(Has(live(8, drain, [](uint32_t) { return 4000.f; }), "player 1"));
    // ... it moves, but its player's HP doesn't:
    CHECK(Has(live(8, [](uint32_t) { return 303.f; }, [&](uint32_t f) { return locked(f) - 50.f; }), "player 1"));
    // ... it follows, but too far off for its delay:
    CHECK(Has(live(8, locked, [&](uint32_t f) { return locked(f - 6) - 50.f; }), "player 1"));
    // ... dead on its own PC, alive here:
    CHECK(Has(live(8, [](uint32_t f) { return f < 150 ? 300.f : 0.f; }, [](uint32_t) { return 300.f; }), "player 1"));
    // A copy that misses one hit among many: reported once they pause (within 5 s).
    const auto fight = [&](uint32_t f) { return f < 1200 ? locked(f) : 200.f; };
    const auto wrong = [&](uint32_t f) { return f < 1200 ? locked(f - 6) : 203.f; };
    const auto a = live(24, fight, wrong);
    CHECK(Has(a, "player 1") && a.size() == 1);
  }

  // Player: the peer's records stopped (a game over): our copy froze, so its HP is not compared; a hold that had
  // started is cleared; it is compared again once records come back. No record ever: not compared.
  {
    Checker c;
    Run(c, 60, 2, [](uint32_t, Fingerprint&, Fingerprint&) {});  // records up to frame 120
    auto a = Run(c, 180, 8, [](uint32_t, Fingerprint&, Fingerprint& t) { t.players[1].hp = 100.f; }, false);
    CHECK(!Has(a, "player 1"));
    auto b = Run(c, 660, 4, [](uint32_t, Fingerprint&, Fingerprint& t) { t.players[1].hp = 100.f; });
    CHECK(Has(b, "player 1"));
    Checker c2;
    auto d = Run(c2, 60, 8, [](uint32_t, Fingerprint&, Fingerprint& t) { t.players[1].hp = 100.f; }, false);
    CHECK(!Has(d, "player 1"));
    // A hold started while records came, then they stopped: no alert from the old hold when they return late.
    Checker c3;
    auto e = Run(c3, 60, 2, [](uint32_t, Fingerprint&, Fingerprint& t) { t.players[1].hp = 100.f; });
    auto e2 = Run(c3, 180, 2, [](uint32_t, Fingerprint&, Fingerprint& t) { t.players[1].hp = 100.f; }, false);
    auto e3 = Run(c3, 300, 1, [](uint32_t, Fingerprint&, Fingerprint& t) { t.players[1].hp = 100.f; });
    CHECK(!Has(e, "player 1") && !Has(e2, "player 1") && !Has(e3, "player 1"));
    // A stamp far ahead of now (the last stage's clock): not fresh.
    Checker c4;
    c4.PlayerRecord(7, 100000);
    auto f = Run(c4, 60, 8, [](uint32_t, Fingerprint&, Fingerprint& t) { t.players[1].hp = 100.f; }, false);
    CHECK(!Has(f, "player 1"));
    // Our stage left its play state (records still arriving, our copy no longer replays them): not compared; back in
    // play, compared again.
    Checker c5;
    c5.PlayersInPlay(false);
    auto g = Run(c5, 60, 8, [](uint32_t, Fingerprint&, Fingerprint& t) { t.players[1].hp = 100.f; });
    CHECK(!Has(g, "player 1"));
    c5.PlayersInPlay(true);
    auto h = Run(c5, 540, 4, [](uint32_t, Fingerprint&, Fingerprint& t) { t.players[1].hp = 100.f; });
    CHECK(Has(h, "player 1"));
  }

  // A peer whose FPs stopped is not compared (no alive alerts from a stale FP).
  {
    Checker c;
    Run(c, 60, 3, [](uint32_t, Fingerprint&, Fingerprint&) {});
    std::vector<Alert> all;
    for (int i = 0; i < 10; ++i) {
      Fingerprint m = Fp(240 + 60 * i);
      m.enemies[0].alive = false;
      c.Local(m);
      for (auto& x : c.Check(m.frame)) all.push_back(x);
    }
    CHECK(all.empty());
  }

  // A peer's chapter not known yet (no chapter table, chapter 0xFF): the stage is not judged and nothing is compared;
  // once the table comes (chapter mapped) the stage is judged as usual. Never locked at "stage differs".
  {
    Checker c;
    auto a = Run(c, 60, 5, [](uint32_t, Fingerprint&, Fingerprint& t) {
      t.chapter = 0xFF;
      t.chapter_known = false;
      t.enemies[0].alive = false;  // (would be an alive alert after 3 s if compared)
    });
    CHECK(a.empty());
    auto b = Run(c, 360, 10, [](uint32_t, Fingerprint&, Fingerprint& t) { t.enemies[0].hp = 50.f; });
    CHECK(!Has(b, "stage") && !Has(b, "stage-chapter") && Has(b, "hp 1"));
    // The same with an equal stage: no alert at all.
    Checker c2;
    Run(c2, 60, 3, [](uint32_t, Fingerprint&, Fingerprint& t) {
      t.chapter = 0xFF;
      t.chapter_known = false;
    });
    CHECK(Run(c2, 240, 10, [](uint32_t, Fingerprint&, Fingerprint&) {}).empty());
    // A table that comes for a stage that does differ: the stage alert then.
    Checker c3;
    Run(c3, 60, 2, [](uint32_t, Fingerprint&, Fingerprint& t) {
      t.chapter = 0xFF;
      t.chapter_known = false;
    });
    auto d = Run(c3, 180, 2, [](uint32_t, Fingerprint&, Fingerprint& t) { t.chapter = 4; });
    CHECK(d.size() == 1 && d[0].key == "stage");
  }

  // No table for longer than kChapterWait: one "stage-chapter" notice, still no stage alert; a table later settles it.
  {
    Checker c;
    auto a = Run(c, 60, 15, [](uint32_t, Fingerprint&, Fingerprint& t) {
      t.chapter = 0xFF;
      t.chapter_known = false;
    });
    int n = 0;
    for (auto& x : a) n += x.key == "stage-chapter";
    CHECK(n == 1 && !Has(a, "stage") && a.size() == 1);
    auto b = Run(c, 60 + 60 * 15, 5, [](uint32_t, Fingerprint&, Fingerprint&) {});
    CHECK(b.empty());
  }

  // A chapter not installed here (mapped to 0xFF, known): the stage differs at once, as before.
  {
    Checker c;
    auto a = Run(c, 60, 3, [](uint32_t, Fingerprint&, Fingerprint& t) { t.chapter = 0xFF; });
    CHECK(a.size() == 1 && a[0].key == "stage");
  }

  // Reset (a new stage) checks the stage and roster again.
  {
    Checker c;
    Run(c, 60, 2, [](uint32_t, Fingerprint&, Fingerprint& t) { t.seed = 5; });
    c.Reset();
    auto a = Run(c, 60, 2, [](uint32_t, Fingerprint&, Fingerprint& t) { t.seed = 5; });
    CHECK(Has(a, "stage"));
  }

  if (g_failures) {
    std::printf("test_desync: %d failure(s)\n", g_failures);
    return 1;
  }
  std::printf("test_desync: all passed\n");
  return 0;
}
