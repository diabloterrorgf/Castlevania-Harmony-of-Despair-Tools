// OpenHoD: player modules by UUID (modules.h).
#include "modules.h"

#include <iterator>
#include <map>

namespace hod::chars::modules {

std::string Tag(const Uuid& u) {
  static const char kHex[] = "0123456789ABCDEF";
  std::string t;
  for (int i = 0; i < 4; ++i) {
    t += kHex[u.b[i] >> 4];
    t += kHex[u.b[i] & 15];
  }
  return t;
}

Names NamesOf(const Uuid& u) {
  Names n;
  n.tag = Tag(u);
  n.body = "data/opd/player/c/p_c" + n.tag + ".opd";
  n.bank_en = "\\data\\sound\\VX_C" + n.tag;
  n.bank_ja = "\\data\\sound\\VXJ_C" + n.tag;
  n.cue_prefix = "VX_C" + n.tag;
  return n;
}

std::string CueOf(const Names& n, const std::string& template_cue) {
  const size_t first = template_cue.find('_');
  const size_t second = first == std::string::npos ? std::string::npos : template_cue.find('_', first + 1);
  if (second == std::string::npos) return n.cue_prefix + "_" + template_cue;
  return n.cue_prefix + template_cue.substr(second);
}

std::set<Uuid> TagClashes(const std::vector<Uuid>& in) {
  std::map<std::string, Uuid> first;
  std::set<Uuid> out;
  for (const Uuid& u : in) {
    const auto [it, added] = first.emplace(Tag(u), u);
    if (!added && !(it->second == u)) out.insert(u);
  }
  return out;
}

namespace {

std::string Lower(std::string s) {
  for (char& c : s) c = c >= 'A' && c <= 'Z' ? static_cast<char>(c + 32) : c;
  return s;
}

std::string FileOf(const std::string& path) {
  const size_t cut = path.find_last_of("/\\:");
  return Lower(cut == std::string::npos ? path : path.substr(cut + 1));
}

}  // namespace

bool Answerable(Entry e, uint32_t word0, uint32_t word1) {
  if (e != Entry::kBody152 && e != Entry::kBank274 && e != Entry::kCue276 && e != Entry::kRule283) return true;
  const bool li_r3 = (word0 >> 16) == 0x3860, blr = word1 == 0x4E800020;
  return !(li_r3 && blr);
}

void Host::Reset() {
  std::lock_guard lock(mu_);
  images_.clear();
  handles_.clear();
  refs_.clear();
  live_.clear();
  bound_.clear();
  pending_ = 0;
  texts_.clear();
  values_.clear();
  for (auto& p : ports_) p = PortImage{};
}

PortImage Host::Port(int tmpl) const {
  std::lock_guard lock(mu_);
  return tmpl >= 0 && tmpl < kPortTemplates ? ports_[tmpl] : PortImage{};
}

bool Host::SetPort(int tmpl, const PortImage& f) {
  std::lock_guard lock(mu_);
  if (tmpl < 0 || tmpl >= kPortTemplates || (ports_[tmpl].img && ports_[tmpl].img != f.img)) return false;
  ports_[tmpl] = f;
  return true;
}

void Host::DropPort(int tmpl, uint32_t img) {
  std::lock_guard lock(mu_);
  if (tmpl >= 0 && tmpl < kPortTemplates && ports_[tmpl].img == img) ports_[tmpl] = PortImage{};
}

void Host::AddImage(const Image& im) {
  std::lock_guard lock(mu_);
  Image i = im;
  i.file = Lower(i.file);
  for (auto& x : images_) {
    if (x.file == i.file) {
      x = i;
      return;
    }
  }
  images_.push_back(std::move(i));
}

const Image* Host::ImageOfPath(const std::string& path) const {
  const std::string f = FileOf(path);
  std::lock_guard lock(mu_);
  for (const auto& x : images_) {
    if (x.file == f) return &x;
  }
  return nullptr;
}

int Host::At(uint32_t addr) const {
  std::lock_guard lock(mu_);
  for (const auto& l : live_) {
    if (addr >= l.base && addr - l.base < l.size) return l.number;
  }
  return -1;
}

std::string Host::TemplateOf(int number) const {
  std::lock_guard lock(mu_);
  return number >= 0 && static_cast<size_t>(number) < images_.size() ? images_[number].tmpl : std::string();
}

bool Host::Loaded(uint32_t handle, const Image& im, uint32_t base, uint32_t size) {
  std::lock_guard lock(mu_);
  auto& h = handles_[handle];
  h.first = Lower(im.file);
  ++h.second;
  if (++refs_[h.first] != 1) return false;
  for (size_t i = 0; i < images_.size(); ++i) {
    if (images_[i].file == h.first) live_.push_back({static_cast<int>(i), base, size});
  }
  return true;
}

int Host::Unloaded(uint32_t handle, Image* out, uint32_t* size) {
  std::lock_guard lock(mu_);
  auto it = handles_.find(handle);
  if (it == handles_.end()) return -1;
  const std::string file = it->second.first;
  if (--it->second.second <= 0) handles_.erase(it);
  auto r = refs_.find(file);
  if (r == refs_.end() || --r->second > 0) return -1;
  refs_.erase(r);
  for (size_t i = 0; i < live_.size(); ++i) {
    const int number = live_[i].number;
    const Image& x = images_[number];
    if (x.file != file) continue;
    *out = x;
    out->base = live_[i].base;
    if (size) *size = live_[i].size;
    live_.erase(live_.begin() + static_cast<std::ptrdiff_t>(i));
    return number;
  }
  return -1;
}

int Host::Refs(const std::string& file) const {
  std::lock_guard lock(mu_);
  auto r = refs_.find(Lower(file));
  return r == refs_.end() ? 0 : r->second;
}

void Host::SetPending(uint32_t run) {
  std::lock_guard lock(mu_);
  pending_ = run;
}

void Host::Bind(uint32_t ctrl, uint32_t run) {
  if (!ctrl) return;
  std::lock_guard lock(mu_);
  bound_[ctrl] = run;
}

void Host::Unbind(uint32_t ctrl) {
  std::lock_guard lock(mu_);
  bound_.erase(ctrl);
}

bool Host::RunOf(uint32_t ctrl, uint32_t* run) const {
  std::lock_guard lock(mu_);
  auto it = bound_.find(ctrl);
  if (it != bound_.end()) {
    *run = it->second;
    return true;
  }
  if (pending_) {
    *run = pending_;
    return true;
  }
  return false;
}

bool Host::BoundOf(uint32_t ctrl, uint32_t* run) const {
  std::lock_guard lock(mu_);
  auto it = bound_.find(ctrl);
  if (it == bound_.end()) return false;
  *run = it->second;
  return true;
}

size_t Host::BoundCount() const {
  std::lock_guard lock(mu_);
  return bound_.size();
}

uint32_t Host::GuestText(const std::string& text, Alloc alloc, void* user,
                         void (*write)(uint32_t guest, const std::string& text, void* user)) {
  std::lock_guard lock(mu_);
  auto it = texts_.find(text);
  if (it != texts_.end()) return it->second;
  const uint32_t g = alloc(static_cast<uint32_t>(text.size() + 1), user);
  if (!g) return 0;
  write(g, text, user);
  texts_.emplace(text, g);
  return g;
}

void Host::SetHostValues(HostValues v) {
  std::lock_guard lock(mu_);
  values_ = std::move(v);
}

uint32_t Host::HostValue(uint32_t ctrl, std::string_view name, uint32_t fallback, UuidOfRun uuid_of) const {
  uint32_t run = 0;
  if (!ctrl || !RunOf(ctrl, &run) || !uuid_of) return fallback;
  Uuid u;
  if (!uuid_of(run, &u)) return fallback;  // (outside the lock: the character table has its own)
  std::lock_guard lock(mu_);
  const auto c = values_.find(u);
  if (c == values_.end()) return fallback;
  const auto v = c->second.find(name);
  return v == c->second.end() ? fallback : v->second;
}

// ---- E-3 ports ----

namespace ports_words {
#include "charmod_ports_words.inc"
}  // namespace ports_words

const PortDef* PortDefs(size_t* n) {
  *n = std::size(ports_words::kPortDefs);
  return ports_words::kPortDefs;
}

int PortTemplateIndex(const std::string& tmpl) {
  if (tmpl == "fuma") return kPort_fuma;
  if (tmpl == "shanoa") return kPort_shanoa;
  return -1;
}

namespace {

std::string HexWord(uint32_t v) {
  static const char kHex[] = "0123456789ABCDEF";
  std::string s = "0x";
  for (int i = 28; i >= 0; i -= 4) s += kHex[(v >> i) & 15];
  return s;
}

}  // namespace

bool CheckPort(const PortDef& d, uint32_t img, uint32_t (*read32)(uint32_t addr, void* user), void* user,
               PortImage* facts, std::string* why) {
  const std::string who = std::string(d.tmpl) + " " + d.name + " (rva " + HexWord(d.rva) + ")";
  if (!img || (img & 0xFFFF) || !read32) {
    *why = who + ": the image base " + HexWord(img) + " is not 64 KiB aligned";
    return false;
  }
  uint64_t sum = kPortSumStart;
  for (uint32_t i = 0, next = 0; i < d.count; ++i) {
    const uint32_t at = img + d.rva + 4 * i;
    const uint32_t got = read32(at, user);
    if (next == d.word_count || d.words[next].index != i) {
      sum = PortSum(sum, got);
      continue;
    }
    const PortWord& w = d.words[next++];
    bool ok = false;
    switch (w.kind) {
      case kPortImm:
        ok = (got >> 16) == (w.word >> 16);
        if (ok && facts->has_imm && facts->imm != (got & 0xFFFF)) {
          *why = who + ": the weapon compares at " + HexWord(at) + " hold " + std::to_string(got & 0xFFFF) +
                 ", another one " + std::to_string(facts->imm);
          return false;
        }
        if (ok) facts->has_imm = true, facts->imm = got & 0xFFFF;
        break;
      case kPortWord: {
        ok = got == w.word || got == w.alt;
        const bool li = got == w.alt;
        if (ok && facts->has_word && facts->wave_li != li) {
          *why = who + ": the template's word patches are made at some places only (" + HexWord(at) + ")";
          return false;
        }
        if (ok) {
          facts->has_word = true, facts->wave_li = li;
          facts->wave = li ? static_cast<int16_t>(w.alt & 0xFFFF) : 0;
        }
        break;
      }
      case kPortLis: {
        const uint32_t hi = ((w.word & 0xFFFF) - (d.plain_base >> 16) + (img >> 16)) & 0xFFFF;
        ok = (got & 0xFFFF0000) == (w.word & 0xFFFF0000) && (got & 0xFFFF) == hi;
        break;
      }
      default:
        break;
    }
    if (!ok) {
      *why = who + ": the image's word at " + HexWord(at) + " is " + HexWord(got) + ", not the plain module's " +
             HexWord(w.word);
      return false;
    }
  }
  if (sum != d.sum) {
    *why = who + ": the image's code is not the plain module's";
    return false;
  }
  facts->img = img;
  return true;
}

Host& GlobalHost() {
  static Host h;
  return h;
}

}  // namespace hod::chars::modules
