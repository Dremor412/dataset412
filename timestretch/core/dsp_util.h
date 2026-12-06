// dsp_util — petits utilitaires DSP partagés par les moteurs maison.
// SPDX-License-Identifier: GPL-3.0-or-later
#pragma once
#include <vector>
#include <cmath>

namespace ts {

constexpr double kPi = 3.14159265358979323846;
constexpr double kTwoPi = 2.0 * kPi;

// Repliement de phase dans (-pi, pi].
inline double princarg(double x) {
    x = std::fmod(x + kPi, kTwoPi);
    if (x < 0) x += kTwoPi;
    return x - kPi;
}

// Fenêtre de Hann périodique (pour overlap-add COLA).
inline std::vector<double> hann(int n) {
    std::vector<double> w(n);
    for (int i = 0; i < n; ++i) w[i] = 0.5 - 0.5 * std::cos(kTwoPi * i / n);
    return w;
}

// Plus petite puissance de 2 >= x.
inline int nextPow2(int x) {
    int n = 1; while (n < x) n <<= 1; return n;
}

} // namespace ts
