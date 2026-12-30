// openhod: the Mod Loader's Music box for a chapter above 32 (chapter_music.h).
#include "chapter_music.h"

#include <array>
#include <map>
#include <mutex>
#include <utility>

#include "../ids/json_min.h"
#include "../ids/registry.h"
#include "../musiczones.h"
#include "chapters.h"
#include "port_common.h"

namespace hod::chaptermusic {

namespace {

constexpr const char* kSlots[3] = {"stage", "boss", "extra"};  // (the order of the save's three BGM words)

std::mutex g_mu;
std::map<uint32_t, std::array<std::string, 3>> g_picks;  // by chapter number: the cue names ("": no choice)

// A chapter number as the tools write it, digits only; 0: not one.
uint32_t Number(std::string_view s) {
  if (s.empty() || s.size() > 8) return 0;
  uint32_t n = 0;
  for (const char c : s) {
    if (c < '0' || c > '9') return 0;
    n = n * 10 + uint32_t(c - '0');
  }
  return n;
}

}  // namespace

bool ValidCue(std::string_view s) {
  if (s.empty() || s.size() > 31) return false;
  for (const char c : s)
    if (!((c >= 'A' && c <= 'Z') || (c >= 'a' && c <= 'z') || (c >= '0' && c <= '9') || c == '_' || c == '-' || c == '.')) return false;
  return true;
}

bool SetText(std::string_view text, std::string* why) {
  std::map<uint32_t, std::array<std::string, 3>> picks;
  const bool ok = [&] {
    json::Value v;
    if (!json::Parse(text, &v, why)) return false;
    const json::Value* format = v.Get("format");
    if (!format || format->type != json::Value::Type::Number || format->number != kFormat) {
      *why = "not format 1";
      return false;
    }
    const json::Value* chapters = v.Get("chapters");
    if (!chapters || !chapters->IsObject()) {
      *why = "no \"chapters\"";
      return false;
    }
    for (const auto& [name, slots] : chapters->fields) {
      const uint32_t c = Number(name);
      if (c <= chapters::kStock || c > chapters::kMax || !slots.IsObject()) continue;
      std::array<std::string, 3> cues;
      for (uint32_t i = 0; i < 3; ++i)
        if (std::string cue = slots.Str(kSlots[i]); ValidCue(cue)) cues[i] = std::move(cue);
      if (cues[0].empty() && cues[1].empty() && cues[2].empty()) picks.erase(c);
      else picks[c] = std::move(cues);
    }
    return true;
  }();
  std::lock_guard<std::mutex> lock(g_mu);
  g_picks = std::move(picks);
  return ok;
}

size_t Count() {
  std::lock_guard<std::mutex> lock(g_mu);
  size_t n = 0;
  for (const auto& [c, cues] : g_picks)
    for (const auto& cue : cues) n += !cue.empty();
  return n;
}

void Read(const std::filesystem::path& content) {
  {
    std::lock_guard<std::mutex> lock(g_mu);
    g_picks.clear();
  }
  const auto file = content.parent_path().parent_path().parent_path() / "hodmods" / "_chapters" / "music.json";
  std::error_code ec;
  if (!std::filesystem::exists(file, ec)) return;  // (none chosen)
  std::string text, why = "the file can't be opened";
  if (!ids::ReadTextFile(file, &text) || !SetText(text, &why)) {
    PORT_LOG("openhod: chapter music: music.json can't be read (%s): no choices of the Mod Loader", why.c_str());
    return;
  }
  PORT_LOG("openhod: chapter music: music.json read: %zu choice(s) for chapters above 32", Count());
}

uint32_t StageKey(uint8_t* base, uint32_t model, uint32_t off) {
  uint32_t c, slot;
  if (!chapters::Locate(chapters::Field::Bgm, off, &c, &slot)) return chapters::Load32(base, model, chapters::Field::Bgm, off);
  std::string cue;
  {
    std::lock_guard<std::mutex> lock(g_mu);
    if (const auto it = g_picks.find(c); it != g_picks.end()) cue = it->second[slot];
  }
  if (cue.empty()) return chapters::Load32(base, model, chapters::Field::Bgm, off);
  const uint32_t key = musiczones::CueKey(cue.c_str());
  // (without a manager the stage start plays nothing at all)
  if (const uint32_t m = port::L32(base, kMusicManager); m && musiczones::TrackOf(base, m, key) < 0) {
    PORT_LOG("openhod: chapter music: chapter %u: the %s music %s is not in the game: the level's own", c, kSlots[slot], cue.c_str());
    return 0;
  }
  PORT_LOG("openhod: chapter music: chapter %u: the %s music is %s, chosen in the Mod Loader", c, kSlots[slot], cue.c_str());
  return key;
}

}  // namespace hod::chaptermusic
