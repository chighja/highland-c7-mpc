// rend <so> <out.raw> <note> <seconds> [idx=norm ...]   -> float32 mono(L) raw at 44100
#include "framework/mpc_vst2_abi.h"
#include <dlfcn.h>
#include <cstdio>
#include <cstdlib>
#include <cstring>
#include <vector>
static VstIntPtr host(AEffect*, VstInt32 op, VstInt32, VstIntPtr, void*, float) { return op == 1 ? 2400 : 0; }
int main(int argc, char** a)
{
    void* h = dlopen(a[1], RTLD_NOW); typedef AEffect* (*Main)(audioMasterCallback);
    Main m = (Main)dlsym(h, "VSTPluginMain"); if (!m) m = (Main)dlsym(h, "main");
    AEffect* e = m(host);
    e->dispatcher(e, effOpen, 0, 0, 0, 0); e->dispatcher(e, effSetSampleRate, 0, 0, 0, 44100); e->dispatcher(e, effSetBlockSize, 0, 128, 0, 0); e->dispatcher(e, effMainsChanged, 0, 1, 0, 0);
    int note = atoi(a[3]); double secs = atof(a[4]);
    for (int i = 5; i < argc; ++i) { int idx; float v; if (sscanf(a[i], "%d=%f", &idx, &v) == 2) e->setParameter(e, idx, v); }
    std::vector<float> L(128), R(128); float* out[2] = {L.data(), R.data()};
    VstMidiEvent me; memset(&me, 0, sizeof me); me.type = kVstMidiType; me.byteSize = sizeof me; me.midiData[0] = (char)0x90; me.midiData[1] = (char)note; me.midiData[2] = 100;
    struct { VstInt32 n; VstIntPtr r; VstEvent* ev[1]; } evs = {1, 0, {(VstEvent*)&me}};
    FILE* f = fopen(a[2], "wb");
    int blocks = (int)(secs * 44100 / 128);
    for (int b = 0; b < blocks; ++b)
    {
        if (b == 0) e->dispatcher(e, effProcessEvents, 0, 0, &evs, 0);
        e->processReplacing(e, nullptr, out, 128);
        fwrite(L.data(), 4, 128, f);
    }
    fclose(f);
}
