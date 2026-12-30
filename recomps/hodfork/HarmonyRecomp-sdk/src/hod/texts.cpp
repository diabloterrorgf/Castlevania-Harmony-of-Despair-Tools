// OpenHoD: the host side's texts (texts.h). The table is texts.inc.
#include "texts.h"

#include <atomic>

namespace hod::texts {

namespace {

struct Entry {
  Place place;
  const char* text[textkeys::kLangs];
};

constexpr Entry kTable[] = {
#define HOD_TEXT(name, place, ...) {Place::place, {__VA_ARGS__}},
#include "texts.inc"
#undef HOD_TEXT
};
static_assert(sizeof(kTable) / sizeof(kTable[0]) == static_cast<size_t>(Msg::kCount));

std::atomic<int> g_lang{textkeys::kEn};

}  // namespace

void SetLanguage(int lang) { g_lang.store(lang >= 0 && lang < textkeys::kLangs ? lang : int(textkeys::kEn)); }
int Language() { return g_lang.load(); }

const char* Raw(Msg m, int lang) {
  if (m >= Msg::kCount) return "";
  const Entry& e = kTable[static_cast<size_t>(m)];
  const char* s = e.text[lang >= 0 && lang < textkeys::kLangs ? lang : int(textkeys::kEn)];
  return s ? s : e.text[textkeys::kEn];  // (a missing one never reaches the player as nothing; the test refuses it)
}

Place PlaceOf(Msg m) { return m < Msg::kCount ? kTable[static_cast<size_t>(m)].place : Place::kNotice; }

std::string ForDevice(int lang, std::string_view text) {
  struct Words {
    const char *pc, *device;
  };
  static constexpr Words kWords[textkeys::kLangs][3] = {
      {{"his PC", "his device"}},   // (this, This)
      {{"このPC", "この端末"}},
      {{"iesem PC", "iesem Gerät"}, {"iesen PC", "ieses Gerät"}, {"ieser PC", "ieses Gerät"}},
      {{"ce PC", "cet appareil"}, {"Ce PC", "Cet appareil"}},
      {{"ste PC", "ste dispositivo"}},
      {{"uesto PC", "uesto dispositivo"}},
  };
  std::string out(text);
  for (const Words& w : kWords[lang >= 0 && lang < textkeys::kLangs ? lang : int(textkeys::kEn)]) {
    if (!w.pc) break;
    const std::string_view pc = w.pc, device = w.device;
    for (size_t at = 0; (at = out.find(pc, at)) != std::string::npos; at += device.size()) out.replace(at, pc.size(), device);
  }
  return out;
}

std::string OnPhone(int lang, Msg m) {
  std::string out = ForDevice(lang, Raw(m, lang));
  if (PlaceOf(m) != Place::kNotice || m == Msg::kSaveOldNumbers) return out;   // (that one really means a PC)
  const auto all = [&](std::string_view from, std::string_view to) {
    for (size_t at = 0; (at = out.find(from, at)) != std::string::npos; at += to.size()) out.replace(at, from.size(), to);
  };
  if (m == Msg::kTheyLackChapter) {   // (the other player's device: nobody here knows what it is)
    all("HoD Tools (Mod Loader)", "HoD Tools (PC) / OpenHoD Settings (Android)");
    all("HoD Tools（Mod Loader）", "HoD Tools（PC）／OpenHoD Settings（Android）");
    return out;
  }
  // The app's second icon has this name in every language, and on its page the button is called Mods.
  const bool mods = m == Msg::kChapterMissing || m == Msg::kChapterMissingStarted || m == Msg::kNextChapterMissing || m == Msg::kCharNoId;
  all("HoD Tools (Mod Loader)", mods ? "OpenHoD Settings (Mods)" : "OpenHoD Settings");
  all("HoD Tools（Mod Loader）", mods ? "OpenHoD Settings（Mods）" : "OpenHoD Settings");
  all("HoD Tools", "OpenHoD Settings");
  return out;
}

std::string In(int lang, Msg m, std::initializer_list<std::string_view> args) {
#if defined(__ANDROID__)
  const std::string text = OnPhone(lang, m);   // (before the names are filled in)
#else
  const std::string_view text = Raw(m, lang);
#endif
  std::string out;
  for (const char* p = text.data(); *p; ++p) {
    if (*p == '{' && p[1] >= '0' && p[1] <= '9' && p[2] == '}') {
      const size_t i = static_cast<size_t>(p[1] - '0');
      if (i < args.size()) out += args.begin()[i];
      p += 2;
    } else {
      out += *p;
    }
  }
  return out;
}

std::string Say(Msg m, std::initializer_list<std::string_view> args) { return In(Language(), m, args); }

}  // namespace hod::texts
