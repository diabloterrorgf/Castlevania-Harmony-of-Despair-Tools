// test_dlcspr.cpp: dlcspr.h (recoloured DLC variants' own sprite names, B-em-dlc-variant-colours): the dlcopd line,
// the path match and the in-place rewrite; and hodproxy.cpp's hooks checked by source (both dispatcher hooks pass
// through, the rewrite only while a listed stand-in's first update runs on this thread).
// Build: build_dlcspr.cmd; run from tools\hodproxy\tests\harness (it reads ..\..\hodproxy.cpp).
#include "../../dlcspr.h"

#include <cstdio>
#include <fstream>
#include <sstream>
#include <string>

static int g_fail, g_n;
static void check(const char* what, bool ok) {
  g_n++;
  if (!ok) g_fail++;
  printf("%s %s\n", ok ? "ok  " : "FAIL", what);
}

int main() {
  dlcspr::Entry e;
  check("a line the tools write is kept",
        !dlcspr::parse("dlcopd DLL_fCskl DLL_FCskl p_FCskl.opd 1afcskl.opd", e) && !strcmp(e.name, "DLL_fCskl") &&
            !strcmp(e.folder, "DLL_FCskl") && !strcmp(e.stock, "p_FCskl.opd") && !strcmp(e.own, "1afcskl.opd"));
  const char* bad[] = {
      "dlcopd DLL_fCskl DLL_FCskl p_FCskl.opd",                     // (a field short)
      "dlcopd DLL_fCskl DLL_FCskl p_FCskl.opd 1afcskl.opd x",       // (one too many)
      "dlcopd DLL_fCskl DLL_FCskl p_FCskl.opd  1afcskl.opd",        // (two spaces)
      "dlcopd fCskl DLL_FCskl p_FCskl.opd 1afcskl.opd",             // (not DLL_)
      "dlcopd DLL_fCskl FCskl p_FCskl.opd 1afcskl.opd",             // (a folder without DLL_)
      "dlcopd DLL_fCskl DLL_FCskl p_FCskl.opd 1afcskll.opd",        // (another length)
      "dlcopd DLL_fCskl DLL_FCskl p_FCskl.opd P_fcskl.opd",         // (the stock name again, other case)
      "dlcopd DLL_fCskl DLL_FCskl p_FCskl.opd 1AFCSKL.opd",         // (not lower-case)
      "dlcopd DLL_fCskl DLL_FCskl p_FCskl.opd 1af_arc.opd",         // (_arc)
      "dlcopd DLL_fCskl DLL_FCskl p_FCskl.dds 1afcskl.dds",         // (not an .opd)
      "dlcopd DLL_fCskl DLL_FC/kl p_FCskl.opd 1afcskl.opd",         // (a separator in the folder)
      "dlcopd DLL_fCskl DLL_FCskl ../FCskl.opd 1afcskl.opd",        // (a path, not a file name)
      "dlcopd DLL_fCsklAAAAAAAAAAAAA DLL_FCskl p_FCskl.opd 1afcskl.opd",   // (a name past 16)
      "opd DLL_fCskl p_FCskl.opd",
  };
  for (const char* b : bad) {
    char what[160];
    snprintf(what, sizeof what, "refused: %s", b);
    dlcspr::Entry x;
    check(what, dlcspr::parse(b, x) != nullptr);
  }

  auto rw = [&](const char* in, const char* want) {
    std::string s = in;
    bool r = dlcspr::rewrite(&s[0], s.size(), e);
    char what[200];
    snprintf(what, sizeof what, "%s -> %s", in, want ? want : "(unchanged)");
    check(what, want ? r && s == want : !r && s == in);
  };
  rw("DLC15:data/enemy/DLL_FCskl/p_FCskl.opd", "DLC15:data/enemy/DLL_FCskl/1afcskl.opd");   // (the stand-in's form)
  rw("DLC15:\\data\\enemy\\DLL_FCskl\\p_FCskl.opd", "DLC15:\\data\\enemy\\DLL_FCskl\\1afcskl.opd");
  rw("DLC15:/data/enemy/dll_fcskl/P_FCSKL.OPD", "DLC15:/data/enemy/dll_fcskl/1afcskl.opd");
  rw("data/enemy/DLL_FCskl/p_FCskl.opd", nullptr);   // (a part with no drive: the own files are only in the package)
  rw(":data/enemy/DLL_FCskl/p_FCskl.opd", nullptr);   // (an empty drive)
  rw("X:data/enemy/DLL_FCskl/p_FCskl.opd", "X:data/enemy/DLL_FCskl/1afcskl.opd");
  rw("DLC15:data/enemy/DLL_FCcommon/p_FCcommon.opd", nullptr);   // (the shared effects: theirs)
  rw("DLC15:data/enemy/DLL_FCskl/p_FCskl2.opd", nullptr);
  rw("DLC15:data/enemy/DLL_FCskl/x/p_FCskl.opd", nullptr);
  rw("DLC15:data/opd/enemy/DLL_FCskl/p_FCskl.opd", nullptr);
  rw("DLC15:data/enemy/DLL_FCskl/", nullptr);
  rw("", nullptr);
  rw("a/b:data/enemy/DLL_FCskl/p_FCskl.opd", nullptr);   // (a ':' after a separator is no drive)

  // hodproxy.cpp: the hooks as the header's comment says
  std::ifstream f("..\\..\\hodproxy.cpp");
  std::stringstream ss;
  ss << f.rdbuf();
  const std::string src = ss.str();
  auto body = [&](const char* head) {
    size_t a = src.find(head);
    if (a == std::string::npos) return std::string();
    size_t b = src.find("\n}\n", a);
    return src.substr(a, b == std::string::npos ? std::string::npos : b - a);
  };
  check("hodproxy.cpp includes dlcspr.h", src.find("#include \"dlcspr.h\"") != std::string::npos);
  std::string first = body("static void h_ds_first(");
  check("the first-update hook runs the stand-in's own first update", first.find("o_ds_first(ctx, base)") != std::string::npos);
  check("the first-update hook puts the thread's earlier state back", first.find("g_ds_cur = prev") != std::string::npos &&
                                                                          first.find("g_ds_thread = prev_thread") != std::string::npos);
  std::string load = body("static void h_ds_load(");
  check("the sprite-load hook always runs the load", load.find("o_ds_load(ctx, base)") != std::string::npos);
  check("the sprite-load hook rewrites only on the first update's thread",
        load.find("g_ds_thread == GetCurrentThreadId()") != std::string::npos);
  check("the sprite-load hook rewrites through dlcspr::rewrite", load.find("dlcspr::rewrite(") != std::string::npos);
  std::string boot = body("static void ds_boot(");
  check("the hooks go in only with dlcopd lines at start", boot.find("ds_read(") != std::string::npos &&
                                                               boot.find("g_ds.empty()") != std::string::npos);
  check("dlcopd lines need the engine line first", body("static void ds_read(").find("engine_ok") != std::string::npos);
  check("bcx reads a dlcopd line as its own (not 'unknown')", src.find("\"dlcopd \"") != std::string::npos);

  printf("%d of %d passed\n", g_n - g_fail, g_n);
  return g_fail ? 1 : 0;
}
