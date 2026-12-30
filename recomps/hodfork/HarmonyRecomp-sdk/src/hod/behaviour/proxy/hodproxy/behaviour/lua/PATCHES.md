# Lua 5.4.9 for the HoD behaviour engine

Lua 5.4.9 (MIT licence, see the notice in lua.h), from https://www.lua.org/ftp/lua-5.4.9.tar.gz
(sha256 2335b6c582a52654f94612bf10d2f4672805d05329aa6568b1d8cd9e5c6fb8e6), with the patches below,
made by work/behaviour_dev/lua_patch/apply.py (exact replacements; every changed line carries `HoD`).
Left out: lua.c, luac.c, linit.c and the io, os, package, debug and coroutine libraries (spec v0.2 §7).
Added: lbh.h / lbh.c (the engine's charge hook and the hook-count accessor).

| File | Patch |
| --- | --- |
| lgc.c | weak tables removed: the collector treats every table as strong (v0.13) |
| lparser.c | the '<close>' attribute is refused by the parser (v0.13/v0.14) |
| lvm.c | OP_TBC raises (second guard behind the parser; luaF_newtbcupval itself is untouched: lauxlib's buffers use lua_toclose from C) |
| lvm.c | a generic for's closing value (its 4th value) must be nil or false: no script __close runs |
| lmem.c | no emergency collection: an allocation the engine refuses is final (v0.13/v0.14) |
| lbaselib.c | setmetatable refuses a metatable with any non-nil raw __gc (v0.14/v0.15) |
| llimits.h | LUAI_MAXCCALLS 64 (C calls and parser nesting, v0.13) |
| luaconf.h | LUAI_MAXSTACK 65536 slots (v0.12) |
| lvm.c | MAXTAGLOOP 16 (v0.12) |
| lstrlib.c | lstrlib MAXCCALLS 64 (pattern recursion, v0.13) |
| ldo.c | a __call chain is capped at 16 (as Lua 5.5, v0.12) |
| ldo.c | a __call chain is capped at 16 (as Lua 5.5, v0.12) |
| ldo.c | (cap, tail call) |
| ldo.c | (cap, call) |
| ldo.c | (lbh.h) |
| ldo.c | multi-result moves are charged per value (v0.12) |
| ltm.c | OP_VARARG is charged per value (v0.12) |
| ltm.c | (lbh.h) |
| lstring.c | every string is capped at 64 KB when created (v0.10) |
| lstring.c | (lbh.h) |
| lvm.c | concatenation: the 64 KB cap before the result is made (v0.10) |
| lvm.c | long-string comparisons charged per 16 bytes (v0.10) |
| lvm.c | (<=) |
| lvm.c | (==, long strings) |
| ltable.c | next/pairs charge the slots they scan (v0.13) |
| ltable.c | (lbh.h) |
| ltable.c | whole-number keys from 4096 on and floats are hashed with a salt, so that keys from another PC cannot be made to collide |
| ltable.c | (floats) |
| ltable.c | (their use) |
| ltable.c | (string.h) |
| lstate.c | (the salt is made with the first state) |
| lstate.c | (lbh.h) |
| lstrlib.c | (lbh.h) |
| lstrlib.c | string.sub charged by its result |
| lstrlib.c | string.reverse charged by length |
| lstrlib.c | string.lower charged by length |
| lstrlib.c | string.upper charged by length |
| lstrlib.c | string.rep: a result over 64 KB is refused before it is built; charged by length (v0.2 §7) |
| lstrlib.c | string.byte charged per value |
| lstrlib.c | string.char charged per value |
| lstrlib.c | pattern matching: a step counter charged to the budget (v0.10) |
| lstrlib.c | (steps in match) |
| lstrlib.c | (steps in max_expand) |
| lstrlib.c | (steps reset with the state) |
| lstrlib.c | plain find (lmemfind) charges per compared byte (v0.13) |
| lstrlib.c | (lmemfind call) |
| lstrlib.c | find/match: subject <= 4 KB, pattern <= 128 chars (v0.2 §7) |
| lstrlib.c | gmatch: the same limits |
| lstrlib.c | gsub: the same limits |
| lstrlib.c | format: output <= 4 KB; charged by the format's length (v0.2 §7) |
| lstrlib.c | (format: the last item) |
| lstrlib.c | pack charges per format item and byte (v0.13) |
| lstrlib.c | unpack charges per format item and byte (v0.13) |
| lstrlib.c | string.dump removed (v0.2 §7) |
| ltablib.c | (lbh.h) |
| ltablib.c | table.insert charged per shifted element (v0.10) |
| ltablib.c | table.remove charged per shifted element (v0.10) |
| ltablib.c | table.move charged per element (v0.10) |
| ltablib.c | (table.move backwards) |
| ltablib.c | table.concat charged per element (v0.12) |
| ltablib.c | table.unpack charged per value (v0.10) |
| ltablib.c | table.sort charged per partition length (v0.3 B) |
| ltablib.c | table.pack charged per value |
| lutf8lib.c | (lbh.h) |
| lutf8lib.c | utf8.len charged by length (v0.13) |
| lutf8lib.c | utf8.codepoint charged by length (v0.13) |
| lutf8lib.c | utf8.char charged per value (v0.13) |
| lutf8lib.c | utf8.offset charged by length (v0.13) |
| lutf8lib.c | utf8.codes charged per step (v0.13) |
| ldebug.c | an error raised inside the count hook (the engine's stop) calls no message handler: hooks are off there, so a script's xpcall handler would run without any limit |
| llex.c | numbers written in a script pass the engine's hook: in an enemy's script they are read as 32-bit floats (bh_enemyscript.h) |
| llex.c | (lbh.h) |
