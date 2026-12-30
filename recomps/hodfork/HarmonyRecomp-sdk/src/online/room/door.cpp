// OpenHoD online: the door of a code room (door.h). The messages' first byte is their type (§5.2).
#include "door.h"

#include <algorithm>
#include <utility>

#include "code.h"
#include "signal.h"

namespace online::room {
namespace {

enum MessageType : uint8_t { kJoinerPoint = 1, kHostPoint = 2, kProof = 3, kSecret = 4, kSealed = 5 };

constexpr int kWrongKeys = 5;
constexpr uint64_t kShutMs = 60000;
constexpr uint64_t kSayAgainMs = 3000;
// Two words are needed. The server takes 8 of somebody who only knocks, and the host doesn't answer a repeated one for ever: what it
// says beyond the server's pace is dropped, and that could be meant for somebody else.
constexpr int kMostWords = 7, kMostAnswersAgain = 3;
constexpr size_t kPointMessage = 1 + 32;
constexpr size_t kSecretPlain = 32 + 8 + 2 + 2;
constexpr size_t kSealedHead = 1 + 8;
constexpr int kMostFaults = 20;     // of one member: then it isn't listened to any more
constexpr size_t kMostAtDoor = 16;  // more than the server ever lets wait and play together

Bytes Typed(MessageType type, const seal::Key& k) {
  Bytes out{type};
  seal::Add(&out, k);
  return out;
}

seal::Key KeyAt(const Bytes& m, size_t at) {
  seal::Key k;
  std::copy_n(m.begin() + static_cast<std::ptrdiff_t>(at), k.size(), k.begin());
  return k;
}

}  // namespace

namespace steps {

seal::Key SharedKey(const seal::Key& s, const seal::Key& yj, const seal::Key& yh) {
  Bytes t;
  seal::Add(&t, "HODCODE1-K");
  seal::Add(&t, s);
  seal::Add(&t, yj);
  seal::Add(&t, yh);
  return seal::Hash(t);
}

seal::Key Proof(const seal::Key& k, const seal::Key& yj, const seal::Key& yh) {
  Bytes t;
  seal::Add(&t, "J");
  seal::Add(&t, yj);
  seal::Add(&t, yh);
  return seal::KeyedHash(k, t);
}

seal::Key Generator(const std::string& plain_code) {
  Bytes t;
  seal::Add(&t, "HODCODE1-G");
  seal::Add(&t, plain_code);  // (room number | key)
  return seal::PointOf(seal::Hash(t));
}

seal::Key SignalKey(const seal::Key& secret, MemberId from, MemberId to) {
  Bytes t;
  seal::Add(&t, "S");
  seal::AddU16(&t, from);
  seal::AddU16(&t, to);
  return seal::KeyedHash(secret, t);
}

}  // namespace steps

void Door::Host() {
  host_ = true;
  client_.Open();
}

void Door::Join(const std::string& plain_code) {
  code_ = plain_code;
  client_.Join(RoomNumberOf(code_));
}

void Door::Fail(const std::string& w, std::vector<DoorEvent>* events) {
  client_.Bye();
  over_ = true;
  DoorEvent e;
  e.type = DoorEvent::Type::kFailed;
  e.word = w;
  events->push_back(std::move(e));
}

void Door::Poll(uint64_t now_ms, std::vector<DoorEvent>* events) {
  if (over_) return;
  std::vector<ClientEvent> in;
  client_.Poll(now_ms, &in);
  using In = ClientEvent::Type;
  for (auto& c : in) {
    if (over_) return;
    DoorEvent e;
    switch (c.type) {
      case In::kOpened: {
        uint8_t random[kCodeLength - kRoomNumberLength];
        seal::Random(random, sizeof random);
        code_ = c.room;
        for (uint8_t r : random) code_ += kCodeSigns[r & 31];
        secret_ = seal::RandomKey();
        seal::Random(party_.data(), party_.size());
        ready_ = true;
        e.type = DoorEvent::Type::kReady;
        break;
      }
      case In::kWaiting: {
        Knock& k = knocks_[kHostMember];
        scalar_ = seal::RandomKey();
        if (!seal::Exchange(scalar_, steps::Generator(code_), &k.yj)) return Fail(word::kNoRoom, events);
        client_.SendTo(kHostMember, Typed(kJoinerPoint, k.yj));
        k.say_again = now_ms + kSayAgainMs;
        k.said = 1;
        continue;
      }
      case In::kKnock:
        if (!host_) continue;
        if (now_ms < shut_until_ || (knocks_.size() >= kMostAtDoor && !knocks_.count(c.member))) client_.Refuse(c.member, word::kDoorClosed);
        else if (auto [k, first] = knocks_.try_emplace(c.member); !first && k->second.state == Knock::State::kAdmitted)
          client_.Admit(c.member);  // (said again after a broken line, which took our "admit" with it; else where we were stands)
        continue;
      case In::kJoined: {
        // The host: only now may it hand out the room's secret (the server says that this member is really in).
        auto k = knocks_.find(c.member);
        if (host_ && k != knocks_.end() && k->second.state == Knock::State::kAdmitted) GiveSecret(c.member, &k->second);
        continue;
      }
      case In::kAdmitted:
        continue;  // (inside is who has the secret: the host's next message)
      case In::kMessage:
        OnMessage(c.member, c.data, now_ms, events);
        continue;
      case In::kPass:
        e.type = DoorEvent::Type::kPass;
        e.pass = std::move(c.pass);
        break;
      case In::kGone:
        knocks_.erase(c.member);
        sent_.erase(c.member);  // (heard_ stays: numbers are never used twice, and its old messages must not count again)
        faults_.erase(c.member);
        e.type = DoorEvent::Type::kGone;
        e.member = c.member;
        break;
      case In::kRefused:
        e.type = DoorEvent::Type::kWarning;
        e.word = c.word;
        e.until = c.until;
        e.retry_s = c.retry_s;
        break;
      case In::kAway:
        e.type = DoorEvent::Type::kAway;
        break;
      case In::kBack:
        // (a "joined" that went by while the line was broken)
        for (MemberId m : c.members)
          if (auto k = knocks_.find(m); host_ && k != knocks_.end() && k->second.state == Knock::State::kAdmitted) GiveSecret(m, &k->second);
        // (and a "gone": whoever was inside and isn't any more)
        std::erase_if(knocks_, [&](const auto& k) {
          return host_ && k.second.state == Knock::State::kInside && std::find(c.members.begin(), c.members.end(), k.first) == c.members.end();
        });
        e.type = DoorEvent::Type::kBack;
        break;
      case In::kFailed:
        over_ = true;
        e.word = c.word;
        e.until = c.until;
        e.retry_s = c.retry_s;
        e.host_protocol = c.host_protocol;
        break;
    }
    events->push_back(std::move(e));
  }
  if (!host_ && !ready_ && !over_ && client_.Connected()) {
    const auto k = knocks_.find(kHostMember);
    if (k != knocks_.end() && now_ms >= k->second.say_again && k->second.said < kMostWords) {
      k->second.say_again = now_ms + kSayAgainMs;
      ++k->second.said;
      client_.SendTo(kHostMember, k->second.state == Knock::State::kNew ? Typed(kJoinerPoint, k->second.yj)
                                                                        : Typed(kProof, steps::Proof(k->second.k, k->second.yj, k->second.yh)));
    }
  }
}

// The host: only once the server says that this member is really in.
void Door::GiveSecret(MemberId to, Knock* k) {
  Bytes plain;
  seal::Add(&plain, secret_);
  plain.insert(plain.end(), party_.begin(), party_.end());
  seal::AddU16(&plain, to);
  seal::AddU16(&plain, kHostMember);
  Bytes m{kSecret};
  const Bytes sealed = seal::Seal(k->k, m, plain);
  m.insert(m.end(), sealed.begin(), sealed.end());
  client_.SendTo(to, m);
  k->state = Knock::State::kInside;
}

void Door::OnMessage(MemberId from, const Bytes& m, uint64_t now_ms, std::vector<DoorEvent>* events) {
  if (m.empty()) return;
  if (m[0] == kSealed) return OnSealed(from, m, events);
  const auto it = knocks_.find(from);
  if (it == knocks_.end()) return;
  Knock& k = it->second;

  if (host_) {
    if (m[0] == kJoinerPoint && m.size() == kPointMessage && k.state == Knock::State::kNew) {
      const seal::Key a = seal::RandomKey();
      seal::Key s;
      k.yj = KeyAt(m, 1);
      if (!seal::Exchange(a, steps::Generator(code_), &k.yh) || !seal::Exchange(a, k.yj, &s)) {
        client_.Refuse(from, word::kDoorClosed);  // (a point nobody gets by the rules)
        knocks_.erase(it);
        return;
      }
      k.k = steps::SharedKey(s, k.yj, k.yh);
      k.state = Knock::State::kAnswered;
      client_.SendTo(from, Typed(kHostPoint, k.yh));
    } else if (m[0] == kJoinerPoint && k.state == Knock::State::kAnswered && m == Typed(kJoinerPoint, k.yj)) {
      if (++k.said > kMostAnswersAgain) return;
      client_.SendTo(from, Typed(kHostPoint, k.yh));  // (it didn't get our answer)
    } else if (m[0] == kProof && k.state == Knock::State::kInside && m == Typed(kProof, steps::Proof(k.k, k.yj, k.yh))) {
      if (++k.said > kMostAnswersAgain) return;
      GiveSecret(from, &k);  // (nor the secret)
    } else if (m[0] == kProof && m.size() == kPointMessage && k.state == Knock::State::kAnswered) {
      if (now_ms < shut_until_) {  // (it knocked before the door was shut: not looked at, so nothing is learnt)
        client_.Refuse(from, word::kDoorClosed);
        knocks_.erase(it);
        return;
      }
      const seal::Key right = steps::Proof(k.k, k.yj, k.yh);
      if (!seal::Same(right.data(), m.data() + 1, right.size())) {
        client_.Refuse(from, word::kWrongKey);
        knocks_.erase(it);
        if (++wrong_ >= kWrongKeys) {
          wrong_ = 0;
          shut_until_ = now_ms + kShutMs;
          DoorEvent e;
          e.type = DoorEvent::Type::kShut;
          events->push_back(std::move(e));
        }
        return;
      }
      k.state = Knock::State::kAdmitted;
      client_.Admit(from);
    }
    return;
  }

  // The joiner; only the host's messages count.
  if (from != kHostMember || ready_) return;
  if (m[0] == kHostPoint && m.size() == kPointMessage && k.state == Knock::State::kNew) {
    k.yh = KeyAt(m, 1);
    seal::Key s;
    if (!seal::Exchange(scalar_, k.yh, &s)) return Fail(word::kNoRoom, events);
    k.k = steps::SharedKey(s, k.yj, k.yh);
    k.state = Knock::State::kAnswered;
    k.say_again = now_ms + kSayAgainMs;
    ++k.said;
    client_.SendTo(kHostMember, Typed(kProof, steps::Proof(k.k, k.yj, k.yh)));
  } else if (m[0] == kSecret && k.state == Knock::State::kAnswered) {
    Bytes plain;
    if (!seal::Unseal(k.k, Bytes{kSecret}, m.data() + 1, m.size() - 1, &plain) || plain.size() != kSecretPlain) return Fail(word::kWrongKey, events);
    const auto number = [&](size_t at) { return static_cast<MemberId>(plain[at] | plain[at + 1] << 8); };
    if (number(40) != client_.Self() || number(42) != kHostMember) return Fail(word::kWrongKey, events);
    secret_ = KeyAt(plain, 0);
    std::copy_n(plain.begin() + 32, party_.size(), party_.begin());
    knocks_.erase(it);
    scalar_ = {};
    ready_ = true;
    DoorEvent e;
    e.type = DoorEvent::Type::kReady;
    events->push_back(std::move(e));
  }
}

bool Door::SendSignal(MemberId member, const Bytes& data) {
  if (!ready_ || over_) return false;
  Bytes m{kSealed};
  seal::AddU64(&m, ++sent_[member]);
  const Bytes sealed = seal::Seal(steps::SignalKey(secret_, client_.Self(), member), m, data);
  m.insert(m.end(), sealed.begin(), sealed.end());
  return client_.SendTo(member, m);
}

void Door::OnSealed(MemberId from, const Bytes& m, std::vector<DoorEvent>* events) {
  if (!ready_ || m.size() < kSealedHead + seal::kSealExtra) return;
  if (const auto f = faults_.find(from); f != faults_.end() && f->second >= kMostFaults) return;
  uint64_t counter = 0;
  for (int i = 0; i < 8; ++i) counter |= static_cast<uint64_t>(m[1 + i]) << 8 * i;
  const auto heard = heard_.find(from);
  if (counter == 0 || (heard != heard_.end() && counter <= heard->second)) return;
  DoorEvent e;
  if (!seal::Unseal(steps::SignalKey(secret_, from, client_.Self()), Bytes(m.begin(), m.begin() + kSealedHead), m.data() + kSealedHead, m.size() - kSealedHead, &e.data)) {
    ++faults_[from];
    return;
  }
  heard_[from] = counter;
  if (!SignalIsHonest(e.data, from, client_.Self())) {
    ++faults_[from];
    return;
  }
  e.type = DoorEvent::Type::kSignal;
  e.member = from;
  events->push_back(std::move(e));
}

void Door::Remove(MemberId member, const std::string& w) {
  if (host_) client_.Remove(member, w);
}

void Door::Bye() {
  client_.Bye();
  over_ = true;
}

std::string Door::JoinKey() const {
  constexpr char kSigns[] = "ABCDEFGHIJKLMNOPQRSTUVWXYZ234567";
  std::string out;
  uint32_t acc = 0;
  int bits = 0;
  for (uint8_t b : secret_) {
    acc = acc << 8 | b;
    for (bits += 8; bits >= 5; bits -= 5) out += kSigns[acc >> (bits - 5) & 31];
  }
  if (bits > 0) out += kSigns[acc << (5 - bits) & 31];
  return out;
}

}  // namespace online::room
