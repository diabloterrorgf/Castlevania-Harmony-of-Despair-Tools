// gcfacts.h: the game facts the behaviour engine shares with OpenHoD's game API model (T-recomp-fork-api-behaviour,
// docs/research/OPENHOD_GAME_API.md §3.1). One row per fact, named as the fork's src/hod/api/model/fields.toml names it
// (<object>_<name>), so a fact is defined once:
//   - the proxy (HarmonyRecomp v0.6.0) reads the offsets below (gamecore.h's gc::global / get / getf / setf);
//   - OpenHoD (-DHOD_FORK_HOST) reads no offset from here: gc::global / get / getf / setf call the fork's bridge
//     (src/hod/behaviour/bh_model.cpp) onto hod::api::model, and that bridge static_asserts every row below against
//     the model's generated tables (same name, kind, address, type and offset), so the two cannot drift apart.
// Pure data: no guest memory here. Add a row only for a fact fields.toml has (or gains in the same change).
#pragma once

#include <cstdint>

// X(name, kind, address): S a slot (the game stores the object's pointer at address; 0 until it makes it),
// O an object (the object itself is at address)
#define GC_GLOBALS(X)                                                                                                    \
  X(entity_manager, S, 0x8291D9F0)   /* the entity manager: handle table */                                             \
  X(stage_world, S, 0x8291D918)      /* the stage's collision world (Stage*): map header, cells (proxy: kStageVar) */   \
  X(camera, S, 0x8291D9B8)           /* the camera */                                                                   \
  X(stage_manager, S, 0x8291D9C8)    /* the stage manager: state, stage index, clock (chapters.h kStageMgrPtr) */       \
  X(char_table, S, 0x8291D968)       /* the character table; +0x14 the stage's player handles (proxy: kPlayerList) */   \
  X(music_manager, S, 0x8291D9D0)    /* the music manager (made at boot by sub_82592A28) */                             \
  X(backbuffer, O, 0x8291CFAC)       /* the back buffer's size ints */                                                  \
  X(game_data, O, 0x82933588)        /* the game object (82223348's function-static) */                                 \
  X(save, O, 0x829345A0)             /* the save model (game_data + 0x1018) */

// X(name, type, offset): U8 U16 U32 S32 F32 PTR; the offset from the object the name's prefix names
#define GC_FIELDS(X)                                                                                                     \
  X(entity_manager_table_begin, PTR, 0xAC)                                                                             \
  X(entity_manager_table_end, PTR, 0xB0)                                                                               \
  X(entity_kind, U32, 0x8)            /* bit 0x2 a player, 0x4 an enemy */                                              \
  X(player_ctrl, PTR, 0x924)          /* the player's controller (character module object) */                           \
  X(player_is_local, U32, 0x930)      /* 1 this machine's player, 2 a remote copy */                                    \
  X(player_number, S32, 0x938)        /* the player number (online 32+) */                                              \
  X(player_x, F32, 0x8D4)             /* the position */                                                                \
  X(player_y, F32, 0x8D8)                                                                                              \
  X(player_x_mid, F32, 0x8DC)         /* the position's second copy (Dana's AnchorSummon writes all three) */           \
  X(player_y_mid, F32, 0x8E0)                                                                                          \
  X(player_centre_x, F32, 0x8EC)      /* where the game draws the player */                                             \
  X(player_centre_y, F32, 0x8F0)                                                                                       \
  X(player_hurt_x0, F32, 0x980)       /* the body box, relative to player_x / player_y */                               \
  X(player_hurt_y0, F32, 0x984)                                                                                        \
  X(player_hurt_x1, F32, 0x988)                                                                                        \
  X(player_hurt_y1, F32, 0x98C)                                                                                        \
  X(player_ctrl_stats, PTR, 0x58)     /* the stats block */                                                             \
  X(player_ctrl_state, U32, 0x23C)                                                                                     \
  X(player_ctrl_prev_state, U32, 0x240)                                                                               \
  X(player_ctrl_next_state, U32, 0x244) /* the state the next update enters (written to change state) */               \
  X(player_ctrl_facing_left, U32, 0x250) /* 1: facing left */                                                           \
  X(player_stats_hp, F32, 0x4)                                                                                         \
  X(player_stats_mp, F32, 0x8)                                                                                         \
  X(player_stats_hp_max_base, F32, 0x10)                                                                               \
  X(player_stats_mp_max_base, F32, 0x14)                                                                               \
  X(player_stats_hp_max_bonus, F32, 0x1C)                                                                              \
  X(player_stats_mp_max_bonus, F32, 0x20)                                                                              \
  X(player_list_handles, PTR, 0x14)   /* 6 entity handles */                                                            \
  X(enemy_x, F32, 0x58)                                                                                                \
  X(enemy_y, F32, 0x5C)                                                                                                \
  X(enemy_target_x, F32, 0x60)                                                                                         \
  X(enemy_target_y, F32, 0x64)                                                                                         \
  X(enemy_facing, F32, 0x78)          /* < 0: left */                                                                   \
  X(enemy_vx, F32, 0x80)                                                                                               \
  X(enemy_vy, F32, 0x84)                                                                                               \
  X(enemy_hp, F32, 0x98)                                                                                               \
  X(enemy_hp_max, F32, 0x9C)                                                                                           \
  X(enemy_dead, U8, 0x17)                                                                                              \
  X(enemy_net_id, U16, 0x228)         /* the online id (esync) */                                                       \
  X(enemy_dying, U8, 0x1D2)                                                                                            \
  X(stage_world_map, PTR, 0x10)       /* the map header */                                                              \
  X(stage_world_cells, PTR, 0x14)     /* u16 a cell: low byte the code, high byte the room */                           \
  X(stage_world_overlay, PTR, 0x18)   /* a byte a cell: the overlay code (0: none) */                                   \
  X(map_header_width, U16, 0x4)       /* cells */                                                                       \
  X(map_header_height, U16, 0x6)                                                                                       \
  X(camera_zoom, F32, 0x298)                                                                                           \
  X(camera_scroll_x, F32, 0x2E0)                                                                                       \
  X(camera_scroll_y, F32, 0x2E4)                                                                                       \
  X(camera_shake_x, F32, 0x2E8)                                                                                        \
  X(camera_shake_y, F32, 0x2EC)                                                                                        \
  X(stage_manager_stage_index, S32, 0xC) /* the stage's place in the stage list */                                     \
  X(backbuffer_height, S32, 0x0)                                                                                       \
  X(backbuffer_width, S32, 0xC)                                                                                        \
  X(game_guard, U32, 0x5E00)          /* bit 0: the game object is built (82223348's guard word, 0x82939388) */          \
  X(save_button_layout, U8, 0x0)      /* the button layout (0-8) */                                                     \
  X(save_equip, U32, 0x28)            /* + (character - 1) * 60 + slot * 4: the loadout's item ids */                    \
  X(save_inventory, U8, 0x3E8)        /* + item id (< 0x208B): copies << 4 */                                           \
  X(save_playtime, U32, 0x2478)       /* + (character - 1) * 4: seconds */                                              \
  X(save_mastery, U32, 0x2638)        /* + (character - 1) * 200 + index * 4 (50 words) */                              \
  X(save_slot14_count, U8, 0x32B8)    /* + (character - 1): the consumable slot's count byte */

namespace gc {

enum class G : uint8_t {
#define GC_X(n, k, a) n,
  GC_GLOBALS(GC_X)
#undef GC_X
};
enum class F : uint16_t {
#define GC_X(n, t, o) n,
  GC_FIELDS(GC_X)
#undef GC_X
};
enum class FactType : uint8_t { U8, U16, U32, S32, F32, PTR };

struct GlobalFact {
  const char* name;
  bool slot;
  uint32_t addr;
};
struct FieldFact {
  const char* name;
  FactType type;
  uint32_t at;
};
inline constexpr GlobalFact kGlobalFacts[] = {
#define GC_X(n, k, a) {#n, #k[0] == 'S', a},
    GC_GLOBALS(GC_X)
#undef GC_X
};
inline constexpr FieldFact kFieldFacts[] = {
#define GC_X(n, t, o) {#n, FactType::t, o},
    GC_FIELDS(GC_X)
#undef GC_X
};
inline constexpr int kGlobalFactCount = sizeof kGlobalFacts / sizeof kGlobalFacts[0];
inline constexpr int kFieldFactCount = sizeof kFieldFacts / sizeof kFieldFacts[0];

}  // namespace gc
