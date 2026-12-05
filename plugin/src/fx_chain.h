// fx_chain.h - BIG1990 master effects (MicroKLONE): EQ -> Phaser -> Flanger -> Chorus -> Delay -> Reverb
// (Room / Hall / Plate / Shimmer), stereo in / stereo out.
//
// SPDX-License-Identifier: MIT
//
// Plain DSP (no plugin base class): the plugin fills an FxParams once per block and calls process().
// Allocation happens only in prepare(). Everything else is realtime safe.

#ifndef BIG1990_FX_CHAIN_H
#define BIG1990_FX_CHAIN_H

#include <cmath>
#include <cstring>
#include <vector>
#include <algorithm>
#include "dsp/math.h"
#include "dsp/biquad.h"
#include "dsp/delay_line.h"
#include "dsp/tempo.h"

namespace big {

struct FxParams
{
    bool  eqOn = false;
    float eqLowF = 200, eqLowG = 0, eqMidF = 1000, eqMidQ = 1, eqMidG = 0, eqHighF = 6000, eqHighG = 0, eqOut = 0;
    bool  phOn = false;
    float phRate = 0.5f, phDepth = 0.7f, phCenter = 800, phFb = 0.4f; int phStages = 4; float phMix = 0.5f;
    bool  chOn = false;
    float chSpeed = 0.4f, chDepth = 0.5f, chSpread = 0.6f, chInt = 0.35f, chMix = 0.5f;
    bool  dlOn = false, dlSync = false;
    float dlTimeMs = 350; int dlDiv = 7; float dlRatio = 0, dlHpf = 100, dlWidth = 0.5f, dlFb = 0.35f,
          dlDamp = 8000, dlReso = 0, dlResoF = 1000, dlMix = 0.3f;
    bool  flOn = false;
    float flRate = 0.25f, flDepth = 0.7f, flDelayMs = 3.0f, flFb = 0.5f, flSpread = 0.5f, flMix = 0.5f;
    bool  rvOn = false;
    int   rvType = 1;                       // 0 Room, 1 Hall, 2 Plate, 3 Shimmer
    float rvSize = 0.6f, rvDecay = 2.5f, rvPreMs = 15.0f, rvDamp = 6000.0f, rvShim = 0.5f, rvMix = 0.3f;
    int   rvShimPitch = 0;                  // 0 +12, 1 +7, 2 +19, 3 +24 semitones
};

class FxChain
{
public:
    void prepare(double sr)
    {
        sr_ = (float)sr;
        const int maxDelay = (int)(2.05 * sr) + 8;
        dlL_.prepare(maxDelay); dlR_.prepare(maxDelay);
        flL_.prepare((int)(0.026 * sr) + 8); flR_.prepare((int)(0.026 * sr) + 8);
        const float k = sr_ / 44100.0f;
        for (int i = 0; i < kRvLines; ++i) { rvLen_[i] = (int)(kRvBase[i] * k * 1.45f) + 16; rvLine_[i].prepare(rvLen_[i]); }
        rvPre_.prepare((int)(0.26 * sr) + 8);
        shimWin_ = (int)(0.065 * sr_); shim_.prepare(shimWin_ + 8);
        for (int i = 0; i < 4; ++i) { apLen_[i] = (int)(kApBase[i] * k) + 1; apBuf_[i].assign((size_t)apLen_[i], 0.0f); }
        chL_.prepare((int)(0.040 * sr) + 8); chR_.prepare((int)(0.040 * sr) + 8);
        eqKey_[0] = -1.0f; resoKey_ = -1.0f;
        reset();
    }

    void reset()
    {
        for (int c = 0; c < 2; ++c) { eqLo_[c].reset(); eqMid_[c].reset(); eqHi_[c].reset(); resoBq_[c].reset(); }
        dlL_.reset(); dlR_.reset(); chL_.reset(); chR_.reset(); flL_.reset(); flR_.reset();
        for (int i = 0; i < kRvLines; ++i) { rvLine_[i].reset(); rvLp_[i] = 0.0f; }
        rvPre_.reset(); shim_.reset();
        for (int i = 0; i < 4; ++i) { std::fill(apBuf_[i].begin(), apBuf_[i].end(), 0.0f); apPos_[i] = 0; }
        flPh_ = 0.0f; flZ_[0] = flZ_[1] = 0.0f; flWas_ = rvWas_ = false; rvPh_ = 0.0f; shP_ = 0.0f; shOut_ = 0.0f; rvMix_ = 0.3f; flMix_ = 0.5f;
        hpS_[0] = hpS_[1] = lpS_[0] = lpS_[1] = 0.0f;
        chPh_ = 0.0f; chPh2_ = 0.25f; dlT_ = -1.0f;
        std::memset(phZ_, 0, sizeof(phZ_)); phFbS_[0] = phFbS_[1] = 0.0f; phPh_ = 0.0f; phCnt_ = 0;
        eqWas_ = phWas_ = chWas_ = dlWas_ = false;
    }

    void process(float* L, float* R, int n, double bpm, const FxParams& p)
    {
        using namespace mpc::dsp;
        const bool eqOn = p.eqOn, phOn = p.phOn, chOn = p.chOn, dlOn = p.dlOn, flOn = p.flOn, rvOn = p.rvOn;
        if (!eqOn && !phOn && !chOn && !dlOn && !flOn && !rvOn) { eqWas_ = phWas_ = chWas_ = dlWas_ = flWas_ = rvWas_ = false; return; }

        if (eqOn)
        {
            const float key[7] = {p.eqLowF, p.eqLowG, p.eqMidF, p.eqMidQ, p.eqMidG, p.eqHighF, p.eqHighG};
            if (std::memcmp(key, eqKey_, sizeof(key)) != 0)
            {
                std::memcpy(eqKey_, key, sizeof(key));
                const BiquadCoeffs lo = BiquadCoeffs::lowShelf(sr_, key[0], 0.7071f, key[1]);
                const BiquadCoeffs mid = BiquadCoeffs::peak(sr_, key[2], key[3], key[4]);
                const BiquadCoeffs hi = BiquadCoeffs::highShelf(sr_, key[5], 0.7071f, key[6]);
                for (int c = 0; c < 2; ++c) { eqLo_[c].setCoeffs(lo); eqMid_[c].setCoeffs(mid); eqHi_[c].setCoeffs(hi); }
            }
            eqOutT_ = dbToGain(p.eqOut);
            if (!eqWas_) { for (int c = 0; c < 2; ++c) { eqLo_[c].reset(); eqMid_[c].reset(); eqHi_[c].reset(); } eqOut_ = eqOutT_; }
        }
        eqWas_ = eqOn;

        static const int kStageCounts[5] = {2, 4, 6, 8, 12};
        const int phStages = clamp(p.phStages, 2, 12);
        const float phInc = p.phRate / sr_, phMixT = p.phMix;
        (void)kStageCounts;
        if (phOn && !phWas_) { std::memset(phZ_, 0, sizeof(phZ_)); phFbS_[0] = phFbS_[1] = 0.0f; phMix_ = phMixT; phCnt_ = 0; }
        phWas_ = phOn;

        const float chInc = p.chSpeed / sr_, chSpread = p.chSpread * 0.5f;
        const float chBase = 0.012f * sr_, chExc = p.chDepth * 0.007f * sr_;
        if (chOn && !chWas_) { chL_.reset(); chR_.reset(); chMix_ = p.chMix; }
        chWas_ = chOn;

        float dlTarget = 0.0f, shortL = 0.0f, shortR = 0.0f, cross = 0.0f, fb = 0.0f, resoAmt = 0.0f;
        if (dlOn)
        {
            const float maxT = (float)dlL_.maxDelay() - 2.0f;
            dlTarget = p.dlSync ? beatsToSamples(divisionBeats(p.dlDiv), bpm, sr_) : msToSamples(p.dlTimeMs, sr_);
            dlTarget = clamp(dlTarget, 2.0f, maxT);
            shortL = p.dlRatio < 0.0f ? -p.dlRatio : 0.0f; shortR = p.dlRatio > 0.0f ? p.dlRatio : 0.0f;
            cross = p.dlWidth;
            fb = clamp(p.dlFb, 0.0f, 0.92f);
            resoAmt = p.dlReso * 0.3f;
            hpA_ = 1.0f - std::exp(-2.0f * kPi * p.dlHpf / sr_);
            lpA_ = 1.0f - std::exp(-2.0f * kPi * p.dlDamp / sr_);
            if (p.dlResoF != resoKey_)
            {
                resoKey_ = p.dlResoF;
                const BiquadCoeffs c = BiquadCoeffs::bandpass(sr_, p.dlResoF, 3.0f);
                resoBq_[0].setCoeffs(c); resoBq_[1].setCoeffs(c);
            }
            if (!dlWas_) { dlL_.reset(); dlR_.reset(); hpS_[0] = hpS_[1] = lpS_[0] = lpS_[1] = 0.0f; dlT_ = dlTarget; dlMix_ = p.dlMix; }
        }
        dlWas_ = dlOn;

        // flanger
        const float flInc = p.flRate / sr_, flSpread = p.flSpread * 0.5f;
        const float flBase = clamp(p.flDelayMs, 0.1f, 10.0f) * 0.001f * sr_, flDepth = clamp(p.flDepth, 0.0f, 1.0f) * 0.9f;
        const float flFb = clamp(p.flFb, -0.95f, 0.95f);
        if (flOn && !flWas_) { flL_.reset(); flR_.reset(); flZ_[0] = flZ_[1] = 0.0f; flMix_ = p.flMix; }
        flWas_ = flOn;

        // reverb
        static const float kTypeScale[4] = {0.42f, 1.0f, 0.68f, 1.2f};
        static const float kShimRatio[4] = {2.0f, 1.5f, 3.0f, 4.0f};
        float rvG[kRvLines] = {0}, rvDa = 0.5f, rvScale = 1.0f, rvPre = 0.0f, rvShim = 0.0f, rvShR = 2.0f, rvDiff = 0.5f;
        if (rvOn)
        {
            const int ty = clamp(p.rvType, 0, 3);
            rvScale = kTypeScale[ty] * (0.5f + clamp(p.rvSize, 0.0f, 1.0f));
            const float t60 = clamp(p.rvDecay, 0.1f, 30.0f);
            for (int i = 0; i < kRvLines; ++i)
            {
                rvCur_[i] = std::min((float)rvLen_[i] - 2.0f, kRvBase[i] * (sr_ / 44100.0f) * rvScale);
                rvG[i] = std::pow(10.0f, -3.0f * rvCur_[i] / (sr_ * t60));
            }
            rvDa = 1.0f - std::exp(-2.0f * kPi * clamp(p.rvDamp, 500.0f, 18000.0f) / sr_);
            rvPre = clamp(p.rvPreMs, 0.0f, 250.0f) * 0.001f * sr_;
            rvShim = (ty == 3) ? clamp(p.rvShim, 0.0f, 1.0f) : 0.0f;
            rvShR = kShimRatio[clamp(p.rvShimPitch, 0, 3)];
            rvDiff = ty == 2 ? 0.7f : (ty == 0 ? 0.55f : 0.62f);
            if (!rvWas_) { for (int i = 0; i < kRvLines; ++i) { rvLine_[i].reset(); rvLp_[i] = 0.0f; } rvPre_.reset(); shim_.reset(); shOut_ = 0.0f; rvMix_ = p.rvMix; }
        }
        rvWas_ = rvOn;

        for (int i = 0; i < n; ++i)
        {
            float l = L[i], r = R[i];

            if (eqOn)
            {
                eqOut_ += (eqOutT_ - eqOut_) * 0.002f;
                l = eqHi_[0].process(eqMid_[0].process(eqLo_[0].process(l))) * eqOut_;
                r = eqHi_[1].process(eqMid_[1].process(eqLo_[1].process(r))) * eqOut_;
            }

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

            if (flOn)
            {
                flPh_ = wrapPhase(flPh_ + flInc);
                const float dL = flBase * (1.0f + flDepth * fastSin01(flPh_));
                const float dR = flBase * (1.0f + flDepth * fastSin01(flPh_ + flSpread));
                const float wL = flL_.readLinear(dL), wR = flR_.readLinear(dR);
                flL_.write(fastTanh(l + flFb * flZ_[0])); flR_.write(fastTanh(r + flFb * flZ_[1]));
                flZ_[0] = flushDenormal(wL); flZ_[1] = flushDenormal(wR);
                flMix_ += (p.flMix - flMix_) * 0.002f;
                const float nrm = 1.0f / (1.0f + 0.5f * flMix_);
                l = (l + wL * flMix_) * nrm; r = (r + wR * flMix_) * nrm;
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

            if (dlOn)
            {
                dlT_ += (dlTarget - dlT_) * 0.0008f;
                const float dL = dlL_.readLinear(dlT_ * (1.0f - shortL));
                const float dR = dlR_.readLinear(dlT_ * (1.0f - shortR));
                const float fl = loopFilter(0, dL * (1.0f - cross) + dR * cross, resoAmt);
                const float fr = loopFilter(1, dR * (1.0f - cross) + dL * cross, resoAmt);
                dlL_.write(l + fb * fl);
                dlR_.write(r * (1.0f - cross) + fb * fr);
                dlMix_ += (p.dlMix - dlMix_) * 0.002f;
                l += (dL - l) * dlMix_;
                r += (dR - r) * dlMix_;
            }
            if (rvOn)
            {
                // pre-delay -> 4 allpass diffusers -> 8-line FDN (Hadamard) with damping; shimmer feeds the +N st tail back in.
                rvPre_.write((l + r) * 0.5f);
                float x = rvPre_.readLinear(std::max(1.0f, rvPre));
                for (int a = 0; a < 4; ++a)
                {
                    float* b = apBuf_[a].data(); int& pos = apPos_[a];
                    const float z = b[pos];
                    const float y = z - rvDiff * x;
                    b[pos] = x + rvDiff * y;
                    if (++pos >= apLen_[a]) pos = 0;
                    x = y;
                }
                rvPh_ = wrapPhase(rvPh_ + 0.31f / sr_);
                const float m1 = fastSin01(rvPh_), m2 = fastSin01(rvPh_ + 0.33f);
                float d[kRvLines];
                for (int k = 0; k < kRvLines; ++k)
                {
                    const float md = ((k & 1) ? m1 : m2) * (k & 2 ? -5.0f : 5.0f);
                    float v = rvLine_[k].readLinear(rvCur_[k] + md);
                    rvLp_[k] = flushDenormal(rvLp_[k] + rvDa * (v - rvLp_[k]));
                    d[k] = rvLp_[k] * rvG[k];
                }
                // wet tap before the feedback matrix
                float wl = (d[0] - d[2] + d[4] - d[6]) * 0.5f, wr = (d[1] - d[3] + d[5] - d[7]) * 0.5f;
                float inj = x;
                if (rvShim > 0.0f)
                {
                    const float mono = (wl + wr) * 0.5f;
                    shim_.write(mono);
                    shP_ += (1.0f - rvShR) / (float)shimWin_;
                    shP_ -= std::floor(shP_);
                    float p2 = shP_ + 0.5f; p2 -= std::floor(p2);
                    const float s1 = std::sin(kPi * shP_), s2 = std::sin(kPi * p2);
                    shOut_ = shim_.readLinear(shP_ * (float)shimWin_ + 1.0f) * s1 * s1 + shim_.readLinear(p2 * (float)shimWin_ + 1.0f) * s2 * s2;
                    shOut_ = flushDenormal(shOut_);
                    inj += fastTanh(shOut_ * rvShim * 1.1f);
                }
                // 8x8 Hadamard (fast Walsh) scaled 1/sqrt(8)
                float h[kRvLines];
                for (int k = 0; k < 8; k += 2) { h[k] = d[k] + d[k + 1]; h[k + 1] = d[k] - d[k + 1]; }
                float g2[8];
                for (int k = 0; k < 8; k += 4) { g2[k] = h[k] + h[k + 2]; g2[k + 1] = h[k + 1] + h[k + 3]; g2[k + 2] = h[k] - h[k + 2]; g2[k + 3] = h[k + 1] - h[k + 3]; }
                for (int k = 0; k < 4; ++k) { h[k] = g2[k] + g2[k + 4]; h[k + 4] = g2[k] - g2[k + 4]; }
                static const float kInjSign[kRvLines] = {1, -1, 1, 1, -1, 1, -1, -1};
                for (int k = 0; k < kRvLines; ++k) rvLine_[k].write(fastTanh(h[k] * 0.35355339f + inj * 0.35f * kInjSign[k]));
                rvMix_ += (p.rvMix - rvMix_) * 0.002f;
                const float wetGain = 2.2f;
                l += (wl * wetGain - l) * rvMix_;
                r += (wr * wetGain - r) * rvMix_;
            }
            L[i] = softClip(l); R[i] = softClip(r);
        }
    }

private:
    float loopFilter(int ch, float x, float resoAmt)
    {
        using namespace mpc::dsp;
        hpS_[ch] = flushDenormal(hpS_[ch] + hpA_ * (x - hpS_[ch]));
        const float h = x - hpS_[ch];
        lpS_[ch] = flushDenormal(lpS_[ch] + lpA_ * (h - lpS_[ch]));
        float y = lpS_[ch];
        if (resoAmt > 0.0f) y += resoAmt * resoBq_[ch].process(h);
        return fastTanh(y);
    }

    using Biquad = mpc::dsp::Biquad;
    using BiquadCoeffs = mpc::dsp::BiquadCoeffs;
    using DelayLine = mpc::dsp::DelayLine;

    static constexpr int kRvLines = 8;
    inline static const int kRvBase[kRvLines] = {1087, 1283, 1481, 1627, 1823, 2017, 2237, 2459};
    inline static const int kApBase[4] = {142, 107, 379, 277};

    float sr_ = 44100.0f;
    DelayLine flL_, flR_, rvLine_[kRvLines], rvPre_, shim_;
    float flPh_ = 0.0f, flZ_[2] = {0, 0}, flMix_ = 0.5f;
    int rvLen_[kRvLines] = {0};
    float rvCur_[kRvLines] = {0}, rvLp_[kRvLines] = {0}, rvPh_ = 0.0f, rvMix_ = 0.3f, shP_ = 0.0f, shOut_ = 0.0f;
    std::vector<float> apBuf_[4]; int apLen_[4] = {1, 1, 1, 1}, apPos_[4] = {0, 0, 0, 0};
    int shimWin_ = 2800;
    bool flWas_ = false, rvWas_ = false;
    Biquad eqLo_[2], eqMid_[2], eqHi_[2];
    float eqKey_[7] = {-1, 0, 0, 0, 0, 0, 0};
    float eqOut_ = 1.0f, eqOutT_ = 1.0f;
    DelayLine chL_, chR_, dlL_, dlR_;
    float chPh_ = 0.0f, chPh2_ = 0.25f, chMix_ = 0.5f;
    float dlT_ = -1.0f, dlMix_ = 0.3f, hpA_ = 0.01f, lpA_ = 0.5f, hpS_[2] = {0, 0}, lpS_[2] = {0, 0}, resoKey_ = -1.0f;
    Biquad resoBq_[2];
    bool eqWas_ = false, phWas_ = false, chWas_ = false, dlWas_ = false;
    float phZ_[2][12] = {{0}}, phFbS_[2] = {0, 0}, phA_[2] = {0, 0}, phPh_ = 0.0f, phMix_ = 0.5f;
    int phCnt_ = 0;
};

} // namespace big

#endif
