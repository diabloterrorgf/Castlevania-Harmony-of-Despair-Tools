// The Online page's model (src/online_page.h): its rows and what they write, the left page's words, the letter picker, names
// and ports as they are kept. Run by src/tests/run_tests.cmd.
#include <algorithm>
#include <cmath>
#include <cstdint>
#include <cstdio>
#include <iterator>
#include <map>
#include <string>
#include <vector>

#include "../hod/texts.h"
#include "../online_page.h"

using namespace harmony::onlinepage;
using online::game::NowMember;
using State = Now::State;

namespace {

struct Width {
  uint32_t code;
  int width;
};
#include "../online/room/player_text.h"
#include "../hod/tests/font_widths.inc"

int g_failures = 0;
#define CHECK(cond)                                               \
  do {                                                            \
    if (!(cond)) {                                                \
      std::printf("FAIL %s:%d: %s\n", __FILE__, __LINE__, #cond); \
      ++g_failures;                                               \
    }                                                             \
  } while (0)

class Fake final : public Backend {
 public:
  std::map<std::string, std::string> now{{"online.play", "off"},         {"online.name_from", "steam"},
                                         {"online.name", ""},            {"online.who", "friends"},
                                         {"online.steam_direct", "false"}, {"online.direct_too", "false"}, {"online.router", "true"},
                                         {"online.port", "47661"},       {"harmony.discord_presence", "true"},
                                         {"harmony.discord_mods", "true"},      {"harmony.discord_codes", "false"}};
  std::map<std::string, std::string> start = now;
  Now game;
  bool codes = false;
  bool steam = true, router = true, phone = false, discord = false, restart = true, refuse = false;
  std::string copied;
  std::vector<LobbyKind> who;

  std::string Get(const std::string& key) override { return now.at(key); }
  bool Set(const std::string& key, const std::string& value, std::string* why) override {
    if (refuse) return *why = "no", false;
    now.at(key) = value;
    return true;
  }
  std::string AtStart(const std::string& key) override { return start.at(key); }
  Now Look() override { return game; }
  bool SetWho(LobbyKind k) override { return who.push_back(k), game.lobby != 0; }
  void Copy(const std::string& text) override { copied = text; }
  bool HasSteam() override { return steam; }
  bool HasCodes() override { return codes; }
  bool HasRouter() override { return router; }
  bool Phone() override { return phone; }
  bool HasDiscord() override { return discord; }
  bool CanRestart() override { return restart; }
};

bool Has(const Model& m, RowId id) {
  const auto v = m.Visible();
  return std::find(v.begin(), v.end(), id) != v.end();
}
using Did = Model::Did;

void Rows() {
  Fake f;
  Model m(f);
  CHECK((m.Visible() == std::vector<RowId>{RowId::kNameFrom, RowId::kName, RowId::kPlay, RowId::kRoute}));
  CHECK(m.ValueText(RowId::kPlay) == "< Off > *" && m.ValueText(RowId::kName) == "- *");
  CHECK(m.Step(RowId::kPlay, +1) == Did::kChanged && f.now["online.play"] == "steam");
  CHECK((m.Visible() == std::vector<RowId>{RowId::kNameFrom, RowId::kName, RowId::kPlay, RowId::kWho, RowId::kRoute, RowId::kDirectToo, RowId::kRestart}));
  CHECK(m.Step(RowId::kDirectToo, -1) == Did::kChanged && f.now["online.direct_too"] == "true");
  CHECK(Has(m, RowId::kRouter) && Has(m, RowId::kPort));
  CHECK(m.ValueText(RowId::kPort) == "< 47661 > *" && m.ValueText(RowId::kWho) == "< Friends >");
  CHECK(m.Step(RowId::kPort, -1) == Did::kChanged && f.now["online.port"] == "47660");
  f.now["online.port"] = "65535";
  m.Step(RowId::kPort, +1);
  CHECK(f.now["online.port"] == "1024");
  m.Step(RowId::kPort, -1);
  CHECK(f.now["online.port"] == "65535");
  CHECK(m.Step(RowId::kPlay, +1) == Did::kChanged && f.now["online.play"] == "direct");
  CHECK(!Has(m, RowId::kWho) && !Has(m, RowId::kDirectToo) && Has(m, RowId::kRouter) && Has(m, RowId::kPort));
  CHECK(m.Step(RowId::kPlay, +1) == Did::kChanged && f.now["online.play"] == "off");
  // off as at the start: the rest that changed means nothing, so there is nothing to restart for
  CHECK(!Has(m, RowId::kRestart));

  CHECK(m.ValueText(RowId::kRoute) == "< Relay only > *" && m.HelpText(RowId::kRoute).find("can't see") != std::string::npos);
  CHECK(m.Step(RowId::kRoute, +1) == Did::kChanged && f.now["online.steam_direct"] == "true" &&
        m.HelpText(RowId::kRoute).find("can see") != std::string::npos);
  f.now["online.steam_direct"] = "false";

  // Every value of "Who can join", back to the first one
  f.now["online.play"] = "steam";
  std::vector<std::string> seen;
  for (int i = 0; i < 3; ++i) m.Step(RowId::kWho, +1), seen.push_back(f.now["online.who"]);
  CHECK((seen == std::vector<std::string>{"private", "public", "friends"}));
  CHECK((f.who == std::vector<LobbyKind>{LobbyKind::kPrivate, LobbyKind::kPublic, LobbyKind::kFriends}));

  // A refused write: nothing changed, and the help line says so until the cursor moves
  f.refuse = true;
  CHECK(m.Step(RowId::kPlay, +1) == Did::kNothing && f.now["online.play"] == "steam");
  CHECK(m.HelpText(RowId::kPlay).find("no") != std::string::npos);
  m.Moved();
  CHECK(m.HelpText(RowId::kPlay) == hod::texts::Say(hod::texts::Msg::kOlPlaySteamHelp));

  // A system where nobody can ask the router: no row for it; the port stays
  Fake linux_pc;
  linux_pc.router = false;
  linux_pc.now["online.play"] = "direct";
  CHECK(!Has(Model(linux_pc), RowId::kRouter) && Has(Model(linux_pc), RowId::kPort));

  // No Steam (a system without it); a phone, whose app starts online
  Fake none;
  none.steam = false;
  CHECK((Model(none).Visible() == std::vector<RowId>{RowId::kName, RowId::kPlay}));
  none.phone = true;
  none.now["online.play"] = "direct";
  CHECK((Model(none).Visible() == std::vector<RowId>{RowId::kName, RowId::kPort}));
  CHECK(Model(none).Left().lines[1] == hod::texts::Say(hod::texts::Msg::kOlPhone));

  Fake disc;
  CHECK(!Has(Model(disc), RowId::kDiscord));
  disc.discord = true;
  Model d(disc);
  CHECK(Has(d, RowId::kDiscord) && !Has(d, RowId::kRestart));
  d.Step(RowId::kDiscord, +1);
  CHECK(disc.now["harmony.discord_presence"] == "false" && Has(d, RowId::kRestart));
  // Naming the mods: only while Discord is on; a change that means nothing asks for no restart
  CHECK(!Has(d, RowId::kDiscordMods) && !Has(Model(f), RowId::kDiscordMods));
  d.Step(RowId::kDiscord, +1);
  CHECK(Has(d, RowId::kDiscordMods) && !Has(d, RowId::kRestart) && d.ValueText(RowId::kDiscordMods) == "< On > *");
  CHECK(d.HelpText(RowId::kDiscordMods) == hod::texts::Say(hod::texts::Msg::kOlDiscordModsHelp));
  CHECK(d.Label(RowId::kDiscordMods) == "Name mods" && d.Label(RowId::kRestart) == "Restart now");
  d.Step(RowId::kDiscordMods, +1);
  CHECK(disc.now["harmony.discord_mods"] == "false" && Has(d, RowId::kRestart));
  disc.discord = false;
  CHECK(!Has(d, RowId::kDiscordMods) && !Has(d, RowId::kRestart));
}

void CodeRows() {
  Fake f;
  Model m(f);
  f.game.state = State::kOpen, f.game.host = f.game.steam = f.game.takes_direct = true;
  f.game.lobby = 109775241234567890ull, f.game.join = "192.0.2.7:47661#ABCDEFGHIJKLMNOPQRSTUVWXYZ", f.game.port = 47661;
  CHECK(Has(m, RowId::kCopyRoom) && Has(m, RowId::kCopyCode) && Has(m, RowId::kShowCodes) && Has(m, RowId::kWho));
  Status s = m.Left();
  CHECK(s.codes[0] == "Room number: ********" && s.codes[1] == "Direct code: ********");
  CHECK(m.Press(RowId::kCopyRoom) == Did::kChanged && f.copied == "109775241234567890");
  CHECK(m.HelpText(RowId::kCopyRoom) == hod::texts::Say(hod::texts::Msg::kOlCopied));
  CHECK(m.Press(RowId::kCopyCode) == Did::kChanged && f.copied == f.game.join);
  CHECK(m.Left().codes[1].find("192") == std::string::npos);  // (copied, not shown)
  m.Step(RowId::kShowCodes, +1);
  CHECK(m.Left().codes[0] == "Room number: 109775241234567890" && m.Left().codes[1] == "Direct code: " + f.game.join);
  CHECK(Model(f).Left().codes[1].find("192") == std::string::npos);  // (hidden again each time the page opens)
  // A guest: the room's number, no code of ours
  f.game.host = false, f.game.join.clear();
  CHECK(Has(m, RowId::kCopyRoom) && !Has(m, RowId::kCopyCode) && !Has(m, RowId::kWho));
  // The open room is gone between the look and the press
  f.game = {};
  f.copied.clear();
  CHECK(m.Press(RowId::kCopyCode) == Did::kNothing && f.copied.empty());
}

// Rooms with a room code: the first way after Off, a code to copy, no address and no port anywhere.
void RoomCodes() {
  using harmony::onlinepage::Invite;
  using hod::texts::Msg;
  using hod::texts::Say;
  const std::string code = "K7QM-4XTR-9BHD";
  Fake f;
  Model m(f);
  std::vector<std::string> seen;
  const auto round = [&](int dir) {
    seen.clear();
    do m.Step(RowId::kPlay, dir), seen.push_back(f.now["online.play"]);
    while (seen.back() != "off" && seen.size() < 9);
    return seen;
  };
  CHECK((round(+1) == std::vector<std::string>{"steam", "direct", "off"}));  // (a build without them)
  CHECK((round(-1) == std::vector<std::string>{"direct", "steam", "off"}));
  f.codes = true;
  CHECK((round(+1) == std::vector<std::string>{"code", "steam", "direct", "off"}));
  CHECK((round(-1) == std::vector<std::string>{"direct", "steam", "code", "off"}));
  m.Step(RowId::kPlay, +1);
  CHECK(m.ValueText(RowId::kPlay) == "< Room code > *" && m.HelpText(RowId::kPlay) == Say(Msg::kOlPlayCodeHelp));
  for (const RowId id : {RowId::kWho, RowId::kDirectToo, RowId::kRouter, RowId::kPort, RowId::kCopyRoomCode}) CHECK(!Has(m, id));
  CHECK(Has(m, RowId::kRestart) && m.Left().lines[1] == Say(Msg::kOlNextCode) && m.Left().notes[0].empty());

  f.game.state = State::kOpen, f.game.host = f.game.code = true, f.game.join = code;
  f.game.members = {{"Me", true, true, NowMember::Way::kUnknown, 0, 0.f}, {"A", false, false, NowMember::Way::kCloud, 41, 0.f}};
  Status s = m.Left();
  CHECK(s.lines[1] == Say(Msg::kOlRoomCodeNow) && s.lines[2] == Say(Msg::kOlNoAddress) && s.members[1].way == "relay");
  CHECK(s.codes[0] == "Room code: ********" && s.codes[1].empty());
  CHECK(Has(m, RowId::kCopyRoomCode) && !Has(m, RowId::kCopyRoom) && !Has(m, RowId::kCopyCode) && Has(m, RowId::kShowCodes));
  CHECK(m.Press(RowId::kCopyRoomCode) == Did::kChanged && f.copied == code && m.Left().codes[0] == "Room code: ********");
  m.Step(RowId::kShowCodes, +1);
  CHECK(m.Left().codes[0] == "Room code: " + code);
  std::string text;
  CHECK(harmony::onlinepage::InviteOf(f.game, &text) == Invite::kRoomCode && text == code);
  f.game.host = false;  // (a guest can bring others, too)
  CHECK(harmony::onlinepage::InviteOf(f.game, &text) == Invite::kRoomCode && text == code);
  f.game.server = Now::Server::kAway;
  CHECK(m.Left().lines[2] == Say(Msg::kOlCodesAway));
  f.game.server = Now::Server::kLimit, f.game.ends = 1798761600;
  CHECK(m.Left().lines[2].size() > 6 && m.Left().lines[2].find(':', m.Left().lines[2].size() - 5) != std::string::npos);  // "...ends at 12:00."
  // No new pass twice: when it ends, whatever the line to the server says; the reason is the notice's
  for (const Now::Server line : {Now::Server::kOk, Now::Server::kAway, Now::Server::kNone}) {
    f.game.server = line, f.game.ending = true, f.game.word = "down";
    CHECK(m.Left().lines[2] == Say(Msg::kOlCodesEnding, {online::room::When(f.game.ends, "%H:%M")}));
    f.game.word = "limit";
    CHECK(m.Left().lines[2] == Say(Msg::kOlCodesEnd, {online::room::When(f.game.ends, "%H:%M")}));
  }
  const std::string at = online::room::When(f.game.ends, "%H:%M");
  CHECK(online::room::EndingText("down", f.game.ends) == "This room ends at " + at + ": room codes don't work right now.");
  CHECK(online::room::EndingText("limit", f.game.ends).find("used up") != std::string::npos);
  CHECK(online::room::EndingText("unreachable", f.game.ends).find("reached") != std::string::npos);
  f.game.ending = false, f.game.word.clear();
  f.game.server = Now::Server::kOk;
  f.game.join.clear();
  CHECK(harmony::onlinepage::InviteOf(f.game, &text) == Invite::kNotYet && text.empty());

  // Discord's Join in such a room: a switch of its own, off by itself, and only there
  CHECK(!Has(m, RowId::kDiscordCodes));
  f.discord = true, f.game = {}, f.start = f.now;
  CHECK(Has(m, RowId::kDiscordCodes) && m.ValueText(RowId::kDiscordCodes) == "< Off > *" && !Has(m, RowId::kRestart));
  m.Step(RowId::kDiscordCodes, +1);
  CHECK(f.now["harmony.discord_codes"] == "true" && Has(m, RowId::kRestart) && m.HelpText(RowId::kDiscordCodes) == Say(Msg::kOlDiscordCodesHelp));
  f.now["online.play"] = f.start["online.play"] = "steam";
  CHECK(!Has(m, RowId::kDiscordCodes) && !Has(m, RowId::kRestart));
  f.now = f.start, f.now["online.play"] = "code", f.discord = false;

  // It did not work: why, and the other ways; the choice stays the player's
  f.game = {};
  f.game.state = State::kFailed, f.game.code = true, f.game.why = "log words", f.game.word = "down";
  s = m.Left();
  CHECK(s.lines[0] == Say(Msg::kOlFailed) && s.lines[1] == Say(Msg::kOlCodesDown) && s.lines[2] == Say(Msg::kOlCodesElse));
  CHECK(f.now["online.play"] == "code" && Has(m, RowId::kRestart));
  f.game.word = "limit";
  CHECK(m.Left().lines[1] == Say(Msg::kOlCodesDown));
  f.game.until = 4102488000;  // (a day far away, whenever this runs)
  CHECK(m.Left().lines[1].find("2100-01-0") != std::string::npos);
  f.game.until = static_cast<int64_t>(std::time(nullptr)) + 3 * 3600;
  CHECK(m.Left().lines[1] == Say(Msg::kOlCodesUntilTime, {online::room::When(f.game.until, "%H:%M")}));
  f.steam = false, f.game.word = "relay_unreachable";
  CHECK(m.Left().lines[1] == Say(Msg::kOlCodesUdp) && m.Left().lines[2] == Say(Msg::kOlCodesElseDirect));
  const std::pair<const char*, Msg> own[] = {{"no_room", Msg::kOlCodeUnknown}, {"wrong_key", Msg::kOlCodeUnknown}, {"door_closed", Msg::kOlCodeClosed},
                                             {"full", Msg::kOlCodeFull}, {"room_over", Msg::kOlCodeOver}, {"replaced", Msg::kOlCodeReplaced},
                                             {"slow_down", Msg::kOlCodesSlow}};
  for (const auto& [word, msg] : own) {
    f.game.word = word;
    CHECK(m.Left().lines[1] == Say(msg) && m.Left().lines[2].empty());
  }
  CHECK(online::room::PlayerPhrase("full", 0) == "The room is full" && online::room::PlayerPhrase("refused", 0).empty());
  for (const char* word : {"refused", "other_version", "", "new one"}) {
    f.game.word = word;  // (the game's own sentence)
    CHECK(m.Left().lines[1] == "log words");
  }
}

// The lobby's invite entries: the Steam room's number before the direct code, and what the window says.
void Inviting() {
  using harmony::onlinepage::Invite;
  using harmony::onlinepage::InviteOf;
  const std::string code = "192.0.2.7:47661#ABCDEFGHIJKLMNOPQRSTUVWXYZ", number = "109775241234567890";
  std::string text = "old";
  Now n;
  CHECK(InviteOf(n, &text) == Invite::kOffline && text.empty());
  n.state = State::kStarting, n.host = n.steam = true, n.join = code;  // (the Steam room comes after the code)
  CHECK(InviteOf(n, &text) == Invite::kNotYet && text.empty());
  n.state = State::kOpen;
  CHECK(InviteOf(n, &text) == Invite::kCode && text == code);  // (no Steam room came)
  n.lobby = std::stoull(number);
  CHECK(InviteOf(n, &text) == Invite::kRoomAndCode && text == number);
  n.lan_only = true;
  CHECK(InviteOf(n, &text) == Invite::kRoomAndCode && text == number);
  n.join.clear(), n.state = State::kIn;
  CHECK(InviteOf(n, &text) == Invite::kRoom && text == number);
  n.host = false;  // a guest in a Steam room
  CHECK(InviteOf(n, &text) == Invite::kRoom && text == number);
  n.state = State::kLeft;
  CHECK(InviteOf(n, &text) == Invite::kOffline && text.empty());
  n.state = State::kFailed;
  CHECK(InviteOf(n, &text) == Invite::kOffline && text.empty());

  Now d;
  d.state = State::kIn, d.host = true;
  CHECK(InviteOf(d, &text) == Invite::kNotYet && text.empty());
  d.join = code;
  CHECK(InviteOf(d, &text) == Invite::kCode && text == code);
  d.lan_only = true;
  CHECK(InviteOf(d, &text) == Invite::kHomeCode && text == code);
  d.host = false, d.join.clear();  // a guest who came by a direct code
  CHECK(InviteOf(d, &text) == Invite::kHostHasIt && text.empty());
  d.state = State::kJoining;
  CHECK(InviteOf(d, &text) == Invite::kNotYet && text.empty());
  // the log's words have neither
  for (int i = 0; i <= int(Invite::kOffline); ++i) {
    const std::string name = harmony::onlinepage::NameOf(Invite(i));
    CHECK(!name.empty() && name.find("192") == std::string::npos && name.find("1097") == std::string::npos);
  }
}

void Restarting() {
  Fake f;
  Model m(f);
  f.now["online.play"] = "steam";
  CHECK(m.Press(RowId::kRestart) == Did::kChanged && m.HelpText(RowId::kRestart) == hod::texts::Say(hod::texts::Msg::kOlRestartAsk));
  CHECK(m.Back() && !m.Back());
  CHECK(m.Press(RowId::kRestart) == Did::kChanged && m.Press(RowId::kRestart) == Did::kRestart);
  // Moving away takes the question back
  m.Press(RowId::kRestart), m.Moved();
  CHECK(m.Press(RowId::kRestart) == Did::kChanged);
  m.Back();
  f.game.state = State::kIn, f.game.host = true, f.game.members.resize(2);
  m.Press(RowId::kRestart);
  CHECK(m.HelpText(RowId::kRestart) == hod::texts::Say(hod::texts::Msg::kOlRestartRoom));
  m.Back();
  f.restart = false;  // (in a stage)
  CHECK(!Has(m, RowId::kRestart));
  // Only "Who can join" changed, and the open room has it already
  Fake g;
  g.now["online.play"] = g.start["online.play"] = "steam";
  Model w(g);
  g.game.state = State::kOpen, g.game.host = g.game.steam = true, g.game.lobby = 5;
  w.Step(RowId::kWho, +1);
  CHECK(!Has(w, RowId::kRestart));
  g.game = {};
  CHECK(Has(w, RowId::kRestart));
  // Left or lost: back in by a restart
  g.now["online.who"] = "friends";
  CHECK(!Has(w, RowId::kRestart));
  g.game.state = State::kLeft;
  CHECK(Has(w, RowId::kRestart));
}

void LeftPage() {
  using hod::texts::Msg;
  using hod::texts::Say;
  Fake f;
  Model m(f);
  Status s = m.Left();
  CHECK(s.lines[0] == Say(Msg::kOlNotOnline) && s.lines[1] == Say(Msg::kOlNextOff) && s.notes[0].empty() && s.room.empty());
  f.now["online.play"] = "steam", f.now["online.direct_too"] = "true";
  s = m.Left();
  CHECK(s.lines[1] == Say(Msg::kOlNextFriends) && s.lines[2] == Say(Msg::kOlNextCodeToo) && s.notes[0] == Say(Msg::kOlSpacewar));
  f.now["online.play"] = "direct";
  CHECK(m.Left().lines[1] == Say(Msg::kOlNextDirect) && m.Left().lines[2].empty() && m.Left().notes[0].empty());

  f.game.state = State::kFailed;
  f.game.why = "the Steam lobby did not answer in time and there is a lot more to say about it than two lines on this page can ever hold for anybody";
  s = m.Left();
  CHECK(s.lines[0] == Say(Msg::kOlFailed) && !s.lines[1].empty() && s.lines[2].size() > 3 && s.lines[2].substr(s.lines[2].size() - 3) == "...");
  for (int i = 1; i < 3; ++i) CHECK(kLineScale * WidthOf(s.lines[i]) <= kLineRoom);

  f.game = {};
  f.game.state = State::kIn, f.game.host = true, f.game.port = 47700, f.game.lan_only = true, f.game.by_starter = true;
  f.game.join = "192.168.1.2:47700#K", f.game.takes_direct = true;
  f.game.members = {{"Me", true, true, NowMember::Way::kUnknown, 0, 0.f},
                    {"A", false, false, NowMember::Way::kSteam, 38, 0.f},
                    {"B", false, false, NowMember::Way::kSteamRelay, 96, 0.02f},
                    {"C", false, false, NowMember::Way::kDirect, 40, 0.2f},
                    {"D", false, false, NowMember::Way::kThroughHost, -1, -1.f}};
  s = m.Left();
  CHECK(s.lines[0] == Say(Msg::kOlOurDirect) && s.lines[2] == Say(Msg::kOlPortLan, {"47700"}) && s.notes[1] == Say(Msg::kOlByStarter));
  CHECK(s.room == "In the room: 5 of 6" && s.members.size() == 5);
  CHECK(s.members[0].way == "you, host" && s.members[0].ping.empty() && s.members[0].word.empty());
  CHECK(s.members[1].ping == "38 ms" && s.members[1].word == "Good" && s.members[1].way == "Steam direct" && s.members[2].way == "Steam relay" && s.members[2].word == "Fair" && s.members[3].word == "Poor");
  CHECK(s.members[4].ping == "-" && s.members[4].word.empty() && s.members[4].way == "via the host");
  CHECK(QualityOf(79, 0.f) == Quality::kGood && QualityOf(80, 0.f) == Quality::kFair && QualityOf(150, 0.f) == Quality::kPoor);
  CHECK(QualityOf(10, -1.f) == Quality::kGood && QualityOf(10, 0.01f) == Quality::kFair && QualityOf(-1, 0.f) == Quality::kUnknown);
}

void Names() {
  CHECK(CleanOwnName("  Night \"Owl\\ ") == "Night Owl");
  CHECK(CleanOwnName("abcdefghijklmnopqrs") == "abcdefghijklmno");
  CHECK(CleanOwnName("abcdefghijklmn opq") == "abcdefghijklmn");  // (no space at the cut)
  CHECK(CleanOwnName("J\xC3\xBCrgen\n\x7F") == "Jrgen" && CleanOwnName("   ").empty());
  CHECK(CleanPort(" 47661 ") == "47661" && CleanPort("01024") == "1024" && CleanPort("65535") == "65535");
  for (const char* bad : {"", "1023", "65536", "99999", "123456", "4766x", "-5000", "4 000"}) CHECK(CleanPort(bad).empty());
  Fake f;
  Model m(f);
  CHECK(m.Press(RowId::kName) == Did::kPick && m.Press(RowId::kPort) == Did::kPick);
  CHECK(m.Typed(RowId::kName, " NightOwl ") && f.now["online.name"] == "NightOwl" && m.ValueText(RowId::kName) == "NightOwl *");
  CHECK(!m.Typed(RowId::kPort, "80") && f.now["online.port"] == "47661");
  CHECK(m.HelpText(RowId::kPort) == hod::texts::Say(hod::texts::Msg::kOlBadPort));
  CHECK(m.Typed(RowId::kPort, "50000") && f.now["online.port"] == "50000");
}

void Picking() {
  using Said = Picker::Said;
  Picker p(Picker::Kind::kName, "");
  CHECK(p.Page() == 0 && p.Cells().size() == 36);
  CHECK(p.Press() == Said::kChanged && p.Text() == "A");
  p.Move(0, -1);  // up from the first line: the keys
  CHECK(p.OnKeys() && p.Column() == 0 && p.Press() == Said::kMoved && p.Page() == 1 && p.OnKeys());
  p.Move(0, +1);
  CHECK(!p.OnKeys() && p.Row() == 0);
  // every letter can be reached and is put as shown
  for (int row = 0; row < 6; ++row)
    for (int col = 0; col < 6; ++col) {
      Picker q(Picker::Kind::kName, "x");
      for (int i = 0; i < row; ++i) q.Move(0, 1);
      for (int i = 0; q.Column() != col && i < 6; ++i) q.Move(1, 0);
      CHECK(q.Row() == row && q.Press() == Said::kChanged && q.Text() == std::string("x") + q.Cells()[size_t(row * 6 + col)]);
    }
  const auto key = [](Picker& q, Picker::Key k) {
    while (!q.OnKeys()) q.Move(0, 1);
    while (q.Keys()[size_t(q.Column())] != k) q.Move(1, 0);
    return q.Press();
  };
  Picker q(Picker::Kind::kName, "abcdefghijklmn");
  CHECK(key(q, Picker::Key::kSpace) == Said::kChanged && key(q, Picker::Key::kSpace) == Said::kRefused && q.Text().size() == kNameBytes);
  CHECK(key(q, Picker::Key::kDelete) == Said::kChanged && q.Text() == "abcdefghijklmn" && key(q, Picker::Key::kDone) == Said::kDone);
  CHECK(key(q, Picker::Key::kLetters) == Said::kMoved && q.Page() == 2 && q.OnKeys());
  for (int i = 0; i < 6; ++i) q.Move(0, 1);  // (the signs have a line less)
  CHECK(q.OnKeys());
  for (const char c : q.Cells()) CHECK(CleanOwnName(std::string(1, c)) == std::string(1, c));
  Picker n(Picker::Kind::kPort, "47661");
  CHECK(n.Cells() == "0123456789" && n.Press() == Said::kRefused && key(n, Picker::Key::kDelete) == Said::kChanged);
  while (n.OnKeys()) n.Move(0, 1);
  CHECK(n.Row() == 0 && n.Press() == Said::kChanged && n.Text().size() == 5);
  Picker empty(Picker::Kind::kPort, "");
  CHECK(key(empty, Picker::Key::kDelete) == Said::kRefused);
}

// The hand points at the chosen letter or key: on its line, close to its left end, and free of what stands left of it.
void Pointing() {
  constexpr float kFrameLeft = 1224, kFrameRight = 1808, kPrompts = 812;
  const auto walk = [&](Picker& p, const std::vector<std::string>& texts) {
    const KeyLine keys = LayKeys(texts);
    CHECK(keys.x.size() == p.Keys().size() && keys.scale >= 0.58f && keys.scale <= kKeyScale);
    const std::string& cells = p.Cells();
    for (int row = 0; !p.OnKeys(); ++row, p.Move(0, 1)) {
      const int in_row = std::min(p.Columns(), int(cells.size()) - row * p.Columns());
      CHECK(in_row == p.Columns());  // (no letter alone on a line)
      while (p.Column() != 0) p.Move(1, 0);
      float left_end = kFrameLeft;
      for (int col = 0; col < in_row; ++col, p.Move(1, 0)) {
        const int cell = row * p.Columns() + col;
        const Spot at = CellSpot(p, cell), hand = HandSpot(p, keys);
        const float half = kCellScale * WidthOf(cells.substr(size_t(cell), 1)) / 2;
        CHECK(p.Row() == row && p.Column() == col && hand.y == at.y);
        CHECK(std::fabs(hand.x - (at.x - half)) <= 6);
        CHECK(hand.x - kHandWide >= left_end - 2);
        left_end = at.x + half;
      }
      CHECK(left_end <= kFrameRight);
    }
    while (p.Column() != 0) p.Move(1, 0);
    float left_end = kFrameLeft;
    for (int i = 0; i < int(p.Keys().size()); ++i, p.Move(1, 0)) {
      const float x = keys.x[size_t(i)];
      const Spot hand = HandSpot(p, keys);
      CHECK(p.OnKeys() && p.Column() == i && hand.y == keys.y && std::fabs(hand.x - x) <= 6);
      CHECK(hand.x - kHandWide >= left_end - 9);
      left_end = x + keys.scale * 1.084f * WidthOf(texts[size_t(i)]);
      CHECK(keys.y > CellSpot(p, int(cells.size()) - 1).y + 30 && keys.y + 30 < kPrompts);
    }
    CHECK(left_end <= kFrameRight);
  };
  for (int page = 0; page < 3; ++page) {
    Picker p(Picker::Kind::kName, "");
    for (int i = 0; i < page; ++i) {
      p.Move(0, -1);
      while (p.Keys()[size_t(p.Column())] != Picker::Key::kLetters) p.Move(1, 0);
      p.Press();
      p.Move(0, 1);
    }
    CHECK(p.Page() == page && p.Row() == 0);
    // (the longest the keys are called: German and French, hod/textkeys.cpp)
    for (const auto& texts : {std::vector<std::string>{"ABC", "Space", "Delete", "Done"}, {"ABC", "Leerzeichen", "L\xC3\xB6schen", "Fertig"},
                              {"ABC", "Espace", "Supprimer", "Terminer"}, {"ABC", "\xE3\x82\xB9\xE3\x83\x9A\xE3\x83\xBC\xE3\x82\xB9", "\xE5\x89\x8A\xE9\x99\xA4", "\xE6\xB1\xBA\xE5\xAE\x9A"}}) {
      Picker q = p;
      walk(q, texts);
    }
  }
  Picker port(Picker::Kind::kPort, "47661");
  walk(port, {"Supprimer", "Terminer"});
}

void Widths() {
  std::map<uint32_t, int> font;
  for (const Width& w : kMenuLatin) font[w.code] = w.width;
  for (uint32_t c = 0x20; c < 0x7F; ++c) CHECK(WidthOf(std::string(1, char(c))) == float(font.at(c)));
  (void)kSmallLatin, (void)kMenuJapanese, (void)kSmallJapanese;
  CHECK(Fit("abc", 0.7f, 1000) == 0.7f);
  const std::string wide(15, 'W');
  CHECK(std::fabs(Fit(wide, 0.7f, 215) * WidthOf(wide) - 215) < 0.01f);
  CHECK(Wrap("", 1, 100, 2).empty() && Wrap("one two", 1, 1000, 2).size() == 1);
  CHECK(Wrap(std::string(80, 'm'), 0.7f, 650, 2).size() == 1);  // (no space to break at: cut)
}

}  // namespace

int main() {
  Rows();
  CodeRows();
  RoomCodes();
  Inviting();
  Restarting();
  LeftPage();
  Names();
  Picking();
  Pointing();
  Widths();
  if (g_failures) return std::printf("online page: %d failure(s)\n", g_failures), 1;
  std::printf("online page: all passed\n");
  return 0;
}
