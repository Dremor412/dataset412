// SPDX-License-Identifier: GPL-3.0-or-later
#include "engine_rubberband.h"
#include "rubberband/RubberBandStretcher.h"

using RubberBand::RubberBandStretcher;

namespace ts {

RubberBandEngine::RubberBandEngine() = default;
RubberBandEngine::~RubberBandEngine() = default;

void RubberBandEngine::reset(const EngineConfig& cfg) {
    channels_ = cfg.channels;

    int opts = 0;
    // Moteur R3 « Finer » = meilleure transparence (mixes, voix, graves, textures).
    opts |= RubberBandStretcher::OptionEngineFiner;
    opts |= cfg.realtime ? RubberBandStretcher::OptionProcessRealTime
                         : RubberBandStretcher::OptionProcessOffline;

    switch (cfg.transient) {
        case TransientMode::Sharp:  opts |= RubberBandStretcher::OptionTransientsCrisp;  break;
        case TransientMode::Mixed:  opts |= RubberBandStretcher::OptionTransientsMixed;  break;
        case TransientMode::Smooth: opts |= RubberBandStretcher::OptionTransientsSmooth; break;
    }
    // Stéréo : Together = image cohérente (recommandé pour les prises stéréo).
    opts |= (cfg.stereo == StereoMode::Coherent)
              ? RubberBandStretcher::OptionChannelsTogether
              : RubberBandStretcher::OptionChannelsApart;

    opts |= cfg.formantPreserve ? RubberBandStretcher::OptionFormantPreserved
                                : RubberBandStretcher::OptionFormantShifted;
    // Qualité de pitch : haute qualité, cohérente quand le pitch varie.
    opts |= cfg.highQuality ? RubberBandStretcher::OptionPitchHighQuality
                            : RubberBandStretcher::OptionPitchHighSpeed;

    rb_ = std::make_unique<RubberBandStretcher>(
        (size_t)cfg.sampleRate, (size_t)cfg.channels,
        (RubberBandStretcher::Options)opts,
        cfg.timeRatio, cfg.pitchScale);

    if (!cfg.realtime && cfg.expectedInputFrames >= 0)
        rb_->setExpectedInputDuration((size_t)cfg.expectedInputFrames);

    rb_->setMaxProcessSize(8192);
}

void RubberBandEngine::setTimeRatio(double r)  { if (rb_) rb_->setTimeRatio(r); }
void RubberBandEngine::setPitchScale(double s) { if (rb_) rb_->setPitchScale(s); }

void RubberBandEngine::feed(const float* const* in, int frames, bool final) {
    if (rb_) rb_->process(in, (size_t)frames, final);
}

int RubberBandEngine::available() const {
    return rb_ ? rb_->available() : 0;
}

int RubberBandEngine::pull(float* const* out, int frames) {
    if (!rb_) return 0;
    return (int)rb_->retrieve(out, (size_t)frames);
}

int RubberBandEngine::latency() const {
    return rb_ ? (int)rb_->getLatency() : 0;
}

} // namespace ts
