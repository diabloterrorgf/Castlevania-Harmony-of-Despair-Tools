// OpenHoD: looks for the game API (looks_api.h).
#include "looks_api.h"

#include <cstdio>
#include <string>
#include <utility>
#include <vector>

#include "../api/api_ext.h"
#include "looks.h"
#include "looks_picker.h"
#include "palette_game.h"

namespace hod::chars::looks {
namespace {

std::string Text(const Uuid& u) { return u.IsNil() ? std::string() : ids::Format(u); }

api::LookInfo Info(const Look& l) {
  api::LookInfo i;
  i.uuid = Text(l.uuid), i.character = Text(l.character), i.owner = Text(l.owner);
  i.name = l.name, i.names = l.names;
  i.sprite = l.sprite, i.base = l.base, i.package = l.package, i.body = l.body;
  if (!l.runtime) return i;
  // A custom palette: its colors and this PC's saved palette with them (the first, as the picker names it)
  i.custom = true;
  palette::Read([&](const palette::Set& set) {
    for (const palette::Palette& p : set.store.All())
      if (p.character == l.character && p.Content() == l.uuid) {
        i.palette = ids::Format(p.uuid);
        break;
      }
    const auto s = set.Content(l.uuid);
    if (!s) return;
    for (const auto& [at, c] : s->colors) {
      char rgb[8];
      std::snprintf(rgb, sizeof rgb, "#%02x%02x%02x", c.r, c.g, c.b);
      i.colors.push_back({at.first, at.second, rgb});
    }
  });
  return i;
}

std::vector<api::LookInfo> ApiList() {
  std::vector<api::LookInfo> out;
  const auto list = Installed();
  out.reserve(list->All().size());
  for (const Look& l : list->All()) out.push_back(Info(l));  // (the custom palettes come after the installed looks)
  return out;
}

bool ApiFind(const std::string& uuid, api::LookInfo* out) {
  Uuid u;
  const auto list = Installed();
  const Look* const l = ids::Parse(uuid, &u) ? list->Find(u) : nullptr;
  if (l) *out = Info(*l);
  return l != nullptr;
}

bool ApiPicker(uint32_t* entry, std::vector<std::string>* entries) {
  const picker::View v = picker::Current();
  if (!v.open) return false;
  *entry = v.index;
  entries->clear();
  for (const Uuid& u : v.entries)  // (a nil entry past the 8 colors is Custom, the last one: looks_picker.h)
    entries->push_back(u.IsNil() && entries->size() >= kColors ? std::string("custom") : Text(u));
  return true;
}

// (as Local, but for the installed test; a saved palette is chosen by its own UUID: the look it is now)
std::string ApiChosen(const std::string& character, int colour) {
  Uuid c, look;
  if (!ids::Parse(character, &c)) return {};
  if (HasOverride(&look)) return Text(look);
  look = Chosen(c, uint8_t(colour));
  if (!look.IsNil() && !Installed()->Find(c, look)) {
    Uuid content;
    palette::Read([&](const palette::Set& set) { content = set.ContentOf(c, look); });
    if (!content.IsNil()) return Text(content);
  }
  return Text(look);
}

std::string ApiStated(const std::string& character, int colour) {
  Uuid c;
  const auto l = ids::Parse(character, &c) ? Local(c, uint8_t(colour)) : nullptr;
  return l ? Text(l->uuid) : std::string();
}

std::string ApiMember(uint32_t member) { return Text(MemberLook(member)); }

bool ApiPlayer(uint32_t slot, api::LookInfo* out) {
  const auto l = PlayerLook(slot);
  if (l) *out = Info(*l);
  return l != nullptr;
}

const api::LooksSource kSource{&ApiList, &ApiFind, &ApiPicker, &ApiChosen, &ApiStated, &ApiMember, &ApiPlayer};

}  // namespace

void ArmApi() { api::SetLooksSource(&kSource); }

}  // namespace hod::chars::looks
