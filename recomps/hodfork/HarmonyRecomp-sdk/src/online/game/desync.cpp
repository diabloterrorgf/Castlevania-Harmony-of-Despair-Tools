// OpenHoD online: R1 step 1, the desync fingerprint: wire and checker (desync.h).
#include "desync.h"

#include <algorithm>
#include <cmath>
#include <cstring>
#include <format>

namespace online::game::desync {
namespace {

struct Writer {
  std::vector<uint8_t> out;
  void U8(uint8_t v) { out.push_back(v); }
  void U16(uint16_t v) {
    U8(static_cast<uint8_t>(v));
    U8(static_cast<uint8_t>(v >> 8));
  }
  void U32(uint32_t v) {
    U16(static_cast<uint16_t>(v));
    U16(static_cast<uint16_t>(v >> 16));
  }
  void U64(uint64_t v) {
    U32(static_cast<uint32_t>(v));
    U32(static_cast<uint32_t>(v >> 32));
  }
  void F32(float f) {
    uint32_t v;
    std::memcpy(&v, &f, 4);
    U32(v);
  }
};

struct Reader {
  const uint8_t* p;
  size_t n;
  bool ok = true;
  bool Need(size_t k) {
    if (!ok || n < k) ok = false;
    return ok;
  }
  uint8_t U8() {
    if (!Need(1)) return 0;
    --n;
    return *p++;
  }
  uint16_t U16() {
    const uint16_t lo = U8();
    return static_cast<uint16_t>(lo | (U8() << 8));
  }
  uint32_t U32() {
    const uint32_t lo = U16();
    return lo | (static_cast<uint32_t>(U16()) << 16);
  }
  uint64_t U64() {
    const uint64_t lo = U32();
    return lo | (static_cast<uint64_t>(U32()) << 32);
  }
  float F32() {
    const uint32_t v = U32();
    float f;
    std::memcpy(&f, &v, 4);
    return f;
  }
};

const Enemy* FindEnemy(const Fingerprint& fp, uint16_t id) {
  auto it = std::lower_bound(fp.enemies.begin(), fp.enemies.end(), id,
                             [](const Enemy& e, uint16_t v) { return e.net_id < v; });
  return it != fp.enemies.end() && it->net_id == id ? &*it : nullptr;
}

bool SameState(const Enemy& a, const Enemy& b) {
  return a.cls == b.cls && a.gen == b.gen && a.alive == b.alive && a.active == b.active && a.pending == b.pending &&
         std::memcmp(&a.hp, &b.hp, 4) == 0;
}

// The wire's head and tail round `enemies` (and `gone`): fp's stage, players and whole-list figures.
std::vector<uint8_t> Message(const Fingerprint& fp, uint16_t seq, uint64_t hash, uint16_t total, Form form,
                             uint16_t lo, uint16_t hi, const Enemy* enemies, size_t n,
                             const std::vector<uint16_t>& gone) {
  Writer w;
  w.out.reserve(64 + 12 * (n + gone.size()));
  w.U8(kVersion);
  w.U8(kKindFp);
  w.U16(seq);
  w.U32(fp.frame);
  w.U32(fp.seed);
  w.U32(fp.chapter);
  w.U8(fp.difficulty);
  w.U64(hash);
  w.U16(total);
  w.U8(static_cast<uint8_t>(form));
  w.U16(lo);
  w.U16(hi);
  w.U16(static_cast<uint16_t>(n + gone.size()));
  size_t g = 0;
  for (size_t i = 0; i < n || g < gone.size();) {  // (one list sorted by net id)
    if (g < gone.size() && (i >= n || gone[g] < enemies[i].net_id)) {
      w.U16(gone[g++]);
      w.U32(0);
      w.U8(0);
      w.U8(8);
      w.F32(0.f);
      continue;
    }
    const Enemy& e = enemies[i++];
    w.U16(e.net_id);
    w.U32(e.cls);
    w.U8(e.gen);
    w.U8(static_cast<uint8_t>((e.alive ? 1 : 0) | (e.active ? 2 : 0) | (e.pending ? 4 : 0)));
    w.F32(e.hp);
  }
  const size_t np = std::min(fp.players.size(), kMaxPlayers);
  w.U8(static_cast<uint8_t>(np));
  for (size_t i = 0; i < np; ++i) {
    const Player& p = fp.players[i];
    w.U8(p.slot);
    w.U8(static_cast<uint8_t>((p.alive ? 1 : 0) | (p.local ? 2 : 0) | (p.moved ? 4 : 0)));
    w.F32(p.hp);
  }
  return std::move(w.out);
}

std::string Hp(float v) { return std::format("{:.1f}", v); }

}  // namespace

uint64_t Fingerprint::RosterHash() const {
  uint64_t h = 1469598103934665603ull;
  auto mix = [&](uint32_t v, int bytes) {
    for (int i = 0; i < bytes; ++i) {
      h ^= (v >> (8 * i)) & 0xFF;
      h *= 1099511628211ull;
    }
  };
  for (const auto& e : enemies) {
    mix(e.net_id, 2);
    mix(e.cls, 4);
  }
  return h;
}

std::vector<uint8_t> Encode(const Fingerprint& fp, uint16_t seq) {
  const size_t n = std::min<size_t>(fp.enemies.size(), 0xFFFF);
  return Message(fp, seq, fp.RosterHash(), static_cast<uint16_t>(n), Form::kWhole, 0, 0xFFFF, fp.enemies.data(), n, {});
}

void Sender::Reset() {
  sent_.clear();
  next_lo_ = 0;
  round_done_ = false;
}

std::vector<std::vector<uint8_t>> Sender::Messages(const Fingerprint& fp, uint16_t* seq) {
  std::vector<std::vector<uint8_t>> out;
  const std::vector<Enemy>& all = fp.enemies;
  if (all.size() <= kPartEnemies) {
    Reset();
    out.push_back(Encode(fp, (*seq)++));
    return out;
  }
  const uint64_t hash = fp.RosterHash();
  const uint16_t total = static_cast<uint16_t>(std::min<size_t>(all.size(), 0xFFFF));
  // This FP's window: the next kPartEnemies listed enemies, up to the last net id there can be when they end the list.
  const auto by_id = [](const Enemy& e, uint32_t v) { return e.net_id < v; };
  const size_t from = std::lower_bound(all.begin(), all.end(), next_lo_, by_id) - all.begin();
  const size_t to = std::min(from + kPartEnemies, all.size());
  const uint32_t lo = next_lo_, hi = to == all.size() ? 0xFFFFu : all[to - 1].net_id;
  next_lo_ = hi == 0xFFFF ? 0 : hi + 1;
  // What changed outside it since it was last sent. In the first round an enemy past this window is left to its own
  // window; any other the others have not heard of is new: a change too.
  std::vector<Enemy> changed;
  std::vector<uint16_t> gone;
  std::vector<Enemy> now;
  now.reserve(all.size());
  size_t i = 0, j = 0;
  while (i < all.size() || j < sent_.size()) {
    const Enemy* a = i < all.size() ? &all[i] : nullptr;
    const Enemy* b = j < sent_.size() ? &sent_[j] : nullptr;
    const uint16_t id = a && (!b || a->net_id <= b->net_id) ? a->net_id : b->net_id;
    if (a && a->net_id != id) a = nullptr;
    if (b && b->net_id != id) b = nullptr;
    i += a != nullptr;
    j += b != nullptr;
    const bool in_window = id >= lo && id <= hi;
    if (a && (in_window || b || id < lo || round_done_)) {
      if (!in_window && (!b || !SameState(*a, *b))) changed.push_back(*a);
      now.push_back(*a);
    } else if (!a && !in_window) {
      gone.push_back(id);
    }
  }
  sent_ = std::move(now);
  if (hi == 0xFFFF) round_done_ = true;
  for (size_t c = 0, g = 0; c < changed.size() || g < gone.size();) {
    const size_t nc = std::min(kPartEnemies, changed.size() - c);
    const size_t ng = std::min(kPartEnemies - nc, gone.size() - g);
    out.push_back(Message(fp, (*seq)++, hash, total, Form::kChanges, 0, 0, changed.data() + c, nc,
                          std::vector<uint16_t>(gone.begin() + g, gone.begin() + g + ng)));
    c += nc;
    g += ng;
  }
  out.push_back(Message(fp, (*seq)++, hash, total, Form::kWindow, static_cast<uint16_t>(lo),
                        static_cast<uint16_t>(hi), all.data() + from, to - from, {}));
  return out;
}

bool Decode(const uint8_t* data, size_t size, Fingerprint* out, uint16_t* seq) {
  Reader r{data, size};
  if (r.U8() != kVersion || r.U8() != kKindFp || !r.ok) return false;
  Fingerprint fp;
  const uint16_t s = r.U16();
  fp.frame = r.U32();
  fp.seed = r.U32();
  fp.chapter = r.U32();
  fp.difficulty = r.U8();
  fp.whole_hash = r.U64();
  fp.total = r.U16();
  const uint8_t form = r.U8();
  fp.lo = r.U16();
  fp.hi = r.U16();
  const uint16_t ne = r.U16();
  if (!r.ok || form > static_cast<uint8_t>(Form::kChanges) || fp.lo > fp.hi || r.n < size_t{ne} * 12) return false;
  fp.form = static_cast<Form>(form);
  fp.enemies.reserve(ne);
  int32_t last = -1;
  for (uint16_t i = 0; i < ne && r.ok; ++i) {
    Enemy e;
    e.net_id = r.U16();
    e.cls = r.U32();
    e.gen = r.U8();
    const uint8_t f = r.U8();
    e.alive = f & 1;
    e.active = f & 2;
    e.pending = f & 4;
    e.hp = r.F32();
    if (e.net_id <= last || !std::isfinite(e.hp)) return false;  // sorted, unique
    last = e.net_id;
    if (f & 8) {
      if (fp.form != Form::kChanges) return false;
      fp.gone.push_back(e.net_id);
      continue;
    }
    if (fp.form == Form::kWindow && (e.net_id < fp.lo || e.net_id > fp.hi)) return false;
    fp.enemies.push_back(e);
  }
  const uint8_t np = r.U8();
  if (!r.ok || np > kMaxPlayers) return false;
  for (uint8_t i = 0; i < np && r.ok; ++i) {
    Player p;
    p.slot = r.U8();
    const uint8_t f = r.U8();
    p.alive = f & 1;
    p.local = f & 2;
    p.moved = f & 4;
    p.hp = r.F32();
    if (p.slot >= kMaxPlayers || !std::isfinite(p.hp)) return false;
    fp.players.push_back(p);
  }
  if (!r.ok || (fp.form == Form::kWhole && fp.whole_hash != fp.RosterHash())) return false;
  *out = std::move(fp);
  if (seq) *seq = s;
  return true;
}

void HpMoves::Range::Add(float v) {
  if (!std::isfinite(v)) return;
  lo = have ? std::min(lo, v) : v;
  hi = have ? std::max(hi, v) : v;
  have = true;
}

void HpMoves::See(const std::vector<Player>& players) {
  for (const Player& p : players)
    if (p.slot < slots_.size()) slots_[p.slot].now.Add(p.hp);
}

void HpMoves::Stamp(std::vector<Player>* players) {
  See(*players);
  std::array<Slot, kMaxPlayers> next{};  // (a slot not listed starts anew)
  for (Player& p : *players) {
    if (p.slot >= slots_.size()) continue;
    const Slot& s = slots_[p.slot];
    Range both = s.now;
    if (s.last.have) both.Add(s.last.lo), both.Add(s.last.hi);
    p.swing = both.have ? both.hi - both.lo : 0.f;
    p.moved = p.swing > kHpTolerance;
    next[p.slot].last = s.now;
    next[p.slot].now.Add(p.hp);  // (the next interval starts at this value)
  }
  slots_ = next;
}

void Checker::Reset() {
  local_ = Side{};
  peers_.clear();
  records_.clear();
  players_in_play_ = true;
}

void Checker::NoteQuiet(Side* s, const Enemy& e, uint32_t frame) {
  if (s->quiet.size() <= e.net_id) {
    s->quiet.resize(size_t{e.net_id} + 1);
    s->seen.resize(size_t{e.net_id} + 1, 0);
  }
  s->seen[e.net_id] = 1;
  Quiet& q = s->quiet[e.net_id];
  if (e.pending || !e.alive || !std::isfinite(e.hp)) {
    q.quiet = false;
  } else if (!q.quiet || q.hp != e.hp) {
    q.quiet = true;
    q.hp = e.hp;
    q.since = frame;
  }
}

void Checker::Track(Side* s, const Fingerprint& fp) {
  // An enemy no longer listed has no quiet run.
  for (const Enemy& e : s->fp.enemies)
    if (!FindEnemy(fp, e.net_id)) s->quiet[e.net_id].quiet = false;
  for (const Enemy& e : fp.enemies) NoteQuiet(s, e, fp.frame);
  s->fp = fp;
  s->have = s->complete = true;
  s->hash = fp.RosterHash();
  s->total = static_cast<uint32_t>(fp.enemies.size());
}

// A peer's part: the enemies it lists, those it says are gone, and (a window) those of lo..hi it does not list.
void Checker::Merge(Side* s, const Fingerprint& part) {
  if (s->have && s->fp.form == Form::kWhole) {  // (its stage grew past one message: the windows start anew)
    s->complete = false;
    s->covered = 0;
  }
  if (part.form == Form::kWindow) {
    if (s->covered != 0 && part.lo != s->next_lo) {  // (one was lost: what we hold may be old)
      for (const Enemy& e : s->fp.enemies) s->quiet[e.net_id].quiet = false;
      s->fp.enemies.clear();
      s->complete = false;
      s->covered = 0;
    }
    s->next_lo = part.hi == 0xFFFF ? 0 : part.hi + 1u;
    s->covered = std::min(0x10000u, s->covered + part.hi - part.lo + 1);
    if (s->covered == 0x10000) s->complete = true;
  }
  std::vector<Enemy> merged;
  merged.reserve(s->fp.enemies.size() + part.enemies.size());
  size_t i = 0, j = 0;
  const std::vector<Enemy>& old = s->fp.enemies;
  while (i < old.size() || j < part.enemies.size()) {
    if (j < part.enemies.size() && (i >= old.size() || part.enemies[j].net_id <= old[i].net_id)) {
      if (i < old.size() && old[i].net_id == part.enemies[j].net_id) ++i;
      merged.push_back(part.enemies[j++]);
      continue;
    }
    const Enemy& e = old[i++];
    const bool gone = part.form == Form::kWindow
                          ? e.net_id >= part.lo && e.net_id <= part.hi
                          : std::binary_search(part.gone.begin(), part.gone.end(), e.net_id);
    if (gone)
      s->quiet[e.net_id].quiet = false;
    else
      merged.push_back(e);
  }
  for (const Enemy& e : part.enemies) NoteQuiet(s, e, part.frame);
  s->fp = part;
  s->fp.enemies = std::move(merged);
  s->fp.gone.clear();
  s->have = true;
  s->hash = part.whole_hash;
  s->total = part.total;
}

void Checker::Local(const Fingerprint& fp) { Track(&local_, fp); }

void Checker::Remote(uint32_t peer, const Fingerprint& fp) {
  Side& s = peers_[peer].side;
  if (fp.form == Form::kWhole)
    Track(&s, fp);
  else
    Merge(&s, fp);
}

void Checker::Forget(uint32_t peer) {
  peers_.erase(peer);
  records_.erase(peer);
}

void Checker::PlayerRecord(uint32_t peer, uint32_t frame) { records_[peer] = frame; }

bool Checker::Hold(Peer& p, const std::string& key, bool differs, uint32_t now, uint32_t hold) {
  if (!differs) {
    p.differ_since.erase(key);
    return false;
  }
  auto [it, fresh] = p.differ_since.emplace(key, now);
  return now >= it->second && now - it->second > hold;
}

void Checker::Emit(Peer& p, uint32_t peer, const std::string& key, uint32_t now, std::string text,
                   std::vector<Alert>* out) {
  auto it = p.alerted.find(key);
  if (it != p.alerted.end() && now >= it->second && now - it->second < kRepeatFrames) return;
  p.alerted[key] = now;
  out->push_back(Alert{key, peer, std::move(text)});
}

std::vector<Alert> Checker::Check(uint32_t now) {
  std::vector<Alert> out;
  if (!local_.have) return out;
  const Fingerprint& l = local_.fp;
  for (auto& [peer, p] : peers_) {
    if (!p.side.have) continue;
    const Fingerprint& r = p.side.fp;
    // A peer whose FPs stopped (left, or its stage ended) is not compared until a fresh one comes.
    if (l.frame > r.frame && l.frame - r.frame > kStaleFrames) continue;

    if (!p.stage_checked && !r.chapter_known) {
      // The peer's chapter table has not come yet (chsync): its chapter number cannot be read as ours. Judge the
      // stage once it comes; compare nothing else meanwhile. Past kChapterWait say so (once a kRepeatFrames), and
      // keep waiting: a table that comes later still settles it.
      auto [it, fresh] = p.differ_since.emplace("chapter-wait", now);
      if (now >= it->second && now - it->second > kChapterWait)
        Emit(p, peer, "stage-chapter", now,
             std::format("stage not judged: no chapter table from the peer after {} s", kChapterWait / 60), &out);
      continue;
    }

    if (!p.stage_checked) {
      p.differ_since.erase("chapter-wait");
      p.stage_checked = true;
      p.stage_differs = l.seed != r.seed || l.chapter != r.chapter || l.difficulty != r.difficulty;
      if (p.stage_differs)
        Emit(p, peer, "stage", now,
             std::format("stage differs: seed {:08X} chapter {} difficulty {} here, seed {:08X} chapter {} "
                         "difficulty {} there",
                         l.seed, l.chapter, l.difficulty, r.seed, r.chapter, r.difficulty),
             &out);
    }

    if (p.stage_differs) continue;  // (every enemy would differ: the one stage alert says it)

    // (a peer's list still coming in parts: the roster is judged when it is whole, so the alert can name the enemy)
    if (!p.roster_checked && p.side.complete) {
      p.roster_checked = true;
      if (local_.hash != r.RosterHash()) {
        std::string text = "enemy roster differs";
        size_t i = 0, j = 0;
        while (i < l.enemies.size() || j < r.enemies.size()) {
          const Enemy* a = i < l.enemies.size() ? &l.enemies[i] : nullptr;
          const Enemy* b = j < r.enemies.size() ? &r.enemies[j] : nullptr;
          if (a && b && a->net_id == b->net_id) {
            if (a->cls != b->cls) {
              text += std::format(": enemy {} is class {:08X} here, {:08X} there", a->net_id, a->cls, b->cls);
              break;
            }
            ++i, ++j;
          } else if (a && (!b || a->net_id < b->net_id)) {
            text += std::format(": enemy {} (class {:08X}) only here", a->net_id, a->cls);
            break;
          } else {
            text += std::format(": enemy {} (class {:08X}) only there", b->net_id, b->cls);
            break;
          }
        }
        text += std::format(" ({} enemies here, {} there)", l.enemies.size(), r.enemies.size());
        Emit(p, peer, "roster", now, std::move(text), &out);
      }
    }

    // Alive: over every net id either side has listed in this stage (not listed now = not alive). Both lists are
    // sorted by net id: one pass.
    const size_t before = out.size();
    const size_t ids = std::max(local_.seen.size(), p.side.seen.size());
    size_t i = 0, j = 0;
    for (size_t k = 0; k < ids; ++k) {
      const uint16_t id = static_cast<uint16_t>(k);
      while (i < l.enemies.size() && l.enemies[i].net_id < id) ++i;
      while (j < r.enemies.size() && r.enemies[j].net_id < id) ++j;
      if (!(k < local_.seen.size() && local_.seen[k]) && !(k < p.side.seen.size() && p.side.seen[k])) continue;
      const Enemy* a = i < l.enemies.size() && l.enemies[i].net_id == id ? &l.enemies[i] : nullptr;
      const Enemy* b = j < r.enemies.size() && r.enemies[j].net_id == id ? &r.enemies[j] : nullptr;
      if (!b && !p.side.complete) continue;  // (not heard of yet)
      const bool la = a && a->alive, ra = b && b->alive;
      if (la == ra) {
        if (!p.alive_since.empty()) p.alive_since.erase(id);
      } else {
        // Listed on one PC only: a spawn or removal that has not happened on the other yet; a longer hold.
        const uint32_t hold = (a == nullptr) != (b == nullptr) ? kMissingHold : kAliveHold;
        const auto [since, fresh] = p.alive_since.emplace(id, now);
        if (now >= since->second && now - since->second > hold)
          Emit(p, peer, std::format("alive {}", id), now,
               std::format("enemy {} is {} here and {} there for over {} s", id,
                           a ? (la ? "alive" : "dead") : "not listed", b ? (ra ? "alive" : "dead") : "not listed",
                           hold / 60),
               &out);
      }
      // HP: both alive, both quiet long enough.
      if (!la || !ra) continue;
      const Quiet& ql = local_.quiet[id];
      const Quiet& qr = p.side.quiet[id];
      if (!ql.quiet || !qr.quiet || std::fabs(a->hp - b->hp) <= kHpTolerance) continue;
      auto quiet_long = [&](uint32_t since) { return now >= since && now - since >= kHpQuiet; };
      if (!quiet_long(ql.since) || !quiet_long(qr.since)) continue;
      Emit(p, peer, std::format("hp {}", id), now,
           std::format("enemy {} has {} HP here, {} there (no damage pending on either)", id, Hp(a->hp), Hp(b->hp)),
           &out);
    }
    if (out.size() - before > kEnemyAlerts) {  // (a whole list gone wrong: a few by name, the rest counted)
      const size_t more = out.size() - before - kEnemyAlerts;
      out.resize(before + kEnemyAlerts);
      out.push_back(Alert{"enemies", peer, std::format("{} more enemies differ", more)});
    }

    // A player's own HP (the sender's local player) against our copy of that slot, only while the peer's player
    // records keep arriving (our copy follows only them; stopped records = a frozen copy, not a desync).
    const auto rec = records_.find(peer);
    const bool has_rec = rec != records_.end();
    const uint32_t rec_age = has_rec && now > rec->second ? now - rec->second : 0;
    // (a stamp far ahead of `now` is from another clock, the last stage's: not fresh)
    const bool records_fresh =
        players_in_play_ && has_rec && rec_age <= kRecordAge && rec->second <= now + kRecordAge;
    for (const Player& theirs : r.players) {
      if (!theirs.local) continue;
      const Player* ours = nullptr;
      for (const Player& q : l.players)
        if (q.slot == theirs.slot) ours = &q;
      const std::string key = std::format("player {}", theirs.slot);
      const bool differs = records_fresh && ours && !ours->local &&
                           (ours->alive != theirs.alive || std::fabs(ours->hp - theirs.hp) > kHpTolerance);
      // (it can be the copy's delay: the hold starts again)
      if (differs && theirs.moved && ours->swing + kHpTolerance >= std::fabs(ours->hp - theirs.hp))
        p.differ_since.erase(key);
      if (Hold(p, key, differs, now, kPlayerHold))
        Emit(p, peer, key, now,
             std::format("player slot {} has {} HP on its own PC, {} in our copy, for over {} s (newest player "
                         "record {} frames old)",
                         theirs.slot, Hp(theirs.hp), Hp(ours->hp), kPlayerHold / 60, rec_age),
             &out);
    }
  }
  return out;
}

}  // namespace online::game::desync
