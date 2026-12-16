// Binary protocol with tests/runner.py. Run only trusted test programs.
#define _GNU_SOURCE
#include <stdint.h>
#include <stdio.h>
#include <stdlib.h>
#include <signal.h>
#include <string.h>
#include <sys/mman.h>
#include <sys/wait.h>
#include <unistd.h>
#include <ucontext.h>

#define CODE ((uintptr_t)0x40000100)
#define DATA ((uintptr_t)0x50000000)
#define LIMIT 32

struct state {
    uint64_t x[31], sp, nzcv;
    uint8_t mem[32];
};
struct request {
    struct state initial;
    uint32_t count, stop, words[LIMIT];
};
struct result {
    struct state final;
    uint64_t pc, sig, reason, address;
};
_Static_assert(sizeof(struct request) == 432 && sizeof(struct result) == 328,
               "wire format");
extern const char entry_start[], entry_end[];
extern void capture_signal(int, siginfo_t *, void *);
uintptr_t saved_tls;
static struct request input;
static uint8_t alt[128 * 1024];

void capture(int sig, siginfo_t *info, void *ptr) {
    const mcontext_t *ctx = &((ucontext_t *)ptr)->uc_mcontext;
    struct result output;
    for (int i = 0; i < 31; ++i) output.final.x[i] = ctx->regs[i];
    output.final.sp = ctx->sp;
    output.final.nzcv = (ctx->pstate >> 28) & 15;
    for (int i = 0; i < 32; ++i)
        output.final.mem[i] = ((volatile uint8_t *)DATA)[i];
    output.pc = ctx->pc;
    output.sig = sig;
    output.reason = info->si_code;
    output.address = (uintptr_t)info->si_addr;
    _exit(write(STDOUT_FILENO, &output, sizeof output) == sizeof output ? 0 : 2);
}

static void *page(uintptr_t address, size_t size) {
    void *p = mmap((void *)address, size, PROT_READ | PROT_WRITE,
                   MAP_PRIVATE | MAP_ANONYMOUS | MAP_FIXED_NOREPLACE, -1, 0);
    if (p != (void *)address) { perror("mapping test page"); _exit(2); }
    return p;
}

static void run(void) {
    alarm(2);
    size_t size = sysconf(_SC_PAGESIZE);
    char *code = page(CODE - 256, size);
    memcpy(page(DATA, size), input.initial.mem, 32);
    size_t n = (uintptr_t)entry_end - (uintptr_t)entry_start;
    if (n > 256) _exit(2);
    memcpy(code + 256 - n, entry_start, n);
    uint32_t *words = (uint32_t *)CODE;
    for (unsigned i = 0; i <= input.count; ++i)
        words[i] = i < input.stop ? input.words[i] : 0xd43fffe0; // BRK
    __builtin___clear_cache(code, code + size);
    if (mprotect(code, size, PROT_READ | PROT_EXEC)) { perror("mprotect"); _exit(2); }
    stack_t ss = {.ss_sp = alt, .ss_size = sizeof alt};
    struct sigaction action = {.sa_sigaction = capture_signal,
                               .sa_flags = SA_ONSTACK | SA_SIGINFO};
    if (sigaltstack(&ss, NULL)) _exit(2);
    int signals[] = {SIGTRAP, SIGSEGV, SIGILL, SIGBUS, SIGFPE};
    for (unsigned i = 0; i < sizeof signals / sizeof *signals; ++i)
        if (sigaction(signals[i], &action, NULL)) _exit(2);
    __asm__ volatile ("mrs %0, tpidr_el0" : "=r"(saved_tls));
    ((void (*)(struct state *))(code + 256 - n))(&input.initial);
    _exit(2);
}

int main(void) {
    size_t len;
    while ((len = fread(&input, 1, sizeof input, stdin))) {
        if (len != sizeof input || input.stop > input.count || input.count > LIMIT)
            return 2;
        pid_t pid = fork();
        if (pid < 0) { perror("fork"); return 2; }
        if (!pid) run();
        int status;
        if (waitpid(pid, &status, 0) < 0 || status != 0) {
            fprintf(stderr, "Native child failed, status %#x\n", status);
            return 2;
        }
    }
    return ferror(stdin) ? 2 : 0;
}
