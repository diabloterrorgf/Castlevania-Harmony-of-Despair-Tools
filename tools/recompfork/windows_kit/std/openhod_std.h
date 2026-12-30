// OpenHoD: the little of the C and C++ standard library that the game's translated code and the SDK's headers under it use
// (rex/ppc/context.h, fpu.h, vmx.h, mmio.h, types.h). Written for this; nothing of it comes from another library. With it the
// player's PC needs no Windows or C++ development kit. For Clang only: most of it is the compiler's own built-in functions.
#pragma once

#include <stddef.h>
#include <stdint.h>
#include <limits.h>
#include <float.h>

extern "C" {
void* __cdecl memcpy(void* __restrict, const void* __restrict, size_t);
void* __cdecl memmove(void*, const void*, size_t);
void* __cdecl memset(void*, int, size_t);
int __cdecl memcmp(const void*, const void*, size_t);
size_t __cdecl strlen(const char*);
double __cdecl fma(double, double, double);
float __cdecl fmaf(float, float, float);
double __cdecl sqrt(double);
float __cdecl sqrtf(float);
double __cdecl pow(double, double);
double __cdecl floor(double);
double __cdecl ceil(double);
float __cdecl floorf(float);
float __cdecl ceilf(float);
[[noreturn]] void __cdecl abort();
void* __cdecl malloc(size_t);
void __cdecl free(void*);
void* __cdecl _aligned_malloc(size_t, size_t);
void __cdecl _aligned_free(void*);
}

#define assert(x) ((void)0)

namespace std {

using ::int8_t; using ::int16_t; using ::int32_t; using ::int64_t;
using ::uint8_t; using ::uint16_t; using ::uint32_t; using ::uint64_t;
using ::intptr_t; using ::uintptr_t;
using ::size_t; using ::ptrdiff_t; using ::max_align_t;
using nullptr_t = decltype(nullptr);
using ::memcpy; using ::memmove; using ::memset; using ::memcmp; using ::strlen; using ::abort;

// ---- type traits
template <class T, T V> struct integral_constant { static constexpr T value = V; using value_type = T; constexpr operator T() const { return V; } };
template <bool B> using bool_constant = integral_constant<bool, B>;
using true_type = bool_constant<true>;
using false_type = bool_constant<false>;
template <class T> struct type_identity { using type = T; };
template <bool B, class T = void> struct enable_if {};
template <class T> struct enable_if<true, T> { using type = T; };
template <bool B, class T = void> using enable_if_t = typename enable_if<B, T>::type;
template <bool B, class T, class F> struct conditional { using type = T; };
template <class T, class F> struct conditional<false, T, F> { using type = F; };
template <bool B, class T, class F> using conditional_t = typename conditional<B, T, F>::type;
template <class...> using void_t = void;
template <class T, class U> inline constexpr bool is_same_v = __is_same(T, U);
template <class T, class U> struct is_same : bool_constant<__is_same(T, U)> {};
template <class T> using remove_reference_t = __remove_reference_t(T);
template <class T> struct remove_reference { using type = __remove_reference_t(T); };
template <class T> using remove_cv_t = __remove_cv(T);
template <class T> using remove_const_t = __remove_const(T);
template <class T> using remove_cvref_t = __remove_cvref(T);
template <class T> using remove_pointer_t = __remove_pointer(T);
template <class T> using decay_t = __decay(T);
template <class T> using make_unsigned_t = __make_unsigned(T);
template <class T> using make_signed_t = __make_signed(T);
template <class T> struct make_unsigned { using type = __make_unsigned(T); };
template <class T> struct make_signed { using type = __make_signed(T); };
template <class T> using underlying_type_t = __underlying_type(T);
template <class T> struct add_const { using type = const T; };
template <class T> inline constexpr bool is_integral_v = __is_integral(T);
template <class T> inline constexpr bool is_floating_point_v = __is_floating_point(T);
template <class T> inline constexpr bool is_arithmetic_v = __is_arithmetic(T);
template <class T> inline constexpr bool is_signed_v = __is_signed(T);
template <class T> inline constexpr bool is_unsigned_v = __is_unsigned(T);
template <class T> inline constexpr bool is_enum_v = __is_enum(T);
template <class T> inline constexpr bool is_pointer_v = __is_pointer(T);
template <class T> inline constexpr bool is_void_v = __is_void(T);
template <class T> inline constexpr bool is_trivially_copyable_v = __is_trivially_copyable(T);
template <class T> inline constexpr bool is_standard_layout_v = __is_standard_layout(T);
template <class T> inline constexpr bool is_trivially_destructible_v = __is_trivially_destructible(T);
template <class T, class U> inline constexpr bool is_convertible_v = __is_convertible(T, U);
template <class T> struct is_integral : bool_constant<__is_integral(T)> {};
template <class T> struct is_floating_point : bool_constant<__is_floating_point(T)> {};
constexpr bool is_constant_evaluated() noexcept { return __builtin_is_constant_evaluated(); }
template <class T> T&& declval() noexcept;

// ---- concepts
template <class T, class U> concept same_as = is_same_v<T, U> && is_same_v<U, T>;
template <class T> concept integral = is_integral_v<T>;
template <class T> concept signed_integral = is_integral_v<T> && is_signed_v<T>;
template <class T> concept unsigned_integral = is_integral_v<T> && !is_signed_v<T>;
template <class T> concept floating_point = is_floating_point_v<T>;
template <class T, class U> concept convertible_to = is_convertible_v<T, U>;

// ---- utility
template <class T> constexpr T&& forward(remove_reference_t<T>& v) noexcept { return static_cast<T&&>(v); }
template <class T> constexpr T&& forward(remove_reference_t<T>&& v) noexcept { return static_cast<T&&>(v); }
template <class T> constexpr remove_reference_t<T>&& move(T&& v) noexcept { return static_cast<remove_reference_t<T>&&>(v); }
template <class T> constexpr void swap(T& a, T& b) noexcept { T t = static_cast<T&&>(a); a = static_cast<T&&>(b); b = static_cast<T&&>(t); }
template <class E> constexpr underlying_type_t<E> to_underlying(E e) noexcept { return static_cast<underlying_type_t<E>>(e); }
template <class T> constexpr T* addressof(T& v) noexcept { return __builtin_addressof(v); }
[[noreturn]] inline void unreachable() { __builtin_unreachable(); }
template <class T> constexpr const T& min(const T& a, const T& b) { return b < a ? b : a; }
template <class T> constexpr const T& max(const T& a, const T& b) { return a < b ? b : a; }
template <class T> constexpr const T& clamp(const T& v, const T& lo, const T& hi) { return v < lo ? lo : hi < v ? hi : v; }

// ---- bit
enum class endian { little = 0, big = 1, native = little };
template <class To, class From> constexpr To bit_cast(const From& v) noexcept { return __builtin_bit_cast(To, v); }
template <class T> constexpr T byteswap(T v) noexcept {
  if constexpr (sizeof(T) == 1) return v;
  else if constexpr (sizeof(T) == 2) return static_cast<T>(__builtin_bswap16(static_cast<unsigned short>(v)));
  else if constexpr (sizeof(T) == 4) return static_cast<T>(__builtin_bswap32(static_cast<unsigned>(v)));
  else return static_cast<T>(__builtin_bswap64(static_cast<unsigned long long>(v)));
}
template <class T> constexpr int countl_zero(T v) noexcept { return __builtin_clzg(v, static_cast<int>(sizeof(T) * 8)); }
template <class T> constexpr int countr_zero(T v) noexcept { return __builtin_ctzg(v, static_cast<int>(sizeof(T) * 8)); }
template <class T> constexpr int popcount(T v) noexcept { return __builtin_popcountg(v); }
template <class T> constexpr int bit_width(T v) noexcept { return static_cast<int>(sizeof(T) * 8) - countl_zero(v); }
template <class T> constexpr T rotl(T v, int s) noexcept { constexpr int n = sizeof(T) * 8; s &= n - 1; return s ? static_cast<T>((v << s) | (v >> (n - s))) : v; }
template <class T> constexpr T rotr(T v, int s) noexcept { constexpr int n = sizeof(T) * 8; s &= n - 1; return s ? static_cast<T>((v >> s) | (v << (n - s))) : v; }

// ---- math
using ::fma;
inline float fma(float a, float b, float c) noexcept { return ::fmaf(a, b, c); }
using ::sqrt;
inline float sqrt(float v) noexcept { return ::sqrtf(v); }
constexpr bool isnan(double v) noexcept { return __builtin_isnan(v); }
constexpr bool isnan(float v) noexcept { return __builtin_isnan(v); }
constexpr bool isinf(double v) noexcept { return __builtin_isinf(v); }
constexpr bool isinf(float v) noexcept { return __builtin_isinf(v); }
constexpr bool signbit(double v) noexcept { return __builtin_signbit(v); }
constexpr bool signbit(float v) noexcept { return __builtin_signbit(v); }
constexpr double abs(double v) noexcept { return __builtin_fabs(v); }
constexpr float abs(float v) noexcept { return __builtin_fabsf(v); }
constexpr double fabs(double v) noexcept { return __builtin_fabs(v); }
constexpr float fabs(float v) noexcept { return __builtin_fabsf(v); }
using ::pow;
using ::floor;
using ::ceil;
inline float floor(float v) noexcept { return ::floorf(v); }
inline float ceil(float v) noexcept { return ::ceilf(v); }
template <class T> struct numeric_limits;
template <> struct numeric_limits<float> { static constexpr float quiet_NaN() { return __builtin_nanf(""); } static constexpr float infinity() { return __builtin_huge_valf(); } static constexpr float max() { return FLT_MAX; } static constexpr float min() { return FLT_MIN; } };
template <> struct numeric_limits<double> { static constexpr double quiet_NaN() { return __builtin_nan(""); } static constexpr double infinity() { return __builtin_huge_val(); } static constexpr double max() { return DBL_MAX; } static constexpr double min() { return DBL_MIN; } };
template <class T> requires is_integral_v<T> struct numeric_limits<T> {
  static constexpr T max() { return is_signed_v<T> ? static_cast<T>((static_cast<make_unsigned_t<T>>(~static_cast<make_unsigned_t<T>>(0))) >> 1) : static_cast<T>(~static_cast<T>(0)); }
  static constexpr T min() { return is_signed_v<T> ? static_cast<T>(-max() - 1) : T(0); }
};

// ---- atomics
enum class memory_order : int { relaxed, consume, acquire, release, acq_rel, seq_cst };
inline constexpr memory_order memory_order_relaxed = memory_order::relaxed, memory_order_consume = memory_order::consume, memory_order_acquire = memory_order::acquire,
    memory_order_release = memory_order::release, memory_order_acq_rel = memory_order::acq_rel, memory_order_seq_cst = memory_order::seq_cst;
#define OPENHOD_ATOMIC(P, C)                                                                                                                                      \
  T load(memory_order o = memory_order_seq_cst) const noexcept { T r; __atomic_load(P, __builtin_addressof(r), static_cast<int>(o)); return r; }                  \
  void store(T v, memory_order o = memory_order_seq_cst) C noexcept { __atomic_store(P, __builtin_addressof(v), static_cast<int>(o)); }                           \
  T exchange(T v, memory_order o = memory_order_seq_cst) C noexcept { T r; __atomic_exchange(P, __builtin_addressof(v), __builtin_addressof(r), static_cast<int>(o)); return r; } \
  bool compare_exchange_strong(T& e, T d, memory_order s, memory_order f) C noexcept { return __atomic_compare_exchange(P, __builtin_addressof(e), __builtin_addressof(d), false, static_cast<int>(s), static_cast<int>(f)); } \
  bool compare_exchange_strong(T& e, T d, memory_order o = memory_order_seq_cst) C noexcept { return __atomic_compare_exchange(P, __builtin_addressof(e), __builtin_addressof(d), false, static_cast<int>(o), static_cast<int>(o == memory_order_acq_rel ? memory_order_acquire : o == memory_order_release ? memory_order_relaxed : o)); } \
  bool compare_exchange_weak(T& e, T d, memory_order o = memory_order_seq_cst) C noexcept { return compare_exchange_strong(e, d, o); }                            \
  T fetch_add(T v, memory_order o = memory_order_seq_cst) C noexcept { return __atomic_fetch_add(P, v, static_cast<int>(o)); }                                     \
  T fetch_sub(T v, memory_order o = memory_order_seq_cst) C noexcept { return __atomic_fetch_sub(P, v, static_cast<int>(o)); }                                     \
  operator T() const noexcept { return load(); }
template <class T> struct atomic {
  static constexpr bool is_always_lock_free = sizeof(T) <= 8;
  constexpr atomic() noexcept : v_() {}
  constexpr atomic(T v) noexcept : v_(v) {}
  atomic(const atomic&) = delete;
  atomic& operator=(const atomic&) = delete;
  T operator=(T v) noexcept { store(v); return v; }
  OPENHOD_ATOMIC(__builtin_addressof(v_), )
 private:
  alignas(sizeof(T)) T v_;
};
template <class T> struct atomic_ref {
  static constexpr bool is_always_lock_free = sizeof(T) <= 8;
  static constexpr size_t required_alignment = sizeof(T);
  explicit atomic_ref(T& v) noexcept : p_(__builtin_addressof(v)) {}
  OPENHOD_ATOMIC(p_, const)
 private:
  T* p_;
};
#undef OPENHOD_ATOMIC
// The full fence is a locked addition on the stack: as strong as Clang's own, and the same instruction as in our own Windows build.
inline void atomic_thread_fence(memory_order o) noexcept {
  if (o == memory_order::seq_cst) {
    volatile long on_the_stack;
    __atomic_signal_fence(__ATOMIC_SEQ_CST);
    (void)__atomic_fetch_add(&on_the_stack, 1, __ATOMIC_SEQ_CST);
    __atomic_signal_fence(__ATOMIC_SEQ_CST);
  } else {
    __atomic_thread_fence(static_cast<int>(o));
  }
}
inline void atomic_signal_fence(memory_order o) noexcept { __atomic_signal_fence(static_cast<int>(o)); }

// ---- containers without memory of their own
template <class T> class initializer_list {
 public:
  constexpr initializer_list() noexcept : first_(nullptr), last_(nullptr) {}
  constexpr initializer_list(const T* a, const T* b) noexcept : first_(a), last_(b) {}
  constexpr const T* begin() const noexcept { return first_; }
  constexpr const T* end() const noexcept { return last_; }
  constexpr size_t size() const noexcept { return static_cast<size_t>(last_ - first_); }
 private:
  const T *first_, *last_;
};
template <class T, size_t N> struct array {
  T _Elems[N];
  constexpr T& operator[](size_t i) noexcept { return _Elems[i]; }
  constexpr const T& operator[](size_t i) const noexcept { return _Elems[i]; }
  constexpr T* data() noexcept { return _Elems; }
  constexpr const T* data() const noexcept { return _Elems; }
  constexpr size_t size() const noexcept { return N; }
  constexpr T* begin() noexcept { return _Elems; }
  constexpr T* end() noexcept { return _Elems + N; }
  constexpr const T* begin() const noexcept { return _Elems; }
  constexpr const T* end() const noexcept { return _Elems + N; }
};
inline constexpr size_t dynamic_extent = static_cast<size_t>(-1);
template <class T, size_t E = dynamic_extent> class span {
 public:
  constexpr span() noexcept : p_(nullptr), n_(0) {}
  constexpr span(T* p, size_t n) noexcept : p_(p), n_(n) {}
  constexpr span(T* a, T* b) noexcept : p_(a), n_(static_cast<size_t>(b - a)) {}
  constexpr T* data() const noexcept { return p_; }
  constexpr size_t size() const noexcept { return n_; }
  constexpr T& operator[](size_t i) const noexcept { return p_[i]; }
 private:
  T* p_;
  size_t n_;
};
template <class C> struct char_traits;
template <class C, class R = char_traits<C>> class basic_string_view {
 public:
  constexpr basic_string_view() noexcept : p_(nullptr), n_(0) {}
  constexpr basic_string_view(const C* p, size_t n) noexcept : p_(p), n_(n) {}
  constexpr basic_string_view(const C* p) noexcept : p_(p), n_(__builtin_strlen(p)) {}
  constexpr const C* data() const noexcept { return p_; }
  constexpr size_t size() const noexcept { return n_; }
 private:
  const C* p_;
  size_t n_;
};
using string_view = basic_string_view<char>;
struct nullopt_t { explicit constexpr nullopt_t(int) {} };
inline constexpr nullopt_t nullopt{0};
template <class T> class optional {
 public:
  constexpr optional() noexcept : v_(), on_(false) {}
  constexpr optional(nullopt_t) noexcept : v_(), on_(false) {}
  constexpr optional(T v) noexcept : v_(v), on_(true) {}
  constexpr bool has_value() const noexcept { return on_; }
  constexpr explicit operator bool() const noexcept { return on_; }
  constexpr const T& operator*() const noexcept { return v_; }
 private:
  T v_;
  bool on_;
};
}  // namespace std
