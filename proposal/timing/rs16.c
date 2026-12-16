/*
 * rs16.c: compute kernels for UR3 repair parts, written for timing.
 *
 * Freestanding C (no libc), so the same file builds for a desktop and for
 * microcontroller targets run under an emulator.
 *
 * GF(2^16), polynomial x^16 + x^12 + x^3 + x + 1 (0x1100B), exactly as in
 * ur_repair.py. Three ways to multiply, because signing devices differ in memory:
 *
 *   METHOD_TABLES  log/antilog tables, 384 KB as laid out here (256 KB minimum)
 *   METHOD_NIBBLE  no global tables; each coefficient builds four 16-entry
 *                  tables (128 bytes) and coefficients come from batch inversion
 *   METHOD_BITWISE no tables at all; shift-and-XOR multiplication
 *
 * Also: the UR 2.1 LT mixed-part encoder (SHA-256 seeded Xoshiro256**, alias
 * sampler, fragment chooser, XOR) as the baseline, and Bytewords and Base32
 * text encoders with CRC-32.
 */
#include <stdint.h>
#include <stddef.h>

#define GF_POLY 0x1100Bu
#define GF_ORDER 65535u

enum { METHOD_TABLES = 0, METHOD_NIBBLE = 1, METHOD_BITWISE = 2 };

static void zero16(uint16_t *p, int n) { for (int i = 0; i < n; i++) p[i] = 0; }

/* ------------------------------------------------------------------ field */

static uint16_t gf_exp[2 * GF_ORDER];
static uint16_t gf_log[65536];

void gf_init_tables(void) {
    uint32_t x = 1;
    for (uint32_t i = 0; i < GF_ORDER; i++) {
        gf_exp[i] = gf_exp[i + GF_ORDER] = (uint16_t)x;
        gf_log[x] = (uint16_t)i;
        x <<= 1;
        if (x & 0x10000u) x ^= GF_POLY;
    }
}

static inline uint16_t mul_tab(uint16_t a, uint16_t b) {
    if (!a || !b) return 0;
    return gf_exp[gf_log[a] + gf_log[b]];
}
static inline uint16_t inv_tab(uint16_t a) { return gf_exp[GF_ORDER - gf_log[a]]; }

uint16_t mul_bit(uint16_t a, uint16_t b) {
    uint32_t r = 0, aa = a;
    while (b) {
        if (b & 1) r ^= aa;
        b >>= 1;
        aa <<= 1;
        if (aa & 0x10000u) aa ^= GF_POLY;
    }
    return (uint16_t)r;
}

static uint16_t inv_bit(uint16_t a) {          /* a^(2^16 - 2) */
    uint16_t result = 1, base = a;
    for (int i = 1; i < 16; i++) {             /* exponent bits 1..15 are set, bit 0 clear */
        base = mul_bit(base, base);
        result = mul_bit(result, base);
    }
    return result;
}

/* acc[k] ^= c * src[k] */
static void muladd_tab(uint16_t *acc, uint16_t c, const uint16_t *src, int n) {
    if (!c) return;
    uint32_t lc = gf_log[c];
    for (int k = 0; k < n; k++) {
        uint16_t s = src[k];
        if (s) acc[k] ^= gf_exp[lc + gf_log[s]];
    }
}

static void muladd_nib(uint16_t *acc, uint16_t c, const uint16_t *src, int n) {
    uint16_t t[4][16];
    uint32_t b = c;
    for (int j = 0; j < 4; j++) {
        uint16_t base[4];
        for (int i = 0; i < 4; i++) {          /* base[i] = c * x^(4j+i) */
            base[i] = (uint16_t)b;
            b <<= 1;
            if (b & 0x10000u) b ^= GF_POLY;
        }
        t[j][0] = 0;
        for (int v = 1; v < 16; v++) {
            int low = __builtin_ctz(v);
            t[j][v] = t[j][v & (v - 1)] ^ base[low];
        }
    }
    for (int k = 0; k < n; k++) {
        uint16_t s = src[k];
        acc[k] ^= t[0][s & 15] ^ t[1][(s >> 4) & 15] ^ t[2][(s >> 8) & 15] ^ t[3][s >> 12];
    }
}

static void muladd_bit(uint16_t *acc, uint16_t c, const uint16_t *src, int n) {
    for (int k = 0; k < n; k++) acc[k] ^= mul_bit(c, src[k]);
}

static void muladd(int method, uint16_t *acc, uint16_t c, const uint16_t *src, int n) {
    if (method == METHOD_TABLES) muladd_tab(acc, c, src, n);
    else if (method == METHOD_NIBBLE) muladd_nib(acc, c, src, n);
    else muladd_bit(acc, c, src, n);
}

/* Invert m nonzero elements in place: one inversion plus 3(m-1) multiplications. */
static void batch_invert_bit(uint16_t *v, int m, uint16_t *prefix) {
    uint16_t acc = 1;
    for (int i = 0; i < m; i++) { prefix[i] = acc; acc = mul_bit(acc, v[i]); }
    uint16_t inv = inv_bit(acc);
    for (int i = m - 1; i >= 0; i--) {
        uint16_t vi = v[i];
        v[i] = mul_bit(inv, prefix[i]);
        inv = mul_bit(inv, vi);
    }
}

/* coef[i] = 1 / (x ^ ys[i]) */
static void coefficients(int method, uint16_t *coef, uint16_t x, const uint16_t *ys, int m, uint16_t *scratch) {
    if (method == METHOD_TABLES) {
        for (int i = 0; i < m; i++) coef[i] = inv_tab((uint16_t)(x ^ ys[i]));
    } else {
        for (int i = 0; i < m; i++) coef[i] = (uint16_t)(x ^ ys[i]);
        batch_invert_bit(coef, m, scratch);
    }
}

/* -------------------------------------------------------- repair kernels */

/*
 * One repair row: out = sum over the m fragments listed of c(x, y_i) * fragment_i.
 * The encoder calls it with every fragment; a decoder calls it, with the known
 * fragments, to remove their contribution from an arriving repair row.
 * frags holds seqLen fragments of nsym symbols each; idx lists which to use.
 */
void repair_row(int method, uint16_t *out, uint16_t x, const uint16_t *frags,
                const uint16_t *idx, int m, int nsym, uint16_t *coef, uint16_t *scratch) {
    coefficients(method, coef, x, idx, m, scratch);
    for (int i = 0; i < m; i++) muladd(method, out, coef[i], frags + (size_t)idx[i] * nsym, nsym);
}

/*
 * Final solve: rows[r] (r < e) are repair rows already reduced to the e missing
 * fragments at points ys[]; xs[] are the rows' points. Writes the e fragments to out.
 * Uses the closed-form Cauchy inverse one output at a time, so memory is O(e).
 */
void cauchy_solve(int method, uint16_t *out, const uint16_t *rows, const uint16_t *xs,
                  const uint16_t *ys, int e, int nsym,
                  uint16_t *a_y, uint16_t *b_x, uint16_t *da, uint16_t *db,
                  uint16_t *rowinv, uint16_t *scratch) {
    uint16_t (*mul)(uint16_t, uint16_t) = (method == METHOD_TABLES) ? 0 : mul_bit;
#define MUL(p, q) (mul ? mul((p), (q)) : mul_tab((p), (q)))
    for (int u = 0; u < e; u++) {              /* a(y_u) = prod_r (y_u ^ x_r) */
        uint16_t p = 1;
        for (int r = 0; r < e; r++) p = MUL(p, (uint16_t)(ys[u] ^ xs[r]));
        a_y[u] = p;
    }
    for (int r = 0; r < e; r++) {              /* b(x_r) = prod_u (x_r ^ y_u) */
        uint16_t p = 1;
        for (int u = 0; u < e; u++) p = MUL(p, (uint16_t)(xs[r] ^ ys[u]));
        b_x[r] = p;
    }
    for (int r = 0; r < e; r++) {              /* a'(x_r) */
        uint16_t p = 1;
        for (int k = 0; k < e; k++) if (k != r) p = MUL(p, (uint16_t)(xs[r] ^ xs[k]));
        da[r] = p;
    }
    for (int u = 0; u < e; u++) {              /* b'(y_u) */
        uint16_t p = 1;
        for (int k = 0; k < e; k++) if (k != u) p = MUL(p, (uint16_t)(ys[u] ^ ys[k]));
        db[u] = p;
    }
    for (int u = 0; u < e; u++) {
        for (int r = 0; r < e; r++)
            rowinv[r] = MUL(MUL((uint16_t)(xs[r] ^ ys[u]), da[r]), db[u]);
        if (method == METHOD_TABLES) {
            for (int r = 0; r < e; r++) rowinv[r] = MUL(MUL(a_y[u], b_x[r]), inv_tab(rowinv[r]));
        } else {
            batch_invert_bit(rowinv, e, scratch);
            for (int r = 0; r < e; r++) rowinv[r] = MUL(MUL(a_y[u], b_x[r]), rowinv[r]);
        }
        uint16_t *o = out + (size_t)u * nsym;
        zero16(o, nsym);
        for (int r = 0; r < e; r++) muladd(method, o, rowinv[r], rows + (size_t)r * nsym, nsym);
    }
#undef MUL
}

/* ------------------------------------------------- UR 2.1 LT baseline */

static const uint32_t K256[64] = {
    0x428a2f98,0x71374491,0xb5c0fbcf,0xe9b5dba5,0x3956c25b,0x59f111f1,0x923f82a4,0xab1c5ed5,
    0xd807aa98,0x12835b01,0x243185be,0x550c7dc3,0x72be5d74,0x80deb1fe,0x9bdc06a7,0xc19bf174,
    0xe49b69c1,0xefbe4786,0x0fc19dc6,0x240ca1cc,0x2de92c6f,0x4a7484aa,0x5cb0a9dc,0x76f988da,
    0x983e5152,0xa831c66d,0xb00327c8,0xbf597fc7,0xc6e00bf3,0xd5a79147,0x06ca6351,0x14292967,
    0x27b70a85,0x2e1b2138,0x4d2c6dfc,0x53380d13,0x650a7354,0x766a0abb,0x81c2c92e,0x92722c85,
    0xa2bfe8a1,0xa81a664b,0xc24b8b70,0xc76c51a3,0xd192e819,0xd6990624,0xf40e3585,0x106aa070,
    0x19a4c116,0x1e376c08,0x2748774c,0x34b0bcb5,0x391c0cb3,0x4ed8aa4a,0x5b9cca4f,0x682e6ff3,
    0x748f82ee,0x78a5636f,0x84c87814,0x8cc70208,0x90befffa,0xa4506ceb,0xbef9a3f7,0xc67178f2};

#define ROR(x, n) (((x) >> (n)) | ((x) << (32 - (n))))

/* SHA-256 of a message of at most 55 bytes (one block): all the chooser needs. */
static void sha256_short(const uint8_t *msg, int len, uint8_t out[32]) {
    uint32_t h[8] = {0x6a09e667,0xbb67ae85,0x3c6ef372,0xa54ff53a,0x510e527f,0x9b05688c,0x1f83d9ab,0x5be0cd19};
    uint8_t block[64];
    for (int i = 0; i < 64; i++) block[i] = 0;
    for (int i = 0; i < len; i++) block[i] = msg[i];
    block[len] = 0x80;
    uint64_t bits = (uint64_t)len * 8;
    for (int i = 0; i < 8; i++) block[63 - i] = (uint8_t)(bits >> (8 * i));
    uint32_t w[64];
    for (int i = 0; i < 16; i++)
        w[i] = (uint32_t)block[4*i] << 24 | (uint32_t)block[4*i+1] << 16 | (uint32_t)block[4*i+2] << 8 | block[4*i+3];
    for (int i = 16; i < 64; i++) {
        uint32_t s0 = ROR(w[i-15], 7) ^ ROR(w[i-15], 18) ^ (w[i-15] >> 3);
        uint32_t s1 = ROR(w[i-2], 17) ^ ROR(w[i-2], 19) ^ (w[i-2] >> 10);
        w[i] = w[i-16] + s0 + w[i-7] + s1;
    }
    uint32_t a=h[0],b=h[1],c=h[2],d=h[3],e=h[4],f=h[5],g=h[6],hh=h[7];
    for (int i = 0; i < 64; i++) {
        uint32_t S1 = ROR(e, 6) ^ ROR(e, 11) ^ ROR(e, 25);
        uint32_t ch = (e & f) ^ (~e & g);
        uint32_t t1 = hh + S1 + ch + K256[i] + w[i];
        uint32_t S0 = ROR(a, 2) ^ ROR(a, 13) ^ ROR(a, 22);
        uint32_t mj = (a & b) ^ (a & c) ^ (b & c);
        uint32_t t2 = S0 + mj;
        hh = g; g = f; f = e; e = d + t1; d = c; c = b; b = a; a = t1 + t2;
    }
    h[0]+=a; h[1]+=b; h[2]+=c; h[3]+=d; h[4]+=e; h[5]+=f; h[6]+=g; h[7]+=hh;
    for (int i = 0; i < 8; i++) {
        out[4*i] = (uint8_t)(h[i] >> 24); out[4*i+1] = (uint8_t)(h[i] >> 16);
        out[4*i+2] = (uint8_t)(h[i] >> 8); out[4*i+3] = (uint8_t)h[i];
    }
}

typedef struct { uint64_t s[4]; } xoshiro;

static uint64_t rotl64(uint64_t x, int k) { return (x << k) | (x >> (64 - k)); }

static uint64_t xo_next(xoshiro *r) {
    uint64_t *s = r->s;
    uint64_t result = rotl64(s[1] * 5, 7) * 9;
    uint64_t t = s[1] << 17;
    s[2] ^= s[0]; s[3] ^= s[1]; s[1] ^= s[2]; s[0] ^= s[3];
    s[2] ^= t; s[3] = rotl64(s[3], 45);
    return result;
}
static double xo_double(xoshiro *r) { return (double)xo_next(r) / 18446744073709551616.0; }
static int xo_int(xoshiro *r, int lo, int hi) { return (int)(xo_double(r) * (double)(hi - lo + 1)) + lo; }

/* Alias sampler for P(degree d) proportional to 1/d, built once per seqLen. */
void sampler_build(int n, double *probs, int *aliases, double *P, int *S, int *L) {
    double total = 0;
    for (int i = 0; i < n; i++) total += 1.0 / (double)(i + 1);
    for (int i = 0; i < n; i++) P[i] = (1.0 / (double)(i + 1)) * (double)n / total;
    int ns = 0, nl = 0;
    for (int i = n - 1; i >= 0; i--) { if (P[i] < 1.0) S[ns++] = i; else L[nl++] = i; }
    while (ns && nl) {
        int a = S[--ns], g = L[--nl];
        probs[a] = P[a]; aliases[a] = g;
        P[g] += P[a] - 1.0;
        if (P[g] < 1.0) S[ns++] = g; else L[nl++] = g;
    }
    while (nl) probs[L[--nl]] = 1.0;
    while (ns) probs[S[--ns]] = 1.0;
}

/* Fragment indexes for mixed part seqNum; returns the degree. remaining needs seqLen ints. */
int choose_fragments(uint32_t seq_num, int seq_len, uint32_t checksum,
                     const double *probs, const int *aliases, int *chosen, int *remaining) {
    uint8_t seed[8] = {(uint8_t)(seq_num >> 24), (uint8_t)(seq_num >> 16), (uint8_t)(seq_num >> 8), (uint8_t)seq_num,
                       (uint8_t)(checksum >> 24), (uint8_t)(checksum >> 16), (uint8_t)(checksum >> 8), (uint8_t)checksum};
    uint8_t d[32];
    sha256_short(seed, 8, d);
    xoshiro r;
    for (int i = 0; i < 4; i++) {
        uint64_t v = 0;
        for (int j = 0; j < 8; j++) v = v << 8 | d[8*i + j];
        r.s[i] = v;
    }
    double r1 = xo_double(&r), r2 = xo_double(&r);
    int i = (int)((double)seq_len * r1);
    int degree = (r2 < probs[i] ? i : aliases[i]) + 1;
    for (int k = 0; k < seq_len; k++) remaining[k] = k;
    int left = seq_len;
    for (int c = 0; c < degree; c++) {
        int pick = xo_int(&r, 0, left - 1);
        chosen[c] = remaining[pick];
        for (int k = pick; k < left - 1; k++) remaining[k] = remaining[k + 1];
        left--;
    }
    return degree;
}

/* XOR the chosen fragments into out (fragment length in 32-bit words, padded). */
void lt_mix(uint32_t *out, const uint32_t *frags, const int *chosen, int degree, int nwords) {
    for (int k = 0; k < nwords; k++) out[k] = 0;
    for (int c = 0; c < degree; c++) {
        const uint32_t *f = frags + (size_t)chosen[c] * nwords;
        for (int k = 0; k < nwords; k++) out[k] ^= f[k];
    }
}

/* --------------------------------------------------- text encoders */

static uint32_t crc_table[256];
void crc_init(void) {
    for (uint32_t i = 0; i < 256; i++) {
        uint32_t c = i;
        for (int k = 0; k < 8; k++) c = (c & 1) ? 0xEDB88320u ^ (c >> 1) : c >> 1;
        crc_table[i] = c;
    }
}
uint32_t crc32(const uint8_t *p, int n) {
    uint32_t c = 0xFFFFFFFFu;
    for (int i = 0; i < n; i++) c = crc_table[(c ^ p[i]) & 0xFF] ^ (c >> 8);
    return c ^ 0xFFFFFFFFu;
}

/* Minimal Bytewords: first and last letters of each word, CRC-32 appended. */
extern const char bytewords_minimal[512];

int bytewords_encode(char *out, const uint8_t *data, int n) {
    uint32_t c = crc32(data, n);
    int o = 0;
    for (int i = 0; i < n + 4; i++) {
        uint8_t b = i < n ? data[i] : (uint8_t)(c >> (8 * (3 - (i - n))));
        out[o++] = bytewords_minimal[2 * b];
        out[o++] = bytewords_minimal[2 * b + 1];
    }
    return o;
}

/* RFC 4648 Base32 alphabet, no padding, CRC-32 appended to the data first. */
int base32_encode(char *out, const uint8_t *data, int n) {
    static const char A[] = "ABCDEFGHIJKLMNOPQRSTUVWXYZ234567";
    uint32_t c = crc32(data, n);
    uint32_t buf = 0;
    int bits = 0, o = 0;
    for (int i = 0; i < n + 4; i++) {
        uint8_t b = i < n ? data[i] : (uint8_t)(c >> (8 * (3 - (i - n))));
        buf = buf << 8 | b;
        bits += 8;
        while (bits >= 5) { out[o++] = A[(buf >> (bits - 5)) & 31]; bits -= 5; }
    }
    if (bits) out[o++] = A[(buf << (5 - bits)) & 31];
    return o;
}

