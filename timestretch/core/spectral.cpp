// SPDX-License-Identifier: GPL-3.0-or-later
#include "spectral.h"
#include "dsp_util.h"
#include "fft_lite.h"
#include <cmath>
#include <algorithm>

namespace ts {

std::vector<char> detectTransients(const std::vector<double>& mono, int N, double Ha,
                                   int numFrames, double thresh) {
    RealFFT fft(N);
    auto win = hann(N);
    int bins = N/2+1;
    std::vector<double> frame(N), re(bins), im(bins), mag(bins), prevMag(bins, 0.0);
    std::vector<char> trans(numFrames, 0);
    std::vector<double> flux(numFrames, 0.0);
    const int L = (int)mono.size();
    for (int m = 0; m < numFrames; ++m) {
        int start = (int)std::llround(m * Ha);
        for (int i = 0; i < N; ++i) {
            int idx = start + i;
            frame[i] = (idx >= 0 && idx < L) ? mono[idx]*win[i] : 0.0;
        }
        fft.forward(frame.data(), re.data(), im.data());
        double sumPrev = 1e-12, sf = 0.0;
        for (int k = 0; k < bins; ++k) {
            mag[k] = std::hypot(re[k], im[k]);
            double d = mag[k] - prevMag[k];
            if (d > 0) sf += d;
            sumPrev += prevMag[k];
        }
        flux[m] = (m == 0) ? 0.0 : sf / sumPrev;
        std::swap(mag, prevMag);
    }
    for (int m = 1; m < numFrames; ++m) {
        if (flux[m] > thresh &&
            flux[m] >= flux[m-1] &&
            (m+1 >= numFrames || flux[m] >= flux[m+1]))
            trans[m] = 1;
    }
    return trans;
}

} // namespace ts
