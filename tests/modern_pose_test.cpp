// ModernPose: a killed zombie follows its death animation, gives to the shot
// with its feet planted, stays off walls and on the steps, keeps its bones and
// comes to rest, with one body-fall sound; the game's matrices come back after
// every draw; animation snaps crossfade in the actor's own frame.
// g++ -m32 -std=c++17 -O2 -ffunction-sections -fdata-sections -Isrc \
//   tests/modern_pose_test.cpp -Wl,--gc-sections -o build/test-modern-pose
#include "../src/game/ModernPose.cpp"
#include <cassert>
#include <cstdio>
#include <vector>
#include <string>
#include <unistd.h>

PlayerEntity g_playerEntity = {};
BioCardLayout g_BioCard = {};
Entity g_EnemiesList[30] = {};
static float s_stepZ = 1e9f;
static float s_wallX = 1e9f;           // a wall across x, seen from below it
float Room3D_Raycast(const float o[3], const float d[3], float maxDistance, int) {
    if (d[1] > 0.9f && s_stepZ < 1e8f) {      // a floor with a step down beyond z
        const float drop = (o[2] > s_stepZ ? 200.0f : 0.0f) - o[1];
        return drop > 0 && drop < maxDistance ? drop : maxDistance + 1;
    }
    const float t = d[0] > 0.01f ? (s_wallX - o[0]) / d[0] : 1e9f;
    return t > 0 && t < maxDistance ? t : maxDistance + 1;
}
static bool s_modern = false;
bool ModernCamera_Active() { return s_modern; }
bool ModernCamera_Cutscene() { return false; }
BOOL plat_is_debugger_present() { return TRUE; }
void plat_debug_output(const char*) {}
DWORD plat_env_get(const char*, char*, DWORD) { return 0; }

static double s_now = 10;
double ModernFx::Clock() { return s_now; }
void ModernFx::SetBodyLocator(bool (*)(Entity*, float[3])) {}
static std::vector<int> s_sounds;
void ModernSfx::Play(Sound s, const float*, float, float) { s_sounds.push_back((int)s); }

// A 15-joint zombie standing on the floor (y = 0, Y down).
static JointStruct s_joints[15];
static unsigned char s_anim[256];
static const int kParent[15] = {-1, 0, 1, 1, 3, 4, 1, 6, 7, 0, 9, 10, 0, 12, 13};
static const float kPos[15][3] = {
    {0, -900, 0}, {0, -1100, 0}, {0, -1500, 0}, {-250, -1400, 0}, {-250, -1100, 0}, {-250, -800, 0},
    {250, -1400, 0}, {250, -1100, 0}, {250, -800, 0}, {-120, -900, 0}, {-120, -480, 0}, {-120, -80, 0},
    {120, -900, 0}, {120, -480, 0}, {120, -80, 0}};

static void BuildAnimHeader() {
    // [u16 offset to the joint table] ... table: per joint {u8 count, pad, u16 list offset}
    std::memset(s_anim, 0, sizeof s_anim);
    *(unsigned short*)s_anim = 4;
    unsigned char* base = s_anim + 4;
    int list = 15 * 4;
    for (int j = 0; j < 15; ++j) {
        int count = 0;
        *(unsigned short*)(base + 2 + j * 4) = (unsigned short)list;
        for (int c = 0; c < 15; ++c) if (kParent[c] == j) base[list + count++] = (unsigned char)c;
        base[j * 4] = (unsigned char)count;
        list += count;
    }
}

static void StandPose(Entity* e, float dx = 0) {
    for (int j = 0; j < 15; ++j) {
        MATRIX& m = s_joints[j].world;
        std::memset(&m, 0, sizeof m);
        m.m[0][0] = m.m[1][1] = m.m[2][2] = 4096;
        m.t[0] = (int)(kPos[j][0] + dx); m.t[1] = (int)kPos[j][1]; m.t[2] = (int)kPos[j][2];
    }
    MATRIX& root = e->scaMatrixData.localMatrix;
    std::memset(&root, 0, sizeof root);
    root.m[0][0] = root.m[1][1] = root.m[2][2] = 4096;
    root.t[0] = (int)dx;
}

static Entity* Zombie(short health) {
    Entity* e = &g_EnemiesList[0];
    *e = {};
    e->id = ENEMY_ZOMBIE;
    e->health = health;
    e->jointCount = 15;
    e->jointsStructs = s_joints;
    e->animHeader = (unsigned int)(uintptr_t)s_anim;
    StandPose(e);
    return e;
}

static float Dist(const MATRIX& a, const MATRIX& b) {
    const float dx = (float)a.t[0] - b.t[0], dy = (float)a.t[1] - b.t[1], dz = (float)a.t[2] - b.t[2];
    return std::sqrt(dx * dx + dy * dy + dz * dz);
}

// One drawn frame: push, read what is displayed, pop.
static MATRIX s_shown[15];
static void Draw(Entity* e, double dt = 1.0 / 60) {
    s_now += dt;
    ModernPose_Push(e);
    for (int j = 0; j < 15; ++j) s_shown[j] = s_joints[j].world;
    ModernPose_Pop(e);
}

// The game's death animation: standing at w = 0, flat on its back along +z at
// w = 1, pivoting on the feet.
static void DeathPose(float w) {
    const float a = w * 1.5707963f, c = std::cos(a), s = std::sin(a);
    for (int j = 0; j < 15; ++j) {
        MATRIX& m = s_joints[j].world;
        std::memset(&m, 0, sizeof m);
        m.m[0][0] = 4096;
        m.m[1][1] = m.m[2][2] = (short)std::lrint(4096 * c);
        m.m[2][1] = (short)std::lrint(-4096 * s); m.m[1][2] = (short)std::lrint(4096 * s);
        m.t[0] = (int)kPos[j][0];
        m.t[1] = (int)std::lrint(kPos[j][1] * c - 100 * s);
        m.t[2] = (int)std::lrint(-kPos[j][1] * s);
    }
}

// Kills it with a round to the chest and draws the fall. Returns the most the
// chest was pushed off the animation along the round in the first third.
static float Kill(Entity* e, float power, const float dir[3], float* feetSlid) {
    const float point[3] = {0, -1100, 0};
    e->health = 100;
    DeathPose(0);
    Draw(e);
    assert(!ModernPose_Ragdolled(e));
    e->health = -1;
    ModernPose_Kill(e, 1, point, dir, power);
    Draw(e);
    assert(ModernPose_Ragdolled(e));
    float push = 0;
    *feetSlid = 0;
    for (int i = 1; i <= 300; ++i) {          // the animation takes 1 s, then 4 s to rest
        DeathPose(std::fmin(1.0f, i / 60.0f));
        Draw(e);
        if (i < 20) {
            push = std::fmax(push, (s_shown[1].t[0] - s_joints[1].world.t[0]) * dir[0] + (s_shown[1].t[2] - s_joints[1].world.t[2]) * dir[2]);
            for (int foot : {11, 14}) *feetSlid = std::fmax(*feetSlid, Dist(s_shown[foot], s_joints[foot].world));
        }
    }
    return push;
}

static void TestDeathFollowsItsAnimation() {
    BuildAnimHeader();
    const float back[3] = {0, 0, 1}, side[3] = {1, 0, 0};
    float slid, lay[2] = {};
    ModernPose_Reset();
    s_sounds.clear();
    Entity* e = Zombie(100);
    const float weak = Kill(e, 0.5f, back, &slid);
    ModernPose_Reset();
    s_sounds.clear();
    const float strong = Kill(e, 2.6f, back, &slid);
    // the round shows in the body, a stronger one more, and the feet stay planted
    assert(strong > 40 && strong < 400 && strong > weak * 1.5f);
    assert(slid < 60);
    // it lies where the animation put it: flat, on the floor, about the same place
    float top = 1e9f, away = 0;
    for (int j = 0; j < 15; ++j) {
        top = std::fmin(top, (float)s_shown[j].t[1]);
        assert(s_shown[j].t[1] <= 0);
        away = std::fmax(away, std::fabs((float)s_shown[j].t[1] - s_joints[j].world.t[1]));
    }
    assert(top > -420 && away < 120);
    assert(Dist(s_shown[0], s_joints[0].world) < 500);
    // bones kept their lengths
    for (int j = 1; j < 15; ++j) {
        const float rest = std::sqrt((kPos[j][0] - kPos[kParent[j]][0]) * (kPos[j][0] - kPos[kParent[j]][0]) +
                                     (kPos[j][1] - kPos[kParent[j]][1]) * (kPos[j][1] - kPos[kParent[j]][1]));
        assert(std::fabs(Dist(s_shown[j], s_shown[kParent[j]]) - rest) < 0.12f * rest + 5);
    }
    // rotations stay rotations
    for (int j = 0; j < 15; ++j)
        for (int c = 0; c < 3; ++c) {
            const float l = std::sqrt((float)s_shown[j].m[0][c] * s_shown[j].m[0][c] + (float)s_shown[j].m[1][c] * s_shown[j].m[1][c] +
                                      (float)s_shown[j].m[2][c] * s_shown[j].m[2][c]);
            assert(std::fabs(l - 4096) < 40);
        }
    int falls = 0;
    for (int s : s_sounds) falls += s == ModernSfx::kBodyFall;
    assert(falls == 1);
    // at rest: it no longer moves
    MATRIX before[15];
    std::memcpy(before, s_shown, sizeof before);
    for (int i = 0; i < 30; ++i) Draw(e);
    for (int j = 0; j < 15; ++j) assert(Dist(before[j], s_shown[j]) < 1.0f);
    float centre[3];
    assert(ModernPose_BodyCentre(e, centre) && std::fabs(centre[2] - s_shown[0].t[2]) < 1);
    // moved to a joined room's frame: the body goes along
    for (int j = 0; j < 15; ++j) { before[j] = s_shown[j]; s_joints[j].world.t[0] += 9000; }
    e->scaMatrixData.localMatrix.t[0] += 9000;
    Draw(e);
    for (int j = 0; j < 15; ++j) assert(std::abs(s_shown[j].t[0] - before[j].t[0] - 9000) <= 2);
    // a living actor in the slot ends the corpse
    e->health = 50;
    Draw(e);
    assert(!ModernPose_Ragdolled(e));
    // no two fall the same way
    for (int k = 0; k < 2; ++k) {
        ModernPose_Reset();
        e = Zombie(100);
        s_now += 0.37;
        Kill(e, 1, back, &slid);
        lay[k] = (float)s_shown[2].t[0] - s_shown[0].t[0];
    }
    assert(std::fabs(lay[0] - lay[1]) > 20);
    // a wall beside it: nothing ends inside
    s_wallX = 350;
    ModernPose_Reset();
    e = Zombie(100);
    Kill(e, 2.6f, side, &slid);
    for (int j = 0; j < 15; ++j) assert(s_shown[j].t[0] <= 352);
    s_wallX = 1e9f;
    // over a step: the head lies on the lower one, the legs stay on the upper
    s_stepZ = 1000;
    ModernPose_Reset();
    e = Zombie(100);
    Kill(e, 1, back, &slid);
    assert(s_shown[2].t[1] > 0 && s_shown[2].t[1] <= 200 && s_shown[11].t[1] <= 0);
    s_stepZ = 1e9f;
}

static void TestNoRagdollForOthers() {
    ModernPose_Reset();
    Entity* e = Zombie(100);
    e->id = ENEMY_HUNTER;
    Draw(e);
    e->health = -1;
    Draw(e);
    assert(!ModernPose_Ragdolled(e));
}

static void Turn(int joint, float degrees) {
    const float a = degrees * 3.14159265f / 180;
    MATRIX& m = s_joints[joint].world;
    m.m[0][0] = (short)std::lrint(4096 * std::cos(a)); m.m[0][2] = (short)std::lrint(4096 * std::sin(a));
    m.m[2][0] = (short)std::lrint(-4096 * std::sin(a)); m.m[2][2] = (short)std::lrint(4096 * std::cos(a));
    m.m[1][1] = 4096; m.m[0][1] = m.m[1][0] = m.m[1][2] = m.m[2][1] = 0;
}

static float ShownAngle(int joint) {
    return std::atan2((float)s_shown[joint].m[0][2], (float)s_shown[joint].m[0][0]) * 180 / 3.14159265f;
}

static void TestCrossfade() {
    ModernPose_Reset();
    Entity* e = Zombie(100);
    for (int i = 0; i < 5; ++i) Draw(e);
    // ordinary motion (10 deg per update) is shown as the game has it
    Turn(4, 10);
    Draw(e);
    assert(std::fabs(ShownAngle(4) - 10) < 0.5f);
    Turn(4, 20);
    Draw(e);
    assert(std::fabs(ShownAngle(4) - 20) < 0.5f);
    // a new motion snaps the forearm 90 degrees: the display eases over
    Turn(4, 110);
    Draw(e, 0.0);
    assert(std::fabs(ShownAngle(4) - 20) < 2);
    Draw(e, 0.09);
    const float mid = ShownAngle(4);
    assert(mid > 45 && mid < 85);
    // the actor walks during the blend: the blend walks with it
    StandPose(e, 600);
    Turn(4, 110);
    Draw(e, 0.03);
    assert(std::fabs((float)s_shown[0].t[0] - 600) < 2);
    Draw(e, 0.1);
    assert(std::fabs(ShownAngle(4) - 110) < 0.5f);
    for (int j = 0; j < 15; ++j) assert(std::memcmp(&s_shown[j], &s_joints[j].world, sizeof(MATRIX)) == 0);
}

// The player's walk drawn with an HD cycle: arms hanging and knees forward
// in the file, a T-posed original; the drawn pose follows the file with the
// original's bone lengths and ground, and the game's matrices come back.
static void TestHdLocomotion() {
    ModernPose_Reset();
    static JointStruct pj[15];
    static const float kP[15][3] = {
        {0, -1000, 0}, {0, -1400, 0}, {0, -1000, 0},
        {0, -900, 120}, {0, -500, 120}, {0, -100, 120},
        {0, -900, -120}, {0, -500, -120}, {0, -100, -120},
        {0, -1350, 250}, {0, -1350, 500}, {0, -1350, 700},
        {0, -1350, -250}, {0, -1350, -500}, {0, -1350, -700}};
    for (int j = 0; j < 15; ++j) {
        std::memset(&pj[j].world, 0, sizeof(MATRIX));
        pj[j].world.m[0][0] = pj[j].world.m[1][1] = pj[j].world.m[2][2] = 4096;
        for (int k = 0; k < 3; ++k) pj[j].world.t[k] = (int)kP[j][k];
    }
    // Deliberately different walk/run poses expose missing transition blends.
    const float pts[18][3] = {
        {0, 1.0f, 0}, {0, 1.4f, 0}, {0, 1.5f, 0},
        {0.15f, 1.35f, 0}, {0.17f, 1.05f, 0}, {0.18f, 0.8f, 0.05f},
        {-0.15f, 1.35f, 0}, {-0.17f, 1.05f, 0}, {-0.18f, 0.8f, 0.05f},
        {0, 1.0f, 0}, {0.09f, 0.9f, 0}, {0.09f, 0.5f, 0.2f}, {0.09f, 0.1f, 0.1f}, {0.09f, 0.05f, 0.25f},
        {-0.09f, 0.9f, 0}, {-0.09f, 0.5f, 0.2f}, {-0.09f, 0.1f, 0.1f}, {-0.09f, 0.05f, 0.25f}};
    char dir[] = "/tmp/r1animXXXXXX";
    assert(mkdtemp(dir));
    std::string path = std::string(dir) + "/char10.r1anim";
    FILE* f = std::fopen(path.c_str(), "wb");
    const unsigned int head[2] = {0, 2};
    std::fwrite("R1ANIM01", 1, 8, f); std::fwrite(&head[1], 4, 1, f);
    const unsigned int tag = 1, anim = 2, og = 10; const float offset = 0; const unsigned int frames = 4, points = 18;
    std::fwrite(&tag, 4, 1, f); std::fwrite(&anim, 4, 1, f); std::fwrite(&og, 4, 1, f);
    std::fwrite(&offset, 4, 1, f); std::fwrite(&frames, 4, 1, f); std::fwrite(&points, 4, 1, f);
    for (unsigned int k = 0; k < frames; ++k) std::fwrite(pts, sizeof pts, 1, f);
    float runPts[18][3]; std::memcpy(runPts, pts, sizeof pts);
    runPts[kLelb][2] += .35f; runPts[kLwr][2] += .55f;
    runPts[kRelb][2] -= .20f; runPts[kRwr][2] -= .35f;
    const unsigned int runTag=2,runAnim=3;
    std::fwrite(&runTag,4,1,f);std::fwrite(&runAnim,4,1,f);std::fwrite(&og,4,1,f);
    std::fwrite(&offset,4,1,f);std::fwrite(&frames,4,1,f);std::fwrite(&points,4,1,f);
    for(unsigned int k=0;k<frames;++k)std::fwrite(runPts,sizeof runPts,1,f);
    std::fclose(f);
    setenv("RE1_HD_MODELS_DIR", dir, 1);
    Entity* e = (Entity*)&g_playerEntity;
    g_playerEntity = {};
    g_playerEntity.jointsStructs = pj;
    g_playerEntity.jointCount = 15;
    g_playerEntity.animationId = 1;
    g_playerEntity.directionAngle = 0;            // facing +x; the left side is +z
    g_playerEntity.scaMatrixData.localMatrix.m[0][0] = g_playerEntity.scaMatrixData.localMatrix.m[1][1] =
        g_playerEntity.scaMatrixData.localMatrix.m[2][2] = 4096;
    MATRIX shown[15];
    auto draw = [&](double dt = 1.0 / 30) {
        s_now += dt;
        ModernPose_Push(e);
        for (int j = 0; j < 15; ++j) shown[j] = pj[j].world;
        ModernPose_Pop(e);
    };
    g_playerEntity.attackAnim = 0;                // standing: untouched
    draw();
    for (int j = 0; j < 15; ++j) assert(std::memcmp(&shown[j], &pj[j].world, sizeof(MATRIX)) == 0);
    g_playerEntity.attackAnim = 2;                // walking
    for (int i = 0; i < 10; ++i) { g_playerEntity.animation_frame_id = (unsigned char)i; draw(); }
    auto P = [&](int j) { return V3{(float)shown[j].t[0], (float)shown[j].t[1], (float)shown[j].t[2]}; };
    // arms hang: elbow straight below the shoulder, bone length kept (250)
    assert(std::fabs(Len(P(10) - P(9)) - 250) < 3 && P(10).y - P(9).y > 240);
    // knees forward (+x), left leg on the left (+z), thigh length kept (~403)
    assert(P(4).x > 150 && P(4).z > 100 && P(7).z < -100);
    assert(std::fabs(Len(P(4) - P(3)) - Len(V3{0, 400, 120} - V3{0, 0, 120})) < 3);
    // the lowest foot stays on the original's ground (y -100)
    assert(std::fabs(std::fmax(P(5).y, P(8).y) - (-100)) < 2);
    // rotations stay rotations
    for (int c = 0; c < 3; ++c)
        assert(std::fabs(std::sqrt((float)shown[10].m[0][c] * shown[10].m[0][c] + (float)shown[10].m[1][c] * shown[10].m[1][c] +
                                   (float)shown[10].m[2][c] * shown[10].m[2][c]) - 4096) < 40);
    // the game's own matrices are untouched
    for (int j = 0; j < 15; ++j) assert(pj[j].world.t[1] == (int)kP[j][1]);

    MATRIX walk[15];std::memcpy(walk,shown,sizeof walk);
    g_playerEntity.attackAnim=3;g_playerEntity.animation_frame_id=0;
    draw(0); // the first run display starts at the last actual walk pose
    for(int j=0;j<15;++j)assert(Dist(walk[j],shown[j])<3);
    draw(.09);
    assert(Dist(walk[11],shown[11])>10);
    MATRIX midway[15];std::memcpy(midway,shown,sizeof midway);
    g_playerEntity.attackAnim=2;
    draw(0); // rapid reversal starts from the displayed blend, not its target
    for(int j=0;j<15;++j)assert(Dist(midway[j],shown[j])<3);
    for(int i=0;i<8;++i)draw();
    std::memcpy(walk,shown,sizeof walk);
    // stopping must retain the outgoing HD pose on the first display,
    // then smoothly return to the original idle (including translations).
    g_playerEntity.attackAnim = 0;
    draw(0);
    for(int j=0;j<15;++j)assert(Dist(walk[j],shown[j])<3);
    for (int i = 0; i < 8; ++i) draw();
    for (int j = 0; j < 15; ++j) assert(std::memcmp(&shown[j], &pj[j].world, sizeof(MATRIX)) == 0);
    unsetenv("RE1_HD_MODELS_DIR");
    std::remove(path.c_str());
    rmdir(dir);
}


// The HD body height comes from the HD cycle, not from the original's lowest
// foot each tick: with a flight phase in the clip (one foot lifted while the
// other lands) the displayed pelvis must move smoothly and the planted foot
// must still meet the original's floor contact.
static void TestHdLocomotionHeightIsContinuous() {
    ModernPose_Reset();
    s_loco[0] = LocoSet();          // the previous test's clips must not be reused
    s_ogContact[0] = NAN;
    static JointStruct pj[15];
    static const float kP[15][3] = {
        {0, -1000, 0}, {0, -1400, 0}, {0, -1000, 0},
        {0, -900, 120}, {0, -500, 120}, {0, -100, 120},
        {0, -900, -120}, {0, -500, -120}, {0, -100, -120},
        {0, -1350, 250}, {0, -1350, 500}, {0, -1350, 700},
        {0, -1350, -250}, {0, -1350, -500}, {0, -1350, -700}};
    for (int j = 0; j < 15; ++j) {
        std::memset(&pj[j].world, 0, sizeof(MATRIX));
        pj[j].world.m[0][0] = pj[j].world.m[1][1] = pj[j].world.m[2][2] = 4096;
        for (int k = 0; k < 3; ++k) pj[j].world.t[k] = (int)kP[j][k];
    }
    const unsigned int frames = 8, points = 18;
    char dir[] = "/tmp/r1animXXXXXX";
    assert(mkdtemp(dir));
    std::string path = std::string(dir) + "/char10.r1anim";
    FILE* f = std::fopen(path.c_str(), "wb");
    const unsigned int count = 1;
    std::fwrite("R1ANIM01", 1, 8, f); std::fwrite(&count, 4, 1, f);
    const unsigned int tag = 2, anim = 3, og = 8; const float offset = 0;
    std::fwrite(&tag, 4, 1, f); std::fwrite(&anim, 4, 1, f); std::fwrite(&og, 4, 1, f);
    std::fwrite(&offset, 4, 1, f); std::fwrite(&frames, 4, 1, f); std::fwrite(&points, 4, 1, f);
    for (unsigned int k = 0; k < frames; ++k) {
        // pelvis bob of 4 cm; the left foot flies on frames 2..5, the right on 6..1
        const float bob = 1.0f + 0.04f * std::sin(k * 6.2831853f / frames);
        const float lift = 0.25f;
        const float leftY = (k >= 2 && k <= 5) ? lift : 0.05f;
        const float rightY = (k >= 2 && k <= 5) ? 0.05f : lift;
        const float pts[18][3] = {
            {0, bob, 0}, {0, bob + 0.4f, 0}, {0, bob + 0.5f, 0},
            {0.15f, bob + 0.35f, 0}, {0.17f, bob + 0.05f, 0}, {0.18f, bob - 0.2f, 0.05f},
            {-0.15f, bob + 0.35f, 0}, {-0.17f, bob + 0.05f, 0}, {-0.18f, bob - 0.2f, 0.05f},
            // hips fixed at 0.9 so the planted leg's shape (and its reconstructed
            // height) is the same on every frame while the pelvis bobs above it
            {0, bob, 0}, {0.09f, 0.9f, 0}, {0.09f, (0.9f + leftY) * 0.5f, 0.15f}, {0.09f, leftY, 0.1f}, {0.09f, leftY - 0.05f, 0.25f},
            {-0.09f, 0.9f, 0}, {-0.09f, (0.9f + rightY) * 0.5f, 0.15f}, {-0.09f, rightY, 0.1f}, {-0.09f, rightY - 0.05f, 0.25f}};
        std::fwrite(pts, sizeof pts, 1, f);
    }
    std::fclose(f);
    setenv("RE1_HD_MODELS_DIR", dir, 1);
    Entity* e = (Entity*)&g_playerEntity;
    g_playerEntity = {};
    g_playerEntity.jointsStructs = pj;
    g_playerEntity.jointCount = 15;
    g_playerEntity.animationId = 1;
    g_playerEntity.scaMatrixData.localMatrix.m[0][0] = g_playerEntity.scaMatrixData.localMatrix.m[1][1] =
        g_playerEntity.scaMatrixData.localMatrix.m[2][2] = 4096;
    MATRIX shown[15];
    auto draw = [&]() {
        s_now += 1.0 / 30;
        ModernPose_Push(e);
        for (int j = 0; j < 15; ++j) shown[j] = pj[j].world;
        ModernPose_Pop(e);
    };
    g_playerEntity.attackAnim = 0;   // standing: both feet planted at -100 seed the contact height
    draw();
    g_playerEntity.attackAnim = 3;
    float previous = 0, maxStep = 0, lowest = -1e9f;
    for (int i = 0; i < 24; ++i) {
        g_playerEntity.animation_frame_id = (unsigned char)(i % 8);
        draw();
        const float pelvis = (float)shown[2].t[1];
        if (i > 0) maxStep = std::fmax(maxStep, std::fabs(pelvis - previous));
        previous = pelvis;
        lowest = std::fmax(lowest, std::fmax((float)shown[5].t[1], (float)shown[8].t[1]));
    }
    // the 4 cm bob over 8 frames: a few tens of units per tick, never a jump
    assert(maxStep < 45);
    // the planted foot reaches the original's contact height (the pelvis-hip
    // direction turns slightly with the bob: a few units)
    std::fprintf(stderr, "  continuity: max pelvis step %.1f, lowest foot %.1f\n", maxStep, lowest);
    assert(std::fabs(lowest - (-100)) < 8);
    unsetenv("RE1_HD_MODELS_DIR");
    std::remove(path.c_str());
    rmdir(dir);
}

static void TestActiveMotionCycleTiming() {
    // Real shipped counts: CHAR walk/run 35/28; EMW walk/run 28/20.
    // The model viewer uses CHAR, normal forward control uses the EMW.
    unsigned short weapon[8] = {}, character[8] = {};
    weapon[4] = 28; weapon[6] = 20;
    character[4] = 35; character[6] = 28;
    g_playerEntity = {};
    g_playerEntity.jointMoveData1 = (unsigned int)(size_t)weapon;
    g_playerEntity.animBase = (unsigned int)(size_t)character;
    g_playerEntity.action_behavior = 0x0d;
    for (unsigned int anim : {2u, 3u}) {
        LocoClip clip = {anim, character[anim * 2], 4, .08f, {}};
        const unsigned int count = weapon[anim * 2];
        assert(LocoFrameCount(clip, false) == count);
        assert(LocoFrameCount(clip, true) == character[anim * 2]);
        float previous = 0;
        for (unsigned int frame = 0; frame <= count; ++frame) {
            g_playerEntity.animation_frame_id = frame % count;
            const float phase = LocoPhase(clip, false);
            if (frame) {
                float delta = phase - previous;
                if (delta < 0) delta += 1;
                assert(std::fabs(delta - 1.0f / count) < 1e-5f);
            }
            previous = phase;
        }
        // Backward motion uses CHAR; it must also finish a full cycle.
        g_playerEntity.action_behavior = 8;
        assert(LocoFrameCount(clip, false) == character[anim * 2]);
        g_playerEntity.action_behavior = 0x0d;
    }
    g_playerEntity = {};
}

// An arm through a wall: the body is drawn clear of it, its matrices come back,
// and it eases home once the wall is out of reach. A grab moves both bodies.
static void TestWallFit() {
    ModernPose_Reset();
    s_modern = true; s_wallX = 500;
    Entity* e = Zombie(50);
    const auto draw = [&](int times) {
        int hand = 0;
        for (int i = 0; i < times; ++i) {
            StandPose(e);
            s_joints[7].world.t[0] = 700;                       // 200 into the wall
            s_now += 1.0 / 30;
            ModernPose_Push(e); hand = s_joints[7].world.t[0]; ModernPose_Pop(e);
            assert(s_joints[7].world.t[0] == 700);
        }
        return hand;
    };
    const int hand = draw(20);
    assert(hand <= 500 - 85 && hand >= 500 - 95);
    g_playerEntity = {};
    g_playerEntity.jointsStructs = (decltype(g_playerEntity.jointsStructs))s_joints;
    g_playerEntity.jointCount = 15; g_playerEntity.isBeingAttackedFlag = 1;
    StandPose(e); std::memset(&g_playerEntity.scaMatrixData.localMatrix, 0, sizeof(MATRIX));
    for (int k = 0; k < 3; ++k) g_playerEntity.scaMatrixData.localMatrix.m[k][k] = 4096;
    for (int i = 0; i < 20; ++i) { StandPose(e); s_now += 1.0 / 30; ModernPose_Push((Entity*)&g_playerEntity); ModernPose_Pop((Entity*)&g_playerEntity); }
    float held[2]; ModernPose_WallShift((Entity*)&g_playerEntity, held);
    assert(held[0] < -280 && held[0] > -300 && held[1] == 0);
    g_playerEntity = {};
    s_wallX = 1e9f;
    assert(draw(1) < 500);                                      // eases, never jumps back
    assert(draw(90) == 700);
    s_modern = false; s_wallX = 500;
    assert(draw(1) == 700);                                     // the original presentation is untouched
    s_wallX = 1e9f;
    ModernPose_Reset();
}

int main() {
    TestDeathFollowsItsAnimation();
    TestNoRagdollForOthers();
    TestCrossfade();
    TestHdLocomotion();
    TestHdLocomotionHeightIsContinuous();
    TestActiveMotionCycleTiming();
    TestWallFit();
    std::printf("modern_pose_test: ok\n");
    return 0;
}
