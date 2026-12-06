// engine_bungee — moteur Bungee (Parabola Research), phase vocoder adaptatif.
// Licence MPL-2.0 (permissive). Gère time + pitch nativement (sans resample séparé).
// SPDX-License-Identifier: GPL-3.0-or-later
#pragma once
#include "ts_engine.h"
#include <memory>

namespace ts {

class BungeeEngine : public IStretchEngine {
public:
    BungeeEngine();
    ~BungeeEngine() override;
    const char* name() const override { return "bungee"; }

    void reset(const EngineConfig& cfg) override;
    void setTimeRatio(double r) override { ratio_ = r; }
    void setPitchScale(double s) override { pitch_ = s; }
    void feed(const float* const* in, int frames, bool final) override;
    int  available() const override;
    int  pull(float* const* out, int frames) override;
    int  latency() const override { return 0; } // offline : compensé par la coupe

private:
    struct Impl;
    std::unique_ptr<Impl> p_;
    double ratio_ = 1.0, pitch_ = 1.0;
    long totalIn_ = 0, outPos_ = 0;
    bool finalDone_ = false, processed_ = false;
    std::vector<std::vector<float>> out_;
};

} // namespace ts
