// openhod: the palettes as looks (src/hod/chars/palette_set.h): saved, received and replay palettes in the list, equal ones,
// the way from a saved palette to its look, body paths and the tree of files in memory.
#include <cstdio>

#include "../chars/palette_set.h"

using namespace hod::chars::palette;
namespace looks = hod::chars::looks;

static int g_fail = 0;
#define CHECK(c) \
  do { if (!(c)) { std::printf("FAIL line %d: %s\n", __LINE__, #c); ++g_fail; } } while (0)

static Uuid U(int n) {
  char t[40];
  std::snprintf(t, sizeof t, "00000000-0000-4000-8000-%012d", n);
  Uuid u;
  CHECK(hod::ids::Parse(t, &u));
  return u;
}
static const Uuid kSoma = U(1), kNathan = U(2);

static Palette P(int id, const Uuid& who, uint8_t base, uint8_t red) {
  Palette p;
  p.uuid = U(id), p.character = who, p.base = base, p.name = "Custom " + std::to_string(id);
  for (uint8_t c = 1; c < 16; ++c) p.colors[{uint8_t(0), c}] = {red, c, 7};
  return p;
}

static void Looks_() {
  looks::Look mod;
  mod.uuid = U(50), mod.character = kSoma, mod.name = "Mod", mod.base = 2;
  const looks::List installed({mod}, nullptr);
  looks::ClearChoices();

  static Set s;
  CHECK(s.store.Put(P(10, kSoma, 3, 1)) && s.store.Put(P(11, kSoma, 3, 1)) && s.store.Put(P(12, kNathan, 5, 9)));
  const Uuid same = s.ContentOf(kSoma, U(10)), other = s.ContentOf(kNathan, U(12));
  CHECK(same == s.ContentOf(kSoma, U(11)) && same != other && IsContentUuid(same));
  CHECK(s.ContentOf(kNathan, U(10)).IsNil() && s.ContentOf(kSoma, U(99)).IsNil());

  looks::List l = s.Looks(installed);
  CHECK(l.All().size() == 3);                                       // the equal ones are one look
  CHECK(l.Of(kSoma).size() == 1 && l.Of(kSoma)[0]->uuid == U(50));  // the picker's mod entries: no run-time look
  CHECK(l.Of(kNathan).empty());
  const looks::Look* r = l.Find(kSoma, same);
  CHECK(r && r->runtime && r->base == 3 && r->name == "Custom 10" && !l.Find(kNathan, same));

  // the saved choice names the palette, the world its content
  const auto publish = [&] { looks::Publish(std::make_shared<const looks::List>(s.Looks(installed))); };
  publish();
  looks::SetTranslate([](const Uuid& c, const Uuid& p) { return s.ContentOf(c, p); });
  looks::Choose(kSoma, U(11), 3);
  CHECK(looks::Local(kSoma, 3) && looks::Local(kSoma, 3)->uuid == same && !looks::Local(kSoma, 4));
  CHECK(s.store.Erase(U(10)));
  publish();
  CHECK(looks::Local(kSoma, 3) && looks::Local(kSoma, 3)->uuid == same);  // its twin is gone, it isn't
  const Palette edit = P(11, kSoma, 3, 200);
  CHECK(s.store.Put(edit));
  publish();
  CHECK(looks::Local(kSoma, 3) && looks::Local(kSoma, 3)->uuid == edit.Content() && edit.Content() != same);
  CHECK(!s.Content(same) && s.Content(edit.Content()));
  // a plain color picked: the choice goes, because the palette is here; one that isn't here stays
  looks::ChooseColor(kSoma, 3);
  CHECK(looks::Chosen(kSoma, 3).IsNil());
  looks::Choose(kSoma, U(77), 3);
  looks::ChooseColor(kSoma, 3);
  CHECK(looks::Chosen(kSoma, 3) == U(77) && !looks::Local(kSoma, 3));
  looks::Choose(kSoma, U(50), 2);
  CHECK(looks::Local(kSoma, 2) && looks::Local(kSoma, 2)->name == "Mod");  // a mod's look as before
  looks::Choose(kSoma, edit.Content(), 3);  // a content UUID in the save isn't a palette's own
  CHECK(!looks::Local(kSoma, 3));

  // what others sent, and the replay's (which names its content)
  Shared sent{{}, kSoma, 6, P(1, kSoma, 6, 77).colors};
  const auto wire = WriteWire(sent);
  CHECK(s.received.Put(9, wire.data(), wire.size(), 1000) == Received::Take::Kept);
  const Uuid theirs = ContentUuid(kSoma, 6, sent.colors);
  CHECK(s.Content(theirs) && s.Content(theirs)->base == 6);
  publish();
  looks::SetMember(4, theirs);
  CHECK(looks::OfMember(4, kSoma) && looks::OfMember(4, kSoma)->runtime && !looks::OfMember(4, kNathan));
  s.received.Forget(9);
  publish();
  CHECK(!looks::OfMember(4, kSoma) && !s.Content(theirs));
  sent.content = theirs;
  s.replay = sent;
  publish();
  looks::SetOverride(theirs);
  CHECK(looks::Local(kSoma, 0) && looks::Local(kSoma, 0)->uuid == theirs);
  looks::ClearOverride();
  looks::SetTranslate(nullptr);
}

// The one way saved palettes change: an edit keeps its base and its character, a deletion drops the choice that names it
// (in whatever color it was made with) and leaves an equal twin and other characters' choices alone.
static void SaveDelete() {
  looks::ClearChoices();
  Set s;
  CHECK(Save(s, P(20, kSoma, 4, 1)) && Save(s, P(21, kSoma, 4, 1)) && Save(s, P(22, kNathan, 1, 5)));
  CHECK(!Save(s, P(23, kSoma, 8, 1)) && !s.store.Find(U(23)));  // (base 8: not valid)
  Palette e = P(20, kSoma, 6, 90);
  CHECK(Save(s, e) && s.store.Find(U(20))->base == 4 && s.store.Find(U(20))->colors == e.colors);
  CHECK(!Save(s, P(20, kNathan, 4, 1)) && s.store.Find(U(20))->character == kSoma);  // (never to another character)
  CHECK(s.store.Of(kSoma).size() == 2 && s.store.Of(kSoma)[0]->uuid == U(20));  // (an edit keeps its place)
  looks::Choose(kSoma, U(21), 4);
  looks::Choose(kNathan, U(22), 3);  // (a color picked without us since: another base byte)
  CHECK(Delete(s, U(20)) && looks::Chosen(kSoma, 4) == U(21));  // (not the one chosen)
  CHECK(Delete(s, U(21)) && looks::Chosen(kSoma, 4).IsNil() && looks::HasChoices());
  CHECK(Delete(s, U(22)) && !looks::HasChoices() && s.store.All().empty());
  CHECK(!Delete(s, U(22)) && !Delete(s, U(99)));
  looks::Choose(kSoma, U(50), 2);  // (a mod's look stays)
  CHECK(Save(s, P(24, kSoma, 2, 1)) && Delete(s, U(24)) && looks::Chosen(kSoma, 2) == U(50));
  looks::ClearChoices();
}

static void Paths() {
  std::string d, f;
  CHECK(SplitBody("package12:data/opd/player/c/p_c1.opd", &d, &f) && d == "package12:" && f == "data\\opd\\player\\c");
  CHECK(SplitBody("data/opd/player/soma/p_soma.opd", &d, &f) && d == "game:" && f == "data\\opd\\player\\soma");
  CHECK(SplitBody("game:\\data\\x.opd", &d, &f) && d == "game:" && f == "data");
  for (const char* bad : {"", "x.opd", "game:", "game:x.opd", ":data/x.opd", "data/../x.opd", "a:b:data/x.opd", "data/./x.opd"})
    CHECK(!SplitBody(bad, &d, &f));
}

static void Trees() {
  const auto a = std::make_shared<const std::vector<uint8_t>>(std::vector<uint8_t>{1, 2, 3});
  const auto b = std::make_shared<const std::vector<uint8_t>>(std::vector<uint8_t>{4});
  const Tree t("data\\opd\\c", {{"u1.opd", a}, {"v1.col", b}});
  using K = Tree::Kind;
  CHECK(t.Find("").kind == K::Folder && t.Find("\\").kind == K::Folder && t.Find("DATA/OPD").path == "data\\opd");
  CHECK(t.Find("data\\opd\\c\\U1.OPD").kind == K::File && t.Find("data/opd/c/u1.opd").bytes == a.get());
  CHECK(t.Find("data/opd/c/v1.col").path == "data\\opd\\c\\v1.col");
  for (const char* no : {"opd", "data/x", "data/opd/c/u2.opd", "data/opd/u1.opd", "data/opd/c/u1.opd/x", "u1.opd"})
    CHECK(t.Find(no).kind == K::None);
  CHECK(t.Children("").size() == 1 && t.Children("")[0].name == "data" && t.Children("data")[0].path == "data\\opd");
  CHECK(t.Children("data/opd/c").size() == 2 && t.Children("data/opd/c")[1].name == "v1.col");
  CHECK(t.Children("data/opd/c/u1.opd").empty() && t.Children("no").empty());
}

// Where a palette came from (only other players' count against palette_game.cpp's budget), the store's cached content
// UUIDs after each change, the budget, and the retry pacing.
static void Origins() {
  Set s;
  const Palette mine = P(20, kSoma, 2, 40);
  CHECK(s.store.Put(mine));
  Set::Whence w{false, 5};
  CHECK(s.Content(mine.Content(), &w) && w.own);
  Shared sent{{}, kSoma, 6, P(21, kSoma, 6, 41).colors};
  const auto wire = WriteWire(sent);
  CHECK(s.received.Put(9, wire.data(), wire.size(), 1000) == Received::Take::Kept);
  const Uuid theirs = ContentUuid(kSoma, 6, sent.colors);
  w = {};
  CHECK(s.Content(theirs, &w) && !w.own && w.sender == 9);
  sent.content = theirs;
  s.replay = sent;  // the playing replay's: this PC's own
  w = {};
  CHECK(s.Content(theirs, &w) && w.own);
  // sent by someone and saved here too: own
  s.replay.reset();
  const Uuid before = mine.Content();
  Palette same = P(22, kSoma, 6, 41);
  CHECK(s.store.Put(same));
  w = {};
  CHECK(s.Content(theirs, &w) && w.own);
  // the cached contents follow each change
  Palette edited = mine;
  edited.colors[{uint8_t(0), uint8_t(1)}] = {1, 2, 3};
  CHECK(s.store.Put(edited) && !s.Content(before) && s.Content(edited.Content()));
  CHECK(s.store.Contents().size() == 2 && s.store.Contents()[0] == edited.Content());
  CHECK(s.store.Erase(edited.uuid) && !s.Content(edited.Content()) && s.store.Contents().size() == 1);
  const auto bytes = s.store.Encode();
  s.store.Clear();
  CHECK(s.store.Contents().empty() && s.Content(same.Content()));  // (still the received one)
  CHECK(s.store.Decode(bytes.data(), bytes.size()) == 0 && s.store.Contents().size() == 1);
  CHECK(!s.Content(U(23)) && !s.Content(Uuid{}));

  // the budget: a few per sender, a bound for all; a content counts once
  Budget b;
  const auto content = [](int n) { return ContentUuid(U(1000 + n), 0, {}); };
  for (size_t i = 0; i < Budget::kPerSender; ++i) CHECK(b.Take(1, content(int(i))) == Budget::Say::Ok);
  CHECK(b.Take(1, content(0)) == Budget::Say::Ok && b.Used() == Budget::kPerSender);  // (made already)
  CHECK(b.Take(1, content(100)) == Budget::Say::SenderFull && b.Used() == Budget::kPerSender);
  int n = 200;
  for (uint64_t who = 2; b.Used() < Budget::kTotal; ++who)
    for (size_t i = 0; i < Budget::kPerSender && b.Used() < Budget::kTotal; ++i) CHECK(b.Take(who, content(n++)) == Budget::Say::Ok);
  CHECK(b.Take(9999, content(n++)) == Budget::Say::AllFull && b.Used() == Budget::kTotal);
  CHECK(b.Take(1, content(3)) == Budget::Say::Ok);  // (one that has files still has them)
  b.Clear();
  CHECK(b.Used() == 0 && b.Take(1, content(100)) == Budget::Say::Ok);
  // a flood: one sender stating a new palette 4 times a second for an hour gets kPerSender, a thousand senders kTotal
  b.Clear();
  size_t ok = 0;
  for (int i = 0; i < 4 * 3600; ++i) ok += b.Take(7, content(5000 + i)) == Budget::Say::Ok;
  CHECK(ok == Budget::kPerSender);
  for (uint64_t who = 100; who < 1100; ++who) ok += b.Take(who, content(int(30000 + who))) == Budget::Say::Ok;
  CHECK(ok == Budget::kTotal && b.Used() == Budget::kTotal);

  // the retry pacing: a few tries, then never again; the other doubles up to its end and keeps going
  Retry make{2000, 16000, 4};
  CHECK(make.Due(0) && !make.GaveUp());
  make.Fail(100);
  CHECK(!make.Due(2099) && make.Due(2100));
  make.Fail(2100);
  CHECK(!make.Due(6099) && make.Due(6100));
  make.Fail(6100), make.Fail(14100);
  CHECK(make.GaveUp() && !make.Due(1000000));
  Retry relay{1000, 30000, 0};
  uint64_t t = 0;
  for (int i = 0; i < 100; ++i) relay.Fail(t), t = relay.next_ms;
  CHECK(!relay.GaveUp() && relay.wait_ms == 30000 && relay.Due(t) && !relay.Due(t - 1));
  relay.Reset();
  CHECK(relay.Due(0) && relay.wait_ms == 0);
  Retry odd{5000, 3000, 0};  // (an end below the first wait)
  odd.Fail(0);
  CHECK(odd.wait_ms == 3000);
}

int main() {
  Looks_();
  SaveDelete();
  Paths();
  Trees();
  Origins();
  std::printf(g_fail ? "test_palette_set: %d FAILED\n" : "test_palette_set: all ok\n", g_fail);
  return g_fail != 0;
}
