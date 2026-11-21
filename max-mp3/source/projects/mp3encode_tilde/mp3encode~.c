/*
 * mp3encode~ : encodeur « type MP3 » temps réel, sortie dans le domaine compressé.
 *
 *   [mp3encode~ 32]  1 entrée signal (mono), 32 sorties signal :
 *   la sortie k porte les 18 raies MDCT quantifiées de la sous-bande k
 *   (chacune tenue 32 échantillons). À relier à [mp3decode~].
 *
 * Attributs (messages « bitrate 64 », « lowpass 8000 », etc.) :
 *   bitrate  kbit/s 8..320          lowpass  Hz (0 = auto, -1 = aucun)
 *   mask     dB de bruit en plus     ath      dB du seuil d'audition
 *   sfscale  0.5 ou 1               psy      boucle psychoacoustique on/off
 *   reservoir on/off                bypass   on/off           freeze on/off
 * Messages : reset, info (statistiques dans la console).
 */
#include "ext.h"
#include "ext_obex.h"
#include "z_dsp.h"

#include <stdlib.h>
#include "mp3c.h"

typedef struct _mp3encode {
	t_pxobject  ob;
	mp3c_enc   *enc;
	long        nouts;
	double      bitrate, lowpass, mask, ath, sfscale;
	t_atom_long psy, reservoir, bypass, freeze;
} t_mp3encode;

static t_class *s_mp3encode_class = NULL;

static void *mp3encode_new(t_symbol *s, long argc, t_atom *argv);
static void  mp3encode_free(t_mp3encode *x);
static void  mp3encode_assist(t_mp3encode *x, void *b, long m, long a, char *s);
static void  mp3encode_dsp64(t_mp3encode *x, t_object *dsp64, short *count, double samplerate,
                             long maxvectorsize, long flags);
static void  mp3encode_perform64(t_mp3encode *x, t_object *dsp64, double **ins, long numins,
                                 double **outs, long numouts, long sampleframes, long flags,
                                 void *userparam);
static void  mp3encode_reset(t_mp3encode *x);
static void  mp3encode_info(t_mp3encode *x);

void ext_main(void *r)
{
	t_class *c = class_new("mp3encode~", (method)mp3encode_new, (method)mp3encode_free,
	                       (long)sizeof(t_mp3encode), 0L, A_GIMME, 0);

	class_addmethod(c, (method)mp3encode_dsp64, "dsp64", A_CANT, 0);
	class_addmethod(c, (method)mp3encode_assist, "assist", A_CANT, 0);
	class_addmethod(c, (method)mp3encode_reset, "reset", 0);
	class_addmethod(c, (method)mp3encode_info, "info", 0);

	CLASS_ATTR_DOUBLE(c, "bitrate", 0, t_mp3encode, bitrate);
	CLASS_ATTR_FILTER_CLIP(c, "bitrate", 8, 320);
	CLASS_ATTR_LABEL(c, "bitrate", 0, "Bitrate (kbps)");
	CLASS_ATTR_SAVE(c, "bitrate", 0);

	CLASS_ATTR_DOUBLE(c, "lowpass", 0, t_mp3encode, lowpass);
	CLASS_ATTR_FILTER_MIN(c, "lowpass", -1);
	CLASS_ATTR_LABEL(c, "lowpass", 0, "Lowpass Hz (0 = auto, -1 = off)");
	CLASS_ATTR_SAVE(c, "lowpass", 0);

	CLASS_ATTR_DOUBLE(c, "mask", 0, t_mp3encode, mask);
	CLASS_ATTR_FILTER_CLIP(c, "mask", -40, 60);
	CLASS_ATTR_LABEL(c, "mask", 0, "Masking offset (dB)");
	CLASS_ATTR_SAVE(c, "mask", 0);

	CLASS_ATTR_DOUBLE(c, "ath", 0, t_mp3encode, ath);
	CLASS_ATTR_FILTER_CLIP(c, "ath", -40, 100);
	CLASS_ATTR_LABEL(c, "ath", 0, "Absolute threshold offset (dB)");
	CLASS_ATTR_SAVE(c, "ath", 0);

	CLASS_ATTR_DOUBLE(c, "sfscale", 0, t_mp3encode, sfscale);
	CLASS_ATTR_ENUM(c, "sfscale", 0, "0.5 1");
	CLASS_ATTR_LABEL(c, "sfscale", 0, "Scalefactor step");
	CLASS_ATTR_SAVE(c, "sfscale", 0);

	CLASS_ATTR_LONG(c, "psy", 0, t_mp3encode, psy);
	CLASS_ATTR_STYLE_LABEL(c, "psy", 0, "onoff", "Psychoacoustic loop");
	CLASS_ATTR_SAVE(c, "psy", 0);

	CLASS_ATTR_LONG(c, "reservoir", 0, t_mp3encode, reservoir);
	CLASS_ATTR_STYLE_LABEL(c, "reservoir", 0, "onoff", "Bit reservoir");
	CLASS_ATTR_SAVE(c, "reservoir", 0);

	CLASS_ATTR_LONG(c, "bypass", 0, t_mp3encode, bypass);
	CLASS_ATTR_STYLE_LABEL(c, "bypass", 0, "onoff", "Bypass quantization");

	CLASS_ATTR_LONG(c, "freeze", 0, t_mp3encode, freeze);
	CLASS_ATTR_STYLE_LABEL(c, "freeze", 0, "onoff", "Freeze granule");

	class_dspinit(c);
	class_register(CLASS_BOX, c);
	s_mp3encode_class = c;
	mp3c_init_tables();
}

static void *mp3encode_new(t_symbol *s, long argc, t_atom *argv)
{
	t_mp3encode *x = (t_mp3encode *)object_alloc(s_mp3encode_class);
	long i, nouts = MP3C_BANDS;
	mp3c_params p;

	if (!x) return NULL;

	/* premier argument numérique : nombre de sorties (1..32) */
	if (argc && (atom_gettype(argv) == A_LONG || atom_gettype(argv) == A_FLOAT)) {
		nouts = (long)atom_getlong(argv);
		if (nouts != MP3C_BANDS)
			object_warn((t_object *)x, "%ld sorties : les bandes au-delà sont ignorées (MP3 = 32 bandes)", nouts);
		if (nouts < 1) nouts = 1;
		if (nouts > MP3C_BANDS) nouts = MP3C_BANDS;
		argc--; argv++;
	}
	x->nouts = nouts;

	x->enc = (mp3c_enc *)sysmem_newptrclear(sizeof(mp3c_enc));
	if (!x->enc) { object_error((t_object *)x, "mémoire insuffisante"); return NULL; }
	mp3c_enc_init(x->enc, sys_getsr());

	mp3c_params_default(&p);
	x->bitrate = p.bitrate; x->lowpass = p.lowpass; x->mask = p.mask; x->ath = p.ath;
	x->sfscale = p.sfscale; x->psy = p.psy; x->reservoir = p.reservoir;
	x->bypass = p.bypass; x->freeze = p.freeze;

	dsp_setup((t_pxobject *)x, 1);
	for (i = 0; i < nouts; i++) outlet_new((t_object *)x, "signal");
	x->ob.z_misc |= Z_NO_INPLACE;

	attr_args_process(x, (short)argc, argv);
	return x;
}

static void mp3encode_free(t_mp3encode *x)
{
	dsp_free((t_pxobject *)x);
	if (x->enc) sysmem_freeptr(x->enc);
}

static void mp3encode_assist(t_mp3encode *x, void *b, long m, long a, char *s)
{
	if (m == ASSIST_INLET)
		sprintf(s, "(signal) Audio mono à encoder ; attributs bitrate, lowpass, mask...");
	else
		sprintf(s, "(signal) Bande %ld : 18 raies MDCT quantifiées (%ld-%ld Hz)", a + 1,
		        (long)(a * sys_getsr() / 64.0), (long)((a + 1) * sys_getsr() / 64.0));
}

static void mp3encode_reset(t_mp3encode *x)
{
	mp3c_enc_reset(x->enc);
}

static void mp3encode_info(t_mp3encode *x)
{
	const mp3c_stats *st = &x->enc->stats;
	object_post((t_object *)x, "bits %.0f / %.0f, réservoir %.0f, gain global %.0f, passe-bas %.0f Hz, "
	            "%d raies non nulles, %d bandes trop bruitées",
	            st->bits_used, st->bits_avail, st->reservoir, st->global_gain, st->lowpass_hz,
	            st->nonzero, st->over);
}

static void mp3encode_dsp64(t_mp3encode *x, t_object *dsp64, short *count, double samplerate,
                            long maxvectorsize, long flags)
{
	/* compteur remis à zéro : reste aligné avec [mp3decode~] (même chaîne DSP) */
	x->enc->sr = samplerate;
	mp3c_enc_reset(x->enc);
	object_method(dsp64, gensym("dsp_add64"), x, mp3encode_perform64, 0, NULL);
}

static void mp3encode_perform64(t_mp3encode *x, t_object *dsp64, double **ins, long numins,
                                double **outs, long numouts, long sampleframes, long flags,
                                void *userparam)
{
	mp3c_params p;
	p.bitrate = x->bitrate;
	p.lowpass = x->lowpass;
	p.mask = x->mask;
	p.ath = x->ath;
	p.sfscale = x->sfscale;
	p.psy = (int)x->psy;
	p.reservoir = (int)x->reservoir;
	p.bypass = (int)x->bypass;
	p.freeze = (int)x->freeze;
	mp3c_enc_process(x->enc, &p, ins[0], outs, (int)numouts, sampleframes);
}
