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
namespace LipSync { const void* Speaker() { return s_speaker; } }
bool ModernStairs_CameraGuideHeight(float*) { return false; }
static int s_installedFocal = 0;
void set_scene_render_param(int focal) { s_installedFocal = focal; }
int MatrixToCamera(MATRIX*) { return 0; }
void plat_debug_output(const char*) {}
BOOL plat_is_debugger_present() { return FALSE; }
DWORD plat_env_get(const char*, char*, DWORD) { return 0; }
static float s_wall = 1e9f;   // distance to the nearest wall behind the aim (1e9: an open room)
float Room3D_Raycast(const float*, const float*, float limit, int which) { return which == 1 && s_wall < limit ? s_wall : limit; }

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

int main()
{
    TestFraming();
    TestWide();
    TestSubjects();
    TestPlace();
    TestHold();
    printf("cutscene_camera_test: PASS\n");
    return 0;
}
