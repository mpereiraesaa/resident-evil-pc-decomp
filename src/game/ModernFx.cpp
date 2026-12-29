// Port addition; no original executable addresses. See ModernFx.h.
#include "ModernFx.h"
#include "../Globals.h"
#include "Entities.h"
#include "entities/EntityCommon.h"
#include <chrono>
#include <cmath>
#include <cstdlib>
#include <cstring>
#include <cstdint>

extern float Room3D_Raycast(const float origin[3], const float dir[3], float maxDistance, int which);

namespace ModernFx {
namespace {

// ---------------------------------------------------------------- helpers --
struct V3 { float x, y, z; };
inline V3 operator+(V3 a, V3 b) { return {a.x + b.x, a.y + b.y, a.z + b.z}; }
inline V3 operator-(V3 a, V3 b) { return {a.x - b.x, a.y - b.y, a.z - b.z}; }
inline V3 operator*(V3 a, float s) { return {a.x * s, a.y * s, a.z * s}; }
inline float Dot(V3 a, V3 b) { return a.x * b.x + a.y * b.y + a.z * b.z; }
inline V3 Cross(V3 a, V3 b) { return {a.y * b.z - a.z * b.y, a.z * b.x - a.x * b.z, a.x * b.y - a.y * b.x}; }
inline float Len(V3 a) { return std::sqrt(Dot(a, a)); }
inline V3 Unit(V3 a) { float l = Len(a); return l > 1e-6f ? a * (1.0f / l) : V3{0, 0, 1}; }
inline V3 Load(const float p[3]) { return {p[0], p[1], p[2]}; }

// Own generator: the original logic's rand() sequence must stay untouched.
uint32_t s_seed = 0x9E3779B9u;
inline float Rnd() {
    s_seed ^= s_seed << 13; s_seed ^= s_seed >> 17; s_seed ^= s_seed << 5;
    return (s_seed & 0xFFFFFF) / 16777216.0f;
}
inline float Rnd(float a, float b) { return a + (b - a) * Rnd(); }
V3 RandomUnit() {
    float z = Rnd(-1, 1), a = Rnd(0, 6.2831853f), r = std::sqrt(1 - z * z);
    return {r * std::cos(a), r * std::sin(a), z};
}
// A direction within `spread` (radians-ish) of d.
V3 Cone(V3 d, float spread) { return Unit(d + RandomUnit() * std::tan(std::fmin(spread, 1.4f))); }

const float kGravity = 15000.0f;   // units/s^2, Y down (~9.4 m/s^2)

// Atlas cells (4 columns x 8 rows of 64 px in a 256x512 texture).
enum Cell {
    kDroplet = 0, kStreak = 1, kMist = 2, kSplatA = 3, kSplatB = 4, kSplatC = 5, kWound = 6, kPool = 7,
    kSpark = 8, kSmoke = 9, kFlame0 = 10, kFireball = 14, kGlow = 15,
    kBulletHole = 16, kBulletHoleB = 17, kCasingCell = 18, kShellCell = 19
};

const float kBloodRGB[4][3] = {
    {0.36f, 0.014f, 0.02f},  // red: deep crimson, not paint
    {0.22f, 0.008f, 0.012f}, // dark red (dried, pools)
    {0.20f, 0.33f, 0.06f},   // green (hunter)
    {0.42f, 0.36f, 0.08f},   // yellow (insects, plants)
};

enum Flag { kStretch = 1, kSplat = 2, kGrow = 4, kBounce = 8, kAnim = 16, kHot = 32, kRest = 64, kShell = 128, kLanded = 256, kElong = 512,
            kWater = 1024 };   // falling water: a long thin blur, not a drop

struct Particle {
    V3 p, v;
    float age, life;
    float size0, size1;
    float rot, spin;
    float c0[3], c1[3];
    float a0, a1;
    float drag, gravity;
    float floorY;
    int cell, blend, flags, color;
    bool alive;
};

struct Decal {
    V3 p, n, u, w;           // centre, normal, half-axes (world)
    float age, life, grow;   // grow: seconds to reach full size (0 = instant)
    float rgb[3], alpha;
    int cell, blend;
    // attachment (wounds): joint-local point and normal
    Entity* ent; int joint; V3 local, localN;
    V3 prevP, curP; bool attached, hasPrev;
    float nextPulse; int color;  // wounds: the next spurt (decal age), blood colour
    bool alive;
};

struct Emitter {          // continuous fire
    V3 p; float size, until, accum, floorY; bool alive;
};

const int kMaxParticles = 2048, kMaxDecals = 400, kMaxEmitters = 16;
Particle s_parts[kMaxParticles];
Decal s_decals[kMaxDecals];
Emitter s_emit[kMaxEmitters];
int s_partCursor = 0, s_decalCursor = 0;
float s_time = 0;
float s_ambient[3] = {1, 1, 1};
Stats s_stats = {};

void (*s_casingLanded)(const float p[3], bool shell, float speed) = nullptr;
bool (*s_bodyLocator)(Entity* ent, float p[3]) = nullptr;


struct PendingPool { Entity* ent; int color; float floorY, at; bool alive; };
PendingPool s_pools[16];

Particle& NewParticle() {
    // Reuse a dead slot near the cursor; else overwrite the oldest-ish one.
    for (int k = 0; k < kMaxParticles; ++k) {
        Particle& q = s_parts[(s_partCursor + k) % kMaxParticles];
        if (!q.alive) { s_partCursor = (s_partCursor + k + 1) % kMaxParticles; std::memset(&q, 0, sizeof q); q.alive = true; return q; }
    }
    Particle& q = s_parts[s_partCursor];
    s_partCursor = (s_partCursor + 1) % kMaxParticles;
    std::memset(&q, 0, sizeof q); q.alive = true;
    return q;
}

Decal& NewDecal() {
    for (int k = 0; k < kMaxDecals; ++k) {
        Decal& d = s_decals[(s_decalCursor + k) % kMaxDecals];
        if (!d.alive) { s_decalCursor = (s_decalCursor + k + 1) % kMaxDecals; std::memset(&d, 0, sizeof d); d.alive = true; return d; }
    }
    // Full: recycle the oldest unattached decal.
    int oldest = -1; float best = -1;
    for (int k = 0; k < kMaxDecals; ++k)
        if (!s_decals[k].attached && s_decals[k].age > best) { best = s_decals[k].age; oldest = k; }
    Decal& d = s_decals[oldest < 0 ? 0 : oldest];
    std::memset(&d, 0, sizeof d); d.alive = true;
    return d;
}

void SetColor(float out[3], const float in[3], float scale) {
    out[0] = in[0] * scale; out[1] = in[1] * scale; out[2] = in[2] * scale;
}

// Tangent half-axes for a decal of half-size s on plane n, rotated by a,
// stretched by `stretch` along the in-plane direction of `along`.
void DecalAxes(Decal& d, V3 n, float s, float a, V3 along, float stretch) {
    V3 ref = std::fabs(n.y) < 0.9f ? V3{0, 1, 0} : V3{1, 0, 0};
    V3 t = Unit(Cross(n, ref));
    V3 b = Cross(n, t);
    V3 inPlane = along - n * Dot(along, n);
    if (Len(inPlane) > 1e-3f && stretch > 1.0f) {
        t = Unit(inPlane); b = Cross(n, t);
        d.u = t * (s * stretch); d.w = b * s;
        return;
    }
    float c = std::cos(a), sn = std::sin(a);
    d.u = (t * c + b * sn) * s;
    d.w = (b * c - t * sn) * s;
}

void Splat(V3 at, V3 n, float size, V3 vel, int color, int cellHint) {
    Decal& d = NewDecal();
    d.n = Unit(n);
    d.p = at + d.n * 1.5f;
    float speed = Len(vel);
    DecalAxes(d, d.n, size, Rnd(0, 6.2831853f), vel, 1.0f + speed / 4000.0f);
    d.life = Rnd(18, 26);
    d.grow = 0.06f;
    int shade = color == kBloodRed ? 1 : color;     // dried blood darker on the floor
    SetColor(d.rgb, kBloodRGB[shade], Rnd(0.55f, 0.72f));   // decals are drawn unlit: keep them dark
    d.alpha = Rnd(0.82f, 0.95f);
    d.cell = cellHint >= 0 ? cellHint : kSplatA + (int)(Rnd() * 2.99f);
    d.blend = kAlpha;
    s_stats.landed++;
}

// Find the surface normal around a ray hit by casting two neighbouring rays.
V3 SurfaceNormal(V3 origin, V3 dir, float t) {
    V3 hit = origin + dir * t;
    V3 a = Unit(Cross(dir, std::fabs(dir.y) < 0.9f ? V3{0, 1, 0} : V3{1, 0, 0}));
    V3 b = Cross(dir, a);
    float o1[3] = {origin.x + a.x * 6, origin.y + a.y * 6, origin.z + a.z * 6};
    float o2[3] = {origin.x + b.x * 6, origin.y + b.y * 6, origin.z + b.z * 6};
    float dd[3] = {dir.x, dir.y, dir.z};
    float t1 = Room3D_Raycast(o1, dd, t + 200.0f, 1);
    float t2 = Room3D_Raycast(o2, dd, t + 200.0f, 1);
    V3 n = dir * -1.0f;
    if (t1 < t + 200.0f && t2 < t + 200.0f) {
        V3 h1 = Load(o1) + dir * t1, h2 = Load(o2) + dir * t2;
        V3 c = Cross(h1 - hit, h2 - hit);
        if (Len(c) > 1e-3f) n = Unit(c);
    }
    if (Dot(n, dir) > 0) n = n * -1.0f;
    return n;
}

// ----------------------------------------------------------------- atlas --
const int kAtlasH = 512;
unsigned char s_atlas[256 * kAtlasH * 4];
bool s_atlasBuilt = false;

float Hash2(int x, int y, int seed) {
    uint32_t h = (uint32_t)x * 374761393u + (uint32_t)y * 668265263u + (uint32_t)seed * 2147483647u;
    h = (h ^ (h >> 13)) * 1274126177u;
    return ((h ^ (h >> 16)) & 0xFFFF) / 65535.0f;
}
float ValueNoise(float x, float y, int seed) {
    int xi = (int)std::floor(x), yi = (int)std::floor(y);
    float fx = x - xi, fy = y - yi;
    fx = fx * fx * (3 - 2 * fx); fy = fy * fy * (3 - 2 * fy);
    float a = Hash2(xi, yi, seed), b = Hash2(xi + 1, yi, seed), c = Hash2(xi, yi + 1, seed), d = Hash2(xi + 1, yi + 1, seed);
    return (a + (b - a) * fx) + ((c + (d - c) * fx) - (a + (b - a) * fx)) * fy;
}
float Fbm(float x, float y, int seed, int oct = 4) {
    float s = 0, amp = 0.5f, f = 1;
    for (int i = 0; i < oct; ++i) { s += ValueNoise(x * f, y * f, seed + i * 17) * amp; f *= 2; amp *= 0.5f; }
    return s;
}
inline float Smooth(float e0, float e1, float x) {
    float t = (x - e0) / (e1 - e0); t = t < 0 ? 0 : t > 1 ? 1 : t; return t * t * (3 - 2 * t);
}

void Put(int cell, int x, int y, float r, float g, float b, float a) {
    int cx = (cell % 4) * 64 + x, cy = (cell / 4) * 64 + y;
    unsigned char* p = s_atlas + (cy * 256 + cx) * 4;
    auto q = [](float v) { v = v < 0 ? 0 : v > 1 ? 1 : v; return (unsigned char)(v * 255.0f + 0.5f); };
    p[0] = q(r); p[1] = q(g); p[2] = q(b); p[3] = q(a);
}

// Irregular splat: noisy outline, spikes, satellite drops; glossy centre.
void BuildSplat(int cell, int seed, float radius, float spikes) {
    float sat[6][3];
    for (int i = 0; i < 6; ++i) {
        float a = Hash2(i, 1, seed) * 6.2831853f, d = 0.62f + 0.3f * Hash2(i, 2, seed);
        sat[i][0] = std::cos(a) * d; sat[i][1] = std::sin(a) * d; sat[i][2] = 0.04f + 0.06f * Hash2(i, 3, seed);
    }
    for (int y = 0; y < 64; ++y)
        for (int x = 0; x < 64; ++x) {
            float u = (x + 0.5f) / 32.0f - 1, v = (y + 0.5f) / 32.0f - 1;
            float r = std::sqrt(u * u + v * v), ang = std::atan2(v, u);
            float edge = radius * (0.82f + 0.3f * Fbm(std::cos(ang) * 2 + 3, std::sin(ang) * 2 + 3, seed, 3));
            float spike = std::pow(std::fabs(std::sin(ang * 5 + seed)), 18.0f) * spikes;
            float inside = 1 - Smooth(edge + spike - 0.03f, edge + spike + 0.03f, r);
            for (int i = 0; i < 6; ++i) {
                float dx = u - sat[i][0], dy = v - sat[i][1];
                inside = std::fmax(inside, 1 - Smooth(sat[i][2] - 0.02f, sat[i][2] + 0.02f, std::sqrt(dx * dx + dy * dy)));
            }
            float shade = 0.72f + 0.28f * (1 - Smooth(0, edge, r)) + 0.08f * (Fbm(u * 4, v * 4, seed + 9) - 0.5f);
            float rim = Smooth(edge - 0.12f, edge, r) * 0.25f;          // darker dried rim
            Put(cell, x, y, shade - rim, shade - rim, shade - rim, inside);
        }
}

void BuildAtlas() {
    std::memset(s_atlas, 0, sizeof s_atlas);
    for (int y = 0; y < 64; ++y)
        for (int x = 0; x < 64; ++x) {
            float u = (x + 0.5f) / 32.0f - 1, v = (y + 0.5f) / 32.0f - 1;
            float r = std::sqrt(u * u + v * v);
            // droplet: round, a small specular glint
            float hl = std::exp(-((u + 0.3f) * (u + 0.3f) + (v + 0.3f) * (v + 0.3f)) * 18.0f);
            Put(kDroplet, x, y, 0.8f + hl, 0.8f + hl, 0.8f + hl, 1 - Smooth(0.55f, 0.85f, r));
            // streak: tapered capsule along u
            float sv = std::fabs(v) / (0.42f * (1 - 0.6f * Smooth(-1, 1, u)));
            Put(kStreak, x, y, 0.85f, 0.85f, 0.85f, (1 - Smooth(0.5f, 1.0f, sv)) * (1 - Smooth(0.8f, 1.0f, std::fabs(u))));
            // mist: broken clumps of atomised drops, not a smooth ball
            float n = Fbm(u * 3.5f + 7, v * 3.5f + 7, 11, 5);
            float speck = Smooth(0.78f, 0.86f, Hash2(x, y, 5)) * 0.6f;
            float clump = Smooth(0.42f, 0.72f, n + 0.25f * (1 - r));
            Put(kMist, x, y, 0.65f + 0.35f * n, 0.65f + 0.35f * n, 0.65f + 0.35f * n,
                std::exp(-r * r * 3.2f) * std::fmax(clump, speck * (1 - Smooth(0.5f, 0.9f, r))));
            // wound: dark core, ragged red rim
            float wr = r * (0.9f + 0.25f * Fbm(u * 5, v * 5, 23));
            float core = 1 - Smooth(0.18f, 0.32f, wr);
            Put(kWound, x, y, 0.85f - 0.75f * core, 0.85f - 0.75f * core, 0.85f - 0.75f * core, 1 - Smooth(0.55f, 0.75f, wr));
            // pool: big smooth irregular blob, glossy
            float ang = std::atan2(v, u);
            float pe = 0.78f + 0.18f * Fbm(std::cos(ang) * 1.3f + 2, std::sin(ang) * 1.3f + 2, 31, 3);
            float gloss = 0.15f * std::exp(-((u + 0.25f) * (u + 0.25f) + (v + 0.35f) * (v + 0.35f)) * 6.0f);
            Put(kPool, x, y, 0.8f + gloss, 0.8f + gloss, 0.8f + gloss, 1 - Smooth(pe - 0.04f, pe + 0.02f, r));
            // spark: hot core (premultiplied for additive)
            float g = std::exp(-r * r * 14.0f) + 0.25f * std::exp(-r * r * 3.0f);
            Put(kSpark, x, y, g, g, g, g);
            // smoke: soft billowy puff
            float sn2 = Fbm(u * 2.0f + 13, v * 2.0f + 5, 41, 5);
            float sm = std::exp(-r * r * 2.2f) * Smooth(0.25f, 0.75f, sn2 + 0.35f * (1 - r));
            Put(kSmoke, x, y, 0.55f + 0.45f * sn2, 0.55f + 0.45f * sn2, 0.55f + 0.45f * sn2, sm);
            // fireball: noisy bright ball, colours baked (additive)
            float fn = Fbm(u * 3 + 3, v * 3 + 9, 53, 5);
            float fb = Smooth(1.0f, 0.2f, r + (0.5f - fn) * 0.5f);
            Put(kFireball, x, y, fb * 1.0f, fb * (0.55f + 0.4f * fn), fb * 0.18f * fn, fb);
            // glow: soft radial
            float gl = std::exp(-r * r * 4.0f);
            Put(kGlow, x, y, gl, gl, gl, gl);
        }
    BuildSplat(kSplatA, 101, 0.42f, 0.35f);
    BuildSplat(kSplatB, 202, 0.36f, 0.5f);
    BuildSplat(kSplatC, 303, 0.48f, 0.15f);
    // bullet holes: black bore, torn dark rim, lighter chipped plaster around
    for (int h = 0; h < 2; ++h)
        for (int y = 0; y < 64; ++y)
            for (int x = 0; x < 64; ++x) {
                float u = (x + 0.5f) / 32.0f - 1, v = (y + 0.5f) / 32.0f - 1;
                float ang = std::atan2(v, u), r = std::sqrt(u * u + v * v);
                float rough = 0.85f + 0.3f * Fbm(std::cos(ang) * 2 + h * 5, std::sin(ang) * 2 + 3, 71 + h, 3);
                float rr = r / rough;
                float crack = Smooth(0.82f, 0.95f, Fbm(ang * 3.0f + h * 7, r * 2.0f, 91 + h, 2)) * (1 - Smooth(0.3f, 0.7f, r));
                float bore = 1 - Smooth(0.12f, 0.2f, rr);
                float rim = 1 - Smooth(0.2f, 0.36f, rr);
                float chip = 1 - Smooth(0.36f, 0.62f, rr + 0.12f * Fbm(u * 6, v * 6, 83 + h, 3));
                float shade = bore > 0.5f ? 0.03f : rim > 0.0f ? 0.1f + 0.25f * (1 - rim) : 0.62f;
                shade = std::fmin(shade, 1 - 0.75f * crack);
                float a = std::fmax(std::fmax(bore, rim * 0.95f), std::fmax(chip * 0.3f, crack * 0.75f));
                Put(kBulletHole + h, x, y, shade, shade, shade, a);
            }
    // casings: side views, colours baked (tinted white); u runs along the case
    for (int y = 0; y < 64; ++y)
        for (int x = 0; x < 64; ++x) {
            float u = (x + 0.5f) / 32.0f - 1, v = (y + 0.5f) / 32.0f - 1;
            float body = (1 - Smooth(0.36f, 0.44f, std::fabs(v))) * (1 - Smooth(0.9f, 0.98f, std::fabs(u)));
            float shine = 0.55f + 0.45f * std::cos((v + 0.15f) * 3.4f) + 0.6f * std::exp(-(v + 0.16f) * (v + 0.16f) * 60.0f);
            float groove = u > 0.62f && u < 0.7f ? 0.55f : 1.0f;            // extractor groove by the base
            float mouth = u < -0.86f ? 0.6f : 1.0f;
            float k = shine * groove * mouth;
            Put(kCasingCell, x, y, 0.95f * k, 0.72f * k, 0.32f * k, body);
            bool brass = u > 0.45f;
            float ks = brass ? shine : 0.55f + 0.35f * std::cos((v + 0.1f) * 3.2f);
            float rib = brass ? 1.0f : 0.9f + 0.1f * std::cos(u * 60.0f);
            if (brass) Put(kShellCell, x, y, 0.92f * ks * groove, 0.7f * ks * groove, 0.3f * ks * groove, body);
            else Put(kShellCell, x, y, 0.62f * ks * rib, 0.08f * ks * rib, 0.06f * ks * rib, body);
        }
    // flame frames: noise-distorted rising tongues, white-yellow core to red
    for (int f = 0; f < 4; ++f)
        for (int y = 0; y < 64; ++y)
            for (int x = 0; x < 64; ++x) {
                float u = (x + 0.5f) / 32.0f - 1, v = (y + 0.5f) / 32.0f - 1;   // v: -1 top .. 1 bottom
                float rise = (1 - v) * 0.5f;                                   // 0 bottom .. 1 top
                float n = Fbm(u * 3 + f * 1.7f, v * 2.2f + f * 2.3f, 61, 4);
                float width = 0.55f * (1 - rise) + 0.08f;
                float d = std::fabs(u + (n - 0.5f) * 0.6f * rise) / width;
                float body = (1 - Smooth(0.55f, 1.0f, d)) * Smooth(1.0f, 0.75f, v) * (1 - Smooth(0.75f, 1.0f, rise + (n - 0.5f) * 0.4f));
                float heat = body * (1 - rise * 0.7f);
                Put(kFlame0 + f, x, y, body, body * (0.35f + 0.6f * heat), body * 0.15f * heat * heat, body);
            }
    s_atlasBuilt = true;
}

void CellUV(int cell, float uv[4][2]) {
    const float insetU = 0.5f / 256.0f, insetV = 0.5f / kAtlasH, cellV = 64.0f / kAtlasH;
    float u0 = (cell % 4) * 0.25f + insetU, v0 = (cell / 4) * cellV + insetV;
    float u1 = u0 + 0.25f - 2 * insetU, v1 = v0 + cellV - 2 * insetV;
    uv[0][0] = u0; uv[0][1] = v0; uv[1][0] = u1; uv[1][1] = v0;
    uv[2][0] = u1; uv[2][1] = v1; uv[3][0] = u0; uv[3][1] = v1;
}

// Joint frame convention of ModernAim's EntityHit: loaded vertices carry a
// negated local Y; columns of the world matrix are (m0c, -m1c, m2c)/4096.
void JointColumns(const MATRIX& m, V3 c[3]) {
    for (int k = 0; k < 3; ++k) c[k] = {m.m[0][k] / 4096.0f, -m.m[1][k] / 4096.0f, m.m[2][k] / 4096.0f};
}
bool WorldToJoint(const MATRIX& m, V3 p, V3* local) {
    V3 c[3]; JointColumns(m, c);
    float det = Dot(c[0], Cross(c[1], c[2]));
    if (std::fabs(det) < 1e-5f) return false;
    V3 r[3] = {Cross(c[1], c[2]) * (1 / det), Cross(c[2], c[0]) * (1 / det), Cross(c[0], c[1]) * (1 / det)};
    V3 d = p - V3{(float)m.t[0], (float)m.t[1], (float)m.t[2]};
    *local = {Dot(r[0], d), Dot(r[1], d), Dot(r[2], d)};
    return true;
}
V3 JointToWorld(const MATRIX& m, V3 l, bool vector) {
    V3 c[3]; JointColumns(m, c);
    V3 w = c[0] * l.x + c[1] * l.y + c[2] * l.z;
    if (!vector) w = w + V3{(float)m.t[0], (float)m.t[1], (float)m.t[2]};
    return w;
}

}  // namespace

// =============================================================================
int BloodColorFor(int id) {
    switch (id) {
    case ENEMY_HUNTER: case ENEMY_CHIMERA: case ENEMY_PLANT42: case ENEMY_PLANT42_ROOTS: case ENEMY_MONSTER_PLANT:
        return kBloodGreen;
    case ENEMY_WEB_SPINNER: case ENEMY_BLACK_TIGER: case ENEMY_WASP: case ENEMY_SPIDER_WEB:
        return kBloodYellow;
    case ENEMY_TYRANT_1: case ENEMY_TYRANT_2:
        return kBloodDark;
    default:
        return kBloodRed;
    }
}

double Clock() {
    // RE1_FX_TIMESCALE (tests and review captures only) slows the effects and
    // hit reactions down so single frames show them mid-flight.
    static double scale = -1, origin = 0;
    using namespace std::chrono;
    const double now = duration<double>(steady_clock::now().time_since_epoch()).count();
    if (scale < 0) {
        const char* e = std::getenv("RE1_FX_TIMESCALE");
        scale = e ? std::atof(e) : 1.0;
        if (!(scale > 0.001 && scale <= 1.0)) scale = 1.0;
        origin = now;
    }
    return (now - origin) * scale;
}

bool Enabled() {
    static int enabled = -1;
    if (enabled < 0) {
        const char* e = std::getenv("RE1_MODERN_FX");
        enabled = (e && e[0] == '0') ? 0 : 1;
    }
    return enabled != 0;
}

void SetAmbient(float r, float g, float b) {
    s_ambient[0] = 0.4f + 0.6f * std::fmin(r, 1.0f);
    s_ambient[1] = 0.4f + 0.6f * std::fmin(g, 1.0f);
    s_ambient[2] = 0.4f + 0.6f * std::fmin(b, 1.0f);
}

void ClearAll() {
    for (auto& p : s_parts) p.alive = false;
    for (auto& d : s_decals) d.alive = false;
    for (auto& e : s_emit) e.alive = false;
    for (auto& q : s_pools) q.alive = false;
    s_stats = {};
}

Stats GetStats() {
    Stats s = s_stats; s.particles = 0; s.decals = 0;
    for (auto& p : s_parts) s.particles += p.alive;
    for (auto& d : s_decals) s.decals += d.alive;
    return s;
}

const unsigned char* AtlasPixels(int* w, int* h) {
    if (!s_atlasBuilt) BuildAtlas();
    *w = 256; *h = kAtlasH;
    return s_atlas;
}

// ------------------------------------------------------------------- blood --
void BloodHit(const float pp[3], const float dd[3], float power, int color, float floorY) {
    if (!Enabled()) return;
    V3 p = Load(pp), d = Unit(Load(dd));
    const float* rgb = kBloodRGB[color & 3];
    float k = std::fmax(0.5f, power);
    // exit spray: fast, along the shot (mostly hidden by the body)
    int exitN = (int)(8 * k);
    for (int i = 0; i < exitN; ++i) {
        Particle& q = NewParticle();
        q.p = p + d * 15.0f; q.v = Cone(d, 0.38f) * (Rnd(2200, 5000) * (0.85f + 0.15f * k));
        q.life = Rnd(0.5f, 1.0f); q.size0 = q.size1 = Rnd(10.0f, 22.0f) * (1 + 0.08f * k);
        SetColor(q.c0, rgb, Rnd(0.8f, 1.1f)); SetColor(q.c1, rgb, 0.8f);
        q.a0 = q.a1 = Rnd(0.85f, 1.0f); q.drag = 0.6f; q.gravity = 1;
        q.floorY = floorY; q.cell = kStreak; q.blend = kAlpha; q.flags = kStretch | kSplat; q.color = color;
    }
    // the entry: blood bursting out of the wound toward the shooter and to
    // the sides - what the player sees come out of the spot they hit
    int backN = (int)(10 * k);
    for (int i = 0; i < backN; ++i) {
        Particle& q = NewParticle();
        q.p = p - d * 8.0f;
        q.v = Cone(d * -1.0f, 1.0f) * Rnd(500, 1700) + V3{0, -Rnd(150, 500), 0};
        q.life = Rnd(0.45f, 0.9f); q.size0 = q.size1 = Rnd(11.0f, 20.0f);
        SetColor(q.c0, rgb, Rnd(0.85f, 1.15f)); SetColor(q.c1, rgb, 0.8f);
        q.a0 = q.a1 = 0.95f; q.drag = 0.9f; q.gravity = 1;
        q.floorY = floorY; q.cell = i % 3 ? kStreak : kDroplet; q.blend = kAlpha;
        q.flags = (i % 3 ? kStretch : 0) | kSplat; q.color = color;
    }
    // heavy drops that fall close by
    int dropN = (int)(2 * k);
    for (int i = 0; i < dropN; ++i) {
        Particle& q = NewParticle();
        q.p = p; q.v = Cone(d, 1.0f) * Rnd(200, 800);
        q.life = 1.5f; q.size0 = q.size1 = Rnd(18, 30);
        SetColor(q.c0, rgb, 0.9f); SetColor(q.c1, rgb, 0.85f);
        q.a0 = q.a1 = 1; q.drag = 0.3f; q.gravity = 1;
        q.floorY = floorY; q.cell = kDroplet; q.blend = kAlpha; q.flags = kSplat; q.color = color;
    }
    // mist: a short-lived haze of atomised blood
    int mistN = 1 + (int)(1.2f * k);
    for (int i = 0; i < mistN; ++i) {
        Particle& q = NewParticle();
        q.p = p - d * Rnd(15, 45); q.v = Cone(d * (i & 1 ? 1.0f : -1.0f), 0.7f) * Rnd(150, 450) + RandomUnit() * 80.0f;
        q.life = Rnd(0.16f, 0.28f); q.size0 = Rnd(60, 100); q.size1 = Rnd(200, 300) * (0.8f + 0.25f * k);
        q.rot = Rnd(0, 6.28f); q.spin = Rnd(-2, 2);
        SetColor(q.c0, rgb, 0.85f); SetColor(q.c1, rgb, 0.55f);
        q.a0 = Rnd(0.5f, 0.65f); q.a1 = 0; q.drag = 3.0f; q.gravity = 0.05f;
        q.floorY = floorY; q.cell = kMist; q.blend = kAlpha; q.flags = kGrow; q.color = color;
    }
    // the impact splash at the entry, on the shooter's side
    {
        Particle& q = NewParticle();
        q.p = p - d * 25.0f; q.v = d * -100.0f;
        q.life = Rnd(0.1f, 0.16f); q.size0 = Rnd(60, 95) * (0.8f + 0.2f * k); q.size1 = q.size0 * Rnd(1.6f, 2.0f);
        q.rot = Rnd(0, 6.28f);
        SetColor(q.c0, rgb, 0.95f); SetColor(q.c1, rgb, 0.75f);
        q.a0 = 0.75f; q.a1 = 0.0f; q.cell = kSplatA; q.blend = kAlpha; q.flags = kGrow; q.floorY = 1e9f; q.color = color;
    }
    s_stats.spawned += exitN + backN + dropN + mistN + 1;
}

void BloodSpurt(const float pp[3], const float dd[3], float amount, int color, float floorY) {
    if (!Enabled()) return;
    V3 p = Load(pp), d = Unit(Load(dd));
    const float* rgb = kBloodRGB[color & 3];
    int n = 4 + (int)(7 * amount);
    for (int i = 0; i < n; ++i) {
        Particle& q = NewParticle();
        q.p = p + RandomUnit() * 10.0f; q.v = Cone(d, 0.55f) * Rnd(350, 1300);
        q.life = Rnd(0.6f, 1.2f); q.size0 = q.size1 = Rnd(14.0f, 26.0f);
        SetColor(q.c0, rgb, Rnd(0.7f, 1.0f)); SetColor(q.c1, rgb, 0.75f);
        q.a0 = q.a1 = 0.95f; q.drag = 0.4f; q.gravity = 1;
        q.floorY = floorY; q.cell = i & 1 ? kDroplet : kStreak; q.blend = kAlpha;
        q.flags = (i & 1 ? 0 : kStretch) | kSplat; q.color = color;
    }
    Particle& m = NewParticle();
    m.p = p; m.v = d * 150.0f;
    m.life = Rnd(0.22f, 0.32f); m.size0 = 60; m.size1 = Rnd(200, 280);
    m.rot = Rnd(0, 6.28f); m.spin = Rnd(-2, 2);
    SetColor(m.c0, rgb, 0.8f); SetColor(m.c1, rgb, 0.5f);
    m.a0 = 0.7f; m.a1 = 0; m.drag = 3.0f; m.gravity = 0.05f;
    m.floorY = floorY; m.cell = kMist; m.blend = kAlpha; m.flags = kGrow; m.color = color;
    s_stats.spawned += n + 1;
}

void BloodBurst(const float pp[3], float power, int color, float floorY) {
    if (!Enabled()) return;
    V3 p = Load(pp);
    const float* rgb = kBloodRGB[color & 3];
    int n = (int)(40 * power);
    for (int i = 0; i < n; ++i) {
        Particle& q = NewParticle();
        V3 dir = RandomUnit(); dir.y = dir.y * 0.6f - 0.35f;                 // mostly outwards and up
        q.p = p; q.v = Unit(dir) * Rnd(1200, 6500);
        q.life = Rnd(0.6f, 1.4f); q.size0 = q.size1 = Rnd(4, 14);
        SetColor(q.c0, rgb, Rnd(0.75f, 1.1f)); SetColor(q.c1, rgb, 0.8f);
        q.a0 = q.a1 = 1; q.drag = 0.5f; q.gravity = 1;
        q.floorY = floorY; q.cell = i % 3 ? kStreak : kDroplet; q.blend = kAlpha; q.flags = (i % 3 ? kStretch : 0) | kSplat; q.color = color;
    }
    for (int i = 0; i < 6; ++i) {
        Particle& q = NewParticle();
        q.p = p + RandomUnit() * 30.0f; q.v = RandomUnit() * Rnd(200, 700);
        q.life = Rnd(0.35f, 0.7f); q.size0 = 60; q.size1 = Rnd(220, 340);
        q.rot = Rnd(0, 6.28f); q.spin = Rnd(-1.5f, 1.5f);
        SetColor(q.c0, rgb, 1.0f); SetColor(q.c1, rgb, 0.6f);
        q.a0 = 0.65f; q.a1 = 0; q.drag = 2.5f; q.gravity = 0.05f;
        q.floorY = floorY; q.cell = kMist; q.blend = kAlpha; q.flags = kGrow; q.color = color;
    }
    s_stats.spawned += n + 6;
}

void Wound(Entity* ent, int joint, const float pp[3], const float dd[3], int color) {
    if (!Enabled() || !ent || !ent->jointsStructs || joint < 0 || joint >= ent->jointCount) return;
    const MATRIX& m = ent->jointsStructs[joint].world;
    V3 local, ln;
    V3 n = Unit(Load(dd)) * -1.0f;                  // the entry faces the shooter
    if (!WorldToJoint(m, Load(pp) + n * 3.0f, &local)) return;
    V3 c[3]; JointColumns(m, c);
    // normal into joint space (columns are orthonormal up to scale)
    ln = {Dot(c[0], n), Dot(c[1], n), Dot(c[2], n)};
    int count = 0;
    for (auto& d : s_decals) if (d.alive && d.attached && d.ent == ent) ++count;
    if (count >= 12) return;
    Decal& d = NewDecal();
    d.attached = true; d.ent = ent; d.joint = joint; d.local = local; d.localN = Unit(ln);
    d.n = n; d.p = d.curP = d.prevP = Load(pp);
    float s = Rnd(18, 26);
    DecalAxes(d, n, s, Rnd(0, 6.28f), {0, 0, 0}, 1);
    d.life = Rnd(22, 30); d.grow = 0.05f;          // fades over its last 8 s
    SetColor(d.rgb, kBloodRGB[color & 3], 0.85f);
    d.alpha = 1.0f; d.cell = kWound; d.blend = kAlpha;
    d.nextPulse = 0.04f; d.color = color;
}

// Port-only: a stair cluster crossing rebases every coordinate in the game
// by the seam (RoomCluster.cpp); blood on a floor, falling droplets, fire
// and pending pools must move with it or they end up a storey away.
void MoveWorld(const StairFrame& frame) {
    const float dy = (float)frame.y, sign = (float)frame.sign, x = (float)frame.x, z = (float)frame.z;
    const auto at = [&](V3& p) { p.x = sign * p.x + x; p.y += dy; p.z = sign * p.z + z; };
    const auto way = [&](V3& v) { v.x *= sign; v.z *= sign; };
    for (auto& q : s_parts) if (q.alive) { at(q.p); way(q.v); if (q.floorY < 1e8f) q.floorY += dy; }
    for (auto& d : s_decals) if (d.alive && !d.attached) { at(d.p); at(d.prevP); at(d.curP); way(d.n); way(d.u); way(d.w); }
    for (auto& e : s_emit) if (e.alive) { at(e.p); if (e.floorY < 1e8f) e.floorY += dy; }
    for (auto& q : s_pools) if (q.alive) q.floorY += dy;
}

void Pool(Entity* ent, int color, float floorY, float delay) {
    if (!Enabled() || !ent) return;
    for (auto& q : s_pools) if (q.alive && q.ent == ent) return;
    for (auto& q : s_pools)
        if (!q.alive) { q = {ent, color, floorY, s_time + delay, true}; return; }
}

void UpdateAttachments(Entity* ent) {
    if (!ent || !ent->jointsStructs) return;
    for (auto& d : s_decals) {
        if (!d.alive || !d.attached || d.ent != ent || d.joint >= ent->jointCount) continue;
        const MATRIX& m = ent->jointsStructs[d.joint].world;
        d.prevP = d.hasPrev ? d.curP : JointToWorld(m, d.local, false);
        d.curP = JointToWorld(m, d.local, false);
        d.n = Unit(JointToWorld(m, d.localN, true));
        d.hasPrev = true;
    }
}

void SetBodyLocator(bool (*fn)(Entity* ent, float p[3])) { s_bodyLocator = fn; }

void ForgetEntity(Entity* ent) {
    for (auto& d : s_decals) if (d.alive && d.attached && d.ent == ent) d.alive = false;
    for (auto& q : s_pools) if (q.alive && q.ent == ent) q.alive = false;
}

// ---------------------------------------------------------- general effects --
void Sparks(const float pp[3], const float nn[3], float power, float floorY) {
    if (!Enabled()) return;
    V3 p = Load(pp), n = Unit(Load(nn));
    int count = (int)(10 * std::fmax(0.5f, power));
    for (int i = 0; i < count; ++i) {
        Particle& q = NewParticle();
        q.p = p; q.v = Cone(n, 0.9f) * Rnd(1800, 6000);
        q.life = Rnd(0.12f, 0.45f); q.size0 = Rnd(7, 13); q.size1 = q.size0 * 0.5f;
        q.c0[0] = 1.0f; q.c0[1] = 0.95f; q.c0[2] = 0.75f;
        q.c1[0] = 1.0f; q.c1[1] = 0.35f; q.c1[2] = 0.05f;
        q.a0 = 1; q.a1 = 0.2f; q.drag = 1.5f; q.gravity = 0.7f;
        q.floorY = floorY; q.cell = kSpark; q.blend = kAdd; q.flags = kStretch | kBounce | kHot;
    }
    Particle& f = NewParticle();                     // flash
    f.p = p + n * 6.0f; f.life = 0.07f; f.size0 = 40 * power; f.size1 = 70 * power;
    f.c0[0] = 1; f.c0[1] = 0.85f; f.c0[2] = 0.55f; std::memcpy(f.c1, f.c0, sizeof f.c1);
    f.a0 = 1; f.a1 = 0; f.cell = kGlow; f.blend = kAdd; f.flags = kGrow; f.floorY = floorY;
    s_stats.spawned += count + 1;
}

void Smoke(const float pp[3], float size, float density, float life) {
    if (!Enabled()) return;
    V3 p = Load(pp);
    int count = (int)(3 + 6 * density);
    for (int i = 0; i < count; ++i) {
        Particle& q = NewParticle();
        q.p = p + RandomUnit() * (size * 0.3f);
        q.v = V3{0, -1, 0} * Rnd(120, 380) + RandomUnit() * Rnd(40, 160);
        q.life = life * Rnd(0.7f, 1.2f); q.size0 = size * Rnd(0.4f, 0.7f); q.size1 = size * Rnd(1.6f, 2.6f);
        q.rot = Rnd(0, 6.28f); q.spin = Rnd(-0.6f, 0.6f);
        float g = Rnd(0.30f, 0.42f);
        q.c0[0] = q.c0[1] = q.c0[2] = g; q.c1[0] = q.c1[1] = q.c1[2] = g * 0.8f;
        q.a0 = Rnd(0.22f, 0.38f) * std::fmin(1.0f, density); q.a1 = 0; q.drag = 1.2f; q.gravity = -0.01f;
        q.floorY = 1e9f; q.cell = kSmoke; q.blend = kAlpha; q.flags = kGrow;
    }
    s_stats.spawned += count;
}

void Fire(const float pp[3], float size, float seconds, float floorY) {
    if (!Enabled()) return;
    for (auto& e : s_emit)
        if (!e.alive) { e = {Load(pp), size, s_time + seconds, 0, floorY, true}; return; }
}

void Explosion(const float pp[3], float power, float floorY) {
    if (!Enabled()) return;
    V3 p = Load(pp);
    Particle& f = NewParticle();                     // white flash
    f.p = p; f.life = 0.12f; f.size0 = 300 * power; f.size1 = 650 * power;
    f.c0[0] = 1; f.c0[1] = 0.9f; f.c0[2] = 0.7f; std::memcpy(f.c1, f.c0, sizeof f.c1);
    f.a0 = 1; f.a1 = 0; f.cell = kGlow; f.blend = kAdd; f.flags = kGrow; f.floorY = 1e9f;
    int balls = (int)(14 * power);
    for (int i = 0; i < balls; ++i) {               // fireball
        Particle& q = NewParticle();
        V3 dir = RandomUnit(); dir.y = -std::fabs(dir.y) * 0.8f;
        q.p = p + dir * Rnd(0, 60 * power); q.v = dir * Rnd(500, 2200) * power;
        q.life = Rnd(0.35f, 0.75f); q.size0 = Rnd(90, 170) * power; q.size1 = q.size0 * Rnd(1.8f, 2.8f);
        q.rot = Rnd(0, 6.28f); q.spin = Rnd(-3, 3);
        q.c0[0] = 1; q.c0[1] = 0.95f; q.c0[2] = 0.8f; q.c1[0] = 0.7f; q.c1[1] = 0.15f; q.c1[2] = 0.02f;
        q.a0 = 1; q.a1 = 0; q.drag = 3.5f; q.gravity = -0.03f;
        q.floorY = 1e9f; q.cell = kFireball; q.blend = kAdd; q.flags = kGrow | kHot;
    }
    const float up[3] = {0, -1, 0};
    Sparks(pp, up, 2.5f * power, floorY);
    for (int i = 0; i < 3; ++i) {                    // rising dark smoke
        float sp[3] = {p.x + Rnd(-80, 80) * power, p.y - Rnd(0, 120) * power, p.z + Rnd(-80, 80) * power};
        Smoke(sp, 260 * power, 1.0f, Rnd(1.8f, 3.2f));
    }
    if (floorY < 1e8f) {                             // scorch mark
        Decal& d = NewDecal();
        d.n = {0, -1, 0}; d.p = {p.x, floorY - 2, p.z};
        DecalAxes(d, d.n, 320 * power, Rnd(0, 6.28f), {0, 0, 0}, 1);
        d.life = 60; d.grow = 0.1f; d.rgb[0] = 0.06f; d.rgb[1] = 0.05f; d.rgb[2] = 0.045f;
        d.alpha = 0.85f; d.cell = kSplatC; d.blend = kAlpha;
    }
    s_stats.spawned += balls + 1;
}

void MuzzleFlash(const float pp[3], const float dd[3], float power) {
    if (!Enabled()) return;
    V3 p = Load(pp), d = Unit(Load(dd));
    for (int i = 0; i < 3; ++i) {
        Particle& q = NewParticle();
        q.p = p + d * (i * 25.0f * power); q.life = 0.05f;
        q.size0 = (60 - i * 14) * power; q.size1 = q.size0 * 1.3f; q.rot = Rnd(0, 6.28f);
        q.c0[0] = 1; q.c0[1] = 0.85f; q.c0[2] = 0.5f; std::memcpy(q.c1, q.c0, sizeof q.c1);
        q.a0 = 1; q.a1 = 0.3f; q.cell = i == 0 ? kGlow : kFireball; q.blend = kAdd; q.flags = kGrow; q.floorY = 1e9f;
    }
    s_stats.spawned += 3;
}

void Glow(const float pp[3], float size, float r, float g, float b) {
    if (!Enabled()) return;
    Particle& q = NewParticle();
    q.p = Load(pp); q.life = 0.06f; q.size0 = size; q.size1 = size * 0.8f; q.rot = Rnd(0, 6.28f);
    q.c0[0] = r; q.c0[1] = g; q.c0[2] = b; std::memcpy(q.c1, q.c0, sizeof q.c1);
    q.a0 = 1; q.a1 = 0.6f; q.cell = kGlow; q.blend = kAdd; q.flags = kGrow | kHot; q.floorY = 1e9f;
    s_stats.spawned += 1;
}

void FlameAt(const float pp[3], const float vv[3], float size, float floorY) {
    if (!Enabled()) return;
    V3 p = Load(pp), v = Load(vv);
    for (int i = 0; i < 2; ++i) {
        Particle& q = NewParticle();
        q.p = p + RandomUnit() * (size * 0.2f);
        q.v = v * Rnd(0.6f, 0.9f) + V3{Rnd(-80, 80), -Rnd(250, 600), Rnd(-80, 80)};
        q.life = Rnd(0.25f, 0.5f); q.size0 = size * Rnd(0.6f, 0.9f); q.size1 = size * Rnd(1.3f, 1.8f);
        q.rot = Rnd(0, 6.28f); q.spin = Rnd(-2, 2);
        q.c0[0] = 1; q.c0[1] = 0.85f; q.c0[2] = 0.5f; q.c1[0] = 0.85f; q.c1[1] = 0.22f; q.c1[2] = 0.04f;
        q.a0 = 0.9f; q.a1 = 0; q.drag = 2.0f; q.gravity = -0.03f;
        q.floorY = 1e9f; q.cell = i ? kFireball : kFlame0; q.blend = kAdd; q.flags = kGrow | kHot | (i ? 0 : kAnim);
    }
    if (Rnd() < 0.25f) {
        float sp[3] = {p.x, p.y - size * 0.6f, p.z};
        Smoke(sp, size * 0.8f, 0.3f, 1.2f);
    }
    if (Rnd() < 0.3f) {
        Particle& s = NewParticle();
        s.p = p; s.v = v * 0.5f + V3{Rnd(-400, 400), -Rnd(300, 1200), Rnd(-400, 400)};
        s.life = Rnd(0.4f, 0.9f); s.size0 = 6; s.size1 = 3;
        s.c0[0] = 1; s.c0[1] = 0.75f; s.c0[2] = 0.3f; s.c1[0] = 0.9f; s.c1[1] = 0.2f; s.c1[2] = 0.0f;
        s.a0 = 1; s.a1 = 0; s.drag = 0.6f; s.gravity = 0.15f;
        s.floorY = floorY; s.cell = kSpark; s.blend = kAdd; s.flags = kStretch | kHot | kBounce;
    }
    s_stats.spawned += 2;
}

void Spit(const float pp[3], const float dd[3], float floorY) {
    if (!Enabled()) return;
    const V3 p = Load(pp), d = Unit(Load(dd));
    const float* rgb = kBloodRGB[kBloodYellow];
    for (int i = 0; i < 9; ++i) {
        Particle& q = NewParticle();
        q.p = p + RandomUnit() * Rnd(5, 40); q.v = Cone(d, 0.13f) * Rnd(1100, 2600);
        q.life = 1.2f; q.size0 = q.size1 = Rnd(12, 34);
        SetColor(q.c0, rgb, Rnd(0.55f, 1.0f)); SetColor(q.c1, rgb, 0.7f);
        q.a0 = q.a1 = Rnd(0.75f, 0.95f); q.drag = 0.3f; q.gravity = 1;
        q.floorY = floorY; q.cell = i % 3 ? kStreak : kDroplet; q.blend = kAlpha;
        q.flags = (i % 3 ? kStretch : 0) | kSplat; q.color = kBloodYellow;
    }
    Particle& m = NewParticle();
    m.p = p; m.v = d * Rnd(500, 900);
    m.life = Rnd(0.3f, 0.5f); m.size0 = 60; m.size1 = Rnd(180, 260);
    m.rot = Rnd(0, 6.28f); m.spin = Rnd(-2, 2);
    SetColor(m.c0, rgb, 0.8f); SetColor(m.c1, rgb, 0.5f);
    m.a0 = 0.4f; m.a1 = 0; m.drag = 1.5f; m.gravity = 0.3f;
    m.floorY = floorY; m.cell = kMist; m.blend = kAlpha; m.flags = kGrow; m.color = kBloodYellow;
    s_stats.spawned += 10;
}

void Fountain(const float top[3], float rim, float poolY, const float rgb[3]) {
    if (!Enabled()) return;
    const V3 c = Load(top);
    auto drop = [&](V3 p, V3 v, float size, float alpha, float light) {
        // it lives exactly until it reaches the pool
        const float h = poolY - p.y, vy = v.y;
        Particle& q = NewParticle();
        q.p = p; q.v = v; q.drag = 0; q.gravity = 1; q.floorY = 1e9f;
        q.life = (-vy + std::sqrt(vy * vy + 2 * kGravity * h)) / kGravity;
        q.size0 = q.size1 = size; q.a0 = alpha; q.a1 = alpha * 0.7f;
        for (int k = 0; k < 3; ++k) q.c0[k] = q.c1[k] = std::fmin(1.0f, rgb[k] * light);
        q.cell = kStreak; q.blend = kAlpha; q.flags = kStretch | kWater;
        s_stats.spawned++;
    };
    auto around = [&](float r, float a) { return V3{std::cos(a) * r, 0, std::sin(a) * r}; };
    for (int i = 0; i < 22; ++i) {                   // the jet: up, and out past the rim
        const float a = Rnd(0, 6.2831853f), rise = Rnd(2300, 3000);
        const float air = (rise + std::sqrt(rise * rise + 2 * kGravity * (poolY - c.y))) / kGravity;
        drop(c + around(Rnd(0, 40), a), around(rim * Rnd(0.75f, 1.06f) / air, a) + V3{0, -rise, 0},
             Rnd(5, 9), Rnd(0.3f, 0.55f), Rnd(0.9f, 1.2f));
    }
    for (int i = 0; i < 34; ++i) {                   // the sheet over the rim
        const float a = Rnd(0, 6.2831853f);
        drop(c + around(rim * 1.01f, a), around(Rnd(40, 110), a) + V3{0, Rnd(0, 200), 0},
             Rnd(7, 16), Rnd(0.2f, 0.42f), Rnd(0.75f, 1.05f));
    }
    for (int i = 0; i < 3; ++i) {                    // spray where it strikes the pool
        Particle& q = NewParticle();
        q.p = V3{c.x, poolY - 25, c.z} + around(rim * Rnd(0.95f, 1.1f), Rnd(0, 6.2831853f));
        q.v = V3{Rnd(-60, 60), -Rnd(60, 180), Rnd(-60, 60)};
        q.life = Rnd(0.35f, 0.7f); q.size0 = Rnd(35, 55); q.size1 = Rnd(110, 170);
        q.rot = Rnd(0, 6.28f); q.spin = Rnd(-0.5f, 0.5f);
        for (int k = 0; k < 3; ++k) q.c0[k] = q.c1[k] = rgb[k] * 0.8f;
        q.a0 = Rnd(0.14f, 0.24f); q.a1 = 0; q.drag = 1.5f; q.gravity = 0;
        q.floorY = 1e9f; q.cell = kMist; q.blend = kAlpha; q.flags = kGrow;
        s_stats.spawned++;
    }
}

void Waterfall(const float a[3], const float b[3], const float out[3], float floorY, const float rgb[3]) {
    if (!Enabled()) return;
    const V3 from = Load(a), along = Load(b) - from, o = Load(out);
    const float h = floorY - from.y, fall = std::sqrt(2 * kGravity * h);
    // The calls come unevenly: pour what fell since the last one, each drop
    // already as far down as its share of that time.
    static double last = -1;
    const float since = last < 0 || s_time < last || s_time - last > 0.12 ? 1 / 30.0f : (float)(s_time - last);
    last = s_time;
    const int pour = (int)(since * 1000.0f + Rnd(0, 1));
    for (int n = 0; n < pour; ++n) {
        const int i = (int)Rnd(0, 29.99f);
        // most of it runs in ropes that wander along the sill, the rest fills in
        const float rope = 0.5f + 0.42f * std::sin((float)(i % 5) * 1.9f + (float)s_time * 0.35f);
        float u = i < 18 ? rope + Rnd(-0.06f, 0.06f) : Rnd(0, 1);
        u = std::fmin(1.0f, std::fmax(0.0f, u));
        const bool body = i % 3 == 0;                // broad soft sheets under the fine threads
        Particle& q = NewParticle();
        q.p = from + along * u + V3{0, Rnd(-30, 60), 0};
        q.v = o * Rnd(240, 420) + V3{Rnd(-25, 25), Rnd(0, 350), Rnd(-25, 25)};
        q.drag = 0; q.gravity = 1; q.floorY = 1e9f;
        q.life = (std::sqrt(q.v.y * q.v.y + 2 * kGravity * h) - q.v.y) / kGravity;
        q.size0 = body ? Rnd(110, 200) : Rnd(14, 30); q.size1 = q.size0 * 1.7f;
        q.a0 = body ? Rnd(0.14f, 0.24f) : Rnd(0.25f, 0.5f); q.a1 = q.a0 * 0.75f;
        const float light = Rnd(0.75f, 1.1f);
        for (int k = 0; k < 3; ++k) q.c0[k] = q.c1[k] = std::fmin(1.0f, rgb[k] * light);
        q.cell = kStreak; q.blend = kAlpha; q.flags = kStretch | kWater;
        const float early = Rnd(0, since);
        q.p = q.p + q.v * early + V3{0, 0.5f * kGravity * early * early, 0};
        q.v.y += kGravity * early; q.age = early;
        s_stats.spawned++;
    }
    const V3 foot = from + o * (330.0f * fall / kGravity) + V3{0, h, 0};
    for (int i = 0; i < 6; ++i) {                    // spray thrown up where it breaks
        const bool drop = i > 1;
        Particle& q = NewParticle();
        q.p = foot + along * Rnd(0, 1) + V3{0, -20, 0};
        q.v = drop ? V3{Rnd(-500, 500), -Rnd(700, 1900), Rnd(-500, 500)} : V3{Rnd(-120, 120), -Rnd(120, 320), Rnd(-120, 120)};
        q.life = drop ? -2 * q.v.y / kGravity : Rnd(0.6f, 1.1f);
        q.size0 = drop ? Rnd(8, 14) : Rnd(120, 200); q.size1 = drop ? q.size0 : Rnd(420, 640);
        q.rot = Rnd(0, 6.28f); q.spin = Rnd(-0.4f, 0.4f);
        for (int k = 0; k < 3; ++k) q.c0[k] = q.c1[k] = rgb[k] * (drop ? 1.0f : 0.8f);
        q.a0 = drop ? 0.45f : Rnd(0.12f, 0.2f); q.a1 = 0;
        q.drag = drop ? 0 : 1.2f; q.gravity = drop ? 1.0f : 0.0f; q.floorY = 1e9f;
        q.cell = drop ? kStreak : kMist; q.blend = kAlpha; q.flags = drop ? kStretch : kGrow;
        s_stats.spawned++;
    }
}

// ------------------------------------------------------------------- frame --
void Frame(float dt) {
    if (!Enabled() || dt <= 0) return;
    if (dt > 0.05f) dt = 0.05f;
    s_time += dt;
    // pending pools: a body has fallen
    for (auto& q : s_pools) {
        if (!q.alive || s_time < q.at) continue;
        q.alive = false;
        Entity* e = q.ent;
        if (!e || !e->jointsStructs) continue;
        const MATRIX& m = e->jointsStructs[0].world;
        float body[3] = {(float)m.t[0], (float)m.t[1], (float)m.t[2]};
        if (s_bodyLocator) s_bodyLocator(e, body);
        Decal& d = NewDecal();
        d.n = {0, -1, 0}; d.p = {body[0], q.floorY - 1.0f, body[2]};
        DecalAxes(d, d.n, Rnd(220, 320), Rnd(0, 6.28f), {0, 0, 0}, 1);
        d.life = 40; d.grow = 6.0f;
        SetColor(d.rgb, kBloodRGB[q.color == kBloodRed ? kBloodDark : q.color], 0.5f);
        d.alpha = 0.9f; d.cell = kPool; d.blend = kAlpha;
    }
    // fire emitters
    for (auto& e : s_emit) {
        if (!e.alive) continue;
        if (s_time > e.until) { e.alive = false; continue; }
        e.accum += dt * 40.0f;
        while (e.accum >= 1) {
            e.accum -= 1;
            Particle& q = NewParticle();
            q.p = e.p + V3{Rnd(-0.35f, 0.35f) * e.size, 0, Rnd(-0.35f, 0.35f) * e.size};
            q.v = V3{Rnd(-60, 60), -Rnd(500, 900), Rnd(-60, 60)};
            q.life = Rnd(0.35f, 0.7f); q.size0 = e.size * Rnd(0.5f, 0.8f); q.size1 = e.size * 0.2f;
            q.c0[0] = 1; q.c0[1] = 0.9f; q.c0[2] = 0.6f; q.c1[0] = 0.9f; q.c1[1] = 0.25f; q.c1[2] = 0.05f;
            q.a0 = 1; q.a1 = 0; q.drag = 0.8f; q.gravity = -0.02f;
            q.floorY = 1e9f; q.cell = kFlame0; q.blend = kAdd; q.flags = kGrow | kAnim | kHot;
            if (Rnd() < 0.12f) {
                float sp[3] = {q.p.x, q.p.y - e.size * 0.8f, q.p.z};
                Smoke(sp, e.size * 0.9f, 0.4f, 1.6f);
            }
            if (Rnd() < 0.08f) {
                Particle& s = NewParticle();
                s.p = q.p; s.v = V3{Rnd(-300, 300), -Rnd(600, 1600), Rnd(-300, 300)};
                s.life = Rnd(0.4f, 1.0f); s.size0 = 3; s.size1 = 1.5f;
                s.c0[0] = 1; s.c0[1] = 0.7f; s.c0[2] = 0.2f; s.c1[0] = 0.8f; s.c1[1] = 0.2f; s.c1[2] = 0.0f;
                s.a0 = 1; s.a1 = 0; s.drag = 0.6f; s.gravity = 0.15f;
                s.floorY = e.floorY; s.cell = kSpark; s.blend = kAdd; s.flags = kStretch | kHot;
            }
        }
    }
    for (auto& q : s_parts) {
        if (!q.alive) continue;
        q.age += dt;
        if (q.age >= q.life) { q.alive = false; continue; }
        V3 prev = q.p;
        q.v.y += kGravity * q.gravity * dt;
        q.v = q.v * std::exp(-q.drag * dt);
        q.p = q.p + q.v * dt;
        q.rot += q.spin * dt;
        if (!(q.flags & (kSplat | kBounce))) continue;
        if (q.flags & kRest) {
            // casings: bounce on whatever is below, tell ModernSfx once, settle
            V3 step = q.p - prev;
            float len = Len(step), t = len;
            if (len > 0.5f) {
                V3 dir = step * (1.0f / len);
                float o[3] = {prev.x, prev.y, prev.z}, dd[3] = {dir.x, dir.y, dir.z};
                t = Room3D_Raycast(o, dd, len, 0);
            }
            bool contact = t < len || q.p.y >= q.floorY;
            if (!contact) continue;
            if (t < len) { q.p = prev + (q.p - prev) * (t / len); q.floorY = std::fmin(q.floorY, q.p.y); }
            else q.p.y = q.floorY;
            const float speed = Len(q.v);
            if (!(q.flags & kLanded)) {
                q.flags |= kLanded;
                if (s_casingLanded) { float at[3] = {q.p.x, q.p.y, q.p.z}; s_casingLanded(at, (q.flags & kShell) != 0, speed); }
            }
            q.p.y -= 1;
            q.v = {q.v.x * 0.55f + Rnd(-60, 60), -std::fabs(q.v.y) * 0.38f, q.v.z * 0.55f + Rnd(-60, 60)};
            q.spin *= 0.6f;
            if (std::fabs(q.v.y) < 220) { q.v = {0, 0, 0}; q.gravity = 0; q.spin = 0; q.flags &= ~kBounce; }
            continue;
        }
        // surfaces: modern room mesh first, then the floor plane
        V3 step = q.p - prev;
        float len = Len(step);
        if (len > 0.5f) {
            V3 dir = step * (1.0f / len);
            float o[3] = {prev.x, prev.y, prev.z}, dd[3] = {dir.x, dir.y, dir.z};
            float t = Room3D_Raycast(o, dd, len, 0);
            if (t < len) {
                V3 hit = prev + dir * t;
                if (q.flags & kSplat) {
                    V3 n = SurfaceNormal(prev, dir, t);
                    Splat(hit, n, q.size0 * Rnd(3.0f, 6.0f), q.v, q.color, -1);
                    q.alive = false;
                } else {
                    q.p = hit; q.v = q.v * -0.3f;
                    q.flags &= ~kBounce;
                }
                continue;
            }
        }
        if (q.p.y >= q.floorY) {
            if (q.flags & kSplat) {
                Splat({q.p.x, q.floorY, q.p.z}, {0, -1, 0}, q.size0 * Rnd(3.0f, 7.0f), q.v, q.color, -1);
                q.alive = false;
            } else {
                q.p.y = q.floorY - 1; q.v.y = -q.v.y * 0.35f; q.v.x *= 0.6f; q.v.z *= 0.6f;
                q.flags &= ~kBounce;
            }
        }
    }
    for (auto& d : s_decals) {
        if (!d.alive) continue;
        d.age += dt;
        // a fresh wound pumps a few spurts out of the hit spot as the body moves
        if (d.attached && d.cell == kWound && d.age < 0.75f && d.age >= d.nextPulse && d.hasPrev && d.ent) {
            d.nextPulse += Rnd(0.14f, 0.2f);
            const float floorY = (float)d.ent->scaMatrixData.localMatrix.t[1];
            const float* rgb = kBloodRGB[d.color & 3];
            const int n = 2 + (int)(Rnd() * 3);
            for (int i = 0; i < n; ++i) {
                Particle& q = NewParticle();
                q.p = d.curP + d.n * 6.0f;
                q.v = Cone(d.n, 0.6f) * Rnd(350, 1000) + (d.curP - d.prevP) * 20.0f;
                q.life = Rnd(0.45f, 0.8f); q.size0 = q.size1 = Rnd(9.0f, 16.0f);
                SetColor(q.c0, rgb, Rnd(0.85f, 1.1f)); SetColor(q.c1, rgb, 0.8f);
                q.a0 = q.a1 = 0.95f; q.drag = 0.6f; q.gravity = 1;
                q.floorY = floorY; q.cell = i & 1 ? kDroplet : kStreak; q.blend = kAlpha;
                q.flags = (i & 1 ? 0 : kStretch) | kSplat; q.color = d.color;
                s_stats.spawned++;
            }
        }
        if (d.age >= d.life) d.alive = false;
    }
}

void Casing(const float p[3], const float v[3], bool shell, float floorY) {
    if (!Enabled()) return;
    Particle& q = NewParticle();
    q.p = {p[0], p[1], p[2]}; q.v = {v[0], v[1], v[2]};
    // a little larger than life (a 9 mm case is ~30 x 16 units) so it reads at play distance
    q.life = 12.0f; q.size0 = q.size1 = shell ? 36.0f : 24.0f;
    q.rot = Rnd(0, 6.28f); q.spin = Rnd(-28, 28);
    const float white[3] = {1.25f, 1.25f, 1.25f};        // colours are baked in the cell; lift for the dim ambient
    SetColor(q.c0, white, 1); SetColor(q.c1, white, 1);
    q.a0 = q.a1 = 1; q.drag = 0.15f; q.gravity = 1;
    q.floorY = floorY; q.cell = shell ? kShellCell : kCasingCell; q.blend = kAlpha;
    q.flags = kBounce | kRest | kElong | (shell ? kShell : 0);
    s_stats.spawned++;
}

void BulletHole(const float pp[3], const float dd[3], float power) {
    if (!Enabled()) return;
    V3 p = {pp[0], pp[1], pp[2]}, dir = Unit(V3{dd[0], dd[1], dd[2]});
    if (Len(dir) < 0.5f) return;
    // keep the 80 newest holes
    int holes = 0, oldest = -1; float oldestAge = -1;
    for (int k = 0; k < kMaxDecals; ++k) {
        const Decal& d = s_decals[k];
        if (!d.alive || (d.cell != kBulletHole && d.cell != kBulletHoleB)) continue;
        ++holes;
        if (d.age > oldestAge) { oldestAge = d.age; oldest = k; }
    }
    if (holes >= 80 && oldest >= 0) s_decals[oldest].alive = false;
    V3 n = SurfaceNormal(p - dir * 60.0f, dir, 60.0f);
    Decal& d = NewDecal();
    d.n = n;
    d.p = p + n * 1.2f;
    // a glancing round tears an oval
    const float graze = 1.0f / std::fmax(0.35f, std::fabs(Dot(dir, n)));
    DecalAxes(d, n, 55.0f * power * Rnd(0.9f, 1.1f), Rnd(0, 6.2831853f), dir, std::fmin(graze, 2.0f));
    d.life = 1e9f;
    d.grow = 0;
    const float white[3] = {1, 1, 1};
    SetColor(d.rgb, white, 1);
    d.alpha = 1;
    d.cell = Rnd() < 0.5f ? kBulletHole : kBulletHoleB;
    d.blend = kAlpha;
}

void SetCasingLanded(void (*fn)(const float p[3], bool shell, float speed)) { s_casingLanded = fn; }

void Dust(const float p[3], const float n[3], float power) {
    if (!Enabled()) return;
    V3 at = {p[0], p[1], p[2]}, nn = Unit(V3{n[0], n[1], n[2]});
    const int puffs = 2 + (int)(power * 2);
    for (int i = 0; i < puffs; ++i) {
        Particle& q = NewParticle();
        q.p = at + nn * 10.0f; q.v = Cone(nn, 0.5f) * Rnd(150, 400) * power;
        q.life = Rnd(0.5f, 0.9f); q.size0 = Rnd(25, 40); q.size1 = Rnd(110, 170) * power;
        const float grey = Rnd(0.55f, 0.7f);
        q.c0[0] = grey; q.c0[1] = grey * 0.96f; q.c0[2] = grey * 0.9f;
        SetColor(q.c1, q.c0, 1);
        q.a0 = Rnd(0.35f, 0.5f); q.a1 = 0; q.drag = 3.5f; q.gravity = 0.03f;
        q.floorY = 1e9f; q.cell = kSmoke; q.blend = kAlpha; q.flags = kGrow;
        s_stats.spawned++;
    }
    for (int i = 0; i < 5; ++i) {   // grit
        Particle& q = NewParticle();
        q.p = at + nn * 6.0f; q.v = Cone(nn, 0.7f) * Rnd(600, 1400);
        q.life = Rnd(0.3f, 0.6f); q.size0 = q.size1 = Rnd(3, 6);
        q.c0[0] = q.c1[0] = 0.5f; q.c0[1] = q.c1[1] = 0.47f; q.c0[2] = q.c1[2] = 0.42f;
        q.a0 = 1; q.a1 = 0.6f; q.drag = 1.0f; q.gravity = 1;
        q.floorY = 1e9f; q.cell = kDroplet; q.blend = kAlpha; q.flags = 0;
        s_stats.spawned++;
    }
}

// ----------------------------------------------------------------- collect --
void Collect(const float A[9], const float b[3], std::vector<ViewQuad>& out) {
    if (!Enabled()) return;
    auto view = [&](V3 p) { return V3{A[0] * p.x + A[1] * p.y + A[2] * p.z + b[0],
                                      A[3] * p.x + A[4] * p.y + A[5] * p.z + b[1],
                                      A[6] * p.x + A[7] * p.y + A[8] * p.z + b[2]}; };
    auto viewDir = [&](V3 v) { return V3{A[0] * v.x + A[1] * v.y + A[2] * v.z,
                                         A[3] * v.x + A[4] * v.y + A[5] * v.z,
                                         A[6] * v.x + A[7] * v.y + A[8] * v.z}; };
    for (const auto& q : s_parts) {
        if (!q.alive) continue;
        float t = q.age / q.life;
        float size = q.size0 + (q.size1 - q.size0) * ((q.flags & kGrow) ? std::sqrt(t) : t);
        float a = q.a0 + (q.a1 - q.a0) * t;
        if (a <= 0.003f || size <= 0.1f) continue;
        ViewQuad vq;
        V3 c = view(q.p);
        // a drop flying past the lens would blow up into a flat disc
        if (q.blend == kAlpha && !(q.flags & kGrow)) {
            a *= std::fmax(0.0f, std::fmin(1.0f, (c.z - 450.0f) / 500.0f));
            if (a <= 0.003f) continue;
        }
        int cell = q.cell;
        if (q.flags & kAnim) cell = kFlame0 + ((int)(q.age * 18.0f) & 3);
        CellUV(cell, vq.uv);
        V3 axisU, axisV;
        V3 vv = viewDir(q.v);
        float sp = std::sqrt(vv.x * vv.x + vv.y * vv.y);
        if ((q.flags & kStretch) && sp > 1.0f) {
            V3 dir = {vv.x / sp, vv.y / sp, 0};
            // motion blur over ~1/45 s for sparks; liquid reads as drops with short tails
            float length = q.blend == kAdd || (q.flags & kWater) ? size + sp * 0.030f : size * 1.4f + sp * 0.009f;
            axisU = dir * (length * 0.5f);
            axisV = V3{-dir.y, dir.x, 0} * (size * 0.5f);
            c = c - dir * (length * 0.5f - size * 0.5f);   // centre behind the head
        } else {
            // Soft volumes (mist, smoke) would cut a hard line through the body
            // or wall they start in; pull them toward the eye by their radius
            // and shrink them to keep the same screen footprint.
            if ((q.flags & kGrow) && c.z > 1.0f) {
                float f = (c.z - std::fmin(size * 0.5f, c.z * 0.5f)) / c.z;
                c = c * f; size *= f;
            }
            float cs = std::cos(q.rot), sn = std::sin(q.rot);
            const float aspect = (q.flags & kElong) ? ((q.flags & kShell) ? 3.2f : 2.3f) : 1.0f;
            axisU = V3{cs, sn, 0} * (size * 0.5f * aspect);
            axisV = V3{-sn, cs, 0} * (size * 0.5f);
            // a spinning case flashes as it catches the light
            if ((q.flags & kElong) && q.spin != 0) {
                const float flash = std::pow(std::fabs(std::sin(q.rot * 1.7f)), 12.0f);
                if (flash > 0.05f) {
                    ViewQuad g;
                    CellUV(kSpark, g.uv);
                    const float h = size * 0.9f;
                    const V3 gc = c - V3{0, 0, 2};
                    const V3 gq[4] = {gc + V3{-h, -h, 0}, gc + V3{h, -h, 0}, gc + V3{h, h, 0}, gc + V3{-h, h, 0}};
                    for (int k = 0; k < 4; ++k) { g.v[k][0] = gq[k].x; g.v[k][1] = gq[k].y; g.v[k][2] = gq[k].z; }
                    g.rgba[0] = flash; g.rgba[1] = 0.85f * flash; g.rgba[2] = 0.55f * flash; g.rgba[3] = flash;
                    g.blend = kAdd;
                    out.push_back(g);
                }
            }
        }
        V3 corners[4] = {c - axisU - axisV, c + axisU - axisV, c + axisU + axisV, c - axisU + axisV};
        for (int k = 0; k < 4; ++k) { vq.v[k][0] = corners[k].x; vq.v[k][1] = corners[k].y; vq.v[k][2] = corners[k].z; }
        float col[3] = {q.c0[0] + (q.c1[0] - q.c0[0]) * t, q.c0[1] + (q.c1[1] - q.c0[1]) * t, q.c0[2] + (q.c1[2] - q.c0[2]) * t};
        if (q.blend == kAdd) {                         // premultiplied for additive blending
            vq.rgba[0] = col[0] * a; vq.rgba[1] = col[1] * a; vq.rgba[2] = col[2] * a; vq.rgba[3] = a;
        } else {
            vq.rgba[0] = col[0] * s_ambient[0]; vq.rgba[1] = col[1] * s_ambient[1]; vq.rgba[2] = col[2] * s_ambient[2]; vq.rgba[3] = a;
        }
        vq.blend = q.blend;
        out.push_back(vq);
    }
    for (const auto& d : s_decals) {
        if (!d.alive) continue;
        float grow = d.grow > 0 ? std::fmin(1.0f, d.age / d.grow) : 1.0f;
        grow = d.cell == kPool ? std::sqrt(grow) : grow;
        float fade = d.life < 1e8f ? std::fmin(1.0f, (d.life - d.age) / 8.0f) : 1.0f;
        float a = d.alpha * fade;
        if (a <= 0.003f) continue;
        V3 centre = d.attached ? d.curP : d.p;
        V3 u = d.u * (0.35f + 0.65f * grow), w = d.w * (0.35f + 0.65f * grow);
        if (d.cell == kPool) { u = d.u * grow; w = d.w * grow; }
        ViewQuad vq;
        CellUV(d.cell, vq.uv);
        if (d.attached) {
            // wounds face the camera when their surface does; hidden otherwise
            V3 c = view(centre);
            V3 nv = viewDir(d.n);
            if (nv.z > 0.15f) continue;                // pointing away from the camera
            c.z -= 2.0f;                               // just in front of the skin
            float s = Len(d.u) * (0.35f + 0.65f * grow);
            V3 au = {s, 0, 0}, av = {0, s, 0};
            V3 corners[4] = {c - au - av, c + au - av, c + au + av, c - au + av};
            for (int k = 0; k < 4; ++k) { vq.v[k][0] = corners[k].x; vq.v[k][1] = corners[k].y; vq.v[k][2] = corners[k].z; }
        } else {
            V3 corners[4] = {centre - u - w, centre + u - w, centre + u + w, centre - u + w};
            for (int k = 0; k < 4; ++k) { V3 c = view(corners[k]); vq.v[k][0] = c.x; vq.v[k][1] = c.y; vq.v[k][2] = c.z; }
        }
        vq.rgba[0] = d.rgb[0] * s_ambient[0]; vq.rgba[1] = d.rgb[1] * s_ambient[1]; vq.rgba[2] = d.rgb[2] * s_ambient[2];
        vq.rgba[3] = a;
        vq.blend = d.blend;
        out.push_back(vq);
    }
}

}  // namespace ModernFx
