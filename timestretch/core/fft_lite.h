// fft_lite — FFT réelle autonome (radix-2 Cooley–Tukey), sans dépendance.
// Utilisée par les moteurs maison (pv, sms). Double précision pour la qualité
// offline ; les tailles de STFT sont des puissances de 2.
//
// SPDX-License-Identifier: GPL-3.0-or-later
// Part of the `timestretch` subproject of dataset412.
#pragma once
#include <vector>
#include <cstddef>

namespace ts {

// FFT complexe in-place, taille n = puissance de 2.
class FFTComplex {
public:
    explicit FFTComplex(int n);
    int size() const { return n_; }
    // re/im : n échantillons chacun. inverse=false -> DFT ; true -> IDFT (non normalisée).
    void transform(double* re, double* im, bool inverse) const;
private:
    int n_;
    std::vector<int> rev_;        // table bit-reversal
    std::vector<double> cosT_;    // twiddles cos (n/2)
    std::vector<double> sinT_;    // twiddles sin (n/2)
};

// Enveloppe FFT réelle : n réels <-> (n/2+1) bins complexes.
class RealFFT {
public:
    explicit RealFFT(int n);
    int size() const { return n_; }
    int bins() const { return n_ / 2 + 1; }
    // in : n réels. reOut/imOut : (n/2+1) bins.
    void forward(const double* in, double* reOut, double* imOut) const;
    // reIn/imIn : (n/2+1) bins. out : n réels, normalisé par 1/n.
    void inverse(const double* reIn, const double* imIn, double* out) const;
private:
    int n_;
    FFTComplex fft_;
    // tampons de travail (mutables pour const-correctness pratique)
    mutable std::vector<double> re_, im_;
};

} // namespace ts
