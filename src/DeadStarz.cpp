// DeadStarz.cpp - Dead Starz: a stereo pitch-shifting pad reverb insert effect for standalone MPCs, modelled on the
// Dark Star V3 pedal (filter, two pitch shifters inside the reverb, crush, lag, multiply, decay, spread), with every
// control on the pedal's own MIDI CC values.
//
// SPDX-License-Identifier: MIT
//
// The DSP lives in src/ds_engine.h, the parameter list and CC map in src/ds_params.h, the defaults / settings map /
// factory programs in src/ds_map.h (all shared with the tests). This file feeds the engine, runs the PRESETS button's
// three slots and the expression jack, and formats the values for the screen.
//
// Threads: built the MoodRing 0.1.3 way. Dead Starz never calls the host (the exception: a short report after a preset pick, see gc_preset_report.h), never writes its own parameters and starts
// no threads:
//   * the PRESETS LEDs are drawn by the skin straight from the Preset parameter;
//   * SAVE acts on any change of its parameter (each touch flips it), so nothing has to reset it;
//   * recalling a slot changes the sound, not the knobs: each stored value plays until its control is moved, then
//     the control takes over (updatePresetHold, audio thread only);
//   * prepare()/reset() can arrive on the UI thread while process() runs (host contract), so they only raise a flag
//     and the engine is reset at the start of the next block, on the audio thread.
//
// MIDI: the MPC gives effects no MIDI and drops plugin MIDI output (SDK host contract), so there is no MIDI code. The
// parameter values are the pedal's CC values; docs/CC-MAP.md shows how to drive the real pedal from an MPC MIDI track.

#include "mpc_plugin.h"
#include "gc_preset_report.h"   // the MPC's knobs follow a preset pick
#include "ds_engine.h"
#include "ds_map.h"
#include "ds_params.h"

#include <algorithm>
#include <atomic>
#include <cmath>
#include <cstdio>
#include <cstring>
#include <string>
#include <thread>   // std::this_thread::yield only: Dead Starz starts no threads
#include <vector>

using namespace ds;

class DeadStarz : public mpc::Plugin
{
public:
    DeadStarz() : mpc::Plugin(makeInfo())
    {
        using namespace mpc;
        auto knob = [&](const char* id, const char* name, int idx) { addParam(floatParam(id, name, 0.0f, 127.0f, kDef[idx], "", 0)); };
        auto tri = [&](const char* id, const char* name, std::vector<std::string> c, int idx) { addParam(choiceParam(id, name, std::move(c), (int)kDef[idx])); };
        auto sw = [&](const char* id, const char* name, int idx) { addParam(boolParam(id, name, kDef[idx] >= 0.5f)); };
        auto pulse = [&](const char* id, const char* name) { Param p = boolParam(id, name, false); p.automatable = false; addParam(p); };
        knob("volume", "Volume", kVolume);
        // face
        knob("filter", "Filter", kFilter);
        knob("pitch1", "Pitch 1", kPitch1);
        knob("pitch2", "Pitch 2", kPitch2);
        knob("crush", "Crush", kCrush);
        knob("lag", "Lag", kLag);
        knob("multiply", "Multiply", kMultiply);
        knob("decay", "Decay", kDecay);
        knob("mix", "Mix", kMix);
        knob("spread", "Spread", kSpread);
        sw("engage", "On", kEngage);
        sw("aux", "Aux", kAux);
        tri("preset", "Preset", { "Live", "1", "2", "3" }, kPreset);
        // hidden / gesture settings
        tri("auxfn", "Aux Function", { "Filter", "Hold", "Pitch" }, kAuxFn);
        tri("routing", "Routing", { "Mono", "Mono In Stereo Out", "Stereo" }, kRouting);
        sw("trails", "Trails", kTrails);
        knob("expr", "Expression", kExpression);
        tri("exptarget", "Exp Target", { "Off", "Filter", "Decay", "Mix", "Lag", "Crush", "Multiply", "Pitch" }, kExpTarget);
        knob("exptoe", "Exp Toe", kExpToe);
        addParam(intParam("midich", "MIDI Ch", 1, 16, 1));
        pulse("save", "Save");
        // BENT page: circuit bends on the reverb board. Plugin-only (no pedal CC); inert while Bend is down.
        knob("b_wobble", "Wobble", kBWobble);       // a finger on the tank's modulation: the tail warbles
        knob("b_dust", "Dust", kBDust);             // a dirty contact: hiss and pops in the tank
        knob("b_starve", "Starve", kBStarve);       // starved supply: fewer bits, sag, dull
        knob("b_leak", "Leak", kBLeak);             // output bodged back into the tank inputs
        knob("b_skip", "Skip", kBSkip);             // a stuck address line: the pre-delay jumps about
        knob("b_hum", "Hum", kBHum);                // body contact: mains hum in the wet
        tri("b_ram", "RAM", { "16 bit", "12 bit", "8 bit" }, kBRam);   // word size of the tank memory
        addParam(boolParam("b_bend", "Bend", false));                   // the master toggle: down = stock
        if (numParams() != kNumParams) mpc::log("Dead Starz: parameter count mismatch");

        addPrograms();
        for (int i = 0; i < kNumParams; ++i) { eff_[i].store(getNormalised(i)); held_[i].store(false); }
        // the three preset slots start as three of the factory programs (the pedal ships with three presets)
        int k = 0;
        for (const ProgDef& pd : programs())
        {
            if (k >= 1 && k <= 3)
            {
                std::vector<float> v((size_t)numParams());
                for (int i = 0; i < numParams(); ++i) v[(size_t)i] = param(i).def;
                for (const KV& x : pd.kv) v[(size_t)x.p] = x.v;
                for (int i = 0; i < kNumParams; ++i) slots_[k - 1].v[i].store(param(i).toNormalised(v[(size_t)i]));
                slots_[k - 1].valid.store(true);
            }
            ++k;
        }
    }

    void prepare(double sampleRate, int /*maxBlockSize*/) override
    {
        pendingFs_.store(sampleRate > 1000.0 ? sampleRate : 48000.0, std::memory_order_release);
        resetPending_.store(true, std::memory_order_release);
    }

    void reset() override { resetPending_.store(true, std::memory_order_release); }

    void process(mpc::ProcessContext& ctx) override
    {
        const double newFs = pendingFs_.exchange(0.0, std::memory_order_acq_rel);
        if (newFs > 0.0) { engine_.prepare((float)newFs); resetPending_.store(true); }
        if (resetPending_.exchange(false, std::memory_order_acq_rel)) audioReset();
        int ready = kStageReady;
        if (stage_.compare_exchange_strong(ready, kStageReading, std::memory_order_acq_rel))
        {
            applyStaged();
            stage_.store(kStageIdle, std::memory_order_release);
        }
        updatePresetHold();

        const int n = ctx.numFrames;
        float v[kNumParams];
        for (int i = 0; i < kNumParams; ++i) v[i] = eff(i);
        // expression: the toe value is reached at full pedal travel; the knob is the heel
        const int tgt = (int)std::lround(v[kExpTarget]);
        if (tgt > 0)
        {
            const float e = v[kExpression] / 127.0f, toe = v[kExpToe];
            auto sweep = [&](int p) { v[p] = v[p] + (toe - v[p]) * e; };
            switch (tgt)
            {
                case 1: sweep(kFilter); break;
                case 2: sweep(kDecay); break;
                case 3: sweep(kMix); break;
                case 4: sweep(kLag); break;
                case 5: sweep(kCrush); break;
                case 6: sweep(kMultiply); break;
                case 7: sweep(kPitch1); sweep(kPitch2); break;
                default: break;
            }
        }
        engine_.set(toSettings(v));
        const float* inL = ctx.inputs[0];
        const float* inR = ctx.numInputs > 1 ? ctx.inputs[1] : ctx.inputs[0];
        float* outL = ctx.outputs[0];
        float* outR = ctx.numOutputs > 1 ? ctx.outputs[1] : ctx.outputs[0];
        engine_.process(inL, inR, outL, outR, n);
    }

    bool formatValue(int index, float v, std::string& out) override
    {
        char buf[40];
        const int iv = (int)std::lround(v);
        auto pct = [&](float x) { std::snprintf(buf, sizeof buf, "%d %%", (int)std::lround(x / 127.0f * 100.0f)); return std::string(buf); };
        auto semis = [&](float k) {
            const float s = dse::pitchSemis(k);
            if (s == 0.0f) return std::string("Off");
            if (std::fabs(s) < 1.0f) std::snprintf(buf, sizeof buf, "%+d ct", (int)std::lround(s * 100.0f));
            else std::snprintf(buf, sizeof buf, "%+d st", (int)std::lround(s));
            return std::string(buf);
        };
        switch (index)
        {
            case kExpToe: out = pct(v); return true;
            case kVolume:
            {
                const float g = dse::volumeGain(v);
                if (g <= 0.0f) { out = "Off"; return true; }
                std::snprintf(buf, sizeof buf, "%+.1f dB", 20.0 * std::log10((double)g));
                out = buf; return true;
            }
            case kFilter:
            {
                const dse::FilterMap f = dse::filterMap(v);
                if (iv >= 63 && iv <= 65) out = "Soft";
                else if (iv < 64) { if (f.lp < 1000.0f) std::snprintf(buf, sizeof buf, "LP %.0f", (double)f.lp); else std::snprintf(buf, sizeof buf, "LP %.1fk", (double)f.lp * 0.001); out = buf; }
                else { if (f.hp < 1000.0f) std::snprintf(buf, sizeof buf, "HP %.0f", (double)f.hp); else std::snprintf(buf, sizeof buf, "HP %.1fk", (double)f.hp * 0.001); out = buf; }
                return true;
            }
            case kPitch1: case kPitch2: out = semis(v); return true;
            case kCrush:
            {
                const float x = v / 127.0f;
                if (x < 0.48f) { const float t = (0.48f - x) / 0.48f; std::snprintf(buf, sizeof buf, "SR 1/%d", (int)std::lround(1.0f / std::max(0.0625f, std::pow(0.0625f, t)))); out = buf; }
                else if (x > 0.52f) { std::snprintf(buf, sizeof buf, "Drive %d", (int)std::lround((x - 0.52f) / 0.48f * 100.0f)); out = buf; }
                else out = "Clean";
                return true;
            }
            case kLag:
            {
                const float ms = dse::lagMs(v);
                if (ms < 1.0f) out = "Off"; else { std::snprintf(buf, sizeof buf, "%.0f ms", (double)ms); out = buf; }
                return true;
            }
            case kDecay:
            {
                const float rt = dse::rt60Sec(v);
                if (rt < 10.0f) std::snprintf(buf, sizeof buf, "%.1f s", (double)rt); else std::snprintf(buf, sizeof buf, "%.0f s", (double)rt);
                out = buf; return true;
            }
            case kMultiply: case kExpression: case kBWobble: case kBDust: case kBStarve: case kBLeak: case kBSkip: case kBHum:
                if (iv <= 0 && index >= kBWobble) { out = "Off"; return true; }
                out = pct(v); return true;
            case kMix:
                if (iv <= 0) out = "Dry"; else if (iv >= 127) out = "Wet"; else out = pct(v);
                return true;
            case kSpread:
                if (iv >= 126) out = "Normal"; else if (iv <= 1) out = "Swapped"; else if (iv >= 63 && iv <= 65) out = "Mono"; else out = pct(v);
                return true;
            case kSave: out = ""; return true;
            default: break;
        }
        if (index < kNumParams && param(index).kind == mpc::Param::Kind::Float)
        {
            std::snprintf(buf, sizeof buf, "%d", iv);
            out = buf; return true;
        }
        return false;
    }

    // ----- preset slots: saved with the project ---------------------------------------------------------------
    // "DST1" | u32 nParams | 3 x slot {u8 valid, f32 x n} | held {u8 x n} | held values {f32 x n}
    void saveExtraState(std::vector<uint8_t>& out) override
    {
        out.clear();
        auto put = [&](const void* p, size_t n) { const uint8_t* b = (const uint8_t*)p; out.insert(out.end(), b, b + n); };
        const uint32_t magic = kMagic, np = kNumParams;
        put(&magic, 4); put(&np, 4);
        for (const SlotA& sl : slots_)
        {
            const uint8_t valid = sl.valid.load() ? 1 : 0;
            put(&valid, 1);
            for (const auto& v : sl.v) { const float f = v.load(); put(&f, 4); }
        }
        for (const auto& h : held_) { const uint8_t b = h.load() ? 1 : 0; put(&b, 1); }
        for (const auto& e : eff_) { const float f = e.load(); put(&f, 4); }
    }

    void loadExtraState(const uint8_t* data, size_t size) override
    {
        uint32_t magic = 0, np = 0;
        if (data == nullptr || size < 8) return;
        std::memcpy(&magic, data, 4); std::memcpy(&np, data + 4, 4);
        if (magic != kMagic || np == 0 || np > (uint32_t)kNumParams) return;
        const size_t slotBytes = 1 + sizeof(float) * np;
        if (size < 8 + kSlots * slotBytes + np * (1 + sizeof(float))) return;
        // Take the staging buffer: wait (UI thread, microseconds) while the audio thread is reading a previous one.
        for (;;)
        {
            int st = stage_.load(std::memory_order_acquire);
            if (st != kStageReading && stage_.compare_exchange_weak(st, kStageWriting, std::memory_order_acq_rel)) break;
            std::this_thread::yield();
        }
        size_t pos = 8;
        for (int k = 0; k < kSlots; ++k)
        {
            staged_.valid[k] = data[pos] != 0; pos += 1;
            for (int i = (int)np; i < kNumParams; ++i) staged_.v[k][i] = getNormalised(i);
            std::memcpy(staged_.v[k], data + pos, sizeof(float) * np); pos += sizeof(float) * np;
        }
        for (int i = 0; i < kNumParams; ++i) staged_.held[i] = i < (int)np && data[pos + i] != 0;
        pos += np;
        for (int i = (int)np; i < kNumParams; ++i) staged_.heldV[i] = getNormalised(i);
        std::memcpy(staged_.heldV, data + pos, sizeof(float) * np);
        stage_.store(kStageReady, std::memory_order_release);   // taken over by the audio thread (applyStaged)
    }

private:
    static constexpr int kSlots = 3;
    static constexpr uint32_t kMagic = 0x31545344;   // "DST1"
    struct SlotA { std::atomic<bool> valid; std::atomic<float> v[kNumParams]; };
    struct Staged { bool valid[kSlots]; float v[kSlots][kNumParams]; bool held[kNumParams]; float heldV[kNumParams]; };

    static mpc::PluginInfo makeInfo()
    {
        mpc::PluginInfo i;
        i.name = "Dead Starz";
        i.vendor = "GreasyCratez";
        i.uniqueId = MPC_FOURCC('D', 'd', 'S', 't');   // == "uid" in plugin.json
        i.version = 1030;
        i.isInstrument = false;
        i.numInputs = 2;
        i.numOutputs = 2;
        i.sendsMidi = false;   // the MPC drops plugin MIDI output and gives effects no MIDI (host contract)
        i.wantsMidi = false;
        i.tailSamples = 0;
        return i;
    }

    // Parameters that a preset slot stores: everything that shapes the sound, not the footswitches, the preset button,
    // the global routing / trails, the save button or the MIDI channel. AUX FUNCTION is per preset (manual).
    static bool inPreset(int i)
    {
        return i != kEngage && i != kAux && i != kPreset && i != kRouting && i != kTrails && i != kMidiCh && i != kSave;
    }

    // ----- effective values: the parameters, except where a recalled preset slot still holds them -------------
    float eff(int i) const { return param(i).toPlain(eff_[i].load(std::memory_order_relaxed)); }

    // Audio thread only. The PRESETS button, the pedal's way: moving it to 1..3 plays that slot's values without
    // moving any control; each held value is released as soon as its own control is touched. LIVE releases them all.
    void updatePresetHold()
    {
        const float sv = getNormalised(kSave);
        const int pr = getInt(kPreset);
        if (sv != lastSave_)
        {
            lastSave_ = sv;
            if (pr >= 1 && pr <= kSlots)     // saves into the selected slot; on LIVE it does nothing (the pedal's "no save" choice)
            {
                SlotA& sl = slots_[pr - 1];
                for (int i = 0; i < kNumParams; ++i) sl.v[i].store(inPreset(i) ? eff_[i].load() : 0.0f);
                sl.valid.store(true);
            }
        }
        if (pr != lastPreset_)
        {
            lastPreset_ = pr;
            const bool recall = pr != 0 && slots_[pr - 1].valid.load();
            for (int i = 0; i < kNumParams; ++i)
            {
                const bool hold = recall && inPreset(i);
                held_[i].store(hold);
                if (hold) { eff_[i].store(slots_[pr - 1].v[i].load()); heldAt_[i] = getNormalised(i); }
            }
        }
        for (int i = 0; i < kNumParams; ++i)
        {
            const float cur = getNormalised(i);
            if (held_[i].load(std::memory_order_relaxed))
            {
                if (cur == heldAt_[i]) continue;          // control untouched: the slot keeps playing
                held_[i].store(false, std::memory_order_relaxed);
            }
            eff_[i].store(cur, std::memory_order_relaxed);
        }
    }

    void audioReset()
    {
        engine_.reset();
        lastSave_ = getNormalised(kSave);
        lastPreset_ = getInt(kPreset);           // a loaded or restored button position recalls nothing by itself
        for (int i = 0; i < kNumParams; ++i) { held_[i].store(false); eff_[i].store(getNormalised(i)); }
    }

    void applyStaged()
    {
        for (int k = 0; k < kSlots; ++k)
        {
            for (int i = 0; i < kNumParams; ++i) slots_[k].v[i].store(staged_.v[k][i]);
            slots_[k].valid.store(staged_.valid[k]);
        }
        for (int i = 0; i < kNumParams; ++i)
        {
            const bool hold = staged_.held[i] && inPreset(i);
            held_[i].store(hold);
            if (hold) { eff_[i].store(staged_.heldV[i]); heldAt_[i] = getNormalised(i); }
        }
    }

    // ----- factory programs ------------------------------------------------------------------------------------
    void addPrograms()
    {
        for (const ProgDef& pd : programs())
        {
            std::vector<float> v((size_t)numParams());
            for (int i = 0; i < numParams(); ++i) v[(size_t)i] = param(i).def;
            for (const KV& x : pd.kv) v[(size_t)x.p] = x.v;
            addProgram(pd.name, v);
        }
    }

    dse::Engine engine_;
    // deferred prepare / reset (set from any thread, done on the audio thread)
    std::atomic<double> pendingFs_{ 0.0 };
    std::atomic<bool> resetPending_{ true };
    // preset slots: written by the audio thread, read by saveExtraState (UI thread)
    SlotA slots_[kSlots];
    std::atomic<float> eff_[kNumParams];
    std::atomic<bool> held_[kNumParams];
    float heldAt_[kNumParams] = {};
    float lastSave_ = 0.0f;
    int lastPreset_ = 0;
    // a loaded state, handed from loadExtraState (UI thread) to the audio thread
    enum { kStageIdle, kStageWriting, kStageReady, kStageReading };
    Staged staged_{};
    std::atomic<int> stage_{ kStageIdle };
};

GC_PLUGIN_ENTRY(DeadStarz)
