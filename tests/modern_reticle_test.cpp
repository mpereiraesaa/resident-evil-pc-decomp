// ModernReticle: visibility while aiming, focus (bloom settling, opening on a
// shot or a swinging view), the weapon shapes, the enemy tint and the hit
// markers.
// g++ -m32 -std=c++17 -O2 -ffunction-sections -fdata-sections -Isrc \
//   tests/modern_reticle_test.cpp -Wl,--gc-sections -o build/test-modern-reticle
#include "../src/game/ModernReticle.cpp"
#include <cassert>
#include <cstdio>

static double s_clock = 100;
double ModernFx::Clock() { return s_clock; }

static const float kPoint[3] = {0, -1500, 5000};
static std::vector<ModernReticle::ScreenQuad> s_quads;

// One 60 Hz frame of aiming with `weapon` at heading `yaw`.
static void Frame(unsigned int weapon, float yaw = 0, bool onEnemy = false) {
    s_clock += 1.0 / 60.0;
    ModernReticle::Aim(weapon, kPoint, onEnemy, yaw, 0);
    ModernReticle::Collect(1.0f, 1000.0f, s_quads);
}

static float Extent() {   // farthest stroke corner from the centre
    float m = 0;
    for (auto& q : s_quads)
        for (auto& p : q.p) m = std::fmax(m, std::sqrt(p[0] * p[0] + p[1] * p[1]));
    return m;
}

static void TestVisibility() {
    ModernReticle::Reset();
    float p[3];
    assert(!ModernReticle::Visible(p));
    Frame(2);
    assert(ModernReticle::Visible(p) && p[1] == -1500 && p[2] == 5000);
    ModernReticle::Collect(1.0f, 1000.0f, s_quads);   // aim released: frames pass without Aim
    ModernReticle::Collect(1.0f, 1000.0f, s_quads);
    assert(!s_quads.empty());                         // a frame of slack (30 Hz logic, 60 Hz frames)
    ModernReticle::Collect(1.0f, 1000.0f, s_quads);
    assert(!ModernReticle::Visible(p));
    ModernReticle::Collect(1.0f, 1000.0f, s_quads);
    assert(s_quads.empty());
}

static void TestFocusAndKick() {
    ModernReticle::Reset();
    Frame(2);
    assert(ModernReticle::Bloom() > 0.95f);        // raising the gun starts open
    const float open = Extent();
    for (int i = 0; i < 90; ++i) Frame(2);         // 1.5 s held still
    assert(ModernReticle::Bloom() < 0.05f);
    const float tight = Extent();
    assert(tight < open - 15);
    ModernReticle::Fired(2);
    const float afterPistol = ModernReticle::Bloom();
    assert(afterPistol > 0.5f);
    for (int i = 0; i < 90; ++i) Frame(2);
    ModernReticle::Fired(4);                       // magnum kicks harder
    assert(ModernReticle::Bloom() > afterPistol);
    // a swinging view holds the reticle open
    for (int i = 0; i < 90; ++i) Frame(4, i * 0.03f);   // ~1.8 rad/s
    assert(ModernReticle::Bloom() > 0.6f);
}

// Focus is real: the stray a shot may take follows the drawn gap and is
// exactly zero once the reticle has settled (the round lands on the dot).
static void TestSpreadFollowsFocus() {
    ModernReticle::Reset();
    Frame(2);
    const float open = ModernReticle::SpreadRadians(2);
    assert(open > 0.025f && open < 0.035f);
    assert(ModernReticle::SpreadRadians(4) > open);            // magnum strays more
    assert(ModernReticle::SpreadRadians(6) == 0);              // flamethrower: no stray
    for (int i = 0; i < 120; ++i) Frame(2);
    assert(ModernReticle::SpreadRadians(2) == 0.0f);
    // the drawn gap is the spread on screen: 8 px + tan(spread) * focal
    ModernReticle::Fired(2);
    const float spread = ModernReticle::SpreadRadians(2);
    ModernReticle::Collect(1.0f, 1000.0f, s_quads);
    float inner = 1e9f;
    for (auto& q : s_quads) {
        float lo = 1e9f, hi = -1e9f;
        for (auto& p : q.p) { lo = std::fmin(lo, p[0]); hi = std::fmax(hi, p[0]); }
        if (lo < 0 && hi > 0) continue;                       // the centre dot
        for (auto& p : q.p) if (std::fabs(p[1]) < 3) inner = std::fmin(inner, std::fabs(p[0]));
    }
    assert(std::fabs(inner - (8 + std::tan(spread) * 1000.0f - 0.75f - 0.5f)) < 2.5f);
}

static void TestShapes() {
    // pistol: 4 ticks and the centre dot, outline + colour
    ModernReticle::Reset();
    Frame(2);
    assert(s_quads.size() == 2 * 5);
    // shotgun: four arcs + four gap ticks, plus centre dot; ring follows the focal length
    ModernReticle::Reset();
    for (int i = 0; i < 120; ++i) Frame(3);
    assert(s_quads.size() == 2 * (4 * 8 + 4 + 1));
    const float ring = Extent();
    assert(std::fabs(ring - (std::tan(0.075f) * 1000.0f + 4 + 1.5f)) < 4);
    // launchers: three ticks, the range ladder and the dot
    ModernReticle::Reset();
    Frame(7);
    assert(s_quads.size() == 2 * 7);
    // flamethrower: a ring and a dot
    ModernReticle::Reset();
    Frame(6);
    assert(s_quads.size() == 2 * 29);
}

static void TestEnemyTintAndHitMarkers() {
    ModernReticle::Reset();
    for (int i = 0; i < 30; ++i) Frame(2, 0, true);
    const ModernReticle::ScreenQuad& stroke = s_quads.back();
    assert(stroke.rgba[0] > 0.95f && stroke.rgba[1] < 0.1f && stroke.rgba[3] > 0.95f);   // saturated over an enemy
    for (int i = 0; i < 30; ++i) Frame(2, 0, false);
    const ModernReticle::ScreenQuad& idle = s_quads.back();
    assert(idle.rgba[0] > 0.85f && idle.rgba[1] > 0.15f && idle.rgba[1] < 0.3f && idle.rgba[3] < 0.9f);   // laser red
    const size_t base = s_quads.size();
    ModernReticle::Hit(false, false);
    Frame(2);
    assert(s_quads.size() == base + 8);
    assert(s_quads.back().rgba[1] == 1);                        // body: white
    for (int i = 0; i < 15; ++i) Frame(2);                      // 0.25 s: gone
    assert(s_quads.size() == base);
    ModernReticle::Hit(true, true);
    for (int i = 0; i < 15; ++i) Frame(2);                      // a kill lingers
    assert(s_quads.size() == base + 8 && s_quads.back().rgba[1] < 0.3f);
    ModernReticle::Hit(true, false);
    Frame(2);
    assert(s_quads.back().rgba[1] > 0.5f && s_quads.back().rgba[2] < 0.3f);   // head: orange
}

static void TestAtlas() {
    int w = 0, h = 0;
    const unsigned char* px = ModernReticle::AtlasPixels(&w, &h);
    assert(w == 128 && h == 128);
    assert(px[(32 * 128 + 32) * 4 + 3] == 255);        // bar core
    assert(px[(0 * 128 + 32) * 4 + 3] < 10);           // bar edge feathered out
    assert(px[(32 * 128 + 96) * 4 + 3] == 255);        // dot centre
    assert(px[(2 * 128 + 66) * 4 + 3] == 0);           // dot corner empty
}

int main() {
    TestVisibility();
    TestFocusAndKick();
    TestSpreadFollowsFocus();
    TestShapes();
    TestEnemyTintAndHitMarkers();
    TestAtlas();
    std::printf("modern_reticle_test: ok\n");
    return 0;
}
