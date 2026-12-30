// OpenHoD: Character Select's voice for mod characters, the logic (selvoice.h).
#include "selvoice.h"

namespace hod::chars::selvoice {

void Player::Confirm(const Bank& b, const std::string& cue, uint64_t now) {
  pending_ = true;
  pending_bank_ = b;
  pending_cue_ = cue;
  pending_since_ = now;
}

void Player::Forget() {
  slots_.clear();
  unload_ = pending_ = resting_ = false;
}

Player::Slot* Player::Find(const Bank& b) {
  for (Slot& s : slots_)
    if (s.bank == b) return &s;
  return nullptr;
}

// What the loader has done since: a bank is ready when both files are in the lists and nothing is under way (an unload
// still on its way leaves them there for a moment).
void Player::Refresh(Game& g, uint64_t now) {
  if (slots_.empty() || !g.Idle()) return;
  for (size_t i = 0; i < slots_.size();) {
    Slot& s = slots_[i];
    if (s.queued == 3) {
      const bool loaded = g.Loaded(s.path);
      if (s.ready && !loaded) {  // (the game unloaded the group)
        slots_.erase(slots_.begin() + i);
        continue;
      }
      if (loaded) {
        if (!s.ready) g.Log("select voice: " + s.bank.name + " loaded (" + std::to_string(slots_.size()) + " kept)");
        s.ready = true;
        s.failed = false;
      } else if (!s.failed && now - s.since > kLoadMs) {
        s.failed = true;
        g.Log("select voice: " + s.path + " did not load: no voice");
      }
    }
    ++i;
  }
}

bool Player::TryUnload(Game& g, uint64_t now) {
  if (!g.Idle() || (played_ && now - played_at_ < kPlayStartMs) || g.VoicePlaying()) return false;
  if (!g.Unload()) return false;
  g.Log("select voice: " + std::to_string(slots_.size()) + " bank(s) unloaded");
  slots_.clear();
  unload_ = false;
  return true;
}

// The bank's slot, loaded or on its way; nullptr: not yet (the loader refused it: ours are unloaded first).
Player::Slot* Player::Want(Game& g, const Bank& b, uint64_t now) {
  Slot* s = Find(b);
  if (!s) {
    Slot n;
    n.bank = b;
    n.path = g.Path(b);
    n.since = now;
    if (n.path.empty()) {
      n.failed = true;
      g.Log("select voice: " + b.name + ": package " + std::to_string(b.package) + " is not mounted: no voice");
    }
    slots_.push_back(n);
    s = &slots_.back();
  }
  if (!s->path.empty() && s->queued != 3) {
    bool any = false;
    for (uint32_t k = 0; k < 2; ++k) {
      if (s->queued & (1u << k)) continue;
      if (g.Queue(k + 1, s->path + (k ? ".xwb" : ".xsb"))) {
        s->queued |= 1u << k;
        s->since = now;
        any = true;
      }
    }
    if (any) g.Kick();
    if (s->queued != 3) unload_ = slots_.size() > 1;  // (no other of ours: it waits)
    if (!s->queued) {
      slots_.erase(slots_.begin() + (s - slots_.data()));
      return nullptr;
    }
  }
  return s;
}

void Player::Tick(Game& g, bool select_open, const Bank* cursor, uint64_t now) {
  if (select_open || pending_) used_at_ = now;
  if (!select_open || !cursor) {
    resting_ = false;
  } else if (!resting_ || !(rest_bank_ == *cursor)) {
    resting_ = true;
    rest_bank_ = *cursor;
    rest_since_ = now;
  }
  if (pending_ && now - pending_since_ > kGiveUpMs) {
    pending_ = false;
    g.Log("select voice: " + pending_cue_ + " not played (its bank wasn't loaded in time)");
  }
  if (!select_open && !pending_ && !slots_.empty() && now - used_at_ >= kCloseMs) unload_ = true;
  if (unload_ && !TryUnload(g, now)) return;

  Refresh(g, now);
  if (pending_) {
    const Slot* s = Want(g, pending_bank_, now);
    if (s && s->failed) {
      pending_ = false;
    } else if (s && s->ready) {
      pending_ = false;
      played_ = true;
      played_at_ = now;
      g.Play(pending_cue_);  // (which logs whether it got a cue slot)
    }
  } else if (resting_ && now - rest_since_ >= kRestMs) {
    Want(g, rest_bank_, now);
  }
}

}  // namespace hod::chars::selvoice
