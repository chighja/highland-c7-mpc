// big_modfx.h - BIG1990 master Phaser -> Chorus, stereo in / stereo out.
//
// SPDX-License-Identifier: MIT
//
// Plain DSP (no plugin base class): the plugin fills a ModFxParams once per block and calls process().
// Allocation happens only in prepare(). Everything else is realtime safe.

#ifndef BIG1990_MODFX_H
#define BIG1990_MODFX_H

#include <cmath>
#include <cstring>
#include "dsp/math.h"
#include "dsp/delay_line.h"

namespace big {

struct ModFxParams
{
    bool  phOn = false;
    float phRate = 0.5f, phDepth = 0.7f, phCenter = 800, phFb = 0.4f; int phStages = 4; float phMix = 0.5f;
    bool  chOn = false;
    float chSpeed = 0.4f, chDepth = 0.5f, chSpread = 0.6f, chInt = 0.35f, chMix = 0.5f;
};

class ModFx
{
public:
    void prepare(double sr)
    {
        sr_ = (float)sr;
        chL_.prepare((int)(0.040 * sr) + 8); chR_.prepare((int)(0.040 * sr) + 8);
        reset();
    }

    void reset()
    {
        chL_.reset(); chR_.reset();
        chPh_ = 0.0f; chPh2_ = 0.25f;
        std::memset(phZ_, 0, sizeof(phZ_)); phFbS_[0] = phFbS_[1] = 0.0f; phPh_ = 0.0f; phCnt_ = 0;
        phWas_ = chWas_ = false;
    }

    void process(float* L, float* R, int n, const ModFxParams& p)
    {
        using namespace mpc::dsp;
        const bool phOn = p.phOn, chOn = p.chOn;
        if (!phOn && !chOn) { phWas_ = chWas_ = false; return; }

        const int phStages = clamp(p.phStages, 2, 12);
        const float phInc = p.phRate / sr_, phMixT = p.phMix;
        if (phOn && !phWas_) { std::memset(phZ_, 0, sizeof(phZ_)); phFbS_[0] = phFbS_[1] = 0.0f; phMix_ = phMixT; phCnt_ = 0; }
        phWas_ = phOn;

        const float chInc = p.chSpeed / sr_, chSpread = p.chSpread * 0.5f;
        const float chBase = 0.012f * sr_, chExc = p.chDepth * 0.007f * sr_;
        if (chOn && !chWas_) { chL_.reset(); chR_.reset(); chMix_ = p.chMix; }
        chWas_ = chOn;

        for (int i = 0; i < n; ++i)
        {
            float l = L[i], r = R[i];

            if (phOn)
            {
                phPh_ = wrapPhase(phPh_ + phInc);
                if ((phCnt_++ & 7) == 0)
                    for (int ch = 0; ch < 2; ++ch)
                    {
                        const float f = clamp(p.phCenter * std::exp2(p.phDepth * 2.5f * fastSin01(phPh_ + 0.25f * (float)ch)), 30.0f, sr_ * 0.4f);
                        const float t = std::tan(kPi * f / sr_);
                        phA_[ch] = (t - 1.0f) / (t + 1.0f);
                    }
                phMix_ += (phMixT - phMix_) * 0.002f;
                float* io[2] = {&l, &r};
                for (int ch = 0; ch < 2; ++ch)
                {
                    const float in = *io[ch];
                    float sig = in + p.phFb * phFbS_[ch];
                    const float a = phA_[ch];
                    for (int st = 0; st < phStages; ++st)
                    {
                        const float y = a * sig + phZ_[ch][st];
                        phZ_[ch][st] = flushDenormal(sig - a * y);
                        sig = y;
                    }
                    phFbS_[ch] = fastTanh(sig);
                    *io[ch] = in + (sig - in) * phMix_;
                }
            }

            if (chOn)
            {
                chPh_ = wrapPhase(chPh_ + chInc); chPh2_ = wrapPhase(chPh2_ + chInc * 1.37f);
                const float inL = l, inR = r;
                chL_.write(inL); chR_.write(inR);
                const float aL = chL_.readLinear(chBase + chExc * fastSin01(chPh_));
                const float aR = chR_.readLinear(chBase + chExc * fastSin01(chPh_ + chSpread));
                const float bL = chL_.readLinear(chBase * 0.8f + chExc * fastSin01(chPh2_));
                const float bR = chR_.readLinear(chBase * 0.8f + chExc * fastSin01(chPh2_ + chSpread));
                const float norm = 1.0f / (1.0f + p.chInt);
                chMix_ += (p.chMix - chMix_) * 0.002f;
                l = inL + (((aL + p.chInt * bL) * norm) - inL) * chMix_;
                r = inR + (((aR + p.chInt * bR) * norm) - inR) * chMix_;
            }
            L[i] = softClip(l); R[i] = softClip(r);
        }
    }

private:
    using DelayLine = mpc::dsp::DelayLine;

    float sr_ = 44100.0f;
    DelayLine chL_, chR_;
    float chPh_ = 0.0f, chPh2_ = 0.25f, chMix_ = 0.5f;
    bool phWas_ = false, chWas_ = false;
    float phZ_[2][12] = {{0}}, phFbS_[2] = {0, 0}, phA_[2] = {0, 0}, phPh_ = 0.0f, phMix_ = 0.5f;
    int phCnt_ = 0;
};

// Smooth, stereo-linked bus limiter: keeps big chords from slamming into the master soft clipper.
class BusLimiter
{
public:
    void prepare(double sr, float threshold)
    {
        thr_ = threshold; g_ = 1.0f;
        atk_ = 1.0f - std::exp(-1.0f / (0.0003f * (float)sr));
        rel_ = 1.0f - std::exp(-1.0f / (0.14f * (float)sr));
    }
    void reset() { g_ = 1.0f; }
    void process(float& l, float& r)
    {
        const float pk = std::fmax(std::fabs(l), std::fabs(r));
        const float target = pk > thr_ ? thr_ / pk : 1.0f;
        g_ += (target - g_) * (target < g_ ? atk_ : rel_);
        l *= g_; r *= g_;
    }
private:
    float thr_ = 0.85f, g_ = 1.0f, atk_ = 0.1f, rel_ = 0.0005f;
};

} // namespace big

#endif
