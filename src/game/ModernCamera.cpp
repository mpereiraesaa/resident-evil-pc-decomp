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
#include "entities/EntityCommon.h"   // NPC_ENTITIES_IDS
#include "../marni/MarniXInput.h"
#include "ModernCameraView.h"
#include "StairFrame.h"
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
const float kMaxAimPitch = 1.3f;       // while aiming: a snake or a spider at the player's feet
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

// The same downwards.
float MaxPitch()
{
    if (ModernAim_Active()) return kMaxAimPitch;
    return s_pitch > kMaxPitch ? s_pitch : kMaxPitch;
}

// Port-only: horizontal preference never changes vertical orbit or aim pitch.
void ApplyOrbitStick(float rx, float ry)
{
    s_yaw = WrapAngle(s_yaw + (g_bInvertCameraX ? rx : -rx) * kYawSpeed);
    const float lowest = MinPitch(), highest = MaxPitch();
    s_pitch -= ry * kPitchSpeed;
    if (s_pitch < lowest) s_pitch = lowest;
    if (s_pitch > highest) s_pitch = highest;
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
// How far the view has sunk to a player who was knocked down: at standing height
// it looks over them, and they lie below the picture.
float s_downDrop = 0.0f;
void UpdateDownDrop()
{
    const float kStanding = 2400.0f, kLying = 1300.0f, kLowest = 1100.0f;
    float drop = 0.0f;
    if (g_playerEntity.jointsStructs && g_playerEntity.jointCount > 0) {
        float top = 0.0f;                              // the highest joint over the feet
        for (int j = 0; j < g_playerEntity.jointCount; ++j)
            top = std::max(top, (float)(g_playerEntity.position.y - g_playerEntity.jointsStructs[j].world.t[1]));
        if (top > 0.0f && top < kLying) drop = std::min(kStanding - top, kEyeHeight - kLowest);
    }
    s_downDrop += (drop - s_downDrop) * (drop > s_downDrop ? 0.14f : 0.09f);
    if (fabsf(drop - s_downDrop) < 1.0f) s_downDrop = drop;
}
float ViewEyeHeight() { return kEyeHeight + (s_aimFraming.eyeHeight - kEyeHeight) * s_aimBlend - s_downDrop; }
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
const int   kEstablishTicks = 150;     // an authored shot of a conversation holds this long

struct Shot { float from[3], to[3], focal; };
struct Actor { const void* key; float feet[3]; bool player; float height = kCharacterHeight; };

bool s_cutWanted = false;      // a shot was placed anew this tick (ModernCamera_Update)

bool s_cutscene = false;
bool s_cutsceneWas = false;
unsigned int s_shotKey = 0xffffffffu;
unsigned int s_shotNoRoom = 0xffffffffu;   // the cut whose replacement did not fit
bool s_shotWide = false;
int  s_shotDisagree = 0;
int  s_shotTalk = 0;
bool s_fromReading = false;    // the last tick showed one of the room reading's own shots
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

// Some conversations never take the camera: the script only holds the player
// where she stands (the emergency tunnel, 5:01), and the follow camera would
// show the back of her head while somebody beside her talks.
bool s_talkScene = false;             // this tick's cutscene is one of those
bool s_placedLooming = false;         // the last placed shot has a headless back in it (Looming)
const void* s_noCloseUp = NULL;       // a speaker who cannot be shown alone here: the group instead
bool s_talkNoGroup = false;           // its people do not fit one picture
const float kTalkRadius = 7000.0f;

bool TalkScene(void)
{
    static int silent = 1000;
    silent = LipSync::LineRunning() ? 0 : silent + 1;
    const bool held = (g_menu_choice_id & 0x80) != 0 || (g_message_flags & 1) == 0;
    if (silent > 45 || !held || !Enabled() || !CutsceneCameraEnabled()) return false;
    for (int i = 0; i < 30; ++i) {
        const Entity& e = g_EnemiesList[i];
        if (!(e.status_flags & 1) || e.id < NPC_ENTITIES_IDS) continue;
        const int* at = &e.scaMatrixData.localMatrix.t[0];
        const float dx = (float)(at[0] - g_playerEntity.position.x), dz = (float)(at[2] - g_playerEntity.position.z);
        if ((at[0] != 0 || at[2] != 0) && abs(at[1] - g_playerEntity.position.y) < 2000 &&
            dx * dx + dz * dz < kTalkRadius * kTalkRadius) return true;
    }
    return false;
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

// Kneeling, sitting or lying (Barry tying the rope, Enrico against the wall):
// the head is far below where a standing one would be. Joint 1 is the head of
// the human rigs (0 and 2 are the pelvis); it turns at the neck, some 2280 up
// in somebody who stands.
float PersonHeight(const JointStruct* joints, int count, float feetY)
{
    if (!joints || count < 3) return kCharacterHeight;
    const float neck = feetY - (float)joints[1].world.t[1];
    return neck > 100.0f && neck < 1900.0f ? neck + 600.0f : kCharacterHeight;
}

int Actors(Actor* out, int max)
{
    int n = 0;
    out[n].key = &g_playerEntity; out[n].player = true;
    for (int k = 0; k < 3; ++k) out[n].feet[k] = (float)g_playerEntity.scaMatrixData.localMatrix.t[k];
    out[n].height = PersonHeight(g_playerEntity.jointsStructs, g_playerEntity.jointCount, out[n].feet[1]);
    ++n;
    for (int i = 0; i < 30 && n < max; ++i) {
        const Entity& e = g_EnemiesList[i];
        if (!(e.status_flags & 1)) continue;
        const int* at = &e.scaMatrixData.localMatrix.t[0];
        if (at[0] == 0 && at[2] == 0) continue;           // parked by its script: nowhere
        out[n].key = &e; out[n].player = false;
        out[n].height = e.id == 12 || e.id == 16 ? 4100.0f : kCharacterHeight;     // the Tyrants
        // where they are drawn: a scripted walk leaves `position` at its start
        for (int k = 0; k < 3; ++k) out[n].feet[k] = (float)e.scaMatrixData.localMatrix.t[k];
        if (e.id >= NPC_ENTITIES_IDS) out[n].height = PersonHeight((const JointStruct*)e.jointsStructs, e.jointCount, out[n].feet[1]);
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
    const float head[3] = { a.feet[0], a.feet[1] - a.height, a.feet[2] };
    const float mid[3] = { a.feet[0], a.feet[1] - 0.5f * a.height, a.feet[2] };
    float pf[3], ph[3], pm[3];
    if (!Project(s, a.feet, pf) || !Project(s, head, ph) || !Project(s, mid, pm)) return 0.0f;
    if (fabsf(pm[0]) > 160.0f || fabsf(pm[1]) > 120.0f) return 0.0f;
    return (pf[1] - ph[1]) / 240.0f;
}

bool CloseUpShot(const Shot& s)
{
    const float dx = s.to[0] - s.from[0], dy = s.to[1] - s.from[1], dz = s.to[2] - s.from[2];
    return 240.0f * sqrtf(dx * dx + dy * dy + dz * dz) / s.focal < kCloseUpFrame;
}

// Somebody the shot is about: big enough and near the middle.
bool Focus(const Shot& s, const Actor& a)
{
    float pm[3];
    const float mid[3] = { a.feet[0], a.feet[1] - 0.5f * kCharacterHeight, a.feet[2] };
    return FrameShare(s, a) >= kFocusShare && Project(s, mid, pm) && fabsf(pm[0]) < 0.8f * 160.0f;
}

bool WideShot(const Shot& s, const Actor* actors, int n)
{
    if (CloseUpShot(s)) return false;
    for (int i = 0; i < n; ++i) if (Focus(s, actors[i])) return false;
    return true;
}

// A big movable thing of the room (a statue, a cabinet) on the line of sight.
bool ObjectBetween(const float a[3], const float b[3])
{
    for (int i = 0; i < 14; ++i) {
        const unsigned char* o = (const unsigned char*)g_omodel_table[i];
        if (!o || (o[0] & 1) == 0) continue;
        const float half[2] = { (float)*(const short*)(o + 0x8a), (float)*(const short*)(o + 0x8e) };
        if (half[0] < 250.0f || half[1] < 250.0f) continue;      // items and switches
        const float at[2] = { (float)*(const int*)(o + 0x34), (float)*(const int*)(o + 0x3c) };
        const float feet = (float)*(const int*)(o + 0x38);
        float lo = 0.0f, hi = 1.0f;
        for (int k = 0; k < 2 && lo < hi; ++k) {
            const float p = a[k * 2] - at[k], d = b[k * 2] - a[k * 2];
            if (fabsf(d) < 1.0f) { if (fabsf(p) > half[k]) lo = 2.0f; continue; }
            float t0 = (-half[k] - p) / d, t1 = (half[k] - p) / d;
            if (t0 > t1) { const float t = t0; t0 = t1; t1 = t; }
            if (t0 > lo) lo = t0;
            if (t1 < hi) hi = t1;
        }
        if (lo >= hi || lo > 0.98f) continue;
        const float y = a[1] + (b[1] - a[1]) * lo;
        // half height; 10000 stands for "to the ceiling" (the cupboards of 2:0A)
        const float tall = 2.0f * *(const short*)(o + 0x8c);
        const float height = tall <= 0.0f ? 2200.0f : tall < 1200.0f ? 1200.0f : tall > 3600.0f ? 3600.0f : tall;
        if (y > feet - height && y < feet + 100.0f) return true;
    }
    return false;
}

// A wall stands between the eye and a character, whichever side it is drawn
// on: the eye is outside their room, or round a corner.
bool WalledOff(const float eye[3], const float feet[3])
{
    float dir[3] = { feet[0] - eye[0], feet[1] - 1900.0f - eye[1], feet[2] - eye[2] };
    const float len = sqrtf(dir[0] * dir[0] + dir[1] * dir[1] + dir[2] * dir[2]);
    if (len < 1.0f) return false;
    for (int k = 0; k < 3; ++k) dir[k] /= len;
    return Room3D_Raycast(eye, dir, len, 1) < len - 50.0f;
}

// How much of a character (feet position) the eye sees, 0 to 1: the head
// counts for half. Walls hide only from the side they are drawn on.
float Seen(const float eye[3], const float feet[3])
{
    static const float kHeight[3] = { 2600.0f, 1900.0f, 1300.0f }, kWeight[3] = { 0.5f, 0.3f, 0.2f };
    float seen = 0.0f;
    for (int i = 0; i < 3; ++i) {
        const float at[3] = { feet[0], feet[1] - kHeight[i], feet[2] };
        float dir[3] = { eye[0] - at[0], eye[1] - at[1], eye[2] - at[2] };
        const float len = sqrtf(dir[0] * dir[0] + dir[1] * dir[1] + dir[2] * dir[2]);
        if (len < 1.0f) continue;
        for (int k = 0; k < 3; ++k) dir[k] /= len;
        if (Room3D_Raycast(at, dir, len, 3) < len || Room3D_Raycast(at, dir, len, 2) < len ||
            ObjectBetween(eye, at)) continue;
        seen += kWeight[i];
    }
    return seen;
}

// Somebody stands at the lens: the near plane cuts them open.
bool AtTheLens(const Shot& s, const Actor& a, float limit = 1100.0f)
{
    const float d[2] = { a.feet[0] - s.from[0], a.feet[2] - s.from[2] };
    const float f[2] = { s.to[0] - s.from[0], s.to[2] - s.from[2] };
    const float away = sqrtf(d[0] * d[0] + d[1] * d[1]), flat = sqrtf(f[0] * f[0] + f[1] * f[1]);
    return away < limit && s.from[1] < a.feet[1] + 200.0f && s.from[1] > a.feet[1] - a.height - 200.0f &&
           away > 1.0f && d[0] * f[0] + d[1] * f[1] > 0.5f * away * flat;
}

// A large body in the picture with the head cut off by its upper edge (Chris
// beside Rebecca in ROOM1000's camera 3).
bool Headless(const Shot& s, const Actor& a)
{
    const float head[3] = { a.feet[0], a.feet[1] - 0.92f * a.height, a.feet[2] };
    const float mid[3] = { a.feet[0], a.feet[1] - 0.5f * a.height, a.feet[2] };
    float ph[3], pm[3];
    return Project(s, head, ph) && Project(s, mid, pm) && ph[1] < -88.0f && pm[1] > -80.0f && pm[1] < 120.0f &&
           fabsf(pm[0]) < 175.0f && pm[1] - ph[1] > 70.0f;
}

// An authored shot whose people cannot be seen in the 3D room: every one it
// is about has the head outside the picture, or stands behind something; or
// somebody fills the lens or stands there without a head.
// Head and shoulders at the bottom of a wide shot, the rest under the frame:
// Barry through the whole talk in the 2F hall. The letterbox takes the last
// lines of the authored picture.
bool CutOff(const Shot& s, const Actor& a)
{
    const float head[3] = { a.feet[0], a.feet[1] - a.height, a.feet[2] };
    const float hips[3] = { a.feet[0], a.feet[1] - 0.4f * a.height, a.feet[2] };   // cut at the knees is fine
    float ph[3], pm[3];
    return Project(s, head, ph) && Project(s, hips, pm) && fabsf(ph[0]) < 150.0f && fabsf(ph[1]) < 92.0f && pm[1] > 92.0f;
}

bool PoorShot(const Shot& s, const Actor* actors, int n)
{
    for (int i = 0; i < n; ++i) if (AtTheLens(s, actors[i])) return true;
    if (CloseUpShot(s)) return false;
    if (n > 1) for (int i = 0; i < n; ++i) if (CutOff(s, actors[i]) && Seen(s.from, actors[i].feet) > 0.0f) return true;
    for (int i = 0; i < n; ++i) if (Headless(s, actors[i]) && Seen(s.from, actors[i].feet) > 0.0f) return true;
    bool any = false;
    for (int i = 0; i < n; ++i) {
        if (!Focus(s, actors[i])) continue;
        any = true;
        const float head[3] = { actors[i].feet[0], actors[i].feet[1] - 0.9f * actors[i].height, actors[i].feet[2] };
        float p[3];
        if (Project(s, head, p) && p[1] > -88.0f && Seen(s.from, actors[i].feet) >= 0.45f) return false;
    }
    return any;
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

// Judges the authored shot; true while the cinematic shot replaces it. Within
// one authored shot the change is one-way: going back would be a cut nobody
// asked for.
// Original shots in which somebody walks into the lens moments after the cut.
// As drawings behind a fixed picture that passed; as solid bodies they are cut
// open. Nothing at the cut itself tells, so they are named.
bool KnownPoorShot(unsigned int key)
{
    static const unsigned int kShots[] = {
        (2u << 16) | (0x0Au << 8) | 6u,      // 3:0A camera 6: Barry kneels down to Enrico
    };
    for (unsigned int shot : kShots) if (shot == key) return true;
    return false;
}

bool CutsceneShoulder(const Shot& s, const Actor* actors, int n)
{
    const unsigned int key = ((unsigned int)g_stageId << 16) | ((unsigned int)g_roomId << 8) |
                             (unsigned int)g_roomCameraId;
    bool poor = PoorShot(s, actors, n) || KnownPoorShot(key);
    // At the cut, somebody a few steps from the lens counts: a shot that is
    // given up a moment later is a flash.
    if (key != s_shotKey) for (int i = 0; i < n && !poor; ++i) poor = AtTheLens(s, actors[i], 1500.0f);
    const bool wide = key != s_shotNoRoom &&
                      (poor || (WideShot(s, actors, n) && !PlayerElsewhere(s) && SomebodyShown(s, actors, n)));
    if (key != s_shotKey || !s_cutsceneWas) {
        if (key != s_shotKey) {
            dbg_printf("[modern-camera] cutscene shot stage %u room %02X camera %u: %s\n",
                       (unsigned int)g_stageId + 1, (unsigned int)g_roomId, (unsigned int)g_roomCameraId,
                       poor ? "people hidden or cropped, cinematic shot" :
                       wide ? "wide, cinematic shot" : "framed, authored");
            s_shotWide = wide;
            s_shotDisagree = s_shotTalk = 0;
            s_noCloseUp = NULL;
            s_shotCut = true;
        }
        s_shotKey = key;
    }
    // A long conversation in one held authored shot: it has set the scene; the
    // speakers get their own shots (CoverTalk).
    ++s_shotTalk;
    if (!s_shotWide && key != s_shotNoRoom && s_shotTalk >= kEstablishTicks &&
        (LipSync::Speaker() || s_fromReading) &&      // back from a reading's shot: at once
        !CloseUpShot(s)) {
        int shown = 0;
        for (int i = 0; i < n; ++i) if (FrameShare(s, actors[i]) > 0.0f && Seen(s.from, actors[i].feet) > 0.5f) ++shown;
        if (shown >= 2) { s_shotWide = s_shotCut = true; s_shotDisagree = 0; s_fromReading = false; return true; }
    }
    if (wide && !s_shotWide) {
        // somebody walking into the lens cannot wait a second
        for (int i = 0; i < n; ++i) if (AtTheLens(s, actors[i])) { s_shotDisagree += kVerdictTicks / 3; break; }
        if ((s_shotDisagree += poor ? 2 : 1) >= kVerdictTicks) {
            s_shotWide = true;
            s_shotDisagree = 0;
            s_shotCut = true;
        }
    } else s_shotDisagree = 0;
    s_fromReading = false;
    return s_shotWide;
}

// ---- A wide shot becomes a static cinematic shot --------------------------
// The authored wide shots were taken from the room's corners for the
// pre-rendered art; the characters are specks in them. The first replacement
// was a moving shoulder view, which swung around with every turn of the
// player's head and read as camera noise. The replacement is now one fixed
// camera per cut, placed on the authored shot's line of sight but dollied in
// to a medium shot of the people in it: the player, whoever the authored shot
// shows, and the line's speaker. Of the angles that fit the room it takes the
// one that sees them best, preferring the authored one and their faces. It
// holds still for the cut, but for a barely visible push in; the aim pans,
// easing in and out, when a subject walks out of the middle of the frame.
const float kCineShare = 0.48f;       // a subject's height as a share of the frame
const float kCineLeastRoom = 0.6f;    // of the wanted distance; closer crops the people
const float kCineNearRoom = 0.36f;    // the same for one person talking
const float kCineMinDistance = 1500.0f;
const float kCineMaxDistance = 9000.0f;
const float kCinePitch = 0.10f;       // radians, positive looks down

const float kCinePush = 0.04f;        // how far the push in goes, of the distance
const float kCineSpring = 2.6f;       // 1/s: a pan settles in about two seconds

struct Cine { float from[3]; bool valid; float clip; };
Cine s_cine = {};
float s_cineAim[3];
float s_cineFromGoal[3], s_cineAimGoal[3], s_cineFromSpeed[3], s_cineAimSpeed[3];
bool  s_cinePanning = false, s_cineRecut = false;
bool  s_cineHeld = false;             // the group has no room: the authored shot stands in for it
int   s_cineAge = 0;                  // ticks since the last cut
unsigned int s_cineRoom = 0;
const void* s_lastSpeaker = NULL;     // the pauses between two lines keep the framing

// A long conversation in one authored shot is covered as a film would: the
// group first, then whoever talks, from beside the listener's shoulder. Every
// view stays on one side of the line between the two, so nobody swaps sides.
const int   kCoverTicks = 90;         // the least a shot holds before the next speaker's
const int   kReverseTicks = 60;       // the same for a reading's own pair of shots
const int   kCoverSilence = 75;       // nobody talks: back to the group
const float kCoverShare = 0.68f;      // the speaker's height as a share of the frame
const void* s_cineFocus = NULL;       // the actor this shot is on; NULL: the group
const void* s_talker = NULL;
int   s_talkTicks = 0, s_silentTicks = 0;
struct TalkLine { bool on; float at[2], dir[2], side; };
TalkLine s_talkLine = {};

float LineSide(const TalkLine& l, const float p[3])
{
    return l.dir[0] * (p[2] - l.at[1]) - l.dir[1] * (p[0] - l.at[0]);
}

// Somebody else's body between the eye and a point of a character?
bool BodyBetween(const float eye[3], const float at[3], const float self[3], const Actor* others, int n)
{
    const float d[2] = { at[0] - eye[0], at[2] - eye[2] }, l2 = d[0] * d[0] + d[1] * d[1];
    if (l2 < 1.0f) return false;
    for (int i = 0; i < n; ++i) {
        const float* o = others[i].feet;
        if (fabsf(o[0] - self[0]) + fabsf(o[2] - self[2]) < 1.0f) continue;
        const float t = ((o[0] - eye[0]) * d[0] + (o[2] - eye[2]) * d[1]) / l2;
        if (t <= 0.0f || t >= 0.97f) continue;
        const float x = eye[0] + d[0] * t - o[0], z = eye[2] + d[1] * t - o[2], y = eye[1] + (at[1] - eye[1]) * t;
        if (x * x + z * z < 420.0f * 420.0f && y > o[1] - kCharacterHeight && y < o[1]) return true;
    }
    return false;
}

// Somebody at the lens: a step more and the picture is of their inside, cut
// open by the near plane (Chris crosses in front of the dying Barry, 5:02).
const float kLensRoom = 900.0f;
bool BodyAtLens(const float eye[3], const Actor* actors, int n)
{
    for (int i = 0; i < n; ++i) {
        const float* o = actors[i].feet;
        const float dx = o[0] - eye[0], dz = o[2] - eye[2];
        if (dx * dx + dz * dz < kLensRoom * kLensRoom && eye[1] > o[1] - actors[i].height - 300.0f && eye[1] < o[1] + 300.0f)
            return true;
    }
    return false;
}

// Seen(), and not behind another character either.
float SeenPast(const float eye[3], const float feet[3], const Actor* others, int n)
{
    float seen = Seen(eye, feet);
    const float head[3] = { feet[0], feet[1] - 2600.0f, feet[2] }, chest[3] = { feet[0], feet[1] - 1900.0f, feet[2] };
    if (BodyBetween(eye, head, feet, others, n)) seen -= 0.5f;
    if (BodyBetween(eye, chest, feet, others, n)) seen -= 0.3f;
    return seen > 0.0f ? seen : 0.0f;
}

// Critically damped: starts and stops without a jerk.
void Ease(float* x, float* speed, float goal)
{
    const float dt = 1.0f / 30.0f, most = 1500.0f;        // a long way does not start faster
    float ahead = goal - *x;
    if (ahead > most) ahead = most;
    if (ahead < -most) ahead = -most;
    *speed += (kCineSpring * kCineSpring * ahead - 2.0f * kCineSpring * *speed) * dt;
    *x += *speed * dt;
}

bool IsYawn(int id) { return id == ENEMY_YAWN_1 || id == ENEMY_YAWN_2; }

// The people this cut is about, at chest height (-Y up).
int CineSubjects(const Shot& s, const Actor* actors, int n, float out[][3], const float** speakerOut)
{
    const void* speaker = LipSync::Speaker();
    if (!speaker) speaker = s_lastSpeaker;
    int count = 0;
    *speakerOut = NULL;
    bool snake = false;
    for (int i = 0; i < n && count < 32; ++i) {
        // The great snake is a chain of entities, most of them still in the wall
        // when it appears: its head, the first of them, is who the shot is about.
        if (!actors[i].player && IsYawn(((const Entity*)actors[i].key)->id)) {
            if (snake) continue;
            snake = true;
            if (((const Entity*)actors[i].key)->health < 0) continue;       // dissolving on the floor
        }
        const bool talking = speaker && actors[i].key == speaker;
        if (s_talkScene) {                     // the player and the people beside them
            if (!actors[i].player && ((const Entity*)actors[i].key)->id < NPC_ENTITIES_IDS) continue;
            const float dx = actors[i].feet[0] - actors[0].feet[0], dz = actors[i].feet[2] - actors[0].feet[2];
            if (dx * dx + dz * dz > kTalkRadius * kTalkRadius) continue;
        } else if (!talking && FrameShare(s, actors[i]) <= 0.0f && (!actors[i].player || PlayerElsewhere(s))) continue;
        out[count][0] = actors[i].feet[0];
        out[count][1] = actors[i].feet[1] - 0.62f * actors[i].height;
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
    // The push in runs over about ten seconds of a held shot.
    const float t = s_cineAge < 300 ? (float)s_cineAge / 300.0f : 1.0f;
    const float push = kCinePush * t * t * (3.0f - 2.0f * t);
    float len = 0.0f;
    for (int i = 0; i < 3; ++i) {
        s_from[i] = s_cine.from[i] + (s_cineAim[i] - s_cine.from[i]) * push;
        s_to[i] = s_cineAim[i];
        len += (s_to[i] - s_from[i]) * (s_to[i] - s_from[i]);
    }
    len = sqrtf(len);
    // Furniture in front of the people is cut by the near plane. The depth is
    // the cut's own: measured every tick, things blinked in and out.
    s_wallClip = s_cine.clip;
    if (s_wallClip > len - 200.0f) s_wallClip = len - 200.0f;
    if (s_wallClip < 0.0f) s_wallClip = 0.0f;
    s_distance = len;
    s_valid = true;
    int cam[8] = { (int)lroundf(s_from[0]), (int)lroundf(s_from[1]), (int)lroundf(s_from[2]),
        (int)lroundf(s_to[0]), (int)lroundf(s_to[1]), (int)lroundf(s_to[2]), 0, 0 };
    set_scene_render_param(kFocal);
    MatrixToCamera((MATRIX*)cam);
}

// Place the cut's camera: on the authored line of sight, dollied in until
// the subjects fill the frame, pulled back out of walls, level with a slight
// downward tilt. The authored direction is tried first, then the angles round
// it, a higher camera and a closer one, until everybody is in clear view.
// `facing` (optional): each subject's heading, for a view of their faces.
// The height of the character a subject point belongs to (a Tyrant is half as
// tall again as a person, somebody kneeling much lower).
float SubjectHeight(const float subject[3], const Actor* others, int n)
{
    for (int i = 0; i < n; ++i)
        if (fabsf(others[i].feet[0] - subject[0]) + fabsf(others[i].feet[2] - subject[2]) < 1.0f) return others[i].height;
    return kCharacterHeight;
}

// A bystander in front of the subject or right behind them (somebody standing over
// a kneeling speaker), large, their head cut off by the frame: a headless body
// beside the face that speaks. At the very edge it is an
// ordinary shoulder.
bool Looming(const Shot& view, const float subject[3], const Actor* others, int n)
{
    const float dx = subject[0] - view.from[0], dz = subject[2] - view.from[2];
    for (int i = 0; i < n; ++i) {
        const Actor& a = others[i];
        if (fabsf(a.feet[0] - subject[0]) + fabsf(a.feet[2] - subject[2]) < 1.0f) continue;
        const float ox = a.feet[0] - view.from[0], oz = a.feet[2] - view.from[2];
        if (ox * ox + oz * oz >= 1.8f * (dx * dx + dz * dz)) continue;
        const float head[3] = { a.feet[0], a.feet[1] - 0.97f * a.height, a.feet[2] };
        float ph[3];
        if (Project(view, head, ph) && ph[1] < -66.0f && fabsf(ph[0]) < 125.0f) return true;
    }
    return false;
}

// The listener's hair at the lower edge and nothing more of them: the lens
// looks down over their head (Chris against the end wall of 4:08's corridor,
// Rebecca two steps in front of him).
bool HairOnly(const Shot& view, const float subject[3], const Actor* others, int n)
{
    for (int i = 0; i < n; ++i) {
        const Actor& a = others[i];
        if (fabsf(a.feet[0] - subject[0]) + fabsf(a.feet[2] - subject[2]) < 1.0f) continue;
        const float head[3] = { a.feet[0], a.feet[1] - a.height, a.feet[2] };
        const float chest[3] = { a.feet[0], a.feet[1] - 0.7f * a.height, a.feet[2] };
        float ph[3], pc[3];
        if (Project(view, head, ph) && ph[1] > 10.0f && ph[1] < 92.0f && fabsf(ph[0]) < 150.0f &&
            (!Project(view, chest, pc) || pc[1] > 84.0f)) return true;
    }
    return false;
}

// Share of the frame taken by things close to the lens: a cupboard's side, the
// lid of a tank. The people may well be seen past them, and yet the shot is of
// the cupboard. Close: nearer than `reach`, short of the people.
float Foreground(const Shot& view, float reach)
{
    float f[3], len = 0.0f;
    for (int i = 0; i < 3; ++i) { f[i] = view.to[i] - view.from[i]; len += f[i] * f[i]; }
    len = sqrtf(len);
    if (len < 1.0f) return 0.0f;
    for (int i = 0; i < 3; ++i) f[i] /= len;
    const float flat = sqrtf(f[0] * f[0] + f[2] * f[2]);
    if (flat < 0.1f) return 0.0f;
    const float r[3] = { f[2] / flat, 0.0f, -f[0] / flat };
    const float d[3] = { f[1] * r[2] - f[2] * r[1], f[2] * r[0] - f[0] * r[2], f[0] * r[1] - f[1] * r[0] };
    int hits = 0;
    for (int y = -1; y <= 1; ++y) for (int x = -2; x <= 2; ++x) {
        const float u = 60.0f * x / view.focal, v = 55.0f * y / view.focal;       // of 160 and 90
        float dir[3], n = 0.0f;
        for (int i = 0; i < 3; ++i) { dir[i] = f[i] + u * r[i] + v * d[i]; n += dir[i] * dir[i]; }
        n = sqrtf(n);
        for (int i = 0; i < 3; ++i) dir[i] /= n;
        const float past[3] = { view.from[0] + dir[0] * reach, view.from[1] + dir[1] * reach, view.from[2] + dir[2] * reach };
        if (Room3D_Raycast(view.from, dir, reach, 0) < reach || ObjectBetween(view.from, past)) ++hits;
    }
    return (float)hits / 15.0f;
}

bool PlaceCine(const Shot& s, const float (*subjects)[3], int n, const float aim[3],
               const float* speaker = NULL, const float* facing = NULL,
               const Actor* others = NULL, int othersCount = 0, float share = kCineShare)
{
    float f[3] = { s.to[0] - s.from[0], 0.0f, s.to[2] - s.from[2] };
    float fl = sqrtf(f[0] * f[0] + f[2] * f[2]);
    if (fl < 1.0f) { const float h = PlayerHeading(); f[0] = cosf(h); f[2] = -sinf(h); fl = 1.0f; }
    f[0] /= fl; f[2] /= fl;
    const float base = atan2f(-f[2], f[0]);
    float heights[32], tallest = kCharacterHeight;
    for (int i = 0; i < n && i < 32; ++i) {
        heights[i] = SubjectHeight(subjects[i], others, othersCount);
        if (heights[i] > tallest) tallest = heights[i];
    }
    float bestFrom[3] = { aim[0], aim[1], aim[2] }, bestScore = -1e9f, bestShare = 0.0f, bestSeen = 0.0f, bestWalled = 0.0f, bestLift = 0.0f;
    static const float offsets[13] = { 0.0f, 0.35f, -0.35f, 0.7f, -0.7f, 1.05f, -1.05f, 1.4f, -1.4f,
                                       1.9f, -1.9f, 2.4f, -2.4f };
    static const float pitches[3] = { kCinePitch, 0.24f, 0.40f };
    // the two near ones are for whoever talks: from the waist up, the lens in
    // front of a listener there is no seeing past
    static const float reaches[4] = { 1.0f, 0.75f, 0.52f, 0.4f };
    const bool alone = n == 1 && share == kCoverShare;
    const float leastRoom = alone ? kCineNearRoom : kCineLeastRoom;
    for (int o = 0; o < 13; ++o) {
        const float yaw = base + offsets[o];
        const float fw[3] = { cosf(yaw), 0.0f, -sinf(yaw) };
        const float right[3] = { -sinf(yaw), 0.0f, -cosf(yaw) };
        // the group's extent across and along the view
        float minR = 0.0f, maxR = 0.0f, minD = 0.0f, faces = 0.0f, facesOf = 0.0f;
        for (int i = 0; i < n; ++i) {
            const float ox = subjects[i][0] - aim[0], oz = subjects[i][2] - aim[2];
            const float r = ox * right[0] + oz * right[2], d = ox * fw[0] + oz * fw[2];
            if (i == 0 || r < minR) minR = r;
            if (i == 0 || r > maxR) maxR = r;
            if (i == 0 || d < minD) minD = d;
            if (facing) {
                const float weight = subjects[i] == speaker ? 2.0f : 1.0f;
                faces -= weight * (cosf(facing[i]) * fw[0] - sinf(facing[i]) * fw[2]);
                facesOf += weight;
            }
        }
        float want = (float)kFocal * tallest / (240.0f * share);
        const float across = (float)kFocal * (maxR - minR + 1400.0f) / (320.0f * 0.8f);
        if (across > want) want = across;
        want -= minD;                        // the nearest subject sets the distance
        if (want < kCineMinDistance) want = kCineMinDistance;
        if (want > kCineMaxDistance) want = kCineMaxDistance;
        const float back[3] = { -fw[0], 0.0f, -fw[2] };
        const float clear = Room3D_Raycast(aim, back, want + kWallMargin, 1) - kWallMargin;
        // k 2: aimed a little higher, for people standing over somebody who lies
        for (int p = 0; p < 3; ++p) for (int k = 0; k < (n > 1 ? 3 : alone ? 4 : 2); ++k) {
            float distance = want * reaches[n > 1 ? k % 2 : k];
            if (clear < distance) distance = clear;
            if (distance < kCineMinDistance) distance = kCineMinDistance;
            if (k == 1 && distance / want < leastRoom) continue;
            const float from[3] = { aim[0] + back[0] * distance, aim[1] - distance * tanf(pitches[p]),
                                    aim[2] + back[2] * distance };   // -Y up
            // under the ceiling
            if (p > 0) {
                const float level[3] = { from[0], aim[1], from[2] }, up[3] = { 0.0f, -1.0f, 0.0f };
                const float rise = aim[1] - from[1];
                if (Room3D_Raycast(level, up, rise + kWallMargin, 1) < rise + kWallMargin) continue;
            }
            const float lift = n > 1 && k == 2 ? 0.13f * distance : 0.0f;
            const Shot view = { { from[0], from[1], from[2] }, { aim[0], aim[1] - lift, aim[2] }, (float)kFocal };
            float seen = 0.0f, seenOf = 0.0f, cropped = 0.0f, walled = 0.0f;
            for (int i = 0; i < n; ++i) {
                const float weight = subjects[i] == speaker ? 2.0f : 1.0f;
                const float feet[3] = { subjects[i][0], subjects[i][1] + 0.62f * heights[i], subjects[i][2] };
                const float head[3] = { feet[0], feet[1] - 0.93f * heights[i], feet[2] };
                float ph[3];
                seen += weight * SeenPast(from, feet, others, othersCount);
                seenOf += weight;
                if (WalledOff(from, feet)) walled += weight;
                if (!Project(view, head, ph) || ph[1] < -72.0f || fabsf(ph[0]) > 146.0f) cropped += weight;
            }
            if (seenOf > 0.0f) { seen /= seenOf; cropped /= seenOf; walled /= seenOf; } else seen = 1.0f;
            const bool crossed = s_talkLine.on && LineSide(s_talkLine, from) * s_talkLine.side < 0.0f;
            const bool looming = n == 1 && Looming(view, subjects[0], others, othersCount);
            const bool hair = n == 1 && HairOnly(view, subjects[0], others, othersCount);
            // What stands in the way is cut by the near plane. Little of it goes
            // unnoticed; most of the way to the people slices the room open.
            float sliced = 0.0f;
            if (seen < 0.95f) {
                float dir[3] = { from[0] - aim[0], from[1] - aim[1], from[2] - aim[2] };
                const float len = sqrtf(dir[0] * dir[0] + dir[1] * dir[1] + dir[2] * dir[2]);
                for (int i = 0; i < 3; ++i) dir[i] /= len;
                const float hit = Room3D_Raycast(aim, dir, len, 2);
                if (hit < len) sliced = 1.0f - hit / len;
            }
            float score = distance / want - 0.8f * sliced + 1.6f * seen - (looming ? 0.6f : 0.0f) - (hair ? 1.0f : 0.0f) - (crossed ? 0.5f : 0.0f) - 1.2f * walled - 0.7f * cropped
                              - (BodyAtLens(from, others, othersCount) ? 2.5f : 0.0f)
                              - 0.12f * fabsf(offsets[o]) - 0.05f * p - (n > 1 && k == 2 ? 0.05f : 0.0f)
                              + (facesOf > 0.0f ? 0.18f * faces / facesOf : 0.0f);
            if (score > bestScore + 1e-4f) score -= 1.2f * Foreground(view, 0.55f * distance);   // only what may win
            if (score > bestScore + 1e-4f) {
                bestScore = score;
                bestShare = distance / want;
                bestSeen = seen;
                bestLift = lift;
                bestWalled = walled;
                s_placedLooming = looming;
                for (int i = 0; i < 3; ++i) bestFrom[i] = from[i];
            }
        }
    }
    if (bestShare < leastRoom || bestSeen < 0.3f) return false;
    if (s_talkScene && bestWalled > 0.0f) return false;      // the follow camera is better than a view from outside
    for (int i = 0; i < 3; ++i) { s_cine.from[i] = bestFrom[i]; s_cineAim[i] = aim[i]; }
    s_cineAim[1] -= bestLift;
    s_cine.valid = true;
    // Still something in front of them: the near plane cuts it away.
    s_cine.clip = 0.0f;
    if (bestSeen < 0.95f) {
        float dir[3] = { bestFrom[0] - aim[0], bestFrom[1] - aim[1], bestFrom[2] - aim[2] };
        const float len = sqrtf(dir[0] * dir[0] + dir[1] * dir[1] + dir[2] * dir[2]);
        for (int i = 0; i < 3; ++i) dir[i] /= len;
        const float hit = Room3D_Raycast(aim, dir, len, 2);
        if (hit < len) s_cine.clip = len - hit + kWallMargin;
    }
    dbg_printf("[modern-camera] cinematic shot from=(%.0f,%.0f,%.0f) aim=(%.0f,%.0f,%.0f) subjects=%d seen=%.2f clip=%.0f\n",
               bestFrom[0], bestFrom[1], bestFrom[2], aim[0], aim[1], aim[2], n, bestSeen, s_cine.clip);
    return true;
}

// Whom a held shot pans with. Somebody walking up past the lens, or right out
// of the side of the shot, leaves it: following them would turn the camera
// away from everybody else, to a wall.
int StillInShot(const float (*subjects)[3], int n, const float** speaker, float kept[][3])
{
    float axis[2] = { s_cineAim[0] - s_cine.from[0], s_cineAim[2] - s_cine.from[2] };
    const float len = sqrtf(axis[0] * axis[0] + axis[1] * axis[1]);
    int count = 0;
    const float* talking = NULL;
    for (int i = 0; i < n; ++i) {
        const float d[2] = { subjects[i][0] - s_cine.from[0], subjects[i][2] - s_cine.from[2] };
        const float away = sqrtf(d[0] * d[0] + d[1] * d[1]);
        if (len > 1.0f && (away < 0.45f * len || d[0] * axis[0] + d[1] * axis[1] < 0.76f * away * len)) continue;
        for (int k = 0; k < 3; ++k) kept[count][k] = subjects[i][k];
        if (subjects[i] == *speaker) talking = kept[count];
        ++count;
    }
    if (count > 0) *speaker = talking;
    return count;
}

// The new placement is so close to the shot on screen that a cut would only
// look like a jump: travel there instead. Returns false when it is a cut.
bool GlideCine(const Cine& was, const float wasAim[3])
{
    float a = 0.0f, b = 0.0f, dot = 0.0f, travel = 0.0f, aimTravel = 0.0f, dir[3];
    for (int i = 0; i < 3; ++i) {
        const float u = wasAim[i] - was.from[i], v = s_cineAim[i] - s_cine.from[i];
        dir[i] = s_cine.from[i] - was.from[i];
        a += u * u; b += v * v; dot += u * v;
        travel += dir[i] * dir[i];
        aimTravel += (s_cineAim[i] - wasAim[i]) * (s_cineAim[i] - wasAim[i]);
    }
    travel = sqrtf(travel);
    if (dot < 0.82f * sqrtf(a * b) || travel > 3000.0f || aimTravel > 2500.0f * 2500.0f) return false;
    if (travel > 1.0f) {
        for (int i = 0; i < 3; ++i) dir[i] /= travel;
        if (Room3D_Raycast(was.from, dir, travel, 0) < travel) return false;
    }
    for (int i = 0; i < 3; ++i) {
        s_cineFromGoal[i] = s_cine.from[i]; s_cineAimGoal[i] = s_cineAim[i];
        s_cine.from[i] = was.from[i]; s_cineAim[i] = wasAim[i];
    }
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

bool CineOutgrown(const float (*subjects)[3], int n, const float* speaker, const Actor* others, int othersCount)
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
        const float height = SubjectHeight(subjects[i], others, othersCount);
        const float feet[3] = { subjects[i][0], subjects[i][1] + 0.62f * height, subjects[i][2] };
        const float crown[3] = { feet[0], feet[1] - 0.93f * height, feet[2] };
        if (height > kCharacterHeight && Project(view, crown, p) && p[1] < -76.0f) return true;
        if (s_cine.clip <= 0.0f && SeenPast(s_cine.from, feet, others, subjects[i] == speaker ? othersCount : 0) < 0.3f)
            return true;                         // walked behind something or somebody
        if (dx * dx + dz * dz < kCineCrowded * kCineCrowded) return true;
        if (!Project(view, subjects[i], p) || fabsf(p[0]) > 150.0f || fabsf(p[1]) > 90.0f) return true;
    }
    return false;
}

// The authored eye was outside the room and the art simply left the ceiling
// out (camera 0 of the main hall, 18000 up). In the 3D room the ceiling is
// there: move the eye along its own line of sight to just inside. False when
// the shot is not blocked.
bool InsideRoom(const Shot& authored, float from[3])
{
    Shot s = authored;
    // Many aim at a point below the ground (3:03 camera 5, the helicopter's
    // view of the pad): the sight line ends where it meets the floor.
    const float floor = (float)g_playerEntity.position.y;
    if (s.to[1] > floor && s.from[1] < floor) {
        const float t = (floor - s.from[1]) / (s.to[1] - s.from[1]);
        for (int k = 0; k < 3; ++k) s.to[k] = s.from[k] + (s.to[k] - s.from[k]) * t;
    }
    float axis[3], len = 0.0f;
    for (int i = 0; i < 3; ++i) { axis[i] = s.to[i] - s.from[i]; len += axis[i] * axis[i]; }
    len = sqrtf(len);
    const float flat = sqrtf(axis[0] * axis[0] + axis[2] * axis[2]);
    // looking well down: a level or rising view past the room's edge is meant
    if (len < 4000.0f || flat < 1.0f || axis[1] < 0.35f * len) return false;
    const float right[3] = { axis[2] / flat, 0.0f, -axis[0] / flat };
    float nearest = len;
    static const float kAcross[5] = { 0.0f, 0.22f, -0.22f, 0.0f, 0.0f }, kDown[5] = { 0.0f, 0.0f, 0.0f, 0.2f, -0.2f };
    for (int r = 0; r < 5; ++r) {
        // from a little in front of the target back to the eye
        float at[3], dir[3], reach = 0.0f;
        for (int i = 0; i < 3; ++i) {
            at[i] = s.to[i] - axis[i] * 0.1f + right[i] * kAcross[r] * len + (i == 1 ? kDown[r] * len * 0.5f : 0.0f);
            dir[i] = s.from[i] - at[i];
            reach += dir[i] * dir[i];
        }
        reach = sqrtf(reach);
        for (int i = 0; i < 3; ++i) dir[i] /= reach;
        const float hit = Room3D_Raycast(at, dir, reach, 3);
        if (hit > reach - 300.0f) return false;           // seen past it: only something in the way
        if (r == 0) nearest = hit + 0.1f * len;
    }
    const float distance = nearest - 400.0f;
    if (distance < 2500.0f) return false;
    for (int i = 0; i < 3; ++i) from[i] = s.to[i] - axis[i] / len * distance;
    return true;
}

float Heading(const Actor& a)
{
    const int angle = a.player ? g_playerEntity.directionAngle : ((const Entity*)a.key)->angle;
    return (float)(angle & 0xfff) * (2.0f * kPi / 4096.0f);
}

// A shot written for the room, and then somebody taller walks into it (the
// Tyrant, free of his capsule): the rest of that cut is framed here instead.
bool ReadingOutgrown(const Shot& s, const Actor* actors, int n)
{
    static unsigned int outgrown = 0xffffffffu;
    static int ticks = 0;
    const unsigned int key = ((unsigned int)g_stageId << 16) | ((unsigned int)g_roomId << 8) |
                             (unsigned int)g_roomCameraId;
    if (key == outgrown) return true;
    outgrown = 0xffffffffu;
    bool cropped = false;
    for (int i = 0; i < n; ++i) {
        const float head[3] = { actors[i].feet[0], actors[i].feet[1] - 0.97f * actors[i].height, actors[i].feet[2] };
        float p[3];
        // A person who stands before they kneel into a low shot is no reason.
        if (actors[i].height > 1.1f * kCharacterHeight && Focus(s, actors[i]) && Project(s, head, p) && p[1] < -76.0f)
            cropped = true;
    }
    ticks = cropped ? ticks + 1 : 0;
    if (ticks < 12) return false;
    ticks = 0;
    outgrown = key;
    return true;
}

// A reading may give a camera a second framing, for while somebody other than
// the player speaks: shot and reverse shot. Each holds for a while, so a quick
// answer does not cut back and forth, and stays through the pauses.
void ReverseShot(Shot* s, const void* player)
{
    static unsigned int shown = 0xffffffffu;
    static bool other = false;
    static int held = 0;
    const unsigned int key = ((unsigned int)g_stageId << 16) | ((unsigned int)g_roomId << 8) |
                             (unsigned int)g_roomCameraId;
    if (key != shown || !s_fromReading) { shown = key; other = false; held = 0; }
    Shot second;
    second.focal = s->focal;
    if (!ModernLayout_Shot((int)g_roomCameraId, second.from, second.to, 1)) return;
    const void* speaker = LipSync::Speaker();
    if (++held >= kReverseTicks && speaker && (speaker != player) != other) {
        other = !other;
        held = 0;
        s_cutWanted = true;
    }
    if (other) *s = second;
}

// Follows the conversation; true when this tick should cut to somebody else.
bool CoverTalk(const Actor* actors, int n, int shown)
{
    const void* talker = LipSync::Speaker();
    s_talkTicks = talker && talker == s_talker ? s_talkTicks + 1 : 0;
    s_silentTicks = talker ? 0 : s_silentTicks + 1;
    s_talker = talker;
    if (!s_talkScene && (s_shotCut || !s_cutsceneWas || !s_cine.valid)) {         // a new authored shot: the group
        s_cineFocus = NULL;
        s_talkLine.on = false;
        return false;
    }
    const Actor* who = NULL;
    const Actor* focus = NULL;
    for (int i = 0; i < n; ++i) {
        if (actors[i].key == talker) who = &actors[i];
        if (actors[i].key == s_cineFocus) focus = &actors[i];
    }
    if (s_cineFocus && !focus) { s_cineFocus = NULL; s_talkLine.on = false; return true; }
    if (s_cineAge < kCoverTicks) return false;
    if (s_cineFocus && s_silentTicks > kCoverSilence && !(s_talkScene && s_talkNoGroup)) { s_cineFocus = NULL; return true; }
    if (!who || talker == s_cineFocus || talker == s_noCloseUp || s_talkTicks < 6 || shown < 2) return false;
    // the listener: whoever stands nearest
    const Actor* listener = NULL;
    float nearest = 6000.0f;
    for (int i = 0; i < n; ++i) {
        if (&actors[i] == who) continue;
        const float dx = actors[i].feet[0] - who->feet[0], dz = actors[i].feet[2] - who->feet[2];
        const float d = sqrtf(dx * dx + dz * dz);
        if (d > 300.0f && d < nearest) { nearest = d; listener = &actors[i]; }
    }
    if (!listener) return false;
    TalkLine line = { true, { listener->feet[0], listener->feet[2] },
                      { (who->feet[0] - listener->feet[0]) / nearest, (who->feet[2] - listener->feet[2]) / nearest }, 0.0f };
    line.side = LineSide(line, s_cine.from) < 0.0f ? -1.0f : 1.0f;
    s_talkLine = line;
    s_cineFocus = talker;
    return true;
}

// A conversation in place whose group does not fit the room (a bend of the
// corridor between them): the speaker, else the nearest companion.
bool FocusCompanion(const Actor* actors, int n)
{
    const Actor* best = NULL;
    float nearest = kTalkRadius;
    for (int i = 1; i < n; ++i) {
        if (((const Entity*)actors[i].key)->id < NPC_ENTITIES_IDS) continue;
        const float dx = actors[i].feet[0] - actors[0].feet[0], dz = actors[i].feet[2] - actors[0].feet[2];
        const float d = actors[i].key == s_lastSpeaker ? 1.0f : sqrtf(dx * dx + dz * dz);
        if (d < nearest) { nearest = d; best = &actors[i]; }
    }
    if (!best) return false;
    s_cineFocus = best->key;
    s_talkLine.on = false;
    return true;
}

// Enemies a script keeps for later stand outside the room (the hunters of
// ROOM30B0, behind its corner): the art never shows them, so no shot is about
// them. Walled off from the original camera alone is not enough, as that often
// stood outside the walls itself. People come in through doors and wait behind
// corners, so they must also have no floor under them (4:0C parks Barry past the
// wall until the plant holds the player up).
bool OffTheFloor(const Actor& a)
{
    const float chest[3] = { a.feet[0], a.feet[1] - 0.6f * a.height, a.feet[2] }, down[3] = { 0.0f, 1.0f, 0.0f };
    return Room3D_Raycast(chest, down, 6000.0f, 3) >= 6000.0f;
}

int OnStage(const Shot& s, Actor* actors, int n)
{
    int kept = 0;
    const float eye[3] = { actors[0].feet[0], actors[0].feet[1] - 0.93f * actors[0].height, actors[0].feet[2] };
    for (int i = 0; i < n; ++i) {
        if (!actors[i].player && (((const Entity*)actors[i].key)->id < NPC_ENTITIES_IDS || OffTheFloor(actors[i])) &&
            WalledOff(s.from, actors[i].feet) && WalledOff(eye, actors[i].feet)) continue;
        actors[kept++] = actors[i];
    }
    return kept;
}

// One tick of the cutscene camera; false when the authored shot stays.
// The authored shot as it stands on screen: the room's own camera, or the eye
// InsideRoom pulled in. True when this draws it.
bool ShowAuthored(const Shot& shot, bool pulled)
{
    if (!pulled) return false;
    for (int i = 0; i < 3; ++i) { s_from[i] = shot.from[i]; s_to[i] = shot.to[i]; }
    s_wallClip = 0.0f;
    s_valid = true;
    int cam[8] = { (int)lroundf(s_from[0]), (int)lroundf(s_from[1]), (int)lroundf(s_from[2]),
        (int)lroundf(s_to[0]), (int)lroundf(s_to[1]), (int)lroundf(s_to[2]), 0, 0 };
    set_scene_render_param(kFocal);
    MatrixToCamera((MATRIX*)cam);
    return true;
}

bool UpdateCutscene(bool talk)
{
    Shot shot;
    Actor actors[32];
    if ((!talk && !Scripted()) || !AuthoredShot(&shot)) { s_cine.valid = false; return false; }
    // A script without the player parks them far overhead (3:11, the end of the
    // Tyrant): there is nobody here to frame.
    if (!talk && (float)g_playerEntity.position.y < shot.from[1] - 10000.0f) { s_cine.valid = false; return false; }
    // Judge the shot that is drawn: from an eye behind a wall nobody is seen and
    // the player passes for somebody elsewhere (the 2F hall, camera 3).
    float inside[3];
    const bool pulled = !talk && InsideRoom(shot, inside);
    if (pulled) {
        for (int i = 0; i < 3; ++i) shot.from[i] = inside[i];
        shot.focal = (float)kFocal;
    }
    const int n = OnStage(shot, actors, Actors(actors, 32));
    Shot reading;
    reading.focal = (float)kFocal;
    if (!talk && ModernLayout_Shot((int)g_roomCameraId, reading.from, reading.to) &&
        !ReadingOutgrown(reading, actors, n)) {                   // the room's reading frames this one
        ReverseShot(&reading, actors[0].key);
        for (int i = 0; i < 3; ++i) { s_from[i] = reading.from[i]; s_to[i] = reading.to[i]; }
        ModernFxEffects_CloseUp();
        s_cine.valid = false;
        s_fromReading = true;
        s_wallClip = 0.0f;
        const float d[3] = { s_to[0] - s_from[0], s_to[1] - s_from[1], s_to[2] - s_from[2] };
        s_distance = sqrtf(d[0] * d[0] + d[1] * d[1] + d[2] * d[2]);
        s_valid = true;
        int cam[8] = { (int)s_from[0], (int)s_from[1], (int)s_from[2], (int)s_to[0], (int)s_to[1], (int)s_to[2], 0, 0 };
        set_scene_render_param(kFocal);
        MatrixToCamera((MATRIX*)cam);
        return true;
    }
    if (const void* speaker = LipSync::Speaker()) s_lastSpeaker = speaker;
    if (s_shotKey != ((unsigned int)g_stageId << 16 | (unsigned int)g_roomId << 8 | (unsigned int)g_roomCameraId))
        s_lastSpeaker = LipSync::Speaker();
    if (talk) {
        // the view of whoever plays, not the zone's own corner camera
        const float h = PlayerHeading();
        shot.from[0] = shot.from[1] = shot.from[2] = 0.0f;
        shot.to[0] = cosf(h); shot.to[1] = 0.0f; shot.to[2] = -sinf(h);
        const unsigned int key = ((unsigned int)g_stageId << 16) | ((unsigned int)g_roomId << 8) |
                                 (unsigned int)g_roomCameraId;
        if (key == s_shotNoRoom) { s_cine.valid = false; return false; }
        if (!s_cutsceneWas) s_shotCut = true;
        s_shotKey = key;
    } else if (!CutsceneShoulder(shot, actors, n)) {
        s_cine.valid = false;
        return ShowAuthored(shot, pulled);
    }
    float subjects[32][3], facing[32];
    const float* speaker = NULL;
    int count = CineSubjects(shot, actors, n, subjects, &speaker);
    for (int i = 0; i < count; ++i) {
        facing[i] = 0.0f;
        for (int k = 0; k < n; ++k)
            if (actors[k].feet[0] == subjects[i][0] && actors[k].feet[2] == subjects[i][2]) facing[i] = Heading(actors[k]);
    }
    ++s_cineAge;
    const bool covered = CoverTalk(actors, n, count);
    float aim[3];
    CineAim(subjects, count, speaker, aim);
    Shot sight = shot;
    if (s_cineFocus) {
        for (int i = 0; i < n; ++i) if (actors[i].key == s_cineFocus) {
            for (int k = 0; k < 3; ++k) subjects[0][k] = aim[k] = actors[i].feet[k];
            subjects[0][1] -= 0.62f * actors[i].height;
            aim[1] -= 0.76f * actors[i].height;
            facing[0] = Heading(actors[i]);
        }
        speaker = subjects[0];
        count = 1;
        // over the listener's shoulder, from the side the scene is seen from
        const float turn = s_talkLine.side > 0.0f ? -0.45f : 0.45f, c = cosf(turn), sn = sinf(turn);
        if (s_talkLine.on) for (int k = 0; k < 3; ++k) {
            const float flat[3] = { s_talkLine.dir[0] * c - s_talkLine.dir[1] * sn, 0.0f,
                                    s_talkLine.dir[0] * sn + s_talkLine.dir[1] * c };
            sight.from[k] = 0.0f; sight.to[k] = flat[k] * 1000.0f;
        }
    }
    if (!s_cineHeld && CineOutgrown(subjects, count, speaker, actors, n)) s_cineRecut = true;
    const bool first = !s_cutsceneWas || !s_cine.valid || s_cineRoom != (s_shotKey >> 8);
    if (s_cineHeld && !s_shotCut && !first && !covered) return ShowAuthored(shot, pulled);
    // Two cuts within a second and a half read as a mistake.
    // But nobody walks through the camera: that cut does not wait.
    const bool atLens = !first && !s_cineHeld && s_cineAge >= 8 && BodyAtLens(s_cine.from, actors, n);
    if (s_shotCut || first || covered || atLens || (s_cineRecut && s_cineAge >= 45)) {
        const Cine was = s_cine;
        const float wasAim[3] = { s_cineAim[0], s_cineAim[1], s_cineAim[2] };
        s_cineRecut = false;
        if (!PlaceCine(sight, subjects, count, aim, speaker, facing, actors, n, s_cineFocus ? kCoverShare : kCineShare)) {
            if (s_talkScene && !s_cineFocus && FocusCompanion(actors, n)) {
                s_talkNoGroup = true;            // the group does not fit: whoever talks
                return UpdateCutscene(talk);
            }
            if (!s_shotCut && !first) {          // the shot on screen is still the best there is
                if (covered) s_cineFocus = NULL;
                if (s_cineHeld) return ShowAuthored(shot, pulled);
                ApplyCine();
                return true;
            }
            // No room to stand back: the authored shot is better, and in a scene
            // it is the group's until somebody speaks and gets their own.
            if (!s_talkScene) {
                for (int i = 0; i < 3; ++i) { s_cine.from[i] = shot.from[i]; s_cineAim[i] = shot.to[i]; }
                s_cine.valid = s_cineHeld = true;
                s_cine.clip = 0.0f;
                s_cineRoom = s_shotKey >> 8;
                s_shotCut = s_cinePanning = false;
                s_cineAge = 0;
                return ShowAuthored(shot, pulled);
            }
            s_shotNoRoom = s_shotKey;
            s_shotWide = false;
            s_cine.valid = false;
            return false;
        }
        if (s_cineFocus && s_placedLooming && !s_talkScene) {   // both of them, then
            s_noCloseUp = s_cineFocus;
            s_cineFocus = NULL;
            s_talkLine.on = false;
            s_shotCut = true;
            return UpdateCutscene(talk);
        }
        const bool held = s_cineHeld;
        s_shotCut = s_cineHeld = false;
        s_cineRoom = s_shotKey >> 8;
        s_cinePanning = false;
        if (first || covered || held || atLens || !GlideCine(was, wasAim)) {
            for (int i = 0; i < 3; ++i) {
                s_cineFromGoal[i] = s_cine.from[i]; s_cineAimGoal[i] = s_cineAim[i];
                s_cineFromSpeed[i] = s_cineAimSpeed[i] = 0.0f;
            }
            s_cineAge = 0;
            s_cutWanted = true;
        }
    } else {
        // a subject has left the middle of the frame: pan, slowly
        Shot view = { { s_cine.from[0], s_cine.from[1], s_cine.from[2] },
                      { s_cineAimGoal[0], s_cineAimGoal[1], s_cineAimGoal[2] }, (float)kFocal };
        float p[3];
        // Never towards somebody at the lens: that ends in a view of the floor.
        bool crowded = false;
        for (int i = 0; i < count; ++i) {
            const float dx = subjects[i][0] - s_cine.from[0], dz = subjects[i][2] - s_cine.from[2];
            if (dx * dx + dz * dz < kCineCrowded * kCineCrowded) crowded = true;
        }
        float kept[32][3];
        const float* keptSpeaker = speaker;
        const int left = StillInShot(subjects, count, &keptSpeaker, kept);
        if (left > 0 && left < count) CineAim(kept, left, keptSpeaker, aim);
        const float (*shown)[3] = left > 0 ? kept : subjects;
        const int shownCount = left > 0 ? left : count;
        const bool ahead = Project(view, aim, p);
        bool pan = !ahead || fabsf(p[0]) > (s_cinePanning ? 6.0f : 50.0f) || fabsf(p[1]) > (s_cinePanning ? 6.0f : 34.0f);
        for (int i = 0; i < shownCount && !pan; ++i)
            pan = !Project(view, shown[i], p) || fabsf(p[0]) > 135.0f || fabsf(p[1]) > 80.0f;
        // Somebody who lay in bed has got up: the head leaves the frame before
        // the middle of the body is far enough from the middle of the picture.
        if (!pan && fabsf(aim[1] - s_cineAimGoal[1]) > 350.0f) pan = true;
        s_cinePanning = pan && !crowded;
        if (s_cinePanning) for (int i = 0; i < 3; ++i) s_cineAimGoal[i] = aim[i];
    }
    for (int i = 0; i < 3; ++i) {
        Ease(&s_cine.from[i], &s_cineFromSpeed[i], s_cineFromGoal[i]);
        Ease(&s_cineAim[i], &s_cineAimSpeed[i], s_cineAimGoal[i]);
    }
    ApplyCine();
    return true;
}

// ---- The scene ends: travel to the follow camera ---------------------------
const int kHandoverTicks = 26;
int   s_handover = 0;                 // ticks left
float s_handFrom[3], s_handTo[3];

void StartHandover(const float from[3], const float to[3])
{
    float dir[3], len = 0.0f, a = 0.0f, b = 0.0f, dot = 0.0f;
    for (int i = 0; i < 3; ++i) {
        dir[i] = s_from[i] - from[i]; len += dir[i] * dir[i];
        const float u = to[i] - from[i], v = s_to[i] - s_from[i];
        a += u * u; b += v * v; dot += u * v;
    }
    len = sqrtf(len);
    s_handover = 0;
    // From across the room or from in front of the player it would fly
    // through them: that stays a cut.
    if (len < 1.0f || len > 5000.0f || dot < 0.35f * sqrtf(a * b)) return;
    for (int i = 0; i < 3; ++i) dir[i] /= len;
    if (Room3D_Raycast(from, dir, len, 0) < len) return;
    for (int i = 0; i < 3; ++i) { s_handFrom[i] = from[i]; s_handTo[i] = to[i]; }
    s_handover = kHandoverTicks;
}

void ApplyHandover(void)
{
    if (s_handover <= 0) return;
    if (!s_active || !s_valid || s_cutscene || ModernAim_Active()) { s_handover = 0; return; }
    const float t = 1.0f - (float)--s_handover / (float)kHandoverTicks;
    const float w = t * t * t * (t * (6.0f * t - 15.0f) + 10.0f);
    for (int i = 0; i < 3; ++i) {
        s_from[i] = s_handFrom[i] + (s_from[i] - s_handFrom[i]) * w;
        s_to[i] = s_handTo[i] + (s_to[i] - s_handTo[i]) * w;
    }
    int cam[8] = { (int)lroundf(s_from[0]), (int)lroundf(s_from[1]), (int)lroundf(s_from[2]),
        (int)lroundf(s_to[0]), (int)lroundf(s_to[1]), (int)lroundf(s_to[2]), 0, 0 };
    MatrixToCamera((MATRIX*)cam);
}

// RE1_CINE_LOG=file: one line per tick of a scripted scene, for
// tools/check_cutscene_camera.py. Stage, room, camera, cut, kind (0 authored,
// 1 cinematic, 2 play), eye, target, focal, clip, then x, y (of the head, on
// the 320 x 240 frame) and visibility of the player and the speaker.
void LogCine(unsigned int cutId)
{
    static FILE* file = [] { const char* e = std::getenv("RE1_CINE_LOG"); return e && e[0] ? fopen(e, "w") : (FILE*)NULL; }();
    static int after = 0;
    if (!file) return;
    Shot s;
    const bool scripted = (Scripted() || s_talkScene) && AuthoredShot(&s);
    if (scripted) after = 60; else if (after > 0) --after; else return;
    const int kind = s_cutscene ? 1 : (s_active ? 2 : 0);
    if (kind != 0) {
        for (int i = 0; i < 3; ++i) { s.from[i] = s_from[i]; s.to[i] = s_to[i]; }
        s.focal = (float)kFocal;
    } else if (!scripted) return;
    fprintf(file, "%u %u %u %u %d %.2f %.2f %.2f %.2f %.2f %.2f %.0f %.0f", (unsigned int)g_stageId + 1,
            (unsigned int)g_roomId, (unsigned int)g_roomCameraId, cutId, kind,
            s.from[0], s.from[1], s.from[2], s.to[0], s.to[1], s.to[2], s.focal, s_wallClip);
    Actor actors[32];
    const int n = Actors(actors, 32);
    const void* speaker = LipSync::Speaker();
    for (int who = 0; who < 2; ++who) {
        float p[3] = { 999.0f, 999.0f, 0.0f }, seen = -1.0f;
        for (int i = 0; i < n; ++i) {
            if (who == 0 ? !actors[i].player : actors[i].key != speaker) continue;
            const float head[3] = { actors[i].feet[0], actors[i].feet[1] - 0.9f * actors[i].height, actors[i].feet[2] };
            seen = Seen(s.from, actors[i].feet);
            if (!Project(s, head, p)) { p[0] = p[1] = 999.0f; }
        }
        fprintf(file, " %.0f %.0f %.1f", p[0], p[1], seen);
    }
    for (int i = 1; i < n; ++i) {            // everybody else: id, head, share of the frame
        const float head[3] = { actors[i].feet[0], actors[i].feet[1] - 0.9f * actors[i].height, actors[i].feet[2] };
        float p[3];
        if (Project(s, head, p) && fabsf(p[0]) < 200.0f)
            fprintf(file, " %d:%.0f,%.0f,%.2f", (int)((const Entity*)actors[i].key)->id, p[0], p[1], FrameShare(s, actors[i]));
    }
    fprintf(file, "\n");
    fflush(file);
    // RE1_CINE_SHOTS=1: a picture shortly after each change of shot and every
    // three seconds of a held one.
    static const bool pictures = std::getenv("RE1_CINE_SHOTS") != NULL;
    static unsigned int last = 0, number = 0;
    static int held = 0;
    const unsigned int shotOf = cutId * 32u + (unsigned int)g_roomCameraId;
    held = shotOf == last ? held + 1 : 0;
    last = shotOf;
    if (pictures && kind != 2 && held % 90 == 12 && g_testShotName[0] == 0)
        snprintf(g_testShotName, sizeof(g_testShotName), "cine-%04u-%u%02X-c%u-%s.ppm", number++,
                 (unsigned int)g_stageId + 1, (unsigned int)g_roomId, (unsigned int)g_roomCameraId, kind ? "cine" : "fixed");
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

// Port-only: the shared model's other room lies differently in the plan (a
// stair pair turned half round): the view keeps its place in the model.
void ModernCamera_MoveFrame(const StairFrame& frame)
{
    if (!Enabled()) return;
    const float turn = frame.Turned() ? 3.14159265f : 0.0f;
    s_yaw = WrapAngle(s_yaw + turn);
    s_bodyYaw = WrapAngle(s_bodyYaw + turn);
    for (float* p : { s_from, s_to }) {
        p[0] = frame.sign * p[0] + frame.x; p[1] += frame.y; p[2] = frame.sign * p[2] + frame.z;
    }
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

// The play bot's film camera (`film` in tools/play_session.py): a glide of
// path[0] ticks from eye path[1..3] looking at path[4..6] to eye [7..9]
// looking at [10..12]; [13] is the focal length (0: the game's own). With [14]
// set the points are beside the player: forward, down and right of him, turned
// with him if it is 1 and with the heading of the first tick if it is 2; from 3
// on they are beside the enemy in slot [14] - 3 and turn with it.
// Walls do not stop it. NULL gives the view back.
static float s_film[15] = {};
static int s_filmTick = 0;
static float s_filmYaw = 0.0f;
void ModernCamera_Film(const float* path)
{
    s_filmTick = 0;
    for (int i = 0; i < 15; ++i) s_film[i] = path ? path[i] : 0.0f;
    s_filmYaw = PlayerHeading();
    s_justEntered = s_snapSide = true;
}

float ModernCamera_WallClipDepth(void) { return s_active ? s_wallClip : 0.0f; }
bool ModernCamera_GetView(float from[3], float to[3]);

// The room mesh between a camera outside the room and the player is cut away
// by that depth; an object model there must go with it. The west door of 1:15
// is one: on arrival its leaf filled the view with black.
bool ModernCamera_CutsObject(int x, int z)
{
    const float clip = ModernCamera_WallClipDepth();
    float from[3], to[3];
    if (clip <= 0.0f || !ModernCamera_GetView(from, to)) return false;
    const float dx = to[0] - from[0], dz = to[2] - from[2], len = sqrtf(dx * dx + dz * dz);
    return len > 1.0f && ((float)x - from[0]) * dx + ((float)z - from[2]) * dz < (clip + 200.0f) * len;   // a leaf's own thickness
}

bool ModernCamera_GetView(float from[3], float to[3])
{
    if (!s_active || !s_valid) return false;
    for (int i = 0; i < 3; ++i) { from[i] = s_from[i]; to[i] = s_to[i]; }
    return true;
}

// Port addition: an enemy standing between the camera and the player hides
// both the player and what the enemy does. The camera rises to look over its
// head, holds a moment and settles back. Judged from where the camera would
// be without the rise, so the rise cannot undo its own reason.
static float s_crowdPitch = 0.0f;
static int   s_crowdHold = 0;
static void UpdateCrowdPitch(bool allowed)
{
    const float kRise = 0.55f;
    static const bool on = [] { const char* e = std::getenv("RE1_CROWD_CAMERA"); return !(e && e[0] == '0'); }();
    if (!allowed || !on) s_crowdHold = 0;
    else {
        if (s_crowdHold > 0) --s_crowdHold;
        const float yaw = s_yaw, right[2] = { -sinf(yaw), -cosf(yaw) };
        const float feet[3] = { (float)g_playerEntity.position.x, ViewBaseHeight(), (float)g_playerEntity.position.z };
        const float pivot[3] = { feet[0] + right[0] * s_lastShoulder, feet[1] - ViewEyeHeight(), feet[2] + right[1] * s_lastShoulder };
        const auto along = [&](float pitch, float out[3]) {
            out[0] = -cosf(pitch) * cosf(yaw); out[1] = -sinf(pitch); out[2] = cosf(pitch) * sinf(yaw);
        };
        float back[3], eye[3];
        along(s_pitch, back);
        for (int i = 0; i < 3; ++i) eye[i] = pivot[i] + back[i] * s_distance;
        Actor others[31];
        int n = 0;
        for (int i = 0; i < 30; ++i) {
            const Entity& e = g_EnemiesList[i];
            if (!(e.status_flags & 1) || e.health < 0 || e.id >= NPC_ENTITIES_IDS) continue;
            others[n].key = &e; others[n].player = false;
            for (int k = 0; k < 3; ++k) others[n].feet[k] = (float)e.scaMatrixData.localMatrix.t[k];
            if (fabsf(others[n].feet[1] - feet[1]) < 1500.0f) ++n;
        }
        const float head[3] = { feet[0], feet[1] - 2600.0f, feet[2] }, chest[3] = { feet[0], feet[1] - 1900.0f, feet[2] };
        if (n > 0 && (BodyBetween(eye, head, feet, others, n) || BodyBetween(eye, chest, feet, others, n))) {
            // no use under a low ceiling: the boom would only get shorter
            along(s_pitch + kRise, back);
            if (Room3D_Raycast(pivot, back, s_distance + kWallMargin, 1) >= s_distance * 0.8f + kWallMargin) s_crowdHold = 25;
        }
    }
    const float goal = s_crowdHold > 0 ? kRise : 0.0f;
    s_crowdPitch += (goal - s_crowdPitch) * (goal > s_crowdPitch ? 0.14f : 0.08f);
    if (goal == 0.0f && s_crowdPitch < 0.004f) s_crowdPitch = 0.0f;
}

// Port addition: a body the camera cannot look around - the Tyrant is taller
// than the camera goes, anyone can walk into the lens - turns see-through, so
// the player stays in sight. Judged from the camera as placed; eased, because
// it is on screen when it changes.
static float s_ghost[30] = {};
static int   s_atLens[30] = {};     // ticks since the renderer found a part of it around the lens
static int GhostSlot(const void* entity)
{
    const char* first = (const char*)&g_EnemiesList[0];
    const char* at = (const char*)entity;
    if (at < first || at >= first + 30 * sizeof(g_EnemiesList[0])) return -1;
    return (int)((at - first) / sizeof(g_EnemiesList[0]));
}
static void UpdateGhosts(void)
{
    const float kSeeThrough = 0.72f;
    const float feet[3] = { (float)g_playerEntity.position.x, ViewBaseHeight(), (float)g_playerEntity.position.z };
    const float eyeAt = feet[1] - 2200.0f;
    const float d[2] = { feet[0] - s_from[0], feet[2] - s_from[2] }, l2 = d[0] * d[0] + d[1] * d[1];
    for (int i = 0; i < 30; ++i) {
        const Entity& e = g_EnemiesList[i];
        bool blocks = false;
        if ((e.status_flags & 1) && e.health >= 0 && !IsYawn(e.id) && l2 > 1.0f) {
            const bool tyrant = e.id == ENEMY_TYRANT_1 || e.id == ENEMY_TYRANT_2;
            const float radius = tyrant ? 750.0f : 330.0f, height = tyrant ? 4200.0f : kCharacterHeight;
            const float at[3] = { (float)e.scaMatrixData.localMatrix.t[0], (float)e.scaMatrixData.localMatrix.t[1],
                                  (float)e.scaMatrixData.localMatrix.t[2] };
            const float x = at[0] - s_from[0], z = at[2] - s_from[2];
            float t = (x * d[0] + z * d[1]) / l2;
            const float lx = x - d[0] * t, lz = z - d[1] * t, y = s_from[1] + (eyeAt - s_from[1]) * (t < 0.0f ? 0.0f : t);
            const bool level = y > at[1] - height && y < at[1];
            // between the lens and the player, but not the one holding the player
            const bool between = t > 0.0f && t < 0.88f && lx * lx + lz * lz < radius * radius;
            const bool atLens = x * x + z * z < (radius + 250.0f) * (radius + 250.0f);
            // people are small: the camera rises over them, so only at the lens
            blocks = s_atLens[i] > 0 || (level && (tyrant ? between || atLens : between && x * x + z * z < 1100.0f * 1100.0f));
        }
        if (s_atLens[i] > 0) --s_atLens[i];
        const float goal = blocks ? kSeeThrough : 0.0f;
        s_ghost[i] += (goal - s_ghost[i]) * (blocks ? 0.4f : 0.2f);
        if (s_ghost[i] < 0.02f && goal == 0.0f) s_ghost[i] = 0.0f;
    }
}

float ModernCamera_BodyGhost(const void* entity)
{
    if (!s_active || !s_valid) return 0.0f;
    const int slot = GhostSlot(entity);
    return slot < 0 ? 0.0f : s_ghost[slot];
}

void ModernCamera_BodyAtLens(const void* entity)
{
    const int slot = GhostSlot(entity);
    if (slot >= 0) s_atLens[slot] = 10;
}

static void UpdateView(void)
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
    const bool talk = s_active && TalkScene();
    if (s_talkScene && !talk) s_shotKey = s_shotNoRoom = 0xffffffffu;   // judged as talk, not as a shot
    if (talk && !s_talkScene) { s_cineFocus = NULL; s_talkLine.on = s_talkNoGroup = false; }
    s_talkScene = talk;
    // a wide shot of a scripted scene: a cinematic shot stands in for it
    const bool wasCutscene = s_cutsceneWas;
    s_cutscene = (!s_active || talk) && UpdateCutscene(talk);
    s_cutsceneWas = s_cutscene || (s_cineHeld && s_cine.valid);
    if (s_cutscene) {
        s_active = true;
        s_wasActive = true;
        s_aimBlend = 0.0f;
        s_lastStage = g_stageId;
        s_lastRoom = g_roomId;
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
        s_crowdPitch = 0.0f; s_crowdHold = 0;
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
    if (!aiming && s_pitch > kMaxPitch) {
        s_pitch += (kMaxPitch - s_pitch) * 0.25f;
        if (s_pitch - kMaxPitch < 0.01f) s_pitch = kMaxPitch;
    }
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
        if (s_pitch > kMaxAimPitch) s_pitch = kMaxAimPitch;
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

    UpdateDownDrop();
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
    UpdateCrowdPitch(!aiming && !stick && !s_qaView);
    float lifted = s_pitch + s_crowdPitch;
    if (lifted > kMaxPitch) lifted = s_pitch > kMaxPitch ? s_pitch : kMaxPitch;
    const float pitch = lifted - s_recoilPitch;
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
    // At the wall behind or out through it: its door frame stands proud on both
    // sides of the view, where no probe passes.
    if (!s_bodyFit && shellHit - 150.0f < s_distance && s_wallClip < s_distance - shellHit + 380.0f)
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
    UpdateGhosts();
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

// ---- The view as drawn (ModernCameraView.h) --------------------------------
static unsigned int s_cutId = 1;
static float s_renderAlpha = 1.0f;
static float s_shownFrom[3], s_shownTo[3];
static unsigned int s_shownCut = 0;            // 0: nothing of this kind on screen

static void ApplyFilm(void)
{
    if (s_film[0] <= 0.0f || !Enabled() || g_bGameActive == 0 || g_RdtPointer == NULL) return;
    s_active = s_valid = true;      // also over a scripted scene's own camera
    const float t = (float)std::min(s_filmTick, (int)s_film[0]) / s_film[0];
    const float w = t * t * (3.0f - 2.0f * t);
    if (s_filmTick++ == 0) s_cutWanted = true;
    const int slot = (int)s_film[14] - 3;
    const Entity* enemy = slot >= 0 && slot < 30 ? &g_EnemiesList[slot] : NULL;
    const float yaw = enemy ? (float)(enemy->angle & 0xfff) * (2.0f * kPi / 4096.0f)
        : s_film[14] == 2.0f ? s_filmYaw : PlayerHeading();
    const int* at = (enemy ? enemy->scaMatrixData : g_playerEntity.scaMatrixData).localMatrix.t;
    for (int p = 0; p < 2; ++p) {
        float v[3];
        for (int i = 0; i < 3; ++i) v[i] = s_film[1 + p * 3 + i] + (s_film[7 + p * 3 + i] - s_film[1 + p * 3 + i]) * w;
        if (s_film[14] != 0.0f) {
            const float ahead = v[0], side = v[2];
            v[0] = (float)at[0] + cosf(yaw) * ahead - sinf(yaw) * side;
            v[1] += (float)at[1];
            v[2] = (float)at[2] - sinf(yaw) * ahead - cosf(yaw) * side;
        }
        for (int i = 0; i < 3; ++i) (p ? s_to : s_from)[i] = v[i];
    }
    s_wallClip = 0.0f;
    int cam[8] = { (int)lroundf(s_from[0]), (int)lroundf(s_from[1]), (int)lroundf(s_from[2]),
        (int)lroundf(s_to[0]), (int)lroundf(s_to[1]), (int)lroundf(s_to[2]), 0, 0 };
    set_scene_render_param(s_film[13] > 0.0f ? (int)s_film[13] : kFocal);
    MatrixToCamera((MATRIX*)cam);
}

// A view that moved this far in one tick was not panned there.
static bool Jumped(const float a[3], const float aTo[3], const float b[3], const float bTo[3])
{
    float d2 = 0.0f, dot = 0.0f, la = 0.0f, lb = 0.0f;
    for (int i = 0; i < 3; ++i) {
        const float u = aTo[i] - a[i], v = bTo[i] - b[i];
        d2 += (a[i] - b[i]) * (a[i] - b[i]);
        dot += u * v; la += u * u; lb += v * v;
    }
    return d2 > 1500.0f * 1500.0f || dot < 0.85f * sqrtf(la * lb);
}

// Called once per game tick after the room's camera-zone check, before the
// actors are transformed.
void ModernCamera_Update(void)
{
    const bool had = s_active && s_valid;
    const int stage = s_lastStage, room = s_lastRoom;
    float from[3], to[3];
    for (int i = 0; i < 3; ++i) { from[i] = s_from[i]; to[i] = s_to[i]; }
    s_cutWanted = false;
    const bool scene = s_cutscene;
    UpdateView();
    const bool has = s_active && s_valid;
    if (scene && had && has && !s_cutscene && stage == (int)g_stageId && room == (int)g_roomId) StartHandover(from, to);
    ApplyHandover();
    ApplyFilm();
    if (s_cutWanted || had != has || stage != s_lastStage || room != s_lastRoom ||
        (had && has && Jumped(from, to, s_from, s_to)))
        ++s_cutId;
    LogCine(s_cutId);
}

unsigned int ModernCamera_CutId(void) { return s_cutId; }
void ModernCamera_SetRenderAlpha(float alpha) { s_renderAlpha = alpha; }

bool ModernCamera_RenderView(float from[3], float to[3])
{
    if (!ModernCamera_GetView(from, to)) return false;
    if (s_renderAlpha >= 1.0f || s_shownCut != s_cutId) return true;
    // Aim along the blended direction, at the current distance.
    float a[3], b[3], la = 0.0f, lb = 0.0f;
    for (int i = 0; i < 3; ++i) {
        a[i] = s_shownTo[i] - s_shownFrom[i]; b[i] = to[i] - from[i];
        la += a[i] * a[i]; lb += b[i] * b[i];
    }
    la = sqrtf(la); lb = sqrtf(lb);
    if (la < 1.0f || lb < 1.0f) return true;
    for (int i = 0; i < 3; ++i) {
        from[i] = s_shownFrom[i] + (from[i] - s_shownFrom[i]) * s_renderAlpha;
        to[i] = from[i] + (a[i] / la + (b[i] / lb - a[i] / la) * s_renderAlpha) * lb;
    }
    return true;
}

// Rows right, down, forward (Room3D's BasisFromPoints).
static bool ViewRows(const float from[3], const float to[3], float r[9])
{
    const float x = to[0] - from[0], y = to[1] - from[1], z = to[2] - from[2];
    const float length = sqrtf(x * x + y * y + z * z), flat = sqrtf(x * x + z * z);
    if (length < 1.0f || flat < 1.0f) return false;
    r[6] = x / length; r[7] = y / length; r[8] = z / length;
    r[0] = z / flat; r[1] = 0.0f; r[2] = -x / flat;
    r[3] = r[7] * r[2]; r[4] = r[8] * r[0] - r[6] * r[2]; r[5] = -r[7] * r[0];
    return true;
}

bool ModernCamera_RenderDelta(float R[9], float t[3])
{
    float from[3], to[3], now[9], drawn[9], atNow[3], atTo[3];
    if (s_renderAlpha >= 1.0f || s_shownCut != s_cutId ||
        !ModernCamera_GetView(atNow, atTo) || !ModernCamera_RenderView(from, to) ||
        !ViewRows(atNow, atTo, now) || !ViewRows(from, to, drawn)) return false;
    for (int r = 0; r < 3; ++r) {
        t[r] = 0.0f;
        for (int k = 0; k < 3; ++k) t[r] += drawn[r * 3 + k] * (atNow[k] - from[k]);
        for (int c = 0; c < 3; ++c) {
            R[r * 3 + c] = 0.0f;
            for (int k = 0; k < 3; ++k) R[r * 3 + c] += drawn[r * 3 + k] * now[c * 3 + k];
        }
    }
    return true;
}

void ModernCamera_Presented(void)
{
    s_shownCut = ModernCamera_GetView(s_shownFrom, s_shownTo) ? s_cutId : 0;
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
    s_pitch=pitch<kMinAimPitch?kMinAimPitch:(pitch>kMaxAimPitch?kMaxAimPitch:pitch);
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
