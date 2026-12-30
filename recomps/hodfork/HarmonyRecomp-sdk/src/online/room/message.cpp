// OpenHoD online: the room server's messages, read strictly (message.h).
#include "message.h"

#include <algorithm>

#include "../../hod/ids/json_min.h"
#include "code.h"

namespace online::room {
namespace {

using Value = hod::json::Value;

// A whole number from `least` to `most`.
bool Whole(const Value& v, const char* key, double least, double most, double* out) {
  const Value* f = v.Get(key);
  if (!f || f->type != Value::Type::Number || !(f->number >= least) || !(f->number <= most) || f->number != static_cast<double>(static_cast<int64_t>(f->number)))
    return false;
  *out = f->number;
  return true;
}

// The same, but it may be missing (0 then).
bool WholeOr0(const Value& v, const char* key, double most, double* out) {
  *out = 0;
  return !v.Get(key) || Whole(v, key, 0, most, out);
}

bool Member(const Value& v, const char* key, MemberId* out) {
  double d = 0;
  if (!Whole(v, key, 1, 65535, &d)) return false;
  *out = static_cast<MemberId>(d);
  return true;
}

bool Text(const Value& v, const char* key, size_t most, std::string* out) {
  const Value* f = v.Get(key);
  if (!f || !f->IsString() || f->text.size() > most) return false;
  *out = f->text;
  return true;
}

bool Members(const Value& v, bool needed, std::vector<MemberId>* out) {
  const Value* list = v.Get("members");
  if (!list) return !needed;
  if (!list->IsArray() || list->items.size() > kMaxListed) return false;
  for (const Value& m : list->items) {
    if (m.type != Value::Type::Number || !(m.number >= 1) || !(m.number <= 65535) || m.number != static_cast<MemberId>(m.number)) return false;
    out->push_back(static_cast<MemberId>(m.number));
  }
  return true;
}

bool OnlyOf(const std::string& s, std::string_view signs) { return s.find_first_not_of(signs) == std::string::npos; }

// (what goes to the network library in a list with commas: signs that can't be mistaken there)
bool PassText(const std::string& s) {
  return !s.empty() && s.size() <= kMaxPassText && std::all_of(s.begin(), s.end(), [](unsigned char c) { return c > ' ' && c < 0x7F && c != ',' && c != '"'; });
}

bool ReadPass(const Value& v, Pass* out) {
  const Value* p = v.Get("pass");
  if (!p || !p->IsObject()) return false;
  const Value* urls = p->Get("urls");
  if (!urls || !urls->IsArray() || urls->items.size() != 1 || !urls->items[0].IsString()) return false;
  const std::string& url = urls->items[0].text;   // "turn:<name>:<port>"
  constexpr std::string_view kTurn = "turn:";
  const size_t colon = url.rfind(':');
  if (!url.starts_with(kTurn) || colon == std::string::npos || colon <= kTurn.size() || colon - kTurn.size() > 255) return false;
  const std::string port = url.substr(colon + 1);
  out->host = url.substr(kTurn.size(), colon - kTurn.size());
  if (port.empty() || port.size() > 5 || !OnlyOf(port, "0123456789") || !OnlyOf(out->host, "abcdefghijklmnopqrstuvwxyzABCDEFGHIJKLMNOPQRSTUVWXYZ0123456789.-"))
    return false;
  const int number = std::stoi(port);
  if (number < 1 || number > 65535) return false;
  out->port = static_cast<uint16_t>(number);
  double ttl = 0, renew = 0;
  if (!Text(*p, "user", kMaxPassText, &out->user) || !Text(*p, "cred", kMaxPassText, &out->password) || !PassText(out->user) || !PassText(out->password) ||
      !Whole(*p, "ttl", 1, kMaxSeconds, &ttl) || !Whole(*p, "renew", 1, kMaxSeconds, &renew))
    return false;
  out->ttl_s = static_cast<int>(ttl), out->renew_s = static_cast<int>(renew);
  return true;
}

bool ReadResume(const Value& v, std::string* out) { return Text(v, "resume", 32, out) && out->size() == 32 && OnlyOf(*out, "0123456789abcdefABCDEF"); }

bool ReadWord(const Value& v, ServerMessage* m) {
  double until = 0, retry = 0;
  if (!Text(v, "why", 40, &m->word) || !WholeOr0(v, "until", static_cast<double>(kMaxUnix), &until) || !WholeOr0(v, "retry", kMaxSeconds, &retry)) return false;
  m->word = KnownWord(m->word);
  m->until = static_cast<int64_t>(until), m->retry_s = static_cast<int>(retry);
  return true;
}

}  // namespace

bool ShallowEnough(std::string_view text, int most) {
  int depth = 0;
  bool inside = false;
  for (size_t i = 0; i < text.size(); ++i) {
    const char c = text[i];
    if (inside) {
      if (c == '\\') ++i;
      else if (c == '"') inside = false;
    } else if (c == '"') {
      inside = true;
    } else if (c == '{' || c == '[') {
      if (++depth > most) return false;
    } else if (c == '}' || c == ']') {
      --depth;
    }
  }
  return true;
}

std::string KnownWord(const std::string& w) {
  using namespace word;
  for (const char* known : {kDown, kLimit, kSlowDown, kTooOld, kNoRoom, kWrongKey, kDoorClosed, kFull, kRoomOver, kOtherVersion, kRefused, kReplaced,
                            kUnreachable, kRelayUnreachable})
    if (w == known) return w;
  return kDown;
}

void CheckRefusal(SocketEvent* e) {
  if (!e->word.empty()) e->word = KnownWord(e->word);
  e->retry_s = std::clamp(e->retry_s, 0, kMaxSeconds);
  e->until = std::clamp<int64_t>(e->until, 0, kMaxUnix);
  if (e->host_protocol < 0 || e->host_protocol > 65535) e->host_protocol = 0;
}

Reading ReadServerMessage(std::string_view text, ServerMessage* out) {
  *out = {};
  if (text.empty() || text.size() > kMaxServerText || !ShallowEnough(text, kMaxDepth)) return Reading::kBroken;
  Value v;
  std::string error, t;
  if (!hod::json::Parse(text, &v, &error) || !v.IsObject() || !Text(v, "t", 40, &t)) return Reading::kBroken;
  ServerMessage m;
  using Type = ServerMessage::Type;
  bool good = false;
  if (t == "opened") {
    m.type = Type::kOpened;
    good = Text(v, "room", kRoomNumberLength, &m.room) && m.room.size() == kRoomNumberLength && OnlyOf(m.room, kCodeSigns) && Member(v, "member", &m.member) &&
           m.member == kHostMember && ReadResume(v, &m.resume);
  } else if (t == "waiting") {
    m.type = Type::kWaiting;
    good = Member(v, "member", &m.member) && m.member != kHostMember && ReadResume(v, &m.resume);
  } else if (t == "resumed") {
    m.type = Type::kResumed;
    const Value* in = v.Get("admitted");
    good = Member(v, "member", &m.member) && in && in->type == Value::Type::Bool && Members(v, false, &m.members);
    m.admitted = good && in->boolean;
  } else if (t == "knock" || t == "joined" || t == "gone") {
    m.type = t == "knock" ? Type::kKnock : t == "joined" ? Type::kJoined : Type::kGone;
    good = Member(v, "member", &m.member);
  } else if (t == "admitted") {
    m.type = Type::kAdmitted;
    good = ReadPass(v, &m.pass) && Members(v, true, &m.members);
  } else if (t == "msg") {
    m.type = Type::kMessage;
    std::string d;
    good = Member(v, "from", &m.member) && Text(v, "d", kMaxData, &d);
    if (good && (d.empty() || !FromBase64(d, &m.data))) return Reading::kBadData;
  } else if (t == "pass") {
    m.type = Type::kPass;
    good = ReadPass(v, &m.pass);
  } else if (t == "error" || t == "closed") {
    m.type = t == "error" ? Type::kError : Type::kClosed;
    good = ReadWord(v, &m);
  } else {
    return Reading::kUnknown;
  }
  if (!good) return Reading::kBroken;
  *out = std::move(m);
  return Reading::kGood;
}

}  // namespace online::room
