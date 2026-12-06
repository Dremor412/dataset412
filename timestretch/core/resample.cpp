// SPDX-License-Identifier: GPL-3.0-or-later
#include "resample.h"
#include <cmath>

namespace ts {

static double sinc(double x) {
    if (std::fabs(x) < 1e-9) return 1.0;
    double a = M_PI * x;
    return std::sin(a) / a;
}

// Bessel I0 pour la fenêtre de Kaiser.
static double i0(double x) {
    double sum = 1.0, term = 1.0;
    for (int k = 1; k < 32; ++k) {
        double t = x / (2.0 * k);
        term *= t * t;
        sum += term;
        if (term < 1e-12 * sum) break;
    }
    return sum;
}

std::vector<double> resampleSinc(const std::vector<double>& in, double beta, int taps) {
    const int N = (int)in.size();
    if (N == 0 || beta <= 0.0) return {};
    if (std::fabs(beta - 1.0) < 1e-12) return in; // identité

    const int outN = (int)std::llround(N / beta);
    std::vector<double> out(outN, 0.0);

    // Coupure anti-repliement : si on sous-échantillonne (beta>1), on abaisse la bande.
    const double cutoff = beta > 1.0 ? 1.0 / beta : 1.0;
    const double kaiserBeta = 8.6; // ~ -80 dB de lobe

    const double denom = i0(kaiserBeta);
    for (int j = 0; j < outN; ++j) {
        double pos = j * beta;             // position (réelle) dans l'entrée
        int center = (int)std::floor(pos);
        double frac = pos - center;
        double acc = 0.0, wsum = 0.0;
        for (int t = -taps; t <= taps; ++t) {
            int idx = center + t;
            if (idx < 0 || idx >= N) continue;
            double x = t - frac;           // distance au point de sortie
            // fenêtre de Kaiser sur [-taps, taps]
            double r = x / taps;
            if (r < -1.0 || r > 1.0) continue;
            double win = i0(kaiserBeta * std::sqrt(std::max(0.0, 1.0 - r * r))) / denom;
            double h = cutoff * sinc(cutoff * x) * win;
            acc += in[idx] * h;
            wsum += h;
        }
        out[j] = wsum > 1e-12 ? acc / wsum : 0.0; // normalisation (gain unité)
    }
    return out;
}

} // namespace ts
