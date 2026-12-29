// ModernCamera.cpp - port addition: a third-person follow camera for rooms
// that have a Room3D mesh, in the style of the modern Resident Evil games.
//
// The original game picks one of a room's fixed RDT cameras by zone and draws
// a pre-rendered background behind the actors. Once a room is real geometry
// (Room3D) any viewpoint works, so this module places the camera behind and
// above the player every tick and installs it through the same path the fixed
// cameras use (MatrixToCamera -> g_RoomCameraData), which the actors, the room
// mesh and the camera-relative analogue movement all read.
//
// It steps aside (the fixed camera returns) whenever the room has no mesh,
// during door and room transitions, while a menu or standalone screen owns the
// frame, when the player is dead, and while a script holds the camera
// (MSF_CAMERA_LOCK), so scripted cutscenes keep their authored shots. Room3D
// keeps the same room mesh/materials while those scripted cameras take over.
// The exception is a wide authored shot that frames nobody: there the
// shoulder view stays on, turned towards whoever the scene is about (see
// "Cutscenes" below).
//
// Framing follows Resident Evil 5: a nearly level camera at head height just
// behind the right shoulder, the player standing in the left third.
//
// Controls: the right stick orbits (X) and tilts (Y). With tank controls
// (keyboard / D-pad) the camera eases back behind the player while moving.
// Walls pull the camera in, down to a minimum distance that keeps the player
// framed. A wall the camera still ends up behind (right after a door) faces
// away from it and is culled; furniture and door frames in the way are cut
// away by the room renderer's near plane, so the shot always reaches the
// player.
//
// Enabled by [Game] ModernCamera=1 in config.ini.
#include "ModernLayout.h"
#include "../Globals.h"
#include "../DebugPrint.h"
#include "ModernAim.h"
#include "PlayBot.h"
#include "ModernFxEffects.h"
#include "ModernStairs.h"
#include "LipSync.h"
#include "../marni/MarniXInput.h"
#include <cmath>
#include <cstdio>
#include <cstdlib>

bool  Room3D_MeshAvailable(void);                                       // Room3D.cpp
bool  Room3D_ScreenCloseUp(void);                                         // Room3D.cpp
float Room3D_Raycast(const float origin[3], const float dir[3], float maxDistance,
                     int which);   // 0 all, 1 shell, 2 props, 3 shell as drawn from the ray's end, 4 its level faces                                    // Room3D.cpp

bool g_bModernCamera = false;   // [Game] ModernCamera
// [Game] CameraDistance / CameraHeight / CameraFov: the exploration framing.
// The rooms keep their original dimensions (RDT collision, enemies and door
// zones are all in those units); the framing is what makes them read large
// or small around the player.
float g_modernCameraDistance = 2400.0f;
float g_modernCameraHeight = 2700.0f;
int   g_modernCameraFov = 57;
int   g_modernCameraFocal = 220;
char g_testShotName[64] = "";   // set to request one saved frame (MarniDX.cpp)

namespace {

const float kPi = 3.14159265358979f;
const float& kEyeHeight = g_modernCameraHeight; // pivot at eye level (RE1 doors ~3300 tall, Chris ~2900; -Y up)
const float kShoulder = 620.0f;        // over-the-right-shoulder offset (player sits left of centre)
const float& kDistance = g_modernCameraDistance; // exploration boom length
// Keep the hands and gun above/outside the near shoulder silhouette. The
// former low, narrow view hid the weapon behind Chris's HD upper arm.
const float kAimDistance = 1800.0f;
const float kAimShoulder = 1100.0f;
const float kAimEyeHeight = 2750.0f;
const int kAimFocal = 280;
struct AimFraming { float distance, shoulder, eyeHeight; int focal; };
AimFraming s_aimFraming = {kAimDistance,kAimShoulder,kAimEyeHeight,kAimFocal};
const float kWallMargin = 220.0f;
const float kSideClearance = 900.0f;  // walls beside the camera fill the frame closer than this
const float kMaxSideShift = 1200.0f;
const float kMinDistance = 800.0f;     // tight over-the-shoulder; closer would be inside the player
// A boom this short puts the back of the player's head across the middle of
// the frame: the camera rises over it, by up to kTightLift at kMinDistance.
const float kTightDistance = 1400.0f;
const float kTightLift = 170.0f;
// With a wall right behind the player the camera backs out through it: the
// room's outer walls are drawn from the inside only, so the shot stays clear.
const float kThroughWall = 1700.0f;
const float kDefaultPitch = 0.12f;     // radians, positive looks down (nearly level, RE5-like)
const float kMinPitch = -0.45f;
const float kMinAimPitch = -1.15f;     // while aiming: a Chimera or a wasp straight overhead
const float kMaxPitch = 0.95f;
const float kYawSpeed = 3.0f / 30.0f;  // radians per tick at full stick
const float kPitchSpeed = 1.8f / 30.0f;
const int&  kFocal = g_modernCameraFocal;  // 220 = ~57 degrees vertical field of view

bool  s_active = false;
bool  s_wasActive = false;
bool  s_valid = false;
float s_yaw = 0.0f;
float s_pitch = kDefaultPitch;
float s_distance = kDistance;
float s_aimBlend = 0.0f;
float s_from[3], s_to[3];
int   s_lastStage = -1, s_lastRoom = -1;
bool  s_justEntered = true;
float s_wallClip = 0.0f;
float s_lastShoulder = 0.0f;
float s_sideShift = 0.0f;      // sideways slide away from walls beside the camera
float s_sideRoom[2] = { 0.0f, 0.0f }, s_sideFree[2] = { 0.0f, 0.0f };   // trace only
bool  s_bodyFit = false;
int   s_bodyClearTicks = 0;
float s_bodyYaw = 0.0f, s_bodyDistance = kDistance;
bool  s_snapSide = true;
// Port addition: weapon recoil. A shot drives the view up (and a little to
// the side) over a couple of ticks; it then settles back to where the player
// aimed. Only the view moves, so a quick follow-up shot fires from the kick.
float s_recoilPitch = 0.0f, s_recoilYaw = 0.0f;       // current offset (radians)
float s_kickPitch = 0.0f, s_kickYaw = 0.0f;           // where the offset is heading
int   s_entryTick = 0;
int   s_lastLoggedRoom = -1;

bool Enabled(void)
{
    return g_bModernCamera;
}

float PlayerHeading(void)
{
    // directionAngle is 12-bit; heading t moves the player along (cos t, -sin t).
    return (float)(g_playerEntity.directionAngle & 0xfff) * (2.0f * kPi / 4096.0f);
}

float WrapAngle(float a)
{
    while (a > kPi) a -= 2.0f * kPi;
    while (a < -kPi) a += 2.0f * kPi;
    return a;
}

// The steepest upward view: exploration stops where the boom would sink to the
// floor, aiming goes on nearly to the vertical. Lowering the weapon eases the
// view back instead of snapping it.
float MinPitch()
{
    if (ModernAim_Active()) return kMinAimPitch;
    return s_pitch < kMinPitch ? s_pitch : kMinPitch;
}

// Port-only: horizontal preference never changes vertical orbit or aim pitch.
void ApplyOrbitStick(float rx, float ry)
{
    s_yaw = WrapAngle(s_yaw + (g_bInvertCameraX ? rx : -rx) * kYawSpeed);
    const float lowest = MinPitch();
    s_pitch -= ry * kPitchSpeed;
    if (s_pitch < lowest) s_pitch = lowest;
    if (s_pitch > kMaxPitch) s_pitch = kMaxPitch;
}

// Port addition: smoothly move from exploration framing to a tighter
// shoulder view. Reversing the aim button continues from the current blend.
// Game logic ticks at 30 Hz; entering aim settles faster than releasing it.
void UpdateAimFraming(bool aiming)
{
    const float target = aiming ? 1.0f : 0.0f;
    s_aimBlend += (target - s_aimBlend) * (aiming ? 0.25f : 0.18f);
    if (fabsf(target - s_aimBlend) < 0.001f) s_aimBlend = target;
}
float ViewDistance() { return kDistance + (s_aimFraming.distance - kDistance) * s_aimBlend; }
float ViewShoulder() { return kShoulder + (s_aimFraming.shoulder - kShoulder) * s_aimBlend; }
float ViewEyeHeight() { return kEyeHeight + (s_aimFraming.eyeHeight - kEyeHeight) * s_aimBlend; }
float ViewBaseHeight() {
    float height=(float)g_playerEntity.position.y;
    ModernStairs_CameraGuideHeight(&height);
    return height;
}
int ViewFocal() { return (int)lroundf(kFocal + (s_aimFraming.focal - kFocal) * s_aimBlend); }

// The camera stands just outside a door the player came through: the wall is
// culled, but the outer side of its frame, a hand behind it, is drawn. The
// near plane cuts that away (s_wallClip); a corner's far wall or a floor edge
// is not one.
bool DoorFrameBehind(const float body[3], const float dir[3], float length, float drawn)
{
    return drawn > length - 900.0f && drawn - Room3D_Raycast(body, dir, length, 1) < 450.0f &&
           Room3D_Raycast(body, dir, length, 4) >= length - 20.0f;
}

// Port addition: a clear head-height boom can still sit above a landing
// that hides the player's body. Test the shell from head, chest and hips;
// props retain their existing near-plane handling below.
bool ShellBodyVisible(const float camera[3])
{
    const float heights[] = { 0.0f, 0.45f, 0.75f };
    for (int k = 0; k < 3; ++k) {
        const float body[3] = { (float)g_playerEntity.position.x,
            (float)g_playerEntity.position.y - kEyeHeight * (1.0f - heights[k]),
            (float)g_playerEntity.position.z };
        float dir[3] = { camera[0] - body[0], camera[1] - body[1], camera[2] - body[2] };
        const float length = sqrtf(dir[0]*dir[0] + dir[1]*dir[1] + dir[2]*dir[2]);
        if (length < 1.0f) continue;
        for (int i = 0; i < 3; ++i) dir[i] /= length;
        // Only what is drawn hides him: from behind the wall of a door just
        // walked through, that wall is culled and the corridor ahead shows.
        const float drawn = Room3D_Raycast(body, dir, length, 3);
        if (drawn >= length - 20.0f) continue;
        if (!DoorFrameBehind(body, dir, length, drawn)) return false;
    }
    return true;
}

// Fit a candidate shoulder view without moving through room geometry.
bool BodyViewAtHeight(float yaw, float pitch, float distance, float eyeHeight, float camera[3])
{
    const float head[3] = { (float)g_playerEntity.position.x,
        ViewBaseHeight() - eyeHeight, (float)g_playerEntity.position.z };
    const float right[3] = { -sinf(yaw), 0.0f, -cosf(yaw) };
    const float back[3] = { -cosf(pitch)*cosf(yaw), -sinf(pitch), cosf(pitch)*sinf(yaw) };
    float shoulder = Room3D_Raycast(head, right, ViewShoulder() + kWallMargin, 1) - kWallMargin;
    const float maximum = ViewShoulder() * (0.35f + 0.65f * distance / ViewDistance());
    if (shoulder < 0.0f) shoulder = 0.0f;
    if (shoulder > maximum) shoulder = maximum;
    const float pivot[3] = { head[0]+right[0]*shoulder, head[1], head[2]+right[2]*shoulder };
    if (Room3D_Raycast(pivot, back, distance + kWallMargin, 1) < distance + kWallMargin)
        return false;
    for (int i = 0; i < 3; ++i) camera[i] = pivot[i] + back[i]*distance;
    return ShellBodyVisible(camera);
}

bool BodyView(float yaw, float pitch, float distance, float camera[3])
{
    if (BodyViewAtHeight(yaw,pitch,distance,ViewEyeHeight(),camera)) return true;
    // A higher weapon view can peek over a retaining wall onto an upper
    // floor while hiding the actor below it. Fit below that lip, keeping the
    // player's aim direction, before resorting to a shorter boom.
    const float lowerEye = 2500.0f;
    return s_aimBlend>0.001f && ViewEyeHeight()>lowerEye &&
        BodyViewAtHeight(yaw,pitch,distance,lowerEye,camera);
}

// Port addition: evaluate an entry view with the same shoulder and boom
// constraints as the live camera. A floor below the camera is required, but
// a ceiling is not: courtyards and other outdoor rooms also use this camera.
// Room on the tighter side of a camera at `at` looking along `yaw`: the
// least hit * sin(angle) of level rays 25, 45 and 90 degrees off the line of
// sight on either side, against walls and furniture alike (a surface the
// view meets close up at the frame's edge is magnified into a few texels of
// art).
float SideRoom(const float at[3], float yaw)
{
    static const float kAngles[3] = { 0.436f, 0.785f, 1.571f };
    const float flat[3] = { cosf(yaw), 0.0f, -sinf(yaw) };
    const float right[3] = { -sinf(yaw), 0.0f, -cosf(yaw) };
    const float reach = kSideClearance + kMaxSideShift;
    float least = reach;
    for (int sideIndex = 0; sideIndex < 2; ++sideIndex) {
        const float sign = sideIndex == 0 ? 1.0f : -1.0f;
        for (int a = 0; a < 3; ++a) {
            const float c = cosf(kAngles[a]), sn = sinf(kAngles[a]);
            const float dir[3] = { flat[0] * c + right[0] * sign * sn, 0.0f,
                                   flat[2] * c + right[2] * sign * sn };
            const float room = Room3D_Raycast(at, dir, reach / sn, 0) * sn;
            if (room < least) least = room;
        }
    }
    return least;
}

float EntryViewClearance(float yaw, float pitch, float* ahead = NULL, float* sideRoom = NULL)
{
    const float head[3] = { (float)g_playerEntity.position.x,
        ViewBaseHeight() - ViewEyeHeight(),
        (float)g_playerEntity.position.z };
    const float back[3] = { -cosf(pitch) * cosf(yaw), -sinf(pitch),
                            cosf(pitch) * sinf(yaw) };
    const float right[3] = { -sinf(yaw), 0.0f, -cosf(yaw) };
    const float side = Room3D_Raycast(head, right, ViewShoulder() + kWallMargin, 1);
    const float viewDistance = ViewDistance();
    float distance = viewDistance;
    float clearance = 0.0f;
    float camera[3];
    // The shoulder shrinks on a short boom. Resolve that dependency before
    // testing the camera point rather than evaluating an impossible full offset.
    for (int pass = 0; pass < 3; ++pass) {
        const float maximum = ViewShoulder() * (0.35f + 0.65f * distance / ViewDistance());
        float shoulder = side - kWallMargin;
        if (shoulder < 0.0f) shoulder = 0.0f;
        if (shoulder > maximum) shoulder = maximum;
        const float pivot[3] = { head[0] + right[0] * shoulder, head[1],
                                 head[2] + right[2] * shoulder };
        clearance = Room3D_Raycast(pivot, back, viewDistance + kWallMargin, 1) - kWallMargin;
        distance = clearance < kMinDistance ? kMinDistance : clearance;
        if (distance > viewDistance) distance = viewDistance;
        for (int i = 0; i < 3; ++i) camera[i] = pivot[i] + back[i] * distance;
        if (ahead && pass == 2) {
            const float forward[3] = { -back[0], -back[1], -back[2] };
            *ahead = Room3D_Raycast(pivot, forward, 4000.0f, 1);
        }
        if (sideRoom && pass == 2) *sideRoom = SideRoom(camera, yaw);
    }
    const float down[3] = { 0.0f, 1.0f, 0.0f };
    const float floorLimit = kEyeHeight + 3500.0f;
    if (Room3D_Raycast(camera, down, floorLimit, 1) >= floorLimit) return -1.0f;
    return ShellBodyVisible(camera) ? clearance : -1.0f;
}

// The boom length to use where a wall `clearance` behind the player would
// squeeze it: out through that wall when nothing drawn then hides the player.
// From out there the frame must still fit between the side walls where it
// passes the wall, or it would show what lies beside the room: `shift` is the
// sideways slide (+ right) that centres it.
float ThroughWallDistance(const float pivot[3], const float back[3], float pitch, float clearance, float* shift)
{
    *shift = 0.0f;
    if (clearance >= kThroughWall || fabsf(pitch) > 0.4f || kThroughWall > ViewDistance()) return clearance;
    const float wall = Room3D_Raycast(pivot, back, kThroughWall, 1);
    float distance = kThroughWall;
    if (wall < kThroughWall) {
        const float h = sqrtf(back[0] * back[0] + back[2] * back[2]);
        const float inside = wall > 60.0f ? wall - 60.0f : 0.0f;
        const float at[3] = { pivot[0] + back[0] * inside, pivot[1], pivot[2] + back[2] * inside };
        const float half = 160.0f / (float)ViewFocal();
        const float wide = (kThroughWall - inside) * half + kMaxSideShift;
        const float right[3] = { -back[2] / h, 0.0f, back[0] / h };
        const float left[3] = { -right[0], 0.0f, -right[2] };
        const float r = Room3D_Raycast(at, right, wide, 1), l = Room3D_Raycast(at, left, wide, 1);
        const float need = (kThroughWall - inside) * half;
        if (r < need) *shift = r - need;
        else if (l < need) *shift = need - l;
        if (r < need && l < need) *shift = (r - l) * 0.5f;
        if (*shift > 450.0f) *shift = 450.0f;
        if (*shift < -450.0f) *shift = -450.0f;
        const float room = r - *shift < l + *shift ? r - *shift : l + *shift;
        if (room < need) distance = inside + room / half;
    }
    if (distance > clearance) {
        const float h = sqrtf(back[0] * back[0] + back[2] * back[2]);
        const float at[3] = { pivot[0] + back[0] * distance - back[2] / h * *shift,
                              pivot[1] + back[1] * distance,
                              pivot[2] + back[2] * distance + back[0] / h * *shift };
        if (ShellBodyVisible(at)) return distance;
    }
    *shift = 0.0f;
    return clearance;
}

// Score both camera space and space ahead, with a penalty for orbiting away
// from the arrival heading. A longer boom facing a nearby wall can be worse
// than a shorter boom looking down the passage the player is entering.
void SelectEntryView(void)
{
    const float heading = s_yaw;
    float ahead = 0.0f;
    const float behind = EntryViewClearance(heading, kDefaultPitch, &ahead);
    // Keep the arrival view whenever the player looks into open space, even
    // when the shortest boom still sits just behind the door's wall (that
    // wall faces away and is culled, so corridor entries keep looking down
    // the corridor). Search only when the arrival heading faces a wall.
    const bool roomy = ahead >= 2400.0f;
    if (roomy && behind < kThroughWall) {
        const float head[3] = { (float)g_playerEntity.position.x, ViewBaseHeight() - ViewEyeHeight(),
                                (float)g_playerEntity.position.z };
        const float back[3] = { -cosf(kDefaultPitch) * cosf(heading), -sinf(kDefaultPitch),
                                cosf(kDefaultPitch) * sinf(heading) };
        float shift;
        const float out = ThroughWallDistance(head, back, kDefaultPitch, 0.0f, &shift);
        if (out >= kTightDistance) {
            s_pitch = kDefaultPitch;
            s_distance = out;
            dbg_printf("[modern-camera] entry view heading=%.2f through the wall behind\n", heading);
            return;
        }
    }
    // With the door's wall right behind, the shortest boom shows little but the
    // back of the head: a view up to 60 degrees round is taken when it scores better.
    const int turns = !roomy ? 9 : behind < 1500.0f ? 3 : 0;
    const float pitches[] = { kDefaultPitch, 0.35f, 0.60f, 0.85f };
    float best = -1.0f;
    float bestScore = -1.0f;
    float bestAhead = 0.0f;
    float bestYaw = heading;
    float bestPitch = kDefaultPitch;
    for (int p = 0; p < (roomy ? 1 : 4); ++p) {
        // Only search steeper views when the level candidates cannot give
        // both a useful boom and space ahead. Avoid extra mesh scans on entry.
        if (p == 1 && best >= 1600.0f && bestAhead >= 2400.0f) break;
        for (int step = 0; step <= turns; ++step) {
            for (int side = 0; side < (step == 0 || step == 9 ? 1 : 2); ++side) {
                const float offset = (float)step * kPi / 9.0f;
                const float yaw = WrapAngle(heading + (side == 0 ? offset : -offset));
                float room = 0.0f;
                const float clearance = EntryViewClearance(yaw, pitches[p], &ahead, &room);
                if (clearance < kMinDistance) continue;
                // Prefer the level shoulder view; a steeper pitch can fit a
                // doorway without turning all the way around to face it.
                // Room at the frame's sides counts too: a view out of a
                // corner beats one into it.
                const float sideScore = room < kSideClearance ? room : kSideClearance;
                const float score = clearance + ahead * 0.75f + sideScore -
                                    offset * 400.0f - (pitches[p] - kDefaultPitch) * 1000.0f;
                if (score > bestScore) {
                    bestScore = score;
                    best = clearance;
                    bestAhead = ahead;
                    bestYaw = yaw;
                    bestPitch = pitches[p];
                }
            }
        }
    }
    if (best >= kMinDistance) {
        s_yaw = bestYaw;
        s_pitch = bestPitch;
        s_distance = best > ViewDistance() ? ViewDistance() : best;
    }
    dbg_printf("[modern-camera] entry view heading=%.2f yaw=%.2f pitch=%.2f clearance=%.0f supported=%d\n",
               heading, s_yaw, s_pitch, best, best >= kMinDistance ? 1 : 0);
}

bool Allowed(void)
{
    if (!Enabled()) return false;
    // MSF_DOOR_TRANSITION is not a door here: only the climb onto a pushed
    // object raises it (check_climb_object), and it stays up while the player
    // stands there. The camera goes up with her.
    if ((g_main_state_flags & (MSF_ROOM_TRANSITION |
                               MSF_CAMERA_LOCK | MSF_MENU_ACTIVE |
                               MSF_SCREEN_STANDALONE | MSF_PLAYER_DEAD)) != 0)
        return false;
    // Player state 8 = the room script is driving the player (cutscenes and
    // scripted walks, e.g. the opening in the main hall before its camera
    // lock is set): keep the authored fixed shots.
    if (g_playerEntity.animationId == 8) return false;
    // A computer screen or a keypad fills the view (the player is parked far
    // below the floor meanwhile).
    if (Room3D_ScreenCloseUp()) return false;
    return Room3D_MeshAvailable();
}

// ---- Cutscenes (port addition) ----------------------------------------------
// A script that holds the camera keeps its authored shots, except the wide
// ones that frame nobody (a character this share of the frame tall, near the
// middle, is the shot's subject; a shot whose frame is only an object's size
// is a close-up). Each of those becomes one static cinematic shot (below):
// the cuts stay where the script put them, the letterbox and close-ups stay
// authored, only the wide shots' framing changes. A shot is judged when it
// starts; a change of verdict inside one shot must hold for a second.
// RE1_CUTSCENE_CAMERA=0 off.
const float kCharacterHeight = 2900.0f;
const float kFocusShare = 0.33f;
const float kCloseUpFrame = 3000.0f;   // world height of the authored frame at its target
const int   kVerdictTicks = 30;

struct Shot { float from[3], to[3], focal; };
struct Actor { const void* key; float feet[3]; bool player; };

bool s_cutscene = false;
bool s_cutsceneWas = false;
unsigned int s_shotKey = 0xffffffffu;
unsigned int s_shotNoRoom = 0xffffffffu;   // the cut whose replacement did not fit
bool s_shotWide = false;
int  s_shotDisagree = 0;
bool s_shotCut = false;

bool CutsceneCameraEnabled(void)
{
    static const bool on = [] { const char* e = std::getenv("RE1_CUTSCENE_CAMERA"); return !(e && e[0] == '0'); }();
    return on;
}

bool Scripted(void)
{
    if (!Enabled() || !CutsceneCameraEnabled() || Room3D_ScreenCloseUp()) return false;
    if ((g_main_state_flags & (MSF_ROOM_TRANSITION | MSF_MENU_ACTIVE |
                               MSF_SCREEN_STANDALONE | MSF_PLAYER_DEAD)) != 0)
        return false;
    if ((g_main_state_flags & MSF_CAMERA_LOCK) == 0 && g_playerEntity.animationId != 8) return false;
    return Room3D_MeshAvailable();
}

bool AuthoredShot(Shot* shot)
{
    if (!g_RdtPointer || (unsigned int)g_roomCameraId >= (unsigned int)g_RdtPointer->cameras_count) return false;
    const RDT_Camera& c = ((const RDT_Camera*)((const char*)g_RdtPointer + sizeof(RDT)))[g_roomCameraId];
    shot->from[0] = (float)c.cam_from_x; shot->from[1] = (float)c.cam_from_y; shot->from[2] = (float)c.cam_from_z;
    shot->to[0] = (float)c.cam_to_x; shot->to[1] = (float)c.cam_to_y; shot->to[2] = (float)c.cam_to_z;
    shot->focal = (float)(c.fov > 0 ? c.fov : kFocal);
    return true;
}

int Actors(Actor* out, int max)
{
    int n = 0;
    out[n].key = &g_playerEntity; out[n].player = true;
    out[n].feet[0] = (float)g_playerEntity.position.x; out[n].feet[1] = (float)g_playerEntity.position.y;
    out[n].feet[2] = (float)g_playerEntity.position.z;
    ++n;
    for (int i = 0; i < 30 && n < max; ++i) {
        const Entity& e = g_EnemiesList[i];
        if (!(e.status_flags & 1)) continue;
        out[n].key = &e; out[n].player = false;
        out[n].feet[0] = (float)e.position.x; out[n].feet[1] = (float)e.position.y; out[n].feet[2] = (float)e.position.z;
        ++n;
    }
    return n;
}

// p in the shot: x right and y down in screen units (the frame is 320 x 240
// around the centre), z the depth. False behind the camera.
bool Project(const Shot& s, const float p[3], float out[3])
{
    float f[3] = { s.to[0] - s.from[0], s.to[1] - s.from[1], s.to[2] - s.from[2] };
    const float len = sqrtf(f[0] * f[0] + f[1] * f[1] + f[2] * f[2]);
    if (len < 1.0f) return false;
    for (int i = 0; i < 3; ++i) f[i] /= len;
    float r[3] = { f[2], 0.0f, -f[0] };                       // level right (as the follow camera's)
    const float rl = sqrtf(r[0] * r[0] + r[2] * r[2]);
    if (rl < 1e-4f) { r[0] = 1.0f; r[2] = 0.0f; } else { r[0] /= rl; r[2] /= rl; }
    const float d[3] = { f[1] * r[2] - f[2] * r[1], f[2] * r[0] - f[0] * r[2], f[0] * r[1] - f[1] * r[0] };
    const float v[3] = { p[0] - s.from[0], p[1] - s.from[1], p[2] - s.from[2] };
    const float z = v[0] * f[0] + v[1] * f[1] + v[2] * f[2];
    if (z < 100.0f) return false;
    out[0] = s.focal * (v[0] * r[0] + v[1] * r[1] + v[2] * r[2]) / z;
    out[1] = s.focal * (v[0] * d[0] + v[1] * d[1] + v[2] * d[2]) / z;
    out[2] = z;
    return true;
}

// Share of the frame height `a` fills in the shot when it stands in it
// (0 when it is out of frame).
float FrameShare(const Shot& s, const Actor& a)
{
    const float head[3] = { a.feet[0], a.feet[1] - kCharacterHeight, a.feet[2] };
    const float mid[3] = { a.feet[0], a.feet[1] - 0.5f * kCharacterHeight, a.feet[2] };
    float pf[3], ph[3], pm[3];
    if (!Project(s, a.feet, pf) || !Project(s, head, ph) || !Project(s, mid, pm)) return 0.0f;
    if (fabsf(pm[0]) > 160.0f || fabsf(pm[1]) > 120.0f) return 0.0f;
    return (pf[1] - ph[1]) / 240.0f;
}

bool WideShot(const Shot& s, const Actor* actors, int n)
{
    const float dx = s.to[0] - s.from[0], dy = s.to[1] - s.from[1], dz = s.to[2] - s.from[2];
    if (240.0f * sqrtf(dx * dx + dy * dy + dz * dz) / s.focal < kCloseUpFrame) return false;
    for (int i = 0; i < n; ++i) {
        float pm[3];
        const float mid[3] = { actors[i].feet[0], actors[i].feet[1] - 0.5f * kCharacterHeight, actors[i].feet[2] };
        if (FrameShare(s, actors[i]) >= kFocusShare && Project(s, mid, pm) && fabsf(pm[0]) < 0.8f * 160.0f)
            return false;
    }
    return true;
}

const float kElsewhereDistance = 9000.0f;

// A cut to somebody elsewhere: the player is far from the authored camera and
// walled off from it (Barry at the top of the hole in ROOM70C0 while Jill
// stands at the bottom). Such a shot is not hers to be replaced by.
bool PlayerElsewhere(const Shot& s)
{
    const float d[3] = { (float)g_playerEntity.position.x - s.from[0],
                         (float)g_playerEntity.position.y - 0.6f * kCharacterHeight - s.from[1],
                         (float)g_playerEntity.position.z - s.from[2] };
    const float length = sqrtf(d[0] * d[0] + d[1] * d[1] + d[2] * d[2]);
    if (length < kElsewhereDistance) return false;
    const float dir[3] = { d[0] / length, d[1] / length, d[2] / length };
    return Room3D_Raycast(s.from, dir, length, 1) < length - 200.0f;
}

// Nobody in the frame: the cut is to the thing that moves (the bookcase of
// ROOM7170 sliding open behind the player), not to the people.
bool SomebodyShown(const Shot& s, const Actor* actors, int n)
{
    for (int i = 0; i < n; ++i)
        if (FrameShare(s, actors[i]) > 0.0f) return true;
    return false;
}

// Judges the authored shot; true while the cinematic shot replaces it.
bool CutsceneShoulder(const Shot& s, const Actor* actors, int n)
{
    const unsigned int key = ((unsigned int)g_stageId << 16) | ((unsigned int)g_roomId << 8) |
                             (unsigned int)g_roomCameraId;
    const bool wide = WideShot(s, actors, n) && !PlayerElsewhere(s) && SomebodyShown(s, actors, n) &&
                      key != s_shotNoRoom;
    if (key != s_shotKey || !s_cutsceneWas) {
        if (key != s_shotKey)
            dbg_printf("[modern-camera] cutscene shot stage %u room %02X camera %u: %s\n",
                       (unsigned int)g_stageId + 1, (unsigned int)g_roomId, (unsigned int)g_roomCameraId,
                       wide ? "wide, cinematic shot" : "framed, authored");
        s_shotKey = key;
        s_shotWide = wide;
        s_shotDisagree = 0;
        s_shotCut = true;
    } else if (wide != s_shotWide) {
        if (++s_shotDisagree >= kVerdictTicks) {
            s_shotWide = wide;
            s_shotDisagree = 0;
            s_shotCut = true;
        }
    } else s_shotDisagree = 0;
    return s_shotWide;
}

// ---- A wide shot becomes a static cinematic shot --------------------------
// The authored wide shots were taken from the room's corners for the
// pre-rendered art; the characters are specks in them. The first replacement
// was a moving shoulder view, which swung around with every turn of the
// player's head and read as camera noise. The replacement is now one fixed
// camera per cut, placed on the authored shot's line of sight but dollied in
// to a medium shot of the people in it: the player, whoever the authored shot
// shows, and the line's speaker. It holds still for the cut; the aim only
// pans, slowly, when a subject walks out of the middle of the frame.
const float kCineShare = 0.48f;       // a subject's height as a share of the frame
const float kCineLeastRoom = 0.6f;    // of the wanted distance; closer crops the people
const float kCineMinDistance = 1500.0f;
const float kCineMaxDistance = 9000.0f;
const float kCinePitch = 0.10f;       // radians, positive looks down

struct Cine { float from[3]; bool valid; };
Cine s_cine = {};
float s_cineAim[3];

// The people this cut is about, at chest height (-Y up).
int CineSubjects(const Shot& s, const Actor* actors, int n, float out[][3], const float** speakerOut)
{
    const void* speaker = LipSync::Speaker();
    int count = 0;
    *speakerOut = NULL;
    for (int i = 0; i < n && count < 32; ++i) {
        const bool talking = speaker && actors[i].key == speaker;
        if (!actors[i].player && !talking && FrameShare(s, actors[i]) <= 0.0f) continue;
        out[count][0] = actors[i].feet[0];
        out[count][1] = actors[i].feet[1] - 0.62f * kCharacterHeight;
        out[count][2] = actors[i].feet[2];
        if (talking) *speakerOut = out[count];
        ++count;
    }
    return count;
}

// Where the shot looks: the group's middle, pulled halfway to the speaker.
void CineAim(const float (*subjects)[3], int n, const float* speaker, float aim[3])
{
    aim[0] = aim[1] = aim[2] = 0.0f;
    if (n <= 0) return;
    for (int i = 0; i < n; ++i) for (int k = 0; k < 3; ++k) aim[k] += subjects[i][k] / (float)n;
    if (speaker) for (int k = 0; k < 3; ++k) aim[k] = 0.5f * (aim[k] + speaker[k]);
}

void ApplyCine(void)
{
    float dir[3] = { s_cine.from[0] - s_cineAim[0], s_cine.from[1] - s_cineAim[1], s_cine.from[2] - s_cineAim[2] };
    const float len = sqrtf(dir[0] * dir[0] + dir[1] * dir[1] + dir[2] * dir[2]);
    // furniture between the camera and the subjects is cut by the near plane
    s_wallClip = 0.0f;
    if (len > 1.0f) {
        for (int i = 0; i < 3; ++i) dir[i] /= len;
        const float hit = Room3D_Raycast(s_cineAim, dir, len, 2);
        if (hit < len) s_wallClip = len - hit + kWallMargin;
        if (s_wallClip > len - 200.0f) s_wallClip = len - 200.0f;
        if (s_wallClip < 0.0f) s_wallClip = 0.0f;
    }
    for (int i = 0; i < 3; ++i) { s_from[i] = s_cine.from[i]; s_to[i] = s_cineAim[i]; }
    s_distance = len;
    s_valid = true;
    int cam[8] = { (int)lroundf(s_from[0]), (int)lroundf(s_from[1]), (int)lroundf(s_from[2]),
        (int)lroundf(s_to[0]), (int)lroundf(s_to[1]), (int)lroundf(s_to[2]), 0, 0 };
    set_scene_render_param(kFocal);
    MatrixToCamera((MATRIX*)cam);
}

// Place the cut's camera: on the authored line of sight, dollied in until
// the subjects fill the frame, pulled back out of walls, level with a slight
// downward tilt. The authored direction is tried first, then its neighbours.
bool PlaceCine(const Shot& s, const float (*subjects)[3], int n, const float aim[3])
{
    float f[3] = { s.to[0] - s.from[0], 0.0f, s.to[2] - s.from[2] };
    float fl = sqrtf(f[0] * f[0] + f[2] * f[2]);
    if (fl < 1.0f) { const float h = PlayerHeading(); f[0] = cosf(h); f[2] = -sinf(h); fl = 1.0f; }
    f[0] /= fl; f[2] /= fl;
    const float base = atan2f(-f[2], f[0]);
    float bestFrom[3] = { aim[0], aim[1], aim[2] }, bestScore = -1.0f, bestShare = 0.0f;
    const float offsets[5] = { 0.0f, 0.45f, -0.45f, 0.9f, -0.9f };
    for (int o = 0; o < 5; ++o) {
        const float yaw = base + offsets[o];
        const float fw[3] = { cosf(yaw), 0.0f, -sinf(yaw) };
        const float right[3] = { -sinf(yaw), 0.0f, -cosf(yaw) };
        // the group's extent across and along the view
        float minR = 0.0f, maxR = 0.0f, minD = 0.0f;
        for (int i = 0; i < n; ++i) {
            const float ox = subjects[i][0] - aim[0], oz = subjects[i][2] - aim[2];
            const float r = ox * right[0] + oz * right[2], d = ox * fw[0] + oz * fw[2];
            if (i == 0 || r < minR) minR = r;
            if (i == 0 || r > maxR) maxR = r;
            if (i == 0 || d < minD) minD = d;
        }
        float want = (float)kFocal * kCharacterHeight / (240.0f * kCineShare);
        const float across = (float)kFocal * (maxR - minR + 1400.0f) / (320.0f * 0.8f);
        if (across > want) want = across;
        want -= minD;                        // the nearest subject sets the distance
        if (want < kCineMinDistance) want = kCineMinDistance;
        if (want > kCineMaxDistance) want = kCineMaxDistance;
        const float back[3] = { -fw[0], 0.0f, -fw[2] };
        const float clear = Room3D_Raycast(aim, back, want + kWallMargin, 1) - kWallMargin;
        float distance = clear < want ? clear : want;
        if (distance < kCineMinDistance) distance = kCineMinDistance;
        const float score = distance / want - 0.12f * fabsf(offsets[o]);   // prefer the authored angle
        if (score > bestScore) {
            bestScore = score;
            bestShare = distance / want;
            bestFrom[0] = aim[0] + back[0] * distance;
            bestFrom[1] = aim[1] - distance * tanf(kCinePitch);   // -Y up: a little above the chest line
            bestFrom[2] = aim[2] + back[2] * distance;
        }
        if (bestScore >= 0.999f) break;
    }
    if (bestShare < kCineLeastRoom) return false;
    for (int i = 0; i < 3; ++i) { s_cine.from[i] = bestFrom[i]; s_cineAim[i] = aim[i]; }
    s_cine.valid = true;
    dbg_printf("[modern-camera] cinematic shot from=(%.0f,%.0f,%.0f) aim=(%.0f,%.0f,%.0f) subjects=%d\n",
               bestFrom[0], bestFrom[1], bestFrom[2], aim[0], aim[1], aim[2], n);
    return true;
}

// The cut was placed before its people took their marks: someone walked up to
// the lens, or they now stand too far apart for it. Once everybody stands
// still this asks for a new cut, as a panning camera would only stare at the
// floor between them.
const int   kCineSettleTicks = 6;
const float kCineCrowded = 1300.0f;
int   s_cineStill = 0;
float s_cineLast[32][3];
int   s_cineLastCount = 0;

bool CineOutgrown(const float (*subjects)[3], int n)
{
    bool still = n == s_cineLastCount;
    for (int i = 0; i < n; ++i) for (int k = 0; k < 3; k += 2) {
        if (still && fabsf(subjects[i][k] - s_cineLast[i][k]) > 4.0f) still = false;
        s_cineLast[i][k] = subjects[i][k];
    }
    s_cineLastCount = n;
    s_cineStill = still ? s_cineStill + 1 : 0;
    if (s_cineStill != kCineSettleTicks) return false;      // once per pause
    const Shot view = { { s_cine.from[0], s_cine.from[1], s_cine.from[2] },
                        { s_cineAim[0], s_cineAim[1], s_cineAim[2] }, (float)kFocal };
    for (int i = 0; i < n; ++i) {
        const float dx = subjects[i][0] - s_cine.from[0], dz = subjects[i][2] - s_cine.from[2];
        float p[3];
        if (dx * dx + dz * dz < kCineCrowded * kCineCrowded) return true;
        if (!Project(view, subjects[i], p) || fabsf(p[0]) > 150.0f || fabsf(p[1]) > 90.0f) return true;
    }
    return false;
}

// One tick of the cutscene camera; false when the authored shot stays.
bool UpdateCutscene(void)
{
    Shot shot;
    Actor actors[32];
    if (!Scripted() || !AuthoredShot(&shot)) { s_cine.valid = false; return false; }
    if (ModernLayout_Shot((int)g_roomCameraId, s_from, s_to)) {   // the room's reading frames this one
        ModernFxEffects_CloseUp();
        s_cine.valid = false;
        s_wallClip = 0.0f;
        const float d[3] = { s_to[0] - s_from[0], s_to[1] - s_from[1], s_to[2] - s_from[2] };
        s_distance = sqrtf(d[0] * d[0] + d[1] * d[1] + d[2] * d[2]);
        s_valid = true;
        int cam[8] = { (int)s_from[0], (int)s_from[1], (int)s_from[2], (int)s_to[0], (int)s_to[1], (int)s_to[2], 0, 0 };
        set_scene_render_param(kFocal);
        MatrixToCamera((MATRIX*)cam);
        return true;
    }
    const int n = Actors(actors, 32);
    if (!CutsceneShoulder(shot, actors, n)) { s_cine.valid = false; return false; }
    float subjects[32][3];
    const float* speaker = NULL;
    const int count = CineSubjects(shot, actors, n, subjects, &speaker);
    float aim[3];
    CineAim(subjects, count, speaker, aim);
    const bool outgrown = CineOutgrown(subjects, count);
    if (s_shotCut || !s_cutsceneWas || !s_cine.valid || outgrown) {
        if (!PlaceCine(shot, subjects, count, aim)) {   // no room to stand back: the authored shot is better
            s_shotNoRoom = s_shotKey;
            s_shotWide = false;
            s_cine.valid = false;
            return false;
        }
        s_shotCut = false;
    } else {
        // a subject has left the middle of the frame: pan, slowly
        Shot view = { { s_cine.from[0], s_cine.from[1], s_cine.from[2] },
                      { s_cineAim[0], s_cineAim[1], s_cineAim[2] }, (float)kFocal };
        float p[3];
        // Never towards somebody at the lens: that ends in a view of the floor.
        bool crowded = false;
        for (int i = 0; i < count; ++i) {
            const float dx = subjects[i][0] - s_cine.from[0], dz = subjects[i][2] - s_cine.from[2];
            if (dx * dx + dz * dz < kCineCrowded * kCineCrowded) crowded = true;
        }
        bool pan = !Project(view, aim, p) || fabsf(p[0]) > 56.0f || fabsf(p[1]) > 48.0f;
        for (int i = 0; i < count && !pan; ++i)
            pan = !Project(view, subjects[i], p) || fabsf(p[0]) > 140.0f || fabsf(p[1]) > 105.0f;
        if (pan && !crowded) for (int i = 0; i < 3; ++i) s_cineAim[i] += (aim[i] - s_cineAim[i]) * 0.05f;
    }
    ApplyCine();
    return true;
}

} // namespace

bool ModernCamera_Active(void) { return s_active; }
// Port addition: a cinematic shot is standing in for a wide cutscene shot
// (the player is not in control: no aiming, no stair guidance).
bool ModernCamera_Cutscene(void) { return s_cutscene; }
// Port-only: room loading needs the configured mode while door rendering has
// temporarily suspended the follow camera. Includes the test environment flag.
bool ModernCamera_Enabled(void) { return Enabled(); }

// Port-only: the stair caller accepted a seam from the active follow camera
// into the same physical model. Keep its framing across the vertical rebase;
// Update still recomputes the view and respects any destination script lock.
void ModernCamera_ContinueSharedModel(void)
{
    if (!Enabled()) return;
    s_lastStage=g_stageId;s_lastRoom=g_roomId;
    s_wasActive=true;
    dbg_printf("[modern-camera] shared-model view continued stage=%u room=%02X yaw=%.3f pitch=%.3f\n",
               (unsigned int)g_stageId+1,(unsigned int)g_roomId,s_yaw,s_pitch);
}

// RE1_QA play-test views: hold the camera at `yawOffset` around the player's
// heading (0 behind, pi in front) while `on`.
static bool s_qaView = false;
static float s_qaYaw = 0.0f;
void ModernCamera_SetQaView(bool on, float yawOffset)
{
    if (on && (!s_qaView || yawOffset != s_qaYaw)) {
        s_justEntered = true;   // snap the boom rather than ease it
        s_snapSide = true;
    }
    s_qaView = on;
    s_qaYaw = yawOffset;
}

// Port addition: deterministic inspection boom. Unlike a walking view this
// must not auto-orbit away from the object's back or ease toward another aim.
static bool s_qaLook = false;
static float s_qaTarget[3] = {};
static float s_qaDistance = 0, s_qaPitch = 0;
void ModernCamera_SetQaLook(bool on, float tx, float ty, float tz, float distance, float pitch)
{
    if (s_qaLook && !on) { s_justEntered = true; s_snapSide = true; }
    s_qaLook = on;
    s_qaTarget[0] = tx; s_qaTarget[1] = ty; s_qaTarget[2] = tz;
    s_qaDistance = distance; s_qaPitch = pitch;
}

float ModernCamera_WallClipDepth(void) { return s_active ? s_wallClip : 0.0f; }

bool ModernCamera_GetView(float from[3], float to[3])
{
    if (!s_active || !s_valid) return false;
    for (int i = 0; i < 3; ++i) { from[i] = s_from[i]; to[i] = s_to[i]; }
    return true;
}

// Called once per game tick after the room's camera-zone check, before the
// actors are transformed.
void ModernCamera_Update(void)
{
    static const bool trace = dbg_verbose();
    static int traceTick = 0;
    if (trace && (++traceTick % 10) == 0)
        dbg_printf("[modern-trace] room=%02X cam=%u anim=%u beh=%u msg=%04X lock=%d evt=%08X\n",
                   (unsigned int)g_roomId, (unsigned int)g_roomCameraId,
                   (unsigned int)g_playerEntity.animationId,
                   (unsigned int)g_playerEntity.action_behavior,
                   (unsigned int)g_message_flags,
                   (g_main_state_flags & MSF_CAMERA_LOCK) ? 1 : 0,
                   (unsigned int)g_main_state_flags);
    s_active = Allowed();
    // a wide shot of a scripted scene: a cinematic shot stands in for it
    const bool wasCutscene = s_cutsceneWas;
    s_cutscene = !s_active && UpdateCutscene();
    s_cutsceneWas = s_cutscene;
    if (s_cutscene) {
        s_active = true;
        s_wasActive = true;
        s_aimBlend = 0.0f;
        return;
    }
    // back in the player's hands: start behind them again
    if (wasCutscene && s_active) s_wasActive = false;
    if (!s_active) {
        if (s_wasActive) {
            // Hand the frame back to the room's own fixed camera.
            Room_SetupCamera();
            dbg_printf("[modern-camera] fixed camera restored (stage %u room %02X)\n",
                       (unsigned int)g_stageId + 1, (unsigned int)g_roomId);
        }
        s_wasActive = false;
        s_valid = false;
        s_aimBlend = 0.0f;
        return;
    }

    const bool newRoom = (int)g_stageId != s_lastStage || (int)g_roomId != s_lastRoom;
    if (!s_wasActive || newRoom) {
        // Start behind the player on entry.
        s_aimBlend = 0.0f;
        s_yaw = PlayerHeading();
        s_pitch = kDefaultPitch;
        s_distance = kDistance;
        s_justEntered = true;
        s_sideShift = 0.0f;
        s_snapSide = true;
        s_bodyFit = false;
        s_bodyClearTicks = 0;
        s_entryTick = 0;
        s_lastStage = g_stageId;
        s_lastRoom = g_roomId;
        SelectEntryView();
        dbg_printf("[modern-camera] active in stage %u room %02X\n",
                   (unsigned int)g_stageId + 1, (unsigned int)g_roomId);
    }

    if (s_qaLook) {
        const float yaw = atan2f(-(s_qaTarget[2] - g_playerEntity.position.z),
                                  s_qaTarget[0] - g_playerEntity.position.x);
        const float forward[3] = { cosf(s_qaPitch)*cosf(yaw), sinf(s_qaPitch),
                                  -cosf(s_qaPitch)*sinf(yaw) };
        const float head[3] = { (float)g_playerEntity.position.x,
            (float)g_playerEntity.position.y - kEyeHeight, (float)g_playerEntity.position.z };
        const float right[3] = { -sinf(yaw), 0.0f, -cosf(yaw) };
        float shoulder = Room3D_Raycast(head, right, kShoulder + kWallMargin, 1) - kWallMargin;
        if (shoulder < 0) shoulder = 0;
        if (shoulder > kShoulder) shoulder = kShoulder;
        float pivot[3];
        for (int i = 0; i < 3; ++i) pivot[i] = head[i] + right[i]*shoulder;
        const float back[3] = { -forward[0], -forward[1], -forward[2] };
        float distance = Room3D_Raycast(pivot, back, s_qaDistance + kWallMargin, 1) - kWallMargin;
        if (distance < 0) distance = 0;
        if (distance > s_qaDistance) distance = s_qaDistance;
        for (int i = 0; i < 3; ++i) {
            s_from[i] = pivot[i] + back[i]*distance;
            s_to[i] = s_qaTarget[i];
        }
        s_wallClip = 0; s_valid = true; s_wasActive = true;
        int cam[8] = { (int)lroundf(s_from[0]), (int)lroundf(s_from[1]), (int)lroundf(s_from[2]),
            (int)lroundf(s_to[0]), (int)lroundf(s_to[1]), (int)lroundf(s_to[2]), 0, 0 };
        set_scene_render_param(kFocal);
        MatrixToCamera((MATRIX*)cam);
        return;
    }

    // Right stick: orbit and tilt.
    float rx = 0.0f, ry = 0.0f, rmag = 0.0f;
    const bool stick = PlayBot_RightStick(&rx, &ry) ||
                       (MarniXInput::GetRightStick(&rx, &ry, &rmag) && rmag > 0.0f);
    const bool aiming = ModernAim_Active();
    UpdateAimFraming(aiming);
    if (!aiming && s_pitch < kMinPitch) {
        s_pitch += (kMinPitch - s_pitch) * 0.25f;
        if (kMinPitch - s_pitch < 0.01f) s_pitch = kMinPitch;
    }
    const float viewDistance = ViewDistance();
    const float viewShoulder = ViewShoulder();
    // Port addition: keyboard/D-pad aim controls the same continuous view as
    // the right stick. Player animation input is consumed by ModernAim.
    if (aiming && !stick) {
        if (g_PlayerDpadHeld & 2) s_yaw = WrapAngle(s_yaw + kYawSpeed * 0.55f);
        if (g_PlayerDpadHeld & 8) s_yaw = WrapAngle(s_yaw - kYawSpeed * 0.55f);
        if (g_PlayerDpadHeld & (1 | 0x10)) s_pitch -= kPitchSpeed * 0.55f;
        if (g_PlayerDpadHeld & (4 | 0x20)) s_pitch += kPitchSpeed * 0.55f;
        if (s_pitch < kMinAimPitch) s_pitch = kMinAimPitch;
        if (s_pitch > kMaxPitch) s_pitch = kMaxPitch;
    }
    if (stick) {
        ApplyOrbitStick(rx, ry);
    }

    // Tank controls (keyboard, D-pad, or analogue movement switched off):
    // ease back behind the player while walking or running.
    const bool tank = !g_bAlternateControls || MarniXInput::IsDpadActive() ||
                      !MarniXInput::GetLeftStick(NULL, NULL, NULL);
    const bool moving = (g_PlayerDpadHeld & 0x0f) != 0;
    float stairGuide;
    const bool steadyStairView = ModernStairs_CameraGuideHeight(&stairGuide);
    bool retainBodyFit = false;
    if (s_bodyFit && !aiming && !stick && !s_qaView && !steadyStairView) {
        float cached[3], preferred[3];
        const bool cachedClear=BodyView(s_bodyYaw,s_pitch,s_bodyDistance,cached);
        const bool preferredClear=BodyView(PlayerHeading(),s_pitch,viewDistance,preferred);
        s_bodyClearTicks=preferredClear?s_bodyClearTicks+1:0;
        retainBodyFit=cachedClear && s_bodyClearTicks<12;
        if (!retainBodyFit) {s_bodyFit=false;s_bodyClearTicks=0;}
    } else s_bodyClearTicks=0;
    // Do not ease back into an obstructed view immediately after choosing
    // a clear side. That feedback loop made stair landings repeatedly orbit.
    if (!aiming && !stick && tank && moving && !retainBodyFit) {
        const float behind = WrapAngle(PlayerHeading() - s_yaw);
        const float yaw = WrapAngle(s_yaw + behind * 0.08f);
        const float pitch = s_pitch + (kDefaultPitch - s_pitch) * 0.05f;
        // Do not ease the chosen entry view back through the arrival wall
        // before the player has actually made enough space for the boom.
        if (EntryViewClearance(yaw, pitch) >= kMinDistance) {
            s_yaw = yaw;
            s_pitch = pitch;
        }
    }

    if (s_qaView) {
        s_yaw = WrapAngle(PlayerHeading() + s_qaYaw);
        s_pitch = kDefaultPitch;
    }

    // Boom along (yaw, pitch).
    const float head[3] = {
        (float)g_playerEntity.position.x,
        ViewBaseHeight() - ViewEyeHeight(),
        (float)g_playerEntity.position.z,
    };
    // recoil: rise fast toward the kick, the kick itself decays (~0.2 s)
    s_recoilPitch += (s_kickPitch - s_recoilPitch) * 0.6f;
    s_recoilYaw += (s_kickYaw - s_recoilYaw) * 0.6f;
    s_kickPitch *= 0.84f; s_kickYaw *= 0.84f;
    if (!aiming) s_recoilPitch = s_recoilYaw = s_kickPitch = s_kickYaw = 0.0f;
    const float pitch = s_pitch - s_recoilPitch;
    const float cosP = cosf(pitch), sinP = sinf(pitch);
    float viewYaw = WrapAngle(s_yaw + s_recoilYaw);
    float fwd[3] = { cosP * cosf(viewYaw), sinP, -cosP * sinf(viewYaw) };
    const float h = sqrtf(fwd[0] * fwd[0] + fwd[2] * fwd[2]);
    const float right[3] = { fwd[2] / h, 0.0f, -fwd[0] / h };
    // Over-the-shoulder offset, shortened when a wall stands close to the
    // player's right so the pivot never ends up inside or behind it.
    // On a short boom (tight spots) the offset shrinks with it, so the player
    // is not pushed off the left edge of the frame.
    const float shoulderMax = viewShoulder * (s_distance < viewDistance ? 0.35f + 0.65f * s_distance / viewDistance : 1.0f);
    float shoulder = Room3D_Raycast(head, right, ViewShoulder() + kWallMargin, 1) - kWallMargin;
    if (shoulder > shoulderMax) shoulder = shoulderMax;
    if (shoulder < 0.0f) shoulder = 0.0f;
    s_lastShoulder = shoulder;
    float pivot[3] = {
        head[0] + right[0] * shoulder,
        head[1],
        head[2] + right[2] * shoulder,
    };
    const float back[3] = { -fwd[0], -fwd[1], -fwd[2] };

    // Boom length: walls, floors and ceilings pull the camera in (tight
    // corridors give a close over-the-shoulder view, and the camera stays
    // inside the room so its own walls are never culled away), but never
    // closer than kMinDistance - inside the player.
    const float shellHit = Room3D_Raycast(pivot, back, viewDistance + kWallMargin, 1);
    float wanted = shellHit - kWallMargin;
    if (wanted > viewDistance) wanted = viewDistance;
    float throughShift = 0.0f;
    const float inRoom = wanted;
    if (!aiming) wanted = ThroughWallDistance(pivot, back, pitch, wanted, &throughShift);
    const bool through = wanted > inRoom && wanted > kMinDistance;
    if (wanted < kMinDistance) wanted = kMinDistance;

    // Side clearance: a wall beside the camera, or one the view meets at an
    // angle just ahead of it, fills that side of the frame with a few
    // magnified texels of art. Rays across the view (25, 45 and 90 degrees
    // off the line of sight, each side) measure the room on each side as
    // hit * sin(angle). The camera slides sideways by the least amount that
    // clears both sides, or to the middle when the gap is too narrow; if even
    // the middle is cramped, the boom is pulled in to where the space opens
    // up around the player.
    const float flat[3] = { fwd[0] / h, 0.0f, fwd[2] / h };
    const auto measure = [&](const float at[3], float room[2], float free[2]) {
        static const float kAngles[3] = { 0.436f, 0.785f, 1.571f };
        const float reach = kSideClearance + kMaxSideShift;
        for (int sideIndex = 0; sideIndex < 2; ++sideIndex) {
            const float sign = sideIndex == 0 ? 1.0f : -1.0f;
            room[sideIndex] = free[sideIndex] = reach;
            for (int a = 0; a < 3; ++a) {
                const float c = cosf(kAngles[a]), sn = sinf(kAngles[a]);
                const float dir[3] = { flat[0] * c + right[0] * sign * sn, 0.0f,
                                       flat[2] * c + right[2] * sign * sn };
                const float hit = Room3D_Raycast(at, dir, reach / sn, 0);
                if (hit * sn < room[sideIndex]) room[sideIndex] = hit * sn;
                if (a == 2) free[sideIndex] = hit;
            }
        }
    };
    // Slide (+ right) for measured room; *cleared = the room left on the
    // tighter side afterwards.
    const auto solve = [&](const float room[2], const float free[2], float* cleared) {
        float target;
        if (room[0] + room[1] >= 2.0f * kSideClearance) {
            const float low = kSideClearance - room[1], high = room[0] - kSideClearance;
            target = 0.0f < low ? low : (0.0f > high ? high : 0.0f);
        } else {
            target = (room[0] - room[1]) * 0.5f;
        }
        if (target > free[0] - kWallMargin) target = free[0] - kWallMargin;
        if (target < -(free[1] - kWallMargin)) target = -(free[1] - kWallMargin);
        if (target > kMaxSideShift) target = kMaxSideShift;
        if (target < -kMaxSideShift) target = -kMaxSideShift;
        const float r = room[0] - target, l = room[1] + target;
        *cleared = r < l ? r : l;
        return target;
    };
    // Evaluated at the boom's target length (not its eased length), so the
    // choice is stable while the player stands still.
    float sideRoom[2], sideFree[2], cleared = 0.0f;
    float onBoom[3];
    for (int i = 0; i < 3; ++i) onBoom[i] = pivot[i] + back[i] * wanted;
    measure(onBoom, sideRoom, sideFree);
    float target = solve(sideRoom, sideFree, &cleared);
    // A boom that is short already is not shortened again: a hat across the
    // frame is worse than a wall beside it.
    if (through) target = throughShift;
    if (!through && cleared < kSideClearance && wanted > kTightDistance) {
        float bestDistance = wanted, bestCleared = cleared, bestTarget = target;
        static const float kFractions[3] = { 0.75f, 0.5f, 0.0f };
        for (int k = 0; k < 3 && bestCleared < kSideClearance; ++k) {
            float d = wanted * kFractions[k];
            if (d < kTightDistance) d = kTightDistance;
            if (d >= bestDistance) continue;
            float at[3], room[2], free[2], c;
            for (int i = 0; i < 3; ++i) at[i] = pivot[i] + back[i] * d;
            measure(at, room, free);
            const float t = solve(room, free, &c);
            if (c > bestCleared + 50.0f) {
                bestDistance = d; bestCleared = c; bestTarget = t;
                sideRoom[0] = room[0]; sideRoom[1] = room[1];
            }
        }
        wanted = bestDistance;
        target = bestTarget;
    }
    if (wanted < s_distance || s_justEntered) s_distance = wanted;
    else s_distance += (wanted - s_distance) * 0.12f;
    s_justEntered = false;
    // The slide is clamped against the walls where the camera actually is.
    for (int i = 0; i < 3; ++i) onBoom[i] = pivot[i] + back[i] * s_distance;
    for (int sideIndex = 0; sideIndex < 2; ++sideIndex) {
        const float sign = sideIndex == 0 ? 1.0f : -1.0f;
        const float dir[3] = { right[0] * sign, 0.0f, right[2] * sign };
        sideFree[sideIndex] = Room3D_Raycast(onBoom, dir, kSideClearance + kMaxSideShift, 1);
    }
    for (int k = 0; k < 2; ++k) { s_sideRoom[k] = sideRoom[k]; s_sideFree[k] = sideFree[k]; }
    if (s_snapSide) s_sideShift = target;
    else s_sideShift += (target - s_sideShift) * 0.15f;
    s_snapSide = false;
    // Easing can lag behind a wall that is getting closer: clamp to the space
    // actually available this tick.
    if (through) sideFree[0] = sideFree[1] = kSideClearance + kMaxSideShift;
    if (s_sideShift > sideFree[0] - kWallMargin) s_sideShift = sideFree[0] - kWallMargin;
    if (s_sideShift < -(sideFree[1] - kWallMargin)) s_sideShift = -(sideFree[1] - kWallMargin);
    float camera[3] = {
        onBoom[0] + right[0] * s_sideShift,
        onBoom[1],
        onBoom[2] + right[2] * s_sideShift,
    };
    float tilt = 0.0f;   // a lifted camera looks down at the player, not over the hat
    if (s_distance < kTightDistance && s_aimBlend < 1.0f) {
        const float up[3] = { 0.0f, -1.0f, 0.0f };
        float lift = kTightLift * (1.0f - s_aimBlend) *
                     (kTightDistance - s_distance) / (kTightDistance - kMinDistance);
        // measured at the player: the camera itself may stand inside the wall behind
        const float room = Room3D_Raycast(head, up, kTightLift + kWallMargin, 1) - kWallMargin;
        if (lift > room) lift = room;
        if (lift > 0.0f) { camera[1] -= lift; pivot[1] -= lift; tilt = lift * 4000.0f / s_distance; }
    }
    // A ledge can pass below the head ray while covering the torso. Prefer
    // a roomy nearby orbit over an extreme close-up. Keep a successful fit
    // while the normal camera is obstructed, avoiding repeated searches.
    if (retainBodyFit || !ShellBodyVisible(camera)) {
        float candidate[3];
        if (s_bodyDistance > viewDistance) s_bodyDistance = viewDistance;
        const bool keepDirection = aiming || stick || steadyStairView;
        bool fitted = s_bodyFit && (!keepDirection || fabsf(WrapAngle(s_bodyYaw - viewYaw)) < 0.01f) &&
                      BodyView(s_bodyYaw, pitch, s_bodyDistance, candidate);
        if (!fitted) {
            float bestScore = -1e30f;
            const float distances[] = { viewDistance, viewDistance * (2.0f / 3.0f), kMinDistance };
            // While aiming, keep the sight direction under player control.
            // A collision may shorten the boom, but must not rotate the shot.
            // On a walked stair route, shorten the boom rather than search
            // for a different yaw every time a tread/landing hides the torso.
            // Manual orbit and aiming also retain the player's direction.
            for (int step = 0; step <= (keepDirection ? 0 : 6); ++step) {
                for (int side = 0; side < (step == 0 || step == 6 ? 1 : 2); ++side) {
                    const float offset = step * kPi / 6.0f * (side == 0 ? 1.0f : -1.0f);
                    const float yaw = WrapAngle(viewYaw + offset);
                    for (int d = 0; d < 3; ++d) {
                        float at[3];
                        const float score = distances[d] - fabsf(offset) * 400.0f;
                        if (score <= bestScore || !BodyView(yaw, pitch, distances[d], at)) continue;
                        for (int i = 0; i < 3; ++i) candidate[i] = at[i];
                        s_bodyYaw = yaw; s_bodyDistance = distances[d];
                        bestScore = score;
                        fitted = true;
                    }
                }
            }
            if (fitted)
                dbg_printf("[modern-camera] body view fitted yaw=%.2f distance=%.0f player=(%d,%d,%d)\n",
                    s_bodyYaw, s_bodyDistance, (int)g_playerEntity.position.x,
                    (int)g_playerEntity.position.y, (int)g_playerEntity.position.z);
        }
        s_bodyFit = fitted;
        if (fitted) {
            tilt = 0.0f;
            s_yaw = viewYaw = s_bodyYaw;
            s_distance = s_bodyDistance;
            s_sideShift = 0.0f;
            s_snapSide = true;
            fwd[0] = cosP * cosf(viewYaw); fwd[1] = sinP; fwd[2] = -cosP * sinf(viewYaw);
            for (int i = 0; i < 3; ++i) {
                camera[i] = candidate[i];
                pivot[i] = camera[i] + fwd[i] * s_distance;
            }
        }
    } else s_bodyFit = false;
    // When even the shortest boom is outside the room (a door just walked
    // through), the wall behind faces away from the camera and the room
    // renderer culls it. Furniture and door frames between the camera and
    // the player are cut away by the near plane instead; walls never are, so
    // the room's sides stay whole. Probe from the shoulder pivot, the head
    // and the chest.
    s_wallClip = 0.0f;
    const float targets[3][3] = {
        { pivot[0], pivot[1], pivot[2] },
        { head[0], head[1], head[2] },
        { head[0], head[1] + kEyeHeight * 0.45f, head[2] },
    };
    for (int t = 0; t < 3; ++t) {
        float dir[3] = { camera[0] - targets[t][0], camera[1] - targets[t][1],
                         camera[2] - targets[t][2] };
        const float len = sqrtf(dir[0] * dir[0] + dir[1] * dir[1] + dir[2] * dir[2]);
        if (len < 1.0f) continue;
        for (int i = 0; i < 3; ++i) dir[i] /= len;
        float hit = Room3D_Raycast(targets[t], dir, len, 2);
        const float drawn = Room3D_Raycast(targets[t], dir, len, 3);
        if (drawn < hit && DoorFrameBehind(targets[t], dir, len, drawn)) hit = drawn;
        if (hit < len) {
            // Depth of the obstruction from the camera along the view.
            const float depth = (len - hit) * (fwd[0] * -dir[0] + fwd[1] * -dir[1] + fwd[2] * -dir[2]);
            if (depth + kWallMargin > s_wallClip) s_wallClip = depth + kWallMargin;
        }
    }
    const float hit = shellHit;
    // Out through the wall behind: its door frame stands proud of it on both
    // sides of the view, where no probe passes.
    if (!s_bodyFit && shellHit + 380.0f < s_distance && s_wallClip < s_distance - shellHit + 380.0f)
        s_wallClip = s_distance - shellHit + 380.0f;
    if (s_wallClip > s_distance - 200.0f) s_wallClip = s_distance - 200.0f;   // never past the player
    if (s_wallClip < 0.0f) s_wallClip = 0.0f;

    // Scripted visual checks (RE1_TEST_SHOT_ENTRY=1): ask the renderer for a
    // frame on fixed ticks after each room entry, named after the room.
    static const bool entryShots = std::getenv("RE1_TEST_SHOT_ENTRY") != NULL;
    if (entryShots) {
        static const int kTicks[] = { 1, 4, 10, 25, 50, 90 };
        ++s_entryTick;
        for (size_t k = 0; k < sizeof(kTicks) / sizeof(kTicks[0]); ++k) {
            if (s_entryTick == kTicks[k]) {
                snprintf(g_testShotName, sizeof(g_testShotName), "entry-s%u-r%02X-t%03d.ppm",
                         (unsigned int)g_stageId + 1, (unsigned int)g_roomId, s_entryTick);
            }
        }
    }
    s_justEntered = false;
    static int s_traceTicks = 0;
    if (s_lastLoggedRoom != (int)g_roomId) { s_traceTicks = 12; s_lastLoggedRoom = g_roomId; }
    if (s_traceTicks > 0) {
        --s_traceTicks;
        dbg_printf("[modern-camera] tick player=(%d,%d,%d) yaw=%.2f pitch=%.2f hit=%.0f dist=%.0f clip=%.0f shoulder=%.0f side=%.0f room=%.0f/%.0f free=%.0f/%.0f right=(%.2f,%.2f)\n",
                   (int)g_playerEntity.position.x, (int)g_playerEntity.position.y,
                   (int)g_playerEntity.position.z, s_yaw, pitch, hit, s_distance, s_wallClip, s_lastShoulder, s_sideShift, s_sideRoom[0], s_sideRoom[1], s_sideFree[0], s_sideFree[1], right[0], right[2]);
    }

    for (int i = 0; i < 3; ++i) {
        s_from[i] = camera[i];
        s_to[i] = pivot[i] + fwd[i] * 4000.0f;
    }
    s_to[1] += tilt;
    s_valid = true;
    if (trace && traceTick % 3 == 0)
        dbg_printf("[modern-camera] aim framing active=%d blend=%.3f distance=%.1f shoulder=%.1f focal=%d\n",
            aiming ? 1 : 0, s_aimBlend, s_distance, s_lastShoulder, ViewFocal());
    if (trace && traceTick % 3 == 0)
        dbg_printf("[modern-camera] path player=(%d,%d,%d) guide=%.1f from=(%.1f,%.1f,%.1f) yaw=%.4f pitch=%.4f fit=%d\n",
            (int)g_playerEntity.position.x,(int)g_playerEntity.position.y,(int)g_playerEntity.position.z,
            ViewBaseHeight(),s_from[0],s_from[1],s_from[2],s_yaw,s_pitch,s_bodyFit?1:0);

    // Same record layout as RDT_Camera.cam_from_x .. fov.
    int cam[8] = {
        (int)lroundf(s_from[0]), (int)lroundf(s_from[1]), (int)lroundf(s_from[2]),
        (int)lroundf(s_to[0]), (int)lroundf(s_to[1]), (int)lroundf(s_to[2]),
        0, 0,
    };
    set_scene_render_param(ViewFocal());
    MatrixToCamera((MATRIX*)cam);
    s_wasActive = true;
}

// Explicit test-only view setup; production input still drives firing.
void ModernCamera_Kick(float up, float side)
{
    if (!s_active) return;
    s_kickPitch += up;
    s_kickYaw += side;
    if (s_kickPitch > 0.25f) s_kickPitch = 0.25f;
}

void ModernCamera_TestAim(float yaw, float pitch)
{
    if (!std::getenv("RE1_GAMEPLAY_TEST_FILE")) return;
    s_yaw=WrapAngle(yaw);
    s_pitch=pitch<kMinAimPitch?kMinAimPitch:(pitch>kMaxPitch?kMaxPitch:pitch);
}

// Compare framing against real weapon animations in one isolated QA session.
void ModernCamera_TestAimFraming(float distance,float shoulder,float eyeHeight,int focal)
{
    if (!std::getenv("RE1_GAMEPLAY_TEST_FILE")) return;
    if (distance<kMinDistance || distance>4000 || shoulder<0 || shoulder>2400 ||
        eyeHeight<1500 || eyeHeight>3200 || focal<160 || focal>320) return;
    s_aimFraming={distance,shoulder,eyeHeight,focal};
    s_snapSide=true;
}
