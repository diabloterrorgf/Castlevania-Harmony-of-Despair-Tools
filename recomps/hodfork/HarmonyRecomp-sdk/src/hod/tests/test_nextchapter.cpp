// A chapter that leads into another: the kind file and the choice (nextchapter.h).
#include <cstdio>
#include <string>

#include "../nextchapter/nextchapter.h"

using namespace hod;
namespace nc = hod::nextchapter;

static int g_ok = 0, g_bad = 0;
#define CHECK(x) ((x) ? (void)++g_ok : (void)(++g_bad, std::printf("FAIL line %d: %s\n", __LINE__, #x)))

static const char* kA = "e3aba805-1edb-410a-894d-fca76d81b2ad";
static const char* kB = "11111111-2222-4333-8444-555555555555";

static ids::Uuid U(const char* s) {
  ids::Uuid u;
  CHECK(ids::Parse(s, &u));
  return u;
}

static bool Bad(const std::string& text) {
  nc::Table t{{"old", {}}};
  std::string why;
  return !nc::Parse(text, &t, &why) && t.empty() && !why.empty();
}

int main() {
  const std::string head = "next_chapter 1\n";
  const nc::Next a{U(kA)}, b{U(kB)};
  const nc::Level la{a, {}};
  nc::Table t;
  std::string why;
  CHECK(nc::Parse(head, &t, &why) && t.empty());
  CHECK(nc::Parse("next_chapter 1\r\nstage40 " + std::string(kA) + "\r\n\r\nmy-level.x " + kB, &t, &why) && t.size() == 2);
  CHECK(t["stage40"].next == a && t["my-level.x"].next == b && !t["stage40"].own);
  CHECK(nc::Parse(head + "s " + kA + " self\n", &t, &why) && (t["s"].next == nc::Next{a.chapter, true}));
  CHECK(Bad(head + "s self\n") && Bad(head + "s  self\n") && Bad(head + "s " + kA + "  self\n"));
  CHECK(nc::Parse(head + "s " + kA + " own\ns " + kB + "\n", &t, &why) && t["s"].own == a.chapter && t["s"].next == b);
  CHECK(Bad(head + "s " + kA + " own\ns " + kB + " own\n") && Bad(head + "s " + kA + " own self\n"));
  CHECK(Bad(""));
  CHECK(Bad("next_chapter 2\n"));
  CHECK(Bad(head + "stage40\n"));                                        // no chapter
  CHECK(Bad(head + "stage40 35\n"));                                     // a number is no name
  CHECK(Bad(head + "stage40  " + kA + "\n"));
  CHECK(Bad(head + "stage40 " + kA + " x\n"));
  CHECK(Bad(head + "sta/ge " + kA + "\n"));
  CHECK(Bad(head + std::string(32, 'a') + " " + kA + "\n"));
  CHECK(Bad(head + "s 00000000-0000-0000-0000-000000000000\n"));
  CHECK(Bad(head + "s " + kA + "\ns " + kB + "\n"));                     // two chapters after one stage

  nc::Next to;
  CHECK(!nc::Take(&to) && !nc::Ask(&a.chapter));                                 // no stage yet
  nc::StageStart(&la, true), nc::Cleared(), nc::StageEnd();
  CHECK(!nc::Ask(&b.chapter));                                                   // over: too late to choose
  CHECK(nc::Take(&to) && to == a);
  CHECK(!nc::Take(&to));                                                 // used up
  nc::StageStart(&la, true), nc::StageEnd();
  CHECK(!nc::Take(&to));                                                 // failed or quit
  nc::Cleared();
  CHECK(!nc::Take(&to));                                                 // and the choice went with it
  nc::StageStart(nullptr, true), nc::Cleared(), nc::StageEnd();
  CHECK(!nc::Take(&to));                                                 // a level with none
  nc::StageStart(nullptr, true);
  CHECK(nc::Ask(&a.chapter) && nc::Ask(&b.chapter));
  nc::Cleared(), nc::StageEnd();
  CHECK(nc::Take(&to) && to == b);                                       // the script's last word
  nc::StageStart(&la, true);
  CHECK(nc::Ask(nullptr));
  nc::Cleared(), nc::StageEnd();
  CHECK(!nc::Take(&to));                                                 // the script says the menus
  nc::StageStart(&la, false);
  CHECK(!nc::Ask(&a.chapter));
  nc::Cleared(), nc::StageEnd();
  CHECK(!nc::Take(&to));                                                 // Survival
  nc::StageStart(&la, true), nc::Cleared();
  nc::StageStart(nullptr, true), nc::StageEnd();
  CHECK(!nc::Take(&to));                                                 // nothing left from the stage before
  nc::StageStart(&la, true);
  CHECK(!nc::Leads());                                                   // not cleared yet
  nc::Cleared(), nc::StageEnd();
  CHECK(nc::Leads());
  nc::Stay();
  CHECK(!nc::Leads() && !nc::Take(&to));                                 // the player goes back to the menus
  const nc::Level played{{}, b.chapter};                                  // a played level whose script names itself, or another
  nc::StageStart(&played, true);
  CHECK(nc::Ask(&b.chapter));
  nc::Cleared(), nc::StageEnd();
  CHECK(nc::Take(&to) && to == (nc::Next{b.chapter, true}));
  nc::StageStart(&played, true);
  CHECK(nc::Ask(&a.chapter));
  nc::Cleared(), nc::StageEnd();
  CHECK(nc::Take(&to) && to == a);
  std::printf("test_nextchapter: %d ok, %d failed\n", g_ok, g_bad);
  return g_bad != 0;
}
