/*
 * mp3decode~ : décodeur du domaine compressé produit par [mp3encode~].
 *
 *   [mp3decode~ 32]  32 entrées signal (raies MDCT de chaque sous-bande),
 *   1 sortie signal (audio). Tout ce qui est fait entre les deux objets
 *   (permuter les bandes, les multiplier, les retarder par multiples de 576,
 *   les geler...) est entendu comme une manipulation du flux MP3.
 *
 * Attribut : offset (échantillons) pour recaler le découpage en granules si
 * l'encodeur et le décodeur ne démarrent pas ensemble (poly~, autre patch...).
 * Message : reset.
 */
#include "ext.h"
#include "ext_obex.h"
#include "z_dsp.h"

#include "mp3c.h"

typedef struct _mp3decode {
	t_pxobject  ob;
	mp3c_dec   *dec;
	long        nins;
	t_atom_long offset;
} t_mp3decode;

static t_class *s_mp3decode_class = NULL;

static void *mp3decode_new(t_symbol *s, long argc, t_atom *argv);
static void  mp3decode_free(t_mp3decode *x);
static void  mp3decode_assist(t_mp3decode *x, void *b, long m, long a, char *s);
static void  mp3decode_dsp64(t_mp3decode *x, t_object *dsp64, short *count, double samplerate,
                             long maxvectorsize, long flags);
static void  mp3decode_perform64(t_mp3decode *x, t_object *dsp64, double **ins, long numins,
                                 double **outs, long numouts, long sampleframes, long flags,
                                 void *userparam);
static void  mp3decode_reset(t_mp3decode *x);
static void  mp3decode_latency(t_mp3decode *x);

void ext_main(void *r)
{
	t_class *c = class_new("mp3decode~", (method)mp3decode_new, (method)mp3decode_free,
	                       (long)sizeof(t_mp3decode), 0L, A_GIMME, 0);

	class_addmethod(c, (method)mp3decode_dsp64, "dsp64", A_CANT, 0);
	class_addmethod(c, (method)mp3decode_assist, "assist", A_CANT, 0);
	class_addmethod(c, (method)mp3decode_reset, "reset", 0);
	class_addmethod(c, (method)mp3decode_latency, "latency", 0);

	CLASS_ATTR_LONG(c, "offset", 0, t_mp3decode, offset);
	CLASS_ATTR_FILTER_CLIP(c, "offset", 0, MP3C_GRANULE - 1);
	CLASS_ATTR_LABEL(c, "offset", 0, "Granule alignment offset (samples)");
	CLASS_ATTR_SAVE(c, "offset", 0);

	class_dspinit(c);
	class_register(CLASS_BOX, c);
	s_mp3decode_class = c;
	mp3c_init_tables();
}

static void *mp3decode_new(t_symbol *s, long argc, t_atom *argv)
{
	t_mp3decode *x = (t_mp3decode *)object_alloc(s_mp3decode_class);
	long nins = MP3C_BANDS;

	if (!x) return NULL;

	if (argc && (atom_gettype(argv) == A_LONG || atom_gettype(argv) == A_FLOAT)) {
		nins = (long)atom_getlong(argv);
		if (nins < 1) nins = 1;
		if (nins > MP3C_BANDS) nins = MP3C_BANDS;
		argc--; argv++;
	}
	x->nins = nins;
	x->offset = 0;

	x->dec = (mp3c_dec *)sysmem_newptrclear(sizeof(mp3c_dec));
	if (!x->dec) { object_error((t_object *)x, "mémoire insuffisante"); return NULL; }
	mp3c_dec_init(x->dec, sys_getsr());

	dsp_setup((t_pxobject *)x, nins);
	outlet_new((t_object *)x, "signal");
	x->ob.z_misc |= Z_NO_INPLACE;

	attr_args_process(x, (short)argc, argv);
	return x;
}

static void mp3decode_free(t_mp3decode *x)
{
	dsp_free((t_pxobject *)x);
	if (x->dec) sysmem_freeptr(x->dec);
}

static void mp3decode_assist(t_mp3decode *x, void *b, long m, long a, char *s)
{
	if (m == ASSIST_INLET)
		sprintf(s, "(signal) Bande %ld depuis mp3encode~ (%ld-%ld Hz)", a + 1,
		        (long)(a * sys_getsr() / 64.0), (long)((a + 1) * sys_getsr() / 64.0));
	else
		sprintf(s, "(signal) Audio décodé (latence totale %ld échantillons)", mp3c_latency());
}

static void mp3decode_reset(t_mp3decode *x)
{
	mp3c_dec_reset(x->dec);
}

static void mp3decode_latency(t_mp3decode *x)
{
	object_post((t_object *)x, "latence encodeur + décodeur : %ld échantillons (%.1f ms)",
	            mp3c_latency(), 1000.0 * mp3c_latency() / x->dec->sr);
}

static void mp3decode_dsp64(t_mp3decode *x, t_object *dsp64, short *count, double samplerate,
                            long maxvectorsize, long flags)
{
	x->dec->sr = samplerate;
	mp3c_dec_reset(x->dec);
	object_method(dsp64, gensym("dsp_add64"), x, mp3decode_perform64, 0, NULL);
}

static void mp3decode_perform64(t_mp3decode *x, t_object *dsp64, double **ins, long numins,
                                double **outs, long numouts, long sampleframes, long flags,
                                void *userparam)
{
	x->dec->offset = (long)x->offset;
	mp3c_dec_process(x->dec, ins, (int)numins, outs[0], sampleframes);
}
