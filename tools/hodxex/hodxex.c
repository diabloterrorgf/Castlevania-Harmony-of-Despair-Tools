/* hodxex: unpack a retail XEX2 (a Harmony of Despair DLC enemy DLL) into its flat loaded image.

     hodxex <in.xex> <out.bin>

   Decrypts (AES-128-CBC with the retail key, the way XexModule::ReadImage does) and decompresses (none, basic or
   normal/LZX), then writes the image as the loader maps it: image_size bytes starting at the image base. The
   editor's clone pipeline (tools/hodlib/enemyclone.py) rebases that image and writes it back as a plain XEX2.
   Built by tools/hodxex/build.cmd (Linux: tools/build_linux_helpers.sh) from the rexglue SDK's libmspack and rijndael sources. */
#include <stdint.h>
#include <stdio.h>
#include <stdlib.h>
#include <string.h>
#ifdef _WIN32
#include <wchar.h>
typedef wchar_t argchar;   /* (wide arguments and _wfopen: DLC and temp paths may hold characters outside the code page) */
#define OPEN_FILE(path, mode) _wfopen(path, L##mode)
#define MAIN wmain
#else
typedef char argchar;
#define OPEN_FILE(path, mode) fopen(path, mode)
#define MAIN main
#endif

#include "system.h"   /* (first: it defines off_t for lzx.h) */
#include "lzx.h"
#include "rijndael-alg-fst.h"

static uint32_t be32(const uint8_t *p) { return (uint32_t)p[0] << 24 | p[1] << 16 | p[2] << 8 | p[3]; }
static const uint8_t retail_key[16] = {0x20, 0xB1, 0x85, 0xA5, 0x9D, 0x28, 0xFD, 0xC3,
                                       0x40, 0x58, 0x3F, 0xBB, 0x08, 0x96, 0xBF, 0x91};

static int fail(const char *msg) {
  fprintf(stderr, "hodxex: %s\n", msg);
  return 1;
}

/* in-memory mspack_system: lzxd reads the joined compressed blocks and writes the image */
struct memfile {
  uint8_t *buf;
  size_t len, pos;
};
static struct memfile g_in, g_out;
static struct mspack_file *m_open(struct mspack_system *s, const char *name, int mode) {
  (void)s;
  (void)mode;
  return (struct mspack_file *)(name[0] == 'i' ? &g_in : &g_out);
}
static void m_close(struct mspack_file *f) { (void)f; }
static int m_read(struct mspack_file *f, void *b, int n) {
  struct memfile *m = (struct memfile *)f;
  size_t left = m->len - m->pos;
  if ((size_t)n > left) n = (int)left;
  memcpy(b, m->buf + m->pos, n);
  m->pos += n;
  return n;
}
static int m_write(struct mspack_file *f, void *b, int n) {
  struct memfile *m = (struct memfile *)f;
  size_t left = m->len - m->pos;
  if ((size_t)n > left) n = (int)left;
  memcpy(m->buf + m->pos, b, n);
  m->pos += n;
  return n;
}
static int m_seek(struct mspack_file *f, off_t o, int mode) {
  struct memfile *m = (struct memfile *)f;
  size_t base = mode == MSPACK_SYS_SEEK_START ? 0 : mode == MSPACK_SYS_SEEK_CUR ? m->pos : m->len;
  m->pos = base + o;
  return m->pos > m->len;
}
static off_t m_tell(struct mspack_file *f) { return (off_t)((struct memfile *)f)->pos; }
static void m_msg(struct mspack_file *f, const char *fmt, ...) { (void)f; (void)fmt; }
static void *m_alloc(struct mspack_system *s, size_t n) { (void)s; return calloc(1, n); }
static void m_free(void *p) { free(p); }
static void m_copy(void *a, void *b, size_t n) { memmove(b, a, n); }
static struct mspack_system g_sys = {m_open, m_close, m_read, m_write, m_seek, m_tell, m_msg, m_alloc, m_free, m_copy, NULL};

int MAIN(int argc, argchar **argv) {
  if (argc != 3) return fail("usage: hodxex <in.xex> <out.bin>");
  FILE *f = OPEN_FILE(argv[1], "rb");
  if (!f) return fail("cannot open the input");
  fseek(f, 0, SEEK_END);
  long n = ftell(f);
  fseek(f, 0, SEEK_SET);
  if (n < 0x200) return fail("input too small");
  uint8_t *x = malloc(n);
  if (fread(x, 1, n, f) != (size_t)n) return fail("cannot read the input");
  fclose(f);
  if (memcmp(x, "XEX2", 4)) return fail("not an XEX2 file");
  uint32_t hdr_size = be32(x + 8), sec = be32(x + 0x10), cnt = be32(x + 0x14), ffi = 0;
  /* (64-bit sums: a crafted header must not wrap these checks) */
  if (hdr_size > (uint32_t)n || (uint64_t)sec + 0x184 > hdr_size || cnt > 0x10000 || 0x18 + 8ull * cnt > hdr_size)
    return fail("bad header");
  for (uint32_t i = 0; i < cnt; i++) {
    if (be32(x + 0x18 + 8 * i) == 0x3FF) ffi = be32(x + 0x1C + 8 * i);
  }
  if (!ffi || (uint64_t)ffi + 16 > hdr_size) return fail("no file format info");
  uint32_t image_size = be32(x + sec + 4);
  if (!image_size || image_size > 64u << 20) return fail("bad image size");
  uint32_t enc = (x[ffi + 4] << 8) | x[ffi + 5], comp = (x[ffi + 6] << 8) | x[ffi + 7];
  uint8_t *in = x + hdr_size;
  size_t len = n - hdr_size;
  uint8_t *dec = calloc(1, len + 16);
  if (!dec) return fail("out of memory");
  if (enc == 1) {
    uint32_t rk[4 * (MAXNR + 1)];
    uint8_t session[16], iv[16] = {0}, tmp[16];
    int nr = rijndaelKeySetupDec(rk, retail_key, 128);
    rijndaelDecrypt(rk, nr, x + sec + 0x150, session);
    nr = rijndaelKeySetupDec(rk, session, 128);
    for (size_t o = 0; o + 16 <= len; o += 16) {
      rijndaelDecrypt(rk, nr, in + o, tmp);
      for (int j = 0; j < 16; j++) dec[o + j] = tmp[j] ^ iv[j];
      memcpy(iv, in + o, 16);
    }
  } else if (enc == 0) {
    memcpy(dec, in, len);
  } else {
    return fail("unknown encryption");
  }
  uint8_t *img = calloc(1, image_size);
  if (!img) return fail("out of memory");
  if (comp == 0) {
    memcpy(img, dec, len < image_size ? len : image_size);
  } else if (comp == 1) { /* basic: (data size, zero size) pairs after the format info header */
    uint32_t info_size = be32(x + ffi), blocks = info_size >= 8 ? (info_size - 8) / 8 : 0;
    if ((uint64_t)ffi + 8 + 8ull * blocks > hdr_size) return fail("bad basic blocks");
    size_t s = 0, d = 0;
    for (uint32_t i = 0; i < blocks; i++) {
      uint32_t ds = be32(x + ffi + 8 + 8 * i), zs = be32(x + ffi + 12 + 8 * i);
      if (s + ds > len || d + ds + zs > image_size) return fail("bad basic block");
      memcpy(img + d, dec + s, ds);
      s += ds;
      d += ds + zs;
    }
  } else if (comp == 2) { /* normal: a chain of blocks holding LZX chunks */
    uint32_t window = be32(x + ffi + 8), bsize = be32(x + ffi + 12);
    if (window < 0x8000 || window > 0x200000) return fail("bad lzx window");
    uint8_t *cbuf = calloc(1, len + 1), *d = cbuf, *p = dec;
    if (!cbuf) return fail("out of memory");
    while (bsize) {
      if (bsize < 26 || bsize > (size_t)(dec + len - p)) return fail("bad compressed block");
      uint8_t *pnext = p + bsize;
      uint32_t nsize = be32(p);
      p += 24;
      for (;;) {
        if (p + 2 > pnext) return fail("bad compressed chunk");
        size_t cs = (p[0] << 8) | p[1];
        p += 2;
        if (!cs) break;
        if (cs > (size_t)(pnext - p)) return fail("bad compressed chunk");
        memcpy(d, p, cs);
        p += cs;
        d += cs;
      }
      p = pnext;
      bsize = nsize;
    }
    int wb = 0;
    while ((1u << wb) < window) wb++;
    g_in.buf = cbuf;
    g_in.len = d - cbuf;
    g_out.buf = img;
    g_out.len = image_size;
    struct mspack_file *fi = g_sys.open(&g_sys, "in", 0), *fo = g_sys.open(&g_sys, "out", 0);
    struct lzxd_stream *lz = lzxd_init(&g_sys, fi, fo, wb, 0, 0x8000, image_size, 0);
    if (!lz) return fail("lzx init failed");
    /* (the stream may end before image_size: the rest of the image stays zero, as pages the file does not hold) */
    lzxd_decompress(lz, image_size);
    lzxd_free(lz);
    if (g_out.pos < 0x1000) return fail("lzx decompression failed");
    memset(img + g_out.pos, 0, image_size - g_out.pos);
  } else {
    return fail("unknown compression");
  }
  if (img[0] != 'M' || img[1] != 'Z') return fail("the image has no PE header (wrong key?)");
  FILE *o = OPEN_FILE(argv[2], "wb");
  if (!o || fwrite(img, 1, image_size, o) != image_size) return fail("cannot write the output");
  fclose(o);
  printf("image %08X bytes, encryption %u, compression %u\n", image_size, enc, comp);
  return 0;
}
