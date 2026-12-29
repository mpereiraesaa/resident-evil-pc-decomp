// ModernFxEffects: which original effect billboards ModernFx draws, events
// that replace a whole blast, trails, inheritance through spawns and clones.
// g++ -m32 -std=c++17 -O2 -ffunction-sections -fdata-sections -Isrc \
//   tests/modern_fx_effects_test.cpp -Wl,--gc-sections -o build/test-modern-fx-effects
#include "../src/game/ModernFx.cpp"
#include "../src/game/ModernFxEffects.cpp"
#include "../src/game/ModernSfx.cpp"
#include "../src/game/ModernReticle.cpp"
Entity* ENTITY = nullptr;
#include <cassert>
#include <chrono>
#include <thread>
#include <cstdio>

PlayerEntity g_playerEntity = {};
BioCardLayout g_BioCard = {};
Effect g_effectPool[MAX_EFFECTS] = {};
float Room3D_Raycast(const float[3], const float[3], float maxDistance, int) { return maxDistance + 1; }
BOOL plat_is_debugger_present() { return TRUE; }
void plat_debug_output(const char*) {}
DWORD plat_env_get(const char*, char*, DWORD) { return 0; }
static int s_sfxPlays = 0;
void PortSfx_Play(const short*, unsigned int, int, float, float) { ++s_sfxPlays; }

static int Spawned() { return ModernFx::GetStats().spawned; }

// Spawn `type`/`group` into `slot` as Effect_CreateBillboard does.
static void Spawn(int slot, unsigned char type, unsigned char group) {
    g_effectPool[slot].effectType = type;
    g_effectPool[slot].depthGroup = group;
    ModernFxEffects_OnSpawn(slot, type, group);
}

// One update of `slot` at a fixed spot; returns the particles it emitted.
static int Draw(int slot, bool running = true) {
    int before = Spawned();
    bool owned = ModernFxEffects_Draw(slot, 1000, -1500, 4000, true, running);
    assert(owned == ModernFxEffects_Owns(slot));
    return Spawned() - before;
}

static void TestWeaponTypesAreReplaced() {
    ModernFx::ClearAll();
    const unsigned char replaced[][2] = {{0x00, 0}, {0x05, 9}, {0x0B, 9}, {0x11, 1}, {0x09, 11},
                                         {0x09, 13}, {0x0C, 0}, {0x0E, 3}, {0x0E, 0}, {0x08, 2}, {0x08, 7}};
    for (auto& t : replaced) { Spawn(1, t[0], t[1]); assert(ModernFxEffects_Owns(1)); }
    // Glass and other type-8 art, and unknown room sprites, keep their sprite.
    const unsigned char kept[][2] = {{0x08, 0}, {0x08, 4}, {0x03, 0}, {0x20, 0}};
    for (auto& t : kept) { Spawn(1, t[0], t[1]); assert(!ModernFxEffects_Owns(1)); assert(Draw(1) == 0); }
}

static void TestRoomSpriteTable() {
    g_stageId = 0; g_roomId = 0x01;            // ROOM1010
    Spawn(2, 0x20, 0);
    assert(ModernFxEffects_Owns(2));
    assert(Draw(2) > 0 && Draw(2) > 0);        // a fire keeps burning every update
    g_roomId = 0x02;
    Spawn(2, 0x20, 0);
    assert(!ModernFxEffects_Owns(2));
}

static void TestOneShotsEmitOnce() {
    ModernFx::ClearAll();
    Spawn(3, 0x09, 11);                        // barrel smoke
    assert(Draw(3) > 0);
    assert(Draw(3) == 0);
    Spawn(3, 0x05, 9);                         // muzzle flash: the slot is reused
    assert(Draw(3) > 0);
    assert(Draw(3) == 0);
}

static void TestPausedSlotsStayHidden() {
    Spawn(4, 0x0C, 0);
    assert(Draw(4, false) == 0);
    assert(ModernFxEffects_Owns(4));
}

static void TestEventHidesItsBillboards() {
    ModernFx::ClearAll();
    int before = Spawned();
    ModernFxEffects_BeginEvent(kFxEventRocket, 1000, -1500, 4000);
    assert(Spawned() > before);                // the modern blast
    Spawn(5, 0x0E, 3);                         // the original blast billboards
    Spawn(6, 0x09, 13);
    Spawn(7, 0x0E, 0);                         // fire a flame round leaves behind
    ModernFxEffects_EndEvent();
    assert(ModernFxEffects_Owns(5) && Draw(5) == 0);
    assert(ModernFxEffects_Owns(6) && Draw(6) == 0);
    assert(Draw(7) > 0);
    Spawn(5, 0x0E, 3);                         // outside an event: an ember burst
    assert(Draw(5) > 0);
}

static void TestHiddenParentHidesChildren() {
    ModernFxEffects_BeginEvent(kFxEventExplosiveRound, 0, -500, 3000);
    Spawn(8, 0x09, 13);
    ModernFxEffects_EndEvent();
    ModernFxEffects_SetUpdating(8);            // the hidden smoke column spawns more
    Spawn(9, 0x09, 0);
    ModernFxEffects_SetUpdating(-1);
    assert(ModernFxEffects_Owns(9) && Draw(9) == 0);
}

static void TestTrailsAndProjectiles() {
    ModernFx::ClearAll();
    Spawn(10, 0x08, 2);                        // fired by the player: the rocket
    assert(Draw(10) == 1 && Draw(10) == 1);    // one glow per update while it flies
    Spawn(11, 0x0B, 9);                        // the launcher effect drives the flight
    ModernFxEffects_SetUpdating(11);
    Spawn(12, 0x08, 2);                        // ... and drops the trail
    Spawn(13, 0x08, 1);                        // grenade trail
    ModernFxEffects_SetUpdating(-1);
    assert(Draw(12) >= 3 && Draw(12) == 0);    // a smoke puff, once
    assert(Draw(13) >= 3);
}

static void TestCloneDrawsLikeSource() {
    Spawn(14, 0x0C, 0);
    Spawn(15, 0x08, 0);
    ModernFxEffects_OnClone(15, 14);
    assert(ModernFxEffects_Owns(15) && Draw(15) > 0);
    Spawn(16, 0x03, 0);
    ModernFxEffects_OnClone(15, 16);
    assert(!ModernFxEffects_Owns(15));
}

static void TestBiteSpurtsAreRateLimited() {
    ModernFx::ClearAll();
    Spawn(17, 0x00, 0);
    Spawn(18, 0x00, 0);
    assert(Draw(17) > 0);
    assert(Draw(18) == 0);                     // same instant: one spurt, not a shower
}

static int PendingSounds(ModernSfx::Sound which) {
    int n = 0;
    for (auto& e : ModernSfx::s_pending) n += e.alive && e.s == which;
    return n;
}

// A pistol throws its case on the fire frame, once; the shotgun keeps its
// hull for the pump; revolvers and launchers keep theirs.
static void TestCasingsEject() {
    static JointStruct joints[15] = {};
    g_playerEntity.jointsStructs = joints;
    g_playerEntity.jointCount = 15;
    joints[14].world.t[0] = 1000; joints[14].world.t[1] = -1300; joints[14].world.t[2] = 4000;
    auto count = [](int flag) { int n = 0; for (auto& q : ModernFx::s_parts) n += q.alive && (q.flags & flag); return n; };
    const struct { unsigned int weapon; int casings; } cases[] = {{2, 1}, {3, 0}, {4, 0}, {5, 0}, {7, 0}, {0x6f, 1}};
    for (auto& c : cases) {
        std::this_thread::sleep_for(std::chrono::milliseconds(50));
        ModernFx::ClearAll();
        g_playerEntity.equippedWeaponId = c.weapon;
        ModernFxEffects_PlayerFired();
        ModernFxEffects_PlayerFired();          // the fire frame held for a second tick
        assert(count(ModernFx::kRest) == c.casings);
    }
    // muzzle flashes no longer throw anything
    ModernFx::ClearAll();
    g_playerEntity.equippedWeaponId = 2;
    Spawn(2, 0x05, 9);
    Draw(2);
    assert(count(ModernFx::kRest) == 0);
    // the shotgun's hull leaves on the pump, once however long the frame holds
    ModernFx::ClearAll();
    g_playerEntity.equippedWeaponId = 3;
    ModernFxEffects_ShotgunPump();
    ModernFxEffects_ShotgunPump();
    assert(count(ModernFx::kShell) == 1);
    g_playerEntity.equippedWeaponId = 2;                 // a pistol never pumps a hull out
    std::this_thread::sleep_for(std::chrono::milliseconds(350));
    ModernFxEffects_ShotgunPump();
    assert(count(ModernFx::kRest) == 1);
    g_playerEntity.jointsStructs = nullptr;
    g_playerEntity.jointCount = 0;
}

static void TestExplosionsQueueDebris() {
    ModernSfx::Clear();
    ModernFxEffects_BeginEvent(kFxEventRocket, 0, -1000, 3000);
    ModernFxEffects_EndEvent();
    assert(PendingSounds(ModernSfx::kDebris) == 1);
    ModernFxEffects_BeginEvent(kFxEventFlameRound, 0, -1000, 3000);
    ModernFxEffects_EndEvent();
    assert(PendingSounds(ModernSfx::kDebris) == 1);   // fire rounds burn quietly
    ModernSfx::Clear();
}

int main() {
    TestWeaponTypesAreReplaced();
    TestRoomSpriteTable();
    TestOneShotsEmitOnce();
    TestPausedSlotsStayHidden();
    TestEventHidesItsBillboards();
    TestHiddenParentHidesChildren();
    TestTrailsAndProjectiles();
    TestCloneDrawsLikeSource();
    TestBiteSpurtsAreRateLimited();
    TestCasingsEject();
    TestExplosionsQueueDebris();
    std::printf("modern_fx_effects_test: ok\n");
    return 0;
}
