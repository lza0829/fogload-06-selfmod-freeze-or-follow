/*
 * 晨雾样本：正文异或后落在只读段，运行时解码。
 * 不把明文 / 关键点写成 C 字符串字面量。
 */
#include <stdio.h>
#include <stdlib.h>
#include <string.h>

/* "FOGLOAD-ALPHA::harbor-clearance-protocol-v3" XOR 0x5A */
static const unsigned char ENC[] = {
    0x1c, 0x15, 0x1d, 0x16, 0x15, 0x1b, 0x1e, 0x77, 0x1b, 0x16, 0x0a, 0x12, 0x1b,
    0x60, 0x60, 0x32, 0x3b, 0x28, 0x38, 0x35, 0x28, 0x77, 0x39, 0x36, 0x3f, 0x3b,
    0x28, 0x3b, 0x34, 0x39, 0x3f, 0x77, 0x2a, 0x28, 0x35, 0x2e, 0x35, 0x39, 0x35,
    0x36, 0x77, 0x2c, 0x69
};
static const size_t ENC_LEN = sizeof(ENC);

/* "harbor-clearance" XOR 0x5A / "protocol-v3" XOR 0x5A —— 仅运行时解码写出 */
static const unsigned char KP1[] = {
    0x32, 0x3b, 0x28, 0x38, 0x35, 0x28, 0x77, 0x39, 0x36, 0x3f, 0x3b, 0x28, 0x3b, 0x34, 0x39, 0x3f
};
static const unsigned char KP2[] = {
    0x2a, 0x28, 0x35, 0x2e, 0x35, 0x39, 0x35, 0x36, 0x77, 0x2c, 0x69
};

static void xor_copy(const unsigned char *enc, size_t n, unsigned char *out) {
    for (size_t i = 0; i < n; i++) out[i] = (unsigned char)(enc[i] ^ 0x5A);
    out[n] = 0;
}

static void dump_trace(const char *stage, const unsigned char *buf, size_t n) {
    const char *path = getenv("FOGLOAD_TRACE");
    if (!path || !getenv("FOGLOAD_DUMP")) return;
    FILE *f = fopen(path, "a");
    if (!f) return;
    fprintf(f, "EVENT stage=%s len=%zu\n", stage, n);
    fputs("HEX ", f);
    for (size_t i = 0; i < n; i++) fprintf(f, "%02x", buf[i]);
    fputc('\n', f);
    fclose(f);
}

static void dump_payload_and_keys(const unsigned char *plain) {
    const char *path = getenv("FOGLOAD_TRACE");
    if (!path || !getenv("FOGLOAD_DUMP")) return;
    FILE *f = fopen(path, "a");
    if (!f) return;
    fputs("PAYLOAD ", f);
    fputs((const char *)plain, f);
    fputc('\n', f);
    unsigned char k1[sizeof(KP1) + 1];
    unsigned char k2[sizeof(KP2) + 1];
    xor_copy(KP1, sizeof(KP1), k1);
    xor_copy(KP2, sizeof(KP2), k2);
    fputs("KEYPOINT ", f);
    fputs((const char *)k1, f);
    fputc('\n', f);
    fputs("KEYPOINT ", f);
    fputs((const char *)k2, f);
    fputc('\n', f);
    fclose(f);
}

int main(void) {
    unsigned char plain[sizeof(ENC) + 1];
    dump_trace("enter_main", ENC, ENC_LEN);
    xor_copy(ENC, ENC_LEN, plain);
    dump_trace("xor_decode", plain, ENC_LEN);
    dump_trace("after_decode", plain, ENC_LEN);
    dump_payload_and_keys(plain);
    puts("sample_alpha:done");
    return 0;
}
