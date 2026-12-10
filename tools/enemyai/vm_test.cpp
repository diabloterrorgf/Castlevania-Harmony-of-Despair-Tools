// Runs AI bytecode with a scripted test world and prints what the AI does each frame; tools/enemyai/vm_test.py runs
// the Python reference VM (hodlib/enemyai.Vm) with the same world and compares the two outputs line by line.
//   vm_test <bytecode file> <frames>
#include <cstdarg>
#include <cstdio>
#include <cstring>
#include <cstdlib>
#include <vector>

#include "hodai_vm.h"

struct TestHost : hodai::Host {
  int frame = 0;
  unsigned seed = 12345;
  double tis = 0;
  std::vector<char> line;
  void log(const char* fmt, ...) {
    char buf[256];
    va_list a;
    va_start(a, fmt);
    vsnprintf(buf, sizeof buf, fmt, a);
    va_end(a);
    line.insert(line.end(), buf, buf + strlen(buf));
  }
  // the scripted world: the player walks from 500 px away to 0 and back, HP drops by 1 each frame
  double sensor(int id) override {
    double d = double(frame % 400 < 200 ? 500 - 2.5 * (frame % 400) : 2.5 * (frame % 400 - 200));
    switch (id) {
      case 0: return d;                 // distance(player)
      case 1: return double(frame % 300);   // distance(home)
      case 2: return d;                 // dx(player)
      case 3: return 0;                 // dy(player)
      case 4: return -double(frame % 300);
      case 5: return 0;
      case 10: return double(100 - frame % 100);   // hp
      case 11: return double(100 - frame % 100);   // hp_percent
      case 12: return tis;
      default: return double(frame % 2);
    }
  }
  void move(int mode, double speed) override { log(" move %d %.3f", mode, speed); }
  void gravity(bool on) override { log(" gravity %d", on); }
  void walls(bool on) override { log(" walls %d", on); }
  void leash(double r) override { log(" leash %.3f", r); }
  void face(int to) override { log(" face %d", to); }
  void turn() override { log(" turn"); }
  void jump(double h) override { log(" jump %.3f", h); }
  void anim(int n) override { log(" anim %d", n); }
  void attack(int n) override { log(" attack %d", n); }
  void shoot(const char* name, double speed, double angle) override {
    log(" shoot %s %.3f %.3f", name, speed, angle);
    double ox = 0, oy = 0;   // (`from X, Y`, as the engines read it: vm_test.py checks it against enemyai.split_shot_key)
    if (hodai::shot_from(name, ox, oy)) log(" from %.3f %.3f", ox, oy);
    int t = 0, i = 0;   // (its +32, as the engines send it: vm_test.py checks it against enemyai.shot_arg; Ryukotsuki's
    if (sscanf(name, "%d:%d", &t, &i) == 2) {   // fan by its direction, facing right on even frames, left on odd ones)
      const double deg = hodai::shot_deg(frame % 2 ? -1 : 1, angle);
      const unsigned a = hodai::shot_arg(t, i, name, deg, false), h = hodai::shot_arg(t, i, name, deg, true);
      log(" arg %u", a);
      if (h != a) log(" hard %u", h);
    }
    if (hodai::shot_at_target(name)) log(" at");   // (`from` X measured from the player's x)
  }
  void spawn(const char* name, double dx, double dy) override { log(" spawn %s %.3f %.3f", name, dx, dy); }
  void say(const char* t) override { log(" say %s", t); }
  void attack_own(int n) override { log(" attack_own %d", n); }
  double ext(int id, const double* a, int n) override {   // (as vm_test.py: values from the frame, actions logged)
    double sum = 0;
    for (int i = 0; i < n; i++) sum += a[i];
    if (id < 32) return double((frame * (id + 3) + int(sum)) % 7);
    log(" ext %d", id);
    for (int i = 0; i < n; i++) log(" %.3f", a[i]);
    return 0.0;
  }
  double random01() override {
    seed = (seed * 1103515245u + 12345u) & 0x7FFFFFFFu;
    return seed / 2147483648.0;
  }
  void time_in_state(double t) override { tis = t; }
};

int main(int argc, char** argv) {
  if (argc != 3) return 2;
  FILE* f = fopen(argv[1], "rb");
  if (!f) return 2;
  std::vector<uint8_t> blob(1 << 16);
  blob.resize(fread(blob.data(), 1, blob.size(), f));
  fclose(f);
  hodai::Program prg;
  if (!prg.load(blob.data(), uint32_t(blob.size()))) { printf("bad program\n"); return 1; }
  hodai::State s;
  hodai::start(prg, s);
  TestHost h;
  int frames = atoi(argv[2]);
  for (h.frame = 0; h.frame < frames; h.frame++) {
    h.line.clear();
    hodai::step(prg, s, h);
    printf("%d %d%s", h.frame, s.state, s.dead ? " DEAD" : "");
    fwrite(h.line.data(), 1, h.line.size(), stdout);
    for (int i = 0; i < prg.nvars; i++) printf(" v%d=%.3f", i, s.vars[i]);
    printf("\n");
  }
  return 0;
}
