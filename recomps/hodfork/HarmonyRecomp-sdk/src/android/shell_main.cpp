// openhod: starts the game library from a shell on Android, for tests without an app package (HoD Tools:
// tools/recompfork/android_game.py). It loads libharmonyrecomp.so the way Java does (RTLD_NOW, so local symbols) and calls
// SDL_main with its own arguments. The library, the SDK's libraries and the game's files lie in this program's folder.
#include <dlfcn.h>
#include <stdio.h>

#include <string>

int main(int argc, char** argv) {
  std::string path = argv[0];
  const size_t slash = path.rfind('/');
  path = (slash == std::string::npos ? std::string(".") : path.substr(0, slash)) + "/libharmonyrecomp.so";
  void* game = dlopen(path.c_str(), RTLD_NOW);
  if (!game) {
    fprintf(stderr, "shell: the game library does not load: %s\n", dlerror());
    return 101;
  }
  const auto entry = reinterpret_cast<int (*)(int, char**)>(dlsym(game, "SDL_main"));
  if (!entry) {
    fprintf(stderr, "shell: no SDL_main in the game library: %s\n", dlerror());
    return 102;
  }
  fprintf(stderr, "shell: game library loaded, SDL_main starts\n");
  const int code = entry(argc, argv);
  fprintf(stderr, "shell: SDL_main returned %d\n", code);
  return code;
}
