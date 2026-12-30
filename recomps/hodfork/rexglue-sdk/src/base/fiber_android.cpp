// Fibers for Android, whose C library has no getcontext, makecontext or swapcontext.

#include <rex/platform.h>
static_assert(REX_PLATFORM_ANDROID, "This file is Android-only");

#include <rex/platform/thread.h>

#include <cassert>
#include <cstdint>
#include <cstring>
#include <memory>

#include <sys/mman.h>
#include <unistd.h>

// rex_fiber_switch(void** save, void* load) pushes the registers a call keeps and the floating
// point control word, stores the stack pointer in *save, and returns on the stack of load. Both
// stacks have the same layout, so one set of unwind rules holds before and after the change.
// Signal masks are not part of a switch.
//
// rex_fiber_start is the first return address of a new fiber. It ends the stack for an unwinder.
#if REX_ARCH_ARM64
__asm__(
    ".text\n"
    ".hidden rex_fiber_switch\n"
    ".globl rex_fiber_switch\n"
    ".type rex_fiber_switch, %function\n"
    ".p2align 4\n"
    "rex_fiber_switch:\n"
    ".cfi_startproc\n"
    "  sub sp, sp, #176\n"
    "  .cfi_def_cfa_offset 176\n"
    "  stp x19, x20, [sp, #0]\n"
    "  stp x21, x22, [sp, #16]\n"
    "  stp x23, x24, [sp, #32]\n"
    "  stp x25, x26, [sp, #48]\n"
    "  stp x27, x28, [sp, #64]\n"
    "  stp x29, x30, [sp, #80]\n"
    "  stp d8, d9, [sp, #96]\n"
    "  stp d10, d11, [sp, #112]\n"
    "  stp d12, d13, [sp, #128]\n"
    "  stp d14, d15, [sp, #144]\n"
    "  mrs x9, fpcr\n"
    "  str x9, [sp, #160]\n"
    "  .cfi_offset x19, -176\n"
    "  .cfi_offset x20, -168\n"
    "  .cfi_offset x21, -160\n"
    "  .cfi_offset x22, -152\n"
    "  .cfi_offset x23, -144\n"
    "  .cfi_offset x24, -136\n"
    "  .cfi_offset x25, -128\n"
    "  .cfi_offset x26, -120\n"
    "  .cfi_offset x27, -112\n"
    "  .cfi_offset x28, -104\n"
    "  .cfi_offset x29, -96\n"
    "  .cfi_offset x30, -88\n"
    "  mov x9, sp\n"
    "  str x9, [x0]\n"
    "  mov sp, x1\n"
    "  ldr x9, [sp, #160]\n"
    "  msr fpcr, x9\n"
    "  ldp d14, d15, [sp, #144]\n"
    "  ldp d12, d13, [sp, #128]\n"
    "  ldp d10, d11, [sp, #112]\n"
    "  ldp d8, d9, [sp, #96]\n"
    "  ldp x29, x30, [sp, #80]\n"
    "  ldp x27, x28, [sp, #64]\n"
    "  ldp x25, x26, [sp, #48]\n"
    "  ldp x23, x24, [sp, #32]\n"
    "  ldp x21, x22, [sp, #16]\n"
    "  ldp x19, x20, [sp, #0]\n"
    "  add sp, sp, #176\n"
    "  .cfi_def_cfa_offset 0\n"
    "  ret\n"
    ".cfi_endproc\n"
    ".size rex_fiber_switch, . - rex_fiber_switch\n"
    ".hidden rex_fiber_start\n"
    ".globl rex_fiber_start\n"
    ".type rex_fiber_start, %function\n"
    ".p2align 4\n"
    "rex_fiber_start:\n"
    ".cfi_startproc\n"
    "  .cfi_undefined x30\n"
    "  bl rex_fiber_run\n"
    "  brk #1\n"
    ".cfi_endproc\n"
    ".size rex_fiber_start, . - rex_fiber_start\n");
#elif REX_ARCH_AMD64
__asm__(
    ".text\n"
    ".hidden rex_fiber_switch\n"
    ".globl rex_fiber_switch\n"
    ".type rex_fiber_switch, @function\n"
    ".p2align 4\n"
    "rex_fiber_switch:\n"
    ".cfi_startproc\n"
    "  pushq %rbp\n"
    "  .cfi_adjust_cfa_offset 8\n"
    "  .cfi_rel_offset %rbp, 0\n"
    "  pushq %rbx\n"
    "  .cfi_adjust_cfa_offset 8\n"
    "  .cfi_rel_offset %rbx, 0\n"
    "  pushq %r12\n"
    "  .cfi_adjust_cfa_offset 8\n"
    "  .cfi_rel_offset %r12, 0\n"
    "  pushq %r13\n"
    "  .cfi_adjust_cfa_offset 8\n"
    "  .cfi_rel_offset %r13, 0\n"
    "  pushq %r14\n"
    "  .cfi_adjust_cfa_offset 8\n"
    "  .cfi_rel_offset %r14, 0\n"
    "  pushq %r15\n"
    "  .cfi_adjust_cfa_offset 8\n"
    "  .cfi_rel_offset %r15, 0\n"
    "  subq $8, %rsp\n"
    "  .cfi_adjust_cfa_offset 8\n"
    "  stmxcsr (%rsp)\n"
    "  fnstcw 4(%rsp)\n"
    "  movq %rsp, (%rdi)\n"
    "  movq %rsi, %rsp\n"
    "  ldmxcsr (%rsp)\n"
    "  fldcw 4(%rsp)\n"
    "  addq $8, %rsp\n"
    "  .cfi_adjust_cfa_offset -8\n"
    "  popq %r15\n"
    "  .cfi_adjust_cfa_offset -8\n"
    "  .cfi_restore %r15\n"
    "  popq %r14\n"
    "  .cfi_adjust_cfa_offset -8\n"
    "  .cfi_restore %r14\n"
    "  popq %r13\n"
    "  .cfi_adjust_cfa_offset -8\n"
    "  .cfi_restore %r13\n"
    "  popq %r12\n"
    "  .cfi_adjust_cfa_offset -8\n"
    "  .cfi_restore %r12\n"
    "  popq %rbx\n"
    "  .cfi_adjust_cfa_offset -8\n"
    "  .cfi_restore %rbx\n"
    "  popq %rbp\n"
    "  .cfi_adjust_cfa_offset -8\n"
    "  .cfi_restore %rbp\n"
    "  retq\n"
    ".cfi_endproc\n"
    ".size rex_fiber_switch, . - rex_fiber_switch\n"
    ".hidden rex_fiber_start\n"
    ".globl rex_fiber_start\n"
    ".type rex_fiber_start, @function\n"
    ".p2align 4\n"
    "rex_fiber_start:\n"
    ".cfi_startproc\n"
    "  .cfi_undefined %rip\n"
    "  callq rex_fiber_run\n"
    "  ud2\n"
    ".cfi_endproc\n"
    ".size rex_fiber_start, . - rex_fiber_start\n");
#else
#error No fiber switch for this CPU.
#endif

extern "C" {
void rex_fiber_switch(void** save, void* load);
void rex_fiber_start();
__attribute__((visibility("hidden"), used)) void rex_fiber_run();
}

namespace rex::platform {

namespace {

thread_local Fiber* g_current_fiber = nullptr;
thread_local void (*g_trampoline)() = nullptr;

/** What rex_fiber_switch pops, lowest address first. */
struct SwitchFrame {
#if REX_ARCH_ARM64
  u64 x19_to_x29[11];
  u64 return_address;
  u64 d8_to_d15[8];
  u64 fpcr;
  u64 padding;
#else
  u32 mxcsr;
  u16 x87_control;
  u16 padding;
  u64 r15_to_rbp[6];
  u64 return_address;
#endif
};
#if REX_ARCH_ARM64
static_assert(sizeof(SwitchFrame) == 176 && offsetof(SwitchFrame, return_address) == 88 &&
              offsetof(SwitchFrame, d8_to_d15) == 96 && offsetof(SwitchFrame, fpcr) == 160);
#else
static_assert(sizeof(SwitchFrame) == 64 && offsetof(SwitchFrame, return_address) == 56);
#endif

}  // namespace

Fiber* Fiber::GetCurrent() {
  return g_current_fiber;
}

Fiber* Fiber::ConvertCurrentThread() {
  auto f = std::make_unique<Fiber>();
  f->is_thread_fiber_ = true;
  g_current_fiber = f.get();
  return f.release();
}

Fiber* Fiber::Create(size_t stack_size, void (*entry)(void*), void* arg) {
  auto f = std::make_unique<Fiber>();
  f->entry_ = entry;
  f->arg_ = arg;

  // Mapped, not allocated: heap pointers can carry a tag in their top byte, which a stack pointer
  // must not, and the guard page turns an overflow into a fault.
  const size_t page = static_cast<size_t>(sysconf(_SC_PAGESIZE));
  if (stack_size > SIZE_MAX - 2 * page) {
    return nullptr;
  }
  const size_t size = ((stack_size + page - 1) & ~(page - 1)) + page;
  void* mapping = mmap(nullptr, size, PROT_READ | PROT_WRITE,
                       MAP_PRIVATE | MAP_ANONYMOUS | MAP_NORESERVE | MAP_STACK, -1, 0);
  if (mapping == MAP_FAILED) {
    return nullptr;
  }
  f->mapping_ = mapping;
  f->mapping_size_ = size;
  if (mprotect(mapping, page, PROT_NONE) != 0) {
    munmap(mapping, size);
    return nullptr;
  }

  // A new fiber starts with the floating point control word of its creator. The stack pointer is a
  // multiple of 16 when rex_fiber_start runs.
  SwitchFrame frame{};
#if REX_ARCH_ARM64
  __asm__ volatile("mrs %0, fpcr" : "=r"(frame.fpcr));
#else
  __asm__ volatile("stmxcsr %0" : "=m"(frame.mxcsr));
  __asm__ volatile("fnstcw %0" : "=m"(frame.x87_control));
#endif
  frame.return_address = reinterpret_cast<u64>(&rex_fiber_start);
  u8* const top = static_cast<u8*>(mapping) + size - sizeof(SwitchFrame);
  std::memcpy(top, &frame, sizeof(frame));
  f->stack_pointer_ = top;
  return f.release();
}

/*static*/ void Fiber::Trampoline() {
  Fiber* f = g_current_fiber;
  f->entry_(f->arg_);
}

void Fiber::SwitchTo(Fiber* target) {
  Fiber* from = g_current_fiber;
  if (from == target) {
    return;
  }
  g_current_fiber = target;
  g_trampoline = &Fiber::Trampoline;
  rex_fiber_switch(&from->stack_pointer_, target->stack_pointer_);
}

void Fiber::Destroy() {
  if (is_thread_fiber_) {
    if (g_current_fiber == this) {
      g_current_fiber = nullptr;
    }
  } else {
    assert(this != g_current_fiber && "Destroy called on the currently running fiber");
    munmap(mapping_, mapping_size_);
  }
  delete this;
}

}  // namespace rex::platform

void rex_fiber_run() {
  rex::platform::g_trampoline();
}
