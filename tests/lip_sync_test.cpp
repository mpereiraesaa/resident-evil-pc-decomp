// LipSync: the voice analysis (mouth opening envelope, mouth width, pitch),
// the mouth shapes blended into jaw / width / pucker curves, the blink
// clock, and the choice of speaker among the drawn characters with the
// jaw angle, lip stretch and pucker it hands out.
// g++ -m32 -std=c++17 -O2 -ffunction-sections -fdata-sections -Isrc \
//   tests/lip_sync_test.cpp -Wl,--gc-sections -pthread -o build/test-lip-sync
#include "../src/game/LipSync.cpp"
#include <cassert>
#include <cstdio>
#include <random>

BOOL plat_is_debugger_present() { return TRUE; }
void plat_debug_output(const char*) {}
DWORD plat_env_get(const char*, char*, DWORD) { return 0; }
const char* ResolveAssetRoot(const char* path, char*, size_t) { return path; }
int AudioFile_Find(const char*, char*, size_t) { return 0; }
int AudioFile_Load(const char*, AudioFileData* out) { memset(out, 0, sizeof(*out)); return 0; }

static const int kRate = 22050;

// A voice: a harmonic tone at `f0` whose loudness rises and falls at 4
// syllables a second, with a silent gap and a hiss (an "s") at the end.
static std::vector<short> Voice(float f0, float seconds)
{
    std::vector<short> pcm((size_t)(seconds * kRate));
    std::mt19937 rng(7);
    std::uniform_real_distribution<float> noise(-1.0f, 1.0f);
    float hp = 0.0f, prev = 0.0f;
    for (size_t i = 0; i < pcm.size(); ++i) {
        const float t = (float)i / kRate;
        float s = 0.0f;
        if (t < 1.0f) {
            const float syllable = 0.5f - 0.5f * cosf(2.0f * 3.14159265f * 4.0f * t);
            for (int h = 1; h <= 6; ++h) s += sinf(2.0f * 3.14159265f * f0 * h * t) / h;
            s *= 0.35f * syllable;
        } else if (t >= 1.5f && t < 1.8f) {
            const float n = noise(rng);          // noise differenced twice: a sibilant's 4-8 kHz hiss
            s = 0.18f * (n - 2.0f * prev + hp);
            hp = prev;
            prev = n;
        }
        pcm[i] = (short)std::max(-32767.0f, std::min(32767.0f, s * 32767.0f));
    }
    return pcm;
}

static float At(const LipSync::Analysis& a, float seconds) { return a.open[(size_t)(seconds * 60.0f)]; }

static void TestAnalysis()
{
    std::vector<short> man = Voice(118.0f, 2.0f), woman = Voice(224.0f, 2.0f);
    LipSync::Analysis a = LipSync::Analyse(man.data(), (unsigned)man.size(), kRate, 1);
    LipSync::Analysis b = LipSync::Analyse(woman.data(), (unsigned)woman.size(), kRate, 1);
    assert(a.open.size() == (man.size() + kRate / 60 - 1) / (kRate / 60));
    fprintf(stderr, "pitch man %.1f Hz, woman %.1f Hz\n", a.pitchHz, b.pitchHz);
    assert(std::fabs(a.pitchHz - 118.0f) < 8.0f);
    assert(std::fabs(b.pitchHz - 224.0f) < 12.0f);
    // syllable peaks at 0.125 + k/4 s open the mouth, the troughs between close it
    for (int k = 0; k < 4; ++k) {
        assert(At(a, 0.125f + 0.25f * k + 0.02f) > 0.6f);
        assert(At(a, 0.25f * k + 0.01f) < 0.35f);
    }
    assert(At(a, 1.3f) < 0.05f);              // silence
    float hiss = 0.0f;
    for (float t = 1.55f; t < 1.75f; t += 1.0f / 60.0f) hiss = std::max(hiss, At(a, t));
    fprintf(stderr, "open at a sibilant %.2f\n", hiss);
    assert(hiss < 0.35f);                     // an "s" barely opens the jaw
    // stereo input reads like its mono mix
    std::vector<short> stereo(man.size() * 2);
    for (size_t i = 0; i < man.size(); ++i) stereo[2 * i] = stereo[2 * i + 1] = man[i];
    LipSync::Analysis c = LipSync::Analyse(stereo.data(), (unsigned)man.size(), kRate, 2);
    assert(c.open.size() == a.open.size() && std::fabs(c.pitchHz - a.pitchHz) < 1.0f);
    // nothing in, nothing out
    assert(LipSync::Analyse(nullptr, 0, kRate, 1).open.empty());
    std::vector<short> quiet(kRate, 0);
    LipSync::Analysis q = LipSync::Analyse(quiet.data(), (unsigned)quiet.size(), kRate, 1);
    assert(q.pitchHz == 0.0f && q.open.size() == 61 && q.open[30] == 0.0f);   // 22050 / 367-sample windows
}

// A held vowel at 120 Hz: harmonics shaped by two formants (F1, F2).
static std::vector<short> Vowel(float f1, float f2, float seconds)
{
    std::vector<short> pcm((size_t)(seconds * kRate));
    for (size_t i = 0; i < pcm.size(); ++i) {
        const float t = (float)i / kRate;
        float s = 0.0f;
        for (int h = 1; h * 120.0f < 4000.0f; ++h) {
            const float f = h * 120.0f;
            const float g = 1.0f / (1.0f + powf((f - f1) / 120.0f, 2.0f)) + 0.6f / (1.0f + powf((f - f2) / 200.0f, 2.0f));
            s += g * sinf(2.0f * 3.14159265f * f * t);
        }
        pcm[i] = (short)std::max(-32767.0f, std::min(32767.0f, 0.2f * s * 32767.0f));
    }
    return pcm;
}

static void TestWidth()
{
    // "oo" (F2 low) then "ee" (F2 high) at the same loudness
    std::vector<short> oo = Vowel(300.0f, 800.0f, 1.0f), ee = Vowel(300.0f, 2300.0f, 1.0f);
    std::vector<short> line(oo);
    line.insert(line.end(), ee.begin(), ee.end());
    LipSync::Analysis a = LipSync::Analyse(line.data(), (unsigned)line.size(), kRate, 1);
    assert(a.width.size() == a.open.size());
    float round = 0.0f, spread = 0.0f;
    for (int w = 20; w < 50; ++w) round += a.width[w] / 30.0f;
    for (int w = 80; w < 110; ++w) spread += a.width[w] / 30.0f;
    fprintf(stderr, "width oo %.2f, ee %.2f\n", round, spread);
    assert(round < -0.4f && spread > 0.3f);
    // silence keeps the mouth's width at rest
    std::vector<short> quiet(kRate, 0);
    LipSync::Analysis q = LipSync::Analyse(quiet.data(), (unsigned)quiet.size(), kRate, 1);
    assert(q.width.size() == q.open.size() && q.width[30] == 0.0f);
    // the stretch follows the speaker's width: spread up to kLipSpread, round to -kLipRound
    int who = 1;
    LipSync::Candidate c[1] = {{&who, "char10", {0.0f, 0.0f, 3000.0f}}};
    LipSync::Analysis held;
    held.open.assign(60, 0.8f);
    held.width.assign(60, 1.0f);
    held.pitchHz = 120.0f;
    LipSync::TestStart("v002_01", held);
    LipSync::TestSetTime(0.3);
    assert(LipSync::ChooseSpeaker(c, 1) == 0);
    assert(std::fabs(LipSync::LipStretch(&who) - LipSync::kLipSpread) < 1e-5f);
    held.width.assign(60, -1.0f);
    LipSync::TestStart("v002_02", held);
    assert(LipSync::ChooseSpeaker(c, 1) == 0);
    assert(std::fabs(LipSync::LipStretch(&who) + LipSync::kLipRound) < 1e-5f);
    int other = 2;
    assert(LipSync::LipStretch(&other) == 0.0f);
    LipSync::VoiceStopped();
    assert(LipSync::LipStretch(&who) == 0.0f);
}

static void TestVisemes()
{
    assert(LipSync::VisemeOf("MBP") == LipSync::kVisemeMBP && LipSync::VisemeOf("U") == LipSync::kVisemeU);
    assert(LipSync::VisemeOf("Q") == -1 && LipSync::VisemeOf(nullptr) == -1);
    // "boo" said loudly for a second: lips shut, then round and forward;
    // then a wide "ah"; then silence
    LipSync::Analysis a;
    a.open.assign(150, 0.0f);
    for (int i = 0; i < 120; ++i) a.open[i] = 0.8f;
    LipSync::ApplyVisemes(a, {{0.0f, LipSync::kVisemeMBP}, {0.2f, LipSync::kVisemeU},
                             {1.0f, LipSync::kVisemeAI}, {2.0f, LipSync::kVisemeX}});
    assert(a.jaw.size() == 150 && a.width.size() == 150 && a.pucker.size() == 150);
    assert(a.jaw[8] < 0.02f);                                  // lips shut
    assert(a.pucker[50] > 0.9f && a.width[50] < -0.9f);        // "oo": round, forward
    assert(a.jaw[50] < 0.25f);
    assert(a.jaw[100] > 0.75f && a.pucker[100] < 0.1f);        // "ah": wide open
    assert(a.jaw[140] < 0.05f);                                // silence: shut again
    // a loud shape in a quiet stretch opens the jaw only a little
    LipSync::Analysis q;
    q.open.assign(60, 0.0f);
    LipSync::ApplyVisemes(q, {{0.0f, LipSync::kVisemeAI}});
    assert(q.jaw[50] < 0.3f && q.jaw[50] > 0.1f);
    // the speaker's jaw and pucker follow the curves
    int who = 1;
    LipSync::Candidate c[1] = {{&who, "char11", {0.0f, 0.0f, 3000.0f}}};
    a.pitchHz = 220.0f;
    LipSync::TestStart("v003_01", a);
    LipSync::TestSetTime(50.0 / 60.0 - LipSync::kLeadSeconds);
    assert(LipSync::ChooseSpeaker(c, 1) == 0);
    assert(std::fabs(LipSync::LipPucker(&who) - a.pucker[50]) < 1e-4f);
    assert(std::fabs(LipSync::JawAngle(&who) - a.jaw[50] * LipSync::kJawMaxRadians) < 1e-4f);
    int other = 2;
    assert(LipSync::LipPucker(&other) == 0.0f);
    LipSync::VoiceStopped();
}

static void TestBlink()
{
    // every few seconds, each a quarter of a second, fully shut at its peak
    int blinks = 0;
    float peak = 0.0f;
    bool shut = false;
    for (double t = 0.0; t < 60.0; t += 0.01) {
        const float c = LipSync::BlinkClosure(12345u, t);
        assert(c >= 0.0f && c <= 1.0f);
        peak = std::max(peak, c);
        if (c > 0.5f && !shut) ++blinks;
        shut = c > 0.5f;
    }
    assert(blinks >= 10 && blinks <= 30 && peak > 0.95f);
    int together = 0;                                  // two faces keep their own clocks
    for (double t = 0.0; t < 60.0; t += 0.01)
        together += LipSync::BlinkClosure(12345u, t) > 0.5f && LipSync::BlinkClosure(777u, t) > 0.5f;
    assert(together < 20);
    assert(LipSync::BlinkClosure(12345u, -1.0) == 0.0f);
}

static void TestSpeaker()
{
    assert(LipSync::IsFemaleModel("char11") && LipSync::IsFemaleModel("em1023"));
    assert(!LipSync::IsFemaleModel("char10") && !LipSync::IsFemaleModel(nullptr));
    int chris = 1, jill = 2, barry = 3, zombie = 4;
    // Chris in the middle of the view, Jill off to the side, Barry behind the camera
    LipSync::Candidate c[3] = {{&chris, "char10", {0.0f, -100.0f, 3000.0f}},
                               {&jill, "char11", {1500.0f, -100.0f, 3000.0f}},
                               {&barry, "em1022", {0.0f, 0.0f, -500.0f}}};
    LipSync::Analysis line;
    line.open.assign(120, 0.5f);
    line.pitchHz = 220.0f;                    // a woman's line
    LipSync::TestStart("v001_01", line);
    LipSync::TestSetTime(0.5);
    assert(LipSync::JawAngle(&jill) == 0.0f);   // nobody chosen yet
    assert(LipSync::ChooseSpeaker(c, 3) == 1);
    assert(std::fabs(LipSync::JawAngle(&jill) - 0.5f * LipSync::kJawMaxRadians) < 1e-5f);
    assert(LipSync::JawAngle(&chris) == 0.0f && LipSync::JawAngle(&zombie) == 0.0f);
    // the choice sticks for the line, even when the order changes
    LipSync::Candidate swapped[2] = {c[1], c[0]};
    assert(LipSync::ChooseSpeaker(swapped, 2) == 0);
    // off screen (a camera cut), the line is nobody else's
    LipSync::Candidate others[1] = {c[0]};
    assert(LipSync::ChooseSpeaker(others, 1) == -1);
    assert(LipSync::JawAngle(&chris) == 0.0f);
    assert(LipSync::ChooseSpeaker(c, 3) == 1);
    // a man's line: the man nearest the middle; Barry behind the camera never speaks
    line.pitchHz = 120.0f;
    LipSync::TestStart("v001_02", line);
    assert(LipSync::ChooseSpeaker(c, 3) == 0);
    LipSync::Candidate onlyBarry[1] = {c[2]};
    LipSync::TestStart("v001_03", line);
    assert(LipSync::ChooseSpeaker(onlyBarry, 1) == -1);
    // no woman in view for a woman's line: the nearest anybody
    line.pitchHz = 230.0f;
    LipSync::TestStart("v001_04", line);
    LipSync::Candidate men[2] = {c[0], c[2]};
    assert(LipSync::ChooseSpeaker(men, 2) == 0);
    // the table names the speaker outright: a model stem or a character
    LipSync::s_table["v001_05"] = {{0.0, "char10"}};
    LipSync::TestStart("v001_05", line);
    assert(LipSync::ChooseSpeaker(c, 3) == 0);
    assert(LipSync::Speaker() == &chris);
    LipSync::s_table["v001_07"] = {{0.0, "barry"}};
    line.pitchHz = 120.0f;
    LipSync::TestStart("v001_07", line);
    assert(LipSync::ChooseSpeaker(c, 3) == -1);   // Barry is behind the camera: nobody else takes his line
    assert(LipSync::Speaker() == nullptr);
    LipSync::Candidate barryInView = {&barry, "em1022", {200.0f, 0.0f, 2500.0f}};
    LipSync::Candidate withBarry[3] = {c[0], c[1], barryInView};
    assert(LipSync::ChooseSpeaker(withBarry, 3) == 2);
    LipSync::s_table["v001_08"] = {{0.0, "none"}};
    LipSync::TestStart("v001_08", line);
    assert(LipSync::ChooseSpeaker(withBarry, 3) == -1);
    // a clip with two speakers: Jill until 1 s, then Barry; each keeps the
    // instance found for it when its turn comes back
    LipSync::s_table["v001_09"] = {{0.0, "jill"}, {1.0, "barry"}, {2.0, "jill"}};
    LipSync::TestStart("v001_09", line);
    LipSync::TestSetTime(0.5);
    assert(LipSync::ChooseSpeaker(withBarry, 3) == 1 && LipSync::Speaker() == &jill);
    assert(LipSync::JawAngle(&barry) == 0.0f);
    LipSync::TestSetTime(1.5);
    assert(LipSync::ChooseSpeaker(withBarry, 3) == 2 && LipSync::Speaker() == &barry);
    assert(LipSync::JawAngle(&jill) == 0.0f && LipSync::JawAngle(&barry) > 0.0f);
    LipSync::TestSetTime(2.5);
    assert(LipSync::ChooseSpeaker(withBarry, 3) == 1);
    LipSync::TestSetTime(0.25);
    assert(LipSync::CharacterIsModel("jill", "char11") && LipSync::CharacterIsModel("jill", "em1021"));
    assert(LipSync::CharacterIsModel("wesker", "em1024") && LipSync::CharacterIsModel("em1024", "em1024"));
    assert(!LipSync::CharacterIsModel("jill", "char13") && !LipSync::CharacterIsModel("wesker", ""));
    assert(!LipSync::CharacterIsModel("none", "char10") && !LipSync::CharacterIsModel(nullptr, "char10"));
    // the dying Barry has a model of his own and speaks with Barry's voice
    assert(LipSync::CharacterIsModel("barry", "em102a") && !LipSync::CharacterIsModel("wesker", "em102a"));
    assert(LipSync::IsCastModel("em1027") && LipSync::IsCastModel("char12") && !LipSync::IsCastModel("em1029") &&
           !LipSync::IsCastModel(nullptr));
    // the jaw follows the envelope, ahead by the lead, and rests after the line
    LipSync::Analysis ramp;
    for (int i = 0; i < 60; ++i) ramp.open.push_back(i / 59.0f);
    ramp.pitchHz = 120.0f;
    LipSync::TestStart("v001_06", ramp);
    assert(LipSync::ChooseSpeaker(c, 3) == 0);
    LipSync::TestSetTime(0.25);
    const float expect = (float)((0.25 + LipSync::kLeadSeconds) * 60.0 / 59.0) * LipSync::kJawMaxRadians;
    assert(std::fabs(LipSync::JawAngle(&chris) - expect) < 1e-4f);
    LipSync::TestSetTime(1.5);
    assert(LipSync::JawAngle(&chris) == 0.0f);
    LipSync::TestSetTime(0.25);
    LipSync::VoiceStopped();
    assert(LipSync::JawAngle(&chris) == 0.0f);
    assert(LipSync::ChooseSpeaker(c, 3) == -1);
}

int main()
{
    TestAnalysis();
    TestSpeaker();
    TestWidth();
    TestVisemes();
    TestBlink();
    printf("lip_sync_test: PASS\n");
    return 0;
}
