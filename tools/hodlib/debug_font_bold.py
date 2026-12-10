"""The debug-draw art's bold outlined font (p_dbg01.opd, frames 32-126 = the ASCII code), made by
make_debug_font_bold.py from Pillow's bundled Aileron Regular (CC0 1.0) at 11 px, a 1 px stroke and a 1 px
black ring. Generated: don't edit.

  LINE    the line's height in pixels (the glyphs' y offsets are from its top)
  GLYPHS  {code: (advance, x, y, w, h, digits)}: w*h hex digits row by row: 0 transparent, 1 the black ring,
          2-f the letter (coverage 1-14, f the full colour)
"""
LINE = 15
GLYPHS = {
    32: (4, 0, 0, 0, 0, ''),   #  
    33: (5, -1, 1, 5, 12, '111111cfa13ffe13ffe13ffe13ffe13ffe13ffe11fff12ffd11ae7111111'),   # !
    34: (5, -1, 1, 6, 7, '1111111cffa13fffe13fffe12fffe11aff81111111'),   # "
    35: (8, -1, 1, 9, 12, '001111110001dffc10014ffff20116fffe1017effff411dfffff912ffffff514ffffff512fffffc211afffa11017ffe5100111111100'),   # #
    36: (9, -1, 0, 9, 14, '001111000011584100115fff21016ffffe311efffff912ffffffc11efffff4115fffff811cfffffd11ffffffd11bfffff8112bfff811011cfa110001111100'),   # $
    37: (10, -1, 1, 11, 12, '0111111111013ceb26ec201cfffbefe202fffffff7102ffffffd1101bffffff81112affffff81012efffffd101affffffd103ffddfff9103de43cea2101111111110'),   # %
    38: (9, -1, 1, 10, 12, '0111111100117dfeb10019fffff2102fffcff9111fffffff911cfffffff11dffffff912ffe3ffe111fffeffe101afffffe10118defd7100111111110'),   # &
    39: (4, -1, 1, 5, 7, '111111cfa13ffe13ffe12ffe11ad8111111'),   # '
    40: (6, -1, 0, 6, 14, '00111101275101aff314ffc11aff711eff312fff102ffe101fff101cff4117ff9112eff2015ec2011111'),   # (
    41: (6, -2, 0, 7, 14, '0111100116611016ff71012efe21019ff71015ffb1013ffd1003ffe1014ffc1017ff9101cff4104ffc1004ed3100111100'),   # )
    42: (9, -1, 4, 9, 8, '001111100111cfa11015afffa311dfffffa11afffff7115fffff3114ff9fe20013314210'),   # *
    43: (9, -1, 3, 9, 9, '001111100001cfa100113ffe1111adfffd812ffffffe11adfffd81113ffe111001cfa100001111100'),   # +
    44: (4, -2, 8, 6, 6, '01231111dfd116ffd11bff6119fc11111110'),   # ,
    45: (5, -2, 5, 7, 5, '111111115ddd511afffa115ddd511111111'),   # -
    46: (5, -1, 8, 5, 5, '112111bf912ffd11ae7111111'),   # .
    47: (5, -2, 1, 8, 13, '000111100013ee310018ff51001dfe11013ffa10018ff51001cfe11013ffa10018ff61001cff21001efa10001582100011110000'),   # /
    48: (8, -1, 1, 9, 12, '011111100116dfc41015ffffe311cffeff911fff6ffc12ffe3ffe12ffe3ffd11fff6ffc11cffeff8115ffffe31116dfc410011111100'),   # 0
    49: (8, 0, 1, 7, 12, '0111111115dfa11afffe13ffffe13ffffe1144ffe1003ffe1003ffe1003ffe1003ffe1001cfa10011111'),   # 1
    50: (8, -1, 1, 9, 12, '011111110015ced71114fffff711bffdffc11dff4ffd115a6cffa1111bffe3111afff51119fffeb612ffffffd11cfffff91111111111'),   # 2
    51: (8, -2, 1, 10, 12, '00111111100117dfd711019fffff7101effdffd101effeffd10114ffff9112aaceffb116ff93ffd114fffdffc101bfffff61012aeec5110011111110'),   # 3
    52: (8, -1, 1, 10, 12, '000011111000012cfa100011bffe100018fffe10014ffffe1012dffffe111affffff812fffffffd11adddfff8111113ffe1100001cfa100000111110'),   # 4
    53: (8, -1, 1, 9, 12, '11111111117fffff611bfffff911dffccb411effdb5112ffffff513fffeffb14ffd3ffd14ffedffc11cfffff5112aeec411011111100'),   # 5
    54: (8, -1, 1, 9, 12, '001111110014cfd61013effff411affeffa11efffffc12ffffff812fffeffb11ffe3ffd11cffdffc116fffff51117dfc511011111110'),   # 6
    55: (8, -2, 1, 10, 12, '011111111113efffffb116ffffffe112accfff9101113fff210001aff9100013fff310001aff9100013fff310001aff91000018fd210000111110000'),   # 7
    56: (8, -1, 1, 9, 12, '011111110129dfd7111afffff712fffcffd11fffeffd11efffff911effeffa12ffe3ffd11effdffc119fffff71118dfd611011111110'),   # 8
    57: (8, -1, 1, 9, 12, '011111110116dfc51017fffff311effdff912ffe3ffd11efffffe11bfffffd11efffffb11dffeff7117ffffd21118deb310011111100'),   # 9
    58: (5, -1, 3, 5, 10, '1111119e712ffd11cf9111311112111bf912ffd11ae7111111'),   # :
    59: (5, -2, 3, 6, 11, '011111019e7102ffd101cf9101131101ad6113ffb117ff711bff3118fb10111110'),   # ;
    60: (8, -1, 3, 9, 10, '0000011100001137210113aff7113affff611efffc6111efffb41115cffff611115cff81001115921000011110'),   # <
    61: (8, -1, 4, 9, 7, '1111111101bddddd413ffffff811ffffff613ffffff811bddddd41111111110'),   # =
    62: (9, -1, 3, 9, 10, '1111000001561110001efd611101efffd71113affff71117efff711cffff9211ffe92110168211000111100000'),   # >
    63: (8, -1, 1, 9, 12, '011111110117ded61118fffff611effdffc12ffd4ffd11473cff910118ffd21001dfe310001fff100002ffd100001ae7100001111100'),   # ?
    64: (12, -1, 1, 12, 13, '00011111110000128cdb6110014efffffa1113efffffff6119ffffffffb11effffffffd12fffffffffd12fffffffffa11effffffff4118fffffff71011cfffffd2100117cdc72100001111111000'),   # @
    65: (9, -2, 1, 11, 12, '000111110000001bfe31000014fff91000018fffd100001dffff410014ffcff810019fffffd1001effefff3114ffc19ff8119ff815ffc116fe311cfa111111011111'),   # A
    66: (8, -1, 1, 9, 12, '1111111101cfffd7113ffffff813fffcffd13ffe3ffd13fffeffb13ffffffb13fffeffd13fffcffc13ffffff611cfffd711111111110'),   # B
    67: (10, -1, 1, 11, 12, '001111111000129dfd921012dfffffb1119fffcfff511eff518ff812fff112aa312fff113aa311eff519ff7119ffecfff3112dfffff910012aefd711000111111100'),   # C
    68: (9, -1, 1, 10, 12, '11111111001cfffd81103ffffffc113fffcfff713ffe17ffb13ffe13ffd13ffe13ffd13ffe18ffb13fffcfff613ffffffb111cfffd81101111111100'),   # D
    69: (8, -1, 1, 9, 12, '1111111111cfffffa13ffffffe13fffccb713ffe111113fffddd413ffffff913fffddd513fffccc813fffffff11cfffffb1111111111'),   # E
    70: (8, -1, 1, 9, 12, '1111111111cfffffa13ffffffe13fffccb713ffe111113fffddc313ffffff713fffddc313ffe111103ffe100001cfa10000111110000'),   # F
    71: (11, -1, 1, 11, 12, '001111111000118dfda31011cfffffe3118fffceffb11eff615ffe12fff1adffe12fff2ffffe11eff6afffe119fffcfffe112dffffffe10129efdffa100111111111'),   # G
    72: (10, -1, 1, 10, 12, '11111111111cfa11cfa13ffe13ffe13ffe13ffe13ffe13ffe13fffddffe13fffffffe13fffddffe13ffe13ffe13ffe13ffe11cfa11cfa11111111111'),   # H
    73: (5, -1, 1, 5, 12, '111111cfa13ffe13ffe13ffe13ffe13ffe13ffe13ffe13ffe11cfa111111'),   # I
    74: (9, -1, 1, 9, 12, '00001111100001cfa100003ffe100003ffe100003ffe111113ffe11ac73ffe12ffe3ffe11fffdffc119fffff61118dfd611011111110'),   # J
    75: (9, -1, 1, 10, 12, '11111111111cfa14ef813ffe3eff913ffedffc113fffffd2103ffffe31003ffffe31003fffffd2103ffffffa113ffe7fff611cfa19ff611111111111'),   # K
    76: (8, -1, 1, 9, 12, '1111100001cfa100003ffe100003ffe100003ffe100003ffe100003ffe100003ffe111113fffccc813fffffff11cfffffb1111111111'),   # L
    77: (12, -1, 1, 12, 12, '1111111111111cff6118ffa13fffc11effe13ffff35fffe13ffff7afffe13ffffcefffe13fffffffffe13fffffffffe13fffffffffe13ffeeffdffe11cfa8ff6cfa1111111111111'),   # M
    78: (10, -1, 1, 10, 12, '11111111111cfe41cfa13fffc3ffe13ffff6ffe13ffffdffe13fffffffe13fffffffe13fffefffe13ffe7fffe13ffe2effe11cfa17ffa11111111111'),   # N
    79: (10, -1, 1, 11, 12, '001111111000129efd811012dfffffb1119ffecfff611eff517ffb12fff113ffd12fff113ffd11eff517ffb119ffecfff6112dfffffb110129efd811000111111100'),   # O
    80: (8, -1, 1, 9, 12, '1111111101cfffd6113ffffff613fffcffc13ffe3ffd13fffeffb13ffffff513fffdb5113ffe111103ffe100001cfa10000111110000'),   # P
    81: (10, -1, 1, 11, 13, '001111111000129efd811012dfffffb1119ffecfff611eff517ffb12fff113ffd12fff113ffd11eff517ffb119ffecfff6112dffffffb10129effffa10011111361100000001110'),   # Q
    82: (8, -1, 1, 9, 12, '1111111101cfffd7113ffffff713fffcffc13ffe3ffd13fffeffb13ffffff513fffeff813ffe6ffa13ffe4ffd11cfa1cfc1111111111'),   # R
    83: (8, -2, 1, 10, 12, '00111111100118dec510019fffff4101fffdffa102fffcffb101bfffff31116fffffa116ffa8ffd114fffcffc101bfffff610129efd6110011111110'),   # S
    84: (9, -2, 1, 11, 12, '1111111111118fffffff611cfffffffa116bcfffcb411113ffe11100003ffe10000003ffe10000003ffe10000003ffe10000003ffe10000001cfa100000011111000'),   # T
    85: (10, -1, 1, 10, 12, '11111111111cfa11cfa13ffe13ffe13ffe13ffe13ffe13ffe13ffe13ffe13ffe13ffe12ffe13ffd11dffddffb116ffffff41116ceec5100111111110'),   # U
    86: (9, -2, 1, 11, 12, '1111101111116fe411cfa118ff914ffd114ffd19ff8101dff4dff41019ffbffd10014fffff810001effff3100019fffd1000015fff81000011cfe310000011111000'),   # V
    87: (12, -2, 1, 15, 12, '11111111111111017fe33efb16fe311aff87fff3cff5116ffbbfff7fff2113ffeefffdffc1001dfffffffff81001afffffffff410016ffffdfffe100013fffe6fffb100001dffb2fff71000018ff61bfe3100001111111111000'),   # W
    88: (9, -2, 1, 11, 12, '1111111111115fe614df8116ffe3dff9111cffeffd21013fffff5100018fffa1100119fffb110015fffff61012dffcffe3118ffd1cffa118fd413dfa111111011111'),   # X
    89: (8, -2, 1, 11, 12, '1111111111118fe315ee611affb1dff7113fffaffd11019fffff610012efffc1100017fff41000013ffe10000003ffe10000003ffe10000001cfa100000011111000'),   # Y
    90: (9, -1, 1, 10, 12, '111111111117fffffe511bffffff8115bcdfff411112eff810011affc110015fff410012eff811101afffccb411fffffff911bffffff511111111111'),   # Z
    91: (6, -1, 0, 6, 14, '1111111adda12ffff23fffa13ffe113ffe103ffe103ffe103ffe103ffe113fffa12ffff21adda1111111'),   # [
    92: (5, -2, 1, 8, 13, '111110001bf710001efd10001aff310015ff810011efc10001aff310016ff810012efc10001aff310016ff510011771100011110'),   # backslash
    93: (6, -2, 0, 7, 14, '011111112cdd8115fffe112cffe1013ffe1003ffe1003ffe1003ffe1003ffe1013ffe112cffe115fffe112cdd810111111'),   # ]
    94: (8, -1, 2, 9, 9, '001111000011682100015ffa10001bfff21013ffff81019ffffe111efe9ff611cf73ee41111111110'),   # ^
    95: (8, -2, 9, 9, 5, '01111111113cdddd9117fffffe113cdddd91011111111'),   # _
    96: (5, -2, 2, 6, 5, '11111016fd4116ffc1118fb1011111'),   # `
    97: (9, -1, 3, 9, 10, '011111110116cfd91116fffff911cfffffd11dfffffe11efffffe12ffffffe11cffffff113beeffb1011111111'),   # a
    98: (9, -1, 1, 10, 12, '11111000001cfa1000003ffe1111003fffefb4103fffffff413fffdeffa13fff14ffd13ffe14ffd13fffdeffa13ffffffe311cffeea3101111111100'),   # b
    99: (8, -1, 3, 9, 10, '011111110115cfd71115fffff811dffdffe11fff1bfd12fff1bfb11dffdffe116fffff71117dfd711011111110'),   # c
    100: (10, -1, 1, 10, 12, '0000011111000001cfa1001113ffe1114befffe115ffffffe11dffdeffe12fff13ffe12fff24ffe11dffdeffe116ffffffe1116cfeffa10111111111'),   # d
    101: (9, -1, 3, 10, 10, '0011111100114cfda21015fffffb101dffffff412fffffff612fffefff511dffdfff2117fffffa10116ced81100111111100'),   # e
    102: (5, -2, 0, 7, 13, '00111110115861019fff311ffff319ffff11bffff317fff9113ffe1103ffe1003ffe1003ffe1001cfa100111110'),   # f
    103: (10, -1, 3, 10, 12, '0011111111114beeffa115ffffffe11dffdeffe12fff13ffe12fff24ffe11dffdeffe11dffffffe11dffffffc117ffffff51117dfeb4110111111100'),   # g
    104: (9, -1, 1, 9, 12, '1111100001cfa100003ffe111103fffed8113ffffff813fffdffd13fff3ffe13ffe3ffe13ffe3ffe13ffe3ffe11cfa1cfa1111111111'),   # h
    105: (5, -2, 1, 6, 12, '01111112ce7115ffd111ffd103ffe103ffe103ffe103ffe103ffe103ffe101cfa1011111'),   # i
    106: (5, -2, 1, 6, 14, '01111112ce7115ffc112ffd103ffe103ffe103ffe103ffe103ffe113ffe119ffe11fffb11bfc31111110'),   # j
    107: (8, -1, 1, 9, 12, '1111100001cfa100003ffe111113ffe5ef913fffeffa13fffffb113ffffc2103ffffe3103fffffd213fffeffa11cfa5efa1111111111'),   # k
    108: (5, -1, 1, 6, 12, '1111101cfa103ffe103ffe103ffe103ffe103ffe103ffe103fff412fffa118ee61111111'),   # l
    109: (11, -1, 3, 11, 10, '111111111101cffefeea213ffffffff913ffffffffd13ffffffffe13ffffffffe13ffffffffe13ffffffffe11cfacfacfa111111111111'),   # m
    110: (9, -1, 3, 9, 10, '1111111101cffed8113ffffff813fffdffd13fff3ffe13ffe3ffe13ffe3ffe13ffe3ffe11cfa1cfa1111111111'),   # n
    111: (9, -1, 3, 10, 10, '0111111100115cfeb31015fffffe311dffdeffa11fff24ffd12fff24ffd11dffdeffa115fffffe31115cfeb4100111111100'),   # o
    112: (9, -1, 3, 10, 12, '11111111001cffefb4103fffffff413fffdeffa13fff14ffd13ffe14ffd13fffdeffa13ffffffe313fffeea3103ffe1111001cfa1000001111100000'),   # p
    113: (10, -1, 3, 10, 12, '0011111111114beeffa115ffffffe11dffdeffe12fff13ffe12fff24ffe11dffdeffe116ffffffe1116cffffe1011113ffe1000001cfa10000011111'),   # q
    114: (6, -1, 3, 7, 10, '11111111cffe613ffffa13fffc413ffe1103ffe1003ffe1003ffe1001cfa1001111100'),   # r
    115: (7, -1, 3, 8, 10, '0111111013bed8111cffff712fffffc11effff912fffffb14fffffd11dffffa113beea2101111110'),   # s
    116: (5, -2, 1, 7, 12, '0111100015841012ffd111bfffb11effff118fff8113ffe1103ffe1102fff7101effe1016efa10111111'),   # t
    117: (9, -1, 3, 9, 10, '1111111111cfa1cfa13ffe3ffe13ffe3ffe13ffe3ffe12ffe4ffe11fffdffe11bfffffe112aeeffa1011111111'),   # u
    118: (8, -2, 3, 10, 10, '11111111111afc14ee511dff5aff7118ffaeff3113fffffb1001cffff610017fffe210012fffa1000019fe41000011111000'),   # v
    119: (11, -2, 3, 13, 10, '11111111111111afc3efa4ee511dffbfffbff7119fffffffff3115ffffffffd1011efffffff81001afffffff410016fffbffe100012dfb4ef81000011111111100'),   # w
    120: (7, -2, 3, 9, 10, '1111111111bfc2afd11cffdffe114fffff51018fffa11119fffb1115fffff611dffcffe21cfb2afd2111111111'),   # x
    121: (8, -2, 3, 10, 12, '11111111111afc15ee511dff5bff7118ffbfff2113fffffb1001bffff510016fffe110011eff810012afff310016fffa100013ee9110000111110000'),   # y
    122: (8, -1, 3, 9, 10, '11111111118ffffe511bfffff8115befff41114fff71012dffb1101afffcb311ffffff911bffffe51111111111'),   # z
    123: (5, -2, 0, 7, 14, '0011111014bd5101effa102fff5103ffe1113ffe101afff101bfff1013ffe1003ffe1102fff5101effa1015bd510111111'),   # {
    124: (5, -1, 0, 5, 15, '111111cfa13ffe13ffe13ffe13ffe13ffe13ffe13ffe13ffe13ffe13ffe13ffe11cfa111111'),   # |
    125: (5, -2, 0, 7, 14, '111110017da3101dffb1018ffe1013ffe1002ffe1101fff8101fff8102ffe1113ffe1018ffe101dffb1017da3101111100'),   # }
    126: (8, -1, 5, 9, 6, '01111111013bc7bd411cfffff711ffffff4118c6ac710111111110'),   # ~
}
