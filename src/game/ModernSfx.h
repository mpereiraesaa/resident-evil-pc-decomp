// Port addition; no original executable addresses.
//
// ModernSfx: the impact sounds the original never had - bullets into flesh,
// bone cracking on a headshot, blood spattering the floor and walls after a
// hit, rounds striking plaster or ricocheting, brass casings and shotgun
// shells bouncing, debris raining after an explosion. Every clip is
// synthesised at start-up (no new asset files) in a few variants, positioned
// against the current camera (distance and pan) and played through the audio
// backend's port voices (PortSfx_Play), outside the game's 80 sound banks.
// The original weapon, enemy and room sounds are untouched.
#pragma once

namespace ModernSfx {

enum Sound {
    kFlesh = 0,      // handgun round into a body
    kFleshHeavy,     // magnum / shotgun / point-blank
    kHeadshot,       // bone crack + wet burst
    kSplatter,       // blood landing on the floor and walls behind a hit
    kWallHit,        // round into plaster / wood, crumbling debris
    kRicochet,       // whine off a hard surface
    kCasing,         // brass pistol casing bounce
    kShell,          // plastic shotgun shell bounce
    kDebris,         // explosion aftermath: rumble and falling debris
    kBodyFall,       // a body hitting the floor
    kLimbThud,       // an arm, leg or head knocking the floor
    kSoundCount
};

bool Enabled();

// Camera for positioning, as the renderer's world->view affine
// (view = A * world + b, A row-major 3x3, x right, z forward), and the tick
// that starts delayed sounds. `running` false holds delayed sounds.
void Frame(const float A[9], const float b[3], bool running);

// Play `s` at world point p (Y down), `delay` seconds from now (ModernFx
// clock); volume scales the clip's own level. p may be NULL (no position).
void Play(Sound s, const float p[3], float volume, float delay);

// Drop pending sounds (room change).
void Clear();

// Synthesised clip data, for tests and the WAV dump (22050 Hz mono S16).
const short* Clip(Sound s, int variant, unsigned int* frames);
int Variants();
int SampleRate();

}  // namespace ModernSfx
