// The finished picture's file (picture.h): the request, its states, and a file a plain PNG reader reads back.
// test_picture.exe OUT_DIR; test_picture.py then reads OUT_DIR\pictures\two.png.
#include "../picture.h"

#include <chrono>
#include <cstdio>
#include <thread>

namespace pic = hod::picture;

static int g_fail = 0;
#define CHECK(c, what) ((c) ? (void)0 : (void)(++g_fail, std::printf("FAIL line %d: %s\n", __LINE__, what)))

static pic::State WaitDone() {
  pic::State s = pic::Now();
  for (int i = 0; i < 1000 && s.phase == pic::Phase::kBusy; ++i) {
    std::this_thread::sleep_for(std::chrono::milliseconds(10));
    s = pic::Now();
  }
  return s;
}

int main(int argc, char** argv) {
  if (argc < 2) return 2;
  const std::filesystem::path folder = std::filesystem::path(argv[1]) / "pictures";
  std::filesystem::remove_all(folder);
  std::string why;
  CHECK(pic::Now().phase == pic::Phase::kNone, "nothing asked yet");
  CHECK(!pic::Save("a", &why) && why == "no source", "before Install");

  std::function<void(pic::Picture)> waiting;
  pic::Install([&](std::function<void(pic::Picture)> f) { waiting = std::move(f); }, folder);
  for (const char* bad : {"", "a.b", "..", "a/b", "a\\b", "c:x", "a b"})
    CHECK(!pic::Save(bad, &why) && why == "bad name", bad);
  CHECK(!pic::Save(std::string(65, 'a'), &why) && why == "bad name", "65 characters");

  CHECK(pic::Save("two", &why) == 1, "the first request");
  CHECK(pic::Now().phase == pic::Phase::kBusy && !pic::Save("b", &why) && why == "busy", "one at a time");
  // 211 x 200: more than one stored block (254 kB); each pixel its own value, unused bits set
  pic::Picture p;
  p.width = 211, p.height = 200, p.driver = "vulkan";
  for (uint32_t y = 0; y < p.height; ++y)
    for (uint32_t x = 0; x < p.width; ++x) p.pixels.push_back(3u << 30 | (x * y % 1024) << 20 | (y * 5) << 10 | x * 4);
  waiting(p);
  pic::State s = WaitDone();
  CHECK(s.phase == pic::Phase::kDone && s.id == 1 && s.name == "two" && s.width == 211 && s.height == 200 &&
            s.bits == 10 && s.driver == "vulkan" && s.why.empty(),
        "done");
  CHECK(std::filesystem::is_regular_file(folder / "two.png") && s.file.ends_with("two.png"), "the file");
  CHECK(!std::filesystem::exists(folder / "two.png.part"), "no part file left");

  CHECK(pic::Save("two", &why) == 2, "the same name again");
  p.is_8bpc = true;
  waiting(p);
  s = WaitDone();
  CHECK(s.phase == pic::Phase::kDone && s.bits == 8, "replaced");

  CHECK(pic::Save("none", &why) == 3, "a request the driver can't answer");
  pic::Picture none;
  none.width = 5, none.height = 5, none.error = "no way";
  waiting(none);
  s = WaitDone();
  CHECK(s.phase == pic::Phase::kFailed && s.why == "no way" && s.file.empty() && !std::filesystem::exists(folder / "none.png"),
        "failed, with the reason");
  std::printf(g_fail ? "test_picture: %d FAILED\n" : "test_picture: ok\n", g_fail);
  return g_fail ? 1 : 0;
}
