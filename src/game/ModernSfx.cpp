// Port addition; no original executable addresses. See ModernSfx.h.
#include "ModernSfx.h"
#include "ModernFx.h"
#include "../marni/MarniSound.h"
#include "../DebugPrint.h"

#include <atomic>
#include <cmath>
#include <cstdint>
#include <cstdlib>
#include <mutex>
#include <thread>
#include <vector>

namespace ModernSfx {
namespace {

const int kRate = 22050;
const int kVariants = 4;
const float kPi = 3.14159265f;

// ------------------------------------------------------------------ synthesis --
struct Rng {
    uint32_t s;
    explicit Rng(uint32_t seed) : s(seed * 2654435761u + 0x9e3779b9u) { if (!s) s = 1; }
    float U() { s ^= s << 13; s ^= s >> 17; s ^= s << 5; return (s >> 8) * (1.0f / 16777216.0f); }
    float R(float a, float b) { return a + (b - a) * U(); }
    float Noise() { return U() * 2 - 1; }
};

// RBJ biquad; band-pass with 0 dB peak, low/high-pass with Q.
struct Biquad {
    float b0 = 1, b1 = 0, b2 = 0, a1 = 0, a2 = 0, z1 = 0, z2 = 0;
    void Set(int type, float f, float q) {
        if (f > kRate * 0.45f) f = kRate * 0.45f;
        if (f < 10) f = 10;
        const float w = 2 * kPi * f / kRate, cw = std::cos(w), alpha = std::sin(w) / (2 * q);
        const float a0 = 1 + alpha;
        if (type == 0) { b0 = alpha; b1 = 0; b2 = -alpha; }                                 // band
        else if (type == 1) { b0 = (1 - cw) / 2; b1 = 1 - cw; b2 = (1 - cw) / 2; }          // low
        else { b0 = (1 + cw) / 2; b1 = -(1 + cw); b2 = (1 + cw) / 2; }                      // high
        b0 /= a0; b1 /= a0; b2 /= a0; a1 = -2 * cw / a0; a2 = (1 - alpha) / a0;
    }
    float Run(float x) {   // transposed direct form II
        const float y = b0 * x + z1;
        z1 = b1 * x - a1 * y + z2;
        z2 = b2 * x - a2 * y;
        return y;
    }
};

typedef std::vector<float> Buf;

void Put(Buf& out, int i, float v) { if (i >= 0 && i < (int)out.size()) out[i] += v; }

float Env(float t, float attack, float tau) {
    return (attack > 0 ? 1 - std::exp(-t / attack) : 1.0f) * std::exp(-t / tau);
}

// Noise through a band-pass whose centre sweeps exponentially f0 -> f1 over dur.
void NoiseBand(Buf& out, Rng& r, float t0, float dur, float f0, float f1, float q,
               float attack, float tau, float amp) {
    // Two cascaded sections: 12 dB/octave skirts keep wet layers out of the hiss.
    Biquad bp, bp2;
    const int n = (int)(dur * kRate), start = (int)(t0 * kRate);
    const float gain = 1.6f + 0.6f * q;   // band-pass loses level as Q narrows
    for (int i = 0; i < n; ++i) {
        const float t = (float)i / kRate, k = (float)i / n;
        if ((i & 15) == 0) { bp.Set(0, f0 * std::pow(f1 / f0, k), q); bp2.Set(0, f0 * std::pow(f1 / f0, k), q); }
        const float fade = k > 0.85f ? (1 - k) / 0.15f : 1.0f;
        Put(out, start + i, bp2.Run(bp.Run(r.Noise())) * gain * Env(t, attack, tau) * fade * amp);
    }
}

// High-passed noise click.
void Click(Buf& out, Rng& r, float t0, float dur, float hp, float amp) {
    Biquad h; h.Set(2, hp, 0.7f);
    const int n = (int)(dur * kRate) + 8, start = (int)(t0 * kRate);
    for (int i = 0; i < n; ++i)
        Put(out, start + i, h.Run(r.Noise()) * std::exp(-(float)i / (dur * kRate / 3 + 1)) * amp);
}

// Sine with an exponential pitch drop and soft saturation: the body thump.
void Thump(Buf& out, float t0, float f0, float f1, float tauF, float tauA, float amp, float drive) {
    const int n = (int)((tauA * 6) * kRate), start = (int)(t0 * kRate);
    float phase = 0;
    const float norm = std::tanh(drive);
    for (int i = 0; i < n; ++i) {
        const float t = (float)i / kRate;
        phase += 2 * kPi * (f1 + (f0 - f1) * std::exp(-t / tauF)) / kRate;
        Put(out, start + i, std::tanh(drive * std::sin(phase)) / norm * Env(t, 0.0012f, tauA) * amp);
    }
}

// Decaying inharmonic partials (metal / plastic ring) with a strike click.
void Modal(Buf& out, Rng& r, float t0, float f0, const float* ratios, const float* taus,
           const float* amps, int n, float tauScale, float amp) {
    const int start = (int)(t0 * kRate);
    for (int m = 0; m < n; ++m) {
        const float f = f0 * ratios[m];
        if (f > kRate * 0.46f) continue;
        const float tau = taus[m] * tauScale, ph = r.R(0, 2 * kPi);
        const int len = (int)(tau * 7 * kRate);
        for (int i = 0; i < len; ++i) {
            const float t = (float)i / kRate;
            Put(out, start + i, std::sin(ph + 2 * kPi * f * t) * Env(t, 0.0003f, tau) * amps[m] * amp);
        }
    }
    Click(out, r, t0, 0.0005f, 3500, 0.35f * amp);
}

// A water-drop plink: short sine rising in pitch.
void Drip(Buf& out, float t0, float f0, float f1, float amp) {
    const int n = (int)(0.06f * kRate), start = (int)(t0 * kRate);
    float phase = 0;
    for (int i = 0; i < n; ++i) {
        const float t = (float)i / kRate;
        phase += 2 * kPi * (f0 + (f1 - f0) * std::fmin(t / 0.015f, 1.0f)) / kRate;
        Put(out, start + i, std::sin(phase) * Env(t, 0.0008f, 0.012f) * amp);
    }
}

// Wet grains: short band-passed bursts scattered after the impact.
void Grains(Buf& out, Rng& r, int count, float span, float fLo, float fHi, float amp) {
    for (int g = 0; g < count; ++g) {
        const float t = r.R(0.004f, span), d = r.R(0.008f, 0.022f), f = r.R(fLo, fHi);
        NoiseBand(out, r, t, d, f, f * 0.7f, 2.5f, 0.001f, d / 2.5f, amp * r.R(0.45f, 1.0f) * (1 - 0.6f * t / span));
    }
}

void FleshLayers(Buf& o, Rng& r, float weight) {
    // weight 0: handgun, 1: magnum / shotgun
    Click(o, r, 0, 0.0012f + 0.0004f * weight, 2500 - 500 * weight, 0.35f + 0.1f * weight);
    Thump(o, 0, r.R(125, 150) + 20 * weight, r.R(48, 58) - 6 * weight, 0.02f + 0.006f * weight,
          0.055f + 0.055f * weight, 0.9f + 0.1f * weight, 2.0f + 0.6f * weight);
    NoiseBand(o, r, 0, 0.12f + 0.08f * weight, r.R(1400, 1700), r.R(330, 430), 1.3f - 0.2f * weight,
              0.002f, 0.035f + 0.025f * weight, 0.75f + 0.15f * weight);
    NoiseBand(o, r, 0, 0.06f, 450, 250, 0.7f, 0.001f, 0.02f, 0.5f);
    Grains(o, r, 4 + (int)(r.U() * 3) + (int)(4 * weight), 0.07f + 0.08f * weight, 500, 1400, 0.45f);
    if (weight > 0)
        NoiseBand(o, r, 0.01f, 0.2f, 4200, 2500, 0.9f, 0.01f, 0.07f, 0.25f * weight);   // atomised spray
}

void Normalize(Buf& o, float peak) {
    // DC blocker, then peak level and a short tail fade.
    float prevX = 0, prevY = 0, m = 0;
    for (float& v : o) { const float y = v - prevX + 0.995f * prevY; prevX = v; prevY = y; v = y; m = std::fmax(m, std::fabs(v)); }
    const float g = m > 0 ? peak / m : 0;
    const int fade = (int)(0.004f * kRate), n = (int)o.size();
    for (int i = 0; i < n; ++i) o[i] *= g * (i > n - fade ? (float)(n - i) / fade : 1.0f);
}

Buf Synth(Sound s, int variant) {
    Rng r(1000u * (unsigned)s + 17u * (unsigned)variant + 7u);
    Buf o;
    switch (s) {
    case kFlesh:
        o.assign((size_t)(0.28f * kRate), 0);
        FleshLayers(o, r, 0);
        break;
    case kFleshHeavy:
        o.assign((size_t)(0.45f * kRate), 0);
        FleshLayers(o, r, 1);
        break;
    case kHeadshot: {
        o.assign((size_t)(0.5f * kRate), 0);
        const int cracks = 7 + (int)(r.U() * 5);
        for (int i = 0; i < cracks; ++i) {
            const float t = 0.028f * std::pow(r.U(), 1.4f);
            Click(o, r, t, r.R(0.0004f, 0.001f), 1800, r.R(0.4f, 0.8f) * (1 - t / 0.04f));
        }
        NoiseBand(o, r, 0.001f, 0.05f, 2600, 1800, 3.0f, 0.0005f, 0.015f, 0.5f);
        Buf wet(o.size(), 0);
        FleshLayers(wet, r, 1);
        Grains(wet, r, 4, 0.2f, 400, 1100, 0.4f);
        for (size_t i = 0; i < o.size(); ++i) o[i] += 0.85f * wet[i];
        break;
    }
    case kSplatter: {
        o.assign((size_t)(0.6f * kRate), 0);
        const int taps = 9 + (int)(r.U() * 6);
        for (int i = 0; i < taps; ++i) {
            const float t = 0.5f * std::pow(r.U(), 1.8f), d = r.R(0.004f, 0.014f), f = r.R(1200, 3800);
            NoiseBand(o, r, t, d, f, f * 0.8f, 2.2f, 0.0005f, d / 3, r.R(0.25f, 1.0f) * (1 - t / 0.7f));
        }
        for (int i = 0; i < 3; ++i)
            NoiseBand(o, r, r.R(0, 0.2f), 0.02f, 700, 400, 1.5f, 0.001f, 0.008f, 0.4f);
        Drip(o, r.R(0.25f, 0.4f), r.R(850, 1000), r.R(1500, 1800), 0.25f);
        if (variant & 1) Drip(o, r.R(0.42f, 0.52f), r.R(900, 1100), r.R(1600, 1900), 0.18f);
        break;
    }
    case kWallHit: {
        o.assign((size_t)(0.35f * kRate), 0);
        Click(o, r, 0, 0.002f, 1500, 0.8f);
        Thump(o, 0, 120, 70, 0.01f, 0.03f, 0.6f, 1.5f);
        NoiseBand(o, r, 0, 0.05f, 2200, 900, 0.8f, 0.0005f, 0.012f, 0.6f);
        const int bits = 8 + (int)(r.U() * 7);
        for (int i = 0; i < bits; ++i) {
            const float t = 0.03f + 0.28f * std::pow(r.U(), 1.5f);
            Click(o, r, t, r.R(0.0006f, 0.0025f), r.R(1500, 4000), r.R(0.1f, 0.35f) * (1 - t / 0.4f));
        }
        NoiseBand(o, r, 0.005f, 0.25f, 5000, 3000, 0.7f, 0.01f, 0.08f, 0.12f);
        break;
    }
    case kRicochet: {
        o.assign((size_t)(0.6f * kRate), 0);
        Click(o, r, 0, 0.0015f, 3000, 0.6f);
        const float f0 = r.R(3200, 4200), f1 = r.R(1100, 1600), vib = r.R(30, 45);
        float phase = 0;
        Biquad bp;
        for (size_t i = 0; i < o.size(); ++i) {
            const float t = (float)i / kRate;
            const float f = (f1 + (f0 - f1) * std::exp(-t / 0.18f)) * (1 + 0.025f * std::sin(2 * kPi * vib * t));
            phase += 2 * kPi * f / kRate;
            if ((i & 15) == 0) bp.Set(0, f, 8);
            const float e = Env(t, 0.004f, 0.16f);
            o[i] += (std::sin(phase) + 0.15f * std::sin(2 * phase)) * e * 0.55f + bp.Run(r.Noise()) * 2.0f * e * 0.2f;
        }
        break;
    }
    case kCasing: {
        o.assign((size_t)(0.7f * kRate), 0);
        static const float ratios[4] = {1, 1.52f, 2.17f, 2.73f}, taus[4] = {0.09f, 0.05f, 0.035f, 0.02f},
                           amps[4] = {1, 0.6f, 0.45f, 0.3f};
        const float f0 = r.R(2700, 3400);
        float t = 0;
        const float level[7] = {1, 0.55f, 0.32f, 0.18f, 0.1f, 0.07f, 0.05f};
        for (int b = 0; b < 7; ++b) {
            Modal(o, r, t, f0 * r.R(0.99f, 1.01f), ratios, taus, amps, 4, std::pow(level[b], 0.3f), level[b]);
            t += b == 0 ? r.R(0.11f, 0.16f) : b == 1 ? r.R(0.07f, 0.1f) : b == 2 ? r.R(0.04f, 0.06f) : 0.025f;
        }
        break;
    }
    case kShell: {
        o.assign((size_t)(0.6f * kRate), 0);
        static const float ratios[3] = {1, 2.4f, 4.1f}, taus[3] = {0.03f, 0.018f, 0.01f}, amps[3] = {1, 0.5f, 0.3f};
        static const float brassR[1] = {1}, brassT[1] = {0.02f}, brassA[1] = {1};
        const float f0 = r.R(650, 900);
        float t = 0;
        const float level[4] = {1, 0.5f, 0.25f, 0.12f};
        for (int b = 0; b < 4; ++b) {
            Modal(o, r, t, f0, ratios, taus, amps, 3, 1, level[b]);
            NoiseBand(o, r, t, 0.015f, 1800, 1200, 1.0f, 0.0003f, 0.005f, 0.5f * level[b]);
            Modal(o, r, t, r.R(4000, 4400), brassR, brassT, brassA, 1, 1, 0.15f * level[b]);
            t += b == 0 ? r.R(0.12f, 0.17f) : b == 1 ? 0.08f : 0.05f;
        }
        break;
    }
    case kDebris: {
        o.assign((size_t)(1.6f * kRate), 0);
        Biquad lp1, lp2; lp1.Set(1, 140, 0.7f); lp2.Set(1, 140, 0.7f);
        for (size_t i = 0; i < o.size(); ++i) {
            const float t = (float)i / kRate;
            o[i] += lp2.Run(lp1.Run(r.Noise())) * 6.0f * Env(t, 0.05f, 0.5f);
        }
        const int bits = 30 + (int)(r.U() * 16);
        for (int i = 0; i < bits; ++i) {
            const float t = 0.05f + 1.4f * std::pow(r.U(), 1.6f), a = r.R(0.1f, 0.5f) * (1 - t / 1.6f);
            if (r.U() < 0.5f) Click(o, r, t, r.R(0.0006f, 0.003f), r.R(1200, 4000), a);
            else { const float f = r.R(800, 3500); NoiseBand(o, r, t, 0.012f, f, f * 0.8f, 2.0f, 0.0005f, 0.004f, a); }
        }
        const int thuds = 3 + (int)(r.U() * 3);
        for (int i = 0; i < thuds; ++i) {
            const float t = r.R(0.1f, 0.9f);
            Thump(o, t, 110, 60, 0.01f, 0.03f, 0.5f * (1 - t), 1.5f);
            NoiseBand(o, r, t, 0.04f, 600, 300, 1.0f, 0.001f, 0.02f, 0.4f * (1 - t));
        }
        break;
    }
    case kBodyFall: {
        // the weight landing, flesh and clothes slapping, limbs settling after
        o.assign((size_t)(0.7f * kRate), 0);
        Thump(o, 0, r.R(85, 100), r.R(40, 48), 0.03f, 0.13f, 1.0f, 2.2f);
        NoiseBand(o, r, 0, 0.12f, 700, 220, 0.9f, 0.002f, 0.045f, 0.8f);
        NoiseBand(o, r, 0.004f, 0.08f, 2600, 1400, 1.2f, 0.002f, 0.02f, 0.25f);   // cloth
        const int knocks = 3 + (int)(r.U() * 3);
        for (int i = 0; i < knocks; ++i) {
            const float t = r.R(0.05f, 0.32f), a = r.R(0.25f, 0.5f) * (1 - t);
            Thump(o, t, r.R(120, 160), r.R(70, 90), 0.01f, 0.035f, a, 1.6f);
            NoiseBand(o, r, t, 0.04f, 900, 400, 1.2f, 0.001f, 0.012f, a * 0.7f);
        }
        break;
    }
    case kLimbThud: {
        o.assign((size_t)(0.25f * kRate), 0);
        Thump(o, 0, r.R(120, 150), r.R(65, 80), 0.012f, 0.04f, 0.9f, 1.8f);
        NoiseBand(o, r, 0, 0.05f, 1000, 450, 1.1f, 0.001f, 0.015f, 0.6f);
        break;
    }
    default:
        o.assign(16, 0);
        break;
    }
    Normalize(o, 0.9f);
    return o;
}

struct ClipData { std::vector<short> pcm; };
ClipData s_clips[kSoundCount][kVariants];
// Synthesis takes a few hundred milliseconds: it runs once on a worker
// thread started with the first frame, and sounds wait for it (dropped until
// then). Clip() builds synchronously.
std::mutex s_buildLock;   // std::call_once does not link in the static MinGW build
std::atomic<bool> s_ready(false), s_started(false);

void BuildAll() {
    for (int s = 0; s < kSoundCount; ++s)
        for (int v = 0; v < kVariants; ++v) {
            const Buf b = Synth((Sound)s, v);
            std::vector<short>& pcm = s_clips[s][v].pcm;
            pcm.resize(b.size());
            for (size_t i = 0; i < b.size(); ++i) {
                const float x = std::fmax(-1.0f, std::fmin(1.0f, b[i]));
                pcm[i] = (short)std::lrint(x * 32767.0f);
            }
        }
    s_ready = true;
}

void Build() {
    std::lock_guard<std::mutex> lock(s_buildLock);
    if (!s_ready) BuildAll();
}

void BuildInBackground() {
    if (s_started.exchange(true)) return;
    try { std::thread(Build).detach(); } catch (...) { Build(); }
}

// ------------------------------------------------------------------- playback --
// Mix levels against the original weapon sounds (which peak near full scale).
const float kGain[kSoundCount] = {
    0.80f,   // flesh
    0.95f,   // heavy flesh
    1.00f,   // headshot
    0.42f,   // splatter
    0.55f,   // wall hit
    0.32f,   // ricochet
    0.30f,   // casing
    0.36f,   // shell
    0.65f,   // debris
    0.85f,   // body fall
    0.50f,   // limb thud
};

struct Pending { Sound s; float p[3]; bool positioned; float volume; double at; bool alive; };
Pending s_pending[32];
float s_cam[3] = {0, 0, 0}, s_right[3] = {1, 0, 0};
bool s_haveCam = false;
double s_lastClock = -1;
int s_lastVariant[kSoundCount];
uint32_t s_pick = 0x2545f491u;

float MasterVolume() {
    static float v = -1;
    if (v < 0) {
        const char* e = std::getenv("RE1_MODERN_SFX_VOLUME");
        v = e ? (float)std::atof(e) : 1.0f;
        if (v < 0) v = 0;
    }
    return v;
}

void Start(Sound s, const float* p, float volume) {
    if (!s_ready) return;
    s_pick ^= s_pick << 13; s_pick ^= s_pick >> 17; s_pick ^= s_pick << 5;
    int v = (int)(s_pick % kVariants);
    if (v == s_lastVariant[s]) v = (v + 1) % kVariants;
    s_lastVariant[s] = v;
    float gain = kGain[s] * volume * MasterVolume(), pan = 0;
    if (p && s_haveCam) {
        const float d[3] = {p[0] - s_cam[0], p[1] - s_cam[1], p[2] - s_cam[2]};
        const float dist = std::sqrt(d[0] * d[0] + d[1] * d[1] + d[2] * d[2]);
        gain /= 1.0f + std::fmax(0.0f, dist - 2000.0f) / 4000.0f;
        if (dist > 1) pan = 0.8f * (d[0] * s_right[0] + d[1] * s_right[1] + d[2] * s_right[2]) / dist;
    }
    const std::vector<short>& pcm = s_clips[s][v].pcm;
    static const bool logPlays = std::getenv("RE1_GAMEPLAY_TEST_FILE") != nullptr;
    if (logPlays) dbg_printf("[modern-sfx] sound=%d variant=%d gain=%.2f pan=%.2f\n", (int)s, v, gain, pan);
    PortSfx_Play(pcm.data(), (unsigned int)pcm.size(), kRate, gain, pan);
}

}  // namespace

bool Enabled() {
    static int on = -1;
    if (on < 0) { const char* e = std::getenv("RE1_MODERN_SFX"); on = !(e && e[0] == '0'); }
    return on != 0;
}

int Variants() { return kVariants; }
int SampleRate() { return kRate; }

const short* Clip(Sound s, int variant, unsigned int* frames) {
    if (s < 0 || s >= kSoundCount || variant < 0 || variant >= kVariants) { if (frames) *frames = 0; return nullptr; }
    Build();
    if (frames) *frames = (unsigned int)s_clips[s][variant].pcm.size();
    return s_clips[s][variant].pcm.data();
}

void Frame(const float A[9], const float b[3], bool running) {
    if (!Enabled()) return;
    BuildInBackground();
    // Camera position -A^T b and its right axis (row 0).
    for (int k = 0; k < 3; ++k) s_cam[k] = -(A[k] * b[0] + A[3 + k] * b[1] + A[6 + k] * b[2]);
    const float len = std::sqrt(A[0] * A[0] + A[1] * A[1] + A[2] * A[2]);
    if (len > 1e-6f) { s_right[0] = A[0] / len; s_right[1] = A[1] / len; s_right[2] = A[2] / len; }
    s_haveCam = true;
    const double now = ModernFx::Clock();
    const double dt = s_lastClock < 0 ? 0 : now - s_lastClock;
    s_lastClock = now;
    for (Pending& e : s_pending) {
        if (!e.alive) continue;
        if (!running) { e.at += dt; continue; }
        if (now >= e.at) { e.alive = false; Start(e.s, e.positioned ? e.p : nullptr, e.volume); }
    }
}

void Play(Sound s, const float p[3], float volume, float delay) {
    if (!Enabled() || s < 0 || s >= kSoundCount || volume <= 0) return;
    if (delay <= 0) { Start(s, p, volume); return; }
    Pending* slot = nullptr;
    for (Pending& e : s_pending) if (!e.alive) { slot = &e; break; }
    if (!slot) return;
    slot->s = s; slot->volume = volume; slot->positioned = p != nullptr;
    if (p) { slot->p[0] = p[0]; slot->p[1] = p[1]; slot->p[2] = p[2]; }
    slot->at = ModernFx::Clock() + delay;
    slot->alive = true;
}

void Clear() {
    for (Pending& e : s_pending) e.alive = false;
}

}  // namespace ModernSfx
