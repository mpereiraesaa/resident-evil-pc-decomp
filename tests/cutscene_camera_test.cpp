// The cutscene camera: which authored shots are wide and frame nobody (they
// become the shoulder view), what that view turns to, and where it stands.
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
float Room3D_Raycast(const float*, const float*, float limit, int) { return limit; }   // an open room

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

static void TestSubject()
{
    g_playerEntity.position.x = 0; g_playerEntity.position.y = 0; g_playerEntity.position.z = 0;
    s_walk[0] = s_walk[1] = 0.0f;
    const Shot s = Camera(-20000.0f, 0.0f, 220.0f);
    Actor actors[3] = {{&g_playerEntity, {0.0f, 0.0f, 0.0f}, true},
                       {&g_EnemiesList[0], {3000.0f, 0.0f, 2000.0f}, false},
                       {&g_EnemiesList[1], {-3000.0f, 0.0f, 2000.0f}, false}};
    float t[3];
    // the speaker
    s_speaker = &g_EnemiesList[1];
    Subject(s, actors, 3, t);
    assert(t[0] == -3000.0f && t[1] == -kEyeHeight && t[2] == 2000.0f);
    // the player speaking: not a subject; the others in the authored shot
    s_speaker = &g_playerEntity;
    Subject(s, actors, 3, t);
    assert(t[0] == 0.0f && t[2] == 2000.0f && t[1] == -kEyeHeight);
    // a scripted walk: ahead of the player
    s_speaker = nullptr;
    s_walk[0] = 0.0f; s_walk[1] = 30.0f;
    Subject(s, actors, 3, t);
    assert(Near(t[0], 0.0f, 1e-3f) && Near(t[2], 4000.0f, 1e-2f));
    s_walk[1] = 0.0f;
    // nobody else: what the authored shot looks at ...
    const Shot away = {{0.0f, -1500.0f, -20000.0f}, {5000.0f, -1500.0f, 0.0f}, 220.0f};
    Subject(away, actors, 1, t);
    assert(t[0] == 5000.0f && t[1] == -1500.0f && t[2] == 0.0f);
    // ... unless that is the player: where they face (heading 0 walks +x)
    Subject(s, actors, 1, t);
    assert(Near(t[0], 4000.0f, 1e-2f) && Near(t[2], 0.0f, 1e-2f));
}

static void TestShoulder()
{
    g_playerEntity.position.x = 1000; g_playerEntity.position.y = 0; g_playerEntity.position.z = 0;
    const float target[3] = {1000.0f, -kEyeHeight, 8000.0f};      // straight ahead along +z at eye height
    ShoulderLook(target);
    // behind the player (away from the target), at the boom's length, a
    // shoulder's width to the right, looking at the target
    assert(Near(s_from[2], -kDistance * cosf(0.5f * kDefaultPitch), 2.0f));
    assert(fabsf(fabsf(s_from[0] - 1000.0f) - kShoulder) < 2.0f);
    assert(s_from[1] < -kEyeHeight);                                // a little above eye height, looking down
    assert(s_to[0] == target[0] && s_to[2] == target[2]);
    assert(s_valid && s_wallClip == 0.0f && s_installedFocal == kFocal);
}

int main()
{
    TestFraming();
    TestWide();
    TestSubject();
    TestShoulder();
    printf("cutscene_camera_test: PASS\n");
    return 0;
}
