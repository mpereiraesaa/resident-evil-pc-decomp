// QaMode.cpp - port addition: an automated play-test mode for the Room3D rooms.
//
// RE1_QA=1 empties the rooms and quiets them: cmd_enemy_set spawns nothing
// and cmd_scd_event_create starts no room events (cutscenes, scripted
// sequences; the camera locks their init scripts set are released), so a
// play-test session walks every room undisturbed and in control.
//
// RE1_QA_PLAN=<file> adds an autopilot. The plan lists rooms, each with the
// waypoints to visit:
//
//     room 1 06
//     wp 14600 5000
//     via 13100 7000
//     wp 12000 9000
//     look 12000 9000 15000 -3000 9000 1500 -0.2
//     room 1 05
//     wp ...
//
// "wp" lines are the stops that are photographed (numbered from 0 in plan
// order); "via" lines are route corners walked through on the way, so legs
// stay clear of the room's obstacles (tools/qa_plan.py routes them; the
// route closes into a loop).
//
// For each room in turn the autopilot changes to it (as the debug menu's
// ROOM CHANGE does, if the player is not already there), then walks its
// waypoints twice: first under the fixed cameras, then under the modern
// follow camera. It turns the player toward each waypoint and holds forward -
// the game's own movement and RDT collision decide where he can go, so the
// walk follows the paths of the original game. A waypoint reached within
// kReach is photographed (the fixed camera's shot; four modern views: behind,
// right, front and left of the player); one the player stops making progress
// toward is logged as blocked. A walk starts at the waypoint nearest the
// player and follows the plan's order from there. Frames are named
// qa-s<stage>-r<room>-w<NN>-v<view>.ppm (view f = fixed camera); the log
// carries "[qa] ..." lines and ends with "[qa] done".
#include "../Globals.h"
#include "PlayBot.h"
#include "../DebugPrint.h"
#include "BioCard.h"
#include <cmath>
#include <cstdio>
#include <cstdlib>
#include <cstring>
#include <vector>

extern char g_testShotName[64];                               // ModernCamera.cpp / MarniDX.cpp
bool ModernCamera_GetView(float from[3], float to[3]);
bool ModernCamera_Active(void);                               // ModernCamera.cpp
void ModernCamera_SetQaLook(bool on, float tx, float ty, float tz, float distance, float pitch);
void ModernCamera_SetQaView(bool on, float yawOffset);        // ModernCamera.cpp
bool DebugRoomChange_Request(int stage, int room, const int* at = 0);   // DebugMenu.cpp
void Room3D_SetSourceView(bool on);                           // Room3D.cpp
extern int g_debugMenuOpen;                                   // DebugMenu.cpp

namespace {

const float kPi = 3.14159265358979f;
const int kStartTicks = 45;        // let the placement and camera settle first
const int kReach = 300;            // close enough to a waypoint
const int kViaReach = 250;         // route corners (legs keep 600 from obstacles; running overshoots less)
const int kStallTicks = 60;        // no progress for this long: blocked
const int kRunDistance = 900;      // run until this close to a stop
const int kSettleTicks = 10;
const int kViewTicks = 14;         // camera ease time per modern view
const int kRoomChangeTicks = 900;  // give up on a room that never loads
const float kViews[4] = { 0.0f, kPi * 0.5f, kPi, -kPi * 0.5f };

// Port addition: look stops carry an explicit target and fixed boom.
struct Waypoint {
    int x, z, stop;
    float tx = 0, ty = 0, tz = 0, distance = 0, pitch = 0;
};   // stop: photographed stop index, -1 via
struct Room { int stage, room; std::vector<Waypoint> points; std::vector<Waypoint> looks; };

enum Phase { kChangeRoom, kWaiting, kWalking, kSettling, kShooting, kDone };

bool s_loaded = false;
std::vector<Room> s_rooms;
size_t s_roomIndex = 0;
int s_pass = 0;                    // 0 fixed cameras, 1 modern camera
std::vector<size_t> s_order;       // waypoint indices for this walk
size_t s_step = 0;                 // position in s_order
Phase s_phase = kChangeRoom;
int s_ticks = 0;
int s_bestDistance = 0;
int s_stall = 0;
int s_view = 0;
bool s_requested = false;
int s_messageTicks = 0;             // ticks a script message has held the player
bool s_turbo = false;
bool s_shotPending = false;        // hold the photographed pose until the backend clears its name
bool s_shotEndsStop = false;       // fixed/fallback shot advances the route, not the orbit
int s_sourceView = -1;              // view whose source frame is being taken              // set once the first plan room is reached

// RE1_QA_SOURCE=1: after the modern "behind" view, also photograph it as the
// source view (view s0: faces coloured by the camera or tile that paints them).
bool SourceShots(void)
{
    static const char* value = std::getenv("RE1_QA_SOURCE");
    return value != NULL && (value[0] == '1' || value[0] == '2');
}

bool QaEnabled(void)
{
    static const char* value = std::getenv("RE1_QA");
    return value != NULL && value[0] == '1';
}

// Port-only observation fixtures own their scripted-camera lock when no
// autopilot is running. Ordinary QA still releases locks left by quieted events.
void ReleaseInitCameraLock(bool hasAutopilot)
{
    const char* commands = std::getenv("RE1_GAMEPLAY_TEST_FILE");
    if (hasAutopilot || commands == NULL || commands[0] == '\0')
        g_main_state_flags &= ~MSF_CAMERA_LOCK;
}

// Shared with the 32-bit headless parser regression; reject malformed or
// non-finite fields rather than letting an incomplete pose reach the renderer.
bool ParseLook(const char* line, Waypoint& point)
{
    Waypoint w = {};
    int end = 0;
    if (std::sscanf(line, " look %d %d %f %f %f %f %f %n", &w.x, &w.z,
                    &w.tx, &w.ty, &w.tz, &w.distance, &w.pitch, &end) != 7 || end == 0)
        return false;
    if (line[end] && line[end] != '#') return false;
    if (!std::isfinite(w.tx) || !std::isfinite(w.ty) || !std::isfinite(w.tz) ||
        !std::isfinite(w.distance) || !std::isfinite(w.pitch) ||
        w.distance <= 0 || std::fabs(w.pitch) >= kPi * 0.5f ||
        w.x < -32768 || w.x > 32767 || w.z < -32768 || w.z > 32767)
        return false;
    point = w;
    return true;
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
    char line[512];
    int stops = 0, looks = 0;
    bool inspecting = false;
    while (std::fgets(line, sizeof(line), file) != NULL) {
        int a = 0, b = 0;
        Waypoint look = {};
        unsigned int room = 0;
        if (std::sscanf(line, "room %d %x", &a, &room) == 2) {
            s_rooms.push_back(Room{ a, (int)room, std::vector<Waypoint>() });
            stops = looks = 0;
            inspecting = false;
        } else if (ParseLook(line, look) && !s_rooms.empty()) {
            inspecting = true;
            look.stop = looks++;
            s_rooms.back().looks.push_back(look);
        } else if (std::sscanf(line, "wp %d %d", &a, &b) == 2 && !s_rooms.empty()) {
            inspecting = false;
            s_rooms.back().points.push_back(Waypoint{ a, b, stops++ });
        } else if (std::sscanf(line, "via %d %d", &a, &b) == 2 && !s_rooms.empty()) {
            (inspecting ? s_rooms.back().looks : s_rooms.back().points).push_back(Waypoint{ a, b, -1 });
        }
    }
    std::fclose(file);
    dbg_printf("[qa] plan: %u rooms\n", (unsigned int)s_rooms.size());
}

const Room& CurrentRoom(void) { return s_rooms[s_roomIndex]; }

bool InRoom(void)
{
    return (int)g_stageId + 1 == CurrentRoom().stage && (int)g_roomId == CurrentRoom().room;
}

bool InControl(void)
{
    if ((g_main_state_flags & (MSF_ROOM_TRANSITION | MSF_DOOR_TRANSITION | MSF_MENU_ACTIVE |
                               MSF_SCREEN_STANDALONE | MSF_PLAYER_DEAD)) != 0)
        return false;
    if ((g_message_flags & 1) == 0) return false;   // paused by a message
    return g_playerEntity.animationId != 8;   // not script-driven
}

int DistanceTo(const Waypoint& w)
{
    const float dx = (float)(w.x - g_playerEntity.position.x);
    const float dz = (float)(w.z - g_playerEntity.position.z);
    return (int)std::sqrt(dx * dx + dz * dz);
}

size_t CurrentIndex(void) { return s_order[s_step]; }
const std::vector<Waypoint>& Points(void) {
    return s_pass == 2 ? CurrentRoom().looks : CurrentRoom().points;
}
const Waypoint& Target(void) { return Points()[CurrentIndex()]; }

void RequestShot(const char* view)
{
    if (s_pass == 2 && std::strcmp(view, "0") == 0) {
        float eye[3], aim[3];
        if (ModernCamera_GetView(eye, aim))
            dbg_printf("[qa] room %d %02X look %d eye=%.3f,%.3f,%.3f target=%.3f,%.3f,%.3f\n",
                CurrentRoom().stage, CurrentRoom().room, Target().stop,
                eye[0], eye[1], eye[2], aim[0], aim[1], aim[2]);
    }
    std::snprintf(g_testShotName, sizeof(g_testShotName), "qa-s%d-r%02X-%c%02d-v%s.ppm",
                  CurrentRoom().stage, CurrentRoom().room, s_pass == 2 ? 'l' : 'w', Target().stop, view);
}

void NextRoom(void)
{
    s_shotPending = false;
    ModernCamera_SetQaView(false, 0.0f);
    ModernCamera_SetQaLook(false, 0, 0, 0, 0, 0);
    ++s_roomIndex;
    s_pass = 0;
    s_phase = s_roomIndex < s_rooms.size() ? kChangeRoom : kDone;
    s_ticks = 0;
    s_requested = false;
    if (s_phase == kDone) dbg_printf("[qa] done\n");
}

// A walk starts at the waypoint nearest the player and follows the plan's
// order from there.
void BeginPass(void)
{
    const std::vector<Waypoint>& points = Points();
    g_bModernCamera = s_pass != 0;
    size_t nearest = 0;
    for (size_t i = 1; i < points.size(); ++i)
        if (DistanceTo(points[i]) < DistanceTo(points[nearest])) nearest = i;
    // Walk the plan's route (with its corners) from the nearest end: a pass
    // that starts where the last one ended walks it backwards rather than
    // wrapping from the last point straight to the first, a leg with no
    // route that ran into walls.
    s_order.clear();
    const size_t n = points.size();
    if (2 * nearest >= n) {
        for (size_t i = nearest + 1; i-- > 0;) s_order.push_back(i);
        for (size_t i = nearest + 1; i < n; ++i) s_order.push_back(i);
    } else {
        for (size_t i = nearest; i < n; ++i) s_order.push_back(i);
        for (size_t i = nearest; i-- > 0;) s_order.push_back(i);
    }
    s_step = 0;
    dbg_printf("[qa] room %d %02X pass %s from x=%d z=%d\n", CurrentRoom().stage,
               CurrentRoom().room, s_pass == 0 ? "fixed" : (s_pass == 1 ? "modern" : "inspect"),
               (int)g_playerEntity.position.x, (int)g_playerEntity.position.z);
}

void StartWalking(void)
{
    s_ticks = 0;
    s_stall = 0;
    if (s_step >= s_order.size()) {
        if (++s_pass < (CurrentRoom().looks.empty() ? 2 : 3)) {
            s_phase = kWaiting;     // settle the new camera mode, then walk again
            g_bModernCamera = true;
        } else {
            NextRoom();
        }
        return;
    }
    s_phase = kWalking;
    s_bestDistance = DistanceTo(Target());
}

// After a modern view's photo (and its source frame): turn to the next
// view, or hand the walk back after the last.
void NextView(void)
{
    if (++s_view < (s_pass == 2 ? 1 : 4)) {
        ModernCamera_SetQaView(true, kViews[s_view]);
    } else {
        ModernCamera_SetQaView(false, 0.0f);
        ModernCamera_SetQaLook(false, 0, 0, 0, 0, 0);
        ++s_step;
        StartWalking();
    }
}

// RequestShot only names a frame: the backend consumes it later in this tick.
// Advancing the route here used to let QaMode_PlayerInput turn the actor toward
// the next stop before that photo, mixing the old camera with a new pose.
// Wait for actual consumption, including frames whose rendering was deferred.
bool FinishPendingShot(void)
{
    if (!s_shotPending) return false;
    if (g_testShotName[0] != '\0') return true;
    s_shotPending = false;
    if (s_shotEndsStop) {
        ++s_step;
        StartWalking();
    } else NextView();
    return true;
}

// Source-ID captures temporarily replace the room's modern lighting. Wait for
// each named backbuffer shot to be consumed before changing that render mode.
void AdvanceSourceShot(void)
{
    if (s_ticks == 1) {
        if (g_testShotName[0] != '\0') { s_ticks = 0; return; }
        Room3D_SetSourceView(true);
    } else if (s_ticks == 3) {
        std::snprintf(g_testShotName, sizeof(g_testShotName), "qa-s%d-r%02X-%c%02d-vs%d.ppm",
                      CurrentRoom().stage, CurrentRoom().room, s_pass == 2 ? 'l' : 'w', Target().stop, s_sourceView);
    } else if (s_ticks >= 5) {
        if (g_testShotName[0] != '\0') { s_ticks = 4; return; }
        Room3D_SetSourceView(false);
        s_sourceView = -1;
        s_ticks = 0;
        NextView();
    }
}

} // namespace

bool QaMode_NoEnemies(void) { return QaEnabled(); }
bool QaMode_NoEvents(void) { return QaEnabled(); }

// The walk counts game ticks, never wall time, so once the test driver's
// key presses have brought the player into the first plan room the session
// runs uncapped: no 30 Hz limiter, no vsync (RE1_QA_TURBO=0 keeps real time).
bool QaMode_Turbo(void)
{
    static const char* value = std::getenv("RE1_QA_TURBO");
    if (PlayBot_Turbo()) return true;   // tools/play_session.py asked for it
    return QaEnabled() && s_turbo && s_phase != kDone && (value == NULL || value[0] != '0');
}

// Once per game tick, after the camera update.
extern bool Room3D_TexturesReady(void);
extern bool Room3D_ModernLightingActive(void); // Port-only QA readiness gate.
void QaMode_Update(void)
{
    int stage, room, at[3];
    if (PlayBot_TakeRoomChange(&stage, &room, at)) { DebugRoomChange_Request(stage, room, at[0] < 0 ? 0 : at); return; }
    if (!QaEnabled()) return;
    // Room init scripts lock the camera for the events they start (the main
    // hall's opening); with events off nothing would release it.
    if (!s_loaded) LoadPlan();
    ReleaseInitCameraLock(!s_rooms.empty());
    if (s_rooms.empty() || s_phase == kDone) return;
    // The test driver reaches the first room through the debug menu and may
    // leave it open (it pauses the game and covers every frame); once the
    // player is in a plan room the walk owns the session.
    if (g_debugMenuOpen != 0 && InRoom()) {
        g_debugMenuOpen = 0;
        dbg_printf("[qa] closed the debug menu\n");
    }
    ++s_ticks;

    // A room script's message pauses the player (message flag bit 0) until a
    // button closes it, which no one presses in a QA session: close it after
    // a second, as the player would.
    if (InRoom() && (g_menu_choice_id & 0x80) != 0 && (g_message_flags & 1) == 0) {
        if (++s_messageTicks > 30) {
            g_menu_choice_id = (unsigned char)(g_menu_choice_id & 0x7f);
            g_message_flags = g_messageFlagsBackup;
            s_messageTicks = 0;
            dbg_printf("[qa] room %d %02X: closed a script message\n", CurrentRoom().stage,
                       CurrentRoom().room);
        }
    } else {
        s_messageTicks = 0;
    }

    if (s_phase == kChangeRoom) {
        // A room whose arrival is scripted (the player held in animation 8
        // until an event releases him) never hands control back with room
        // events off: release him after two seconds in the room.
        if (InRoom() && !InControl() && g_playerEntity.animationId == 8 && s_ticks > 60 &&
            (g_main_state_flags & (MSF_ROOM_TRANSITION | MSF_DOOR_TRANSITION | MSF_MENU_ACTIVE |
                                   MSF_SCREEN_STANDALONE | MSF_PLAYER_DEAD)) == 0) {
            g_playerEntity.animationId = 0;
            dbg_printf("[qa] room %d %02X: released the script-held player\n", CurrentRoom().stage,
                       CurrentRoom().room);
        }
        if (InRoom() && InControl()) {
            s_turbo = true;
            s_phase = kWaiting;
            s_ticks = 0;
            return;
        }
        if (!s_requested && InControl() && s_ticks > 30) {
            s_requested = true;
            g_bModernCamera = false;
            if (!DebugRoomChange_Request(CurrentRoom().stage - 1, CurrentRoom().room)) {
                dbg_printf("[qa] room %d %02X skipped: not selectable\n", CurrentRoom().stage,
                           CurrentRoom().room);
                NextRoom();
            }
            return;
        }
        if (s_ticks > kRoomChangeTicks) {
            dbg_printf("[qa] room %d %02X skipped: never reached (in room %d, state flags 0x%08x)\n",
                       CurrentRoom().stage, CurrentRoom().room, InRoom() ? 1 : 0,
                       (unsigned int)g_main_state_flags);
            NextRoom();
        }
        return;
    }
    if (!InRoom() || !InControl()) {
        if (!InRoom() && s_ticks > kRoomChangeTicks) {
            dbg_printf("[qa] room %d %02X left unexpectedly\n", CurrentRoom().stage, CurrentRoom().room);
            NextRoom();
        }
        return;
    }

    switch (s_phase) {
    case kWaiting:
        // Lighting inspection must not credit provisional first-use shading.
        // Gameplay and rendering continue while its isolated worker prepares.
        if (CurrentRoom().points.empty() && s_pass < 2) s_pass = 2;
        if (const char* wait=std::getenv("RE1_QA_WAIT_LIGHTING")){
            if(wait[0]=='1' && s_pass>0){
                g_bModernCamera=true; // room-change setup temporarily selected fixed view
                if(!Room3D_ModernLightingActive() || !Room3D_TexturesReady())break;
            }
        }
        if (s_ticks >= kStartTicks) {
            if (Points().empty()) { NextRoom(); break; }
            BeginPass();
            StartWalking();
        }
        break;
    case kWalking: {
        const int distance = DistanceTo(Target());
        if (Target().stop < 0 && distance <= kViaReach) {
            ++s_step;               // route corner: walk on
            StartWalking();
            break;
        }
        if (Target().stop >= 0 && distance <= (s_pass == 2 ? 80 : kReach)) {
            dbg_printf("[qa] room %d %02X pass %d %s %d reached x=%d z=%d ticks=%d\n",
                       CurrentRoom().stage, CurrentRoom().room, s_pass, s_pass == 2 ? "look" : "wp", Target().stop,
                       (int)g_playerEntity.position.x, (int)g_playerEntity.position.z, s_ticks);
            s_phase = kSettling;
            s_ticks = 0;
            s_view = 0;
            break;
        }
        if (distance < s_bestDistance - 40) {
            s_bestDistance = distance;
            s_stall = 0;
        } else if (++s_stall > kStallTicks) {
            if (Target().stop < 0) {
                dbg_printf("[qa] room %d %02X pass %d via blocked at x=%d z=%d (target %d %d)\n",
                           CurrentRoom().stage, CurrentRoom().room, s_pass,
                           (int)g_playerEntity.position.x, (int)g_playerEntity.position.z,
                           Target().x, Target().z);
            } else {
                dbg_printf("[qa] room %d %02X pass %d %s %d blocked at x=%d z=%d (target %d %d, %d away;"
                           " y=%d anim=%d frame=%d behavior=%d state=%d zone=0x%02x speed=%d msg=0x%04x msf=0x%08x)\n",
                           CurrentRoom().stage, CurrentRoom().room, s_pass, s_pass == 2 ? "look" : "wp", Target().stop,
                           (int)g_playerEntity.position.x, (int)g_playerEntity.position.z,
                           Target().x, Target().z, distance, (int)g_playerEntity.position.y,
                           g_playerEntity.animationId, g_playerEntity.animFrameId,
                           g_playerEntity.action_behavior, g_playerEntity.action_state,
                           g_playerEntity.zoneFlags, (int)g_playerEntity.move_speed_current,
                           (unsigned int)g_message_flags, (unsigned int)g_main_state_flags);
                if (s_pass == 2) {
                    ++s_step;  // no fabricated inspection from a blocked pose
                    StartWalking();
                    break;
                }
                // The walk is the gameplay check and is logged as blocked;
                // the stop is still photographed (a gallery reached only
                // through another door, a planner stop past a railing), so
                // every planned part of the room gets looked at.
                // The local matrix translation (entity +0x34 / +0x3C) is the
                // world position the game moves; position is derived from it.
                *(int*)((unsigned char*)&g_playerEntity + 0x34) = Target().x;
                *(int*)((unsigned char*)&g_playerEntity + 0x3c) = Target().z;
                g_playerEntity.position.x = (short)Target().x;
                g_playerEntity.position.z = (short)Target().z;
                s_phase = kSettling;
                s_ticks = 0;
                s_view = 0;
                break;
            }
            ++s_step;
            StartWalking();
        }
        break;
    }
    case kSettling:
        if (s_ticks >= kSettleTicks) {
            s_phase = kShooting;
            s_ticks = 0;
            s_view = 0;
            if (s_pass == 1) ModernCamera_SetQaView(true, kViews[0]);
            if (s_pass == 2) {
                const Waypoint& w = Target();
                ModernCamera_SetQaLook(true, w.tx, w.ty, w.tz, w.distance, w.pitch);
            }
        }
        break;
    case kShooting:
        if (FinishPendingShot()) break;
        if (s_pass == 0 || !ModernCamera_Active()) {
            RequestShot(s_pass == 0 ? "f" : "x");   // x: no modern camera here
            s_shotPending = true;
            s_shotEndsStop = true;
            break;
        }
        // With source shots each view is held after its photo for its
        // source frame (view sN: faces coloured by what paints them) before
        // the camera turns: on at tick 1, photographed on 3, off on 5.
        if (s_sourceView >= 0) {
            AdvanceSourceShot();
            break;
        }
        if (s_ticks >= kViewTicks) {
            char view[4];
            std::snprintf(view, sizeof(view), "%d", s_view);
            RequestShot(view);
            s_ticks = 0;
            if (SourceShots()) s_sourceView = s_view;
            else {
                s_shotPending = true;
                s_shotEndsStop = false;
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
    if (!QaEnabled() || s_rooms.empty() || s_phase == kDone || s_phase == kChangeRoom ||
        s_phase == kWaiting || !InRoom() || !InControl())
        return;
    g_PlayerDpadHeld = (WORD)(g_PlayerDpadHeld & ~0x20f);
    g_PlayerDpadPressed = (WORD)(g_PlayerDpadPressed & ~0xf);
    if (s_phase != kWalking) return;
    const Waypoint& w = Target();
    const float dx = (float)(w.x - g_playerEntity.position.x);
    const float dz = (float)(w.z - g_playerEntity.position.z);
    // Heading t moves the player along (cos t, -sin t).
    const float angle = std::atan2(-dz, dx) * (4096.0f / (2.0f * kPi));
    g_playerEntity.directionAngle = (short)((int)std::lround(angle) & 0xfff);
    WORD held = 1;
    // Run, slowing to a walk only on the final approach to a stop (route
    // corners are run through).
    if (w.stop < 0 || DistanceTo(w) > kRunDistance) held |= 0x200;
    g_PlayerDpadHeld = (WORD)(g_PlayerDpadHeld | held);
}
