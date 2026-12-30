// OpenHoD game API: JSON values (json.h).
#include "json.h"

#include <cmath>
#include <cstdio>
#include <cstdlib>

namespace hod::api::json {

bool Value::is_integer() const {
  return type_ == Type::kNumber && std::isfinite(n_) && std::floor(n_) == n_ && std::fabs(n_) <= 9007199254740992.0;
}

const Value* Value::Find(std::string_view key) const {
  if (type_ != Type::kObject) return nullptr;
  for (size_t i = 0; i < keys_.size(); i++)
    if (keys_[i] == key) return &items_[i];
  return nullptr;
}

Value& Value::Set(std::string key, Value v) {
  if (type_ != Type::kObject) *this = Object();
  for (size_t i = 0; i < keys_.size(); i++) {
    if (keys_[i] == key) {
      items_[i] = std::move(v);
      return *this;
    }
  }
  keys_.push_back(std::move(key));
  items_.push_back(std::move(v));
  return *this;
}

Value& Value::Push(Value v) {
  if (type_ != Type::kArray) *this = Array();
  items_.push_back(std::move(v));
  return *this;
}

bool Value::operator==(const Value& o) const {
  if (type_ != o.type_) return false;
  switch (type_) {
    case Type::kNull:
      return true;
    case Type::kBool:
      return b_ == o.b_;
    case Type::kNumber:
      return n_ == o.n_;
    case Type::kString:
      return s_ == o.s_;
    case Type::kArray:
      return items_ == o.items_;
    case Type::kObject:
      return keys_ == o.keys_ && items_ == o.items_;
  }
  return false;
}

namespace {

void DumpString(const std::string& s, std::string* out) {
  out->push_back('"');
  for (unsigned char c : s) {
    switch (c) {
      case '"':
        *out += "\\\"";
        break;
      case '\\':
        *out += "\\\\";
        break;
      case '\n':
        *out += "\\n";
        break;
      case '\r':
        *out += "\\r";
        break;
      case '\t':
        *out += "\\t";
        break;
      default:
        if (c < 0x20) {
          char buf[8];
          std::snprintf(buf, sizeof buf, "\\u%04x", c);
          *out += buf;
        } else {
          out->push_back(static_cast<char>(c));
        }
    }
  }
  out->push_back('"');
}

void DumpTo(const Value& v, std::string* out) {
  switch (v.type()) {
    case Value::Type::kNull:
      *out += "null";
      return;
    case Value::Type::kBool:
      *out += v.as_bool() ? "true" : "false";
      return;
    case Value::Type::kNumber: {
      const double n = v.as_number();
      char buf[40];
      if (!std::isfinite(n)) {
        *out += "null";
      } else if (v.is_integer()) {
        std::snprintf(buf, sizeof buf, "%lld", static_cast<long long>(n));
        *out += buf;
      } else {
        // (an f32 the game keeps: 9 digits read back as the same f32; any other double: 17 digits)
        const bool f32 = static_cast<double>(static_cast<float>(n)) == n;
        std::snprintf(buf, sizeof buf, "%.9g", n);
        const double back = std::strtod(buf, nullptr);
        if (f32 ? static_cast<float>(back) != static_cast<float>(n) : back != n)
          std::snprintf(buf, sizeof buf, "%.17g", n);
        *out += buf;
      }
      return;
    }
    case Value::Type::kString:
      DumpString(v.as_string(), out);
      return;
    case Value::Type::kArray:
      out->push_back('[');
      for (size_t i = 0; i < v.size(); i++) {
        if (i) out->push_back(',');
        DumpTo(v[i], out);
      }
      out->push_back(']');
      return;
    case Value::Type::kObject:
      out->push_back('{');
      for (size_t i = 0; i < v.size(); i++) {
        if (i) out->push_back(',');
        DumpString(v.keys()[i], out);
        out->push_back(':');
        DumpTo(v[i], out);
      }
      out->push_back('}');
      return;
  }
}

class Parser {
 public:
  Parser(std::string_view t, int max_depth) : t_(t), max_depth_(max_depth) {}

  bool Run(Value* out, std::string* error) {
    Ws();
    if (!ParseValue(out, 0)) {
      *error = err_ + " at byte " + std::to_string(i_);
      return false;
    }
    Ws();
    if (i_ != t_.size()) {
      *error = "text after the value at byte " + std::to_string(i_);
      return false;
    }
    return true;
  }

 private:
  void Ws() {
    while (i_ < t_.size() && (t_[i_] == ' ' || t_[i_] == '\t' || t_[i_] == '\n' || t_[i_] == '\r')) i_++;
  }
  bool Fail(const char* why) {
    if (err_.empty()) err_ = why;
    return false;
  }
  bool Lit(const char* word) {
    const std::string_view w(word);
    if (t_.substr(i_, w.size()) != w) return Fail("bad literal");
    i_ += w.size();
    return true;
  }
  static int Hex(char c) {
    if (c >= '0' && c <= '9') return c - '0';
    if (c >= 'a' && c <= 'f') return c - 'a' + 10;
    if (c >= 'A' && c <= 'F') return c - 'A' + 10;
    return -1;
  }
  bool Hex4(uint32_t* u) {
    if (i_ + 4 > t_.size()) return Fail("short \\u escape");
    *u = 0;
    for (int k = 0; k < 4; k++) {
      const int h = Hex(t_[i_ + k]);
      if (h < 0) return Fail("bad \\u escape");
      *u = (*u << 4) | static_cast<uint32_t>(h);
    }
    i_ += 4;
    return true;
  }
  static void Utf8(uint32_t cp, std::string* s) {
    if (cp < 0x80) {
      s->push_back(static_cast<char>(cp));
    } else if (cp < 0x800) {
      s->push_back(static_cast<char>(0xC0 | (cp >> 6)));
      s->push_back(static_cast<char>(0x80 | (cp & 0x3F)));
    } else if (cp < 0x10000) {
      s->push_back(static_cast<char>(0xE0 | (cp >> 12)));
      s->push_back(static_cast<char>(0x80 | ((cp >> 6) & 0x3F)));
      s->push_back(static_cast<char>(0x80 | (cp & 0x3F)));
    } else {
      s->push_back(static_cast<char>(0xF0 | (cp >> 18)));
      s->push_back(static_cast<char>(0x80 | ((cp >> 12) & 0x3F)));
      s->push_back(static_cast<char>(0x80 | ((cp >> 6) & 0x3F)));
      s->push_back(static_cast<char>(0x80 | (cp & 0x3F)));
    }
  }
  bool ParseString(std::string* s) {
    i_++;   // (the opening quote)
    while (true) {
      if (i_ >= t_.size()) return Fail("unterminated string");
      const unsigned char c = static_cast<unsigned char>(t_[i_++]);
      if (c == '"') return true;
      if (c < 0x20) return Fail("control character in a string");
      if (c != '\\') {
        s->push_back(static_cast<char>(c));
        continue;
      }
      if (i_ >= t_.size()) return Fail("unterminated escape");
      const char e = t_[i_++];
      switch (e) {
        case '"':
        case '\\':
        case '/':
          s->push_back(e);
          break;
        case 'b':
          s->push_back('\b');
          break;
        case 'f':
          s->push_back('\f');
          break;
        case 'n':
          s->push_back('\n');
          break;
        case 'r':
          s->push_back('\r');
          break;
        case 't':
          s->push_back('\t');
          break;
        case 'u': {
          uint32_t u;
          if (!Hex4(&u)) return false;
          if (u >= 0xD800 && u < 0xDC00) {
            uint32_t lo;
            if (t_.substr(i_, 2) != "\\u") return Fail("lone surrogate");
            i_ += 2;
            if (!Hex4(&lo)) return false;
            if (lo < 0xDC00 || lo >= 0xE000) return Fail("bad surrogate pair");
            u = 0x10000 + ((u - 0xD800) << 10) + (lo - 0xDC00);
          } else if (u >= 0xDC00 && u < 0xE000) {
            return Fail("lone surrogate");
          }
          Utf8(u, s);
          break;
        }
        default:
          return Fail("bad escape");
      }
    }
  }
  bool ParseNumber(Value* out) {
    const size_t start = i_;
    if (t_[i_] == '-') i_++;
    if (i_ >= t_.size()) return Fail("bad number");
    if (t_[i_] == '0') {
      i_++;
    } else if (t_[i_] >= '1' && t_[i_] <= '9') {
      while (i_ < t_.size() && t_[i_] >= '0' && t_[i_] <= '9') i_++;
    } else {
      return Fail("bad number");
    }
    if (i_ < t_.size() && t_[i_] == '.') {
      i_++;
      if (i_ >= t_.size() || t_[i_] < '0' || t_[i_] > '9') return Fail("bad number");
      while (i_ < t_.size() && t_[i_] >= '0' && t_[i_] <= '9') i_++;
    }
    if (i_ < t_.size() && (t_[i_] == 'e' || t_[i_] == 'E')) {
      i_++;
      if (i_ < t_.size() && (t_[i_] == '+' || t_[i_] == '-')) i_++;
      if (i_ >= t_.size() || t_[i_] < '0' || t_[i_] > '9') return Fail("bad number");
      while (i_ < t_.size() && t_[i_] >= '0' && t_[i_] <= '9') i_++;
    }
    const std::string text(t_.substr(start, i_ - start));
    const double n = std::strtod(text.c_str(), nullptr);
    if (!std::isfinite(n)) return Fail("number out of range");
    *out = Value(n);
    return true;
  }
  bool ParseValue(Value* out, int depth) {
    if (depth > max_depth_) return Fail("nested too deep");
    if (i_ >= t_.size()) return Fail("no value");
    const char c = t_[i_];
    if (c == 'n') {
      if (!Lit("null")) return false;
      *out = Value();
      return true;
    }
    if (c == 't') {
      if (!Lit("true")) return false;
      *out = Value(true);
      return true;
    }
    if (c == 'f') {
      if (!Lit("false")) return false;
      *out = Value(false);
      return true;
    }
    if (c == '"') {
      std::string s;
      if (!ParseString(&s)) return false;
      *out = Value(std::move(s));
      return true;
    }
    if (c == '-' || (c >= '0' && c <= '9')) return ParseNumber(out);
    if (c == '[') {
      i_++;
      *out = Value::Array();
      Ws();
      if (i_ < t_.size() && t_[i_] == ']') {
        i_++;
        return true;
      }
      while (true) {
        Value item;
        Ws();
        if (!ParseValue(&item, depth + 1)) return false;
        out->Push(std::move(item));
        Ws();
        if (i_ >= t_.size()) return Fail("unterminated array");
        if (t_[i_] == ',') {
          i_++;
          continue;
        }
        if (t_[i_] == ']') {
          i_++;
          return true;
        }
        return Fail("expected , or ]");
      }
    }
    if (c == '{') {
      i_++;
      *out = Value::Object();
      Ws();
      if (i_ < t_.size() && t_[i_] == '}') {
        i_++;
        return true;
      }
      while (true) {
        Ws();
        if (i_ >= t_.size() || t_[i_] != '"') return Fail("expected a key");
        std::string key;
        if (!ParseString(&key)) return false;
        Ws();
        if (i_ >= t_.size() || t_[i_] != ':') return Fail("expected :");
        i_++;
        Ws();
        Value item;
        if (!ParseValue(&item, depth + 1)) return false;
        out->Set(std::move(key), std::move(item));
        Ws();
        if (i_ >= t_.size()) return Fail("unterminated object");
        if (t_[i_] == ',') {
          i_++;
          continue;
        }
        if (t_[i_] == '}') {
          i_++;
          return true;
        }
        return Fail("expected , or }");
      }
    }
    return Fail("unexpected character");
  }

  std::string_view t_;
  size_t i_ = 0;
  int max_depth_;
  std::string err_;
};

}  // namespace

std::string Dump(const Value& v) {
  std::string out;
  DumpTo(v, &out);
  return out;
}

bool Parse(std::string_view text, Value* out, std::string* error, int max_depth, size_t max_bytes) {
  std::string scratch;
  if (!error) error = &scratch;
  if (text.size() > max_bytes) {
    *error = "text longer than " + std::to_string(max_bytes) + " bytes";
    return false;
  }
  Value v;
  Parser p(text, max_depth);
  if (!p.Run(&v, error)) return false;
  *out = std::move(v);
  return true;
}

}  // namespace hod::api::json
