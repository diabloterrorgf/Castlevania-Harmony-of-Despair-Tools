"""A DLC enemy's clone at 120 FPS: the steps its own code takes once a call, scaled by the frame time.

OpenHoD has ports of these functions in the game's own DLLs (fork src/hod/ports/fs_f_dll*, fs_g_dll*: gen_fs_f_dlls.py
PORTS, the same addresses and lines). A clone's DLL is built by these tools from its own generated code, so the ports are
not in it, and a copy of one would hold the original's addresses, where a clone runs at any slot (relocmodule.py). So the
same line is added to the clone's own generated function before the instruction that takes the step. With the frame rate
setting 60 the lines change nothing (tools/enemyai/hodai_steps.h).

Only the clone's own moves need it: an AI made in the Enemy Maker moves by dt.

And the walkers' drop to their first floor (FALLS), 8 px a call: OpenHoD has it as fs_dllfall.h and fs_fall_*.cpp. A clone gets
the same as a source of its own (FALL), whose function stands over the generated weak one, as the AI engine's think does."""
import glob
import os
import re

HEADER, SOURCE = "hodai_steps.h", "hodai_steps.cpp"   # (in tools/enemyai)
_NS = "::hodai_steps::"

# base -> (its function, [(address, the instruction there, the added line, what it is)]), at the DLL's own addresses.
# Each function has dt in f1. An added line changes only a register which that instruction reads and which is dead, or
# loaded again, after it (fork gen_fs_f_dlls.py says which).
STEPS = {
    "DLL_PSgaibon": (0x88D91BF8, [
        (0x88D91DF0, "fcmpu cr6,f10,f11", "StepF(ctx.f11, hodai_frames);", "his flight's heading turns by 0.05"),
        (0x88D91E34, "fcmpu cr6,f10,f11", "StepF(ctx.f11, hodai_frames);", "... the other way round")]),
    "DLL_PSukobach": (0x88791F60, [
        (0x88792024, "fmuls f13,f13,f0", "FactorF(ctx.f0, hodai_frames);", "his end's slide: speed x0.9")]),
    "DLL_FcDracula": (0x8BF12380, [
        (0x8BF123E8, "fsubs f13,f13,f0", "StepF(ctx.f0, hodai_frames);", "a thrown part falls: vy += 9.81")]),
    "DLL_PSberrigan": (0x88D12B30, [
        (0x88D12B98, "subf. r11,r10,r11", "EveryBefore(ctx.r10, ctx.r11, 20, ctx.f13, ctx.f31, hodai_frames);",
         "an effect at every 20th frame")]),
}

# base -> (its module object's method +20, the byte that says he has stood on a floor, where the method keeps his y as well (0: nowhere)):
# the numbers of the fork's fs_fall_*.cpp
FALLS = {
    "DLL_FCaxe": (0x880919C0, 17622, 0), "DLL_FCbonep": (0x88111970, 17622, 0), "DLL_FCfranc": (0x88A11AC8, 17622, 0),
    "DLL_FClance": (0x882118E0, 17614, 0), "DLL_FCmummy": (0x88B91B50, 17618, 0), "DLL_FCnomi": (0x88891C88, 17618, 0),
    "DLL_FCpanther": (0x88291910, 17618, 0), "DLL_FCredskl": (0x88591760, 17622, 0), "DLL_FCskl": (0x88511A20, 17626, 0),
    "DLL_FCzombi": (0x884119B0, 17614, 0), "DLL_FuFugubara": (0x88E91830, 17614, 0), "DLL_FuHbsr": (0x89311838, 17608, 0),
    "DLL_FuHiguruma": (0x89111860, 17618, 0), "DLL_FuHisyouka": (0x88F918C8, 17618, 0), "DLL_FuKyokotsu": (0x89211D68, 17618, 17716),
}
FALL = "hodai_fall.cpp"   # (written into the clone's generated folder)
# As fs_dllfall.h's Run: below 60 FPS, and in the call in which he lands, the drop is the game's own. A clone is in custom levels only.
FALL_CODE = """// The walker's drop to his first floor by the frame time (hodlib/framesteps.py FALLS).
#include "%(header)s"

extern "C" float hodai_fs_frames(float dt);
extern "C" REX_FUNC(__imp__sub_%(fn)08X);
extern "C" REX_FUNC(sub_%(fn)08X) {
  const uint32_t obj = ctx.r3.u32;
  if (REX_LOAD_U8(obj + %(landed)d)) return __imp__sub_%(fn)08X(ctx, base);
  const float dt = static_cast<float>(ctx.f1.f64);
  PPCRegister before{}, now{};
  before.u32 = REX_LOAD_U32(obj + 168);
  __imp__sub_%(fn)08X(ctx, base);
  if (REX_LOAD_U8(obj + %(landed)d)) return;
  const float frames = hodai_fs_frames(dt);
  if (!(frames < 1.0f)) return;
  now.u32 = REX_LOAD_U32(obj + 168);
  now.f32 = before.f32 + (now.f32 - before.f32) * frames;
  REX_STORE_U32(obj + 168, now.u32);
  if constexpr (%(copy)d != 0) REX_STORE_U32(obj + %(copy)d, now.u32);
}
"""


class StepError(ValueError):
    pass


def patch(text, fn, sites):
    """The generated source `text` with the lines of `sites` [(address, instruction, line, what)] in its function at
    `fn` (addresses of this module's own image), or None when the function isn't in it. StepError when the code there is
    not the one the line is made for."""
    m = re.search(r"^DEFINE_REX_FUNC\(sub_%08X\)\s*\{[ \t]*\n(?:[ \t]*REX_FUNC_PROLOGUE\(\);[ \t]*\n)?" % fn, text, re.M)
    if not m:
        return None
    end = text.find("\n}", m.end())
    if end < 0:
        raise StepError("sub_%08X has no end" % fn)
    want, out, pc = {s[0]: s for s in sites}, [], fn
    for line in text[m.end():end].split("\n"):
        label = re.match(r"\s*loc_([0-9A-Fa-f]{8}):", line)
        if label:
            pc = int(label.group(1), 16)
        asm = re.match(r"\s*// (.*)", line)   # (the instruction's text stands above its statements)
        if asm:
            site = want.pop(pc, None)
            if site and asm.group(1).strip() != site[1]:
                raise StepError("%08X is %r, not %r" % (pc, asm.group(1).strip(), site[1]))
            out.append(line)
            if site:
                out.append("\t%s%s  // frame step: %s" % (_NS, site[2], site[3]))
            pc += 4
            continue
        out.append(line)
    if want:
        raise StepError("no code at %s" % ", ".join("%08X" % a for a in sorted(want)))
    body = "\tconst float hodai_frames = hodai_fs_frames(static_cast<float>(ctx.f1.f64));\n" + "\n".join(out)
    # The header goes after the source's own ones (the last of them stands before its first function).
    first = text.find("DEFINE_REX_FUNC(")
    at = max((i.end() for i in re.finditer(r"^#include .*\n", text[:first], re.M)), default=0)
    return text[:at] + '#include "%s"\n' % HEADER + text[at:m.end()] + body + text[end:]


def moved(base, base_image, image_base):
    """The base's (function, sites) at the clone's addresses, None when it has no such step."""
    if base not in STEPS:
        return None
    fn, sites = STEPS[base]
    by = image_base - base_image
    return fn + by, [(s[0] + by,) + s[1:] for s in sites]


def apply(gen, sources, base, base_image, image_base, engine_dir):
    """Adds the base's lines to the generated sources in the folder `gen`. Returns the sources the module needs besides
    (absolute paths): [] for a base without such a step."""
    if base in FALLS:
        return _fall(gen, sources, base, image_base - base_image, engine_dir)
    at = moved(base, base_image, image_base)
    if not at:
        return []
    for s in sources:
        path = os.path.join(gen, s)
        with open(path, encoding="utf-8", newline="") as f:
            text = f.read().replace("\r\n", "\n")
        new = patch(text, *at)
        if new is None:
            continue
        with open(path, "w", encoding="utf-8", newline="\n") as f:
            f.write(new)
        with open(os.path.join(engine_dir, HEADER), encoding="utf-8") as f, \
                open(os.path.join(gen, HEADER), "w", encoding="utf-8", newline="\n") as g:
            g.write(f.read())
        return [os.path.join(engine_dir, SOURCE)]
    raise StepError("sub_%08X is not in the generated code" % at[0])


def _fall(gen, sources, base, by, engine_dir):
    """The clone's own FALL in the folder `gen`: the sources the module needs besides."""
    fn, landed, copy = FALLS[base]
    fn += by
    define = "DEFINE_REX_FUNC(sub_%08X)" % fn
    for s in sources:
        with open(os.path.join(gen, s), encoding="utf-8") as f:
            if define in f.read():
                break
    else:
        raise StepError("sub_%08X is not in the generated code" % fn)
    header = os.path.basename(glob.glob(os.path.join(glob.escape(gen), "*_init.h"))[0])
    path = os.path.join(gen, FALL)
    with open(path, "w", encoding="utf-8", newline="\n") as f:
        f.write(FALL_CODE % {"header": header, "fn": fn, "landed": landed, "copy": copy})
    return [path, os.path.join(engine_dir, SOURCE)]
