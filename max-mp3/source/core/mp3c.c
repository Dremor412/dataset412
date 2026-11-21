/*
 * mp3c : cœur du codec « type MP3 » temps réel. Voir mp3c.h.
 */
#include "mp3c.h"

#include <math.h>
#include <string.h>

#ifndef M_PI
#define M_PI 3.14159265358979323846
#endif

#define NSFB        22
#define POW43_MAX   8206
#define GG_MIN      (-160)
#define GG_MAX      200
#define RES_MAX     4088.0   /* bits : main_data_begin sur 9 bits x 8 */
#define SIDE_BITS   84.0     /* en-tête + side info mono, par granule */

/* ------------------------------------------------------------------ tables */

static double g_ana[MP3C_BANDS][MP3C_TAPS];      /* filtres d'analyse */
static double g_syn[MP3C_BANDS][MP3C_TAPS];      /* filtres de synthèse */
static double g_mdct[MP3C_LINES][2 * MP3C_LINES];/* fenêtre sinus x noyau MDCT */
static double g_pow43[POW43_MAX + 1];
static int    g_ready = 0;

/* Bandes de facteurs d'échelle, blocs longs (MPEG-1, 44,1 kHz). */
static const int g_sfb[NSFB + 1] = {
	0, 4, 8, 12, 16, 20, 24, 30, 36, 44, 52, 62, 74, 90, 110, 134, 162, 196,
	238, 288, 342, 418, 576
};

static double bessel_i0(double x)
{
	double sum = 1.0, term = 1.0, q = x * x / 4.0;
	int k;
	for (k = 1; k < 64; k++) {
		term *= q / ((double)k * (double)k);
		sum += term;
		if (term < sum * 1e-17) break;
	}
	return sum;
}

/* Prototype passe-bas : sinus cardinal fenêtré par Kaiser. */
static void kaiser_proto(double wc, double beta, double *h)
{
	const double c = 0.5 * (MP3C_TAPS - 1);
	const double i0b = bessel_i0(beta);
	int n;
	for (n = 0; n < MP3C_TAPS; n++) {
		double t = n - c;
		double r = 2.0 * n / (MP3C_TAPS - 1) - 1.0;
		double w = bessel_i0(beta * sqrt(fmax(0.0, 1.0 - r * r))) / i0b;
		h[n] = w * sin(wc * t) / (M_PI * t);
	}
}

/* Reconstruction quasi parfaite : l'autocorrélation du prototype doit
 * s'annuler aux multiples de 2M (filtre de Nyquist). On minimise l'écart. */
static double proto_cost(const double *h)
{
	double r0 = 0.0, worst = 0.0;
	int n, l;
	for (n = 0; n < MP3C_TAPS; n++) r0 += h[n] * h[n];
	for (l = 1; 2 * MP3C_BANDS * l < MP3C_TAPS; l++) {
		int lag = 2 * MP3C_BANDS * l;
		double r = 0.0;
		for (n = 0; n + lag < MP3C_TAPS; n++) r += h[n] * h[n + lag];
		r = fabs(r) / r0;
		if (r > worst) worst = r;
	}
	return worst;
}

static void design_filterbank(void)
{
	static double h[MP3C_TAPS];
	const double beta = 9.0;
	const double w0 = M_PI / (2.0 * MP3C_BANDS);
	double best = w0, bestc = 1e30, lo, hi;
	const double phi = 0.5 * (sqrt(5.0) - 1.0);
	int i, k, n;

	/* balayage grossier puis section dorée */
	for (i = 0; i <= 400; i++) {
		double wc = w0 * (0.6 + 0.8 * i / 400.0);
		double c;
		kaiser_proto(wc, beta, h);
		c = proto_cost(h);
		if (c < bestc) { bestc = c; best = wc; }
	}
	lo = best - w0 * 0.004;
	hi = best + w0 * 0.004;
	for (i = 0; i < 60; i++) {
		double a = hi - phi * (hi - lo), b = lo + phi * (hi - lo);
		double ca, cb;
		kaiser_proto(a, beta, h); ca = proto_cost(h);
		kaiser_proto(b, beta, h); cb = proto_cost(h);
		if (ca < cb) hi = b; else lo = a;
	}
	kaiser_proto(0.5 * (lo + hi), beta, h);

	/* modulation cosinus (pseudo-QMF) */
	for (k = 0; k < MP3C_BANDS; k++) {
		double th = (k & 1) ? -M_PI / 4.0 : M_PI / 4.0;
		for (n = 0; n < MP3C_TAPS; n++) {
			double ph = (2 * k + 1) * M_PI / (2.0 * MP3C_BANDS) * (n - 0.5 * (MP3C_TAPS - 1));
			g_ana[k][n] = 2.0 * h[n] * cos(ph + th);
			g_syn[k][n] = 2.0 * h[n] * cos(ph - th);
		}
	}

	/* normalisation : énergie des sous-bandes = énergie du signal (bruit blanc) */
	{
		double e = 0.0, a;
		for (k = 0; k < MP3C_BANDS; k++)
			for (n = 0; n < MP3C_TAPS; n++) e += g_ana[k][n] * g_ana[k][n];
		a = 1.0 / sqrt(e / MP3C_BANDS);
		for (k = 0; k < MP3C_BANDS; k++)
			for (n = 0; n < MP3C_TAPS; n++) g_ana[k][n] *= a;
	}

	/* gain de reconstruction mesuré sur une impulsion -> synthèse à gain unité */
	{
		double y = 0.0;
		int m;
		/* x = impulsion à t = 0 ; x_k[m] = h_k[32 m] ; y[511] = sum f_k[511 - 32 m] x_k[m] */
		for (m = 0; MP3C_BANDS * m < MP3C_TAPS; m++)
			for (k = 0; k < MP3C_BANDS; k++)
				y += g_ana[k][MP3C_BANDS * m] * g_syn[k][MP3C_TAPS - 1 - MP3C_BANDS * m];
		for (k = 0; k < MP3C_BANDS; k++)
			for (n = 0; n < MP3C_TAPS; n++) g_syn[k][n] /= y;
	}
}

void mp3c_init_tables(void)
{
	int l, n, i;
	if (g_ready) return;
	design_filterbank();
	for (l = 0; l < MP3C_LINES; l++)
		for (n = 0; n < 2 * MP3C_LINES; n++) {
			double w = sin(M_PI * (n + 0.5) / (2.0 * MP3C_LINES));
			g_mdct[l][n] = sqrt(2.0 / MP3C_LINES) * w *
				cos(M_PI / MP3C_LINES * (n + 0.5 + MP3C_LINES / 2.0) * (l + 0.5));
		}
	for (i = 0; i <= POW43_MAX; i++) g_pow43[i] = pow((double)i, 4.0 / 3.0);
	g_ready = 1;
}

long mp3c_latency(void)
{
	/* encodeur : MDCT (1 granule) + sortie (1 granule) ; décodeur : IMDCT et
	 * recouvrement (1 granule) ; + retard du banc PQMF (511) ; vérifié par
	 * tests/test_mp3c.c */
	return 3 * MP3C_GRANULE + MP3C_TAPS - 1 - (MP3C_HOLD - 1);
}

/* ------------------------------------------------------------- paramètres */

void mp3c_params_default(mp3c_params *p)
{
	p->bitrate = 128.0;
	p->lowpass = 0.0;
	p->mask = 0.0;
	p->ath = 0.0;
	p->sfscale = 0.5;
	p->psy = 1;
	p->reservoir = 1;
	p->bypass = 0;
	p->freeze = 0;
}

double mp3c_auto_lowpass(double kbps, double sr)
{
	static const double tab[][2] = {
		{8, 2000}, {16, 3700}, {24, 5500}, {32, 7000}, {40, 8500}, {48, 10000},
		{56, 11000}, {64, 13000}, {80, 14500}, {96, 15600}, {112, 16500},
		{128, 17500}, {160, 18500}, {192, 19500}, {224, 19800}, {256, 20000},
		{320, 20500}
	};
	const int n = (int)(sizeof(tab) / sizeof(tab[0]));
	double f;
	int i;
	if (kbps <= tab[0][0]) f = tab[0][1];
	else if (kbps >= tab[n - 1][0]) f = tab[n - 1][1];
	else {
		f = tab[n - 1][1];
		for (i = 0; i < n - 1; i++)
			if (kbps < tab[i + 1][0]) {
				double t = (kbps - tab[i][0]) / (tab[i + 1][0] - tab[i][0]);
				f = tab[i][1] + t * (tab[i + 1][1] - tab[i][1]);
				break;
			}
	}
	/* à basse fréquence d'échantillonnage, le budget par raie augmente */
	f *= sr / 44100.0 > 1.0 ? 1.0 : sqrt(44100.0 / sr);
	if (f > 0.49 * sr) f = 0.49 * sr;
	return f;
}

/* -------------------------------------------------------------- encodeur */

void mp3c_enc_init(mp3c_enc *e, double sr)
{
	mp3c_init_tables();
	e->sr = sr > 0 ? sr : 44100.0;
	mp3c_enc_reset(e);
}

void mp3c_enc_reset(mp3c_enc *e)
{
	double sr = e->sr;
	memset(e, 0, sizeof(*e));
	e->sr = sr;
}

/* seuil absolu d'audition (Terhardt), dB SPL ; f en Hz */
static double ath_db(double f)
{
	double k = fmax(f, 20.0) / 1000.0;
	double a = 3.64 * pow(k, -0.8) - 6.5 * exp(-0.6 * (k - 3.3) * (k - 3.3)) + 1e-3 * k * k * k * k;
	return a > 100.0 ? 100.0 : a;
}

static double line_bits(int ix)
{
	if (ix == 0) return 0.75;
	if (ix == 1) return 3.0;
	return 3.0 + 2.0 * log2((double)ix) + (ix > 15 ? 2.0 : 0.0);
}

/* Quantifie les raies [0, nl) ; renvoie le nombre de bits estimé. */
static double quantize(const double *xr34, int nl, double gg, const int *sf,
                       double sfmult, int *ix)
{
	double bits = 0.0;
	int b, i, last = -1, sat = 0;
	for (b = 0; b < NSFB; b++) {
		int i0 = g_sfb[b], i1 = g_sfb[b + 1] < nl ? g_sfb[b + 1] : nl;
		/* pas = 2^(gg/4 - sfmult*sf) ; on quantifie |x|^0.75 * pas^-0.75 */
		double istep34 = pow(2.0, -0.75 * (gg / 4.0 - sfmult * sf[b]));
		for (i = i0; i < i1; i++) {
			double v = xr34[i] * istep34 + 0.4054;
			int q;
			if (v >= POW43_MAX + 1) { sat = 1; q = POW43_MAX; }   /* hors norme : interdit */
			else q = (int)v;
			ix[i] = q;
			if (q) last = i;
		}
	}
	for (i = 0; i <= last; i++) bits += line_bits(ix[i]);
	return sat ? 1e30 : bits;
}

static void encode_granule(mp3c_enc *e, const mp3c_params *p)
{
	double xr34[MP3C_GRANULE], best[MP3C_GRANULE];
	int ix[MP3C_GRANULE];
	double eb[NSFB], thr[NSFB];
	int sf[NSFB];
	double *xr = e->xr;
	double budget, avail, lp, sfmult, bestdist = 1e300, bestbits = 0.0, bestgg = 0.0;
	int k, l, n, b, i, nl, outer, bestover = 1 << 30, bestnz = 0;

	/* MDCT de chaque sous-bande (granule précédent + courant) */
	for (k = 0; k < MP3C_BANDS; k++) {
		const double *z = e->sb[k];
		for (l = 0; l < MP3C_LINES; l++) {
			double s = 0.0;
			for (n = 0; n < 2 * MP3C_LINES; n++) s += g_mdct[l][n] * z[n];
			xr[k * MP3C_LINES + l] = s;
		}
		memcpy(e->sb[k], e->sb[k] + MP3C_LINES, MP3C_LINES * sizeof(double));
	}

	if (p->freeze) return;

	if (p->bypass) {
		for (k = 0; k < MP3C_BANDS; k++)
			for (l = 0; l < MP3C_LINES; l++) e->out[k][l] = xr[k * MP3C_LINES + l];
		e->stats.bits_used = 0;
		e->stats.over = 0;
		return;
	}

	/* passe-bas */
	lp = p->lowpass == 0.0 ? mp3c_auto_lowpass(p->bitrate, e->sr)
	   : (p->lowpass < 0.0 ? 0.5 * e->sr : p->lowpass);
	nl = (int)ceil(lp / (0.5 * e->sr) * MP3C_GRANULE);
	if (nl < 0) nl = 0;
	if (nl > MP3C_GRANULE) nl = MP3C_GRANULE;
	for (i = nl; i < MP3C_GRANULE; i++) xr[i] = 0.0;

	/* modèle psychoacoustique simplifié */
	for (b = 0; b < NSFB; b++) {
		double s = 0.0;
		for (i = g_sfb[b]; i < g_sfb[b + 1]; i++) s += xr[i] * xr[i];
		eb[b] = s;
	}
	for (b = 0; b < NSFB; b++) {
		double s = 0.0, athmin = 1e300;
		int j;
		for (j = 0; j < NSFB; j++) {
			int d = b - j;   /* d > 0 : masqueur plus grave (étalement vers l'aigu) */
			double att = d >= 0 ? 1.2 * d : -2.5 * d;   /* en "dB/10" : 12 et 25 dB par bande */
			s += eb[j] * pow(10.0, -att);
		}
		thr[b] = s * pow(10.0, -(15.0 + p->mask) / 10.0);
		for (i = g_sfb[b]; i < g_sfb[b + 1]; i++) {
			double f = (i + 0.5) * e->sr / (2.0 * MP3C_GRANULE);
			double a = 288.0 * pow(10.0, (ath_db(f) - 96.0 + p->ath) / 10.0);
			if (a < athmin) athmin = a;
		}
		if (thr[b] < athmin) thr[b] = athmin;
	}

	/* budget de bits */
	budget = p->bitrate * 1000.0 * MP3C_GRANULE / e->sr - SIDE_BITS;
	if (budget < 0.0) budget = 0.0;
	if (!p->reservoir) e->reservoir = 0.0;
	avail = budget + 0.5 * e->reservoir;

	for (i = 0; i < nl; i++) xr34[i] = pow(fabs(xr[i]), 0.75);
	for (b = 0; b < NSFB; b++) sf[b] = 0;
	sfmult = p->sfscale >= 0.75 ? 1.0 : 0.5;

	for (outer = 0; outer < 32; outer++) {
		double bits, dist = 0.0, sfbits = p->psy ? 3.0 * NSFB : 0.0;
		int lo = GG_MIN, hi = GG_MAX, over = 0, nz = 0, maxed = 0;

		/* boucle interne : plus petit gain global qui tient dans le budget */
		if (quantize(xr34, nl, hi, sf, sfmult, ix) + sfbits > avail) {
			lo = hi;
		} else {
			while (hi - lo > 1) {
				int mid = (lo + hi) / 2;
				if (quantize(xr34, nl, mid, sf, sfmult, ix) + sfbits <= avail) hi = mid;
				else lo = mid;
			}
			lo = hi;
		}
		bits = quantize(xr34, nl, lo, sf, sfmult, ix) + sfbits;

		/* bruit par bande */
		for (b = 0; b < NSFB; b++) {
			double step = pow(2.0, lo / 4.0 - sfmult * sf[b]), noise = 0.0;
			int i1 = g_sfb[b + 1] < nl ? g_sfb[b + 1] : nl;
			for (i = g_sfb[b]; i < i1; i++) {
				double d = fabs(xr[i]) - g_pow43[ix[i]] * step;
				noise += d * d;
				if (ix[i]) nz++;
			}
			for (; i < g_sfb[b + 1]; i++) noise += 0.0;
			if (g_sfb[b] < nl && noise > thr[b]) {
				over++;
				dist += 10.0 * log10(noise / thr[b]);
			}
		}

		if (over < bestover || (over == bestover && dist < bestdist)) {
			bestover = over;
			bestdist = dist;
			bestbits = bits;
			bestgg = lo;
			bestnz = nz;
			for (b = 0; b < NSFB; b++) {
				double step = pow(2.0, lo / 4.0 - sfmult * sf[b]);
				for (i = g_sfb[b]; i < g_sfb[b + 1]; i++)
					best[i] = i < nl ? (xr[i] < 0 ? -1.0 : 1.0) * g_pow43[ix[i]] * step : 0.0;
			}
		}

		if (!p->psy || over == 0) break;

		/* boucle externe : amplifier les bandes trop bruitées */
		for (b = 0; b < NSFB; b++) {
			int i1 = g_sfb[b + 1] < nl ? g_sfb[b + 1] : nl;
			double step = pow(2.0, lo / 4.0 - sfmult * sf[b]), noise = 0.0;
			if (g_sfb[b] >= nl) continue;
			for (i = g_sfb[b]; i < i1; i++) {
				double d = fabs(xr[i]) - g_pow43[ix[i]] * step;
				noise += d * d;
			}
			if (noise > thr[b]) {
				if (sf[b] < 15) sf[b]++;
				else maxed = 1;
			}
		}
		if (maxed) break;
	}

	for (k = 0; k < MP3C_BANDS; k++)
		for (l = 0; l < MP3C_LINES; l++) e->out[k][l] = best[k * MP3C_LINES + l];

	if (p->reservoir) {
		e->reservoir += budget - bestbits;
		if (e->reservoir < 0.0) e->reservoir = 0.0;
		if (e->reservoir > RES_MAX) e->reservoir = RES_MAX;
	}
	e->stats.bits_used = bestbits;
	e->stats.bits_avail = avail;
	e->stats.reservoir = e->reservoir;
	e->stats.global_gain = bestgg;
	e->stats.lowpass_hz = nl * e->sr / (2.0 * MP3C_GRANULE);
	e->stats.nonzero = bestnz;
	e->stats.over = bestover;
}

void mp3c_enc_process(mp3c_enc *e, const mp3c_params *p, const double *in,
                      double **outs, int nouts, long n)
{
	long i;
	int k;
	if (nouts > MP3C_BANDS) nouts = MP3C_BANDS;
	for (i = 0; i < n; i++) {
		long pos = e->count % MP3C_GRANULE;
		int j = (int)(pos / MP3C_HOLD);
		int ph = (int)(pos % MP3C_HOLD);
		double x = in ? in[i] : 0.0;

		if (x != x || x > 1e6 || x < -1e6) x = 0.0;   /* NaN / valeurs folles */

		for (k = 0; k < nouts; k++)
			if (outs[k]) outs[k][i] = e->out[k][j] * MP3C_OUT_SCALE;

		/* historique (le plus récent en tête) */
		e->hpos = (e->hpos + MP3C_TAPS - 1) % MP3C_TAPS;
		e->hist[e->hpos] = e->hist[e->hpos + MP3C_TAPS] = x;

		if (ph == MP3C_HOLD - 1) {
			const double *hx = e->hist + e->hpos;
			for (k = 0; k < MP3C_BANDS; k++) {
				const double *f = g_ana[k];
				double s = 0.0;
				int t;
				for (t = 0; t < MP3C_TAPS; t++) s += f[t] * hx[t];
				/* inversion spectrale des bandes impaires : raies dans l'ordre */
				if ((k & 1) && (j & 1)) s = -s;
				e->sb[k][MP3C_LINES + j] = s;
			}
			if (j == MP3C_LINES - 1) encode_granule(e, p);
		}
		e->count++;
	}
}

/* -------------------------------------------------------------- décodeur */

void mp3c_dec_init(mp3c_dec *d, double sr)
{
	mp3c_init_tables();
	d->sr = sr > 0 ? sr : 44100.0;
	d->offset = 0;
	mp3c_dec_reset(d);
}

void mp3c_dec_reset(mp3c_dec *d)
{
	double sr = d->sr;
	long off = d->offset;
	memset(d, 0, sizeof(*d));
	d->sr = sr;
	d->offset = off;
}

static void decode_granule(mp3c_dec *d)
{
	int k, l, n;
	for (k = 0; k < MP3C_BANDS; k++) {
		double y[2 * MP3C_LINES];
		for (n = 0; n < 2 * MP3C_LINES; n++) {
			double s = 0.0;
			for (l = 0; l < MP3C_LINES; l++) s += g_mdct[l][n] * d->coef[k][l];
			y[n] = s;
		}
		for (n = 0; n < MP3C_LINES; n++) {
			double v = y[n] + d->overlap[k][n];
			if ((k & 1) && (n & 1)) v = -v;
			if (v != v) v = 0.0;
			d->sbq[k][n] = v;
			d->overlap[k][n] = y[n + MP3C_LINES];
		}
	}
}

static void synthesize(mp3c_dec *d, int j)
{
	int k, t;
	for (k = 0; k < MP3C_BANDS; k++) {
		double v = d->sbq[k][j];
		const double *f = g_syn[k];
		int a = d->apos;
		if (v == 0.0) continue;
		for (t = 0; t < MP3C_TAPS; t++) {
			d->acc[a] += v * f[t];
			if (++a == MP3C_TAPS) a = 0;
		}
	}
	for (t = 0; t < MP3C_HOLD; t++) {
		d->pcm[t] = d->acc[d->apos];
		d->acc[d->apos] = 0.0;
		if (++d->apos == MP3C_TAPS) d->apos = 0;
	}
}

void mp3c_dec_process(mp3c_dec *d, double **ins, int nins, double *out, long n)
{
	long i;
	int k;
	if (nins > MP3C_BANDS) nins = MP3C_BANDS;
	for (i = 0; i < n; i++) {
		long c = d->count + d->offset;
		long pos = ((c % MP3C_GRANULE) + MP3C_GRANULE) % MP3C_GRANULE;
		int j = (int)(pos / MP3C_HOLD);
		int ph = (int)(pos % MP3C_HOLD);

		if (ph == 0) synthesize(d, j);
		out[i] = d->pcm[ph];

		/* lecture au milieu du palier : tolère un décalage de +-15 échantillons */
		if (ph == MP3C_HOLD / 2) {
			for (k = 0; k < MP3C_BANDS; k++) {
				double v = (k < nins && ins[k]) ? ins[k][i] / MP3C_OUT_SCALE : 0.0;
				d->coef[k][j] = v;
			}
			if (j == MP3C_LINES - 1) decode_granule(d);
		}
		d->count++;
	}
}
