// OpenHoD game API: the JSON values the API's calls, replies, events and schema are made of (HoD Map Editor
// docs/research/OPENHOD_GAME_API.md §3.2). A small value type with a strict parser and a compact writer: the pipe
// (T-recomp-fork-api-pipe) moves these lines; in process they are the arguments and replies of hod::api calls.
//
// Strict JSON (RFC 8259): no comments, no trailing commas, no NaN or Infinity; a number that isn't finite is written as
// null. Objects keep their keys in insertion order (a repeated key in parsed text: the last one wins). Game-free.
#pragma once

#include <cstddef>
#include <cstdint>
#include <string>
#include <string_view>
#include <vector>

namespace hod::api::json {

class Value {
 public:
  enum class Type : uint8_t { kNull, kBool, kNumber, kString, kArray, kObject };

  Value() = default;
  Value(std::nullptr_t) {}
  Value(bool b) : type_(Type::kBool), b_(b) {}
  Value(double n) : type_(Type::kNumber), n_(n) {}
  Value(float n) : type_(Type::kNumber), n_(n) {}
  Value(int n) : type_(Type::kNumber), n_(n) {}
  Value(unsigned n) : type_(Type::kNumber), n_(n) {}
  Value(long n) : type_(Type::kNumber), n_(static_cast<double>(n)) {}
  Value(unsigned long n) : type_(Type::kNumber), n_(static_cast<double>(n)) {}
  Value(long long n) : type_(Type::kNumber), n_(static_cast<double>(n)) {}
  Value(unsigned long long n) : type_(Type::kNumber), n_(static_cast<double>(n)) {}
  Value(const char* s) : type_(Type::kString), s_(s ? s : "") {}
  Value(std::string s) : type_(Type::kString), s_(std::move(s)) {}
  Value(std::string_view s) : type_(Type::kString), s_(s) {}

  static Value Array() {
    Value v;
    v.type_ = Type::kArray;
    return v;
  }
  static Value Object() {
    Value v;
    v.type_ = Type::kObject;
    return v;
  }

  Type type() const { return type_; }
  bool is_null() const { return type_ == Type::kNull; }
  bool is_bool() const { return type_ == Type::kBool; }
  bool is_number() const { return type_ == Type::kNumber; }
  bool is_string() const { return type_ == Type::kString; }
  bool is_array() const { return type_ == Type::kArray; }
  bool is_object() const { return type_ == Type::kObject; }
  // A number with no fraction in [-2^53, 2^53].
  bool is_integer() const;

  bool as_bool() const { return type_ == Type::kBool && b_; }
  double as_number() const { return type_ == Type::kNumber ? n_ : 0.0; }
  int64_t as_int() const { return type_ == Type::kNumber ? static_cast<int64_t>(n_) : 0; }
  const std::string& as_string() const { return s_; }

  // Arrays: the items. Objects: the values (keys() holds their keys, same order).
  size_t size() const { return items_.size(); }
  const Value& operator[](size_t i) const { return items_[i]; }
  const std::vector<Value>& items() const { return items_; }
  const std::vector<std::string>& keys() const { return keys_; }

  // Objects: the value of a key, or null.
  const Value* Find(std::string_view key) const;
  // Objects: sets a key (replaces an existing one). Arrays: Push appends. Return *this for chaining.
  Value& Set(std::string key, Value v);
  Value& Push(Value v);

  bool operator==(const Value& o) const;
  bool operator!=(const Value& o) const { return !(*this == o); }

 private:
  Type type_ = Type::kNull;
  bool b_ = false;
  double n_ = 0;
  std::string s_;
  std::vector<Value> items_;
  std::vector<std::string> keys_;
};

// The compact text of a value (one line: no newline in it, strings escaped).
std::string Dump(const Value& v);

// Parses one JSON value (whitespace around it allowed, nothing else). false and *error set on bad text, too deep
// nesting (max_depth) or more than max_bytes.
bool Parse(std::string_view text, Value* out, std::string* error, int max_depth = 64, size_t max_bytes = 1 << 20);

}  // namespace hod::api::json
