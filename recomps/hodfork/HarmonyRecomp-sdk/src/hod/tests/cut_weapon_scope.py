"""cut_weapon_scope.py FEATURES_H OUT: the weapon scope of the script engine (from struct BehaviourWeaponScope to the end of
behaviour_weapon_clip_query), as the game build compiles it, for test_weaponscope.cpp."""
import sys

text = open(sys.argv[1], encoding='utf8').read()
start = text.index('struct BehaviourWeaponScope {')
end = text.index('\n}\n', text.index('static void behaviour_weapon_clip_query(')) + 3
open(sys.argv[2], 'w', encoding='utf8', newline='\n').write(text[start:end])
