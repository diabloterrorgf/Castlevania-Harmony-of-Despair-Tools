// OpenHoD: the item table of format 2 mods (itemtable.h).
#include "itemtable.h"

#include <algorithm>
#include <atomic>
#include <map>
#include <set>
#include <string_view>
#include <tuple>

#include "../ids/json_min.h"
#include "../platform/atomic_shared.h"

namespace hod::items {

using ids::Uuid;
namespace json = hod::json;

namespace {

std::string N(uint32_t n) { return std::to_string(n); }

// A whole number in [lo, hi] from a JSON number.
bool Whole(const json::Value* v, uint32_t lo, uint32_t hi, uint32_t* out) {
  if (!v || v->type != json::Value::Type::Number) return false;
  const double d = v->number;
  if (d < lo || d > hi || d != static_cast<double>(static_cast<uint64_t>(d))) return false;
  *out = static_cast<uint32_t>(d);
  return true;
}

bool UuidOf(const json::Value* v, Uuid* out) {
  return v && v->IsString() && ids::Parse(v->text, out) && !out->IsNil();
}

// Logs every key of `v` that is not in `known`.
void Unknown(const json::Value& v, std::initializer_list<std::string_view> known, const std::string& where,
             std::vector<std::string>* log) {
  for (const auto& [k, f] : v.fields) {
    bool ok = false;
    for (auto n : known) ok = ok || n == k;
    if (!ok) log->push_back(where + ": unknown key \"" + k + "\" ignored");
  }
}

// A path under a folder: relative, '/' only, no empty, "." or ".." part, no drive colon.
bool SafeRel(const std::string& s) {
  if (s.empty() || s[0] == '/' || s.find('\\') != std::string::npos || s.find(':') != std::string::npos) return false;
  size_t i = 0;
  while (i <= s.size()) {
    size_t e = s.find('/', i);
    if (e == std::string::npos) e = s.size();
    const std::string part = s.substr(i, e - i);
    if (part.empty() || part == "." || part == "..") return false;
    i = e + 1;
  }
  return true;
}
bool EndsWith(const std::string& s, std::string_view suffix) {
  return s.size() >= suffix.size() && std::string_view(s).substr(s.size() - suffix.size()) == suffix;
}

bool ReadAdds(const json::Value* a, const std::string& where, std::vector<AddDecl>* out,
              std::vector<std::string>* log) {
  if (!a || !a->IsArray()) return false;
  for (size_t i = 0; i < a->items.size(); ++i) {
    const json::Value& e = a->items[i];
    const std::string w = where + "[" + N(uint32_t(i + 1)) + "]";
    AddDecl d;
    if (!e.IsObject() || !UuidOf(e.Get("uuid"), &d.uuid) || !Whole(e.Get("chance"), 1, kMaxChance, &d.chance)) {
      log->push_back(w + " refused (needs a uuid and a chance from 1 to 10000)");
      continue;
    }
    Unknown(e, {"uuid", "chance"}, w, log);
    out->push_back(d);
  }
  return true;
}

}  // namespace

PackageItems ReadItems(uint32_t package, const std::string& folder, const std::string* text) {
  PackageItems p;
  p.package = package;
  p.folder = folder;
  if (!text) return p;
  const std::string file = "openhod_items.json";
  json::Value v;
  std::string err;
  if (!json::Parse(*text, &v, &err) || !v.IsObject()) {
    p.log.push_back(file + " can't be read (" + (err.empty() ? std::string("not an object") : err) + "): not used");
    return p;
  }
  const json::Value* ver = v.Get("version");
  if (!ver || ver->type != json::Value::Type::Number || ver->number != 1) {
    p.log.push_back(file + " is not version 1: not used");
    return p;
  }
  p.on = true;
  Unknown(v, {"version", "icon_pages", "items", "chests", "drops"}, file, &p.log);

  if (const json::Value* a = v.Get("icon_pages")) {
    if (!a->IsArray()) {
      p.log.push_back(file + ": \"icon_pages\" is not a list: none used");
    } else {
      for (size_t i = 0; i < a->items.size(); ++i) {
        const json::Value& e = a->items[i];
        if (e.IsString() && SafeRel(e.text) && EndsWith(e.text, ".dds") && e.text.rfind("data/menu/ohicon/", 0) == 0) {
          p.icon_pages.push_back(e.text);
        } else {
          p.icon_pages.emplace_back();
          p.log.push_back(file + ": icon_pages entry " + N(uint32_t(i + 1)) + " refused (not a data/menu/ohicon/ .dds path)");
        }
      }
    }
  }

  if (const json::Value* a = v.Get("items")) {
    if (!a->IsArray()) {
      p.log.push_back(file + ": \"items\" is not a list: none used");
    } else {
      std::set<Uuid> seen;
      for (size_t i = 0; i < a->items.size(); ++i) {
        const json::Value& e = a->items[i];
        const std::string w = file + ": items entry " + N(uint32_t(i + 1));
        ItemDecl d;
        if (!e.IsObject() || !UuidOf(e.Get("uuid"), &d.uuid)) {
          p.log.push_back(w + " refused (no valid \"uuid\")");
          continue;
        }
        if (!seen.insert(d.uuid).second) {
          p.log.push_back(w + " refused (its uuid is listed twice: the first kept)");
          continue;
        }
        Unknown(e, {"uuid", "icon", "weapon_art"}, w, &p.log);
        bool bad = false;
        if (const json::Value* ic = e.Get("icon")) {
          if (!ic->IsObject()) {
            bad = true;
          } else if (ic->Get("like")) {
            Unknown(*ic, {"like"}, w + " icon", &p.log);
            d.icon = ItemDecl::Icon::kLike;
            bad = !UuidOf(ic->Get("like"), &d.icon_like);
          } else {
            Unknown(*ic, {"page", "cell"}, w + " icon", &p.log);
            d.icon = ItemDecl::Icon::kCell;
            const uint32_t pages = static_cast<uint32_t>(p.icon_pages.size());
            bad = !pages || !Whole(ic->Get("page"), 0, pages - 1, &d.page) || p.icon_pages[d.page].empty() ||
                  !Whole(ic->Get("cell"), 0, kMaxCell, &d.cell);
          }
          if (bad) {
            p.log.push_back(w + " refused (bad \"icon\")");
            continue;
          }
        }
        if (const json::Value* art = e.Get("weapon_art")) {
          if (!art->IsObject()) {
            bad = true;
          } else if (art->Get("like")) {
            Unknown(*art, {"like"}, w + " weapon_art", &p.log);
            d.art = ItemDecl::Art::kLike;
            bad = !UuidOf(art->Get("like"), &d.art_like);
          } else {
            Unknown(*art, {"files"}, w + " weapon_art", &p.log);
            d.art = ItemDecl::Art::kFiles;
            const json::Value* f = art->Get("files");
            bad = !f || !f->IsArray() || f->items.empty() || f->items.size() > kMaxWeaponFiles;
            for (size_t k = 0; !bad && k < f->items.size(); ++k) {
              const json::Value& s = f->items[k];
              bad = !s.IsString() || !SafeRel(s.text) || !EndsWith(s.text, ".opd");
              if (!bad) d.files.push_back(s.text);
            }
          }
          if (bad) {
            p.log.push_back(w + " refused (bad \"weapon_art\")");
            continue;
          }
        }
        if (d.icon == ItemDecl::Icon::kNone && d.art == ItemDecl::Art::kNone) {
          p.log.push_back(w + " refused (neither icon nor weapon_art)");
          continue;
        }
        p.items.push_back(std::move(d));
      }
    }
  }

  if (const json::Value* a = v.Get("chests")) {
    if (!a->IsArray()) {
      p.log.push_back(file + ": \"chests\" is not a list: none used");
    } else {
      for (size_t i = 0; i < a->items.size(); ++i) {
        const json::Value& e = a->items[i];
        const std::string w = file + ": chests entry " + N(uint32_t(i + 1));
        ChestDecl c;
        const json::Value* hard = e.IsObject() ? e.Get("hard") : nullptr;
        if (!e.IsObject() || e.Str("stage").empty() || !hard || hard->type != json::Value::Type::Bool ||
            !Whole(e.Get("style"), 0, 255, &c.style) || !Whole(e.Get("x"), 0, 0xFFFF, &c.x) ||
            !Whole(e.Get("y"), 0, 0xFFFF, &c.y)) {
          p.log.push_back(w + " refused (needs stage, hard, style 0-255, x and y 0-65535)");
          continue;
        }
        c.stage = e.Str("stage");
        c.hard = hard->boolean;
        Unknown(e, {"stage", "hard", "style", "x", "y", "add", "remove"}, w, &p.log);
        if (const json::Value* ad = e.Get("add")) {
          if (!ReadAdds(ad, w + " add", &c.add, &p.log)) p.log.push_back(w + ": \"add\" is not a list: ignored");
        }
        if (const json::Value* rm = e.Get("remove")) {
          if (!rm->IsArray()) {
            p.log.push_back(w + ": \"remove\" is not a list: ignored");
          } else {
            for (size_t k = 0; k < rm->items.size(); ++k) {
              Uuid u;
              if (UuidOf(&rm->items[k], &u))
                c.remove.push_back(u);
              else
                p.log.push_back(w + " remove entry " + N(uint32_t(k + 1)) + " refused (not a uuid)");
            }
          }
        }
        if (c.add.empty() && c.remove.empty()) {
          p.log.push_back(w + " refused (nothing to add or remove)");
          continue;
        }
        p.chests.push_back(std::move(c));
      }
    }
  }

  if (const json::Value* a = v.Get("drops")) {
    if (!a->IsArray()) {
      p.log.push_back(file + ": \"drops\" is not a list: none used");
    } else {
      for (size_t i = 0; i < a->items.size(); ++i) {
        const json::Value& e = a->items[i];
        const std::string w = file + ": drops entry " + N(uint32_t(i + 1));
        DropDecl d;
        if (!e.IsObject() || !UuidOf(e.Get("enemy"), &d.enemy) || e.Str("record").empty()) {
          p.log.push_back(w + " refused (needs an enemy uuid and a record name)");
          continue;
        }
        d.record = e.Str("record");
        Unknown(e, {"enemy", "record", "add"}, w, &p.log);
        ReadAdds(e.Get("add"), w + " add", &d.add, &p.log);
        if (d.add.empty()) {
          p.log.push_back(w + " refused (nothing to add)");
          continue;
        }
        p.drops.push_back(std::move(d));
      }
    }
  }
  return p;
}

// ---- the table ----

IconAnswer Table::IconOf(uint32_t id) const {
  auto it = std::lower_bound(items_.begin(), items_.end(), id,
                             [](const auto& a, uint32_t b) { return a.first < b; });
  return it != items_.end() && it->first == id ? it->second.icon : IconAnswer{};
}

ArtAnswer Table::WeaponArtOf(uint32_t id) const {
  auto it = std::lower_bound(items_.begin(), items_.end(), id,
                             [](const auto& a, uint32_t b) { return a.first < b; });
  return it != items_.end() && it->first == id ? it->second.art : ArtAnswer{};
}

const Chest* Table::ChestAt(const std::string& stage, bool hard, uint32_t style, uint32_t x, uint32_t y) const {
  for (const Chest& c : chests_)
    if (c.stage == stage && c.hard == hard && c.style == style && c.x == x && c.y == y) return &c;
  return nullptr;
}

const Drop* Table::DropFor(const std::string& record) const {
  for (const Drop& d : drops_)
    if (d.record == record) return &d;
  return nullptr;
}

std::shared_ptr<const Table> Build(const std::vector<PackageItems>& in, const ids::Table& ids) {
  auto t = std::make_shared<Table>();
  std::vector<const PackageItems*> pk;
  for (const auto& p : in) pk.push_back(&p);
  std::stable_sort(pk.begin(), pk.end(), [](auto* a, auto* b) { return a->package < b->package; });
  auto say = [&](const PackageItems& p, const std::string& s) {
    t->log_.push_back("hoditems: package " + N(p.package) + " (" + p.folder + "): " + s);
  };

  // what each package's own file said, for the "like" step
  struct Raw {
    const PackageItems* pk;
    const ItemDecl* d;
    uint32_t id;
    uint32_t page_base;
  };
  std::map<uint32_t, Raw> raw;  // by item id; the first listing of an id kept
  uint32_t base = 0;
  for (const PackageItems* p : pk) {
    for (const auto& line : p->log) t->log_.push_back("hoditems: package " + N(p->package) + " (" + p->folder + "): " + line);
    if (!p->on) continue;
    const uint32_t this_base = base;
    for (const auto& path : p->icon_pages) t->pages_.push_back({p->package, p->folder, path});
    base += static_cast<uint32_t>(p->icon_pages.size());
    for (const ItemDecl& d : p->items) {
      uint32_t id;
      if (!ids.IndexOf(ids::Kind::Item, d.uuid, &id)) {
        say(*p, "item " + ids::Format(d.uuid) + " is not loaded this run: its icon and art entry is not used");
        continue;
      }
      if (!raw.emplace(id, Raw{p, &d, id, this_base}).second) {
        say(*p, "item " + ids::Format(d.uuid) + " (id " + N(id) + ") is already in an earlier package's file: the first kept");
      }
    }
  }

  for (const auto& [id, r] : raw) {
    const ItemDecl& d = *r.d;
    Table::Entry e;
    bool keep = true;
    if (d.icon == ItemDecl::Icon::kCell) {
      e.icon = {IconAnswer::Kind::kCell, r.page_base + d.page, d.cell, 0};
    } else if (d.icon == ItemDecl::Icon::kLike) {
      uint32_t to = 0;
      if (!ids.IndexOf(ids::Kind::Item, d.icon_like, &to)) {
        say(*r.pk, "item id " + N(id) + ": icon \"like\" " + ids::Format(d.icon_like) + " is not loaded: no icon entry");
      } else if (to == id) {
        say(*r.pk, "item id " + N(id) + ": icon \"like\" is the item itself: no icon entry");
      } else {
        auto at = raw.find(to);
        if (at != raw.end() && at->second.d->icon == ItemDecl::Icon::kLike) {
          say(*r.pk, "item id " + N(id) + ": icon \"like\" item " + N(to) + " is itself a \"like\" (one step only): no icon entry");
        } else if (at != raw.end() && at->second.d->icon == ItemDecl::Icon::kCell) {
          e.icon = {IconAnswer::Kind::kCell, at->second.page_base + at->second.d->page, at->second.d->cell, 0};
        } else {
          e.icon = {IconAnswer::Kind::kLike, 0, 0, to};
        }
      }
    }
    if (d.art == ItemDecl::Art::kFiles) {
      e.art.kind = ArtAnswer::Kind::kFiles;
      e.art.package = r.pk->package;
      e.art.files = d.files;
    } else if (d.art == ItemDecl::Art::kLike) {
      uint32_t to = 0;
      if (!ids.IndexOf(ids::Kind::Item, d.art_like, &to)) {
        say(*r.pk, "item id " + N(id) + ": weapon_art \"like\" " + ids::Format(d.art_like) + " is not loaded: no art entry");
      } else if (to == id) {
        say(*r.pk, "item id " + N(id) + ": weapon_art \"like\" is the item itself: no art entry");
      } else {
        auto at = raw.find(to);
        if (at != raw.end() && at->second.d->art == ItemDecl::Art::kLike) {
          say(*r.pk, "item id " + N(id) + ": weapon_art \"like\" item " + N(to) + " is itself a \"like\" (one step only): no art entry");
        } else if (at != raw.end() && at->second.d->art == ItemDecl::Art::kFiles) {
          e.art.kind = ArtAnswer::Kind::kFiles;
          e.art.package = at->second.pk->package;
          e.art.files = at->second.d->files;
        } else {
          e.art.kind = ArtAnswer::Kind::kLike;
          e.art.like_id = to;
        }
      }
    }
    keep = e.icon.kind != IconAnswer::Kind::kNone || e.art.kind != ArtAnswer::Kind::kNone;
    if (keep) t->items_.emplace_back(id, std::move(e));  // (raw is a map: ids come in order)
  }

  // chests and drops: an unresolved item is left out of its list; an entry left empty is dropped
  auto picks = [&](const PackageItems& p, const std::vector<AddDecl>& adds, const std::string& what,
                   std::vector<Pick>* out) {
    for (const AddDecl& a : adds) {
      uint32_t id;
      if (ids.IndexOf(ids::Kind::Item, a.uuid, &id))
        out->push_back({id, a.chance});
      else
        say(p, what + ": item " + ids::Format(a.uuid) + " is not loaded this run: left out");
    }
  };
  std::map<std::tuple<std::string, bool, uint32_t, uint32_t, uint32_t>, size_t> chest_at;  // place -> in chests_
  std::map<std::string, size_t> drop_at;                                                   // record -> in drops_
  for (const PackageItems* p : pk) {
    if (!p->on) continue;
    for (const ChestDecl& c : p->chests) {
      const std::string what = "chest " + c.stage + " (" + N(c.x) + "," + N(c.y) + ")";
      Chest r;
      r.stage = c.stage;
      r.hard = c.hard;
      r.style = c.style;
      r.x = c.x;
      r.y = c.y;
      picks(*p, c.add, what, &r.add);
      for (const Uuid& u : c.remove) {
        uint32_t id;
        if (ids.IndexOf(ids::Kind::Item, u, &id))
          r.remove.push_back(id);
        else
          say(*p, what + ": removed item " + ids::Format(u) + " is not a known item: left out");
      }
      if (r.add.empty() && r.remove.empty()) continue;
      const auto [at, fresh] = chest_at.try_emplace({r.stage, r.hard, r.style, r.x, r.y}, t->chests_.size());
      if (fresh) {
        t->chests_.push_back(std::move(r));
      } else {
        Chest& same = t->chests_[at->second];
        same.add.insert(same.add.end(), r.add.begin(), r.add.end());
        same.remove.insert(same.remove.end(), r.remove.begin(), r.remove.end());
      }
    }
    for (const DropDecl& d : p->drops) {
      Drop r;
      r.record = d.record;
      picks(*p, d.add, "drop " + d.record, &r.add);
      if (r.add.empty()) continue;
      const auto [at, fresh] = drop_at.try_emplace(r.record, t->drops_.size());
      if (fresh) {
        t->drops_.push_back(std::move(r));
      } else {
        Drop& same = t->drops_[at->second];
        same.add.insert(same.add.end(), r.add.begin(), r.add.end());
      }
    }
  }
  return t;
}

namespace {
platform::AtomicShared<const Table> g_current;
}

void Publish(std::shared_ptr<const Table> t) {
  const bool any = t && t->ItemCount() != 0;
  g_current.store(std::move(t), std::memory_order_release);
  g_any_listed.store(any, std::memory_order_release);
}

std::shared_ptr<const Table> Current() {
  auto t = g_current.load(std::memory_order_acquire);
  if (t) return t;
  static const std::shared_ptr<const Table> empty = std::make_shared<const Table>();
  return empty;
}

}  // namespace hod::items
