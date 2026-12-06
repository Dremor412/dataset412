// resample — ré-échantillonnage fractionnaire par sinus cardinal fenêtré (Kaiser).
// Utilisé pour le pitch-shift des moteurs maison : étirer en durée puis
// ré-échantillonner. Anti-repliement intégré quand on sous-échantillonne.
// SPDX-License-Identifier: GPL-3.0-or-later
#pragma once
#include <vector>

namespace ts {

// Ré-échantillonne `in` d'un facteur `beta` : out[j] ~= in[j*beta].
// beta>1 => sortie plus courte + aigu (pitch up) ; beta<1 => grave.
// Longueur de sortie = round(in.size()/beta). taps = demi-largeur du noyau.
std::vector<double> resampleSinc(const std::vector<double>& in, double beta, int taps = 32);

} // namespace ts
