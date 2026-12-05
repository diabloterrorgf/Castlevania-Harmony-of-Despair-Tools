"""The memory reader of the patrol paths check (patrol_run.py, vanilla_run.py): the player as cxbase reads it, and every
enemy of the enemy manager's list with its movement fields."""
import struct
import sys

sys.path.insert(0, r"C:\Users\<you>\Desktop\HoD Map Editor\docs\start_here\level_editor_scripts")
import cxbase  # noqa: E402

ENEMY_MGR, HANDLES = 0x8291D8F4, 0x8291D9F0


class Mem(cxbase.Mem):
    def f32(self, g):
        d = self.raw(self.base + g, 4)
        return struct.unpack(">f", d)[0] if d and len(d) == 4 else None

    def u8(self, g):
        d = self.raw(self.base + g, 1)
        return d[0] if d else None

    def u16(self, g):
        d = self.raw(self.base + g, 2)
        return struct.unpack(">H", d)[0] if d and len(d) == 2 else None

    def enemies(self):
        """[{h, vt, x, y, vx, vy, face, st, d466, anim}] of the enemy manager's list (+20..+24), live handles only."""
        mgr = self.u32(ENEMY_MGR)
        if not mgr:
            return []
        lo, hi = self.u32(mgr + 20), self.u32(mgr + 24)
        g = self.u32(HANDLES)
        table = self.u32(g + 172) if g else None
        if not lo or not hi or hi < lo or hi - lo > 4 * 512 or not table:
            return []
        out = []
        for a in range(lo, hi, 4):
            h = self.u32(a)
            if not h:
                continue
            e = table + ((h << 4) & 0x000FFFF0)
            if self.u32(e) != h:
                continue
            o = self.u32(e + 4)
            if not o:
                continue
            vt = self.u32(o) or 0
            if vt == 0x821E1960:   # (a DLC enemy: its state in its module object +62424, at +17600)
                d = self.u32(o + 62424)
                st = self.u32(d + 17600) if d else None
                parts = self.u32(d + 696) if d else None   # (part 0's animation, the u32 at its +0: enemypaths.h dll_play)
                panim = self.u32(parts) if parts else None
                pspd = (r1(self.f32(parts + 16)), r1(self.f32(parts + 84))) if parts else None   # (speed, +84)
            else:
                st = self.u32(o + (0xF3B0 if vt == 0x821E4500 else 0xF3A4))   # (the Imp's at +0xF3B0)
                panim = pspd = None
            sb = self.u32(o + 264)
            spr = self.u32(sb) if sb else None
            out.append({"h": hex(h), "vt": hex(self.u32(o) or 0), "x": r1(self.f32(o + 88)), "y": r1(self.f32(o + 92)),
                        "vx": r1(self.f32(o + 128)), "vy": r1(self.f32(o + 132)), "face": r1(self.f32(o + 120)),
                        "st": st, "d466": self.u8(o + 466),
                        "anim": self.u16(spr + 8) if spr else None, "panim": panim, "pspd": pspd})
        return out


def r1(v):
    return round(v, 1) if isinstance(v, float) else v


def r1(v):
    return round(v, 1) if isinstance(v, float) else v
