/*
 * 晨雾样本（topic-06：selfmod-freeze-or-follow）。
 *
 * 这一份的解码指令区 g_decode_slot 会在运行中改写自身：
 *   - gen0：进程启动后构造的首触指令片，被第一次执行，解出正文 A
 *           （FOGLOAD-ALPHA::harbor-clearance-protocol-v3，与 samples/expected/alpha.json 对齐）；
 *   - 补丁 selfmod_apply_patch() 在【同一虚拟地址】把整段指令片改写为 gen1，
 *           补丁后再次执行解出正文 B（FOGLOAD-06::same-va-two-slices::follow-live）。
 *
 * 两套正文都不以明文/关键点字面量出现在二进制里：槽内正文块与关键点均以
 * XOR 0x5A 编码（见 selfmod_slot_data.h，由 samples/tools/gen_selfmod.py 生成）。
 *
 * 迹协议（FOGLOAD_DUMP=1 且 FOGLOAD_TRACE=<path> 时追加）：
 *   EVENT / HEX / PAYLOAD / KEYPOINT  —— 兼容旧解析器
 *   SLICE gen=<g> role=<first_hit|latest> va=0x.. off=<n> key=<n> len=<n> bytes=<hex>
 *   PATCH seq=<n> va=0x.. gen=0->1 before=<hex> after=<hex>
 *   GEN_BODY gen=<g> text=<正文>
 *   GEN_KEY  gen=<g> kp=<关键点>
 *
 * FOGLOAD_FORCE_MIDCUT=1：在首触片证据落盘后、补丁窗口完成前短暂停住，
 * 供 kill_mid_extract 一类中途杀会话演练（停顿时长有界，孤儿进程也会自行退出）。
 */
#include <stdio.h>
#include <stdarg.h>
#include <stdlib.h>
#include <string.h>
#include <stdint.h>
#include <unistd.h>
#include <sys/mman.h>

/* 页保护常量（Linux x86-64）。改写页权限直接走 syscall，避免不同 libc 包装层差异。 */
#define FOG_PROT_READ  0x1
#define FOG_PROT_WRITE 0x2
#define FOG_PROT_EXEC  0x4

/* 指令区独占一整页：绝不与 libc/运行时全局变量共用页，
 * 这样 mprotect 去掉写权限只影响指令片自身。 */
#define SLOT_REGION_SIZE 4096

static long fog_mprotect(void *addr, size_t len, int prot) {
    long ret;
    __asm__ volatile ("syscall"
                      : "=a"(ret)
                      : "0"(10L) /* __NR_mprotect */, "D"(addr), "S"(len), "d"((long)prot)
                      : "rcx", "r11", "memory");
    return ret;
}

/* 自改指令区：运行期 mmap 出的独占页，地址在本进程内固定，两代指令片都落在同一 VA。 */
static unsigned char *g_decode_slot = NULL;

static unsigned char *slot_alloc_region(void) {
    void *p = mmap(NULL, SLOT_REGION_SIZE, PROT_READ | PROT_WRITE,
                   MAP_PRIVATE | MAP_ANONYMOUS, -1, 0);
    if (p == MAP_FAILED) {
        perror("mmap slot");
        exit(129);
    }
    return (unsigned char *)p;
}

#include "selfmod_slot_data.h"

/* ---- 迹输出（每行独立 append，崩溃/被杀也尽量保留已写记录） ---- */

static void trace_printf(const char *path, const char *fmt, ...) {
    if (!path) return;
    FILE *f = fopen(path, "a");
    if (!f) return;
    va_list ap;
    va_start(ap, fmt);
    vfprintf(f, fmt, ap);
    va_end(ap);
    fputc('\n', f);
    fclose(f);
}

static void to_hex(const unsigned char *p, size_t n, char *out) {
    static const char digits[] = "0123456789abcdef";
    for (size_t i = 0; i < n; i++) {
        out[i * 2] = digits[(p[i] >> 4) & 0x0f];
        out[i * 2 + 1] = digits[p[i] & 0x0f];
    }
    out[n * 2] = '\0';
}

static void trace_hex_line(const char *path, const char *tag,
                           const unsigned char *p, size_t n) {
    if (!path) return;
    char *hx = (char *)malloc(n * 2 + 1);
    if (!hx) return;
    to_hex(p, n, hx);
    trace_printf(path, "%s %s", tag, hx);
    free(hx);
}

/* ---- 槽内指令片构造：把固定机器码模板 + 编码正文块写进同一地址 ---- */

static void slot_build_generation(unsigned char *slot, int gen) {
    const unsigned char *enc = (gen == 0) ? SLOT_ENC_GEN0 : SLOT_ENC_GEN1;
    memset(slot, 0, FOGLOAD_SLOT_LEN);

    size_t i = 0;
    /* 0: 48 31 C0                xor    rax, rax          ; i = 0 */
    slot[i++] = 0x48;
    slot[i++] = 0x31;
    slot[i++] = 0xC0;
    /* 3: B1 5A                   mov    cl, 0x5a          ; 槽内异或键
       注意：片段只能使用调用者保存寄存器（rax/rcx/rdx/rsi/rdi…）。
       绝不能改写 rbx——它是被调用者保存寄存器，优化构建下编译器会把
       trace_path 等跨 slot_execute() 调用仍需存活的值放在 rbx 里；
       旧版用 bl 持键会踩坏它，导致补丁后所有迹行静默写丢。 */
    slot[i++] = 0xB1;
    slot[i++] = FOGLOAD_SLOT_KEY;
    /* 5: 48 BE <imm64>          movabs rsi, <slot+ENC_OFF> ; 编码正文块地址 */
    slot[i++] = 0x48;
    slot[i++] = 0xBE;
    uint64_t table_addr = (uint64_t)(uintptr_t)slot + (uint64_t)FOGLOAD_SLOT_ENC_OFF;
    for (int b = 0; b < 8; b++) {
        slot[i++] = (unsigned char)((table_addr >> (8 * b)) & 0xffu);
    }
    /* 15: 8A 14 06               mov    dl, [rsi+rax]     ; 取编码字节 */
    slot[i++] = 0x8A;
    slot[i++] = 0x14;
    slot[i++] = 0x06;
    /* 18: 32 D1                  xor    dl, cl            ; 解码（键在 cl） */
    slot[i++] = 0x32;
    slot[i++] = 0xD1;
    /* 20: 88 14 07               mov    [rdi+rax], dl    ; 写正文缓冲（rdi=out） */
    slot[i++] = 0x88;
    slot[i++] = 0x14;
    slot[i++] = 0x07;
    /* 23: 48 FF C0               inc    rax */
    slot[i++] = 0x48;
    slot[i++] = 0xFF;
    slot[i++] = 0xC0;
    /* 26: 48 83 F8 2B            cmp    rax, 43           ; 正文长度（两版等长） */
    slot[i++] = 0x48;
    slot[i++] = 0x83;
    slot[i++] = 0xF8;
    slot[i++] = (unsigned char)FOGLOAD_SLOT_BODY_LEN;
    /* 30: 72 EF                  jb     15                ; 回到循环体（rel = 15-32 = -17） */
    slot[i++] = 0x72;
    slot[i++] = (unsigned char)(15 - 32);
    /* 32: C6 04 07 00            movb   [rdi+rax], 0      ; NUL 收尾 */
    slot[i++] = 0xC6;
    slot[i++] = 0x04;
    slot[i++] = 0x07;
    slot[i++] = 0x00;
    /* 36: C3                     ret */
    slot[i++] = 0xC3;

    if (i != FOGLOAD_SLOT_CODE_LEN) {
        /* 模板长度与生成器/台账约定不一致时宁可显式失败，也不交出错误片。 */
        fprintf(stderr, "slot template length mismatch: %zu != %d\n", i, FOGLOAD_SLOT_CODE_LEN);
        exit(127);
    }
    memcpy(slot + FOGLOAD_SLOT_ENC_OFF, enc, FOGLOAD_SLOT_BODY_LEN);
}

static void slot_set_prot(unsigned char *slot, int prot) {
    long page_size = sysconf(_SC_PAGESIZE);
    if (page_size <= 0) page_size = 4096;
    uintptr_t addr = (uintptr_t)slot;
    uintptr_t page = addr & ~(uintptr_t)((size_t)page_size - 1);
    if (fog_mprotect((void *)page, (size_t)page_size, prot) != 0) {
        fprintf(stderr, "mprotect failed page=%p prot=%d\n", (void *)page, prot);
        exit(128);
    }
}

typedef void (*slot_entry_fn)(unsigned char *out);

static void slot_execute(unsigned char *out) {
    slot_entry_fn fn = (slot_entry_fn)(void *)g_decode_slot;
    fn(out);
}

/* 改写断点符号：调试器在 selfmod_apply_patch 下断，可反复踩这次改写提交。 */
__attribute__((noinline)) static void selfmod_apply_patch(unsigned char *slot) {
    slot_set_prot(slot, FOG_PROT_READ | FOG_PROT_WRITE | FOG_PROT_EXEC);
    slot_build_generation(slot, 1);
    __builtin___clear_cache((char *)slot, (char *)slot + FOGLOAD_SLOT_LEN);
    slot_set_prot(slot, FOG_PROT_READ | FOG_PROT_EXEC);
}

static void xor_decode(const unsigned char *enc, size_t n, unsigned char *out) {
    for (size_t i = 0; i < n; i++) out[i] = (unsigned char)(enc[i] ^ FOGLOAD_SLOT_KEY);
    out[n] = '\0';
}

static void dump_generation(const char *path, int gen, const char *role,
                            const unsigned char *body, const unsigned char *kp_a,
                            size_t kp_a_n, const unsigned char *kp_b, size_t kp_b_n) {
    char slot_hex[FOGLOAD_SLOT_LEN * 2 + 1];
    to_hex(g_decode_slot, FOGLOAD_SLOT_LEN, slot_hex);

    trace_printf(path, "EVENT stage=slice_gen%d va=%p len=%d", gen, (void *)g_decode_slot,
                 FOGLOAD_SLOT_LEN);
    trace_printf(path,
                 "SLICE gen=%d role=%s va=%p off=%d key=%d len=%d bytes=%s",
                 gen, role, (void *)g_decode_slot, FOGLOAD_SLOT_ENC_OFF,
                 FOGLOAD_SLOT_KEY, FOGLOAD_SLOT_BODY_LEN, slot_hex);
    trace_hex_line(path, "HEX", g_decode_slot, FOGLOAD_SLOT_LEN);

    trace_printf(path, "GEN_BODY gen=%d text=%s", gen, (const char *)body);

    unsigned char k1[64], k2[64];
    xor_decode(kp_a, kp_a_n, k1);
    xor_decode(kp_b, kp_b_n, k2);
    trace_printf(path, "GEN_KEY gen=%d kp=%s", gen, (const char *)k1);
    trace_printf(path, "GEN_KEY gen=%d kp=%s", gen, (const char *)k2);
}

int main(void) {
    const char *trace_path = getenv("FOGLOAD_TRACE");
    int dumping = trace_path != NULL && getenv("FOGLOAD_DUMP") != NULL;
    int midcut = 0;
    const char *mc = getenv("FOGLOAD_FORCE_MIDCUT");
    if (mc && mc[0] != '\0' && strcmp(mc, "0") != 0) midcut = 1;

    unsigned char body0[FOGLOAD_SLOT_BODY_LEN + 1];
    unsigned char body1[FOGLOAD_SLOT_BODY_LEN + 1];

    g_decode_slot = slot_alloc_region();

    if (dumping) {
        trace_printf(trace_path, "EVENT stage=selfmod_enter symbol=g_decode_slot va=%p slot_len=%d",
                     (void *)g_decode_slot, FOGLOAD_SLOT_LEN);
    }

    /* ---- gen0：第一次命中该地址的指令片（冻片档的唯一依据） ---- */
    slot_build_generation(g_decode_slot, 0);
    slot_set_prot(g_decode_slot, FOG_PROT_READ | FOG_PROT_EXEC);
    slot_execute(body0); /* 指令片自己解出正文 A */

    if (dumping) {
        dump_generation(trace_path, 0, "first_hit", body0,
                        SLOT_KEY_GEN0_A, sizeof(SLOT_KEY_GEN0_A),
                        SLOT_KEY_GEN0_B, sizeof(SLOT_KEY_GEN0_B));
        /* 兼容旧还原路径的单一 PAYLOAD/KEYPOINT：默认对应首触片正文。 */
        trace_printf(trace_path, "PAYLOAD %s", (const char *)body0);
        unsigned char k1[64], k2[64];
        xor_decode(SLOT_KEY_GEN0_A, sizeof(SLOT_KEY_GEN0_A), k1);
        xor_decode(SLOT_KEY_GEN0_B, sizeof(SLOT_KEY_GEN0_B), k2);
        trace_printf(trace_path, "KEYPOINT %s", (const char *)k1);
        trace_printf(trace_path, "KEYPOINT %s", (const char *)k2);
    }

    /* 中途杀会话演练点：首触证据已落盘，补丁窗口尚未完成。 */
    if (midcut) {
        for (int i = 0; i < 20; i++) usleep(100 * 1000); /* 有界 2s，孤儿也会自行结束 */
    }

    /* ---- 补丁序列：同一虚拟地址改写为 gen1（只记事件；冻片档不改写正文） ---- */
    char before_hex[FOGLOAD_SLOT_LEN * 2 + 1];
    to_hex(g_decode_slot, FOGLOAD_SLOT_LEN, before_hex);

    selfmod_apply_patch(g_decode_slot); /* 调试器改写断点 */

    char after_hex[FOGLOAD_SLOT_LEN * 2 + 1];
    to_hex(g_decode_slot, FOGLOAD_SLOT_LEN, after_hex);

    if (dumping) {
        trace_printf(trace_path,
                     "PATCH seq=1 va=%p gen=0->1 kind=rewrite before=%s after=%s",
                     (void *)g_decode_slot, before_hex, after_hex);
        trace_printf(trace_path, "EVENT stage=rewrite_commit seq=1 va=%p", (void *)g_decode_slot);
    }

    /* ---- gen1：最新一次补丁后的直播片（跟播档的唯一依据；旧片不进交付） ---- */
    slot_execute(body1);

    if (dumping) {
        dump_generation(trace_path, 1, "latest", body1,
                        SLOT_KEY_GEN1_A, sizeof(SLOT_KEY_GEN1_A),
                        SLOT_KEY_GEN1_B, sizeof(SLOT_KEY_GEN1_B));
        trace_printf(trace_path, "EVENT stage=done generations=2 patches=1 rc=0");
    }

    puts("sample_alpha:done");
    return 0;
}
