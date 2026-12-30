// openhod: the row "Output device" of the game's Sound Settings (sound_page.h).
#include "sound_page.h"

#include <algorithm>
#include <iterator>

#include "hod/texts.h"

namespace harmony::sound {

namespace {

using hod::texts::Msg;
using hod::texts::Say;

// The letters of a UTF-8 text, each with its bytes. A broken byte is a letter of its own that no font has.
template <class F>
void EachLetter(const std::string& s, F f) {
  for (size_t i = 0; i < s.size();) {
    const auto c = static_cast<unsigned char>(s[i]);
    size_t n = c < 0x80 ? 1 : c >= 0xF0 ? 4 : c >= 0xE0 ? 3 : c >= 0xC0 ? 2 : 0;
    char32_t code = n == 1 ? c : n ? c & (0x7Fu >> n) : 0;
    for (size_t k = 1; k < n; ++k) {
      if (i + k >= s.size() || (static_cast<unsigned char>(s[i + k]) & 0xC0) != 0x80) {
        n = 0;
        break;
      }
      code = code << 6 | (static_cast<unsigned char>(s[i + k]) & 0x3F);
    }
    if (!n) n = 1, code = 0;
    f(code, s.substr(i, n));
    i += n;
  }
}

bool Balanced(const std::string& s) {
  int open = 0;
  for (const char c : s) {
    open += c == '(' ? 1 : c == ')' ? -1 : 0;
    if (open < 0) return false;
  }
  return open == 0;
}

// The name with only letters the fonts have; empty when no two letters or digits are left.
std::string Clean(const std::string& name, const Fonts& fonts) {
  std::string out;
  size_t kept = 0;
  bool lost = false;
  EachLetter(name, [&](char32_t code, const std::string& bytes) {
    const bool space = code == ' ' || code == 0xA0 || code == '\t';
    if (space) {
      if (!out.empty() && out.back() != ' ' && out.back() != '(') out += ' ';
    } else if (code > ' ' && code != 0x7F && fonts.has(code)) {
      if (code == ')' && !out.empty() && out.back() == '(') {  // (what was inside is gone)
        out.pop_back();
        return;
      }
      if (code == ')' && !out.empty() && out.back() == ' ') out.pop_back();
      out += bytes;
      if (code > 0x7F || (code >= '0' && code <= '9') || (code >= 'A' && code <= 'Z') || (code >= 'a' && code <= 'z')) ++kept;
    } else {
      lost = true;
    }
  });
  while (!out.empty() && out.back() == ' ') out.pop_back();
  // "(Realtek(R) Audio)" alone, its first word lost: without the brackets around all of it
  if (lost && out.size() > 2 && out.front() == '(' && out.back() == ')' && Balanced(out.substr(1, out.size() - 2)))
    out = out.substr(1, out.size() - 2);
  return kept >= 2 ? out : std::string();
}

std::string Unlike(const std::string& name, const std::vector<std::string>& used) {
  std::string out = name;
  for (int n = 2; std::find(used.begin(), used.end(), out) != used.end(); ++n) out = name + " (" + std::to_string(n) + ")";
  return out;
}

const Device* Find(const Now& now) {
  for (const Device& d : now.devices)
    if (d.id == now.chosen.id) return &d;
  return nullptr;
}

// The name cut to the room.
std::string Fit(const std::string& name, const Fonts& fonts) {
  if (fonts.width(name) <= fonts.room) return name;
  std::vector<std::string> letters;
  EachLetter(name, [&](char32_t, const std::string& bytes) { letters.push_back(bytes); });
  std::string text;
  do {
    letters.pop_back();
    while (!letters.empty() && letters.back() == " ") letters.pop_back();
    text.clear();
    for (const std::string& l : letters) text += l;
    text += "...";
  } while (!letters.empty() && fonts.width(text) > fonts.room);
  return text;
}

}  // namespace

std::vector<std::string> Names(const std::vector<Device>& devices, const Fonts& fonts) {
  std::vector<std::string> out;
  for (const Device& d : devices) {
    std::string name = Clean(d.name, fonts);
    if (name.empty()) name = Say(Msg::kSoundDeviceNumber, {std::to_string(out.size() + 1)});
    out.push_back(Unlike(name, out));
  }
  return out;
}

Now Asked(Now now, const std::string& value) {
  if (value.empty() || value == "default") {
    now.chosen = {};
    now.state = State::kDefault;
    return now;
  }
  for (const Device& d : now.devices) {
    if ((d.id == value || d.name == value) && d.id != now.chosen.id) {
      now.chosen = d;
      now.state = State::kChosen;
      break;
    }
  }
  return now;
}

Texts View(const Now& now, const Fonts& fonts) {
  Texts t;
  const bool is_default = now.chosen.id.empty();
  std::string name;
  if (is_default) {
    name = Say(Msg::kSoundDefault);
  } else if (const Device* d = Find(now)) {
    name = Names(now.devices, fonts)[static_cast<size_t>(d - now.devices.data())];
  } else {
    name = Clean(now.chosen.name, fonts);
    if (name.empty()) name = Say(Msg::kSoundDeviceUnknown);
  }
  t.label = Say(Msg::kSoundDevice);
  t.fixed = now.fixed;
  t.out = now.state == State::kMissing || now.state == State::kFailed;
  t.value = Fit(name, fonts);
  if (now.state == State::kMissing) {
    t.help = Say(Msg::kSoundDeviceGoneHelp);
  } else if (now.state == State::kFailed) {
    t.help = Say(Msg::kSoundDeviceFailedHelp);
  } else if (now.fixed) {
    t.help = Say(Msg::kSoundDeviceFixedHelp);
  } else if (!is_default && t.value != name) {
    t.help = name;  // (cut in the row: whole here)
  } else {
    t.help = Say(Msg::kSoundDeviceHelp);
  }
  return t;
}

bool Step(const Now& now, int dir, std::string* value) {
  if (now.fixed || dir == 0) return false;
  std::vector<std::string> ids = {""};
  for (const Device& d : now.devices) ids.push_back(d.id);
  auto at = std::find(ids.begin(), ids.end(), now.chosen.id);
  if (at == ids.end()) {
    ids.push_back(now.chosen.id);
    at = ids.end() - 1;
  }
  const int n = static_cast<int>(ids.size());
  if (n < 2) return false;
  const int i = static_cast<int>(at - ids.begin());
  *value = ids[static_cast<size_t>((i + (dir > 0 ? 1 : n - 1)) % n)];
  return true;
}

namespace {
struct Voices {
  const char* value;
  Msg name, help;
};
constexpr Voices kVoices[] = {{"default", Msg::kVoicesDefault, Msg::kVoicesDefaultHelp},
                              {"local", Msg::kVoicesLocal, Msg::kVoicesLocalHelp},
                              {"everywhere", Msg::kVoicesEverywhere, Msg::kVoicesEverywhereHelp}};
constexpr int kVoicesCount = static_cast<int>(std::size(kVoices));
int VoicesAt(const std::string& value) {
  for (int i = 0; i < kVoicesCount; ++i)
    if (value == kVoices[i].value) return i;
  return 0;
}
}  // namespace

Texts VoicesView(const std::string& value, bool fixed) {
  const Voices& v = kVoices[VoicesAt(value)];
  return {Say(Msg::kVoices), Say(v.name), Say(v.help), fixed};
}

bool VoicesStep(const std::string& value, bool fixed, int dir, std::string* next) {
  if (fixed || dir == 0) return false;
  *next = kVoices[(VoicesAt(value) + (dir > 0 ? 1 : kVoicesCount - 1)) % kVoicesCount].value;
  return true;
}

}  // namespace harmony::sound
