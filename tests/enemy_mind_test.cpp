// EnemyNav and EnemyMind: ways round furniture, sight stopped by walls, hearing,
// hunt -> last known place -> search -> calm, at most two attackers (one of a
// pack), a sound before an attack from outside the picture, the grace after a
// grab, and the classic view keeping the original AI.
// g++ -m32 -std=c++17 -O2 -ffunction-sections -fdata-sections -Isrc \
//   tests/enemy_mind_test.cpp -Wl,--gc-sections -o build/test-enemy-mind
#include "../src/game/EnemyNav.cpp"
#include "../src/game/EnemyMind.cpp"
#include <cassert>
#include <cstdio>

PlayerEntity g_playerEntity = {};
BioCardLayout g_BioCard = {};
Entity g_EnemiesList[30] = {};
Entity* ENTITY = NULL;
RDT* g_RdtPointer = NULL;

static bool s_modern = true, s_wall = false, s_scene = false, s_stairs = false;
static int s_sounds = 0;
bool ModernCamera_Active(void) { return s_modern; }
bool ModernCamera_Cutscene(void) { return s_scene; }
bool ModernCamera_GetView(float from[3], float to[3]) {      // over the player's shoulder, along +x
    const int* p = g_playerEntity.scaMatrixData.localMatrix.t;
    from[0] = p[0] - 2000.0f; from[1] = -3000; from[2] = (float)p[2];
    to[0] = p[0] + 2000.0f; to[1] = -2000; to[2] = (float)p[2];
    return true;
}
float Room3D_Raycast(const float[3], const float[3], float limit, int) { return s_wall ? 10.0f : limit + 1; }
unsigned char check_line_of_sight(VECTOR*) { return s_wall; }
bool RoomCluster_EntityInstalled(void) { return false; }
bool RoomCluster_OtherFloor(int a, int b, int most) { return std::abs(a - b) > most; }
bool RoomCluster_OnStairs(void) { return s_stairs; }
bool RoomCluster_OnTheWay(void) { return false; }
bool RoomCluster_PlayerAway(void) { return false; }
void Snd_em(unsigned char) { ++s_sounds; }
BOOL plat_is_debugger_present() { return FALSE; }
void plat_debug_output(const char*) {}
DWORD plat_env_get(const char*, char*, DWORD) { return 0; }

static const EnemySenses kSenses = {12000, 800, 1200, {4, 10}, 30, 200};
static short s_sca[8] = {0, 0, 0, 0, 0, 422, 0, 0};

static void Player(int x, int z, int angle = 0) {
    int* t = g_playerEntity.scaMatrixData.localMatrix.t;
    t[0] = x; t[1] = 0; t[2] = z;
    g_playerEntity.directionAngle = (short)angle;
    g_playerEntity.action_behavior = 0;
    g_playerEntity.isBeingAttackedFlag = 0;
}

static Entity* Put(int slot, int id, int x, int z, int angle) {
    Entity* e = &g_EnemiesList[slot];
    *e = {};
    e->id = (unsigned char)id; e->status_flags = 1; e->health = 50; e->state = 1;
    e->Sca_info = (unsigned int)(uintptr_t)s_sca;
    e->scaMatrixData.localMatrix.t[0] = x; e->scaMatrixData.localMatrix.t[2] = z;
    e->angle = (short)angle;
    return e;
}

static void Fresh() {
    for (Entity& e : g_EnemiesList) e = {};
    s_modern = true; s_wall = s_scene = s_stairs = false; s_sounds = 0;
    EnemyMind_Reset();
    Player(10000, 10000);
    for (int i = 0; i < 60; ++i) EnemyMind_Tick();      // past the grace of an earlier test
}

static EnemyMind* Think(int slot, int ticks = 1) {
    EnemyMind* m = NULL;
    while (ticks-- > 0) {
        EnemyMind_Tick();
        ENTITY = &g_EnemiesList[slot];
        m = EnemyMind_Of();
        if (m) EnemyMind_Sense(m, kSenses);
    }
    return m;
}

// A room 6000 x 6000 with a table from the left wall to x 4400 across its middle.
static bool Table(void*, int x, int z) {
    return x < 200 || z < 200 || x > 5800 || z > 5800 || (x < 4400 && z > 2600 && z < 3400);
}

static void TestNav() {
    EnemyNav nav;
    nav.Build(0, 0, 6000, 6000, Table, NULL);
    assert(nav.Straight(1000, 1000, 5000, 1000) && !nav.Straight(1000, 1000, 1000, 5000));
    float at[2] = {1000, 1000}, walked = 0, first = 0, left = 0;
    for (int step = 0; std::hypot(at[0] - 1000, at[1] - 5000) > 150; ++step) {
        assert(step < 200);
        float next[2];
        assert(nav.Way(at[0], at[1], 1000, 5000, NULL, 0, next, &left));
        if (step == 0) first = left;
        const float dx = next[0] - at[0], dz = next[1] - at[1], d = std::hypot(dx, dz), move = std::min(d, 100.0f);
        assert(d > 0);
        at[0] += dx / d * move; at[1] += dz / d * move; walked += move;
        assert(nav.Free(at[0], at[1]));                 // never through the table
    }
    assert(walked > 7500 && walked < 9500 && first > 7000);
    // A closed-off goal: no way, and the point leads to the nearest place there is.
    float next[2];
    assert(!nav.Way(1000, 1000, 1000, 3000, NULL, 0, next, &left) || !nav.Free(1000, 3000));
    float out[2];
    assert(nav.Nearest(1000, 3000, 1000, out) && nav.Free(out[0], out[1]) && !nav.Nearest(1000, 3000, 100, out));
    // Another body in the middle of the floor is gone round.
    const EnemyNavCrowd body = {3000, 1300};
    assert(nav.Way(1000, 1300, 5000, 1300, &body, 1, next, &left));
    assert(std::fabs(next[1] - 1300) > 150 || next[0] < 2600);
}

static void TestSight() {
    Fresh();
    Put(0, ENEMY_ZOMBIE, 4000, 10000, 0);               // looks along +x at the player
    s_wall = true;
    EnemyMind* m = Think(0, 60);
    assert(m && !m->sees && m->state == EnemyMind::Calm);   // the wall hides the player
    s_wall = false;
    m = Think(0, 5);
    assert(m->sees && m->state == EnemyMind::Notice);       // first it notices...
    m = Think(0, 30);
    assert(m->state == EnemyMind::Hunt);                    // ...then it hunts
    Fresh();
    Put(0, ENEMY_ZOMBIE, 4000, 10000, 2048);            // its back to the player
    m = Think(0, 60);
    assert(!m->sees && m->state == EnemyMind::Calm);
}

static void TestHearing() {
    Fresh();
    Put(0, ENEMY_ZOMBIE, 4000, 10000, 2048);
    Think(0);
    EnemyMind_Noise(5000);                              // too far away
    assert(Think(0)->state == EnemyMind::Calm);
    EnemyMind_Noise(9000);
    EnemyMind* m = Think(0);
    assert(m->state == EnemyMind::Notice && m->known[0] == 10000);
    // A noise while it is busy with an original motion is heard right after, an old one is not.
    for (int busy : {20, 90}) {
        Fresh();
        Put(0, ENEMY_ZOMBIE, 4000, 10000, 2048);
        Think(0);
        EnemyMind_Noise(9000);
        for (int i = 0; i < busy; ++i) EnemyMind_Tick();
        assert((Think(0)->state == EnemyMind::Notice) == (busy == 20));
    }
    // Running is heard, walking is not.
    Fresh();
    Put(0, ENEMY_ZOMBIE, 6000, 10000, 2048);
    for (int i = 0; i < 20; ++i) { Player(10000, 10000 + 60 * i); m = Think(0); }
    assert(m->state == EnemyMind::Calm);
    for (int i = 0; i < 20; ++i) { Player(10000, 11200 + 120 * i); g_playerEntity.action_behavior = 0x0d; m = Think(0); }
    assert(m->state != EnemyMind::Calm);
}

static void TestLoseAndCalm() {
    Fresh();
    Entity* e = Put(0, ENEMY_ZOMBIE, 6000, 10000, 0);
    EnemyMind* m = Think(0, 40);
    assert(m->state == EnemyMind::Hunt);
    s_wall = true;
    Player(10000, 16000);                               // slips away behind a wall
    m = Think(0, 100);
    assert(m->state == EnemyMind::Hunt);                // still walks to where it believes the player is
    const float x = m->known[0], z = m->known[1];
    Player(18000, 18000);
    m = Think(0, 20);
    assert(m->known[0] == x && m->known[1] == z);       // it does not know the new place
    e->scaMatrixData.localMatrix.t[0] = (int)x; e->scaMatrixData.localMatrix.t[2] = (int)z;
    m = Think(0, 2);
    assert(m->state == EnemyMind::Search);
    float out[2];
    int looked = 0;
    while (EnemyMind_SearchGoal(m, out)) ++looked;
    assert(looked == 4);
    m = Think(0, 205);
    assert(m->state == EnemyMind::Calm);
    e->health -= 10;                                    // a wound tells it
    assert(Think(0)->state == EnemyMind::Hunt);
}

// The player stands where no way leads; a wall stops the body short of the nearest
// place. It does not run on against the wall: it looks around where it is.
static void TestWayEnds() {
    Fresh();
    Entity* e = Put(0, ENEMY_CERBERUS, 6000, 10000, 0);
    EnemyMind* m = Think(0, 40);
    assert(m->state == EnemyMind::Hunt);
    s_wall = true;
    m = Think(0, kSenses.remember + 2);                  // out of sight, and no guess any more
    auto blocked = [&] { ENTITY = e; m->reaches = false; m->planTick = EnemyMind_Now(); m->next[0] = 6435; m->next[1] = 10000; };
    m->known[0] = 10000; m->known[1] = 16000;
    for (int i = 0; i < 3; ++i) { e->scaMatrixData.localMatrix.t[0] += 100; blocked(); m = Think(0); }
    assert(!EnemyMind_WayEnds(m) && m->state == EnemyMind::Hunt);      // still on its way
    for (int i = 0; i < 16 && m->state == EnemyMind::Hunt; ++i) { blocked(); m = Think(0); }
    assert(m->state == EnemyMind::Search);
    float out[2];
    assert(EnemyMind_SearchGoal(m, out));
    m->reaches = true;
    assert(!EnemyMind_WayEnds(m));
}

static int Attackers(int count) {
    for (int t = 0; t < 40; ++t) {
        EnemyMind_Tick();
        for (int i = 0; i < count; ++i) { ENTITY = &g_EnemiesList[i]; EnemyMind_Sense(EnemyMind_Of(), kSenses); }
    }
    EnemyMind_Tick();
    int n = 0;
    for (int i = 0; i < count; ++i) { ENTITY = &g_EnemiesList[i]; n += EnemyMind_Of()->attacker; }
    return n;
}

static void TestTurns() {
    Fresh();
    for (int i = 0; i < 6; ++i) Put(i, ENEMY_ZOMBIE, 6000 + 200 * i, 9000 + 400 * i, 0);
    assert(Attackers(6) == 2);
    Fresh();
    for (int i = 0; i < 3; ++i) Put(i, ENEMY_CERBERUS, 6000, 9000 + 800 * i, 0);
    assert(Attackers(3) == 1);                          // a pack sends one
    ENTITY = NULL;
    for (int i = 0; i < 3; ++i) { ENTITY = &g_EnemiesList[i]; if (EnemyMind_Of()->attacker) break; }
    EnemyMind* m = EnemyMind_Of();
    m->restTick = EnemyMind_Now() + 50;                 // it has bitten: another one's turn
    assert(Attackers(3) == 1 && !m->attacker);
}

static void TestFair() {
    // Kinds with the original's decisions: two at a time, whatever their number.
    Fresh();
    for (int i = 0; i < 4; ++i) Put(i, ENEMY_CROW, 12000, 9400 + 400 * i, 2048);
    int struck = 0;
    for (int i = 0; i < 4; ++i) { ENTITY = &g_EnemiesList[i]; struck += EnemyMind_AllowStrike(0); }
    assert(struck == 2 && s_sounds == 0);
    for (int i = 0; i < 45; ++i) EnemyMind_Tick();
    ENTITY = &g_EnemiesList[3];
    assert(EnemyMind_AllowStrike(0));                   // the first two are done
    // From behind the camera: a sound first, the attack only when it could be heard.
    Fresh();
    Put(0, ENEMY_CROW, 6000, 10000, 0);
    ENTITY = &g_EnemiesList[0];
    assert(!EnemyMind_AllowStrike(0) && s_sounds == 1);
    for (int i = 0; i < 10; ++i) EnemyMind_Tick();
    assert(!EnemyMind_AllowStrike(0) && s_sounds == 1);
    for (int i = 0; i < 10; ++i) EnemyMind_Tick();
    assert(EnemyMind_AllowStrike(0) && s_sounds == 1);
    // The same for the kinds with their own turns.
    Fresh();
    Put(0, ENEMY_ZOMBIE, 6000, 10000, 0);
    assert(Attackers(1) == 1);
    ENTITY = &g_EnemiesList[0];
    EnemyMind* m = EnemyMind_Of();
    assert(!EnemyMind_MayStrike(m, 0) && s_sounds == 1);
    for (int i = 0; i < 20; ++i) EnemyMind_Tick();
    assert(EnemyMind_MayStrike(m, 0));
    // Nobody while the player is held, nor right after.
    g_playerEntity.isBeingAttackedFlag = 1;
    EnemyMind_Tick();
    assert(!EnemyMind_MayStrike(m, 0) && !EnemyMind_AllowStrike(0));
    g_playerEntity.isBeingAttackedFlag = 0;
    for (int i = 0; i < 30; ++i) EnemyMind_Tick();
    assert(!EnemyMind_PlayerFree());
    for (int i = 0; i < 30; ++i) EnemyMind_Tick();
    assert(EnemyMind_PlayerFree());
}

static void TestKeepOut() {
    Fresh();
    Put(0, 3, 13000, 10000, 2048); Put(1, 3, 13900, 10000, 2048);
    float away[2];
    ENTITY = &g_EnemiesList[0];
    assert(EnemyMind_KeepOut(1700, away) == EnemyRoomMine);         // nearer to the player: its way
    ENTITY = &g_EnemiesList[1];
    assert(EnemyMind_KeepOut(1700, away) == EnemyRoomTheirs && away[0] > 15000);
    for (int i = 0; i < 60; ++i) EnemyMind_KeepOut(1700, away);
    const int gap = g_EnemiesList[1].scaMatrixData.localMatrix.t[0] - g_EnemiesList[0].scaMatrixData.localMatrix.t[0];
    assert(gap >= 1690 && gap <= 1741);
    g_EnemiesList[0].health = -1;                                   // a body on the floor is no obstacle
    g_EnemiesList[1].scaMatrixData.localMatrix.t[0] = 13500;
    assert(EnemyMind_KeepOut(1700, away) == EnemyRoomClear);
}

// Neighbours are never alike: each has its own pace.
static void TestNatures() {
    for (int seed = 0; seed < 50; ++seed) {
        Fresh();
        g_RandSeed = seed;
        float nature[4];
        for (int i = 0; i < 4; ++i) { ENTITY = Put(i, ENEMY_ZOMBIE, 4000 + 2000 * i, 10000, 0); nature[i] = EnemyMind_Of()->nature; }
        for (int i = 0; i < 4; ++i) for (int k = 0; k < i; ++k) assert(std::fabs(nature[i] - nature[k]) > 0.1f);
    }
}

static void TestHoleTaken() {
    Fresh();
    Entity* first = Put(0, ENEMY_WASP, 13000, 10000, 0);
    ENTITY = Put(1, ENEMY_WASP, 13000, 10000, 0);
    first->action_behavior = 0;
    assert(!EnemyMind_HoleTaken(6, 500));                            // both inside: the way is free
    first->action_behavior = 6;
    assert(EnemyMind_HoleTaken(6, 500));
    first->scaMatrixData.localMatrix.t[2] += 600;                    // it is out
    assert(!EnemyMind_HoleTaken(6, 500));
}

static void TestDrift() {
    Fresh();
    Entity* a = Put(0, ENEMY_NEPTUNE, 13000, 10000, 2048);
    Entity* b = Put(1, ENEMY_NEPTUNE, 13000, 10000, 2048);           // one inside the other
    for (int i = 0; i < 40; ++i) for (Entity* e : {a, b}) { ENTITY = e; EnemyMind_Drift(900); }
    const int gap = std::abs(a->scaMatrixData.localMatrix.t[0] - b->scaMatrixData.localMatrix.t[0]);
    assert(gap >= 880 && gap <= 941);
    b->scaMatrixData.localMatrix.t[0] = 11200; a->scaMatrixData.localMatrix.t[0] = 11100;      // the player at 10000
    g_playerEntity.isBeingAttackedFlag = 1;                           // the one that holds the player stays
    ENTITY = a; EnemyMind_Drift(900);
    assert(a->scaMatrixData.localMatrix.t[0] == 11100);
    ENTITY = b; EnemyMind_Drift(900);                                 // the other makes room
    assert(b->scaMatrixData.localMatrix.t[0] > 11200);
    g_playerEntity.isBeingAttackedFlag = 0;
}

static void TestAim() {
    Fresh();
    Put(0, 3, 14000, 10000, 2048);
    ENTITY = &g_EnemiesList[0];
    assert(!EnemyMind_AimedAt());
    g_playerEntity.action_behavior = 0x13;
    assert(EnemyMind_AimedAt() && EnemyMind_PlayerFacing() == 0);
    g_playerEntity.directionAngle = 300;
    assert(!EnemyMind_AimedAt() && EnemyMind_PlayerFacing() == -300);
}

static void TestClassic() {
    Fresh();
    Put(0, ENEMY_ZOMBIE, 6000, 10000, 0);
    ENTITY = &g_EnemiesList[0];
    s_scene = true; assert(EnemyMind_Of() == NULL && EnemyMind_AllowStrike(0) && s_sounds == 0);
    s_scene = false; s_stairs = true; assert(EnemyMind_Of() == NULL);
    s_stairs = false; assert(EnemyMind_Of() != NULL);
    s_modern = false; assert(EnemyMind_Of() == NULL && EnemyMind_AllowStrike(0) && !EnemyMind_Steer(64));
}

int main() {
    TestNav(); TestSight(); TestHearing(); TestLoseAndCalm(); TestTurns(); TestFair(); TestKeepOut(); TestDrift(); TestHoleTaken(); TestNatures(); TestAim(); TestClassic();
    puts("enemy mind ok");
}
