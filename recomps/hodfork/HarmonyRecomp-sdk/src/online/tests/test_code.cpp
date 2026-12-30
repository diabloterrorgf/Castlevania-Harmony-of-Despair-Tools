// OpenHoD online: room codes and the room server's address (room/code.h, room/server.h). Run by src/online/tests/run_tests.cmd.
#include <cstdio>
#include <string>

#include "../room/code.h"
#include "../room/server.h"

using namespace online::room;

static int g_failures = 0;
#define CHECK(cond)                                               \
  do {                                                            \
    if (!(cond)) {                                                \
      std::printf("FAIL %s:%d: %s\n", __FILE__, __LINE__, #cond); \
      ++g_failures;                                               \
    }                                                             \
  } while (0)

int main() {
  std::string p;
  for (const char* good : {"K7QM-4XTR-9BHD", "k7qm4xtr9bhd", " K7QM 4XTR 9BHD\r\n", "K-7-Q-M-4-X-T-R-9-B-H-D"})
    CHECK(ReadCode(good, &p) && p == "K7QM4XTR9BHD");
  CHECK(ReadCode("ilou-ILOU-0000", &p) && p == "110V110V0000");   // (what looks alike)
  p = "kept";
  for (const char* bad : {"", "K7QM-4XTR-9BH", "K7QM-4XTR-9BHDX", "K7QM-4XTR-9BH!", "K7QM_4XTR_9BHD", "K7QM-4XTR-9BH\xC3\x84"})
    CHECK(!ReadCode(bad, &p) && p == "kept");
  CHECK(ShowCode("K7QM4XTR9BHD") == "K7QM-4XTR-9BHD" && RoomNumberOf("K7QM4XTR9BHD") == "K7QM4X" && KeyOf("K7QM4XTR9BHD") == "TR9BHD");

  CHECK(KindOfCode("K7QM-4XTR-9BHD") == CodeKind::kRoom);
  CHECK(KindOfCode("123456789012") == CodeKind::kRoom);
  CHECK(KindOfCode("109775240000000001") == CodeKind::kSteam && KindOfCode(" 109775240000000001 \n") == CodeKind::kSteam);
  CHECK(KindOfCode("1.2.3.4:47661#ABCDEFGHIJKLMNOPQRSTUVWXYZ") == CodeKind::kDirect && KindOfCode("K7QM-4XTR-9BHD#") == CodeKind::kDirect);
  CHECK(KindOfCode("hello") == CodeKind::kNone && KindOfCode("") == CodeKind::kNone && KindOfCode("12345678901234") == CodeKind::kNone);

  CHECK(GoodServerAddress("https://rooms.example.org") && GoodServerAddress("https://rooms.example.org:8443"));
  CHECK(GoodServerAddress("http://127.0.0.1:8787"));
  for (const char* bad : {"", "https://", "http://rooms.example.org", "http://127.0.0.1", "http://127.0.0.1:", "http://127.0.0.1:80@x", "http://127.0.0.1:123456",
                          "http://localhost:80", "https://a/b", "https://user@host", "https://:80", "rooms.example.org", "https://a b"})
    CHECK(!GoodServerAddress(bad));
  CHECK(!kRoomCodesReady || GoodServerAddress(kRoomServer));

  CHECK(Meaning(word::kNoRoom) == Meaning(word::kWrongKey));   // (a guesser learns nothing)
  CHECK(Meaning("something new").find("something new") != std::string::npos);

  std::printf("test_code: %d failed\n", g_failures);
  return g_failures ? 1 : 0;
}
