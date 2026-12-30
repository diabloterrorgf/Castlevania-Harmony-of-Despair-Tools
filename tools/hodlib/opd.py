"""Changing a sprite definition (p_*.opd, read by hodlib/sprites.py): add frames and animations.

Used by game mods (.hodmod) whose recipe builds a changed copy of one of the player's own sprite files on their
machine: the mod carries only the recipe (which frames to copy, which hitboxes to add, which animation keys),
never the game's file. Layout notes are in sprites.py: sections 3 (frames) and 4 (animations) are records after a
16-byte head whose first two bytes are the count; a frame record is 45 bytes, then 8 per hitbox, then 22 per part;
an animation record is 39 bytes, then 21 per key.
"""
import struct


def sections(d):
    n = struct.unpack_from(">H", d, 0x18)[0]
    return [struct.unpack_from(">II", d, 0x24 + 8 * i) for i in range(n)]


def _keys(record, at=0):
    """How many steps an animation record has (a u16)."""
    return struct.unpack_from(">H", record, at + 33)[0]


def records(d, kind):
    """The frame ("frame") or animation ("anim") records, as bytes."""
    o, s = sections(d)[3 if kind == "frame" else 4]
    cnt = struct.unpack_from(">H", d, o)[0]
    p, out = o + 16, []
    for _ in range(cnt):
        start = p
        if kind == "frame":
            p += 45 + 8 * d[p + 40] + 22 * struct.unpack_from(">H", d, p + 41)[0]
        else:
            p += 39 + 21 * _keys(d, p)
        out.append(d[start:p])
    if p != o + s:
        raise ValueError("unexpected %s section layout" % kind)
    return out


def append(d, frames, anims):
    """The file with frame and animation records added at the ends of their sections (the frames section followed
    directly by the animations section, which ends the file; counts, section table and total size updated)."""
    secs = sections(d)
    if len(secs) != 5:
        raise ValueError("unexpected sprite file (%d sections)" % len(secs))
    (fo, fs), (ao, asz) = secs[3], secs[4]
    if fo + fs != ao or ao + asz != len(d) or struct.unpack_from(">I", d, 0x20)[0] != len(d):
        raise ValueError("unexpected sprite file layout")
    fb, ab = b"".join(frames), b"".join(anims)
    out = bytearray(d[:ao] + fb + d[ao:] + ab)
    struct.pack_into(">H", out, fo, struct.unpack_from(">H", d, fo)[0] + len(frames))
    nao = ao + len(fb)
    struct.pack_into(">H", out, nao, struct.unpack_from(">H", d, ao)[0] + len(anims))
    struct.pack_into(">II", out, 0x24 + 8 * 3, fo, fs + len(fb))
    struct.pack_into(">II", out, 0x24 + 8 * 4, nao, asz + len(ab))
    struct.pack_into(">I", out, 0x20, len(out))
    return bytes(out)


def with_boxes(d, boxes):
    """The file with other hit boxes in some frames: {frame number: [[x, y, w, h], ...]} from the sprite's origin. The other
    frames, the animations and everything else stay. ValueError for a frame it hasn't."""
    frames = records(d, "frame")
    late = [n for n in boxes if not 0 <= n < len(frames)]
    if late:
        raise ValueError("it has no frame %d (its %d frames are counted from 0)" % (min(late), len(frames)))
    secs = sections(d)
    (fo, fs), (ao, asz) = secs[3], secs[4]
    if len(secs) != 5 or fo + fs != ao or ao + asz != len(d) or struct.unpack_from(">I", d, 0x20)[0] != len(d):
        raise ValueError("unexpected sprite file layout")
    new = b"".join(frame_with_boxes(f, boxes[n]) if n in boxes else f for n, f in enumerate(frames))
    out = bytearray(d[:fo + 16] + new + d[ao:])
    struct.pack_into(">II", out, 0x24 + 8 * 3, fo, 16 + len(new))
    struct.pack_into(">II", out, 0x24 + 8 * 4, fo + 16 + len(new), asz)
    struct.pack_into(">I", out, 0x20, len(out))
    return bytes(out)


def frame_with_boxes(rec, boxes):
    """A copy of a frame record with these hitboxes ([x, y, w, h] relative to the pivot) instead of its own."""
    nh = rec[40]
    return rec[:40] + bytes([len(boxes)]) + rec[41:45] + b"".join(struct.pack(">hhhh", *b) for b in boxes) + rec[45 + 8 * nh:]


def anim_like(template, keys):
    """An animation record shaped like `template` (its head and key tails copied) with these (frame, ticks) keys."""
    tail = template[39 + 4:39 + 21]
    return template[:33] + struct.pack(">H", len(keys)) + template[35:39] + b"".join(struct.pack(">HH", f, t) + tail for f, t in keys)


def build(src, recipe, read_game_file):
    """Run an "opd-append" recipe on a sprite file: the game's own, or another mod's version of it (mods stack in
    the Mod Loader's order). -> (new file, {"frames": [new frame numbers], "anims": [new animation numbers]}).

    recipe: {"frames": [{"copy": n, "boxes": [[x, y, w, h], ...]}],
             "anims": [{"like": n, "keys": [[frame, ticks], ...]} |
                       {"like": n, "frames": [frame, ...], "timing_from": {"file": "data/...", "anim": n}}]}
    A frame in keys or frames is a frame of the file (a number) or one the recipe adds ("new:0" is its first), so the
    recipe works whatever number of frames the file has; the numbers the new records get are returned (memory writes
    of the same mod use them). A timing_from animation cycles its frames over the key durations of an animation in
    another of the game's sprite files. read_game_file(path) gives the bytes of a game file by its data/ path.
    Raises ValueError when the file does not have what the recipe copies; the result is read back and checked."""
    frames, anims = records(src, "frame"), records(src, "anim")
    nf, na, adds = len(frames), len(anims), len(recipe["frames"])

    def fref(v):
        if isinstance(v, str):
            k = int(v[4:])
            if k >= adds:
                raise ValueError("%s: the recipe adds %d frames" % (v, adds))
            return nf + k
        if not 0 <= v < nf:
            raise ValueError("frame %d: the file has %d" % (v, nf))
        return v
    new_frames = []
    for f in recipe["frames"]:
        if not 0 <= f["copy"] < nf:
            raise ValueError("frame %d to copy: the file has %d" % (f["copy"], nf))
        new_frames.append(frame_with_boxes(frames[f["copy"]], f["boxes"]))
    new_anims = []
    for a in recipe["anims"]:
        if not 0 <= a["like"] < na or _keys(anims[a["like"]]) < 1:
            raise ValueError("animation %d to copy: not in the file, or without keys" % a["like"])
        if "keys" in a:
            keys = [(fref(f), t) for f, t in a["keys"]]
        else:
            other = records(read_game_file(a["timing_from"]["file"]), "anim")
            k = a["timing_from"]["anim"]
            if not 0 <= k < len(other) or _keys(other[k]) < 1:
                raise ValueError("animation %d of %s: not there, or without keys" % (k, a["timing_from"]["file"]))
            durs = [struct.unpack_from(">H", other[k], 39 + 21 * j + 2)[0] for j in range(_keys(other[k]))]
            keys = [(fref(a["frames"][j % len(a["frames"])]), t) for j, t in enumerate(durs)]
        if not 1 <= len(keys) <= 255:
            raise ValueError("an animation has 1 to 255 keys")
        new_anims.append(anim_like(anims[a["like"]], keys))
    if nf + len(new_frames) > 0xFFFF or na + len(new_anims) > 0xFFFF:
        raise ValueError("too many frames or animations")
    out = append(src, new_frames, new_anims)
    if records(out, "frame") != frames + new_frames or records(out, "anim") != anims + new_anims:
        raise ValueError("the result does not read back as made")
    return out, {"frames": list(range(nf, nf + len(new_frames))), "anims": list(range(na, na + len(new_anims)))}
