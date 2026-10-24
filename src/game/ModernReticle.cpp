// Port addition; no original executable addresses. See ModernReticle.h.
#include "ModernReticle.h"
#include "ModernFx.h"

#include <cmath>
#include <cstdlib>
#include <cstring>

namespace ModernReticle {
namespace {

const float kPi = 3.14159265f;
enum Style { kTicks, kHeavyTicks, kCone, kLadder, kRing };
enum Cell { kBar = 0, kDot = 1 };

unsigned char s_atlas[128 * 128 * 4];
bool s_atlasBuilt = false;

unsigned int s_weapon = 0;
float s_point[3] = {0, 0, 0};
bool s_onEnemy = false;
float s_yaw = 0, s_pitch = 0;
float s_bloom = 1;          // 0 steady .. 1.3 just fired
float s_turn = 0;           // smoothed view swing (rad/s)
float s_redness = 0;        // eases toward 1 over an enemy
double s_lastAim = -1, s_aimStart = -1, s_lastCollect = -1;
// Rendered frames since the last Aim: the reticle drops the moment the gun
// does, at any effect time scale and frame pacing.
int s_framesSinceAim = 1000;
double s_hitAt = -1;
bool s_hitHead = false, s_hitKill = false;

Style StyleOf(unsigned int w) {
    switch (w) {
    case 3: return kCone;
    case 4: case 5: return kHeavyTicks;
    case 6: return kRing;
    case 7: case 8: case 9: case 10: return kLadder;
    default: return kTicks;
    }
}

float Smooth(float a, float b, float x) {
    float t = (x - a) / (b - a);
    t = t < 0 ? 0 : t > 1 ? 1 : t;
    return t * t * (3 - 2 * t);
}

void BuildAtlas() {
    std::memset(s_atlas, 0, sizeof s_atlas);
    for (int y = 0; y < 64; ++y)
        for (int x = 0; x < 64; ++x) {
            const float u = (x + 0.5f) / 64.0f, v = (y + 0.5f) / 64.0f;
            // bar: solid core, a quarter of the width feathered each side
            // (the quads are drawn 1.5 px wider than the stroke for that)
            const float across = 1 - Smooth(0.25f, 0.5f, std::fabs(v - 0.5f));
            const float along = 1 - Smooth(0.42f, 0.5f, std::fabs(u - 0.5f));
            const float bar = across * along;
            // dot: disc with a soft rim
            const float r = std::sqrt((u - 0.5f) * (u - 0.5f) + (v - 0.5f) * (v - 0.5f));
            const float dot = 1 - Smooth(0.32f, 0.48f, r);
            const int cells[2][2] = {{0, 0}, {64, 0}};
            const float a[2] = {bar, dot};
            for (int c = 0; c < 2; ++c) {
                unsigned char* px = s_atlas + ((cells[c][1] + y) * 128 + cells[c][0] + x) * 4;
                px[0] = px[1] = px[2] = 255;
                px[3] = (unsigned char)(a[c] * 255.0f + 0.5f);
            }
        }
    s_atlasBuilt = true;
}

void CellUV(int cell, float uv[4][2]) {
    const float inset = 0.5f / 128.0f;
    const float u0 = (cell % 2) * 0.5f + inset, v0 = (cell / 2) * 0.5f + inset;
    const float u1 = u0 + 0.5f - 2 * inset, v1 = v0 + 0.5f - 2 * inset;
    uv[0][0] = u0; uv[0][1] = v0; uv[1][0] = u1; uv[1][1] = v0;
    uv[2][0] = u1; uv[2][1] = v1; uv[3][0] = u0; uv[3][1] = v1;
}

struct Painter {
    std::vector<ScreenQuad>& out;
    float px;
    float rgba[4];
    // A stroke from (x0,y0) to (x1,y1), reference pixels, `w` wide.
    void Bar(float x0, float y0, float x1, float y1, float w) {
        float dx = x1 - x0, dy = y1 - y0;
        const float len = std::sqrt(dx * dx + dy * dy);
        if (len < 1e-3f) return;
        dx /= len; dy /= len;
        const float half = 0.5f * (w * px + 1.5f), ext = 0.75f;   // device px
        const float ax = x0 * px - dx * ext, ay = y0 * px - dy * ext;
        const float bx = x1 * px + dx * ext, by = y1 * px + dy * ext;
        const float nx = -dy * half, ny = dx * half;
        ScreenQuad q;
        q.p[0][0] = ax + nx; q.p[0][1] = ay + ny;
        q.p[1][0] = bx + nx; q.p[1][1] = by + ny;
        q.p[2][0] = bx - nx; q.p[2][1] = by - ny;
        q.p[3][0] = ax - nx; q.p[3][1] = ay - ny;
        CellUV(kBar, q.uv);
        std::memcpy(q.rgba, rgba, sizeof q.rgba);
        out.push_back(q);
    }
    void Dot(float x, float y, float d) {
        const float h = 0.5f * (d * px + 1.0f);
        ScreenQuad q;
        q.p[0][0] = x * px - h; q.p[0][1] = y * px - h;
        q.p[1][0] = x * px + h; q.p[1][1] = y * px - h;
        q.p[2][0] = x * px + h; q.p[2][1] = y * px + h;
        q.p[3][0] = x * px - h; q.p[3][1] = y * px + h;
        CellUV(kDot, q.uv);
        std::memcpy(q.rgba, rgba, sizeof q.rgba);
        out.push_back(q);
    }
    void Arc(float r, float a0, float a1, int segments, float w) {
        for (int i = 0; i < segments; ++i) {
            const float t0 = a0 + (a1 - a0) * i / segments, t1 = a0 + (a1 - a0) * (i + 1) / segments;
            Bar(std::cos(t0) * r, std::sin(t0) * r, std::cos(t1) * r, std::sin(t1) * r, w);
        }
    }
};

// The reticle's strokes, painted twice: a dark outline pass, then the colour.
// spreadPx: the real shot spread (SpreadRadians) on screen, reference px.
void Shape(Painter& p, Style style, float bloom, float spreadPx, float focalPx, bool outline, bool laser) {
    const float o = outline ? 2.0f : 0.0f;   // outline widens every stroke
    switch (style) {
    case kTicks: case kHeavyTicks: {
        const bool heavy = style == kHeavyTicks;
        const float g = 8 + spreadPx, l = heavy ? 16.0f : 14.0f, w = (heavy ? 3.5f : 2.5f) + o;
        p.Bar(g, 0, g + l, 0, w); p.Bar(-g, 0, -g - l, 0, w);
        p.Bar(0, g, 0, g + l, w); p.Bar(0, -g, 0, -g - l, w);
        if (!laser) p.Dot(0, 0, 4 + o);
        break;
    }
    case kCone: {
        // ModernAim's pellet strips reach ~0.075 rad off the centre line
        const float r = std::tan(0.075f) * focalPx / p.px + spreadPx, w = 2.5f + o;
        for (int q = 0; q < 4; ++q) {
            const float c = q * kPi / 2 + kPi / 4;
            p.Arc(r, c - 0.55f, c + 0.55f, 8, w);
        }
        for (int q = 0; q < 4; ++q) {   // short inward ticks at the gaps
            const float c = q * kPi / 2, cx = std::cos(c), sy = std::sin(c);
            p.Bar(cx * (r - 8), sy * (r - 8), cx * (r + 4), sy * (r + 4), w);
        }
        if (!laser) p.Dot(0, 0, 4 + o);
        break;
    }
    case kLadder: {
        const float g = 12 + spreadPx, w = 2.5f + o;
        p.Bar(g, 0, g + 16, 0, w); p.Bar(-g, 0, -g - 16, 0, w);
        p.Bar(0, g, 0, g + 14, w);
        // range marks below for the arcing rounds
        p.Bar(-10, g + 25, 10, g + 25, w);
        p.Bar(-6.5f, g + 39, 6.5f, g + 39, w);
        p.Bar(-3.5f, g + 52, 3.5f, g + 52, w);
        if (!laser) p.Dot(0, 0, 4 + o);
        break;
    }
    case kRing: {
        const float r = 30 + 14 * bloom, w = 2.5f + o;
        p.Arc(r, 0, 2 * kPi, 28, w);
        p.Dot(0, 0, 4 + o);
        break;
    }
    }
}

void HitMarker(Painter& p, float age, bool head, bool kill, bool outline) {
    const float life = kill ? 0.4f : 0.2f;
    if (age < 0 || age > life) return;
    const float pop = 1 + 0.3f * (1 - Smooth(0, 0.08f, age));
    const float r1 = 12 * pop, r2 = (kill ? 30.0f : 24.0f) * pop, w = (kill ? 4.0f : 3.0f) + (outline ? 2.0f : 0.0f);
    for (int q = 0; q < 4; ++q) {
        const float a = q * kPi / 2 + kPi / 4, c = std::cos(a), s = std::sin(a);
        p.Bar(c * r1, s * r1, c * r2, s * r2, w);
    }
}

}  // namespace

bool Enabled() {
    static int on = -1;
    if (on < 0) { const char* e = std::getenv("RE1_MODERN_RETICLE"); on = !(e && e[0] == '0'); }
    return on != 0;
}

bool LaserEnabled() {
    static int on = -1;
    if (on < 0) { const char* e = std::getenv("RE1_AIM_LASER"); on = !(e && e[0] == '0'); }
    return on != 0 && Enabled();
}

void Aim(unsigned int weapon, const float point[3], bool onEnemy, float yaw, float pitch) {
    const double now = ModernFx::Clock();
    const bool fresh = s_framesSinceAim > 2 || weapon != s_weapon;
    if (fresh) {
        s_bloom = 1; s_turn = 0; s_aimStart = now; s_redness = 0;
    } else {
        const float dt = (float)(now - s_lastAim);
        if (dt > 1e-4f) {
            float dy = yaw - s_yaw;
            while (dy > kPi) dy -= 2 * kPi;
            while (dy < -kPi) dy += 2 * kPi;
            const float rate = std::sqrt(dy * dy + (pitch - s_pitch) * (pitch - s_pitch)) / dt;
            s_turn += (rate - s_turn) * (1 - std::exp(-dt / 0.06f));
        }
    }
    s_weapon = weapon;
    std::memcpy(s_point, point, sizeof s_point);
    s_onEnemy = onEnemy;
    s_yaw = yaw; s_pitch = pitch;
    s_lastAim = now;
    s_framesSinceAim = 0;
}

void Fired(unsigned int weapon) {
    const float kick = (weapon >= 3 && weapon <= 5) ? 1.0f : weapon >= 6 && weapon <= 10 ? 0.7f : 0.55f;
    s_bloom = std::fmin(1.3f, s_bloom + kick);
}

void Hit(bool head, bool kill) {
    s_hitAt = ModernFx::Clock();
    s_hitHead = head;
    s_hitKill = kill;
}

bool Visible(float point[3]) {
    if (!Enabled() || s_framesSinceAim > 2) return false;
    if (point) std::memcpy(point, s_point, sizeof s_point);
    return true;
}

float Bloom() { return s_bloom; }

float SpreadRadians(unsigned int weapon) {
    // Widest stray (radians) at full bloom; nothing once the aim has settled.
    static const float kMax[5] = {0.03f, 0.04f, 0.02f, 0.03f, 0.0f};   // by Style
    const float b = s_bloom < 0.02f ? 0.0f : std::fmin(s_bloom, 1.3f);
    return kMax[StyleOf(weapon)] * b;
}

void Reset() {
    s_lastAim = s_aimStart = s_lastCollect = s_hitAt = -1;
    s_framesSinceAim = 1000;
    s_bloom = 1; s_turn = 0; s_redness = 0;
}

void Collect(float pixel, float focalPx, std::vector<ScreenQuad>& out) {
    out.clear();
    const double now = ModernFx::Clock();
    const float dt = s_lastCollect < 0 ? 0 : (float)std::fmin(now - s_lastCollect, 0.1);
    s_lastCollect = now;
    const bool visible = Visible(nullptr);
    ++s_framesSinceAim;
    if (!visible) return;
    // Focus: bloom settles over ~0.4 s held still; a swinging view holds it open.
    const float swing = std::fmin(1.0f, s_turn * 0.5f);
    s_bloom = swing + (s_bloom - swing) * std::exp(-dt / 0.28f);
    if (s_bloom < swing) s_bloom = swing;
    s_redness += ((s_onEnemy ? 1.0f : 0.0f) - s_redness) * (1 - std::exp(-dt / 0.06f));
    const float fadeIn = Smooth(0, 0.12f, (float)(now - s_aimStart));
    const Style style = StyleOf(s_weapon);
    const bool laser = LaserEnabled() && style != kRing;
    Painter p{out, pixel, {0, 0, 0, 0.45f * fadeIn}};
    const float spreadPx = std::tan(SpreadRadians(s_weapon)) * focalPx / pixel;
    Shape(p, style, s_bloom, spreadPx, focalPx, true, laser);
    const float white[3] = {0.95f, 0.95f, 0.92f}, red[3] = {1.0f, 0.26f, 0.2f};
    for (int k = 0; k < 3; ++k) p.rgba[k] = white[k] + (red[k] - white[k]) * s_redness;
    p.rgba[3] = 0.92f * fadeIn;
    Shape(p, style, s_bloom, spreadPx, focalPx, false, laser);
    // hit marker
    const float age = s_hitAt < 0 ? -1 : (float)(now - s_hitAt);
    const float life = s_hitKill ? 0.4f : 0.2f;
    if (age >= 0 && age <= life) {
        const float fade = 1 - Smooth(life * 0.5f, life, age);
        p.rgba[0] = 0; p.rgba[1] = 0; p.rgba[2] = 0; p.rgba[3] = 0.5f * fade;
        HitMarker(p, age, s_hitHead, s_hitKill, true);
        if (s_hitKill) { p.rgba[0] = 1; p.rgba[1] = 0.18f; p.rgba[2] = 0.12f; }
        else if (s_hitHead) { p.rgba[0] = 1; p.rgba[1] = 0.6f; p.rgba[2] = 0.15f; }
        else { p.rgba[0] = 1; p.rgba[1] = 1; p.rgba[2] = 1; }
        p.rgba[3] = fade;
        HitMarker(p, age, s_hitHead, s_hitKill, false);
    }
}

const unsigned char* AtlasPixels(int* width, int* height) {
    if (!s_atlasBuilt) BuildAtlas();
    if (width) *width = 128;
    if (height) *height = 128;
    return s_atlas;
}

}  // namespace ModernReticle
