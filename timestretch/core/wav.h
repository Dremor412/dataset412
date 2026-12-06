// wav — lecteur/écrivain WAV autonome (sans libsndfile).
// Gère PCM 16/24/32-bit entier et IEEE float 32/64-bit, mono/multi-canal,
// 44.1k–96k (en fait n'importe quel taux). Petit-boutiste (WAV standard).
// Les échantillons sont exposés en float [-1, 1], désentrelacés par canal.
//
// SPDX-License-Identifier: GPL-3.0-or-later
#pragma once
#include <string>
#include <vector>
#include <cstdint>

namespace ts {

struct AudioBuffer {
    int sampleRate = 44100;
    std::vector<std::vector<float>> ch; // ch[c][frame]
    int channels() const { return (int)ch.size(); }
    size_t frames() const { return ch.empty() ? 0 : ch[0].size(); }
    void resize(int channels, size_t frames) {
        ch.assign(channels, std::vector<float>(frames, 0.0f));
    }
};

enum class SampleFormat { Int16, Int24, Int32, Float32 };

// Lit un fichier WAV. Renvoie false + message en cas d'échec.
bool readWav(const std::string& path, AudioBuffer& out, std::string& err);

// Écrit un fichier WAV. Par défaut Float32 (sans requantisation).
bool writeWav(const std::string& path, const AudioBuffer& in,
              SampleFormat fmt, std::string& err);

} // namespace ts
