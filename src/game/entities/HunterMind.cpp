// Port addition; see HunterMind.h.
#include "HunterMind.h"
#include "EntityCommon.h"
#include "../EnemyMind.h"
#include "../../Globals.h"
#include "../../DebugPrint.h"
#include <cmath>
#include <cstdlib>

extern void hunter_roll_leap_fixed(void);        // Hunter.cpp

namespace {
enum Phase { Prowl, Close, Warn, Strike, Stand };
enum Attack { Swipe = 4, Death = 5, Leap = 6, Sidestep = 10 };                // original behaviours
const int kIdle = 0x15, kStalk = 0x10, kRun = 2, kCrouch = 0x13;              // original motions
const int kStep = 0, kRunStep = 1, kSnarl = 2, kScream = 7;                   // Snd_em ids
const EnemySenses kSenses = {15000.0f, 1100.0f, 3000.0f, {8, 22}, 45, 450};
const float kRing = 4200.0f;
const float kRoom = 1700.0f;                     // between two of them
const int kRise = 480;                           // a flat leap, 19 ticks in the air
const int kWarning = 24;                         // ticks it crouches before the leap

void Set(EnemyMind* m, Phase phase) { m->phase = phase; m->phaseTick = EnemyMind_Now(); m->slot = false; m->planTick = -1000; }

void Play(int motion, int blend) {
    if (ENTITY->animationId == motion) return;
    ENTITY->animationId = (unsigned char)motion;
    ENTITY->animation_frame_id = 0; ENTITY->timing_control = 0; ENTITY->blend_counter = (unsigned char)blend;
}

void Turn(int left, int most) {
    ENTITY->angle = (short)((ENTITY->angle + (left > most ? most : left < -most ? -most : left)) & 4095);
}

// The original's two gaits at their own speeds, so the feet hold the floor.
void Go(int left, bool run) {
    if (run && std::abs(left) > 700) run = false;                              // turns first
    Turn(left, run ? 96 : std::abs(left) > 500 ? 80 : 30);
    Play(run ? kRun : kStalk, 7);
    const int frame = ENTITY->animation_frame_id;
    if (run ? (frame == 1 || frame == 15) : (frame == 1 || frame == 32)) Snd_em(run ? kRunStep : kStep);
    Joint_move(0, ENTITY->animHeader, ENTITY->animBase, run ? 0x200 : 0x400);
    ENTITY->move_speed_current = run ? 240 : 40;
    Add_speedXZ(0);
}

void Hold(const EnemyMind* m) {
    const int left = EnemyMind_AngleTo(m->known[0], m->known[1]);
    if (std::abs(left) > 400) return Go(left, false);
    ENTITY->move_speed_current = 0;
    Turn(left, 24);
    Play(kIdle, 7);
    Joint_move(0, ENTITY->animHeader, ENTITY->animBase, 0x200);
}

void WalkTo(EnemyMind* m, float x, float z, bool run) {
    EnemyMind_WalkTo(m, x, z);
    if (EnemyMind_WayEnds(m)) return Hold(m);
    int aside; float share;
    EnemyMind_KeepApart(m, 2200.0f, &aside, &share);
    Go(EnemyMind_AngleTo(m->next[0], m->next[1]) + aside, run && share > 0.62f);
}

void Do(EnemyMind* m, Attack attack) {
    m->phase = attack == Sidestep ? Prowl : Strike;
    m->phaseTick = EnemyMind_Now();
    ENTITY->ignore_player_flag = 1; ENTITY->action_behavior = (unsigned char)attack; ENTITY->action_state = 0;
    if (attack == Leap) ENTITY->status_flags &= 0x1F;
    dbg_printf("[mind] hunter does %d from %.0f, player faces it by %d\n", attack, EnemyMind_PlayerDistance(), EnemyMind_PlayerFacing());
}

// Which way it can step aside: 1 or 3 as the original counts, 0 for neither.
int SideFree(const EnemyMind* m) {
    const int* t = ENTITY->scaMatrixData.localMatrix.t;
    const float dx = m->known[0] - t[0], dz = m->known[1] - t[2], d = std::hypot(dx, dz);
    if (d < 1.0f) return 0;
    for (int k = 0; k < 2; ++k) {
        const int side = (k == 0 ? m->side : -m->side);                        // 1: angle + 1024
        const float x = t[0] + side * dz / d * 1500.0f, z = t[2] - side * dx / d * 1500.0f;
        if (EnemyMind_FloorFree(x, z) && EnemyMind_FloorStraight((float)t[0], (float)t[2], x, z)) return side > 0 ? 1 : 3;
    }
    return 0;
}

// True when it moved; false when an attack was chosen.
bool Hunt(EnemyMind* m) {
    const int now = EnemyMind_Now(), age = now - m->phaseTick;
    const int* t = ENTITY->scaMatrixData.localMatrix.t;
    const float distance = std::hypot(m->known[0] - t[0], m->known[1] - t[2]);
    const int facing = EnemyMind_AngleTo(m->known[0], m->known[1]);
    const bool turn = m->attacker && m->sees && EnemyMind_PlayerFree() && now > m->readyTick;
    const bool clear = EnemyMind_ClearRun(m);
    float goal[2] = {m->known[0], m->known[1]};

    if (m->phase == Strike) {                    // done: somebody else's turn, or a pause
        Set(m, Prowl);
        m->pace = 0;
        m->restTick = m->readyTick = now + 40 + (int)(EnemyMind_Random(m) * 50);
        m->side = -m->side;
    }
    if (m->phase == Warn) {                      // crouched and snarling: its aim is set halfway
        if (age < kWarning / 2) Turn(facing, 40);
        ENTITY->move_speed_current = 0;
        Play(kCrouch, 7);
        if (ENTITY->animation_frame_id < 3) Joint_move(0, ENTITY->animHeader, ENTITY->animBase, 0x200);
        else {
            const unsigned char frame = ENTITY->animation_frame_id;
            Joint_move(0, ENTITY->animHeader, ENTITY->animBase, 0x100);
            ENTITY->animation_frame_id = frame;
        }
        if (age < kWarning) return true;
        if (!EnemyMind_PlayerFree()) { Set(m, Prowl); return true; }
        if (g_playerEntity.health > 0 && g_playerEntity.health <= 15 && distance < 2600.0f && std::abs(facing) < 500) {
            Do(m, Death);
            hunter_roll_leap_fixed();
        } else {
            // About 700 units of run-up, then the air; it comes down just before the player.
            const float speed = (distance - 1300.0f) / 38.0f;       // the original moves it twice a tick
            m->pace = speed < 28 ? 28 : speed > 82 ? 82 : speed;
            Do(m, Leap);
        }
        return false;
    }

    // Not into another one: who is further from the player gives way.
    float away[2];
    if (EnemyMind_KeepOut(kRoom, away) == EnemyRoomTheirs && std::hypot(away[0] - t[0], away[1] - t[2]) > 300.0f) {
        if (m->phase != Prowl) Set(m, Prowl);
        Go(EnemyMind_AngleTo(away[0], away[1]), false);
        return true;
    }

    // Looked at over a gun for too long: aside.
    m->carry = EnemyMind_AimedAt() && m->sees ? m->carry + 1 : 0;
    if (m->carry > 16 + 16 * m->nature && now > m->dodgeTick && distance > 1800.0f) {
        if (std::abs(facing) > 300) { Turn(facing, 60); Go(facing, false); return true; }      // the step is made facing the gun
        const int side = SideFree(m);
        m->dodgeTick = now + 150 + (int)(EnemyMind_Random(m) * 90);
        m->carry = 0;
        if (side != 0) { m->count = side; Do(m, Sidestep); return false; }
    }

    if (m->phase == Stand) {
        Hold(m);
        if (age > m->count || turn) Set(m, Prowl);
        return true;
    }
    if (m->phase == Prowl && turn && distance < 7500.0f) Set(m, Close);
    if (m->phase == Close && !turn) Set(m, Prowl);

    if (m->phase == Close) {
        if (clear && distance < 1900.0f) {       // the claw
            if (std::abs(facing) > 200) { Go(facing, false); return true; }
            if (distance > 1500.0f) { Go(facing, true); return true; }
            if (EnemyMind_MayStrike(m, kSnarl)) { Do(m, Swipe); return false; }
            Hold(m);
            return true;
        }
        if (clear && distance > 2300.0f && distance < 4400.0f && std::abs(facing) < 250 && now > m->leapTick) {
            m->leapTick = now + 200 + (int)(EnemyMind_Random(m) * 200);
            EnemyMind_Voice(m, kScream);
            dbg_printf("[mind] hunter crouches at %.0f\n", distance);
            Set(m, Warn);
            return true;
        }
        const bool flank = std::abs(EnemyMind_PlayerFacing()) > 750;
        if (!flank && age < 75 && distance < 7000.0f && EnemyMind_FlankGoal(m, 3000.0f, EnemyFlankBehind, goal)) { WalkTo(m, goal[0], goal[1], true); return true; }
        WalkTo(m, m->known[0], m->known[1], true);
        return true;
    }
    if (!m->sees || distance > kRing + 2500.0f) { WalkTo(m, m->known[0], m->known[1], true); return true; }
    if (distance < 2600.0f && EnemyMind_FlankGoal(m, kRing, EnemyFlankAway, goal)) { WalkTo(m, goal[0], goal[1], true); return true; }
    if (EnemyMind_FlankGoal(m, kRing, EnemyFlankCircle, goal)) {
        if (age > 60 && EnemyMind_Random(m) < 0.03f) { m->count = 20 + (int)(EnemyMind_Random(m) * 40); Set(m, Stand); Hold(m); return true; }
        WalkTo(m, goal[0], goal[1], false);
        return true;
    }
    Hold(m);                                     // a corridor
    return true;
}

// Nobody here: it stalks about, stopping to listen.
void Roam(EnemyMind* m) {
    const int age = EnemyMind_Now() - m->phaseTick;
    const int* t = ENTITY->scaMatrixData.localMatrix.t;
    if (m->phase != Close) {
        ENTITY->move_speed_current = 0;
        Play(kIdle, 7);
        Joint_move(0, ENTITY->animHeader, ENTITY->animBase, 0x200);
        if (age < 90 + 90 * m->nature) return;
        const float a = EnemyMind_Random(m) * 6.2832f, reach = 1200.0f + 2200.0f * EnemyMind_Random(m);
        const float x = t[0] + std::cos(a) * reach, z = t[2] + std::sin(a) * reach;
        if (!EnemyMind_FloorFree(x, z) || !EnemyMind_FloorStraight((float)t[0], (float)t[2], x, z)) return;
        Set(m, Close); m->place[0] = x; m->place[1] = z;
        return;
    }
    if (age > 120 || std::hypot(m->place[0] - t[0], m->place[1] - t[2]) < 500.0f) { Set(m, Prowl); return; }
    WalkTo(m, m->place[0], m->place[1], false);
}

void Look(EnemyMind* m) {
    const int age = EnemyMind_Now() - m->phaseTick;
    const int* t = ENTITY->scaMatrixData.localMatrix.t;
    if (m->searched == 0 || age > 130 || (age > 30 && EnemyMind_WayEnds(m)) || std::hypot(m->place[0] - t[0], m->place[1] - t[2]) < 900.0f) {
        if (!EnemyMind_SearchGoal(m, m->place)) { if (age > 200) m->since = -100000; return Hold(m); }      // a last look, then calm
        m->phaseTick = EnemyMind_Now();
    }
    WalkTo(m, m->place[0], m->place[1], m->searched == 1);
}
}  // namespace

unsigned char HunterMind_Side(unsigned char rolled) {
    EnemyMind* m = EnemyMind_Of();
    return m && m->state == EnemyMind::Hunt && (m->count == 1 || m->count == 3) ? (unsigned char)m->count : rolled;
}

int HunterMind_LeapSpeed(int original) {
    EnemyMind* m = EnemyMind_Of();
    return m && m->phase == Strike && m->pace > 0 ? (int)m->pace : original;
}

int HunterMind_LeapRise(int original) {
    EnemyMind* m = EnemyMind_Of();
    return m && m->phase == Strike && m->pace > 0 ? kRise : original;
}

bool HunterMind_Update(void) {
    Entity& e = *ENTITY;
    EnemyMind* m = EnemyMind_Of();
    const int kind = e.behavior_flags & 0x0f;
    // Hiding, script-held and pack-formation hunters are the original's.
    if (!m || (e.behavior_flags & 0xd8) || (kind != 0 && kind != 2 && kind != 7) || g_playerEntity.health < 0) return false;
    // After a swipe the original may leap at once; here every leap is announced.
    if (e.ignore_player_flag == 1 && e.action_behavior == Leap && e.action_state == 0 && m->phase == Strike && EnemyMind_Now() - m->phaseTick > 2) {
        e.ignore_player_flag = 0; e.action_behavior = 1;
    }
    if (e.ignore_player_flag != 0 || e.action_behavior > 2 || (g_playerEntity.isBeingAttackedFlag & 0x80)) return false;
    const bool struck = m->phase == Strike;
    EnemyMind_Sense(m, kSenses);
    if (struck && m->state == EnemyMind::Hunt) m->phase = Strike;
    // For when the original takes over again.
    e.action_behavior = m->state == EnemyMind::Calm ? 0 : 1; e.action_state = 0;
    e.player_pos_x = (short)m->known[0]; e.player_pos_z = (short)m->known[1];
    switch (m->state) {
    case EnemyMind::Calm: Roam(m); return true;
    case EnemyMind::Notice:
        if (EnemyMind_Now() == m->since) EnemyMind_Voice(m, kSnarl);
        Hold(m);
        return true;
    case EnemyMind::Hunt: return Hunt(m);
    default: Look(m); return true;
    }
}
