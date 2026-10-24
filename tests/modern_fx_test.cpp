// ModernFx: blood lands on the floor and on walls, wounds ride their joint,
// explosions leave a scorch mark, enemy types bleed the right colour,
// casings bounce and settle, and the laser sight is drawn for one frame.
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
    assert(s.landed >= 5);
    int onWall = 0;
    for (const auto& q : Quads()) {
        float c[3]; QuadCentre(q, c);
        if (std::fabs(c[0] - (s_wallX - 1.5f)) < 0.5f) ++onWall;
    }
    assert(onWall >= 5);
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

// A fresh wound pumps spurts from the hit spot, then the wound fades off
// the body; blood is a deep red, not a bright paint.
static void TestWoundPulsesThenFades() {
    ModernFx::ClearAll();
    s_wall = false;
    JointStruct joints[2] = {};
    for (auto& j : joints) { j.world.m[0][0] = j.world.m[1][1] = j.world.m[2][2] = 4096; }
    joints[1].world.t[1] = -1000; joints[1].world.t[2] = 3000;
    Entity e = {};
    e.jointsStructs = joints; e.jointCount = 2;
    const float p[3] = {0, -1000, 3000}, d[3] = {0, 0, 1};
    ModernFx::Wound(&e, 1, p, d, ModernFx::kBloodRed);
    const int before = ModernFx::GetStats().spawned;
    for (int i = 0; i < 60; ++i) { ModernFx::UpdateAttachments(&e); ModernFx::Frame(1 / 60.0f); }
    const int spurts = ModernFx::GetStats().spawned - before;
    assert(spurts >= 6 && spurts <= 30);
    const int after1s = ModernFx::GetStats().spawned;
    for (int i = 0; i < 60; ++i) { ModernFx::UpdateAttachments(&e); ModernFx::Frame(1 / 60.0f); }
    assert(ModernFx::GetStats().spawned == after1s);        // the pulses stop
    bool wound = false;
    for (const auto& q : Quads()) wound |= q.rgba[0] > 0 && q.rgba[0] < 0.4f && q.rgba[1] < 0.03f;
    assert(wound);
    Run(31.0f);
    assert(Quads().empty());                                 // gone from the body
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

static int s_landedCalls = 0;
static float s_landedAt[3];
static bool s_landedShell = false;
static void Landed(const float p[3], bool shell, float) {
    ++s_landedCalls; s_landedShell = shell;
    for (int k = 0; k < 3; ++k) s_landedAt[k] = p[k];
}

static void TestCasingBouncesAndSettles() {
    ModernFx::ClearAll();
    s_wall = false;
    ModernFx::SetCasingLanded(Landed);
    const float p[3] = {0, -2200, 3000}, v[3] = {1200, -1500, 0};
    ModernFx::Casing(p, v, false, 0.0f);
    Run(3.0f);
    assert(s_landedCalls == 1 && !s_landedShell);           // one landing call, however many bounces
    assert(std::fabs(s_landedAt[1]) < 2 && s_landedAt[0] > 500);
    std::vector<ModernFx::ViewQuad> q = Quads();
    assert(q.size() == 1);                                   // still lying there
    float c[3]; QuadCentre(q[0], c);
    Run(0.5f);
    std::vector<ModernFx::ViewQuad> later = Quads();
    float c2[3]; QuadCentre(later[0], c2);
    assert(std::fabs(c2[0] - c[0]) < 0.01f && std::fabs(c2[1] - c[1]) < 0.01f && c[1] > -3);   // at rest on the floor
    float uv[4][2]; ModernFx::CellUV(ModernFx::kCasingCell, uv);
    assert(q[0].uv[0][1] == uv[0][1] && q[0].uv[0][0] == uv[0][0]);   // the brass case art
    const float len = std::hypot(q[0].v[1][0] - q[0].v[0][0], q[0].v[1][1] - q[0].v[0][1]);
    const float wid = std::hypot(q[0].v[3][0] - q[0].v[0][0], q[0].v[3][1] - q[0].v[0][1]);
    assert(len > 2 * wid);                                   // a case, not a dot
    int w = 0, h = 0;
    const unsigned char* px = ModernFx::AtlasPixels(&w, &h);
    assert(w == 256 && h == 512);
    const unsigned char* mid = px + (((ModernFx::kCasingCell / 4) * 64 + 26) * 256 + (ModernFx::kCasingCell % 4) * 64 + 32) * 4;
    assert(mid[3] > 200 && mid[0] > mid[2]);                 // opaque, brass coloured
    ModernFx::Casing(p, v, true, 0.0f);
    Run(3.0f);
    assert(s_landedCalls == 2 && s_landedShell);
    Run(10.0f);
    assert(Quads().empty());                                 // they do not stay forever
    ModernFx::SetCasingLanded(nullptr);
}

static void TestLaserDrawsOneFrame() {
    ModernFx::ClearAll();
    const float from[3] = {200, -1500, 1500}, to[3] = {0, -1500, 6000};
    ModernFx::Laser(from, to);
    ModernFx::SetPixelScale(0, 10);
    assert(Quads().empty());                                 // no screen scale yet: nothing
    ModernFx::Laser(from, to);
    ModernFx::SetPixelScale(1.0f / 1000.0f, 10);
    std::vector<ModernFx::ViewQuad> q = Quads();
    assert(q.size() == 3);                                   // beam, halo, core
    for (auto& v : q) assert(v.blend == ModernFx::kAdd);
    float c[3]; QuadCentre(q[2], c);
    assert(c[2] < 6000 && c[2] > 5990);                      // the dot sits just off the surface
    const float halo = q[1].v[1][0] - q[1].v[0][0];
    assert(std::fabs(halo - 11.0f * c[2] / 1000.0f) < 0.5f);  // 11 px at any depth
    assert(Quads().empty());                                 // gone unless redrawn
    // a muzzle behind the near plane is clipped, not dropped
    const float behind[3] = {0, -1500, 5};
    ModernFx::Laser(behind, to);
    q = Quads();
    assert(q.size() == 3 && q[0].v[0][2] >= 10.0f);
}

static void TestBulletHolesStay() {
    ModernFx::ClearAll();
    s_wall = true; s_wallX = 3000;
    const float p[3] = {3000, -1500, 5000}, d[3] = {1, 0, 0};
    ModernFx::BulletHole(p, d, 1.0f);
    Run(120.0f);                                            // blood would be long gone
    std::vector<ModernFx::ViewQuad> q = Quads();
    assert(q.size() == 1);
    float c[3]; QuadCentre(q[0], c);
    assert(c[0] < 3000 && c[0] > 2995);                     // on the wall, just in front of it
    for (int k = 0; k < 4; ++k) assert(std::fabs(q[0].v[k][0] - c[0]) < 0.01f);   // flat on the wall plane
    for (int i = 0; i < 100; ++i) ModernFx::BulletHole(p, d, 1.0f);
    assert(Quads().size() == 80);                           // the oldest make way
    ModernFx::ClearAll();                                   // a new room
    assert(Quads().empty());
    s_wall = false;
}

static void TestWallDust() {
    ModernFx::ClearAll();
    const float p[3] = {0, -1500, 5000}, n[3] = {0, 0, -1};
    ModernFx::Dust(p, n, 1.0f);
    assert(ModernFx::GetStats().spawned >= 9);
    Run(1.5f);
    assert(Quads().empty());
}

int main() {
    TestBloodColours();
    TestBloodLandsOnFloor();
    TestBloodSplatsOnWall();
    TestWoundFollowsJoint();
    TestWoundPulsesThenFades();
    TestExplosionScorch();
    TestPausedFrameHoldsState();
    TestCasingBouncesAndSettles();
    TestLaserDrawsOneFrame();
    TestWallDust();
    TestBulletHolesStay();
    std::printf("modern_fx_test: ok\n");
    return 0;
}
