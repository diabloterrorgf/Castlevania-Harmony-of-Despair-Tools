// OpenHoD's own texts (texts.inc, and textkeys.cpp's ForkText): all six languages, the same {0} in each, letters the game's
// fonts have, room where each is drawn, and no English text given to a player outside the table.
// argv[1]: the src folder (for the last check).
#include <algorithm>
#include <cstdio>
#include <filesystem>
#include <fstream>
#include <iterator>
#include <map>
#include <regex>
#include <set>
#include <string>
#include <vector>

#include "../chars/palette_page.h"
#include "../texts.h"

namespace tk = hod::textkeys;
namespace page = hod::chars::palette::page;
using namespace hod::texts;

namespace {

struct Width {
  uint32_t code;
  int width;
};
#include "font_widths.inc"

int g_failures = 0;
void Fail(const std::string& what) {
  ++g_failures;
  std::printf("FAIL %s\n", what.c_str());
}

std::vector<uint32_t> Decode(const std::string& s) {
  std::vector<uint32_t> out;
  for (size_t i = 0; i < s.size();) {
    const uint8_t c = uint8_t(s[i]);
    const int n = c < 0x80 ? 1 : c < 0xE0 ? 2 : c < 0xF0 ? 3 : 4;
    uint32_t v = n == 1 ? c : c & (0x7F >> n);
    for (int k = 1; k < n && i + k < s.size(); ++k) v = v << 6 | (uint8_t(s[i + k]) & 0x3F);
    out.push_back(v);
    i += n;
  }
  return out;
}

std::map<uint32_t, int> Map(const Width* b, const Width* e) {
  std::map<uint32_t, int> m;
  for (; b != e; ++b) m[b->code] = b->width;
  return m;
}

// font 0 (the menus' big one) or 1; what a text takes, in the font's own units. Reports letters it lacks.
int Measure(const std::string& s, int font, int lang, const std::string& who) {
  static const std::map<uint32_t, int> fonts[2][2] = {
      {Map(std::begin(kMenuLatin), std::end(kMenuLatin)), Map(std::begin(kMenuJapanese), std::end(kMenuJapanese))},
      {Map(std::begin(kSmallLatin), std::end(kSmallLatin)), Map(std::begin(kSmallJapanese), std::end(kSmallJapanese))}};
  const auto& f = fonts[font][lang == tk::kJa];
  int w = 0;
  for (const uint32_t c : Decode(s)) {
    const auto it = f.find(c);
    if (it == f.end()) {
      char b[80];
      std::snprintf(b, sizeof b, ": the font has no U+%04X (or gen_font_widths.py wasn't run)", c);
      Fail(who + b);
    } else {
      w += it->second;
    }
  }
  return w;
}

std::multiset<std::string> Holes(const std::string& s) {
  std::multiset<std::string> out;
  for (size_t i = 0; i + 2 < s.size(); ++i)
    if (s[i] == '{' && s[i + 2] == '}') out.insert(s.substr(i, 3));
  return out;
}

// Every language has the text, and a Japanese one Japanese letters.
void Complete(const std::string& who, const std::string (&t)[tk::kLangs]) {
  const auto holes = Holes(t[tk::kEn]);
  for (int l = 0; l < tk::kLangs; ++l) {
    const std::string at = who + " " + tk::LangName(l);
    if (t[l].empty()) Fail(at + ": no text");
    const auto h = Holes(t[l]);
    if (std::set<std::string>(h.begin(), h.end()) != std::set<std::string>(holes.begin(), holes.end())) Fail(at + ": other {n} than English");
    if (t[l].find("  ") != std::string::npos && who.find("KeepDisplay") == std::string::npos) Fail(at + ": two spaces");
    // (a whole sentence that is the English one was never translated; names like "VSync" are one word)
    if (l && t[l] == t[tk::kEn] && std::count(t[l].begin(), t[l].end(), ' ') > 1) Fail(at + ": still English");
  }
}

const char* const kNames[] = {
#define HOD_TEXT(name, place, ...) #name,
#include "../texts.inc"
#undef HOD_TEXT
};

// The rooms, in 1920x1080 units; a help line of 1700 was looked at in the game. The Graphics page's rows are drawn wider than
// their letters' widths: in pictures of the game a label ends at 1299 + 1.084 x its width and its value's "<" starts at 1570;
// a value ends at 1553 + 1.084 x its width and the frame's inner line is at about 1810. At least kGap stays free between a
// label and its value. (English "< Sharp bilinear >" and "< Vulkan failed >" are older than this and end some px further.)
constexpr float kDrawn = 1.084f, kGap = 4;
constexpr float kLabelRoom = (1570 - kGap - 1299) / kDrawn, kValueRoom = (1808 - 1553) / kDrawn, kValueRoomEn = 245;
void TestTable() {
  const std::set<Msg> starred = {Msg::kOlCode, Msg::kAuto, Msg::kOff, Msg::kOn, Msg::kEdges, Msg::kMiddle, Msg::kCameraBars,
                                 Msg::kCameraBehind, Msg::kExact, Msg::kEconomy,          // values of " *" rows
                                 Msg::kOlSteam, Msg::kOlOwnName, Msg::kOlDirect,
                                 Msg::kOlRelayOnly, Msg::kOlRouteDirect};
  const std::set<Msg> restart = {Msg::kShapeHelp, Msg::kHudPlacementHelp, Msg::kCameraHelp, Msg::kInternalHelp, Msg::kAntiAliasHelp,
                                 Msg::kGraphicsApiHelp, Msg::kTextureColorsHelp};
  std::map<Place, std::pair<float, std::string>> widest;
  for (size_t i = 0; i < size_t(Msg::kCount); ++i) {
    const Msg m = Msg(i);
    std::string t[tk::kLangs];
    for (int l = 0; l < tk::kLangs; ++l) t[l] = Raw(m, l);
    Complete(kNames[i], t);
    const Place p = PlaceOf(m);
    if (p == Place::kNotice) continue;
    for (int l = 0; l < tk::kLangs; ++l) {
      std::string s = In(l, m, {"10"});
      int font = 0;
      float scale = 1, room = 0;
      switch (p) {
        case Place::kSettingsRow: scale = 1.2f, room = 500; break;
        case Place::kTitle: scale = 1.5f, room = 420; break;
        case Place::kHelp:
          scale = 1.25f, room = 1700;
          if (restart.count(m)) s += " " + In(l, Msg::kAfterRestart);
          break;
        case Place::kLabel: scale = 0.8f, room = kLabelRoom; break;
        case Place::kValue: s = "< " + s + " >" + (starred.count(m) ? " *" : ""), scale = 0.8f, room = l ? kValueRoom : kValueRoomEn; break;
        case Place::kLocked: s = (m == Msg::kHeldOnline ? "60 FPS " : "FSR 1 ") + s, scale = 0.8f, room = l ? kValueRoom : kValueRoomEn; break;
        case Place::kHint: s = "^ " + s + " v", scale = 0.8f, room = 420; break;
        case Place::kControlsRow: font = 1, scale = 1.5f, room = 367; break;  // (the game's longest row there, French)
        // Sound Settings' two rows (ports/sound_page_game.cpp: kLabelRoom and kValueRoom, and letters down to kNarrowest of
        // their width)
        case Place::kSoundRow: font = 1, scale = 1.5f * 0.79f, room = 255; break;
        case Place::kSoundValue: font = 1, scale = 1.5f * 0.79f, room = 270; break;
        // The Online page (ports/online_page_game.cpp's places)
        case Place::kPageLabel: scale = 0.76f, room = kLabelRoom; break;
        case Place::kPageValue:
          if (m != Msg::kOlPressA) s = "< " + s + " >" + (starred.count(m) ? " *" : "");
          scale = 0.76f, room = kValueRoom;
          break;
        case Place::kPageHead: scale = 0.9f, room = 650; break;
        case Place::kPageLine: s = In(l, m, {"65535"}), scale = 0.7f, room = 650; break;
        case Place::kPageWay: scale = 0.65f, room = 165; break;
        case Place::kPageWord: scale = 0.65f, room = 95; break;
        case Place::kPageCode: s = In(l, m, {"********"}), scale = 0.7f, room = 600; break;
        case Place::kPageKey: scale = 0.7f, room = 58; break;
        default: break;
      }
      const std::string who = std::string(kNames[i]) + " " + tk::LangName(l);
      const float w = scale * float(Measure(s, font, l, who));
      if (w > room) Fail(who + ": \"" + s + "\" takes " + std::to_string(int(w)) + " of " + std::to_string(int(room)));
      if (s.size() > 255) Fail(who + ": over the page's 255 bytes");
      if (auto& best = widest[p]; w / room > best.first) best = {w / room, who};
    }
  }
  for (const auto& [p, w] : widest) std::printf("  place %d: the widest takes %.0f %% (%s)\n", int(p), 100 * w.first, w.second.c_str());
}

// textkeys.cpp's texts: the START menu's two, the palette page's and the invite window's.
void TestForkTexts() {
  const auto text = [](tk::ForkText t, int l) { return tk::ForkString(t, l); };
  for (uint32_t i = 0; i < uint32_t(tk::ForkText::kCount); ++i) {
    std::string t[tk::kLangs];
    for (int l = 0; l < tk::kLangs; ++l) {
      t[l] = text(tk::ForkText(i), l);
      const std::string who = "ForkText " + std::to_string(i) + " " + tk::LangName(l);
      // the invite window: at most four lines, none wider than the widest the game's own windows have
      const bool window = i >= uint32_t(tk::ForkText::kInviteRoomCode) && i <= uint32_t(tk::ForkText::kInviteOffline);
      int lines = 0;
      for (size_t at = 0; at <= t[l].size(); ++lines) {
        const size_t end = std::min(t[l].find('\n', at), t[l].size());
        const std::string line = t[l].substr(at, end - at);
        const int w = Measure(line, 0, l, who);
        Measure(line, 1, l, who);
        if (const int room = l == tk::kJa ? 941 : 683; window && w > room)
          Fail(who + ": \"" + line + "\" takes " + std::to_string(w) + " of " + std::to_string(room));
        at = end + 1;
      }
      if (lines > (window ? 4 : 1)) Fail(who + ": " + std::to_string(lines) + " lines");
    }
    Complete("ForkText " + std::to_string(i), t);
  }
  // the palette page: a word may not reach what stands right of it (font 1 at 1.5)
  const auto fits = [&](tk::ForkText t, float scale, float room) {
    for (int l = 0; l < tk::kLangs; ++l) {
      const std::string who = "palette page " + std::string(tk::LangName(l)) + " \"" + text(t, l) + "\"";
      const float w = 1.5f * scale * float(Measure(text(t, l), 1, l, who));
      if (w > room) Fail(who + ": takes " + std::to_string(int(w)) + " of " + std::to_string(int(room)));
    }
  };
  using F = tk::ForkText;
  for (const F t : {F::kPaletteHue, F::kPaletteSaturation, F::kPaletteBrightness, F::kPaletteBeforeNow, F::kPaletteName})
    fits(t, 0.8f, page::kBarX - 12 - page::kLabelX);
  fits(F::kPaletteStartFrom, 0.8f, page::kArrowLeftX - 12 - page::kLabelX);
  fits(F::kPaletteHint, 0.65f, page::kLeftPanel.w - 60);
  const std::map<page::Word, F> words = {{page::Word::kChange, F::kPaletteChange}, {page::Word::kBack, F::kPaletteBack},
                                         {page::Word::kUndo, F::kPaletteUndo},     {page::Word::kReset, F::kPaletteReset},
                                         {page::Word::kShow, F::kPaletteShow},     {page::Word::kSave, F::kPaletteSave},
                                         {page::Word::kEnter, F::kPaletteEnter},   {page::Word::kDelete, F::kPaletteDelete},
                                         {page::Word::kSpace, F::kPaletteSpace},   {page::Word::kLetters, F::kPaletteLetters},
                                         {page::Word::kDone, F::kPaletteDone}};
  for (const auto* line : {&page::Keys(), &page::NameKeys()}) {  // (the page's, and while a name is typed)
    const auto& keys = *line;
    for (size_t i = 0; i < keys.size(); ++i) {
      const float from = keys[i].x + keys[i].w + 16;
      const float to = i + 1 < keys.size() ? keys[i + 1].x - 2 * page::kKeyGap : page::kBar.x + page::kBar.w - 20;
      if (const auto it = words.find(keys[i].word); it != words.end()) fits(it->second, 0.7f, to - from);
      else Fail("a button of the palette page's bottom line isn't checked here");
    }
  }
  for (const F t : {F::kPaletteSpace, F::kPaletteDelete, F::kPaletteDone}) {
    fits(t, 0.7f, page::kNameKeyW - 8);  // the grid's keys
    for (int l = 0; l < tk::kLangs; ++l) {  // the Online page's letter picker has them, too (font 0 at 0.7, a long word narrower)
      const std::string who = "letter picker " + std::string(tk::LangName(l)) + " \"" + text(t, l) + "\"";
      const float w = 0.55f * float(Measure(text(t, l), 0, l, who));
      if (w > 112) Fail(who + ": takes " + std::to_string(int(w)) + " of 112, drawn as narrow as can be read");
    }
  }
}

void TestSay() {
  if (Language() != tk::kEn) Fail("English until the app says otherwise");
  SetLanguage(tk::kFr);
  if (Say(Msg::kOff) != "Sans" || Say(Msg::kRateNow, {"30"}) != "Images par seconde : 30 FPS") Fail("Say in French");
  const Line l = Both(Msg::kYouLeft);
  if (l.log != "You left the online game." || l.text != Raw(Msg::kYouLeft, tk::kFr)) Fail("Both: the log's is English");
  if (In(tk::kDe, Msg::kTheyLackItem, {"{1}", "x"}).find("{1} hat") != 0) Fail("a filled-in text is not filled in again");
  if (In(tk::kEn, Msg::kNotChanged).find('{') != std::string::npos) Fail("a missing argument leaves no {0}");
  SetLanguage(99);
  if (Language() != tk::kEn) Fail("an unknown language is English");
}

// On a phone: every "this PC" is "this device", in whatever form its language says it. Other PCs stay PCs. Where the game's
// own font draws, the letters and the room were measured for the PC's words, so no such text may have them.
void TestDevice() {
  const std::regex this_pc("([Tt]his|[Dd]iese[a-z]*|\\b[Cc]et?|[Ee]ste|[Qq]uesto) PC|この ?PC");
  int found[tk::kLangs] = {};
  for (int m = 0; m < int(Msg::kCount); ++m) {
    const Msg msg = static_cast<Msg>(m);
    for (int lang = 0; lang < tk::kLangs; ++lang) {
      const std::string raw = Raw(msg, lang), text = ForDevice(lang, raw);
      const bool has = std::regex_search(raw, this_pc);
      if (has != (text != raw) || std::regex_search(text, this_pc)) Fail("still this PC on a phone: " + text);
      if (has && PlaceOf(msg) != Place::kNotice) Fail("this PC where the game's font draws: " + raw);
      found[lang] += has;
    }
  }
  for (int n : found)
    if (n < 10) Fail("too few texts with \"this PC\" found: the test looks for the wrong words");
  if (ForDevice(tk::kDe, "Dieser PC, diesem PC, dem anderen PC") != "Dieses Gerät, diesem Gerät, dem anderen PC") Fail("German");
  if (ForDevice(tk::kFr, "Ce PC et l'autre PC, sur ce PC.") != "Cet appareil et l'autre PC, sur cet appareil.") Fail("French");
  if (ForDevice(99, "this PC") != "this device") Fail("an unknown language is English");
  // HoD Tools: a phone has the app's own page instead. Only two texts still mean the PC's.
  int tools = 0;
  for (int m = 0; m < int(Msg::kCount); ++m) {
    const Msg msg = static_cast<Msg>(m);
    for (int lang = 0; lang < tk::kLangs; ++lang) {
      const std::string raw = Raw(msg, lang), text = OnPhone(lang, msg);
      const bool has = raw.find("HoD Tools") != std::string::npos, still = text.find("HoD Tools") != std::string::npos;
      if (PlaceOf(msg) != Place::kNotice || !has) {
        if (text != ForDevice(lang, raw)) Fail("changed for a phone without need: " + text);
      } else if (still != (msg == Msg::kSaveOldNumbers || msg == Msg::kTheyLackChapter)) {
        Fail("HoD Tools on a phone: " + text);
      }
      tools += has && !still;
    }
  }
  if (tools < 60) Fail("too few texts with HoD Tools found");
  if (OnPhone(tk::kEn, Msg::kNextChapterMissing) != "The chapter that comes next isn't installed. Add its level in OpenHoD Settings (Mods).") Fail("where a level is added");
  if (OnPhone(tk::kEn, Msg::kTheyLackChapter).find("add in HoD Tools (PC) / OpenHoD Settings (Android), or") == std::string::npos) Fail("the other player's device");
}

// A text in quotes given straight to the player is one that five languages don't have.
void TestNoTextOutsideTheTable(const std::filesystem::path& given) {
  const std::filesystem::path src = std::filesystem::weakly_canonical(given);  // (it is given as tests\\..\\..)
  const std::regex call(
      R"rx((PostNotice|pipe::Notice|\bNotify|\bNotice|\bRefuse|LeaveGame|ShowMessage)\s*\((rex::MessageType::\w+,\s*)?(std::string\(|std::format\(|why, )?"[^"]* )rx");
  // (the link's own refusals, English on the wire between two PCs; their readers are HoD Tools and the log)
  const std::set<std::string> skip = {"mesh.cpp"};
  size_t files = 0;
  for (const auto& e : std::filesystem::recursive_directory_iterator(src)) {
    const auto p = e.path();
    const std::string g = "/" + p.lexically_relative(src).generic_string(), ext = p.extension().string();
    if ((ext != ".cpp" && ext != ".h") || g.find("/tests/") != std::string::npos || g.find("/vendor/") != std::string::npos ||
        g.find("/proxy/") != std::string::npos || skip.count(p.filename().string()))
      continue;
    std::ifstream in(p, std::ios::binary);
    const std::string s((std::istreambuf_iterator<char>(in)), {});
    ++files;
    for (const char* word : {"Notice", "Notify", "Refuse", "LeaveGame", "ShowMessage"}) {  // (quick: most files have none)
      for (size_t at = s.find(word); at != std::string::npos; at = s.find(word, at + 1)) {
        const size_t from = at >= 6 ? at - 6 : 0;
        // (savefile.cpp's Refuse takes a reason for the log)
        if (std::string(word) == "Refuse" && g.find("/online/") == std::string::npos) continue;
        const std::string near = s.substr(from, 260);
        if (std::smatch m; std::regex_search(near, m, call) && m.position() <= 6)
          Fail(p.filename().string() + ":" + std::to_string(1 + std::count(s.begin(), s.begin() + long(at), '\n')) +
               ": an English text for the player; put it in texts.inc");
      }
    }
  }
  if (files < 100) Fail("the source folder wasn't found: " + src.string());
}

}  // namespace

int main(int argc, char** argv) {
  TestTable();
  TestForkTexts();
  TestSay();
  TestDevice();
  if (argc > 1) TestNoTextOutsideTheTable(argv[1]);
  else Fail("no source folder given");
  if (g_failures) return std::printf("texts: %d failure(s)\n", g_failures), 1;
  std::printf("texts: %zu + %u texts in %d languages, all checks passed\n", size_t(Msg::kCount), unsigned(tk::ForkText::kCount),
              int(tk::kLangs));
  return 0;
}
