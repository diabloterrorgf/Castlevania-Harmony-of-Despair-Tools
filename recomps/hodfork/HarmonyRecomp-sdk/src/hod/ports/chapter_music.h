// openhod: the Mod Loader's Music box for a chapter above 32 (B-loader-chapter-music-not-read).
//
// The game's own music menu keeps its choice in the save. The Mod Loader and the Android app keep theirs in
// <save folder>\hodmods\_chapters\music.json (hodlib/chaptermusic.py in the HoD Tools repo), which only they write, while
// the game is off: {"format": 1, "chapters": {"40": {"stage": "BGM_3_1", "boss": "", "extra": ""}}}. "" or a missing slot: no
// choice there. This file reads it once at each launch and keeps it in memory; the save is neither read nor written for it.
//
// The rule: a choice in the file counts before the one of the game's own menu, slot by slot; without one the game's own
// counts, as before. A chosen track the game doesn't have now (its pack was removed): the level's own music. A missing or
// damaged file, or a chapter that isn't there: no choice. Music is each player's own, online too: nothing of it is sent.
#pragma once

#include <cstdint>
#include <filesystem>
#include <string>
#include <string_view>

namespace hod::chaptermusic {

inline constexpr uint32_t kFormat = 1;
inline constexpr uint32_t kMusicManager = 0x8291D9D0;  // (the pointer to the game's music manager: musiczones.h TrackOf)

// A cue name the tools may write: 1-31 of A-Z a-z 0-9 _ - .
bool ValidCue(std::string_view s);

// The file's text into the choices (the ones before are gone). False with *why when it is another or a damaged file: no choice
// then. A slot with a name the tools can't have written, or a chapter number of 32 and below, is left out.
bool SetText(std::string_view text, std::string* why);

// At each launch: <save folder>\hodmods\_chapters\music.json, logged; no file: no choices. `content` is the folder of the
// installed packages (dlc.h DlcContentFolder), three below the save folder.
void Read(const std::filesystem::path& content);

// How many slots have a choice.
size_t Count();

// The key the stage start takes for the BGM word at `off` of the save model (chapters.h Field::Bgm): the file's choice,
// 0 (the level's own) when its track isn't in the game, or what the chapters section holds.
uint32_t StageKey(uint8_t* base, uint32_t model, uint32_t off);

}  // namespace hod::chaptermusic
