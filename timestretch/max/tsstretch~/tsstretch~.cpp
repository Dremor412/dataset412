// tsstretch~ — external Max/MSP : pitch-shift TEMPS RÉEL transparent.
//
// Utilise RubberBand::RubberBandLiveShifter (API v4.0 conçue pour le temps réel,
// faible latence). N canaux (argument, défaut 2), traités de façon cohérente.
//
// POURQUOI pitch-shift en temps réel et pas time-stretch ?
//   Étirer la DURÉE d'un flux live n'a pas de sens physique (on ne peut pas
//   « créer du temps » sans buffer infini). Le temps réel utile, c'est le
//   pitch-shift (durée inchangée). Pour le TIME-STRETCH / slow-mo (fichiers,
//   ratios extrêmes, moteurs pv/sms « textures »), utiliser l'outil `tsstretch`
//   en ligne de commande, qui partage exactement le même cœur DSP et rend hors
//   temps réel la meilleure qualité. Voir BUILD-MAX.md.
//
// Entrées  : N signaux (audio) ; messages/attributs pitch, formant.
// Sorties  : N signaux (audio décalé en hauteur).
//
// SPDX-License-Identifier: GPL-3.0-or-later
#include "ext.h"
#include "ext_obex.h"
#include "z_dsp.h"

#include "rubberband/RubberBandLiveShifter.h"
#include <vector>
#include <cmath>

using RubberBand::RubberBandLiveShifter;

static t_class* s_class = nullptr;

struct t_tsstretch {
    t_pxobject x_obj;
    long   channels;
    double semitones;      // attribut : transposition en demi-tons
    long   formant;        // attribut : 0/1 préservation des formants
    double sr;

    RubberBandLiveShifter* shifter;
    long   blockSize;

    // accumulation d'entrée (une trame de blockSize avant shift())
    std::vector<std::vector<float>>* inBlock;   // [ch][blockSize]
    long   inCount;
    // FIFO de sortie (ring) par canal
    std::vector<std::vector<float>>* outFifo;   // [ch][ringLen]
    long   ringLen, rdPos, wrPos, outAvail;
    // tampons de pointeurs pour shift()
    std::vector<float*>* inPtr;
    std::vector<float*>* outPtr;
    std::vector<std::vector<float>>* shiftOut;  // [ch][blockSize]
};

static void build_shifter(t_tsstretch* x) {
    if (x->shifter) { delete x->shifter; x->shifter = nullptr; }
    int opts = RubberBandLiveShifter::OptionWindowMedium;
    opts |= x->formant ? RubberBandLiveShifter::OptionFormantPreserved
                       : RubberBandLiveShifter::OptionFormantShifted;
    opts |= RubberBandLiveShifter::OptionChannelsTogether; // image stéréo cohérente
    x->shifter = new RubberBandLiveShifter((size_t)x->sr, (size_t)x->channels,
                                           (RubberBandLiveShifter::Options)opts);
    x->shifter->setPitchScale(std::pow(2.0, x->semitones / 12.0));
    x->blockSize = (long)x->shifter->getBlockSize();

    long bs = x->blockSize;
    x->inBlock->assign(x->channels, std::vector<float>(bs, 0.f));
    x->shiftOut->assign(x->channels, std::vector<float>(bs, 0.f));
    x->ringLen = bs * 4 + 8192;
    x->outFifo->assign(x->channels, std::vector<float>(x->ringLen, 0.f));
    // FIFO vide au départ : la seule latence est le buffering d'une trame
    // (blockSize) plus le retard interne du shifter (getStartDelay), qu'il gère
    // lui-même. La lecture sort du silence tant qu'aucune trame n'est prête.
    x->inCount = 0; x->rdPos = 0; x->wrPos = 0; x->outAvail = 0;

    (*x->inPtr).assign(x->channels, nullptr);
    (*x->outPtr).assign(x->channels, nullptr);
}

static void perform_block(t_tsstretch* x) {
    for (long c = 0; c < x->channels; ++c) {
        (*x->inPtr)[c]  = (*x->inBlock)[c].data();
        (*x->outPtr)[c] = (*x->shiftOut)[c].data();
    }
    x->shifter->shift((const float* const*)x->inPtr->data(), x->outPtr->data());
    // pousse blockSize images dans la FIFO
    for (long i = 0; i < x->blockSize; ++i) {
        long w = x->wrPos;
        for (long c = 0; c < x->channels; ++c)
            (*x->outFifo)[c][w] = (*x->shiftOut)[c][i];
        x->wrPos = (w + 1) % x->ringLen;
    }
    x->outAvail += x->blockSize;
}

static void ts_perform64(t_tsstretch* x, t_object*, double** ins, long numins,
                         double** outs, long numouts, long vec, long, void*) {
    long ch = x->channels;
    for (long i = 0; i < vec; ++i) {
        // accumule l'entrée
        for (long c = 0; c < ch; ++c)
            (*x->inBlock)[c][x->inCount] = (c < numins) ? (float)ins[c][i] : 0.f;
        x->inCount++;
        if (x->inCount >= x->blockSize) { perform_block(x); x->inCount = 0; }
        // sort depuis la FIFO
        if (x->outAvail > 0) {
            long r = x->rdPos;
            for (long c = 0; c < ch; ++c)
                if (c < numouts) outs[c][i] = (double)(*x->outFifo)[c][r];
            x->rdPos = (r + 1) % x->ringLen;
            x->outAvail--;
        } else {
            for (long c = 0; c < numouts; ++c) outs[c][i] = 0.0;
        }
    }
}

static void ts_dsp64(t_tsstretch* x, t_object* dsp64, short*, double sr, long, long) {
    if (x->sr != sr || !x->shifter) { x->sr = sr; build_shifter(x); }
    object_method(dsp64, gensym("dsp_add64"), x, (void*)ts_perform64, 0, nullptr);
}

// --- attributs / messages ---
static t_max_err set_pitch(t_tsstretch* x, void*, long argc, t_atom* argv) {
    if (argc) {
        x->semitones = atom_getfloat(argv);
        if (x->shifter) x->shifter->setPitchScale(std::pow(2.0, x->semitones / 12.0));
    }
    return MAX_ERR_NONE;
}
static t_max_err set_formant(t_tsstretch* x, void*, long argc, t_atom* argv) {
    if (argc) {
        x->formant = atom_getlong(argv) ? 1 : 0;
        if (x->shifter)
            x->shifter->setFormantOption(x->formant
                ? RubberBandLiveShifter::OptionFormantPreserved
                : RubberBandLiveShifter::OptionFormantShifted);
    }
    return MAX_ERR_NONE;
}

static void ts_assist(t_tsstretch*, void*, long io, long idx, char* s) {
    if (io == ASSIST_INLET) snprintf(s, 256, "(signal) entrée canal %ld ; pitch (demi-tons), formant 0/1", idx+1);
    else snprintf(s, 256, "(signal) sortie canal %ld (hauteur décalée)", idx+1);
}

static void* ts_new(t_symbol*, long argc, t_atom* argv) {
    t_tsstretch* x = (t_tsstretch*)object_alloc(s_class);
    if (!x) return nullptr;
    x->channels  = (argc >= 1 && atom_gettype(argv) == A_LONG) ? atom_getlong(argv) : 2;
    if (x->channels < 1) x->channels = 1;
    if (x->channels > 16) x->channels = 16;
    x->semitones = 0.0; x->formant = 0; x->sr = sys_getsr() > 0 ? sys_getsr() : 48000.0;
    x->shifter = nullptr; x->blockSize = 0; x->inCount = 0;

    x->inBlock  = new std::vector<std::vector<float>>();
    x->outFifo  = new std::vector<std::vector<float>>();
    x->inPtr    = new std::vector<float*>();
    x->outPtr   = new std::vector<float*>();
    x->shiftOut = new std::vector<std::vector<float>>();

    dsp_setup((t_pxobject*)x, (short)x->channels); // N entrées signal
    for (long c = 0; c < x->channels; ++c) outlet_new((t_object*)x, "signal");
    x->x_obj.z_misc |= Z_NO_INPLACE;
    build_shifter(x);
    return x;
}

static void ts_free(t_tsstretch* x) {
    dsp_free((t_pxobject*)x);
    if (x->shifter) delete x->shifter;
    delete x->inBlock; delete x->outFifo; delete x->inPtr; delete x->outPtr; delete x->shiftOut;
}

extern "C" void ext_main(void*) {
    t_class* c = class_new("tsstretch~", (method)ts_new, (method)ts_free,
                           (long)sizeof(t_tsstretch), 0L, A_GIMME, 0);
    class_addmethod(c, (method)ts_dsp64,  "dsp64", A_CANT, 0);
    class_addmethod(c, (method)ts_assist, "assist", A_CANT, 0);

    CLASS_ATTR_DOUBLE(c, "pitch", 0, t_tsstretch, semitones);
    CLASS_ATTR_ACCESSORS(c, "pitch", nullptr, set_pitch);
    CLASS_ATTR_LABEL(c, "pitch", 0, "Transposition (demi-tons)");

    CLASS_ATTR_LONG(c, "formant", 0, t_tsstretch, formant);
    CLASS_ATTR_ACCESSORS(c, "formant", nullptr, set_formant);
    CLASS_ATTR_STYLE_LABEL(c, "formant", 0, "onoff", "Préserver les formants");

    // messages directs équivalents aux attributs
    class_addmethod(c, (method)set_pitch,   "pitch",   A_GIMME, 0);
    class_addmethod(c, (method)set_formant, "formant", A_GIMME, 0);

    class_dspinit(c);
    class_register(CLASS_BOX, c);
    s_class = c;
}
