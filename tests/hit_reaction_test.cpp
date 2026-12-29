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
    assert(damage == 10);                      // zone damage is zombies only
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

int main() {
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
