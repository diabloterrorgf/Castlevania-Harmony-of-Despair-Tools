"""OpenHoD's Vulkan pipeline seed: merges recordings of one or more runs into the file the fork ships
(HarmonyRecomp/shader_seed/58410A7A.fbo.vk.xpso), next to the Direct3D 12 ones of shader_seed.py.

    py -3 -I shader_seed_vulkan.py build OUT_DIR RECORDING.fbo.vk.xpso ...
    py -3 -I shader_seed_vulkan.py check SEED [--shaders 58410A7A.shaders.txt]

.vk.xpso: 12-byte header {u32 'XEPS', u32 0 (host render targets, fbo) or 1 (fragment shader interlock, fsi), u32
big-endian version}, then 68-byte records {u64 XXH3 of the description, 60-byte description}. Version and record size
are kVulkanPipelineSeedVersion / kVulkanPipelineSeedRecordSize of the SDK's rex/gpu/shader_precompile.h; recordings of
another version are refused. The seed holds hashes and render state only, no game data. The vertex shaders it names have
to be in the shader list of shader_seed.py (check --shaders), else the game cannot make them at the first start.
"""
import argparse
import re
import struct
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
from shader_seed import xxh3_64  # noqa: E402  (the version for the SDK on ReXGlue 0.15: any length from 17 to 128)

VERSION = 0x20261223
RECORD = 68
APIS = {0: "fbo", 1: "fsi"}


class SeedError(ValueError):
    pass


def read(path):
    """(render path number, records) of a .vk.xpso; a cut or damaged tail ends it, as in the game."""
    data = Path(path).read_bytes()
    if len(data) < 12 or data[:4] != b"XEPS" or int.from_bytes(data[4:8], "little") not in APIS:
        raise SeedError("%s is not a Vulkan pipeline description file" % path)
    version = int.from_bytes(data[8:12], "big")
    if version != VERSION:
        raise SeedError("%s has version %08X, not %08X: record again" % (path, version, VERSION))
    records = []
    for at in range(12, len(data) - RECORD + 1, RECORD):
        rec = data[at:at + RECORD]
        if struct.unpack_from("<Q", rec)[0] != xxh3_64(rec[8:]):
            break
        records.append(rec)
    return int.from_bytes(data[4:8], "little"), records


def merge(paths):
    """(render path number, the different records in the order first met)."""
    api, merged = None, {}
    for path in paths:
        this_api, records = read(path)
        if api not in (None, this_api):
            raise SeedError("%s is of the other render path" % path)
        api = this_api
        for rec in records:
            merged.setdefault(rec, None)
    if not merged:
        raise SeedError("no pipelines in the recordings")
    return api, list(merged)


def build(out_dir, paths):
    api, records = merge(paths)
    out = Path(out_dir) / ("58410A7A.%s.vk.xpso" % APIS[api])
    out.parent.mkdir(parents=True, exist_ok=True)
    out.write_bytes(b"XEPS" + struct.pack("<I", api) + struct.pack(">I", VERSION) + b"".join(records))
    return out, records


def missing_shaders(records, shader_list):
    """The vertex shader hashes of the records that the shader list does not name."""
    text = Path(shader_list).read_text(encoding="utf-8").upper()
    listed = {int(h, 16) for h in re.findall(r"\b[0-9A-F]{16}\b", text)}
    return sorted({struct.unpack_from("<Q", rec, 8)[0] for rec in records} - listed)


def main(argv=None):
    ap = argparse.ArgumentParser(description=__doc__.split("\n\n")[0])
    sub = ap.add_subparsers(dest="cmd", required=True)
    p = sub.add_parser("build")
    p.add_argument("out_dir")
    p.add_argument("recordings", nargs="+")
    p = sub.add_parser("check")
    p.add_argument("seed")
    p.add_argument("--shaders")
    args = ap.parse_args(argv)
    try:
        if args.cmd == "build":
            out, records = build(args.out_dir, args.recordings)
            print("%s: %d pipelines" % (out, len(records)))
            return 0
        api, records = read(args.seed)
        size = Path(args.seed).stat().st_size
        if size != 12 + RECORD * len(records):
            raise SeedError("%s is damaged after %d records" % (args.seed, len(records)))
        print("%s: %s, %d pipelines" % (args.seed, APIS[api], len(records)))
        if args.shaders:
            missing = missing_shaders(records, args.shaders)
            if missing:
                raise SeedError("vertex shaders not in the list: " + ", ".join("%016X" % h for h in missing))
            print("every vertex shader is in the list")
        return 0
    except (SeedError, OSError) as e:
        print("error: %s" % e, file=sys.stderr)
        return 1


if __name__ == "__main__":
    sys.exit(main())
