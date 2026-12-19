// NamAmp: a mono Neural Amp Modeler stage (model + cab IR) for use inside a plugin. BIG1990, MIT.
// NeuralAmpModelerCore (c) Steven Atkinson, MIT. Models: Content/Models/*.nam, cabs: Content/IRs/*.wav.
// Loading and swapping happen on a worker thread; the audio thread only fades and swaps pointers.
#pragma once
#include "mpc_plugin.h"
#include "mpc_resources.h"
#include <atomic>
#include <algorithm>
#include <chrono>
#include <cmath>
#include <cstdio>
#include <cstring>
#include <filesystem>
#include <memory>
#include <string>
#include <thread>
#include <vector>
#include "nam/dsp.h"
#include "nam/get_dsp.h"
#include "nam/slimmable.h"

namespace namamp {

constexpr int kMaxSlots = 128;
constexpr double kTargetLoudness = -18.0;

struct Entry { std::string file, path; };

// Files with the given extension from several folders (the plugin's Content/ folder first, then the drive's shared folders),
// sorted by file name. A name found in more than one folder is listed once (first folder wins).
inline std::vector<Entry> scanFolders(const std::vector<std::string>& dirs, const char* ext)
{
    std::vector<Entry> out;
    for (const std::string& dir : dirs)
    {
        try
        {
            for (const auto& e : std::filesystem::directory_iterator(dir))
            {
                if (!e.is_regular_file()) continue;
                std::string n = e.path().filename().string(), lower = n;
                for (char& c : lower) c = (char)std::tolower((unsigned char)c);
                const size_t el = std::strlen(ext);
                if (lower.size() > el && lower.compare(lower.size() - el, el, ext) == 0 && n[0] != '.')
                {
                    bool dup = false; for (auto& o : out) if (o.file == n) dup = true;
                    if (!dup) out.push_back({n, e.path().string()});
                }
            }
        }
        catch (...) {}
    }
    std::sort(out.begin(), out.end(), [](const Entry& a, const Entry& b) { return a.file < b.file; });
    if ((int)out.size() > kMaxSlots) out.resize(kMaxSlots);
    return out;
}

// "<drive>/NAM Models" and "<drive>/Cab IRs": the plugin folder is <drive>/VST2 Plugins/<plugin folder>.
// The Content folder of the sibling "Martian AmpHunter" plugin: it carries the shared amp and cab library.
inline std::string libraryFolder(const char* sub)
{
    try { return (std::filesystem::path(mpc::pluginFolder()).parent_path() / "BIG1990 - VST - Martian AmpHunter" / "Content" / sub).string(); } catch (...) { return std::string(); }
}

inline std::string driveFolder(const char* name, int up)
{
    try { std::filesystem::path p(mpc::pluginFolder()); for (int i = 0; i < up; ++i) p = p.parent_path(); return (p / name).string(); } catch (...) { return std::string(); }
}
inline std::string stem(const std::string& f, size_t maxLen)
{
    std::string s = f.substr(0, f.find_last_of('.'));
    if (s.size() > maxLen) s.resize(maxLen);
    return s;
}

struct Resampler
{
    static constexpr int T = 32, P = 128;
    std::vector<float> table, buf;
    int len = 0; double pos = 0, step = 1; bool active = false;
    void init(double inRate, double outRate, int maxIn)
    {
        const double pi = 3.14159265358979;
        active = std::fabs(inRate / outRate - 1.0) > 0.002; step = inRate / outRate;
        table.assign((P + 1) * T, 0.f);
        const double fc = 0.94 * std::min(1.0, outRate / inRate);
        for (int p = 0; p <= P; ++p)
        {
            const double frac = (double)p / P; double sum = 0;
            for (int k = 0; k < T; ++k)
            {
                const double x = (k - (T / 2 - 1)) - frac, a = x * fc * pi, s = std::fabs(a) < 1e-9 ? 1.0 : std::sin(a) / a, u = x / (T / 2);
                const double w = std::fabs(u) >= 1 ? 0 : 0.35875 + 0.48829 * std::cos(pi * u) + 0.14128 * std::cos(2 * pi * u) + 0.01168 * std::cos(3 * pi * u);
                const double v = fc * s * w; table[p * T + k] = (float)v; sum += v;
            }
            for (int k = 0; k < T; ++k) table[p * T + k] = (float)(table[p * T + k] / sum);
        }
        buf.assign(T + maxIn + 8, 0.f); len = T; pos = T / 2;
    }
    void clear() { std::fill(buf.begin(), buf.end(), 0.f); len = T; pos = T / 2; }
    int process(const float* in, int n, float* out, int maxOut)
    {
        if ((size_t)(len + n) > buf.size()) n = (int)buf.size() - len;
        std::memcpy(&buf[len], in, sizeof(float) * n); len += n;
        int produced = 0;
        while (produced < maxOut)
        {
            const int i = (int)pos;
            if (i + T / 2 >= len) break;
            const double fr = (pos - i) * P; const int p0 = (int)fr; const float a = (float)(fr - p0);
            const float* c0 = &table[p0 * T]; const float* c1 = c0 + T; const float* x = &buf[i - T / 2 + 1];
            float s0 = 0, s1 = 0;
            for (int k = 0; k < T; ++k) { s0 += c0[k] * x[k]; s1 += c1[k] * x[k]; }
            out[produced++] = s0 + (s1 - s0) * a; pos += step;
        }
        const int consumed = (int)pos - (T / 2 - 1);
        if (consumed > 0 && consumed <= len) { std::memmove(&buf[0], &buf[consumed], sizeof(float) * (len - consumed)); len -= consumed; pos -= consumed; }
        return produced;
    }
};

struct Slot
{
    std::unique_ptr<nam::DSP> dsp; double expectedRate = 48000; float normGain = 1.f; int key = -1;
};

inline std::unique_ptr<Slot> loadSlot(const std::string& path, double sr, int maxBlock, int quality, int key)
{
    try
    {
        auto s = std::make_unique<Slot>();
        nam::DspLoadOptions opt; opt.prewarm = false;
        s->dsp = nam::get_dsp(std::filesystem::path(path), opt);
        if (!s->dsp) return nullptr;
        if (auto* sl = dynamic_cast<nam::SlimmableModel*>(s->dsp.get())) sl->SetSlimmableSize(quality ? 1.0 : 0.0);
        s->dsp->Reset(sr, maxBlock);
        const double er = s->dsp->GetExpectedSampleRate();
        s->expectedRate = er > 0 ? er : 48000.0;
        if (s->dsp->HasLoudness()) s->normGain = (float)std::pow(10.0, (kTargetLoudness - s->dsp->GetLoudness()) / 20.0);
        s->key = key;
        return s;
    }
    catch (...) { return nullptr; }
}

class NamAmp
{
public:
    NamAmp()
    {
        models_ = scanFolders({mpc::contentPath("Models"), libraryFolder("Models"), driveFolder("NAM Models", 2), driveFolder("NAM Models", 1)}, ".nam");
        irs_    = scanFolders({mpc::contentPath("IRs"), libraryFolder("IRs"), driveFolder("Cab IRs", 2), driveFolder("Cab IRs", 1)}, ".wav");
    }
    ~NamAmp() { shutdown(); }

    // choice lists for the host parameters (fixed at construction)
    std::vector<std::string> modelChoices() const { std::vector<std::string> c; for (auto& m : models_) c.push_back(stem(m.file, 28)); if (c.empty()) c.push_back("(no models)"); return c; }
    std::vector<std::string> cabChoices() const { std::vector<std::string> c{"Off"}; for (auto& m : irs_) c.push_back(stem(m.file, 28)); return c; }
    // file names, for saving a choice by name (so adding files does not shift a saved choice)
    std::string modelFile(int i) const { return (i >= 0 && i < (int)models_.size()) ? models_[i].file : std::string(); }
    std::string cabFile(int choice) const { return (choice >= 1 && choice <= (int)irs_.size()) ? irs_[choice - 1].file : std::string(); }
    int findModel(const std::string& f) const { for (size_t i = 0; i < models_.size(); ++i) if (models_[i].file == f) return (int)i; return -1; }
    int findCab(const std::string& f) const { if (f.empty()) return 0; for (size_t i = 0; i < irs_.size(); ++i) if (irs_[i].file == f) return (int)i + 1; return -1; }

    // The MPC shows the names of a stepped list (and its drop-down menu) from "replacementStrings" in Plugin Skins/TUI.json. This keeps
    // those two lists in step with the files found, by rewriting that text inside the plugin's own folder. A restart of the MPC app
    // makes the new lists show. Not realtime: called from a worker thread.
    void syncSkin(int modelParam, int cabParam) const
    {
        const std::string path = mpc::pluginFolder() + "/Plugin Skins/TUI.json";
        std::string t;
        { FILE* f = std::fopen(path.c_str(), "rb"); if (!f) return; char b[65536]; size_t n; while ((n = std::fread(b, 1, sizeof b, f)) > 0) t.append(b, n); std::fclose(f); }
        bool changed = false;
        changed |= patchList(t, modelParam, modelChoices());
        changed |= patchList(t, cabParam, cabChoices());
        if (!changed) return;
        const std::string tmp = path + ".tmp";
        FILE* f = std::fopen(tmp.c_str(), "wb"); if (!f) return;
        const bool ok = std::fwrite(t.data(), 1, t.size(), f) == t.size(); std::fclose(f);
        if (ok) std::rename(tmp.c_str(), path.c_str()); else std::remove(tmp.c_str());
    }
    int numModels() const { return (int)models_.size(); }
    int numCabs() const { return (int)irs_.size(); }
    int defaultCab() const
    {
        for (size_t i = 0; i < irs_.size(); ++i) if (irs_[i].file.rfind("Marshall 4x12", 0) == 0) return (int)i + 1;
        return irs_.empty() ? 0 : 1;
    }
    int defaultModel() const {
        for (size_t i = 0; i < models_.size(); ++i) if (models_[i].file.rfind("JCM800 Crunch 1", 0) == 0) return (int)i; for (size_t i = 0; i < models_.size(); ++i) if (models_[i].file.rfind("A2", 0) == 0) return (int)i; return 0; }

    // host parameter indices of the Model and Cab choices, so the skin's name lists can be kept in step (see syncSkin)
    void setSkinParams(int modelParam, int cabParam) { skinModel_ = modelParam; skinCab_ = cabParam; }

    // maxBlock = the largest n later passed to run(). Loads the current model and cab (slow: not on the audio thread).
    void prepare(double sr, int maxBlock, int modelIdx, int quality, int cabIdx)
    {
        shutdown();
        sr_ = sr; maxBlock_ = std::max(8, maxBlock); modelMax_ = (int)std::ceil(maxBlock_ * 48000.0 / sr_) + 64;
        mono_.assign(maxBlock_, 0.f); wet_.assign(modelMax_, 0.f); up_.assign(modelMax_, 0.f); back_.assign(modelMax_, 0.f);
        dIn_.assign(modelMax_, 0.0); dOut_.assign(modelMax_, 0.0); fifo_.assign(modelMax_ * 4 + maxBlock_, 0.f);
        dIn2_.assign(maxBlock_, 0.0); dOut2_.assign(maxBlock_, 0.0);
        reqModel_ = modelIdx; reqQual_ = quality; reqCab_ = cabIdx;
        modelIdx = clampIdx(modelIdx, (int)models_.size());
        if (!models_.empty()) model_ = loadSlot(modelPath(modelIdx), sr_, modelMax_, quality, keyOf(modelIdx, quality));
        if (cabIdx > 0 && cabIdx <= (int)irs_.size()) ir_ = loadSlot(irPath(cabIdx), sr_, maxBlock_, 0, cabIdx);
        setupResamplers(); reset();
        stop_ = false; worker_ = std::thread([this] { workerLoop(); });
    }
    void reset() { dcX_ = dcY_ = 0; upR_.clear(); downR_.clear(); fifoR_ = fifoW_ = fifoN_ = 0; for (int i = 0; i < 8; ++i) pushFifo(0.f); fadeState_ = 0; }

    // in place, mono, n <= maxBlock. Output is the amp + cab at the same level scale as a normalised capture (-18 dB reference).
    typedef void (*PreCabHook)(void* ctx, float* mono, int n);
    // hook (optional): called on the amp's output just before the cab IR, for effects placed in an FX loop
    void run(float* x, int n, int modelIdx, int quality, int cabIdx, bool normalize, PreCabHook hook = nullptr, void* hookCtx = nullptr)
    {
        reqModel_.store(modelIdx, std::memory_order_relaxed); reqQual_.store(quality, std::memory_order_relaxed); reqCab_.store(cabIdx, std::memory_order_relaxed);
        Slot* pm = pendModel_.load(std::memory_order_acquire);
        if (fadeState_ == 0 && pm && !retModel_.load()) fadeState_ = 1;
        float f0 = 1.f, f1 = 1.f; bool doSwap = false;
        if (fadeState_ == 1) { f0 = 1.f; f1 = 0.f; doSwap = true; } else if (fadeState_ == 2) { f0 = 0.f; f1 = 1.f; }

        if (model_ && model_->dsp)
        {
            const float* src = x; int m = n;
            if (upR_.active) { m = upR_.process(src, n, up_.data(), modelMax_); src = up_.data(); }
            int done = 0;
            while (done < m)
            {
                const int c = std::min(m - done, modelMax_);
                for (int i = 0; i < c; ++i) dIn_[i] = (double)src[done + i];
                NAM_SAMPLE* ip[1] = {dIn_.data()}; NAM_SAMPLE* op[1] = {dOut_.data()};
                model_->dsp->process(ip, op, c);
                for (int i = 0; i < c; ++i) back_[done + i] = (float)dOut_[i];
                done += c;
            }
            if (downR_.active) { const int k = downR_.process(back_.data(), m, wet_.data(), modelMax_); for (int i = 0; i < k; ++i) pushFifo(wet_[i]); }
            else for (int i = 0; i < m; ++i) pushFifo(back_[i]);
        }
        else for (int i = 0; i < n; ++i) pushFifo(x[i]);

        const float ng = (normalize && model_) ? model_->normGain : 1.f;
        for (int i = 0; i < n; ++i)
        {
            float v = popFifo(); const float y = v - dcX_ + 0.995f * dcY_; dcX_ = v; dcY_ = y; mono_[i] = y * ng;
        }
        if (hook) hook(hookCtx, mono_.data(), n);
        if (ir_ && ir_->dsp)
        {
            for (int i = 0; i < n; ++i) dIn2_[i] = (double)mono_[i];
            NAM_SAMPLE* ip[1] = {dIn2_.data()}; NAM_SAMPLE* op[1] = {dOut2_.data()};
            ir_->dsp->process(ip, op, n);
            for (int i = 0; i < n; ++i) mono_[i] = (float)dOut2_[i];
        }
        for (int i = 0; i < n; ++i) x[i] = mono_[i] * (f0 + (f1 - f0) * ((float)(i + 1) / (float)n));

        if (doSwap)
        {
            if (Slot* nm = pendModel_.exchange(nullptr)) { retModel_.store(model_.release()); model_.reset(nm); setupResamplers(); }
            if (Slot* ni = pendIr_.exchange(nullptr)) { retIr_.store(ir_.release()); ir_.reset(ni); }
            fadeState_ = 2;
        }
        else if (fadeState_ == 2) fadeState_ = 0;
        if (fadeState_ == 0 && !pm)
        {
            Slot* ni = pendIr_.load(std::memory_order_acquire);
            if (ni && !retIr_.load()) { pendIr_.store(nullptr); retIr_.store(ir_.release()); ir_.reset(ni); }
        }
    }

private:
    static int clampIdx(int v, int n) { return n <= 0 ? 0 : std::max(0, std::min(v, n - 1)); }
    static int keyOf(int idx, int q) { return idx * 4 + q; }
    std::string modelPath(int i) const { return models_[i].path; }
    std::string irPath(int c) const { return irs_[c - 1].path; }
    static std::string jsonStr(const std::string& s) { std::string o = "\""; for (char c : s) { if (c == '"' || c == '\\') o += '\\'; if ((unsigned char)c >= 32) o += c; } return o + "\""; }
    // replaces the "value": [...] list of the replacementStrings entry for "Parameter <idx>"; true if the text changed
    static bool patchList(std::string& t, int idx, const std::vector<std::string>& names)
    {
        std::string list = "[";
        for (size_t i = 0; i < names.size(); ++i) list += (i ? ", " : "") + jsonStr(names[i]);
        list += "]";
        const size_t rs = t.find("\"replacementStrings\""); if (rs == std::string::npos) return false;
        const std::string key = "\"Parameter " + std::to_string(idx) + "\"";
        const size_t k = t.find(key, rs);
        const size_t arrEnd = t.find("\"tabs\"", rs);                 // replacementStrings ends before the tabs list
        if (k == std::string::npos || (arrEnd != std::string::npos && k > arrEnd)) return false;
        const size_t v = t.find("\"value\"", k); if (v == std::string::npos) return false;
        const size_t a = t.find('[', v), b = t.find(']', a); if (a == std::string::npos || b == std::string::npos) return false;
        if (t.compare(a, b - a + 1, list) == 0) return false;
        t.replace(a, b - a + 1, list); return true;
    }
    void pushFifo(float v) { if (fifoN_ < (int)fifo_.size()) { fifo_[fifoW_] = v; if (++fifoW_ >= (int)fifo_.size()) fifoW_ = 0; ++fifoN_; } }
    float popFifo() { if (fifoN_ <= 0) return 0.f; float v = fifo_[fifoR_]; if (++fifoR_ >= (int)fifo_.size()) fifoR_ = 0; --fifoN_; return v; }
    void setupResamplers()
    {
        const double mr = model_ ? model_->expectedRate : sr_;
        upR_.init(sr_, mr, maxBlock_); downR_.init(mr, sr_, modelMax_);
        fifoR_ = fifoW_ = fifoN_ = 0; for (int i = 0; i < 8; ++i) pushFifo(0.f);
    }
    void shutdown()
    {
        stop_ = true; if (worker_.joinable()) worker_.join();
        delete pendModel_.exchange(nullptr); delete pendIr_.exchange(nullptr); delete retModel_.exchange(nullptr); delete retIr_.exchange(nullptr);
        model_.reset(); ir_.reset(); lastTried_ = lastIrTried_ = -1;
    }
    void workerLoop()
    {
        static std::atomic_flag skinDone = ATOMIC_FLAG_INIT;
        if (skinModel_ >= 0 && !skinDone.test_and_set()) syncSkin(skinModel_, skinCab_);
        while (!stop_)
        {
            delete retModel_.exchange(nullptr); delete retIr_.exchange(nullptr);
            const int mi = clampIdx(reqModel_.load(), (int)models_.size()), q = reqQual_.load(), ci = reqCab_.load();
            if (!models_.empty() && !pendModel_.load())
            {
                const int cur = model_ ? model_->key : -1;
                if (keyOf(mi, q) != cur && keyOf(mi, q) != lastTried_)
                {
                    lastTried_ = keyOf(mi, q);
                    if (auto s = loadSlot(modelPath(mi), sr_, modelMax_, q, keyOf(mi, q))) pendModel_.store(s.release(), std::memory_order_release);
                }
            }
            if (!pendIr_.load())
            {
                const int cur = ir_ ? ir_->key : 0;
                if (ci != cur && ci != lastIrTried_)
                {
                    lastIrTried_ = ci;
                    if (ci == 0) pendIr_.store(new Slot(), std::memory_order_release);
                    else if (ci <= (int)irs_.size()) if (auto s = loadSlot(irPath(ci), sr_, maxBlock_, 0, ci)) pendIr_.store(s.release(), std::memory_order_release);
                }
            }
            if (model_ && keyOf(mi, q) == model_->key) lastTried_ = -1;
            if (ir_ ? ci == ir_->key : ci == 0) lastIrTried_ = -1;
            std::this_thread::sleep_for(std::chrono::milliseconds(15));
        }
    }

    std::vector<Entry> models_, irs_;
    double sr_ = 44100.0; int maxBlock_ = 64, modelMax_ = 128;
    std::unique_ptr<Slot> model_, ir_;
    std::atomic<Slot*> pendModel_{nullptr}, pendIr_{nullptr}, retModel_{nullptr}, retIr_{nullptr};
    std::thread worker_; std::atomic<bool> stop_{false};
    std::atomic<int> reqModel_{0}, reqQual_{1}, reqCab_{0};
    int lastTried_ = -1, lastIrTried_ = -1, skinModel_ = -1, skinCab_ = -1;
    Resampler upR_, downR_;
    std::vector<float> mono_, wet_, up_, back_, fifo_; std::vector<double> dIn_, dOut_, dIn2_, dOut2_;
    int fifoR_ = 0, fifoW_ = 0, fifoN_ = 0; float dcX_ = 0, dcY_ = 0; int fadeState_ = 0;
};

} // namespace namamp
