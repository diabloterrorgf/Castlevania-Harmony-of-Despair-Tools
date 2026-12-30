// openhod: custom palettes (src/hod/chars/palette.h): the content UUID, the chunk OHPL, the message, what others sent.
#include <cstdio>
#include <random>

#include "../chars/palette.h"

using namespace hod::chars::palette;

static int g_fail = 0;
#define CHECK(c) \
  do { if (!(c)) { std::printf("FAIL line %d: %s\n", __LINE__, #c); ++g_fail; } } while (0)

static Uuid U(int n) {
  char t[40];
  std::snprintf(t, sizeof t, "00000000-0000-4000-8000-%012d", n);
  Uuid u;
  hod::ids::Parse(t, &u);
  return u;
}
static Palette P(int uuid, int character, int shade, const std::string& name = "Custom 1") {
  Row r;
  for (int i = 1; i < kRowColors; ++i) r[size_t(i)] = {uint8_t(shade), uint8_t(i), uint8_t(i * 7)};
  Palette p;
  p.uuid = U(uuid), p.character = U(character), p.base = 3, p.name = name;
  p.made_rows = 256, p.made_colors = 4096, p.colors = FromRow(r);
  return p;
}
static Shared S(const Palette& p) { return {p.Content(), p.character, p.base, p.colors}; }

static void Content() {
  const Palette a = P(1, 9, 10);
  Palette b = P(2, 9, 10, "other");
  CHECK(a.Content() == b.Content());  // the name and the palette's own UUID don't count
  CHECK(IsContentUuid(a.Content()) && !IsContentUuid(a.uuid));
  b.base = 4;
  CHECK(a.Content() != b.Content());
  b = a, b.character = U(8);
  CHECK(a.Content() != b.Content());
  b = a, b.colors[{uint8_t(0), uint8_t(15)}].b ^= 1;
  CHECK(a.Content() != b.Content());
  // fixed for ever: replays and other players compare it
  CHECK(hod::ids::Format(a.Content()) == "0b5df610-faec-836c-b2db-4eadb5b70dec");
  Row r{};
  Over(a.colors, 0, &r);
  CHECK(r[0] == Rgb{} && r[15] == (Rgb{10, 15, 105}));
  Over(a.colors, 1, &r);
  CHECK(FromRow(r) == a.colors);
}

static void Save() {
  Store s;
  CHECK(s.Empty() && s.FreeName(U(9), "Custom") == "Custom 1");
  CHECK(s.Put(P(1, 9, 1)) && s.Put(P(2, 9, 2, "Custom 3")) && s.Put(P(3, 8, 3)));
  CHECK(s.FreeName(U(9), "Custom") == "Custom 2" && s.FreeName(U(7), "Custom") == "Custom 1");
  CHECK(s.Put(P(4, 9, 1)));  // equal colors are allowed
  CHECK(s.Of(U(9)).size() == 3 && s.Find(U(4)) && s.Find(U(4))->Content() == s.Find(U(1))->Content());
  Palette bad = P(5, 9, 1);
  bad.base = 8;
  CHECK(!s.Put(bad));
  bad = P(5, 9, 1), bad.colors.clear();
  CHECK(!s.Put(bad));
  bad = P(5, 9, 1), bad.colors[{uint8_t(0), uint8_t(0)}] = {};
  CHECK(!s.Put(bad));
  bad = P(5, 9, 1), bad.name.assign(256, 'x');
  CHECK(!s.Put(bad));
  Palette more = P(3, 8, 4);
  more.more = {1, 2, 3}, more.colors[{uint8_t(2), uint8_t(5)}] = {9, 9, 9};
  CHECK(s.Put(more) && s.All().size() == 4);  // replaced
  const auto bytes = s.Encode();
  Store t;
  CHECK(t.Decode(bytes.data(), bytes.size()) == 0 && t.All().size() == 4 && t.Encode() == bytes);
  CHECK(t.Find(U(3))->more == more.more && t.Find(U(3))->colors == more.colors && t.Find(U(2))->name == "Custom 3");
  CHECK(t.Erase(U(2)) && !t.Erase(U(2)) && t.All().size() == 3);

  // an entry that can't be read stays, and so do the others
  auto broken = bytes;
  broken[4 + 4 + 32] = 99;  // the first entry's base color
  CHECK(t.Decode(broken.data(), broken.size()) == 1 && t.All().size() == 3 && !t.Find(U(1)));
  const auto again = t.Encode();
  Store v;
  CHECK(again.size() == bytes.size() && v.Decode(again.data(), again.size()) == 1 && v.Encode() == again);
  // a count that is too low: the rest stays behind the entries, not read as one
  broken = bytes, broken[3] = 1;
  CHECK(t.Decode(broken.data(), broken.size()) == 1 && t.All().size() == 1 && t.Encode() == broken);
  // cut anywhere, or any byte changed: never a crash, never fewer bytes than came
  for (size_t n = 0; n < bytes.size(); ++n) {
    v.Decode(bytes.data(), n);
    CHECK(n <= 4 || v.Encode().size() >= n);
  }
  std::mt19937 rng(1);
  for (int i = 0; i < 20000; ++i) {
    auto x = bytes;
    x[rng() % x.size()] = uint8_t(rng());
    v.Decode(x.data(), x.size());
    const auto y = v.Encode();
    Store w;
    w.Decode(y.data(), y.size());
    CHECK(w.Encode() == y && w.All().size() == v.All().size());
  }
  v.Clear();
  CHECK(v.Empty());
}

static void Message() {
  const Shared a = S(P(1, 9, 10));
  auto w = WriteWire(a);
  CHECK(w.size() == 84);
  Shared b;
  const char* why = nullptr;
  CHECK(ReadWire(w.data(), w.size(), &b, &why) && b.content == a.content && b.character == a.character && b.base == 3 &&
        b.colors == a.colors);
  // every byte is covered by a check, and every other length is refused
  for (size_t i = 0; i < w.size(); ++i) {
    auto x = w;
    x[i] ^= 0x10;
    CHECK(!ReadWire(x.data(), x.size(), &b, &why) && why);
  }
  for (size_t n = 0; n < w.size(); ++n) CHECK(!ReadWire(w.data(), n, &b));
  w.push_back(0);
  CHECK(!ReadWire(w.data(), w.size(), &b, &why) && std::string(why) == "length");
  Shared full{{}, U(9), 0, {}};  // the largest
  for (int r = 0; r < 256; ++r)
    for (int c = 1; c < 16; ++c) full.colors[{uint8_t(r), uint8_t(c)}] = {1, 2, 3};
  w = WriteWire(full);
  CHECK(w.size() == kWireMax && ReadWire(w.data(), w.size(), &b) && b.colors == full.colors);
  std::mt19937 rng(2);
  for (int i = 0; i < 20000; ++i) {
    std::vector<uint8_t> x(rng() % 200);
    for (auto& v : x) v = uint8_t(rng());
    if (!x.empty()) x[0] = kWireVersion;
    CHECK(!ReadWire(x.data(), x.size(), &b));
  }
}

static void Others() {
  using T = Received::Take;
  Received r;
  std::vector<Shared> s;
  for (int i = 0; i < 8; ++i) s.push_back(S(P(1, 9, i)));
  const auto put = [&](uint64_t who, int i, uint64_t now) {
    const auto w = WriteWire(s[size_t(i)]);
    return r.Put(who, w.data(), w.size(), now);
  };
  CHECK(put(1, 0, 5000) == T::Kept && put(1, 1, 5000) == T::Kept && put(1, 2, 5001) == T::Kept);
  CHECK(!r.Find(1, s[0].content) && r.Find(1, s[1].content) && r.Find(1, s[2].content));  // the two newest
  CHECK(put(1, 1, 5002) == T::Kept);                                                      // again: now the newest
  CHECK(put(1, 3, 5003) == T::Later && put(1, 4, 5004) == T::Later && !r.Find(s[4].content));
  CHECK(put(2, 5, 5004) == T::Kept);  // another sender has its own count
  CHECK(!r.Tick(5999) && r.Tick(6000) && !r.Tick(6001));
  CHECK(r.Find(1, s[4].content) && !r.Find(s[3].content) && r.Find(1, s[1].content) && !r.Find(1, s[2].content));
  CHECK(!r.Find(1, s[5].content) && r.Find(s[5].content));
  auto w = WriteWire(s[6]);
  w[40] ^= 1;
  CHECK(r.Put(2, w.data(), w.size(), 9000) == T::Bad && r.Find(2, s[5].content));
  const std::vector<uint8_t> huge(kWireMax + 1, 1);
  CHECK(r.Put(3, huge.data(), huge.size(), 9000) == T::Bad && r.Put(3, huge.data(), 0, 9000) == T::Bad);
  CHECK(put(1, 5, 9000) == T::Kept);  // two players, the same colors; one leaves
  r.Forget(2);
  CHECK(!r.Find(2, s[5].content) && r.Find(s[5].content));
  r.Clear();
  CHECK(!r.Find(s[5].content));
}

int main(int argc, char**) {
  if (argc > 1) return std::printf("%s\n", hod::ids::Format(P(1, 9, 10).Content()).c_str()), 0;
  Content();
  Save();
  Message();
  Others();
  std::printf(g_fail ? "test_palette: %d FAILED\n" : "test_palette: all ok\n", g_fail);
  return g_fail != 0;
}
