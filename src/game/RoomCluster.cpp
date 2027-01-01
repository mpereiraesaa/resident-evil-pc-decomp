// Port-only: rooms joined by a walked stair run as one simulation.
// docs/STAIR_CLUSTERS.md has the design; the short form:
//
//   - When room_set finishes a room whose stair profile names the room
//     behind its flight, that room is loaded too: its RDT into a private
//     arena with the same pointer fixes LoadRoomRdt applies, its init
//     script run in quiet mode (state only), its enemies spawned into
//     entity slots 16.. and their models loaded into the arena.
//   - Entity coordinates live in the player's room's frame. A foreign
//     room's frame differs by the profile's seam offset; around a foreign
//     enemy's update the entity and the player are shifted into that frame
//     and that room's RDT is installed, so its collision, paths and reach
//     tests are its own.
//   - Crossing the seam swaps which room is the player's: every coordinate
//     shifts by the seam, the other room's state is installed, nothing is
//     reloaded and no enemy is destroyed.
//   - A door out snapshots every room's enemies (each in its own frame and
//     under its own room id) and dissolves the cluster.
#include "../Globals.h"
#include "../DebugPrint.h"
#include "RoomCluster.h"
#include "FileLoader.h"
#include "RoomObjectMeshSource.h"
#include "ModernFx.h"
#include "ModernStairs.h"
#include "StairFrame.h"
#include "entities/EntityCommon.h"   // NPC_ENTITIES_IDS
#include "dc/ArrangeStages.h"
#include "../system/AssetPath.h"
#include <cstring>
#include <cstdio>
#include <cmath>
#include <cstdlib>

extern void room_action_table_reset(void);
extern void Room_SetupCollisionCallbacks(void);
extern void ModernLayout_OnRoomLoaded(void);
extern void run_command_functions(unsigned short* scd_opcodes);
extern void LoadEntityEMD(Entity* em, unsigned char entity_id);
extern int FadeSpr_Count(void);                                  // FadeSprite.cpp
extern void FadeSpr_Move(int first, const StairFrame& frame);
extern void Entity_SetJoints(Entity* em, unsigned int param2);
extern void InitAnimStructure(void* animHeaderValue);
extern unsigned int SetupJointStructures(unsigned int param1);
extern void SetupEntityJointAnimation(void);
extern void Room_LoadEnemySoundBanks(void);
extern void load_room_bg(void);
extern void load_room_bg_masks(void);
extern void check_camera_switch(int param);
extern void update_room_bgm(void);
extern void room_set_visited_flag(unsigned char stageId, unsigned char roomId);
extern void Room3D_PreserveStairTextures(bool);
extern bool ModernCamera_Enabled(void);
extern unsigned char check_room_collision(VECTOR* position, short radius);
extern bool ModernCamera_Cutscene(void);
extern void ModernStairs_EnsureLoaded(void);
extern int  ModernStairs_DestinationCount(void);
extern bool ModernStairs_Destination(int index, unsigned int* stage, unsigned int* room, unsigned int* variant, StairFrame* frame);
extern void BuildEnemySnapRange(int first, int limit);   // DoorSystem.cpp

int g_scdEnemyBase = 0;
bool g_scdQuiet = false;

namespace {

const int kForeignBase = 16;          // a room's script addresses slots 0-15 of its own
const size_t kArenaBytes = 1200 * 1024;
BYTE s_arena[kArenaBytes];            // the foreign room's RDT, records and enemy models

// Everything LoadRoomRdt/room_set leave in globals for the current room.
struct Context {
    RDT* rdt;
    void* initScd; unsigned char* scd; unsigned char* events;
    unsigned char actions[288]; void* tail;
    void* omodels[14]; void* items[8]; int omodelCount, itemCount;
    ScdEventEntry eventTable[8];
    unsigned char stage, room;
    void* loadPointer;
    void* cameraZones; int cameraId;
    int enemyBase;
};
struct RoomSlot {
    bool used, player;
    unsigned int stage, room, variant;   // stage 0-based like g_stageId
    StairFrame frame;                    // from the origin room's coordinates into this one's
    Context context;
    int enemyBase;
    int enemyCount;       // entries its scripts spawned (contiguous from enemyBase, as the original's list is)
    size_t rdtBytes;
};
RoomSlot s_slots[2];
bool s_active = false;
int s_player = -1;
// around a foreign entity's update
int s_entityIndex = -1;
StairFrame s_entityFrame;             // from the player's room into the one it updates in
RDT* s_entityRdt = NULL; unsigned char s_entityStage = 0, s_entityRoom = 0;

// Enemies on the stairs (docs/STAIR_CLUSTERS.md). An enemy that has seen the
// player keeps after them for a while: over the flight when they left the
// floor. On the flight its own AI still walks, turns and bites, in a frame
// whose floor is the step under it.
struct Ride {
    int floor;        // slot of the room whose floor it last stood on
    bool aboard;      // on the stairs' corridors, off its room's boundaries
    int y;            // the stair floor under it, player's frame
    int interest;     // ticks left of looking for the player
    int home[3];      // where it left its own room's floor, that room's frame
};
Ride s_rides[30];
int s_holder = -1;             // the enemy that has hold of the player
bool s_heldBefore = false;
int s_fadesBefore = 0;         // shadows queued before the entity being updated
const int kInterest = 600;            // 20 s after last seeing the player
const int kReach = 300;               // height a step may take it
// around that enemy's update
bool s_onTheWay = false, s_resolved = false;
StairFrame s_playerFrame;             // the same for the player meanwhile
int s_before[3], s_ahead[3], s_wayLength = 0;

bool Climbs(const Entity& e)
{
    switch (e.id) {
    case 0: case 1: case 17: return (e.behavior_flags & 0x82) == 0;   // zombies: standing, not a script's
    case 2: return (e.status_flags & 4) == 0;                         // dogs, once they have landed
    case 6: return (e.behavior_flags & 0x80) == 0;                    // hunters
    }
    return false;
}

void Capture(Context& c)
{
    c.rdt = g_RdtPointer;
    c.initScd = g_RoomInitScd; c.scd = g_RoomScdOpcodes; c.events = g_RoomEventScripts;
    memcpy(c.actions, g_RoomActionTable, sizeof(c.actions)); c.tail = g_RoomActionTail;
    memcpy(c.omodels, g_omodel_table, sizeof(c.omodels)); memcpy(c.items, g_item_model_table, sizeof(c.items));
    c.omodelCount = g_omodelCount; c.itemCount = g_ItemModelCount;
    memcpy(c.eventTable, g_ScdEventTable, sizeof(c.eventTable));
    c.stage = g_stageId; c.room = g_roomId;
    c.loadPointer = g_loadDataDestPointer;
    c.cameraZones = g_CurrentRdtDataTypePtr; c.cameraId = (int)g_roomCameraId;
    c.enemyBase = g_scdEnemyBase;
}
void Install(const Context& c)
{
    g_RdtPointer = c.rdt;
    g_RoomInitScd = c.initScd; g_RoomScdOpcodes = c.scd; g_RoomEventScripts = c.events;
    memcpy(g_RoomActionTable, c.actions, sizeof(c.actions)); g_RoomActionTail = c.tail;
    memcpy(g_omodel_table, c.omodels, sizeof(c.omodels)); memcpy(g_item_model_table, c.items, sizeof(c.items));
    g_omodelCount = c.omodelCount; g_ItemModelCount = c.itemCount;
    memcpy(g_ScdEventTable, c.eventTable, sizeof(c.eventTable));
    g_stageId = c.stage; g_roomId = c.room;
    g_loadDataDestPointer = c.loadPointer;
    g_CurrentRdtDataTypePtr = c.cameraZones; g_roomCameraId = c.cameraId;
    g_scdEnemyBase = c.enemyBase;
}

// The joints keep the place they were last drawn at, and enemies use it: one
// landing from a leap or falling pivots its body about a joint
// (hunter_recenter_on_joint and its kin). They change frame with the body.
void MoveJoints(JointStruct* joints, int count, const StairFrame& f)
{
    if (!joints || f.Same()) return;
    for (int j = 0; j < count; ++j) {
        MATRIX& m = joints[j].world;
        f.Move(m.t);
        if (!f.Turned()) continue;
        for (int k = 0; k < 3; ++k) { m.m[0][k] = (short)-m.m[0][k]; m.m[2][k] = (short)-m.m[2][k]; }
    }
}
void MoveEntity(Entity* e, const StairFrame& f)
{
    MoveJoints(e->jointsStructs, e->jointCount, f);
    f.Move(e->scaMatrixData.localMatrix.t);
    e->position.x = (short)f.X(e->position.x);
    e->position.y = (short)f.Y(e->position.y);
    e->position.z = (short)f.Z(e->position.z);
    e->angle = (short)f.Heading(e->angle);
}
void MovePlayer(const StairFrame& f)
{
    MoveJoints(g_playerEntity.jointsStructs, g_playerEntity.jointCount, f);
    f.Move(g_playerEntity.scaMatrixData.localMatrix.t);
    g_playerEntity.position.x = (short)f.X(g_playerEntity.position.x);
    g_playerEntity.position.y = (short)f.Y(g_playerEntity.position.y);
    g_playerEntity.position.z = (short)f.Z(g_playerEntity.position.z);
    g_playerEntity.posY = (unsigned short)(short)f.Y((short)g_playerEntity.posY);
    g_playerEntity.directionAngle = (short)f.Heading(g_playerEntity.directionAngle);
}
void MoveRange(int first, int limit, const StairFrame& f)
{
    for (int i = first; i < 30 && i < first + limit; ++i)
        if (g_EnemiesList[i].status_flags & 1) MoveEntity(&g_EnemiesList[i], f);
}
// From the player's room into another.
StairFrame Into(int s) { return s_slots[s_player].frame.Back().Then(s_slots[s].frame); }
int RangeLimit(int base) { return base == 0 ? kForeignBase : 30 - base; }
// A room's floor level in the player's frame: both rooms of a pair are flat at 0.
int FloorOf(int s) { return -Into(s).y; }
int SlotOfEntity(int index)
{
    for (int s = 0; s < 2; ++s)
        if (s_slots[s].used && index >= s_slots[s].enemyBase && index < s_slots[s].enemyBase + RangeLimit(s_slots[s].enemyBase))
            return s;
    return -1;
}

// LoadRoomRdt's relocation of a freshly read room file.
void ResolveRdt(RDT* rdt)
{
    unsigned char* cameras = (unsigned char*)(rdt + 1);
    for (int i = 0; i < (int)rdt->cameras_count; i++) {
        *(int*)(cameras) += (int)rdt;
        *(int*)(cameras + 4) += (int)rdt;
        cameras += 0x2C;
    }
    int* field = (int*)((unsigned char*)rdt + 0x48);
    int* end = (int*)((unsigned char*)rdt + 0x94);
    for (; field < end; ++field) *field += (int)rdt;
    int* omodel = (int*)rdt->object_models;
    for (int i = (int)rdt->omodel_slot_count; i > 0; --i, omodel += 2) {
        if (omodel[0] != 0) omodel[0] += (int)rdt;
        if (omodel[1] != 0) omodel[1] += (int)rdt;
    }
    int* item = (int*)rdt->item_models;
    for (int i = (int)rdt->item_count; i > 0; --i, item += 2) {
        if (item[0] != 0) item[0] += (int)rdt;
        if (item[1] != 0) item[1] += (int)rdt;
    }
    int* event = (int*)rdt->scd_opcodes2;
    while (*event != 0) { *event += (int)rdt->scd_opcodes2; ++event; }
}

// room_set's enemy model pass over one slot range.
void LoadEnemyModels(int first, int limit)
{
    Entity* previous = NULL;
    g_LastEnemyModelId = 0xff;
    for (int i = first; i < 30 && i < first + limit; ++i) {
        Entity* e = &g_EnemiesList[i];
        if (!(e->status_flags & 1)) continue;
        ENTITY = e;
        if (previous != NULL && g_LastEnemyModelId == e->id) {
            e->animHeader = previous->animHeader;
            e->animBase = previous->animBase;
            e->modelLoadBuffer = previous->modelLoadBuffer - 0xc;
        } else {
            g_LastEnemyModelId = e->id;
            LoadEntityEMD(e, (unsigned char)(e->id + 4));
        }
        Entity_SetJoints(e, 0x7c);
        InitAnimStructure((void*)e->modelLoadBuffer);
        g_loadDataDestPointer = (void*)SetupJointStructures((unsigned int)g_loadDataDestPointer);
        previous = e;
        if ((g_main_state_flags & MSF_MIRROR_ENABLE) != 0) SetupEntityJointAnimation();
    }
}

bool LoadForeign(RoomSlot& f)
{
    Context saved;
    Capture(saved);
    const int savedEnemyCount = g_enemy_count;
    const unsigned char savedLastModel = g_LastEnemyModelId;
    char path[300];
    snprintf(path, sizeof(path), GAME_DATA_ROOT "stage%x\\room%x%02x%d.rdt", f.stage + 1, f.stage + 1, f.room, f.variant);
    RDT* rdt = (RDT*)s_arena;
    const size_t bytes = LoadFile(path, rdt, 1);
    if (bytes == (size_t)-1 || bytes < sizeof(RDT) || bytes > kArenaBytes / 2) {
        dbg_printf("[cluster] %s could not be loaded (%u bytes)\n", path, (unsigned)bytes);
        return false;
    }
    f.rdtBytes = bytes;
    ResolveRdt(rdt);
    // Its init script would run here without the player: "Jill has been
    // upstairs" was recorded from the hall below, and the next entry put two
    // Barrys into one slot.
    if (ScdStoryPending((unsigned short*)rdt->initialization_scd)) {
        dbg_printf("[cluster] %u:%02X has a scene waiting: entered by its own load\n", f.stage + 1, f.room);
        return false;
    }
    // this room's state, built from nothing
    g_RdtPointer = rdt;
    g_stageId = (unsigned char)f.stage; g_roomId = (unsigned char)f.room;
    g_loadDataDestPointer = rdt->vab_sound_file;   // room_set: records and models after the sound file
    Room_SetupCollisionCallbacks();                 // its boundary groups: counts become pointers
    ModernLayout_OnRoomLoaded();
    room_action_table_reset();
    g_RoomInitScd = rdt->initialization_scd; g_RoomScdOpcodes = rdt->scd_opcodes; g_RoomEventScripts = rdt->scd_opcodes2;
    memset(g_ScdEventTable, 0, sizeof(g_ScdEventTable));
    memset(g_omodel_table, 0, sizeof(g_omodel_table)); memset(g_item_model_table, 0, sizeof(g_item_model_table));
    for (int i = 0; i < (int)rdt->omodel_slot_count && i < 14; ++i) {
        g_omodel_table[i] = g_loadDataDestPointer;
        *(unsigned char*)g_loadDataDestPointer = 0;
        g_loadDataDestPointer = (char*)g_loadDataDestPointer + 0xa4;
    }
    for (int i = 0; i < (int)rdt->item_count && i < 8; ++i) {
        g_item_model_table[i] = g_loadDataDestPointer;
        *(unsigned char*)g_loadDataDestPointer = 0;
        g_loadDataDestPointer = (char*)g_loadDataDestPointer + 0xa4;
    }
    g_omodelCount = 0; g_ItemModelCount = 0;
    g_scdEnemyBase = f.enemyBase;
    g_CurrentRdtDataTypePtr = rdt->cam_switch_zones; g_roomCameraId = 0;
    // the init script: doors, zones, items, objects and enemies only
    g_scdQuiet = true;
    g_message_flags |= 0x80;
    run_command_functions((unsigned short*)g_RoomInitScd);
    g_message_flags &= ~0x80;
    g_scdQuiet = false;
    f.enemyCount = g_enemy_count - savedEnemyCount;
    LoadEnemyModels(f.enemyBase, RangeLimit(f.enemyBase));
    Capture(f.context);
    const size_t used = (size_t)((char*)g_loadDataDestPointer - (char*)s_arena);
    // back to the player's room
    Install(saved);
    g_LastEnemyModelId = savedLastModel;
    // its enemies into the player's frame
    MoveRange(f.enemyBase, RangeLimit(f.enemyBase), f.frame.Back());
    dbg_printf("[cluster] loaded stage=%u room=%02X: %d enemies in slots %d.., %u KB of %u used\n",
               f.stage + 1, f.room, g_enemy_count - savedEnemyCount, f.enemyBase, (unsigned)(used / 1024), (unsigned)(kArenaBytes / 1024));
    return true;
}

void Dissolve(void)
{
    for (int s = 0; s < 2; ++s) s_slots[s].used = false;
    s_active = false; s_player = -1; s_entityIndex = -1;
    g_scdEnemyBase = 0;
}

} // namespace

bool RoomCluster_Active(void) { return s_active; }

void RoomCluster_OnRoomSet(void)
{
    Dissolve();
    if (!ModernCamera_Enabled()) return;
    ModernStairs_EnsureLoaded();
    if (ModernStairs_DestinationCount() <= 0) return;
    unsigned int stage = 0, room = 0, variant = 0; StairFrame frame;
    if (!ModernStairs_Destination(0, &stage, &room, &variant, &frame) || stage < 1 || stage > 7) return;
    RoomSlot& p = s_slots[0];
    p.used = true; p.player = true; p.stage = g_stageId; p.room = g_roomId;
    p.variant = (g_main_state_flags & MSF_CHAR_VARIANT) ? 1u : 0u; p.frame = StairFrame(); p.enemyBase = 0; p.rdtBytes = 0;
    p.enemyCount = g_enemy_count;
    Capture(p.context);
    RoomSlot& f = s_slots[1];
    f.used = true; f.player = false; f.stage = stage - 1; f.room = room; f.variant = variant;
    f.frame = frame; f.enemyBase = kForeignBase;
    if (!LoadForeign(f)) { Dissolve(); return; }
    s_active = true; s_player = 0;
    s_holder = -1;
    for (int i = 0; i < 30; ++i) { memset(&s_rides[i], 0, sizeof(s_rides[i])); s_rides[i].floor = SlotOfEntity(i); }
    dbg_printf("[cluster] formed: %u:%02X (player) + %u:%02X at %+d%s\n", p.stage + 1, p.room, f.stage + 1, f.room, f.frame.y, f.frame.Turned() ? ", turned" : "");
}

void RoomCluster_BeforeDoor(void)
{
    if (!s_active) return;
    Context saved;
    Capture(saved);
    // spawns since formation went to the player's room
    int foreign = 0;
    for (int s = 0; s < 2; ++s) if (s_slots[s].used && !s_slots[s].player) foreign += s_slots[s].enemyCount;
    s_slots[s_player].enemyCount = g_enemy_count - foreign;
    for (int s = 0; s < 2; ++s) {
        RoomSlot& r = s_slots[s];
        if (!r.used) continue;
        MoveRange(r.enemyBase, RangeLimit(r.enemyBase), Into(s));   // into its own frame
        // One that is away on the other floor is remembered where it left its own.
        for (int i = r.enemyBase; i < 30 && i < r.enemyBase + RangeLimit(r.enemyBase); ++i) {
            const Ride& ride = s_rides[i];
            if (!(g_EnemiesList[i].status_flags & 1) || (!ride.aboard && ride.floor == s)) continue;
            int* t = g_EnemiesList[i].scaMatrixData.localMatrix.t;
            for (int k = 0; k < 3; ++k) t[k] = ride.home[k];
        }
        g_RdtPointer = r.context.rdt; g_stageId = (unsigned char)r.stage; g_roomId = (unsigned char)r.room;
        BuildEnemySnapRange(r.enemyBase, r.enemyCount);
        Install(saved);
    }
    for (int i = 0; i < 30; i++) g_EnemiesList[i].status_flags = 0;
    g_enemy_count = 0;
    dbg_printf("[cluster] dissolved at a door: both rooms' enemies remembered\n");
    Dissolve();
}

bool RoomCluster_SwitchPlayer(unsigned int stage, unsigned int room, unsigned int variant)
{
    if (!s_active || stage < 1) return false;
    int q = -1;
    for (int s = 0; s < 2; ++s)
        if (s_slots[s].used && !s_slots[s].player && s_slots[s].stage == stage - 1 && s_slots[s].room == room && s_slots[s].variant == variant) q = s;
    if (q < 0) return false;
    if (ScdStoryPending((unsigned short*)s_slots[q].context.initScd)) {
        dbg_printf("[cluster] %u:%02X now has a scene waiting: not crossed in place\n", stage, room);
        return false;
    }
    RoomSlot& p = s_slots[s_player];
    RoomSlot& n = s_slots[q];
    const StairFrame frame = Into(q);
    MoveRange(0, 30, frame);
    for (Ride& ride : s_rides) ride.y += frame.y;
    MovePlayer(frame);
    ModernFx::MoveWorld(frame);   // blood, casings, fire and pending pools follow the frame
    Capture(p.context); p.player = false;
    g_AttractMode_RoomCameraId = (unsigned char)p.room;
    Install(n.context); n.player = true; s_player = q;
    // what room_set would do for a fresh entry, minus the loading
    if (p.stage != n.stage) {
        g_StageDataPtr = (void*)g_StageVoiceOffsetTable[get_stage_id()];
        g_RoomBgmStatePtr = &g_roomBgmState[get_stage_id() * 32];
    }
    room_set_visited_flag(g_stageId, g_roomId);
    Room3D_PreserveStairTextures(true);
    RoomObjectMesh_BeginLoad();
    if (n.rdtBytes) RoomObjectMesh_RegisterRaw(n.context.rdt, n.rdtBytes, (unsigned)g_stageId, (unsigned)room_file_stage(), (unsigned)g_roomId, n.variant);
    for (int i = 0; i < (int)n.context.rdt->omodel_slot_count && i < 14; ++i)
        if (g_omodel_table[i]) RoomObjectMesh_BindRecord((unsigned)i, g_omodel_table[i]);
    Room_LoadEnemySoundBanks();
    load_room_bg();
    load_room_bg_masks();
    g_roomCameraId = 0;
    g_CurrentRdtDataTypePtr = n.context.rdt->cam_switch_zones;
    check_camera_switch(1);
    update_room_bgm();
    dbg_printf("[cluster] player crossed into %u:%02X (shift %+d%s), enemies %d\n", n.stage + 1, n.room, frame.y, frame.Turned() ? ", turned" : "", g_enemy_count);
    return true;
}

// No enemy reaches a player on another floor, whatever its own attack code
// tests: the original AI measures on the flat plan, and each species has its
// own claw, bite, grab or sting. Its update runs, and what it did to the player
// is undone. Sight (check_line_of_sight) already keeps most from trying.
static bool s_playerGuarded = false;
static PlayerEntity s_playerGuard;

// The room whose floor a height belongs to.
static int NearestFloor(int y)
{
    int best = -1;
    for (int s = 0; s < 2; ++s)
        if (s_slots[s].used && (best < 0 || abs(y - FloorOf(s)) < abs(y - FloorOf(best)))) best = s;
    return best;
}

static int PlanDistance(const int a[3], const int b[3])
{
    return (int)hypotf((float)(a[0] - b[0]), (float)(a[2] - b[2]));
}

static void InstallFloor(int index, int s)
{
    s_entityRdt = g_RdtPointer; s_entityStage = g_stageId; s_entityRoom = g_roomId;
    s_entityIndex = index;
    if (s == s_player) return;
    const RoomSlot& f = s_slots[s];
    g_RdtPointer = f.context.rdt; g_stageId = (unsigned char)f.stage; g_roomId = (unsigned char)f.room;
}

// Decides, for one enemy, whether it is on the stairs and what it goes for.
static void PlanRide(int index, Ride& ride)
{
    Entity& e = g_EnemiesList[index];
    const int* t = e.scaMatrixData.localMatrix.t;
    const int player[3] = { g_playerEntity.scaMatrixData.localMatrix.t[0], g_playerEntity.scaMatrixData.localMatrix.t[1],
                            g_playerEntity.scaMatrixData.localMatrix.t[2] };
    const int home = SlotOfEntity(index);
    ModernStairs_EnsureLoaded();   // before the enemy's room is installed
    int feet[3] = { t[0], ride.aboard ? ride.y : t[1], t[2] };
    const int dy = player[1] - feet[1];
    const bool climbs = e.health >= 0 && g_playerEntity.health >= 0 && !ModernCamera_Cutscene() && Climbs(e);

    if (ride.interest > 0) --ride.interest;
    // Seen lately? On the flight it never forgets: it would stop half-way.
    if (climbs && dy < 800 && dy > -800 && PlanDistance(feet, player) < 9000 &&
        (ride.aboard || (e.status_flags & 0xE0) != 0)) ride.interest = kInterest;

    const bool level = abs(feet[1] - FloorOf(ride.floor)) <= 60;
    int stair;
    const bool corridor = ModernStairs_FloorAt(feet[0], feet[2], feet[1], kReach, &stair);
    if (!ride.aboard && (!climbs || ride.interest <= 0 || (dy < 150 && dy > -150))) return;

    int length = 0;
    const bool way = climbs && ModernStairs_Route(feet, player, corridor ? 700 : 0, s_ahead, &length);
    // Within reach on the same height it always deals with the player itself,
    // whatever the way's length: what an enemy on the way does to the player is
    // undone (RoomCluster_EndEntity), so one that changed its mind in the middle
    // of a bite never let go and the player stayed held for good.
    const bool beside = dy < 800 && dy > -800 && PlanDistance(feet, player) < 1800;
    const bool engage = !way || beside || (dy < 1200 && dy > -1200 && length < 2600);
    if (!ride.aboard) {
        if (!way) return;
        if (engage && !corridor) return;
        if (corridor) {
            ride.aboard = true;
            ride.y = stair;
            if (ride.floor == home) {
                for (int k = 0; k < 3; ++k) ride.home[k] = t[k];
                Into(home).Move(ride.home);
            }
            dbg_printf("[cluster] enemy %d takes the stairs at (%d,%d,%d)\n", index, t[0], t[1], t[2]);
        } else {
            // Not at the stairs yet: the way's first point is where it joins them.
            int first[3], unused;
            if (!ModernStairs_Route(feet, player, 1, first, &unused)) return;
            for (int reach = 500; reach <= 12000; reach += 500) {   // the join itself, not the straight line's start
                int y;
                if (!ModernStairs_Route(feet, player, reach, first, &unused)) return;
                if (ModernStairs_FloorAt(first[0], first[2], feet[1], kReach, &y)) break;
            }
            for (int k = 0; k < 3; ++k) s_ahead[k] = first[k];
        }
    }
    if (!engage) { s_onTheWay = true; s_wayLength = length; }
    if (!ride.aboard || !level || s_onTheWay) return;

    // On a room's floor again and nowhere to climb: back to its boundaries,
    // once they leave it a way to the player.
    // The foot of a flight can be a pocket the original room walls in.
    ride.floor = NearestFloor(feet[1]);
    const Entity saved = e;
    const StairFrame into = Into(ride.floor);
    InstallFloor(index, ride.floor);
    MoveEntity(&e, into);
    int goal[3] = { player[0], player[1], player[2] };
    into.Move(feet); into.Move(goal);
    ride.aboard = false;
    // Free where it stands, and for a few steps towards the player.
    int* at = e.scaMatrixData.localMatrix.t;
    const int reach = PlanDistance(at, goal);
    bool clear = true;
    for (int step = 0; clear && step <= (way ? 900 : 0) && (step == 0 || step < reach - 600); step += 300) {
        const int to[3] = { feet[0] + (reach ? (goal[0] - feet[0]) * step / reach : 0), at[1],
                            feet[2] + (reach ? (goal[2] - feet[2]) * step / reach : 0) };
        at[0] = to[0]; at[2] = to[2];
        e.position.x = (short)to[0]; e.position.z = (short)to[2];
        check_room_collision((VECTOR*)at, *(short*)(e.Sca_info + 10));
        clear = PlanDistance(at, to) < (way ? 60 : 200);
    }
    MoveJoints(e.jointsStructs, e.jointCount, into.Back());
    e = saved;
    g_RdtPointer = s_entityRdt; g_stageId = s_entityStage; g_roomId = s_entityRoom;
    s_entityIndex = -1;
    ride.aboard = !clear;
    if (clear) dbg_printf("[cluster] enemy %d is on floor %d at (%d,%d,%d)\n", index, ride.floor, t[0], t[1], t[2]);
}

void RoomCluster_BeginEntity(int index)
{
    s_entityIndex = -1;
    s_playerGuarded = false; s_onTheWay = false; s_resolved = false; s_playerFrame = StairFrame();
    if (!s_active) return;
    Entity& e = g_EnemiesList[index];
    Ride& ride = s_rides[index];
    s_heldBefore = g_playerEntity.isBeingAttackedFlag != 0;
    if (!s_heldBefore) s_holder = -1;
    // Whoever has hold of the player stays with them until it lets go, however
    // far the step they stand on: a release that is undone holds them for good.
    const bool holds = s_holder == index;
    if (e.id < NPC_ENTITIES_IDS && !holds) PlanRide(index, ride);

    int* t = e.scaMatrixData.localMatrix.t;
    int* p = g_playerEntity.scaMatrixData.localMatrix.t;
    // On another floor and not after the player: as if they were far away. The
    // original AI measures on the plan and would spit at the ceiling below them.
    const bool unaware = !holds && !ride.aboard && !s_onTheWay && Climbs(e) && RoomCluster_OtherFloor(t[1], p[1], 800);
    if (unaware || s_onTheWay || (!holds && e.id < NPC_ENTITIES_IDS && RoomCluster_OtherFloor(t[1], p[1]))) {
        s_playerGuard = g_playerEntity;
        s_playerGuarded = true;
    }
    if (ride.aboard) {
        ride.floor = NearestFloor(ride.y);
        s_entityFrame = StairFrame::Lift(-ride.y);     // the step under it is its floor
        s_playerFrame = StairFrame::Lift(-p[1]);       // and the player stands on the same
    } else {
        s_entityFrame = s_playerFrame = Into(ride.floor);
        if (s_onTheWay) s_entityFrame.Move(s_ahead);
    }
    if (!ride.aboard && ride.floor == s_player && !s_onTheWay && !unaware) return;
    // On the stairs it is in the player's coordinates: a turned room's
    // boundaries and paths would not fit them.
    InstallFloor(index, ride.aboard && Into(ride.floor).Turned() ? s_player : ride.floor);
    MoveEntity(&e, s_entityFrame);
    MovePlayer(s_playerFrame);
    s_fadesBefore = FadeSpr_Count();
    for (int k = 0; k < 3; ++k) s_before[k] = t[k];
    if (unaware) p[0] = t[0] > 16000 ? t[0] - 12000 : t[0] + 12000;
    if (s_onTheWay) {
        // Its target is a point far along the way: near enough to walk to, too
        // far to claw, pounce at or bite.
        const float x = (float)(s_ahead[0] - t[0]), z = (float)(s_ahead[2] - t[2]);
        float length = fabsf(x) + fabsf(z);
        const float reach = ride.aboard || length < 3500.0f ? 6500.0f : length;
        if (length < 1.0f) length = 1.0f;
        p[0] = (int)fmaxf(100.0f, t[0] + x * reach / length);
        p[1] = 0;
        p[2] = (int)fmaxf(100.0f, t[2] + z * reach / length);
        g_playerEntity.position.x = (short)p[0]; g_playerEntity.position.y = 0; g_playerEntity.position.z = (short)p[2];
        g_playerEntity.isBeingAttackedFlag = 0;
    }
}

static bool Updating(void)
{
    return s_entityIndex >= 0 && ENTITY == &g_EnemiesList[s_entityIndex];
}
bool RoomCluster_OnStairs(void) { return Updating() && s_rides[s_entityIndex].aboard; }
bool RoomCluster_EntityInstalled(void) { return s_entityIndex >= 0; }
bool RoomCluster_OnTheWay(void) { return Updating() && s_onTheWay; }
bool RoomCluster_PlayerAway(void) { return Updating() && s_playerGuarded && !s_onTheWay; }
bool RoomCluster_PlayerToOwnFrame(void)
{
    if (s_entityIndex < 0 || s_onTheWay || s_playerFrame.Same()) return false;
    MovePlayer(s_playerFrame.Back());
    return true;
}
void RoomCluster_PlayerFromOwnFrame(void) { MovePlayer(s_playerFrame); }

// Another enemy right ahead on the way: wait behind it, as a queue does.
static bool WayTaken(int index, float dx, float dz)
{
    const Ride& ride = s_rides[index];
    for (int i = 0; i < 30; ++i) {
        const Entity& o = g_EnemiesList[i];
        if (i == index || !(o.status_flags & 1) || o.health < 0 || !s_rides[i].aboard || abs(s_rides[i].y - ride.y) > 900) continue;
        const float x = (float)(o.scaMatrixData.localMatrix.t[0] - s_before[0]), z = (float)(o.scaMatrixData.localMatrix.t[2] - s_before[2]);
        const float distance = hypotf(x, z);
        if (distance < 900.0f && x * dx + z * dz > distance * 0.5f && (distance > 1.0f || i < index)) return true;
    }
    return false;
}

bool RoomCluster_ResolveMove(void)
{
    if (!RoomCluster_OnStairs()) return false;
    Ride& ride = s_rides[s_entityIndex];
    int* t = ENTITY->scaMatrixData.localMatrix.t;
    s_resolved = true;
    ENTITY->collisionFlags &= 0xf7;
    if (s_onTheWay) {
        // Its own stride, along the way.
        const float step = fminf((float)PlanDistance(t, s_before), 330.0f);
        const float x = (float)(s_ahead[0] - s_before[0]), z = (float)(s_ahead[2] - s_before[2]);
        const float length = hypotf(x, z);
        t[0] = s_before[0]; t[2] = s_before[2];
        if (length > 1.0f && step > 0.0f && !WayTaken(s_entityIndex, x / length, z / length)) {
            t[0] += (int)lroundf(x * fminf(step, length) / length);
            t[2] += (int)lroundf(z * fminf(step, length) / length);
        }
        if (length > 1.0f && ENTITY->state == 1) {
            const int turn = turn_toward_target((VECTOR*)g_playerEntity.scaMatrixData.localMatrix.t, 0x40);
            ENTITY->angle = (short)((ENTITY->angle + turn) & 0xFFF);
        }
    }
    int y;
    const int to[2] = { t[0], t[2] };
    const int tries[4][2] = { { to[0], to[1] }, { to[0], s_before[2] }, { s_before[0], to[1] }, { s_before[0], s_before[2] } };
    for (const auto& at : tries) {
        t[0] = at[0]; t[2] = at[1];
        if (!ModernStairs_FloorAt(t[0], t[2], ride.y, kReach, &y)) continue;
        ride.y = y;
        break;
    }
    ENTITY->position.x = (short)t[0]; ENTITY->position.z = (short)t[2];
    g_tempVar = (void*)(size_t)(unsigned int)PlanDistance(t, s_before);
    return true;
}

void RoomCluster_EndEntity(int index)
{
    if (s_entityIndex == index) {
        Entity& e = g_EnemiesList[index];
        Ride& ride = s_rides[index];
        ENTITY = &e;
        if (ride.aboard && !s_resolved) RoomCluster_ResolveMove();   // a state that skips collision
        const StairFrame back = ride.aboard ? StairFrame::Lift(ride.y) : s_entityFrame.Back();
        MoveEntity(&e, back);
        FadeSpr_Move(s_fadesBefore, back);
        MovePlayer(s_playerFrame.Back());
        g_RdtPointer = s_entityRdt; g_stageId = s_entityStage; g_roomId = s_entityRoom;
        s_entityIndex = -1;
    }
    if (s_playerGuarded) g_playerEntity = s_playerGuard;
    else if (s_active && !s_heldBefore && g_playerEntity.isBeingAttackedFlag != 0) s_holder = index;
    s_playerGuarded = false; s_onTheWay = false; s_playerFrame = StairFrame();
}

bool RoomCluster_OtherFloor(int entityY, int targetY, int limit)
{
    const int dy = targetY - entityY;
    return s_active && (dy > limit || dy < -limit);
}
