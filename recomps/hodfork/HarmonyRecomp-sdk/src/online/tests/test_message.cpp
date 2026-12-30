// OpenHoD online: the room server's messages at each limit and just past it (room/message.h): too long, too many, missing, of the
// wrong type, out of range. Run by src/online/tests/run_tests.cmd.
#include <cstdio>
#include <string>
#include <vector>

#include "../room/code.h"
#include "../room/message.h"

using namespace online::room;
using Type = ServerMessage::Type;

static int g_failures = 0, g_checks = 0;
#define CHECK(cond)                                               \
  do {                                                            \
    ++g_checks;                                                   \
    if (!(cond)) {                                                \
      std::printf("FAIL %s:%d: %s\n", __FILE__, __LINE__, #cond); \
      ++g_failures;                                               \
    }                                                             \
  } while (0)

static ServerMessage m;
static Reading Read(const std::string& t) { return ReadServerMessage(t, &m); }
static bool Good(const std::string& t) { return Read(t) == Reading::kGood; }
static bool Broken(const std::string& t) {
  const bool broken = Read(t) == Reading::kBroken;
  return broken && m.data.empty() && m.members.empty() && m.pass.user.empty() && m.word.empty() && m.member == 0;  // (nothing of it is handed on)
}
static std::string With(std::string t, const std::string& what, const std::string& by) {
  const size_t at = t.find(what);
  if (at == std::string::npos) {
    std::printf("FAIL the test itself: no %s\n", what.c_str());
    ++g_failures;
    return t;
  }
  return t.replace(at, what.size(), by);
}

int main() {
  const std::string resume = "0123456789abcdef0123456789ABCDEF";
  const std::string opened = "{\"t\":\"opened\",\"room\":\"K7QM4X\",\"member\":1,\"resume\":\"" + resume + "\",\"max\":6}";
  const std::string waiting = "{\"t\":\"waiting\",\"member\":3,\"resume\":\"" + resume + "\"}";
  const std::string pass = "{\"urls\":[\"turn:relay.test:3478\"],\"user\":\"u1\",\"cred\":\"c1\",\"ttl\":900,\"renew\":420}";
  const std::string admitted = "{\"t\":\"admitted\",\"pass\":" + pass + ",\"members\":[1,2]}";

  // ---- each kind, whole; then with each of its parts missing, of another type, out of range ----
  CHECK(Good(opened) && m.type == Type::kOpened && m.room == "K7QM4X" && m.member == 1 && m.resume == resume);
  CHECK(Good(waiting) && m.type == Type::kWaiting && m.member == 3);
  CHECK(Good(admitted) && m.type == Type::kAdmitted && m.members == (std::vector<MemberId>{1, 2}) && m.pass.host == "relay.test" && m.pass.port == 3478 &&
        m.pass.user == "u1" && m.pass.password == "c1" && m.pass.ttl_s == 900 && m.pass.renew_s == 420);
  CHECK(Good("{\"t\":\"pass\",\"pass\":" + pass + "}") && m.type == Type::kPass);
  CHECK(Good("{\"t\":\"resumed\",\"member\":2,\"admitted\":true,\"members\":[1]}") && m.admitted && m.members.size() == 1);
  CHECK(Good("{\"t\":\"resumed\",\"member\":2,\"admitted\":false}") && !m.admitted);
  CHECK(Good("{\"t\":\"msg\",\"from\":1,\"d\":\"Zm9v\"}") && m.type == Type::kMessage && m.data == (Bytes{'f', 'o', 'o'}));
  for (const char* t : {"knock", "joined", "gone"}) CHECK(Good(std::string("{\"t\":\"") + t + "\",\"member\":65535}") && m.member == 65535);
  CHECK(Good("{\"t\":\"error\",\"why\":\"limit\",\"until\":1800000000,\"retry\":60}") && m.word == word::kLimit && m.until == 1800000000 && m.retry_s == 60);
  CHECK(Good("{\"t\":\"closed\",\"why\":\"room_over\"}") && m.type == Type::kClosed && m.until == 0 && m.retry_s == 0);
  for (const auto& [text, part] : std::vector<std::pair<std::string, std::string>>{
           {opened, "\"room\":\"K7QM4X\","}, {opened, "\"member\":1,"}, {opened, ",\"resume\":\"" + resume + "\""}, {waiting, "\"member\":3,"},
           {waiting, ",\"resume\":\"" + resume + "\""}, {admitted, "\"pass\":" + pass + ","}, {admitted, ",\"members\":[1,2]"},
           {admitted, "\"urls\":[\"turn:relay.test:3478\"],"}, {admitted, "\"user\":\"u1\","}, {admitted, "\"cred\":\"c1\","}, {admitted, "\"ttl\":900,"},
           {admitted, ",\"renew\":420"}, {opened, "\"t\":\"opened\","}})
    CHECK(Broken(With(text, part, "")));
  CHECK(Broken("{\"t\":\"msg\",\"from\":1}") && Broken("{\"t\":\"msg\",\"d\":\"Zm9v\"}") && Broken("{\"t\":\"knock\"}") && Broken("{\"t\":\"closed\"}") &&
        Broken("{\"t\":\"resumed\",\"member\":2}") && Broken("{\"t\":\"resumed\",\"admitted\":true}"));
  for (const char* bad : {"0", "-1", "65536", "1.5", "1e9", "\"1\"", "null", "true", "[1]", "{}"}) CHECK(Broken(std::string("{\"t\":\"knock\",\"member\":") + bad + "}"));
  CHECK(Broken(With(opened, "\"member\":1", "\"member\":2")) && Broken(With(waiting, "\"member\":3", "\"member\":1")));  // (the host is always 1)
  for (const char* bad : {"\"K7QM4\"", "\"K7QM4XX\"", "\"k7qm4x\"", "\"../../\"", "\"K7QM4U\"", "7", "null", "\"\""}) CHECK(Broken(With(opened, "\"K7QM4X\"", bad)));
  CHECK(Broken(With(opened, resume, resume + "0")) && Broken(With(opened, resume, resume.substr(1))) && Broken(With(opened, resume, "g" + resume.substr(1))));
  CHECK(Broken("{\"t\":\"resumed\",\"member\":2,\"admitted\":1}") && Broken("{\"t\":\"resumed\",\"member\":2,\"admitted\":true,\"members\":1}"));

  // ---- lists ----
  const auto list = [](size_t n) {
    std::string t = "[1";
    for (size_t i = 1; i < n; ++i) t += "," + std::to_string(i + 1);
    return t + "]";
  };
  CHECK(Good(With(admitted, "[1,2]", list(kMaxListed))) && Broken(With(admitted, "[1,2]", list(kMaxListed + 1))) && Good(With(admitted, "[1,2]", "[]")));
  for (const char* bad : {"[0]", "[65536]", "[1.5]", "[\"1\"]", "[null]", "[[1]]"}) CHECK(Broken(With(admitted, "[1,2]", bad)));

  // ---- a pass ----
  const auto user = [&](size_t n) { return With(admitted, "\"u1\"", "\"" + std::string(n, 'u') + "\""); };
  CHECK(Good(user(kMaxPassText)) && Broken(user(kMaxPassText + 1)) && Broken(user(0)) && Broken(With(admitted, "\"u1\"", "\"a,b\"")) &&
        Broken(With(admitted, "\"u1\"", "\"a b\"")) && Broken(With(admitted, "\"c1\"", "7")) && Broken(With(admitted, "\"c1\"", "\"\\u0000\"")));
  const auto url = [&](const std::string& u) { return With(admitted, "\"turn:relay.test:3478\"", u); };
  CHECK(Good(url("\"turn:" + std::string(255, 'h') + ":1\"")) && Broken(url("\"turn:" + std::string(256, 'h') + ":1\"")) && Good(url("\"turn:h:65535\"")));
  for (const char* bad : {"\"turn:h:65536\"", "\"turn:h:0\"", "\"turn:h:\"", "\"turn:h\"", "\"turn::1\"", "\"stun:h:1\"", "\"turn:h:1?transport=tcp\"", "\"turn:a,b:1\"",
                          "\"turn:h:-1\"", "\"turn:h:123456\"", "\"\"", "7", "\"turn:h:1\",\"turn:h:2\"", ""})
    CHECK(Broken(url(bad)));
  for (const char* key : {"\"ttl\":900", "\"renew\":420"}) {
    const std::string name = std::string(key).substr(0, std::string(key).find(':') + 1);
    CHECK(Good(With(admitted, key, name + "1")) && Good(With(admitted, key, name + "86400")));
    for (const char* bad : {"0", "-5", "86401", "1e300", "1.5", "\"900\""}) CHECK(Broken(With(admitted, key, name + bad)));
  }

  // ---- a member's bytes ----
  const auto msg = [](const std::string& d) { return "{\"t\":\"msg\",\"from\":2,\"d\":\"" + d + "\"}"; };
  CHECK(Good(msg(std::string(kMaxData, 'A'))) && m.data.size() == kMaxData / 4 * 3 && Broken(msg(std::string(kMaxData + 4, 'A'))));
  for (const char* bad : {"", "A", "AAA", "AAA!", "AA==AAAA", "A===", "Zh=="}) CHECK(Read(msg(bad)) == Reading::kBadData && m.data.empty());

  // ---- words and times ----
  CHECK(Good("{\"t\":\"closed\",\"why\":\"something_new\"}") && m.word == word::kDown);
  CHECK(Good("{\"t\":\"closed\",\"why\":\"" + std::string(40, 'x') + "\"}") && Broken("{\"t\":\"closed\",\"why\":\"" + std::string(41, 'x') + "\"}") &&
        Broken("{\"t\":\"closed\",\"why\":5}"));
  CHECK(Good("{\"t\":\"error\",\"why\":\"down\",\"until\":100000000000,\"retry\":86400}") && Broken("{\"t\":\"error\",\"why\":\"down\",\"until\":100000000001}") &&
        Broken("{\"t\":\"error\",\"why\":\"down\",\"retry\":86401}") && Broken("{\"t\":\"error\",\"why\":\"down\",\"retry\":-1}") && Broken("{\"t\":\"error\",\"why\":\"down\",\"until\":\"x\"}"));

  // ---- the text as a whole ----
  const std::string fill = "{\"t\":\"gone\",\"member\":2,\"x\":\"";
  const auto sized = [&](size_t n) { return fill + std::string(n - fill.size() - 2, 'x') + "\"}"; };
  CHECK(sized(kMaxServerText).size() == kMaxServerText && Good(sized(kMaxServerText)) && Broken(sized(kMaxServerText + 1)));
  CHECK(Good("{\"t\":\"gone\",\"member\":2,\"x\":[[[]]]}") && Broken("{\"t\":\"gone\",\"member\":2,\"x\":[[[[]]]]}") && Broken(std::string(5000, '[')));
  CHECK(Good("{\"t\":\"gone\",\"member\":2,\"x\":\"[[[[[[ \\\" {{{{{\"}"));   // (brackets inside a text are none)
  for (const char* bad : {"", " ", "{", "}", "[]", "\"t\"", "null", "{\"t\":5}", "{\"t\":null}", "{\"t\":\"gone\",\"member\":2} x", "{\"t\":\"gone\",\"member\":2,}", "\xFF\xFE"})
    CHECK(Broken(bad));
  CHECK(Broken("{\"t\":\"" + std::string(41, 'x') + "\"}") && Read("{\"t\":\"something_new\",\"member\":\"?\"}") == Reading::kUnknown);
  CHECK(Broken(std::string("{\"t\":\"gone\",\"member\":2}\0", 24)));

  // ---- a refusal's headers ----
  SocketEvent e;
  e.word = "slow_down", e.retry_s = -7, e.until = -1, e.host_protocol = 70000;
  CheckRefusal(&e);
  CHECK(e.word == "slow_down" && e.retry_s == 0 && e.until == 0 && e.host_protocol == 0);
  e.word = "<script>", e.retry_s = 2000000000, e.until = INT64_MAX, e.host_protocol = 30;
  CheckRefusal(&e);
  CHECK(e.word == "down" && e.retry_s == kMaxSeconds && e.until == kMaxUnix && e.host_protocol == 30);
  e = {};
  CheckRefusal(&e);
  CHECK(e.word.empty());   // (no word: the line was open before)

  std::printf("test_message: %d checks, %d failed\n", g_checks, g_failures);
  return g_failures ? 1 : 0;
}
