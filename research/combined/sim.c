// Plays a Fantasy Premier League season from a table of scores. Real rules: £100m, 2/5/5/3, three a club, half-profit selling
// price, banked free transfers, automatic substitutions, vice-captain, hits, and the chips.
#include <math.h>
#include <stdlib.h>
#include <string.h>
#define MAXN 1100
typedef struct {
  int n, H;
  const int *pos, *team, *price;
  const double *pts, *mins;
  const float *X, *C;
} S; // X[w][h][i], C[w][i]; team,price,pts,mins [i][38]
typedef struct {
  double bw, gam, thr, hitthr;
  int maxft, hits;
  double tc, bb, fh, wc;
  int wc1, wc2; // first week of each set the wildcard is played in (-1: when it gains more than wc)
  int maxhit;
  double capw;
  int sets, must; // sets of chips in play: 1 the first, 2 the second, 3 both. must: with more chips than weeks left, play the best
  int bb2; // first week the second set's bench boost is played in
} P;
static inline void srt(double *a, int n) {
  for (int i = 1; i < n; i++) {
    double x = a[i];
    int j = i - 1;
    while (j >= 0 && a[j] < x) {
      a[j + 1] = a[j];
      j--;
    }
    a[j + 1] = x;
  }
}
static double xi(const float *x, const int *sq, const int *pos, double bw, double capw) {
  double q[4][5];
  int c[4] = {0, 0, 0, 0};
  for (int k = 0; k < 15; k++) {
    int i = sq[k];
    q[pos[i]][c[pos[i]]++] = x[i];
  }
  for (int p = 0; p < 4; p++) srt(q[p], c[p]);
  double v = q[0][0] + q[1][0] + q[1][1] + q[1][2] + q[2][0] + q[2][1] + q[3][0];
  double r[7] = {q[1][3], q[1][4], q[2][2], q[2][3], q[2][4], q[3][1], q[3][2]};
  srt(r, 7);
  v += r[0] + r[1] + r[2] + r[3];
  double cap = q[1][0];
  if (q[2][0] > cap) cap = q[2][0];
  if (q[3][0] > cap) cap = q[3][0];
  return v + capw * cap + bw * (r[4] * 1.3 + r[5] * 0.6 + r[6] * 0.25 + 0.35 * q[0][1]);
}
static double val(const S *s, int w, const int *sq, const P *p) {
  double v = 0, g = 1;
  for (int h = 0; h < s->H; h++) {
    if (w + h > 37) break;
    v += g * xi(s->X + ((size_t)w * s->H + h) * s->n, sq, s->pos, p->bw, p->capw);
    g *= p->gam;
  }
  return v;
}
static double val1(const S *s, int w, const int *sq, const P *p, double bw) {
  return xi(s->X + ((size_t)w * s->H) * s->n, sq, s->pos, bw, p->capw);
}
static _Thread_local int cand[4][80], nc[4];
static void mkc(const S *s, int w, double gam, int H, int layers) {
  static _Thread_local double hv[MAXN];
  for (int i = 0; i < s->n; i++) {
    double v = 0, g = 1;
    for (int h = 0; h < H; h++) {
      if (w + h > 37) break;
      v += g * s->X[((size_t)w * s->H + h) * s->n + i];
      g *= gam;
    }
    hv[i] = v;
  }
  for (int q = 0; q < 4; q++) nc[q] = 0;
  for (int i = 0; i < s->n; i++) {
    int pr = s->price[i * 38 + w];
    if (pr <= 0 || hv[i] <= 0) continue;
    int d = 0;
    for (int j = 0; j < s->n && d < layers; j++)
      if (j != i && s->pos[j] == s->pos[i] && s->price[j * 38 + w] > 0 && s->price[j * 38 + w] <= pr && hv[j] > hv[i]) d++;
    if (d < layers && nc[s->pos[i]] < 80) cand[s->pos[i]][nc[s->pos[i]]++] = i;
  }
}
static int in(const int *sq, int i) {
  for (int k = 0; k < 15; k++)
    if (sq[k] == i) return 1;
  return 0;
}
static int tc(const S *s, int w, const int *sq, int t) {
  int c = 0;
  for (int k = 0; k < 15; k++) c += s->team[sq[k] * 38 + w] == t;
  return c;
}
static int clubs(const S *s, int w, const int *sq, int a, int b) {
  if (tc(s, w, sq, s->team[a * 38 + w]) > 3) return 0;
  return b < 0 || tc(s, w, sq, s->team[b * 38 + w]) <= 3;
}
static int sell(int buy, int now) { return now > buy ? buy + (now - buy) / 2 : now; }
typedef struct {
  double g;
  int k1, j1, k2, j2;
} M;
static double obj(const S *s, int w, const int *sq, const P *p, int one) {
  return one ? val1(s, w, sq, p, p->bw) : val(s, w, sq, p);
}
static M best(const S *s, int w, int *sq, const int *sp, int bank, const P *p, int pairs, int one) {
  M b = {0, -1, -1, -1, -1};
  double v0 = obj(s, w, sq, p, one);
  for (int k = 0; k < 15; k++) {
    int o = sq[k], q = s->pos[o];
    for (int c = 0; c < nc[q]; c++) {
      int j = cand[q][c];
      if (in(sq, j)) continue;
      if (s->price[j * 38 + w] > bank + sp[k]) continue;
      sq[k] = j;
      if (clubs(s, w, sq, j, -1)) {
        double g = obj(s, w, sq, p, one) - v0;
        if (g > b.g + 1e-9) {
          b.g = g;
          b.k1 = k;
          b.j1 = j;
          b.k2 = -1;
        }
      }
      sq[k] = o;
    }
  }
  if (!pairs) return b;
  M b2 = {0, -1, -1, -1, -1};
  for (int k = 0; k < 15; k++)
    for (int l = k + 1; l < 15; l++) {
      int o = sq[k], r = sq[l], q = s->pos[o], u = s->pos[r];
      int m = bank + sp[k] + sp[l];
      for (int c = 0; c < nc[q]; c++) {
        int j = cand[q][c];
        if (in(sq, j) || s->price[j * 38 + w] > m) continue;
        for (int d = 0; d < nc[u]; d++) {
          int i = cand[u][d];
          if (i == j || in(sq, i) || s->price[j * 38 + w] + s->price[i * 38 + w] > m) continue;
          if (q == u && d < c) continue;
          sq[k] = j;
          sq[l] = i;
          if (clubs(s, w, sq, j, i)) {
            double g = obj(s, w, sq, p, one) - v0;
            if (g > b2.g + 1e-9) {
              b2.g = g;
              b2.k1 = k;
              b2.j1 = j;
              b2.k2 = l;
              b2.j2 = i;
            }
          }
          sq[k] = o;
          sq[l] = r;
        }
      }
    }
  b2.g = b2.g;
  if (pairs == 2) return b2.g > b.g + 1e-9 ? b2 : b; // caller compares
  return b2;
}
static void apply(const S *s, int w, int *sq, int *buy, int *sp, int *bank, int k, int j) {
  *bank += sp[k] - s->price[j * 38 + w];
  sq[k] = j;
  buy[k] = s->price[j * 38 + w];
  sp[k] = buy[k];
}
static void optim(const S *s, int w, int *sq, int *buy, int *sp, int *bank, const P *p, int one) {
  for (int it = 0; it < 60; it++) {
    M m = best(s, w, sq, sp, *bank, p, 0, one);
    if (m.k1 < 0) {
      m = best(s, w, sq, sp, *bank, p, 2, one);
      if (m.k1 < 0) break;
    }
    apply(s, w, sq, buy, sp, bank, m.k1, m.j1);
    if (m.k2 >= 0) apply(s, w, sq, buy, sp, bank, m.k2, m.j2);
  }
}
static double play(const S *s, int w, const int *sq, int chip, int *capout) { // chip 1 triple captain, 2 bench boost
  const float *x = s->X + ((size_t)w * s->H) * s->n, *c = s->C + (size_t)w * s->n;
  int o[15];
  for (int k = 0; k < 15; k++) o[k] = sq[k];
  for (int a = 1; a < 15; a++) {
    int t = o[a], b = a - 1;
    while (b >= 0 && x[o[b]] < x[t]) {
      o[b + 1] = o[b];
      b--;
    }
    o[b + 1] = t;
  }
  int st[15] = {0}, cnt[4] = {0}, need[4] = {1, 3, 2, 1}, num = 0;
  for (int k = 0; k < 15; k++) {
    int q = s->pos[o[k]];
    if (cnt[q] < need[q]) {
      st[k] = 1;
      cnt[q]++;
      num++;
    }
  }
  for (int k = 0; k < 15 && num < 11; k++)
    if (!st[k] && s->pos[o[k]] != 0) {
      st[k] = 1;
      cnt[s->pos[o[k]]]++;
      num++;
    }
  int cap = -1, vc = -1;
  for (int k = 0; k < 15; k++)
    if (st[k]) {
      if (cap < 0 || c[o[k]] > c[o[cap]]) {
        vc = cap;
        cap = k;
      } else if (vc < 0 || c[o[k]] > c[o[vc]]) vc = k;
    }
  *capout = o[cap];
#define PL(k) (s->mins[o[k] * 38 + w] > 0)
#define PT(k) (s->pts[o[k] * 38 + w])
  double t = 0;
  if (chip == 2) {
    for (int k = 0; k < 15; k++) t += PT(k);
  } else {
    int f[15];
    memcpy(f, st, sizeof f);
    int c2[4];
    memcpy(c2, cnt, sizeof c2);
    for (int k = 0; k < 15; k++)
      if (st[k] && !PL(k)) {
        int q = s->pos[o[k]];
        for (int b = 0; b < 15; b++) {
          if (st[b] || f[b] || !PL(b)) continue;
          int u = s->pos[o[b]];
          if ((q == 0) != (u == 0)) continue;
          if (q != u && q != 0 && c2[q] - 1 < need[q]) continue;
          f[k] = 0;
          f[b] = 1;
          c2[q]--;
          c2[u]++;
          break;
        }
      }
    for (int k = 0; k < 15; k++)
      if (f[k]) t += PT(k);
  }
  int ck = PL(cap) ? cap : vc;
  if (PL(ck)) t += PT(ck) * (chip == 1 ? 2 : 1);
  return t;
}
// what each chip is expected to add in week w: the captain once more, the bench, the best squad for that week alone
static double captain(const S *s, int w, const int *sq) {
  const float *x = s->X + ((size_t)w * s->H) * s->n;
  double m = -9;
  for (int k = 0; k < 15; k++)
    if (s->pos[sq[k]] != 0 && x[sq[k]] > m) m = x[sq[k]];
  return m;
}
static double bench(const S *s, int w, const int *sq) {
  const float *x = s->X + ((size_t)w * s->H) * s->n;
  double all = 0;
  for (int k = 0; k < 15; k++) all += x[sq[k]];
  return all - xi(x, sq, s->pos, 0, 0);
}
static double freehit(const S *s, int w, const int *sq, const int *buy, const int *sp, int bank, const P *p, int layers, int *q2) {
  int b2[15], s2[15];
  memcpy(q2, sq, 60);
  memcpy(b2, buy, 60);
  memcpy(s2, sp, 60);
  mkc(s, w, 1, 1, layers);
  optim(s, w, q2, b2, s2, &bank, p, 1);
  return val1(s, w, q2, p, 0) - val1(s, w, sq, p, 0);
}
// out: points per week (after hits). log: per week captain, transfers, chip (1 triple captain, 2 bench boost, 3 free hit, 4 wildcard),
// free transfers. promised: what each chip was expected to add when it was played. returns transfers made
int run(int n, int H, const int *pos, const int *team, const int *price, const double *pts, const double *mins, const float *X,
        const float *C, int start, int end, const double *pd, int layers, double *out, int *log, int *sqio, int useinit, double *promised) {
  S s = {n, H, pos, team, price, pts, mins, X, C};
  P p = {pd[0], pd[1], pd[2], pd[3],       (int)pd[4],  (int)pd[5],  pd[6],
         pd[7], pd[8], pd[9], (int)pd[10], (int)pd[11], (int)pd[12], pd[13], (int)pd[14], (int)pd[15], (int)pd[16]};
  int sq[15], buy[15], sp[15], bank = 1000, tot = 0;
  double g = p.gam;
  mkc(&s, start, g, H, layers);
  if (useinit) {
    memcpy(sq, sqio, sizeof sq);
    for (int k = 0; k < 15; k++) {
      buy[k] = sqio[15 + k];
    }
    bank = sqio[30];
  } else {
    int k = 0, nd[4] = {2, 5, 5, 3};
    for (int q = 0; q < 4; q++)
      for (int c = 0; c < nd[q]; c++) {
        int b = -1;
        for (int i = 0; i < n; i++) {
          if (pos[i] != q || price[i * 38 + start] <= 0) continue;
          int dup = 0, tm = 0;
          for (int z = 0; z < k; z++) {
            dup |= sq[z] == i;
            tm += team[sq[z] * 38 + start] == team[i * 38 + start];
          }
          if (dup || tm >= 3) continue;
          if (b < 0 || price[i * 38 + start] < price[b * 38 + start]) b = i;
        }
        sq[k] = b;
        buy[k] = sp[k] = price[b * 38 + start];
        bank -= buy[k];
        k++;
      }
    optim(&s, start, sq, buy, sp, &bank, &p, 0);
  }
  int ft = useinit && sqio[31] > 0 ? sqio[31] : 1;
  int have[2][4]; // tc bb fh wc still to play, in each set
  for (int h = 0; h < 2; h++) {
    int in = p.sets >> h & 1;
    have[h][0] = in && p.tc < 1e8;
    have[h][1] = in && p.bb < 1e8;
    have[h][2] = in && p.fh < 1e8;
    have[h][3] = in && (p.wc < 1e8 || (h ? p.wc2 : p.wc1) >= 0);
  }
  for (int w = start; w <= end; w++) {
    int half = w >= 19, *hv = have[half];
    int any = 0;
    for (int i = 0; i < n && !any; i++) any = mins[i * 38 + w] > 0;
    for (int k = 0; k < 15; k++) sp[k] = sell(buy[k], price[sq[k] * 38 + w]);
    mkc(&s, w, g, H, layers);
    int used = 0, chip = 0;
    double hit = 0;
    if (!any && pts) {
      out[w] = 0;
      log[w * 4] = -1;
      continue;
    }
    if (w > start || useinit) {
      int left = (half ? 37 : 18) - w;
      double cut = left < 4 ? 0.5 + 0.125 * left : 1; // the bars come down over the last four weeks of a set
      int must = p.must && hv[0] + hv[1] + hv[2] + hv[3] > left;
      if (hv[3]) {
        int q2[15], b2[15], s2[15], bk = bank, from = half ? p.wc2 : p.wc1;
        memcpy(q2, sq, 60);
        memcpy(b2, buy, 60);
        memcpy(s2, sp, 60);
        optim(&s, w, q2, b2, s2, &bk, &p, 0);
        double gain = val(&s, w, q2, &p) - val(&s, w, sq, &p);
        if (from >= 0 ? w >= from : gain > p.wc || left == 0) {
          memcpy(sq, q2, 60);
          memcpy(buy, b2, 60);
          memcpy(sp, s2, 60);
          bank = bk;
          chip = 4;
          hv[3] = 0;
          if (promised) promised[3] = gain;
        }
      }
      if (!chip && hv[2]) {
        int q2[15], cp;
        double gain = freehit(&s, w, sq, buy, sp, bank, &p, layers, q2);
        mkc(&s, w, g, H, layers);
        double other = fmax(hv[0] ? captain(&s, w, sq) : -1, hv[1] ? bench(&s, w, sq) : -1);
        if (gain > p.fh * cut || (p.must ? must && gain >= other : left == 0)) {
          out[w] = play(&s, w, q2, 0, &cp);
          hv[2] = 0;
          if (promised) promised[2] = gain;
          log[w * 4] = cp;
          log[w * 4 + 1] = 0;
          log[w * 4 + 2] = 3;
          log[w * 4 + 3] = ft; // the saved transfers are kept, none is added
          continue;
        }
      }
      if (!chip) {
        for (;;) {
          int free = ft - used;
          if (free <= 0 && !(p.hits && used - ft < p.maxhit)) break;
          M m = best(&s, w, sq, sp, bank, &p, 0, 0);
          M m2 = {0, -1, -1, -1, -1};
          if (free >= 2 || (p.hits && free >= 1)) m2 = best(&s, w, sq, sp, bank, &p, 1, 0);
          double need1 = free >= 1 ? ((ft >= p.maxft && used == 0) ? 0 : p.thr) : p.hitthr;
          double need2 = free >= 2 ? ((ft >= p.maxft && used == 0) ? p.thr : 2 * p.thr) : p.thr + p.hitthr;
          double e1 = m.k1 >= 0 ? m.g - need1 : -1, e2 = m2.k1 >= 0 ? m2.g - need2 : -1;
          if (e1 <= 1e-9 && e2 <= 1e-9) break;
          if (e2 > e1 + 1e-9) {
            apply(&s, w, sq, buy, sp, &bank, m2.k1, m2.j1);
            apply(&s, w, sq, buy, sp, &bank, m2.k2, m2.j2);
            used += 2;
          } else {
            apply(&s, w, sq, buy, sp, &bank, m.k1, m.j1);
            used++;
          }
        }
        if (used > ft) hit = 4.0 * (used - ft);
        ft -= used;
        if (ft < 0) ft = 0;
      }
      tot += used;
      if (ft < p.maxft && chip != 4) ft++; // a wildcard keeps the saved transfers and adds none
      if (!chip) {
        double c = captain(&s, w, sq), b = bench(&s, w, sq);
        if (hv[0] && (c > p.tc * cut || (p.must ? must && (!hv[1] || c >= b) : left == 0))) {
          chip = 1;
          hv[0] = 0;
          if (promised) promised[0] = c;
        } else if (hv[1] && (!half || w >= p.bb2) && (b > p.bb * cut || (p.must ? must : left == 1))) {
          chip = 2;
          hv[1] = 0;
          if (promised) promised[1] = b;
        }
      }
    }
    int cp;
    out[w] = play(&s, w, sq, chip == 1 ? 1 : chip == 2 ? 2 : 0, &cp) - hit;
    log[w * 4] = cp;
    log[w * 4 + 1] = used;
    log[w * 4 + 2] = chip;
    log[w * 4 + 3] = ft;
  }
  memcpy(sqio, sq, 60);
  memcpy(sqio + 15, buy, 60);
  sqio[30] = bank;
  sqio[31] = ft;
  return tot;
}
