/*
 * bench_host.c: checks rs16.c against the Python reference, then times it on this computer.
 * Build: gcc -O2 -march=x86-64 -o bench_host bench_host.c rs16.c bw_table.c
 * Run:   ./bench_host testdata.txt > host_results.jsonl
 */
#define _POSIX_C_SOURCE 199309L
#include <stdio.h>
#include <stdlib.h>
#include <string.h>
#include <time.h>
#include <stdint.h>

void gf_init_tables(void);
uint16_t mul_bit(uint16_t a, uint16_t b);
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

static const char *METHOD_NAME[3] = {"tables", "nibble", "bitwise"};

static int hexval(char c) { return c <= '9' ? c - '0' : (c | 32) - 'a' + 10; }
static int unhex(const char *h, uint8_t *out) {
    int n = (int)strlen(h) / 2;
    for (int i = 0; i < n; i++) out[i] = (uint8_t)(hexval(h[2*i]) << 4 | hexval(h[2*i+1]));
    return n;
}
/* fragment bytes -> big-endian symbols, odd length padded with a zero byte */
static int to_symbols(const uint8_t *b, int len, uint16_t *s) {
    int nsym = (len + 1) / 2;
    for (int k = 0; k < nsym; k++) s[k] = (uint16_t)(b[2*k] << 8 | (2*k + 1 < len ? b[2*k+1] : 0));
    return nsym;
}

static double now(void) {
    struct timespec t;
    clock_gettime(CLOCK_MONOTONIC, &t);
    return t.tv_sec + t.tv_nsec * 1e-9;
}

/* ------------------------------------------------------------ checks */

static int failures = 0;
#define CHECK(cond, ...) do { if (!(cond)) { failures++; fprintf(stderr, "FAIL: " __VA_ARGS__); fprintf(stderr, "\n"); } } while (0)

static void check_case(FILE *f, const char *label, int N, int L, uint32_t checksum) {
    char key[32];
    static char line[1 << 16];
    uint8_t buf[4096];
    int nsym = (L + 1) / 2;
    uint16_t *frags = malloc(sizeof(uint16_t) * N * nsym);
    uint32_t *fw = calloc((size_t)N * ((L + 3) / 4), 4);
    uint16_t *idx = malloc(sizeof(uint16_t) * N), *coef = malloc(2 * N), *scr = malloc(2 * N);
    double *probs = malloc(sizeof(double) * N), *P = malloc(sizeof(double) * N);
    int *aliases = malloc(sizeof(int) * N), *S = malloc(sizeof(int) * N), *Lst = malloc(sizeof(int) * N);
    int *chosen = malloc(sizeof(int) * N), *rem = malloc(sizeof(int) * N);
    for (int i = 0; i < N; i++) idx[i] = (uint16_t)i;
    sampler_build(N, probs, aliases, P, S, Lst);
    int nf = 0, nrep = 0, nchoose = 0;
    while (fscanf(f, "%31s", key) == 1 && strcmp(key, "end")) {
        if (!strcmp(key, "frag")) {
            fscanf(f, "%s", line);
            int n = unhex(line, buf);
            to_symbols(buf, n, frags + (size_t)nf * nsym);
            memcpy((uint8_t *)(fw + (size_t)nf * ((L + 3) / 4)), buf, n);
            nf++;
        } else if (!strcmp(key, "repair")) {
            int k; fscanf(f, "%d %s", &k, line);
            int n = unhex(line, buf);
            uint16_t want[2048]; to_symbols(buf, n, want);
            for (int m = 0; m < 3; m++) {
                uint16_t got[2048] = {0};
                uint16_t x = (uint16_t)(N + (k - 1) % (65536 - N));
                repair_row(m, got, x, frags, idx, N, nsym, coef, scr);
                CHECK(!memcmp(got, want, 2 * nsym), "%s repair %d method %s", label, k, METHOD_NAME[m]);
            }
            nrep++;
        } else if (!strcmp(key, "choose")) {
            int s, deg; fscanf(f, "%d %d", &s, &deg);
            int want[4096]; for (int i = 0; i < deg; i++) fscanf(f, "%d", &want[i]);
            int got = choose_fragments((uint32_t)s, N, checksum, probs, aliases, chosen, rem);
            CHECK(got == deg && !memcmp(chosen, want, sizeof(int) * deg), "%s choose %d", label, s);
            nchoose++;
        } else if (!strcmp(key, "bytewords")) {
            static char want[1 << 16], got[1 << 16];
            fscanf(f, "%s %s", line, want);
            int n = unhex(line, buf);
            int o = bytewords_encode(got, buf, n); got[o] = 0;
            CHECK(!strcmp(got, want), "%s bytewords", label);
        }
    }
    CHECK(nf == N, "%s fragment count", label);
    /* Decode: drop a pseudo-random third of the fragments, rebuild them from repair rows. */
    for (int m = 0; m < 3; m++) {
        int e = 0; uint16_t miss[4096], known[4096]; int nk = 0;
        for (int i = 0; i < N; i++) { if ((i * 7 + 3) % 3 == 0) miss[e++] = (uint16_t)i; else known[nk++] = (uint16_t)i; }
        uint16_t *rows = calloc((size_t)e * nsym, 2), *outp = malloc((size_t)e * nsym * 2), xs[4096];
        for (int r = 0; r < e; r++) {
            xs[r] = (uint16_t)(N + 5 + 3 * r);                       /* any distinct repair points */
            repair_row(m, rows + (size_t)r * nsym, xs[r], frags, idx, N, nsym, coef, scr);   /* full repair row */
            repair_row(m, rows + (size_t)r * nsym, xs[r], frags, known, nk, nsym, coef, scr); /* minus the known */
        }
        uint16_t *a = malloc(2*e), *b = malloc(2*e), *c = malloc(2*e), *d = malloc(2*e), *ri = malloc(2*e), *sc = malloc(2*e);
        cauchy_solve(m, outp, rows, xs, miss, e, nsym, a, b, c, d, ri, sc);
        int ok = 1;
        for (int u = 0; u < e; u++) ok &= !memcmp(outp + (size_t)u * nsym, frags + (size_t)miss[u] * nsym, 2 * nsym);
        CHECK(ok, "%s decode of %d missing, method %s", label, e, METHOD_NAME[m]);
        free(rows); free(outp); free(a); free(b); free(c); free(d); free(ri); free(sc);
    }
    fprintf(stderr, "%s: N=%d L=%d, %d repair vectors x 3 methods, %d chooser vectors, decode x 3 methods: %s\n",
            label, N, L, nrep, nchoose, failures ? "FAILURES" : "all match");
    free(frags); free(fw); free(idx); free(coef); free(scr); free(probs); free(P); free(aliases);
    free(S); free(Lst); free(chosen); free(rem);
}

/* ------------------------------------------------------------ timing */

static uint32_t rng_state = 12345;
static uint16_t rnd16(void) { rng_state ^= rng_state << 13; rng_state ^= rng_state >> 17; rng_state ^= rng_state << 5; return (uint16_t)rng_state; }

typedef void (*kernel_fn)(void *);
/* Best of 5 runs, each repeated until it lasts at least 50 ms. Returns seconds per call. */
static double time_it(kernel_fn fn, void *arg) {
    double best = 1e9;
    for (int run = 0; run < 5; run++) {
        int reps = 0; double t0 = now(), t;
        do { fn(arg); reps++; t = now() - t0; } while (t < 0.05);
        if (t / reps < best) best = t / reps;
    }
    return best;
}

typedef struct {
    int method, N, nsym, m, e;
    uint16_t *frags, *idx, *coef, *scr, *row, *rows, *xs, *ys, *out, *a, *b, *c, *d, *ri, *sc;
} job;

static void k_row(void *p) { job *j = p; repair_row(j->method, j->row, (uint16_t)(j->N + 7), j->frags, j->idx, j->m, j->nsym, j->coef, j->scr); }
static void k_solve(void *p) { job *j = p; cauchy_solve(j->method, j->out, j->rows, j->xs, j->ys, j->e, j->nsym, j->a, j->b, j->c, j->d, j->ri, j->sc); }

typedef struct { int N, nwords; uint32_t checksum, seq; double *probs; int *aliases, *chosen, *rem; uint32_t *frags, *out; } ltjob;
static void k_lt(void *p) {
    ltjob *j = p;
    int deg = choose_fragments(j->seq++, j->N, j->checksum, j->probs, j->aliases, j->chosen, j->rem);
    lt_mix(j->out, j->frags, j->chosen, deg, j->nwords);
    if (j->seq > (uint32_t)j->N + 1000) j->seq = (uint32_t)j->N + 1;
}
typedef struct { uint8_t *data; int n; char *out; int which; } txtjob;
static void k_txt(void *p) { txtjob *j = p; if (j->which) base32_encode(j->out, j->data, j->n); else bytewords_encode(j->out, j->data, j->n); }

int main(int argc, char **argv) {
    gf_init_tables();
    crc_init();
    FILE *f = fopen(argv[1], "r");
    char key[32], label[32]; int N, L; unsigned ck;
    while (fscanf(f, "%31s", key) == 1 && strcmp(key, "stop")) {
        fscanf(f, "%31s %d %d %u", label, &N, &L, &ck);
        check_case(f, label, N, L, ck);
    }
    fclose(f);
    if (failures) { fprintf(stderr, "%d failures; not timing\n", failures); return 1; }

    static const int payloads[] = {3000, 20000, 70000};
    static const int fraglens[] = {30, 68, 138, 465, 1150};
    static const double losses[] = {0.10, 0.30};
    for (int pi = 0; pi < 3; pi++) for (int fi = 0; fi < 5; fi++) {
        int Lb = fraglens[fi], n = (payloads[pi] + Lb - 1) / Lb, nsym = (Lb + 1) / 2;
        if (n < 2) continue;
        job j = {0};
        j.N = n; j.nsym = nsym;
        j.frags = malloc((size_t)n * nsym * 2);
        for (size_t k = 0; k < (size_t)n * nsym; k++) j.frags[k] = rnd16();
        j.idx = malloc(2 * n); for (int i = 0; i < n; i++) j.idx[i] = (uint16_t)i;
        j.coef = malloc(2 * n); j.scr = malloc(2 * n); j.row = calloc(nsym, 2);
        /* LT baseline and text encoders do not depend on the method */
        {
            ltjob lj = {n, (Lb + 3) / 4, 0xEDA0AE73u, (uint32_t)n + 1};
            lj.probs = malloc(sizeof(double) * n); lj.aliases = malloc(sizeof(int) * n);
            double *P = malloc(sizeof(double) * n); int *S = malloc(sizeof(int) * n), *Ls = malloc(sizeof(int) * n);
            sampler_build(n, lj.probs, lj.aliases, P, S, Ls);
            lj.chosen = malloc(sizeof(int) * n); lj.rem = malloc(sizeof(int) * n);
            lj.frags = malloc((size_t)n * lj.nwords * 4); for (size_t k = 0; k < (size_t)n * lj.nwords; k++) lj.frags[k] = rnd16() * 65537u;
            lj.out = malloc(lj.nwords * 4);
            double t = time_it(k_lt, &lj);
            printf("{\"kernel\":\"lt_mixed_part\",\"payload\":%d,\"frag\":%d,\"N\":%d,\"seconds\":%.9g}\n", payloads[pi], Lb, n, t);
            free(lj.probs); free(lj.aliases); free(P); free(S); free(Ls); free(lj.chosen); free(lj.rem); free(lj.frags); free(lj.out);
            if (pi == 0) {
                uint8_t data[2048]; char out[8192];
                for (int k = 0; k < Lb + 12; k++) data[k] = (uint8_t)rnd16();
                for (int w = 0; w < 2; w++) {
                    txtjob tj = {data, Lb + 12, out, w};
                    printf("{\"kernel\":\"%s\",\"frag\":%d,\"seconds\":%.9g}\n", w ? "base32_part" : "bytewords_part", Lb, time_it(k_txt, &tj));
                }
            }
        }
        for (int m = 0; m < 3; m++) {
            j.method = m;
            j.m = n;
            double t_enc = time_it(k_row, &j);
            printf("{\"kernel\":\"encode_repair_part\",\"method\":\"%s\",\"payload\":%d,\"frag\":%d,\"N\":%d,\"seconds\":%.9g}\n",
                   METHOD_NAME[m], payloads[pi], Lb, n, t_enc);
            for (int li = 0; li < 2; li++) {
                int e = (int)(n * losses[li] + 0.5); if (e < 1) e = 1;
                j.e = e; j.m = n - e;
                double t_row = time_it(k_row, &j);
                j.rows = malloc((size_t)e * nsym * 2); for (size_t k = 0; k < (size_t)e * nsym; k++) j.rows[k] = rnd16();
                j.out = malloc((size_t)e * nsym * 2);
                j.xs = malloc(2 * e); j.ys = malloc(2 * e);
                for (int r = 0; r < e; r++) { j.xs[r] = (uint16_t)(n + r); j.ys[r] = (uint16_t)(r * (n / e)); }
                j.a = malloc(2*e); j.b = malloc(2*e); j.c = malloc(2*e); j.d = malloc(2*e); j.ri = malloc(2*e); j.sc = malloc(2*e);
                double t_solve = time_it(k_solve, &j);
                printf("{\"kernel\":\"decode\",\"method\":\"%s\",\"payload\":%d,\"frag\":%d,\"N\":%d,\"loss\":%.2f,\"e\":%d,"
                       "\"row_update_seconds\":%.9g,\"final_solve_seconds\":%.9g,\"total_seconds\":%.9g}\n",
                       METHOD_NAME[m], payloads[pi], Lb, n, losses[li], e, t_row, t_solve, e * t_row + t_solve);
                fflush(stdout);
                free(j.rows); free(j.out); free(j.xs); free(j.ys); free(j.a); free(j.b); free(j.c); free(j.d); free(j.ri); free(j.sc);
            }
        }
        free(j.frags); free(j.idx); free(j.coef); free(j.scr); free(j.row);
    }
    return 0;
}
