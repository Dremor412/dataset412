// spectral — helpers d'analyse partagés par les moteurs maison (pv, sms).
// SPDX-License-Identifier: GPL-3.0-or-later
#pragma once
#include <vector>

namespace ts {

// Détecte les trames de synthèse (m) portant un transitoire, à partir du flux
// spectral d'un signal mono. Positions d'analyse = round(m*Ha).
// Renvoie un vecteur de taille numFrames (1 = attaque).
std::vector<char> detectTransients(const std::vector<double>& mono, int N, double Ha,
                                   int numFrames, double thresh);

} // namespace ts
