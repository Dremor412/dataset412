/*
 * mp3c : cœur du codec « type MP3 » (MPEG-1 Layer III simplifié) en temps réel.
 *
 * Chaîne de l'encodeur (comme un vrai encodeur MP3) :
 *   PCM -> banc de filtres polyphase 32 bandes (PQMF, 512 coefficients)
 *       -> MDCT 18 raies par bande (granule de 576 échantillons, fenêtre longue)
 *       -> modèle psychoacoustique simplifié (étalement + seuil absolu)
 *       -> quantification non uniforme |x|^0.75 avec gain global (boucle interne,
 *          budget de bits issu du débit) et facteurs d'échelle (boucle externe)
 *       -> réservoir de bits, filtre passe-bas automatique selon le débit.
 *
 * Le « domaine compressé » (raies MDCT quantifiées puis déquantifiées) sort sur
 * 32 signaux : la bande k porte ses 18 raies du granule courant, chacune tenue
 * pendant 32 échantillons (18 x 32 = 576). Le décodeur relit ces 32 signaux,
 * fait l'IMDCT + recouvrement, puis la synthèse polyphase.
 *
 * Aucune dépendance à Max : ce fichier est compilé dans les deux externals et
 * dans les tests (tests/test_mp3c.c).
 */
#ifndef MP3C_H
#define MP3C_H

#ifdef __cplusplus
extern "C" {
#endif

#define MP3C_BANDS    32                         /* sous-bandes polyphase */
#define MP3C_LINES    18                         /* raies MDCT par sous-bande */
#define MP3C_GRANULE  (MP3C_BANDS * MP3C_LINES)  /* 576 échantillons */
#define MP3C_TAPS     512                        /* longueur du prototype */
#define MP3C_HOLD     MP3C_BANDS                 /* chaque raie tenue 32 éch. */

/* Gain appliqué aux raies sur les sorties signal (sinus pleine échelle ~ 1). */
#define MP3C_OUT_SCALE (1.0 / 16.0)

/* Paramètres de compression, modifiables à tout moment (lus à chaque granule). */
typedef struct mp3c_params {
	double bitrate;    /* kbit/s (8..320) */
	double lowpass;    /* Hz, 0 = automatique selon le débit, <0 = aucun */
	double mask;       /* décalage du seuil de masquage en dB (+ = plus de bruit) */
	double ath;        /* décalage du seuil absolu d'audition en dB */
	double sfscale;    /* pas des facteurs d'échelle : 0.5 (fin) ou 1 (grossier) */
	int    psy;        /* 1 = boucle externe psychoacoustique, 0 = gain global seul */
	int    reservoir;  /* 1 = réservoir de bits actif */
	int    bypass;     /* 1 = pas de quantification (transparent) */
	int    freeze;     /* 1 = répète le dernier granule encodé */
} mp3c_params;

void mp3c_params_default(mp3c_params *p);

/* Statistiques du dernier granule (pour affichage). */
typedef struct mp3c_stats {
	double bits_used;    /* bits consommés */
	double bits_avail;   /* bits disponibles (budget + réservoir) */
	double reservoir;    /* contenu du réservoir */
	double global_gain;  /* gain global (pas de quantification = 2^(gg/4)) */
	double lowpass_hz;   /* coupure effective */
	int    nonzero;      /* raies non nulles */
	int    over;         /* bandes de facteurs d'échelle dont le bruit dépasse le seuil */
} mp3c_stats;

typedef struct mp3c_enc {
	double sr;
	long   count;                                  /* compteur d'échantillons */
	double hist[2 * MP3C_TAPS];                    /* historique PCM (double tampon) */
	int    hpos;
	double sb[MP3C_BANDS][2 * MP3C_LINES];         /* sous-bandes : granule préc. | courant */
	double xr[MP3C_GRANULE];                       /* raies MDCT du granule */
	double out[MP3C_BANDS][MP3C_LINES];            /* raies déquantifiées en sortie */
	double reservoir;
	mp3c_stats stats;
} mp3c_enc;

typedef struct mp3c_dec {
	double sr;
	long   count;
	long   offset;                                 /* recalage manuel (échantillons) */
	double coef[MP3C_BANDS][MP3C_LINES];           /* raies reçues */
	double overlap[MP3C_BANDS][MP3C_LINES];        /* moitié IMDCT à recouvrir */
	double sbq[MP3C_BANDS][MP3C_LINES];            /* sous-bandes prêtes à synthétiser */
	double acc[MP3C_TAPS];                         /* accumulateur de synthèse */
	int    apos;
	double pcm[MP3C_HOLD];
} mp3c_dec;

/* Tables partagées (banc de filtres, MDCT). Idempotent, à appeler une fois. */
void mp3c_init_tables(void);

void mp3c_enc_init(mp3c_enc *e, double sr);
void mp3c_enc_reset(mp3c_enc *e);
/* in : n échantillons ; outs : nouts sorties (nouts <= 32, NULL accepté). */
void mp3c_enc_process(mp3c_enc *e, const mp3c_params *p, const double *in,
                      double **outs, int nouts, long n);

void mp3c_dec_init(mp3c_dec *d, double sr);
void mp3c_dec_reset(mp3c_dec *d);
/* ins : nins entrées (NULL = silence) ; out : n échantillons. */
void mp3c_dec_process(mp3c_dec *d, double **ins, int nins, double *out, long n);

/* Coupure automatique (Hz) en fonction du débit, façon LAME (mono). */
double mp3c_auto_lowpass(double kbps, double sr);

/* Latence totale encodeur + décodeur, en échantillons. */
long mp3c_latency(void);

#ifdef __cplusplus
}
#endif

#endif
