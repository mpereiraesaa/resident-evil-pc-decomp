// Port addition; no original executable addresses. See ModernFxEffects.h.
#include "ModernFxEffects.h"
#include "ModernFx.h"
#include "ModernSfx.h"
#include "../Globals.h"
#include "../DebugPrint.h"
#include "Entities.h"
#include "ModernLayout.h"
#include <cmath>
#include <cstdlib>

namespace {

enum Kind : unsigned char {
    kOriginal = 0,   // drawn by the original sprite code
    kHidden,         // part of an event ModernFx already drew
    kBlood,          // type 0: blood spurts (bites, scripted gore)
    kMuzzle,         // types 5, 0x0B, 0x11: muzzle flashes, rocket backblast
    kGunSmoke,       // type 9, group 11: barrel smoke after a shot
    kSmoke,          // type 9, other groups: impact / scripted smoke
    kFlame,          // type 0x0C: flamethrower stream
    kBurning,        // type 0x0E, groups 0/1: fire left by a flame round
    kSparks,         // type 0x0E, other groups: ember bursts
    kTrail,          // grenade / rocket trail puffs
    kProjectile,     // type 8 groups 2 / 7 fired by the player: rocket, grenade
    kFountain,       // the greenhouse fountain; group 8 runs red (poisoned)
    kGlint,          // the jewel eye of the stag, seen with the lights off
    kWaterfall,      // the drained lake pouring from its grating
    kSpit,           // a zombie's acid, see ModernFxEffects_BeginSpit
    kRoomFire,       // a room's own static fire sprite, see kRoomSprites
};

// Room-specific sprite types (declared per room in the RDT) whose art is
// known. Everything else a room declares keeps its original sprite.
struct RoomSprite { unsigned char stage, room, type; Kind kind; };   // stage: g_stageId (0-based)
const RoomSprite kRoomSprites[] = {
    {0, 0x01, 32, kRoomFire},   // ROOM1010: crackling sparks + smoke on a fixed spot
    // ROOM10C0 / 60C0: the fountain is two sprites, the spray and the pour
    // beneath it, on one spot. The first draws all of it.
    {0, 0x0C, 0x13, kFountain}, {0, 0x0C, 0x1B, kHidden},
    {5, 0x0C, 0x13, kFountain}, {5, 0x0C, 0x1B, kHidden},
    {2, 0x02, 0x02, kWaterfall},   // ROOM3020: the drained lake over the culvert
};

const float kStagEye[3] = {4870.0f, -3946.0f, 11470.0f};

struct Slot {
    Kind kind;
    bool emitted;
    int frames;
    float prev[3];
    float dir[3];    // kSpit: where the mouth points
    bool room;       // stands at a fixed place of the room
};
Slot s_slots[64];
int s_event = -1;
Kind s_scope = kOriginal;   // kind forced on spawns inside an event or trail
double s_lastSpurt = -1;
int s_updating = -1;

// Own generator: never disturb the original logic's rand() sequence.
unsigned int s_seed = 0x9E3779B9u;
float Rnd01() { s_seed ^= s_seed << 13; s_seed ^= s_seed >> 17; s_seed ^= s_seed << 5; return (s_seed & 0xFFFFFF) / 16777216.0f; }

bool Active() {
    static int on = -1;
    if (on < 0) {
        const char* e = std::getenv("RE1_MODERN_EFFECTS");
        on = (e && e[0] == '0') ? 0 : 1;
    }
    return on && ModernFx::Enabled();
}

Kind KindFor(unsigned char type, unsigned char group) {
    if (type == 0x0E && group <= 1) return kBurning;   // fire left by a flame round outlives the blast
    if (type == 0x0C && group == 0x19 && g_stageId == 6 && g_roomId == 0x15) return kGlint;   // ROOM7150
    if (s_scope != kOriginal) return s_scope;
    if (s_updating >= 0) {
        const Kind parent = s_slots[s_updating].kind;
        if (parent == kHidden) return kHidden;
        if (parent == kRoomFire && type == 0x09) return kTrail;   // its smoke: light wisps
        // Projectile bodies are spawned by the fire code; the type-8 billboards
        // a running effect drops behind it (groups 1 grenade, 2 rocket) are the trail.
        if (type == 0x08 && (group == 1 || group == 2)) return kTrail;
    }
    switch (type) {
    case 0x00: return kBlood;
    case 0x05: case 0x0B: case 0x11: return kMuzzle;
    case 0x09: return group == 11 ? kGunSmoke : kSmoke;
    case 0x0C: return kFlame;
    case 0x0E: return group <= 1 ? kBurning : kSparks;
    case 0x08: return group == 2 || group == 7 ? kProjectile : kOriginal;
    default: break;
    }
    for (const RoomSprite& r : kRoomSprites)
        if (r.stage == g_stageId && r.room == g_roomId && r.type == type) return r.kind;
    return kOriginal;
}

float PlayerFloor() { return (float)g_playerEntity.scaMatrixData.localMatrix.t[1]; }

// Heading t faces (cos t, -sin t) (ModernCamera.cpp); right is (-sin t, -cos t).
void PlayerForward(float out[3]) {
    float a = g_playerEntity.directionAngle * (6.2831853f / 4096.0f);
    out[0] = std::cos(a); out[1] = 0; out[2] = -std::sin(a);
}

void CasingLanded(const float p[3], bool shell, float speed) {
    float v = speed / 1800.0f;
    ModernSfx::Play(shell ? ModernSfx::kShell : ModernSfx::kCasing, p, v < 0.45f ? 0.45f : v > 1 ? 1 : v, 0);
}

// The player's guns that throw a casing: the pistols (Beretta, the bonus
// guns) eject brass at once, the shotgun its hull on the pump. Revolvers,
// launchers and the flamethrower keep theirs.
void EjectCasing(const float muzzle[3], bool pump) {
    const unsigned int w = g_playerEntity.equippedWeaponId;
    const bool shell = w == 3;
    // the shotgun's hull leaves on the pump (ModernFxEffects_ShotgunPump)
    if (shell != pump || !(w == 2 || w == 3 || w == 0x6f || w == 0x70)) return;
    // one shot lights several flash billboards (and the rack frame can hold
    // for two ticks): one casing per shot
    static double lastEject[2] = {-1, -1};
    double& last = lastEject[pump ? 1 : 0];
    const double now = ModernFx::Clock();
    if (last >= 0 && now >= last && now - last < (pump ? 0.3 : 0.03)) return;
    last = now;
    ModernFx::SetCasingLanded(CasingLanded);
    float f[3]; PlayerForward(f);
    const float right[3] = {f[2], 0, -f[0]};
    // the port sits a hand's width behind the muzzle
    const float p[3] = {muzzle[0] - f[0] * 160, muzzle[1] + 20, muzzle[2] - f[2] * 160};
    const float side = shell ? 700 + 300 * Rnd01() : 1000 + 500 * Rnd01();
    const float back = -150 + 250 * Rnd01();
    const float v[3] = {right[0] * side + f[0] * back, -(1300 + 500 * Rnd01()), right[2] * side + f[2] * back};
    ModernFx::Casing(p, v, shell, PlayerFloor());
    dbg_printf("[modern-effects] casing %s frame=%u at=(%.0f,%.0f,%.0f)\n", pump ? "shell(pump)" : "brass(fire)",
               (unsigned int)g_playerEntity.animation_frame_id, p[0], p[1], p[2]);
}

// One-shot replacements, fired at the first positioned frame.
void EmitOnce(Kind kind, const float p[3]) {
    const float floorY = PlayerFloor();
    switch (kind) {
    case kBlood: {
        // A spurt with no shot behind it (a bite, a scripted wound): up and
        // out. The original spawns one every frame of a bite; a spurt every
        // ~0.1 s reads as pumping blood instead of a shower.
        const double now = ModernFx::Clock();
        if (s_lastSpurt >= 0 && now - s_lastSpurt < 0.1 && now >= s_lastSpurt) break;
        s_lastSpurt = now;
        float a = Rnd01() * 6.2831853f;
        float d[3] = {std::cos(a) * 0.7f, -0.7f, std::sin(a) * 0.7f};
        ModernFx::BloodSpurt(p, d, 1.0f, ModernFx::kBloodRed, floorY);
        break;
    }
    case kMuzzle: {
        float d[3]; PlayerForward(d);
        ModernFx::MuzzleFlash(p, d, 1.2f);
        break;
    }
    case kGunSmoke: ModernFx::Smoke(p, 70.0f, 0.45f, 1.1f); break;
    case kSmoke: ModernFx::Smoke(p, 200.0f, 0.8f, 2.2f); break;
    case kTrail: ModernFx::Smoke(p, 55.0f, 0.3f, 0.9f); break;
    case kSparks: {
        const float up[3] = {0, -1, 0};
        ModernFx::Sparks(p, up, 1.2f, floorY);
        break;
    }
    default: break;
    }
}

// An authored point of a room, as far over as its wall moved (RoomSpace.h).
struct Point { float p[3]; };
Point AtWall(const float at[3]) {
    float dx, dz;
    ModernLayout_SpaceAt(at[0], at[2], &dx, &dz);
    return {{at[0] + dx, at[1], at[2] + dz}};
}

// The jewel in the stag's near eye (room3d/readings/ROOM7150.toml).
void StagEyeGlint() {
    const float beat = 0.5f + 0.5f * (float)std::sin(ModernFx::Clock() * 5.0);
    ModernFx::Glow(AtWall(kStagEye).p, 60.0f + 45.0f * beat, 1.0f, 0.12f + 0.3f * beat * beat, 0.08f + 0.25f * beat * beat);
}

}  // namespace

void ModernFxEffects_CloseUp(void) {
    // ROOM7150: for the close-up the script swaps the glint for a jewel model
    // that stands far behind the wall, sized for the painted picture.
    if (!Active() || g_stageId != 6 || g_roomId != 0x15 || g_item_model_table[2] == NULL) return;
    if ((*(const unsigned char*)g_item_model_table[2] & 1) != 0) StagEyeGlint();
}

void ModernFxEffects_OnSpawn(int slot, unsigned char type, unsigned char group) {
    if (slot < 0 || slot >= 64) return;
    Slot& s = s_slots[slot];
    s = {};
    s.kind = Active() ? KindFor(type, group) : kOriginal;
    if (s.kind == kSpit && ENTITY) {
        const float a = ENTITY->angle * (6.2831853f / 4096.0f);
        s.dir[0] = std::cos(a); s.dir[1] = 0.12f; s.dir[2] = -std::sin(a);
    }
    // Each sprite still drawn from the 1996 sheets is worth replacing: name it once.
    static bool named[256][16] = {};
    if (s.kind == kOriginal && Active() && !named[type][group & 15]) {
        named[type][group & 15] = true;
        dbg_printf("[modern-effects] original sprite type=%u group=%u room=%x%02x\n", type, group,
                   (unsigned int)g_stageId + 1, (unsigned int)g_roomId);
    }
}

void ModernFxEffects_AttachToRoom(int slot) { if (slot >= 0 && slot < 64) s_slots[slot].room = true; }

void ModernFxEffects_RoomShift(int slot, int x, int z, int* dx, int* dz) {
    float mx = 0, mz = 0;
    if (slot >= 0 && slot < 64 && s_slots[slot].room) ModernLayout_SpaceAt((float)x, (float)z, &mx, &mz);
    *dx = (int)mx; *dz = (int)mz;
}

void ModernFxEffects_SetUpdating(int slot) { s_updating = slot; }

void ModernFxEffects_OnClone(int dstSlot, int srcSlot) {
    if (dstSlot < 0 || dstSlot >= 64 || srcSlot < 0 || srcSlot >= 64) return;
    s_slots[dstSlot] = {};
    s_slots[dstSlot].kind = s_slots[srcSlot].kind;
    s_slots[dstSlot].room = s_slots[srcSlot].room;
}

bool ModernFxEffects_Owns(int slot) {
    return slot >= 0 && slot < 64 && s_slots[slot].kind != kOriginal;
}

bool ModernFxEffects_Draw(int slot, int x, int y, int z, bool positioned, bool running) {
    if (!ModernFxEffects_Owns(slot)) return false;
    Slot& s = s_slots[slot];
    if (!running) return true;
    const float p[3] = {(float)x, (float)y, (float)z};
    ++s.frames;
    switch (s.kind) {
    case kHidden: break;
    case kFountain: {
        // basin and pool of the authored fountain (room3d/readings/ROOM10C0.toml)
        static const float clear[3] = {0.62f, 0.72f, 0.80f}, red[3] = {0.62f, 0.13f, 0.09f};
        const float lip[3] = {7938.0f, -2160.0f, 5436.0f};
        ModernFx::Fountain(AtWall(lip).p, 650.0f, -420.0f, g_effectPool[slot].depthGroup == 8 ? red : clear);
        break;
    }
    case kGlint: StagEyeGlint(); break;
    case kWaterfall: {
        // the grating's sill and the arch below it (room3d/readings/ROOM3020.toml)
        static const float rgb[3] = {0.50f, 0.60f, 0.68f}, out[3] = {0, 0, -1};
        static const float a[3] = {13000.0f, -5180.0f, 27120.0f}, b[3] = {15700.0f, -5180.0f, 27120.0f};
        ModernFx::Waterfall(AtWall(a).p, AtWall(b).p, out, 0.0f, rgb);
        break;
    }
    case kProjectile: {
        const bool rocket = g_effectPool[slot].depthGroup == 2;
        if (rocket) ModernFx::Glow(p, 120.0f, 1.0f, 0.75f, 0.4f);
        else ModernFx::Glow(p, 45.0f, 0.9f, 0.85f, 0.7f);
        break;
    }
    case kSpit:
        // the sprite plays on for a while after the throat is empty
        if ((positioned || s.frames >= 3) && s.frames <= 16) ModernFx::Spit(p, s.dir, PlayerFloor());
        break;
    case kFlame: case kBurning: case kRoomFire: {
        if (!positioned && s.frames < 3) break;
        float v[3] = {0, 0, 0};
        if (s.frames > 1 && s.kind != kRoomFire)
            for (int k = 0; k < 3; ++k) v[k] = (p[k] - s.prev[k]) * 30.0f;   // game logic runs at 30 Hz
        ModernFx::FlameAt(p, v, s.kind == kFlame ? 150.0f : s.kind == kBurning ? 110.0f : 80.0f, PlayerFloor());
        break;
    }
    default:
        if (!s.emitted && (positioned || s.frames >= 3)) {
            s.emitted = true;
            EmitOnce(s.kind, p);
        }
        break;
    }
    s.prev[0] = p[0]; s.prev[1] = p[1]; s.prev[2] = p[2];
    return true;
}

void ModernFxEffects_BeginEvent(int event, int x, int y, int z) {
    if (!Active()) return;
    s_event = event;
    s_scope = kHidden;
    const float p[3] = {(float)x, (float)y, (float)z};
    const float floorY = PlayerFloor();
    switch (event) {
    case kFxEventExplosiveRound:
        ModernFx::Explosion(p, 0.9f, floorY);
        ModernSfx::Play(ModernSfx::kDebris, p, 0.7f, 0.15f);
        break;
    case kFxEventRocket:
        ModernFx::Explosion(p, 1.8f, floorY);
        ModernSfx::Play(ModernSfx::kDebris, p, 1.0f, 0.2f);
        break;
    case kFxEventFlameRound: {
        const float up[3] = {0, -1, 0};
        ModernFx::Sparks(p, up, 1.5f, floorY);
        ModernFx::Fire(p, 220.0f, 1.0f, floorY);
        break;
    }
    default: break;
    }
    dbg_printf("[modern-effects] event=%d at=(%d,%d,%d)\n", event, x, y, z);
}

void ModernFxEffects_BeginSpit(void) { if (Active()) s_scope = kSpit; }

void ModernFxEffects_PlayerFired(void) {
    if (!Active() || !g_playerEntity.jointsStructs || g_playerEntity.jointCount <= 14) return;
    // the ejection port, just ahead of the gun hand
    const int* t = g_playerEntity.jointsStructs[14].world.t;
    float f[3]; PlayerForward(f);
    const float p[3] = {t[0] + f[0] * 140.0f, (float)t[1] - 70.0f, t[2] + f[2] * 140.0f};
    EjectCasing(p, false);
}

void ModernFxEffects_ShotgunPump(void) {
    if (!Active() || !g_playerEntity.jointsStructs || g_playerEntity.jointCount <= 14) return;
    // the port sits on the receiver, by the right hand
    const int* t = g_playerEntity.jointsStructs[14].world.t;
    float f[3]; PlayerForward(f);
    const float p[3] = {t[0] + f[0] * 120.0f, (float)t[1] - 60.0f, t[2] + f[2] * 120.0f};
    EjectCasing(p, true);
}

void ModernFxEffects_EndEvent(void) { s_event = -1; s_scope = kOriginal; }
