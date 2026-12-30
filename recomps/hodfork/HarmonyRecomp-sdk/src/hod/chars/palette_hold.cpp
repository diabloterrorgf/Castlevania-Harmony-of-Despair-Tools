// OpenHoD: custom palettes in the game: the one set of palettes under its lock, published as looks (palette_game.h). No SDK
// headers, so the picker's tests link it (src/hod/tests/test_char_select.cpp); the files in memory are palette_game.cpp's.
#include <memory>
#include <mutex>
#include <utility>

#include "palette_game.h"

namespace hod::chars::palette {
namespace {

std::mutex g_mu;  // the set and the installed looks
Set g_set;
std::shared_ptr<const looks::List> g_installed;

void Publish() {  // (g_mu held)
  looks::Publish(std::make_shared<const looks::List>(g_set.Looks(g_installed ? *g_installed : looks::List{})));
}

Uuid Translate(const Uuid& character, const Uuid& palette) {
  std::lock_guard<std::mutex> lock(g_mu);
  return g_set.ContentOf(character, palette);
}

}  // namespace

void Arm(std::shared_ptr<const looks::List> installed) {
  std::lock_guard<std::mutex> lock(g_mu);
  g_installed = std::move(installed);
  g_set.received.Clear();
  g_set.replay.reset();
  looks::SetTranslate(&Translate);
  Publish();
}

void Read(const std::function<void(const Set&)>& f) {
  std::lock_guard<std::mutex> lock(g_mu);
  f(g_set);
}

void Change(const std::function<void(Set&)>& f) {
  std::lock_guard<std::mutex> lock(g_mu);
  f(g_set);
  Publish();
}

void ChangeIf(const std::function<bool(Set&)>& f) {
  std::lock_guard<std::mutex> lock(g_mu);
  if (f(g_set)) Publish();
}

bool Save(Palette p) {
  bool ok = false;
  Change([&](Set& s) { ok = palette::Save(s, std::move(p)); });
  return ok;
}

bool Delete(const Uuid& palette) {
  bool ok = false;
  Change([&](Set& s) { ok = palette::Delete(s, palette); });
  return ok;
}

}  // namespace hod::chars::palette
