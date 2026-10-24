// ModernSfx: synthesised impact clips (level, length, decay, variety) and
// positioned / delayed playback through the port voices.
// g++ -m32 -std=c++17 -O2 -ffunction-sections -fdata-sections -Isrc \
//   tests/modern_sfx_test.cpp -Wl,--gc-sections -o build/test-modern-sfx
// Pass a directory to also write every clip there as a WAV for listening.
#include "../src/game/ModernSfx.cpp"
#include <cassert>
#include <cstdio>
#include <cstring>
#include <string>

BOOL plat_is_debugger_present() { return TRUE; }
void plat_debug_output(const char*) {}
DWORD plat_env_get(const char*, char*, DWORD) { return 0; }

static double s_clock = 0;
double ModernFx::Clock() { return s_clock; }

struct PlayCall { const short* pcm; unsigned int frames; int rate; float gain, pan; };
static std::vector<PlayCall> s_calls;
void PortSfx_Play(const short* pcm, unsigned int frames, int rate, float gain, float pan) {
    s_calls.push_back({pcm, frames, rate, gain, pan});
}

static const char* kNames[ModernSfx::kSoundCount] = {
    "flesh", "flesh_heavy", "headshot", "splatter", "wall_hit", "ricochet", "casing", "shell", "debris", "body_fall", "limb_thud"};

// Camera at the origin looking down +Z, x right (identity view).
static const float kA[9] = {1, 0, 0, 0, 1, 0, 0, 0, 1}, kB[3] = {0, 0, 0};

static float Rms(const short* p, unsigned int from, unsigned int to) {
    double sum = 0;
    for (unsigned int i = from; i < to; ++i) sum += (double)p[i] * p[i];
    return to > from ? (float)std::sqrt(sum / (to - from)) / 32767.0f : 0.0f;
}

static void TestClips() {
    for (int s = 0; s < ModernSfx::kSoundCount; ++s) {
        unsigned int prevFrames = 0; const short* prev = nullptr;
        for (int v = 0; v < ModernSfx::Variants(); ++v) {
            unsigned int n = 0;
            const short* p = ModernSfx::Clip((ModernSfx::Sound)s, v, &n);
            assert(p && n > (unsigned)(0.2f * ModernSfx::SampleRate()) && n < (unsigned)(2 * ModernSfx::SampleRate()));
            int peak = 0;
            for (unsigned int i = 0; i < n; ++i) peak = std::max(peak, std::abs((int)p[i]));
            // normalised to 0.9 full scale (DC blocker may shift it slightly)
            assert(peak > 0.85f * 32767 && peak <= 32767);
            // every clip decays: the last tenth is far quieter than the loudest tenth
            float loudest = 0;
            for (int k = 0; k < 10; ++k) loudest = std::fmax(loudest, Rms(p, n * k / 10, n * (k + 1) / 10));
            assert(Rms(p, n * 9 / 10, n) < 0.25f * loudest);
            // the final sample is (almost) silent: no click at the end
            assert(std::abs((int)p[n - 1]) < 200);
            // variants differ
            if (prev) assert(n != prevFrames || std::memcmp(p, prev, n * 2) != 0);
            prev = p; prevFrames = n;
        }
    }
    // attack: impacts reach their loudest within the first 30 ms
    unsigned int n = 0;
    const short* p = ModernSfx::Clip(ModernSfx::kFlesh, 0, &n);
    const unsigned int early = (unsigned)(0.03f * ModernSfx::SampleRate());
    int earlyPeak = 0, latePeak = 0;
    for (unsigned int i = 0; i < n; ++i) (i < early ? earlyPeak : latePeak) = std::max(i < early ? earlyPeak : latePeak, std::abs((int)p[i]));
    assert(earlyPeak > latePeak);
}

static void TestPositionAndDistance() {
    s_calls.clear();
    ModernSfx::Frame(kA, kB, true);
    const float left[3] = {-3000, 0, 1000}, right[3] = {3000, 0, 1000}, near[3] = {0, 0, 1500}, far[3] = {0, 0, 20000};
    ModernSfx::Play(ModernSfx::kFlesh, left, 1, 0);
    ModernSfx::Play(ModernSfx::kFlesh, right, 1, 0);
    ModernSfx::Play(ModernSfx::kFlesh, near, 1, 0);
    ModernSfx::Play(ModernSfx::kFlesh, far, 1, 0);
    ModernSfx::Play(ModernSfx::kFlesh, nullptr, 1, 0);
    assert(s_calls.size() == 5);
    assert(s_calls[0].pan < -0.5f && s_calls[1].pan > 0.5f && std::fabs(s_calls[2].pan) < 0.01f);
    assert(s_calls[2].gain > 0.75f && s_calls[2].gain < 0.85f);    // within the 2000-unit reference: full level
    assert(s_calls[3].gain < 0.25f * s_calls[2].gain);
    assert(s_calls[4].pan == 0 && s_calls[4].gain == s_calls[2].gain);
    assert(s_calls[0].rate == 22050);
    // consecutive plays never repeat a variant
    assert(s_calls[0].pcm != s_calls[1].pcm && s_calls[1].pcm != s_calls[2].pcm);
    // a camera turned to face -Z swaps left and right
    const float turned[9] = {-1, 0, 0, 0, 1, 0, 0, 0, -1};
    ModernSfx::Frame(turned, kB, true);
    s_calls.clear();
    ModernSfx::Play(ModernSfx::kFlesh, left, 1, 0);
    assert(s_calls.size() == 1 && s_calls[0].pan > 0.5f);
    ModernSfx::Frame(kA, kB, true);
}

static void TestDelays() {
    s_calls.clear();
    ModernSfx::Clear();
    s_clock = 10;
    ModernSfx::Frame(kA, kB, true);
    const float p[3] = {0, 0, 1000};
    ModernSfx::Play(ModernSfx::kSplatter, p, 1, 0.15f);
    ModernSfx::Play(ModernSfx::kCasing, p, 1, 0.4f);
    assert(s_calls.empty());
    s_clock = 10.1; ModernSfx::Frame(kA, kB, true);
    assert(s_calls.empty());
    s_clock = 10.2; ModernSfx::Frame(kA, kB, true);
    assert(s_calls.size() == 1);
    // paused: the pending casing waits for the game
    s_clock = 11.0; ModernSfx::Frame(kA, kB, false);
    assert(s_calls.size() == 1);
    s_clock = 11.1; ModernSfx::Frame(kA, kB, true);
    assert(s_calls.size() == 1);
    s_clock = 11.3; ModernSfx::Frame(kA, kB, true);
    assert(s_calls.size() == 2);
    // a room change drops what is pending
    ModernSfx::Play(ModernSfx::kDebris, p, 1, 0.2f);
    ModernSfx::Clear();
    s_clock = 12; ModernSfx::Frame(kA, kB, true);
    assert(s_calls.size() == 2);
    // zero volume and bad ids are ignored
    ModernSfx::Play(ModernSfx::kDebris, p, 0, 0);
    ModernSfx::Play(ModernSfx::kSoundCount, p, 1, 0);
    assert(s_calls.size() == 2);
}

static void WriteWav(const std::string& path, const short* p, unsigned int n, int rate) {
    FILE* f = std::fopen(path.c_str(), "wb");
    if (!f) return;
    const unsigned int data = n * 2, riff = 36 + data, fmtLen = 16, byteRate = rate * 2;
    const unsigned short pcm = 1, ch = 1, align = 2, bits = 16;
    std::fwrite("RIFF", 1, 4, f); std::fwrite(&riff, 4, 1, f); std::fwrite("WAVEfmt ", 1, 8, f);
    std::fwrite(&fmtLen, 4, 1, f); std::fwrite(&pcm, 2, 1, f); std::fwrite(&ch, 2, 1, f);
    std::fwrite(&rate, 4, 1, f); std::fwrite(&byteRate, 4, 1, f); std::fwrite(&align, 2, 1, f);
    std::fwrite(&bits, 2, 1, f); std::fwrite("data", 1, 4, f); std::fwrite(&data, 4, 1, f);
    std::fwrite(p, 2, n, f);
    std::fclose(f);
}

int main(int argc, char** argv) {
    TestClips();
    TestPositionAndDistance();
    TestDelays();
    if (argc > 1) {
        for (int s = 0; s < ModernSfx::kSoundCount; ++s)
            for (int v = 0; v < ModernSfx::Variants(); ++v) {
                unsigned int n = 0;
                const short* p = ModernSfx::Clip((ModernSfx::Sound)s, v, &n);
                WriteWav(std::string(argv[1]) + "/" + kNames[s] + "_" + std::to_string(v + 1) + ".wav", p, n, ModernSfx::SampleRate());
            }
    }
    std::printf("modern_sfx_test: OK\n");
    return 0;
}
