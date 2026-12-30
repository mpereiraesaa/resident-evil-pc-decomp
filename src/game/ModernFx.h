// Port addition; no original executable addresses.
//
// ModernFx: real-time particles and decals drawn inside the 3D model pass
// (TmdRenderer's sorted, depth-tested triangle list): blood sprays, mist,
// droplets that land as floor/wall splats, wounds that stay on a body, pools
// under corpses, and the general effects (sparks, fire, smoke, explosions).
// It replaces the original flat billboard sprites where it is wired in.
//
// Coordinates are the game's world space (Y down, ~1600 units per metre).
// Simulation runs once per presented frame on real time; nothing here
// touches game state, timing or randomness of the original logic.
#pragma once
#include <vector>
#include "StairFrame.h"

struct Entity;

namespace ModernFx {

enum Blend { kAlpha = 0, kAdd = 1 };

// A quad already in the renderer's view space (x right, y up, z forward).
struct ViewQuad {
    float v[4][3];
    float uv[4][2];
    float rgba[4];
    int blend;
};

// Blood colours by enemy type (red, green hunter ichor, yellow insect...).
enum BloodColor { kBloodRed = 0, kBloodDark = 1, kBloodGreen = 2, kBloodYellow = 3 };
int BloodColorFor(int enemyId);

bool Enabled();
// Effect clock in seconds (real time, scaled by RE1_FX_TIMESCALE for captures).
double Clock();
void Frame(float dt);                       // advance; dt in seconds (0 = paused)
void ClearAll();                            // room change / reload
void MoveWorld(const StairFrame& frame);     // the frame moved (a stair cluster crossing): every loose effect follows
void SetAmbient(float r, float g, float b);  // scene light for alpha-blended effects

// --- blood ------------------------------------------------------------------
// A bullet-type hit at p travelling along dir (unit). power: 1 handgun,
// ~2 shotgun pellet group, ~3 magnum, more for explosives.
void BloodHit(const float p[3], const float dir[3], float power, int color, float floorY);
// A slow spurt with no bullet behind it (a bite, a scripted wound).
void BloodSpurt(const float p[3], const float dir[3], float amount, int color, float floorY);
// Radial gore burst (head explosion, rocket).
void BloodBurst(const float p[3], float power, int color, float floorY);
// A wound decal riding on an entity joint (world hit point, shot direction).
void Wound(Entity* ent, int joint, const float p[3], const float dir[3], int color);
// A pool spreading under a body after a delay (seconds).
void Pool(Entity* ent, int color, float floorY, float delay);
// Re-evaluate attached decals from the entity's current (posed) joints.
void UpdateAttachments(Entity* ent);
void ForgetEntity(Entity* ent);
// Where a body actually lies when something other than its joints decides
// (ModernPose's ragdoll): the pool spreads there.
void SetBodyLocator(bool (*fn)(Entity* ent, float p[3]));

// --- general effects ----------------------------------------------------------
void Sparks(const float p[3], const float normal[3], float power, float floorY);
void Smoke(const float p[3], float size, float density, float life);
void Fire(const float p[3], float size, float seconds, float floorY);
void Explosion(const float p[3], float power, float floorY);
void MuzzleFlash(const float p[3], const float dir[3], float power);
// A hot point light sprite for one frame (rocket motor, grenade tracer).
void Glow(const float p[3], float size, float r, float g, float b);
// One tongue of a moving flame (flamethrower stream, burning debris) at p
// travelling with v (units/s); call every frame the source exists.
void FlameAt(const float p[3], const float v[3], float size, float floorY);

// One game tick (1/30 s) of the acid a zombie throws up: heavy drops and
// strings leaving p along dir (unit), which stain what they land on.
void Spit(const float p[3], const float dir[3], float floorY);

// One game tick (1/30 s) of a running fountain: a jet at the centre of a round
// basin, water over the basin's rim, splashes and rings on the pool below.
// top: centre of the basin's lip; poolY: the water it falls into.
void Fountain(const float top[3], float rim, float poolY, const float rgb[3]);

// One game tick of water pouring over a sill from a to b, thrown towards out
// (horizontal), and breaking on the floor or pool at floorY.
void Waterfall(const float a[3], const float b[3], const float out[3], float floorY, const float rgb[3]);

// A spent casing thrown from the ejection port with velocity v: brass for
// pistols, a red hull for the shotgun. It bounces, settles and stays a while.
void Casing(const float p[3], const float v[3], bool shell, float floorY);
// Called once when a casing first strikes a surface (ModernSfx plays the
// bounce). speed: units/s at impact.
void SetCasingLanded(void (*fn)(const float p[3], bool shell, float speed));
// A bullet hole where a round struck the room (p on the surface, dir the
// shot). It stays for the rest of the visit (the oldest go past 80); power
// scales it (pellet 0.6, pistol 1, magnum 1.4).
void BulletHole(const float p[3], const float dir[3], float power);
// Plaster dust kicked off a wall where a round struck it (n: surface normal
// or the reversed shot direction).
void Dust(const float p[3], const float n[3], float power);

// Visible geometry for this frame. view = A * world + b (A row-major 3x3).
void Collect(const float A[9], const float b[3], std::vector<ViewQuad>& out);

// RGBA8 atlas (256x256, 4x4 cells) built procedurally on first use.
const unsigned char* AtlasPixels(int* width, int* height);

// Counters for logs and tests.
struct Stats { int particles, decals, spawned, landed; };
Stats GetStats();

}  // namespace ModernFx
