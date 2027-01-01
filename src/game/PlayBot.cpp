// Port addition: a play-through driver. An outside tool (tools/play_session.py)
// plans, this file only presses buttons and reports. Enemies, events, doors,
// items and menus all run as in a normal game.
//
// Command file (path in RE1_PLAYBOT), replaced atomically by the tool:
//   line 1   sequence number; a new number replaces the queue
//   others   one step each, run in order:
//     press <dpad mask, hex> <ticks>     hold game-action bits (1 fwd, 2/8 turn,
//                                        4 back, 100 aim, 200 run, 4000 confirm,
//                                        8000 cancel)
//     raw <pad mask, hex> <ticks>        hold raw pad bits (menus: 1000 up,
//                                        4000 down, 8000 left, 2000 right,
//                                        80 action, 40 cancel, 800 inventory)
//     wait <ticks>
//     walk <x> <z> <reach> <run 0/1>     tank-steer to a point
//     face <heading 0..4095>
//     fight <enemy slot, -1 nearest> <ticks>
//     kill <1 = bosses too>              every enemy in the room dies as if shot
//     flag <bank 0-3, 7> <bit> <0/1>        one story flag, to film a scene no save leads to
//     give <slot 0-7> <item id> <count>  put an item in the inventory, to try a weapon
//     near <enemy slot, -1 nearest> <distance>  stand in plain view of an enemy, facing it
//     hide <distance>                    stand at the nearest place no enemy can see, this far from them
//     side <distance>                    film the player and the nearest enemy side-on
//     body <distance> <slot>             film that enemy alone, dead or alive
//     knife <ticks>                      tap the quick knife button
//     struggle <0/1>                     0: the steps go on while an enemy holds the player (default 1: it shakes loose)
//     equip <weapon id>                  change the weapon in hand at once
//     rig <enemy slot, -1 player>        log its joints
//     revive                             no enemy is dead any more, for the next room; hardy on, autokill off
//     hardy <0/1>                        the player's health stays up (to watch enemies)
//     limbs <0/1>                        count limbs through walls and furniture ("limbs")
//     autokill <0/1>                     the same by itself, bosses spared
//                                        (RE1_PLAYBOT_KILL=1 starts with it on)
//     talk <ticks>                       tap confirm until the player has control
//     shot <file name>                   save one frame
//     save <slot> | load <slot>          the debug menu's quick save / load
//     turbo <0/1>
// The state goes to <path>.state (JSON) every few ticks and after each step.
#include "ModernPose.h"
#include "ModernLayout.h"
#include "PlayBot.h"
#include "ModernMelee.h"
#include "EnemyMind.h"
#include "../Globals.h"
#include "../DebugPrint.h"
#include "../platform/platform.h"
#include "Entities.h"
#include "entities/EntityCommon.h"
#include <cmath>
#include <cstdio>
#include <cstdlib>
#include <cstring>
#include <string>
#include <vector>

extern bool ModernCamera_Active(void);
extern bool ModernCamera_GetView(float from[3], float to[3]);
extern float ModernCamera_WallClipDepth(void);
extern void ModernCamera_Film(const float* path);
extern void ModernCamera_SetQaLook(bool on, float tx, float ty, float tz, float distance, float pitch);
extern float Room3D_Raycast(const float origin[3], const float dir[3], float limit, int which);
extern char g_testShotName[64];
extern unsigned char DAT_00ae9f23;   // MainMenu.cpp: the inventory cursor (0-6 tabs, 8.. slots)
extern unsigned char DAT_00ae9f22;   // MainMenu.cpp: step of the opened entry; combining once non-zero
extern unsigned char DAT_00ae9f24;   // MainMenu.cpp: the item box's own cursor (0-47)
extern unsigned char DAT_00ae9f25;   // MainMenu.cpp: the second cursor, while combining
extern unsigned char DAT_00ae9f20;   // MainMenu.cpp: 1 = cursor free, 2 = an entry is open
extern void* g_omodel_table[14];
extern unsigned char g_selState;      // CharacterSelectionScreen.cpp: 1 = the cards take input
extern unsigned char g_selSelected;   // CharacterSelectionScreen.cpp

extern void KillEnemyAsShot(Entity* enemy);   // WeaponDamage.cpp
extern char g_MainMenuState;                    // MainMenu.cpp
extern unsigned char DAT_00ae9f10, DAT_00ae9f49;   // MainMenu.cpp

namespace {
const float kPi = 3.14159265358979f;
const DWORD kStateMs = 60;
const int kStall = 45;            // ticks without progress before a walk gives up
const float kAimYawStep = 0.055f; // one tick of turning while aiming (ModernCamera)
const float kAimPitchStep = 0.033f;
const float kStickYawStep = 0.1f;  // and at full right stick

struct Step { std::string op, text; float a = 0, b = 0, c = 0, d = 0, e = 0; float film[15] = {}; };

const char* s_path = NULL;
int s_sequence = -1;
std::vector<Step> s_steps;
size_t s_step = 0;
int s_ticks = 0;             // in the current step
unsigned int s_total = 0;
int s_best = 0, s_stall = 0; // walk progress
int s_stage = 0, s_room = 0; // where the queue started
int s_shotsFired = 0;
float s_stickX = 0.0f;       // right stick for this tick
bool s_turbo = false;
int s_wantStage = -1, s_wantRoom = -1;   // a room change asked for, 0-based stage
int s_wantAt[3] = { -1, -1, 0 };         // where it arrives: x, z, angle; x < 0 picks a door
bool s_autokill = false;
bool s_hardy = false;
bool s_knife = false;
bool s_struggle = true;    // shake loose by itself when held
// Limbs through walls ([0]) and furniture ([1]) since `limbs 1`.
struct Limbs { int ticks, through; float deepest; int entity, joint, at[3], stage, room; };
bool s_limbsOn = false;
Limbs s_limbs[2][2];   // [player, enemies][walls, furniture]
std::string s_result = "idle";

int Heading() { return g_playerEntity.directionAngle & 4095; }
int TurnTo(int heading) { return ((heading - Heading() + 2048) & 4095) - 2048; }

DWORD RawFor(unsigned int gameBits)
{
    const WORD* table = g_padRemapTable[g_controllerConfig & 3];
    DWORD raw = 0;
    for (int i = 0; i < 16; ++i)
        if (gameBits & (1u << i)) raw |= table[i] & (0u - table[i]);
    return raw;
}

bool MessageUp() { return (g_menu_choice_id & 0x80) != 0; }

bool InRoom()
{
    return g_bGameActive != 0 && g_RdtPointer != NULL &&
           (g_main_state_flags & (MSF_ROOM_TRANSITION | MSF_MENU_ACTIVE | MSF_MENU_PENDING |
                                  MSF_SCREEN_STANDALONE | MSF_FMV_REQUEST)) == 0;
}

// The normal controller owns the player and nothing is waiting for him.
// Up on a pushed object the transition bit stays set: he can only turn and get down.
bool HasControl(bool standingOnObject = false)
{
    const unsigned busy = MSF_PLAYER_DEAD | (standingOnObject ? 0u : MSF_DOOR_TRANSITION);
    return InRoom() && !MessageUp() && g_playerEntity.animationId == 1 &&
           (g_main_state_flags & busy) == 0 &&
           (g_message_flags & 1) != 0;
}

void Finish(const char* result)
{
    s_result = result;
    s_steps.clear();
    s_step = 0;
    s_ticks = 0;
}

void Next()
{
    ++s_step;
    s_ticks = 0;
    s_stall = 0;
    s_best = 1 << 30;
    if (s_step >= s_steps.size()) Finish("done");
}

void ReadCommands()
{
    FILE* f = fopen(s_path, "r");
    if (!f) return;
    int sequence = -1;
    char line[256];
    if (fgets(line, sizeof(line), f)) sscanf(line, "%d", &sequence);
    if (sequence > s_sequence) {
        s_sequence = sequence;
        s_steps.clear();
        while (fgets(line, sizeof(line), f)) {
            char op[32] = "", text[64] = "";
            Step s;
            if (sscanf(line, "%31s %63s", op, text) < 1) continue;
            s.op = op;
            s.text = text;
            if (s.op == "press" || s.op == "raw") {
                unsigned int mask = 0;
                sscanf(line, "%*s %x %f", &mask, &s.b);
                s.a = (float)mask;
            } else {
                sscanf(line, "%*s %f %f %f %f %f", &s.a, &s.b, &s.c, &s.d, &s.e);
                if (s.op == "film")
                    for (int k = 0, at = 0, n = 0; k < 15; ++k, at += n)
                        if (sscanf(line + 4 + at, "%f%n", &s.film[k], &n) != 1) break;
            }
            s_steps.push_back(s);
        }
        s_step = 0;
        s_ticks = 0;
        s_stall = 0;
        s_best = 1 << 30;
        s_stage = g_stageId;
        s_room = g_roomId;
        s_result = s_steps.empty() ? "done" : "running";
    }
    fclose(f);
}

bool Alive(const Entity& e)
{
    return (e.status_flags & 1) != 0 && e.id < NPC_ENTITIES_IDS && e.health >= 0;
}

bool Boss(const Entity& e)
{
    switch (e.id) {
    case ENEMY_BLACK_TIGER: case ENEMY_PLANT42: case ENEMY_NEPTUNE: case ENEMY_TYRANT_1: case ENEMY_TYRANT_2:
    case ENEMY_YAWN_1: case ENEMY_YAWN_2: case ENEMY_PLANT42_ROOTS: case ENEMY_MONSTER_PLANT: case ENEMY_SPIDER_WEB:
        return true;   // scripted or not killed by a shot
    default: return false;
    }
}

// Parked at the room's origin until a scene brings him on (the zombie behind
// ROOM71C0's alcove door): killing him there would take him out of the scene.
bool Offstage(const Entity& e) { return e.position.x == 0 && e.position.z == 0; }

void KillEnemies(bool bosses)
{
    for (Entity& e : g_EnemiesList)
        if (Alive(e) && !Offstage(e) && e.state == 1 && (bosses || !Boss(e))) KillEnemyAsShot(&e);
}

int NearestEnemy()
{
    int best = -1;
    float bestDistance = 1e30f;
    for (int i = 0; i < 30; ++i) {
        const Entity& e = g_EnemiesList[i];
        if (!Alive(e) || std::abs(e.scaMatrixData.localMatrix.t[1] - g_playerEntity.position.y) > 2500) continue;
        const float dx = (float)(e.position.x - g_playerEntity.position.x);
        const float dz = (float)(e.position.z - g_playerEntity.position.z);
        if (dx * dx + dz * dz < bestDistance) { bestDistance = dx * dx + dz * dz; best = i; }
    }
    return best;
}

unsigned int Walk(const Step& s)
{
    const float dx = s.a - g_playerEntity.position.x, dz = s.b - g_playerEntity.position.z;
    const int distance = (int)std::sqrt(dx * dx + dz * dz);
    if (distance <= (int)s.c) { Next(); return 0; }
    const int turn = TurnTo((int)std::lround(std::atan2(-dz, dx) * 2048.0f / kPi) & 4095);
    if (distance < s_best - 30) { s_best = distance; s_stall = 0; }
    else if (std::abs(turn) < 300 && HasControl(true) && (g_main_state_flags & MSF_CAMERA_LOCK) == 0 && ++s_stall > kStall) { Finish("stuck"); return 0; }
    if (s_ticks > 900) { Finish("stuck"); return 0; }
    unsigned int bits = 0;
    if (std::abs(turn) > 60) bits |= turn > 0 ? 2 : 8;
    // Close to the point a turning circle would orbit it: turn on the spot.
    if (std::abs(turn) < (distance < 900 ? 220 : 500)) bits |= 1 | (s.d != 0 ? 0x200 : 0);
    return bits;
}

unsigned int Fight(const Step& s)
{
    int slot = (int)s.a;
    if (slot < 0) slot = NearestEnemy();
    if (slot < 0 || slot >= 30 || !Alive(g_EnemiesList[slot])) {
        if (s_ticks > 8) Next();
        return 0;
    }
    if (s.op == "aim" && s_ticks > (int)s.b) { Next(); return 0; }
    if (s_ticks > (int)s.b) { Finish("fight-timeout"); return 0; }
    if (g_EquippedItemId != 0 && g_ItemSlotsPointer != NULL && g_playerEntity.equippedWeaponId > 1 &&
        ((const unsigned char*)g_ItemSlotsPointer)[(g_EquippedItemId - 1) * 2 + 1] == 0) {
        // Firing an empty gun reloads it while its ammunition is carried.
        bool spare = false;
        for (int i = 0; i < 8; ++i)
            // ammunition ids follow the weapons' in the same order
            if (((const unsigned char*)g_ItemSlotsPointer)[i * 2] ==
                g_playerEntity.equippedWeaponId - ITEM_BERETTA + ITEM_CLIP) spare = true;
        if (!spare) { Finish("empty"); return 0; }
    }
    const Entity& e = g_EnemiesList[slot];
    unsigned int bits = 0x100;
    float from[3], to[3];
    if (!ModernCamera_Active() || !ModernCamera_GetView(from, to)) {
        // Fixed cameras: the original aims by itself.
        return bits | (s_ticks > 20 && s_ticks % 8 < 2 ? 0x4000 : 0);
    }
    // The chest: joint 1 on the humanoid rigs, else the entity's middle.
    float target[3] = { (float)e.position.x, (float)e.position.y - 900.0f, (float)e.position.z };
    if (e.jointsStructs && e.jointCount > 1) {
        const MATRIX& m = e.jointsStructs[s.c > 0 && s.c < e.jointCount ? (int)s.c : e.jointCount > 9 ? 1 : 0].world;   // `fight slot ticks joint`
        for (int i = 0; i < 3; ++i) target[i] = (float)m.t[i];
        if (s.c == 2)                        // the joint is the neck; the head is above it
            for (int i = 0; i < 3; ++i) target[i] += (float)m.m[i][1] * (-170.0f / 4096.0f);
    }
    const float wx = target[0] - from[0], wy = target[1] - from[1], wz = target[2] - from[2];
    const float vx = to[0] - from[0], vy = to[1] - from[1], vz = to[2] - from[2];
    float yaw = std::atan2(-wz, wx) - std::atan2(-vz, vx);
    while (yaw > kPi) yaw -= 2 * kPi;
    while (yaw < -kPi) yaw += 2 * kPi;
    const float flat = std::sqrt(wx * wx + wz * wz);
    if (flat > 11500.0f) {               // a waste of ammunition; let it come
        if (++s_stall > 45) { Finish("far"); return 0; }
        return 0;
    }
    const float pitch = std::atan2(wy, flat) - std::atan2(vy, std::sqrt(vx * vx + vz * vz));
    // A large turn takes the right stick, the last bit the D-pad.
    if (std::fabs(yaw) > kStickYawStep) s_stickX = (yaw > 0) != (g_bInvertCameraX != 0) ? -1.0f : 1.0f;
    else if (std::fabs(yaw) > kAimYawStep * 0.55f) bits |= yaw > 0 ? 2 : 8;
    if (std::fabs(pitch) > kAimPitchStep * 0.55f) bits |= pitch < 0 ? 1 : 4;
    // Is there a wall between the player's chest and the target? The view line
    // starts over the shoulder, which is inside the wall in a narrow passage.
    const float start[3] = { (float)g_playerEntity.position.x, (float)g_playerEntity.position.y - 2000.0f,
                             (float)g_playerEntity.position.z };
    float direction[3] = { target[0] - start[0], target[1] - start[1], target[2] - start[2] };
    const float length = std::sqrt(direction[0] * direction[0] + direction[1] * direction[1] + direction[2] * direction[2]);
    for (int i = 0; i < 3; ++i) direction[i] /= length;
    if (length > 1200.0f && Room3D_Raycast(start, direction, length, 1) < length - 400.0f) {
        if (++s_stall > 45) { Finish("no-sight"); return 0; }
        return bits;
    }
    s_stall = 0;
    // Off target by this angle; near the vertical a large turn moves the view little.
    const float reach = std::sqrt(flat * flat + wy * wy), look = std::sqrt(vx * vx + vy * vy + vz * vz);
    float cosine = (wx * vx + wy * vy + wz * vz) / (reach * look);
    cosine = cosine > 1.0f ? 1.0f : cosine;
    const float width = std::atan2(260.0f, reach);
    if (s.op != "aim" && s_ticks > 12 && std::acos(cosine) < (width > 0.03f ? width : 0.03f) &&
        s_total % 6 < 2) {
        bits |= 0x4000;
        ++s_shotsFired;
    }
    return bits;
}

unsigned int RunStep(DWORD* raw)
{
    const Step s = s_steps[s_step];
    ++s_ticks;
    if (s.op == "walk") {
        // A door, a message or a cutscene ends the walk; the tool looks at the state.
        if (g_stageId != s_stage || g_roomId != s_room) { Finish("room"); return 0; }
        if (MessageUp()) { Finish("message"); return 0; }
        if (!InRoom()) return 0;
        if ((g_main_state_flags & MSF_PLAYER_DEAD) != 0) { Finish("dead"); return 0; }
        if (!HasControl()) {
            if (s_ticks > 900) Finish("no-control");
            return 0;
        }
        return Walk(s);
    }
    if (s.op == "face") {
        if (!HasControl(true)) { if (s_ticks > 300) Finish("no-control"); return 0; }
        const int turn = TurnTo((int)s.a);
        if (std::abs(turn) <= 64 || s_ticks > 120) { Next(); return 0; }
        return turn > 0 ? 2 : 8;
    }
    if (s.op == "fight" || s.op == "aim") {      // aim: the same without a shot
        if (g_stageId != s_stage || g_roomId != s_room) { Finish("room"); return 0; }
        if ((g_main_state_flags & MSF_PLAYER_DEAD) != 0) { Finish("dead"); return 0; }
        return Fight(s);
    }
    if (s.op == "talk") {
        // A cutscene hands control back for a moment between two lines.
        s_stall = HasControl(true) && (g_main_state_flags & MSF_CAMERA_LOCK) == 0 ? s_stall + 1 : 0;
        if (s_stall > 20) { Next(); return 0; }
        if (s_ticks > (int)s.a) { Finish("talk-timeout"); return 0; }
        // With control back, a confirm would only examine whatever is in front.
        if (HasControl(true) && s_stall > 2) return 0;
        return s_ticks % 10 < 2 ? 0x4000 : 0;
    }
    if (s.op == "press" || s.op == "raw") {
        // Between two raw steps that both hold the aim button there is no
        // empty tick: it would lower the weapon.
        const bool held = s.op == "raw" && ((DWORD)s.a & 8) != 0 && s_step + 1 < s_steps.size() &&
                          s_steps[s_step + 1].op == "raw" && ((DWORD)s_steps[s_step + 1].a & 8) != 0;
        if (s_ticks > (int)s.b) {
            Next();
            if (held) *raw |= 8;
            return 0;
        }
        if (s.op == "raw") { *raw |= (DWORD)s.a; return 0; }
        return (unsigned int)s.a;
    }
    if (s.op == "wait") {
        if (s_ticks > (int)s.a) Next();
        return 0;
    }
    if (s.op == "shot") {
        if (s_ticks == 1) snprintf(g_testShotName, sizeof(g_testShotName), "%s", s.text.c_str());
        else if (g_testShotName[0] == 0 || s_ticks > 120) Next();
        return 0;
    }
    if (s.op == "save") {
        // As at a typewriter: a save from inside a cutscene would load a
        // room state the scripts never produce.
        s_stall = HasControl() ? s_stall + 1 : 0;
        if (s_stall < 15) { if (s_ticks > 60) Finish("no-control"); return 0; }
        DebugQuick_SaveSlot((int)s.a);
        Next();
        return 0;
    }
    if (s.op == "load") {
        g_debugLoadSlot = (int)s.a;
        g_debugOpenLoadScreenFlag = 1;
        Next();
        return 0;
    }
    if (s.op == "room") { s_wantStage = (int)s.a - 1; s_wantRoom = (int)s.b;
        s_wantAt[0] = s.c != 0 || s.d != 0 ? (int)s.c : -1; s_wantAt[1] = (int)s.d; s_wantAt[2] = (int)s.e; Next(); return 0; }   // the debug menu's room change
    if (s.op == "kill") { KillEnemies(s.a != 0); Next(); return 0; }
    if (s.op == "flag") {                    // numbered as the room scripts do: 32-bit words, top bit first
        unsigned int* const banks[] = { (unsigned int*)&g_ScenarioFlags, (unsigned int*)&g_ScenarioFlags2,
                                        (unsigned int*)g_LocksFlags, (unsigned int*)g_EnemiesFlags,
                                        nullptr, nullptr, nullptr, (unsigned int*)&g_roomItemsFlags };
        static const int kWords[] = { 4, 8, 2, 8, 0, 0, 0, 8 };
        const int bank = (int)s.a, bit = (int)s.b;
        if (bank < 0 || bank > 7 || bit < 0 || bit >= kWords[bank] * 32) { Finish("no-such-flag"); return 0; }
        unsigned int* word = banks[bank] + (bit >> 5);
        const unsigned int mask = 0x80000000u >> (bit & 31);
        *word = s.c != 0 ? *word | mask : *word & ~mask;
        Next();
        return 0;
    }
    if (s.op == "give") {                    // <slot 0-7> <item id> <count>, to try a weapon no save carries
        if (g_ItemSlotsPointer != NULL && s.a >= 0 && s.a < 8) {
            unsigned char* slot = (unsigned char*)g_ItemSlotsPointer + (int)s.a * 2;
            slot[0] = (unsigned char)s.b; slot[1] = (unsigned char)s.c;
        }
        Next();
        return 0;
    }
    if (s.op == "near") {                    // <enemy slot, -1 nearest> <distance>: stand there in plain view, facing it
        int slot = (int)s.a;
        if (slot < 0) slot = NearestEnemy();
        if (slot < 0 || slot >= 30 || !Alive(g_EnemiesList[slot])) { Next(); return 0; }
        const Entity& e = g_EnemiesList[slot];
        const int* at = e.scaMatrixData.localMatrix.t;
        int* own = (int*)g_playerEntity.scaMatrixData.localMatrix.t;
        const float eye[3] = { (float)at[0], (float)own[1] - 1500.0f, (float)at[2] };
        float best = 0, yaw = 0;
        for (int i = 0; i < 16; ++i) {       // in front of it first, then either side
            const float a = (e.angle & 4095) * kPi / 2048 + ((i & 1) ? -1 : 1) * ((i + 1) / 2) * kPi / 8;
            const float direction[3] = { std::cos(a), 0, -std::sin(a) };
            const float free = Room3D_Raycast(eye, direction, s.b + 700.0f, 1) - 700.0f;
            if (free > best + 50.0f) { best = free; yaw = a; }
        }
        if (best > 800.0f) {
            own[0] = at[0] + (int)(std::cos(yaw) * best);
            own[2] = at[2] - (int)(std::sin(yaw) * best);
            g_playerEntity.position.x = (short)own[0]; g_playerEntity.position.z = (short)own[2];
            g_playerEntity.directionAngle = (short)((int)std::lround(yaw * 2048 / kPi + 2048) & 4095);
        }
        Next();
        return 0;
    }
    if (s.op == "hide") {                    // <distance>: out of every enemy's sight, to see what they do then
        int* own = (int*)g_playerEntity.scaMatrixData.localMatrix.t;
        float best = 1e9f, to[2] = {};
        for (int i = -40; i <= 40; ++i) for (int j = -40; j <= 40; ++j) {
            const float x = own[0] + i * 400.0f, z = own[2] + j * 400.0f, away = std::hypot(i * 400.0f, j * 400.0f);
            if (away >= best || !EnemyMind_FloorFree(x, z)) continue;
            bool hidden = true;
            for (const Entity& e : g_EnemiesList) {
                if (!Alive(e)) continue;
                const int* at = e.scaMatrixData.localMatrix.t;
                const float eye[3] = { (float)at[0], (float)at[1] - 1500.0f, (float)at[2] }, dx = x - eye[0], dz = z - eye[2];
                const float d = std::hypot(dx, dz), direction[3] = { dx / (d + 1), 0, dz / (d + 1) };
                hidden &= d >= s.a && Room3D_Raycast(eye, direction, d, 1) < d - 300.0f;
            }
            if (hidden) { best = away; to[0] = x; to[1] = z; }
        }
        if (best < 1e9f) {
            own[0] = (int)to[0]; own[2] = (int)to[1];
            g_playerEntity.position.x = (short)own[0]; g_playerEntity.position.z = (short)own[2];
        }
        Next();
        return 0;
    }
    if (s.op == "knife") {                   // <ticks>: tap the quick knife's button
        s_knife = s_ticks % 6 < 3;
        if (s_ticks > (int)s.a) { s_knife = false; Next(); }
        return 0;
    }
    if (s.op == "struggle") { s_struggle = s.a != 0; Next(); return 0; }
    if (s.op == "equip") {
        for (int i = 0; i < 8 && g_ItemSlotsPointer != NULL; ++i)   // its ammunition too
            if (((const unsigned char*)g_ItemSlotsPointer)[i * 2] == (unsigned char)s.a) g_EquippedItemId = (unsigned char)(i + 1);
        ModernMelee_SetWeapon((unsigned char)s.a);
        Next();
        return 0;
    }
    if (s.op == "rig") {                     // where an enemy's joints are: forward, up, side
        const Entity& e = s.a < 0 ? *(const Entity*)&g_playerEntity : g_EnemiesList[(int)s.a % 30];
        const float a = (e.angle & 4095) * kPi / 2048, c = std::cos(a), n = -std::sin(a);
        for (int j = 0; e.jointsStructs && j < e.jointCount; ++j) {
            const int* t = e.jointsStructs[j].world.t; const int* o = e.scaMatrixData.localMatrix.t;
            const float x = (float)(t[0] - o[0]), z = (float)(t[2] - o[2]);
            dbg_printf("[rig] id=%02X joint=%d flags=%02X forward=%.0f up=%d side=%.0f\n", e.id, j, e.jointsStructs[j].flags & 255,
                       x * c + z * n, o[1] - t[1], -x * n + z * c);
        }
        Next();
        return 0;
    }
    if (s.op == "revive") {                  // every enemy is back when its room loads next
        s_autokill = false; s_hardy = true;
        for (int b = 0; b < 8; ++b) g_EnemiesFlags[b] = 0;
        Next();
        return 0;
    }
    if (s.op == "hardy") { s_hardy = s.a != 0; Next(); return 0; }
    // Holds the camera at the player's shoulder, turned to a point of the room; 0 0 0 lets go.
    if (s.op == "look") {
        ModernCamera_SetQaLook(s.a != 0 || s.b != 0 || s.c != 0, s.a, s.b, s.c, s.d, 0);
        Next();
        return 0;
    }
    // A camera of its own for filming, while the next steps run: see ModernCamera_Film.
    if (s.op == "film") { ModernCamera_Film(s.film[0] > 0 ? s.film : NULL); Next(); return 0; }
    // side <distance>: film the player and the nearest enemy from the clearest side.
    // body <distance> <slot>: that enemy alone, dead or alive
    if (s.op == "side" || s.op == "body") {
        const bool alone = s.op == "body";
        const int slot = alone ? (int)s.b : NearestEnemy();
        const int* own = g_playerEntity.scaMatrixData.localMatrix.t;
        const int* at = slot < 0 ? own : g_EnemiesList[slot].scaMatrixData.localMatrix.t;
        const float share = alone ? 1.0f : 0.5f;
        const float middle[3] = { own[0] + (at[0] - own[0]) * share, (float)own[1] - (alone ? 900.0f : 1300.0f), own[2] + (at[2] - own[2]) * share };
        const float along = std::atan2(-(float)(at[2] - own[2]), (float)(at[0] - own[0]));
        float best = 0, yaw = along + kPi / 2;
        for (int i = 0; i < 14; ++i) {       // square to the pair first, then up to 54 degrees round
            const float a = along + ((i & 1) ? -1 : 1) * kPi / 2 + ((i / 2 & 1) ? -1 : 1) * ((i / 2 + 1) / 2) * kPi / 10;
            float free = s.a;
            for (int h = 0; h < 3; ++h) {    // a table hides the feet, a stair the heads
                const float from[3] = { middle[0], own[1] - 400.0f - 800.0f * h, middle[2] };
                const float direction[3] = { std::cos(a), 0, -std::sin(a) };
                free = std::fmin(free, Room3D_Raycast(from, direction, s.a + 200.0f, 1) - 200.0f);
            }
            if (free > best + 150.0f) { best = free; yaw = a; }
        }
        const float path[15] = { 1, middle[0] + std::cos(yaw) * best, middle[1] - 200, middle[2] - std::sin(yaw) * best, middle[0], middle[1], middle[2],
                                 middle[0] + std::cos(yaw) * best, middle[1] - 200, middle[2] - std::sin(yaw) * best, middle[0], middle[1], middle[2], 0, 0 };
        ModernCamera_Film(path);
        Next();
        return 0;
    }
    if (s.op == "limbs") { s_limbsOn = s.a != 0; if (s_limbsOn) memset(s_limbs, 0, sizeof(s_limbs)); Next(); return 0; }
    if (s.op == "autokill") { s_autokill = s.a != 0; Next(); return 0; }
    if (s.op == "turbo") { s_turbo = s.a != 0; Next(); return 0; }
    Finish("bad-command");
    return 0;
}

void WriteBytes(FILE* f, const char* name, const void* data, int count)
{
    fprintf(f, "\"%s\":\"", name);
    for (int i = 0; i < count; ++i) fprintf(f, "%02x", ((const unsigned char*)data)[i]);
    fprintf(f, "\",\n");
}

void WriteState()
{
    const std::string path = std::string(s_path) + ".state", temp = path + ".tmp";
    FILE* f = fopen(temp.c_str(), "w");
    if (!f) return;
    const PlayerEntity& p = g_playerEntity;
    fprintf(f, "{\"seq\":%d,\"result\":\"%s\",\"step\":%d,\"tick\":%u,\n", s_sequence, s_result.c_str(),
            (int)s_step, s_total);
    fprintf(f, "\"active\":%d,\"control\":%d,\"inroom\":%d,\"stage\":%d,\"room\":%d,\"camera\":%d,\"modern\":%d,\n",
            g_bGameActive != 0, HasControl(), InRoom(), g_stageId + 1, g_roomId, g_roomCameraId,
            ModernCamera_Active());
    fprintf(f, "\"player\":{\"id\":%d,\"x\":%d,\"y\":%d,\"z\":%d,\"heading\":%d,\"health\":%d,\"status\":%d,"
               "\"anim\":%d,\"behavior\":%d,\"grabbed\":%d,\"weapon\":%d},\n",
            p.id, p.position.x, p.position.y, p.position.z, Heading(), p.health, p.healthStatusFlags,
            p.animationId, p.action_behavior, p.isBeingAttackedFlag, p.equippedWeaponId);
    fprintf(f, "\"chosen\":%d,\"selecting\":%d,\"cursor\":%d,\"menu\":%d,\n", (int)g_selSelected, (int)g_selState,
            DAT_00ae9f20 == 2 && DAT_00ae9f22 != 0 ? DAT_00ae9f25 : DAT_00ae9f23, DAT_00ae9f20);
    fprintf(f, "\"fade\":[%d,%d,%d],\"menustate\":[%d,%d,%d],\n", (int)(short)g_fading_state, (int)(short)g_fading_counter,
            (int)g_fade_type_id, (int)g_MainMenuState, (int)DAT_00ae9f10, (int)DAT_00ae9f49);
    fprintf(f, "\"events\":[");
    for (int i = 0, n = 0; i < 8; ++i) {
        const ScdEventEntry& e = g_ScdEventTable[i];
        if (!e.active) continue;
        fprintf(f, "%s[%d,%d,%d,%d,%d]", n++ ? "," : "", i, e.state, e.active,
                (int)((const unsigned char*)e.scriptPtr - (const unsigned char*)g_RoomEventScripts), e.counterStack[0]);
    }
    fprintf(f, "],\n");
    fprintf(f, "\"goal\":[%d,%d],\n", p.unk_c6, p.unk_c8);
    float from[3], to[3];
    if (ModernCamera_Active() && ModernCamera_GetView(from, to))
        fprintf(f, "\"view\":[%.0f,%.0f,%.0f,%.0f,%.0f,%.0f,%.0f],\n",
                from[0], from[1], from[2], to[0], to[1], to[2], ModernCamera_WallClipDepth());
    fprintf(f, "\"msf\":%u,\"msf2\":%u,\"msgflags\":%u,\"message\":%d,\"msgstate\":%d,\"choice\":%d,\"timer\":%u,"
               "\"countdown\":%d,\"openmenu\":%d,\"itembox\":%d,\n",
            (unsigned)g_main_state_flags, (unsigned)g_main_state_flags2, (unsigned)(WORD)g_message_flags,
            MessageUp(), g_MessageStateCounter, g_menu_choice_id & 1, (unsigned)Game_timer,
            g_CountdownTimer, g_openMenuFlag, g_itembox_state);
    if (MessageUp() && g_MessagePtr) WriteBytes(f, "text", g_MessagePtr, 120);
    if (g_ItemSlotsPointer) WriteBytes(f, "items", g_ItemSlotsPointer, 16);
    WriteBytes(f, "stored", g_itemboxSlots, 96);
    fprintf(f, "\"boxcursor\":%d,\n", DAT_00ae9f24);
    WriteBytes(f, "box", g_itemboxSlots, 96);
    WriteBytes(f, "scenario", g_ScenarioFlags, 16);
    WriteBytes(f, "scenario2", g_ScenarioFlags2, 32);
    WriteBytes(f, "locks", g_LocksFlags, 8);
    WriteBytes(f, "roomitems", g_roomItemsFlags, 32);
    fprintf(f, "\"limbs\":[");
    for (int k = 0; k < 4; ++k) {
        const Limbs& l = s_limbs[k / 2][k % 2];
        fprintf(f, "%s[%d,%d,%.0f,%d,%d,%d,%d,%d,\"%X%02X\"]", k ? "," : "", l.ticks, l.through, l.deepest, l.entity, l.joint, l.at[0], l.at[1], l.at[2], l.stage, l.room);
    }
    fprintf(f, "],\n\"enemies\":[");
    bool first = true;
    for (int i = 0; i < 30; ++i) {
        const Entity& e = g_EnemiesList[i];
        if (!(e.status_flags & 1)) continue;
        fprintf(f, "%s[%d,%d,%d,%d,%d,%d,%d,%d]", first ? "" : ",", i, e.id, e.health, e.scaMatrixData.localMatrix.t[0],
                e.scaMatrixData.localMatrix.t[1], e.scaMatrixData.localMatrix.t[2], e.angle & 4095, e.action_behavior);
        first = false;
    }
    fprintf(f, "],\n\"minds\":[");     // slot, state (calm, notice, hunt, search), sees, its turn, where it believes the player is, its kind's phase
    first = true;
    for (int i = 0; i < 30; ++i) {
        const EnemyMind* m = EnemyMind_Peek(i);
        if (!m || !(g_EnemiesList[i].status_flags & 1)) continue;
        fprintf(f, "%s[%d,%d,%d,%d,%.0f,%.0f,%d]", first ? "" : ",", i, (int)m->state, m->sees ? 1 : 0, m->attacker ? 1 : 0, m->known[0], m->known[1], m->phase);
        first = false;
    }
    fprintf(f, "],\n");
    // Room data is only safe to walk while its RDT is the loaded one.
    if (InRoom()) {
        fprintf(f, "\"actions\":[");
        first = true;
        for (int i = 0; i < 24; ++i) {
            const unsigned char* a = g_RoomActionTable + i * 12;
            if (a > (const unsigned char*)g_RoomActionTail) break;
            const unsigned char* record = *(unsigned char* const*)(a + 8);
            if (a[0] == 0 || record == NULL) continue;
            fprintf(f, "%s[%d,%d,%d,%d,%d,%d,\"", first ? "" : ",", i, a[0], a[1], *(const unsigned short*)(a + 2),
                    *(const unsigned short*)(a + 4), *(const unsigned short*)(a + 6));
            for (int k = 0; k < 24; ++k) fprintf(f, "%02x", record[k]);
            fprintf(f, "\"]");
            first = false;
        }
        fprintf(f, "],\n\"boxes\":[");
        first = true;
        const RDT_BoundaryHeader* h = (const RDT_BoundaryHeader*)g_RdtPointer->boundaries;
        // Game over reuses the room buffer: then these are no longer addresses near it.
        bool whole = h != NULL;
        for (int q = 0; whole && q < 5; ++q) {
            const char* group = (const char*)h->group[q];
            whole = group >= (const char*)h && group < (const char*)h + 0x10000;
        }
        if (whole) {
            for (int q = 0; q < 4; ++q)
                for (const RDT_Boundary* r = h->group[q]; r < h->group[q + 1]; ++r) {
                    fprintf(f, "%s[%d,%d,%d,%d,%d,%d,%d]", first ? "" : ",", q, r->xMin, r->zMin, r->xMax,
                            r->zMax, r->type, r->flags);
                    first = false;
                }
            fprintf(f, "],\n\"cell\":[%d,%d", h->cellX, h->cellZ);
        }
        fprintf(f, "],\n\"objects\":[");
        first = true;
        for (int i = 0; i < g_RdtPointer->omodel_slot_count && i < 14; ++i) {
            const unsigned char* o = (const unsigned char*)g_omodel_table[i];
            if (o == NULL || (o[0] & 1) == 0) continue;
            float shiftX, shiftZ;   // where it is solid (RoomSpace.h)
            RoomObject_SpaceShift(o, true, &shiftX, &shiftZ);
            fprintf(f, "%s[%d,%d,%d,%d,%d", first ? "" : ",", i, o[0], *(const int*)(o + 0x34) + (int)shiftX,
                    *(const int*)(o + 0x38), *(const int*)(o + 0x3c) + (int)shiftZ);
            // half extents along x and z (cmd_omodel_set: +0x8a, +0x8e)
            fprintf(f, ",%d,%d,%d,%d,%d", *(const short*)(o + 0x8a), *(const short*)(o + 0x8e),
                    *(const short*)(o + 0x72), *(const short*)(o + 0x74), *(const short*)(o + 0x76));
            fprintf(f, "]");
            first = false;
        }
        fprintf(f, "],\n");
    }
    fprintf(f, "\"shots\":%d}\n", s_shotsFired);
    fclose(f);
    remove(path.c_str());
    rename(temp.c_str(), path.c_str());
}
} // namespace

bool PlayBot_Enabled(void)
{
    static const char* path = std::getenv("RE1_PLAYBOT");
    s_path = path;
    return path != NULL && path[0] != 0;
}

bool PlayBot_Knife(void) { return s_knife && PlayBot_Enabled(); }

bool PlayBot_RightStick(float* x, float* y)
{
    if (s_stickX == 0.0f || !PlayBot_Enabled()) return false;
    *x = s_stickX;
    *y = 0.0f;
    return true;
}

// How far a limb is past the first surface between the body's axis and its end.
static void MeasureLimbs(Entity* e, Limbs* sums, int index)
{
    if (e->jointsStructs == NULL || e->jointCount < 5) return;
    float body[3], joints[20][3];   // as displayed: ModernPose keeps bodies clear of the walls
    const int count = ModernPose_DrawnJoints(e, body, joints);
    if (count == 0) return;
    for (int which = 0; which < 2; ++which) {
        Limbs& sum = sums[which];
        ++sum.ticks;
        bool through = false;
        for (int j = 0; j < count; ++j) {
            const float* t = joints[j];
            const float from[3] = { body[0], t[1], body[2] };
            const float x = t[0] - from[0], z = t[2] - from[2], length = hypotf(x, z);
            if (length < 60.0f || length > 1500.0f || t[1] > body[1] - 300) continue;   // the steps under the feet are no wall
            const float direction[3] = { x / length, 0.0f, z / length };
            const float past = length - Room3D_Raycast(from, direction, length, which + 1);
            if (past < 40.0f) continue;
            through = true;
            if (past > sum.deepest) {
                sum.deepest = past; sum.entity = index; sum.joint = j;
                sum.stage = g_stageId + 1; sum.room = g_roomId;
                for (int k = 0; k < 3; ++k) sum.at[k] = (int)body[k];
            }
        }
        sum.through += through ? 1 : 0;
    }
}

bool PlayBot_TakeRoomChange(int* stage, int* room, int at[3])
{
    if (s_wantStage < 0 || !PlayBot_Enabled() || !InRoom()) return false;
    *stage = s_wantStage; *room = s_wantRoom;
    for (int i = 0; i < 3; ++i) at[i] = s_wantAt[i];
    s_wantStage = -1;
    return true;
}

bool PlayBot_Turbo(void) { return s_turbo && PlayBot_Enabled(); }

DWORD PlayBot_PadWord(void)
{
    if (!PlayBot_Enabled()) return 0;
    // The movie player polls the pad in a busy loop: count time there, not calls.
    static DWORD lastTime = 0, lastWord = 0, lastState = 0;
    const DWORD now = plat_time_ms();
    if (g_bMCINotifyEnabled && now - lastTime < 16) return lastWord;
    lastTime = now;
    if (s_total++ == 0) {
        const char* kill = std::getenv("RE1_PLAYBOT_KILL");
        s_autokill = kill && *kill == '1';
    }
    if (s_autokill && InRoom()) KillEnemies(false);
    if (s_hardy && InRoom() && g_playerEntity.health > 0 && g_playerEntity.health < 96) g_playerEntity.health = 96;
    if (s_limbsOn && InRoom() && ModernCamera_Active()) {
        MeasureLimbs((Entity*)&g_playerEntity, s_limbs[0], -1);
        for (int i = 0; i < 30; ++i)
            if ((g_EnemiesList[i].status_flags & 1) && g_EnemiesList[i].id < NPC_ENTITIES_IDS && g_EnemiesList[i].health >= 0)
                MeasureLimbs(&g_EnemiesList[i], s_limbs[1], i);
    }
    if (s_total % 2 == 0) ReadCommands();
    DWORD raw = 0;
    unsigned int bits = 0;
    s_stickX = 0.0f;
    if (!s_steps.empty()) {
        // Held by an enemy: shake loose the way a player does, by hammering
        // the directions and the action button.
        if (s_struggle && g_playerEntity.isBeingAttackedFlag != 0 && InRoom())
            bits = (s_total & 2) ? (2 | 0x4000) : 8;
        else
            bits = RunStep(&raw);
    }
    if (now - lastState >= kStateMs) { lastState = now; WriteState(); }
    lastWord = raw | RawFor(bits);
    return lastWord;
}
