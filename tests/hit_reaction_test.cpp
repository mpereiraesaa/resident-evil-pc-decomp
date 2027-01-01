// HitReaction: zone damage on precise hits, stagger meters choosing between a
// flinch and the original reaction, the cases the original always owns, and
// the flinch pose being restored after the model is queued.
// g++ -m32 -std=c++17 -O2 -ffunction-sections -fdata-sections -Isrc \
//   tests/hit_reaction_test.cpp -Wl,--gc-sections -o build/test-hit-reaction
#include "../src/game/ModernFx.cpp"
#include "../src/game/HitReaction.cpp"
#include "../src/game/ModernSfx.cpp"
#include "../src/game/ModernReticle.cpp"
#include <cassert>
#include <chrono>
#include <cstdio>
#include <thread>

PlayerEntity g_playerEntity = {};
BioCardLayout g_BioCard = {};
Entity g_EnemiesList[30] = {};
Entity* ENTITY = NULL;
unsigned char g_enemyHitJointLists[20][6] = {};
void EntityComputeJointWorldMatrices(int) {}
float Room3D_Raycast(const float[3], const float[3], float maxDistance, int) { return maxDistance + 1; }
BOOL plat_is_debugger_present() { return TRUE; }
void plat_debug_output(const char*) {}
DWORD plat_env_get(const char*, char*, DWORD) { return 0; }
bool RoomCluster_OtherFloor(int, int, int) { return false; }
static float s_noise = 0;
void EnemyMind_Noise(float reach) { s_noise = reach; }
static int s_sfxPlays = 0;
// ModernPose has its own test; here only that a killing hit hands it the body.
static int s_kills = 0, s_killJoint = -1;
static bool s_ragdolled = false;
void ModernPose_Kill(Entity*, int joint, const float*, const float*, float) { ++s_kills; s_killJoint = joint; }
bool ModernPose_Ragdolled(const Entity*) { return s_ragdolled; }
void PortSfx_Play(const short*, unsigned int, int, float, float) { ++s_sfxPlays; }

static JointStruct s_joints[15];

static Entity* Zombie(int index, short health) {
    Entity* e = &g_EnemiesList[index];
    *e = {};
    e->id = ENEMY_ZOMBIE;
    e->health = health;
    e->jointsStructs = s_joints; e->jointCount = 15;
    for (int j = 0; j < 15; ++j) {
        s_joints[j] = {};
        s_joints[j].world.m[0][0] = s_joints[j].world.m[1][1] = s_joints[j].world.m[2][2] = 4096;
        s_joints[j].world.t[0] = 1000; s_joints[j].world.t[1] = -200 * j; s_joints[j].world.t[2] = 5000;
    }
    return e;
}

static HitShot Shot(int joint, bool precise) {
    HitShot s = {};
    s.valid = true; s.precise = precise; s.joint = joint;
    s.point[0] = 1000; s.point[1] = -200.0f * joint; s.point[2] = 4950;
    s.dir[2] = 1; s.distance = 4000;
    return s;
}

static const unsigned int kHandgun = 1, kShotgun = 2;

static void TestZoneDamage() {
    HitReaction_Reset();
    g_playerEntity.isBeingAttackedFlag = 0;
    const struct { int joint; short expect; } cases[] = {{2, 22}, {1, 10}, {5, 7}, {10, 8}};
    for (const auto& c : cases) {
        Entity* e = Zombie(0, 140);
        HitReaction_Reset();
        short damage = 10; unsigned char flags = 0;
        HitReaction_Decide(e, kHandgun, Shot(c.joint, true), &damage, &flags);
        assert(damage == c.expect);
    }
    // Classic (auto-aim) hits keep the original damage.
    Entity* e = Zombie(0, 140);
    short damage = 10; unsigned char flags = 0;
    HitReaction_Decide(e, kHandgun, Shot(2, false), &damage, &flags);
    assert(damage == 10);
}

static void TestHeadshotStaggers() {
    HitReaction_Reset();
    Entity* e = Zombie(0, 140);
    short damage = 10; unsigned char flags = 0x40;
    assert(HitReaction_Decide(e, kHandgun, Shot(2, true), &damage, &flags));
    assert(flags == 0x80);
}

static void TestLegsBuildUpToADrop() {
    HitReaction_Reset();
    Entity* e = Zombie(0, 140);
    short damage = 10; unsigned char flags = 0x40;
    assert(!HitReaction_Decide(e, kHandgun, Shot(10, true), &damage, &flags));   // one leg shot: flinch
    int shots = 1;
    for (; shots < 6; ++shots) {
        damage = 10;
        if (HitReaction_Decide(e, kHandgun, Shot(10, true), &damage, &flags)) break;
    }
    assert(shots >= 1 && shots <= 3);          // the third shot at the latest
    assert(flags == 0x20);
}

static void TestShotgunBodyStaggers() {
    HitReaction_Reset();
    Entity* e = Zombie(0, 140);
    short damage = 30; unsigned char flags = 0;
    assert(HitReaction_Decide(e, kShotgun, Shot(1, true), &damage, &flags));
    assert(flags == 0x40);
}

static void TestOriginalOwnsLethalGrabbedAndOthers() {
    HitReaction_Reset();
    Entity* e = Zombie(0, 5);
    short damage = 10; unsigned char flags = 0;
    assert(HitReaction_Decide(e, kHandgun, Shot(10, true), &damage, &flags));   // lethal
    assert(flags == 0x20);
    e = Zombie(0, 140);
    g_playerEntity.isBeingAttackedFlag = 1;
    damage = 10;
    assert(HitReaction_Decide(e, kHandgun, Shot(10, true), &damage, &flags));   // grabbed
    g_playerEntity.isBeingAttackedFlag = 0;
    e = Zombie(0, 140);
    e->id = ENEMY_HUNTER;
    damage = 10;
    assert(HitReaction_Decide(e, kHandgun, Shot(2, true), &damage, &flags));
    assert(damage == 16);                      // its head counts for more; the reaction is the original one
}

static void TestFlinchPoseIsRestored() {
    HitReaction_Reset();
    Entity* e = Zombie(0, 140);
    HitReaction_Impact(e, kHandgun, Shot(2, true), false, false);
    std::this_thread::sleep_for(std::chrono::milliseconds(90));   // past the hit-stop, into the punch
    const MATRIX before = s_joints[2].world;
    HitReaction_PushPose(e);
    assert(std::memcmp(&before, &s_joints[2].world, sizeof before) != 0);   // the head is pushed
    HitReaction_PopPose(e);
    assert(std::memcmp(&before, &s_joints[2].world, sizeof before) == 0);   // the game's pose is back
}

// One impact sound per shot: the shotgun's three damage passes land within
// 0.15 s and only a later head pass upgrades the sound. Fire makes none.
static void TestOneImpactSoundPerShot() {
    unsigned int frames = 0;
    ModernSfx::Clip(ModernSfx::kFlesh, 0, &frames);           // build the clips now
    const float A[9] = {1, 0, 0, 0, 1, 0, 0, 0, 1}, b[3] = {0, 0, 0};
    ModernSfx::Frame(A, b, true);
    HitReaction_Reset();
    Entity* e = Zombie(0, 400);
    s_sfxPlays = 0;
    HitReaction_Impact(e, kShotgun, Shot(1, true), false, false);
    HitReaction_Impact(e, kShotgun, Shot(1, true), false, false);
    assert(s_sfxPlays == 1);
    HitReaction_Impact(e, kShotgun, Shot(2, true), false, false);   // a pellet in the head
    assert(s_sfxPlays == 2);
    HitReaction_Impact(e, kShotgun, Shot(2, true), false, false);
    assert(s_sfxPlays == 2);
    int splatters = 0;
    for (auto& p : ModernSfx::s_pending) splatters += p.alive && p.s == ModernSfx::kSplatter;
    assert(splatters == 2);                                          // blood lands a moment later
    std::this_thread::sleep_for(std::chrono::milliseconds(200));
    HitReaction_Impact(e, kHandgun, Shot(1, true), false, false);   // the next shot
    assert(s_sfxPlays == 3);
    Entity* burning = Zombie(1, 400);
    HitReaction_Impact(burning, 5, Shot(1, true), false, false);    // flamethrower
    assert(s_sfxPlays == 3);
    ModernSfx::Clear();
}

static void TestKillHandsBodyToRagdoll() {
    HitReaction_Reset();
    Entity* e = Zombie(0, 400);
    s_kills = 0;
    HitReaction_Impact(e, kHandgun, Shot(1, true), false, false);
    assert(s_kills == 0);                                   // alive: no ragdoll
    e->health = -5;
    HitReaction_Impact(e, kHandgun, Shot(2, true), false, false);
    assert(s_kills == 1 && s_killJoint == 2);
    // once ragdolled, the flinch leaves the pose alone
    s_ragdolled = true;
    const MATRIX before = s_joints[2].world;
    HitReaction_PushPose(e);
    assert(std::memcmp(&before, &s_joints[2].world, sizeof before) == 0);
    HitReaction_PopPose(e);
    s_ragdolled = false;
}

// Heads blow off only on a precise head hit (WeaponDamage asks this).
static void TestHeadShotNeedsTheHead() {
    Entity* e = Zombie(0, 140);
    assert(HitReaction_IsHeadShot(e, Shot(2, true)));
    assert(!HitReaction_IsHeadShot(e, Shot(1, true)));      // torso
    assert(!HitReaction_IsHeadShot(e, Shot(10, true)));     // leg
    assert(!HitReaction_IsHeadShot(e, Shot(2, false)));     // classic aim: the original rule
}

// The quick knife and the other rules of docs/MODERN_GAMEPLAY.md "Close combat".
static void Reel(Entity* e) { e->state = 2; e->ignore_player_flag = 1; e->hit_state = 1; }

static void TestKnifeStaggersThenThrowsDown() {
    HitReaction_Reset();
    Entity* e = Zombie(3, 90);
    e->state = 1;
    g_playerEntity.scaMatrixData.localMatrix.t[0] = 1500;
    short damage = 8; unsigned char flags = 0;
    assert(HitReaction_Decide(e, 0, Shot(1, true), &damage, &flags));      // the first slash stops it
    assert(damage == 12);
    assert(!HitReaction_KnockDown(e));                                     // it was on its feet
    damage = 8;
    assert(!HitReaction_Decide(e, 0, Shot(1, true), &damage, &flags));     // not over and over
    Reel(e);
    damage = 8;
    assert(HitReaction_Decide(e, 0, Shot(1, true), &damage, &flags));
    assert(damage == 24);
    assert(HitReaction_KnockDown(e));
    assert(e->state == 1 && e->action_behavior == 7 && e->action_state == 0);
    // it falls aside: a hundred degrees off the player, who stands along +x
    for (int i = 0; i < 40; ++i) HitReaction_FallTurn(e);
    int off = e->angle & 4095; if (off > 2048) off = 4096 - off;
    assert(off > 1000 && off < 1300);
    e->action_speed |= 0x80;
    damage = 8;
    HitReaction_Decide(e, 0, Shot(1, true), &damage, &flags);
    assert(damage == 16);                                                  // lying
}

static void TestScriptedZombieIsNotThrown() {
    HitReaction_Reset();
    Entity* e = Zombie(4, 90);
    e->behavior_flags = 5;                                                 // eating
    Reel(e);
    short damage = 8; unsigned char flags = 0;
    HitReaction_Decide(e, 0, Shot(1, true), &damage, &flags);
    assert(!HitReaction_KnockDown(e));
}

static void TestHitsCountDuringAReaction() {
    Entity* e = Zombie(5, 90);
    assert(HitReaction_CanHit(e, 2));
    Reel(e);
    assert(HitReaction_CanHit(e, 2));
    assert(!HitReaction_CanHit(e, 6));        // a rocket or a flame keeps the original rule
    e->id = ENEMY_TYRANT_1;
    assert(!HitReaction_CanHit(e, 2));        // and so does a boss
    e->id = ENEMY_ZOMBIE; e->health = -1;
    assert(!HitReaction_CanHit(e, 2));
}

static void TestHeadsOfOtherEnemies() {
    Entity* e = Zombie(6, 200);
    const struct { int id, head, body; } rigs[] = {{ENEMY_CERBERUS, 3, 1}, {ENEMY_HUNTER, 2, 1}, {ENEMY_CHIMERA, 3, 2}};
    for (const auto& r : rigs) {
        HitReaction_Reset();
        e->id = (unsigned char)r.id;
        short head = 20, body = 20; unsigned char flags = 0;
        HitReaction_Decide(e, 1, Shot(r.head, true), &head, &flags);
        HitReaction_Decide(e, 1, Shot(r.body, true), &body, &flags);
        assert(head == 32 && body == 20);
        assert(HitReaction_IsHeadJoint(e, r.head) && !HitReaction_IsHeadJoint(e, r.body));
    }
    e->id = ENEMY_TYRANT_1;
    assert(!HitReaction_IsHeadJoint(e, 2));
}

static void TestShotgunGraze() {
    const int expect[4] = {0, 27, 40, 53};
    for (int pellets = 1; pellets <= 3; ++pellets) {
        HitReaction_Reset();
        Entity* e = Zombie(7, 200);
        short damage = 53; unsigned char flags = 0;
        HitReaction_SetPellets(pellets);
        HitReaction_Decide(e, 2, Shot(1, true), &damage, &flags);
        assert(damage == expect[pellets]);
    }
}

static void TestZombiesHearShots() {
    for (int i = 0; i < 30; ++i) g_EnemiesList[i] = {};
    Entity* near1 = Zombie(8, 90); Entity* far1 = Zombie(9, 90); Entity* script = Zombie(10, 90);
    for (Entity* e : {near1, far1, script}) { e->status_flags = 1; e->state = 1; }
    far1->scaMatrixData.localMatrix.t[0] = 30000;
    script->behavior_flags = 0x80;
    HitReaction_Noise();
    assert(near1->is_moving & 1);
    assert(near1->player_pos_x == 1500);
    assert(!far1->is_moving && !script->is_moving);
}

int main() {
    TestKnifeStaggersThenThrowsDown();
    TestScriptedZombieIsNotThrown();
    TestHitsCountDuringAReaction();
    TestHeadsOfOtherEnemies();
    TestShotgunGraze();
    TestZombiesHearShots();
    g_playerEntity = {};

    TestZoneDamage();
    TestHeadshotStaggers();
    TestLegsBuildUpToADrop();
    TestShotgunBodyStaggers();
    TestOriginalOwnsLethalGrabbedAndOthers();
    TestFlinchPoseIsRestored();
    TestOneImpactSoundPerShot();
    TestKillHandsBodyToRagdoll();
    TestHeadShotNeedsTheHead();
    std::printf("hit_reaction_test: ok\n");
    return 0;
}
