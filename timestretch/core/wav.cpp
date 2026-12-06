// SPDX-License-Identifier: GPL-3.0-or-later
#include "wav.h"
#include <cstdio>
#include <cstring>
#include <cmath>

namespace ts {

namespace {

// --- lecture petit-boutiste ---
uint32_t rd32(const uint8_t* p) { return (uint32_t)p[0] | ((uint32_t)p[1] << 8) | ((uint32_t)p[2] << 16) | ((uint32_t)p[3] << 24); }
uint16_t rd16(const uint8_t* p) { return (uint16_t)p[0] | ((uint16_t)p[1] << 8); }

void wr32(std::vector<uint8_t>& v, uint32_t x) { v.push_back(x&0xff); v.push_back((x>>8)&0xff); v.push_back((x>>16)&0xff); v.push_back((x>>24)&0xff); }
void wr16(std::vector<uint8_t>& v, uint16_t x) { v.push_back(x&0xff); v.push_back((x>>8)&0xff); }
void wrTag(std::vector<uint8_t>& v, const char* t) { for (int i=0;i<4;++i) v.push_back((uint8_t)t[i]); }

float clampf(float x) { return x < -1.f ? -1.f : (x > 1.f ? 1.f : x); }

} // namespace

bool readWav(const std::string& path, AudioBuffer& out, std::string& err) {
    FILE* f = std::fopen(path.c_str(), "rb");
    if (!f) { err = "impossible d'ouvrir " + path; return false; }
    std::fseek(f, 0, SEEK_END);
    long sz = std::ftell(f);
    std::fseek(f, 0, SEEK_SET);
    if (sz < 44) { std::fclose(f); err = "fichier trop court"; return false; }
    std::vector<uint8_t> buf(sz);
    if (std::fread(buf.data(), 1, sz, f) != (size_t)sz) { std::fclose(f); err = "lecture incomplète"; return false; }
    std::fclose(f);

    if (std::memcmp(buf.data(), "RIFF", 4) != 0 || std::memcmp(buf.data()+8, "WAVE", 4) != 0) {
        err = "pas un fichier WAVE (RIFF/WAVE absent)"; return false;
    }

    // Parcours des chunks.
    size_t pos = 12;
    uint16_t audioFormat = 0, numCh = 0, bits = 0;
    uint32_t sampleRate = 0;
    const uint8_t* dataPtr = nullptr;
    uint32_t dataLen = 0;
    bool haveFmt = false;

    while (pos + 8 <= (size_t)sz) {
        const uint8_t* ch = buf.data() + pos;
        uint32_t clen = rd32(ch + 4);
        const uint8_t* body = ch + 8;
        if (std::memcmp(ch, "fmt ", 4) == 0 && clen >= 16) {
            audioFormat = rd16(body + 0);
            numCh       = rd16(body + 2);
            sampleRate  = rd32(body + 4);
            bits        = rd16(body + 14);
            if (audioFormat == 0xFFFE && clen >= 40) {
                // WAVE_FORMAT_EXTENSIBLE : le vrai format est dans le sous-GUID (2 premiers octets).
                audioFormat = rd16(body + 24);
            }
            haveFmt = true;
        } else if (std::memcmp(ch, "data", 4) == 0) {
            dataPtr = body;
            dataLen = clen;
            if ((size_t)(body - buf.data()) + clen > (size_t)sz)
                dataLen = (uint32_t)((size_t)sz - (size_t)(body - buf.data())); // tolère une taille erronée
        }
        pos += 8 + clen + (clen & 1); // chunks alignés sur 2 octets
    }

    if (!haveFmt) { err = "chunk fmt absent"; return false; }
    if (!dataPtr) { err = "chunk data absent"; return false; }
    if (numCh == 0) { err = "0 canal"; return false; }

    int bytesPerSample = bits / 8;
    if (bytesPerSample == 0) { err = "bits/sample invalide"; return false; }
    size_t totalSamples = dataLen / bytesPerSample;
    size_t frames = totalSamples / numCh;

    out.sampleRate = (int)sampleRate;
    out.resize(numCh, frames);

    const double i16 = 1.0 / 32768.0;
    const double i24 = 1.0 / 8388608.0;
    const double i32 = 1.0 / 2147483648.0;

    for (size_t i = 0; i < frames; ++i) {
        for (int c = 0; c < numCh; ++c) {
            const uint8_t* s = dataPtr + (i * numCh + c) * bytesPerSample;
            float v = 0.f;
            if (audioFormat == 1) { // PCM entier
                if (bits == 16) {
                    int16_t x = (int16_t)rd16(s);
                    v = (float)(x * i16);
                } else if (bits == 24) {
                    int32_t x = (int32_t)(s[0] | (s[1] << 8) | (s[2] << 16));
                    if (x & 0x800000) x |= ~0xFFFFFF; // extension de signe
                    v = (float)(x * i24);
                } else if (bits == 32) {
                    int32_t x = (int32_t)rd32(s);
                    v = (float)(x * i32);
                } else { err = "profondeur PCM non gérée"; return false; }
            } else if (audioFormat == 3) { // IEEE float
                if (bits == 32) {
                    float x; std::memcpy(&x, s, 4); v = x;
                } else if (bits == 64) {
                    double x; std::memcpy(&x, s, 8); v = (float)x;
                } else { err = "profondeur float non gérée"; return false; }
            } else {
                err = "format audio non géré (ni PCM ni float)"; return false;
            }
            out.ch[c][i] = v;
        }
    }
    return true;
}

bool writeWav(const std::string& path, const AudioBuffer& in, SampleFormat fmt, std::string& err) {
    int numCh = in.channels();
    if (numCh == 0) { err = "aucun canal à écrire"; return false; }
    size_t frames = in.frames();

    uint16_t audioFormat; uint16_t bits;
    switch (fmt) {
        case SampleFormat::Int16:   audioFormat = 1; bits = 16; break;
        case SampleFormat::Int24:   audioFormat = 1; bits = 24; break;
        case SampleFormat::Int32:   audioFormat = 1; bits = 32; break;
        case SampleFormat::Float32: audioFormat = 3; bits = 32; break;
        default: err = "format de sortie inconnu"; return false;
    }
    int bytesPerSample = bits / 8;
    uint32_t dataLen = (uint32_t)(frames * numCh * bytesPerSample);
    uint32_t byteRate = (uint32_t)in.sampleRate * numCh * bytesPerSample;
    uint16_t blockAlign = (uint16_t)(numCh * bytesPerSample);

    std::vector<uint8_t> v;
    v.reserve(44 + dataLen);
    wrTag(v, "RIFF"); wr32(v, 36 + dataLen); wrTag(v, "WAVE");
    wrTag(v, "fmt "); wr32(v, 16);
    wr16(v, audioFormat); wr16(v, (uint16_t)numCh);
    wr32(v, (uint32_t)in.sampleRate); wr32(v, byteRate);
    wr16(v, blockAlign); wr16(v, bits);
    wrTag(v, "data"); wr32(v, dataLen);

    for (size_t i = 0; i < frames; ++i) {
        for (int c = 0; c < numCh; ++c) {
            float x = in.ch[c][i];
            if (fmt == SampleFormat::Float32) {
                uint8_t b[4]; std::memcpy(b, &x, 4);
                v.push_back(b[0]); v.push_back(b[1]); v.push_back(b[2]); v.push_back(b[3]);
            } else if (fmt == SampleFormat::Int16) {
                int32_t s = (int32_t)std::lround(clampf(x) * 32767.0f);
                wr16(v, (uint16_t)(int16_t)s);
            } else if (fmt == SampleFormat::Int24) {
                int32_t s = (int32_t)std::lround(clampf(x) * 8388607.0f);
                v.push_back(s & 0xff); v.push_back((s >> 8) & 0xff); v.push_back((s >> 16) & 0xff);
            } else { // Int32
                double s = std::lround((double)clampf(x) * 2147483647.0);
                wr32(v, (uint32_t)(int32_t)s);
            }
        }
    }

    FILE* f = std::fopen(path.c_str(), "wb");
    if (!f) { err = "impossible d'écrire " + path; return false; }
    bool ok = std::fwrite(v.data(), 1, v.size(), f) == v.size();
    std::fclose(f);
    if (!ok) { err = "écriture incomplète"; return false; }
    return true;
}

} // namespace ts
