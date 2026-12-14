// organ_engine.h - Highland C7: a tonewheel-organ engine (91 shared wheels, 9 drawbars, percussion, key click,
// scanner vibrato / chorus, amp drive) and a rotary-speaker simulation.
//
// SPDX-License-Identifier: MIT
//
// The tone generator works the way a tonewheel organ does: 91 wheels run all the time at equal-tempered frequencies
// and every key gates nine of them (one per drawbar), so two keys that share a wheel add into the same wheel. Harmonics
// that fall past the top wheel fold down an octave. Nothing here allocates after prepare().
#ifndef HC7_ORGAN_ENGINE_H
#define HC7_ORGAN_ENGINE_H

#include <cmath>
#include <cstring>
#include <cstdint>
#include <algorithm>
#include "dsp/biquad.h"

namespace hc7 {

constexpr int kWheels = 91;            // wheel 0 = MIDI 24 (32.7 Hz) ... wheel 90 = MIDI 114 (5.9 kHz)
constexpr int kTab = 4096;
constexpr int kDraw = 9;
constexpr float kTwoPi = 6.28318530717958647692f;

// semitone offset of each drawbar from the key: 16' 5-1/3' 8' 4' 2-2/3' 2' 1-3/5' 1-1/3' 1'
static const int kDrawSemis[kDraw] = {-12, 7, 0, 12, 19, 24, 28, 31, 36};

// ten tonewheel "sets": the waveform of the wheels, how the level tilts up the keyboard, how far the neighbours leak
// into each other and how far each wheel sits from true pitch
struct SetDef { const char* name; float h2, h3, h5, tiltDb, leak, detune; };
static const SetDef kSets[10] = {
    {"Classic", 0.035f, 0.020f, 0.000f,  0.0f, 1.0f, 0.8f},
    {"Clean",   0.000f, 0.000f, 0.000f,  0.0f, 0.2f, 0.1f},
    {"Mellow",  0.020f, 0.000f, 0.000f, -3.0f, 0.6f, 0.5f},
    {"Bright",  0.050f, 0.040f, 0.020f,  4.0f, 0.8f, 0.6f},
    {"Dark",    0.020f, 0.000f, 0.000f, -6.0f, 0.8f, 0.6f},
    {"Gritty",  0.090f, 0.070f, 0.030f,  2.0f, 1.6f, 1.2f},
    {"Worn",    0.050f, 0.030f, 0.010f,  0.0f, 2.0f, 2.5f},
    {"Fat",     0.080f, 0.020f, 0.000f, -2.0f, 1.0f, 1.0f},
    {"Hollow",  0.000f, 0.080f, 0.010f,  0.0f, 0.8f, 0.5f},
    {"Wide",    0.030f, 0.020f, 0.000f,  0.0f, 1.2f, 3.5f},
};

struct OrganParams
{
    float draw[kDraw] = {8, 8, 8, 0, 0, 0, 0, 0, 0};   // drawbar positions 0..8 (fractions allowed, for preset glides)
    int   set = 0;
    float click = 0.4f, leak = 0.3f, drift = 0.2f, tuneCents = 0.0f;
    bool  vibOn = true; int vibType = 5; float vibRate = 6.9f;
    bool  percOn = false; int percHarm = 1, percDecay = 0; bool percNormal = true;
    float drive = 0.0f;
};

class Organ
{
public:
    void prepare(double sr)
    {
        sr_ = (float)sr;
        for (int w = 0; w < kWheels; ++w)
        {
            freq_[w] = 440.0f * std::pow(2.0f, ((24 + w) - 69) / 12.0f);
            uint32_t h = 2654435761u * (uint32_t)(w + 7); h ^= h >> 13; h *= 1274126177u; h ^= h >> 16;
            det_[w] = ((h & 0xFFFF) / 32767.5f) - 1.0f;                      // fixed random per wheel, -1..+1
        }
        for (int k = 0; k < 128; ++k)
            for (int d = 0; d < kDraw + 2; ++d)
            {
                const int semi = d < kDraw ? kDrawSemis[d] : (d == kDraw ? 12 : 19);   // d = 9 / 10: percussion 2nd / 3rd
                int n = k + semi;
                while (n < 24) n += 12;
                while (n > 114) n -= 12;                                       // foldback
                wheelOf_[k][d] = (int8_t)(n - 24);
            }
        atk_ = 1.0f / (0.0012f * sr_); rel_ = 1.0f / (0.0035f * sr_);
        clickDecay_ = std::exp(-1.0f / (0.0016f * sr_));
        vibBuf_.assign(2048, 0.0f);
        const double os = 2.0 * sr;                                           // drive runs at twice the rate
        const float fc = 0.44f * sr_;
        for (int i = 0; i < 2; ++i)
        {
            const mpc::dsp::BiquadCoeffs a = mpc::dsp::BiquadCoeffs::lowpass(os, fc, i == 0 ? 0.5412f : 1.3066f);
            upLp_[i].setCoeffs(a); dnLp_[i].setCoeffs(a);
        }
        setIndex_ = -1; reset();
    }

    void reset()
    {
        std::memset(ph_, 0, sizeof(ph_));
        std::memset(env_, 0, sizeof(env_)); std::memset(held_, 0, sizeof(held_)); std::memset(sust_, 0, sizeof(sust_));
        nActive_ = 0; nHeld_ = 0; sustain_ = false; percEnv_ = 0; clickEnv_ = 0; clickRel_ = 0; comp_ = 1.0f;
        std::fill(vibBuf_.begin(), vibBuf_.end(), 0.0f); vibW_ = 0; vibPh_ = 0;
        for (int i = 0; i < 2; ++i) { upLp_[i].reset(); dnLp_[i].reset(); }
        driftS_ = 0; driftT_ = 0; driftCnt_ = 0; hpPrev_ = 0; dcX_ = dcY_ = 0;
    }

    void noteOn(int k)
    {
        if (k < 0 || k > 127) return;
        if (nHeld_ == 0) percEnv_ = 1.0f;                                    // percussion fires on the first key of a phrase
        if (!held_[k]) ++nHeld_;
        held_[k] = true; sust_[k] = false;
        activate(k);
        clickEnv_ = std::min(1.6f, clickEnv_ + 1.0f);
    }
    void noteOff(int k)
    {
        if (k < 0 || k > 127 || !held_[k]) return;
        held_[k] = false; --nHeld_;
        if (sustain_) sust_[k] = true;
        else clickRel_ = std::min(1.2f, clickRel_ + 0.5f);
    }
    void setSustain(bool on)
    {
        sustain_ = on;
        if (!on) for (int k = 0; k < 128; ++k) if (sust_[k]) { sust_[k] = false; clickRel_ = std::min(1.2f, clickRel_ + 0.3f); }
    }
    void allOff()
    {
        for (int k = 0; k < 128; ++k) { held_[k] = false; sust_[k] = false; }
        nHeld_ = 0; sustain_ = false;
    }

    // mono out
    void process(float* out, int n, const OrganParams& p)
    {
        if (p.set != setIndex_) buildSet(p.set);
        // level of each drawbar: 8 positions of -3 dB, 0 is off
        float lvl[kDraw]; float sumLvl = 0.0f;
        for (int d = 0; d < kDraw; ++d)
        {
            const float v = std::max(0.0f, std::min(8.0f, p.draw[d]));
            lvl[d] = v <= 0.0f ? 0.0f : std::pow(10.0f, (v - 8.0f) * 3.0f / 20.0f) * std::min(1.0f, v);   // below position 1 it fades to off
            if (p.percOn && d == 8) lvl[d] = 0.0f;                           // percussion switches the 1' drawbar off
            sumLvl += lvl[d];
        }
        const float percAmt = p.percOn ? (p.percNormal ? 1.05f : 0.55f) : 0.0f;
        const float percDec = std::exp(-6.9078f / ((p.percDecay == 0 ? 0.22f : 0.75f) * sr_));
        const int percIdx = kDraw + (p.percHarm == 0 ? 0 : 1);
        const float clickAmt = p.click * 0.5f * (0.25f + 0.75f * std::min(1.0f, sumLvl / 4.0f));
        const float leak = p.leak * 0.012f * kSets[setIndex_].leak;
        const float tune = std::pow(2.0f, p.tuneCents / 1200.0f);

        // wheel speed: tuning, the shared drift and each wheel's own offset from true pitch
        if (--driftCnt_ <= 0) { driftCnt_ = std::max(1, (int)(0.2f * sr_ / (float)std::max(1, n))); driftT_ = rnd() * 2.0f - 1.0f; }
        driftS_ += (driftT_ - driftS_) * 0.04f;
        const float dc = 1.0f + driftS_ * p.drift * 0.0012f;
        const float detAmt = kSets[setIndex_].detune * 0.0005776f;
        for (int w = 0; w < kWheels; ++w) inc_[w] = freq_[w] / sr_ * tune * dc * (1.0f + det_[w] * detAmt);

        const float vibDepthMs[3] = {0.10f, 0.20f, 0.32f};
        const int vt = std::max(0, std::min(5, p.vibType));
        const float vibDepth = vibDepthMs[vt / 2] * 0.001f * sr_;
        const bool chorus = (vt & 1) != 0;
        const float vibInc = p.vibRate / sr_;
        const float vibBase = 0.0009f * sr_ + vibDepth + 2.0f;

        // adding drawbars adds level and low-mid build-up that pushes the limiter and amp drive: ease the level back as the
        // total drawbar level rises (3 drawbars at full = unchanged)
        const float compT = std::max(0.55f, std::min(1.6f, std::pow(3.0f / std::max(sumLvl, 0.5f), 0.35f)));
        const bool driveOn = p.drive > 0.004f;
        const float dg = 1.0f + 16.0f * p.drive * p.drive, bias = 0.12f * p.drive;
        const float makeup = 1.0f / std::sqrt(dg);

        for (int i = 0; i < n; ++i)
        {
            // keys: contact attack / release
            for (int a = 0; a < nActive_;)
            {
                const int k = active_[a];
                const bool on = held_[k] || sust_[k];
                float e = env_[k];
                e = on ? std::min(1.0f, e + atk_) : std::max(0.0f, e - rel_);
                env_[k] = e;
                if (e <= 0.0f && !on) { active_[a] = active_[--nActive_]; continue; }
                ++a;
            }
            percEnv_ *= percDec;
            // wheel gains
            std::memset(gain_, 0, sizeof(gain_));
            for (int a = 0; a < nActive_; ++a)
            {
                const int k = active_[a]; const float e = env_[k];
                for (int d = 0; d < kDraw; ++d) if (lvl[d] > 0.0f) gain_[wheelOf_[k][d]] += e * lvl[d];
                if (percAmt > 0.0f && percEnv_ > 1e-4f) gain_[wheelOf_[k][percIdx]] += e * percAmt * percEnv_;
            }
            float s = 0.0f;
            for (int w = 0; w < kWheels; ++w)
            {
                float ph = ph_[w] + inc_[w]; if (ph >= 1.0f) ph -= 1.0f; ph_[w] = ph;
                float g = gain_[w];
                if (leak > 0.0f) g += leak * ((w > 0 ? gain_[w - 1] : 0.0f) + (w < kWheels - 1 ? gain_[w + 1] : 0.0f));
                if (g == 0.0f) continue;
                const float x = ph * (float)kTab; const int i0 = (int)x; const float fr = x - (float)i0;
                s += g * wg_[w] * (tab_[i0] + (tab_[i0 + 1] - tab_[i0]) * fr);
            }
            // key click: a short burst of high-passed noise on each contact
            if (clickAmt > 0.0f)
            {
                const float nz = rnd() * 2.0f - 1.0f; const float hp = nz - hpPrev_; hpPrev_ = nz;
                s += hp * 0.5f * (clickEnv_ + clickRel_) * clickAmt;
                clickEnv_ *= clickDecay_; clickRel_ *= clickDecay_;
            }
            else { clickEnv_ *= clickDecay_; clickRel_ *= clickDecay_; }
            comp_ += (compT - comp_) * 0.002f;
            s *= 0.09f * comp_;

            // scanner vibrato / chorus
            if (p.vibOn)
            {
                vibBuf_[vibW_] = s;
                vibPh_ += vibInc; if (vibPh_ >= 1.0f) vibPh_ -= 1.0f;
                const float d = vibBase + vibDepth * std::sin(kTwoPi * vibPh_);
                float rp = (float)vibW_ - d; while (rp < 0) rp += 2048.0f;
                const int r0 = (int)rp; const float rf = rp - (float)r0;
                const float y = vibBuf_[r0 & 2047] + (vibBuf_[(r0 + 1) & 2047] - vibBuf_[r0 & 2047]) * rf;
                vibW_ = (vibW_ + 1) & 2047;
                s = chorus ? 0.62f * (s + y) : y;
            }

            // amp drive (tube-ish, 2x oversampled)
            if (driveOn)
            {
                float y[2];
                for (int j = 0; j < 2; ++j)
                {
                    float u = j == 0 ? 2.0f * s : 0.0f;
                    u = upLp_[1].process(upLp_[0].process(u));
                    u = std::tanh(u * dg * 3.0f + bias) - std::tanh(bias);
                    y[j] = dnLp_[1].process(dnLp_[0].process(u));
                }
                s = y[0] * makeup * 0.5f;
                // the bias leaves a little DC
                const float o = s - dcX_ + 0.995f * dcY_; dcX_ = s; dcY_ = o; s = o;
            }
            out[i] = s;
        }
    }

private:
    void activate(int k)
    {
        for (int a = 0; a < nActive_; ++a) if (active_[a] == k) return;
        active_[nActive_++] = k;
    }
    float rnd() { rng_ = rng_ * 1664525u + 1013904223u; return (float)(rng_ >> 8) * (1.0f / 16777216.0f); }

    void buildSet(int s)
    {
        setIndex_ = std::max(0, std::min(9, s));
        const SetDef& d = kSets[setIndex_];
        for (int i = 0; i <= kTab; ++i)
        {
            const float x = kTwoPi * (float)i / (float)kTab;
            tab_[i] = std::sin(x) + d.h2 * std::sin(2.0f * x + 0.6f) + d.h3 * std::sin(3.0f * x + 1.3f) + d.h5 * std::sin(5.0f * x + 0.2f);
        }
        for (int w = 0; w < kWheels; ++w) wg_[w] = std::pow(10.0f, d.tiltDb * ((float)w / 90.0f - 0.5f) / 20.0f);
    }

    float sr_ = 44100.0f;
    float freq_[kWheels], det_[kWheels], inc_[kWheels], ph_[kWheels], gain_[kWheels], wg_[kWheels];
    float tab_[kTab + 1];
    int8_t wheelOf_[128][kDraw + 2];
    float env_[128]; bool held_[128], sust_[128];
    int active_[128]; int nActive_ = 0, nHeld_ = 0; bool sustain_ = false;
    float comp_ = 1.0f, atk_ = 0.02f, rel_ = 0.007f, percEnv_ = 0, clickEnv_ = 0, clickRel_ = 0, clickDecay_ = 0.99f, hpPrev_ = 0;
    int setIndex_ = -1;
    float driftS_ = 0, driftT_ = 0; int driftCnt_ = 0;
    std::vector<float> vibBuf_; int vibW_ = 0; float vibPh_ = 0;
    mpc::dsp::Biquad upLp_[2], dnLp_[2];
    float dcX_ = 0, dcY_ = 0;
    uint32_t rng_ = 12345u;
};

// -------------------------------------------------------------------------------------------------------------
// Rotary speaker: a crossover, a horn rotor (highs) and a drum rotor (lows), each with its own speed ramp, and two
// virtual microphones. A rotor's sound reaches a microphone louder when it faces it (amplitude modulation) and
// with a delay that swings as the source moves toward and away (Doppler).
struct RotaryParams
{
    int   speed = 1;                  // 0 stop, 1 slow, 2 fast
    float slowHz = 0.8f, fastHz = 6.7f, ramp = 1.5f;
    float horn = 0.7f, drum = 0.6f, spread = 0.8f, balance = 0.0f, mix = 1.0f;
};

class Rotary
{
public:
    void prepare(double sr)
    {
        sr_ = (float)sr;
        const mpc::dsp::BiquadCoeffs lp = mpc::dsp::BiquadCoeffs::lowpass(sr, 800.0f, 0.7071f), hp = mpc::dsp::BiquadCoeffs::highpass(sr, 800.0f, 0.7071f);
        for (int i = 0; i < 2; ++i) { lo_[i].setCoeffs(lp); hi_[i].setCoeffs(hp); }
        hornBuf_.assign(kLen, 0.0f); drumBuf_.assign(kLen, 0.0f);
        reset();
    }
    void reset()
    {
        for (int i = 0; i < 2; ++i) { lo_[i].reset(); hi_[i].reset(); }
        std::fill(hornBuf_.begin(), hornBuf_.end(), 0.0f); std::fill(drumBuf_.begin(), drumBuf_.end(), 0.0f);
        w_ = 0; hornRate_ = drumRate_ = 0.0f;
    }
    void process(const float* in, float* L, float* R, int n, const RotaryParams& p)
    {
        const float tgtH = p.speed == 0 ? 0.0f : (p.speed == 1 ? p.slowHz : p.fastHz);
        const float tgtD = tgtH * 0.9f;
        const float kh = 1.0f - std::exp(-1.0f / (std::max(0.05f, p.ramp * 0.3f) * sr_));
        const float kd = 1.0f - std::exp(-1.0f / (std::max(0.05f, p.ramp) * sr_));
        const float hg = 1.0f + 0.6f * p.balance, dg = 1.0f - 0.6f * p.balance;
        const float phi = p.spread * 0.25f;                                 // microphones at +-0..90 degrees
        const float d0 = 0.0014f * sr_, dH = 0.00055f * sr_ * p.horn, dD = 0.00030f * sr_ * p.drum;
        for (int i = 0; i < n; ++i)
        {
            const float x = in[i];
            const float lo = lo_[1].process(lo_[0].process(x)), hi = hi_[1].process(hi_[0].process(x));
            hornBuf_[w_] = hi; drumBuf_[w_] = lo;
            hornRate_ += (tgtH - hornRate_) * kh; drumRate_ += (tgtD - drumRate_) * kd;
            hornA_ += hornRate_ / sr_; if (hornA_ >= 1.0f) hornA_ -= 1.0f;
            drumA_ += drumRate_ / sr_; if (drumA_ >= 1.0f) drumA_ -= 1.0f;
            float out[2];
            for (int c = 0; c < 2; ++c)
            {
                const float off = c == 0 ? -phi : phi;
                const float ah = kTwoPi * (hornA_ + off), ad = kTwoPi * (drumA_ + off);
                const float ch = std::cos(ah), cd = std::cos(ad);
                const float gH = 1.0f - p.horn * 0.5f * (1.0f - ch), gD = 1.0f - p.drum * 0.5f * (1.0f - cd);
                out[c] = hg * gH * tap(hornBuf_, d0 + dH * 0.5f * (1.0f - ch)) + dg * gD * tap(drumBuf_, d0 + dD * 0.5f * (1.0f - cd));
            }
            w_ = (w_ + 1) & (kLen - 1);
            const float dry = x * (1.0f - p.mix);
            L[i] = dry + out[0] * p.mix; R[i] = dry + out[1] * p.mix;
        }
    }
private:
    static constexpr int kLen = 2048;
    float tap(const std::vector<float>& b, float d) const
    {
        float rp = (float)w_ - d; while (rp < 0) rp += (float)kLen;
        const int r0 = (int)rp; const float f = rp - (float)r0;
        const float a = b[r0 & (kLen - 1)], c = b[(r0 + 1) & (kLen - 1)];
        return a + (c - a) * f;
    }
    float sr_ = 44100.0f, hornA_ = 0, drumA_ = 0, hornRate_ = 0, drumRate_ = 0;
    mpc::dsp::Biquad lo_[2], hi_[2];
    std::vector<float> hornBuf_, drumBuf_; int w_ = 0;
};

} // namespace hc7
#endif
