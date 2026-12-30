"""Shield spell traces: SotN's own shield spell code, run tick by tick on hodlib/r3000.py, recording what it draws.

This is the "ps1-mips-trace" step of docs/research/SHIELD_ROD_PORT.md: a clean port of DanaCrysalis's Unicorn scripts
mods/shield-rod/tools/trace_sotn_shields.py (the spell itself, per slot and facing) and trace_sotn_children.py (the
child routines it spawns), read from their source and never run. The output has the same shape as their JSON files
(sotn_spell_traces/<slot>_<facing>.json, sotn_child_traces/<stem>.json), so hodlib/sotn_sprites.Traces.from_dicts()
takes it, and the spell art comes out as Dana's (checked against their installer's sha256s).

Set-up, as Dana's (Unicorn emulates a MIPS32 core: R3000(compat="unicorn")): 2 MB RAM with SLUS_000.67, DRA.BIN at
0x800A0000 and the slot's overlay code at 0x8017A000; a spell entity at 0x801E0000 and the player at 0x800733D8, both at
(160, 160); every call that leaves the overlay is stubbed: the primitive allocator 0x801D07B8 (52-byte primitives from
0x80086FEC, zeroed, linked, the type byte set), the entity factory 0x801D07F4 (recorded; returns 0x801E1000), sound
0x801D07DC (recorded), shake 0x801D07C0, rand 0x800160E4 (an LCG, seed 1), and the other API entries 0x801D07B0-
0x801D089F (recorded). SotN's fixed-point sine table code (0x80016C9C-0x80016FFF) runs as is. Children add GTE helper
stubs (rotation matrix, translation, focal length, screen centre, RotTrans / RotTransPers), integer square root and the
homing helpers, and run three SDK ranges natively. The animation step (Dana's animate()) runs after each tick.

Standard library only. A full run (26 spell traces + 158 children) takes about 5 s in pure Python.
"""
import hashlib
import json
import math
import struct

from .r3000 import Memory, R3000, StepLimit, load_psx_exe

__all__ = ["TraceError", "SPELL_SLOTS", "child_jobs", "Machine", "spell_trace", "child_trace", "all_traces",
           "trace_set_sha256", "TRACE_SET_SHA256"]

V = 0x8017A000                     # weapon overlay load address
SLOT_SIZE, GFX_SIZE = 0x7000, 0x4000
ENTITY, PLAYER, TRAP = 0x801E0000, 0x800733D8, 0x801F0000
PRIMS = 0x80086FEC
SPELL_SLOTS = (8, 9, 10, 11, 23, 24, 25, 26, 27, 28, 29, 52, 58)
SINE = (0x80016C9C, 0x80017000)
CHILD_NATIVE = ((0x800186AC, 0x80019000), (0x800190AC, 0x80019400), (0x80017CDC, 0x80017D0C))


class TraceError(RuntimeError):
    pass


def child_jobs(slot):
    """[(file stem, facing, variant, function, factory event index, homing)] of the child routines Dana traced for a
    shield slot (their sotn_child_traces set: main child entry 9, plus the Herald Shield's 23 feather routines at
    entry 10)."""
    out = []
    for facing in (0, 1):
        if slot == 23:
            out.append(("23_%d_0" % facing, facing, 0, 9, 1, False))
            out += [("23_%d_%d_10" % (facing, v), facing, v, 10, 0, False) for v in range(1, 24)]
            continue
        variants = {10: 2, 24: 32, 25: 7, 26: 8, 27: 2, 28: 1, 29: 3}.get(slot, 0)
        for v in range(variants):
            out.append(("%02d_%d_%d" % (slot, facing, v), facing, v, 9, v if slot == 25 else 0, slot == 27))
    return out


class Machine:
    """One fresh PS1 scene for a slot (Dana's Trace / ChildTrace)."""

    def __init__(self, exe, dra, code, child=False):
        self.mem = mem = Memory()
        load_psx_exe(mem, exe)
        mem.load(0x800A0000, dra)
        mem.load(V, code)
        self.code = code
        self.child = child
        self.events = []
        self.frame = 0
        self.prim_count = self.prim_used = 0
        self.rand = 1
        self.trace_target = None
        self.matrix = self.translation = self.focal = self.center = None
        mem.w32(ENTITY, 160 << 16)
        mem.w32(ENTITY + 4, 160 << 16)
        mem.w32(PLAYER, 160 << 16)
        mem.w32(PLAYER + 4, 160 << 16)
        mem.w16(PLAYER + 0x24, 0x100)
        mem.w16(ENTITY + 0x26, 1)
        mem.w32(0x8006C3B8, ENTITY)
        mem.w32(0x8003C788, 0x801D1000)
        for a in range(0x8003C7B0, 0x8003C8A0, 4):
            mem.w32(a, 0x801D0000 + (a & 0xFFF))
        self.cpu = cpu = R3000(mem, compat="unicorn")
        ranges = [(V, V + len(code)), SINE] + (list(CHILD_NATIVE) if child else [])
        cpu.set_code_ranges(ranges, self._external)
        if child:                  # (inside the sine range, so a PC hook: Dana's child hook takes it first)
            cpu.add_pc_hook(0x80016EEC, lambda c: c.return_from_call(math.isqrt(c.regs[4])))

    # -------------------------------------------------------------- stubs
    def _external(self, c):
        pc = c.pc
        a = c.regs[4:8]
        mem = self.mem
        if self.child:
            v = self._child_stub(c, pc, a)
            if v is not None:
                c.return_from_call(v)
                return
        value = 0
        if pc == 0x801D07B8:                               # primitive allocator
            self.prim_count = n = a[1]
            if n == 0:
                raise TraceError("primitive allocator asked for 0 primitives")
            value = self.prim_used
            self.prim_used += n
            for i in range(n):
                at = PRIMS + (value + i) * 52
                mem.load(at, bytes(52))
                mem.w32(at, at + 52 if i + 1 < n else 0)
                mem.w8(at + 7, a[0] & 0xFF)
            mem.w8(at + 7, a[0] & 0xEF)
        elif pc == 0x801D07B4:
            pass
        elif pc == 0x801D07D0:
            mem.load(a[1], bytes(32))
        elif pc == 0x801D07C0:
            self.events.append({"frame": self.frame, "shake": a[0]})
        elif pc == 0x800160E4:
            self.rand = (self.rand * 1103515245 + 12345) & 0xFFFFFFFF
            value = (self.rand >> 16) & 0x7FFF
        elif pc == 0x80012B24:
            pass
        elif pc == 0x801D07F4:
            self.events.append({"frame": self.frame, "factory": a[1]})
            value = 0x801E1000
        elif pc == 0x801D07DC:
            self.events.append({"frame": self.frame, "sound": a[0]})
        elif 0x801D07B0 <= pc < 0x801D08A0:
            self.events.append({"frame": self.frame, "api": hex(pc), "args": list(a[:3])})
        else:
            raise TraceError("unhandled external %08X ra=%08X" % (pc, c.regs[31]))
        c.return_from_call(value)

    def _child_stub(self, c, pc, a):
        mem = self.mem
        if pc == 0x801D080C and self.trace_target:
            return 0x801E3000
        if pc == 0x801D0810:
            if not self.trace_target:
                return 0xFFFFFFFF
            x, y = struct.unpack("<ii", mem.read_bytes(a[0], 8))
            tx, ty = self.trace_target
            return round(math.atan2(y / 65536 - ty, tx - x / 65536) * 4096 / (2 * math.pi)) & 0xFFF
        if pc == 0x80017E3C:
            self.matrix = struct.unpack("<9h", mem.read_bytes(a[0], 18))
            return 0
        if pc == 0x80017ECC:
            self.translation = struct.unpack("<3i", mem.read_bytes(a[0] + 20, 12))
            return 0
        if pc == 0x8001805C:
            self.focal = a[0]
            return 0
        if pc == 0x8001803C:
            self.center = (a[0], a[1])
            return 0
        if pc in (0x800182DC, 0x8001833C):
            def transform(at):
                v = struct.unpack("<3h", mem.read_bytes(at, 6))
                m, t = self.matrix, self.translation
                return [((sum(m[i * 3 + j] * v[j] for j in range(3))) >> 12) + t[i] for i in range(3)]
            if pc == 0x800182DC:
                xyz = transform(a[0])
                mem.load(a[1], struct.pack("<3i", *xyz))
                mem.w32(a[2], 0)
                return 0
            sp = c.regs[29]
            outputs = [mem.u32(sp + 16 + i * 4) for i in range(6)]
            z = 0
            for at, out in zip(a, outputs):
                x, y, z = transform(at)
                cx, cy = self.center
                f = self.focal
                mem.w16(out, max(-1024, min(1023, cx + x * f // max(1, z))) & 0xFFFF)
                mem.w16(out + 2, max(-1024, min(1023, cy + y * f // max(1, z))) & 0xFFFF)
            mem.w32(outputs[4], 0)
            mem.w32(outputs[5], 0)
            return max(0, z) // 4
        return None

    # -------------------------------------------------------------- running
    def call(self, entry, entity, steps):
        self.mem.w32(0x8003C998, self.frame)
        try:
            self.cpu.run_call(entry, (entity,), ra_trap=TRAP, sp=0x801FF000, max_steps=steps)
        except StepLimit:          # (Unicorn's count limit ends the run where it is, without an error)
            pass

    def animate(self, entity):
        """One tick of an entity's pose list (the step after the routine, as in Dana's traces). Entity fields: +0x4C the
        list, +0x50 the index in it, +0x52 the ticks left (negative: held for good), +0x56 the frame shown."""
        mem = self.mem
        poses, left = mem.u32(entity + 0x4C), mem.s16(entity + 0x52)
        if not poses or left < 0:
            return
        if left > 1:                              # (the pose shown lasts on)
            mem.w16(entity + 0x52, left - 1)
            return
        index, left, shown = self._pose_due(poses, mem.u16(entity + 0x50) + left)
        mem.w16(entity + 0x50, index & 0xFFFF)
        mem.w16(entity + 0x52, left & 0xFFFF)
        if shown is not None:
            mem.w16(entity + 0x56, shown)

    def _pose_due(self, poses, index):
        """(index, ticks, frame) of the pose to show from entry `index` on. An entry is u16 ticks, u16 value: ticks 0
        goes on at entry `value`, 0xFFFF holds what is shown (ticks -1, frame None). A list that only jumps is left
        after four entries (0 ticks, frame None), to be read on in the next tick."""
        for _ in range(4):
            ticks, value = struct.unpack("<HH", self.mem.read_bytes(poses + 4 * index, 4))
            if ticks == 0xFFFF:
                return index, -1, None
            if ticks:
                return index, ticks, value & 0x1FF
            index = value
        return index, 0, None

    def prims(self, n):
        return [self.mem.read_bytes(PRIMS + j * 52, 52).hex() for j in range(n)]


def _slot_code(weapon0, slot):
    return weapon0[slot * SLOT_SIZE + GFX_SIZE:(slot + 1) * SLOT_SIZE]


def spell_trace(exe, dra, weapon0, slot, facing):
    """Dana's trace_sotn_shields.capture(): the spell entity run until its phase returns to 0 (at most 1200 ticks)."""
    code = _slot_code(weapon0, slot)
    m = Machine(exe, dra, code)
    m.mem.w16(PLAYER + 0x14, facing)
    m.mem.w16(ENTITY + 0x14, facing)
    entry = m.mem.u32(V + 0x20)
    frames = []
    for i in range(1200):
        m.call(entry, ENTITY, 100000)
        m.animate(ENTITY)
        m.frame += 1
        ent = m.mem.read_bytes(ENTITY, 0xBC)
        if i and struct.unpack_from("<H", ent, 0x2C)[0] == 0:
            break
        frames.append({"entity": ent.hex(), "prims": m.prims(m.prim_count)})
    else:
        raise TraceError("slot %d did not terminate" % slot)
    return {"slot": slot, "facing": facing, "code_sha256": hashlib.sha256(code).hexdigest(), "entry": hex(entry),
            "primitive_init": "zero-v2", "events": m.events, "frames": frames}


def child_trace(exe, dra, weapon0, parent, variant=0, event_index=0, function=9, homing=False):
    """Dana's trace_sotn_children.capture(): one child routine, fed the parent's entity tick by tick."""
    slot, facing = parent["slot"], parent["facing"]
    factories = [e for e in parent["events"] if "factory" in e and (e["factory"] & 0xFFF) != 55]
    start = factories[event_index]["frame"] + (variant * 6 if slot == 29 else 0)
    m = Machine(exe, dra, _slot_code(weapon0, slot), child=True)
    mem = m.mem
    if homing:
        m.trace_target = (240, 128)
    par, child = ENTITY, ENTITY + 0x1000
    mem.w16(PLAYER + 0x14, facing)
    mem.load(par, bytes.fromhex(parent["frames"][start]["entity"]))
    mem.w16(par + 0x26, 1)
    mem.load(child, mem.read_bytes(par, 8))
    mem.w16(child + 0x14, facing)
    mem.w16(child + 0x26, 1)
    mem.w16(child + 0x30, (variant << 8 if slot == 10 else 0x100 if slot == 25 else variant) & 0xFFFF)
    m.rand = 1 + (event_index if slot == 25 else variant) * 977
    mem.w32(child + 0x8C, par)
    entry = mem.u32(V + function * 4)
    frames = []
    pframes = parent["frames"]
    for age in range(600):
        m.frame = start + age
        if m.frame < len(pframes):
            mem.load(par, bytes.fromhex(pframes[m.frame]["entity"]))
            mem.w16(par + 0x26, 1)
        else:
            mem.load(par, bytes(0xBC))
        mem.w32(0x8006C3B8, child)
        m.call(entry, child, 200000)
        m.animate(child)
        ent = mem.read_bytes(child, 0xBC)
        if age and not struct.unpack_from("<H", ent, 0x2C)[0]:
            break
        frames.append({"entity": ent.hex(), "prims": m.prims(m.prim_used)})
    else:
        if not homing:
            raise TraceError("child %d did not terminate" % slot)
    return {"slot": slot, "facing": facing, "variant": variant, "function": function, "start": start,
            "code_sha256": parent["code_sha256"], "frames": frames, "events": m.events, "homing_scene": homing,
            "primitive_init": "zero-v2"}


def trace_set_sha256(parents, children):
    """sha256 of a whole trace set (all_traces' output): every trace as compact sorted-key JSON, under its name, spell
    traces by (slot, facing), then each slot's children in name order."""
    h = hashlib.sha256()

    def add(name, trace):
        h.update(name.encode("ascii") + b"\n")
        h.update(json.dumps(trace, sort_keys=True, separators=(",", ":")).encode("ascii") + b"\n")
    for slot, facing in sorted(parents):
        add("spell/%02d_%d" % (slot, facing), parents[slot, facing])
    for slot in sorted(children):
        for stem, trace in sorted(children[slot], key=lambda item: item[0]):
            add("child/" + stem, trace)
    return h.hexdigest()


# The whole set (SPELL_SLOTS: 26 spell traces + 158 children) as traced from the SotN USA disc (DISC_SHA1), recorded
# 2026-11-23 (the set from which every spell output comes out as Dana's). A change in r3000.py or here that alters any
# trace shows.
TRACE_SET_SHA256 = "5a381d250221460df2887fb3c61128bab385f7bfd3f8798af25de3b9ebfaf2fe"


def all_traces(disc, slots=SPELL_SLOTS, progress=None):
    """(parents {(slot, facing): trace}, children {slot: [(stem, trace), ...]}) for sotn_sprites.Traces.from_dicts.
    The full set (slots=SPELL_SLOTS) is checked against TRACE_SET_SHA256."""
    get = disc.read_file if hasattr(disc, "read_file") else disc.get
    exe, dra, weapon0 = get("SLUS_000.67"), get("DRA.BIN"), get("BIN/WEAPON0.BIN")
    from .sotn_sprites import DISC_SHA1   # (only SotN USA's code is traced: never another version's or a patch's)
    for name, b in (("SLUS_000.67", exe), ("DRA.BIN", dra), ("BIN/WEAPON0.BIN", weapon0)):
        if not isinstance(b, (bytes, bytearray)):
            raise TraceError("%s is not on the disc" % name)
        if hashlib.sha1(b).hexdigest() != DISC_SHA1[name]:
            raise TraceError("%s differs from the SotN USA release" % name)
    parents, children = {}, {}
    for slot in slots:
        for facing in (0, 1):
            parents[slot, facing] = spell_trace(exe, dra, weapon0, slot, facing)
            if progress:
                progress("spell %02d_%d" % (slot, facing))
        children[slot] = []
        for stem, facing, variant, function, event, homing in child_jobs(slot):
            children[slot].append((stem, child_trace(exe, dra, weapon0, parents[slot, facing], variant, event,
                                                     function, homing)))
            if progress:
                progress("child " + stem)
    if tuple(slots) == SPELL_SLOTS and TRACE_SET_SHA256 and trace_set_sha256(parents, children) != TRACE_SET_SHA256:
        raise TraceError("the spell traces differ from the ones recorded for SotN USA (hodlib/r3000.py or "
                         "hodlib/sotn_trace.py changed how the code runs)")
    return parents, children
