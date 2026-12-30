// OpenHoD: a small strict JSON reader for the tools' declaration files (openhod_ids.json, mod.json). Read-only; RFC
// 8259 values, UTF-8 text, \u escapes (surrogate pairs joined; a lone surrogate is refused). Depth and size are
// bounded, so a broken or hostile file is refused, never a crash.
#pragma once

#include <cstddef>
#include <cstdint>
#include <string>
#include <string_view>
#include <utility>
#include <vector>

namespace hod::json {

struct Value {
  enum class Type : uint8_t { Null, Bool, Number, String, Array, Object };
  Type type = Type::Null;
  bool boolean = false;
  double number = 0;
  std::string text;                                   // String
  std::vector<Value> items;                           // Array
  std::vector<std::pair<std::string, Value>> fields;  // Object, in file order (a repeated key: the last wins in Get)

  // (defined below, once Value is complete: libstdc++ refuses a vector's destructor of a pair that holds a Value before)
  Value();
  ~Value();
  Value(const Value&);
  Value(Value&&) noexcept;
  Value& operator=(const Value&);
  Value& operator=(Value&&) noexcept;

  bool IsObject() const { return type == Type::Object; }
  bool IsArray() const { return type == Type::Array; }
  bool IsString() const { return type == Type::String; }
  // A field of an object, or nullptr.
  const Value* Get(std::string_view key) const;
  // The text of a string field, or `def`.
  std::string Str(std::string_view key, const std::string& def = "") const;
  // A bool field, or `def`.
  bool Bool(std::string_view key, bool def) const;
};

inline Value::Value() = default;
inline Value::~Value() = default;
inline Value::Value(const Value&) = default;
inline Value::Value(Value&&) noexcept = default;
inline Value& Value::operator=(const Value&) = default;
inline Value& Value::operator=(Value&&) noexcept = default;

inline constexpr size_t kMaxBytes = 16u << 20;
inline constexpr int kMaxDepth = 64;

// Parses one JSON text (a leading UTF-8 BOM is allowed). False with *error set when it isn't valid.
bool Parse(std::string_view text, Value* out, std::string* error);

}  // namespace hod::json
