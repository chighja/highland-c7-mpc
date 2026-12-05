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
        i.version = 1100;
        i.isInstrument = true;
        i.numInputs = 0;
        i.numOutputs = 2;
        return i;
    }

    HighlandC7() : mpc::Plugin(makeInfo())
    {
        HC7_ADD_PARAMS
        #include "presets.inc"
    }

    void prepare(double sr, int) override
    {
        organ_.prepare(sr); rot_.prepare(sr); fx_.prepare(sr); lim_.prepare(sr, 0.9f);
        sr_ = sr; wheelZone_ = -1; expr_ = 1.0f; volS_ = -1.0f;
    }
    void reset() override { organ_.reset(); rot_.reset(); fx_.reset(); lim_.reset(); }

    void process(mpc::ProcessContext& ctx) override
    {
        const int N = ctx.numFrames;
        float* o0 = ctx.outputs[0];
        float* o1 = ctx.numOutputs > 1 ? ctx.outputs[1] : ctx.outputs[0];
        if (N > kMax) { std::memset(o0, 0, sizeof(float) * (size_t)N); if (o1 != o0) std::memset(o1, 0, sizeof(float) * (size_t)N); return; }

        hc7::OrganParams op;
        static const int dbIdx[9] = {kDb16, kDb513, kDb8, kDb4, kDb223, kDb2, kDb135, kDb113, kDb1};
        for (int d = 0; d < 9; ++d) op.draw[d] = getInt(dbIdx[d]);
        op.set = getInt(kWheelSet); op.click = get(kClick) * 0.01f; op.leak = get(kLeak) * 0.01f; op.drift = get(kDrift) * 0.01f;
        op.tuneCents = get(kTune); op.vibOn = getBool(kVibOn); op.vibType = getInt(kVibType); op.vibRate = get(kVibRate);
        op.percOn = getBool(kPercOn); op.percHarm = getInt(kPercHarm); op.percDecay = getInt(kPercDecay); op.percNormal = getInt(kPercVol) == 1;
        op.drive = getBool(kDriveOn) ? get(kDrive) * 0.01f : 0.0f;

        hc7::RotaryParams rp;
        { static const int eng[3] = {1, 0, 2}; rp.speed = eng[std::max(0, std::min(2, getInt(kRotSpeed)))]; }   // Slow, Stop, Fast
        rp.slowHz = get(kRotSlow); rp.fastHz = get(kRotFast); rp.ramp = get(kRotRamp);
        rp.horn = get(kRotHorn) * 0.01f; rp.drum = get(kRotDrum) * 0.01f; rp.spread = get(kRotSpread) * 0.01f;
        rp.balance = get(kRotBal) * 0.01f; rp.mix = get(kRotMix) * 0.01f;
        const bool rotOn = getBool(kRotOn);

        big::FxParams fp;
        fp.eqOn = true; fp.eqLowF = 180.0f; fp.eqLowG = get(kEqLow); fp.eqMidF = 900.0f; fp.eqMidQ = 0.8f; fp.eqMidG = get(kEqMid);
        fp.eqHighF = 4500.0f; fp.eqHighG = get(kEqHigh);
        fp.dlOn = getBool(kFxDlOn); fp.dlTimeMs = get(kFxDlTime); fp.dlFb = get(kFxDlFb) * 0.01f; fp.dlMix = get(kFxDlMix) * 0.01f;
        fp.rvOn = getBool(kFxRvOn); fp.rvType = getInt(kFxRvType); fp.rvSize = get(kFxRvSize) * 0.01f;
        fp.rvDecay = get(kFxRvDecay); fp.rvMix = get(kFxRvMix) * 0.01f;

        const float vol = get(kVolume) * 0.01f;
        const float gain = vol * vol * 5.0f;

        int pos = 0, ev = 0;
        while (pos < N)
        {
            int n = std::min(64, N - pos);
            while (ev < ctx.numMidiEvents && ctx.midi[ev].sampleOffset <= pos) midi(ctx.midi[ev++]);
            if (ev < ctx.numMidiEvents) n = std::min(n, std::max(1, ctx.midi[ev].sampleOffset - pos));
            organ_.process(mono_, n, op);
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
            o0[i] = std::fmax(-1.0f, std::fmin(1.0f, l));
            if (ctx.numOutputs > 1) o1[i] = std::fmax(-1.0f, std::fmin(1.0f, r));
        }
    }

private:
    static constexpr int kMax = 8192;

    void midi(const mpc::MidiEvent& e)
    {
        if (e.size < 2) return;
        const int d1 = e.data[1], d2 = e.size > 2 ? e.data[2] : 0;
        if (e.isNoteOn()) organ_.noteOn(d1);
        else if (e.isNoteOff()) organ_.noteOff(d1);
        else if (e.isController())
        {
            if (d1 == 120 || d1 == 123) organ_.allOff();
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
    double sr_ = 44100.0; int wheelZone_ = -1; float expr_ = 1.0f, volS_ = -1.0f;
    float mono_[64];
};

}  // namespace

MPC_PLUGIN_ENTRY(HighlandC7)
