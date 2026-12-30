// Snort (enemy/snort.lua) as a WebAssembly enemy: test_bh_enemyscript.cpp runs it beside the Lua and the old one.
#define IMP(n) __attribute__((import_module("hod"), import_name("me_" n)))
#define EXP(n) __attribute__((export_name(n)))
#define W(s) s, sizeof(s) - 1
IMP("play") void play(const char* s, int n);
IMP("attack") void attack(const char* s, int n);
IMP("say") void say(const char* s, int n);
IMP("face") void face(const char* s, int n);
IMP("stop") void stop(void);
IMP("patrol") void patrol(double v);
IMP("go_home") void go_home(double v);
IMP("walk_toward") void walk_toward(const char* s, int n, double v);
IMP("distance") double distance(const char* s, int n);
IMP("dx") double dx(const char* s, int n);
IMP("dy") double dy(const char* s, int n);
IMP("wall_ahead") int wall_ahead(void);
IMP("ledge_ahead") int ledge_ahead(void);
IMP("state") int state(void);
IMP("set_state") void set_state(int n);

enum { PATROL, PACE, NOTICE, CHASE, RUN, BITE, REST, DECIDE, HOME, TROT };
#define MOST 64
static struct { double now, until; int waits; } me_[MOST];
static int starts, gones;

static double abs_(double v) { return v < 0 ? -v : v; }
static int intruder(double near) { return distance(W("player")) < near && abs_(dy(W("player"))) < 48; }
static void go(int me, int n) { me_[me].waits = 0; set_state(n); }
// 1 when the wait begun at the first call is over
static int waited(int me, double s) {
  if (!me_[me].waits) { me_[me].waits = 1; me_[me].until = me_[me].now + s; return 0; }
  return me_[me].now >= me_[me].until;
}

EXP("start") void start(int me) {
  starts++;
  me_[me].now = 0;
  me_[me].waits = 0;
}
EXP("gone") void gone(int me) { (void)me; gones++; }
EXP("counts") int counts(void) { return starts * 1000 + gones; }
EXP("think") void think(int me, double dt) {
  me_[me].now += dt;
  switch (state()) {
    case PATROL: play(W("walk")); go(me, PACE); break;
    case PACE:
      patrol(36);
      if (dx(W("home")) > 96) face(W("right"));
      if (dx(W("home")) < -96) face(W("left"));
      if (intruder(160)) go(me, NOTICE);
      break;
    case NOTICE:
      if (!me_[me].waits) { stop(); face(W("player")); play(W("alert")); say(W("!")); }
      if (waited(me, 0.5)) go(me, CHASE);
      break;
    case CHASE: play(W("run")); go(me, RUN); break;
    case RUN:
      walk_toward(W("player"), 96);
      if (distance(W("player")) < 30) go(me, BITE);
      else if (distance(W("player")) > 260 || abs_(dx(W("home"))) > 320 || abs_(dy(W("player"))) > 64 || wall_ahead() || ledge_ahead()) go(me, REST);
      break;
    case BITE:
      if (!me_[me].waits) { stop(); face(W("player")); attack(W("bite")); }
      if (waited(me, 0.6f)) go(me, REST);
      break;
    case REST:
      if (!me_[me].waits) { stop(); play(W("stand")); }
      if (waited(me, 1)) go(me, DECIDE);
      break;
    case DECIDE:
      if (me_[me].waits) { if (waited(me, 0.5)) go(me, DECIDE); break; }
      if (!intruder(160)) go(me, HOME);
      else if (!wall_ahead() && !ledge_ahead()) go(me, CHASE);
      else { face(W("player")); waited(me, 0.5); }
      break;
    case HOME: play(W("walk")); go(me, TROT); break;
    case TROT:
      go_home(48);
      if (intruder(120)) go(me, NOTICE);
      else if (abs_(dx(W("home"))) < 4) go(me, PATROL);
      break;
  }
}
