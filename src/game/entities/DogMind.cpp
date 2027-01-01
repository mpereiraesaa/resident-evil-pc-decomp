// Port addition; see DogMind.h.
#include "DogMind.h"
#include "EntityCommon.h"
#include "../EnemyMind.h"
#include "../../Globals.h"
#include "../../DebugPrint.h"
#include <cmath>
#include <cstdlib>

namespace {
enum Phase { Circle, Close, Strike, Away, Stand };
const int kRun = 2, kLeanLeft = 15, kLeanRight = 16, kTrot = 14, kPace = 1;   // original motions
const int kWrap = 0, kGrowl = 2, kBark = 6, kFoot = 9;                        // Snd_em ids
const EnemySenses kSenses = {13000.0f, 1100.0f, 2600.0f, {4, 14}, 40, 360};
const float kRing = 3600.0f;
const float kRoom = 1250.0f;                    // between two of them

void Set(EnemyMind* m, Phase phase) { m->phase = phase; m->phaseTick = EnemyMind_Now(); m->slot = false; m->planTick = -1000; }

void Play(int motion, int blend) {
    if (ENTITY->animationId == motion) return;
    ENTITY->animationId = (unsigned char)motion;
    ENTITY->timing_control = 0;
    if (motion != kLeanLeft && motion != kLeanRight && motion != kRun) ENTITY->animation_frame_id = 0;
    ENTITY->blend_counter = (unsigned char)blend;
}

void Turn(int left, int most) {
    ENTITY->angle = (short)((ENTITY->angle + (left > most ? most : left < -most ? -most : left)) & 4095);
}

// It speeds up and slows down as the original does; each gait has its own motion.
void Go(int left, int speed) {
    int now = (short)ENTITY->move_speed_current;
    now = now < speed ? (now + 20 > speed ? speed : now + 20) : (now - 28 < speed ? speed : now - 28);
    ENTITY->move_speed_current = (unsigned short)now;
    if (now > 170) {
        Turn(left, 64);
        Play(left > 90 ? kLeanRight : left < -90 ? kLeanLeft : kRun, 7);
        if (Joint_move(0, ENTITY->animHeader, ENTITY->animBase, 0x200)) Snd_em(kWrap);
    } else {
        Turn(left, now > 70 ? 80 : 60);
        Play(now > 70 ? kTrot : kPace, 15);
        Joint_move(0, ENTITY->animHeader, ENTITY->animBase, 0x100);
        if (ENTITY->animation_frame_id == 0 || ENTITY->animation_frame_id == 0x1B) Snd_em(kFoot);
    }
    Add_speedXZ(0);
}

// Ready to spring, its eyes on the player.
void Hold(const EnemyMind* m) {
    ENTITY->move_speed_current = 0;
    const int left = EnemyMind_AngleTo(m->known[0], m->known[1]);
    if (std::abs(left) > 500) { Play(kPace, 15); Turn(left, 44); Joint_move(0, ENTITY->animHeader, ENTITY->animBase, 0x100); return; }
    Play(kPace, 15);
    const unsigned char frame = ENTITY->animation_frame_id;      // as cerberus_beh_alert holds it
    Joint_move(0, ENTITY->animHeader, ENTITY->animBase, 0x100);
    ENTITY->animation_frame_id = frame;
}

void WalkTo(EnemyMind* m, float x, float z, int speed) {
    EnemyMind_WalkTo(m, x, z);
    if (EnemyMind_WayEnds(m)) return Hold(m);
    int aside; float share;
    EnemyMind_KeepApart(m, 1500.0f, &aside, &share);
    const int left = EnemyMind_AngleTo(m->next[0], m->next[1]) + aside;
    const int most = std::abs(left) > 900 ? 60 : std::abs(left) > 500 ? 130 : speed;   // slows down for a sharp turn
    Go(left, (int)((most < speed ? most : speed) * (share < 0.6f ? 0.6f : share)));
}

void Hunt(EnemyMind* m) {
    const int now = EnemyMind_Now(), age = now - m->phaseTick;
    const int* t = ENTITY->scaMatrixData.localMatrix.t;
    const float distance = std::hypot(m->known[0] - t[0], m->known[1] - t[2]);
    const bool turn = m->attacker && m->sees && EnemyMind_PlayerFree() && now > m->readyTick;
    float goal[2] = {m->known[0], m->known[1]};

    if (m->phase == Strike) {                           // the leap is over: out of reach first
        Set(m, Away);
        m->readyTick = now + 45 + (int)(EnemyMind_Random(m) * 50);
        m->restTick = m->readyTick;
        m->side = -m->side;
    }
    // Not into another one: who is further from the player gives way.
    float away[2];
    if (EnemyMind_KeepOut(kRoom, away) == EnemyRoomTheirs && std::hypot(away[0] - t[0], away[1] - t[2]) > 300.0f) {
        if (m->phase == Close || m->phase == Stand) Set(m, Circle);
        return Go(EnemyMind_AngleTo(away[0], away[1]), 130);
    }
    if (m->phase == Stand) {
        Hold(m);
        if (age > m->count || turn) Set(m, Circle);
        return;
    }
    if (m->phase == Away) {
        if (age > 55 || distance > kRing * 0.9f || !EnemyMind_FlankGoal(m, kRing + 400.0f, EnemyFlankAway, goal)) Set(m, Circle);
        else return WalkTo(m, goal[0], goal[1], 240);
    }
    if (m->phase == Circle && turn && distance < 6500.0f) { Set(m, Close); EnemyMind_Voice(m, kGrowl); }
    if (m->phase == Close && !turn) Set(m, Circle);

    if (m->phase == Close) {
        // To its flank first, then straight in and the original leap.
        const bool flank = std::abs(EnemyMind_PlayerFacing()) > 700;
        const int facing = EnemyMind_AngleTo(m->known[0], m->known[1]);
        const bool clear = EnemyMind_ClearRun(m);
        if ((flank || age > 60 || distance > 6000.0f) && clear) {
            const bool range = distance > 1100.0f && distance < 3500.0f;
            if (range && std::abs(facing) >= 220) return Go(facing, 60);          // turns on the spot nearly
            if (range) {
                if (EnemyMind_MayStrike(m, kBark)) {
                    dbg_printf("[mind] dog leaps from %.0f, player faces it by %d\n", distance, EnemyMind_PlayerFacing());
                    m->phase = Strike; m->phaseTick = now;
                    ENTITY->behavior_flags = 5; ENTITY->ignore_player_flag = 0;
                    return;
                }
                return Hold(m);
            }
            if (distance <= 1100.0f) { Set(m, Away); return Hold(m); }             // too near to spring
            return WalkTo(m, goal[0], goal[1], 220);
        }
        if (EnemyMind_FlankGoal(m, 3000.0f, EnemyFlankBehind, goal)) return WalkTo(m, goal[0], goal[1], 230);
        return WalkTo(m, m->known[0], m->known[1], 200);
    }
    if (!m->sees || distance > kRing + 2200.0f) return WalkTo(m, m->known[0], m->known[1], 235);
    if (EnemyMind_FlankGoal(m, kRing, EnemyFlankCircle, goal)) {
        if (age > 150 && EnemyMind_Random(m) < 0.02f) { m->count = 20 + (int)(EnemyMind_Random(m) * 30); Set(m, Stand); return Hold(m); }
        return WalkTo(m, goal[0], goal[1], 130);
    }
    if (distance < 1900.0f && EnemyMind_FlankGoal(m, kRing, EnemyFlankAway, goal)) return WalkTo(m, goal[0], goal[1], 130);
    Hold(m);                                            // no room to circle: a corridor
}

void Look(EnemyMind* m) {
    const int age = EnemyMind_Now() - m->phaseTick;
    const int* t = ENTITY->scaMatrixData.localMatrix.t;
    if (m->searched == 0 || age > 150 || (age > 30 && EnemyMind_WayEnds(m)) || std::hypot(m->place[0] - t[0], m->place[1] - t[2]) < 700.0f) {
        if (!EnemyMind_SearchGoal(m, m->place)) { if (age > 200) m->since = -100000; return Hold(m); }      // a last look, then calm
        m->phaseTick = EnemyMind_Now();
        if (EnemyMind_Random(m) < 0.5f) EnemyMind_Voice(m, kGrowl);
    }
    WalkTo(m, m->place[0], m->place[1], 130);
}
}  // namespace

bool DogMind_Update(void) {
    Entity& e = *ENTITY;
    EnemyMind* m = EnemyMind_Of();
    const int flags = e.behavior_flags, act = e.ignore_player_flag;
    // Asleep, script-held, coming through a window, leaping or killing: the original's.
    const bool hunts = flags == 4 || flags == 9 || flags == 12, roams = flags <= 3;
    if (!m || g_playerEntity.health < 0 || !(hunts || roams) || !(act == 0 || act == 1 || act == 2 || act == 4 || act == 9)) return false;
    if (m->state == EnemyMind::Calm && hunts) {
        m->state = EnemyMind::Hunt; m->since = m->knownTick = EnemyMind_Now();
        m->known[0] = (float)g_playerEntity.scaMatrixData.localMatrix.t[0]; m->known[1] = (float)g_playerEntity.scaMatrixData.localMatrix.t[2];
        m->phase = Circle;
    }
    const int before = m->phase == Strike;
    EnemyMind_Sense(m, kSenses);
    if (before) m->phase = Strike;
    if (m->state == EnemyMind::Calm) {
        if (!roams) { e.behavior_flags = 0; e.ignore_player_flag = 0; }
        return false;                                   // the original roams
    }
    // What the original would call this, for when it takes over again.
    e.behavior_flags = 4; e.ignore_player_flag = 2; e.action_behavior = 0; e.action_state = 0; e.hit_state = 0;
    e.player_pos_x = (short)m->known[0]; e.player_pos_z = (short)m->known[1];
    if (m->state == EnemyMind::Notice) {
        if (EnemyMind_Now() == m->since) EnemyMind_Voice(m, kGrowl);
        Hold(m);
    } else if (m->state == EnemyMind::Hunt) Hunt(m);
    else Look(m);
    return e.ignore_player_flag != 0;                    // 0: the leap was chosen, the original starts it now
}
