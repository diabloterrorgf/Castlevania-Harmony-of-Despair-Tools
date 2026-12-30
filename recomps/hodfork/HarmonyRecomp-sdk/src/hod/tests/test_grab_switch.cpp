// OpenHoD: the authors' "Can be grabbed" switches offline (src/hod/grab/grab_switch.h, grab.h Check): the file's rows,
// per type by UUID and per placement by stage, name, spot and difficulty, and the precedence: placement over type over
// the rule table; a "not yet" row (boss, parts) can't be overruled; no refuses any kind; yes opens "fixed".
#include <cstdio>
#include <cstring>
#include <string>

#include "../grab/grab.h"
#include "../grab/grab_switch.h"

namespace g = hod::grab;
namespace sw = hod::grab::sw;
using g::Allow;
using g::Why;

static int g_fail = 0;
#define CHECK(c, what)                                    \
  do {                                                    \
    if (!(c)) {                                           \
      std::printf("FAIL %s (line %d)\n", what, __LINE__); \
      ++g_fail;                                           \
    }                                                     \
  } while (0)

static int g_logged = 0;
static void Log(const char* line) {
  ++g_logged;
  std::printf("log: %s\n", line);
}

static const uint8_t kZombieUuid[16] = {0xe3, 0xab, 0xa8, 0x05, 0x1e, 0xdb, 0x41, 0x0a,
                                        0x89, 0x4d, 0xfc, 0xa7, 0x6d, 0x81, 0xb2, 0xad};
static const uint8_t kEntUuid[16] = {0x11, 0x22, 0x33, 0x44, 0x55, 0x66, 0x47, 0x88,
                                     0x99, 0xaa, 0xbb, 0xcc, 0xdd, 0xee, 0xff, 0x00};
static const uint8_t kOtherUuid[16] = {1};

// a class of each kind of row (clonesai_gen.inc): the Zombie (normal), the Ent (fixed), Fafnir (a boss class)
constexpr uint32_t kZombieVt = 0x821E55F0, kEntVt = 0x821E3ED8, kDraculaVt = 0x821E1AE8;

// The precedence as the game side applies it: the placement's row, else the type's (grab_game.cpp AllowOf)
static Allow Applied(uint32_t handle, const uint8_t uuid[16]) { return sw::Nearer(sw::PlacedOf(handle), sw::TypeOf(uuid)); }

int main() {
  // ---- the file
  std::string why;
  CHECK(!sw::Parse("kinds 2\ntype e3aba805-1edb-410a-894d-fca76d81b2ad no\n", &why, &Log) && !sw::On(),
        "a wrong first line refuses the file");
  CHECK(!sw::Parse("kinds 1\n\n", &why, &Log) && why == "the file has no rows" && !sw::On(), "no rows: off");
  g_logged = 0;
  const std::string text =
      "kinds 1\r\n"
      "type e3aba805-1edb-410a-894d-fca76d81b2ad no\r\n"      // the zombie type: no
      "type 112233445566478899AABBCCDDEEFF00 yes\r\n"         // the 'ent' type: yes (32 hex digits, any case)
      "type e3aba805-1edb-410a-894d-fca76d81b2ad yes\r\n"     // (a second row for the zombie: the first counts)
      "type nope yes\r\n"                                     // (bad: not a UUID)
      "type e3aba805-1edb-410a-894d-fca76d81b2ad maybe\r\n"   // (bad: the switch)
      "place stage_a 200 96 zombie yes\r\n"                   // the zombie at (100, 96): yes over its type's no
      "place:h stage_a 400 96 zombie no\r\n"                  // only on Hard
      "place stage_a 600 96 * no\r\n"                         // any name at (300, 96)
      "place:x stage_a 800 96 zombie no\r\n"                  // (bad: the difficulty)
      "place stage_a 200 96 zombie no\r\n"                    // (a second row for one placement: the first counts)
      "place stage_b 200 96 zombie\r\n";                      // (bad: no switch)
  CHECK(sw::Parse(text, &why, &Log) && sw::On(), "the file is read");
  CHECK(sw::TypeRows() == 2 && sw::PlaceRows() == 3, "two type rows, three place rows");
  CHECK(g_logged == 6, "four bad rows and two repeats are named in the log");

  // ---- per type
  CHECK(sw::TypeOf(kZombieUuid) == Allow::kNo, "the zombie type: no (the first row)");
  CHECK(sw::TypeOf(kEntUuid) == Allow::kYes, "the ent type: yes (32 hex digits, upper case)");
  CHECK(sw::TypeOf(kOtherUuid) == Allow::kDefault, "a type without a row: default");

  // ---- per placement (x, y as the spawn gets them: the record's x >> 1, y as it is)
  CHECK(sw::PlaceOf("stage_a", 0, "zombie", 100, 96) == Allow::kYes, "a placement row");
  CHECK(sw::PlaceOf("stage_a", 0, "zombie", 101, 96) == Allow::kDefault, "another spot: no row");
  CHECK(sw::PlaceOf("stage_a", 0, "skeleton", 100, 96) == Allow::kDefault, "another name at the spot: no row");
  CHECK(sw::PlaceOf("stage_b", 0, "zombie", 100, 96) == Allow::kDefault, "another stage: no row");
  CHECK(sw::PlaceOf("stage_a", 0, "zombie", 200, 96) == Allow::kDefault && sw::PlaceOf("stage_a", 1, "zombie", 200, 96) == Allow::kNo,
        ":h only on Hard");
  CHECK(sw::PlaceOf("stage_a", 0, "anything", 300, 96) == Allow::kNo, "\"*\": any name at the spot");

  // ---- nearer wins: placement over type over the table
  sw::Placed(0x00010001, sw::PlaceOf("stage_a", 0, "zombie", 100, 96));   // the zombie placed at (100, 96): yes
  sw::Placed(0x00020001, sw::PlaceOf("stage_a", 0, "zombie", 150, 96));   // another zombie: no row (not kept)
  CHECK(Applied(0x00010001, kZombieUuid) == Allow::kYes, "the placement's yes over the type's no");
  CHECK(Applied(0x00020001, kZombieUuid) == Allow::kNo, "no placement row: the type's no");
  CHECK(Applied(0x00030001, kOtherUuid) == Allow::kDefault, "no rows at all: the table's default");
  sw::Placed(0x00030001, Allow::kNo);
  CHECK(Applied(0x00030001, kEntUuid) == Allow::kNo, "the placement's no over the type's yes");
  sw::NewStage();
  CHECK(Applied(0x00010001, kZombieUuid) == Allow::kNo, "a new stage: the placements of the one before are gone");

  // ---- Check: what each switch does to each kind of row
  const uint32_t normal = kZombieVt, fixed = kEntVt, maker = kDraculaVt;
  CHECK(g::RuleOf(normal) && g::RuleOf(normal)->why == Why::kOk && g::RuleOf(fixed) && g::RuleOf(fixed)->why == Why::kFixed &&
            g::RuleOf(maker) && g::RuleOf(maker)->why == Why::kParts,
        "the table: the Zombie normal, the Ent fixed, Dracula's controller parts");
  g::EnemyFacts f;
  f.started = f.body = true;
  const auto check = [&](uint32_t vt, bool boss, Allow a, bool allow_fixed = false) {
    g::EnemyFacts x = f;
    x.vtable = vt, x.boss = boss, x.allow = a;
    return g::Check(x, allow_fixed);
  };
  CHECK(check(normal, false, Allow::kDefault) == Why::kOk, "normal, default: ok");
  CHECK(check(normal, false, Allow::kYes) == Why::kOk, "normal, yes: ok");
  CHECK(check(normal, false, Allow::kNo) == Why::kNotAllowed, "normal, no: refused");
  CHECK(check(fixed, false, Allow::kDefault) == Why::kFixed, "fixed, default: fixed");
  CHECK(check(fixed, false, Allow::kYes) == Why::kOk, "fixed, yes: opened");
  CHECK(check(fixed, false, Allow::kNo) == Why::kNotAllowed, "fixed, no: refused");
  CHECK(check(fixed, false, Allow::kDefault, true) == Why::kOk, "fixed, the grabber's PC checked it (online): ok");
  CHECK(check(fixed, false, Allow::kNo, true) == Why::kNotAllowed, "fixed, no: refused online too");
  CHECK(check(maker, true, Allow::kYes) == Why::kParts, "Dracula's controller, yes: still parts");
  CHECK(check(maker, true, Allow::kNo) == Why::kParts, "Dracula's controller, no: parts comes first");
  CHECK(check(normal, true, Allow::kYes) == Why::kBoss, "the boss byte, yes: still boss");
  CHECK(check(0x12345678, false, Allow::kYes) == Why::kParts, "a class not checked, yes: still parts");
  CHECK(check(0x12345678, false, Allow::kYes, true) == Why::kParts, "a class not checked, online: still parts");
  {
    g::EnemyFacts x = f;
    x.vtable = fixed, x.allow = Allow::kYes, x.dying = true;
    CHECK(g::Check(x) == Why::kDying, "fixed, yes: the enemy's state still counts");
  }
  CHECK(!std::strcmp(g::WhyText(Why::kNotAllowed), "not allowed"), "the words of the no");
  CHECK(!std::strcmp(g::AllowText(Allow::kDefault), "default") && !std::strcmp(g::AllowText(Allow::kYes), "yes") &&
            !std::strcmp(g::AllowText(Allow::kNo), "no"),
        "the switch's words");

  sw::Clear();
  CHECK(!sw::On() && sw::TypeOf(kZombieUuid) == Allow::kDefault && sw::PlaceOf("stage_a", 0, "zombie", 100, 96) == Allow::kDefault,
        "cleared: every answer is default");

  std::printf(g_fail ? "test_grab_switch: %d FAILED\n" : "test_grab_switch: all passed\n", g_fail);
  return g_fail ? 1 : 0;
}
