// SPDX-License-Identifier: GPL-3.0-or-later
#include "engine_bungee.h"
#include <bungee/Stream.h>
#include <cmath>
#include <algorithm>

namespace ts {

struct BungeeEngine::Impl {
    std::unique_ptr<Bungee::Stretcher<Bungee::Basic>> st;
    std::unique_ptr<Bungee::Stream<Bungee::Basic>> stream;
    std::vector<std::vector<float>> obuf;  // sortie scratch par canal
    std::vector<float*> op;
    int maxBlk = 4096;
};

BungeeEngine::BungeeEngine() : p_(std::make_unique<Impl>()) {}
BungeeEngine::~BungeeEngine() = default;

void BungeeEngine::reset(const EngineConfig& cfg) {
    channels_ = cfg.channels;
    ratio_ = cfg.timeRatio;
    pitch_ = cfg.pitchScale;
    p_->st = std::make_unique<Bungee::Stretcher<Bungee::Basic>>(
        Bungee::SampleRates{cfg.sampleRate, cfg.sampleRate}, cfg.channels, 0);
    p_->stream = std::make_unique<Bungee::Stream<Bungee::Basic>>(*p_->st, p_->maxBlk, cfg.channels);
    p_->obuf.assign(cfg.channels, {});
    p_->op.assign(cfg.channels, nullptr);
    out_.assign(cfg.channels, {});
    totalIn_ = 0; outPos_ = 0; finalDone_ = false; processed_ = false;
}

void BungeeEngine::feed(const float* const* in, int frames, bool final) {
    Impl& p = *p_;
    const int ch = channels_;
    const double ratio = ratio_, pitch = pitch_;
    // Pousse un bloc dans Bungee et récupère la sortie produite.
    auto step = [&](const float* const* blk, int n) {
        double outIdeal = n * ratio;                 // n / speed, speed = 1/ratio
        int cap = (int)std::ceil(outIdeal) + 16;
        for (int c = 0; c < ch; ++c) {
            if ((int)p.obuf[c].size() < cap) p.obuf[c].resize(cap);
            p.op[c] = p.obuf[c].data();
        }
        int got = p.stream->process(blk, p.op.data(), n, outIdeal, pitch);
        for (int c = 0; c < ch; ++c)
            out_[c].insert(out_[c].end(), p.obuf[c].begin(), p.obuf[c].begin() + got);
    };

    if (frames > 0) {
        int pos = 0;
        std::vector<const float*> ip(ch);
        while (pos < frames) {
            int n = std::min(p.maxBlk, frames - pos);
            for (int c = 0; c < ch; ++c) ip[c] = in[c] + pos;
            step(ip.data(), n);
            pos += n;
        }
        totalIn_ += frames;
    }
    if (final) {
        // flush : pousse du silence jusqu'à la longueur cible.
        long target = std::llround((double)totalIn_ * ratio_);
        int guard = 0;
        while ((long)out_[0].size() < target && guard++ < 4000)
            step(nullptr, p.maxBlk);
        for (auto& v : out_) v.resize(target, 0.0f); // longueur exacte
        finalDone_ = true; processed_ = true;
    }
}

int BungeeEngine::available() const {
    if (!finalDone_) return 0;
    long rem = (long)out_[0].size() - outPos_;
    if (rem > 0) return (int)std::min<long>(rem, 1 << 20);
    return processed_ ? -1 : 0;
}

int BungeeEngine::pull(float* const* out, int frames) {
    long rem = (long)out_[0].size() - outPos_;
    int n = (int)std::min<long>(frames, rem);
    for (int c = 0; c < channels_; ++c)
        for (int i = 0; i < n; ++i) out[c][i] = out_[c][outPos_ + i];
    outPos_ += n;
    return n;
}

std::unique_ptr<IStretchEngine> createBungeeEngine() { return std::make_unique<BungeeEngine>(); }

} // namespace ts
