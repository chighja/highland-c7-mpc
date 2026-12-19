// Highland C7: a tonewheel organ for the Akai MPC, by BIG1990.
// Nine drawbars on 91 shared tonewheels, percussion, key click, scanner vibrato and chorus, amp drive, a rotary
// speaker, EQ, delay and reverb, 45 presets. The engine is in organ_engine.h; this file is the MPC plugin around it.
//
// SPDX-License-Identifier: MIT
#include "mpc_plugin.h"
#include <cmath>
#include <cstring>
#include "organ_engine.h"
#include "fx_chain.h"
#include "big_modfx.h"   // BusLimiter
#include "nam_amp.h"

using mpc::floatParam; using mpc::choiceParam; using mpc::boolParam; using mpc::logParam; using mpc::intParam;

#include "params.inc"   // HC7_ADD_PARAMS and the HcParam indices (host parameter order is permanent)

namespace {

class HighlandC7 : public mpc::Plugin
{
public:
    static mpc::PluginInfo makeInfo()
    {
        mpc::PluginInfo i;
        i.name = "Highland C7";
        i.vendor = "BIG1990";
        i.uniqueId = MPC_FOURCC('H','C','7','o');
        i.version = 1600;
        i.isInstrument = true;
        i.numInputs = 0;
        i.numOutputs = 2;
        return i;
    }

    HighlandC7() : mpc::Plugin(makeInfo())
    {
        HC7_ADD_PARAMS
        amp_.setSkinParams(kAmpModel, kAmpCab);
        #include "presets.inc"
    }

    void prepare(double sr, int) override
    {
        organ_.prepare(sr); rot_.prepare(sr); fx_.prepare(sr); lim_.prepare(sr, 0.9f);
        amp_.prepare(sr, 64, getInt(kAmpModel), 0   /* A2 Lite only */, getInt(kAmpCab)); ampMix_ = getBool(kAmpOn) ? 1.0f : 0.0f;
        sr_ = sr; wheelZone_ = -1; expr_ = 1.0f; volS_ = -1.0f; glInit_ = false; gliding_ = false;
    }
    // The amp model and cab are saved by file name, so adding files to the folders does not change a saved choice.
    void saveExtraState(std::vector<uint8_t>& out) override
    {
        const std::string s = "M=" + amp_.modelFile(getInt(kAmpModel)) + "\nC=" + amp_.cabFile(getInt(kAmpCab)) + "\n";
        out.insert(out.end(), s.begin(), s.end());
    }
    void loadExtraState(const uint8_t* data, size_t size) override
    {
        const std::string s((const char*)data, size);
        const size_t m = s.find("M="), c = s.find("\nC="); if (m != 0 || c == std::string::npos) return;
        const std::string mf = s.substr(2, c - 2); std::string cf = s.substr(c + 3); while (!cf.empty() && (cf.back() == '\n' || cf.back() == '\r')) cf.pop_back();
        const int mi = amp_.findModel(mf), ci = amp_.findCab(cf);
        if (mi >= 0) set(kAmpModel, (float)mi);
        if (ci >= 0) set(kAmpCab, (float)ci);
    }
    void reset() override
    {
        // The framework resets after a preset change. Skip that so held notes and effect tails keep sounding while the settings glide.
        if (glInit_ && currentProgram() != lastProg_) return;
        organ_.reset(); voice_.reset(); clar_.reset(); amp_.reset(); rot_.reset(); fx_.reset(); lim_.reset();
    }

    // output level trim so this plugin sits level with the rest of the BIG1990 set (-3.6 dB)

    float levelTrim() const override { return 0.6060f; }

    void process(mpc::ProcessContext& ctx) override
    {
        const int N = ctx.numFrames;
        float* o0 = ctx.outputs[0];
        float* o1 = ctx.numOutputs > 1 ? ctx.outputs[1] : ctx.outputs[0];
        if (N > kMax) { std::memset(o0, 0, sizeof(float) * (size_t)N); if (o1 != o0) std::memset(o1, 0, sizeof(float) * (size_t)N); return; }

        updateGlide(N);
        hc7::OrganParams op;
        for (int d = 0; d < 9; ++d) op.draw[d] = eff_[gDb + d];
        op.set = getInt(kWheelSet); op.click = eff_[gClick] * 0.01f; op.leak = eff_[gLeak] * 0.01f; op.drift = eff_[gDrift] * 0.01f;
        op.tuneCents = eff_[gTune]; op.bendCents = bend_ * 200.0f; op.vibOn = getBool(kVibOn); op.vibType = getInt(kVibType); op.vibRate = eff_[gVibRate];
        op.percOn = getBool(kPercOn); op.percHarm = getInt(kPercHarm); op.percDecay = getInt(kPercDecay); op.percNormal = getInt(kPercVol) == 1;
        op.drive = eff_[gDrive] * 0.01f * eff_[gDriveOn];

        hc7::RotaryParams rp;
        { static const int eng[3] = {1, 0, 2}; rp.speed = eng[std::max(0, std::min(2, getInt(kRotSpeed)))]; }   // Slow, Stop, Fast
        rp.slowHz = eff_[gRotSlow]; rp.fastHz = eff_[gRotFast]; rp.ramp = eff_[gRotRamp];
        rp.horn = eff_[gRotHorn] * 0.01f; rp.drum = eff_[gRotDrum] * 0.01f; rp.spread = eff_[gRotSpread] * 0.01f;
        rp.balance = eff_[gRotBal] * 0.01f; rp.mix = eff_[gRotMix] * 0.01f;
        const bool rotOn = getBool(kRotOn);

        big::FxParams fp;
        fp.eqOn = true; fp.eqLowF = 180.0f; fp.eqLowG = eff_[gEqLow]; fp.eqMidF = 900.0f; fp.eqMidQ = 0.8f; fp.eqMidG = eff_[gEqMid];
        fp.eqHighF = 4500.0f; fp.eqHighG = eff_[gEqHigh];
        fp.dlOn = eff_[gDlOn] > 0.001f; fp.dlTimeMs = get(kFxDlTime); fp.dlFb = eff_[gDlFb] * 0.01f; fp.dlMix = eff_[gDlMix] * 0.01f * eff_[gDlOn];
        fp.rvOn = eff_[gRvOn] > 0.001f; fp.rvType = getInt(kFxRvType); fp.rvSize = get(kFxRvSize) * 0.01f;
        fp.rvDecay = get(kFxRvDecay); fp.rvMix = eff_[gRvMix] * 0.01f * eff_[gRvOn];

        voice_.set(get(kVoicing) * 0.01f, (float)sr_);
        clar_.set(get(kClarity) * 0.01f, (float)sr_);
        const float ampTarget = getBool(kAmpOn) ? 1.0f : 0.0f, ampIn = std::pow(10.0f, get(kAmpIn) / 20.0f), ampOut = std::pow(10.0f, get(kAmpOut) / 20.0f);
        const float vol = eff_[gVol] * 0.01f;
        const float gain = vol * vol * 5.0f;

        int pos = 0, ev = 0;
        while (pos < N)
        {
            int n = std::min(64, N - pos);
            while (ev < ctx.numMidiEvents && ctx.midi[ev].sampleOffset <= pos) midi(ctx.midi[ev++]);
            if (ev < ctx.numMidiEvents) n = std::min(n, std::max(1, ctx.midi[ev].sampleOffset - pos));
            organ_.process(mono_, n, op);
            voice_.run(mono_, n);
            clar_.run(mono_, n);
            runAmp(n, ampTarget, ampIn, ampOut);
            if (rotOn) rot_.process(mono_, o0 + pos, o1 + pos, n, rp);
            else for (int i = 0; i < n; ++i) { o0[pos + i] = mono_[i]; o1[pos + i] = mono_[i]; }
            pos += n;
        }
        const float g = gain * expr_;
        for (int i = 0; i < N; ++i) { o0[i] *= g; o1[i] *= g; }
        if (ctx.numOutputs > 1) fx_.process(o0, o1, N, ctx.transport.tempoValid ? ctx.transport.bpm : 120.0, fp);
        for (int i = 0; i < N; ++i)
        {
            float l = o0[i], r = o1[i];
            lim_.process(l, r);
            l = std::fmax(-1.0f, std::fmin(1.0f, l)); r = std::fmax(-1.0f, std::fmin(1.0f, r));
            o0[i] = std::fabs(l) < 1e-20f ? 0.0f : l;
            if (ctx.numOutputs > 1) o1[i] = std::fabs(r) < 1e-20f ? 0.0f : r;
        }
    }

private:
    static constexpr int kMax = 8192;

    // NAM amp + cab between the voicing/clarity stage and the rotary speaker. Fades in and out; costs nothing while off.
    void runAmp(int n, float target, float inG, float outG)
    {
        const float rate = 1.0f - std::exp(-(float)n / (0.02f * (float)sr_));
        ampMix_ += (target - ampMix_) * rate;
        if (target == 0.0f && ampMix_ < 0.001f) { ampMix_ = 0.0f; return; }
        float dry[64], wet[64];
        for (int i = 0; i < n; ++i) { dry[i] = mono_[i]; wet[i] = mono_[i] * inG; }
        amp_.run(wet, n, getInt(kAmpModel), 0   /* A2 Lite only */, getInt(kAmpCab), true);
        for (int i = 0; i < n; ++i)
        {
            float w = wet[i] * outG * 0.18f;   // -15 dB trim, balanced between single notes and chords: the normalised NAM capture + cab measured +10 dB over the dry organ
            const float a = std::fabs(w); if (a > 0.9f) w = std::copysign(0.9f + 0.1f * std::tanh((a - 0.9f) * 10.0f), w);
            mono_[i] = dry[i] + (w - dry[i]) * ampMix_;
        }
    }
    namamp::NamAmp amp_; float ampMix_ = 0.0f;

    // Voicing: the organ's own output rolloff. Measured from B3 recordings: the response is flat to about 400 Hz, then falls like a
    // second-order low-pass near 950 Hz (about -4 dB at 1 kHz, -12 dB at 2 kHz, -25 dB at 4 kHz). Voicing 100% = that curve; 0% = open.
    struct Voice
    {
        float b0 = 1, b1 = 0, b2 = 0, a1 = 0, a2 = 0, z1 = 0, z2 = 0, last = -1.0f;
        void set(float v, float sr)
        {
            if (std::fabs(v - last) < 1e-4f) return; last = v;
            const float fc = std::min(0.45f * sr, 950.0f * std::pow(20000.0f / 950.0f, 1.0f - v)), w = 6.2831853f * fc / sr;
            const float cw = std::cos(w), al = std::sin(w) / (2.0f * 0.7071f), a0 = 1.0f + al;
            b0 = (1.0f - cw) * 0.5f / a0; b1 = (1.0f - cw) / a0; b2 = b0; a1 = -2.0f * cw / a0; a2 = (1.0f - al) / a0;
        }
        void run(float* x, int n)
        {
            for (int i = 0; i < n; ++i)
            {
                const float in = x[i], y = b0 * in + z1; z1 = b1 * in - a1 * y + z2; z2 = b2 * in - a2 * y;
                x[i] = std::fabs(y) < 1e-20f ? 0.0f : y;
            }
        }
        void reset() { z1 = z2 = 0; }
    } voice_;

    // Clarity: takes the low-mid build-up out of full registrations (peaking cut near 280 Hz) and opens the top (high shelf near
    // 2.8 kHz). 0% = neutral, 100% = -5 dB / +6 dB.
    struct Biq
    {
        float b0 = 1, b1 = 0, b2 = 0, a1 = 0, a2 = 0, z1 = 0, z2 = 0;
        void peak(float f, float q, float db, float sr)
        {
            const float A = std::pow(10.0f, db / 40.0f), w = 6.2831853f * f / sr, al = std::sin(w) / (2.0f * q), cw = std::cos(w), a0 = 1.0f + al / A;
            b0 = (1.0f + al * A) / a0; b1 = -2.0f * cw / a0; b2 = (1.0f - al * A) / a0; a1 = b1; a2 = (1.0f - al / A) / a0;
        }
        void hshelf(float f, float db, float sr)
        {
            const float A = std::pow(10.0f, db / 40.0f), w = 6.2831853f * f / sr, cw = std::cos(w), al = std::sin(w) / 2.0f * 1.41421356f, s = 2.0f * std::sqrt(A) * al;
            const float a0 = (A + 1) - (A - 1) * cw + s;
            b0 = A * ((A + 1) + (A - 1) * cw + s) / a0; b1 = -2 * A * ((A - 1) + (A + 1) * cw) / a0; b2 = A * ((A + 1) + (A - 1) * cw - s) / a0;
            a1 = 2 * ((A - 1) - (A + 1) * cw) / a0; a2 = ((A + 1) - (A - 1) * cw - s) / a0;
        }
        float run1(float in) { const float y = b0 * in + z1; z1 = b1 * in - a1 * y + z2; z2 = b2 * in - a2 * y; return y; }
    };
    struct Clarity
    {
        Biq lo, hi; float last = -1.0f;
        void set(float c, float sr)
        {
            if (std::fabs(c - last) < 1e-4f) return; last = c;
            lo.peak(280.0f, 0.8f, -5.0f * c, sr); hi.hshelf(2800.0f, 6.0f * c, sr);
        }
        void run(float* x, int n) { for (int i = 0; i < n; ++i) { const float y = hi.run1(lo.run1(x[i])); x[i] = std::fabs(y) < 1e-20f ? 0.0f : y; } }
        void reset() { lo.z1 = lo.z2 = hi.z1 = hi.z2 = 0; }
    } clar_;

    // ---- preset glide: when the program changes, the continuous settings ease from where they were to the new preset over
    // one second. Switches and choices (percussion, vibrato type, wheel set, rotary speed, delay time, reverb type ...) change at once.
    // Fade gates (Drive On, Delay On, Reverb On) fade the effect in or out instead of switching.
    enum GIdx { gDb = 0, gVol = 9, gClick, gLeak, gDrift, gTune, gVibRate, gDrive, gEqLow, gEqMid, gEqHigh, gRotSlow, gRotFast, gRotRamp,
                gRotHorn, gRotDrum, gRotSpread, gRotBal, gRotMix, gDlFb, gDlMix, gRvMix, gDriveOn, gDlOn, gRvOn, kNG };
    static constexpr float kGlideSeconds = 1.0f;

    void updateGlide(int N)
    {
        static const int src[kNG - 3] = {kDb16, kDb513, kDb8, kDb4, kDb223, kDb2, kDb135, kDb113, kDb1, kVolume, kClick, kLeak, kDrift, kTune,
            kVibRate, kDrive, kEqLow, kEqMid, kEqHigh, kRotSlow, kRotFast, kRotRamp, kRotHorn, kRotDrum, kRotSpread, kRotBal, kRotMix,
            kFxDlFb, kFxDlMix, kFxRvMix};
        float tgt[kNG];
        for (int i = 0; i < kNG - 3; ++i) tgt[i] = get(src[i]);
        tgt[gDriveOn] = getBool(kDriveOn) ? 1.0f : 0.0f; tgt[gDlOn] = getBool(kFxDlOn) ? 1.0f : 0.0f; tgt[gRvOn] = getBool(kFxRvOn) ? 1.0f : 0.0f;
        const int prog = currentProgram();
        if (!glInit_) { for (int i = 0; i < kNG; ++i) eff_[i] = tgt[i]; lastProg_ = prog; glInit_ = true; gliding_ = false; return; }
        if (prog != lastProg_) { lastProg_ = prog; for (int i = 0; i < kNG; ++i) from_[i] = eff_[i]; glT_ = 0; gliding_ = true; }
        if (!gliding_) { for (int i = 0; i < kNG; ++i) eff_[i] = tgt[i]; return; }
        glT_ += N;
        const float s = std::min(1.0f, (float)glT_ / (kGlideSeconds * (float)sr_)), e = s * s * (3.0f - 2.0f * s);
        for (int i = 0; i < kNG; ++i) eff_[i] = from_[i] + (tgt[i] - from_[i]) * e;
        if (s >= 1.0f) gliding_ = false;
    }
    float eff_[kNG] = {}, from_[kNG] = {};
    int lastProg_ = -1, glT_ = 0; bool glInit_ = false, gliding_ = false;

    void midi(const mpc::MidiEvent& e)
    {
        if (e.size < 2) return;
        const int d1 = e.data[1], d2 = e.size > 2 ? e.data[2] : 0;
        if ((e.data[0] & 0xF0) == 0xE0 && e.size > 2) { bend_ = std::max(-1.0f, std::min(1.0f, (float)((d2 << 7) | d1) / 8192.0f - 1.0f)); return; }   // pitch wheel: +-2 semitones
        if (e.isNoteOn()) organ_.noteOn(d1);
        else if (e.isNoteOff()) organ_.noteOff(d1);
        else if (e.isController())
        {
            if (d1 == 120 || d1 == 123) organ_.allOff();
            else if (d1 == 121) bend_ = 0.0f;                 // reset controllers: wheel back to centre
            else if (d1 == 64) organ_.setSustain(d2 >= 64);
            else if (d1 == 1) wheel(d2);                    // mod wheel: down = slow, middle = stop, up = fast
            else if (d1 == 11) expr_ = std::pow((float)d2 / 127.0f, 1.6f);   // expression pedal
            else if (d1 >= 12 && d1 <= 20) set(kDb16 + (d1 - 12), std::floor((float)d2 * 8.0f / 127.0f + 0.5f));   // CC 12-20 = drawbars 16' to 1'
        }
    }

    // Mod wheel zones with a little hysteresis so a wheel resting on a boundary does not flutter: 0-42 slow, 43-84 stop, 85-127 fast.
    void wheel(int v)
    {
        int z = wheelZone_ < 0 ? (v < 43 ? 0 : v < 85 ? 1 : 2) : wheelZone_;
        if (z == 0 && v >= 46) z = v >= 88 ? 2 : 1;
        else if (z == 1) { if (v <= 40) z = 0; else if (v >= 88) z = 2; }
        else if (z == 2 && v <= 82) z = v <= 40 ? 0 : 1;
        if (z != wheelZone_) { wheelZone_ = z; set(kRotSpeed, (float)z); notifyHostParameterChanged(kRotSpeed); }
    }

    hc7::Organ organ_; hc7::Rotary rot_; big::FxChain fx_; big::BusLimiter lim_;
    double sr_ = 44100.0; float bend_ = 0.0f; int wheelZone_ = -1; float expr_ = 1.0f, volS_ = -1.0f;
    float mono_[64];
};

}  // namespace

MPC_PLUGIN_ENTRY(HighlandC7)
