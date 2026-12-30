// openhod: can a module library find a function of the game when the system loaded the game as a library with local
// symbols, as Java does on Android? (platform/programexport.h, chars/portexport.h.) Off Windows only, so not in
// run_tests.cmd: one source, three programs, built with the NDK and run from /data/local/tmp.
//   -DHOD_TEST_GAME   -shared -fPIC -> libgame.so     -DHOD_TEST_MODULE -shared -fPIC -> libmodule.so
//   -Wl,--gc-sections,--export-dynamic-symbol=openhod_* -ffunction-sections (the game program's own link flags)
//                                   -> test_programexport, run as: ./test_programexport <folder of both libraries>
#include <cstdio>
#include <string>

#define HOD_TEST_EXPORT extern "C" __attribute__((visibility("default")))

#if defined(HOD_TEST_GAME)
HOD_TEST_EXPORT int openhod_test_answer(int v) { return v + 1; }

#elif defined(HOD_TEST_MODULE)
static int g_missing;
#define HOD_PORT_EXPORT_MISSING(port, name) (++g_missing, std::printf("  log: %s: %s not found\n", port, name))
#include "../chars/portexport.h"
// the ports' own shape: looked up once, kept in a static
HOD_TEST_EXPORT int module_ask(int v) {
  static const auto fn = openhod::PortExport<int (*)(int)>("test", "openhod_test_answer");
  return fn ? fn(v) : -1;
}
HOD_TEST_EXPORT int module_ask_program(int v) {
  static const auto fn = openhod::PortExport<int (*)(int)>("test", "openhod_test_program_answer");
  return fn ? fn(v) : -1;
}
HOD_TEST_EXPORT int module_ask_missing() {
  static const auto fn = openhod::PortExport<int (*)(int)>("test", "openhod_test_no_such_function");
  return fn ? 1 : 0;
}
HOD_TEST_EXPORT int module_missing_lines() { return g_missing; }

#else
#include <dlfcn.h>
static int g_checks, g_failed;
// the other way round, as on Linux: the game is the program itself
extern "C" __attribute__((visibility("default"), used)) int openhod_test_program_answer(int v) { return v + 2; }
#define CHECK(x) \
  do { \
    ++g_checks; \
    if (!(x)) ++g_failed, std::printf("FAILED line %d: %s\n", __LINE__, #x); \
  } while (0)

int main(int argc, char** argv) {
  const std::string folder = argc > 1 ? argv[1] : ".";
  void* game = dlopen((folder + "/libgame.so").c_str(), RTLD_NOW);  // System.loadLibrary's way: no RTLD_GLOBAL
  if (!game) return std::printf("%s\n", dlerror()), 1;
  CHECK(!dlsym(RTLD_DEFAULT, "openhod_test_answer"));  // (else this test shows nothing)
  void* module = dlopen((folder + "/libmodule.so").c_str(), RTLD_NOW);
  if (!module) return std::printf("%s\n", dlerror()), 1;
  const auto ask = reinterpret_cast<int (*)(int)>(dlsym(module, "module_ask"));
  const auto ask_program = reinterpret_cast<int (*)(int)>(dlsym(module, "module_ask_program"));
  const auto missing = reinterpret_cast<int (*)()>(dlsym(module, "module_ask_missing"));
  const auto lines = reinterpret_cast<int (*)()>(dlsym(module, "module_missing_lines"));
  if (!ask || !ask_program || !missing || !lines) return std::printf("the module lacks its functions\n"), 1;
  CHECK(ask(41) == 42);
  CHECK(ask_program(40) == 42);
  CHECK(lines() == 0);
  CHECK(missing() == 0 && missing() == 0);
  CHECK(lines() == 1);  // said once, not on each call
  dlclose(game);        // the lookup gave its handle back: the game's library goes away with its last owner
  CHECK(!dlopen((folder + "/libgame.so").c_str(), RTLD_NOW | RTLD_NOLOAD));
  if (g_failed) return std::printf("test_programexport: %d of %d checks FAILED\n", g_failed, g_checks), 1;
  std::printf("test_programexport: %d checks\n", g_checks);
  return 0;
}
#endif
