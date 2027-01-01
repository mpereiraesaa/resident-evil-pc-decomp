// Port addition; no original executable addresses. See ModernPose.h.
//
// Matrix convention (as ModernAim/HitReaction): a joint's world point is
// t + C v with C = F m / 4096, F = diag(1,-1,1) - translations are Y-down
// world, the raw rotation rows carry the GTE's negated Y.
#include "ModernPose.h"
#include "ModernFx.h"
#include "ModernSfx.h"
#include "../Globals.h"
#include "../DebugPrint.h"
#include "Entities.h"
#include "entities/EntityCommon.h"
#include <cmath>
#include <cstdlib>
#include <cstring>
#include <cstdio>
#include <vector>

extern float Room3D_Raycast(const float origin[3], const float dir[3], float limit, int which);
extern bool ModernCamera_Active(void);
extern bool ModernCamera_Cutscene(void);

namespace {

struct V3 { float x, y, z; };
inline V3 operator+(V3 a, V3 b) { return {a.x + b.x, a.y + b.y, a.z + b.z}; }
inline V3 operator-(V3 a, V3 b) { return {a.x - b.x, a.y - b.y, a.z - b.z}; }
inline V3 operator*(V3 a, float s) { return {a.x * s, a.y * s, a.z * s}; }
inline float Dot(V3 a, V3 b) { return a.x * b.x + a.y * b.y + a.z * b.z; }
inline V3 Cross(V3 a, V3 b) { return {a.y * b.z - a.z * b.y, a.z * b.x - a.x * b.z, a.x * b.y - a.y * b.x}; }
inline float Len(V3 a) { return std::sqrt(Dot(a, a)); }
inline V3 Unit(V3 a) { float l = Len(a); return l > 1e-6f ? a * (1 / l) : V3{0, 0, 0}; }
inline V3 Flip(V3 v) { return {v.x, -v.y, v.z}; }
inline V3 T(const MATRIX& m) { return {(float)m.t[0], (float)m.t[1], (float)m.t[2]}; }

struct M3 { float r[3][3]; };
M3 Identity() { M3 a = {}; a.r[0][0] = a.r[1][1] = a.r[2][2] = 1; return a; }
M3 Mul(const M3& a, const M3& b) {
    M3 c;
    for (int i = 0; i < 3; ++i)
        for (int j = 0; j < 3; ++j) c.r[i][j] = a.r[i][0] * b.r[0][j] + a.r[i][1] * b.r[1][j] + a.r[i][2] * b.r[2][j];
    return c;
}
V3 MulV(const M3& a, V3 v) {
    return {a.r[0][0] * v.x + a.r[0][1] * v.y + a.r[0][2] * v.z,
            a.r[1][0] * v.x + a.r[1][1] * v.y + a.r[1][2] * v.z,
            a.r[2][0] * v.x + a.r[2][1] * v.y + a.r[2][2] * v.z};
}
M3 Transpose(const M3& a) {
    M3 b;
    for (int i = 0; i < 3; ++i) for (int j = 0; j < 3; ++j) b.r[i][j] = a.r[j][i];
    return b;
}
bool Inverse(const M3& a, M3* out) {
    const float (*m)[3] = a.r;
    const float det = m[0][0] * (m[1][1] * m[2][2] - m[1][2] * m[2][1]) - m[0][1] * (m[1][0] * m[2][2] - m[1][2] * m[2][0]) +
                      m[0][2] * (m[1][0] * m[2][1] - m[1][1] * m[2][0]);
    if (std::fabs(det) < 1e-8f) return false;
    const float k = 1 / det;
    out->r[0][0] = (m[1][1] * m[2][2] - m[1][2] * m[2][1]) * k;
    out->r[0][1] = (m[0][2] * m[2][1] - m[0][1] * m[2][2]) * k;
    out->r[0][2] = (m[0][1] * m[1][2] - m[0][2] * m[1][1]) * k;
    out->r[1][0] = (m[1][2] * m[2][0] - m[1][0] * m[2][2]) * k;
    out->r[1][1] = (m[0][0] * m[2][2] - m[0][2] * m[2][0]) * k;
    out->r[1][2] = (m[0][2] * m[1][0] - m[0][0] * m[1][2]) * k;
    out->r[2][0] = (m[1][0] * m[2][1] - m[1][1] * m[2][0]) * k;
    out->r[2][1] = (m[0][1] * m[2][0] - m[0][0] * m[2][1]) * k;
    out->r[2][2] = (m[0][0] * m[1][1] - m[0][1] * m[1][0]) * k;
    return true;
}
M3 FromRaw(const MATRIX& m) {
    M3 a;
    for (int i = 0; i < 3; ++i) for (int j = 0; j < 3; ++j) a.r[i][j] = m.m[i][j] / 4096.0f;
    return a;
}
void ToRaw(const M3& a, MATRIX& m) {
    for (int i = 0; i < 3; ++i)
        for (int j = 0; j < 3; ++j) {
            const float v = a.r[i][j] * 4096.0f;
            m.m[i][j] = (short)(v > 32767 ? 32767 : v < -32768 ? -32768 : std::lrint(v));
        }
}
// F m and back (negate row 1)
M3 FlipRows(M3 a) { for (int j = 0; j < 3; ++j) a.r[1][j] = -a.r[1][j]; return a; }
// Rotation about a unit axis.
M3 AxisAngle(V3 u, float angle) {
    const float c = std::cos(angle), s = std::sin(angle), k = 1 - c;
    M3 a;
    a.r[0][0] = c + u.x * u.x * k;       a.r[0][1] = u.x * u.y * k - u.z * s; a.r[0][2] = u.x * u.z * k + u.y * s;
    a.r[1][0] = u.y * u.x * k + u.z * s; a.r[1][1] = c + u.y * u.y * k;       a.r[1][2] = u.y * u.z * k - u.x * s;
    a.r[2][0] = u.z * u.x * k - u.y * s; a.r[2][1] = u.z * u.y * k + u.x * s; a.r[2][2] = c + u.z * u.z * k;
    return a;
}
// Shortest rotation taking unit a onto unit b.
M3 Arc(V3 a, V3 b) {
    const float d = Dot(a, b);
    V3 axis = Cross(a, b);
    const float s = Len(axis);
    if (s < 1e-5f) {
        if (d > 0) return Identity();
        V3 perp = Unit(Cross(a, std::fabs(a.x) < 0.9f ? V3{1, 0, 0} : V3{0, 1, 0}));
        return AxisAngle(perp, 3.14159265f);
    }
    return AxisAngle(axis * (1 / s), std::atan2(s, d));
}
// Orthonormal frame (columns) from a primary and a secondary direction.
M3 Frame(V3 primary, V3 secondary) {
    V3 x = Unit(primary);
    V3 y = Unit(secondary - x * Dot(secondary, x));
    if (Len(y) < 0.5f) y = Unit(Cross(x, std::fabs(x.y) < 0.9f ? V3{0, 1, 0} : V3{1, 0, 0}));
    V3 z = Cross(x, y);
    M3 f;
    f.r[0][0] = x.x; f.r[1][0] = x.y; f.r[2][0] = x.z;
    f.r[0][1] = y.x; f.r[1][1] = y.y; f.r[2][1] = y.z;
    f.r[0][2] = z.x; f.r[1][2] = z.y; f.r[2][2] = z.z;
    return f;
}

// ----------------------------------------------------------------- quaternions --
struct Q4 { float w, x, y, z; };
Q4 QuatOf(const M3& m) {
    Q4 q;
    const float tr = m.r[0][0] + m.r[1][1] + m.r[2][2];
    if (tr > 0) {
        const float s = std::sqrt(tr + 1) * 2;
        q = {0.25f * s, (m.r[2][1] - m.r[1][2]) / s, (m.r[0][2] - m.r[2][0]) / s, (m.r[1][0] - m.r[0][1]) / s};
    } else if (m.r[0][0] > m.r[1][1] && m.r[0][0] > m.r[2][2]) {
        const float s = std::sqrt(1 + m.r[0][0] - m.r[1][1] - m.r[2][2]) * 2;
        q = {(m.r[2][1] - m.r[1][2]) / s, 0.25f * s, (m.r[0][1] + m.r[1][0]) / s, (m.r[0][2] + m.r[2][0]) / s};
    } else if (m.r[1][1] > m.r[2][2]) {
        const float s = std::sqrt(1 + m.r[1][1] - m.r[0][0] - m.r[2][2]) * 2;
        q = {(m.r[0][2] - m.r[2][0]) / s, (m.r[0][1] + m.r[1][0]) / s, 0.25f * s, (m.r[1][2] + m.r[2][1]) / s};
    } else {
        const float s = std::sqrt(1 + m.r[2][2] - m.r[0][0] - m.r[1][1]) * 2;
        q = {(m.r[1][0] - m.r[0][1]) / s, (m.r[0][2] + m.r[2][0]) / s, (m.r[1][2] + m.r[2][1]) / s, 0.25f * s};
    }
    const float n = std::sqrt(q.w * q.w + q.x * q.x + q.y * q.y + q.z * q.z);
    return n > 1e-6f ? Q4{q.w / n, q.x / n, q.y / n, q.z / n} : Q4{1, 0, 0, 0};
}
M3 MatOf(Q4 q) {
    M3 m;
    m.r[0][0] = 1 - 2 * (q.y * q.y + q.z * q.z); m.r[0][1] = 2 * (q.x * q.y - q.z * q.w); m.r[0][2] = 2 * (q.x * q.z + q.y * q.w);
    m.r[1][0] = 2 * (q.x * q.y + q.z * q.w); m.r[1][1] = 1 - 2 * (q.x * q.x + q.z * q.z); m.r[1][2] = 2 * (q.y * q.z - q.x * q.w);
    m.r[2][0] = 2 * (q.x * q.z - q.y * q.w); m.r[2][1] = 2 * (q.y * q.z + q.x * q.w); m.r[2][2] = 1 - 2 * (q.x * q.x + q.y * q.y);
    return m;
}
float QDot(Q4 a, Q4 b) { return a.w * b.w + a.x * b.x + a.y * b.y + a.z * b.z; }
Q4 Slerp(Q4 a, Q4 b, float t) {
    float d = QDot(a, b);
    if (d < 0) { b = {-b.w, -b.x, -b.y, -b.z}; d = -d; }
    float ka = 1 - t, kb = t;
    if (d < 0.9995f) {
        const float th = std::acos(d), s = std::sin(th);
        ka = std::sin((1 - t) * th) / s; kb = std::sin(t * th) / s;
    }
    Q4 q = {a.w * ka + b.w * kb, a.x * ka + b.x * kb, a.y * ka + b.y * kb, a.z * ka + b.z * kb};
    const float n = std::sqrt(QDot(q, q));
    return {q.w / n, q.x / n, q.y / n, q.z / n};
}

// ------------------------------------------------------------------- state --
const int kMaxJoints = 32;
const int kSlots = 31;            // 30 enemies + the player
const float kBlendTime = 0.18f;   // crossfade (seconds)
const float kSnapCos = 0.953f;    // cos(35 deg / 2): a joint turning further than 35 deg in one update
const float kGravity = 15000.0f;  // units/s^2 (ModernFx)

// A pose in the actor's own frame: per joint a rotation, column scales and
// an offset from the actor's origin.
struct Pose {
    int n;
    Q4 q[kMaxJoints];
    V3 s[kMaxJoints];
    V3 t[kMaxJoints];
};

// minOnly: a limb may fold but not through itself.
struct Con { unsigned char a, b, minOnly; float len, stiff; };

// A dying body. The game's own death animation leads: the knees give, the
// hands come down, the body drops. Physics adds what an animation cannot
// know: the push of the round, the walls and steps in the way, a body that
// does not fall the same way twice, and the last bit of going limp.
struct Ragdoll {
    bool active, sleeping;
    int n, root, chest, sideA, sideB;
    V3 p[kMaxJoints], prev[kMaxJoints];
    V3 p0[kMaxJoints];                 // the animated pose it follows
    M3 c0[kMaxJoints];                 // and its world columns C
    M3 rot[kMaxJoints];                // world rotation away from that pose
    int parent[kMaxJoints], child[kMaxJoints], order[kMaxJoints];
    float radius[kMaxJoints], follow[kMaxJoints];
    float carried[kMaxJoints];         // downward speed the animation gives it
    float floor[kMaxJoints], rest[kMaxJoints];   // the ground under each joint, and how high it lies on it
    bool torso[kMaxJoints], contact[kMaxJoints], isHead[kMaxJoints];
    int kneeA, kneeB;
    float twist, rootHeight;           // the body swings aside over its knees as it drops
    float age, lead, quiet;            // lead 1: the animation holds it, 0: limp
    Con con[200];
    int ncon;
    float still, acc;
    double clock, lastThud;
    bool fell;
    // pending kick from the killing round
    bool hasKick;
    int kickJoint;
    V3 kickDir;
    float kickPower;
};

struct Slot {
    Entity* ent;
    int n, locoAnim;
    bool have, blending, pushed;
    Pose prevGame, from, shown;
    V3 prevWorld[kMaxJoints], prevRoot;
    M3 prevTurn;                       // the actor's rotation at the last draw
    double prevTime, blendStart;
    MATRIX saved[kMaxJoints];
    Ragdoll rag;
};
Slot s_slots[kSlots];
int s_stage = -1, s_room = -1;

bool Enabled(const char* name) {
    const char* e = std::getenv(name);
    return !(e && e[0] == '0');
}
bool CrossfadeOn() { static int on = -1; if (on < 0) on = Enabled("RE1_CROSSFADE"); return on != 0; }
bool RagdollOn() { static int on = -1; if (on < 0) on = Enabled("RE1_RAGDOLL"); return on != 0; }

bool IsZombie(const Entity* e) {
    return e->id == ENEMY_ZOMBIE || e->id == ENEMY_ZOMBIE_NAKED || e->id == ENEMY_ZOMBIE_VARIANT;
}

Slot* SlotOf(const Entity* e) {
    if (!e) return nullptr;
    if ((const void*)e == (const void*)&g_playerEntity) return &s_slots[30];
    const int i = (int)(e - g_EnemiesList);
    return i >= 0 && i < 30 ? &s_slots[i] : nullptr;
}

void ResetIfRoomChanged() {
    if ((int)g_stageId == s_stage && (int)g_roomId == s_room) return;
    s_stage = g_stageId; s_room = g_roomId;
    std::memset(s_slots, 0, sizeof s_slots);
}

// The actor's frame: its local matrix (rotation and origin).
struct Root { M3 r, inv; V3 t; };
Root RootOf(Entity* e) {
    Root root;
    root.r = FromRaw(e->scaMatrixData.localMatrix);
    root.t = T(e->scaMatrixData.localMatrix);
    if (!Inverse(root.r, &root.inv)) { root.r = Identity(); root.inv = Identity(); }
    return root;
}

void Capture(Entity* e, const Root& root, Pose& out) {
    out.n = e->jointCount > kMaxJoints ? kMaxJoints : e->jointCount;
    for (int j = 0; j < out.n; ++j) {
        const MATRIX& m = e->jointsStructs[j].world;
        M3 rel = Mul(root.inv, FromRaw(m));
        V3 s;
        for (int c = 0; c < 3; ++c) {
            const float l = std::sqrt(rel.r[0][c] * rel.r[0][c] + rel.r[1][c] * rel.r[1][c] + rel.r[2][c] * rel.r[2][c]);
            (&s.x)[c] = l;
            if (l > 1e-6f) for (int r = 0; r < 3; ++r) rel.r[r][c] /= l;
        }
        out.q[j] = QuatOf(rel);
        out.s[j] = s;
        out.t[j] = MulV(root.inv, Flip(T(m) - root.t));
    }
}

void Apply(Entity* e, const Root& root, const Pose& pose) {
    for (int j = 0; j < pose.n && j < e->jointCount; ++j) {
        MATRIX& m = e->jointsStructs[j].world;
        M3 rel = MatOf(pose.q[j]);
        for (int c = 0; c < 3; ++c) for (int r = 0; r < 3; ++r) rel.r[r][c] *= (&pose.s[j].x)[c];
        ToRaw(Mul(root.r, rel), m);
        const V3 t = root.t + Flip(MulV(root.r, pose.t[j]));
        m.t[0] = (int)std::lrint(t.x); m.t[1] = (int)std::lrint(t.y); m.t[2] = (int)std::lrint(t.z);
    }
}

void Blend(const Pose& a, const Pose& b, float w, Pose& out) {
    out.n = b.n;
    for (int j = 0; j < b.n; ++j) {
        out.q[j] = Slerp(a.q[j], b.q[j], w);
        out.s[j] = a.s[j] + (b.s[j] - a.s[j]) * w;
        out.t[j] = a.t[j] + (b.t[j] - a.t[j]) * w;
    }
}

// The heading was turned round in one step while the body stays where it is (the
// end of a grip): the remembered poses keep their place in the room.
void TurnPose(Pose& pose, const M3& turn) {
    for (int j = 0; j < pose.n; ++j) {
        pose.q[j] = QuatOf(Mul(turn, MatOf(pose.q[j])));
        pose.t[j] = MulV(turn, pose.t[j]);
    }
}

// ------------------------------------------------------------------ ragdoll --
// Parents from the animation header's child lists (as rotate_entity walks them).
bool BuildHierarchy(Entity* e, int n, int parent[]) {
    for (int j = 0; j < kMaxJoints; ++j) parent[j] = -1;
    if (!e->animHeader) return false;
    unsigned short* animPtr = (unsigned short*)e->animHeader;
    unsigned char* base = (unsigned char*)animPtr + (*animPtr & 0xFFFFFFFC);
    for (int j = 0; j < n; ++j) {
        unsigned char count = *(unsigned char*)(base + j * 4);
        unsigned short off = *(unsigned short*)(base + 2 + j * 4);
        for (int c = 0; c < count && c < 32; ++c) {
            int child = base[off + c];
            if (child > 0 && child < n) parent[child] = j;
        }
    }
    return true;
}

void AddCon(Ragdoll& r, int a, int b, float stiff, bool minOnly = false, float scale = 1) {
    if (r.ncon >= 200 || a == b) return;
    r.con[r.ncon++] = {(unsigned char)a, (unsigned char)b, (unsigned char)(minOnly ? 1 : 0),
                       Len(r.p[a] - r.p[b]) * scale, stiff};
}

int Depth(const Ragdoll& r, int j) { int d = 0; for (int p = r.parent[j]; p >= 0 && d < 40; p = r.parent[p]) ++d; return d; }

// The animated pose of this draw, swung aside over the knees by as much as
// the hips have dropped.
void ReadTarget(Entity* e, Ragdoll& r) {
    for (int j = 0; j < r.n; ++j) {
        r.p0[j] = T(e->jointsStructs[j].world);
        r.c0[j] = FlipRows(FromRaw(e->jointsStructs[j].world));
    }
    const float ground = (float)e->scaMatrixData.localMatrix.t[1];
    for (int j = 0; j < r.n; ++j) r.rest[j] = std::fmin(r.radius[j], std::fmax(20.0f, ground - r.p0[j].y));
    if (r.twist == 0 || r.rootHeight < 500 || r.kneeA < 0 || r.kneeB < 0) return;
    float w = 1 - (ground - r.p0[r.root].y) / r.rootHeight;
    w = std::fmin(1.0f, std::fmax(0.0f, (w - 0.3f) / 0.6f));
    w = w * w * (3 - 2 * w);
    const M3 turn = AxisAngle({0, 1, 0}, r.twist * w);
    const V3 pivot = (r.p0[r.kneeA] + r.p0[r.kneeB]) * 0.5f;
    for (int j = 0; j < r.n; ++j) {
        r.p0[j] = pivot + MulV(turn, r.p0[j] - pivot);
        r.c0[j] = Mul(turn, r.c0[j]);
    }
}

// The ground under each joint: a body on a stair lies over the steps.
void FindGround(const Entity* e, Ragdoll& r) {
    const float ground = (float)e->scaMatrixData.localMatrix.t[1];
    for (int j = 0; j < r.n; ++j) {
        const float from = std::fmin(r.p[j].y, ground) - 200.0f;
        const float o[3] = {r.p[j].x, from, r.p[j].z}, down[3] = {0, 1, 0};
        const float t = Room3D_Raycast(o, down, 3000.0f, 0);
        r.floor[j] = t < 3000.0f ? from + t : ground;
    }
}

// As far from a to b as the room's walls allow.
V3 MoveClear(V3 a, V3 b, float radius) {
    const V3 step = b - a;
    const float len = Len(step);
    if (len <= 2.0f) return b;
    const V3 dir = step * (1 / len);
    const float o[3] = {a.x, a.y, a.z}, d[3] = {dir.x, dir.y, dir.z}, reach = len + radius * 0.5f;
    const float t = Room3D_Raycast(o, d, reach, 0);
    return t < reach ? a + dir * std::fmax(0.0f, t - radius * 0.5f) : b;
}

// One draw further into the death animation: the body is carried along, its
// own swing on top of it stays.
void Follow(Entity* e, Ragdoll& r, float dt) {
    V3 was[kMaxJoints];
    std::memcpy(was, r.p0, sizeof was);
    ReadTarget(e, r);
    const V3 jump = r.p0[r.root] - was[r.root];
    const bool placed = Len(jump) > 1500.0f;     // put elsewhere by the game (a joined room's frame)
    float moved = 0;
    for (int j = 0; j < r.n; ++j) {
        const V3 d = placed ? jump : r.p0[j] - was[j];
        if (!placed) moved = std::fmax(moved, Len(d));
        if (r.sleeping && !placed) continue;
        r.carried[j] = placed || dt <= 0 ? 0 : d.y * r.lead / dt;
        const V3 swing = r.p[j] - r.prev[j];
        r.p[j] = placed ? r.p[j] + d : MoveClear(r.p[j], r.p[j] + d * r.lead, r.radius[j]);
        r.prev[j] = r.p[j] - swing;
    }
    for (int c = 0; c < r.ncon; ++c)
        if (!r.con[c].minOnly) r.con[c].len = Len(r.p0[r.con[c].a] - r.p0[r.con[c].b]);
    // the animation is over and the body is down: it goes limp
    const float ground = (float)e->scaMatrixData.localMatrix.t[1];
    const bool down = ground - r.p0[r.root].y < 450.0f;
    r.quiet = moved < 6.0f && down ? r.quiet + dt : 0;
    if (r.quiet > 0.1f && r.lead > 0) {
        r.lead = std::fmax(0.0f, r.lead - dt / 0.35f);
        if (r.lead <= 0)
            dbg_printf("[modern-pose] limp after %.2fs pelvis=(%.0f,%.0f,%.0f) away=%.0f\n", r.age,
                       r.p[r.root].x, r.p[r.root].y, r.p[r.root].z, Len(r.p[r.root] - r.p0[r.root]));
    }
}

bool StartRagdoll(Entity* e, Slot& s, double now) {
    Ragdoll& r = s.rag;
    const bool hadKick = r.hasKick;
    const int kj = r.kickJoint; const V3 kd = r.kickDir; const float kp = r.kickPower;
    std::memset(&r, 0, sizeof r);
    const int n = e->jointCount > kMaxJoints ? kMaxJoints : e->jointCount;
    if (n < 10 || !BuildHierarchy(e, n, r.parent)) return false;
    r.n = n;
    r.root = 0;
    for (int j = 0; j < n; ++j) {
        r.p[j] = r.p0[j] = T(e->jointsStructs[j].world);
        r.rot[j] = Identity();
        r.child[j] = -1;
    }
    // first child carries a joint's bone; the chest is the root child with the most children
    int kids[kMaxJoints] = {};
    for (int j = n - 1; j > 0; --j) if (r.parent[j] >= 0) { r.child[r.parent[j]] = j; ++kids[r.parent[j]]; }
    r.chest = -1;
    for (int j = 1; j < n; ++j)
        if (r.parent[j] == r.root && (r.chest < 0 || kids[j] > kids[r.chest])) r.chest = j;
    if (r.chest < 0) return false;
    // torso: the root, its children (chest, hips) and the chest's children
    // (shoulders, neck); the head hangs loosely off it
    int torso[16], nt = 0;
    r.sideA = r.sideB = -1;
    for (int j = 0; j < n; ++j) {
        const bool rootKid = r.parent[j] == r.root, chestKid = r.parent[j] == r.chest;
        if (j == r.root || rootKid || chestKid) {
            if (chestKid && kids[j] == 0) { r.isHead[j] = true; continue; }   // a leaf on the chest: the head
            r.torso[j] = true;
            if (nt < 16) torso[nt++] = j;
            if (rootKid && j != r.chest) { if (r.sideA < 0) r.sideA = j; else if (r.sideB < 0) r.sideB = j; }
        }
    }
    if (r.sideA < 0 || r.sideB < 0) {   // no hips: use the shoulders
        r.sideA = r.sideB = -1;
        for (int j = 0; j < n; ++j)
            if (r.parent[j] == r.chest && r.torso[j]) { if (r.sideA < 0) r.sideA = j; else if (r.sideB < 0) r.sideB = j; }
    }
    if (r.sideA < 0 || r.sideB < 0) return false;
    for (int a = 0; a < nt; ++a) for (int b = a + 1; b < nt; ++b) AddCon(r, torso[a], torso[b], 1.0f);
    for (int j = 0; j < n; ++j) {
        if (r.isHead[j]) {
            AddCon(r, j, r.parent[j], 1.0f);
            for (int k = 0; k < n; ++k) if (r.torso[k] && k != r.parent[j]) AddCon(r, j, k, 0.35f);
        } else if (!r.torso[j] && r.parent[j] >= 0) {
            AddCon(r, j, r.parent[j], 1.0f);
            // limbs fold, but not through themselves
            const int g = r.parent[r.parent[j]];
            if (g >= 0 && !r.torso[r.parent[j]] && r.ncon < 200)
                r.con[r.ncon++] = {(unsigned char)j, (unsigned char)g, 1,
                    0.55f * (Len(r.p[j] - r.p[r.parent[j]]) + Len(r.p[r.parent[j]] - r.p[g])), 1.0f};
        }
    }
    // How firmly each part follows the animation (rad/s): planted feet hold,
    // the trunk gives to the round, the arms and the head are thrown about.
    for (int j = 0; j < n; ++j) r.follow[j] = r.isHead[j] ? 8.0f : j == r.chest || r.parent[j] == r.chest ? 9.0f : r.torso[j] ? 13.0f : 7.0f;
    r.kneeA = r.kneeB = -1;
    if (r.parent[r.sideA] == r.root && r.parent[r.sideB] == r.root) {
        r.kneeA = r.child[r.sideA]; r.kneeB = r.child[r.sideB];
        for (int knee : {r.kneeA, r.kneeB}) {
            if (knee < 0) continue;
            r.follow[knee] = 20.0f;
            if (r.child[knee] >= 0) r.follow[r.child[knee]] = 32.0f;
        }
    }
    for (int j = 0; j < n; ++j)
        r.radius[j] = j == r.root || j == r.chest ? 150.0f : r.torso[j] ? 120.0f : r.isHead[j] ? 130.0f :
                      r.child[j] < 0 ? 45.0f : 65.0f;
    // update order: parents before children
    int k = 0;
    for (int d = 0; d < 12 && k < n; ++d) for (int j = 0; j < n; ++j) if (Depth(r, j) == d) r.order[k++] = j;
    for (int j = 0; j < n && k < n; ++j) { bool in = false; for (int i = 0; i < k; ++i) in |= r.order[i] == j; if (!in) r.order[k++] = j; }
    // the round's push, on top of the animation
    V3 v[kMaxJoints] = {};
    if (hadKick && kj >= 0 && kj < n) {
        const float speed = 900 + 750 * kp;
        V3 d = Unit(kd);
        d.y *= 0.4f;                                // along the floor rather than into it
        for (int j = 0; j < n; ++j) {
            const float share = j == kj ? 1.0f : (r.parent[j] == kj || r.parent[kj] == j) ? 0.55f : r.torso[j] ? 0.3f : 0.1f;
            v[j] = d * (speed * share);
        }
    }
    const float h = 1.0f / 120.0f;
    for (int j = 0; j < n; ++j) r.prev[j] = r.p[j] - v[j] * h;
    r.lead = 1;
    r.rootHeight = (float)e->scaMatrixData.localMatrix.t[1] - r.p0[r.root].y;
    // no two fall quite alike: up to 30 degrees to either side
    unsigned int seed = (unsigned int)(now * 1000.0) * 2654435761u + (unsigned int)(e - g_EnemiesList) * 40503u;
    seed ^= seed >> 15;
    r.twist = ((seed & 0x3FF) / 1023.0f * 2 - 1) * 0.52f;
    ReadTarget(e, r);
    FindGround(e, r);
    r.clock = now;
    r.lastThud = -1;
    r.active = true;
    dbg_printf("[modern-pose] ragdoll enemy=%d joints=%d chest=%d kick=%d power=%.1f\n",
               (int)(e - g_EnemiesList), n, r.chest, hadKick ? kj : -1, kp);
    return true;
}

void Thud(Ragdoll& r, int j, float speed) {
    float at[3] = {r.p[j].x, r.p[j].y, r.p[j].z};
    if (r.torso[j] && !r.fell) {
        r.fell = true;
        ModernSfx::Play(ModernSfx::kBodyFall, at, std::fmin(1.0f, std::fmax(0.55f, speed / 2200.0f)), 0);
        r.lastThud = r.clock;
        return;
    }
    if (r.clock - r.lastThud < 0.09) return;
    r.lastThud = r.clock;
    const float k = r.torso[j] ? 0.8f : r.isHead[j] ? 0.75f : 0.5f;
    ModernSfx::Play(ModernSfx::kLimbThud, at, std::fmin(1.0f, k * speed / 1800.0f), 0);
}

void Step(Ragdoll& r, float h) {
    float moved = 0, fall[kMaxJoints];
    const float limp = 1 - r.lead;
    for (int j = 0; j < r.n; ++j) {
        // a damped swing about the animated pose while that leads, weight once limp
        const float w = r.follow[j] * r.lead;
        V3 v = (r.p[j] - r.prev[j]) * (r.lead > 0 ? 1 / (1 + 1.5f * w * h + 2 * limp * h) : 0.985f);
        r.prev[j] = r.p[j];
        r.p[j] = r.p[j] + v + (r.p0[j] - r.p[j]) * (w * w * h * h) + V3{0, kGravity * limp * h * h, 0};
        fall[j] = (r.p[j].y - r.prev[j].y) / h + r.carried[j];   // downward speed before anything stops it
    }
    r.age += h;
    for (int it = 0; it < 8; ++it) {
        for (int c = 0; c < r.ncon; ++c) {
            const Con& k = r.con[c];
            V3 d = r.p[k.b] - r.p[k.a];
            const float l = Len(d);
            if (l < 1e-4f) continue;
            if (k.minOnly && l >= k.len) continue;
            const V3 corr = d * (0.5f * k.stiff * (l - k.len) / l);
            r.p[k.a] = r.p[k.a] + corr;
            r.p[k.b] = r.p[k.b] - corr;
        }
        for (int j = 0; j < r.n; ++j) r.p[j].y = std::fmin(r.p[j].y, r.floor[j] - r.rest[j]);
    }
    for (int j = 0; j < r.n; ++j) {
        r.p[j] = MoveClear(r.prev[j], r.p[j], r.radius[j]);   // never through the room mesh
        // floor: contact, friction, the sound of landing
        const float lim = r.floor[j] - r.rest[j];
        if (r.p[j].y >= lim - 0.5f) {
            // the body's first touch always lands; limbs only knock when they drop
            if (!r.contact[j] && (fall[j] > 350 || (r.torso[j] && !r.fell && fall[j] > 60))) Thud(r, j, fall[j]);
            r.contact[j] = true;
            const float keep = 1 - 0.5f * limp;
            r.prev[j].x = r.p[j].x - (r.p[j].x - r.prev[j].x) * keep;
            r.prev[j].z = r.p[j].z - (r.p[j].z - r.prev[j].z) * keep;
        } else if (r.p[j].y < lim - 25.0f) {
            r.contact[j] = false;
        }
        moved = std::fmax(moved, Len(r.p[j] - r.prev[j]));
    }
    static const bool trace = std::getenv("RE1_GAMEPLAY_TEST_FILE") != nullptr;
    if (trace && (int)(r.age * 120.0f) % 60 == 0) {
        int fastest = 0; float fm = 0;
        for (int j = 0; j < r.n; ++j) { const float m = Len(r.p[j] - r.prev[j]); if (m > fm) { fm = m; fastest = j; } }
        dbg_printf("[modern-pose] ragdoll t=%.2f moved=%.2f joint=%d y=%.0f floor=%.0f r=%.0f\n", r.age, fm, fastest,
                   r.p[fastest].y, r.floor[fastest], r.rest[fastest]);
    }
    r.still = r.lead <= 0 && moved < 0.15f ? r.still + h : 0;
    if (r.still > 0.6f) {
        r.sleeping = true;
        float top = 1e9f;
        for (int j = 0; j < r.n; ++j) top = std::fmin(top, r.p[j].y);
        dbg_printf("[modern-pose] ragdoll settled after %.2fs pelvis=(%.0f,%.0f,%.0f) floor=%.0f highest=%.0f away=%.0f\n", r.age,
                   r.p[r.root].x, r.p[r.root].y, r.p[r.root].z, r.floor[r.root], r.floor[r.root] - top, Len(r.p[r.root] - r.p0[r.root]));
    }
}

// Each joint's rotation away from the animated pose: the torso from its frame, limbs from
// their bones (parent's turn first, then the shortest arc onto the bone).
void Orient(Ragdoll& r) {
    const V3 up0 = r.p0[r.chest] - r.p0[r.root], side0 = r.p0[r.sideA] - r.p0[r.sideB];
    const V3 up = r.p[r.chest] - r.p[r.root], side = r.p[r.sideA] - r.p[r.sideB];
    // a chest pivot on the root (zero spine) falls back to the side axis alone
    const M3 torso = Len(up0) > 1 && Len(up) > 1 ? Mul(Frame(side, up), Transpose(Frame(side0, up0)))
                                                 : Arc(Unit(side0), Unit(side));
    for (int i = 0; i < r.n; ++i) {
        const int j = r.order[i];
        if (j == r.root || j == r.chest) { r.rot[j] = torso; continue; }
        const M3 parent = r.parent[j] >= 0 ? r.rot[r.parent[j]] : torso;
        const int c = r.child[j];
        if (c < 0) { r.rot[j] = parent; continue; }
        const V3 b0 = MulV(parent, r.p0[c] - r.p0[j]), b = r.p[c] - r.p[j];
        r.rot[j] = Len(b0) > 1 && Len(b) > 1 ? Mul(Arc(Unit(b0), Unit(b)), parent) : parent;
    }
}

void ApplyRagdoll(Entity* e, const Ragdoll& r) {
    for (int j = 0; j < r.n && j < e->jointCount; ++j) {
        MATRIX& m = e->jointsStructs[j].world;
        ToRaw(FlipRows(Mul(r.rot[j], r.c0[j])), m);
        m.t[0] = (int)std::lrint(r.p[j].x); m.t[1] = (int)std::lrint(r.p[j].y); m.t[2] = (int)std::lrint(r.p[j].z);
    }
}

bool LocateBody(Entity* e, float out[3]) { return ModernPose_BodyCentre(e, out); }

// ------------------------------------------------------- HD locomotion --
// <RE1_HD_MODELS_DIR>/char1N.r1anim (tools/hd_locomotion.py): the HD
// Remaster walk/run as 18 character-frame points per frame. While the
// original walk or run plays, the drawn player skeleton is bent toward it -
// original bone lengths, root and speed; only the displayed pose changes.
enum LocoPoint { kWaist, kNeck, kHead, kLsh, kLelb, kLwr, kRsh, kRelb, kRwr,
                 kPelvis, kLhip, kLknee, kLank, kLtoe, kRhip, kRknee, kRank, kRtoe, kLocoPoints };
struct LocoClip {
    unsigned int anim, ogFrames, frames; float offset; std::vector<float> pts;
    // Vertical fit (FitLocoClip): the HD pelvis height, scaled by fitScale,
    // lands the reconstructed lowest ankle at the original's planted ankle
    // height (fitContact, Y down, relative to the floor).
    float fitScale = 0, fitContact = 0; bool fitValid = false;
};
struct LocoSet { bool loaded; std::vector<LocoClip> clips; };
LocoSet s_loco[2];                       // Chris, Jill
// The original's planted ankle height relative to its floor (Y down: the
// largest value seen, i.e. the closest a foot gets to the floor). NaN until
// an idle or walking pose has shown it.
float s_ogContact[2] = {NAN, NAN};

bool LocoOn() { static int on = -1; if (on < 0) on = Enabled("RE1_HD_LOCOMOTION"); return on != 0; }

const LocoSet& LoadLoco(int who) {
    LocoSet& set = s_loco[who];
    if (set.loaded) return set;
    set.loaded = true;
    const char* hd = std::getenv("RE1_HD_MODELS");
    const char* dir = std::getenv("RE1_HD_MODELS_DIR");
    if (!dir || !dir[0] || (hd && hd[0] == '0')) return set;
    char path[1024];
    std::snprintf(path, sizeof path, "%s/char1%d.r1anim", dir, who);
    FILE* f = std::fopen(path, "rb");
    if (!f) return set;
    char magic[8];
    unsigned int count = 0;
    bool ok = std::fread(magic, 1, 8, f) == 8 && std::memcmp(magic, "R1ANIM01", 8) == 0 &&
              std::fread(&count, 4, 1, f) == 1 && count <= 16;
    for (unsigned int c = 0; ok && c < count; ++c) {
        unsigned int tag, anim, og, frames, points;
        float offset;
        ok = std::fread(&tag, 4, 1, f) == 1 && std::fread(&anim, 4, 1, f) == 1 && std::fread(&og, 4, 1, f) == 1 &&
             std::fread(&offset, 4, 1, f) == 1 && std::fread(&frames, 4, 1, f) == 1 && std::fread(&points, 4, 1, f) == 1 &&
             points == kLocoPoints && frames > 1 && frames < 1000 && og > 1 && og < 1000;
        if (!ok) break;
        LocoClip clip = {anim, og, frames, offset, std::vector<float>((size_t)frames * points * 3)};
        ok = std::fread(clip.pts.data(), sizeof(float), clip.pts.size(), f) == clip.pts.size();
        if (ok) set.clips.push_back(clip);
    }
    std::fclose(f);
    if (!ok) set.clips.clear();
    std::fprintf(stderr, "RE1_HD_LOCOMOTION: %s %s (%u clips)\n", ok ? "loaded" : "rejected", path, (unsigned)set.clips.size());
    return set;
}

// The HD point (x left, y up, z forward) at phase ph of a clip, linearly
// between frames.
V3 LocoPointAt(const LocoClip& c, float ph, int point) {
    const float x = ph * c.frames;
    const int a = (int)x % (int)c.frames, b = (a + 1) % (int)c.frames;
    const float t = x - std::floor(x);
    const float* pa = &c.pts[((size_t)a * kLocoPoints + point) * 3];
    const float* pb = &c.pts[((size_t)b * kLocoPoints + point) * 3];
    return {pa[0] + (pb[0] - pa[0]) * t, pa[1] + (pb[1] - pa[1]) * t, pa[2] + (pb[2] - pa[2]) * t};
}

// Port-only: the normal forward motions come from the equipped EMW, not
// CHAR's EDD. For example Chris's CHAR run has 28 entries, while his EMW run
// has 20. Using the exported CHAR count cuts the HD cycle short every lap.
unsigned int LocoFrameCount(const LocoClip& clip, bool viewer) {
    const unsigned int behavior = g_playerEntity.action_behavior;
    const unsigned int base = viewer || (behavior >= 6 && behavior <= 8)
        ? g_playerEntity.animBase : g_playerEntity.jointMoveData1;
    if (base) {
        const unsigned short* slot = (const unsigned short*)(size_t)base + clip.anim * 2;
        if (slot[0] > 1 && slot[0] < 1000) return slot[0];
    }
    return clip.ogFrames;
}

// Port-only. Placing the HD body by the original's lowest foot each tick
// coupled the two cycles' flight phases: the body height swung ~250 units
// per step with 80-unit jumps between ticks (a visible shake while running).
// Fit once per clip instead: the HD cycle keeps its own pelvis bob, scaled
// so that at its contact frame the lowest reconstructed ankle (original bone
// lengths) sits at the original's planted ankle height.
bool FitLocoClip(LocoClip& clip, const float legLength[2][3], float contact) {
    if (!(contact == contact)) return clip.fitValid;
    if (clip.fitValid && std::fabs(clip.fitContact - contact) < 2.0f) return true;
    const int chain[2][4] = {{kPelvis, kLhip, kLknee, kLank}, {kPelvis, kRhip, kRknee, kRank}};
    // Per frame: the lowest reconstructed ankle below the pelvis (Y down,
    // original bone lengths) and the HD pelvis height.
    std::vector<float> drop(clip.frames), pelvis(clip.frames);
    for (unsigned int f = 0; f < clip.frames; ++f) {
        const float* frame = &clip.pts[(size_t)f * kLocoPoints * 3];
        float lowest = -1e9f;
        for (int side = 0; side < 2; ++side) {
            float y = 0;
            for (int k = 0; k < 3; ++k) {
                const float* a = frame + chain[side][k] * 3;
                const float* b = frame + chain[side][k + 1] * 3;
                const V3 d = {b[0] - a[0], b[1] - a[1], b[2] - a[2]};
                const float l = Len(d);
                if (l > 1e-6f) y -= d.y / l * legLength[side][k];
            }
            lowest = std::fmax(lowest, y);
        }
        drop[f] = lowest;
        pelvis[f] = frame[kPelvis * 3 + 1];
    }
    // The scale k with max_f(drop - k * pelvis) == contact: the cycle's lowest
    // foot touches the floor and never sinks. The maximizing frame depends on
    // k, so iterate the closed form from the frame it selects (a few passes
    // settle on a finite set of frames).
    unsigned int f = 0;
    for (unsigned int i = 1; i < clip.frames; ++i) if (drop[i] > drop[f]) f = i;
    float k = 0;
    for (int pass = 0; pass < 8; ++pass) {
        if (pelvis[f] < 0.3f || drop[f] - contact <= 0) { clip.fitValid = false; return false; }
        k = (drop[f] - contact) / pelvis[f];
        unsigned int next = 0;
        for (unsigned int i = 1; i < clip.frames; ++i)
            if (drop[i] - k * pelvis[i] > drop[next] - k * pelvis[next]) next = i;
        if (next == f) break;
        f = next;
    }
    clip.fitScale = k;
    clip.fitContact = contact;
    clip.fitValid = true;
    return true;
}

// Two-bone leg: knee placed for hip H, ankle target T and bone lengths,
// bending toward the current knee. False when the target is out of reach.
bool SolveLeg(V3 hip, V3 target, V3 kneeHint, float thigh, float shin, V3* knee) {
    const V3 d = target - hip;
    const float D = Len(d);
    if (D < 1e-3f || D > thigh + shin - 0.5f) return false;
    const V3 n = d * (1 / D);
    V3 side = (kneeHint - hip) - n * Dot(kneeHint - hip, n);
    if (Len(side) < 1.0f) side = Cross(n, std::fabs(n.y) < 0.9f ? V3{0, 1, 0} : V3{1, 0, 0});
    side = Unit(side);
    const float a = (thigh * thigh - shin * shin + D * D) / (2 * D);
    const float h = std::sqrt(std::fmax(0.0f, thigh * thigh - a * a));
    *knee = hip + n * a + side * h;
    return true;
}

float LocoPhase(const LocoClip& clip, bool viewer) {
    const unsigned int count = LocoFrameCount(clip, viewer);
    const float phase = (float)(g_playerEntity.animation_frame_id % count) / count + clip.offset;
    return phase - std::floor(phase);
}

// Bend the player's displayed skeleton (player rig: 0 torso, 1 head,
// 2 pelvis, 3-5 / 6-8 left / right leg, 9-11 / 12-14 left / right arm)
// toward the HD target pose. Its animation id lets the shared crossfade handle
// walk/run/idle changes; zero means the original animation supplies the target.
int ApplyLocomotion(Entity* e) {
    if (!LocoOn() || e->jointCount < 15) return 0;
    const int who = g_playerEntity.id & 1;
    LoadLoco(who);
    LocoSet& set = s_loco[who];
    LocoClip* clip = nullptr;
    // normal control, or the model viewer playing a player animation (reviews)
    static const bool viewer = std::getenv("RE1_MODEL_VIEW") != nullptr;
    if (g_playerEntity.animationId == 1 || viewer)
        for (LocoClip& c : set.clips)
            if (c.anim == g_playerEntity.attackAnim) clip = &c;
    // The original's planted ankle height: exact while standing (both feet
    // level), and the closest-to-floor ankle seen while its cycles play.
    const float floorY = (float)e->scaMatrixData.localMatrix.t[1];
    {
        const float lY = (float)e->jointsStructs[5].world.t[1], rY = (float)e->jointsStructs[8].world.t[1];
        const float low = std::fmax(lY, rY) - floorY;
        float& contact = s_ogContact[who];
        if ((clip || std::fabs(lY - rY) < 40.0f) && (!(contact == contact) || low > contact)) contact = low;
    }
    if (!clip) return 0;
    const float ph = LocoPhase(*clip, viewer);
    // the character's frame in world space (Y down): heading t faces (cos t, -sin t)
    const float a = (g_playerEntity.directionAngle & 4095) * (6.2831853f / 4096.0f);
    const V3 fwd = {std::cos(a), 0, -std::sin(a)}, left = {std::sin(a), 0, std::cos(a)}, up = {0, -1, 0};
    auto world = [&](V3 h) { return left * h.x + up * h.y + fwd * h.z; };
    auto dir = [&](int from, int to) { return Unit(world(LocoPointAt(*clip, ph, to) - LocoPointAt(*clip, ph, from))); };
    static const int kParent[15] = {-1, 0, 0, 2, 3, 4, 2, 6, 7, 0, 9, 10, 0, 12, 13};
    V3 og[15], p[15];
    M3 C[15];
    for (int j = 0; j < 15; ++j) { og[j] = T(e->jointsStructs[j].world); C[j] = FlipRows(FromRaw(e->jointsStructs[j].world)); }
    auto len = [&](int j) { return Len(og[j] - og[kParent[j]]); };
    // Vertical placement from the HD cycle itself (see FitLocoClip); the
    // original keeps the root's position and speed. Without a fit (no
    // planted pose seen yet) the lowest-foot alignment below still applies.
    const float legLength[2][3] = {{len(3), len(4), len(5)}, {len(6), len(7), len(8)}};
    const bool fitted = FitLocoClip(*clip, legLength, s_ogContact[who]);
    V3 shift = {0, 0, 0};
    if (fitted) shift.y = floorY - clip->fitScale * LocoPointAt(*clip, ph, kPelvis).y - og[2].y;
    p[0] = og[0] + shift;
    p[2] = og[2] + shift;
    // The torso: the original has one joint at the waist where the HD spine
    // bends over several, so the whole HD lean there would hunch the body.
    // It turns as a rigid block by half of the HD torso turn; the shoulders
    // and the neck ride on it.
    const V3 hdShoulders = world(LocoPointAt(*clip, ph, kLsh) - LocoPointAt(*clip, ph, kRsh));
    const V3 hdUp = world(LocoPointAt(*clip, ph, kNeck) - LocoPointAt(*clip, ph, kWaist));
    const M3 torsoFull = Mul(Frame(hdShoulders, hdUp), Transpose(Frame(og[9] - og[12], og[1] - og[0])));
    const M3 torso = MatOf(Slerp({1, 0, 0, 0}, QuatOf(torsoFull), 0.5f));
    p[1] = p[0] + MulV(torso, og[1] - og[0]);
    p[9] = p[0] + MulV(torso, og[9] - og[0]);
    p[12] = p[0] + MulV(torso, og[12] - og[0]);
    p[10] = p[9] + dir(kLsh, kLelb) * len(10);
    p[11] = p[10] + dir(kLelb, kLwr) * len(11);
    p[13] = p[12] + dir(kRsh, kRelb) * len(13);
    p[14] = p[13] + dir(kRelb, kRwr) * len(14);
    p[3] = p[2] + dir(kPelvis, kLhip) * len(3);
    p[4] = p[3] + dir(kLhip, kLknee) * len(4);
    p[5] = p[4] + dir(kLknee, kLank) * len(5);
    p[6] = p[2] + dir(kPelvis, kRhip) * len(6);
    p[7] = p[6] + dir(kRhip, kRknee) * len(7);
    p[8] = p[7] + dir(kRknee, kRank) * len(8);
    if (!fitted) {
        // keep the feet on the original's ground: the lowest foot lands where
        // the original's lowest foot is (Y down: lowest = largest y)
        const float drop = std::fmax(og[5].y, og[8].y) - std::fmax(p[5].y, p[8].y);
        for (int j = 0; j < 15; ++j) p[j].y += drop;
    } else {
        // Stance: the fit keeps the body smooth, and original bone lengths
        // leave a planted HD foot a few centimetres off its floor through the
        // step. Bend that leg so the ankle meets the contact height; the
        // correction fades out as the foot lifts, so lift-off stays smooth.
        const float contactY = floorY + s_ogContact[who];
        for (int hip : {3, 6}) {
            V3& ankle = p[hip + 2];
            const float above = contactY - ankle.y;          // > 0: floating (Y down)
            const float w = above <= 0 ? 1.0f : std::fmax(0.0f, 1.0f - above / 150.0f);
            if (w <= 0) continue;
            const V3 target = {ankle.x, ankle.y + (contactY - ankle.y) * w, ankle.z};
            V3 knee;
            if (SolveLeg(p[hip], target, p[hip + 1], len(hip + 1), len(hip + 2), &knee)) {
                p[hip + 1] = knee;
                ankle = target;
            }
        }
    }
    static const bool trace = std::getenv("RE1_POSE_TRACE") != nullptr;
    if (trace)
        dbg_printf("[modern-pose] loco anim=%u frame=%u ph=%.3f fit=%d pelvis=%.0f feet=%.0f,%.0f floor=%.0f og_pelvis=%.0f og_low=%.0f\n",
                   clip->anim, (unsigned)g_playerEntity.animation_frame_id, ph, fitted ? 1 : 0, p[2].y, p[5].y, p[8].y,
                   floorY, og[2].y, std::fmax(og[5].y, og[8].y));
    // rotations since the original pose: torso and pelvis from their frames,
    // limbs from their bones, hands/head with their parents, feet toward the toes
    M3 Q[15];
    Q[0] = torso;
    Q[1] = MatOf(Slerp({1, 0, 0, 0}, QuatOf(torso), 0.3f));   // the head stays mostly upright
    const V3 hipMid = (p[3] + p[6]) * 0.5f, ogHipMid = (og[3] + og[6]) * 0.5f;
    Q[2] = Mul(Frame(p[3] - p[6], p[2] - hipMid), Transpose(Frame(og[3] - og[6], og[2] - ogHipMid)));
    const int chain[12] = {9, 10, 11, 12, 13, 14, 3, 4, 5, 6, 7, 8};
    for (int j : chain) {
        const M3 parent = Q[kParent[j]];
        const bool leaf = j == 11 || j == 14 || j == 5 || j == 8;
        if (!leaf) {
            const V3 b0 = MulV(parent, og[j + 1] - og[j]), b = p[j + 1] - p[j];
            Q[j] = Len(b0) > 1 && Len(b) > 1 ? Mul(Arc(Unit(b0), Unit(b)), parent) : parent;
        } else if (j == 5 || j == 8) {
            // the foot's forward (its local x) turned to the HD ankle->toe line
            const V3 f0 = Unit(MulV(parent, V3{C[j].r[0][0], C[j].r[1][0], C[j].r[2][0]}));
            const V3 f = j == 5 ? dir(kLank, kLtoe) : dir(kRank, kRtoe);
            Q[j] = Len(f0) > 0.5f && Len(f) > 0.5f ? Mul(Arc(f0, f), parent) : parent;
        } else {
            Q[j] = parent;
        }
    }
    for (int j = 0; j < 15; ++j) {
        MATRIX& m = e->jointsStructs[j].world;
        ToRaw(FlipRows(Mul(Q[j], C[j])), m);
        m.t[0] = (int)std::lrint(p[j].x); m.t[1] = (int)std::lrint(p[j].y); m.t[2] = (int)std::lrint(p[j].z);
    }
    return (int)clip->anim;
}

}  // namespace

void ModernPose_Reset(void) {
    std::memset(s_slots, 0, sizeof s_slots);
    s_stage = g_stageId; s_room = g_roomId;
}

void ModernPose_Kill(Entity* e, int joint, const float point[3], const float dir[3], float power) {
    ResetIfRoomChanged();
    Slot* s = SlotOf(e);
    if (!s || s->rag.active) return;
    (void)point;
    s->rag.hasKick = true;
    s->rag.kickJoint = joint;
    s->rag.kickDir = {dir[0], dir[1], dir[2]};
    s->rag.kickPower = power;
}

bool ModernPose_Ragdolled(const Entity* e) {
    const Slot* s = SlotOf(e);
    return s && s->ent == e && s->rag.active;
}

bool ModernPose_BodyCentre(const Entity* e, float out[3]) {
    if (!ModernPose_Ragdolled(e)) return false;
    const Ragdoll& r = SlotOf(e)->rag;
    out[0] = r.p[r.root].x; out[1] = r.p[r.root].y; out[2] = r.p[r.root].z;
    return true;
}

// ---- Bodies clear of the walls ----------------------------------------------
// The original keeps only a body's centre off the walls: a reaching arm, or a
// victim swung about in a grab, ends inside them. The displayed body moves
// away from the wall by what goes through, quickly in and slowly back.
namespace {
struct WallShift { Entity* ent; int stage, room; float x, z; };
WallShift s_shift[31];
const float kHandLength = 90.0f;    // past the last joint's origin
const float kMostShift = 800.0f;

WallShift& ShiftOf(const Entity* e) {
    const bool enemy = e >= g_EnemiesList && e < g_EnemiesList + 30;
    return s_shift[enemy ? (int)(e - g_EnemiesList) : 30];
}
bool KeepsClear(const Entity* e) {
    return (const void*)e == (const void*)&g_playerEntity || IsZombie(e) || e->id == 6;   // hunters
}
void FitToWalls(Entity* e, Slot& s, int n) {
    WallShift& shift = ShiftOf(e);
    if (shift.ent != e || shift.stage != g_stageId || shift.room != g_roomId) {
        shift.ent = e; shift.stage = g_stageId; shift.room = g_roomId; shift.x = shift.z = 0;
    }
    if (!ModernCamera_Active() || ModernCamera_Cutscene() || !KeepsClear(e)) { shift.x = shift.z = 0; return; }
    const V3 body = T(e->scaMatrixData.localMatrix);
    float low[2] = {0, 0}, high[2] = {0, 0};
    for (int j = 0; j < n; ++j) {
        const V3 p = T(e->jointsStructs[j].world);
        if (p.y > body.y - 900.0f) continue;            // the steps ahead of the feet are no wall
        const float x = p.x - body.x, z = p.z - body.z, length = std::sqrt(x * x + z * z);
        if (length < 60.0f || length > 1500.0f) continue;
        const float from[3] = {body.x, p.y, body.z}, dir[3] = {x / length, 0, z / length};
        const float past = length + kHandLength - Room3D_Raycast(from, dir, length + kHandLength, 1);
        if (past <= 0) continue;
        const float push[2] = {-dir[0] * past, -dir[2] * past};
        for (int k = 0; k < 2; ++k) { low[k] = std::fmin(low[k], push[k]); high[k] = std::fmax(high[k], push[k]); }
    }
    // Between two walls: half-way.
    float x = low[0] + high[0], z = low[1] + high[1];
    if (g_playerEntity.isBeingAttackedFlag != 0) {      // a grab moves both bodies as one
        for (const WallShift& other : s_shift) {
            if (&other == &shift || !other.ent || other.stage != g_stageId || other.room != g_roomId) continue;
            const bool mine = shift.ent == (Entity*)&g_playerEntity, theirs = other.ent == (Entity*)&g_playerEntity;
            const V3 at = T(other.ent->scaMatrixData.localMatrix);
            if (mine == theirs || std::fabs(at.y - body.y) > 500 || Len(V3{at.x - body.x, 0, at.z - body.z}) > 1100.0f) continue;
            if (other.x * other.x + other.z * other.z > x * x + z * z) { x = other.x; z = other.z; }
        }
    }
    const float size = std::sqrt(x * x + z * z);
    if (size > kMostShift) { x *= kMostShift / size; z *= kMostShift / size; }
    const float rate = size * size > shift.x * shift.x + shift.z * shift.z ? 0.85f : 0.12f;
    shift.x += (x - shift.x) * rate; shift.z += (z - shift.z) * rate;
    if (std::fabs(shift.x) + std::fabs(shift.z) < 2.0f) { shift.x = shift.z = 0; return; }
    for (int j = 0; j < n; ++j) {
        MATRIX& m = e->jointsStructs[j].world;
        m.t[0] += (int)std::lround(shift.x); m.t[2] += (int)std::lround(shift.z);
    }
    s.pushed = true;
}
} // namespace

void ModernPose_WallShift(const Entity* e, float out[2]) {
    const WallShift& shift = ShiftOf(e);
    const bool here = shift.ent == e && shift.stage == g_stageId && shift.room == g_roomId;
    out[0] = here ? shift.x : 0; out[1] = here ? shift.z : 0;
}

// The joints of the last picture, for the play session's limb meter: the
// game's own matrices are a tick ahead of it, or many when drawing is skipped.
namespace {
struct Drawn { const Entity* ent; int stage, room, n; float body[3], joint[20][3]; };
Drawn s_drawn[31];
Drawn& DrawnOf(const Entity* e) {
    const bool enemy = e >= g_EnemiesList && e < g_EnemiesList + 30;
    return s_drawn[enemy ? (int)(e - g_EnemiesList) : 30];
}
void KeepDrawn(const Entity* e, int n) {
    Drawn& d = DrawnOf(e);
    d.ent = e; d.stage = g_stageId; d.room = g_roomId; d.n = n < 20 ? n : 20;
    for (int k = 0; k < 3; ++k) d.body[k] = (float)e->scaMatrixData.localMatrix.t[k];
    for (int j = 0; j < d.n; ++j)
        for (int k = 0; k < 3; ++k) d.joint[j][k] = (float)e->jointsStructs[j].world.t[k];
}
} // namespace

int ModernPose_DrawnJoints(const Entity* e, float body[3], float joints[20][3]) {
    Drawn& d = DrawnOf(e);
    if (d.ent != e || d.stage != g_stageId || d.room != g_roomId) return 0;
    std::memcpy(body, d.body, sizeof d.body);
    std::memcpy(joints, d.joint, sizeof d.joint);
    d.ent = nullptr;                    // each picture counts once
    return d.n;
}

void ModernPose_Push(Entity* e) {
    if (!e || !e->jointsStructs || e->jointCount <= 0) return;
    ResetIfRoomChanged();
    Slot* sp = SlotOf(e);
    if (!sp) return;
    Slot& s = *sp;
    s.pushed = false;
    const int n = e->jointCount > kMaxJoints ? kMaxJoints : e->jointCount;
    if (s.ent != e || s.n != n) {
        const bool kick = s.rag.hasKick && s.ent == e;
        Ragdoll keep = s.rag;
        std::memset(&s, 0, sizeof s);
        if (kick) { s.rag.hasKick = true; s.rag.kickJoint = keep.kickJoint; s.rag.kickDir = keep.kickDir; s.rag.kickPower = keep.kickPower; }
        s.ent = e; s.n = n;
    }
    const double now = ModernFx::Clock();
    const bool enemy = (void*)e != (void*)&g_playerEntity;
    // a slot handed to a living actor drops its corpse
    if (s.rag.active && (!enemy || e->health >= 0)) std::memset(&s.rag, 0, sizeof s.rag);
    const Root root = RootOf(e);
    // Save the real game matrices before building the display target. Capturing
    // the HD target here makes the existing crossfade see walk/run/idle cuts;
    // applying HD afterwards used to overwrite that blend on every draw.
    for (int j = 0; j < n; ++j) s.saved[j] = e->jointsStructs[j].world;
    const int locomotion = !enemy ? ApplyLocomotion(e) : 0;
    s.pushed = locomotion != 0;
    Pose game;
    Capture(e, root, game);
    // teleports (scripted placement) and first sight: no blend
    const bool jumped = !s.have || Len(root.t - s.prevRoot) > 2000.0f;
    if (!jumped) {
        const M3 turn = Mul(root.inv, s.prevTurn);
        if (turn.r[0][0] < -0.8f) { TurnPose(s.prevGame, turn); TurnPose(s.from, turn); TurnPose(s.shown, turn); }
    }
    bool snap = !jumped && locomotion != s.locoAnim && (locomotion || s.locoAnim);
    // Normal motion inside the same imported cycle must not continually
    // restart a whole-body crossfade when a fast foot swings over 35 degrees.
    if (!jumped && !locomotion && !s.locoAnim)
        for (int j = 0; j < n && !snap; ++j) snap = std::fabs(QDot(game.q[j], s.prevGame.q[j])) < kSnapCos;
    if (CrossfadeOn()) {
        if (snap) {
            static const bool log = std::getenv("RE1_GAMEPLAY_TEST_FILE") != nullptr;
            if (log) dbg_printf("[modern-pose] crossfade %s %d\n", enemy ? "enemy" : "player",
                                enemy ? (int)(e - g_EnemiesList) : 0);
            s.from = s.blending ? s.shown : s.prevGame;
            s.blending = true;
            s.blendStart = now;
        }
        if (s.blending && !jumped) {
            float w = (float)((now - s.blendStart) / kBlendTime);
            if (w >= 1) { s.blending = false; s.shown = game; }
            else {
                w = w * w * (3 - 2 * w);
                Blend(s.from, game, w, s.shown);
                Apply(e, root, s.shown);
                s.pushed = true;
            }
        } else {
            s.blending = false;
            s.shown = game;
        }
    }
    // the dying zombie gets a body, on top of its (crossfaded) death animation
    if (enemy && RagdollOn() && !jumped && !s.rag.active && e->health < 0 && IsZombie(e)) {
        if (StartRagdoll(e, s, now)) ModernFx::SetBodyLocator(LocateBody);
    }
    if (s.rag.active) {
        Ragdoll& r = s.rag;
        const float passed = (float)std::fmin(0.05, std::fmax(0.0, now - r.clock));
        Follow(e, r, passed);
        if (!r.sleeping) {
            FindGround(e, r);
            r.acc += passed;
            const float h = 1.0f / 120.0f;
            int steps = 0;
            while (r.acc >= h && steps < 12 && !r.sleeping) { r.acc -= h; r.clock += h; Step(r, h); ++steps; }
            if (steps == 12) r.acc = 0;
            r.clock = now;
            Orient(r);
        }
        ApplyRagdoll(e, r);
        s.pushed = true;
    }
    static const bool fit = Enabled("RE1_WALL_FIT");
    if (fit && !s.rag.active) FitToWalls(e, s, n);
    KeepDrawn(e, n);
    s.locoAnim = locomotion;
    s.prevGame = game;
    for (int j = 0; j < n; ++j) s.prevWorld[j] = T(s.saved[j]);
    s.prevRoot = root.t;
    s.prevTurn = root.r;
    s.prevTime = now;
    s.have = true;
}

void ModernPose_Pop(Entity* e) {
    Slot* s = SlotOf(e);
    if (!s || s->ent != e || !s->pushed || !e->jointsStructs) return;
    for (int j = 0; j < s->n && j < e->jointCount; ++j) e->jointsStructs[j].world = s->saved[j];
    s->pushed = false;
}
