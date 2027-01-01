// ZombieMind, DogMind and HunterMind on an empty floor: the zombie's lunge and
// the hunter's leap come after a warning, a step aside avoids the lunge, dogs
// spring from the side or behind and then back off, a hunter leaves the line of
// a gun held on it too long, and its leap comes down at the player.
// g++ -m32 -std=c++17 -O2 -ffunction-sections -fdata-sections -Isrc \
//   tests/enemy_kinds_test.cpp src/game/EnemyNav.cpp src/game/EnemyMind.cpp \
//   src/game/entities/{Zombie,Dog,Hunter}Mind.cpp -Wl,--gc-sections -o build/test-enemy-kinds
#include "Globals.h"
#include "game/EnemyMind.h"
#include "game/entities/EntityCommon.h"
#include "game/entities/ZombieMind.h"
#include "game/entities/DogMind.h"
#include "game/entities/HunterMind.h"
#include <algorithm>
#include <cassert>
#include <cmath>
#include <cstdio>
#include <cstdlib>

PlayerEntity g_playerEntity = {};
BioCardLayout g_BioCard = {};
Entity g_EnemiesList[30] = {};
Entity* ENTITY = NULL;
RDT* g_RdtPointer = NULL;

static int s_tick = 0, s_soundTick = -1000, s_grabs = 0;
bool ModernCamera_Active(void) { return true; }
bool ModernCamera_Cutscene(void) { return false; }
bool ModernCamera_GetView(float*, float*) { return false; }          // everything is in the picture
float Room3D_Raycast(const float[3], const float[3], float limit, int) { return limit + 1; }
unsigned char check_line_of_sight(VECTOR*) { return 0; }
bool RoomCluster_EntityInstalled(void) { return false; }
bool RoomCluster_OtherFloor(int, int, int) { return false; }
bool RoomCluster_OnStairs(void) { return false; }
bool RoomCluster_OnTheWay(void) { return false; }
bool RoomCluster_PlayerAway(void) { return false; }
void Snd_em(unsigned char sound) { if (sound == 4 || sound == 7 || sound == 2) s_soundTick = s_tick; }
BOOL plat_is_debugger_present() { return FALSE; }
void plat_debug_output(const char*) {}
DWORD plat_env_get(const char*, char*, DWORD) { return 0; }
unsigned int Joint_move(char, unsigned int, unsigned int, short) { ++ENTITY->animation_frame_id; if (ENTITY->animation_frame_id >= 40) { ENTITY->animation_frame_id = 0; return 1; } return 0; }
void Add_speedXZ(int turn) {
    const float a = (ENTITY->angle + turn) * 3.14159265f / 2048.0f, v = (float)(short)ENTITY->move_speed_current;
    ENTITY->scaMatrixData.localMatrix.t[0] += (int)std::lround(std::cos(a) * v);
    ENTITY->scaMatrixData.localMatrix.t[2] -= (int)std::lround(std::sin(a) * v);
}
unsigned short getAngleTowardsTarget(int x, int z) { return (short)((ENTITY->angle + EnemyMind_AngleTo((float)x, (float)z)) & 4095); }
unsigned char checkAngularViewAndDistance(short half, short distance, VECTOR* p) {
    return std::abs(EnemyMind_AngleTo((float)p->x, (float)p->z)) < half && EnemyMind_PlayerDistance() < distance;
}
void update_zombie_action(void) {}
void zombie_attack(void) { ++s_grabs; }
void hunter_roll_leap_fixed(void) {}

static short s_sca[8] = {0, 0, 0, 0, 0, 422, 0, 0};

static void Fresh(int seed) {
    for (Entity& e : g_EnemiesList) e = {};
    g_RandSeed = seed;
    EnemyMind_Reset();
    int* t = g_playerEntity.scaMatrixData.localMatrix.t;
    t[0] = t[2] = 20000; t[1] = 0;
    g_playerEntity.health = 96; g_playerEntity.directionAngle = 2048;      // looks along -x
    g_playerEntity.action_behavior = 0; g_playerEntity.isBeingAttackedFlag = 0;
    s_soundTick = -1000; s_grabs = 0;
    for (int i = 0; i < 60; ++i) { ++s_tick; EnemyMind_Tick(); }
}

static Entity* Put(int id, int x, int z) {
    Entity* e = &g_EnemiesList[0];
    e->id = (unsigned char)id; e->status_flags = 1; e->health = 60; e->state = 1;
    e->Sca_info = (unsigned int)(uintptr_t)s_sca;
    e->scaMatrixData.localMatrix.t[0] = x; e->scaMatrixData.localMatrix.t[2] = z;
    ENTITY = e;
    e->angle = getAngleTowardsTarget(20000, 20000);
    return e;
}

static bool Tick(bool (*update)(void)) { ++s_tick; EnemyMind_Tick(); return update(); }

// Returns the closest the zombie came during a lunge; the player steps aside or not.
static float Lunge(int seed, bool aside, bool* lunged) {
    Fresh(seed);
    Entity* e = Put(ENEMY_ZOMBIE, 15000, 20000);
    int warned = -1, fast = 0;
    float nearest = 1e9f;
    *lunged = false;
    for (int i = 0; i < 700 && s_grabs == 0; ++i) {
        const int x = e->scaMatrixData.localMatrix.t[0], z = e->scaMatrixData.localMatrix.t[2];
        assert(Tick(ZombieMind_Update));
        const float step = std::hypot((float)e->scaMatrixData.localMatrix.t[0] - x, (float)e->scaMatrixData.localMatrix.t[2] - z);
        if (e->animationId == 2) { if (warned < 0) warned = s_tick; }       // rears up
        if (step > 100) {                                                   // no walk is that fast
            if (!*lunged) { assert(warned > 0 && s_tick - warned >= 24 && s_tick - s_soundTick >= 24); *lunged = true; }
            ++fast;
            nearest = std::min(nearest, EnemyMind_PlayerDistance());
        } else if (*lunged && fast > 0 && e->animationId == 0) break;       // it stands and recovers
        if (aside && warned > 0 && s_tick - warned > 14 && s_tick - warned < 44) {      // at right angles to it
            const float a = (e->angle + 1024) * 3.14159265f / 2048.0f;
            g_playerEntity.scaMatrixData.localMatrix.t[0] += (int)(std::cos(a) * 90);
            g_playerEntity.scaMatrixData.localMatrix.t[2] -= (int)(std::sin(a) * 90);
        }
    }
    return nearest;
}

static void TestZombie() {
    int lunges = 0, caught = 0;
    for (int seed = 1; seed <= 60; ++seed) {
        bool a, b;
        Lunge(seed, false, &a);
        caught += a && s_grabs;
        Lunge(seed, true, &b);
        lunges += b;
        assert(!(b && s_grabs));                        // a step aside is enough
    }
    assert(lunges >= 8 && lunges < 60 && caught > 0);   // some of them, and it is a danger
}

static void TestZombiePaces() {
    float slow = 1e9f, quick = 0;
    for (int seed = 1; seed <= 20; ++seed) {
        Fresh(seed);
        Entity* e = Put(ENEMY_ZOMBIE, 8000, 20000);
        for (int i = 0; i < 60; ++i) Tick(ZombieMind_Update);
        const int x = e->scaMatrixData.localMatrix.t[0], z = e->scaMatrixData.localMatrix.t[2];
        for (int i = 0; i < 40; ++i) Tick(ZombieMind_Update);
        const float pace = std::hypot((float)e->scaMatrixData.localMatrix.t[0] - x, (float)e->scaMatrixData.localMatrix.t[2] - z) / 40;
        slow = std::min(slow, pace); quick = std::max(quick, pace);
    }
    assert(quick < 45 * 1.45f && quick > slow * 1.2f);  // all slow, not all alike
}

static void TestDog() {
    int flank = 0, leaps = 0;
    for (int seed = 1; seed <= 20; ++seed) {
        Fresh(seed);
        Entity* e = Put(ENEMY_CERBERUS, 14000, 20000);
        for (int i = 0; i < 600; ++i) {
            if (Tick(DogMind_Update) || e->behavior_flags != 5) continue;
            const float distance = EnemyMind_PlayerDistance();
            assert(distance > 1000 && distance < 3600 && std::abs(EnemyMind_AngleTo(20000, 20000)) < 260);
            ++leaps; flank += std::abs(EnemyMind_PlayerFacing()) > 700;
            e->behavior_flags = 4; e->ignore_player_flag = 2;       // the original leap is over
            float furthest = 0;
            for (int k = 0; k < 40; ++k) { assert(Tick(DogMind_Update)); furthest = std::max(furthest, EnemyMind_PlayerDistance()); }
            assert(furthest > distance + 400 || furthest > 3000);   // backs off before it comes again
            break;
        }
    }
    assert(leaps >= 18 && flank * 10 >= leaps * 7);
}

static void TestHunterLeap() {
    int leaps = 0;
    for (int seed = 1; seed <= 20; ++seed) {
        Fresh(seed);
        Entity* e = Put(3, 14000, 20000);
        int crouched = -1;
        for (int i = 0; i < 900; ++i) {
            const bool moved = Tick(HunterMind_Update);
            if (e->animationId == 0x13) { if (crouched < 0) crouched = s_tick; } else crouched = -1;
            if (moved) continue;
            if (e->action_behavior == 6) {
                assert(crouched > 0 && s_tick - crouched >= 23 && s_tick - s_soundTick >= 23);
                const float distance = EnemyMind_PlayerDistance(), lands = 1300 + 38.0f * HunterMind_LeapSpeed(0x82);
                assert(HunterMind_LeapRise(0x244) == 480);
                assert(distance > 4420 || distance < 2370 || std::fabs(lands - distance) < 60);
                ++leaps;
            }
            e->ignore_player_flag = 0; e->action_behavior = 1;
            if (leaps && e->action_behavior == 6) break;
        }
    }
    assert(leaps >= 10);
}

static void TestHunterDodge() {
    int stepped = 0;
    for (int seed = 1; seed <= 20; ++seed) {
        Fresh(seed);
        Entity* e = Put(3, 12000, 20000);
        for (int i = 0; i < 60; ++i) if (!Tick(HunterMind_Update)) { e->ignore_player_flag = 0; e->action_behavior = 1; }
        for (int i = 0; i < 80; ++i) {
            g_playerEntity.action_behavior = 0x13;      // the gun follows it
            g_playerEntity.directionAngle = (short)((g_playerEntity.directionAngle + EnemyMind_PlayerFacing()) & 4095);
            if (Tick(HunterMind_Update)) continue;
            if (e->action_behavior == 10) { assert(i >= 15); const int side = HunterMind_Side(0); assert(side == 1 || side == 3); ++stepped; break; }
            e->ignore_player_flag = 0; e->action_behavior = 1;
        }
    }
    assert(stepped >= 14);
}

int main() {
    TestZombie(); TestZombiePaces(); TestDog(); TestHunterLeap(); TestHunterDodge();
    puts("enemy kinds ok");
}
