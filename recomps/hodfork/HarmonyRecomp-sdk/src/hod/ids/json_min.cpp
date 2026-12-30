// OpenHoD: the small JSON reader (json_min.h).
#include "json_min.h"

#include <cstdlib>

namespace hod::json {

namespace {

struct Reader {
  std::string_view s;
  size_t i = 0;
  std::string err;

  bool Fail(const char* what) {
    if (err.empty()) err = std::string(what) + " at byte " + std::to_string(i);
    return false;
  }
  void Ws() {
    while (i < s.size() && (s[i] == ' ' || s[i] == '\t' || s[i] == '\n' || s[i] == '\r')) ++i;
  }
  bool Lit(std::string_view w) {
    if (s.substr(i, w.size()) != w) return Fail("bad literal");
    i += w.size();
    return true;
  }
  static void Utf8(uint32_t cp, std::string* o) {
    if (cp < 0x80) {
      *o += static_cast<char>(cp);
    } else if (cp < 0x800) {
      *o += static_cast<char>(0xC0 | (cp >> 6));
      *o += static_cast<char>(0x80 | (cp & 0x3F));
    } else if (cp < 0x10000) {
      *o += static_cast<char>(0xE0 | (cp >> 12));
      *o += static_cast<char>(0x80 | ((cp >> 6) & 0x3F));
      *o += static_cast<char>(0x80 | (cp & 0x3F));
    } else {
      *o += static_cast<char>(0xF0 | (cp >> 18));
      *o += static_cast<char>(0x80 | ((cp >> 12) & 0x3F));
      *o += static_cast<char>(0x80 | ((cp >> 6) & 0x3F));
      *o += static_cast<char>(0x80 | (cp & 0x3F));
    }
  }
  bool Hex4(uint32_t* v) {
    if (i + 4 > s.size()) return Fail("short \\u escape");
    uint32_t x = 0;
    for (int k = 0; k < 4; ++k) {
      const char c = s[i++];
      x <<= 4;
      if (c >= '0' && c <= '9') x |= c - '0';
      else if (c >= 'a' && c <= 'f') x |= c - 'a' + 10;
      else if (c >= 'A' && c <= 'F') x |= c - 'A' + 10;
      else return Fail("bad \\u escape");
    }
    *v = x;
    return true;
  }
  // UTF-8 well-formedness of one sequence starting at s[i] (a lead byte >= 0x80).
  bool Utf8Seq(std::string* o) {
    const auto b0 = static_cast<uint8_t>(s[i]);
    int n;
    uint32_t cp;
    if (b0 >= 0xC2 && b0 <= 0xDF) n = 1, cp = b0 & 0x1F;
    else if (b0 >= 0xE0 && b0 <= 0xEF) n = 2, cp = b0 & 0x0F;
    else if (b0 >= 0xF0 && b0 <= 0xF4) n = 3, cp = b0 & 0x07;
    else return Fail("text is not UTF-8");
    if (i + n >= s.size()) return Fail("text is not UTF-8");
    for (int k = 1; k <= n; ++k) {
      const auto b = static_cast<uint8_t>(s[i + k]);
      if ((b & 0xC0) != 0x80) return Fail("text is not UTF-8");
      cp = cp << 6 | (b & 0x3F);
    }
    if ((n == 2 && (cp < 0x800 || (cp >= 0xD800 && cp <= 0xDFFF))) || (n == 3 && (cp < 0x10000 || cp > 0x10FFFF)))
      return Fail("text is not UTF-8");
    o->append(s.data() + i, n + 1);
    i += n + 1;
    return true;
  }
  bool Str(std::string* o) {
    if (i >= s.size() || s[i] != '"') return Fail("expected a string");
    ++i;
    while (true) {
      if (i >= s.size()) return Fail("unterminated string");
      const char c = s[i];
      if (c == '"') {
        ++i;
        return true;
      }
      if (static_cast<uint8_t>(c) < 0x20) return Fail("control character in a string");
      if (static_cast<uint8_t>(c) >= 0x80) {
        if (!Utf8Seq(o)) return false;
        continue;
      }
      if (c != '\\') {
        *o += c;
        ++i;
        continue;
      }
      if (++i >= s.size()) return Fail("unterminated escape");
      const char e = s[i++];
      switch (e) {
        case '"': *o += '"'; break;
        case '\\': *o += '\\'; break;
        case '/': *o += '/'; break;
        case 'b': *o += '\b'; break;
        case 'f': *o += '\f'; break;
        case 'n': *o += '\n'; break;
        case 'r': *o += '\r'; break;
        case 't': *o += '\t'; break;
        case 'u': {
          uint32_t v;
          if (!Hex4(&v)) return false;
          if (v >= 0xDC00 && v <= 0xDFFF) return Fail("lone surrogate");
          if (v >= 0xD800 && v <= 0xDBFF) {
            uint32_t lo;
            if (s.substr(i, 2) != "\\u") return Fail("lone surrogate");
            i += 2;
            if (!Hex4(&lo)) return false;
            if (lo < 0xDC00 || lo > 0xDFFF) return Fail("lone surrogate");
            v = 0x10000 + ((v - 0xD800) << 10) + (lo - 0xDC00);
          }
          Utf8(v, o);
          break;
        }
        default: return Fail("bad escape");
      }
    }
  }
  bool Num(double* v) {
    const size_t st = i;
    if (i < s.size() && s[i] == '-') ++i;
    if (i >= s.size()) return Fail("bad number");
    if (s[i] == '0') {
      ++i;
    } else if (s[i] >= '1' && s[i] <= '9') {
      while (i < s.size() && s[i] >= '0' && s[i] <= '9') ++i;
    } else {
      return Fail("bad number");
    }
    if (i < s.size() && s[i] == '.') {
      ++i;
      if (i >= s.size() || s[i] < '0' || s[i] > '9') return Fail("bad number");
      while (i < s.size() && s[i] >= '0' && s[i] <= '9') ++i;
    }
    if (i < s.size() && (s[i] == 'e' || s[i] == 'E')) {
      ++i;
      if (i < s.size() && (s[i] == '+' || s[i] == '-')) ++i;
      if (i >= s.size() || s[i] < '0' || s[i] > '9') return Fail("bad number");
      while (i < s.size() && s[i] >= '0' && s[i] <= '9') ++i;
    }
    *v = std::strtod(std::string(s.substr(st, i - st)).c_str(), nullptr);
    return true;
  }
  bool Val(Value* v, int depth) {
    if (depth > kMaxDepth) return Fail("nested too deep");
    Ws();
    if (i >= s.size()) return Fail("expected a value");
    const char c = s[i];
    if (c == '{') {
      v->type = Value::Type::Object;
      ++i;
      Ws();
      if (i < s.size() && s[i] == '}') {
        ++i;
        return true;
      }
      while (true) {
        Ws();
        std::string k;
        if (!Str(&k)) return false;
        Ws();
        if (i >= s.size() || s[i] != ':') return Fail("expected ':'");
        ++i;
        Value x;
        if (!Val(&x, depth + 1)) return false;
        v->fields.emplace_back(std::move(k), std::move(x));
        Ws();
        if (i < s.size() && s[i] == ',') {
          ++i;
          continue;
        }
        if (i < s.size() && s[i] == '}') {
          ++i;
          return true;
        }
        return Fail("expected ',' or '}'");
      }
    }
    if (c == '[') {
      v->type = Value::Type::Array;
      ++i;
      Ws();
      if (i < s.size() && s[i] == ']') {
        ++i;
        return true;
      }
      while (true) {
        Value x;
        if (!Val(&x, depth + 1)) return false;
        v->items.push_back(std::move(x));
        Ws();
        if (i < s.size() && s[i] == ',') {
          ++i;
          continue;
        }
        if (i < s.size() && s[i] == ']') {
          ++i;
          return true;
        }
        return Fail("expected ',' or ']'");
      }
    }
    if (c == '"') {
      v->type = Value::Type::String;
      return Str(&v->text);
    }
    if (c == 't') {
      v->type = Value::Type::Bool;
      v->boolean = true;
      return Lit("true");
    }
    if (c == 'f') {
      v->type = Value::Type::Bool;
      return Lit("false");
    }
    if (c == 'n') {
      v->type = Value::Type::Null;
      return Lit("null");
    }
    v->type = Value::Type::Number;
    return Num(&v->number);
  }
};

}  // namespace

const Value* Value::Get(std::string_view key) const {
  if (type != Type::Object) return nullptr;
  const Value* found = nullptr;
  for (const auto& f : fields)
    if (f.first == key) found = &f.second;
  return found;
}

std::string Value::Str(std::string_view key, const std::string& def) const {
  const Value* v = Get(key);
  return v && v->type == Type::String ? v->text : def;
}

bool Value::Bool(std::string_view key, bool def) const {
  const Value* v = Get(key);
  return v && v->type == Type::Bool ? v->boolean : def;
}

bool Parse(std::string_view text, Value* out, std::string* error) {
  if (text.size() > kMaxBytes) {
    if (error) *error = "file too large";
    return false;
  }
  if (text.size() >= 3 && static_cast<uint8_t>(text[0]) == 0xEF && static_cast<uint8_t>(text[1]) == 0xBB &&
      static_cast<uint8_t>(text[2]) == 0xBF)
    text.remove_prefix(3);
  Reader r{text};
  Value v;
  if (!r.Val(&v, 0)) {
    if (error) *error = r.err;
    return false;
  }
  r.Ws();
  if (r.i != text.size()) {
    if (error) *error = "text after the value at byte " + std::to_string(r.i);
    return false;
  }
  if (out) *out = std::move(v);
  return true;
}

}  // namespace hod::json
