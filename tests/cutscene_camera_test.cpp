// The cutscene camera: which authored shots are wide and frame nobody (they
// become a static cinematic shot), whom that shot is about, where it stands
// and when it pans.
// g++ -m32 -std=c++17 -O2 -ffunction-sections -fdata-sections -Isrc \
//   tests/cutscene_camera_test.cpp -Wl,--gc-sections -o build/test-cutscene-camera
#include "../src/game/ModernCamera.cpp"
#include <cassert>
#include <cstdio>
PlayerEntity g_playerEntity = {};
Entity g_EnemiesList[30] = {};
static const void* s_speaker = nullptr;
namespace LipSync { const void* Speaker() { return s_speaker; } bool LineRunning() { return s_speaker != nullptr; } }
bool ModernStairs_CameraGuideHeight(float*) { return false; }
static int s_installedFocal = 0;
void set_scene_render_param(int focal) { s_installedFocal = focal; }
int MatrixToCamera(MATRIX*) { return 0; }
void plat_debug_output(const char*) {}
BOOL plat_is_debugger_present() { return FALSE; }
DWORD plat_env_get(const char*, char*, DWORD) { return 0; }
void* g_omodel_table[14] = {};
static float s_wall = 1e9f;   // distance to the nearest wall behind the aim (1e9: an open room)
static bool s_onlyFloor = false;   // an open yard: nothing but the ground at y 0
static float s_ceiling = 0.0f;     // with s_onlyFloor: a ceiling at this height too (0: none)
float Room3D_Raycast(const float* from, const float* dir, float limit, int which)
{
    if (s_onlyFloor) {
        float hit = limit;
        const float planes[2] = { 0.0f, s_ceiling };
        for (int i = 0; i < (s_ceiling < 0.0f ? 2 : 1); ++i) {
            const float t = dir[1] != 0.0f ? (planes[i] - from[1]) / dir[1] : -1.0f;
            if (t > 0.0f && t < hit) hit = t;
        }
        return hit;
    }
    return which == 1 && s_wall < limit ? s_wall : limit;
}

static bool Near(float a, float b, float tolerance) { return fabsf(a - b) <= tolerance; }

static Shot Camera(float fromZ, float toZ, float focal)
{
    Shot s = {{0.0f, -1500.0f, fromZ}, {0.0f, -1500.0f, toZ}, focal};
    return s;
}

static void TestFraming()
{
    // a camera 5000 in front of the target looks straight along +z
    const Shot s = Camera(-5000.0f, 0.0f, 220.0f);
    float p[3];
    const float target[3] = {0.0f, -1500.0f, 0.0f};
    assert(Project(s, target, p) && Near(p[0], 0, 1e-3f) && Near(p[1], 0, 1e-3f) && Near(p[2], 5000, 1e-2f));
    const float right[3] = {1000.0f, -1500.0f, 0.0f}, below[3] = {0.0f, 0.0f, 0.0f};
    assert(Project(s, right, p) && Near(p[0], 44.0f, 1e-2f));           // x right
    assert(Project(s, below, p) && Near(p[1], 66.0f, 1e-2f));           // y down
    const float behind[3] = {0.0f, -1500.0f, -6000.0f};
    assert(!Project(s, behind, p));
    // a character 5000 away fills 2900 * 220 / 5000 of the 240 lines
    Actor a = {&g_EnemiesList[0], {0.0f, 0.0f, 0.0f}, false};
    assert(Near(FrameShare(s, a), 2900.0f * 220.0f / 5000.0f / 240.0f, 1e-3f));
    Actor off = {&g_EnemiesList[1], {9000.0f, 0.0f, 0.0f}, false};      // out of frame
    assert(FrameShare(s, off) == 0.0f);
}

static void TestWide()
{
    Actor near = {&g_EnemiesList[0], {0.0f, 0.0f, 0.0f}, false};
    Actor player = {&g_playerEntity, {600.0f, 0.0f, 0.0f}, true};
    Actor both[2] = {near, player};
    // close on the characters: framed
    assert(!WideShot(Camera(-5000.0f, 0.0f, 220.0f), both, 2));
    // the same people from across a big hall: wide
    assert(WideShot(Camera(-20000.0f, 0.0f, 220.0f), both, 2));
    // a long lens brings them back into a framed shot
    assert(!WideShot(Camera(-20000.0f, 0.0f, 1000.0f), both, 2));
    // nobody near the middle (a figure at the frame's edge does not count)
    Actor edge = {&g_EnemiesList[0], {3200.0f, 0.0f, 0.0f}, false};   // 141 of the 160 columns out
    assert(WideShot(Camera(-5000.0f, 0.0f, 220.0f), &edge, 1));
    // a close-up of an object: kept, whoever is (not) in it
    assert(!WideShot(Camera(-1500.0f, 0.0f, 220.0f), nullptr, 0));
    assert(WideShot(Camera(-6000.0f, 0.0f, 220.0f), nullptr, 0));
}

static void TestSubjects()
{
    g_playerEntity.position.x = 0; g_playerEntity.position.y = 0; g_playerEntity.position.z = 0;
    const Shot s = Camera(-20000.0f, 0.0f, 220.0f);
    Actor actors[4] = {{&g_playerEntity, {0.0f, 0.0f, 0.0f}, true},
                       {&g_EnemiesList[0], {3000.0f, 0.0f, 2000.0f}, false},
                       {&g_EnemiesList[1], {-3000.0f, 0.0f, 2000.0f}, false},
                       {&g_EnemiesList[2], {0.0f, 0.0f, -30000.0f}, false}};   // behind the authored camera
    float subjects[32][3];
    const float* speaker = nullptr;
    // the player and whoever the authored shot shows, at chest height
    s_speaker = nullptr;
    int n = CineSubjects(s, actors, 4, subjects, &speaker);
    assert(n == 3 && speaker == nullptr);
    assert(subjects[0][0] == 0.0f && Near(subjects[0][1], -0.62f * kCharacterHeight, 1e-2f));
    assert(subjects[1][0] == 3000.0f && subjects[2][0] == -3000.0f);
    // the speaker joins even when the authored shot does not show them
    s_speaker = &g_EnemiesList[2];
    n = CineSubjects(s, actors, 4, subjects, &speaker);
    assert(n == 4 && speaker == subjects[3] && speaker[2] == -30000.0f);
    // the aim: the group's middle, pulled halfway to the speaker
    s_speaker = &g_EnemiesList[1];
    n = CineSubjects(s, actors, 4, subjects, &speaker);
    float aim[3];
    CineAim(subjects, n, speaker, aim);
    assert(n == 3 && Near(aim[0], 0.5f * (0.0f + -3000.0f), 1e-2f) && Near(aim[2], 0.5f * (4000.0f / 3.0f + 2000.0f), 1e-2f));
    CineAim(subjects, n, nullptr, aim);
    assert(Near(aim[0], 0.0f, 1e-2f) && Near(aim[2], 4000.0f / 3.0f, 1e-2f));
    s_speaker = nullptr;
}

static void TestPlace()
{
    // one subject, the authored camera looking along +z from far behind
    const Shot s = Camera(-20000.0f, 0.0f, 220.0f);
    float subjects[1][3] = {{1000.0f, -0.62f * kCharacterHeight, 5000.0f}};
    const float aim[3] = {1000.0f, -0.62f * kCharacterHeight, 5000.0f};
    s_wall = 1e9f;
    PlaceCine(s, subjects, 1, aim);
    // on the authored line of sight (same x), behind the subject by the
    // distance that makes a character the configured share of the frame,
    // a little above the chest line, aimed at the subject
    const float want = kFocal * kCharacterHeight / (240.0f * kCineShare);
    assert(s_cine.valid && Near(s_cine.from[0], 1000.0f, 1.0f));
    assert(Near(s_cine.from[2], 5000.0f - want, 1.0f));
    assert(s_cine.from[1] < aim[1] && Near(s_cine.from[1], aim[1] - want * tanf(kCinePitch), 1.0f));
    assert(s_cineAim[0] == aim[0] && s_cineAim[1] == aim[1] && s_cineAim[2] == aim[2]);
    ApplyCine();
    assert(s_valid && s_wallClip == 0.0f && s_installedFocal == kFocal && s_to[2] == 5000.0f);
    // a wall close behind that spot: the camera stops short of it, still on the authored line
    s_wall = want * 0.95f;
    assert(PlaceCine(s, subjects, 1, aim));
    assert(Near(s_cine.from[2], 5000.0f - (s_wall - kWallMargin), 1.0f) && Near(s_cine.from[0], 1000.0f, 1.0f));
    // walls all round with too little room for the shot: declined, the last one stays
    const float kept = s_cine.from[2];
    s_wall = want * kCineLeastRoom * 0.5f;
    assert(!PlaceCine(s, subjects, 1, aim) && s_cine.from[2] == kept);
    s_wall = 1e9f;
    // two people far apart across the view: the camera backs off to fit both
    float pair[2][3] = {{-6000.0f, -1800.0f, 5000.0f}, {6000.0f, -1800.0f, 5000.0f}};
    const float middle[3] = {0.0f, -1800.0f, 5000.0f};
    PlaceCine(s, pair, 2, middle);
    float across = kFocal * (12000.0f + 1400.0f) / (320.0f * 0.8f);
    if (across > kCineMaxDistance) across = kCineMaxDistance;       // never further than the cap
    assert(across > want && Near(s_cine.from[2], 5000.0f - across, 1.0f));
}

static void TestHold()
{
    // inside a cut the camera does not move; the aim pans only once a
    // subject leaves the middle of the frame
    const Shot s = Camera(-20000.0f, 0.0f, 220.0f);
    float subjects[1][3] = {{0.0f, -1800.0f, 5000.0f}};
    const float aim[3] = {0.0f, -1800.0f, 5000.0f};
    s_wall = 1e9f;
    PlaceCine(s, subjects, 1, aim);
    const float from0 = s_cine.from[2];
    Shot view = {{s_cine.from[0], s_cine.from[1], s_cine.from[2]}, {s_cineAim[0], s_cineAim[1], s_cineAim[2]}, (float)kFocal};
    float p[3];
    const float nearby[3] = {400.0f, -1800.0f, 5000.0f};   // a small step sideways stays inside the middle
    assert(Project(view, nearby, p) && fabsf(p[0]) < 56.0f);
    const float away[3] = {3000.0f, -1800.0f, 5000.0f};    // a long walk leaves it
    assert(Project(view, away, p) && fabsf(p[0]) > 56.0f);
    assert(s_cine.from[2] == from0);
}

// A pan starts and stops without a jerk, and arrives.
static void TestEase()
{
    float x = 0.0f, speed = 0.0f, last = 0.0f, lastStep = 0.0f;
    for (int i = 0; i < 150; ++i) {
        Ease(&x, &speed, 1000.0f);
        const float step = x - last;
        assert(step >= -0.01f && fabsf(step - lastStep) < 8.0f && x < 1000.5f);
        last = x; lastStep = step;
    }
    assert(Near(x, 1000.0f, 2.0f));
}

// Nearly the same view: travel. Another side of the people: a cut.
static void TestGlide()
{
    s_wall = 1e9f;
    const Cine was = {{0.0f, -2300.0f, -5000.0f}, true, 0.0f};
    const float wasAim[3] = {0.0f, -1800.0f, 0.0f};
    s_cine = {{800.0f, -2300.0f, -4800.0f}, true, 0.0f};
    s_cineAim[0] = 300.0f; s_cineAim[1] = -1800.0f; s_cineAim[2] = 0.0f;
    assert(GlideCine(was, wasAim) && s_cine.from[0] == 0.0f && s_cineFromGoal[0] == 800.0f && s_cineAimGoal[0] == 300.0f);
    s_cine = {{5000.0f, -2300.0f, 0.0f}, true, 0.0f};
    s_cineAim[0] = 0.0f;
    assert(!GlideCine(was, wasAim) && s_cine.from[0] == 5000.0f);
}

// A statue on the authored line: hidden there, and the shot moves round it.
static void TestHidden()
{
    alignas(4) static unsigned char statue[256] = {};
    statue[0] = 1;
    *(int*)(statue + 0x3c) = 3000;                                  // between the eye and the person
    *(short*)(statue + 0x8a) = *(short*)(statue + 0x8e) = 600;
    const float eye[3] = {0.0f, -1800.0f, 0.0f}, feet[3] = {0.0f, 0.0f, 5000.0f}, beside[3] = {4000.0f, 0.0f, 5000.0f};
    assert(Near(Seen(eye, feet), 1.0f, 1e-3f));
    g_omodel_table[3] = statue;
    assert(Seen(eye, feet) < 0.6f && Near(Seen(eye, beside), 1.0f, 1e-3f));
    float subjects[1][3] = {{0.0f, -0.62f * kCharacterHeight, 5000.0f}};
    assert(PlaceCine(Camera(-20000.0f, 0.0f, 220.0f), subjects, 1, subjects[0]));
    assert(Near(Seen(s_cine.from, feet), 1.0f, 1e-3f) && s_cine.clip == 0.0f);
    // framed, but the statue hides the only person: a poor shot
    Actor a = {&g_EnemiesList[0], {0.0f, 0.0f, 5000.0f}, false};
    const Shot low = {{0.0f, -1500.0f, 0.0f}, {0.0f, -1500.0f, 5000.0f}, 220.0f};
    assert(PoorShot(low, &a, 1));
    // seen past it, and still too much of the frame is the statue
    const Shot across = {{0.0f, -1500.0f, 1500.0f}, {900.0f, -1500.0f, 6000.0f}, 220.0f};
    assert(Foreground(across, 2500.0f) > 0.3f && Foreground(low, 1000.0f) == 0.0f);
    // over its head, unless it reaches the ceiling
    const float high[3] = {0.0f, -2900.0f, 0.0f}, tallAt[3] = {0.0f, -2900.0f, 5000.0f};
    assert(!ObjectBetween(high, tallAt));
    *(short*)(statue + 0x8c) = 10000;
    assert(ObjectBetween(high, tallAt));
    g_omodel_table[3] = nullptr;
    // two people, one of them only head and shoulders at the bottom edge
    {
        const Shot down = {{0.0f, -6000.0f, 0.0f}, {0.0f, -1500.0f, 6000.0f}, 220.0f};
        Actor two[2] = {{&g_EnemiesList[0], {0.0f, 0.0f, 6000.0f}, false}, {&g_EnemiesList[1], {600.0f, 0.0f, 6400.0f}, false}};
        assert(!CutOff(down, two[0]) && !PoorShot(down, two, 2));
        two[1].feet[2] = 2500.0f;
        assert(CutOff(down, two[1]) && PoorShot(down, two, 2) && !PoorShot(down, two, 1));
    }
    assert(!PoorShot(low, &a, 1) && Foreground(across, 2500.0f) == 0.0f);
    Actor lens[2] = {a, {&g_EnemiesList[1], {200.0f, 0.0f, 700.0f}, false}};
    assert(PoorShot(low, lens, 2));                                 // somebody at the lens
    // the head above the picture
    const Shot feetOnly = {{0.0f, -300.0f, 1400.0f}, {0.0f, -300.0f, 5000.0f}, 220.0f};
    assert(PoorShot(feetOnly, &a, 1));
    // one well framed, the other beside them without a head
    const Shot tilted = {{0.0f, -1000.0f, 0.0f}, {0.0f, -1000.0f, 5000.0f}, 220.0f};
    Actor pair[2] = {a, {&g_EnemiesList[1], {900.0f, 0.0f, 2400.0f}, false}};
    pair[0].feet[2] = 7000.0f;
    assert(!PoorShot(tilted, pair, 1) && PoorShot(tilted, pair, 2));
}

// One person behind another is hidden from there; a conversation is covered
// speaker by speaker, and the camera never crosses the line between them.
static void TestCover()
{
    Actor pair[2] = {{&g_playerEntity, {0.0f, 0.0f, 0.0f}, true}, {&g_EnemiesList[0], {0.0f, 0.0f, 2000.0f}, false}};
    const float eye[3] = {0.0f, -2000.0f, -4000.0f}, aside[3] = {3000.0f, -2000.0f, -2500.0f};
    assert(SeenPast(eye, pair[1].feet, pair, 2) < 0.3f && Near(SeenPast(aside, pair[1].feet, pair, 2), 1.0f, 1e-3f));
    assert(Near(SeenPast(eye, pair[0].feet, pair, 2), 1.0f, 1e-3f));

    s_shotCut = false; s_cutsceneWas = true; s_cineFocus = nullptr; s_talkLine.on = false;
    s_cine = {{4000.0f, -2300.0f, 1000.0f}, true, 0.0f};
    s_cineAge = kCoverTicks - 1;
    s_speaker = &g_EnemiesList[0];
    for (int i = 0; i < 10; ++i) assert(!CoverTalk(pair, 2, 2));       // the shot on screen is too young
    s_cineAge = kCoverTicks;
    assert(CoverTalk(pair, 2, 2) && s_cineFocus == s_speaker && s_talkLine.on);
    assert(!CoverTalk(pair, 2, 2));                                     // already on them
    float subject[1][3] = {{0.0f, -0.62f * kCharacterHeight, 2000.0f}};
    s_wall = 1e9f;
    const float side = s_talkLine.side;
    assert(PlaceCine(Camera(-20000.0f, 0.0f, 220.0f), subject, 1, subject[0], subject[0], nullptr, pair, 2, kCoverShare));
    assert(LineSide(s_talkLine, s_cine.from) * side >= 0.0f);
    assert(SeenPast(s_cine.from, pair[1].feet, pair, 2) > 0.9f);
    // a headless back beside the face is looming; far off, behind or at the edge it is not
    const Shot tight = {{0.0f, -1600.0f, -2500.0f}, {0.0f, -1600.0f, 0.0f}, 220.0f};
    const float face[3] = {0.0f, -1800.0f, 0.0f};
    Actor near_ = {&g_EnemiesList[0], {450.0f, 0.0f, -1200.0f}, false};
    near_.height = 4100.0f;
    assert(Looming(tight, face, &near_, 1));
    near_.feet[0] = 1100.0f; assert(!Looming(tight, face, &near_, 1));   // the edge
    near_.feet[0] = 450.0f; near_.feet[2] = 1500.0f; assert(!Looming(tight, face, &near_, 1));
    s_speaker = nullptr;                                                // silence: back to the group
    s_cineAge = 1000;
    int ticks = 0;
    while (!CoverTalk(pair, 2, 2)) assert(++ticks < 200);
    assert(s_cineFocus == nullptr && ticks >= kCoverSilence - 2);
    s_talkLine.on = false; s_cutsceneWas = false; s_cine.valid = false;
}

// Somebody walking out past the lens is let go; the rest keep the shot.
static void TestLeaving()
{
    s_cine = {{0.0f, -2300.0f, 0.0f}, true, 0.0f};
    s_cineAim[0] = 0.0f; s_cineAim[1] = -1800.0f; s_cineAim[2] = 6000.0f;
    const float pair[2][3] = {{500.0f, -1800.0f, 6000.0f}, {1500.0f, -1800.0f, 1200.0f}};
    float kept[32][3];
    const float* speaker = pair[1];
    assert(StillInShot(pair, 2, &speaker, kept) == 1 && kept[0][0] == 500.0f && speaker == nullptr);
    speaker = pair[0];
    assert(StillInShot(pair, 2, &speaker, kept) == 1 && speaker == kept[0]);
    s_cine.valid = false;
}

// 3:03 camera 5, the helicopter's view of the pad, aims below the ground: in
// the open it stays as it is; under a roof it comes down to just below it, and
// never under the floor.
static void TestInsideRoom()
{
    const Shot pad = {{27090.0f, -5382.0f, 17802.0f}, {19386.0f, 3060.0f, 16488.0f}, 257.0f};
    float from[3] = {};
    g_playerEntity.position.y = 0;
    s_onlyFloor = true;
    assert(!InsideRoom(pad, from));
    s_ceiling = -4500.0f;
    assert(InsideRoom(pad, from));
    assert(from[1] < -3000.0f && from[1] > -4500.0f);
    s_ceiling = 0.0f;
    s_onlyFloor = false;
}

int main()
{
    TestInsideRoom();
    TestLeaving();
    TestCover();
    TestEase();
    TestGlide();
    TestHidden();
    TestFraming();
    TestWide();
    TestSubjects();
    TestPlace();
    TestHold();
    printf("cutscene_camera_test: PASS\n");
    return 0;
}
