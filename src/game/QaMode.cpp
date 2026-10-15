// QaMode.cpp - port addition: an automated play-test mode for the Room3D rooms.
//
// RE1_QA=1 empties the rooms and quiets them: cmd_enemy_set spawns nothing
// and cmd_scd_event_create starts no room events (cutscenes, scripted
// sequences), so a play-test session walks every room undisturbed and in
// control.
//
// RE1_QA_PLAN=<file> adds an autopilot. The plan names one room and a list of
// waypoints:
//
//     room 1 06
//     wp 14600 5000
//     wp 12000 9000
//
// Once the player is in control in that room, the autopilot turns him toward
// each waypoint in turn and holds forward - the game's own movement and RDT
// collision decide where he can actually go, so the walk follows the same
// paths as the original game. A waypoint reached within kReach is
// photographed; one the player stops making progress toward is logged as
// blocked and skipped. Photographs: under the modern camera, four views
// (behind, right, front, left of the player); under a fixed camera, the shot
// the room's own camera gives. Frames are named
// qa-s<stage>-r<room>-w<NN>-v<view>.ppm (view f for the fixed camera) and the
// log carries "[qa] ..." lines, ending with "[qa] done".
#include "../Globals.h"
#include "../DebugPrint.h"
#include <cmath>
#include <cstdio>
#include <cstdlib>
#include <cstring>
#include <vector>

extern char g_testShotName[64];                               // ModernCamera.cpp / MarniDX.cpp
bool ModernCamera_Active(void);                               // ModernCamera.cpp
void ModernCamera_SetQaView(bool on, float yawOffset);        // ModernCamera.cpp

namespace {

const float kPi = 3.14159265358979f;
const int kStartTicks = 45;      // let the door/debug placement settle first
const int kReach = 300;          // close enough to a waypoint
const int kStallTicks = 60;      // no progress for this long: blocked
const int kRunDistance = 2500;   // run when farther than this
const int kSettleTicks = 10;
const int kViewTicks = 14;       // camera ease time per modern view
const float kViews[4] = { 0.0f, kPi * 0.5f, kPi, -kPi * 0.5f };

struct Waypoint { int x, z; };

enum Phase { kWaiting, kWalking, kSettling, kShooting, kDone };

bool s_loaded = false;
int s_stage = -1, s_room = -1;
std::vector<Waypoint> s_points;
size_t s_next = 0;
Phase s_phase = kWaiting;
int s_ticks = 0;          // ticks in the current phase
int s_inRoom = 0;         // ticks in control in the plan's room
int s_bestDistance = 0;
int s_stall = 0;
int s_view = 0;

bool QaEnabled(void)
{
    static const char* value = std::getenv("RE1_QA");
    return value != NULL && value[0] == '1';
}

void LoadPlan(void)
{
    s_loaded = true;
    const char* path = std::getenv("RE1_QA_PLAN");
    if (path == NULL) return;
    FILE* file = std::fopen(path, "r");
    if (file == NULL) {
        dbg_printf("[qa] cannot open plan %s\n", path);
        return;
    }
    char line[128];
    while (std::fgets(line, sizeof(line), file) != NULL) {
        int a = 0, b = 0;
        unsigned int room = 0;
        if (std::sscanf(line, "room %d %x", &a, &room) == 2) {
            s_stage = a;
            s_room = (int)room;
        } else if (std::sscanf(line, "wp %d %d", &a, &b) == 2) {
            s_points.push_back(Waypoint{ a, b });
        }
    }
    std::fclose(file);
    dbg_printf("[qa] plan: stage %d room %02X, %u waypoints\n", s_stage, s_room,
               (unsigned int)s_points.size());
}

bool InControl(void)
{
    if ((g_main_state_flags & (MSF_ROOM_TRANSITION | MSF_DOOR_TRANSITION | MSF_CAMERA_LOCK |
                               MSF_MENU_ACTIVE | MSF_SCREEN_STANDALONE | MSF_PLAYER_DEAD)) != 0)
        return false;
    if (g_playerEntity.animationId == 8) return false;   // script-driven player
    return (int)g_stageId + 1 == s_stage && (int)g_roomId == s_room;
}

int DistanceTo(const Waypoint& w)
{
    const float dx = (float)(w.x - g_playerEntity.position.x);
    const float dz = (float)(w.z - g_playerEntity.position.z);
    return (int)std::sqrt(dx * dx + dz * dz);
}

void RequestShot(const char* view)
{
    std::snprintf(g_testShotName, sizeof(g_testShotName), "qa-s%d-r%02X-w%02u-v%s.ppm",
                  s_stage, s_room, (unsigned int)s_next, view);
}

void StartWalking(void)
{
    s_phase = s_next < s_points.size() ? kWalking : kDone;
    s_ticks = 0;
    s_stall = 0;
    s_bestDistance = s_next < s_points.size() ? DistanceTo(s_points[s_next]) : 0;
    if (s_phase == kDone) {
        ModernCamera_SetQaView(false, 0.0f);
        dbg_printf("[qa] done\n");
    }
}

} // namespace

bool QaMode_NoEnemies(void) { return QaEnabled(); }
bool QaMode_NoEvents(void) { return QaEnabled(); }

// Once per game tick, after the camera update.
void QaMode_Update(void)
{
    if (!QaEnabled()) return;
    // Room init scripts lock the camera for the events they start (the main
    // hall's opening); with events off nothing would release it.
    g_main_state_flags &= ~MSF_CAMERA_LOCK;
    if (!s_loaded) LoadPlan();
    if (s_points.empty() || s_phase == kDone) return;
    if (!InControl()) {
        static int quiet = 0;
        if (++quiet % 90 == 1)
            dbg_printf("[qa] waiting: stage %u room %02X flags %08X anim %u\n",
                       (unsigned int)g_stageId + 1, (unsigned int)g_roomId,
                       (unsigned int)g_main_state_flags, (unsigned int)g_playerEntity.animationId);
        s_inRoom = 0;
        return;
    }
    ++s_ticks;
    switch (s_phase) {
    case kWaiting:
        if (++s_inRoom >= kStartTicks) {
            dbg_printf("[qa] start at x=%d z=%d\n", (int)g_playerEntity.position.x,
                       (int)g_playerEntity.position.z);
            StartWalking();
        }
        break;
    case kWalking: {
        const int distance = DistanceTo(s_points[s_next]);
        if (distance <= kReach) {
            dbg_printf("[qa] wp %u reached x=%d z=%d (target %d %d) ticks=%d\n",
                       (unsigned int)s_next, (int)g_playerEntity.position.x,
                       (int)g_playerEntity.position.z, s_points[s_next].x,
                       s_points[s_next].z, s_ticks);
            s_phase = kSettling;
            s_ticks = 0;
            s_view = 0;
            break;
        }
        if (distance < s_bestDistance - 40) {
            s_bestDistance = distance;
            s_stall = 0;
        } else if (++s_stall > kStallTicks) {
            dbg_printf("[qa] wp %u blocked at x=%d z=%d (target %d %d, %d away)\n",
                       (unsigned int)s_next, (int)g_playerEntity.position.x,
                       (int)g_playerEntity.position.z, s_points[s_next].x,
                       s_points[s_next].z, distance);
            ++s_next;
            StartWalking();
        }
        break;
    }
    case kSettling:
        if (s_ticks >= kSettleTicks) {
            s_phase = kShooting;
            s_ticks = 0;
            s_view = 0;
            if (ModernCamera_Active()) ModernCamera_SetQaView(true, kViews[0]);
        }
        break;
    case kShooting:
        if (!ModernCamera_Active()) {
            RequestShot("f");
            ++s_next;
            StartWalking();
            break;
        }
        if (s_ticks >= kViewTicks) {
            char view[4];
            std::snprintf(view, sizeof(view), "%d", s_view);
            RequestShot(view);
            s_ticks = 0;
            if (++s_view < 4) {
                ModernCamera_SetQaView(true, kViews[s_view]);
            } else {
                ModernCamera_SetQaView(false, 0.0f);
                ++s_next;
                StartWalking();
            }
        }
        break;
    default:
        break;
    }
}

// From the player's input step: while walking, face the waypoint and hold
// forward (running when far); otherwise stand still.
void QaMode_PlayerInput(void)
{
    if (!QaEnabled() || s_points.empty() || s_phase == kWaiting || s_phase == kDone ||
        !InControl())
        return;
    g_PlayerDpadHeld = (WORD)(g_PlayerDpadHeld & ~0x20f);
    g_PlayerDpadPressed = (WORD)(g_PlayerDpadPressed & ~0xf);
    if (s_phase != kWalking) return;
    const Waypoint& w = s_points[s_next];
    const float dx = (float)(w.x - g_playerEntity.position.x);
    const float dz = (float)(w.z - g_playerEntity.position.z);
    // Heading t moves the player along (cos t, -sin t).
    const float angle = std::atan2(-dz, dx) * (4096.0f / (2.0f * kPi));
    g_playerEntity.directionAngle = (short)((int)std::lround(angle) & 0xfff);
    WORD held = 1;
    if (DistanceTo(w) > kRunDistance) held |= 0x200;
    g_PlayerDpadHeld = (WORD)(g_PlayerDpadHeld | held);
}
