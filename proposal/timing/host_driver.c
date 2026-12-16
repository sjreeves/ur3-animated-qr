/* Calls the target entry points natively, in run_emu.py's order, and prints return values to compare. */
#include <stdio.h>
#include <stdint.h>
void t_tables(void); void t_setup(int, int, int, int); void t_clear(void);
uint32_t t_encode(int); uint32_t t_rowupdate(int); uint32_t t_solve(int);
void t_lt_setup(int, int, int, int); uint32_t t_lt(int); uint32_t t_text(int, int);
int main(void) {
    static const int P[] = {3000, 20000, 70000}, F[] = {30, 68, 138, 465, 1150}; static const double Ls[] = {0.10, 0.30};
    t_tables();
    for (int f = 0; f < 5; f++) for (int w = 0; w < 2; w++) printf("text %d %d %u\n", F[f], w, t_text(w, F[f] + 12));
    for (int p = 0; p < 3; p++) for (int f = 0; f < 5; f++) {
        int N = (P[p] + F[f] - 1) / F[f], nsym = (F[f] + 1) / 2;
        if (N < 2) continue;
        t_lt_setup(N, F[f], 0, 0);
        uint32_t s = 0; for (int k = 0; k < 20; k++) s += t_lt(k);
        printf("lt %d %d %u\n", P[p], F[f], s);
        for (int l = 0; l < 2; l++) {
            int e = (int)(N * Ls[l] + 0.5); if (e < 1) e = 1;
            t_setup(N, nsym, e, 0);
            for (int m = 0; m < 3; m++) {
                if (l == 0) { t_clear(); printf("enc %d %d %d %u\n", P[p], F[f], m, t_encode(m)); }
                t_clear(); printf("row %d %d %d %d %u\n", P[p], F[f], l, m, t_rowupdate(m));
                printf("solve %d %d %d %d %u\n", P[p], F[f], l, m, t_solve(m));
            }
        }
    }
    return 0;
}
