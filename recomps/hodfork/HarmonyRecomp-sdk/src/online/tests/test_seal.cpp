// OpenHoD online: the encryption of a code room with the real library (room/seal_monocypher.cpp), against the answers of a second,
// independent program (HoD Tools: tools/roomserver/make_sealing_vectors.py), and two doors that use it.
//   test_seal <sealing_vectors.json>
#include <cstdio>
#include <fstream>
#include <iterator>
#include <string>

#include "../../hod/ids/json_min.h"
#include "../room/door.h"
#include "fake_room_server.h"

using namespace online::room;

static int g_failures = 0;
#define CHECK(cond)                                               \
  do {                                                            \
    if (!(cond)) {                                                \
      std::printf("FAIL %s:%d: %s\n", __FILE__, __LINE__, #cond); \
      ++g_failures;                                               \
    }                                                             \
  } while (0)

static Bytes Hex(const std::string& s) {
  Bytes out;
  for (size_t i = 0; i + 1 < s.size(); i += 2) out.push_back(static_cast<uint8_t>(std::stoi(s.substr(i, 2), nullptr, 16)));
  return out;
}
static seal::Key K(const Bytes& b, size_t at = 0) {
  seal::Key k{};
  for (size_t i = 0; i < k.size() && at + i < b.size(); ++i) k[i] = b[at + i];
  return k;
}
static Bytes Typed(uint8_t type, const seal::Key& k) {
  Bytes b{type};
  seal::Add(&b, k);
  return b;
}

int main(int argc, char** argv) {
  std::ifstream in(argc > 1 ? argv[1] : "", std::ios::binary);
  const std::string text((std::istreambuf_iterator<char>(in)), {});
  hod::json::Value v;
  std::string error;
  CHECK(hod::json::Parse(text, &v, &error));
  const auto* cases = v.Get("cases");
  size_t n = 0;
  if (cases)
    for (const auto& c : cases->items) {
      ++n;
      const auto hex = [&](const char* key) { return Hex(c.Str(key)); };
      const std::string code = c.Str("code");
      const seal::Key g = steps::Generator(code), a = K(hex("joiner_scalar")), b = K(hex("host_scalar"));
      CHECK(g == K(hex("generator")));
      seal::Key yj, yh, s, s2;
      CHECK(seal::Exchange(a, g, &yj) && seal::Exchange(b, g, &yh) && seal::Exchange(a, yh, &s) && seal::Exchange(b, yj, &s2));
      CHECK(Typed(1, yj) == hex("message1") && Typed(2, yh) == hex("message2") && s == s2 && s == K(hex("shared")));
      const seal::Key k = steps::SharedKey(s, yj, yh);
      CHECK(k == K(hex("k")) && Typed(3, steps::Proof(k, yj, yh)) == hex("message3"));
      const Bytes m4 = hex("message4");
      Bytes plain;
      CHECK(m4.size() > 1 && m4[0] == 4 && seal::Unseal(k, Bytes{4}, m4.data() + 1, m4.size() - 1, &plain) && plain.size() == 44);
      if (plain.size() != 44) continue;
      const seal::Key secret = K(plain);
      CHECK(secret == K(hex("room_secret")) && Bytes(plain.begin() + 32, plain.begin() + 40) == hex("party"));
      const auto number = [&](const char* key) { return static_cast<MemberId>(c.Get(key)->number); };
      const MemberId joiner = number("joiner"), host = number("host");
      CHECK((plain[40] | plain[41] << 8) == joiner && (plain[42] | plain[43] << 8) == host);
      const seal::Key k5 = steps::SignalKey(secret, joiner, host);
      CHECK(k5 == K(hex("key5_joiner_to_host")));
      const Bytes m5 = hex("message5"), head(m5.begin(), m5.begin() + 9);
      CHECK(m5[0] == 5 && seal::Unseal(k5, head, m5.data() + 9, m5.size() - 9, &plain) && plain == hex("signal5"));
      // Whatever is changed in it, or read with another key or for another place: nothing.
      Bytes bad = m5;
      for (size_t i : {size_t{9}, size_t{40}, bad.size() - 1}) {
        bad[i] ^= 1;
        CHECK(!seal::Unseal(k5, head, bad.data() + 9, bad.size() - 9, &plain));
        bad[i] ^= 1;
      }
      Bytes other = head;
      other[1] ^= 1;
      CHECK(!seal::Unseal(k5, other, m5.data() + 9, m5.size() - 9, &plain) && !seal::Unseal(steps::SignalKey(secret, host, joiner), head, m5.data() + 9, m5.size() - 9, &plain));
      // ... and our own sealing opens again.
      const Bytes sealed = seal::Seal(k5, head, hex("signal5"));
      CHECK(seal::Unseal(k5, head, sealed.data(), sealed.size(), &plain) && plain == hex("signal5") && sealed != seal::Seal(k5, head, hex("signal5")));
    }
  CHECK(n >= 3);
  seal::Key none;
  CHECK(!seal::Exchange(seal::RandomKey(), seal::Key{}, &none));  // (a point that makes every result zero)

  // Two doors with it, the right code and a wrong one.
  online_test::FakeServer s;
  Door door(s.Connect(), "https://x", 31), good(s.Connect(), "https://x", 31), wrong(s.Connect(), "https://x", 31);
  std::vector<DoorEvent> e0, e1, e2;
  door.Host();
  uint64_t now = 1000;
  door.Poll(now, &e0);
  std::string code = door.Code();
  good.Join(code);
  code[11] = code[11] == 'A' ? 'B' : 'A';
  wrong.Join(code);
  for (int i = 0; i < 20; ++i) door.Poll(now += 10, &e0), good.Poll(now, &e1), wrong.Poll(now, &e2);
  CHECK(!e1.empty() && e1.back().type == DoorEvent::Type::kReady && good.JoinKey() == door.JoinKey() && good.Party() == door.Party());
  CHECK(!e2.empty() && e2.back().type == DoorEvent::Type::kFailed && e2.back().word == "wrong_key");

  std::printf("test_seal: %zu cases, %d failed\n", n, g_failures);
  return g_failures ? 1 : 0;
}
