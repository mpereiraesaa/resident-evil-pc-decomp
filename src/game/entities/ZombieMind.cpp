// Port addition; see ZombieMind.h.
#include "ZombieMind.h"
#include "Zombie.h"
#include "EntityCommon.h"
#include "../EnemyMind.h"
#include "../../Globals.h"
#include "../../DebugPrint.h"
#include <cmath>
#include <cstdlib>


extern void update_zombie_action(void);      // Zombie.cpp

namespace {
enum Phase { Walk, Stand, Warn, Lunge, Recover };
const int kStand = 0, kStart = 2, kWalk = 3;            // original motions
const int kStep = 0, kRoar = 4, kGroan = 5, kFoot = 1;  // Snd_em ids
const EnemySenses kSenses = {14000.0f, 1100.0f, 1500.0f, {6, 26}, 25, 420};
const float kRing = 2500.0f;                            // where they wait for their turn
int s_lungeTick = -10000;                               // one lunge at a time

void Play(int motion) {
    if (ENTITY->animationId == motion) return;
    ENTITY->animationId = (unsigned char)motion;
    ENTITY->animation_frame_id = 0; ENTITY->timing_control = 0; ENTITY->blend_counter = 3;
}

void Set(EnemyMind* m, Phase phase) { m->phase = phase; m->phaseTick = EnemyMind_Now(); }

void Turn(int left, int most) {
    ENTITY->angle = (short)((ENTITY->angle + (left > most ? most : left < -most ? -most : left)) & 4095);
}

// One tick on its feet. The whole motion goes faster or slower with the ground
// it covers, so the feet never slide: a pace of 1.25 plays every fourth tick twice.
void Stride(EnemyMind* m, float pace, bool advance, bool back = false) {
    if (ENTITY->animationId != kWalk) Play(kWalk);
    ENTITY->action_behavior = 2; ENTITY->action_state = 3;      // what the original calls this walk
    ENTITY->next_turn_timer = 0; ENTITY->action_ticks_counter = 60;
    ENTITY->move_speed_current = 45;
    m->carry += pace;
    for (; m->carry >= 1.0f; m->carry -= 1.0f) {
        if (ENTITY->timing_control == 1 && (ENTITY->animation_frame_id == 8 || ENTITY->animation_frame_id == 29)) Snd_em(kFoot);
        Joint_move(back ? 1 : 0, ENTITY->animHeader, ENTITY->animBase, 0x400);
        if (advance) Add_speedXZ(back ? 0x800 : 0);
    }
}

void StandStill() {
    Play(kStand);
    ENTITY->action_behavior = 0; ENTITY->action_state = 1; ENTITY->action_ticks_counter = 60;
    ENTITY->move_speed_current = 0;
    Joint_move(0, ENTITY->animHeader, ENTITY->animBase, 0x400);
}

void WalkTo(EnemyMind* m, float x, float z, float pace) {
    EnemyMind_WalkTo(m, x, z);
    if (EnemyMind_WayEnds(m)) return StandStill();
    int aside; float share;
    EnemyMind_KeepApart(m, 1300.0f, &aside, &share);
    const int left = EnemyMind_AngleTo(m->next[0], m->next[1]) + aside;
    const bool about = std::abs(left) > 700;             // it turns round on the spot, stepping
    Turn(left, about ? 56 : 30);
    Stride(m, about ? 1.0f : pace * share, !about);
}

float Known(const EnemyMind* m) {
    return std::hypot(m->known[0] - ENTITY->scaMatrixData.localMatrix.t[0], m->known[1] - ENTITY->scaMatrixData.localMatrix.t[2]);
}

// Close enough to bite: the original's own test and grip.
bool Bite(EnemyMind* m) {
    VECTOR* player = (VECTOR*)&g_playerEntity.scaMatrixData.localMatrix.t;
    // In a lunge only what is straight ahead: who stepped aside is out of its way.
    const bool lunge = m->phase == Lunge;
    if (!checkAngularViewAndDistance(lunge ? 260 : 700, lunge ? 1300 : 1500, player) || check_line_of_sight(player)) return false;
    if (!EnemyMind_MayStrike(m, kGroan)) return false;
    ENTITY->angle = getAngleTowardsTarget(player->x, player->z);
    ENTITY->state = ZOMBIE_STATE_ATTACK;
    ENTITY->ignore_player_flag = 0;
    ENTITY->action_state = 0;
    Set(m, Walk);
    zombie_attack();
    return true;
}

void Hunt(EnemyMind* m) {
    const int now = EnemyMind_Now(), age = now - m->phaseTick;
    const float distance = Known(m);
    const int facing = EnemyMind_AngleTo(m->known[0], m->known[1]);
    const bool held = !EnemyMind_PlayerFree();
    m->pace = 0.85f + 0.5f * m->nature;

    switch (m->phase) {
    case Warn:                                          // it stops, rears up and roars: time to get out of the way
        Turn(facing, 20);
        Play(kStart);
        ENTITY->move_speed_current = 0;
        if (age < 22) Joint_move(0, ENTITY->animHeader, ENTITY->animBase, 0x400);
        if (age >= 26) { dbg_printf("[mind] lunge from %.0f\n", distance); Set(m, held ? Recover : Lunge); }
        return;
    case Lunge:
        Turn(facing, 9);                                // hardly turns: a step aside is enough
        if (age > 26 || held || !m->sees) { Set(m, Recover); return StandStill(); }
        Stride(m, 2.6f, true);
        return;
    case Recover:
        StandStill();
        if (age > 34) Set(m, Walk);
        return;
    default: break;
    }

    const bool waits = !m->attacker || held;
    float goal[2];
    if (!waits) m->slot = false;
    else if (m->phase == Stand && age == 20 && EnemyMind_Crowded(1000.0f)) m->slot = false;    // shoulder to shoulder: find another place
    EnemyMind_HuntGoal(m, kRing, waits, goal);
    const float there = std::hypot(goal[0] - ENTITY->scaMatrixData.localMatrix.t[0], goal[1] - ENTITY->scaMatrixData.localMatrix.t[2]);

    // Somebody else has the player: the others leave them room.
    if (waits && m->sees && distance < (m->phase == Stand ? 1250.0f : 1500.0f)) {
        m->count = 0;
        if (m->phase != Walk) Set(m, Walk);
        Turn(facing, 20);
        return Stride(m, 0.7f, true, true);
    }
    if (m->phase == Stand) {
        Turn(facing, std::abs(facing) > 200 ? 26 : 0);
        StandStill();
        const bool go = !waits || there > 900.0f || (there > 350.0f && EnemyMind_Crowded(1000.0f));
        if (age >= m->count && go) Set(m, Walk);
        return;
    }
    if (waits && there < 350.0f) { m->count = 12; Set(m, Stand); return StandStill(); }

    // A lunge now and then, by some of them, with a clear run at the player.
    if (!waits && m->nature > 0.35f && m->sees && distance > 1900.0f && distance < 3300.0f && std::abs(facing) < 200 &&
        now > m->readyTick && now - s_lungeTick > 150 && EnemyMind_InPicture(ENTITY) &&
        EnemyMind_ClearRun(m)) {
        m->readyTick = now + 240 + (int)(EnemyMind_Random(m) * 240);
        if (EnemyMind_Random(m) < 0.6f) {
            s_lungeTick = now;
            EnemyMind_Voice(m, kRoar);
            Set(m, Warn);
            return;
        }
    }
    // It halts for a moment sometimes, so that a group never marches in step.
    if (distance > 3000.0f && age > 90 + (int)(220 * m->nature) && EnemyMind_Random(m) < 0.02f) {
        m->count = 14 + (int)(EnemyMind_Random(m) * 26);
        Set(m, Stand);
        if (EnemyMind_Random(m) < 0.5f) EnemyMind_Voice(m, kGroan);
        return StandStill();
    }
    WalkTo(m, goal[0], goal[1], m->pace);
}

void Look(EnemyMind* m) {
    const int age = EnemyMind_Now() - m->phaseTick;
    if (m->phase == Stand) {                            // it looks to one side, then to the other
        Turn(age < 22 ? 14 * m->side : age < 60 ? -14 * m->side : 0, 14);
        StandStill();
        if (age > 74 && !EnemyMind_SearchGoal(m, m->place)) return;      // the time runs out standing
        if (age > 74) Set(m, Walk);
        return;
    }
    if (m->searched == 0) { Set(m, Stand); return StandStill(); }
    WalkTo(m, m->place[0], m->place[1], 0.8f);
    if (std::hypot(m->place[0] - ENTITY->scaMatrixData.localMatrix.t[0], m->place[1] - ENTITY->scaMatrixData.localMatrix.t[2]) < 500.0f || age > 200 || (age > 30 && EnemyMind_WayEnds(m))) Set(m, Stand);
}
}  // namespace

bool ZombieMind_Update(void) {
    Entity& e = *ENTITY;
    EnemyMind* m = EnemyMind_Of();
    const int kind = e.behavior_flags & 15;
    if (!m || (e.behavior_flags & (ZOMBIE_FLAG_SCD_CONTROLLED | ZOMBIE_FLAG_LAYING_DOWN)) || (kind != 0 && kind != 4)) return false;
    // Falls, feeding, vomit and a dead player are the original's.
    if (e.state != ZOMBIE_STATE_IDLE || e.action_behavior > 3 || (e.action_speed & 0x80) || (e.behavior_step & 4) ||
        g_playerEntity.health < 0 || (g_playerEntity.isBeingAttackedFlag & 0x80)) { m->phase = Walk; return false; }
    if (m->state == EnemyMind::Calm && e.is_moving) {      // the original already sent it after the player
        m->known[0] = (float)g_playerEntity.scaMatrixData.localMatrix.t[0]; m->known[1] = (float)g_playerEntity.scaMatrixData.localMatrix.t[2];
        m->state = EnemyMind::Hunt; m->since = m->knownTick = EnemyMind_Now();
    }
    EnemyMind_Sense(m, kSenses);
    e.ignore_player_flag = 0;
    if (m->state == EnemyMind::Calm) {
        e.is_moving = 0;
        if (e.action_behavior > 1) { e.action_behavior = 0; e.action_state = 0; }
        update_zombie_action();                          // the original stands and wanders
        return true;
    }
    e.is_moving = 1;
    e.player_pos_x = (short)m->known[0]; e.player_pos_z = (short)m->known[1];
    switch (m->state) {
    case EnemyMind::Notice:
        if (EnemyMind_Now() == m->since) EnemyMind_Voice(m, kGroan);
        Turn(EnemyMind_AngleTo(m->known[0], m->known[1]), 24);
        StandStill();
        return true;
    case EnemyMind::Hunt:
        if (m->phase != Warn && m->phase != Recover && Bite(m)) return true;
        Hunt(m);
        return true;
    default:
        Look(m);
        return true;
    }
}
