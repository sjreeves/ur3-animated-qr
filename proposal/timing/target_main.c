/*
 * target_main.c: entry points for running rs16.c under a CPU emulator.
 * The host calls t_setup(), then one measured kernel, and counts instructions.
 * No libc: buffers are static, data comes from a small PRNG.
 */
#include <stdint.h>
#include <stddef.h>

void gf_init_tables(void);
void repair_row(int method, uint16_t *out, uint16_t x, const uint16_t *frags, const uint16_t *idx,
                int m, int nsym, uint16_t *coef, uint16_t *scratch);
void cauchy_solve(int method, uint16_t *out, const uint16_t *rows, const uint16_t *xs, const uint16_t *ys,
                  int e, int nsym, uint16_t *a_y, uint16_t *b_x, uint16_t *da, uint16_t *db,
                  uint16_t *rowinv, uint16_t *scratch);
void sampler_build(int n, double *probs, int *aliases, double *P, int *S, int *L);
int choose_fragments(uint32_t seq_num, int seq_len, uint32_t checksum, const double *probs,
                     const int *aliases, int *chosen, int *remaining);
void lt_mix(uint32_t *out, const uint32_t *frags, const int *chosen, int degree, int nwords);
void crc_init(void);
int bytewords_encode(char *out, const uint8_t *data, int n);
int base32_encode(char *out, const uint8_t *data, int n);

/* Compilers may emit calls to these even in freestanding code. */
#ifndef HOSTED
void *memset(void *d, int c, size_t n) { uint8_t *p = d; while (n--) *p++ = (uint8_t)c; return d; }
void *memcpy(void *d, const void *s, size_t n) { uint8_t *p = d; const uint8_t *q = s; while (n--) *p++ = *q++; return d; }
void *memmove(void *d, const void *s, size_t n) {
    uint8_t *p = d; const uint8_t *q = s;
    if (p < q) while (n--) *p++ = *q++; else { p += n; q += n; while (n--) *--p = *--q; }
    return d;
}
#endif

#define MAXSYM 40000
#define MAXN 2400
#define MAXE 720

static uint16_t frags[MAXSYM], rows[MAXSYM], outbuf[MAXSYM], row[1200];
static uint16_t idx[MAXN], coef[MAXN], scr[MAXN], xs[MAXE], ys[MAXE];
static uint16_t a_y[MAXE], b_x[MAXE], da[MAXE], db[MAXE], rowinv[MAXE], sc2[MAXE];
static double probs[MAXN], P[MAXN];
static int aliases[MAXN], S[MAXN], L[MAXN], chosen[MAXN], remaining[MAXN];
static uint32_t lt_frags[20000], lt_out[300];
static uint8_t text_in[1200];
static char text_out[4000];

static int g_N, g_nsym, g_e, g_m;
static uint32_t rng;
static uint32_t next32(void) { rng ^= rng << 13; rng ^= rng >> 17; rng ^= rng << 5; return rng; }

void t_tables(void) { gf_init_tables(); crc_init(); }

void t_setup(int N, int nsym, int e, int unused) {
    (void)unused;
    g_N = N; g_nsym = nsym; g_e = e; g_m = N - e;
    rng = 0x12345678u;
    for (int k = 0; k < N * nsym; k++) frags[k] = (uint16_t)next32();
    for (int k = 0; k < e * nsym; k++) rows[k] = (uint16_t)next32();
    for (int i = 0; i < N; i++) idx[i] = (uint16_t)i;
    for (int r = 0; r < e; r++) { xs[r] = (uint16_t)(N + r); ys[r] = (uint16_t)(r * (N / e)); }
    for (int k = 0; k < nsym; k++) row[k] = 0;
}

void t_clear(void) { for (int k = 0; k < g_nsym; k++) row[k] = 0; }

uint32_t t_encode(int method) {           /* one repair part over all N fragments */
    repair_row(method, row, (uint16_t)(g_N + 7), frags, idx, g_N, g_nsym, coef, scr);
    return row[0];
}
uint32_t t_rowupdate(int method) {        /* decoder: remove N - e known fragments from one arriving repair row */
    repair_row(method, row, (uint16_t)(g_N + 7), frags, idx, g_m, g_nsym, coef, scr);
    return row[0];
}
uint32_t t_solve(int method) {            /* decoder: final e x e solve and reconstruction */
    cauchy_solve(method, outbuf, rows, xs, ys, g_e, g_nsym, a_y, b_x, da, db, rowinv, sc2);
    return outbuf[0];
}

static int lt_words;
void t_lt_setup(int N, int frag_bytes, int unused1, int unused2) {
    (void)unused1; (void)unused2;
    g_N = N; lt_words = (frag_bytes + 3) / 4;
    rng = 0x2468ACE1u;
    for (int k = 0; k < N * lt_words; k++) lt_frags[k] = next32();
    sampler_build(N, probs, aliases, P, S, L);
}
uint32_t t_lt(int seq_offset) {           /* one UR 2.1 mixed part: choose fragments, XOR them */
    int deg = choose_fragments((uint32_t)(g_N + 1 + seq_offset), g_N, 0xEDA0AE73u, probs, aliases, chosen, remaining);
    lt_mix(lt_out, lt_frags, chosen, deg, lt_words);
    return (uint32_t)deg;
}

uint32_t t_text(int which, int n) {       /* encode one part's bytes as text, CRC-32 included */
    for (int k = 0; k < n; k++) text_in[k] = (uint8_t)(k * 37 + 11);
    return (uint32_t)(which ? base32_encode(text_out, text_in, n) : bytewords_encode(text_out, text_in, n));
}
