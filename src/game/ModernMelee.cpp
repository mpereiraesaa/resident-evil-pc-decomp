// Port addition; no original executable addresses. See ModernMelee.h.
#include "ModernMelee.h"
#include "ModernAim.h"
#include "ModernFx.h"
#include "FileLoader.h"
#include "../system/AssetPath.h"
#include "HitReaction.h"
#include "../Globals.h"
#include "../DebugPrint.h"
#include "Entities.h"
#include "entities/EntityCommon.h"
#include "../marni/MarniSound.h"
#include "../marni/MarniXInput.h"
#include <cmath>
#include <cstdio>
#include <cstring>
#include <vector>

extern bool ModernCamera_Active(void);
extern bool ModernCamera_Cutscene(void);
extern bool ModernCamera_GetView(float from[3], float to[3]);
extern float Room3D_Raycast(const float origin[3], const float dir[3], float limit, int which);
extern void LoadEquippedWeaponAnimation(unsigned char, unsigned char, unsigned int, unsigned int);

namespace {
const float kPi = 3.14159265f;
const float kLockRange = 2600.0f;    // turns to an enemy this near
const float kStepIn = 950.0f;       // walks in until this near
const float kReach = 650.0f;         // blade to body part
const int kSwing = 0x14;

bool s_button = false;
int s_pressed = 0;                   // a press waits this many pad reads for a moment to slash
const int kPressKept = 20;           // two thirds of a second: over the kick of a shot
bool s_active = false;
unsigned char s_gun = 0;             // what goes back into the hand
Entity* s_target = NULL;
bool s_low = false;                  // the low slash
unsigned int s_hit = 0;              // enemies this slash has struck
int s_gripRest = 0;                  // ticks until the next grip can be broken

bool Fightable(const Entity& e) {
    if (!(e.status_flags & 1) || e.id >= NPC_ENTITIES_IDS || e.health < 0 || !e.jointsStructs) return false;
    return !((e.id == ENEMY_YAWN_1 || e.id == ENEMY_YAWN_2) && (g_EnemiesList[0].behavior_flags & 0x80));
}

float Wrap(float a) { while (a > kPi) a -= 2 * kPi; while (a < -kPi) a += 2 * kPi; return a; }
float Heading() { return (g_playerEntity.directionAngle & 4095) * kPi / 2048; }
const int* Feet() { return (const int*)g_playerEntity.scaMatrixData.localMatrix.t; }

bool Clear(const float from[3], const float to[3]) {
    float d[3] = { to[0] - from[0], to[1] - from[1], to[2] - from[2] };
    const float length = std::sqrt(d[0] * d[0] + d[1] * d[1] + d[2] * d[2]);
    if (length < 1.0f) return true;
    for (float& v : d) v /= length;
    return Room3D_Raycast(from, d, length, 1) > length - 150.0f;
}

// The part nearest to a point, head and trunk preferred over an arm held out.
int NearestJoint(const Entity& e, const float at[3], float* distance, float height = 1.0f) {
    int best = -1; float score = 1e9f;
    for (int j = 0; j < e.jointCount; ++j) {
        const JointStruct& joint = e.jointsStructs[j];
        if (!joint.anim_object || !(joint.flags & 1)) continue;
        const float x = joint.world.t[0] - at[0], y = (joint.world.t[1] - at[1]) * height, z = joint.world.t[2] - at[2];
        const float d = std::sqrt(x * x + y * y + z * z);
        const float s = d - (HitReaction_IsHeadJoint(&e, j) ? 350.0f : HitReaction_IsLimbJoint(&e, j) ? -350.0f : 0.0f);
        if (s < score) { score = s; best = j; *distance = d; }
    }
    return best;
}

Entity* FindTarget(float* yaw) {
    float ahead = Heading(), from[3], to[3];
    if (ModernCamera_GetView(from, to)) ahead = std::atan2(-(to[2] - from[2]), to[0] - from[0]);
    Entity* best = NULL; float nearest = kLockRange;
    const float eye[3] = { (float)Feet()[0], (float)Feet()[1] - 1500, (float)Feet()[2] };
    for (int i = 0; i < 30; ++i) {
        Entity& e = g_EnemiesList[i];
        if (!Fightable(e)) continue;
        float reach = 0;
        const int j = NearestJoint(e, eye, &reach);
        if (j < 0) continue;
        const int* t = e.jointsStructs[j].world.t;
        const float x = (float)t[0] - eye[0], z = (float)t[2] - eye[2], d = std::sqrt(x * x + z * z);
        const float a = std::atan2(-z, x);
        // where the player looks or where they face, whichever is nearer to it
        const float off = std::fmin(std::fabs(Wrap(a - ahead)), std::fabs(Wrap(a - Heading())));
        const float point[3] = { (float)t[0], (float)t[1], (float)t[2] };
        if (d >= nearest || off > 1.4f || std::fabs((float)t[1] - eye[1]) > 2200 || !Clear(eye, point)) continue;
        nearest = d; best = &e; *yaw = a;
    }
    return best;
}

void BeginSwing() {
    float yaw = 0;
    s_target = FindTarget(&yaw);
    s_hit = 0;
    // the low slash for what crawls or lies on the floor
    bool& low = s_low;
    low = false;
    if (s_target) {
        int top = 0;
        for (int j = 0; j < s_target->jointCount; ++j)
            if (s_target->jointsStructs[j].flags & 1) top = top < s_target->jointsStructs[j].world.t[1] - Feet()[1] ? top : s_target->jointsStructs[j].world.t[1] - Feet()[1];
        low = top > -1000;
    }
    g_playerEntity.flags = (unsigned char)((g_playerEntity.flags & 0x1f) | (low ? 0x20 : 0x40));
    g_playerEntity.weaponAimFlags &= 0xfd;
    g_playerEntity.animFrameId = 4;
    g_playerEntity.action_behavior = kSwing;
    g_playerEntity.action_state = 0;
    g_playerEntity.attackDirection = 0;
    s_pressed = 0;
}

// ---- the knife's own sounds: the gun's bank stays where it is ----
struct Clip { std::vector<short> pcm; int rate; };
Clip s_clips[3];
bool s_clipsRead = false;

unsigned int Word(const unsigned char* p, int n) { unsigned int v = 0; for (int i = 0; i < n; ++i) v |= (unsigned int)p[i] << (8 * i); return v; }

void ReadClips() {
    s_clipsRead = true;
    const char** names = g_SoundBanksTable[ITEM_KNIFE];
    for (int c = 0; names && c < 3; ++c) {
        if (!names[c]) continue;
        char path[256];
        snprintf(path, sizeof path, GAME_DATA_ROOT "sound\\%s.wav", names[c]);
        static unsigned char file[400000];
        const unsigned int size = LoadFile(path, file, 32);
        if (size < 44 || size > sizeof file || memcmp(file, "RIFF", 4)) continue;
        unsigned int channels = 1, bits = 8;
        for (unsigned int at = 12; at + 8 <= size;) {
            const unsigned int length = Word(file + at + 4, 4);
            const unsigned char* data = file + at + 8;
            if (!memcmp(file + at, "fmt ", 4)) { channels = Word(data + 2, 2); s_clips[c].rate = (int)Word(data + 4, 4); bits = Word(data + 14, 2); }
            if (!memcmp(file + at, "data", 4) && channels && (bits == 8 || bits == 16)) {
                const unsigned int step = channels * bits / 8;
                const unsigned int room = size - at - 8;
                for (unsigned int i = 0; i + step <= (length < room ? length : room); i += step)
                    s_clips[c].pcm.push_back(bits == 8 ? (short)((data[i] - 128) << 8) : (short)Word(data + i, 2));
                break;
            }
            at += 8 + length + (length & 1);
        }
    }
}

void Finish() {
    if (!s_active) return;
    s_active = false;
    s_target = NULL;
    // the inventory or a new room may have put another weapon in the hand already
    if (g_playerEntity.equippedWeaponId == ITEM_KNIFE) ModernMelee_SetWeapon(s_gun);
}
}  // namespace

bool ModernMelee_Enabled(void) { return g_bQuickKnife && ModernCamera_Active(); }
bool ModernMelee_Active(void) { return s_active; }

void ModernMelee_SetButton(bool held) {
    if (held && !s_button) s_pressed = kPressKept;
    else if (s_pressed > 0) --s_pressed;
    s_button = held;
}

void ModernMelee_SetWeapon(ModernMeleeByte id) {
    const double before = ModernFx::Clock();
    Entity* saved = ENTITY;
    ENTITY = (Entity*)&g_playerEntity;
    g_playerEntity.equippedWeaponId = id;
    LoadEquippedWeaponAnimation(id, 0xe, (unsigned int)g_animationBuffer, (unsigned int)g_animObjectBuffer);
    ENTITY = saved;
    dbg_printf("[melee] hand weapon=%u %.1f ms\n", id, (ModernFx::Clock() - before) * 1000);
}

bool ModernMelee_TryStart(void) {
    if (!s_pressed || s_active || !ModernMelee_Enabled() || ModernCamera_Cutscene()) return false;
    if (g_playerEntity.health < 0 || g_playerEntity.isBeingAttackedFlag != 0 || (g_playerEntity.zoneFlags & 0x20) ||
        (g_main_state_flags & (MSF_DOOR_TRANSITION | MSF_OBJECT_PUSH | MSF_CAMERA_LOCK))) return false;
    s_gun = g_playerEntity.equippedWeaponId;
    s_active = true;
    if (!s_clipsRead) ReadClips();
    if (s_gun != ITEM_KNIFE) ModernMelee_SetWeapon(ITEM_KNIFE);
    BeginSwing();
    return true;
}

bool ModernMelee_Control(void) {
    if (!s_active || g_playerEntity.action_behavior == kSwing) return false;
    // The slash is over: another one, or the gun again.
    if (s_pressed || s_button) { BeginSwing(); return false; }
    Finish();
    g_playerEntity.animFrameId = 0;
    g_playerEntity.action_behavior = 0;
    g_playerEntity.action_state = 0;
    return true;
}

void ModernMelee_Update(void) {
    if (s_gripRest > 0) --s_gripRest;
    if (s_active && (g_playerEntity.animationId != 1 || g_playerEntity.animFrameId != 4 || g_playerEntity.health < 0)) Finish();
}

void ModernMelee_Swing(void) {
    int* own = (int*)g_playerEntity.scaMatrixData.localMatrix.t;
    const int frame = g_playerEntity.animation_frame_id;
    if (s_target && Fightable(*s_target) && frame < 8) {
        const float eye[3] = { (float)own[0], (float)own[1] - 1500, (float)own[2] };
        float far3 = 0;
        const int j = NearestJoint(*s_target, eye, &far3);
        if (j >= 0) {
            const int* t = s_target->jointsStructs[j].world.t;
            const float x = (float)(t[0] - own[0]), z = (float)(t[2] - own[2]), d = std::sqrt(x * x + z * z);
            float turn = Wrap(std::atan2(-z, x) - Heading());
            const float most = 0.42f;
            turn = turn > most ? most : turn < -most ? -most : turn;
            g_playerEntity.directionAngle = (short)((g_playerEntity.directionAngle + (int)std::lround(turn * 2048 / kPi)) & 4095);
            if (d > kStepIn) {
                const float step = std::fmin(d - kStepIn, 110.0f);
                own[0] += (int)(x / d * step); own[2] += (int)(z / d * step);   // the room collision still follows
            }
        }
    }
    if (g_playerEntity.jointCount < 15) return;
    // The blade: from the hand on along the arm.
    const int* hand = g_playerEntity.jointsStructs[14].world.t;
    const float yaw = Heading(), fx = std::cos(yaw), fz = -std::sin(yaw);
    const float blade[3] = { hand[0] + fx * 250, (float)hand[1], hand[2] + fz * 250 };
    if (frame < 6 || frame > 10) return;     // the arm is across the front
    const float chest[3] = { (float)own[0], (float)own[1] - 1500, (float)own[2] };
    for (int i = 0; i < 30; ++i) {
        Entity& e = g_EnemiesList[i];
        if (!Fightable(e) || (s_hit & (1u << i)) || !HitReaction_CanHit(&e, ITEM_KNIFE)) continue;
        float d = 0;
        const int j = NearestJoint(e, blade, &d, s_low ? 0.4f : 1.0f);   // she bends down to it
        if (j < 0) continue;
        const int* t = e.jointsStructs[j].world.t;
        const float x = (float)t[0] - chest[0], z = (float)t[2] - chest[2];
        // a body bigger than a man's is reached by its skin, not its bones
        const float radius = e.Sca_info ? (float)*(const short*)(e.Sca_info + 10) : 400.0f;
        if (d > kReach + (radius > 400 ? std::fmin(radius - 400, 900.0f) : 0) || x * fx + z * fz < 0) continue;
        const float at[3] = { (float)t[0], (float)t[1], (float)t[2] };
        if (!Clear(chest, at)) continue;
        s_hit |= 1u << i;
        float point[3];
        for (int k = 0; k < 3; ++k) point[k] = at[k] + (blade[k] - at[k]) * std::fmin(1.0f, 150.0f / (d + 1));
        // across the body and away from the player
        const float dir[3] = { fx * 0.6f - fz * 0.8f, 0, fz * 0.6f + fx * 0.8f };
        ModernAim_MeleeHit(&e, j, point, dir, d);
        MarniXInput::Rumble(0.35f, 0.5f, 90);
        dbg_printf("[melee] slash enemy=%d id=%u joint=%d reach=%.0f frame=%d\n", i, e.id, j, d, frame);
    }
}

bool ModernMelee_PlaySound(int id) {
    if (!s_active || id < 0 || id > 2 || s_clips[id].pcm.empty()) return false;
    PortSfx_Play(s_clips[id].pcm.data(), (unsigned int)s_clips[id].pcm.size(), s_clips[id].rate, g_SfxVolume <= -9000 ? 0.0f : 0.8f, 0);
    return true;
}

bool ModernMelee_BreakGrip(void) {
    if (!s_pressed || s_gripRest > 0 || !ModernMelee_Enabled()) return false;
    s_pressed = 0;
    s_gripRest = 30 * 12;
    if (!s_clipsRead) ReadClips();
    const bool active = s_active;
    s_active = true; ModernMelee_PlaySound(1); s_active = active;
    dbg_printf("[melee] grip broken\n");
    return true;
}
