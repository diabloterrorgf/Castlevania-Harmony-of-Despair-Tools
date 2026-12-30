// openhod: offline tests of the Sound Settings' row "Output device" (src/sound_page.h), with made-up devices.
#include <cstdio>
#include <string>
#include <vector>

#include "hod/texts.h"
#include "sound_page.h"

using namespace harmony::sound;

static int g_failures = 0;
#define CHECK(cond)                                                     \
  do {                                                                  \
    if (!(cond)) {                                                      \
      std::printf("FAIL %s:%d: %s\n", __FILE__, __LINE__, #cond);       \
      ++g_failures;                                                     \
    }                                                                   \
  } while (0)
#define SAYS(have, want)                                                                                     \
  do {                                                                                                       \
    if (const std::string h = (have); h != (want)) {                                                         \
      std::printf("FAIL %s:%d: \"%s\", not \"%s\"\n", __FILE__, __LINE__, h.c_str(), (want)); \
      ++g_failures;                                                                                          \
    }                                                                                                        \
  } while (0)

// Every letter 10 wide; a font with the Latin letters only.
static Fonts Latin(int letters = 60) {
  return {[](char32_t c) { return c >= 0x20 && c < 0x180; },
          [](const std::string& s) {
            int n = 0;
            for (const char c : s) n += (static_cast<unsigned char>(c) & 0xC0) != 0x80;
            return 10 * n;
          },
          10 * letters};
}

static void TestNames() {
  const auto names = [](std::vector<std::string> in) {
    std::vector<Device> d;
    for (size_t i = 0; i < in.size(); ++i) d.push_back({"{" + std::to_string(i) + "}", in[i]});
    return Names(d, Latin());
  };
  CHECK((names({"Speakers (Realtek(R) Audio)", "Kopfhörer"}) == std::vector<std::string>{"Speakers (Realtek(R) Audio)", "Kopfhörer"}));
  // letters the font lacks
  CHECK((names({"스피커(Realtek(R) Audio)", "스피커 (2- USB)", "스피커", "耳机 A"}) ==
         std::vector<std::string>{"Realtek(R) Audio", "2- USB", "Device 3", "Device 4"}));
  CHECK((names({"DELL (모니터)", "DELL(모니터) x"}) == std::vector<std::string>{"DELL", "DELL x"}));
  CHECK((names({"(a) and (b)"}) == std::vector<std::string>{"(a) and (b)"}));
  // names that become the same, an empty one, a broken one
  CHECK((names({"스피커 (USB)", "헤드폰 (USB)", "", "ab\xFF\xE2"}) == std::vector<std::string>{"USB", "USB (2)", "Device 3", "ab"}));
}

static void TestRow() {
  const Fonts f = Latin();
  Now now;
  std::string v = "-";
  SAYS(View(now, f).label, "Output device");
  SAYS(View(now, f).value, "Default");
  CHECK(!Step(now, +1, &v));  // (no device to choose)

  now.devices = {{"{h}", "Headphones"}, {"{s}", "Speakers"}};
  CHECK(Step(now, +1, &v) && v == "{h}");
  CHECK(Step(now, -1, &v) && v == "{s}");
  CHECK(!Step(now, 0, &v));
  now.chosen = {"{s}", "Speakers"}, now.state = State::kChosen;
  SAYS(View(now, f).value, "Speakers");
  CHECK(Step(now, +1, &v) && v == "");
  CHECK(Step(now, -1, &v) && v == "{h}");

  // the chosen one goes while the page is open: named, said, and still one of the choices
  now.devices.pop_back();
  now.state = State::kMissing;
  SAYS(View(now, f).label, "Output device");
  CHECK(View(now, f).out && !View(now, f).fixed);
  SAYS(View(now, f).value, "Speakers");
  CHECK(View(now, f).help.find("until it is back") != std::string::npos);
  CHECK(Step(now, +1, &v) && v == "");
  CHECK(Step(now, -1, &v) && v == "{h}");
  now.chosen.name.clear();
  SAYS(View(now, f).value, "Another device");
  // ... and back
  now.devices.push_back({"{s}", "Speakers"});
  now.state = State::kChosen;
  now.chosen = now.devices[1];
  SAYS(View(now, f).label, "Output device");
  now.state = State::kFailed;
  CHECK(View(now, f).out && View(now, f).help.find("doesn't start") != std::string::npos);

  // this copy's own device: shown, never changed
  now.state = State::kChosen, now.fixed = true;
  CHECK(View(now, f).fixed);
  SAYS(View(now, f).value, "Speakers");
  CHECK(!Step(now, +1, &v) && !Step(now, -1, &v));
  now.state = State::kMissing;
  CHECK(View(now, f).fixed);
}

static void TestLong() {
  Now now;
  const std::string name = "Lautsprecher größer (High Definition Audio Device)";
  now.devices = {{"{l}", name}};
  now.chosen = now.devices[0], now.state = State::kChosen;
  const Fonts f = Latin(20);
  const Texts t = View(now, f);
  SAYS(t.value, "Lautsprecher größ...");
  CHECK(f.width(t.value) == f.room && !t.out && !t.fixed);
  SAYS(t.help, name.c_str());  // whole on the help line
  SAYS(View(now, Latin(80)).value, name.c_str());
  CHECK(View(now, Latin(80)).help != name);
  SAYS(View(now, Latin(1)).value, "...");
}

static void TestAsked() {
  Now now;
  now.devices = {{"{h}", "Headphones"}, {"{s}", "Speakers"}};
  // the row shows a choice before the audio system went over to it
  Now a = Asked(now, "{s}");
  CHECK(a.chosen.id == "{s}" && a.state == State::kChosen);
  a = Asked(a, "");
  CHECK(a.chosen.id.empty() && a.state == State::kDefault);
  // what the audio system says of the same choice stays
  now.chosen = now.devices[1], now.state = State::kFailed;
  CHECK(Asked(now, "{s}") == now);
  CHECK(Asked(now, "Speakers") == now);
  CHECK(Asked(now, "{h}").state == State::kChosen);
  now.chosen = {"{gone}", "Old"}, now.state = State::kMissing;
  CHECK(Asked(now, "{gone}") == now);
  CHECK(Asked(now, "default").state == State::kDefault);
}

static void TestVoices() {
  std::string v = "-";
  SAYS(VoicesView("local", false).label, "Character voices");
  SAYS(VoicesView("default", false).value, "Default");
  SAYS(VoicesView("local", false).value, "Local");
  SAYS(VoicesView("everywhere", false).value, "Everywhere");
  SAYS(VoicesView("what", false).value, "Default");
  CHECK(VoicesView("default", false).help.find("original game") != std::string::npos);
  CHECK(VoicesView("local", false).help != VoicesView("everywhere", false).help);
  // right goes Default, Local, Everywhere and round, left the other way
  CHECK(VoicesStep("default", false, +1, &v) && v == "local");
  CHECK(VoicesStep("local", false, +1, &v) && v == "everywhere");
  CHECK(VoicesStep("everywhere", false, +1, &v) && v == "default");
  CHECK(VoicesStep("default", false, -1, &v) && v == "everywhere");
  CHECK(VoicesStep("what", false, +1, &v) && v == "local");
  v = "-";
  CHECK(!VoicesStep("default", false, 0, &v) && !VoicesStep("default", true, +1, &v) && v == "-");
  CHECK(VoicesView("local", true).fixed && !VoicesView("local", false).fixed);
}

int main() {
  TestNames();
  TestVoices();
  TestRow();
  TestLong();
  TestAsked();
  if (g_failures) return std::printf("sound page: %d failure(s)\n", g_failures), 1;
  std::printf("sound page: all checks passed\n");
  return 0;
}
