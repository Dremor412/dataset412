// ts_engine — interface commune des moteurs de time-stretch / pitch-shift.
// CLI, tests et external Max ne parlent qu'à cette interface : le code DSP est
// donc partagé à l'identique des deux côtés.
//
// Modèle push/pull par blocs (convient à l'offline comme au temps réel) :
//   feed(in, frames, final)  -> pousse de l'entrée
//   available()              -> combien d'images de sortie sont prêtes
//   pull(out, frames)        -> récupère la sortie
//
// SPDX-License-Identifier: GPL-3.0-or-later
#pragma once
#include <memory>
#include <string>
#include "wav.h"

namespace ts {

enum class TransientMode { Smooth, Mixed, Sharp };
enum class StereoMode    { Coherent, Independent };

struct EngineConfig {
    int sampleRate      = 44100;
    int channels        = 1;
    double timeRatio    = 1.0;   // longueur_sortie / longueur_entrée (>1 = plus long/lent)
    double pitchScale   = 1.0;   // multiplicateur de fréquence (2.0 = +1 octave)
    bool formantPreserve = false;
    TransientMode transient = TransientMode::Mixed;
    StereoMode stereo   = StereoMode::Coherent;
    bool highQuality    = true;  // finer vs fast (pour le moteur de référence)
    bool realtime       = false; // true = mode temps réel (Max) ; false = offline (CLI, meilleure qualité)
    long expectedInputFrames = -1; // offline : longueur d'entrée connue (aide la référence) ; -1 = inconnue
    // Paramètres propres aux moteurs maison (ignorés par la référence) :
    int fftSize         = 0;     // 0 = auto
    int oversample      = 0;     // 0 = auto (facteur d'overlap)
};

class IStretchEngine {
public:
    virtual ~IStretchEngine() = default;
    virtual const char* name() const = 0;

    virtual void reset(const EngineConfig& cfg) = 0;

    // Changements à la volée (temps réel).
    virtual void setTimeRatio(double r) = 0;
    virtual void setPitchScale(double s) = 0;

    // Flux par blocs.
    virtual void feed(const float* const* in, int frames, bool final) = 0;
    virtual int  available() const = 0;
    virtual int  pull(float* const* out, int frames) = 0;

    // Latence algorithmique en images (à ratio 1).
    virtual int  latency() const = 0;

    int channels() const { return channels_; }
protected:
    int channels_ = 1;
};

// Fabrique : "rubberband" | "pv" | "sms".
std::unique_ptr<IStretchEngine> createEngine(const std::string& which);

// Pilote offline : traite tout inBuf -> outBuf en bouclant feed/pull.
// Renvoie false + message si le moteur est inconnu.
bool runOffline(IStretchEngine& eng, const EngineConfig& cfg,
                const AudioBuffer& inBuf, AudioBuffer& outBuf, std::string& err);

} // namespace ts
