/*
 * 夜雾样本：口令与标志拆成两段，延迟合并后才完整。
 * 关键点不写明文串。
 */
#include <stdio.h>
#include <stdlib.h>
#include <string.h>

/* "BETA-TOKEN|" XOR 0x37 */
static const unsigned char PART_A[] = {
    0x75, 0x72, 0x63, 0x76, 0x1a, 0x63, 0x78, 0x7c, 0x72, 0x79, 0x4b
};
/* "silver-gate-91" XOR 0x37 */
static const unsigned char PART_B[] = {
    0x44, 0x5e, 0x5b, 0x41, 0x52, 0x45, 0x1a, 0x50, 0x56, 0x43, 0x52, 0x1a, 0x0e, 0x06
};

/* "BETA-TOKEN" XOR 0x37 / "silver-gate" XOR 0x37 */
static const unsigned char KP1[] = {
    0x75, 0x72, 0x63, 0x76, 0x1a, 0x63, 0x78, 0x7c, 0x72, 0x79
};
static const unsigned char KP2[] = {
    0x44, 0x5e, 0x5b, 0x41, 0x52, 0x45, 0x1a, 0x50, 0x56, 0x43, 0x52
};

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

static void decode_part(const unsigned char *enc, size_t n, unsigned char *out) {
    for (size_t i = 0; i < n; i++) out[i] = (unsigned char)(enc[i] ^ 0x37);
    out[n] = 0;
}

int main(void) {
    unsigned char a[sizeof(PART_A) + 1];
    unsigned char b[sizeof(PART_B) + 1];
    unsigned char merged[sizeof(PART_A) + sizeof(PART_B) + 1];

    dump_trace("enter_main", PART_A, sizeof(PART_A));
    decode_part(PART_A, sizeof(PART_A), a);
    dump_trace("part_a", a, sizeof(PART_A));
    decode_part(PART_B, sizeof(PART_B), b);
    dump_trace("part_b", b, sizeof(PART_B));

    memcpy(merged, a, sizeof(PART_A));
    memcpy(merged + sizeof(PART_A), b, sizeof(PART_B));
    merged[sizeof(PART_A) + sizeof(PART_B)] = 0;
    dump_trace("merged", merged, sizeof(PART_A) + sizeof(PART_B));

    if (getenv("FOGLOAD_DUMP")) {
        const char *path = getenv("FOGLOAD_TRACE");
        if (path) {
            FILE *f = fopen(path, "a");
            if (f) {
                fputs("PAYLOAD ", f);
                fputs((const char *)merged, f);
                fputc('\n', f);
                unsigned char k1[sizeof(KP1) + 1];
                unsigned char k2[sizeof(KP2) + 1];
                decode_part(KP1, sizeof(KP1), k1);
                decode_part(KP2, sizeof(KP2), k2);
                fputs("KEYPOINT ", f);
                fputs((const char *)k1, f);
                fputc('\n', f);
                fputs("KEYPOINT ", f);
                fputs((const char *)k2, f);
                fputc('\n', f);
                fclose(f);
            }
        }
    }
    puts("sample_beta:done");
    return 0;
}
