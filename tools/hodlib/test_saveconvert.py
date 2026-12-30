"""Tests for saveconvert.py (T-recomp-fork-save-convert, T-recomp-fork-uuid-convert): round trips, chapters.json
import/export, the numbering (OHMT <-> numbers.json, OHIT mastery, the OHEQ/OHEN merge), refusals."""
import json
import os
import struct
import sys
import tempfile
import time

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
from hodlib import charsave, identity, itemslots, saveparts, saveremap  # noqa: E402
from hodlib import saveconvert as sc  # noqa: E402

FAILS = []


def ok(what, cond):
    if not cond:
        FAILS.append(what)
        print('FAIL ' + what)


U40 = '11111111-2222-4333-8444-555555555555'
U15 = '66666666-7777-4888-8999-aaaaaaaaaaaa'
U20 = '12121212-3434-4565-8787-909090909090'
UGONE = '99999999-0000-4000-8000-000000000001'


def entry(u, hs, cl):
    return {'uuid': u, 'high_score': [hs, -1], 'best_time': [600000, 1234], 'bgm': [1, 2, 3],
            'bgm_flags': [0, 1, 0], 'cleared': [cl, 0], 'music': None}


def set_rec(b, c, hs, best, cleared, bgm=(0, 0, 0), flags=(0, 0, 0)):
    for d in range(2):
        struct.pack_into('>i', b, sc.OFF_HISCORE + (c - 1) * 8 + d * 4, hs[d])
        struct.pack_into('>i', b, sc.OFF_BEST + (c - 1) * 8 + d * 4, best[d])
        b[sc.OFF_CLEARED + (c - 1) * 2 + d] = cleared[d]
    struct.pack_into('>3I', b, sc.OFF_BGM + c * 12, *bgm)
    b[sc.OFF_BGM_FLAGS + c * 3:sc.OFF_BGM_FLAGS + c * 3 + 3] = bytes(flags)


def main():
    sb = bytearray((i * 7) & 0xFF for i in range(sc.STOCK_SIZE))
    for c in range(sc.FIRST_MOD, 33):  # 12-32 start empty, 15 holds what the fork wrote there (= its CHUU entry)
        set_rec(sb, c, (-1, -1), (600000, 600000), (0, 0))
    set_rec(sb, 15, (15, -1), (600000, 1234), (0, 0), (1, 2, 3), (0, 1, 0))
    stock = bytes(sb)
    other = (b'NEWR', 3, 0, b'\x05\x05')
    chuu = (sc.CHUU, 1, 1, sc.encode_chuu([entry(U40, 4000, 1), entry(U15, 15, 0), entry(UGONE, 7, 1)]))
    osave = stock + sc.build_area([chuu, other])
    ok('area parses', sc.split_save(osave)[1] == [chuu, other])
    ok('CHUU codec', sc.decode_chuu(chuu[3])[0]['high_score'] == [4000, -1])
    for bad, why in ((osave[:-1], 'short'), (stock[:-1], 'short stock'), (stock + b'XHSV' + osave[sc.STOCK_SIZE + 4:],
                                                                         'magic')):
        try:
            sc.split_save(bad)
            ok('refused: ' + why, False)
        except sc.ConvertError:
            pass
    with tempfile.TemporaryDirectory() as d:
        content = os.path.join(d, 'content')
        ident = os.path.join(d, 'identity.txt')
        with open(ident, 'w') as f:
            f.write('# test\nchapter 40 %s Forty\nchapter 15 %s Fifteen\nitem 300 %s x\n' % (U40, U15, U40))
        save = os.path.join(d, 'savedata.dat')
        with open(save, 'wb') as f:
            f.write(osave)
        # a proxy chapters.json already holds a better time for 40 and a record for 50 (no UUID)
        cj = os.path.join(content, 'hodmods', '_chapters', 'XU', 'chapters.json')
        os.makedirs(os.path.dirname(cj))
        with open(cj, 'w') as f:
            f.write('{"format": 1, "xuid": "XU", "chapters": {"40": {"normal": {"cleared": false, "high_score": 10, '
                    '"best_time": 500}}, "50": {"hard": {"cleared": true, "high_score": 1, "best_time": 2}}}}')
        sc.to_stock(save, content, 'XU', ident)
        ok('to-stock writes the stock block', open(save, 'rb').read() == stock)
        ok('backup kept', any(n.startswith('savedata.dat.bak-') for n in os.listdir(d)))
        recs = sc.read_chapters_json(cj)
        ok('40 merged: cleared, best score, best time', recs[40] == {'cleared': [1, 0], 'high_score': [4000, 10],
                                                                    'best_time': [500, 1234]} or
           (recs[40]['cleared'][0] == 1 and recs[40]['high_score'][0] == 4000 and recs[40]['best_time'][0] == 500))
        ok('50 kept', recs[50]['cleared'][1] == 1)
        # back to OpenHoD: the kept chunks come back unchanged
        sc.to_openhod(save, content, 'XU', ident)
        back = open(save, 'rb').read()
        s1, ch1 = sc.split_save(back)
        es1 = {e['uuid']: e for e in sc.decode_chuu(ch1[0][3])}
        old = {e['uuid']: e for e in sc.decode_chuu(chuu[3])}
        ok('OpenHoD -> stock -> OpenHoD keeps every chunk', s1 == stock and ch1[1] == other
           and es1[U15] == old[U15] and es1[UGONE] == old[UGONE])
        ok('round trip: 40 merged with the chapters.json record', es1[U40]['high_score'] == [4000, -1]
           and es1[U40]['best_time'] == [500, 1234] and es1[U40]['bgm'] == [1, 2, 3])
        # stock -> OpenHoD with no kept chunks: chapters.json records with a UUID become CHUU entries
        with open(save, 'wb') as f:
            f.write(stock)
        left = [n for n in os.listdir(os.path.dirname(cj)) if '.used-' in n]
        ok('import: chapters.json set aside, only the record nobody names stays', list(sc.read_chapters_json(cj)) == [50] and bool(left))
        os.replace(os.path.join(os.path.dirname(cj), sorted(left)[-1]), cj)
        sc.to_openhod(save, content, 'XU', ident)
        s2, ch2 = sc.split_save(open(save, 'rb').read())
        es = {e['uuid']: e for e in sc.decode_chuu(ch2[0][3])}
        ok('import: only chapters with a UUID (15 from the stock block, 40 from chapters.json)',
           sorted(es) == sorted([U15, U40]))
        ok('import: the merged record', es[U40]['high_score'][0] == 4000 and es[U40]['cleared'][0] == 1)
        # a stock save with nothing to add stays byte-identical, and an OpenHoD save given to to-openhod is refused
        d2 = os.path.join(d, 'empty')
        noids = os.path.join(d, 'identity_empty.txt')
        open(noids, 'w').close()
        for bad_ident in (None, os.path.join(d, 'no_such_identity.txt')):  # to-openhod without one: refused
            with open(save, 'wb') as f:
                f.write(stock)
            try:
                sc.to_openhod(save, d2, 'XU', bad_ident)
                ok('to-openhod without an identity file refused: %s' % bad_ident, False)
            except sc.ConvertError:
                ok('nothing written without an identity file', open(save, 'rb').read() == stock)
        with open(save, 'wb') as f:
            f.write(stock)
        sc.to_openhod(save, d2, 'XU', noids)
        ok('nothing to add: unchanged', open(save, 'rb').read() == stock)
        with open(save, 'wb') as f:
            f.write(osave)
        try:
            sc.to_openhod(save, d2, 'XU', noids)
            ok('to-openhod on an OpenHoD save refused', False)
        except sc.ConvertError:
            ok('nothing written on a refusal', open(save, 'rb').read() == osave)
        # a stock save with progress on mod chapter 20 (12-32): it goes into CHUU, BGM picks included
        with open(ident, 'a') as f:
            f.write('chapter 20 %s Twenty\n' % U20)
        sb20 = bytearray(stock)
        set_rec(sb20, 20, (900, -1), (4321, 600000), (1, 0), (7, 8, 9), (1, 0, 1))
        with open(save, 'wb') as f:
            f.write(bytes(sb20))
        sc.to_openhod(save, d2, 'XU', ident)
        es = sc.decode_chuu(sc.split_save(open(save, 'rb').read())[1][0][3])
        e20 = [e for e in es if e['uuid'] == U20]
        ok('12-32: stock record into CHUU', len(e20) == 1 and e20[0]['high_score'] == [900, -1]
           and e20[0]['cleared'] == [1, 0] and e20[0]['bgm'] == [7, 8, 9] and e20[0]['bgm_flags'] == [1, 0, 1])
        ok('12-32: empty chapters not added', all(e['uuid'] in (U15, U20) for e in es))
        # a kept CHUU entry and newer stock-route progress (hard clear of 40, a better 15 score): merged
        with open(save, 'wb') as f:
            f.write(osave)
        sc.to_stock(save, content, 'XU', ident)
        with open(cj, 'w') as f:
            f.write('{"format": 1, "xuid": "XU", "chapters": {"40": {"hard": {"cleared": true, "high_score": 99, '
                    '"best_time": 77}}}}')
        sb15 = bytearray(open(save, 'rb').read())
        set_rec(sb15, 15, (5000, -1), (600000, 1234), (1, 0), (1, 2, 3), (0, 1, 0))
        with open(save, 'wb') as f:
            f.write(bytes(sb15))
        sc.to_openhod(save, content, 'XU', ident)
        es = {e['uuid']: e for e in sc.decode_chuu(sc.split_save(open(save, 'rb').read())[1][0][3])}
        ok('merge: 40 keeps its normal clear and gets the hard clear', es[U40]['cleared'] == [1, 1]
           and es[U40]['high_score'] == [4000, 99] and es[U40]['best_time'] == [600000, 77])
        ok('merge: 15 gets the stock-route score and clear', es[U15]['high_score'][0] == 5000
           and es[U15]['cleared'][0] == 1)
        ok('merge: the dormant entry stays', UGONE in es)
    numbering_tests()
    test_old_records()
    test_old_route_places()
    test_with_items()
    test_small_leftovers()
    print('test_saveconvert: %s' % ('PASS' if not FAILS else '%d FAILED' % len(FAILS)))
    return 1 if FAILS else 0


UG = 'a1a1a1a1-0000-4000-8000-000000000001'    # a mod glyph
UG2 = 'a1a1a1a1-0000-4000-8000-000000000002'   # a mod glyph equipped in an extra slot
UOFF = 'a1a1a1a1-0000-4000-8000-000000000003'  # a mod item that is off (dormant)
UE = 'b2b2b2b2-0000-4000-8000-000000000001'    # a mod enemy record
UC = 'c3c3c3c3-0000-4000-8000-000000000001'    # a mod character on proxy seat 12
UCH = 'd4d4d4d4-0000-4000-8000-000000000001'   # a mod chapter at 20


def chunk_map(b):
    return {t: (v, d) for t, v, _f, d in sc.split_save(b)[1]}


def word(b, c, idx):
    return struct.unpack_from('>I', b, sc.OFF_MASTERY + (c - 1) * sc.MASTERY_ROW + idx * 4)[0]


def set_word(b, c, idx, v):
    struct.pack_into('>I', b, sc.OFF_MASTERY + (c - 1) * sc.MASTERY_ROW + idx * 4, v)


def numbering_tests():
    gk = itemslots.KINDS['glyph']
    gi = gk.official             # the first mod glyph index
    gid = gk.base + gi
    shanoa = sc.official_uuid('character', 6)
    sb = bytearray(sc.STOCK_SIZE)
    for c in range(sc.FIRST_MOD, 33):
        set_rec(sb, c, (-1, -1), (600000, 600000), (0, 0))
    set_rec(sb, 20, (800, -1), (4000, 600000), (1, 0), (4, 5, 6), (1, 1, 0))
    sb[sc.OFF_INVENTORY + gid] = 0x13
    set_word(sb, 6, gi, 500)                       # Shanoa (a known glyph user)
    set_word(sb, 12, gi, 77)                       # the mod character on seat 12, a glyph equipped (a user)
    struct.pack_into('>I', sb, sc.OFF_EQUIP + 11 * sc.EQUIP_ROW + 3 * 4, gid)
    struct.pack_into('>I', sb, sc.OFF_KILLS + 200 * 4, 9)
    sb[sc.OFF_LAST_CHAPTER], sb[sc.OFF_SELECTED] = 20, 12
    stock = bytes(sb)
    numbers = {'glyph': {UG: gi}, 'enemy_record': {UE: 200}, 'chapter': {UCH: 20}, 'character': {UC: 12}}
    with tempfile.TemporaryDirectory() as d:
        content = os.path.join(d, 'content')
        save = os.path.join(d, 'savedata.dat')
        ident = os.path.join(d, 'identity.txt')
        open(ident, 'w').close()
        np = sc.numbers_path(content, 'XU')

        def put(b, nums=None):
            with open(save, 'wb') as f:
                f.write(b)
            if nums is not None:
                saveremap.write_snapshot(np, nums, saveremap.sha256(b))

        # stock -> OpenHoD with numbers.json: OHMT from it, OHIT with the byte and the stock words' mastery
        put(stock, numbers)
        rep = sc.to_openhod(save, content, 'XU', ident)
        out = open(save, 'rb').read()
        ch = chunk_map(out)
        kept = bytearray(stock)
        set_word(kept, 6, gi, 0)   # (in OHIT by name now: test_small_leftovers)
        ok('numbering: the stock block unchanged but for the mastery word OHIT has', out[:sc.STOCK_SIZE] == bytes(kept))
        m = sc.decode_ohmt(ch[sc.OHMT][1])
        ok('numbering: OHMT numbers', sorted(m['numbers']) == sorted([
            (sc.KIND_ITEM, gid, UG), (sc.KIND_ENEMY, 200, UE), (sc.KIND_CHAPTER, 20, UCH),
            (sc.KIND_CHARACTER, 12, UC)]))
        ok('numbering: OHMT last chapter and selected character', m['last_chapter'] == UCH
           and m['selected_character'] == UC)
        it = sc.decode_ohit(ch[sc.OHIT][1])
        ok('numbering: OHIT byte and mastery by character UUID', len(it) == 1 and it[0]['uuid'] == UG
           and it[0]['byte'] == 0x13 and sorted(it[0]['mastery']) == sorted([(shanoa, 500), (UC, 77)]))
        cr = saveparts._dec_ohcr(ch[sc.OHCR][1], 1)
        rows = bytearray(charsave.read_rows(stock, 12))
        struct.pack_into('>I', rows, 12, 0)
        ok('numbering: OHCR: the character of seat 12 by its UUID: its rows, the glyph it wears and its mastery', len(cr) == 1
           and cr[0]['char'] == UC and cr[0]['equips'] == [(3, UG)] and cr[0]['mastery'] == [(UG, 77)] and cr[0]['rows'] == bytes(rows))
        ok('numbering: OHCR is not required (an older game keeps it)',
           [f for t, _v, f, _d in sc.split_save(out)[1] if t == sc.OHCR] == [0])
        nums = sc.numbers_to_ohmt(numbers)
        more = bytearray(stock)
        more[0x2628 + 13] = 1   # (something in the rows of seat 14, whom the numbering doesn't name)
        cr, n = sc.seat_characters(bytes(more), nums)
        ok('seats: one nobody is named for goes under its seat UUID', n == 1 and
           sorted(e['char'] for e in saveparts._dec_ohcr(cr, 1)) == sorted([UC, saveparts.seat_uuid(14)]))
        ok('seats: a character a kept OHCR has is left as it is', sc.seat_characters(stock, nums, ch[sc.OHCR][1]) == (None, 0))
        ok('seats: a kept OHCR that can\'t be read is left alone', sc.seat_characters(stock, nums, b'\1\2') == (None, 0))
        cr, n = sc.seat_characters(bytes(more), [(sc.KIND_ITEM, gid, UG)])
        cr = {e['char']: e for e in saveparts._dec_ohcr(cr, 1)}
        ok('seats: none named: each under its seat UUID, its mastery of a mod\'s item by name (the game would lose it)', n == 0 and
           set(cr) == {saveparts.seat_uuid(12), saveparts.seat_uuid(14)} and cr[saveparts.seat_uuid(12)]['mastery'] == [(UG, 77)])
        ok('seats: none in use, or a kept OHCR: nothing', sc.seat_characters(bytes(sc.STOCK_SIZE), []) == (None, 0) and
           sc.seat_characters(bytes(more), [], ch[sc.OHCR][1]) == (None, 0))
        # an old save without a record of who sat where: the player says whose the progress is
        bare = {k: v for k, v in numbers.items() if k != 'character'}
        played = bytearray(stock)
        charsave.write_rows(played, 14, struct.pack('>II', 0x33 + 200, 0) + bytes(52) + struct.pack('>I', 7500) + bytes(charsave.ROW_SIZE - 64))
        played[sc.OFF_INVENTORY + 0x33 + 200] = 0x23   # (a weapon at a number nobody names: the character's own)
        lost, rep = sc.plan_to_openhod(bytes(played), [], {20: UCH}, {}, bare)
        ok('unnamed: the player is told, and where to say whose it is', [t for t in rep if t.startswith(sc.WARNING) and '2 mod characters' in t and 'Characters from an old save' in t])
        seats = {s['seat']: s for s in sc.unnamed_seats(lost)}
        ok('unnamed: listed with play time and what is worn', set(seats) == {12, 14} and seats[14]['seconds'] == 7500 and seats[14]['items'] == [0x33 + 200] and UG in seats[12]['items'])
        got = sc.give_character(lost, 12, UC)
        P = saveparts.Parts
        by = lambda b: {e['char']: e for e in P(b).of(sc.OHCR)}   # noqa: E731
        s12, s14 = saveparts.seat_uuid(12), saveparts.seat_uuid(14)
        named = next(e for e in saveparts._dec_ohcr(ch[sc.OHCR][1], 1))
        ok('unnamed: given: the character has the same as with the record', by(got)[UC] == named and set(by(got)) == {UC, s14} and got[:sc.STOCK_SIZE] == lost[:sc.STOCK_SIZE])
        ok('unnamed: given: the other chunks as before', [c for c in P(got).chunks if c[0] != sc.OHCR] == [c for c in P(lost).chunks if c[0] != sc.OHCR])
        fresh = dict(sc._row_entry(UC, bytes(60) + struct.pack('>I', 9) + bytes(charsave.ROW_SIZE - 64), {}))
        p = P(lost)
        p.of(sc.OHCR).append(fresh)
        since = p.build()
        got = sc.give_character(since, 12, UC)
        ok('unnamed: a character played since: the two change places', by(got)[UC] == named and by(got)[s12]['rows'] == fresh['rows'])
        ok('unnamed: given again: as before', by(sc.give_character(got, 12, UC)) == by(since))
        nochunk = P(lost)
        nochunk.chunks = [c for c in nochunk.chunks if c[0] != sc.OHCR]
        ok('unnamed: a save whose seats are in the block alone: the same', by(sc.give_character(nochunk.build(), 12, UC)) == by(sc.give_character(lost, 12, UC)))
        own = sc._lib()[0].host_item(UC, 0)
        got = sc.give_character(lost, 14, UC, True)
        items = {e['item']: e['byte'] for e in P(got).of(sc.OHIT)}
        ok('unnamed: its own weapon comes along by name, with its copies', by(got)[UC]['equips'] == [(0, own)] and by(got)[UC]['rows'][:4] == bytes(4) and items.get(own) == 0x23)
        p = P(lost)   # (its own weapon has a number in this save: the one in its hand is another's)
        next(c for c in p.chunks if c[0] == sc.OHMT)[3] = sc.encode_ohmt({'numbers': [(k, n, u) for (_k, n), u in p.numbers.items() for k in [sc.KIND_ITEM] if _k == 'item'] + [(sc.KIND_ITEM, 0x33 + 210, own)]})
        ok('unnamed: an unknown weapon stays one when its own is known', by(sc.give_character(p.build(), 14, UC, True))[UC]['equips'] == [])
        ok('unnamed: one without a weapon table of its own: the number stays', by(sc.give_character(lost, 14, UC))[UC]['equips'] == [])
        for what, args in (('a seat with nothing', (13, UC)), ('the game\'s own character', (12, shanoa)), ('a seat\'s UUID', (12, s14))):
            try:
                sc.give_character(lost, *args)
                ok('unnamed: refused: ' + what, False)
            except sc.ConvertError:
                ok('unnamed: refused: ' + what, True)
        ok('numbering: chapter 20 from numbers.json into CHUU', [e['uuid'] for e in sc.decode_chuu(ch[sc.CHUU][1])]
           == [UCH])
        ok('numbering: numbers.json set aside', not os.path.exists(np)
           and any(n.startswith('numbers.json.used-') for n in os.listdir(os.path.dirname(np))))
        ok('numbering: report names OHMT', any('OHMT' in r for r in rep))
        ok('numbering: OHMT codec round trip', sc.decode_ohmt(sc.encode_ohmt(m)) == m)
        # OpenHoD -> stock: byte-identical stock block, numbers.json back from OHMT
        sc.to_stock(save, content, 'XU', ident)
        ok('numbering: stock -> OpenHoD -> stock byte-identical', open(save, 'rb').read() == stock)
        snap = saveremap.load_snapshot(np)
        ok('numbering: numbers.json from OHMT', snap and snap['numbers'] == numbers
           and snap['save_sha256'] == saveremap.sha256(stock))
        # the proxy route renumbers (glyph gi -> gi + 1, record 200 -> 201 with newer kills) and plays on;
        # back to OpenHoD: each entry lands on its UUID, the kept chunks are merged
        sb2 = bytearray(stock)
        sb2[sc.OFF_INVENTORY + gid], sb2[sc.OFF_INVENTORY + gid + 1] = 0, 0x23
        set_word(sb2, 6, gi, 0)
        set_word(sb2, 6, gi + 1, 650)
        set_word(sb2, 12, gi, 0)
        set_word(sb2, 12, gi + 1, 80)
        struct.pack_into('>I', sb2, sc.OFF_EQUIP + 11 * sc.EQUIP_ROW + 3 * 4, gid + 1)
        struct.pack_into('>I', sb2, sc.OFF_KILLS + 200 * 4, 0)
        struct.pack_into('>I', sb2, sc.OFF_KILLS + 201 * 4, 11)
        renum = {'glyph': {UG: gi + 1}, 'enemy_record': {UE: 201}, 'chapter': {UCH: 20}, 'character': {UC: 12}}
        put(bytes(sb2), renum)
        sc.to_openhod(save, content, 'XU', ident)
        ch = chunk_map(open(save, 'rb').read())
        m = sc.decode_ohmt(ch[sc.OHMT][1])
        ok('renumbered: OHMT has the new numbers', (sc.KIND_ITEM, gid + 1, UG) in m['numbers']
           and (sc.KIND_ENEMY, 201, UE) in m['numbers'])
        it = sc.decode_ohit(ch[sc.OHIT][1])
        ok('renumbered: OHIT from the new number', len(it) == 1 and it[0]['byte'] == 0x23
           and sorted(it[0]['mastery']) == sorted([(shanoa, 650), (UC, 80)]))

        # an OpenHoD save with OHEN / OHEQ / a dormant OHIT entry / another character's mastery (no row)
        UFAR = 'e5e5e5e5-0000-4000-8000-000000000001'
        nums = sc.numbers_to_ohmt(numbers)
        ohit = (sc.encode_ohit_entry(UG, 0x13, [(shanoa, 700), (UFAR, 5)]) + sc.encode_ohit_entry(UOFF, 0x11, []))
        ohen = (sc._ub(UE) + struct.pack('>III', 5, 1, 99) + sc._ub(sc.official_uuid('enemy', 3))
                + struct.pack('>III', 3, 1, 1))
        oheq = b''.join(sc._ub(cu) + struct.pack('>HH', slot, 0) + sc._ub(iu)
                        for cu, slot, iu in ((UC, 3, UG), (UC, 20, UG2), (shanoa, 4, UOFF)))
        area = sc.build_area([(sc.OHMT, 1, 1, sc.encode_ohmt({'numbers': nums})), (sc.OHIT, 1, 1, ohit),
                              (sc.OHEQ, 2, 1, oheq), (sc.OHEN, 1, 1, ohen), (b'OHCR', 1, 1, b'\1\2')])
        osave = stock + area
        for n in os.listdir(os.path.dirname(np)):
            os.remove(os.path.join(os.path.dirname(np), n))
        for root, _ds, fs in os.walk(os.path.join(content, 'hodmods', '_save_ext')):
            for n in fs:
                os.remove(os.path.join(root, n))
        put(osave)
        sc.to_stock(save, content, 'XU', ident)
        back = open(save, 'rb').read()
        ok('to-stock: OHIT mastery into the stock word (the larger)', word(back, 6, gi) == 700
           and word(back, 12, gi) == 77)
        ok('to-stock: only the mastery words change', bytes(back[:sc.OFF_MASTERY]) == stock[:sc.OFF_MASTERY])
        ok('to-stock: numbers.json', saveremap.load_snapshot(np)['numbers'] == numbers)
        # proxy play: 2 more kills (5 -> 9 in the stock array already), seat 12's slot 3 still holds the glyph
        put(back)
        sc.to_openhod(save, content, 'XU', ident)
        ch = chunk_map(open(save, 'rb').read())
        en = ch[sc.OHEN][1]
        ok('merge: OHEN mod kills take the larger count', struct.unpack_from('>I', en, 16)[0] == 9
           and struct.unpack_from('>I', en, 28 + 16)[0] == 3)
        eq = sc.decode_oheq(ch[sc.OHEQ][1], ch[sc.OHEQ][0])
        ok('merge: OHEQ: the slot the stock block holds dropped, the others kept',
           sorted((cu, sl) for cu, sl, _i, _r in eq) == sorted([(UC, 20), (shanoa, 4)]))
        it = {e['uuid']: e for e in sc.decode_ohit(ch[sc.OHIT][1])}
        ok('merge: OHIT: stock values win, other characters kept, dormant entry kept',
           sorted(it[UG]['mastery']) == sorted([(shanoa, 700), (UC, 77), (UFAR, 5)]) and UOFF in it
           and it[UOFF]['byte'] == 0x11)
        ok('merge: unknown chunk kept', ch.get(b'OHCR') == (1, b'\1\2'))
        # no numbers.json: the kept OHMT is left out, the report says the bytes could not be matched
        sc.to_stock(save, content, 'XU', ident)
        os.remove(np)
        rep = sc.to_openhod(save, content, 'XU', ident)
        ch = chunk_map(open(save, 'rb').read())
        ok('no numbers.json: no OHMT', sc.OHMT not in ch and sc.NO_NUMBERS in rep)
        # a level the save's own numbers have at 20, at 93 by now: its records are in the block, not at 93, where the next level would get them
        rec = {'uuid': UCH, 'high_score': [900, 7], 'best_time': [3000, 600000], 'bgm': [9, 8, 7], 'bgm_flags': [1, 0, 1], 'cleared': [1, 1], 'music': None}
        put(stock + sc.build_area([(sc.OHMT, 1, 1, sc.encode_ohmt({'numbers': nums})), (sc.CHUU, 1, 1, sc.encode_chuu([rec, entry(U40, 4000, 1)]))]))
        with open(ident, 'w') as f:
            f.write('chapter 93 %s Moved\nchapter 40 %s Forty\n' % (UCH, U40))
        sc.to_stock(save, content, 'XU', ident)
        want = bytearray(stock)
        set_rec(want, 20, rec['high_score'], rec['best_time'], rec['cleared'], rec['bgm'], rec['bgm_flags'])
        ok('to-stock: a level whose number changed: OpenHoD\'s record of it at the number the save names', open(save, 'rb').read() == bytes(want))
        ok('to-stock: and at no other', sorted(sc.read_chapters_json(sc.paths(content, 'XU')[1])) == [40]
           and saveremap.load_snapshot(np)['numbers']['chapter'] == {UCH: 20, U40: 40})
        # the game itself took an old save over: its records from 33 on are only beside it, by the numbers of that time
        cj = sc.paths(content, 'XU')[1]

        def beside(chapters, recs, lines):
            if os.path.isfile(sc.paths(content, 'XU')[0]):   # (what the tests before kept aside)
                os.remove(sc.paths(content, 'XU')[0])
            put(stock + sc.build_area([(sc.OHMT, 1, 1, sc.encode_ohmt({'numbers': nums}))]), {'chapter': chapters})
            with open(cj, 'w', encoding='utf-8') as f:
                f.write(sc.chapters_json_text('XU', {n: {'cleared': [1, 0], 'high_score': [hs, -1], 'best_time': [5, 600000]} for n, hs in recs.items()}))
            with open(ident, 'w') as f:
                f.write(''.join('chapter %d %s x\n' % e for e in lines))

        def after():
            at = saveremap.load_snapshot(np)['numbers']['chapter']
            return {next(u for u, x in at.items() if x == n): r['high_score'][0] for n, r in sc.read_chapters_json(cj).items()}
        beside({U15: 45, U20: 50}, {45: 11, 50: 22}, [(120, U15), (50, U20)])
        sc.to_stock(save, content, 'XU', ident)
        aside = {e['uuid']: e['high_score'][0] for t, _v, _f, x in sc.parse_chunk_list(open(sc.paths(content, 'XU')[0], 'rb').read()) if t == sc.CHUU
                 for e in sc.decode_chuu(x)}
        ok('taken over: a level at a number past 99 now keeps its records for OpenHoD, and the others theirs (%s, %s)' % (after(), aside), after() == {U20: 22} and aside == {U15: 11, U20: 22})
        beside({U15: 45, U20: 50}, {45: 11, 50: 22}, [(45, U20)])
        sc.to_stock(save, content, 'XU', ident)
        sc.to_openhod(save, content, 'XU', ident)
        got = {e['uuid']: e['high_score'][0] for e in sc.decode_chuu(chunk_map(open(save, 'rb').read())[sc.CHUU][1])}
        ok('taken over: a level taken out doesn\'t give its records to the one at its number (%s)' % got, got == {U15: 11, U20: 22, UCH: 800})
        # a seat nobody is named for keeps its rows, and a record that can't be set aside keeps what goes with it
        who = saveparts.seat_uuid(13)
        row = bytes(60) + struct.pack('>I', 500) + bytes(charsave.ROW_SIZE - 64)
        one = bytes(sc.STOCK_SIZE) + sc.build_area([(sc.OHCR, 1, 0, saveparts._enc_ohcr([sc._row_entry(who, row, {})], 1))])
        ok('taken over: a seat nobody is named for keeps its rows', [e['char'] for e in saveparts.Parts(sc.add_kept(one, [], {}, (), {13: who})).of(sc.OHCR)] == [who])
        beside({U15: 45}, {45: 11}, [(46, U15)])
        real = saveremap._move_aside

        def refuse(p, to, tries=10):
            if p == np:
                raise OSError('held')
            return real(p, to, tries)
        saveremap._move_aside = refuse
        try:
            sc.finish_taken_over(save, content, 'XU', ident)
        finally:
            saveremap._move_aside = real
        ok('taken over: with the record held, what goes with it stays', os.path.isfile(np) and 45 in sc.read_chapters_json(cj))
        sc.finish_taken_over(save, content, 'XU', ident)
        got = {e['uuid']: e['high_score'][0] for e in sc.decode_chuu(chunk_map(open(save, 'rb').read())[sc.CHUU][1])}
        ok('taken over: the next start finishes it (%s)' % got, got == {U15: 11} and not os.path.isfile(np) and not os.path.isfile(cj))
        # the mastery of mods' items: the exe starts them again, the old words are in the block (Shanoa) and in the seat's rows
        idx = itemslots.KINDS['glyph'].official
        old = bytearray(stock)
        charsave.write_rows(old, 12, bytes(charsave.ROW_SIZE))
        struct.pack_into('>I', old, sc.OFF_EQUIP + 11 * sc.EQUIP_ROW + 12, itemslots.value('glyph', idx, 'id'))
        set_word(old, 6, idx, 5000)
        set_word(old, 12, idx, 4000)
        shanoa, nums2 = sc.official_uuid('character', 6), {'glyph': {UG: idx}, 'character': {UC: 12}}
        for what, chunks2, kept2, want2 in (
                ('nothing won since', [], [], (5000, 4000)),
                ('a little won since', [(sc.OHIT, 1, 1, sc.encode_ohit_entry(UG, 0x13, [(shanoa, 12)]))], [], (5000, 4000)),
                ('more kept aside', [(sc.OHIT, 1, 1, sc.encode_ohit_entry(UG, 0x13, [(shanoa, 12)]))],
                 [(sc.OHIT, 1, 1, sc.encode_ohit_entry(UG, 0x13, [(shanoa, 6000)])),
                  (sc.OHCR, 1, 0, saveparts._enc_ohcr([dict(sc._row_entry(UC, bytes(charsave.ROW_SIZE), {}), mastery=[(UG, 3900), (UG2, 70)])], 1))], (6000, 4000))):
            put(bytes(old) + sc.build_area(chunks2), nums2)
            ext = sc.paths(content, 'XU')[0]
            if kept2:
                with open(ext, 'wb') as f:
                    f.write(sc.chunks_bytes(kept2))
            elif os.path.isfile(ext):
                os.remove(ext)
            sc.finish_taken_over(save, content, 'XU', ident)
            p = saveparts.Parts(open(save, 'rb').read())
            got = (dict(next((e['mastery'] for e in p.of(sc.OHIT) if e['item'] == UG), [])).get(shanoa),
                   dict(next((e['mastery'] for e in p.of(sc.OHCR) if e['char'] == UC), [])))
            ok('taken over: mastery, %s (%s)' % (what, got), (got[0], got[1].get(UG)) == want2 and (not kept2 or got[1].get(UG2) == 70))
        # both a seat's rows and an own entry, the own one played longer: the seat's mastery isn't lost with it
        both = [dict(sc._row_entry(saveparts.seat_uuid(12), charsave.read_rows(bytes(old), 12), {}), equips=[(3, UG)]),
                sc._row_entry(UC, bytes(60) + struct.pack('>I', 9999) + bytes(charsave.ROW_SIZE - 64), {})]
        put(bytes(old) + sc.build_area([(sc.OHCR, 1, 0, saveparts._enc_ohcr(both, 1))]), nums2)
        sc.finish_taken_over(save, content, 'XU', ident)
        got = saveparts.Parts(open(save, 'rb').read()).of(sc.OHCR)
        ok('taken over: the mastery of a seat, whichever life stays', [(e['char'], dict(e['mastery'])) for e in got] == [(UC, {UG: 4000})])

        # "to stock" right after it, the item at another number now: the old game's seat wears it at that one
        now_at = itemslots.value('glyph', idx + 5, 'id')
        put(bytes(old) + sc.build_area([(sc.OHMT, 1, 1, sc.encode_ohmt({'numbers': [(sc.KIND_ITEM, now_at, UG)]}))]), nums2)
        sc.to_stock(save, content, 'XU', ident)
        row, w = charsave.read_rows(open(save, 'rb').read(), 12), sc.ROW_MASTERY + 4 * idx
        got = struct.unpack_from('>I', row, 12)[0], struct.unpack_from('>I', row, w)[0], struct.unpack_from('>I', row, w + 20)[0]
        ok('taken over, then to-stock: what a seat wears and its mastery are at the number of now (%s)' % (got,),
           got == (now_at, 0, 4000) and saveremap.load_snapshot(np)['numbers']['glyph'][UG] == idx + 5)
        # the same, played in OpenHoD in between: the block's row is the old life, and another item is at the old number now
        longer = [dict(sc._row_entry(UC, bytes(60) + struct.pack('>I', 9999) + bytes(charsave.ROW_SIZE - 64), {}), equips=[(3, UG)])]
        put(bytes(old) + sc.build_area([(sc.OHMT, 1, 1, sc.encode_ohmt({'numbers': [(sc.KIND_ITEM, now_at, UG), (sc.KIND_ITEM, itemslots.value('glyph', idx, 'id'), UG2)]})),
                                        (sc.OHCR, 1, 0, saveparts._enc_ohcr(longer, 1))]), nums2)
        sc.to_stock(save, content, 'XU', ident)
        row = charsave.read_rows(open(save, 'rb').read(), 12)
        got = struct.unpack_from('>I', row, 12)[0], struct.unpack_from('>I', row, sc.ROW_PLAY_TIME)[0]
        ok('taken over, played, then to-stock: the seat has the newer life (%s)' % (got,), got == (now_at, 9999))
        # done twice (the PC goes off before the record is set aside), with every number moved by one: nothing goes to the next item
        near = {'glyph': {UG: idx, UG2: idx + 1}, 'character': {UC: 12}}
        put(bytes(old) + sc.build_area([(sc.OHMT, 1, 1, sc.encode_ohmt({'numbers': [(sc.KIND_ITEM, itemslots.value('glyph', idx + 1 + k, 'id'), u) for k, u in enumerate((UG, UG2))]}))]), near)
        out1 = sc.taken_over(open(save, 'rb').read(), np, os.path.join(d, 'none'), os.path.join(d, 'none2'), {})[0]
        put(out1, near)
        out2 = sc.taken_over(out1, np, os.path.join(d, 'none'), os.path.join(d, 'none2'), {})[0]
        got = [dict(e['mastery']) for e in saveparts.Parts(out2).of(sc.OHCR)]
        ok('taken over twice, numbers one further: the same (%s)' % got, out1 == out2 and got == [{UG: 4000}])
        # and the old game's longer life of a character keeps the mastery the kept one had
        kept = saveparts._enc_ohcr([dict(sc._row_entry(UC, bytes(60) + struct.pack('>I', 5) + bytes(charsave.ROW_SIZE - 64), {}), mastery=[(UG, 77), (UG2, 9)])], 1)
        block = bytearray(sc.STOCK_SIZE)
        charsave.write_rows(block, 12, bytes(60) + struct.pack('>I', 50) + bytes(charsave.ROW_SIZE - 64))
        got = saveparts._dec_ohcr(sc.seat_characters(bytes(block), sc.numbers_to_ohmt(nums2), kept)[0], 1)
        ok('seats: the longer life keeps the mastery of the other', [(e['char'], dict(e['mastery'])) for e in got] == [(UC, {UG: 77, UG2: 9})])

        # a level played at its number in the block since, and an older entry of it kept aside: the better of the two
        lone = bytearray(sc.STOCK_SIZE)
        saveremap._put_level(lone, 14, {'cleared': [1, 0], 'high_score': [900, -1], 'best_time': [7000, 600000]})
        lone = bytes(lone) + sc.build_area([(sc.OHMT, 1, 1, sc.encode_ohmt({'numbers': [(sc.KIND_CHAPTER, 14, UCH)]}))])
        aside = [(sc.CHUU, 1, 1, sc.encode_chuu([{'uuid': UCH, 'cleared': [0, 1], 'high_score': [800, 5], 'best_time': [6000, 600000], 'bgm': [0, 0, 0], 'bgm_flags': [0, 0, 0], 'music': None}]))]
        got = sc.decode_chuu(chunk_map(sc.add_kept(lone, aside, {}))[sc.CHUU][1])
        ok('kept aside: a level the save has in its block alone', [(e['uuid'], list(e['cleared']), list(e['high_score']), e['best_time'][0]) for e in got] == [(UCH, [1, 1], [900, 5], 6000)])

        # OpenHoD read the record, then the character was played at its seat with the mod off: what the game took off is worn again
        seat = dict(sc._row_entry(saveparts.seat_uuid(12), struct.pack('>I', 172) + bytes(8) + struct.pack('>I', 0x40) + bytes(44) + struct.pack('>I', 500) + bytes(charsave.ROW_SIZE - 64), {}))
        mine = dict(sc._row_entry(UC, bytes(60) + struct.pack('>I', 400) + bytes(charsave.ROW_SIZE - 64), {}), equips=[(0, UG), (3, UG2), (13, UG)])
        for mark, want in ((True, {0: UG, 13: UG}), (False, {})):
            both = bytes(sc.STOCK_SIZE) + sc.build_area([(sc.OHCR, 1, 0, saveparts._enc_ohcr([seat, mine], 1))] + ([(sc.OHRN, 1, 0, b'')] if mark else []))
            got = saveparts.Parts(sc.add_kept(both, [], {}, (), {12: UC})).of(sc.OHCR)
            ok('read by its record, played at the seat: worn again (%s)' % mark, [e['char'] for e in got] == [UC] and dict(got[0]['equips']) == want
               and struct.unpack_from('>4I', got[0]['rows']) == (0 if mark else 172, 0, 0, 0x40))
        # the exe read the record alone; the number of what the character wears is another item's now, and the record's names for the seats come in:
        # the game reads the block's words by them, so they are at the numbers of now
        worn = bytearray(sc.STOCK_SIZE)
        charsave.write_rows(worn, 12, bytes(12) + struct.pack('>I', itemslots.value('glyph', idx, 'id')) + struct.pack('>I', 0x33) + bytes(40) + struct.pack('>I', 400) + bytes(charsave.ROW_SIZE - 64))
        mine = dict(sc._row_entry(UC, bytes(16) + struct.pack('>I', 0x33) + bytes(40) + struct.pack('>I', 400) + bytes(charsave.ROW_SIZE - 64), {}), equips=[(3, UG)])
        whole = [(sc.OHMT, 1, 1, sc.encode_ohmt({'numbers': [(sc.KIND_ITEM, itemslots.value('glyph', idx, 'id'), UG2), (sc.KIND_ITEM, now_at, UG)]})),
                 (sc.OHCR, 1, 0, saveparts._enc_ohcr([mine], 1)), (sc.OHRN, 1, 0, b'')]
        if os.path.isfile(sc.paths(content, 'XU')[0]):   # (what the tests before kept aside)
            os.remove(sc.paths(content, 'XU')[0])
        put(bytes(worn) + sc.build_area(whole), nums2)
        rep = sc.finish_taken_over(save, content, 'XU', ident)
        got = open(save, 'rb').read()
        ok('read by its record: the seat in the block wears the same as the character (%s)' % rep, struct.unpack_from('>II', charsave.read_rows(got, 12), 12) == (now_at, 0x33) and
           (sc.KIND_CHARACTER, 12, UC) in sc.decode_ohmt(chunk_map(got)[sc.OHMT][1])['numbers'] and saveparts._enc_ohcr(saveparts.Parts(got).of(sc.OHCR), 1) == whole[1][3])
        ok('read by its record: nothing was brought in, so nothing says so', rep == [])
        put(bytes(worn) + sc.build_area(whole), nums2)
        with open(sc.paths(content, 'XU')[0], 'wb') as f:
            f.write(sc.chunks_bytes([(sc.OHIT, 1, 1, sc.encode_ohit_entry(UG2, 0x13, []))]))
        ok('read by its record: what was kept aside was brought in, and it is said', any('was brought into it' in t for t in sc.finish_taken_over(save, content, 'XU', ident)))
        # and copies found at a number without a name count
        b = bytearray(sc.STOCK_SIZE)
        b[sc.OFF_INVENTORY + itemslots.value('glyph', idx, 'id')] = 0x51
        b = bytes(b) + sc.build_area([(sc.OHIT, 1, 1, sc.encode_ohit_entry(UG, 0x31, []))])
        got = saveparts.Parts(sc.by_record(b, nums2)[0]).of(sc.OHIT)
        ok('by the record: the larger count of the two', [(e['item'], e['byte']) for e in got] == [(UG, 0x51)])

        # the repair of a save handled before the old words were read: mastery alone, no life for another
        rec_path = np + '.used-20251225-030000'
        saveremap.write_snapshot(rec_path, nums2, '0' * 64)
        own = [sc._row_entry(UC, bytes(60) + struct.pack('>I', 5) + bytes(charsave.ROW_SIZE - 64), {})]
        put(bytes(old) + sc.build_area([(sc.OHMT, 1, 1, sc.encode_ohmt({'numbers': sc.numbers_to_ohmt({'glyph': {UG: idx}})})), (sc.OHIT, 1, 1, sc.encode_ohit_entry(UG, 0x13, [(shanoa, 12)])),
                                        (sc.OHCR, 1, 0, saveparts._enc_ohcr(own, 1))]))
        sc.repair(save, content, 'XU', rec_path)
        p = saveparts.Parts(open(save, 'rb').read())
        ok('repair: the mastery is back, the characters are as they were', dict(p.of(sc.OHIT)[0]['mastery']) == {shanoa: 5000} and saveparts._enc_ohcr(p.of(sc.OHCR), 1) == saveparts._enc_ohcr(own, 1))
        ok('repair: again, nothing to do', sc.repair(save, content, 'XU', rec_path) == ['nothing to repair'])
        os.remove(rec_path)

        # the exe ran again with other numbers since: the save is right by UUID, whatever the record says
        def items_of(b):
            return {u: x['copies'] for u, x in saveparts.read(b)['items'].items()}
        g = [itemslots.value('glyph', idx + k, 'id') for k in range(2)]
        moved = bytearray(stock)
        moved[sc.OFF_INVENTORY + g[0]], moved[sc.OFF_INVENTORY + g[1]] = 0x33, 0
        put(bytes(moved) + sc.build_area([(sc.OHMT, 1, 1, sc.encode_ohmt({'numbers': [(sc.KIND_ITEM, g[0], UG2)]})),
                                          (sc.OHIT, 1, 1, sc.encode_ohit_entry(UG2, 0x33, []) + sc.encode_ohit_entry(UG, 0x71, []))]),
            {'glyph': {UG: idx, UG2: idx + 1}})
        sc.finish_taken_over(save, content, 'XU', ident)
        got = items_of(open(save, 'rb').read())
        ok('taken over: numbers that changed since move nothing (%s)' % got, got.get(UG2) == 3 and got.get(UG) == 7)
        # a start that can't write the save says so, and the next one still does all of it; one whose record is held is done
        for held_file in ('save', 'record'):
            put(bytes(old) + sc.build_area([(sc.OHIT, 1, 1, sc.encode_ohit_entry(UG, 0x13, []))]), nums2)
            first, at, real = open(save, 'rb').read(), os.path.getmtime(np), (os.replace, saveremap._move_aside)

            def replace(x, y):
                if held_file == 'save' and y == save:
                    raise OSError('held')
                return real[0](x, y)

            def aside(x, y, tries=10):
                if held_file == 'record' and x == np:
                    raise OSError('held')
                return real[1](x, y, tries)
            os.replace, saveremap._move_aside = replace, aside
            try:
                sc.finish_taken_over(save, content, 'XU', ident)
                refused = False
            except OSError:
                refused = True
            finally:
                os.replace, saveremap._move_aside = real
            now = open(save, 'rb').read()
            if held_file == 'save':
                ok('taken over: a save held by another program: refused, all as before', refused and now == first and saveremap.load_snapshot(np)['pending'] is None
                   and os.path.getmtime(np) == at)
                sc.finish_taken_over(save, content, 'XU', ident)
                got = dict(saveparts.Parts(open(save, 'rb').read()).of(sc.OHIT)[0]['mastery'])
                ok('taken over: and the next start does it', got.get(shanoa) == 5000 and not os.path.isfile(np))
            else:
                put(now[:sc.STOCK_SIZE] + sc.build_area([(sc.OHIT, 1, 1, sc.encode_ohit_entry(UG, 0x23, []))]))   # (played, and cleared)
                saveremap._move_aside = aside   # (held at this start too, and nothing is played after it)
                sc.finish_taken_over(save, content, 'XU', ident)
                saveremap._move_aside = real[1]
                sc.finish_taken_over(save, content, 'XU', ident)
                ok('taken over: a record that was held is used once', not refused and saveparts.Parts(open(save, 'rb').read()).of(sc.OHIT)[0]['mastery'] == []
                   and not os.path.isfile(np))
        # the PC goes off while the save is written, and the game is played alone before the next start: that start does all of it
        class PowerCut(BaseException):
            pass
        put(bytes(old) + sc.build_area([(sc.OHIT, 1, 1, sc.encode_ohit_entry(UG, 0x13, []))]), nums2)
        real = os.replace

        def cut(x, y):
            if y == save:
                raise PowerCut()
            return real(x, y)
        os.replace = cut
        try:
            sc.finish_taken_over(save, content, 'XU', ident)
            ok('taken over: the cut came', False)
        except PowerCut:
            pass
        finally:
            os.replace = real
        put(bytes(old) + sc.build_area([(sc.OHIT, 1, 1, sc.encode_ohit_entry(UG, 0x23, []))]))
        sc.finish_taken_over(save, content, 'XU', ident)
        got = dict(saveparts.Parts(open(save, 'rb').read()).of(sc.OHIT)[0]['mastery'])
        ok('taken over: cut off at the save, played on, and the next start does it', got.get(shanoa) == 5000 and not os.path.isfile(np))
        # "to stock" that can't write the save changes nothing beside it
        beside({U15: 45}, {45: 11}, [(46, U15)])
        was, real = (open(cj, 'rb').read(), saveremap.load_snapshot(np)), sc.write_with_backup

        def held(*_a):
            raise OSError('held by another program')
        sc.write_with_backup = held
        try:
            sc.to_stock(save, content, 'XU', ident)
            ok('to-stock: a save held by another program: said', False)
        except OSError:
            pass
        finally:
            sc.write_with_backup = real
        now = open(cj, 'rb').read(), saveremap.load_snapshot(np)
        ok('to-stock: a save held by another program: the files beside it are as before', now == was)
        # refusals: a malformed OHMT, nothing written
        bad = stock + sc.build_area([(sc.OHMT, 1, 1, b'\0\0' + bytes(40))])
        put(bad)
        try:
            sc.to_stock(save, content, 'XU', ident)
            ok('a malformed OHMT refused', False)
        except sc.ConvertError:
            ok('malformed OHMT: nothing written', open(save, 'rb').read() == bad)
        bad = stock + sc.build_area([(sc.OHIT, 1, 1, sc._ub(UG) + b'\1\0\0\0\3')])
        put(bad)
        try:
            sc.to_stock(save, content, 'XU', ident)
            ok('a malformed OHIT refused', False)
        except sc.ConvertError:
            ok('malformed OHIT: nothing written', open(save, 'rb').read() == bad)



def test_old_records():
    """A record of numbers older tools wrote (HoD Tools 0.9.0): what it lacks is found, also in an imported save (plan_to_openhod
    is every way's), and what a kept OpenHoD save held aside isn't dropped for a block that never had it."""
    nathan, rusty = list(itemslots.HOST_ROWS)
    other = 'c3c3c3c3-0000-4000-8000-0000000000aa'   # (a host character the tools know nothing of: weapon row 340, one more after it)
    hosts = [identity.host_item(c, k) for c, k in ((nathan, 0), (nathan, 1), (rusty, 0), (other, 0), (other, 1))]
    at = [149, 150, 164, 340, 341]
    sb = bytearray(sc.STOCK_SIZE)
    for n, i in enumerate(at):
        sb[sc.OFF_INVENTORY + 0x33 + i] = 0x11 + n
    for seat, slot, i in ((13, 0, 149), (15, 0, 340), (15, 1, 341)):
        struct.pack_into('>I', sb, sc.OFF_EQUIP + (seat - 1) * 60 + slot * 4, 0x33 + i)
    rec = {'soul': {itemslots._NATHAN_CARDS[0][1]: 90}, 'weapon': dict(itemslots.pins()['weapon']), 'character': {nathan: 13, rusty: 14, other: 15}}
    ch = chunk_map(sc.plan_to_openhod(bytes(sb), [], {}, {}, rec)[0])
    got = {e['uuid']: e['byte'] for e in sc.decode_ohit(ch[sc.OHIT][1])}
    ok("an old record: the host characters' own weapons are found (%s)" % got, got == {u: 0x11 + n for n, u in enumerate(hosts)})
    worn = {(e['char'], s): u for e in saveparts._dec_ohcr(ch[sc.OHCR][1], 1) for s, u in e['equips']}
    ok('an old record: and worn', worn == {(nathan, 0): hosts[0], (other, 0): hosts[3], (other, 1): hosts[4]})
    ok('host weapons: a weapon the record knows is no unknown one', sc.host_weapons(bytes(sb), {'character': {other: 15}, 'weapon': {UG: 340, UG2: 341}})['weapon']
       == {UG: 340, UG2: 341})
    ok('host weapons: nobody at a seat: nothing', sc.host_weapons(bytes(sb), {'weapon': {}}) == {'weapon': {}})
    gk = itemslots.KINDS['glyph']
    a, b = gk.official, gk.official + 1
    nums = {'glyph': {UG: a, UG2: b}}
    kept = [(sc.OHMT, 1, 1, sc.encode_ohmt({'numbers': sc.numbers_to_ohmt({'glyph': {UG: a}})})),
            (sc.OHIT, 1, 1, sc.encode_ohit_entry(UG, 0x21, []) + sc.encode_ohit_entry(UG2, 0x31, [])),
            (sc.OHEQ, 2, 1, b''.join(sc._ub(sc.official_uuid('character', 6)) + struct.pack('>HH', s, 0) + sc._ub(UG2) for s in (0, 3)))]
    sb = bytearray(sc.STOCK_SIZE)
    struct.pack_into('>I', sb, sc.OFF_EQUIP + 5 * 60, sc.BARE_HAND)
    ch = chunk_map(sc.plan_to_openhod(bytes(sb), kept, {}, {}, nums)[0])
    got = {e['uuid']: e['byte'] for e in sc.decode_ohit(ch[sc.OHIT][1])} if sc.OHIT in ch else {}
    ok('kept aside: an item the block never held keeps its count, one it held and has no more is gone (%s)' % got, got == {UG2: 0x31})
    back = [(sc.OHMT, 1, 1, sc.encode_ohmt({'numbers': [(sc.KIND_ITEM, itemslots.value('glyph', itemslots.stock_range('glyph') + 2, 'id'), UG)]})),
            (sc.OHIT, 1, 1, sc.encode_ohit_entry(UG, 0x31, []) + sc.encode_ohit_entry(UG2, 0xC1, []))]
    sb[sc.OFF_INVENTORY + gk.base + a], sb[sc.OFF_INVENTORY + gk.base + b] = 0x12, 0x21
    more = chunk_map(sc.plan_to_openhod(bytes(sb), back, {}, {}, nums)[0])
    more = {e['uuid']: e['byte'] for e in sc.decode_ohit(more[sc.OHIT][1])}
    ok('kept aside: what the old route found comes on top, up to 9, and takes none away; an extension number was never in the block (%s)' % more, more == {UG: 0x43, UG2: 0xC1})
    ohmt = {'numbers': sc.numbers_to_ohmt({'glyph': {UG: a}})}
    out, _n, _r = sc.stock_numbering(bytes(sc.STOCK_SIZE), [(sc.OHMT, 1, 1, sc.encode_ohmt(ohmt)), (sc.OHIT, 1, 1, sc.encode_ohit_entry(UG, 0x41, []))])
    ok('to the old format: the block gets the count the save has', out[sc.OFF_INVENTORY + gk.base + a] == 0x41)
    who = sc.official_uuid('character', 6)
    sb = bytearray(sc.STOCK_SIZE)
    set_word(sb, 6, a, 20)
    set_word(sb, 6, b, 20)
    back = [(sc.OHMT, 1, 1, sc.encode_ohmt(ohmt)), (sc.OHIT, 1, 1, sc.encode_ohit_entry(UG, 0x11, [(who, 300)]) + sc.encode_ohit_entry(UG2, 0x11, [(who, 300)]))]
    more = chunk_map(sc.plan_to_openhod(bytes(sb), back, {}, {}, nums)[0])
    more = {e['uuid']: e['mastery'] for e in sc.decode_ohit(more[sc.OHIT][1])}
    ok('kept aside: the larger mastery, never the two added (%s)' % more, more == {UG: [(who, 20)], UG2: [(who, 300)]})
    bat, idx = sorted(saveremap.FORMER_NUMBERS['soul'].items())[0]
    sb = bytearray(sc.STOCK_SIZE)
    sb[sc.OFF_INVENTORY + itemslots.value('soul', idx, 'id')] = 0x21
    data, after = sc.record_first(bytes(sb), {'soul': {UG: 90}}, saveremap.current_numbers({'soul': {bat: 130}}, {}))
    ok('record first: a card from before any record comes to its number', data[sc.OFF_INVENTORY + itemslots.value('soul', 130, 'id')] == 0x21
       and after['soul'][bat] == 130 and after['soul'][UG] == 90)
    ok('kept aside: a bare hand is an empty slot', sorted(s for _c, s, _i, _r in sc.decode_oheq(ch[sc.OHEQ][1], ch[sc.OHEQ][0])) == [0, 3])
    off = bytes(sc.STOCK_SIZE) + sc.build_area([(sc.OHIT, 1, 1, sc.encode_ohit_entry(UG2, 0x31, []))])
    ok('a save written with every mod off can be read', saveparts.read(off)['items'][UG2]['copies'] == 3)
    early = bytearray(off)
    early[sc.OFF_INVENTORY + gk.base + a] = 0x11
    try:
        saveparts.read(bytes(early))
        ok('an early save with things at unknown numbers is refused', False)
    except saveparts.PartsError:
        pass


def test_old_route_places():
    """What the old route kept beside the save, through to_openhod: characters without a seat, seats swapped in the game, level records
    by the save's own numbers, an unfinished change of the record."""
    xuid, mod = 'E000000000000001', 'c3c3c3c3-0000-4000-8000-0000000000e1'
    a, b, c, d = ('c3c3c3c3-0000-4000-8000-0000000000%02x' % n for n in (1, 2, 3, 4))   # (a, b at seats; c filed; d on the bench)
    ow = lambda u, k=0: identity.host_item(u, k)  # noqa: E731

    def rows(weapon, time, other=0):
        r = bytearray(charsave.ROW_SIZE)
        struct.pack_into('>II', r, 0, 0x33 + weapon, 0x33 + other if other else 0)
        struct.pack_into('>I', r, 60, time)
        return bytes(r)
    with tempfile.TemporaryDirectory() as tmp:
        n = [0]

        def go(numbers, fill=None, ident='', chapters=None, bench=None, filed=None, more=None, **snap):
            n[0] += 1
            root = os.path.join(tmp, str(n[0]))
            save = os.path.join(root, xuid, saveremap.TITLE_ID, '00000001', 'SAVE', 'savedata.dat')
            os.makedirs(os.path.dirname(save))
            sb = bytearray(sc.STOCK_SIZE)
            for ch in range(sc.FIRST_MOD, 33):
                set_rec(sb, ch, (-1, -1), (600000, 600000), (0, 0))
            if fill:
                fill(sb)
            with open(save, 'wb') as f:
                f.write(sb)
            np = sc.numbers_path(root, xuid)
            os.makedirs(os.path.dirname(np))
            saveremap.write_snapshot(np, numbers, snap.get('sha') or saveremap.sha256(bytes(sb)), pending=snap.get('pending') and snap['pending'](bytes(sb)))
            if filed:
                p = charsave.rows_path(root, mod, xuid)
                os.makedirs(os.path.dirname(p))
                charsave.write_file(p, filed)
            if more:
                more(root)
            if bench:
                with open(charsave.characters_path(save, xuid), 'w', encoding='utf-8') as f:
                    json.dump(dict(bench, format=1, save_sha256=saveremap.sha256(bytes(sb))), f)
            if chapters:
                cj = sc.paths(root, xuid)[1]
                os.makedirs(os.path.dirname(cj), exist_ok=True)
                with open(cj, 'w', encoding='utf-8') as f:
                    json.dump({'format': 1, 'xuid': xuid, 'chapters': chapters}, f)
            ip = os.path.join(root, 'identity.txt')
            with open(ip, 'w') as f:
                f.write(ident)
            sc.to_openhod(save, root, xuid, ip, now=saveremap.current_numbers({}, {}))
            ch = chunk_map(open(save, 'rb').read())
            return (ch, {e['uuid']: e['byte'] for e in sc.decode_ohit(ch[sc.OHIT][1])} if sc.OHIT in ch else {},
                    {e['char']: (struct.unpack_from('>I', e['rows'], 60)[0], dict(e['equips'])) for e in saveparts._dec_ohcr(ch[sc.OHCR][1], 1)}
                    if sc.OHCR in ch else {},
                    {e['uuid']: e['high_score'][0] for e in sc.decode_chuu(ch[sc.CHUU][1])} if sc.CHUU in ch else {})

        def fill(sb):
            charsave.write_rows(sb, 13, rows(340, 10))
            charsave.write_rows(sb, 14, rows(360, 20, 359))   # (the table's second weapon in the main hand)
            for k, i in enumerate((340, 359, 360, 370, 380)):
                sb[sc.OFF_INVENTORY + 0x33 + i] = 0x11 + k
        entry = {'rows': rows(370, 30), 'items': {}, 'seat': 15, 'name': 'C', 'written': ''}
        _c, items, who, _r = go({'character': {a: 13, b: 14}}, fill, filed={c: entry, a: dict(entry, rows=rows(341, 99))})
        ok('beside the save: a character that was off comes with its records and its weapon; one at a seat is the seat\'s (%s)' % who,
           who == {a: (10, {0: ow(a)}), b: (20, {0: ow(b, 1), 1: ow(b)}), c: (30, {0: ow(c)})})
        ok('beside the save: their own weapons, counted', items == {ow(a): 0x11, ow(b): 0x12, ow(b, 1): 0x13, ow(c): 0x14})
        live = {'seats': {'13': {'character': b, 'mod': mod}, '14': {'character': a, 'mod': mod}},
                'bench': {d: {'mod': mod, 'rows': rows(380, 40).hex()}, c: {'mod': mod, 'rows': rows(370, 31).hex()}}}
        _c, items, who, _r = go({'character': {a: 13, b: 14}}, fill, bench=live, filed={c: entry})
        ok('beside the save: the seats as the game last saved them, and the bench (%s)' % who,
           {u: t for u, (t, _e) in who.items()} == {b: 10, a: 20, d: 40, c: 31} and items[ow(b)] == 0x11 and items[ow(d)] == 0x15)

        junk = 'c3c3c3c3-0000-4000-8000-000000000000'   # (rows found with no record, under a made-up UUID that sorts before c)
        odd = dict(entry, name=charsave.UNCLAIMED + '15 with no record')
        nameless = lambda root: (os.makedirs(os.path.dirname(charsave.rows_path(root, None, xuid))),  # noqa: E731
                                 charsave.write_file(charsave.rows_path(root, None, xuid), {c: dict(entry, name=identity.short(c))}))
        _c, items, who, _r = go({'character': {a: 13, b: 14}}, fill, more=nameless)
        ok('beside the save: a character whose mod the tools don\'t know, named by its UUID, is still somebody', who[c][1] == {0: ow(c)} and items[ow(c)] == 0x14)

        def two_places(root):
            p = charsave.rows_path(root, None, xuid)
            os.makedirs(os.path.dirname(p))
            charsave.write_file(p, {junk: odd, c: dict(entry, rows=rows(370, 90), written='2026-12-02 10:00:00')})
        _c, items, who, _r = go({'character': {a: 13, b: 14}}, fill, filed={c: dict(entry, written='2026-12-01 10:00:00')}, more=two_places)
        ok('beside the save: the newer of two entries; rows nobody is known for take no weapon (%s)' % who,
           who[c] == (90, {0: ow(c)}) and items[ow(c)] == 0x14 and ow(junk) not in items and who[junk][0] == 30)
        _c, items, who, _r = go({'character': {a: 13, b: 14}}, fill, filed={c: entry, d: dict(entry, rows=rows(370, 41))})
        ok('beside the save: two characters whose tables have one row: each wears its own', who[c][1] == {0: ow(c)} and who[d][1] == {0: ow(d)})
        held = saveparts._enc_ohcr([sc._row_entry(a, rows(3, 500), {}), sc._row_entry(b, rows(3, 5), {}), sc._row_entry(c, rows(3, 500), {}),
                                    sc._row_entry(d, rows(3, 5), {})], 1)
        sb = bytearray(sc.STOCK_SIZE)
        fill(sb)
        got, n_new = sc.seat_characters(bytes(sb), sc.numbers_to_ohmt({'character': {a: 13, b: 14}}), held, [(c, rows(370, 30), {}), (d, rows(380, 40), {})])
        ok('a character in the kept OHCR too: the one played longer', n_new == 2 and
           {e['char']: struct.unpack_from('>I', e['rows'], 60)[0] for e in saveparts._dec_ohcr(got, 1)} == {a: 500, b: 20, c: 500, d: 40})

        # filed rows are read at every conversion: one from before the OpenHoD save was kept is an old life
        def kept_ohcr(time_kept):
            def make(root):
                ext = sc.paths(root, xuid)[0]
                os.makedirs(os.path.dirname(ext))
                with open(ext, 'wb') as f:
                    f.write(sc.chunks_bytes([(sc.OHCR, 1, 0, saveparts._enc_ohcr([sc._row_entry(c, rows(3, 3000), {}), sc._row_entry(a, rows(3, 200), {})], 1))]))
                t = time.mktime(time.strptime(time_kept, '%Y-%m-%d %H:%M:%S'))
                os.utime(ext, (t, t))
            return make
        for written, want in (('2026-12-01 10:00:00', 3000), ('2026-12-03 10:00:00', 200000)):
            _c, _i, who, _r = go({'character': {}}, None, filed={c: dict(entry, rows=rows(370, 200000), written=written)}, more=kept_ohcr('2026-12-02 10:00:00'))
            ok('a filed entry from %s the save was kept: %d s' % ('before' if want == 3000 else 'after', want), who[c][0] == want)

        def swapped(root):   # (characters.json of another state of the save: b sits where the record has a)
            kept_ohcr('2026-12-02 10:00:00')(root)
            with open(charsave.characters_path(os.path.join(root, xuid, saveremap.TITLE_ID, '00000001', 'SAVE', 'savedata.dat'), xuid), 'w', encoding='utf-8') as f:
                json.dump({'format': 1, 'save_sha256': '0' * 64, 'seats': {'13': {'character': b, 'mod': mod}}, 'bench': {}}, f)
            t = os.path.getmtime(sc.numbers_path(root, xuid)) + age[0]
            os.utime(f.name, (t, t))
        for age, want in (([60], 200), ([-60], 50000)):   # (a list newer than the record: a swap in the game; an older one is out of date)
            _c, _i, who, _r = go({'character': {a: 13}}, lambda sb: charsave.write_rows(sb, 13, rows(360, 50000)), more=swapped)
            ok('a seat with somebody else in the game\'s %s list: %d s' % ('newer' if age[0] > 0 else 'older', want), who[a][0] == want)

        l3, l4 = 'd4d4d4d4-0000-4000-8000-000000000003', 'd4d4d4d4-0000-4000-8000-000000000004'
        rec = {'40': {'normal': {'cleared': True, 'high_score': 7000, 'best_time': 3000}, 'hard': {}}}
        for what, ident, want in (('another level is at its number now', 'chapter 40 %s\nchapter 45 %s\n' % (l4, l3), {l3: 7000}),
                                  ('nobody is', 'chapter 45 %s\n' % l3, {l3: 7000})):
            _c, _i, _w, recs = go({'chapter': {l3: 40}}, ident=ident, chapters=rec)
            ok('level records by the save\'s numbers: %s (%s)' % (what, recs), recs == want)
        _c, _i, _w, recs = go({'glyph': {UG: 10}}, ident='chapter 40 %s\n' % l4, chapters=rec)
        ok('level records: a number the save doesn\'t name goes by this start\'s', recs == {l4: 7000})

        def moved(sb):
            set_rec(sb, 12, (800, -1), (4000, 600000), (1, 0), (4, 5, 6), (1, 1, 0))
            set_rec(sb, 13, (55, -1), (600000, 600000), (0, 0))   # (nobody's)
        ch, _i, _w, recs = go({'chapter': {l3: 12}}, moved, ident='chapter 13 %s\n' % l3)
        e = [x for x in sc.decode_chuu(ch[sc.CHUU][1]) if x['uuid'] == l3]
        ok('level records, 12 to 32: the level\'s own record and music, nothing of the number it has now', recs == {l3: 800} and e[0]['bgm'] == [4, 5, 6])

        gid = itemslots.KINDS['glyph'].base

        def have(sb):
            sb[sc.OFF_INVENTORY + gid + 10] = 0x21
        old, new = {'glyph': {UG: 10}}, {'glyph': {UG2: 10}}
        _c, items, _w, _r = go(old, have, pending=lambda s: {'to': new, 'save_sha256_before': saveremap.sha256(s)})
        ok('an unfinished change, the save as before it: the numbers before it', items == {UG: 0x21})
        _c, items, _w, _r = go(old, have, pending=lambda s: {'to': new, 'save_sha256_before': '0' * 64})
        ok('an unfinished change, the save changed: the new numbers', items == {UG2: 0x21})


def test_small_leftovers():
    """Mastery words left in the block, and a host character's own weapon that it doesn't hold."""
    from hodlib import charsave, identity, itemslots, saveparts, saveremap as sr
    A, B, SUB, HOST = ("%08d-0000-4000-8000-000000000000" % n for n in (71, 72, 73, 74))
    glyph, sub, weapon = (itemslots.KINDS[k] for k in ("glyph", "subweapon", "weapon"))
    first, shanoa, jonathan = glyph.official, sc.official_uuid("character", 6), sc.official_uuid("character", 3)
    b = bytearray(sc.STOCK_SIZE)
    for c, iid in ((6, glyph.base + first), (3, glyph.base + first + 2)):   # (3: a mod's glyph for a character of the subweapons)
        b[sc.OFF_INVENTORY + iid] = 0x13
        struct.pack_into(">I", b, sc.OFF_EQUIP + (c - 1) * 60 + 4 * 13, iid)
    set_word(b, 6, first, 500)
    set_word(b, 6, first - 1, 90)            # (the game's own glyph)
    set_word(b, 3, first + 2, 60)            # (may be the game's own subweapon of that index)
    record = {"glyph": {A: first, SUB: first + 2}}
    out, _r = sc.plan_to_openhod(bytes(b), [], {}, {}, record)
    mas = {e["uuid"]: dict(e["mastery"]) for e in sc.decode_ohit(chunk_map(out)[b"OHIT"][1])}
    ok("the mastery in the block is in the chunks by name", mas[A] == {shanoa: 500} and mas[SUB] == {jonathan: 60})
    ok("and out of the block, but not where it can be the game's own", word(out, 6, first) == 0 and word(out, 6, first - 1) == 90 and word(out, 3, first + 2) == 60)
    # OpenHoD, with other numbers: B is where A was
    chunks = [c for c in sc.split_save(out)[1] if c[0] not in (sc.OHMT, sc.OHIT)]
    chunks += [(sc.OHMT, 1, 1, sc.encode_ohmt({"numbers": [(sc.KIND_ITEM, glyph.base + first, B), (sc.KIND_ITEM, glyph.base + first + 1, A)]})),
               (sc.OHIT, 1, 1, sc.encode_ohit_entry(A, 0x13, [(shanoa, 500)]) + sc.encode_ohit_entry(B, 0x13, [(shanoa, 10)]))]
    back = sc.stock_numbering(out[:sc.STOCK_SIZE], chunks)[0]
    ok("To stock gives each item its own mastery", word(back, 6, first) == 10 and word(back, 6, first + 1) == 500)
    # the same for a save the game took over by itself
    empty = bytes(b) + sc.build_area([(sc.OHMT, 1, 1, sc.encode_ohmt({"numbers": [(sc.KIND_ITEM, glyph.base + first, A)]}))])
    got = sc.add_kept(empty, [], {}, items={glyph.base + first: A})
    ok("a save the game took over: the same", dict(sc.decode_ohit(chunk_map(got)[b"OHIT"][1])[0]["mastery"]) == {shanoa: 500} and word(got, 6, first) == 0)
    ok("once more: nothing changes", sc.add_kept(got, [], {}, items={glyph.base + first: A}) == got)
    ok("the repair leaves the block alone", sc.add_kept(empty, [], {}, items={glyph.base + first: A}, words_only=True)[:sc.STOCK_SIZE] == bytes(b))

    # a host character that holds a sword of the game's, its own weapon at a number nobody recorded
    own, was, now_at = identity.host_item(HOST, 0), weapon.official + 12, weapon.official + 40
    s = bytearray(sc.STOCK_SIZE)
    rows = bytearray(290)
    struct.pack_into(">I", rows, 0, weapon.base + 5)
    struct.pack_into(">I", rows, sc.ROW_PLAY_TIME, 900)
    charsave.write_rows(s, 13, bytes(rows))
    s[sc.OFF_INVENTORY + weapon.base + was] = 0x13

    def convert(save, numbers, now, kept=b""):
        with tempfile.TemporaryDirectory() as t:
            path, ident, x = os.path.join(t, "savedata.dat"), os.path.join(t, "identity.txt"), "B13EBABEBABEBABE"
            for p, d in ((path, bytes(save)), (ident, b"# none\n"), (sc.paths(t, x)[0], kept)):
                os.makedirs(os.path.dirname(p), exist_ok=True)
                with open(p, "wb") as f:
                    f.write(d)
            sr.write_snapshot(sc.numbers_path(t, x), numbers, sr.sha256(save))
            sc.to_openhod(path, t, x, ident, now=now)
            with open(path, "rb") as f:
                return {e["item"]: e["byte"] for e in saveparts.Parts(f.read()).of(sc.OHIT)}
    who, now = {"character": {HOST: 13}}, {"weapon": {own: now_at}}
    ok("a host character that doesn't hold its own weapon has it after the conversion", convert(s, who, now).get(own) == 0x13)
    s[sc.OFF_INVENTORY + weapon.base + now_at] = 0x33
    ok("as many as there are at its number of now, when the record names nobody there", convert(s, who, now).get(own) == 0x33)
    ok("not somebody else's", convert(s, {**who, "weapon": {A: now_at}}, now) == {own: 0x13, A: 0x33})
    ok("one the record names stays as it is", own not in convert(s, {**who, "weapon": {own: was + 1}}, now))
    ok("one that isn't there this start: nothing is made up", own not in convert(s, who, {"weapon": {A: 300}}))
    knew = sc.chunks_bytes([(sc.OHCR, 1, 0, saveparts._enc_ohcr([{"char": HOST, "version": 1, "rows": bytes(rows), "equips": [], "mastery": []}], 1))])
    ok("nor for one OpenHoD knew before", own not in convert(s, who, now, knew))
    charsave.write_rows(s, 13, bytes(290))
    ok("nor for one that never played", own not in convert(s, who, now))


def test_with_items():
    stock = bytes(range(256)) * 59
    assert len(stock) == sc.STOCK_SIZE
    b = sc.with_items(stock, [U40, U20.upper(), U40])
    st, chunks = sc.split_save(b)
    ok('with_items: a stock save keeps its bytes and gets OHIT alone', st == stock
       and [(t, v, f) for t, v, f, _d in chunks] == [(sc.OHIT, sc.OHIT_VERSION, sc.FLAG_REQUIRED)])
    ok('with_items: one copy each, seen and owned',
       [(e['uuid'], e['byte'], e['mastery']) for e in sc.decode_ohit(chunks[0][3])] == [(U40, 0x13, []), (U20, 0x13, [])])
    ok('with_items: the same again changes nothing', sc.with_items(b, [U20, U40]) == b)
    ohit = sc.encode_ohit_entry(U40, 0x51, [(U15, 9)]) + sc.encode_ohit_entry(U20, 0x00, [(U15, 7)])
    old = stock + sc.build_area([(sc.CHUU, 1, 1, b''), (sc.OHIT, 1, 1, ohit), (b'OHCR', 1, 1, b'xy')])
    chunks = sc.split_save(sc.with_items(old, [U20, U40, UGONE], copies=2))[1]
    ok('with_items: other chunks kept in place', [c[0] for c in chunks] == [sc.CHUU, sc.OHIT, b'OHCR']
       and chunks[2][3] == b'xy')
    ok('with_items: the larger count and the mastery kept',
       [(e['uuid'], e['byte'], e['mastery']) for e in sc.decode_ohit(chunks[1][3])]
       == [(U40, 0x53, [(U15, 9)]), (U20, 0x23, [(U15, 7)]), (UGONE, 0x23, [])])
    ok('with_items: no items, the same bytes', sc.with_items(stock, []) == stock)
    for what, args in (('a short save', (stock[:-1], [U40])), ('0 copies', (stock, [U40], 0)),
                       ('a broken OHIT', (stock + sc.build_area([(sc.OHIT, 1, 1, b'x')]), [U40]))):
        try:
            sc.with_items(*args)
            ok('with_items: %s refused' % what, False)
        except sc.ConvertError:
            pass


if __name__ == '__main__':
    sys.exit(main())
