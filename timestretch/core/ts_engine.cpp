// SPDX-License-Identifier: GPL-3.0-or-later
#include "ts_engine.h"
#include "engine_rubberband.h"
#include <thread>
#include <chrono>
#include <vector>
#include <algorithm>

namespace ts {

// Les moteurs maison / tiers sont enregistrés ici.
std::unique_ptr<IStretchEngine> createPvEngine();     // engine_pv.cpp
std::unique_ptr<IStretchEngine> createSmsEngine();    // engine_sms.cpp
std::unique_ptr<IStretchEngine> createBungeeEngine(); // engine_bungee.cpp

std::unique_ptr<IStretchEngine> createEngine(const std::string& which) {
    if (which == "rubberband" || which == "rb") return std::make_unique<RubberBandEngine>();
    if (which == "pv")     return createPvEngine();
    if (which == "sms")    return createSmsEngine();
    if (which == "bungee") return createBungeeEngine();
    return nullptr;
}

bool runOffline(IStretchEngine& eng, const EngineConfig& cfg,
                const AudioBuffer& inBuf, AudioBuffer& outBuf, std::string& err) {
    const int ch = cfg.channels;
    if (inBuf.channels() != ch) { err = "incohérence de canaux"; return false; }

    eng.reset(cfg);

    const size_t total = inBuf.frames();
    const int block = 4096;

    // Tampons de récupération.
    const int pullCap = 8192;
    std::vector<std::vector<float>> pullBuf(ch, std::vector<float>(pullCap));
    std::vector<float*> pullPtr(ch);
    for (int c = 0; c < ch; ++c) pullPtr[c] = pullBuf[c].data();

    // Sortie : canaux séparés qui grossissent.
    outBuf.sampleRate = cfg.sampleRate;
    outBuf.ch.assign(ch, {});

    auto drain = [&]() {
        int a;
        while ((a = eng.available()) > 0) {
            int want = a < pullCap ? a : pullCap;
            int got = eng.pull(pullPtr.data(), want);
            for (int c = 0; c < ch; ++c)
                outBuf.ch[c].insert(outBuf.ch[c].end(), pullBuf[c].begin(), pullBuf[c].begin() + got);
            if (got <= 0) break;
        }
    };

    // Pointeurs d'entrée par bloc.
    std::vector<const float*> inPtr(ch);

    size_t pos = 0;
    while (pos < total) {
        int n = (int)std::min<size_t>(block, total - pos);
        bool final = (pos + n >= total);
        for (int c = 0; c < ch; ++c) inPtr[c] = inBuf.ch[c].data() + pos;
        eng.feed(inPtr.data(), n, final);
        drain();
        pos += n;
    }
    if (total == 0) {
        // entrée vide : signaler quand même la fin.
        std::vector<const float*> empty(ch, nullptr);
        float dummy = 0.f; for (int c = 0; c < ch; ++c) empty[c] = &dummy;
        eng.feed(empty.data(), 0, true);
    }

    // Flush : boucle jusqu'à -1, attente courte sur 0 (mode threadé).
    int idle = 0;
    for (;;) {
        int a = eng.available();
        if (a < 0) break;              // flux terminé
        if (a == 0) {
            if (++idle > 3000) break;  // garde-fou (3 s)
            std::this_thread::sleep_for(std::chrono::milliseconds(1));
            continue;
        }
        idle = 0;
        int want = a < pullCap ? a : pullCap;
        int got = eng.pull(pullPtr.data(), want);
        for (int c = 0; c < ch; ++c)
            outBuf.ch[c].insert(outBuf.ch[c].end(), pullBuf[c].begin(), pullBuf[c].begin() + got);
        if (got <= 0) { if (++idle > 3000) break; }
    }

    return true;
}

} // namespace ts
