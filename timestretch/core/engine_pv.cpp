// engine_pv — moteur maison v1 : phase vocoder transparent.
//
// Chaîne : STFT -> propagation de phase avec PHASE-LOCKING IDENTITÉ
// (Laroche & Dolson) pour supprimer la « phasiness », + DÉTECTION DE
// TRANSITOIRES (flux spectral) avec reset de phase pour garder les
// attaques nettes, -> iSTFT overlap-add. Le pitch est obtenu en étirant
// davantage puis en ré-échantillonnant (resample.cpp).
//
// Implémentation OFFLINE bufferisée : idéale pour le rendu fichier (meilleure
// qualité, pas de contrainte temps réel). Le même algo pourra être porté en
// streaming pour Max ; en attendant, la référence Rubber Band couvre le temps réel.
//
// SPDX-License-Identifier: GPL-3.0-or-later
#include "ts_engine.h"
#include "dsp_util.h"
#include "fft_lite.h"
#include "resample.h"
#include "spectral.h"
#include <vector>
#include <cmath>
#include <algorithm>

namespace ts {

namespace {

struct PvParams {
    int N;       // taille FFT
    int OV;      // facteur d'overlap (Hs = N/OV)
    double fluxThresh; // seuil de flux spectral normalisé (transitoire)
};

PvParams pickParams(const EngineConfig& cfg) {
    PvParams p;
    p.N  = cfg.fftSize   > 0 ? cfg.fftSize   : (cfg.sampleRate > 60000 ? 4096 : 2048);
    p.OV = cfg.oversample> 0 ? cfg.oversample : 4;
    p.fluxThresh = 0.42;
    return p;
}

// Phase vocoder mono : étire `x` d'un facteur alpha (durée). Reset de phase sur
// les trames de `trans`. tmode module l'étendue du reset.
std::vector<double> pvStretchMono(const std::vector<double>& x, const PvParams& pp,
                                  double alpha, const std::vector<char>& trans,
                                  TransientMode tmode, int sampleRate) {
    const int N = pp.N;
    const int Hs = N / pp.OV;
    const double Ha = Hs / alpha;         // hop d'analyse (réel)
    const int bins = N/2+1;
    const int L = (int)x.size();
    const int numFrames = (int)trans.size();

    RealFFT fft(N);
    auto win = hann(N);

    const long outLen = (long)numFrames * Hs + N;
    std::vector<double> out(outLen, 0.0), norm(outLen, 0.0);

    std::vector<double> frame(N), re(bins), im(bins), mag(bins), phase(bins);
    std::vector<double> prevPhase(bins, 0.0), synPhase(bins, 0.0);
    std::vector<int> peakOf(bins, 0);
    int prevStart = 0;

    // Crossover pour le mode « mixed » : on ne remet que les hautes fréquences.
    int mixedBin = (int)std::floor(1000.0 / sampleRate * N);

    for (int m = 0; m < numFrames; ++m) {
        int start = (int)std::llround(m * Ha);
        for (int i = 0; i < N; ++i) {
            int idx = start + i;
            frame[i] = (idx >= 0 && idx < L) ? x[idx]*win[i] : 0.0;
        }
        fft.forward(frame.data(), re.data(), im.data());
        for (int k = 0; k < bins; ++k) {
            mag[k] = std::hypot(re[k], im[k]);
            phase[k] = std::atan2(im[k], re[k]);
        }

        if (m == 0) {
            for (int k = 0; k < bins; ++k) synPhase[k] = phase[k];
        } else {
            int actualHop = start - prevStart;
            if (actualHop <= 0) actualHop = 1;
            // 1) propagation « libre » (sera écrasée hors-pics par le locking)
            for (int k = 0; k < bins; ++k) {
                double omega = kTwoPi * k / N;
                double expected = omega * actualHop;
                double dphi = princarg(phase[k] - prevPhase[k] - expected);
                double trueFreq = omega + dphi / actualHop;
                synPhase[k] += trueFreq * Hs;
            }
            // 2) PHASE-LOCKING IDENTITÉ : chaque bin se cale sur le pic de sa région,
            //    en conservant la relation de phase intra-région de la trame d'analyse.
            //    -> cohérence verticale = fin de la phasiness.
            // pics = maxima locaux de magnitude
            std::vector<int> peaks;
            for (int k = 2; k < bins-2; ++k) {
                if (mag[k] > mag[k-1] && mag[k] > mag[k+1] &&
                    mag[k] > mag[k-2] && mag[k] > mag[k+2])
                    peaks.push_back(k);
            }
            if (!peaks.empty()) {
                // affecte chaque bin au pic le plus proche (régions = milieux entre pics)
                size_t pi = 0;
                for (int k = 0; k < bins; ++k) {
                    while (pi+1 < peaks.size() &&
                           std::abs(k - peaks[pi+1]) < std::abs(k - peaks[pi])) ++pi;
                    peakOf[k] = peaks[pi];
                }
                for (int k = 0; k < bins; ++k) {
                    int p = peakOf[k];
                    if (k == p) continue;
                    synPhase[k] = synPhase[p] + (phase[k] - phase[p]);
                }
            }
            // 3) TRANSITOIRE : reset de phase -> l'attaque reprend la phase d'entrée.
            if (trans[m] && tmode != TransientMode::Smooth) {
                int from = (tmode == TransientMode::Mixed) ? mixedBin : 0;
                for (int k = from; k < bins; ++k) synPhase[k] = phase[k];
            }
        }

        // synthèse
        for (int k = 0; k < bins; ++k) {
            re[k] = mag[k]*std::cos(synPhase[k]);
            im[k] = mag[k]*std::sin(synPhase[k]);
        }
        fft.inverse(re.data(), im.data(), frame.data());
        int so = m * Hs;
        for (int i = 0; i < N; ++i) {
            out[so+i]  += frame[i]*win[i];
            norm[so+i] += win[i]*win[i];
        }

        std::swap(phase, prevPhase);
        prevStart = start;
    }

    // normalisation COLA point par point. Le signal réel est en pleine couverture
    // (l'appelant a zéro-paddé l'entrée) : pas d'amplification de bord ici, les
    // bords « explosifs » tombent dans le padding, rogné ensuite.
    for (long i = 0; i < outLen; ++i)
        if (norm[i] > 1e-9) out[i] /= norm[i];

    out.resize((long)std::llround((double)L * alpha));
    return out;
}

} // namespace

// ---- moteur bufferisé offline implémentant IStretchEngine ----
class PvEngine : public IStretchEngine {
public:
    const char* name() const override { return "pv"; }

    void reset(const EngineConfig& cfg) override {
        cfg_ = cfg; channels_ = cfg.channels;
        in_.assign(cfg.channels, {});
        out_.assign(cfg.channels, {});
        outPos_ = 0; finalDone_ = false; processed_ = false;
    }
    void setTimeRatio(double r) override { cfg_.timeRatio = r; }
    void setPitchScale(double s) override { cfg_.pitchScale = s; }

    void feed(const float* const* in, int frames, bool final) override {
        for (int c = 0; c < channels_; ++c)
            in_[c].insert(in_[c].end(), in[c], in[c]+frames);
        if (final) { finalDone_ = true; process(); }
    }

    int available() const override {
        if (!finalDone_) return 0;
        long rem = (long)out_[0].size() - outPos_;
        if (rem > 0) return (int)std::min<long>(rem, 1<<20);
        return processed_ ? -1 : 0;
    }

    int pull(float* const* out, int frames) override {
        long rem = (long)out_[0].size() - outPos_;
        int n = (int)std::min<long>(frames, rem);
        for (int c = 0; c < channels_; ++c)
            for (int i = 0; i < n; ++i) out[c][i] = (float)out_[c][outPos_+i];
        outPos_ += n;
        return n;
    }

    int latency() const override { return 0; } // offline : latence compensée

private:
    void process() {
        PvParams pp = pickParams(cfg_);
        double alpha = cfg_.timeRatio * cfg_.pitchScale; // étirement interne
        double beta  = cfg_.pitchScale;                  // ré-échantillonnage
        const int N = pp.N, Hs = N/pp.OV;
        const double Ha = Hs / alpha;
        const int Lreal = (int)in_[0].size();
        // Zéro-padding de N images de chaque côté : le signal réel reste en pleine
        // couverture d'overlap (normalisation propre, pas de pic de bord). On rogne
        // la partie correspondant au padding à la sortie.
        const int pad = N;
        const int L = Lreal + 2*pad;
        const long startTrim = std::llround((double)pad * alpha);
        const long realOutLen = std::llround((double)Lreal * alpha);
        int numFrames = (int)std::floor((L-1)/Ha) + 2;

        std::vector<double> mono(L, 0.0);
        for (int c = 0; c < channels_; ++c)
            for (int i = 0; i < Lreal; ++i) mono[pad+i] += in_[c][i];
        if (channels_ > 1) for (auto& v : mono) v /= channels_;
        auto trans = detectTransients(mono, N, Ha, numFrames, pp.fluxThresh);

        for (int c = 0; c < channels_; ++c) {
            std::vector<double> x(L, 0.0);
            for (int i = 0; i < Lreal; ++i) x[pad+i] = in_[c][i];
            auto stretched = pvStretchMono(x, pp, alpha, trans, cfg_.transient, cfg_.sampleRate);
            // rogne le padding
            std::vector<double> real(realOutLen, 0.0);
            for (long i = 0; i < realOutLen; ++i) {
                long j = startTrim + i;
                real[i] = (j >= 0 && j < (long)stretched.size()) ? stretched[j] : 0.0;
            }
            std::vector<double> y = (std::fabs(beta-1.0) < 1e-12)
                                    ? std::move(real)
                                    : resampleSinc(real, beta);
            out_[c].assign(y.begin(), y.end());
        }
        // aligne les canaux à la même longueur
        size_t mx = 0; for (auto& v : out_) mx = std::max(mx, v.size());
        for (auto& v : out_) v.resize(mx, 0.0);
        processed_ = true;
    }

    EngineConfig cfg_;
    std::vector<std::vector<float>> in_;
    std::vector<std::vector<double>> out_;
    long outPos_ = 0;
    bool finalDone_ = false, processed_ = false;
};

std::unique_ptr<IStretchEngine> createPvEngine() { return std::make_unique<PvEngine>(); }

} // namespace ts
