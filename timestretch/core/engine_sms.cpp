// engine_sms — moteur maison v2 : modèle sinus + bruit + transitoires (SMS).
//
// Idée directrice (celle de l'utilisateur, reformulée) : plutôt que d'étirer un
// spectre unique (ce qui « streake » le bruit -> métallique/aquatique), on
// SÉPARE chaque trame en trois composantes et on les étire DIFFÉREMMENT :
//
//   • SINUS (pics spectraux proéminents) : propagation + phase-locking identité
//     -> trajectoires tonales lisses, sans phasiness, même à ratio extrême.
//   • BRUIT (le résidu) : magnitude conservée mais PHASE RÉGÉNÉRÉE ALÉATOIREMENT
//     à chaque trame -> le bruit reste du bruit, dense, sans striage.
//   • TRANSITOIRES : trames reproduites de façon cohérente (reset de phase)
//     -> attaques nettes (pas, gouttes, impacts).
//
// C'est le point fort attendu sur les TEXTURES et le SLOW-MOTION extrême.
// Offline bufferisé (rendu fichier). Pitch via resample, comme pv.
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
#include <random>

namespace ts {

namespace {

struct SmsParams { int N, OV; double fluxThresh, prominence; };

SmsParams pickParams(const EngineConfig& cfg) {
    SmsParams p;
    p.N  = cfg.fftSize   > 0 ? cfg.fftSize   : (cfg.sampleRate > 60000 ? 4096 : 2048);
    p.OV = cfg.oversample> 0 ? cfg.oversample : 4;
    p.fluxThresh = 0.42;
    p.prominence = 3.2;   // un pic doit dépasser la moyenne locale d'autant pour être « sinus »
    return p;
}

// Calibration du gain du chemin bruit (dépend de N, OV, fenêtre) : voir process().
constexpr double kNoiseGain = 1.0;

// Sépare/synthétise un canal. gainNoise : constante de calibration.
std::vector<double> smsStretchMono(const std::vector<double>& x, const SmsParams& pp,
                                   double alpha, const std::vector<char>& trans,
                                   TransientMode tmode, unsigned seed, double gainNoise) {
    const int N = pp.N, Hs = N/pp.OV, bins = N/2+1;
    const double Ha = Hs / alpha;
    const int L = (int)x.size();
    const int numFrames = (int)trans.size();

    RealFFT fft(N);
    auto win = hann(N);
    std::mt19937 rng(seed);
    std::uniform_real_distribution<double> uni(-kPi, kPi);

    const long outLen = (long)numFrames * Hs + N;
    std::vector<double> outT(outLen,0.0), outN(outLen,0.0);
    std::vector<double> normT(outLen,0.0), normN(outLen,0.0);

    std::vector<double> frame(N), re(bins), im(bins), mag(bins), phase(bins);
    std::vector<double> prevPhase(bins,0.0), synPhase(bins,0.0);
    std::vector<double> tMag(bins,0.0), nMag(bins,0.0), nf(bins,0.0);
    std::vector<int> peakOf(bins,0);
    int prevStart = 0;

    // Demi-fenêtre du filtre médian qui estime le plancher de bruit.
    const int Wmed = std::max(4, N/256);

    for (int m = 0; m < numFrames; ++m) {
        int start = (int)std::llround(m * Ha);
        for (int i = 0; i < N; ++i) {
            int idx = start + i;
            frame[i] = (idx>=0 && idx<L) ? x[idx]*win[i] : 0.0;
        }
        fft.forward(frame.data(), re.data(), im.data());
        for (int k=0;k<bins;++k){ mag[k]=std::hypot(re[k],im[k]); phase[k]=std::atan2(im[k],re[k]); }

        bool isTrans = trans[m] && tmode != TransientMode::Smooth;
        int so = m*Hs;

        // --- séparation SINUS / BRUIT ---
        // Un pic « sinus » est un maximum local proéminent (au-dessus du plancher
        // de bruit local, estimé par médiane). Son LOBE entier (±lobeHalf) est
        // tonal ; tout le reste est bruit. -> un bruit n'a quasi aucun pic
        // proéminent, donc passe entièrement dans le chemin bruit (dense, non strié).
        std::vector<int> peaks;
        const int lobeHalf = 4;
        if (isTrans) {
            for (int k=0;k<bins;++k){ tMag[k]=mag[k]; nMag[k]=0.0; }
        } else {
            // plancher de bruit local (moyenne glissante) pour juger la proéminence
            for (int k=0;k<bins;++k){
                int a=std::max(0,k-Wmed), b=std::min(bins-1,k+Wmed);
                double s=0; for(int j=a;j<=b;++j) s+=mag[j]; nf[k]=s/(b-a+1);
            }
            for (int k=2;k<bins-2;++k)
                if (mag[k]>mag[k-1] && mag[k]>mag[k+1] && mag[k]>mag[k-2] && mag[k]>mag[k+2] &&
                    mag[k] > pp.prominence*(nf[k]+1e-12)) peaks.push_back(k);
            std::fill(tMag.begin(), tMag.end(), 0.0);
            if (!peaks.empty()) {
                size_t pi=0;
                for (int k=0;k<bins;++k){
                    while (pi+1<peaks.size() && std::abs(k-peaks[pi+1])<std::abs(k-peaks[pi])) ++pi;
                    peakOf[k]=peaks[pi];
                    if (std::abs(k-peakOf[k])<=lobeHalf) tMag[k]=mag[k];
                }
            }
            for (int k=0;k<bins;++k) nMag[k]=mag[k]-tMag[k];
        }

        // --- phases de la composante SINUS (propagation + locking identité) ---
        if (m==0) {
            for (int k=0;k<bins;++k) synPhase[k]=phase[k];
        } else {
            int actualHop = start-prevStart; if(actualHop<=0) actualHop=1;
            for (int k=0;k<bins;++k){
                double omega=kTwoPi*k/N;
                double dphi=princarg(phase[k]-prevPhase[k]-omega*actualHop);
                synPhase[k]+=(omega+dphi/actualHop)*Hs;
            }
            if (!peaks.empty()) {
                size_t pi=0;
                for (int k=0;k<bins;++k){
                    while (pi+1<peaks.size() && std::abs(k-peaks[pi+1])<std::abs(k-peaks[pi])) ++pi;
                    peakOf[k]=peaks[pi];
                }
                for (int k=0;k<bins;++k){
                    int p=peakOf[k]; if(k==p) continue;
                    synPhase[k]=synPhase[p]+(phase[k]-phase[p]);
                }
            }
            if (isTrans) for (int k=0;k<bins;++k) synPhase[k]=phase[k];
        }

        // --- synthèse SINUS (cohérente, COLA) ---
        for (int k=0;k<bins;++k){ re[k]=tMag[k]*std::cos(synPhase[k]); im[k]=tMag[k]*std::sin(synPhase[k]); }
        fft.inverse(re.data(), im.data(), frame.data());
        for (int i=0;i<N;++i){ outT[so+i]+=frame[i]*win[i]; normT[so+i]+=win[i]*win[i]; }

        // --- synthèse BRUIT (phase régénérée aléatoirement, incohérente) ---
        if (!isTrans) {
            for (int k=0;k<bins;++k){ double ph=uni(rng); re[k]=nMag[k]*std::cos(ph); im[k]=nMag[k]*std::sin(ph); }
            im[0]=0.0; im[bins-1]=0.0; // DC & Nyquist réels
            fft.inverse(re.data(), im.data(), frame.data());
            for (int i=0;i<N;++i){ outN[so+i]+=frame[i]*win[i]; normN[so+i]+=win[i]*win[i]; }
        }

        std::swap(phase, prevPhase);
        prevStart=start;
    }

    // normalisation point par point : sinus cohérent (/norm), bruit incohérent
    // (/sqrt(norm)). L'appelant zéro-padde l'entrée, donc le signal réel est en
    // pleine couverture (pas de pic de bord) ; les bords tombent dans le padding.
    std::vector<double> out(outLen,0.0);
    for (long i=0;i<outLen;++i){
        double t = normT[i]>1e-9 ? outT[i]/normT[i] : 0.0;
        double n = normN[i]>1e-9 ? outN[i]/std::sqrt(normN[i])*gainNoise : 0.0;
        out[i]=t+n;
    }
    out.resize((long)std::llround((double)L*alpha));
    return out;
}

} // namespace

class SmsEngine : public IStretchEngine {
public:
    const char* name() const override { return "sms"; }
    void reset(const EngineConfig& cfg) override {
        cfg_=cfg; channels_=cfg.channels;
        in_.assign(cfg.channels,{}); out_.assign(cfg.channels,{});
        outPos_=0; finalDone_=false; processed_=false;
    }
    void setTimeRatio(double r) override { cfg_.timeRatio=r; }
    void setPitchScale(double s) override { cfg_.pitchScale=s; }
    void feed(const float* const* in, int frames, bool final) override {
        for (int c=0;c<channels_;++c) in_[c].insert(in_[c].end(), in[c], in[c]+frames);
        if (final){ finalDone_=true; process(); }
    }
    int available() const override {
        if (!finalDone_) return 0;
        long rem=(long)out_[0].size()-outPos_;
        if (rem>0) return (int)std::min<long>(rem,1<<20);
        return processed_?-1:0;
    }
    int pull(float* const* out, int frames) override {
        long rem=(long)out_[0].size()-outPos_;
        int n=(int)std::min<long>(frames,rem);
        for (int c=0;c<channels_;++c) for(int i=0;i<n;++i) out[c][i]=(float)out_[c][outPos_+i];
        outPos_+=n; return n;
    }
    int latency() const override { return 0; }

private:
    // Gain de bruit calibré pour que du bruit blanc à ratio 1 ressorte au même RMS.
    double calibrateNoiseGain(const SmsParams& pp, double alpha) {
        // bruit blanc court
        std::mt19937 rng(777);
        std::normal_distribution<double> g(0.0,1.0);
        int Lc = pp.N*8;
        std::vector<double> w(Lc); for(auto&v:w) v=g(rng);
        double inRms=0; for(double v:w) inRms+=v*v; inRms=std::sqrt(inRms/Lc);
        std::vector<char> noTrans((int)std::floor((Lc-1)/(pp.N/(double)pp.OV/alpha))+2, 0);
        auto y = smsStretchMono(w, pp, 1.0, std::vector<char>(noTrans.size(),0),
                                TransientMode::Smooth, 777, 1.0);
        double outRms=0; int cnt=0;
        int a=pp.N, b=(int)y.size()-pp.N; // ignore les bords
        for (int i=a;i<b;++i){ outRms+=y[i]*y[i]; ++cnt; }
        outRms = cnt>0 ? std::sqrt(outRms/cnt) : 1.0;
        return outRms>1e-9 ? inRms/outRms : 1.0;
    }

    void process() {
        SmsParams pp = pickParams(cfg_);
        double alpha = cfg_.timeRatio*cfg_.pitchScale;
        double beta  = cfg_.pitchScale;
        const int N=pp.N, Hs=N/pp.OV;
        const double Ha=Hs/alpha;
        const int Lreal=(int)in_[0].size();
        // Zéro-padding (cf. engine_pv) : signal réel en pleine couverture, bords rognés.
        const int pad=N;
        const int L=Lreal+2*pad;
        const long startTrim=std::llround((double)pad*alpha);
        const long realOutLen=std::llround((double)Lreal*alpha);
        int numFrames = (int)std::floor((L-1)/Ha)+2;

        std::vector<double> mono(L,0.0);
        for (int c=0;c<channels_;++c) for(int i=0;i<Lreal;++i) mono[pad+i]+=in_[c][i];
        if (channels_>1) for(auto&v:mono) v/=channels_;
        auto trans = detectTransients(mono, N, Ha, numFrames, pp.fluxThresh);

        double gN = calibrateNoiseGain(pp, alpha) * kNoiseGain;

        for (int c=0;c<channels_;++c){
            std::vector<double> x(L,0.0);
            for (int i=0;i<Lreal;++i) x[pad+i]=in_[c][i];
            auto s = smsStretchMono(x, pp, alpha, trans, cfg_.transient, 1234u+c*101u, gN);
            std::vector<double> real(realOutLen,0.0);
            for (long i=0;i<realOutLen;++i){ long j=startTrim+i; real[i]=(j>=0&&j<(long)s.size())?s[j]:0.0; }
            std::vector<double> y = (std::fabs(beta-1.0)<1e-12) ? std::move(real) : resampleSinc(real, beta);
            out_[c].assign(y.begin(), y.end());
        }
        size_t mx=0; for(auto&v:out_) mx=std::max(mx,v.size());
        for (auto&v:out_) v.resize(mx,0.0);
        processed_=true;
    }

    EngineConfig cfg_;
    std::vector<std::vector<float>> in_;
    std::vector<std::vector<double>> out_;
    long outPos_=0; bool finalDone_=false, processed_=false;
};

std::unique_ptr<IStretchEngine> createSmsEngine() { return std::make_unique<SmsEngine>(); }

} // namespace ts
