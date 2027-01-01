// Port addition; see EnemyMind.h.
#include "EnemyMind.h"
#include "EnemyNav.h"
#include "RoomCluster.h"
#include "../Globals.h"
#include "../DebugPrint.h"
#include "Entities.h"
#include "entities/EntityCommon.h"
#include <algorithm>
#include <cmath>
#include <cstdlib>
#include <cstring>

extern bool ModernCamera_Active(void);
extern bool ModernCamera_Cutscene(void);
extern bool ModernCamera_GetView(float from[3], float to[3]);
extern float Room3D_Raycast(const float origin[3], const float dir[3], float limit, int which);

namespace {
const float kPi = 3.14159265f;
const int kEnemies = 30;
const int kAttackers = 2;             // that strike at the same time
const float kTurnReach = 5000.0f;     // nearer than this they take turns
const float kRunNoise = 6500.0f;
const int kStrike = 40;               // ticks an attack lasts
const int kGrace = 45;                // ticks nobody takes hold of the player after a release

EnemyMind s_minds[kEnemies];
int s_tick = 1, s_noiseTick = -100, s_plans = 0;
float s_noise = 0;
int s_player[3], s_heldTick = -1000;
float s_speed = 0, s_moving[2];
int s_stage = -1, s_room = -1;

struct Grid {
    const void* room; int radius; unsigned hash; int used, checked;
    EnemyNav nav;
} s_grids[6];

const int* At(const Entity& e) { return e.scaMatrixData.localMatrix.t; }
const int* PlayerAt() { return g_playerEntity.scaMatrixData.localMatrix.t; }
int IndexNow() { return ENTITY >= g_EnemiesList && ENTITY < g_EnemiesList + kEnemies ? (int)(ENTITY - g_EnemiesList) : -1; }
int RadiusOf(const Entity& e) { return e.Sca_info ? *(const short*)(e.Sca_info + 10) : 422; }

// ---- ways -------------------------------------------------------------------

struct Floor { const RDT_BoundaryHeader* header; int radius; };

// The original's own collision (check_room_collision), asked for one point.
bool Solid(void* context, int x, int z) {
    const Floor& f = *(const Floor*)context;
    const int q = (x < f.header->cellX ? 1 : 0) | (z < f.header->cellZ ? 2 : 0);
    const int r = f.radius + 20;
    for (const RDT_Boundary* b = f.header->group[q]; b < f.header->group[q + 1]; ++b) {
        const int type = b->type & 0xff;
        if ((b->flags & 0x300) == 0 || (type != 1 && type != 3 && type != 5)) continue;
        if (x > b->xMax + r || x < b->xMin - r || z > b->zMax + r || z < b->zMin - r) continue;
        if (type == 3) {
            const float half = (b->xMax - b->xMin) * 0.5f, dx = x - (b->xMin + half), dz = z - (b->zMin + half);
            if (dx * dx + dz * dz > (half + r) * (half + r)) continue;
        }
        return true;
    }
    return false;
}

unsigned HashOf(const RDT_BoundaryHeader* h) {
    unsigned hash = 2166136261u;
    for (const unsigned short* p = (const unsigned short*)h->group[0]; p < (const unsigned short*)h->group[4]; ++p)
        hash = (hash ^ *p) * 16777619u;
    return hash;
}

EnemyNav* NavNow() {
    if (g_RdtPointer == NULL || g_RdtPointer->boundaries == NULL || ENTITY == NULL) return NULL;
    const RDT_BoundaryHeader* h = (const RDT_BoundaryHeader*)g_RdtPointer->boundaries;
    const int radius = RadiusOf(*ENTITY);
    Grid* grid = NULL;
    Grid* oldest = &s_grids[0];
    for (Grid& g : s_grids) {
        if (g.room == h && g.radius == radius) grid = &g;
        if (g.used < oldest->used) oldest = &g;
    }
    if (grid && s_tick - grid->checked < 30) { grid->used = s_tick; return &grid->nav; }
    const unsigned hash = HashOf(h);
    if (!grid || grid->hash != hash) {      // a new room, or a script moved a wall
        if (!grid) grid = oldest;
        int x0 = 65535, z0 = 65535, x1 = 0, z1 = 0;
        for (const RDT_Boundary* b = h->group[0]; b < h->group[4]; ++b) {
            if ((b->flags & 0x300) == 0 || b->xMax <= b->xMin || b->zMax <= b->zMin) continue;
            if (b->xMin < x0) x0 = b->xMin; if (b->zMin < z0) z0 = b->zMin;
            if (b->xMax > x1) x1 = b->xMax; if (b->zMax > z1) z1 = b->zMax;
        }
        Floor floor = {h, radius};
        if (x1 > x0) grid->nav.Build(x0, z0, x1, z1, Solid, &floor);
        else grid->nav.Build(0, 0, -EnemyNav::kCell, -EnemyNav::kCell, Solid, &floor);
        grid->room = h; grid->radius = radius; grid->hash = hash;
    }
    grid->checked = grid->used = s_tick;
    return &grid->nav;
}

// ---- senses -----------------------------------------------------------------

bool WallBetween() {
    const int* t = At(*ENTITY);
    const int* p = PlayerAt();
    if (!RoomCluster_EntityInstalled()) {   // in the player's room: the walls that are drawn
        const float from[3] = {(float)t[0], (float)t[1] - 2300.0f, (float)t[2]};
        float dir[3] = {p[0] - from[0], p[1] - 2300.0f - from[1], p[2] - from[2]};
        const float length = std::sqrt(dir[0] * dir[0] + dir[1] * dir[1] + dir[2] * dir[2]);
        if (length < 300.0f) return false;
        for (float& d : dir) d /= length;
        return Room3D_Raycast(from, dir, length, 0) < length - 250.0f;
    }
    return check_line_of_sight((VECTOR*)g_playerEntity.scaMatrixData.localMatrix.t) != 0;
}

void Enter(EnemyMind* m, EnemyMind::State state) {
    if (m->state == state) return;
    static const char* const names[] = {"calm", "notice", "hunt", "search"};
    dbg_printf("[mind] enemy %d id %d %s -> %s\n", IndexNow(), m->kind, names[m->state], names[state]);
    m->state = state; m->since = s_tick; m->phase = 0; m->phaseTick = s_tick; m->searched = 0; m->slot = false; m->planTick = -1000;
}

void Know(EnemyMind* m) {
    m->known[0] = (float)PlayerAt()[0]; m->known[1] = (float)PlayerAt()[2];
    m->knownTick = s_tick;
    if (s_speed > 20.0f) { m->heading[0] = s_moving[0]; m->heading[1] = s_moving[1]; }
}

// Two of the hunters nearest to the player have their turn. One that has it
// keeps it while it can use it, unless another is clearly nearer.
void DealTurns() {
    int order[kEnemies], count = 0;
    float score[kEnemies];
    for (int i = 0; i < kEnemies; ++i) {
        const Entity& e = g_EnemiesList[i];
        EnemyMind& m = s_minds[i];
        const bool able = (e.status_flags & 1) && m.kind == e.id && e.health >= 0 && m.state == EnemyMind::Hunt &&
                          e.state != 2 && e.state != 3 && s_tick >= m.restTick && !RoomCluster_OtherFloor(At(e)[1], PlayerAt()[1], 800);
        if (!able) { m.attacker = false; continue; }
        const float dx = (float)(At(e)[0] - PlayerAt()[0]), dz = (float)(At(e)[2] - PlayerAt()[2]);
        score[i] = std::sqrt(dx * dx + dz * dz) - (m.attacker ? 900.0f : 0.0f);
        int k = count++;
        while (k > 0 && score[order[k - 1]] > score[i]) { order[k] = order[k - 1]; --k; }
        order[k] = i;
    }
    // The second one rather from another side than the first.
    for (int k = 2; k < count; ++k) {
        auto side = [](int i) { return std::atan2((float)(At(g_EnemiesList[i])[2] - PlayerAt()[2]), (float)(At(g_EnemiesList[i])[0] - PlayerAt()[0])); };
        auto apart = [&](int i) { const float d = std::fabs(side(i) - side(order[0])); return d > kPi ? 2 * kPi - d : d; };
        if (score[order[k]] - 700.0f * apart(order[k]) < score[order[1]] - 700.0f * apart(order[1])) { const int i = order[1]; order[1] = order[k]; order[k] = i; }
    }
    int turns = 0, dogs = 0;
    for (int k = 0; k < count; ++k) {
        EnemyMind& m = s_minds[order[k]];
        m.attacker = turns < kAttackers && !(m.kind == ENEMY_CERBERUS && dogs > 0);     // a pack sends one
        turns += m.attacker;
        dogs += m.attacker && m.kind == ENEMY_CERBERUS;
    }
}
}  // namespace

bool EnemyMind_Enabled(void) {
    static const bool off = std::getenv("RE1_ENEMY_MIND") && std::getenv("RE1_ENEMY_MIND")[0] == '0';
    return !off && ModernCamera_Active();
}

void EnemyMind_Reset(void) {
    for (EnemyMind& m : s_minds) { std::memset(&m, 0, sizeof(m)); m.kind = -1; }
    for (Grid& g : s_grids) { g.room = NULL; g.used = 0; }
    s_noiseTick = -100;
    s_heldTick = -1000;
    s_speed = 0;
}

int EnemyMind_Now(void) { return s_tick; }

void EnemyMind_Noise(float reach) {
    if (s_noiseTick != s_tick || reach > s_noise) s_noise = reach;
    s_noiseTick = s_tick;
}

void EnemyMind_Tick(void) {
    ++s_tick;
    s_plans = 0;
    if (g_stageId != s_stage || g_roomId != s_room) {
        s_stage = g_stageId; s_room = g_roomId;
        EnemyMind_Reset();
        for (int k = 0; k < 3; ++k) s_player[k] = PlayerAt()[k];
    }
    const float dx = (float)(PlayerAt()[0] - s_player[0]), dz = (float)(PlayerAt()[2] - s_player[2]);
    for (int k = 0; k < 3; ++k) s_player[k] = PlayerAt()[k];
    const float step = std::sqrt(dx * dx + dz * dz);
    if (step < 600.0f) {                    // not an arrival
        s_speed += (step - s_speed) * 0.35f;
        if (step > 20.0f) { s_moving[0] = dx / step; s_moving[1] = dz / step; }
    }
    if (g_playerEntity.isBeingAttackedFlag != 0) s_heldTick = s_tick;
    if (!EnemyMind_Enabled()) return;
    if (g_playerEntity.action_behavior == 0x0d && s_speed > 60.0f && g_playerEntity.isBeingAttackedFlag == 0) EnemyMind_Noise(kRunNoise);
    DealTurns();
}

const EnemyMind* EnemyMind_Peek(int slot) {
    return slot >= 0 && slot < kEnemies && s_minds[slot].kind >= 0 ? &s_minds[slot] : nullptr;
}

EnemyMind* EnemyMind_Of(void) {
    const int i = IndexNow();
    if (i < 0) return NULL;
    EnemyMind& m = s_minds[i];
    const Entity& e = *ENTITY;
    if (m.kind != e.id) {
        std::memset(&m, 0, sizeof(m));
        m.kind = e.id;
        m.health = e.health;
        m.seed = (unsigned)g_RandSeed * 2654435761u + (unsigned)i * 40503u + 7u;
        // Spread over the whole range within a room, so neighbours always differ.
        unsigned mix = (unsigned)g_RandSeed + (unsigned)(g_stageId * 64 + g_roomId) * 2654435761u;
        mix = (mix ^ mix >> 15) * 2246822519u; mix ^= mix >> 13;
        const float nature = (float)(mix >> 8) / 16777216.0f + i * 0.618034f;
        m.nature = nature - std::floor(nature);
        m.side = EnemyMind_Random(&m) < 0.5f ? -1 : 1;
        m.knownTick = m.loudTick = m.planTick = m.slotTick = m.readyTick = m.strikeTick = -10000;
        m.phaseTick = s_tick;
        m.known[0] = (float)At(e)[0]; m.known[1] = (float)At(e)[2];
    }
    if (!EnemyMind_Enabled() || ModernCamera_Cutscene() || RoomCluster_OnStairs() || RoomCluster_OnTheWay()) {
        if (m.state == EnemyMind::Hunt) Know(&m);     // it follows by the stairs' own rules
        return NULL;
    }
    return &m;
}

float EnemyMind_Random(EnemyMind* m) {
    m->seed = m->seed * 1664525u + 1013904223u;
    return (float)(m->seed >> 8) / 16777216.0f;
}

float EnemyMind_PlayerDistance(void) {
    const float dx = (float)(PlayerAt()[0] - At(*ENTITY)[0]), dz = (float)(PlayerAt()[2] - At(*ENTITY)[2]);
    return std::sqrt(dx * dx + dz * dz);
}

int EnemyMind_AngleTo(float x, float z) {
    const float a = std::atan2(-(z - At(*ENTITY)[2]), x - At(*ENTITY)[0]) * 2048.0f / kPi;
    const int left = ((int)std::floor(a + 0.5f) - ENTITY->angle) & 4095;
    return left >= 2048 ? left - 4096 : left;
}

bool EnemyMind_PlayerMovesQuietly(void) { return s_tick - s_noiseTick > 5; }

void EnemyMind_Sense(EnemyMind* m, const EnemySenses& senses) {
    const bool away = RoomCluster_PlayerAway();
    const float distance = away ? 1e9f : EnemyMind_PlayerDistance();
    const int off = std::abs(EnemyMind_AngleTo((float)PlayerAt()[0], (float)PlayerAt()[2]));
    if (away) m->sees = false;
    else if ((s_tick + IndexNow()) % 4 == 0 || distance < 1500.0f)
        m->sees = distance < senses.sight && (off < senses.halfAngle || distance < senses.close ||
                  (m->state == EnemyMind::Hunt && distance < 4500.0f)) && !WallBetween();
    // Busy with a motion of the original's it does not listen: it hears the noise right after.
    const int unheard = s_tick - m->senseTick < 45 ? s_tick - m->senseTick : 45;
    const bool heard = !away && s_tick - s_noiseTick <= (unheard > 1 ? unheard : 1) && distance < s_noise;
    m->senseTick = s_tick;
    const bool hurt = ENTITY->health < m->health;
    m->health = ENTITY->health;
    if (std::hypot(At(*ENTITY)[0] - m->at[0], At(*ENTITY)[2] - m->at[1]) > 15.0f) {
        m->at[0] = (float)At(*ENTITY)[0]; m->at[1] = (float)At(*ENTITY)[2]; m->stillTick = s_tick;
    }

    switch (m->state) {
    case EnemyMind::Calm:
    case EnemyMind::Search:
        if (hurt || (heard && m->state == EnemyMind::Search)) { Know(m); Enter(m, EnemyMind::Hunt); }
        else if (m->sees || heard) {
            Know(m);
            Enter(m, m->state == EnemyMind::Search ? EnemyMind::Hunt : EnemyMind::Notice);
            const float far1 = distance / (senses.sight > 1 ? senses.sight : 1);
            m->count = senses.react[0] + (int)((senses.react[1] - senses.react[0]) * (far1 > 1 ? 1 : far1)) + (int)(EnemyMind_Random(m) * 12);
        } else if (m->state == EnemyMind::Search && s_tick - m->since > senses.searchTicks) Enter(m, EnemyMind::Calm);
        break;
    case EnemyMind::Notice:
        if (m->sees || heard) Know(m);
        if (hurt || distance < 1500.0f || s_tick - m->since >= m->count) Enter(m, EnemyMind::Hunt);
        break;
    case EnemyMind::Hunt:
        if (m->sees || heard || hurt || (!away && s_tick - m->knownTick <= senses.remember)) {
            const int before = m->knownTick;
            Know(m);
            if (!m->sees && !heard && !hurt) m->knownTick = before;   // a guess, it runs out
        } else {
            const float dx = m->known[0] - At(*ENTITY)[0], dz = m->known[1] - At(*ENTITY)[2];
            const bool arrived = dx * dx + dz * dz < 900.0f * 900.0f || EnemyMind_WayEnds(m) || (!m->reaches && s_tick - m->planTick < 30 &&
                                 std::hypot(m->next[0] - At(*ENTITY)[0], m->next[1] - At(*ENTITY)[2]) < 400.0f);
            if (arrived || s_tick - m->knownTick > 450) Enter(m, EnemyMind::Search);
        }
        break;
    }
}

bool EnemyMind_WayEnds(const EnemyMind* m) {
    return !m->reaches && s_tick - m->planTick < 30 && s_tick - m->stillTick > 12;
}

void EnemyMind_WalkTo(EnemyMind* m, float x, float z) {
    const float moved = std::hypot(x - m->goal[0], z - m->goal[1]);
    const float ahead = std::hypot(m->next[0] - At(*ENTITY)[0], m->next[1] - At(*ENTITY)[2]);
    const int age = s_tick - m->planTick;
    const bool old = age > 18 || (age > 5 && (moved > 500.0f || ahead < 350.0f)) || age < 0;
    if (!old && !(age > 1000)) { if (m->reaches && m->left - 1 <= ahead + 1) { m->next[0] = x; m->next[1] = z; m->goal[0] = x; m->goal[1] = z; } return; }
    if (s_plans >= 2 && age < 60) return;      // two plans a tick are enough for a room full of them
    ++s_plans;
    if (moved > 500.0f) m->stillTick = s_tick;  // somewhere else: it tries again
    m->goal[0] = x; m->goal[1] = z; m->planTick = s_tick;
    EnemyNavCrowd crowd[12];
    int crowds = 0;
    for (int i = 0; i < kEnemies && crowds < 12; ++i) {
        const Entity& e = g_EnemiesList[i];
        if (&e == ENTITY || !(e.status_flags & 1) || e.health < 0 || e.id >= NPC_ENTITIES_IDS || (e.status_flags & 2)) continue;
        if (std::abs(At(e)[1] - At(*ENTITY)[1]) > 800) continue;
        if (std::hypot((float)At(e)[0] - x, (float)At(e)[2] - z) < 700.0f) continue;   // it stands on the goal itself
        crowd[crowds].x = (float)At(e)[0]; crowd[crowds].z = (float)At(e)[2]; ++crowds;
    }
    EnemyNav* nav = NavNow();
    if (!nav || nav->Empty()) { m->next[0] = x; m->next[1] = z; m->reaches = true; m->left = EnemyMind_PlayerDistance(); return; }
    m->reaches = nav->Way((float)At(*ENTITY)[0], (float)At(*ENTITY)[2], x, z, crowd, crowds, m->next, &m->left);
}

bool EnemyMind_FloorFree(float x, float z) { EnemyNav* n = NavNow(); return !n || n->Empty() || n->Free(x, z); }
bool EnemyMind_FloorStraight(float ax, float az, float bx, float bz) { EnemyNav* n = NavNow(); return !n || n->Empty() || n->Straight(ax, az, bx, bz); }
bool EnemyMind_FloorNearest(float x, float z, float reach, float out[2]) {
    EnemyNav* n = NavNow();
    if (!n || n->Empty()) { out[0] = x; out[1] = z; return true; }
    return n->Nearest(x, z, reach, out);
}

bool EnemyMind_Crowded(float reach) {
    for (int i = 0; i < kEnemies; ++i) {
        const Entity& e = g_EnemiesList[i];
        if (&e == ENTITY || !(e.status_flags & 1) || e.health < 0 || e.id >= NPC_ENTITIES_IDS || std::abs(At(e)[1] - At(*ENTITY)[1]) > 800) continue;
        if (std::hypot((float)At(e)[0] - At(*ENTITY)[0], (float)At(e)[2] - At(*ENTITY)[2]) < reach) return true;
    }
    return false;
}

bool EnemyMind_HoleTaken(int behavior, float reach) {
    if (!EnemyMind_Of()) return false;
    for (int i = 0; i < kEnemies; ++i) {
        const Entity& e = g_EnemiesList[i];
        if (&e == ENTITY || !(e.status_flags & 1) || e.health < 0 || e.id != ENTITY->id || e.action_behavior != behavior) continue;
        const float x = (float)(At(e)[0] - At(*ENTITY)[0]), y = (float)(At(e)[1] - At(*ENTITY)[1]), z = (float)(At(e)[2] - At(*ENTITY)[2]);
        if (std::sqrt(x * x + y * y + z * z) < reach) return true;
    }
    return false;
}

void EnemyMind_KeepApart(const EnemyMind* m, float reach, int* turn, float* pace) {
    const float mine = std::hypot(m->next[0] - At(*ENTITY)[0], m->next[1] - At(*ENTITY)[2]);
    float push = 0;
    *pace = 1.0f;
    for (int i = 0; i < kEnemies; ++i) {
        const Entity& e = g_EnemiesList[i];
        if (&e == ENTITY || !(e.status_flags & 1) || e.health < 0 || e.id >= NPC_ENTITIES_IDS || std::abs(At(e)[1] - At(*ENTITY)[1]) > 800) continue;
        const float distance = std::hypot((float)At(e)[0] - At(*ENTITY)[0], (float)At(e)[2] - At(*ENTITY)[2]);
        if (distance >= reach) continue;
        const int side = EnemyMind_AngleTo((float)At(e)[0], (float)At(e)[2]);
        if (std::abs(side) > 1250) continue;                 // behind: its own business
        const float near1 = 1.0f - distance / reach;
        push += (side >= 0 ? -1.0f : 1.0f) * near1 * 900.0f;
        const float theirs = std::hypot(m->next[0] - At(e)[0], m->next[1] - At(e)[2]);
        if (theirs < mine || (theirs == mine && i < IndexNow())) *pace = std::min(*pace, 0.35f + 0.65f * distance / reach);
    }
    *turn = (int)(push > 600 ? 600 : push < -600 ? -600 : push);
}

EnemyRoom EnemyMind_KeepOut(float room, float away[2], float most, bool held) {
    int* t = ENTITY->scaMatrixData.localMatrix.t;
    float nearest = room, dx = 0, dz = 0, theirs = 0;
    for (int i = 0; i < kEnemies; ++i) {
        const Entity& e = g_EnemiesList[i];
        if (&e == ENTITY || !(e.status_flags & 1) || e.health < 0 || e.id >= NPC_ENTITIES_IDS || std::abs(At(e)[1] - t[1]) > 1500) continue;
        const float x = (float)(t[0] - At(e)[0]), z = (float)(t[2] - At(e)[2]), d = std::hypot(x, z);
        if (d >= nearest) continue;
        nearest = d;
        theirs = std::hypot((float)At(e)[0] - PlayerAt()[0], (float)At(e)[2] - PlayerAt()[2]);
        dx = d > 1 ? x / d : (IndexNow() & 1 ? 1.0f : -1.0f); dz = d > 1 ? z / d : 0.0f;
    }
    if (nearest >= room) return EnemyRoomClear;
    const bool mine = EnemyMind_PlayerDistance() < theirs;
    // Straight away from it, or along it when a wall is there.
    const float push = std::min(most, room - nearest);
    // Nearer to a wall than the way finder walks, it may still move: the caller's own
    // room collision holds it.
    const bool pressed = held && !EnemyMind_FloorFree((float)t[0], (float)t[2]);
    static const float turns[5] = {0, 0.8f, -0.8f, 1.4f, -1.4f};
    away[0] = (float)t[0]; away[1] = (float)t[2];
    for (float turn : turns) {
        const float c = std::cos(turn), s = std::sin(turn), ux = dx * c - dz * s, uz = dx * s + dz * c;
        if (!pressed && !EnemyMind_FloorFree(t[0] + ux * push, t[2] + uz * push)) continue;
        t[0] += (int)(ux * push); t[2] += (int)(uz * push);
        for (float reach = 1600.0f; reach >= 400.0f; reach -= 400.0f)
            if (EnemyMind_FloorStraight((float)t[0], (float)t[2], t[0] + ux * reach, t[2] + uz * reach)) {
                away[0] = t[0] + ux * reach; away[1] = t[2] + uz * reach;
                break;
            }
        break;
    }
    return mine ? EnemyRoomMine : EnemyRoomTheirs;
}

void EnemyMind_Drift(float room) {
    if (!EnemyMind_Of() || ENTITY->health < 0) return;
    if (g_playerEntity.isBeingAttackedFlag != 0) {       // the nearest holds the player
        const float mine = EnemyMind_PlayerDistance();
        bool nearer = false;
        for (int i = 0; i < kEnemies; ++i) {
            const Entity& e = g_EnemiesList[i];
            nearer |= &e != ENTITY && (e.status_flags & 1) && e.health >= 0 && e.id == ENTITY->id &&
                      std::hypot((float)At(e)[0] - PlayerAt()[0], (float)At(e)[2] - PlayerAt()[2]) < mine;
        }
        if (!nearer) return;
    }
    float away[2];
    // As fast as it moves itself, or two on the same way would stay in each other.
    EnemyMind_KeepOut(room, away, std::max(40.0f, std::min(200.0f, 1.3f * (float)(short)ENTITY->move_speed_current)), true);
}

void EnemyMind_HuntGoal(EnemyMind* m, float ring, bool waits, float out[2]) {
    out[0] = m->known[0]; out[1] = m->known[1];
    const float ax = At(*ENTITY)[0] - m->known[0], az = At(*ENTITY)[2] - m->known[1];
    const float distance = std::hypot(ax, az);
    if (distance < 1.0f || !m->sees) return;             // to the place it knows, nothing fancy
    if (!waits || distance > kTurnReach) {
        // From its own side while there is room; straight at the end.
        if (distance < 2600.0f) return;
        const float turn = m->side * (0.35f + 0.45f * m->nature), reach = distance * 0.55f;
        const float c = std::cos(turn), s = std::sin(turn);
        const float x = m->known[0] + (ax * c - az * s) / distance * reach, z = m->known[1] + (ax * s + az * c) / distance * reach;
        if (EnemyMind_FloorFree(x, z) && EnemyMind_FloorStraight(x, z, out[0], out[1]) &&
            EnemyMind_FloorStraight((float)At(*ENTITY)[0], (float)At(*ENTITY)[2], x, z)) { out[0] = x; out[1] = z; }
        return;
    }
    // A waiting place on the ring, away from the others.
    const bool moved = m->slot && std::fabs(std::hypot(m->place[0] - m->known[0], m->place[1] - m->known[1]) - ring) > 700.0f;
    if (!m->slot || moved || s_tick - m->slotTick > 120) {
        float best = 1e9f;
        const float from = std::atan2(az, ax);
        for (int k = 0; k < 12; ++k) {
            const float a = from + (k + 1) / 2 * (k & 1 ? 1.0f : -1.0f) * (kPi / 6);
            const float x = m->known[0] + std::cos(a) * ring, z = m->known[1] + std::sin(a) * ring;
            if (!EnemyMind_FloorFree(x, z) || !EnemyMind_FloorStraight(x, z, m->known[0], m->known[1])) continue;
            float price = std::hypot(x - At(*ENTITY)[0], z - At(*ENTITY)[2]);
            for (int i = 0; i < kEnemies; ++i) {
                const Entity& e = g_EnemiesList[i];
                if (&e == ENTITY || !(e.status_flags & 1) || e.health < 0) continue;
                const float ox = s_minds[i].slot ? s_minds[i].place[0] : (float)At(e)[0];
                const float oz = s_minds[i].slot ? s_minds[i].place[1] : (float)At(e)[2];
                const float d = std::hypot(x - ox, z - oz);
                if (d < 2200.0f) price += (2200.0f - d) * 2.5f;
            }
            if (price < best) { best = price; m->place[0] = x; m->place[1] = z; }
        }
        m->slot = best < 1e8f;
        m->slotTick = s_tick;
    }
    if (m->slot) { out[0] = m->place[0]; out[1] = m->place[1]; }
    else if (distance < ring + 600.0f) { out[0] = (float)At(*ENTITY)[0]; out[1] = (float)At(*ENTITY)[2]; }   // a corridor: behind the others
}

int EnemyMind_PlayerFacing(void) {
    const float a = std::atan2(-(float)(At(*ENTITY)[2] - PlayerAt()[2]), (float)(At(*ENTITY)[0] - PlayerAt()[0])) * 2048.0f / kPi;
    const int off = ((int)std::floor(a + 0.5f) - g_playerEntity.directionAngle) & 4095;
    return off >= 2048 ? off - 4096 : off;
}

bool EnemyMind_ClearRun(const EnemyMind* m) {
    const float x = (float)At(*ENTITY)[0], z = (float)At(*ENTITY)[2], dx = m->known[0] - x, dz = m->known[1] - z;
    const float distance = std::hypot(dx, dz), stop = RadiusOf(*ENTITY) + 500.0f;
    if (!m->sees) return false;
    if (distance <= stop + 100.0f) return true;
    const float share = (distance - stop) / distance;
    return EnemyMind_FloorStraight(x, z, x + dx * share, z + dz * share);
}

bool EnemyMind_AimedAt(void) {
    const int act = g_playerEntity.action_behavior;
    return act >= 0x12 && act <= 0x1a && g_playerEntity.isBeingAttackedFlag == 0 && std::abs(EnemyMind_PlayerFacing()) < 140;
}

bool EnemyMind_FlankGoal(EnemyMind* m, float ring, EnemyFlank way, float out[2]) {
    const float x0 = m->known[0], z0 = m->known[1];
    const float dx = At(*ENTITY)[0] - x0, dz = At(*ENTITY)[2] - z0, from = std::atan2(dz, dx);
    if (m->slot && s_tick - m->slotTick < 40 && std::hypot(m->place[0] - At(*ENTITY)[0], m->place[1] - At(*ENTITY)[2]) > 900.0f) {
        out[0] = m->place[0]; out[1] = m->place[1];
        return true;
    }
    const float facing = -g_playerEntity.directionAngle * kPi / 2048.0f;       // in plan angles
    float best = 1e9f;
    for (int k = 0; k < 16; ++k) {
        const float turn = (k + 1) / 2 * (k & 1 ? 1.0f : -1.0f) * (kPi / 8), a = from + turn;
        float price;
        if (way == EnemyFlankAway) price = std::fabs(turn) * 1000.0f;
        else if (way == EnemyFlankCircle) price = turn * m->side < 0.3f ? 1e9f : std::fabs(turn * m->side - 0.8f) * 1000.0f;
        else {
            float off = std::fabs(std::remainder(a - facing, 2 * kPi));       // 0: in front of the player
            price = std::fabs(turn) * ring * 0.7f + (off < 1.3f ? (1.3f - off) * 6000.0f : 0.0f);
        }
        for (int shorter = 0; shorter < 3 && price < best; ++shorter) {
            const float r = ring * (1.0f - 0.18f * shorter), x = x0 + std::cos(a) * r, z = z0 + std::sin(a) * r;
            if (!EnemyMind_FloorFree(x, z) || !EnemyMind_FloorStraight(x, z, x0, z0)) continue;
            if (std::hypot(x - At(*ENTITY)[0], z - At(*ENTITY)[2]) < 700.0f) continue;
            float crowd = 0;
            for (int i = 0; i < kEnemies; ++i) {
                const Entity& e = g_EnemiesList[i];
                if (&e == ENTITY || !(e.status_flags & 1) || e.health < 0) continue;
                const float d = std::hypot(x - At(e)[0], z - At(e)[2]);
                if (d < 1800.0f) crowd += 1800.0f - d;
            }
            if (price + crowd >= best) break;
            best = price + crowd; m->place[0] = x; m->place[1] = z;
        }
    }
    m->slot = best < 9e8f;
    m->slotTick = s_tick;
    if (!m->slot) { if (way == EnemyFlankCircle) m->side = -m->side; return false; }     // a wall: the other way round
    out[0] = m->place[0]; out[1] = m->place[1];
    return true;
}

bool EnemyMind_SearchGoal(EnemyMind* m, float out[2]) {
    if (m->searched >= 4) return false;
    ++m->searched;
    for (int tries = 0; tries < 16; ++tries) {
        float x, z;
        if (m->searched == 1 && tries < 4 && (m->heading[0] != 0 || m->heading[1] != 0)) {   // the way the player went
            const float reach = 3600.0f - tries * 800.0f;
            x = m->known[0] + m->heading[0] * reach; z = m->known[1] + m->heading[1] * reach;
        } else {
            const float a = EnemyMind_Random(m) * 2 * kPi, reach = 1500.0f + EnemyMind_Random(m) * 2500.0f;
            // about the place, or, when that is out of reach, about itself
            const bool there = tries < 6;
            x = (there ? m->known[0] : At(*ENTITY)[0]) + std::cos(a) * reach; z = (there ? m->known[1] : At(*ENTITY)[2]) + std::sin(a) * reach;
        }
        float free[2] = {x, z};                 // a corridor is narrow: the floor beside the place will do
        if (!EnemyMind_FloorFree(x, z) && !EnemyMind_FloorNearest(x, z, 1200.0f, free)) continue;
        if (std::hypot(free[0] - At(*ENTITY)[0], free[1] - At(*ENTITY)[2]) < 1000.0f) continue;
        EnemyNav* nav = NavNow();
        float next[2], length;
        if (nav && !nav->Empty() && !nav->Way((float)At(*ENTITY)[0], (float)At(*ENTITY)[2], free[0], free[1], nullptr, 0, next, &length)) continue;
        out[0] = free[0]; out[1] = free[1];
        return true;
    }
    return false;
}

bool EnemyMind_InPicture(const Entity* e) {
    float from[3], to[3];
    if (!ModernCamera_GetView(from, to)) return true;
    int t[3] = {At(*e)[0], At(*e)[1], At(*e)[2]};
    const float vx = to[0] - from[0], vz = to[2] - from[2], x = t[0] - from[0], z = t[2] - from[2];
    const float a = std::hypot(vx, vz), b = std::hypot(x, z);
    return a < 1 || b < 1 || (vx * x + vz * z) / (a * b) > 0.77f;      // 40 degrees to each side
}

void EnemyMind_Voice(EnemyMind* m, int sound) {
    Snd_em((unsigned char)sound);
    m->loudTick = s_tick;
}

bool EnemyMind_PlayerFree(void) { return g_playerEntity.isBeingAttackedFlag == 0 && s_tick - s_heldTick >= kGrace; }

bool EnemyMind_MayStrike(EnemyMind* m, int sound) {
    if (!m->attacker || !EnemyMind_PlayerFree()) return false;
    const int quiet = s_tick - m->loudTick;
    if (EnemyMind_InPicture(ENTITY) || (quiet >= 18 && quiet < 100)) { m->strikeTick = s_tick; return true; }
    if (quiet < 18) return false;
    EnemyMind_Voice(m, sound);
    return false;
}

bool EnemyMind_Steer(int most) {
    EnemyMind* m = EnemyMind_Of();
    if (!m || RoomCluster_PlayerAway()) return false;
    EnemyMind_WalkTo(m, (float)PlayerAt()[0], (float)PlayerAt()[2]);
    int aside; float share;
    EnemyMind_KeepApart(m, 900.0f, &aside, &share);
    const int left = EnemyMind_AngleTo(m->next[0], m->next[1]) + aside;
    ENTITY->angle = (short)((ENTITY->angle + (left > most ? most : left < -most ? -most : left)) & 4095);
    return true;
}

bool EnemyMind_AllowStrike(int sound) {
    EnemyMind* m = EnemyMind_Of();
    if (!m) return true;
    if (!EnemyMind_PlayerFree()) return false;
    int others = 0;
    for (int i = 0; i < kEnemies; ++i) {
        const Entity& e = g_EnemiesList[i];
        others += &e != ENTITY && (e.status_flags & 1) && e.health >= 0 && s_minds[i].kind == e.id && s_tick - s_minds[i].strikeTick < kStrike;
    }
    if (others >= kAttackers) return false;
    if (!EnemyMind_InPicture(ENTITY)) {
        if (s_tick - m->loudTick >= 100) EnemyMind_Voice(m, sound);
        if (s_tick - m->loudTick < 18) return false;
    }
    m->strikeTick = s_tick;
    return true;
}
