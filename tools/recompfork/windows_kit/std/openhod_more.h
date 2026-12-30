// OpenHoD: what the AI engine of enemies with a module (tools/enemyai) needs beyond openhod_std.h: a few maths functions, snprintf and a
// table of values by their number. Written for this, as openhod_std.h. The game's own translated files use none of it.
#pragma once
#include <openhod_std.h>
#include <stdarg.h>

inline void* __cdecl operator new(size_t, void* at) noexcept { return at; }
void* __cdecl operator new(size_t);
void __cdecl operator delete(void*, size_t) noexcept;

extern "C" {
double __cdecl sin(double);
double __cdecl cos(double);
double __cdecl atan2(double, double);
double __cdecl fmod(double, double);
double __cdecl hypot(double, double);
double __cdecl round(double);
float __cdecl sinf(float);
float __cdecl cosf(float);
float __cdecl atan2f(float, float);
float __cdecl fmodf(float, float);
int __cdecl strcmp(const char*, const char*);
int __cdecl strncmp(const char*, const char*, size_t);
char* __cdecl strchr(const char*, int);
char* __cdecl strrchr(const char*, int);
size_t __cdecl strnlen(const char*, size_t);
__declspec(dllimport) int __cdecl __stdio_common_vsprintf(unsigned long long how, char* to, size_t room, const char* text, void* locale, va_list values);
__declspec(dllimport) int __cdecl __stdio_common_vsscanf(unsigned long long how, const char* from, size_t length, const char* text, void* locale, va_list values);
}

// (how = 2: as the C standard has it: always ended by a 0, the answer is the length the whole text has)
inline int vsnprintf(char* to, size_t room, const char* text, va_list values) { return __stdio_common_vsprintf(2, to, room, text, nullptr, values); }
__attribute__((format(printf, 3, 4))) inline int snprintf(char* to, size_t room, const char* text, ...) {
  va_list values;
  va_start(values, text);
  const int n = vsnprintf(to, room, text, values);
  va_end(values);
  return n;
}
__attribute__((format(scanf, 2, 3))) inline int sscanf(const char* from, const char* text, ...) {
  va_list values;
  va_start(values, text);
  const int n = __stdio_common_vsscanf(0, from, static_cast<size_t>(-1), text, nullptr, values);
  va_end(values);
  return n;
}

namespace std {
using ::sscanf; using ::strchr; using ::strrchr;
using ::strcmp; using ::strncmp; using ::snprintf; using ::vsnprintf;
constexpr bool isfinite(double v) noexcept { return __builtin_isfinite(v); }
constexpr bool isfinite(float v) noexcept { return __builtin_isfinite(v); }
using ::sin; using ::cos; using ::atan2; using ::fmod; using ::hypot; using ::round;
inline float sin(float v) noexcept { return ::sinf(v); }
inline float cos(float v) noexcept { return ::cosf(v); }
inline float atan2(float y, float x) noexcept { return ::atan2f(y, x); }
inline float fmod(float a, float b) noexcept { return ::fmodf(a, b); }
inline float hypot(float a, float b) noexcept { return static_cast<float>(::hypot(static_cast<double>(a), static_cast<double>(b))); }
inline float round(float v) noexcept { return static_cast<float>(::round(static_cast<double>(v))); }
constexpr double copysign(double a, double b) noexcept { return __builtin_copysign(a, b); }
constexpr float copysign(float a, float b) noexcept { return __builtin_copysignf(a, b); }
// (one of them no number: the other one)
constexpr double fmin(double a, double b) noexcept { return a != a ? b : b < a ? b : a; }
constexpr double fmax(double a, double b) noexcept { return a != a ? b : b > a ? b : a; }
constexpr float fmin(float a, float b) noexcept { return a != a ? b : b < a ? b : a; }
constexpr float fmax(float a, float b) noexcept { return a != a ? b : b > a ? b : a; }

template <class A, class B> struct pair { A first; B second; };
template <class I> constexpr I next(I i) { return ++i; }

// Values by a whole number. As the standard's: a value stays where it is until it is erased.
template <class K, class V> class unordered_map {
  static_assert(is_integral_v<K>);
  struct Node { Node* later; pair<const K, V> value; };

 public:
  using value_type = pair<const K, V>;
  class iterator {
   public:
    value_type& operator*() const noexcept { return node_->value; }
    value_type* operator->() const noexcept { return __builtin_addressof(node_->value); }
    iterator& operator++() noexcept { node_ = node_->later ? node_->later : of_->first(of_->place(node_->value.first) + 1); return *this; }
    bool operator==(const iterator& o) const noexcept { return node_ == o.node_; }
   private:
    friend unordered_map;
    iterator(const unordered_map* of, Node* node) noexcept : of_(of), node_(node) {}
    const unordered_map* of_;
    Node* node_;
  };
  unordered_map() noexcept = default;
  unordered_map(const unordered_map&) = delete;
  unordered_map& operator=(const unordered_map&) = delete;
  ~unordered_map() { clear(); ::free(rows_); }

  size_t size() const noexcept { return size_; }
  bool empty() const noexcept { return !size_; }
  iterator begin() noexcept { return {this, first(0)}; }
  iterator end() noexcept { return {this, nullptr}; }
  iterator find(K key) noexcept {
    Node* n = rows_ ? rows_[place(key)] : nullptr;
    while (n && n->value.first != key) n = n->later;
    return {this, n};
  }
  size_t count(K key) noexcept { return find(key).node_ != nullptr; }
  V& operator[](K key) {
    if (Node* n = find(key).node_) return n->value.second;
    if (size_ >= count_) grow();
    Node*& row = rows_[place(key)];
    row = new Node{row, {key, V()}};
    ++size_;
    return row->value.second;
  }
  size_t erase(K key) {
    if (!rows_) return 0;
    for (Node** at = &rows_[place(key)]; *at; at = &(*at)->later) {
      if ((*at)->value.first == key) { take_out(at); return 1; }
    }
    return 0;
  }
  iterator erase(iterator it) {
    iterator after = it;
    ++after;
    erase(it->first);
    return after;
  }
  void clear() noexcept {
    for (size_t i = 0; i < count_; ++i) while (rows_[i]) take_out(&rows_[i]);
  }

 private:
  size_t place(K key) const noexcept { return static_cast<size_t>((static_cast<unsigned long long>(key) * 0x9E3779B97F4A7C15ull) >> 32) & (count_ - 1); }
  Node* first(size_t row) const noexcept {
    for (; row < count_; ++row) if (rows_[row]) return rows_[row];
    return nullptr;
  }
  void take_out(Node** at) noexcept {
    Node* n = *at;
    *at = n->later;
    delete n;
    --size_;
  }
  void grow() {
    const size_t before = count_, now = before ? before * 2 : 16;
    Node** rows = static_cast<Node**>(::malloc(now * sizeof(Node*)));
    if (!rows) ::abort();
    memset(rows, 0, now * sizeof(Node*));
    Node** old = rows_;
    rows_ = rows;
    count_ = now;
    for (size_t i = 0; i < before; ++i) {
      while (Node* n = old[i]) {
        old[i] = n->later;
        Node*& row = rows_[place(n->value.first)];
        n->later = row;
        row = n;
      }
    }
    ::free(old);
  }
  Node** rows_ = nullptr;
  size_t count_ = 0, size_ = 0;
};
}  // namespace std
