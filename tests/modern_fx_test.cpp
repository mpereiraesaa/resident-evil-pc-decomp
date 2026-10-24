// ModernFx: blood lands on the floor and on walls, wounds ride their joint,
// explosions leave a scorch mark, and enemy types bleed the right colour.
// g++ -m32 -std=c++17 -O2 -ffunction-sections -fdata-sections -Isrc \
//   tests/modern_fx_test.cpp -Wl,--gc-sections -o build/test-modern-fx
#include "../src/game/ModernFx.cpp"
#include <cassert>
#include <cstdio>

// A single wall plane at x = s_wallX when enabled; the room mesh otherwise misses.
static bool s_wall = false;
static float s_wallX = 0;
float Room3D_Raycast(const float o[3], const float d[3], float maxDistance, int) {
    if (!s_wall || std::fabs(d[0]) < 1e-6f) return maxDistance + 1;
    float t = (s_wallX - o[0]) / d[0];
    return t >= 0 ? t : maxDistance + 1;
}

static const float kIdentity[9] = {1, 0, 0, 0, 1, 0, 0, 0, 1};
static const float kZero[3] = {0, 0, 0};

static void Run(float seconds) {
    for (float t = 0; t < seconds; t += 1 / 60.0f) ModernFx::Frame(1 / 60.0f);
}

static std::vector<ModernFx::ViewQuad> Quads() {
    std::vector<ModernFx::ViewQuad> out;
    ModernFx::Collect(kIdentity, kZero, out);
    return out;
}

static void QuadCentre(const ModernFx::ViewQuad& q, float c[3]) {
    for (int k = 0; k < 3; ++k) c[k] = (q.v[0][k] + q.v[1][k] + q.v[2][k] + q.v[3][k]) * 0.25f;
}

static void TestBloodColours() {
    assert(ModernFx::BloodColorFor(0x01) == ModernFx::kBloodRed);      // zombie
    assert(ModernFx::BloodColorFor(0x06) == ModernFx::kBloodGreen);    // hunter
    assert(ModernFx::BloodColorFor(0x03) == ModernFx::kBloodYellow);   // spider
    assert(ModernFx::BloodColorFor(0x0C) == ModernFx::kBloodDark);     // tyrant
}

static void TestBloodLandsOnFloor() {
    ModernFx::ClearAll();
    s_wall = false;
    const float p[3] = {0, -1500, 5000}, d[3] = {0, 0, 1};
    ModernFx::BloodHit(p, d, 1.0f, ModernFx::kBloodRed, 0.0f);
    ModernFx::Stats s = ModernFx::GetStats();
    assert(s.spawned > 20 && s.particles > 20);
    Run(3.0f);
    s = ModernFx::GetStats();
    assert(s.particles == 0);                 // everything landed or faded
    assert(s.landed >= 10 && s.decals == s.landed);
    for (const auto& q : Quads())              // floor splats lie just above y = 0
        for (int k = 0; k < 4; ++k) assert(q.v[k][1] > -2.0f && q.v[k][1] < -1.0f);
}

static void TestBloodSplatsOnWall() {
    ModernFx::ClearAll();
    s_wall = true; s_wallX = 600;
    const float p[3] = {0, -1500, 5000}, d[3] = {1, 0, 0};
    ModernFx::BloodHit(p, d, 1.0f, ModernFx::kBloodRed, 1e6f);
    Run(1.5f);
    ModernFx::Stats s = ModernFx::GetStats();
    assert(s.landed >= 8);
    int onWall = 0;
    for (const auto& q : Quads()) {
        float c[3]; QuadCentre(q, c);
        if (std::fabs(c[0] - (s_wallX - 1.5f)) < 0.5f) ++onWall;
    }
    assert(onWall >= 8);
    s_wall = false;
}

static void TestWoundFollowsJoint() {
    ModernFx::ClearAll();
    JointStruct joints[2] = {};
    for (auto& j : joints) { j.world.m[0][0] = j.world.m[1][1] = j.world.m[2][2] = 4096; }
    joints[1].world.t[0] = 1000; joints[1].world.t[1] = -1000; joints[1].world.t[2] = 3000;
    Entity e = {};
    e.jointsStructs = joints; e.jointCount = 2;
    const float p[3] = {1000, -1000, 3000}, d[3] = {0, 0, 1};
    ModernFx::Wound(&e, 1, p, d, ModernFx::kBloodRed);
    auto before = Quads();
    assert(before.size() == 1);
    float c0[3]; QuadCentre(before[0], c0);
    assert(std::fabs(c0[0] - 1000) < 1 && std::fabs(c0[1] + 1000) < 1);
    joints[1].world.t[0] += 500;              // the body moves; the wound goes with it
    ModernFx::UpdateAttachments(&e);
    auto after = Quads();
    assert(after.size() == 1);
    float c1[3]; QuadCentre(after[0], c1);
    assert(std::fabs(c1[0] - 1500) < 1 && std::fabs(c1[1] + 1000) < 1);
    ModernFx::ForgetEntity(&e);
    assert(Quads().empty());
}

static void TestExplosionScorch() {
    ModernFx::ClearAll();
    const float p[3] = {0, -800, 4000};
    ModernFx::Explosion(p, 1.0f, 0.0f);
    Run(4.0f);                                 // fireballs and smoke are gone
    ModernFx::Stats s = ModernFx::GetStats();
    assert(s.particles == 0 && s.decals == 1);
    auto q = Quads();
    assert(q.size() == 1);
    float c[3]; QuadCentre(q[0], c);
    assert(std::fabs(c[1] + 2) < 0.5f && std::fabs(c[2] - 4000) < 0.5f);
}

static void TestPausedFrameHoldsState() {
    ModernFx::ClearAll();
    const float p[3] = {0, -1500, 5000}, d[3] = {0, 0, 1};
    ModernFx::BloodHit(p, d, 1.0f, ModernFx::kBloodRed, 0.0f);
    int alive = ModernFx::GetStats().particles;
    ModernFx::Frame(0.0f);                     // menus / pause pass dt = 0
    assert(ModernFx::GetStats().particles == alive && ModernFx::GetStats().landed == 0);
}

int main() {
    TestBloodColours();
    TestBloodLandsOnFloor();
    TestBloodSplatsOnWall();
    TestWoundFollowsJoint();
    TestExplosionScorch();
    TestPausedFrameHoldsState();
    std::printf("modern_fx_test: ok\n");
    return 0;
}
