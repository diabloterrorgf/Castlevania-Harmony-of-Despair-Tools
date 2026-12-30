// OpenHoD: Discord Rich Presence and Join (T-recomp-fork-discord-presence): the frames, the JSON, the join-secret
// rules, the relaunch command line, and the pipe client against a fake Discord on a pipe of the test's own (no Discord
// needed). Run by src/online/tests/run_tests.cmd.
#include <atomic>
#include <chrono>
#include <cstdio>
#include <cstdlib>
#include <mutex>
#include <string>
#include <thread>
#include <vector>

#ifndef WIN32_LEAN_AND_MEAN
#define WIN32_LEAN_AND_MEAN
#endif
#ifndef NOMINMAX
#define NOMINMAX
#endif
#include <windows.h>
#include <shellapi.h>

#include "../discord/discord_client.h"
#include "../discord/discord_rpc.h"
#include "../link/steam/steam.h"

using namespace online::discord;

static int g_failures = 0;
#define CHECK(cond)                                               \
  do {                                                            \
    if (!(cond)) {                                                \
      std::printf("FAIL %s:%d: %s\n", __FILE__, __LINE__, #cond); \
      ++g_failures;                                               \
    }                                                             \
  } while (0)

static bool Has(const std::string& s, const std::string& part) { return s.find(part) != std::string::npos; }

static void TestFrames() {
  const std::string f = EncodeFrame(kOpFrame, "{\"a\":1}");
  CHECK(f.size() == 8 + 7);
  CHECK(f[0] == 1 && f[1] == 0 && f[2] == 0 && f[3] == 0 && f[4] == 7 && f[5] == 0 && f[6] == 0 && f[7] == 0);
  uint32_t op = 99, len = 99;
  CHECK(DecodeHeader(reinterpret_cast<const uint8_t*>(f.data()), f.size(), &op, &len) && op == 1 && len == 7);
  CHECK(!DecodeHeader(reinterpret_cast<const uint8_t*>(f.data()), 7, &op, &len));
  const std::string big = EncodeFrame(kOpFrame, std::string(kMaxFrameBytes + 1, 'x'));
  CHECK(!DecodeHeader(reinterpret_cast<const uint8_t*>(big.data()), big.size(), &op, &len));
  const std::string ok = EncodeFrame(kOpPing, std::string(kMaxFrameBytes, 'x'));
  CHECK(DecodeHeader(reinterpret_cast<const uint8_t*>(ok.data()), ok.size(), &op, &len) && op == 3);
}

static void TestJson() {
  CHECK(JsonQuote("ab") == "\"ab\"");
  CHECK(JsonQuote("a\"b\\c") == "\"a\\\"b\\\\c\"");
  CHECK(JsonQuote("a\nb\tc\x7f") == "\"abc\"");                // control characters dropped
  CHECK(JsonQuote("\xC3\xA9") == "\"\xC3\xA9\"");             // valid UTF-8 kept
  CHECK(JsonQuote("a\xC3") == "\"a?\"");                      // cut short
  CHECK(JsonQuote("\xC0\x80") == "\"??\"");                   // overlong
  CHECK(JsonQuote("\xED\xA0\x80") == "\"???\"");              // surrogate
  CHECK(CutUtf8("abc", 5) == "abc" && CutUtf8("abc", 2) == "ab");
  CHECK(CutUtf8("a\xC3\xA9", 2) == "a");                      // never half a character
  CHECK(CutUtf8("a\xE2\x82\xAC", 3) == "a" && CutUtf8("a\xE2\x82\xAC", 4) == "a\xE2\x82\xAC");

  CHECK(ValidAppId("12345678901234567"));
  CHECK(ValidAppId(kOwnAppId) && AppIdOf("") == kOwnAppId && AppIdOf("12345678901234567") == "12345678901234567");
  CHECK(ValidAppId("12345678901234567890"));
  CHECK(!ValidAppId("1234567890123456"));       // 16 digits
  CHECK(!ValidAppId("123456789012345678901"));  // 21
  CHECK(!ValidAppId("01234567890123456"));
  CHECK(!ValidAppId("1234567890123456a"));
  CHECK(!ValidAppId("") && !ValidAppId(" 12345678901234567"));

  CHECK(HandshakeJson("12345678901234567") == "{\"v\":1,\"client_id\":\"12345678901234567\"}");
  CHECK(SubscribeJson("ACTIVITY_JOIN", "n1") ==
        "{\"cmd\":\"SUBSCRIBE\",\"evt\":\"ACTIVITY_JOIN\",\"args\":{},\"nonce\":\"n1\"}");
  CHECK(ClearActivityJson(42, "n") == "{\"cmd\":\"SET_ACTIVITY\",\"args\":{\"pid\":42},\"nonce\":\"n\"}");
}

static void TestSecrets() {
  CHECK(JoinSecret(109775241234567890ull) == "hodsteam:109775241234567890");
  uint64_t v = 0;
  CHECK(ParseJoinSecret("hodsteam:109775241234567890", &v) && v == 109775241234567890ull);
  CHECK(ParseJoinSecret("hodsteam:18446744073709551615", &v) && v == 18446744073709551615ull);
  v = 7;
  CHECK(!ParseJoinSecret("hodsteam:18446744073709551616", &v) && v == 7);  // overflow
  CHECK(!ParseJoinSecret("hodsteam:0", &v));
  CHECK(!ParseJoinSecret("hodsteam:", &v));
  CHECK(!ParseJoinSecret("hodsteam:12a", &v));
  CHECK(!ParseJoinSecret("hodsteam:-12", &v));
  CHECK(!ParseJoinSecret("hodsteam: 12", &v));
  CHECK(!ParseJoinSecret("HODSTEAM:12", &v));
  CHECK(!ParseJoinSecret("10.0.0.2:47661#ABC", &v));  // an IP join string is never a secret
  CHECK(!ParseJoinSecret("hodsteam:000000000000000000012", &v));  // 21 digits
  CHECK(ParseJoinSecret("hodsteam:00012", &v) && v == 12);
  CHECK(PartyId(0x1234) == "hodparty:0000000000001234");
  CHECK(PartyId(5) != JoinSecret(5));
  {  // a room by code
    std::string c = "kept";
    CHECK(CodeSecret("K7QM4XTR9BHD") == "hodcode:K7QM4XTR9BHD" && ParseCodeSecret("hodcode:K7QM4XTR9BHD", &c) && c == "K7QM4XTR9BHD");
    c = "kept";
    for (const char* bad : {"hodcode:", "hodcode:K7QM-4XTR-9BHD", "hodcode:k7qm4xtr9bhd", "hodcode:K7QM4XTR9BHDD", "hodcode:K7QM4XTR9BH\" --x", "K7QM4XTR9BHD",
                            "hodsteam:K7QM4XTR9BHD", "hodcode: K7QM4XTR9BHD"})
      CHECK(!ParseCodeSecret(bad, &c) && c == "kept" );
    CHECK(!ParseJoinSecret("hodcode:123456789012", &v));
    Presence p;
    p.online = p.host = p.joinable = true, p.members = 2, p.code = "K7QM4XTR9BHD", p.party = 0x1234;
    const std::string j = SetActivityJson(p, 1, "n");
    CHECK(j.find("\"join\":\"hodcode:K7QM4XTR9BHD\"") != std::string::npos && j.find("\"id\":\"hodparty:0000000000001234\"") != std::string::npos);
    p.joinable = false;
    const std::string shut = SetActivityJson(p, 1, "n");
    CHECK(shut.find("K7QM") == std::string::npos && shut.find("hodparty") == std::string::npos);
    CHECK(RelaunchCommandLine({L"game.exe", L"--hod.online=ip-host", L"--hod.join", L"x", L"--keep=1"}, 0, "K7QM4XTR9BHD") ==
          L"game.exe --keep=1 --hod.online=code-join --hod.join=K7QM4XTR9BHD");
  }
}

// The lobby data keys a host may write: never an address or a key.
static void TestLobbyData() {
  using online::link::steam::LobbyDataAllowed;
  CHECK(LobbyDataAllowed("game") && LobbyDataAllowed("hodfork") && LobbyDataAllowed("build") && LobbyDataAllowed("modset"));
  CHECK(!LobbyDataAllowed("ip") && !LobbyDataAllowed("join") && !LobbyDataAllowed("open") && !LobbyDataAllowed(""));
}

static void TestWithSettings() {
  using V = std::vector<std::wstring>;
  const std::vector<std::pair<std::wstring, std::wstring>> two = {{L"title.game_root", L"D:\\my game"}, {L"title.update_root", L""}};
  CHECK(WithSettings({L"g.exe", L"--a=1"}, {}) == (V{L"g.exe", L"--a=1"}));
  CHECK(WithSettings({L"g.exe", L"--a=1", L"--title.update_root=u"}, two) == (V{L"g.exe", L"--a=1", L"--title.update_root=u", L"--title.game_root=D:\\my game"}));
  // its own of that name goes, however it is written; another setting that only begins so stays
  CHECK(WithSettings({L"g.exe", L"--title.game_root=x", L"--title.game_root", L"y z", L"--title.game_rooted=1", L"--title.game_root", L"--a=1"}, two) ==
        (V{L"g.exe", L"--title.game_rooted=1", L"--a=1", L"--title.game_root=D:\\my game"}));
  CHECK(RelaunchCommandLine(WithSettings({L"g.exe"}, two), 12) == L"g.exe \"--title.game_root=D:\\my game\" --hod.online=steam-join --hod.join=12");
}

static void TestActivity() {
  Presence solo;
  solo.start_unix = 1700000000;
  std::string j = SetActivityJson(solo, 77, "n2");
  CHECK(Has(j, "\"cmd\":\"SET_ACTIVITY\"") && Has(j, "\"pid\":77") && Has(j, "\"nonce\":\"n2\""));
  CHECK(Has(j, "\"details\":\"In the menus\"") && Has(j, "\"state\":\"Playing solo\""));
  CHECK(Has(j, "\"timestamps\":{\"start\":1700000000}"));
  CHECK(!Has(j, "party") && !Has(j, "secrets"));
  Incoming in;
  CHECK(ParseIncoming(j, &in) && in.cmd == "SET_ACTIVITY");  // our own JSON is valid JSON

  Presence host;
  host.in_stage = true;
  host.online = true;
  host.host = true;
  host.lobby = 109775241234567890ull;
  host.party = 0xABCDEF;
  host.members = 2;
  host.joinable = true;
  j = SetActivityJson(host, 1, "n");
  CHECK(Has(j, "\"details\":\"In a stage\"") && Has(j, "\"state\":\"Hosting online co-op\""));
  CHECK(Has(j, "\"party\":{\"id\":\"hodparty:0000000000ABCDEF\"") && Has(j, "\"size\":[2,6]"));  // (never the lobby's number)
  CHECK(Has(j, "\"secrets\":{\"join\":\"hodsteam:109775241234567890\"}"));
  CHECK(!Has(j, "timestamps"));
  CHECK(ParseIncoming(j, &in));

  // A private or full lobby: the party size, but no join secret and no party id.
  Presence closed = host;
  closed.joinable = false;
  j = SetActivityJson(closed, 1, "n");
  CHECK(Has(j, "\"size\":[2,6]") && !Has(j, "secrets") && !Has(j, "hodparty") && !Has(j, "hodsteam"));
  // An IP game: never a secret (no lobby), even if marked joinable.
  Presence ip;
  ip.online = true;
  ip.members = 3;
  ip.joinable = true;
  j = SetActivityJson(ip, 1, "n");
  CHECK(Has(j, "\"state\":\"Online co-op\"") && Has(j, "\"size\":[3,6]") && !Has(j, "secrets") && !Has(j, "\"id\""));
  // Offline but a stale lobby value: nothing online is shown.
  Presence off;
  off.lobby = 5;
  off.joinable = true;
  off.members = 2;
  j = SetActivityJson(off, 1, "n");
  CHECK(!Has(j, "secrets") && !Has(j, "party"));
  // The size is capped at the game's six.
  ip.members = 9;
  CHECK(Has(SetActivityJson(ip, 1, "n"), "\"size\":[6,6]"));
}

static void TestNeededMods() {
  using Titles = std::vector<std::string>;
  CHECK(Utf16Units("a\xC3\xA9\xE2\x82\xAC\xF0\x9F\x98\x80") == 5);

  // Nothing in a title works as a link or a mention, and it stays one line
  CHECK(PlainTitle("Bats v1.2, S.T.A.R.S. (easy)") == "Bats v1.2, S.T.A.R.S. (easy)");
  CHECK(PlainTitle("discord.gg/abc") == "discord. gg/abc");
  CHECK(PlainTitle("https://evil.example/x") == "https: //evil. example/x");
  CHECK(PlainTitle("a.\xD1\x80\xD1\x84") == "a. \xD1\x80\xD1\x84");  // a domain in Cyrillic letters
  CHECK(PlainTitle("@everyone <@12>") == "\xEF\xBC\xA0" "everyone <\xEF\xBC\xA0" "12>");
  CHECK(PlainTitle(" A\r\nB\xE2\x80\xAE ") == "AB");
  CHECK(PlainTitle("\n").empty() && PlainTitle("x.").size() == 2 && PlainTitle("x:").size() == 2);

  CHECK(NeededMods({}, 48, 100).details.empty() && NeededMods({}, 48, 100).hover.empty());
  CHECK(NeededMods({"\n"}, 48, 100).details.empty());
  NeedTexts t = NeededMods({"Bats", "Skeletons"}, 48, 100);
  CHECK(t.details == "Needs mods: Bats, Skeletons" && t.hover.empty());
  // Exactly full, and one short
  CHECK(NeededMods({"Bats", "Skeletons"}, 27, 100).hover.empty());
  t = NeededMods({"Bats", "Skeletons"}, 26, 100);
  CHECK(t.details == "Needs mods: Ba\xE2\x80\xA6 and 1 more" && t.hover == "Needs mods: Bats, Skeletons");
  t = NeededMods({"Bats", "Skeletons"}, 27 + 11, 100);
  CHECK(t.hover.empty());
  // Two names and "and 1 more" don't fit, all three do: all three
  t = NeededMods({"Aa", "Bb", "Cc"}, 22, 100);
  CHECK(t.details == "Needs mods: Aa, Bb, Cc" && t.hover.empty());
  // The rest in the other place, and there "and N more" too
  Titles many;
  for (int i = 1; i <= 40; ++i) many.push_back("Mod number " + std::to_string(i));
  t = NeededMods(many, 48, 60);
  CHECK(t.details == "Needs mods: Mod number 1 and 39 more");
  CHECK(t.hover == "Also needed: Mod number 2, Mod number 3 and 37 more");
  // One name too long for the line: cut in the first place, whole in the other
  const std::string longest(60, 'x');
  t = NeededMods({longest, "Bats"}, 48, 100);
  CHECK(t.details == "Needs mods: " + std::string(24, 'x') + "\xE2\x80\xA6 and 1 more" && Utf16Units(t.details) == 48);
  CHECK(t.hover == "Needs mods: " + longest + ", Bats");

  // For every length: nothing is over the limit, no character is cut in two, no name is lost from the count
  const std::string man = "\xF0\x9F\x91\xA8", zwj = "\xE2\x80\x8D", girl = "\xF0\x9F\x91\xA7", skin = "\xF0\x9F\x8F\xBD";
  const std::string family = man + zwj + girl;
  std::string emojis, wide;
  for (int i = 0; i < 12; ++i) emojis += family;
  for (int i = 0; i < 60; ++i) wide += "\xE3\x83\x9E";  // a kana
  for (const std::string& name : {emojis, wide, longest, "e\xCC\x81" + wide, man + skin + wide}) {
    for (size_t units = 40; units <= 128; ++units) {
      t = NeededMods({name, name, "Bats"}, units, units);
      for (const std::string& s : {t.details, t.hover}) {
        CHECK(Utf16Units(s) <= units);
        CHECK(JsonQuote(s) == "\"" + s + "\"");  // (a broken character would become '?')
        CHECK(!Has(s, zwj + "\xE2\x80\xA6") && !Has(s, man + "\xE2\x80\xA6"));
      }
    }
  }
  CHECK(Has(NeededMods({man + skin + longest}, 40, 40).details, man + skin + "x"));

  // In the activity: only while others can join
  Presence p;
  p.needs = {"Bats", "Skeletons"};
  CHECK(!Has(SetActivityJson(p, 1, "n"), "Bats"));  // solo
  p.online = p.host = true;
  p.members = 1;
  p.in_stage = true;
  p.lobby = 5;
  CHECK(!Has(SetActivityJson(p, 1, "n"), "Bats"));  // a private or full room
  p.joinable = true;
  std::string j = SetActivityJson(p, 1, "n");
  CHECK(Has(j, "\"details\":\"Needs mods: Bats, Skeletons\",\"state\":\"Hosting online co-op\""));
  CHECK(Has(j, "\"large_text\":\"In a stage\"") && Has(j, "\"secrets\":") && !Has(j, "buttons"));
  p.lobby = 0;
  CHECK(!Has(SetActivityJson(p, 1, "n"), "Bats"));  // a direct game
  p.lobby = 5;
  p.in_stage = false;
  p.needs = many;
  j = SetActivityJson(p, 1, "n");
  CHECK(Has(j, "\"details\":\"Needs mods: Mod number 1 and 39 more\""));
  CHECK(Has(j, "\"large_text\":\"In the menus. Also needed: Mod number 2, ") && Has(j, " more\"}"));
  const size_t at = j.find("\"large_text\":\"") + 14;
  CHECK(Utf16Units(j.substr(at, j.find('"', at) - at)) <= kTextUnits);
  p.needs = {"a \"b\" \\ c"};
  Incoming in;
  CHECK(ParseIncoming(SetActivityJson(p, 1, "n"), &in));  // (somebody's quotes don't break the message)
  p.needs.clear();
  CHECK(Has(SetActivityJson(p, 1, "n"), "\"details\":\"In the menus\"") && Has(SetActivityJson(p, 1, "n"), "\"large_text\":\"OpenHoD\""));
}

static void TestIncoming() {
  Incoming in;
  CHECK(ParseIncoming(
      "{\"cmd\":\"DISPATCH\",\"data\":{\"v\":1,\"config\":{\"cdn_host\":\"cdn.discordapp.com\"},\"user\":{\"id\":"
      "\"1\",\"username\":\"x\",\"secret\":\"no\"}},\"evt\":\"READY\",\"nonce\":null}",
      &in));
  CHECK(in.cmd == "DISPATCH" && in.evt == "READY" && in.secret.empty());  // (a deeper "secret" is not data.secret)
  CHECK(ParseIncoming("{\"cmd\":\"DISPATCH\",\"data\":{\"secret\":\"hodsteam:12\"},\"evt\":\"ACTIVITY_JOIN\"}", &in));
  CHECK(in.evt == "ACTIVITY_JOIN" && in.secret == "hodsteam:12");
  CHECK(ParseIncoming("{\"cmd\":\"SET_ACTIVITY\",\"data\":{\"code\":4000,\"message\":\"bad \\\"x\\\" \\u00e9\\ud83d"
                      "\\ude00\"},\"evt\":\"ERROR\",\"nonce\":\"3\"}",
                      &in));
  CHECK(in.evt == "ERROR" && in.code == 4000 && in.message == "bad \"x\" \xC3\xA9\xF0\x9F\x98\x80");
  CHECK(ParseIncoming("{\"code\":4000,\"message\":\"Invalid Client ID\"}", &in) && in.code == 4000 &&
        in.message == "Invalid Client ID");
  CHECK(ParseIncoming(" {\"a\":[1,2.5,-3e2,true,false,null,{\"b\":[]}],\"evt\":null} ", &in) && in.evt.empty());
  CHECK(!ParseIncoming("", &in));
  CHECK(!ParseIncoming("[]", &in));
  CHECK(!ParseIncoming("{\"cmd\":\"x\"", &in) && in.cmd.empty());
  CHECK(!ParseIncoming("{\"cmd\":\"x\"}x", &in));
  CHECK(!ParseIncoming("{\"cmd\":\"a\nb\"}", &in));
  CHECK(!ParseIncoming("{\"s\":\"\\ud83d\"}", &in));     // lone surrogate
  CHECK(!ParseIncoming("{\"s\":\"\\q\"}", &in));
  CHECK(!ParseIncoming("{\"n\":-}", &in) && !ParseIncoming("{\"n\":1.}", &in) && !ParseIncoming("{\"n\":tru}", &in));
  std::string deep;
  for (int i = 0; i < 40; ++i) deep += "{\"a\":";
  deep += "1";
  for (int i = 0; i < 40; ++i) deep += "}";
  CHECK(!ParseIncoming(deep, &in));  // nesting over 32 refused (no stack overflow)
  CHECK(ParseIncoming("{\"code\":123456789012345678901234567890}", &in) && in.code == 0);  // too big: not read
}

static void TestCommandLine() {
  CHECK(QuoteArg(L"abc") == L"abc");
  CHECK(QuoteArg(L"") == L"\"\"");
  CHECK(QuoteArg(L"a b") == L"\"a b\"");
  CHECK(QuoteArg(L"C:\\Program Files\\x\\") == L"\"C:\\Program Files\\x\\\\\"");
  CHECK(QuoteArg(L"a\"b") == L"\"a\\\"b\"");
  CHECK(QuoteArg(L"a\\\"b") == L"\"a\\\\\\\"b\"");

  const std::vector<std::wstring> argv = {L"C:\\Games\\Open HoD\\harmonyrecomp.exe", L"--hod.online=ip-host",
                                          L"--play.chapter",                         L"32",
                                          L"--user_data_root=D:\\s",                 L"--hod.join",
                                          L"10.0.0.2:47661#KEY",                     L"--fullscreen"};
  const std::wstring cmd = RelaunchCommandLine(argv, 109775241234567890ull);
  CHECK(cmd ==
        L"\"C:\\Games\\Open HoD\\harmonyrecomp.exe\" --user_data_root=D:\\s --fullscreen --hod.online=steam-join "
        L"--hod.join=109775241234567890");
  // Round trip through Windows' own parser.
  int n = 0;
  LPWSTR* back = CommandLineToArgvW(cmd.c_str(), &n);
  CHECK(back != nullptr && n == 5);
  if (back && n == 5) {
    CHECK(std::wstring(back[0]) == argv[0] && std::wstring(back[3]) == L"--hod.online=steam-join" &&
          std::wstring(back[4]) == L"--hod.join=109775241234567890");
  }
  if (back) LocalFree(back);
  // Lobby 0: the command Discord is given (nothing appended); argv[0] is never dropped.
  CHECK(RelaunchCommandLine({L"--hod.x=1", L"--hod.online=off"}, 0) == L"--hod.x=1");
  CHECK(RelaunchCommandLine({L"game.exe", L"--hod.lobby"}, 0) == L"game.exe");  // a last flag with no value
  CHECK(RelaunchCommandLine({L"game.exe", L"--hod.name", L"--other"}, 0) == L"game.exe --other");
  CHECK(RelaunchCommandLine({L"game.exe", L"--hod.", L"--hodx=1"}, 0) == L"game.exe --hod. --hodx=1");
}

// ---- the client against a fake Discord ----

struct Fake {
  HANDLE pipe = INVALID_HANDLE_VALUE;
  bool Read(uint32_t* op, std::string* payload) {
    uint8_t h[8];
    if (!ReadAll(h, 8)) return false;
    uint32_t len = 0;
    if (!DecodeHeader(h, 8, op, &len)) return false;
    payload->resize(len);
    return len == 0 || ReadAll(payload->data(), len);
  }
  bool Write(uint32_t op, const std::string& json) {
    const std::string f = EncodeFrame(op, json);
    DWORD done = 0;
    return WriteFile(pipe, f.data(), static_cast<DWORD>(f.size()), &done, nullptr) && done == f.size();
  }
  bool ReadAll(void* p, DWORD n) {
    auto* b = static_cast<uint8_t*>(p);
    while (n > 0) {
      DWORD done = 0;
      if (!ReadFile(pipe, b, n, &done, nullptr) || done == 0) return false;
      b += done;
      n -= done;
    }
    return true;
  }
};

static HANDLE MakePipe(const std::wstring& name) {
  return CreateNamedPipeW(name.c_str(), PIPE_ACCESS_DUPLEX, PIPE_TYPE_BYTE | PIPE_READMODE_BYTE | PIPE_WAIT, 1, 65536,
                          65536, 0, nullptr);
}

static void TestClient() {
  const std::wstring base = L"\\\\.\\pipe\\hodtest-discord-" + std::to_wstring(GetCurrentProcessId()) + L"-";
  const std::string app = "123456789012345678";

  CHECK(!StartClient({}));  // no app id: refused

  // No Discord: the client keeps trying quietly; Stop returns at once.
  {
    ClientConfig c;
    c.app_id = app;
    c.pipe_base = base;
    c.retry_ms = 100;
    CHECK(StartClient(c));
    std::this_thread::sleep_for(std::chrono::milliseconds(300));
    CHECK(!ClientReady());
    const auto t0 = std::chrono::steady_clock::now();
    StopClient();
    CHECK(std::chrono::steady_clock::now() - t0 < std::chrono::milliseconds(1000));
  }

  // A full session on discord-ipc-3 (0-2 not there): handshake, READY, SUBSCRIBE, ping, presence, a change, a join.
  {
    Fake d;
    d.pipe = MakePipe(base + L"3");
    CHECK(d.pipe != INVALID_HANDLE_VALUE);
    std::atomic<bool> stage{false};
    std::mutex mu;
    std::vector<std::string> joins;
    ClientConfig c;
    c.app_id = app;
    c.pipe_base = base;
    c.pid = 4321;
    c.poll_ms = 20;
    c.min_update_ms = 0;
    c.retry_ms = 100;
    c.presence = [&] {
      Presence p;
      p.in_stage = stage.load();
      p.online = true;
      p.host = true;
      p.lobby = 109775241234567890ull;
      p.members = 1;
      p.joinable = true;
      p.needs = {"Bats"};
      return p;
    };
    c.on_join = [&](const std::string& s) {
      std::lock_guard lock(mu);
      joins.push_back(s);
    };
    CHECK(StartClient(c));
    CHECK(ConnectNamedPipe(d.pipe, nullptr) || GetLastError() == ERROR_PIPE_CONNECTED);
    uint32_t op = 99;
    std::string msg;
    CHECK(d.Read(&op, &msg) && op == kOpHandshake && msg == HandshakeJson(app));
    CHECK(d.Write(kOpFrame, "{\"cmd\":\"DISPATCH\",\"data\":{\"v\":1},\"evt\":\"READY\",\"nonce\":null}"));
    CHECK(d.Read(&op, &msg) && op == kOpFrame && Has(msg, "\"cmd\":\"SUBSCRIBE\"") && Has(msg, "ACTIVITY_JOIN"));
    CHECK(d.Write(kOpPing, "{\"p\":1}"));
    bool pong = false, menus = false;
    for (int i = 0; i < 4 && !(pong && menus); ++i) {
      CHECK(d.Read(&op, &msg));
      if (op == kOpPong) pong = msg == "{\"p\":1}";
      if (op == kOpFrame && Has(msg, "SET_ACTIVITY")) {
        menus = Has(msg, "In the menus") && Has(msg, "Needs mods: Bats") && Has(msg, "\"pid\":4321") && Has(msg, "hodsteam:109775241234567890");
      }
    }
    CHECK(pong && menus);
    CHECK(ClientReady());
    stage.store(true);  // a change: sent at the next poll
    CHECK(d.Read(&op, &msg) && op == kOpFrame && Has(msg, "In a stage"));
    CHECK(d.Write(kOpFrame, "{\"cmd\":\"DISPATCH\",\"data\":{\"secret\":\"hodsteam:42\"},\"evt\":\"ACTIVITY_JOIN\"}"));
    CHECK(d.Write(kOpFrame, "{\"cmd\":\"SET_ACTIVITY\",\"data\":{\"code\":4000,\"message\":\"x\"},\"evt\":\"ERROR\"}"));
    CHECK(d.Write(kOpFrame, "not json"));  // ignored, the connection stays
    for (int i = 0; i < 100; ++i) {
      {
        std::lock_guard lock(mu);
        if (!joins.empty()) break;
      }
      std::this_thread::sleep_for(std::chrono::milliseconds(10));
    }
    {
      std::lock_guard lock(mu);
      CHECK(joins.size() == 1 && joins[0] == "hodsteam:42");
    }
    CHECK(ClientReady());
    // Discord closes: the client notices and goes back to trying.
    CHECK(d.Write(kOpClose, "{\"code\":1000,\"message\":\"bye\"}"));
    bool gone = false;
    for (int i = 0; i < 100 && !gone; ++i) {
      gone = !ClientReady();
      std::this_thread::sleep_for(std::chrono::milliseconds(10));
    }
    CHECK(gone);
    DisconnectNamedPipe(d.pipe);
    // ... and comes back when Discord is there again.
    CHECK(ConnectNamedPipe(d.pipe, nullptr) || GetLastError() == ERROR_PIPE_CONNECTED);
    CHECK(d.Read(&op, &msg) && op == kOpHandshake);
    // A Discord that never answers: Stop still returns at once.
    const auto t0 = std::chrono::steady_clock::now();
    StopClient();
    CHECK(std::chrono::steady_clock::now() - t0 < std::chrono::milliseconds(1000));
    CHECK(!ClientReady());
    CloseHandle(d.pipe);
  }

  // A bad stream (a frame over 64 KiB, an unknown opcode): the client drops the connection.
  for (uint32_t bad_op : {static_cast<uint32_t>(kOpFrame), 9u}) {
    Fake d;
    d.pipe = MakePipe(base + L"0");
    ClientConfig c;
    c.app_id = app;
    c.pipe_base = base;
    c.retry_ms = 5000;
    CHECK(StartClient(c));
    CHECK(ConnectNamedPipe(d.pipe, nullptr) || GetLastError() == ERROR_PIPE_CONNECTED);
    uint32_t op;
    std::string msg;
    CHECK(d.Read(&op, &msg) && op == kOpHandshake);
    CHECK(d.Write(kOpFrame, "{\"cmd\":\"DISPATCH\",\"evt\":\"READY\"}"));
    CHECK(d.Read(&op, &msg) && Has(msg, "SUBSCRIBE"));
    if (bad_op == kOpFrame) {
      uint8_t h[8] = {1, 0, 0, 0, 0, 0, 2, 0};  // 128 KiB
      DWORD done = 0;
      WriteFile(d.pipe, h, 8, &done, nullptr);
    } else {
      CHECK(d.Write(bad_op, "{}"));
    }
    bool gone = false;
    for (int i = 0; i < 100 && !gone; ++i) {
      gone = !ClientReady();
      std::this_thread::sleep_for(std::chrono::milliseconds(10));
    }
    CHECK(gone);
    StopClient();
    CloseHandle(d.pipe);
  }
}

int main() {
  // The fake Discord's pipe calls block: a client that stopped talking must fail the suite, not hang it.
  std::thread([] {
    std::this_thread::sleep_for(std::chrono::seconds(60));
    std::printf("test_discord: FAIL: still running after 60 s\n");
    std::fflush(stdout);
    std::_Exit(1);
  }).detach();
  TestFrames();
  TestJson();
  TestSecrets();
  TestLobbyData();
  TestWithSettings();
  TestActivity();
  TestNeededMods();
  TestIncoming();
  TestCommandLine();
  TestClient();
  if (g_failures) {
    std::printf("test_discord: %d failure(s)\n", g_failures);
    return 1;
  }
  std::printf("test_discord: all passed\n");
  return 0;
}
