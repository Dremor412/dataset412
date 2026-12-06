// SPDX-License-Identifier: GPL-3.0-or-later
#include "fft_lite.h"
#include <cmath>
#include <cassert>

namespace ts {

static int ilog2(int n) {
    int k = 0;
    while ((1 << k) < n) ++k;
    return k;
}

FFTComplex::FFTComplex(int n) : n_(n) {
    assert(n_ > 0 && (n_ & (n_ - 1)) == 0 && "FFT size must be a power of two");
    int bits = ilog2(n_);
    rev_.resize(n_);
    for (int i = 0; i < n_; ++i) {
        int r = 0;
        for (int b = 0; b < bits; ++b)
            if (i & (1 << b)) r |= 1 << (bits - 1 - b);
        rev_[i] = r;
    }
    // Twiddles pour la plus grande étape ; on ré-échantillonne par pas.
    cosT_.resize(n_ / 2);
    sinT_.resize(n_ / 2);
    for (int i = 0; i < n_ / 2; ++i) {
        double a = -2.0 * M_PI * i / n_;   // signe DFT (forward)
        cosT_[i] = std::cos(a);
        sinT_[i] = std::sin(a);
    }
}

void FFTComplex::transform(double* re, double* im, bool inverse) const {
    // Permutation bit-reversal.
    for (int i = 0; i < n_; ++i) {
        int j = rev_[i];
        if (j > i) {
            std::swap(re[i], re[j]);
            std::swap(im[i], im[j]);
        }
    }
    const double isign = inverse ? -1.0 : 1.0; // inverse -> conjugue les twiddles
    for (int len = 2; len <= n_; len <<= 1) {
        int half = len >> 1;
        int step = n_ / len; // index dans les tables de twiddles
        for (int i = 0; i < n_; i += len) {
            int k = 0;
            for (int j = 0; j < half; ++j, k += step) {
                double wr = cosT_[k];
                double wi = isign * sinT_[k];
                int a = i + j;
                int b = i + j + half;
                double xr = re[b] * wr - im[b] * wi;
                double xi = re[b] * wi + im[b] * wr;
                re[b] = re[a] - xr;
                im[b] = im[a] - xi;
                re[a] += xr;
                im[a] += xi;
            }
        }
    }
}

RealFFT::RealFFT(int n) : n_(n), fft_(n) {
    re_.resize(n_);
    im_.resize(n_);
}

void RealFFT::forward(const double* in, double* reOut, double* imOut) const {
    for (int i = 0; i < n_; ++i) { re_[i] = in[i]; im_[i] = 0.0; }
    fft_.transform(re_.data(), im_.data(), /*inverse=*/false);
    int b = bins();
    for (int i = 0; i < b; ++i) { reOut[i] = re_[i]; imOut[i] = im_[i]; }
}

void RealFFT::inverse(const double* reIn, const double* imIn, double* out) const {
    // Reconstruit le spectre complet par symétrie hermitienne.
    int b = bins();
    for (int i = 0; i < b; ++i) { re_[i] = reIn[i]; im_[i] = imIn[i]; }
    for (int i = 1; i < n_ - b + 1; ++i) {
        re_[n_ - i] = reIn[i];
        im_[n_ - i] = -imIn[i];
    }
    fft_.transform(re_.data(), im_.data(), /*inverse=*/true);
    double norm = 1.0 / n_;
    for (int i = 0; i < n_; ++i) out[i] = re_[i] * norm;
}

} // namespace ts
