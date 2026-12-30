// bh_bytes.h: binary data files (SHIELD_ROD_BEHAVIOUR_PLAN.md part B), included by bh_api.h inside namespace bh after
// bh_draw_api.h. A `bin <name>` manifest line (bh_loader.h) loads <name>.bin, read-only, kept outside the Lua heap and
// counted apart from the mod's 16 MB: 32 MB in all per mod (and at most 8 files in the older proxy). The bytes outlive the scripts (freed
// after the runtimes, like hod.data's files). Lua:
//   hod.bytes(name) -> view (a full userdata of the locked metatable "hod.bytes"; an unknown name raises)
//   v:len() / #v -> the file's size in bytes
//   v:unpack(fmt, off) -> values: little-endian from byte off (0-based integer); fmt codes b B h H i I f (i8 u8 i16
//     u16 i32 u32 f32) and x (skip a byte), each with an optional count 1-32 ("H6" = six u16); at most 32 values;
//     a read past the end, a bad code or a bad offset raises. Charged 8 + 2 per value.
//   v1 == v2: the same file.
// WASM: bytes_len(name ptr, n) -> i32 (the size; -1 no such file), bytes_read(name ptr, n, i32 off, dst, len) -> i32
//   (the bytes copied: min(len, size - off), 0 at or past the end; -1 no such file; a negative off or len traps).
#pragma once
// (included by bh_api.h inside namespace bh)

#ifdef HOD_FORK_HOST   // (OpenHoD: no count of its own)
static const int kMaxBinFiles = INT32_MAX;
#else
static const int kMaxBinFiles = 8;
#endif
static const size_t kBinMaxBytes = 32u << 20;   // per mod, all files
static const int kBinMaxValues = 32;

struct BinFile {
  char name[41];
  uint8_t* p;   // malloc'd (the loader's read_file buffer)
  size_t n;
};
struct BinSet {
  int nfiles;
  size_t total;
  Grow<BinFile, 8> files;   // (every file is read before a script runs: a view's BinFile stays where it is)
};

static BinSet* bins_new() { return (BinSet*)calloc(1, sizeof(BinSet)); }
static void bins_free(BinSet* bs) {
  if (!bs) return;
  for (int i = 0; i < bs->nfiles; i++) free(bs->files[i].p);
  bs->files.release();
  free(bs);
}
// Takes buf (malloc'd, n bytes) on success; false (buf not taken) when full or over 32 MB in all
static bool bins_add(BinSet* bs, const char* name, uint8_t* buf, size_t n) {
  if (!bs || bs->nfiles >= kMaxBinFiles || n > kBinMaxBytes - bs->total) return false;
  BinFile* e = bs->files.add();
  if (!e) return false;
  bs->nfiles++;
  BinFile& f = *e;
  strncpy(f.name, name, sizeof f.name - 1);
  f.name[sizeof f.name - 1] = 0;
  f.p = buf;
  f.n = n;
  bs->total += n;
  return true;
}
static const BinFile* bins_find(const BinSet* bs, const char* name, size_t n) {
  if (!bs || n > 40) return nullptr;
  for (int i = 0; i < bs->nfiles; i++)
    if (strlen(bs->files[i].name) == n && !memcmp(bs->files[i].name, name, n)) return &bs->files[i];
  return nullptr;
}

// One unpack format, parsed: codes[i] (b B h H i I f x), the values it makes and the bytes it reads
struct BinFmt {
  char codes[kBinMaxValues * 4];
  int ncodes, nvalues;
  size_t bytes;
};
static int bin_code_size(char c) {
  switch (c) {
    case 'b': case 'B': case 'x': return 1;
    case 'h': case 'H': return 2;
    case 'i': case 'I': case 'f': return 4;
    default: return 0;
  }
}
// false: a bad code or count, or over 32 values (why says which)
static bool bin_fmt_parse(const char* s, size_t n, BinFmt* f, const char** why) {
  f->ncodes = f->nvalues = 0;
  f->bytes = 0;
  for (size_t i = 0; i < n;) {
    char c = s[i++];
    if (c == ' ') continue;
    if (!bin_code_size(c)) return *why = "a format code is not one of b B h H i I f x", false;
    int cnt = 0;
    while (i < n && s[i] >= '0' && s[i] <= '9' && cnt <= kBinMaxValues) cnt = cnt * 10 + (s[i++] - '0');
    if (cnt == 0 && i > 0 && s[i - 1] == '0') return *why = "a count must be 1-32", false;
    if (!cnt) cnt = 1;
    if (cnt > kBinMaxValues) return *why = "a count must be 1-32", false;
    for (int k = 0; k < cnt; k++) {
      if (c != 'x' && ++f->nvalues > kBinMaxValues) return *why = "more than 32 values", false;
      if (f->ncodes >= (int)sizeof f->codes) return *why = "the format is too long", false;
      f->codes[f->ncodes++] = c;
      f->bytes += (size_t)bin_code_size(c);
    }
  }
  return true;
}
// The value of code c at p (little-endian, as the guest's x64 host reads it)
static double bin_value(char c, const uint8_t* p, bool* is_int, int64_t* iv) {
  *is_int = c != 'f';
  switch (c) {
    case 'b': return (double)(*iv = (int8_t)p[0]);
    case 'B': return (double)(*iv = p[0]);
    case 'h': { int16_t v; memcpy(&v, p, 2); return (double)(*iv = v); }
    case 'H': { uint16_t v; memcpy(&v, p, 2); return (double)(*iv = v); }
    case 'i': { int32_t v; memcpy(&v, p, 4); return (double)(*iv = v); }
    case 'I': { uint32_t v; memcpy(&v, p, 4); return (double)(*iv = v); }
    default: { float v; memcpy(&v, p, 4); *iv = 0; return (double)v; }
  }
}

// --- Lua ----------------------------------------------------------------------------------------------------------------
static const char* const kBytesMt = "hod.bytes";
struct BView {
  const BinFile* f;
};

static int bv_len(lua_State* L) {
  const BView* v = (const BView*)luaL_checkudata(L, 1, kBytesMt);
  lua_pushinteger(L, (lua_Integer)v->f->n);
  return 1;
}
static int bv_unpack(lua_State* L) {
  const BView* v = (const BView*)luaL_checkudata(L, 1, kBytesMt);   // phase 1: the arguments
  size_t fl = 0;
  const char* fs = luaL_checklstring(L, 2, &fl);
  int isint = 0;
  lua_Integer off = lua_tointegerx(L, 3, &isint);
  if (!isint || off < 0) return luaL_error(L, "hod.bytes unpack: the offset must be a whole number from 0");
  if (fl > 256) return luaL_error(L, "hod.bytes unpack: the format is over 256 characters");
  BinFmt f;
  const char* why = nullptr;
  if (!bin_fmt_parse(fs, fl, &f, &why)) return luaL_error(L, "hod.bytes unpack: %s", why);
  if ((uint64_t)off > v->f->n || f.bytes > v->f->n - (size_t)off) {
    char msg[128];   // (lua_pushfstring has no 64-bit integer format)
    snprintf(msg, sizeof msg, "hod.bytes unpack: %d bytes at %lld are past the end (%lld bytes)", (int)f.bytes,
             (long long)off, (long long)v->f->n);
    return luaL_error(L, "%s", msg);
  }
  lm_charge(L, 8 + 2 * (size_t)f.nvalues);
  luaL_checkstack(L, f.nvalues, "hod.bytes unpack");
  const uint8_t* p = v->f->p + off;
  for (int i = 0; i < f.ncodes; i++) {
    char c = f.codes[i];
    if (c != 'x') {
      bool is_int;
      int64_t iv;
      double d = bin_value(c, p, &is_int, &iv);
      if (is_int) lua_pushinteger(L, (lua_Integer)iv);
      else lua_pushnumber(L, d);
    }
    p += bin_code_size(c);
  }
  return f.nvalues;
}
static int bv_eq(lua_State* L) {
  const BView* a = (const BView*)luaL_testudata(L, 1, kBytesMt);
  const BView* b = (const BView*)luaL_testudata(L, 2, kBytesMt);
  lua_pushboolean(L, a && b && a->f == b->f);
  return 1;
}
static int bv_newindex(lua_State* L) { return luaL_error(L, "hod.bytes is read-only"); }

// hod.bytes(name): one of the mod's binary files (a `bin <name>` line in behaviour.txt)
static int api_bytes(lua_State* L) {
  size_t n = 0;
  const char* name = luaL_checklstring(L, 1, &n);
  const BinFile* f = bins_find(lm_of(L)->mod->bins, name, n);
  if (!f) {
    char msg[160];
    snprintf(msg, sizeof msg, "hod.bytes: this mod has no binary data '%.40s' (a \"bin %.40s\" line)", name, name);
    return luaL_error(L, "%s", msg);
  }
  lm_charge(L, 8);
  BView* v = (BView*)lua_newuserdatauv(L, sizeof(BView), 0);
  v->f = f;
  luaL_setmetatable(L, kBytesMt);
  return 1;
}

static void bv_open(lua_State* L) {
  static const luaL_Reg kMeta[] = {{"__len", bv_len}, {"__eq", bv_eq}, {"__newindex", bv_newindex}, {nullptr, nullptr}};
  static const luaL_Reg kMethods[] = {{"len", bv_len}, {"unpack", bv_unpack}, {nullptr, nullptr}};
  luaL_newmetatable(L, kBytesMt);
  luaL_setfuncs(L, kMeta, 0);
  luaL_newlib(L, kMethods);
  lua_setfield(L, -2, "__index");
  lua_pushliteral(L, "locked");
  lua_setfield(L, -2, "__metatable");
  lua_pop(L, 1);
}

// --- WebAssembly ----------------------------------------------------------------------------------------------------------
m3ApiRawFunction(wapi_bytes_len) {
  m3ApiReturnType(int32_t);
  m3ApiGetArgMem(const char*, name);
  m3ApiGetArg(int32_t, nl);
  if (nl < 0 || nl > 40) m3ApiTrap("hod.bytes_len: name over 40 bytes");
  m3ApiCheckMem(name, (size_t)nl);
  if (!wm_pay(runtime, 8)) m3ApiTrap(wm_pay_trap(runtime));
  const BinFile* f = bins_find(((WasmMod*)m3_GetUserData(runtime))->mod->bins, name, (size_t)nl);
  m3ApiReturn(f ? (int32_t)f->n : -1);
}
m3ApiRawFunction(wapi_bytes_read) {
  m3ApiReturnType(int32_t);
  m3ApiGetArgMem(const char*, name);
  m3ApiGetArg(int32_t, nl);
  m3ApiGetArg(int32_t, off);
  m3ApiGetArgMem(uint8_t*, dst);
  m3ApiGetArg(int32_t, len);
  if (nl < 0 || nl > 40) m3ApiTrap("hod.bytes_read: name over 40 bytes");
  if (off < 0 || len < 0) m3ApiTrap("hod.bytes_read: a negative offset or length");
  m3ApiCheckMem(name, (size_t)nl);
  m3ApiCheckMem(dst, (size_t)len);
  const BinFile* f = bins_find(((WasmMod*)m3_GetUserData(runtime))->mod->bins, name, (size_t)nl);
  if (!f) m3ApiReturn(-1);
  size_t k = (size_t)off >= f->n ? 0 : f->n - (size_t)off;
  if (k > (size_t)len) k = (size_t)len;
  if (!wm_pay(runtime, 8 + (uint64_t)k / 16)) m3ApiTrap(wm_pay_trap(runtime));
  if (k) memcpy(dst, f->p + off, k);
  m3ApiReturn((int32_t)k);
}
