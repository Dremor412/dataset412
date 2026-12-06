// engine_rubberband — moteur de référence : enveloppe de Rubber Band R3 « Finer ».
// SPDX-License-Identifier: GPL-3.0-or-later
#pragma once
#include "ts_engine.h"
#include <memory>

namespace RubberBand { class RubberBandStretcher; }

namespace ts {

class RubberBandEngine : public IStretchEngine {
public:
    RubberBandEngine();
    ~RubberBandEngine() override;
    const char* name() const override { return "rubberband"; }

    void reset(const EngineConfig& cfg) override;
    void setTimeRatio(double r) override;
    void setPitchScale(double s) override;
    void feed(const float* const* in, int frames, bool final) override;
    int  available() const override;
    int  pull(float* const* out, int frames) override;
    int  latency() const override;

private:
    std::unique_ptr<RubberBand::RubberBandStretcher> rb_;
};

} // namespace ts
