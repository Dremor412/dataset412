/*
 * Tests du cœur mp3c (sans Max) :
 *   cc -O2 -std=c99 -I../source/core test_mp3c.c ../source/core/mp3c.c -lm -o test_mp3c
 *   ./test_mp3c [dossier_wav]
 *
 * 1. bypass : reconstruction quasi parfaite (PQMF + MDCT), latence annoncée exacte
 * 2. le débit est respecté (bits/granule <= budget + réservoir)
 * 3. la qualité croît avec le débit
 * 4. décalage de +-15 échantillons entre encodeur et décodeur toléré
 * 5. coût CPU (secondes de calcul par seconde de son)
 */
#include "mp3c.h"

#include <math.h>
#include <stdio.h>
#include <stdlib.h>
#include <string.h>
#include <time.h>

#define SR 44100.0
#define VS 64
#define PI 3.14159265358979323846

static int g_fail = 0;
#define CHECK(cond, ...) do { if (cond) { printf("  ok   "); } else { printf("  ECHEC "); g_fail++; } \
	printf(__VA_ARGS__); printf("\n"); } while (0)

static unsigned g_seed = 1234567u;
static double frand(void) { g_seed = g_seed * 1664525u + 1013904223u; return (g_seed >> 8) / 8388608.0 - 1.0; }

/* musique synthétique : accord + bruit filtré + percussions */
static void make_signal(double *x, long n)
{
	long i;
	double lp = 0.0;
	for (i = 0; i < n; i++) {
		double t = i / SR, env = exp(-8.0 * fmod(t, 0.5));
		lp += 0.2 * (frand() - lp);
		x[i] = 0.2 * sin(2 * PI * 220 * t) + 0.15 * sin(2 * PI * 277.2 * t) + 0.12 * sin(2 * PI * 329.6 * t)
		     + 0.08 * sin(2 * PI * 3520 * t) + 0.3 * env * frand() + 0.1 * lp;
	}
}

/* encode puis décode n échantillons par vecteurs de VS ; offset = retard ajouté entre les deux */
static void run(const mp3c_params *p, const double *x, double *y, long n, int delay, double *cpu,
                double *avgbits, double *maxover)
{
	static mp3c_enc enc;
	static mp3c_dec dec;
	double bufs[MP3C_BANDS][VS], *outs[MP3C_BANDS];
	static double line[MP3C_BANDS][1 << 16];
	long i, ng = 0;
	int k;
	clock_t c0;
	double bits = 0.0, over = 0.0;
	mp3c_enc_init(&enc, SR);
	mp3c_dec_init(&dec, SR);
	for (k = 0; k < MP3C_BANDS; k++) outs[k] = bufs[k];
	memset(line, 0, sizeof(line));
	c0 = clock();
	for (i = 0; i + VS <= n; i += VS) {
		long gbefore = enc.count / MP3C_GRANULE;
		mp3c_enc_process(&enc, p, x + i, outs, MP3C_BANDS, VS);
		if (enc.count / MP3C_GRANULE != gbefore) {
			ng++;
			bits += enc.stats.bits_used;
			if (enc.stats.bits_used > enc.stats.bits_avail + 1e-9) over += 1;
		}
		if (delay) {
			/* retarde chaque signal de « delay » échantillons (ligne circulaire) */
			long j;
			for (k = 0; k < MP3C_BANDS; k++)
				for (j = 0; j < VS; j++) {
					long w = (i + j) & 0xffff;
					line[k][w] = bufs[k][j];
					bufs[k][j] = line[k][(w - delay) & 0xffff];
				}
		}
		mp3c_dec_process(&dec, outs, MP3C_BANDS, y + i, VS);
	}
	if (cpu) *cpu = (double)(clock() - c0) / CLOCKS_PER_SEC / (n / SR);
	if (avgbits) *avgbits = ng ? bits / ng : 0;
	if (maxover) *maxover = over;
}

static double snr_db(const double *x, const double *y, long n, long lat, long skip)
{
	double s = 0, e = 0;
	long i;
	for (i = skip; i + lat < n; i++) {
		double d = y[i + lat] - x[i];
		s += x[i] * x[i];
		e += d * d;
	}
	return 10 * log10(s / (e + 1e-300));
}

static void write_wav(const char *path, const double *y, long n)
{
	FILE *f = fopen(path, "wb");
	long i;
	unsigned v32;
	unsigned short v16;
	if (!f) return;
	fwrite("RIFF", 1, 4, f); v32 = 36 + n * 2; fwrite(&v32, 4, 1, f);
	fwrite("WAVEfmt ", 1, 8, f); v32 = 16; fwrite(&v32, 4, 1, f);
	v16 = 1; fwrite(&v16, 2, 1, f); fwrite(&v16, 2, 1, f);
	v32 = (unsigned)SR; fwrite(&v32, 4, 1, f); v32 = (unsigned)SR * 2; fwrite(&v32, 4, 1, f);
	v16 = 2; fwrite(&v16, 2, 1, f); v16 = 16; fwrite(&v16, 2, 1, f);
	fwrite("data", 1, 4, f); v32 = n * 2; fwrite(&v32, 4, 1, f);
	for (i = 0; i < n; i++) {
		double s = y[i] > 1 ? 1 : (y[i] < -1 ? -1 : y[i]);
		short q = (short)lrint(s * 32767);
		fwrite(&q, 2, 1, f);
	}
	fclose(f);
}

int main(int argc, char **argv)
{
	const long n = (long)(4 * SR) / VS * VS;
	double *x = calloc(n, sizeof(double)), *y = calloc(n, sizeof(double));
	const long lat = mp3c_latency();
	mp3c_params p;
	double cpu, bits, over, snr;
	long i, peak = 0;
	static const double rates[] = {16, 32, 64, 128, 256};
	double prev = -1e9;
	int r;

	printf("mp3c : latence annoncée %ld échantillons (%.1f ms)\n", lat, 1000.0 * lat / SR);

	/* 1. impulsion en bypass */
	mp3c_params_default(&p);
	p.bypass = 1;
	memset(x, 0, n * sizeof(double));
	x[1000] = 1.0;
	run(&p, x, y, n, 0, NULL, NULL, NULL);
	for (i = 0; i < n; i++) if (fabs(y[i]) > fabs(y[peak])) peak = i;
	CHECK(peak - 1000 == lat, "impulsion : retard mesuré %ld = latence %ld (crête %.4f)", peak - 1000, lat, y[peak]);

	make_signal(x, n);
	run(&p, x, y, n, 0, &cpu, NULL, NULL);
	snr = snr_db(x, y, n, lat, 4096);
	CHECK(snr > 60, "bypass : reconstruction %.1f dB (> 60)", snr);
	printf("       coût CPU encodeur+décodeur : %.2f %% d'un cœur\n", 100 * cpu);
	if (argc > 1) { char path[1024]; snprintf(path, sizeof path, "%s/bypass.wav", argv[1]); write_wav(path, y, n); }

	/* 2-3. débits */
	mp3c_params_default(&p);
	for (r = 0; r < (int)(sizeof(rates) / sizeof(rates[0])); r++) {
		double budget = rates[r] * 1000 * MP3C_GRANULE / SR;
		p.bitrate = rates[r];
		run(&p, x, y, n, 0, &cpu, &bits, &over);
		snr = snr_db(x, y, n, lat, 4096);
		CHECK(over == 0 && bits <= budget * 1.02, "%3.0f kbit/s : %6.1f bits/granule (budget %6.1f), SNR %5.1f dB, CPU %.1f %%",
		      rates[r], bits, budget, snr, 100 * cpu);
		CHECK(snr > prev - 0.5, "  la qualité ne baisse pas quand le débit monte");
		prev = snr;
		if (argc > 1) {
			char path[1024];
			snprintf(path, sizeof path, "%s/mp3c_%03.0fk.wav", argv[1], rates[r]);
			write_wav(path, y, n);
		}
	}
	if (argc > 1) { char path[1024]; snprintf(path, sizeof path, "%s/source.wav", argv[1]); write_wav(path, x, n); }

	/* sons tonals : un codec perceptif doit être presque transparent */
	for (i = 0; i < n; i++) y[i] = 0.5 * sin(2 * PI * 1000 * i / SR) + 0.25 * sin(2 * PI * 440 * i / SR);
	memcpy(x, y, n * sizeof(double));
	p.bitrate = 128;
	run(&p, x, y, n, 0, NULL, NULL, NULL);
	snr = snr_db(x, y, n, lat, 4096);
	CHECK(snr > 35, "128 kbit/s, deux sinus : SNR %.1f dB (> 35)", snr);
	make_signal(x, n);

	/* 4. tolérance d'alignement */
	p.bitrate = 128;
	run(&p, x, y, n, 0, NULL, NULL, NULL);
	prev = snr_db(x, y, n, lat, 4096);
	run(&p, x, y, n, 15, NULL, NULL, NULL);
	snr = snr_db(x, y, n, lat + 0, 4096);
	CHECK(fabs(snr - prev) < 0.01, "retard de 15 éch. entre encodeur et décodeur : %.1f dB (identique)", snr);

	/* 5. réglages extrêmes : pas de NaN */
	p.bitrate = 8; p.mask = 40; p.lowpass = -1; p.sfscale = 1; p.reservoir = 0;
	run(&p, x, y, n, 0, NULL, NULL, NULL);
	for (i = 0; i < n && y[i] == y[i]; i++) ;
	CHECK(i == n, "8 kbit/s, masque +40 dB, sans passe-bas : sortie finie");
	p.freeze = 1;
	run(&p, x, y, n, 0, NULL, NULL, NULL);
	for (i = 0; i < n && y[i] == y[i]; i++) ;
	CHECK(i == n, "freeze : sortie finie");

	printf(g_fail ? "%d échec(s)\n" : "tout est bon\n", g_fail);
	free(x); free(y);
	return g_fail ? 1 : 0;
}
