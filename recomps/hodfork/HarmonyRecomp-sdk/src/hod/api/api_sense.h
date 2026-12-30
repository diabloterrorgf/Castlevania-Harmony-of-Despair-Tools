// The reads Game-sense's autoplay needs (api_sense.cpp, T-sense-openhod-api) share these with api_reads.cpp.
#pragma once

#include <cstdint>
#include <map>
#include <optional>
#include <string>

#include "api.h"

namespace hod::api {

// player.get's and entity.get's fields of one object (api_reads.cpp).
json::Value PlayerFieldsOf(Ctx& c, uint32_t obj);
// An enemy's record index and UUID (API 6): its record's name (+0x50) in the game's record map, the map the game's
// own name lookup sub_8224B910 reads, then the identity registry. Built once per call (the map has ~200 nodes).
class RecordIds {
 public:
  explicit RecordIds(Ctx& c) : c_(c) {}
  void Set(json::Value* o, const std::optional<std::string>& name);

 private:
  Ctx& c_;
  bool built_ = false;
  std::map<std::string, uint32_t> index_of_;
};
// ids: also record and uuid, from the call's one RecordIds (a walk of the game's record map: not for every frame).
json::Value EnemyFieldsOf(Ctx& c, uint32_t obj, RecordIds* ids);
// The object an "h" argument names and its kind word, or the error to answer.
std::optional<Result> ResolveEntity(Ctx& c, const json::Value& args, uint32_t* kind, uint32_t* obj);

}  // namespace hod::api
