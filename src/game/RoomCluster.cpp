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
#include "entities/EntityCommon.h"   // NPC_ENTITIES_IDS
#include "dc/ArrangeStages.h"
#include "../system/AssetPath.h"
#include <cstring>
#include <cstdio>
#include <cmath>

extern void room_action_table_reset(void);
extern void Room_SetupCollisionCallbacks(void);
extern void ModernLayout_OnRoomLoaded(void);
extern void run_command_functions(unsigned short* scd_opcodes);
extern void LoadEntityEMD(Entity* em, unsigned char entity_id);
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
extern void ModernStairs_EnsureLoaded(void);
extern int  ModernStairs_DestinationCount(void);
extern bool ModernStairs_Destination(int index, unsigned int* stage, unsigned int* room, unsigned int* variant, float* dy);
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
    int offset;                          // this room's frame = origin room's frame + offset
    Context context;
    int enemyBase;
    int enemyCount;       // entries its scripts spawned (contiguous from enemyBase, as the original's list is)
    size_t rdtBytes;
};
RoomSlot s_slots[2];
bool s_active = false;
int s_player = -1;
// around a foreign entity's update
int s_entityIndex = -1, s_entityDelta = 0;
RDT* s_entityRdt = NULL; unsigned char s_entityStage = 0, s_entityRoom = 0;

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

void ShiftEntity(Entity* e, int dy)
{
    e->scaMatrixData.localMatrix.t[1] += dy;
    e->position.y = (short)(e->position.y + dy);
}
void ShiftPlayer(int dy)
{
    g_playerEntity.scaMatrixData.localMatrix.t[1] += dy;
    g_playerEntity.position.y = (short)(g_playerEntity.position.y + dy);
    g_playerEntity.posY = (unsigned short)(short)((short)g_playerEntity.posY + dy);
}
void ShiftRange(int first, int limit, int dy)
{
    for (int i = first; i < 30 && i < first + limit; ++i)
        if (g_EnemiesList[i].status_flags & 1) ShiftEntity(&g_EnemiesList[i], dy);
}
int RangeLimit(int base) { return base == 0 ? kForeignBase : 30 - base; }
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
    ShiftRange(f.enemyBase, RangeLimit(f.enemyBase), -f.offset);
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
    unsigned int stage = 0, room = 0, variant = 0; float dy = 0.0f;
    if (!ModernStairs_Destination(0, &stage, &room, &variant, &dy) || stage < 1 || stage > 7) return;
    RoomSlot& p = s_slots[0];
    p.used = true; p.player = true; p.stage = g_stageId; p.room = g_roomId;
    p.variant = (g_main_state_flags & MSF_CHAR_VARIANT) ? 1u : 0u; p.offset = 0; p.enemyBase = 0; p.rdtBytes = 0;
    p.enemyCount = g_enemy_count;
    Capture(p.context);
    RoomSlot& f = s_slots[1];
    f.used = true; f.player = false; f.stage = stage - 1; f.room = room; f.variant = variant;
    f.offset = (int)lroundf(dy); f.enemyBase = kForeignBase;
    if (!LoadForeign(f)) { Dissolve(); return; }
    s_active = true; s_player = 0;
    dbg_printf("[cluster] formed: %u:%02X (player) + %u:%02X at %+d\n", p.stage + 1, p.room, f.stage + 1, f.room, f.offset);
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
        const int shift = r.offset - s_slots[s_player].offset;   // into its own frame
        ShiftRange(r.enemyBase, RangeLimit(r.enemyBase), shift);
        g_RdtPointer = r.context.rdt; g_stageId = (unsigned char)r.stage; g_roomId = (unsigned char)r.room;
        BuildEnemySnapRange(r.enemyBase, r.enemyCount);
        Install(saved);
    }
    for (int i = 0; i < 30; i++) g_EnemiesList[i].status_flags = 0;
    g_enemy_count = 0;
    dbg_printf("[cluster] dissolved at a door: both rooms' enemies remembered\n");
    Dissolve();
}

bool RoomCluster_SwitchPlayer(unsigned int stage, unsigned int room, unsigned int variant, float dy)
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
    const int shift = (int)lroundf(dy);
    for (int i = 0; i < 30; ++i) if (g_EnemiesList[i].status_flags & 1) ShiftEntity(&g_EnemiesList[i], shift);
    ShiftPlayer(shift);
    ModernFx::ShiftWorld((float)shift);   // blood, casings, fire and pending pools follow the frame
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
    dbg_printf("[cluster] player crossed into %u:%02X (shift %+d), enemies %d\n", n.stage + 1, n.room, shift, g_enemy_count);
    return true;
}

// No enemy reaches a player on another floor, whatever its own attack code
// tests: the original AI measures on the flat plan, and each species has its
// own claw, bite, grab or sting. Its update runs, and what it did to the player
// is undone. Sight (check_line_of_sight) already keeps most from trying.
static bool s_playerGuarded = false;
static PlayerEntity s_playerGuard;

void RoomCluster_BeginEntity(int index)
{
    s_entityIndex = -1;
    s_playerGuarded = false;
    if (!s_active) return;
    const Entity& e = g_EnemiesList[index];
    if (e.id < NPC_ENTITIES_IDS &&
        RoomCluster_OtherFloor(e.scaMatrixData.localMatrix.t[1], g_playerEntity.scaMatrixData.localMatrix.t[1])) {
        s_playerGuard = g_playerEntity;
        s_playerGuarded = true;
    }
    const int s = SlotOfEntity(index);
    if (s < 0 || s_slots[s].player) return;
    const RoomSlot& f = s_slots[s];
    s_entityRdt = g_RdtPointer; s_entityStage = g_stageId; s_entityRoom = g_roomId;
    g_RdtPointer = f.context.rdt; g_stageId = (unsigned char)f.stage; g_roomId = (unsigned char)f.room;
    s_entityDelta = f.offset - s_slots[s_player].offset;
    ShiftEntity(&g_EnemiesList[index], s_entityDelta);
    ShiftPlayer(s_entityDelta);
    s_entityIndex = index;
}

static void EndForeignEntity(int index)
{
    if (s_entityIndex != index) return;
    ShiftEntity(&g_EnemiesList[index], -s_entityDelta);
    ShiftPlayer(-s_entityDelta);
    g_RdtPointer = s_entityRdt; g_stageId = s_entityStage; g_roomId = s_entityRoom;
    s_entityIndex = -1;
}

void RoomCluster_EndEntity(int index)
{
    EndForeignEntity(index);
    if (s_playerGuarded) g_playerEntity = s_playerGuard;
    s_playerGuarded = false;
}

bool RoomCluster_OtherFloor(int entityY, int targetY, int limit)
{
    const int dy = targetY - entityY;
    return s_active && (dy > limit || dy < -limit);
}
