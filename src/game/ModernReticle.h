// Port addition; no original executable addresses.
//
// ModernReticle: the over-the-shoulder aiming reticle, RE4-remake style.
// It blooms when the gun comes up, after each shot and while the view swings,
// and tightens while the aim is held steady. Its shape follows the weapon:
// four ticks for the pistols and magnums, a ring sized to the real pellet
// cone for the shotgun, a range ladder for the launchers, a wide ring for the
// flamethrower. It turns red over an enemy and flashes a hit marker when a
// round connects (orange for the head, larger and red for a kill). ModernAim
// feeds it; TmdRenderer draws it at native resolution above the scene. The
// RE4 laser sight itself is a ModernFx beam (ModernFx::Laser).
#pragma once
#include <vector>

namespace ModernReticle {

struct ScreenQuad {
    float p[4][2];      // pixel offsets from the reticle centre (Y down)
    float uv[4][2];
    float rgba[4];
};

bool Enabled();      // RE1_MODERN_RETICLE=0 restores the original-port cross
bool LaserEnabled(); // RE1_AIM_LASER=0 hides the laser sight

// Every frame the player aims: the weapon, the world point under the
// reticle (Y down), whether an enemy is there, and the aim angles (radians).
void Aim(unsigned int weapon, const float point[3], bool onEnemy, float yaw, float pitch);
void Fired(unsigned int weapon);
void Hit(bool head, bool kill);

// The aim point while the reticle is up this frame.
bool Visible(float point[3]);

// The reticle's quads. pixel: device pixels per reference pixel (1080p);
// focalPx: projection focal length in device pixels (sizes the shotgun cone).
void Collect(float pixel, float focalPx, std::vector<ScreenQuad>& out);

// RGBA8 atlas (128x128, 2x2 cells) built on first use.
const unsigned char* AtlasPixels(int* width, int* height);

// How far a shot fired now may stray from the reticle centre (radians):
// the reticle's open gap, 0 when fully focused. ModernAim applies it.
float SpreadRadians(unsigned int weapon);

// For tests: the current bloom (0 steady .. ~1.3 just fired).
float Bloom();
void Reset();

}  // namespace ModernReticle
