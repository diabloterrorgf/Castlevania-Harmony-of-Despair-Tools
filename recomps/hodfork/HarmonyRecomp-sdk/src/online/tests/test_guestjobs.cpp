// OpenHoD online: helper threads that finish work for the game never write into memory the game no longer has
// (guestjobs.h; sessions.cpp itself, over stub_sdk/ and a fake lobby whose search waits as long as the test says).
#include <atomic>
#include <chrono>
#include <condition_variable>
#include <cstdio>
#include <cstring>
#include <thread>

#include "../game/members.h"
#include "../game/sessions.cpp"

static int g_failures = 0;
#define CHECK(cond, ...)                                            \
  do {                                                              \
    if (!(cond)) {                                                  \
      std::printf("FAIL %s:%d: %s: ", __FILE__, __LINE__, #cond);   \
      std::printf(__VA_ARGS__);                                     \
      std::printf("\n");                                            \
      ++g_failures;                                                 \
    }                                                               \
  } while (0)

using namespace std::chrono_literals;
static std::mutex g_mu;
static std::condition_variable g_cv;
static bool g_open = true;                    // false: a search waits for a silent member
static std::atomic<int> g_waiting{0}, g_done{0};
static std::vector<uint64_t> g_withdrawn;
static std::vector<online::game::lobby::Property> g_properties;  // what the found room advertises

static std::string g_search_ms;  // HOD_TEST_ONLINE_SEARCH_MS
namespace hod {
std::string ProcessEnv(const char* name) {
  return std::strcmp(name, "HOD_TEST_ONLINE_SEARCH_MS") ? "" : g_search_ms;
}
// (test_drawnname.cpp has the rule; here: fonts with every letter but one)
std::string drawnname::OfPlayer(std::string_view name, int place) {
  return name == "\xED\x95\x9C" ? "Player " + std::to_string(place) : std::string(name);
}
}  // namespace hod

namespace online::game {
namespace chsync {
void AddToAd(std::vector<lobby::Property>*) {}
void Localize(std::vector<lobby::Found>*) {}
}  // namespace chsync
namespace lobby {
std::vector<Found> Search(int, std::optional<uint64_t>) {
  std::unique_lock lock(g_mu);
  ++g_waiting;
  g_cv.wait(lock, [] { return g_open; });
  --g_waiting;
  ++g_done;
  Found f;
  f.ad.id = 0x1234;
  f.ad.max_public = 6;
  f.host = 0x0A000002;
  f.ad.properties = g_properties;
  return {f};
}
void Advertise(const SessionAd&) {}
void Withdraw(uint64_t id) { g_withdrawn.push_back(id); }
void ReleaseQosListen(uint64_t) {}
}  // namespace lobby
}  // namespace online::game
namespace online::vnet {
bool Started() { return true; }
std::string SelfName() { return "me"; }
mesh::PeerId SelfId() { return 1; }
std::vector<mesh::Member> Members() { return {}; }
uint32_t SelfAddress() { return 0x0A000001; }
}  // namespace online::vnet

namespace s = online::game::sessions;
constexpr uint32_t kRequest = 0x100, kOverlapped = 0x200, kResults = 0x1000, kResultsSize = 0x800;
static uint8_t* At(uint32_t a) { return online::game::G<uint8_t>(a); }
static uint32_t Word(uint32_t a) { return rex::memory::load_and_swap<uint32_t>(At(a)); }

// The game starts a room search (XSessionSearch).
static uint32_t StartSearch(uint32_t overlapped = kOverlapped) {
  std::memset(At(overlapped), 0, 28);
  std::memset(At(kResults), 0, kResultsSize);
  auto* r = online::game::G<online::game::guest::XGI_SESSION_SEARCH>(kRequest);
  std::memset(r, 0, sizeof *r);
  r->num_results = 5u;
  r->results_buffer_size = kResultsSize;
  r->results_ptr = kResults;
  uint32_t result = 0;
  CHECK(s::HandleXgi(0x000B0016, kRequest, 0, overlapped, &result), "the search is ours");
  return result;
}
static void Hold() {
  std::lock_guard lock(g_mu);
  g_open = false;
}
static void LetGo() {
  {
    std::lock_guard lock(g_mu);
    g_open = true;
  }
  g_cv.notify_all();
}
template <typename F>
static bool Until(F f) {
  const auto end = std::chrono::steady_clock::now() + 5s;
  while (!f()) {
    if (std::chrono::steady_clock::now() > end) return false;
    std::this_thread::yield();
  }
  return true;
}
// The game's next use of the memory: a pattern that must stay
static void Reuse() {
  std::memset(At(kOverlapped), 0xAB, 28);
  std::memset(At(kResults), 0xAB, kResultsSize);
}
static bool Untouched() {
  for (uint32_t i = 0; i < kResultsSize; ++i)
    if (At(kResults)[i] != 0xAB) return false;
  for (uint32_t i = 0; i < 28; ++i)
    if (At(kOverlapped)[i] != 0xAB) return false;
  return true;
}

static void TestSearch() {
  CHECK(StartSearch() == 0x3E5, "pending");
  CHECK(Until([] { return Word(kOverlapped) == 0; }), "a search completes");
  CHECK(Word(kResults) == 1, "one room: %u", Word(kResults));
}

// Strings a room advertises: with an end always, the host's name short and without control characters.
static void TestStrings() {
  const auto wide = [](const std::string& s) {
    std::vector<uint8_t> v;
    for (char c : s) v.push_back(0), v.push_back(uint8_t(c));
    return v;
  };
  constexpr uint32_t kName = 0x40008109, kOther = 0x40008001;
  const std::pair<online::game::lobby::Property, std::string> cases[] = {
      {{kName, wide(std::string("Soma\0", 5))}, "Soma"},
      {{kName, wide("no end, and much longer than a name")}, "no end, and muc"},
      {{kName, wide("a\r\nb\x1B")}, "ab"},
      {{kName, {0}}, ""},
      {{kName, {0xD5, 0x5C}}, "Player 1"},  // (a letter no font has: the host is the first player)
      {{kOther, wide("a longer text of the game's own")}, "a longer text of the game's own"},
  };
  for (const auto& [property, want] : cases) {
    g_properties = {property};
    StartSearch();
    CHECK(Until([] { return Word(kOverlapped) == 0; }), "a search completes");
    const uint32_t room = Word(kResults + 4), list = Word(room + 0x3C + 24);
    CHECK(Word(room + 0x3C + 16) == 1, "one property");
    const uint32_t size = Word(list + 16), text = Word(list + 20);
    CHECK(size == 2 * want.size() + 2, "%u bytes for '%s'", size, want.c_str());
    std::string got;
    for (uint32_t i = 0; i + 1 < size && At(text)[i + 1]; i += 2) got += char(At(text)[i + 1]);
    CHECK(got == want, "'%s'", got.c_str());
    CHECK(size >= 2 && !At(text)[size - 1] && !At(text)[size - 2], "no end");
  }
  g_properties.clear();
}

static void TestCancel() {
  Hold();
  StartSearch();
  CHECK(Until([] { return g_waiting == 1; }), "the worker waits");
  CHECK(Word(kOverlapped) == 0x3E5, "pending while it waits");
  s::CancelRequest(kOverlapped);
  CHECK(Word(kOverlapped) == 0x4C7, "a cancelled request is answered at once: %X", Word(kOverlapped));
  Reuse();
  const int before = g_done;
  LetGo();
  CHECK(Until([&] { return g_done > before; }), "the worker went on");
  std::this_thread::sleep_for(50ms);
  CHECK(Untouched(), "a cancelled search wrote into memory the game uses again");
  s::CancelRequest(kOverlapped);  // (done already: nothing)
  CHECK(Untouched(), "a second cancel wrote");
}

static void TestTitleEnds() {
  Hold();
  StartSearch();
  CHECK(Until([] { return g_waiting == 1; }), "the worker waits");
  s::TitleEnded();
  Reuse();
  const int before = g_done;
  LetGo();
  CHECK(Until([&] { return g_done > before; }), "the worker went on");
  std::this_thread::sleep_for(50ms);
  CHECK(Untouched(), "a search wrote after the title ended");
  StartSearch();
  CHECK(Word(kOverlapped) == 0x4C7, "a search of an ending title is refused");
  s::TitleLaunches();
  StartSearch();
  CHECK(Until([] { return Word(kOverlapped) == 0; }), "the next launch searches again");
}

// A kit's wait (HOD_TEST_ONLINE_SEARCH_MS): the search is still under way after the members would have answered
static void TestKitWait() {
  g_search_ms = "300";
  const auto start = std::chrono::steady_clock::now();
  StartSearch();
  CHECK(Until([] { return Word(kOverlapped) == 0; }), "a held search completes");
  CHECK(std::chrono::steady_clock::now() - start >= 300ms, "the search did not wait");
  const int before = g_done;
  StartSearch();
  std::this_thread::sleep_for(50ms);
  CHECK(Word(kOverlapped) == 0x3E5, "still under way");
  s::CancelRequest(kOverlapped);
  CHECK(Word(kOverlapped) == 0x4C7, "cancelled in the wait");
  Reuse();
  CHECK(Until([&] { return g_done > before; }), "the worker went on");
  std::this_thread::sleep_for(50ms);
  CHECK(Untouched(), "a search cancelled in the wait wrote");
  g_search_ms.clear();
}

// Start, cancel and reuse on one thread while workers finish at the same moment
static void TestRace() {
  int hits = 0;
  for (int i = 0; i < 400; ++i) {
    const int before = g_done;
    StartSearch();
    if (i % 3) std::this_thread::yield();
    s::CancelRequest(kOverlapped);
    const uint32_t r = Word(kOverlapped);
    if (r != 0 && r != 0x4C7) ++hits;
    Reuse();
    Until([&] { return g_done > before; });  // (the worker is past its wait: it writes now or never)
    if (i % 8 == 0) std::this_thread::sleep_for(1ms);
    if (!Untouched()) ++hits;
  }
  CHECK(hits == 0, "%d of 400 cancelled searches wrote afterwards", hits);
  Until([] { return g_waiting == 0; });
}

static uint32_t g_top = 0x4000;
static int g_allocs = 0;
uint32_t StubAlloc(uint32_t size) {
  ++g_allocs;
  const uint32_t at = g_top;
  g_top += (size + 4095) & ~4095u;
  return at;
}

static void TestObjects() {
  rex::kernel::g_stub_alloc = &StubAlloc;
  uint32_t last = 0;
  for (int i = 0; i < 1000; ++i) {
    const uint32_t obj = s::ObjectForHandle(s::CreateHandle());
    CHECK(obj && obj != last && !(obj & 15), "session object %X", obj);
    last = obj;
  }
  CHECK(g_allocs <= 4, "1000 rooms took %d pages of the game's memory", g_allocs);
}

// The list of the room's players goes with the room (members.h OfSession): entering and leaving one, and a title that ends.
static void TestMemberMap() {
  namespace g = online::game::guest;
  namespace m = online::game::members;
  m::Member one;
  one.id = 32, one.vaddr = 0x0A000002;
  const auto fill = [&] { m::Set({one}); };
  const auto kept = [] { return m::ById(32, nullptr); };
  const auto create = [](uint32_t obj, uint32_t flags) {
    auto* r = online::game::G<g::XGI_SESSION_CREATE>(kRequest);
    std::memset(r, 0, sizeof *r);
    r->obj_ptr = obj, r->flags = flags;
    uint32_t result = 1;
    CHECK(s::HandleXgi(0x000B0010, kRequest, 0, 0, &result) && result == 0, "a session is made");
  };
  const auto remove = [](uint32_t obj) {
    auto* r = online::game::G<g::XGI_SESSION_STATE>(kRequest);
    std::memset(r, 0, sizeof *r);
    r->obj_ptr = obj;
    uint32_t result = 1;
    CHECK(s::HandleXgi(0x000B0011, kRequest, 0, 0, &result) && result == 0, "a session goes");
  };
  constexpr uint32_t kRoom = 0x3000, kStats = 0x3010, kNext = 0x3020;
  const uint32_t room_flags = g::kFlagHost | g::kFlagPeerNetwork;
  fill(), create(kRoom, room_flags);
  CHECK(!kept(), "the last room's players in a new room");
  fill(), create(kStats, 0x706);  // (the leaderboards' session: no room)
  CHECK(kept(), "a session that is no room dropped the players");
  remove(kStats);
  CHECK(kept(), "the end of a session that is no room dropped the players");
  remove(kRoom);
  CHECK(!kept(), "the players stayed after the room");
  fill(), create(kRoom, room_flags), create(kNext, room_flags), fill(), remove(kRoom);
  CHECK(kept(), "an older room's end dropped this room's players");
  s::TitleEnded();
  CHECK(!kept(), "the players stayed after the title's end");
  s::TitleLaunches();
  fill(), create(kRoom, room_flags), fill();
  s::NewLaunch();
  CHECK(!kept(), "the players stayed over a new launch");
}

int main() {
  TestMemberMap();
  TestSearch();
  TestStrings();
  TestCancel();
  TestTitleEnds();
  TestKitWait();
  TestRace();
  TestObjects();
  std::printf(g_failures ? "test_guestjobs: %d FAILED\n" : "test_guestjobs: OK\n", g_failures);
  return g_failures != 0;
}
