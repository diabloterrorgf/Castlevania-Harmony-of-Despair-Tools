// openhod: the Online page's model (online_page.h).
#include "online_page.h"

#include <algorithm>
#include <cmath>
#include <iterator>
#include <utility>

#include "online/room/player_text.h"

namespace harmony::onlinepage {

namespace {

using hod::texts::Msg;
using hod::texts::Say;
namespace room = online::room;

constexpr const char* kPlay = "online.play";
constexpr const char* kNameFrom = "online.name_from";
constexpr const char* kName = "online.name";
constexpr const char* kWho = "online.who";
constexpr const char* kRoute = "online.steam_direct";
constexpr const char* kDirectToo = "online.direct_too";
constexpr const char* kRouter = "online.router";
constexpr const char* kPort = "online.port";
constexpr const char* kDiscord = "harmony.discord_presence";
constexpr const char* kDiscordMods = "harmony.discord_mods";
constexpr const char* kDiscordCodes = "harmony.discord_codes";

// "Invite only" goes out of the page here if the check with two Steam accounts shows that nobody gets in by the room's number
// (OPENHOD_ONLINE_PAGE.md §1); a value saved before then is still shown.
constexpr bool kInviteOnly = true;

struct Choice {
  Msg text;
  const char* value;
};
struct ChoiceRow {
  RowId id;
  const char* key;
  std::vector<Choice> choices;
};

const ChoiceRow* ChoicesOf(RowId id) {
  static const std::vector<ChoiceRow> rows = [] {
    const std::vector<Choice> on_off = {{Msg::kOff, "false"}, {Msg::kOn, "true"}};
    std::vector<Choice> who = {{Msg::kOlFriends, "friends"}};
    if (kInviteOnly) who.push_back({Msg::kOlInvited, "private"});
    who.push_back({Msg::kOlEveryone, "public"});
    return std::vector<ChoiceRow>{
        {RowId::kNameFrom, kNameFrom, {{Msg::kOlSteam, "steam"}, {Msg::kOlOwnName, "own"}}},
        {RowId::kPlay, kPlay, {{Msg::kOff, "off"}, {Msg::kOlCode, "code"}, {Msg::kOlSteam, "steam"}, {Msg::kOlDirect, "direct"}}},
        {RowId::kWho, kWho, who},
        {RowId::kRoute, kRoute, {{Msg::kOlRelayOnly, "false"}, {Msg::kOlRouteDirect, "true"}}},
        {RowId::kDirectToo, kDirectToo, on_off},
        {RowId::kRouter, kRouter, on_off},
        {RowId::kDiscord, kDiscord, on_off},
        {RowId::kDiscordCodes, kDiscordCodes, on_off},
        {RowId::kDiscordMods, kDiscordMods, on_off},
    };
  }();
  for (const ChoiceRow& r : rows)
    if (r.id == id) return &r;
  return nullptr;
}

LobbyKind KindOf(const std::string& who) {
  return who == "private" ? LobbyKind::kPrivate : who == "public" ? LobbyKind::kPublic : LobbyKind::kFriends;
}

// The big menu font's widths of 0x20-0x7E (03mlscv; src/hod/tests/font_widths.inc, held by the test).
constexpr uint8_t kWidths[] = {
    17, 8,  10, 26, 16, 27, 32, 5,  9,  9,  15, 24, 8,  10, 7,  12, 19, 16, 19, 19, 19, 18, 19, 19, 17, 18, 7,  8,
    24, 24, 24, 11, 31, 27, 22, 26, 27, 21, 18, 28, 29, 13, 13, 26, 21, 37, 29, 30, 20, 30, 27, 17, 24, 30, 28, 36,
    27, 25, 25, 8,  12, 8,  25, 18, 11, 16, 20, 17, 18, 18, 13, 19, 21, 10, 7,  21, 11, 31, 20, 18, 19, 19, 14, 13,
    14, 20, 20, 29, 19, 19, 16, 13, 6,  13, 25};
static_assert(std::size(kWidths) == 0x7F - 0x20);
constexpr float kOtherWidth = 32;

std::string Trimmed(std::string s) {
  const size_t a = s.find_first_not_of(' ');
  if (a == std::string::npos) return {};
  return s.substr(a, s.find_last_not_of(' ') - a + 1);
}

// `text` cut so that it fits with "..." at its end.
std::string Cut(std::string text, float scale, float room) {
  while (!text.empty() && scale * WidthOf(text + "...") > room) {
    while (text.size() > 1 && (static_cast<uint8_t>(text.back()) & 0xC0) == 0x80) text.pop_back();
    text.pop_back();
  }
  return text + "...";
}

const std::string kStars = "********";

bool OtherWayHelps(const std::string& w) {
  return w == "limit" || w == "unreachable" || w == "down" || w == "relay_unreachable" || w == "too_old";
}

}  // namespace

std::string CleanOwnName(std::string_view text) {
  std::string out;
  for (const char c : text)
    if (c >= 0x20 && c < 0x7F && c != '"' && c != '\\') out += c;
  out = Trimmed(out);
  if (out.size() > kNameBytes) out.resize(kNameBytes);
  return Trimmed(out);
}

std::string CleanPort(std::string_view text) {
  const std::string s = Trimmed(std::string(text));
  if (s.empty() || s.size() > 5 || !std::all_of(s.begin(), s.end(), [](char c) { return c >= '0' && c <= '9'; })) return {};
  const int v = std::stoi(s);
  return v >= kPortMin && v <= kPortMax ? std::to_string(v) : std::string();
}

float WidthOf(std::string_view text) {
  float w = 0;
  for (const char c : text) {
    const auto u = static_cast<uint8_t>(c);
    if (u >= 0x20 && u < 0x7F) w += kWidths[u - 0x20];
    else if ((u & 0xC0) != 0x80) w += kOtherWidth;
  }
  return w;
}

float Fit(std::string_view text, float scale, float room) {
  const float w = WidthOf(text);
  return w * scale > room ? room / w : scale;
}

std::vector<std::string> Wrap(std::string_view text, float scale, float room, size_t lines) {
  std::vector<std::string> out;
  std::string rest = Trimmed(std::string(text));
  while (!rest.empty() && out.size() < lines) {
    if (scale * WidthOf(rest) <= room) {
      out.push_back(std::exchange(rest, {}));
      break;
    }
    // the longest start of `rest` that ends at a space and fits
    size_t end = 0;
    for (size_t at = rest.find(' '); at != std::string::npos; at = rest.find(' ', at + 1)) {
      if (scale * WidthOf(std::string_view(rest).substr(0, at)) > room) break;
      end = at;
    }
    if (out.size() + 1 == lines || end == 0) {
      out.push_back(Cut(std::exchange(rest, {}), scale, room));
      break;
    }
    out.push_back(rest.substr(0, end));
    rest = Trimmed(rest.substr(end));
  }
  return out;
}

// ---- the letter picker

Picker::Picker(Kind kind, std::string text) : kind_(kind), text_(std::move(text)) {
  if (text_.size() > Most()) text_.resize(Most());
  page_ = kind_ == Kind::kName && text_.empty() ? 0 : 1;  // (a name begins with a capital)
}

const std::string& Picker::Cells() const {
  static const std::string pages[] = {"ABCDEFGHIJKLMNOPQRSTUVWXYZ0123456789", "abcdefghijklmnopqrstuvwxyz0123456789",
                                      "-_.'!?&+()#@:,;/=*~$%^[]{}<>|`"};
  static const std::string digits = "0123456789";
  return kind_ == Kind::kPort ? digits : pages[page_];
}

const std::vector<Picker::Key>& Picker::Keys() const {
  static const std::vector<Key> name = {Key::kLetters, Key::kSpace, Key::kDelete, Key::kDone};
  static const std::vector<Key> port = {Key::kDelete, Key::kDone};
  return kind_ == Kind::kPort ? port : name;
}

int Picker::InRow(int row) const {
  if (row >= Rows()) return static_cast<int>(Keys().size());
  return std::min(Columns(), static_cast<int>(Cells().size()) - row * Columns());
}

Picker::Said Picker::Move(int dx, int dy) {
  if (dy) {
    const int rows = Rows() + 1, was = InRow(row_), before = row_;
    row_ = ((row_ + dy) % rows + rows) % rows;
    const int now = InRow(row_);
    // (the keys lie under all the columns: the nearest one, and back to the middle of what it covers)
    if ((before == Rows()) != (row_ == Rows()))
      column_ = (2 * column_ + 1) * (row_ == Rows() ? now : Columns()) / (2 * (before == Rows() ? was : Columns()));
    column_ = std::clamp(column_, 0, now - 1);
  } else if (dx) {
    const int n = InRow(row_);
    column_ = ((column_ + dx) % n + n) % n;
  }
  return Said::kMoved;
}

Picker::Said Picker::Press() {
  const auto put = [&](char c) {
    if (text_.size() >= Most()) return Said::kRefused;
    text_ += c;
    return Said::kChanged;
  };
  if (!OnKeys()) return put(Cells()[static_cast<size_t>(row_ * Columns() + column_)]);
  switch (Keys()[static_cast<size_t>(column_)]) {
    case Key::kLetters:
      page_ = NextPage();
      row_ = Rows();  // (the signs have fewer lines; the cursor stays on its key)
      return Said::kMoved;
    case Key::kSpace:
      return put(' ');
    case Key::kDelete:
      if (text_.empty()) return Said::kRefused;
      text_.pop_back();
      return Said::kChanged;
    case Key::kDone:
      return Said::kDone;
  }
  return Said::kRefused;
}

Spot CellSpot(const Picker& p, int cell) {
  const float column = static_cast<float>(cell % p.Columns()), row = static_cast<float>(cell / p.Columns());
  if (p.kind() == Picker::Kind::kPort) return {1312 + 110 * column, 540 + 80 * row};
  return {1312 + 95 * column, 490 + 46 * row};
}

KeyLine LayKeys(const std::vector<std::string>& texts) {
  // (kDrawn: a line is drawn wider than its letters' widths, test_texts.cpp; the hand's farthest swing may touch the key before)
  constexpr float kLeft = 1300, kRight = 1806, kBetween = kHandWide - 12, kDrawn = 1.084f;
  float wide = 0;
  for (const std::string& t : texts) wide += kDrawn * WidthOf(t);
  KeyLine line;
  line.y = 768;
  line.scale = std::min(kKeyScale, (kRight - kLeft - kBetween * static_cast<float>(texts.size() - 1)) / std::max(wide, 1.0f));
  float x = kLeft;
  for (const std::string& t : texts) {
    line.x.push_back(x);
    x += line.scale * kDrawn * WidthOf(t) + kBetween;
  }
  return line;
}

Spot HandSpot(const Picker& p, const KeyLine& keys) {
  constexpr float kNear = 4;  // (its finger ends some units left of where it is put)
  if (p.OnKeys()) return {keys.x[static_cast<size_t>(p.Column())] + kNear, keys.y};
  const int cell = p.Row() * p.Columns() + p.Column();
  const Spot s = CellSpot(p, cell);
  return {s.x - kCellScale * WidthOf(std::string_view(p.Cells()).substr(static_cast<size_t>(cell), 1)) / 2 + kNear, s.y};
}

// ---- the left page

Quality QualityOf(int ping_ms, float loss) {
  if (ping_ms < 0) return Quality::kUnknown;
  const float lost = std::max(loss, 0.f);
  return ping_ms < 80 && lost < 0.01f ? Quality::kGood : ping_ms < 150 && lost < 0.03f ? Quality::kFair : Quality::kPoor;
}

bool Status::operator==(const Status& o) const {
  const auto same = [](const MemberRow& a, const MemberRow& b) {
    return a.name == b.name && a.way == b.way && a.ping == b.ping && a.word == b.word;
  };
  return std::equal(std::begin(lines), std::end(lines), std::begin(o.lines)) && room == o.room &&
         std::equal(members.begin(), members.end(), o.members.begin(), o.members.end(), same) &&
         std::equal(std::begin(notes), std::end(notes), std::begin(o.notes)) &&
         std::equal(std::begin(codes), std::end(codes), std::begin(o.codes));
}

Status Model::Left() const {
  using State = Now::State;
  const Now now = b_.Look();
  Status s;
  const bool online = now.state == State::kOpen || now.state == State::kIn;
  const std::string play = b_.Phone() ? "off" : Read(kPlay);

  if (online) {
    if (now.host) {
      s.lines[0] = Say(now.steam ? Msg::kOlOurSteam : Msg::kOlOurDirect);
      if (now.code) {
        s.lines[1] = Say(Msg::kOlRoomCodeNow);
        s.lines[2] = Say(Msg::kOlNoAddress);
      } else if (now.steam) {
        s.lines[1] = Say(now.who == LobbyKind::kFriends ? Msg::kOlFriendsNow
                         : now.who == LobbyKind::kPrivate ? Msg::kOlInvitedNow : Msg::kOlEveryoneNow);
        if (now.takes_direct)
          s.lines[2] = Say(now.lan_only ? Msg::kOlPortLan : Msg::kOlPortOpen, {std::to_string(!now.lan_only && now.outside_port ? now.outside_port : now.port)});
      } else {
        s.lines[1] = Say(Msg::kOlCodeNow);
        s.lines[2] = Say(now.lan_only ? Msg::kOlPortLan : Msg::kOlPortOpen, {std::to_string(!now.lan_only && now.outside_port ? now.outside_port : now.port)});
      }
    } else {
      s.lines[0] = Say(Msg::kOlTheirs);
    }
    // (the game goes on without the room server until its last pass from there runs out)
    if (now.ending && now.ends && now.word != online::room::word::kLimit) s.lines[2] = Say(Msg::kOlCodesEnding, {room::When(now.ends, "%H:%M")});
    else if ((now.ending || now.server == Now::Server::kLimit) && now.ends) s.lines[2] = Say(Msg::kOlCodesEnd, {room::When(now.ends, "%H:%M")});
    else if (now.server == Now::Server::kAway) s.lines[2] = Say(Msg::kOlCodesAway);
    if (now.by_starter) s.notes[1] = Say(Msg::kOlByStarter);
  } else if (now.state == State::kStarting) {
    s.lines[0] = Say(Msg::kOlStarting);
  } else if (now.state == State::kJoining) {
    s.lines[0] = Say(Msg::kOlJoining);
  } else {
    s.lines[0] = Say(now.state == State::kFailed ? Msg::kOlFailed : now.state == State::kLeft ? Msg::kOlLeft : Msg::kOlNotOnline);
    if (const std::string word = now.state == State::kFailed ? room::PlayerText(now.word, now.until) : std::string(); !word.empty()) {
      // (said here and left to the player: a direct room shows the address, so it is never opened instead by itself)
      s.lines[1] = word;
      if (OtherWayHelps(now.word) && !b_.Phone()) s.lines[2] = Say(b_.HasSteam() ? Msg::kOlCodesElse : Msg::kOlCodesElseDirect);
    } else if (now.state == State::kFailed && !now.why.empty()) {
      const auto why = Wrap(now.why, kLineScale, kLineRoom, 2);
      for (size_t i = 0; i < why.size(); ++i) s.lines[1 + i] = why[i];
    } else if (b_.Phone()) {
      s.lines[1] = Say(Msg::kOlPhone);
    } else if (play == "steam") {
      const LobbyKind who = KindOf(Read(kWho));
      s.lines[1] = Say(who == LobbyKind::kFriends ? Msg::kOlNextFriends
                       : who == LobbyKind::kPrivate ? Msg::kOlNextInvited : Msg::kOlNextEveryone);
      if (Read(kDirectToo) == "true") s.lines[2] = Say(Msg::kOlNextCodeToo);
    } else {
      s.lines[1] = Say(play == "direct" ? Msg::kOlNextDirect : play == "code" ? Msg::kOlNextCode : Msg::kOlNextOff);
    }
  }

  if (online) {
    s.room = Say(Msg::kOlRoom, {std::to_string(now.members.size())});
    for (const auto& m : now.members) {
      if (s.members.size() == kMemberRows) break;
      MemberRow r;
      r.name = m.name;
      if (m.self) {
        r.way = Say(m.host ? Msg::kOlYouHost : Msg::kOlYou);
      } else {
        using Way = online::game::NowMember::Way;
        switch (m.way) {
          case Way::kSteam: r.way = Say(Msg::kOlSteamDirect); break;
          case Way::kSteamRelay: r.way = Say(Msg::kOlRelay); break;
          case Way::kDirect: r.way = Say(Msg::kOlWayDirect); break;
          case Way::kCloud: r.way = Say(Msg::kOlWayRelay); break;
          case Way::kThroughHost: r.way = Say(Msg::kOlViaHost); break;
          default: break;
        }
        r.quality = QualityOf(m.ping_ms, m.loss);
        r.ping = m.ping_ms >= 0 ? std::to_string(std::min(m.ping_ms, 9999)) + " ms" : "-";
        r.word = r.quality == Quality::kGood ? Say(Msg::kOlGood) : r.quality == Quality::kFair ? Say(Msg::kOlFair)
                 : r.quality == Quality::kPoor ? Say(Msg::kOlPoor) : std::string();
      }
      s.members.push_back(std::move(r));
    }
  }
  if (now.steam ? now.state != State::kOff && now.state != State::kLeft : now.state == State::kOff && play == "steam")
    s.notes[0] = Say(Msg::kOlSpacewar);
  size_t at = 0;
  if (now.lobby) s.codes[at++] = Say(Msg::kOlRoomNumber, {shown_ ? std::to_string(now.lobby) : kStars});
  if (!now.join.empty()) s.codes[at++] = Say(now.code ? Msg::kOlRoomCode : Msg::kOlDirectCode, {shown_ ? now.join : kStars});
  return s;
}

// ---- the rows

Codes CodesOf(const Now& now) {
  return {now.lobby ? std::to_string(now.lobby) : std::string(), now.code ? std::string() : now.join, now.code ? now.join : std::string()};
}

Invite InviteOf(const Now& now, std::string* text) {
  text->clear();
  using State = Now::State;
  if (now.state == State::kOff || now.state == State::kFailed || now.state == State::kLeft) return Invite::kOffline;
  if (now.state == State::kStarting || now.state == State::kJoining) return Invite::kNotYet;
  const Codes codes = CodesOf(now);
  if (!codes.code.empty()) {
    *text = codes.code;
    return Invite::kRoomCode;
  }
  if (!codes.room.empty()) {
    *text = codes.room;
    return codes.direct.empty() ? Invite::kRoom : Invite::kRoomAndCode;
  }
  if (!codes.direct.empty()) {
    *text = codes.direct;
    return now.lan_only ? Invite::kHomeCode : Invite::kCode;
  }
  return now.host || now.steam || now.code ? Invite::kNotYet : Invite::kHostHasIt;
}

const char* NameOf(Invite what) {
  switch (what) {
    case Invite::kRoomCode: return "room code copied";
    case Invite::kRoom: return "room number copied";
    case Invite::kRoomAndCode: return "room number copied (there is a direct code, too)";
    case Invite::kCode: return "direct code copied";
    case Invite::kHomeCode: return "direct code copied (home network only)";
    case Invite::kNotYet: return "nothing copied: no room yet";
    case Invite::kHostHasIt: return "nothing copied: only the host has the code";
    case Invite::kOffline: break;
  }
  return "nothing copied: not online";
}

bool Model::TakesDirect() const {
  const std::string play = Read(kPlay);
  return play == "direct" || (play == "steam" && Read(kDirectToo) == "true");
}

bool Model::Pending() const {
  for (const char* key : {kPlay, kNameFrom, kName, kWho, kRoute, kDirectToo, kRouter, kPort}) {
    if (Read(key) == b_.AtStart(key)) continue;
    // (a change that counts at once, or not at all while nothing is played online)
    if (key == kWho && b_.Look().lobby) continue;
    if (key != kPlay && Read(kPlay) == "off" && b_.AtStart(kPlay) == "off") continue;
    return true;
  }
  if (b_.HasDiscord() && Read(kDiscord) != b_.AtStart(kDiscord)) return true;
  if (b_.HasDiscord() && Read(kDiscord) == "true" && Read(kDiscordMods) != b_.AtStart(kDiscordMods)) return true;
  if (b_.HasDiscord() && Read(kDiscord) == "true" && Read(kPlay) == "code" && Read(kDiscordCodes) != b_.AtStart(kDiscordCodes)) return true;
  const Now now = b_.Look();  // (back into a room of our own)
  return (now.state == Now::State::kFailed || now.state == Now::State::kLeft) && Read(kPlay) != "off";
}

std::vector<RowId> Model::Visible() const {
  const Now now = b_.Look();
  const std::string play = Read(kPlay);
  const bool phone = b_.Phone(), steam = b_.HasSteam();
  std::vector<RowId> out;
  const auto add = [&](RowId id, bool when) {
    if (when) out.push_back(id);
  };
  add(RowId::kNameFrom, steam);
  add(RowId::kName, true);
  add(RowId::kPlay, !phone);
  add(RowId::kWho, !phone && (play == "steam" || (now.steam && now.host && now.lobby)));
  add(RowId::kRoute, steam);  // (a room joined from the Mod Loader or Discord goes by it, too)
  add(RowId::kDirectToo, !phone && play == "steam");
  add(RowId::kRouter, !phone && b_.HasRouter() && TakesDirect());
  add(RowId::kPort, phone || TakesDirect());
  const Codes codes = CodesOf(now);
  add(RowId::kCopyRoomCode, !codes.code.empty());
  add(RowId::kCopyRoom, !codes.room.empty());
  add(RowId::kCopyCode, !codes.direct.empty());
  add(RowId::kShowCodes, !codes.code.empty() || !codes.room.empty() || !codes.direct.empty());
  add(RowId::kDiscord, b_.HasDiscord());
  add(RowId::kDiscordCodes, b_.HasDiscord() && Read(kDiscord) == "true" && (play == "code" || now.code));
  add(RowId::kDiscordMods, b_.HasDiscord() && Read(kDiscord) == "true");
  add(RowId::kRestart, asking_ || (!phone && b_.CanRestart() && Pending()));
  return out;
}

std::string Model::Label(RowId id) const {
  static constexpr Msg kLabels[] = {Msg::kOlNameFrom, Msg::kOlName,     Msg::kOlPlay,     Msg::kOlWho,
                                    Msg::kOlRoute, Msg::kOlDirectToo, Msg::kOlRouter,   Msg::kOlPort,     Msg::kOlCopyRoomCode, Msg::kOlCopyRoom,
                                    Msg::kOlCopyCode,  Msg::kOlShowCodes, Msg::kOlDiscord, Msg::kOlDiscordCodes, Msg::kOlDiscordMods,
                                    Msg::kOlRestart};
  static_assert(std::size(kLabels) == static_cast<size_t>(RowId::kCount));
  return Say(kLabels[static_cast<size_t>(id)]);
}

std::string Model::ValueText(RowId id) const {
  switch (id) {
    case RowId::kName: {
      const std::string name = Read(kName);
      return (name.empty() ? std::string("-") : name) + " *";
    }
    case RowId::kPort:
      return "< " + Read(kPort) + " > *";
    case RowId::kCopyRoomCode:
    case RowId::kCopyRoom:
    case RowId::kCopyCode:
    case RowId::kRestart:
      return Say(Msg::kOlPressA);
    case RowId::kShowCodes:
      return "< " + Say(shown_ ? Msg::kOlShown : Msg::kOlHidden) + " >";
    default:
      break;
  }
  const ChoiceRow& row = *ChoicesOf(id);
  const std::string value = Read(row.key);
  std::string text = value;
  if (id == RowId::kWho && value == "private") text = Say(Msg::kOlInvited);
  for (const Choice& c : row.choices)
    if (value == c.value) text = Say(c.text);
  return "< " + text + " >" + (id == RowId::kWho ? "" : " *");
}

std::string Model::HelpText(RowId id) const {
  if (asking_) return Say(b_.Look().members.size() > 1 && b_.Look().host ? Msg::kOlRestartRoom : Msg::kOlRestartAsk);
  if (!message_.empty()) return message_;
  switch (id) {
    case RowId::kNameFrom: return Say(Msg::kOlNameFromHelp);
    case RowId::kName: return Say(Msg::kOlNameHelp);
    case RowId::kPlay: {
      const std::string play = Read(kPlay);
      return Say(play == "code" ? Msg::kOlPlayCodeHelp : play == "steam" ? Msg::kOlPlaySteamHelp : play == "direct" ? Msg::kOlPlayDirectHelp : Msg::kOlPlayOffHelp);
    }
    case RowId::kWho: {
      const LobbyKind who = KindOf(Read(kWho));
      return Say(who == LobbyKind::kFriends ? Msg::kOlFriendsHelp : who == LobbyKind::kPrivate ? Msg::kOlInvitedHelp : Msg::kOlEveryoneHelp);
    }
    case RowId::kRoute: return Say(Read(kRoute) == "true" ? Msg::kOlRouteDirectHelp : Msg::kOlRouteRelayHelp);
    case RowId::kDirectToo: return Say(Msg::kOlDirectTooHelp);
    case RowId::kRouter: return Say(Msg::kOlRouterHelp);
    case RowId::kPort: return Say(Msg::kOlPortHelp);
    case RowId::kCopyRoomCode: return Say(Msg::kOlCopyRoomCodeHelp);
    case RowId::kCopyRoom: return Say(Msg::kOlCopyRoomHelp);
    case RowId::kCopyCode: return Say(Msg::kOlCopyCodeHelp);
    case RowId::kShowCodes: return Say(Msg::kOlShowCodesHelp);
    case RowId::kDiscord: return Say(Msg::kOlDiscordHelp);
    case RowId::kDiscordCodes: return Say(Msg::kOlDiscordCodesHelp);
    case RowId::kDiscordMods: return Say(Msg::kOlDiscordModsHelp);
    case RowId::kRestart: return Say(Msg::kOlRestartHelp);
    case RowId::kCount: break;
  }
  return {};
}

bool Model::Write(const char* key, const std::string& value) {
  if (Read(key) == value) return false;
  std::string why;
  if (b_.Set(key, value, &why)) return true;
  message_ = Say(Msg::kNotChanged, {why});
  return false;
}

Model::Did Model::Step(RowId id, int dir) {
  message_.clear();
  asking_ = false;
  const auto did = [](bool changed) { return changed ? Did::kChanged : Did::kNothing; };
  if (dir == 0) return Did::kNothing;
  if (id == RowId::kShowCodes) {
    shown_ = !shown_;
    return Did::kChanged;
  }
  if (id == RowId::kPort) {
    const std::string now = CleanPort(Read(kPort));
    const int port = (now.empty() ? 47661 : std::stoi(now)) + (dir > 0 ? 1 : -1);
    return did(Write(kPort, std::to_string(port < kPortMin ? kPortMax : port > kPortMax ? kPortMin : port)));
  }
  const ChoiceRow* row = ChoicesOf(id);
  if (!row) return Did::kNothing;
  const int n = static_cast<int>(row->choices.size());
  const std::string value = Read(row->key);
  int cur = -1;
  for (int i = 0; i < n; ++i)
    if (value == row->choices[static_cast<size_t>(i)].value) cur = i;
  int next = cur < 0 ? 0 : ((cur + (dir > 0 ? 1 : -1)) % n + n) % n;
  if (id == RowId::kPlay && !b_.HasCodes() && std::string_view(row->choices[static_cast<size_t>(next)].value) == "code")
    next += dir > 0 ? 1 : -1;
  if (!Write(row->key, row->choices[static_cast<size_t>(next)].value)) return Did::kNothing;
  if (id == RowId::kWho) b_.SetWho(KindOf(Read(kWho)));  // (the open room follows; without one it is for the next start)
  return Did::kChanged;
}

Model::Did Model::Press(RowId id) {
  const bool was_asking = std::exchange(asking_, false);
  switch (id) {
    case RowId::kName:
    case RowId::kPort:
      message_.clear();
      return Did::kPick;
    case RowId::kCopyRoomCode:
    case RowId::kCopyRoom:
    case RowId::kCopyCode: {
      const Codes codes = CodesOf(b_.Look());
      const std::string& code = id == RowId::kCopyCode ? codes.direct : id == RowId::kCopyRoomCode ? codes.code : codes.room;
      if (code.empty()) return Did::kNothing;
      b_.Copy(code);
      message_ = Say(Msg::kOlCopied);
      return Did::kChanged;
    }
    case RowId::kRestart:
      if (was_asking) return Did::kRestart;
      message_.clear();
      asking_ = true;
      return Did::kChanged;
    default:
      return Step(id, +1);
  }
}

bool Model::Back() { return std::exchange(asking_, false); }

bool Model::Typed(RowId id, const std::string& text) {
  message_.clear();
  if (id == RowId::kPort) {
    const std::string port = CleanPort(text);
    if (port.empty()) {
      message_ = Say(Msg::kOlBadPort);
      return false;
    }
    Write(kPort, port);
    return true;
  }
  Write(kName, CleanOwnName(text));
  return true;
}

}  // namespace harmony::onlinepage
