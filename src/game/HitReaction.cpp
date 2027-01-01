// Port addition; no original executable addresses. See HitReaction.h.
#include "HitReaction.h"
#include "ModernFx.h"
#include "ModernSfx.h"
#include "ModernReticle.h"
#include "ModernPose.h"
#include "ModernMelee.h"
#include "RoomCluster.h"
#include "EnemyMind.h"
#include "../Globals.h"
#include "../DebugPrint.h"
#include "Entities.h"
#include "entities/EntityCommon.h"
#include <cmath>
#include <cstdlib>
#include <cstring>

extern unsigned char g_enemyHitJointLists[20][6];   // WeaponDamage.cpp 0x004bb5d0

extern float Room3D_Raycast(const float origin[3], const float dir[3], float limit, int which);

namespace {

struct V3 { float x, y, z; };
inline V3 operator+(V3 a, V3 b) { return {a.x + b.x, a.y + b.y, a.z + b.z}; }
inline V3 operator-(V3 a, V3 b) { return {a.x - b.x, a.y - b.y, a.z - b.z}; }
inline V3 operator*(V3 a, float s) { return {a.x * s, a.y * s, a.z * s}; }
inline float Dot(V3 a, V3 b) { return a.x * b.x + a.y * b.y + a.z * b.z; }
inline V3 Cross(V3 a, V3 b) { return {a.y * b.z - a.z * b.y, a.z * b.x - a.x * b.z, a.x * b.y - a.y * b.x}; }
inline float Len(V3 a) { return std::sqrt(Dot(a, a)); }
inline V3 Unit(V3 a) { float l = Len(a); return l > 1e-6f ? a * (1.0f / l) : V3{0, 0, 1}; }
inline V3 Load(const float p[3]) { return {p[0], p[1], p[2]}; }
inline V3 T(const MATRIX& m) { return {(float)m.t[0], (float)m.t[1], (float)m.t[2]}; }

double Now() { return ModernFx::Clock(); }

// Own generator: never disturb the original logic's rand() sequence.
unsigned int s_seed = 0x2545F491u;
float Rnd() { s_seed ^= s_seed << 13; s_seed ^= s_seed >> 17; s_seed ^= s_seed << 5; return (s_seed & 0xFFFFFF) / 16777216.0f; }
float Rnd(float a, float b) { return a + (b - a) * Rnd(); }

enum Zone { kHead = 0, kTorso = 1, kArms = 2, kLegs = 3, kZones = 4 };

bool IsZombie(const Entity* e) {
    return e->id == ENEMY_ZOMBIE || e->id == ENEMY_ZOMBIE_NAKED || e->id == ENEMY_ZOMBIE_VARIANT;
}

int s_pellets = 3;
bool s_opening = false;     // the hit in progress found its target reeling

// Lying after a fall (zombie_falldown), where it can be struck freely.
bool Fallen(const Entity* e) {
    return IsZombie(e) && e->state == 1 && e->action_behavior == 7 && (e->action_speed & 0x80) != 0;
}
bool Reeling(const Entity* e) { return e->state == 2 && e->ignore_player_flag != 0; }

// From the skeletons in ENEMY/EM10xx.EMD. The others are all body (spider,
// crow, wasp, adder) or a boss, which keeps its own rules.
bool HeadJoint(const Entity* e, int joint) {
    switch (e->id) {
    case ENEMY_CERBERUS: return joint == 3 || joint == 4;   // skull and muzzle
    case ENEMY_HUNTER:   return joint == 2 || joint == 3;   // skull and jaw
    case ENEMY_CHIMERA:  return joint == 3;
    default:             return IsZombie(e) && joint == 2;
    }
}

int s_fallTurn[30];         // angle a thrown zombie still has to turn as it falls

// Zombie rig: root/pelvis 0, chest 1, head 2, arms 3..8, legs 9..14.
Zone ZoneOf(const Entity* e, int joint) {
    if (HeadJoint(e, joint)) return kHead;
    if (!IsZombie(e)) return kTorso;
    if (joint >= 3 && joint <= 8) return kArms;
    if (joint >= 9 && joint <= 14) return kLegs;
    return kTorso;
}

// Per weapon (weaponAdj = item id - 1): stagger impact, blood power, flinch
// strength and hit-stop seconds.
//                          knife  hg   sg   dum  mag  flame gl-x gl-a gl-f rocket
const float kImpact[10]  = {0.8f, 1.0f, 2.0f, 3.0f, 3.0f, 0.5f, 4.0f, 2.0f, 1.5f, 8.0f};
const float kBlood[10]   = {0.7f, 1.0f, 1.6f, 2.6f, 2.6f, 0.3f, 3.0f, 1.2f, 0.6f, 4.0f};
const float kFlinch[10]  = {0.8f, 1.0f, 1.5f, 1.9f, 1.9f, 0.4f, 2.0f, 1.2f, 1.0f, 2.5f};
const float kHitStop[10] = {0.05f, 0.045f, 0.08f, 0.09f, 0.09f, 0.0f, 0.1f, 0.06f, 0.05f, 0.12f};
// Zone damage (precise hits only) and stagger weights.
const float kZoneDamage[kZones] = {2.2f, 1.0f, 0.7f, 0.8f};
const float kZoneStagger[kZones] = {1.8f, 1.0f, 0.45f, 1.3f};
const float kThreshold[kZones] = {15.0f, 26.0f, 26.0f, 22.0f};   // arms feed the body meter
const float kMeterHalfLife = 1.6f;                                 // seconds

struct Impulse { int joint; V3 axis; float amp; double start; bool alive; };

struct Feel {
    Entity* ent;
    float meter[kZones];
    double meterTime;
    double knifeReady;      // when a slash can stop it again
    Impulse imp[8];
    double freezeUntil;
    MATRIX frozen[32];
    int frozenCount;
    int parent[32];
    int parentCount;
    double soundAt;     // last impact sound (shotgun passes land 2 frames apart)
    bool soundHead;
};
Feel s_feel[30];
int s_stage = -1, s_room = -1;

MATRIX s_saved[32];
Entity* s_savedEnt = NULL;

Feel* FeelOf(Entity* e) {
    int i = (int)(e - g_EnemiesList);
    if (i < 0 || i >= 30) return NULL;
    if (g_stageId != s_stage || g_roomId != s_room) HitReaction_Reset();
    Feel& f = s_feel[i];
    if (f.ent != e) { std::memset(&f, 0, sizeof f); f.ent = e; f.parentCount = 0; f.soundAt = -1e9; }
    return &f;
}

// Parent of every joint, from the animation header's child lists (the same
// tables rotate_entity walks).
void BuildParents(Entity* e, Feel& f) {
    if (f.parentCount == e->jointCount || !e->animHeader) return;
    int n = e->jointCount > 32 ? 32 : e->jointCount;
    for (int j = 0; j < 32; ++j) f.parent[j] = -1;
    unsigned short* animPtr = (unsigned short*)e->animHeader;
    unsigned char* base = (unsigned char*)animPtr + (*animPtr & 0xFFFFFFFC);
    for (int j = 0; j < n; ++j) {
        unsigned char count = *(unsigned char*)(base + j * 4);
        unsigned short off = *(unsigned short*)(base + 2 + j * 4);
        for (int c = 0; c < count && c < 32; ++c) {
            int child = base[off + c];
            if (child > 0 && child < n) f.parent[child] = j;
        }
    }
    f.parentCount = e->jointCount;
}

bool InSubtree(const Feel& f, int joint, int root) {
    for (int j = joint, guard = 0; j >= 0 && guard < 40; j = f.parent[j], ++guard)
        if (j == root) return true;
    return false;
}

// Rotate a joint and everything below it about the joint's pivot - the same
// matrix convention ModernAim_ApplyPose uses for the player's aim pitch
// (translations Y down, rotation rows with Y negated).
void RotateSubtree(Entity* e, const Feel& f, int root, V3 axis, float angle) {
    if (std::fabs(angle) < 1e-4f) return;
    JointStruct* joints = e->jointsStructs;
    V3 pivot = T(joints[root].world);
    float c = std::cos(angle), s = std::sin(angle);
    auto rot = [&](V3 v) { return v * c + Cross(axis, v) * s + axis * (Dot(axis, v) * (1 - c)); };
    int n = e->jointCount > 32 ? 32 : e->jointCount;
    for (int j = 0; j < n; ++j) {
        if (!InSubtree(f, j, root)) continue;
        MATRIX& m = joints[j].world;
        V3 t = pivot + rot(T(m) - pivot);
        m.t[0] = (int)t.x; m.t[1] = (int)t.y; m.t[2] = (int)t.z;
        for (int col = 0; col < 3; ++col) {
            V3 v = rot(V3{(float)m.m[0][col], -(float)m.m[1][col], (float)m.m[2][col]});
            auto clamp = [](float x) { return (short)(x > 32767 ? 32767 : x < -32768 ? -32768 : x); };
            m.m[0][col] = clamp(v.x); m.m[1][col] = clamp(-v.y); m.m[2][col] = clamp(v.z);
        }
    }
}

void AddImpulse(Feel& f, int joint, V3 axis, float amp, double start) {
    int slot = 0; double oldest = 1e30;
    for (int i = 0; i < 8; ++i) {
        if (!f.imp[i].alive) { slot = i; oldest = -1; break; }
        if (f.imp[i].start < oldest) { oldest = f.imp[i].start; slot = i; }
    }
    f.imp[slot] = {joint, axis, amp, start, true};
}

// Punch-and-recover: peaks after tau, mostly gone after ~6 tau.
float ImpulseCurve(double t) {
    const double tau = 0.06;
    if (t < 0) return 0;
    double x = t / tau;
    return (float)(x * std::exp(1 - x));
}

float FloorOf(const Entity* e) { return (float)e->scaMatrixData.localMatrix.t[1]; }

void SnapshotPose(Entity* e, Feel& f) {
    int n = e->jointCount > 32 ? 32 : e->jointCount;
    for (int j = 0; j < n; ++j) f.frozen[j] = e->jointsStructs[j].world;
    f.frozenCount = n;
}

}  // namespace

bool HitReaction_Enabled(void) {
    static int enabled = -1;
    if (enabled < 0) {
        const char* e = std::getenv("RE1_HIT_REACTIONS");
        enabled = (e && e[0] == '0') ? 0 : 1;
    }
    return enabled != 0;
}

void HitReaction_Reset(void) {
    std::memset(s_feel, 0, sizeof s_feel);
    s_stage = g_stageId; s_room = g_roomId;
    ModernFx::ClearAll();
}

void HitReaction_ClassicShot(Entity* e, unsigned int weaponAdj, HitShot* shot) {
    std::memset(shot, 0, sizeof *shot);
    if (!e || !e->jointsStructs || e->jointCount == 0) return;
    Entity* saved = ENTITY; ENTITY = e;
    EntityComputeJointWorldMatrices(*(unsigned short*)&e->pad_ca);
    ENTITY = saved;
    unsigned char flags = g_playerEntityPointer.flags & 0xE0;
    int joint = 0;
    if (IsZombie(e)) {
        joint = flags == 0x80 ? 2 : flags == 0x20 ? (Rnd() < 0.5f ? 10 : 13) : 1;
    } else if (e->id < 20) {
        const unsigned char* list = g_enemyHitJointLists[e->id];
        joint = list[(int)(Rnd() * 5.99f)];
    }
    if (joint >= e->jointCount) joint = 0;
    V3 p = T(e->jointsStructs[joint].world) + V3{Rnd(-25, 25), Rnd(-25, 25), Rnd(-25, 25)};
    V3 from = T(g_playerEntity.scaMatrixData.localMatrix);
    from.y -= 1350.0f;                                  // chest / weapon height
    if (weaponAdj == 0 && g_playerEntity.jointsStructs && g_playerEntity.jointCount > 14)
        from = T(g_playerEntity.jointsStructs[14].world);
    V3 d = Unit(p - from);
    shot->valid = true; shot->precise = false; shot->joint = joint;
    shot->point[0] = p.x; shot->point[1] = p.y; shot->point[2] = p.z;
    shot->dir[0] = d.x; shot->dir[1] = d.y; shot->dir[2] = d.z;
    shot->distance = Len(p - from);
}

bool HitReaction_Decide(Entity* e, unsigned int weaponAdj, const HitShot& shot, short* damage, unsigned char* aimFlags) {
    if (!HitReaction_Enabled() || !shot.valid || weaponAdj > 9) return true;
    Feel* f = FeelOf(e);
    if (!f) return true;
    Zone zone = ZoneOf(e, shot.joint);
    if (shot.precise && IsZombie(e)) {
        float mult = kZoneDamage[zone];
        // The quick knife: worth using, and at its best on what cannot answer.
        if (weaponAdj == 0) mult = (zone == kHead ? 1.8f : 1.0f) * (Reeling(e) ? 3.0f : Fallen(e) || (e->behavior_flags & 2) ? 2.0f : 1.5f);
        int d = (int)std::lround(*damage * mult);
        *damage = (short)(d < 1 ? 1 : d);
    } else if (shot.precise && zone == kHead) {
        *damage = (short)std::lround(*damage * 1.6f);
    }
    if (weaponAdj == 2 && shot.precise && s_pellets < 3)
        *damage = (short)std::lround(*damage * (s_pellets == 2 ? 0.75f : 0.5f));   // a graze
    s_pellets = 3;
    s_opening = Reeling(e);
    // drain the meters since the last hit
    double now = Now();
    float decay = (float)std::pow(0.5, (now - f->meterTime) / kMeterHalfLife);
    for (float& m : f->meter) m *= decay;
    f->meterTime = now;
    int meter = zone == kArms ? kTorso : zone;
    f->meter[meter] += *damage * kZoneStagger[zone] * kImpact[weaponAdj];
    // The original handlers own lethal hits, grabs, and every non-zombie.
    bool lethal = e->health - *damage < 0;
    bool grabbed = g_playerEntity.isBeingAttackedFlag != 0;
    if (!IsZombie(e) || lethal || grabbed) {
        if (IsZombie(e) && shot.precise)
            *aimFlags = zone == kHead ? 0x80 : zone == kLegs ? 0x20 : 0x40;
        // struck again while it reels: the wound counts, the reaction goes on
        return lethal || grabbed || e->hit_state == 0;
    }
    if (weaponAdj == 0 && s_opening) return true;           // HitReaction_KnockDown
    if (e->hit_state != 0 || Fallen(e)) return false;
    float threshold = kThreshold[meter] * Rnd(0.85f, 1.15f);
    // A slash stops a zombie short, but not the same one over and over.
    const bool stopped = weaponAdj == 0 && shot.precise && now >= f->knifeReady;
    if (stopped) f->knifeReady = now + 5.0;
    if (!stopped && f->meter[meter] < threshold) return false;          // flinch only
    f->meter[meter] = 0;
    for (float& m : f->meter) m *= 0.5f;
    *aimFlags = meter == kHead ? 0x80 : meter == kLegs ? 0x20 : 0x40;
    return true;
}

void HitReaction_Impact(Entity* e, unsigned int weaponAdj, const HitShot& shot, bool reacted, bool headExploded) {
    if (!HitReaction_Enabled() || !shot.valid || weaponAdj > 9 || !e->jointsStructs) return;
    Feel* f = FeelOf(e);
    if (!f) return;
    BuildParents(e, *f);
    Zone zone = ZoneOf(e, shot.joint);
    double now = Now();
    // hit-stop: hold the displayed pose an instant
    float stop = kHitStop[weaponAdj] * (zone == kHead ? 1.3f : 1.0f);
    if (stop > 0) { SnapshotPose(e, *f); f->freezeUntil = now + stop; }
    double start = now + stop;
    // flinch along the struck chain, pushed along the shot
    int joint = shot.joint;
    if (IsZombie(e) && joint == 0) joint = 1;              // pelvis hits lean the upper body
    if (joint > 0 && joint < e->jointCount) {
        V3 pivot = T(e->jointsStructs[joint].world);
        V3 r = Load(shot.point) - pivot, d = Unit(Load(shot.dir));
        V3 axis = Cross(r, d);
        if (Len(axis) < 1e-3f * (Len(r) + 1)) axis = Cross(V3{0, -1, 0}, d);
        axis = Unit(axis);
        const float base[kZones] = {0.42f, 0.24f, 0.5f, 0.28f};
        float amp = base[zone] * kFlinch[weaponAdj] * (reacted ? 0.55f : 1.0f) * Rnd(0.85f, 1.15f);
        if (amp > 0.9f) amp = 0.9f;
        AddImpulse(*f, joint, axis, amp, start);
        // the chain above it gives a little (never the root: feet stay planted)
        int p = f->parent[joint];
        float a = amp * 0.45f;
        while (p > 0 && a > 0.02f) {
            V3 pr = Load(shot.point) - T(e->jointsStructs[p].world);
            V3 ax = Cross(pr, d);
            if (Len(ax) > 1e-3f) AddImpulse(*f, p, Unit(ax), a, start + 0.01);
            a *= 0.45f; p = f->parent[p];
        }
    }
    // blood
    if (ModernFx::Enabled()) {
        int color = ModernFx::BloodColorFor(e->id);
        float floorY = FloorOf(e);
        float power = kBlood[weaponAdj] * (zone == kHead ? 1.4f : 1.0f);
        if (weaponAdj != 5 && weaponAdj != 8)                     // fire burns, it does not cut
            ModernFx::BloodHit(shot.point, shot.dir, power, color, floorY);
        if (weaponAdj != 5 && weaponAdj != 8 && weaponAdj != 6 && weaponAdj != 9)
            ModernFx::Wound(e, shot.joint < e->jointCount ? shot.joint : 0, shot.point, shot.dir, color);
        if (headExploded && e->jointCount > 2) {
            float head[3] = {(float)e->jointsStructs[2].world.t[0], (float)e->jointsStructs[2].world.t[1],
                             (float)e->jointsStructs[2].world.t[2]};
            ModernFx::BloodBurst(head, 3.0f, color, floorY);
        }
        if (e->health < 0) ModernFx::Pool(e, color, floorY, 1.6f);
    }
    // a killing hit throws the body (ModernPose ragdoll)
    if (e->health < 0)
        ModernPose_Kill(e, shot.joint, shot.point, shot.dir, kBlood[weaponAdj] * (zone == kHead ? 1.4f : 1.0f));
    // hit marker on the reticle (fire burns continuously; no marker)
    if (weaponAdj != 0 && weaponAdj != 5 && weaponAdj != 8) ModernReticle::Hit(zone == kHead, e->health < 0);
    // sound: the round going in, then the blood landing behind the target.
    // Fire and explosions keep their own sounds; the knife has its own slash.
    const bool bullet = (weaponAdj >= 1 && weaponAdj <= 4) || weaponAdj == 7;
    if (ModernSfx::Enabled() && bullet) {
        const bool head = zone == kHead;
        // one sound per shot: later shotgun passes only upgrade it to a headshot
        if (now - f->soundAt > 0.15 || (head && !f->soundHead)) {
            const bool heavy = weaponAdj >= 2 && weaponAdj <= 4;
            ModernSfx::Play(head ? ModernSfx::kHeadshot : heavy ? ModernSfx::kFleshHeavy : ModernSfx::kFlesh,
                            shot.point, head && !heavy ? 0.85f : 1.0f, 0);
            V3 behind = Load(shot.point) + Unit(Load(shot.dir)) * 900.0f;
            float at[3] = {behind.x, FloorOf(e), behind.z};
            ModernSfx::Play(ModernSfx::kSplatter, at, heavy || head ? 1.0f : 0.75f, Rnd(0.1f, 0.18f));
            if (now - f->soundAt > 0.15) f->soundHead = false;
            f->soundAt = now;
            f->soundHead = f->soundHead || head;
        }
    }
    if (std::getenv("RE1_GAMEPLAY_TEST_FILE"))
        dbg_printf("[hit-reaction] point=(%.0f,%.0f,%.0f) dir=(%.2f,%.2f,%.2f) floor=%.0f fx=%d\n", shot.point[0], shot.point[1],
                   shot.point[2], shot.dir[0], shot.dir[1], shot.dir[2], FloorOf(e), ModernFx::Enabled() ? 1 : 0);
    if (std::getenv("RE1_GAMEPLAY_TEST_FILE"))
        dbg_printf("[hit-reaction] enemy=%d joint=%d zone=%d weapon=%u reacted=%d health=%d meters=%.1f/%.1f/%.1f precise=%d\n",
                   (int)(e - g_EnemiesList), shot.joint, (int)zone, weaponAdj, reacted ? 1 : 0, (int)e->health,
                   f->meter[kHead], f->meter[kTorso], f->meter[kLegs], shot.precise ? 1 : 0);
}

bool HitReaction_CanHit(const Entity* e, unsigned int weaponId) {
    if (e->hit_state == 0) return true;
    if (!HitReaction_Enabled() || weaponId < 1 || weaponId > 5 || e->health < 0) return false;
    switch (e->id) {        // the bosses keep their own rules for when they can be hurt
    case ENEMY_ZOMBIE: case ENEMY_ZOMBIE_NAKED: case ENEMY_ZOMBIE_VARIANT: case ENEMY_CERBERUS:
    case ENEMY_WEB_SPINNER: case ENEMY_CROW: case ENEMY_HUNTER: case ENEMY_CHIMERA: case ENEMY_ADDER:
        return Reeling(e) || Fallen(e);
    }
    return false;
}

bool HitReaction_IsLimbJoint(const Entity* e, int joint) { return e && IsZombie(e) && joint >= 3; }

bool HitReaction_IsHeadJoint(const Entity* e, int joint) { return e && HeadJoint(e, joint); }

void HitReaction_SetPellets(int count) { s_pellets = count; }

void HitReaction_Noise(void) {
    EnemyMind_Noise(14000.0f);
    if (!HitReaction_Enabled()) return;
    const int* p = (const int*)g_playerEntity.scaMatrixData.localMatrix.t;
    for (int i = 0; i < 30; ++i) {
        Entity* e = &g_EnemiesList[i];
        // on its feet, idle or wandering, and not held by a room script
        if (!(e->status_flags & 1) || !IsZombie(e) || e->health < 0 || e->state != 1 || (e->behavior_flags & 0x80)) continue;
        const int kind = e->behavior_flags & 15;
        if ((kind != 0 && kind != 1 && kind != 4 && kind != 8) || e->is_moving != 0) continue;
        const int* t = (const int*)e->scaMatrixData.localMatrix.t;
        const float x = (float)(t[0] - p[0]), z = (float)(t[2] - p[2]);
        if (x * x + z * z > 14000.0f * 14000.0f || RoomCluster_OtherFloor(t[1], p[1])) continue;
        // what its own eyes set when they find the player (zombie_walk1)
        e->is_moving |= 1;
        e->player_pos_x = (short)p[0]; e->player_pos_z = (short)p[2];
        dbg_printf("[combat] heard enemy=%d\n", i);
    }
}

bool HitReaction_KnockDown(Entity* e) {
    const int kind = e->behavior_flags & 15;
    if (!s_opening || !IsZombie(e) || (e->behavior_flags & 0x82) || kind == 5 || kind == 7) return false;   // standing, not a script's
    // zombie_falldown from its start (0x004368a0)
    e->state = 1; e->ignore_player_flag = 1; e->action_behavior = 7; e->action_state = 0;
    e->hit_state = 1;
    // It drops forward, a body's length: along the cut, past the player, on the
    // side with more room.
    const int* at = (const int*)e->scaMatrixData.localMatrix.t;
    const int* p = (const int*)g_playerEntity.scaMatrixData.localMatrix.t;
    const float toPlayer = std::atan2(-(float)(p[2] - at[2]), (float)(p[0] - at[0]));
    const float from[3] = {(float)at[0], (float)at[1] - 600.0f, (float)at[2]};
    float best = -1, turn = 0;
    for (int side = -1; side <= 1; side += 2) {
        const float a = toPlayer + side * 1.75f;           // a hundred degrees off the player
        const float dir[3] = {std::cos(a), 0, -std::sin(a)};
        const float room = Room3D_Raycast(from, dir, 2600.0f, 1) + (side > 0 ? 1.0f : 0.0f);
        if (room > best) { best = room; turn = a; }
    }
    int angle = ((int)std::lround(turn * 2048 / 3.14159265f) - e->angle) & 4095;
    if (angle > 2048) angle -= 4096;
    if (e >= g_EnemiesList && e < g_EnemiesList + 30) s_fallTurn[e - g_EnemiesList] = angle;
    return true;
}

void HitReaction_FallTurn(Entity* e) {
    if (e < g_EnemiesList || e >= g_EnemiesList + 30) return;
    int& left = s_fallTurn[e - g_EnemiesList];
    if (left == 0) return;
    const int step = left > 110 ? 110 : left < -110 ? -110 : left;
    e->angle = (short)((e->angle + step) & 4095);
    left -= step;
}

bool HitReaction_IsHeadShot(const Entity* e, const HitShot& shot) {
    return shot.valid && shot.precise && ZoneOf(e, shot.joint) == kHead;
}

void HitReaction_GripStab(Entity* e) {
    if (!HitReaction_Enabled() || !ModernFx::Enabled() || !e->jointsStructs || e->jointCount < 3) return;
    const V3 head = T(e->jointsStructs[2].world), away = Unit(head - T(g_playerEntity.scaMatrixData.localMatrix));
    const float at[3] = {head.x, head.y + 150, head.z}, dir[3] = {away.x, 0, away.z};
    ModernFx::BloodHit(at, dir, 1.4f, ModernFx::BloodColorFor(e->id), FloorOf(e));
}

void HitReaction_PelletBlood(Entity* e, const HitShot& shot) {
    if (!HitReaction_Enabled() || !ModernFx::Enabled() || !shot.valid) return;
    ModernFx::BloodHit(shot.point, shot.dir, 0.8f, ModernFx::BloodColorFor(e->id), FloorOf(e));
}

void HitReaction_PushPose(Entity* e) {
    s_savedEnt = NULL;
    if (!HitReaction_Enabled() || !e || !e->jointsStructs) return;
    int i = (int)(e - g_EnemiesList);
    if (i < 0 || i >= 30) return;
    Feel* f = FeelOf(e);
    if (!f) return;
    // a ragdoll moves on its own (the killing push is in it)
    if (ModernPose_Ragdolled(e)) { ModernFx::UpdateAttachments(e); return; }
    int n = e->jointCount > 32 ? 32 : e->jointCount;
    double now = Now();
    bool active = now < f->freezeUntil;
    for (auto& imp : f->imp) {
        if (!imp.alive) continue;
        if (now - imp.start > 0.6) imp.alive = false; else active = true;
    }
    if (active) {
        for (int j = 0; j < n; ++j) s_saved[j] = e->jointsStructs[j].world;
        s_savedEnt = e;
        if (now < f->freezeUntil && f->frozenCount == n)
            for (int j = 0; j < n; ++j) e->jointsStructs[j].world = f->frozen[j];
        BuildParents(e, *f);
        // ancestors first, so each subtree turns about its current pivot
        for (int depth = 0; depth < 8; ++depth)
            for (auto& imp : f->imp) {
                if (!imp.alive || imp.joint <= 0 || imp.joint >= n) continue;
                int dj = 0;
                for (int p = imp.joint; p > 0 && dj < 9; p = f->parent[p]) ++dj;
                if (dj != depth + 1) continue;
                RotateSubtree(e, *f, imp.joint, imp.axis, imp.amp * ImpulseCurve(now - imp.start));
            }
    }
    ModernFx::UpdateAttachments(e);
}

void HitReaction_PopPose(Entity* e) {
    if (!e || s_savedEnt != e) return;
    int n = e->jointCount > 32 ? 32 : e->jointCount;
    for (int j = 0; j < n; ++j) e->jointsStructs[j].world = s_saved[j];
    s_savedEnt = NULL;
}
