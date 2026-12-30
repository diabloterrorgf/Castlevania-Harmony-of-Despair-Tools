// The window's title, the log's first line and a crash report's version line, from this checkout's version.txt and the SDK it is built with.
//   test_title VERSION_TXT
#include <cstdio>
#include <fstream>
#include <string>

#include "../../names.h"
#include "../../version_text.h"

int main(int argc, char** argv) {
  std::ifstream in(argc > 1 ? argv[1] : "");
  std::string version;
  if (!std::getline(in, version) || version.empty()) return std::printf("no version.txt\n"), 1;
  while (!version.empty() && (version.back() == '\r' || version.back() == ' ')) version.pop_back();
  // the SDK's number is its own constants', short: no build number, no commit
  const std::string sdk = std::to_string(REXGLUE_VERSION_MAJOR) + "." + std::to_string(REXGLUE_VERSION_MINOR) + "." + std::to_string(REXGLUE_VERSION_PATCH);
  const bool test = version.find("-test.") != std::string::npos;
  const std::string want = "OpenHoD " + version + (test ? " (test build)" : "") + " [ReXGlue " + sdk + "]";
  const std::string title = harmony::names::Title(version, OPENHOD_SDK_VERSION);
  std::printf("%s\n%s\n", title.c_str(), OPENHOD_VERSION_TEXT);
  if (title != want) return std::printf("FAIL: wanted %s\n", want.c_str()), 1;
  if (std::string(OPENHOD_VERSION_TEXT) != "OpenHoD " OPENHOD_VERSION " [ReXGlue " + sdk + "]") return std::printf("FAIL: the log's line\n"), 1;
  std::printf("test_title: OK\n");
  return 0;
}
