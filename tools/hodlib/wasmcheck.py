"""The Mod Loader's WebAssembly validator (docs/research/behaviour_api/BEHAVIOUR_API_SPEC.md §8.4, v0.4, v0.6 E): every
.wasm a behaviour mod carries is checked when the mod is read, so a module the HoD proxy would refuse is refused at
install with a reason, not at the game's start in the proxy's log.

Two layers, both pure Python (no runtime, nothing is run):
  1. the proxy's own pre-validator, rule for rule (tools/hodproxy/behaviour/bh_wasmcheck.h: WebAssembly 1.0 (MVP)
     only; imports functions only, all from "hod"; at most one memory with a declared maximum of at most 256 pages;
     at most one funcref table; MVP segments; the same caps on functions, locals, blocks, local.set/tee, names...),
     so whatever it refuses is refused here first;
  2. WebAssembly 1.0's own validation (the core spec's rules: every index in range, every function body's operand
     stack typed, constant expressions, the start function, unique export names, natural alignment), which wasm3 runs
     when the proxy compiles the module, plus the behaviour API's import table: each "hod" import must be one the
     proxy links (HOD_IMPORTS, its name and its signature, bh_api.h api_link_wasm) and an exported hod_init takes and
     returns nothing (bh_loader.h).

check(raw) -> None, or raises WasmError(reason). The fuzz test (test_wasmcheck.py) keeps it total: any bytes end in
either None or WasmError, never another exception.
"""

MAX_BYTES = 4 << 20            # (bh_wasm.h kWasmMaxBytes)
MAX_PAGES = 256                # declared memory maximum (16 MB)
MAX_FUNCS = 10000              # functions (imports + bodies)
MAX_IMPORTS = 512
MAX_TYPES = 4096
MAX_PARAMS = 64                # per function type
MAX_LOCALS = 1024              # per body, params excluded
MAX_LOCALS_TOTAL = 65536
MAX_EXPORTS = 1024
MAX_GLOBALS = 4096
MAX_LOCAL_SETS = 200000        # local.set and local.tee in the module
MAX_BLOCK_COST = 500000        # sum over blocks of (params + locals + 1)
MAX_SEGMENTS = 10000
MAX_DEPTH = 1024               # block nesting per body
MAX_ITEMS = 100000             # br_table entries
MAX_TABLE = 65536
MAX_NAME = 1024
HEAD = b"\0asm\x01\0\0\0"

# The functions the proxy links from module "hod" (bh_api.h api_link_wasm's kImps), with wasm3's signature text:
# result then (params); i i32, I i64, f f32, F f64, * a pointer (i32), v no result. test_wasmcheck.py compares this
# table with the proxy's source when the checkout has it.
HOD_IMPORTS = {
    "log": "v(i*i)", "rand": "F()", "rand_int": "F(FF)", "data": "i(*i*i*i)", "data_num": "F(*i*i)",
    "data_len": "i(*i*i)", "data_str": "i(*i*i*i)", "data_key": "i(*i*ii*i)", "after": "i(Fi)", "every": "i(Fi)",
    "cancel": "i(i)", "shared_num": "F(*i)", "shared_set_num": "i(*iF)", "shared_str": "i(*i*i)",
    "shared_set_str": "i(*i*i)", "shared_del": "i(*i)", "debug_on": "i()", "debug_assert": "v(i*i)",
    "debug_box": "i(FFFFiiF)", "debug_line": "i(FFFFiiF)", "debug_point": "i(FFiiF)", "debug_text": "i(FF*iiiF)",
    "debug_watch": "i(*i*i)", "watch": "i(*i*i)",
    "debug_record": "i(i*ii)",
    "debug_fields": "i(i*i)", "debug_hooks": "i(*i*i)", "debug_stats": "i(*i)", "debug_mark": "i(*i)",
    "debug_measure": "F(*i)", "debug_net": "i(i)", "cpu_ms": "F()",
    "on": "i(*iii)", "deferred": "i(i)", "claim_skill": "i(iiiFii)", "damage_rule": "i(iiiiFiFi)",
    "attack_rule": "i(iiiFi)", "modifier": "i(iiiFFFi)", "set_modifier": "i(iFF)", "modifier_limits": "i(iFF)", "drain_hp": "i(iF)", "clear_enemy_shots": "i(iiii)", "hurt_self": "i(iFii)", "withdraw": "i(i)",
    "rule_uses": "i(i)", "body_override": "i(iii*i)", "body_override_palette": "i(iii*i*i)",
    "body_override_tint": "i(iii*i*i*iF)",
    # option keys (v0.47): attack scale, modifier round, a claim's host character; damage_rule_ex, draw layers
    "attack_rule_ex": "i(iiFiFi)", "modifier_round": "i(ii)", "claim_skill_character": "i(i*i)",
    "damage_rule_ex": "i(iiiiFiFiiF)", "draw_layer": "i(iiFFFFFFiiFi)", "draw_quads_layer": "i(ii*iiFi)",
    "get_num": "F(i*i)", "heal": "i(iF)",
    "add_mastery": "i(iiii)", "equip": "i(iii)", "skill_power": "F(iiii)", "sprite": "i(*i)", "sprite_ready": "i(i)",
    "frame_rect": "i(ii*)", "draw": "i(iiFFFFFFii)", "draw_quads": "i(ii*ii)", "texture": "i(*i*)", "players": "i(*i)",
    "spend_mp": "i(iF)", "restore_mp": "i(iF)", "floor_push": "F(FF)", "wall": "i(FF)", "stage_size": "i(*)", "camera": "i(*)",
    "bytes_len": "i(*i)", "bytes_read": "i(*ii*i)", "sound": "i(*iFF)", "sound_bank": "i(*i*i)", "music": "i(*i)", "music_now": "i(*i)", "voice_language": "i(*ii)", "stage": "i(*i)",
    # v0.45 small calls (bh_sound.h, bh_game_api.h): sound handles, the live objects of a kind, a run-time shot preload
    "sound_play": "i(*iFF)", "sound_everywhere": "i(*i)", "stop_sound": "i(i)", "sound_playing": "i(i)", "actors": "i(i*i)", "preload_shot": "i(ii)",
    "net_send": "i(i*ii)", "strike": "i(iFFFFFiFiFi)", "strike_touched": "i(i)", "guard_box": "i(i*)",
    "nearest_enemy": "i(FFF*)",
    # hod.hurtbox (bh_hurtbox.h): a player's box 0 replaced or grown (mode 0 / 1), the crouch box NaN for none
    "hurtbox": "i(iiFFFFFFFF)", "hurtbox_touch": "i(iFFFFiF)",
    # Familiars G3/G5/G11 (bh_strike.h): enemy hurt boxes, owned copies, a strike that re-aims at its target
    "enemy_boxes": "i(FFFFi*i)", "owned": "i(iii)", "strike_target": "i(iFFFFFiFiFiF)",
    # v0.72 / v0.73 (bh_fill.h, bh_strike.h): an enemy's flat-colour fill; a strike with status_seconds (timed stone)
    "enemy_fill": "i(iiF)", "strike_ex": "i(iFFFFFiFiFiF)",
    # Dana's request 2026-12-04 (bh_strike.h): a character's saved loadout word, no player needed
    "saved_equip": "i(ii)",
    "mastery": "i(iiii)",
    # DSS G6 (bh_history.h): a player's body n updates ago (x, y, frame, facing)
    "body_history": "i(ii*)",
    "menu_text": "i(*i*i)",
    "weapon_clip": "i(iii)",
    "anchor": "i(iFFF)",
    "item_text": "i(ii)",
    "item_name": "i(ii)",
    "item_name_text": "i(i*i)",
    "menu_value": "i(*iiii)",
    "modify_item": "i(iiii)",   # (hod.modify_item: kind -1 and the item id, or a kind and index; change -9..9)
    "menu_draw": "i(i*iiiFFiiFFFFiF)",
    "menu_draw_clear": "i(i)",
    "menu_palette": "i(ii*i)",
    "menu_footer": "i(iii)",
    "input_suppress": "i(iii)",
    "input_history": "i(i*i)",
    "input_inject": "i(iii)",
    "trace": "i(i*ii)",
    "input_hold_for": "i(iiiii*i)",
    "input_release": "i(i)",
    # Dana's request 1 (bh_solid.h): script-made solid cells, the cell read
    "solid_box": "i(iFFFFi)", "solid_clear": "i(iFFFF)", "cell": "i(FF)",
    "solid_box_shape": "i(iFFFFii)",   # (the same with a shape: 0 full, 1 bottom half)
    # Lua/WASM parity (bh_debugview.h, bh_game_api.h): the debug view and the ceiling push-out
    "ceiling_push": "F(FF)", "key": "i(*i)", "collision_boxes": "i(*i)", "cells": "i(FFFF*i*)",
    "cell_runs": "i(FFFF**i)", "cell_mask": "i(FF*)", "ray_cell": "i(FFFF*i*)",   # (v0.56)
    # parity stages 2 and 3 (bh_character_api.h, bh_game_api.h): host-character calls, the mod's own enemies and shots
    "set": "i(i*iF)", "character": "i(i*i)", "grounded": "i(i)", "native_off": "i(i*ii)", "motion_map": "i(i*i)",
    "mute_native_voice": "i(ii)", "enemy_move": "i(iFF)", "enemy_path": "i(iFi*)", "enemy_kill": "i(i)", "enemy_boss_start": "i(i)",
    "enemy_shot": "i(iiiFFFii)", "enemy_sprite": "i(iiiiii)", "shot_move": "i(iFF)", "shot_place": "i(iFF)",
    "shot_end": "i(ii)", "shot_mode": "i(ii)", "shot_keep": "i(ii)", "shot_sprite": "i(iiiiiFFF)",
    "spawn_shot": "i(iiiFFii)", "shot_owner": "i(i)", "is_host": "i()", "owns": "i(i)", "decl_id": "i(i*i)", "kind": "i(i)", "net_on": "i(*iii)", "answer": "i(*iF)",
    # Familiars G6/G7/G8 (bh_skill_api.h): status query and cure, a skill object, the soul orb, liveness
    "has_status": "i(ii)", "cure_status": "i(ii)", "add_status": "i(iiF)", "cast_skill": "i(iiiiFFi)", "soul_orb": "i(iiFF)", "exists": "i(i)",
    # Familiars G1/G2 (bh_draw_api.h): the player's body sprite, draws with a depth and a draw list
    "body_sprite": "i(i)", "draw_placed": "i(iiFFFFFFiiFi)", "draw_quads_placed": "i(ii*iiFi)",
    "draw_palette": "i(iiFFFFFFiiFii*i)", "draw_quads_palette": "i(ii*iiFii*i)",
    # mod save data (spec v0.22 E; bh_store_api.h): caller-supplied buffers, as the other imports
    "store_ready": "i()", "store_get": "i(*i*i)", "store_set": "i(*i*i)", "store_keys": "i(*i)",
    "store_clear": "i()", "store_version": "i()", "store_set_version": "i(i)", "store_status": "i()",
    "store_flush": "i()", "store_size": "i(*)", "store_writable": "i()",
    # host characters (spec v0.23 C; bh_character_api.h)
    "hod_state": "i(*iiiii)", "set_state": "i(i*ii)", "play_motion": "i(i*i)", "facing": "i(ii)", "is_replay": "i()", "mirror": "i(iii)", "mirrored": "i(i*)", "stream": "i(ii)", "streamed": "i(i*)",
    "reset_attack": "i(i)",   # (v0.61)
    # Lua/WASM parity 2c and 2d (bh_draw_api.h, bh_api.h): hod.draw's pivot_x / pivot_y; hod.on's miss=
    "draw_pivot": "i(iiFFFFFFiiFii*iii)", "on_miss": "i(*iiii)",
}
# OpenHoD's own (the HOD_FORK_HOST entries of the same table): taken here too; a build without them refuses the module
# at its start, so such a mod lists the feature ("spawn-enemy", "enemy-info", "enemy-grab") in its needs_features.
OPENHOD_IMPORTS = {
    "spawn_enemy": "i(*iFFii)", "spawned": "i(i)",   # (bh_spawn.h)
    "enemy_info": "i(i*i)",                          # (bh_enemyinfo.h)
    "grab": "i(iiiFFFFi)", "grab_offset": "i(iFF)", "throw_held": "i(i*i)", "release_held": "i(i)", "held": "i(i*)", "things": "i(FFFF*i)",   # (bh_grab.h)
    "item": "i(*i)", "character_value": "i(*i)", "value_str": "i(i*i*i)", "text": "i(*i)",   # (bh_values_api.h: api 2 modules)
    "stage_uuid": "i(*i)", "shot": "i(*i)", "item_text_str": "i(i*i)", "shared_value": "i(*i)", "shared_set_value": "i(*ii)",
    "net_send_num": "i(i*iF)", "net_missed": "i()", "net_send_str": "i(i*i*i)", "arg_type": "i(i)", "arg_num": "F(i)", "arg_str": "i(i*i)",   # (bh_net.h)
    "mirror_num": "i(iFF)", "mirrored_num": "i(i*)", "stream_num": "i(iF)", "streamed_num": "i(i*)",   # (bh_character_api.h)
}

# An enemy's own script (a mod's enemy with "body": "own"): the functions it has, and no others (bh_enemyscript.h
# es_link_wasm: its kMeCalls as me_<name>, then a few of the mods'). test_wasmcheck.py compares it with that source too.
ENEMY_IMPORTS = {
    "me_stop": "v()", "me_walk_toward": "v(*iF)", "me_walk_away": "v(*iF)", "me_walk_forward": "v(F)",
    "me_go_home": "v(F)", "me_patrol": "v(F)", "me_fly_toward": "v(*iF)", "me_hover": "v()", "me_follow_path": "v(F)",
    "me_velocity": "v(FF)", "me_leash": "v(F)", "me_face": "v(*i)", "me_turn": "v()", "me_jump": "v(F)",
    "me_gravity": "v(i)", "me_walls": "v(i)", "me_teleport": "v(FF)", "me_teleport_home": "v()", "me_play": "v(*i)",
    "me_show": "v()", "me_hide": "v()", "me_opacity": "v(F)", "me_rotate": "v(F)", "me_scale": "v(F)",
    "me_offset": "v(FF)", "me_say": "v(*i)", "me_attack": "v(*i)", "me_attack_box": "v(FFFF)",
    "me_attack_box_of_frame": "v(F)", "me_shoot": "i(*iFFFF)", "me_shoot_later": "i(*iFFFFF)", "me_sound": "i(*i)", "me_voice": "i(*i)",
    "me_let_go": "i(*iFF)", "me_let_go_alive": "F(*i)",
    "me_part_move": "v(*iFFFF)", "me_part_show": "v(*iFi)", "me_part_opacity": "v(*iFF)", "me_part_harmless": "v(*iFi)", "me_part_mend": "v(*iF)",
    "me_part_play": "v(*iF*i)", "me_part_hp": "F(*iF)", "me_part_x": "F(*iF)", "me_part_y": "F(*iF)", "me_part_turn": "F(*iF)",
    "me_part_was_hit": "i(*iF)", "me_part_was_broken": "i(*iF)", "me_parts_left": "F(*i)",
    "me_effect": "i(FFF)", "me_harmless": "v(i)", "me_heal": "v()", "me_own_attack": "i(F)", "me_own_state": "v(FF)",
    "me_form": "v(F)", "me_chance": "i(F)", "me_random": "F(FF)", "me_random_int": "F(FF)", "me_distance": "F(*i)",
    "me_dx": "F(*i)", "me_dy": "F(*i)", "me_facing_player": "i()", "me_on_ground": "i()", "me_wall_ahead": "i()",
    "me_ledge_ahead": "i()", "me_hp": "F()", "me_hp_percent": "F()", "me_time_in_state": "F()",
    "me_animation_done": "i()", "me_animation_frame": "F()", "me_has_player": "i()", "me_players": "F()",
    "me_sees_player": "i()", "me_was_hit": "i()", "me_vx": "F()", "me_vy": "F()", "me_frame_time": "F()",
    "me_hard_mode": "i()", "me_in_water": "i()", "me_has_path": "i()", "me_room": "F(*i)", "me_room_left": "F()",
    "me_room_right": "F()", "me_setting": "F(*i)", "me_own_state_running": "i()",
    "me_every": "i(iF)", "me_state": "i()", "me_set_state": "v(i)", "log": "v(i*i)", "wall": "i(FF)", "cell": "i(FF)",
    "ray_cell": "i(FFFF*i*)", "stage_size": "i(*)", "is_host": "i()",
}
# What the game calls in it: {export: (parameters, must it be there)}
ENEMY_EXPORTS = {"think": ("iF", True), "start": ("i", False), "gone": ("i", False)}

I32, I64, F32, F64 = 0x7F, 0x7E, 0x7D, 0x7C
VALTYPES = (I32, I64, F32, F64)
_SIG = {I32: "i", I64: "I", F32: "f", F64: "F"}
_NAMES = {I32: "i32", I64: "i64", F32: "f32", F64: "f64"}
ANY = None                     # (an operand of unknown type: below an unreachable)


class WasmError(ValueError):
    pass


def _sig_types(sig):
    """wasm3's signature text -> (params, results) as value types ('*' is an i32 pointer)."""
    m = {"i": I32, "*": I32, "I": I64, "f": F32, "F": F64}
    res, params = sig[0], sig[sig.index("(") + 1:-1]
    return tuple(m[c] for c in params), (() if res == "v" else (m[res],))


def _show(name):
    """A name from the module, for a message: printable ASCII, at most 40 characters."""
    return "".join(c if " " <= c <= "~" else "?" for c in name[:40])


def _fmt(params, results):
    return "(%s) -> (%s)" % (", ".join(_NAMES[t] for t in params), ", ".join(_NAMES[t] for t in results))


class _R:
    """A bounds-checked reader over raw[p:end]."""
    __slots__ = ("b", "p", "end")

    def __init__(self, b, p, end):
        self.b, self.p, self.end = b, p, end

    def byte(self):
        if self.p >= self.end:
            raise WasmError("truncated")
        v = self.b[self.p]
        self.p += 1
        return v

    def uleb(self):   # (u32: at most 5 bytes, the unused high bits of the 5th must be 0)
        v = 0
        for i in range(5):
            c = self.byte()
            v |= (c & 0x7F) << (7 * i)
            if not c & 0x80:
                if i == 4 and c & 0x70:
                    raise WasmError("LEB128 out of range")
                return v
        raise WasmError("LEB128 too long")

    def sleb(self, bits):   # (its value: the unused bits of the last byte must copy the sign bit)
        v, shift = 0, 0
        for i in range((bits + 6) // 7):
            c = self.byte()
            v |= (c & 0x7F) << shift
            shift += 7
            if not c & 0x80:
                if i == (bits + 6) // 7 - 1:
                    used = bits - 7 * i
                    rest, full = (c & 0x7F) >> (used - 1), 0x7F >> (used - 1)
                    if rest not in (0, full):
                        raise WasmError("LEB128 out of range")
                if c & 0x40:
                    v -= 1 << shift
                return v
        raise WasmError("LEB128 too long")

    def skip(self, n):
        if self.end - self.p < n:
            raise WasmError("truncated")
        s = self.b[self.p:self.p + n]
        self.p += n
        return s

    def count(self, cap):
        n = self.uleb()
        if n > cap:
            raise WasmError("too many entries")
        return n

    def name(self):
        n = self.uleb()
        if n > MAX_NAME:
            raise WasmError("name too long")
        s = self.skip(n)
        try:
            return s.decode("utf-8")
        except UnicodeDecodeError:
            raise WasmError("a name that is not UTF-8") from None


def _limits(r):
    flags = r.byte()
    if flags > 1:
        raise WasmError("shared or 64-bit limits (not MVP)")
    lo = r.uleb()
    hi = r.uleb() if flags == 1 else None
    if hi is not None and hi < lo:
        raise WasmError("limits: maximum below minimum")
    return lo, hi


def _constexpr(r, want, nglobals_imported):
    """A constant expression (globals, segment offsets) of type want: one MVP const, then end. (global.get may name
    only an imported global in WebAssembly 1.0, and a behaviour module imports none.)"""
    op = r.byte()
    got = {0x41: I32, 0x42: I64, 0x43: F32, 0x44: F64}.get(op)
    v = None
    if op == 0x41:
        v = r.sleb(32) & 0xFFFFFFFF
    elif op == 0x42:
        r.sleb(64)
    elif op == 0x43:
        r.skip(4)
    elif op == 0x44:
        r.skip(8)
    elif op == 0x23:
        r.uleb()
        if not nglobals_imported:
            raise WasmError("constant expression: global.get needs an imported global (a behaviour module imports none)")
    else:
        raise WasmError("constant expression not MVP")
    if r.byte() != 0x0B:
        raise WasmError("constant expression not MVP")
    if got != want:
        raise WasmError("constant expression: a %s where a %s is needed" % (_NAMES.get(got, "?"), _NAMES[want]))
    return v   # (an i32.const's value as unsigned, a segment's offset; None for the other kinds)


def _blocktype(r):
    t = r.byte()
    if t == 0x40:
        return ()
    if t in VALTYPES:
        return (t,)
    raise WasmError("block type not MVP (multi-value)")


# Numeric ops 0x45-0xBF: (params, result) by opcode
_NUM = {}
for _op in (0x45,):
    _NUM[_op] = ((I32,), I32)
for _op in range(0x46, 0x50):
    _NUM[_op] = ((I32, I32), I32)
_NUM[0x50] = ((I64,), I32)
for _op in range(0x51, 0x5B):
    _NUM[_op] = ((I64, I64), I32)
for _op in range(0x5B, 0x61):
    _NUM[_op] = ((F32, F32), I32)
for _op in range(0x61, 0x67):
    _NUM[_op] = ((F64, F64), I32)
for _op in range(0x67, 0x6A):
    _NUM[_op] = ((I32,), I32)
for _op in range(0x6A, 0x79):
    _NUM[_op] = ((I32, I32), I32)
for _op in range(0x79, 0x7C):
    _NUM[_op] = ((I64,), I64)
for _op in range(0x7C, 0x8B):
    _NUM[_op] = ((I64, I64), I64)
for _op in range(0x8B, 0x92):
    _NUM[_op] = ((F32,), F32)
for _op in range(0x92, 0x99):
    _NUM[_op] = ((F32, F32), F32)
for _op in range(0x99, 0xA0):
    _NUM[_op] = ((F64,), F64)
for _op in range(0xA0, 0xA7):
    _NUM[_op] = ((F64, F64), F64)
_NUM.update({0xA7: ((I64,), I32), 0xA8: ((F32,), I32), 0xA9: ((F32,), I32), 0xAA: ((F64,), I32),
             0xAB: ((F64,), I32), 0xAC: ((I32,), I64), 0xAD: ((I32,), I64), 0xAE: ((F32,), I64),
             0xAF: ((F32,), I64), 0xB0: ((F64,), I64), 0xB1: ((F64,), I64), 0xB2: ((I32,), F32),
             0xB3: ((I32,), F32), 0xB4: ((I64,), F32), 0xB5: ((I64,), F32), 0xB6: ((F64,), F32),
             0xB7: ((I32,), F64), 0xB8: ((I32,), F64), 0xB9: ((I64,), F64), 0xBA: ((I64,), F64),
             0xBB: ((F32,), F64), 0xBC: ((F32,), I32), 0xBD: ((F64,), I64), 0xBE: ((I32,), F32),
             0xBF: ((I64,), F64)})
# Loads 0x28-0x35 and stores 0x36-0x3E: (value type, natural alignment as a power of 2)
_LOAD = {0x28: (I32, 2), 0x29: (I64, 3), 0x2A: (F32, 2), 0x2B: (F64, 3), 0x2C: (I32, 0), 0x2D: (I32, 0),
         0x2E: (I32, 1), 0x2F: (I32, 1), 0x30: (I64, 0), 0x31: (I64, 0), 0x32: (I64, 1), 0x33: (I64, 1),
         0x34: (I64, 2), 0x35: (I64, 2)}
_STORE = {0x36: (I32, 2), 0x37: (I64, 3), 0x38: (F32, 2), 0x39: (F64, 3), 0x3A: (I32, 0), 0x3B: (I32, 1),
          0x3C: (I64, 0), 0x3D: (I64, 1), 0x3E: (I64, 2)}


def _not_mvp(op):
    return ("bulk memory / saturating ops (0xFC) are not MVP" if op == 0xFC else
            "SIMD (0xFD) is not MVP" if op == 0xFD else
            "atomics (0xFE) are not MVP" if op == 0xFE else
            "sign-extension ops are not MVP" if 0xC0 <= op <= 0xC4 else
            "an opcode outside WebAssembly 1.0 (MVP)")


class _Module:
    def __init__(self):
        self.types = []          # [(params, results)]
        self.funcs = []          # type index per function (imports first)
        self.nimports = 0
        self.tables = 0
        self.mems = 0
        self.table_min = self.mem_min = 0
        self.globals = []        # [(type, mutable)]
        self.locals_total = self.sets = self.block_cost = 0


def _body(r, m, fidx):
    """One function body: its locals (the proxy's caps), then its instructions typed as WebAssembly 1.0 validates
    them, ending exactly at the body's end."""
    params, results = m.types[m.funcs[fidx]]
    groups = r.count(MAX_LOCALS)
    locs = list(params)
    total = 0
    for _ in range(groups):
        n = r.uleb()
        t = r.byte()
        total += n
        if n > MAX_LOCALS or total > MAX_LOCALS:
            raise WasmError("too many locals")
        if t not in VALTYPES:
            raise WasmError("local type not MVP")
        locs.extend([t] * n)
    m.locals_total += total
    if m.locals_total > MAX_LOCALS_TOTAL:
        raise WasmError("too many locals in the module")
    cost = len(params) + total + 1
    stack = []
    # control frames: [kind, label types, end types, height, unreachable]; kind b block, l loop, i if, e else, f function
    ctrl = [["f", results, results, 0, False]]

    def pop(want=ANY):
        f = ctrl[-1]
        if len(stack) == f[3]:
            if f[4]:
                return want
            raise WasmError("function %d: an operand is missing (type mismatch)" % fidx)
        got = stack.pop()
        if want is not ANY and got is not ANY and got != want:
            raise WasmError("function %d: a %s where a %s is needed (type mismatch)" % (fidx, _NAMES[got], _NAMES[want]))
        return got

    def pops(types):
        for t in reversed(types):
            pop(t)

    def dead():
        f = ctrl[-1]
        del stack[f[3]:]
        f[4] = True

    def label(depth):
        if depth >= len(ctrl):
            raise WasmError("function %d: a branch past the function's blocks" % fidx)
        return ctrl[-1 - depth][1]

    def need_mem():
        if not m.mems:
            raise WasmError("function %d: a memory instruction in a module without a memory" % fidx)

    while True:
        if r.p >= r.end:
            raise WasmError("function body without its end")
        op = r.byte()
        if op == 0x00:                                    # unreachable
            dead()
        elif op == 0x01:                                  # nop
            pass
        elif op in (0x02, 0x03, 0x04):                    # block loop if
            bt = _blocktype(r)
            m.block_cost += cost
            if m.block_cost > MAX_BLOCK_COST:
                raise WasmError("too many blocks for the function's locals in the module")
            if len(ctrl) + 1 > MAX_DEPTH:
                raise WasmError("blocks nested too deep")
            if op == 0x04:
                pop(I32)
            ctrl.append(["l" if op == 0x03 else "i" if op == 0x04 else "b", () if op == 0x03 else bt, bt,
                         len(stack), False])
        elif op == 0x05:                                  # else
            f = ctrl[-1]
            if f[0] != "i":
                raise WasmError("else outside if")
            pops(f[2])
            if len(stack) != f[3]:
                raise WasmError("function %d: values left at else (type mismatch)" % fidx)
            f[0], f[4] = "e", False
        elif op == 0x0B:                                  # end
            f = ctrl[-1]
            pops(f[2])
            if len(stack) != f[3]:
                raise WasmError("function %d: values left at a block's end (type mismatch)" % fidx)
            if f[0] == "i" and f[2]:
                raise WasmError("function %d: an if with a result has no else" % fidx)
            ctrl.pop()
            if not ctrl:
                if r.p != r.end:
                    raise WasmError("code after the function's end")
                return
            stack.extend(f[2])
        elif op == 0x0C:                                  # br
            pops(label(r.uleb()))
            dead()
        elif op == 0x0D:                                  # br_if
            d = r.uleb()
            pop(I32)
            lt = label(d)
            pops(lt)
            stack.extend(lt)
        elif op == 0x0E:                                  # br_table
            n = r.count(MAX_ITEMS)
            depths = [r.uleb() for _ in range(n + 1)]
            pop(I32)
            dt = label(depths[-1])
            for d in depths[:-1]:
                if len(label(d)) != len(dt) or any(a != b for a, b in zip(label(d), dt)):
                    raise WasmError("function %d: br_table's targets differ in type" % fidx)
            pops(dt)
            dead()
        elif op == 0x0F:                                  # return
            pops(results)
            dead()
        elif op == 0x10:                                  # call
            f = r.uleb()
            if f >= len(m.funcs):
                raise WasmError("function %d: a call to a function that doesn't exist" % fidx)
            p, res = m.types[m.funcs[f]]
            pops(p)
            stack.extend(res)
        elif op == 0x11:                                  # call_indirect type, table 0
            ti = r.uleb()
            if r.byte() != 0:
                raise WasmError("call_indirect on a table other than 0 (not MVP)")
            if not m.tables:
                raise WasmError("function %d: call_indirect in a module without a table" % fidx)
            if ti >= len(m.types):
                raise WasmError("function %d: call_indirect with a type that doesn't exist" % fidx)
            pop(I32)
            p, res = m.types[ti]
            pops(p)
            stack.extend(res)
        elif op == 0x1A:                                  # drop
            pop()
        elif op == 0x1B:                                  # select
            pop(I32)
            a = pop()
            b = pop(a)
            stack.append(a if a is not ANY else b)
        elif op in (0x20, 0x21, 0x22):                    # local.get set tee
            if op != 0x20:
                m.sets += 1
                if m.sets > MAX_LOCAL_SETS:
                    raise WasmError("too many local.set/local.tee in the module")
            i = r.uleb()
            if i >= len(locs):
                raise WasmError("function %d: a local that doesn't exist" % fidx)
            if op == 0x20:
                stack.append(locs[i])
            else:
                pop(locs[i])
                if op == 0x22:
                    stack.append(locs[i])
        elif op in (0x23, 0x24):                          # global.get set
            i = r.uleb()
            if i >= len(m.globals):
                raise WasmError("function %d: a global that doesn't exist" % fidx)
            t, mut = m.globals[i]
            if op == 0x23:
                stack.append(t)
            else:
                if not mut:
                    raise WasmError("function %d: global.set of an immutable global" % fidx)
                pop(t)
        elif op in _LOAD or op in _STORE:                 # loads and stores: align, offset
            a, _o = r.uleb(), r.uleb()
            if a > 3:
                raise WasmError("alignment over 8 bytes")
            t, natural = _LOAD.get(op) or _STORE[op]
            if a > natural:
                raise WasmError("function %d: alignment over the access's own size" % fidx)
            need_mem()
            if op in _LOAD:
                pop(I32)
                stack.append(t)
            else:
                pop(t)
                pop(I32)
        elif op in (0x3F, 0x40):                          # memory.size memory.grow, memory 0
            if r.byte() != 0:
                raise WasmError("memory index other than 0 (not MVP)")
            need_mem()
            if op == 0x40:
                pop(I32)
            stack.append(I32)
        elif op == 0x41:
            r.sleb(32)
            stack.append(I32)
        elif op == 0x42:
            r.sleb(64)
            stack.append(I64)
        elif op == 0x43:
            r.skip(4)
            stack.append(F32)
        elif op == 0x44:
            r.skip(8)
            stack.append(F64)
        elif op in _NUM:
            p, res = _NUM[op]
            pops(p)
            stack.append(res)
        else:
            raise WasmError(_not_mvp(op))


def _utf8(b, what):
    """wasm3 refuses a name that is not UTF-8 (Read_utf8, IsValidUtf8: no overlong or broken sequences)."""
    try:
        b.decode("utf-8")
    except UnicodeDecodeError:
        raise WasmError("%s that is not UTF-8" % what) from None


def _namesec(s, names):
    """The "name" custom section as wasm3 reads it (bh_wasmcheck.h wr_namesec): each subsection's pairs inside it,
    function names capped across every name section. -> the count so far."""
    while s.p < s.end:
        t = s.byte()
        plen = s.uleb()
        if t & 0x80:
            raise WasmError("name section: subsection type")
        if s.end - s.p < plen:
            raise WasmError("name section: subsection past the end")
        pend = s.p + plen
        if t == 1:
            sub = _R(s.b, s.p, pend)
            try:
                n = sub.count(MAX_FUNCS)
            except WasmError:
                raise WasmError("name section: too many function names") from None
            names += n
            if names > MAX_FUNCS:
                raise WasmError("name section: too many function names")
            for _ in range(n):
                try:
                    sub.uleb()
                    ln = sub.uleb()
                    if ln > 10000:
                        raise WasmError("x")
                    nm = sub.skip(ln)
                except WasmError:
                    raise WasmError("name section: a function name past its subsection") from None
                _utf8(nm, "name section: a function name")
        s.p = pend
    return names


def check(raw, enemy=False):
    """raw: a .wasm file's bytes. None when the HoD proxy's behaviour engine would take it; else WasmError(why).
    enemy: it is an enemy's script (ENEMY_IMPORTS and ENEMY_EXPORTS), not a mod's."""
    raw = bytes(raw)
    if len(raw) > MAX_BYTES:
        raise WasmError("module over 4 MB")
    if raw[:8] != HEAD:
        raise WasmError("not a WebAssembly 1 module")
    m = _Module()
    r = _R(raw, 8, len(raw))
    last, nbodies, seen_func, names, exports = 0, 0, False, 0, {}
    nfuncs = 0
    start = None
    while r.p < r.end:
        sid = r.byte()
        size = r.uleb()
        if r.end - r.p < size:
            raise WasmError("section past the end of the file")
        s = _R(raw, r.p, r.p + size)
        if sid > 11:
            raise WasmError("data-count section (bulk memory) is not MVP" if sid == 12 else "unknown section")
        if sid:
            if sid <= last:
                raise WasmError("sections out of order or repeated")
            last = sid
        if sid == 0:     # custom: only a "name" section is read (as wasm3 reads it: strcmp, so "name\0..." too)
            nl = s.uleb()
            nm = s.skip(nl)
            if nl > 10000:   # (wasm3's Read_utf8: d_m3MaxSaneUtf8Length)
                raise WasmError("a custom section's name over 10000 bytes")
            _utf8(nm, "a custom section's name")
            if nl >= 4 and nm[:4] == b"name" and (nl == 4 or nm[4] == 0):
                names = _namesec(s, names)
            s.p = s.end
        elif sid == 1:   # types
            for _ in range(s.count(MAX_TYPES)):
                if s.byte() != 0x60:
                    raise WasmError("type not a function type")
                ps = []
                for _k in range(s.count(MAX_PARAMS)):
                    t = s.byte()
                    if t not in VALTYPES:
                        raise WasmError("parameter type not MVP")
                    ps.append(t)
                nr = s.uleb()
                if nr > 1:
                    raise WasmError("more than one result (multi-value) is not MVP")
                rs = []
                for _k in range(nr):
                    t = s.byte()
                    if t not in VALTYPES:
                        raise WasmError("result type not MVP")
                    rs.append(t)
                m.types.append((tuple(ps), tuple(rs)))
        elif sid == 2:   # imports: functions from "hod" only, each one the proxy links, with its signature
            for _ in range(s.count(MAX_IMPORTS)):
                mod, fn, kind = s.name(), s.name(), s.byte()
                if mod != "hod":
                    raise WasmError("an import from a module other than \"hod\"")
                if kind != 0:
                    raise WasmError("an imported memory, table or global (only functions may be imported)")
                ti = s.uleb()
                if ti >= len(m.types):
                    raise WasmError("import hod.%s: a type that doesn't exist" % _show(fn))
                sig = ENEMY_IMPORTS.get(fn) if enemy else HOD_IMPORTS.get(fn) or OPENHOD_IMPORTS.get(fn)
                if sig is None and enemy:
                    raise WasmError("import hod.%s: an enemy's script has no such function (it has the me_ ones, log, wall, cell, "
                                    "ray_cell, stage_size and is_host)" % _show(fn))
                if sig is None:
                    raise WasmError("import hod.%s: not in the behaviour API of these tools (update the tools, or a "
                                    "misspelt name)" % _show(fn))
                if m.types[ti] != _sig_types(sig):
                    raise WasmError("import hod.%s: declared %s, the API's is %s" % (
                        _show(fn), _fmt(*m.types[ti]), _fmt(*_sig_types(sig))))
                m.funcs.append(ti)
                m.nimports += 1
        elif sid == 3:   # function declarations
            nfuncs = s.count(MAX_FUNCS)
            for _ in range(nfuncs):
                ti = s.uleb()
                if ti >= len(m.types):
                    raise WasmError("a function with a type that doesn't exist")
                m.funcs.append(ti)
            seen_func = True
            if len(m.funcs) > MAX_FUNCS:
                raise WasmError("too many functions")
        elif sid == 4:   # tables: at most one funcref table
            m.tables = s.count(1)
            for _ in range(m.tables):
                if s.byte() != 0x70:
                    raise WasmError("table type not MVP")
                lo, hi = _limits(s)
                m.table_min = lo
                if lo > MAX_TABLE or (hi is not None and hi > MAX_TABLE):
                    raise WasmError("table too large")
        elif sid == 5:   # memory: at most one, declared max <= 256 pages
            m.mems = s.count(1)
            for _ in range(m.mems):
                lo, hi = _limits(s)
                m.mem_min = lo
                if hi is None:
                    raise WasmError("memory without a declared maximum (at most 256 pages)")
                if hi > MAX_PAGES:
                    raise WasmError("memory maximum over 256 pages (16 MB)")
        elif sid == 6:   # globals
            for _ in range(s.count(MAX_GLOBALS)):
                t = s.byte()
                if t not in VALTYPES:
                    raise WasmError("global type not MVP")
                mut = s.byte()
                if mut > 1:
                    raise WasmError("global mutability")
                _constexpr(s, t, 0)
                m.globals.append((t, bool(mut)))
        elif sid == 7:   # exports: unique names, indexes in range
            for _ in range(s.count(MAX_EXPORTS)):
                nm, kind, idx = s.name(), s.byte(), None
                if kind > 3:
                    raise WasmError("export kind")
                idx = s.uleb()
                if nm in exports:
                    raise WasmError("export %s named twice" % _show(nm))
                if idx >= (len(m.funcs), m.tables, m.mems, len(m.globals))[kind]:
                    raise WasmError("export %s: names something that doesn't exist" % _show(nm))
                exports[nm] = (kind, idx)
        elif sid == 8:   # start: a function of no params and no results
            start = s.uleb()
            if start >= len(m.funcs) or m.types[m.funcs[start]] != ((), ()):
                raise WasmError("the start function doesn't exist or takes or returns values")
        elif sid == 9:   # elements: MVP form (table 0, an i32 offset, function indexes)
            for _ in range(s.count(MAX_SEGMENTS)):
                if s.uleb() != 0:
                    raise WasmError("element segment form not MVP")
                if not m.tables:
                    raise WasmError("an element segment without a table")
                at = _constexpr(s, I32, 0)
                cnt = s.count(MAX_TABLE)
                if at + cnt > m.table_min:   # (wasm3 refuses it when it instantiates the module)
                    raise WasmError("an element segment past the table's initial size")
                for _k in range(cnt):
                    if s.uleb() >= len(m.funcs):
                        raise WasmError("an element segment names a function that doesn't exist")
        elif sid == 10:  # code
            nbodies = s.count(MAX_FUNCS)
            if not seen_func or nbodies != nfuncs:
                raise WasmError("code and function sections disagree")
            for i in range(nbodies):
                bs = s.uleb()
                if s.end - s.p < bs:
                    raise WasmError("function body past the section's end")
                _body(_R(raw, s.p, s.p + bs), m, m.nimports + i)
                s.p += bs
        elif sid == 11:  # data: MVP form (memory 0, an i32 offset, bytes)
            n = s.count(MAX_SEGMENTS)
            for _ in range(n):
                if s.uleb() != 0:
                    raise WasmError("data segment form not MVP (bulk memory)")
                at = _constexpr(s, I32, 0)
                ln = s.uleb()
                s.skip(ln)
                if not m.mems:
                    raise WasmError("data without a memory")
                if at + ln > m.mem_min * 65536:   # (wasm3 refuses it when it instantiates the module)
                    raise WasmError("a data segment past the memory's initial size")
        if s.p != s.end:
            raise WasmError("section size does not match its contents")
        r.p = s.end
    if nfuncs and nbodies != nfuncs:
        raise WasmError("functions without bodies")
    if enemy:
        for nm, (args, needed) in ENEMY_EXPORTS.items():
            e = exports.get(nm)
            if e is None and needed:
                raise WasmError("no exported function think(me i32, dt f64): the game calls it every frame")
            if e is not None and (e[0] != 0 or m.types[m.funcs[e[1]]] != _sig_types("v(%s)" % args)):
                raise WasmError("export %s: it must be a function %s" % (nm, _fmt(*_sig_types("v(%s)" % args))))
        return None
    init = exports.get("hod_init")
    if init is not None and (init[0] != 0 or m.types[m.funcs[init[1]]] != ((), ())):
        raise WasmError("hod_init must be a function that takes and returns nothing")
    return None
