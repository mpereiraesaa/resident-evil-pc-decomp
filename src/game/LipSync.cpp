// Port addition; no original executable addresses. See LipSync.h.
#include "LipSync.h"
#include "../DebugPrint.h"
#include "../system/AssetPath.h"
#include "../system/AudioFile.h"

#include <algorithm>
#include <chrono>
#include <cmath>
#include <cstdio>
#include <cstdlib>
#include <cstring>
#include <map>
#include <mutex>
#include <string>
#include <thread>

namespace LipSync {
namespace {

// The cast's lines spread from 100 to 380 Hz (the men shout a lot); the
// dip between the men's and the women's voices sits near 185 Hz.
const float kFemalePitchHz = 185.0f;
const double kLeadSeconds = 0.05;      // the jaw moves a little ahead of the sound

struct Line {
    std::string name;                  // voice file stem, lower case
    Analysis analysis;
    bool ready = false;
    const void* speaker = nullptr;
    bool speakerChosen = false;
    std::string who;                   // the table's character speaking now
    std::map<std::string, const void*> cast;   // listed character -> its drawn instance
};

// One speaker's turn in a listed line, from `at` seconds on.
struct Turn {
    double at;
    std::string who;
};

std::mutex s_lock;
Line s_line;
bool s_active = false;
unsigned int s_generation = 0;
std::chrono::steady_clock::time_point s_start;
double s_testTime = -1.0;
std::map<std::string, std::vector<Turn>> s_table;
std::map<std::string, std::vector<VisemeKey>> s_visemes;
bool s_tableLoaded = false;

std::string Lower(std::string s)
{
    for (char& c : s) c = (char)((c >= 'A' && c <= 'Z') ? c - 'A' + 'a' : c);
    return s;
}

std::string StemOfPath(const char* path)
{
    const char* base = path;
    for (const char* p = path; *p; ++p)
        if (*p == '/' || *p == '\\') base = p + 1;
    std::string s(base);
    const size_t dot = s.rfind('.');
    if (dot != std::string::npos) s.resize(dot);
    return Lower(s);
}

void LoadVisemes();

void LoadTable()
{
    s_tableLoaded = true;
    LoadVisemes();
    const char* dir = std::getenv("RE1_HD_MODELS_DIR");
    if (!dir || !dir[0]) return;
    std::string path = std::string(dir) + "/voice_speakers.txt";
    FILE* f = fopen(path.c_str(), "r");
    if (!f) return;
    // "v001_03 wesker 1.9 chris 3.1 wesker": the line's speaker, then the
    // time (seconds) each later turn starts and whose it is; "#" comments
    char line[512];
    while (fgets(line, sizeof(line), f)) {
        if (char* hash = strchr(line, '#')) *hash = 0;
        char stem[64], word[64];
        int used = 0;
        if (sscanf(line, "%63s %63s%n", stem, word, &used) != 2) continue;
        std::vector<Turn> turns = {{0.0, Lower(word)}};
        const char* p = line + used;
        double at;
        int more = 0;
        while (sscanf(p, "%lf %63s%n", &at, word, &more) == 2) {
            turns.push_back({at, Lower(word)});
            p += more;
        }
        s_table[Lower(stem)] = turns;
    }
    fclose(f);
}

void LoadVisemes()
{
    // "v001_03 0.00 U 0.07 AI ...": each clip's mouth shapes over time
    const char* dir = std::getenv("RE1_HD_MODELS_DIR");
    if (!dir || !dir[0]) return;
    FILE* f = fopen((std::string(dir) + "/voice_visemes.txt").c_str(), "r");
    if (!f) return;
    std::vector<char> line(16384);
    while (fgets(line.data(), (int)line.size(), f)) {
        if (line[0] == '#') continue;
        char stem[64], shape[8];
        int used = 0;
        if (sscanf(line.data(), "%63s%n", stem, &used) != 1) continue;
        std::vector<VisemeKey> keys;
        const char* p = line.data() + used;
        float at;
        int more = 0;
        while (sscanf(p, "%f %7s%n", &at, shape, &more) == 2) {
            const int v = VisemeOf(shape);
            if (v >= 0) keys.push_back({at, v});
            p += more;
        }
        if (!keys.empty()) s_visemes[Lower(stem)] = keys;
    }
    fclose(f);
}

double Now()
{
    if (s_testTime >= 0.0) return s_testTime;
    return std::chrono::duration<double>(std::chrono::steady_clock::now() - s_start).count();
}

void AnalyseLine(unsigned int generation, std::string path, std::string name, std::vector<VisemeKey> track)
{
    AudioFileData af;
    Analysis a;
    if (AudioFile_Load(path.c_str(), &af)) {
        if (af.bitsPerSample == 16 && af.channels > 0)
            a = LipSync::Analyse((const short*)af.pcm, af.pcmSize / (2u * (unsigned)af.channels),
                                 af.sampleRate, af.channels);
        free(af.buffer);
    }
    if (!track.empty()) ApplyVisemes(a, track);
    std::lock_guard<std::mutex> lock(s_lock);
    if (generation != s_generation) return;    // a newer line started meanwhile
    s_line.analysis = std::move(a);
    s_line.ready = true;
    static const bool log = std::getenv("RE1_GAMEPLAY_TEST_FILE") != nullptr;
    if (log)
        dbg_printf("[lip-sync] %s: %u frames, pitch %.0f Hz\n", name.c_str(),
                   (unsigned)s_line.analysis.open.size(), s_line.analysis.pitchHz);
}

}  // namespace

bool Enabled()
{
    static int on = -1;
    if (on < 0) { const char* e = std::getenv("RE1_LIP_SYNC"); on = !(e && e[0] == '0'); }
    return on != 0;
}

// A character, then every model that plays it: the player's, the story one and
// Barry dying (em102a). The cutscene doubles em102b..e load under the name of
// their regular model (kDoubles in SkinnedEntity.cpp), so they need no entry.
static const char* const kCast[][4] = {
    {"chris", "char10", "em1020"}, {"jill", "char11", "em1021"},
    {"barry", "char12", "em1022", "em102a"},
    {"rebecca", "char13", "em1023"}, {"wesker", "em1024"}, {"kenneth", "em1025"},
    {"forest", "em1026"}, {"richard", "em1027"}, {"enrico", "em1028"},
};

bool CharacterIsModel(const char* character, const char* stem)
{
    if (!character || !stem) return false;
    if (strcmp(character, stem) == 0) return true;
    for (const auto& c : kCast) {
        if (strcmp(character, c[0]) != 0) continue;
        for (int i = 1; i < 4 && c[i]; ++i) if (strcmp(stem, c[i]) == 0) return true;
        return false;
    }
    return false;
}

bool IsCastModel(const char* stem)
{
    for (const auto& c : kCast) if (CharacterIsModel(c[0], stem)) return true;
    return false;
}

int VisemeOf(const char* name)
{
    static const char* const kNames[kVisemeCount] = {"X", "MBP", "FV", "AI", "E", "O", "U", "L", "S", "R"};
    for (int i = 0; i < kVisemeCount; ++i)
        if (name && strcmp(name, kNames[i]) == 0) return i;
    return -1;
}

void ApplyVisemes(Analysis& a, const std::vector<VisemeKey>& track)
{
    // each shape as (jaw 0..1, width -1..1, pucker 0..1)
    static const float kShape[kVisemeCount][3] = {
        {0.00f, 0.0f, 0.0f},     // X   rest
        {0.00f, -0.1f, 0.1f},    // MBP lips shut
        {0.12f, 0.2f, 0.0f},     // FV  lower lip to the teeth
        {0.85f, 0.25f, 0.0f},    // AI  wide open
        {0.38f, 0.9f, 0.0f},     // E   open, spread
        {0.55f, -0.6f, 0.5f},    // O   open, round
        {0.20f, -1.0f, 1.0f},    // U   small, round, forward
        {0.28f, 0.2f, 0.0f},     // L   slightly open
        {0.10f, 0.6f, 0.0f},     // S   teeth together, spread
        {0.22f, -0.5f, 0.6f},    // R   loose round
    };
    const size_t frames = a.open.size();
    a.jaw.assign(frames, 0.0f);
    a.width.assign(frames, 0.0f);
    a.pucker.assign(frames, 0.0f);
    float cur[3] = {0.0f, 0.0f, 0.0f};
    size_t k = 0;
    for (size_t i = 0; i < frames; ++i) {
        // the mouth moves toward the shape a little ahead of its sound
        const float t = (float)i / 60.0f + 0.03f;
        while (k + 1 < track.size() && track[k + 1].at <= t) ++k;
        const float* target = kShape[track.empty() || track[k].at > t ? kVisemeX : track[k].shape];
        // closing for m/b/p is quick, everything else eases
        const float rate = (track.empty() || track[k].shape != kVisemeMBP) ? 0.35f : 0.6f;
        for (int c = 0; c < 3; ++c) cur[c] += rate * (target[c] - cur[c]);
        // heard sound opens the jaw: silence keeps it nearly shut
        const float loud = std::min(1.0f, 0.25f + 1.2f * a.open[i]);
        a.jaw[i] = cur[0] * loud;
        a.width[i] = cur[1];
        a.pucker[i] = cur[2];
    }
}

bool IsFemaleModel(const char* stem)
{
    static const char* const kWomen[] = {"char11", "em1021", "char13", "em1023"};   // Jill, Rebecca
    for (const char* w : kWomen)
        if (stem && strcmp(stem, w) == 0) return true;
    return false;
}

Analysis Analyse(const short* pcm, unsigned int frames, int rate, int channels)
{
    Analysis out;
    if (!pcm || frames == 0 || rate <= 0 || channels <= 0) return out;
    std::vector<float> mono(frames);
    for (unsigned int i = 0; i < frames; ++i) {
        float s = 0.0f;
        for (int c = 0; c < channels; ++c) s += pcm[(size_t)i * channels + c];
        mono[i] = s / (32768.0f * channels);
    }
    // Loudness of the voiced band: a two-pole low-pass near 1 kHz keeps the
    // vowels (open mouth) and drops the hiss of s, f and t (4-8 kHz).
    const float k = 1.0f - expf(-2.0f * 3.14159265f * 1000.0f / rate);
    std::vector<float> low(frames);
    float y1 = 0.0f, y2 = 0.0f;
    for (unsigned int i = 0; i < frames; ++i) {
        y1 += k * (mono[i] - y1);
        y2 += k * (y1 - y2);
        low[i] = y2;
    }
    const unsigned int win = std::max(1, rate / 60);
    const unsigned int count = (frames + win - 1) / win;
    std::vector<float> db(count);
    for (unsigned int w = 0; w < count; ++w) {
        double e = 0.0;
        const unsigned int a = w * win, b = std::min(frames, a + win);
        for (unsigned int i = a; i < b; ++i) e += (double)low[i] * low[i];
        db[w] = 10.0f * log10f((float)(e / std::max(1u, b - a)) + 1e-10f);
    }
    std::vector<float> loud;
    for (float d : db) if (d > -60.0f) loud.push_back(d);
    if (loud.empty()) { out.open.assign(count, 0.0f); out.width.assign(count, 0.0f); return out; }
    std::sort(loud.begin(), loud.end());
    const float ref = loud[(size_t)(0.95f * (loud.size() - 1))];
    out.open.resize(count);
    float o = 0.0f;
    for (unsigned int w = 0; w < count; ++w) {
        const float target = std::min(1.0f, std::max(0.0f, (db[w] - (ref - 30.0f)) / 30.0f));
        o += (target > o ? 0.6f : 0.5f) * (target - o);      // quick to open, a little slower to close
        out.open[w] = o;
    }
    // Mouth width: the second-formant band (1.5-3 kHz: high in "ee", low in
    // "oo") against the first (250-1000 Hz), relative to the line's own
    // median so each voice is its own reference; only while the mouth is open.
    {
        // band-passes (RBJ biquads, 0 dB peak): ~1.4-3.2 kHz and ~300-1000 Hz,
        // each run twice for steeper skirts
        struct Band {
            float b0, b2, a1, a2, x1 = 0, x2 = 0, y1 = 0, y2 = 0, u1 = 0, u2 = 0, v1 = 0, v2 = 0;
            Band(float centre, float q, int rate) {
                const float w = 2.0f * 3.14159265f * centre / rate, alpha = sinf(w) / (2.0f * q), a0 = 1.0f + alpha;
                b0 = alpha / a0; b2 = -alpha / a0; a1 = -2.0f * cosf(w) / a0; a2 = (1.0f - alpha) / a0;
            }
            float operator()(float x) {
                const float y = b0 * x + b2 * x2 - a1 * y1 - a2 * y2;
                x2 = x1; x1 = x; y2 = y1; y1 = y;
                const float v = b0 * y + b2 * u2 - a1 * v1 - a2 * v2;
                u2 = u1; u1 = y; v2 = v1; v1 = v;
                return v;
            }
        };
        Band high(2100.0f, 1.0f, rate), first(550.0f, 0.8f, rate);
        std::vector<float> ratio(count, 0.0f);
        std::vector<double> eh(count, 0.0), el(count, 0.0);
        for (unsigned int i = 0; i < frames; ++i) {
            const float h = high(mono[i]), l = first(mono[i]);
            eh[i / win] += (double)h * h;
            el[i / win] += (double)l * l;
        }
        std::vector<float> voiced;
        for (unsigned int w = 0; w < count; ++w) {
            ratio[w] = 10.0f * log10f((float)((eh[w] + 1e-6) / (el[w] + 1e-6)));
            if (out.open[w] > 0.3f) voiced.push_back(ratio[w]);
        }
        out.width.assign(count, 0.0f);
        if (!voiced.empty()) {
            std::sort(voiced.begin(), voiced.end());
            const float mid = voiced[voiced.size() / 2];
            float wv = 0.0f;
            for (unsigned int w = 0; w < count; ++w) {
                const float gate = std::min(1.0f, std::max(0.0f, (out.open[w] - 0.1f) / 0.3f));
                const float target = gate * std::min(1.0f, std::max(-1.0f, (ratio[w] - mid) / 6.0f));
                wv += 0.35f * (target - wv);
                out.width[w] = wv;
            }
        }
    }
    // Median pitch over the loud frames (normalised autocorrelation, 70-400 Hz).
    const unsigned int n = (unsigned int)(rate * 0.04f);
    const int lagMin = rate / 400, lagMax = rate / 70;
    std::vector<float> pitches;
    const unsigned int hop = std::max(n, (unsigned int)(rate * 0.08f));
    for (unsigned int a = 0; a + n + lagMax < frames && pitches.size() < 60; a += hop) {
        const unsigned int w = a / win;
        if (w >= count || db[w] < ref - 12.0f) continue;
        std::vector<float> r(lagMax + 1, 0.0f);
        float best = 0.0f;
        for (int lag = lagMin; lag <= lagMax; ++lag) {
            double xy = 0.0, xx = 0.0, yy = 0.0;
            for (unsigned int i = 0; i < n; ++i) {
                const float p = mono[a + i], q = mono[a + i + lag];
                xy += p * q; xx += p * p; yy += q * q;
            }
            r[lag] = (float)(xy / std::sqrt(xx * yy + 1e-12));
            best = std::max(best, r[lag]);
        }
        // the period is the FIRST peak near the best one (its multiples
        // correlate as well and would read an octave low)
        int bestLag = 0;
        for (int lag = lagMin + 1; lag < lagMax && !bestLag; ++lag)
            if (r[lag] >= 0.9f * best && r[lag] >= r[lag - 1] && r[lag] >= r[lag + 1]) bestLag = lag;
        if (best > 0.5f && bestLag > 0) pitches.push_back((float)rate / bestLag);
    }
    if (!pitches.empty()) {
        std::sort(pitches.begin(), pitches.end());
        out.pitchHz = pitches[pitches.size() / 2];
    }
    return out;
}

void VoiceStarted(const char* path)
{
    if (!Enabled() || !path) return;
    char resolved[512], found[512];
    const char* actual = ResolveAssetRoot(path, resolved, sizeof(resolved));
    unsigned int generation;
    {
        std::lock_guard<std::mutex> lock(s_lock);
        if (!s_tableLoaded) LoadTable();
        s_line = Line();
        s_line.name = StemOfPath(path);
        s_active = true;
        s_start = std::chrono::steady_clock::now();
        generation = ++s_generation;
    }
    if (!AudioFile_Find(actual, found, sizeof(found))) return;
    std::string file(found), name = StemOfPath(path);
    std::vector<VisemeKey> track;
    {
        std::lock_guard<std::mutex> lock(s_lock);
        auto v = s_visemes.find(name);
        if (v != s_visemes.end()) track = v->second;
    }
    try { std::thread(AnalyseLine, generation, file, name, track).detach(); }
    catch (...) { AnalyseLine(generation, file, name, track); }
}

void VoiceStopped()
{
    std::lock_guard<std::mutex> lock(s_lock);
    s_active = false;
    ++s_generation;
}

int ChooseSpeaker(const Candidate* c, int n)
{
    std::lock_guard<std::mutex> lock(s_lock);
    if (!s_active || !s_line.ready || n <= 0) return -1;
    // a listed line: whose turn it is now (each character keeps the
    // instance it was given for the rest of the line)
    auto table = s_table.find(s_line.name);
    if (table != s_table.end()) {
        std::string who = table->second.front().who;
        for (const Turn& t : table->second)
            if (Now() + kLeadSeconds >= t.at) who = t.who;
        if (who != s_line.who) {
            s_line.who = who;
            auto known = s_line.cast.find(who);
            s_line.speakerChosen = known != s_line.cast.end();
            s_line.speaker = s_line.speakerChosen ? known->second : nullptr;
        }
    }
    if (s_line.speakerChosen) {
        // the line stays with its speaker; off screen, nobody else takes it
        for (int i = 0; i < n; ++i)
            if (c[i].key == s_line.speaker) return i;
        return -1;
    }
    // 1) the table; 2) the voice's sex, nearest the middle of the view
    // (angle off the view axis, then distance); 3) anybody, the same way.
    int best = -1;
    float bestScore = 1e30f;
    // a listed line belongs to its character alone (off screen or "none":
    // nobody moves)
    const int passes = table == s_table.end() ? 3 : 1;
    for (int pass = (table == s_table.end() ? 1 : 0); pass < passes && best < 0; ++pass) {
        for (int i = 0; i < n; ++i) {
            if (c[i].head[2] <= 0.0f) continue;
            if (pass == 0 && !CharacterIsModel(s_line.who.c_str(), c[i].stem)) continue;
            if (pass != 0 && c[i].still) continue;
            if (pass == 1 && (s_line.analysis.pitchHz <= 0.0f ||
                              IsFemaleModel(c[i].stem) != (s_line.analysis.pitchHz >= kFemalePitchHz))) continue;
            const float off = std::sqrt(c[i].head[0] * c[i].head[0] + c[i].head[1] * c[i].head[1]) / c[i].head[2];
            const float score = off + c[i].head[2] * 1e-5f;
            if (score < bestScore) { bestScore = score; best = i; }
        }
    }
    if (best >= 0) {
        s_line.speaker = c[best].key;
        s_line.speakerChosen = true;
        if (table != s_table.end()) s_line.cast[s_line.who] = c[best].key;
        static const bool log = std::getenv("RE1_GAMEPLAY_TEST_FILE") != nullptr;
        if (log) dbg_printf("[lip-sync] %s spoken by %s\n", s_line.name.c_str(), c[best].stem ? c[best].stem : "?");
    }
    return best;
}

bool LineRunning()
{
    std::lock_guard<std::mutex> lock(s_lock);
    return s_active && (!s_line.ready || Now() * 60.0 <= (double)s_line.analysis.open.size() + 30.0);
}

const void* Speaker()
{
    std::lock_guard<std::mutex> lock(s_lock);
    if (!s_active || !s_line.speakerChosen) return nullptr;
    // a line whose clip has run out has no speaker any more (half a second's grace)
    if (s_line.ready && Now() * 60.0 > (double)s_line.analysis.open.size() + 30.0) return nullptr;
    return s_line.speaker;
}

float JawAngle(const void* key)
{
    // review switch: RE1_LIP_SYNC_OPEN=0..1 holds every jaw open that much
    static const float forced = [] {
        const char* e = std::getenv("RE1_LIP_SYNC_OPEN");
        return e && e[0] ? std::min(1.0f, std::max(0.0f, (float)atof(e))) : -1.0f;
    }();
    if (forced >= 0.0f) return forced * kJawMaxRadians;
    std::lock_guard<std::mutex> lock(s_lock);
    if (!s_active || !s_line.ready || !s_line.speakerChosen || key != s_line.speaker) return 0.0f;
    const std::vector<float>& open = s_line.analysis.jaw.empty() ? s_line.analysis.open : s_line.analysis.jaw;
    if (open.empty()) return 0.0f;
    const double f = (Now() + kLeadSeconds) * 60.0;
    if (f < 0.0 || f >= (double)open.size() - 1) return 0.0f;
    const size_t i = (size_t)f;
    const float t = (float)(f - (double)i);
    return kJawMaxRadians * (open[i] + t * (open[i + 1] - open[i]));
}

float LipPucker(const void* key)
{
    static const float forced = [] {
        const char* e = std::getenv("RE1_LIP_SYNC_PUCKER");
        return e && e[0] ? std::min(1.0f, std::max(0.0f, (float)atof(e))) : -1.0f;
    }();
    if (forced >= 0.0f) return forced;
    std::lock_guard<std::mutex> lock(s_lock);
    if (!s_active || !s_line.ready || !s_line.speakerChosen || key != s_line.speaker) return 0.0f;
    const std::vector<float>& pucker = s_line.analysis.pucker;
    const double f = (Now() + kLeadSeconds) * 60.0;
    if (pucker.size() < 2 || f < 0.0 || f >= (double)pucker.size() - 1) return 0.0f;
    const size_t i = (size_t)f;
    const float t = (float)(f - (double)i);
    return pucker[i] + t * (pucker[i + 1] - pucker[i]);
}

float BlinkClosure(unsigned int seed, double t)
{
    // blinks 2-6 s apart (a hash of the face and the blink's number), each
    // a quarter of a second: the lid drops in a third of it, lifts in the rest
    if (t < 0.0) return 0.0f;
    double at = 0.5 + (seed % 1000) * 0.003;
    for (unsigned int k = 0; at <= t; ++k) {
        unsigned int h = seed * 2654435761u + k * 40503u;
        h ^= h >> 15; h *= 2246822519u; h ^= h >> 13;
        const double gap = 2.0 + 4.0 * (double)(h % 10000) / 10000.0;
        const double u = t - at;
        if (u < 0.25) {
            const double x = u < 0.08 ? u / 0.08 : 1.0 - (u - 0.08) / 0.17;
            return (float)(x * x * (3.0 - 2.0 * x));
        }
        at += gap;
    }
    return 0.0f;
}

float LidClosure(const void* key)
{
    static const float forced = [] {
        const char* e = std::getenv("RE1_BLINK_CLOSED");
        return e && e[0] ? std::min(1.0f, std::max(0.0f, (float)atof(e))) : -1.0f;
    }();
    if (forced >= 0.0f) return forced;
    static const bool on = [] { const char* e = std::getenv("RE1_BLINK"); return !(e && e[0] == '0'); }();
    if (!on) return 0.0f;
    static const auto start = std::chrono::steady_clock::now();
    const double t = std::chrono::duration<double>(std::chrono::steady_clock::now() - start).count();
    const unsigned int seed = (unsigned int)(((size_t)key >> 4) * 2654435761u);
    return BlinkClosure(seed, t);
}

float LipStretch(const void* key)
{
    static const float forced = [] {
        const char* e = std::getenv("RE1_LIP_SYNC_WIDTH");
        return e && e[0] ? std::min(1.0f, std::max(-1.0f, (float)atof(e))) : -2.0f;
    }();
    float w = 0.0f;
    if (forced > -2.0f) w = forced;
    else {
        std::lock_guard<std::mutex> lock(s_lock);
        if (!s_active || !s_line.ready || !s_line.speakerChosen || key != s_line.speaker) return 0.0f;
        const std::vector<float>& width = s_line.analysis.width;
        const double f = (Now() + kLeadSeconds) * 60.0;
        if (width.size() < 2 || f < 0.0 || f >= (double)width.size() - 1) return 0.0f;
        const size_t i = (size_t)f;
        const float t = (float)(f - (double)i);
        w = width[i] + t * (width[i + 1] - width[i]);
    }
    return w >= 0.0f ? w * kLipSpread : w * kLipRound;
}

void TestStart(const char* name, const Analysis& a)
{
    std::lock_guard<std::mutex> lock(s_lock);
    s_line = Line();
    s_line.name = Lower(name);
    s_line.analysis = a;
    s_line.ready = true;
    s_active = true;
    ++s_generation;
    s_tableLoaded = true;
}

void TestSetTime(double seconds) { s_testTime = seconds; }

}  // namespace LipSync
