// tsstretch — time-stretch / pitch-shift fichier -> fichier (WAV).
// Partage le cœur DSP (core/) avec l'external Max.
//
// SPDX-License-Identifier: GPL-3.0-or-later
#include "ts_engine.h"
#include "wav.h"
#include <cstdio>
#include <cstring>
#include <cstdlib>
#include <cmath>
#include <string>
#include <chrono>

using namespace ts;

static void usage() {
    std::printf(
"tsstretch — time-stretch / pitch-shift transparent (WAV -> WAV)\n"
"\n"
"Usage : tsstretch ENTREE.wav SORTIE.wav [options]\n"
"\n"
"  --engine rubberband|pv|sms   moteur (defaut: rubberband)\n"
"  --time R                     ratio de DUREE (2 = deux fois plus long / slow-mo)\n"
"  --tempo T                    facteur de VITESSE (0.5 = deux fois plus lent) [= 1/time]\n"
"  --pitch S                    transposition en demi-tons (+ ou -)\n"
"  --pitch-scale X              multiplicateur de frequence (2 = +1 octave)\n"
"  --formant-preserve on|off    preserver les formants (defaut: off)\n"
"  --transient sharp|mixed|smooth   gestion des transitoires (defaut: mixed)\n"
"  --quality finer|fast         qualite (defaut: finer)\n"
"  --stereo coherent|independent    image stereo (defaut: coherent)\n"
"  --format f32|i16|i24|i32     format de sortie (defaut: f32)\n"
"  -h, --help                   cette aide\n"
"\n"
"Exemples :\n"
"  tsstretch in.wav out.wav --time 4.0                 # 4x plus long (slow-mo)\n"
"  tsstretch in.wav out.wav --pitch +7                 # +7 demi-tons, duree inchangee\n"
"  tsstretch in.wav out.wav --tempo 0.5 --engine sms   # 2x plus lent, moteur SMS\n");
}

static bool streq(const char* a, const char* b) { return std::strcmp(a, b) == 0; }

int main(int argc, char** argv) {
    if (argc < 3) { usage(); return argc < 2 ? 1 : 0; }
    for (int i = 1; i < argc; ++i)
        if (streq(argv[i], "-h") || streq(argv[i], "--help")) { usage(); return 0; }

    std::string inPath = argv[1];
    std::string outPath = argv[2];
    std::string engineName = "rubberband";
    double timeRatio = 1.0;
    bool haveTime = false, haveTempo = false;
    double pitchSemi = 0.0, pitchScale = 1.0;
    bool havePitchScale = false;
    EngineConfig cfg;
    SampleFormat outFmt = SampleFormat::Float32;

    for (int i = 3; i < argc; ++i) {
        const char* a = argv[i];
        auto next = [&](const char* opt) -> const char* {
            if (i + 1 >= argc) { std::fprintf(stderr, "option %s : valeur manquante\n", opt); std::exit(2); }
            return argv[++i];
        };
        if      (streq(a, "--engine"))  engineName = next(a);
        else if (streq(a, "--time"))   { timeRatio = std::atof(next(a)); haveTime = true; }
        else if (streq(a, "--tempo"))  { double t = std::atof(next(a)); timeRatio = (t != 0.0 ? 1.0 / t : 1.0); haveTempo = true; }
        else if (streq(a, "--pitch"))   pitchSemi = std::atof(next(a));
        else if (streq(a, "--pitch-scale")) { pitchScale = std::atof(next(a)); havePitchScale = true; }
        else if (streq(a, "--formant-preserve")) cfg.formantPreserve = streq(next(a), "on");
        else if (streq(a, "--transient")) {
            const char* v = next(a);
            if (streq(v, "sharp")) cfg.transient = TransientMode::Sharp;
            else if (streq(v, "smooth")) cfg.transient = TransientMode::Smooth;
            else cfg.transient = TransientMode::Mixed;
        }
        else if (streq(a, "--quality")) cfg.highQuality = !streq(next(a), "fast");
        else if (streq(a, "--stereo")) cfg.stereo = streq(next(a), "independent") ? StereoMode::Independent : StereoMode::Coherent;
        else if (streq(a, "--format")) {
            const char* v = next(a);
            if (streq(v, "i16")) outFmt = SampleFormat::Int16;
            else if (streq(v, "i24")) outFmt = SampleFormat::Int24;
            else if (streq(v, "i32")) outFmt = SampleFormat::Int32;
            else outFmt = SampleFormat::Float32;
        }
        else { std::fprintf(stderr, "option inconnue : %s\n", a); return 2; }
    }
    if (haveTime && haveTempo)
        std::fprintf(stderr, "note : --time et --tempo donnes, --tempo l'emporte\n");

    // Lecture.
    AudioBuffer in;
    std::string err;
    if (!readWav(inPath, in, err)) { std::fprintf(stderr, "lecture : %s\n", err.c_str()); return 1; }

    cfg.sampleRate = in.sampleRate;
    cfg.channels = in.channels();
    cfg.timeRatio = timeRatio;
    cfg.pitchScale = havePitchScale ? pitchScale : std::pow(2.0, pitchSemi / 12.0);
    cfg.realtime = false;
    cfg.expectedInputFrames = (long)in.frames();

    auto eng = createEngine(engineName);
    if (!eng) {
        std::fprintf(stderr, "moteur \"%s\" indisponible (pv/sms arrivent dans une phase ulterieure)\n", engineName.c_str());
        return 1;
    }

    std::printf("[tsstretch] %s | %d Hz | %d canal(aux) | %zu images\n",
                engineName.c_str(), in.sampleRate, in.channels(), in.frames());
    std::printf("[tsstretch] time=%.4f  pitch=%.4f (%.2f demi-tons)\n",
                cfg.timeRatio, cfg.pitchScale, 12.0 * std::log2(cfg.pitchScale));

    auto t0 = std::chrono::steady_clock::now();
    AudioBuffer out;
    if (!runOffline(*eng, cfg, in, out, err)) { std::fprintf(stderr, "traitement : %s\n", err.c_str()); return 1; }
    auto t1 = std::chrono::steady_clock::now();
    double secs = std::chrono::duration<double>(t1 - t0).count();

    double inDur = in.frames() / (double)in.sampleRate;
    double outDur = out.frames() / (double)out.sampleRate;
    std::printf("[tsstretch] latence moteur = %d images | sortie %zu images (%.3fs) | calcul %.2fs (x%.1f temps reel)\n",
                eng->latency(), out.frames(), outDur, secs, outDur > 0 ? outDur / secs : 0.0);

    if (!writeWav(outPath, out, outFmt, err)) { std::fprintf(stderr, "ecriture : %s\n", err.c_str()); return 1; }
    std::printf("[tsstretch] ecrit : %s (duree %.3fs -> %.3fs)\n", outPath.c_str(), inDur, outDur);
    return 0;
}
