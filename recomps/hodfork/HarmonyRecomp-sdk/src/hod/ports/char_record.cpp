// openhod: the character table's record maker (sub_8245D4A8) as a copy-port: its generated body (char_record.inc,
// written by gen_copyport.py from the codegen) with its four menu-art sprintfs ("data/menu/chara_SEL%02d.dds" and its
// siblings, the def id - 1) through char_select.cpp ArtSprintf: a non-official character whose package has
// data/menu/chara/c<TAG>_<name>.dds gets that path in the record's slot; with only an older package's
// data/menu/chara/<uuid32>/<name>.dds, that one when it fits (OPENHOD_UUID_CONTENT.md §4a.3 "Menu art", §4c.2). Official ids, and any character without such a file, keep the stock NN.dds path.
//
// Not a hook of its own: chars_game.cpp's hook of sub_8245D4A8 (which notes the build's records) runs it as the game's
// function, with the record's character set (SetRecordArt) while the table builds.
#include "char_select.h"

#include "harmonyrecomp_funcs.h"

extern "C" REX_FUNC(openhod_port_sub_8245D4A8) {
#include "char_record.inc"
}
