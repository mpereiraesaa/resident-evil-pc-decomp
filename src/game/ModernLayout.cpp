// Port addition: a Room3D room widened beyond its original walls (see
// ModernLayout.h). The RDT on disk is untouched; the stretch is applied to the
// loaded copy's collision and to copies of the door/action records, so saves,
// and scripts keep the original data. A reading's [[action_zone]] (`zone`
// lines) also redraws one action slot's zone on that copy, for a door whose
// art is wider than its original zone (tests/modern_layout_zone_test.cpp).
// Explicit modern_only rules use a separate zone_modern directive and only
// select configured modern world mode; legacy layout behavior is unchanged.
#include "../Globals.h"
#include "../DebugPrint.h"
#include "../platform/platform.h"
#include "../system/AssetPath.h"
#include "Types.h"
#include "ModernLayout.h"
#include "RoomSpace.h"
#include <string>
#include <cstdint>
#include "dc/ArrangeStages.h"
#include <cstdio>
#include <cstring>
// Port-only stable configuration query, also used during room loading.
extern bool ModernCamera_Enabled(void);
extern int g_scdEnemyBase;   // RoomCluster.cpp: 0, or the foreign room's first enemy slot
namespace {
const int kMaxRules = 4;
const int kMaxZones = 8;
struct Layout {
    int key;                     // (file stage << 16) | (room << 8) | variant, -1 = none read
    int count;
    int at[kMaxRules];           // threshold X
    int delta[kMaxRules];        // > 0: x >= at moves +delta; < 0: x <= at moves -|delta|
    int bands;                   // shift_x: lo < x < hi moves by delta (a colonnade drawn in)
    int lo[kMaxRules], hi[kMaxRules], shift[kMaxRules];
    int zones;                   // zone: an action slot's zone redrawn (x, z, width, depth)
    int slot[kMaxZones], zone[kMaxZones][4];
    int modernZones;              // zone_modern: configured modern world mode only
    int modernSlot[kMaxZones], modernZone[kMaxZones][4];
    int cuts;                    // cut CAMERA X Z W D: modern world mode's own switch areas
    int cutCamera[kMaxZones], cut[kMaxZones][4];
    int shots;                   // shot CAMERA FX FY FZ TX TY TZ: a scripted close-up's own framing
    int shotCamera[kMaxZones], shot[kMaxZones][6];
};
// The current room's layout and the last destination looked up (doors into a
// widened room are set one room before it loads).
Layout s_current = {-1, 0, {0}, {0}, 0, {0}, {0}, {0}};
Layout s_destination = {-1, 0, {0}, {0}, 0, {0}, {0}, {0}};
// Stretched copies of the action records, one per room action slot. A stair
// cluster (RoomCluster.cpp) keeps two rooms loaded: each writes its own bank,
// or the hall upstairs would replace the doors of the hall the player is in.
unsigned char s_records[2][24][32];

// Strict new directive: bounded decimal fields and no extra tokens. Keep the
// legacy directives/parser unchanged, including their established behavior.
bool ModernZone(const char* line,int& slot,int (&zone)[4]) {
    const char* p=line+11; // "zone_modern"
    int values[5]={};
    for(int i=0;i<5;++i){
        if(*p!=' '&&*p!='\t')return false;
        while(*p==' '||*p=='\t')++p;
        if(*p<'0'||*p>'9')return false;
        unsigned value=0;
        while(*p>='0'&&*p<='9'){
            const unsigned digit=(unsigned)(*p++-'0');
            if(value>(32767u-digit)/10u)return false;
            value=value*10u+digit;
        }
        values[i]=(int)value;
    }
    while(*p==' '||*p=='\t'||*p=='\r'||*p=='\n')++p;
    if(*p || values[0]>=24 || values[3]<1 || values[4]<1 ||
       values[1]+values[3]>32767 || values[2]+values[4]>32767)return false;
    slot=values[0];for(int i=0;i<4;++i)zone[i]=values[i+1];return true;
}

// The room is as wide as its mesh whichever camera looks at it: a layout
// that followed the camera mode would move walls under the player's feet.
void Read(Layout* layout, unsigned int stage, unsigned int room, unsigned int variant) {
    const int key = (int)((stage << 16) | (room << 8) | variant);
    if (layout->key == key) return;
    layout->key = key;
    layout->count = 0;
    layout->bands = 0;
    layout->zones = 0;
    layout->modernZones = 0;
    layout->cuts = 0;
    layout->shots = 0;
    char relative[128], resolved[520], normalized[520];
    snprintf(relative, sizeof(relative), GAME_DATA_ROOT "Stage%X/room%X%02X%u.layout",
             stage + 1, stage + 1, room, variant);
    const char* path = ResolveAssetRoot(relative, resolved, sizeof(resolved));
    path = plat_normalize_path(path, normalized, sizeof(normalized));
    FILE* f = fopen(path, "r");
    if (!f) return;
    char line[256];
    unsigned int version = 0;
    if (!fgets(line, sizeof(line), f) || sscanf(line, "RE1LAYOUT %u", &version) != 1 || version != 1) {
        fclose(f);
        return;
    }
    while (fgets(line, sizeof(line), f)) {
        int at = 0, delta = 0, lo = 0, hi = 0;
        int slot = 0, x = 0, z = 0, w = 0, d = 0;
        if (!strncmp(line,"zone_modern",11)) {
            // A truncated line must never validate a prefix of a new rule.
            // Consume its remainder only for this new directive; legacy line
            // handling is preserved byte/behavior for existing sidecars.
            if(!strchr(line,'\n')&&!feof(f)){
                int next=fgetc(f);
                if(next!=EOF){while(next!=EOF&&next!='\n')next=fgetc(f);continue;}
                if(ferror(f))continue;
            }
            int rectangle[4];
            if(layout->modernZones>=kMaxZones || !ModernZone(line,slot,rectangle))continue;
            bool duplicate=false;
            for(int i=0;i<layout->modernZones;++i)if(layout->modernSlot[i]==slot)duplicate=true;
            if(duplicate)continue; // first valid scoped rule wins; authoring rejects duplicates
            const int index=layout->modernZones++;
            layout->modernSlot[index]=slot;
            for(int i=0;i<4;++i)layout->modernZone[index][i]=rectangle[i];
            continue;
        }
        int v[6];
        if (sscanf(line, "shot %d %d %d %d %d %d %d", &slot, &v[0], &v[1], &v[2], &v[3], &v[4], &v[5]) == 7) {
            if (layout->shots < kMaxZones && slot >= 0 && slot < 32) {
                layout->shotCamera[layout->shots] = slot;
                for (int i = 0; i < 6; ++i) layout->shot[layout->shots][i] = v[i];
                ++layout->shots;
            }
            continue;
        }
        if (sscanf(line, "cut %d %d %d %d %d", &slot, &x, &z, &w, &d) == 5) {
            if (layout->cuts < kMaxZones && slot >= 0 && slot < 32 && x >= 0 && z >= 0 && w > 0 && d > 0) {
                const int index = layout->cuts++;
                layout->cutCamera[index] = slot;
                layout->cut[index][0] = x; layout->cut[index][1] = z;
                layout->cut[index][2] = w; layout->cut[index][3] = d;
            }
            continue;
        }
        if (sscanf(line, "zone %d %d %d %d %d", &slot, &x, &z, &w, &d) == 5 && layout->zones < kMaxZones &&
                slot >= 0 && slot < 24 && x >= 0 && z >= 0 && w > 0 && d > 0 && x + w <= 32767 && z + d <= 32767) {
            layout->slot[layout->zones] = slot;
            layout->zone[layout->zones][0] = x;
            layout->zone[layout->zones][1] = z;
            layout->zone[layout->zones][2] = w;
            layout->zone[layout->zones][3] = d;
            layout->zones++;
            continue;
        }
        if (sscanf(line, "shift_x %d %d %d", &lo, &hi, &delta) == 3 && layout->bands < kMaxRules &&
                lo >= 0 && hi > lo && hi < 65536 && delta > -16384 && delta < 16384) {
            layout->lo[layout->bands] = lo;
            layout->hi[layout->bands] = hi;
            layout->shift[layout->bands] = delta;
            layout->bands++;
            continue;
        }
        if (layout->count >= kMaxRules) continue;
        if (sscanf(line, "stretch_x %d %d", &at, &delta) == 2 && delta != 0 &&
                at > 0 && at < 65536 && delta > -16384 && delta < 16384) {
            layout->at[layout->count] = at;
            layout->delta[layout->count] = delta;
            layout->count++;
        }
    }
    fclose(f);
    dbg_printf("[layout] Stage%X room %02X: %d stretch rule(s), %d shifted band(s), %d action zone(s)\n",
               stage + 1, room, layout->count, layout->bands, layout->zones);
    if(layout->modernZones)dbg_printf("[layout] %d modern-only action zone(s) available\n",layout->modernZones);
}

// The room's displacement field (RoomSpace.h): the room being set up, which in
// a stair cluster may be the one beside the player's. Two are kept so that
// crossing back and forth does not read files.
struct Space { int key; unsigned int used; RoomSpace::Field field; };
Space s_spaces[2] = { { -1, 0, {} }, { -1, 0, {} } };
unsigned int s_spaceClock = 0;

const RoomSpace::Field& ReadSpace(unsigned int stage, unsigned int room, unsigned int variant) {
    const int key = (int)((stage << 16) | (room << 8) | variant);
    for (Space& s : s_spaces) if (s.key == key) { s.used = ++s_spaceClock; return s.field; }
    Space& s = s_spaces[0].used <= s_spaces[1].used ? s_spaces[0] : s_spaces[1];
    s.key = key; s.used = ++s_spaceClock;
    char relative[128], resolved[520], normalized[520];
    snprintf(relative, sizeof(relative), GAME_DATA_ROOT "Stage%X/room%X%02X%u.space",
             stage + 1, stage + 1, ModernLayout_FileRoom(stage, room), variant);
    const char* path = ResolveAssetRoot(relative, resolved, sizeof(resolved));
    s.field.Read(plat_normalize_path(path, normalized, sizeof(normalized)));
    if (s.field.Loaded()) {
        // It describes the packed room beside it. Another mod's own version of
        // this room, found first, has its walls where they always were.
        char mesh[520];
        const std::string from = path;
        snprintf(relative + strlen(relative) - 6, 7, ".r1m");
        if (from.substr(0, from.size() - 6) + ".r1m" != ResolveAssetRoot(relative, mesh, sizeof(mesh)))
            s.field = RoomSpace::Field();
    }
    return s.field;
}

int Stretch(const Layout& layout, int x) {
    for (int i = 0; i < layout.bands; ++i)
        if (x > layout.lo[i] && x < layout.hi[i]) return x + layout.shift[i];
    for (int i = 0; i < layout.count; ++i) {
        if (layout.delta[i] > 0 && x >= layout.at[i]) return x + layout.delta[i];
        if (layout.delta[i] < 0 && x <= layout.at[i]) return x + layout.delta[i];
    }
    return x;
}

unsigned short Clamp16(int v) {
    return (unsigned short)(v < 0 ? 0 : (v > 65535 ? 65535 : v));
}

// A point the player can stand on: entity positions are signed 16-bit, so a
// zone or an arrival past x 32767 would wrap to the far side of the world.
unsigned short ClampPosition(int v) {
    return (unsigned short)(v < 0 ? 0 : (v > 32767 ? 32767 : v));
}

unsigned int Variant() {
    return (g_main_state_flags & MSF_CHAR_VARIANT) ? 1u : 0u;
}

// The collision records of a room before its walls moved, for the objects that
// are pushed about in it. Two rooms, as a stair cluster has two loaded.
struct Authored { const RDT_Boundary* first; unsigned int used; std::vector<RDT_Boundary> records, moved; };
Authored s_authored[2] = { { NULL, 0, {}, {} }, { NULL, 0, {}, {} } };
unsigned int s_authoredClock = 0;

Authored& KeepAuthored(const RDT_Boundary* first, const RDT_Boundary* last) {
    Authored& a = s_authored[0].first == first ? s_authored[0] : s_authored[1].first == first ? s_authored[1]
                : s_authored[0].used <= s_authored[1].used ? s_authored[0] : s_authored[1];
    a.first = first;
    a.used = ++s_authoredClock;
    a.records.assign(first, last);
    a.moved = a.records;
    return a;
}

// The loaded RDT's collision and walk zones follow the drawn walls.
void MoveWithWalls(const RoomSpace::Field& space) {
    RDT_BoundaryHeader* hdr = (RDT_BoundaryHeader*)g_RdtPointer->boundaries;
    Authored& kept = KeepAuthored(hdr->group[0], hdr->group[4]);
    if (!space.Loaded()) return;
    const int faces = RoomSpace::MoveBoundaries(space, hdr->group[0], hdr->group[4]);
    kept.moved.assign(hdr->group[0], hdr->group[4]);
    const int zones = RoomSpace::GrowWalkZones(space, g_RdtPointer->walk_zones);
    dbg_printf("[layout] proportions: %d collision record(s), %d walk zone(s) moved\n", faces, zones);
}
}  // namespace

int ModernLayout_StretchX(unsigned int fileStage, unsigned int room, unsigned int variant, int x)
{
    Read(&s_destination, fileStage, room, variant);
    return Stretch(s_destination, x);
}

void ModernLayout_OnRoomLoaded(void)
{
    Read(&s_current, room_file_stage(), g_roomId, Variant());
    if (g_RdtPointer == NULL) return;
    const RoomSpace::Field& space = ReadSpace(room_file_stage(), g_roomId, Variant());
    if (s_current.count == 0 && s_current.bands == 0) { MoveWithWalls(space); return; }
    // Every boundary record of all four quadrants (group[0]..group[4], the
    // pointers Room_SetupCollisionCallbacks just made): its X span stretched.
    RDT_BoundaryHeader* hdr = (RDT_BoundaryHeader*)g_RdtPointer->boundaries;
    int moved = 0;
    for (RDT_Boundary* b = hdr->group[0]; b < hdr->group[4]; ++b) {
        const unsigned short xMin = Clamp16(Stretch(s_current, b->xMin));
        const unsigned short xMax = Clamp16(Stretch(s_current, b->xMax));
        if (xMin != b->xMin || xMax != b->xMax) ++moved;
        b->xMin = xMin;
        b->xMax = xMax;
    }
    dbg_printf("[layout] stretched %d collision record(s)\n", moved);
    MoveWithWalls(space);
}

const RDT_Boundary* ModernLayout_AuthoredBoundary(const RDT_Boundary* record)
{
    for (const Authored& a : s_authored)
        if (a.first != NULL && record >= a.first && record < a.first + a.records.size())
            return &a.records[(size_t)(record - a.first)];
    return record;
}

void ModernLayout_BoundarySet(RDT_Boundary* record)
{
    for (Authored& a : s_authored) {
        if (a.first == NULL || record < a.first || record >= a.first + a.records.size()) continue;
        const size_t index = (size_t)(record - a.first);
        // Rooms set the same gate again every frame (the fountain, ROOM3050).
        if (memcmp(&a.records[index], record, sizeof(*record)) != 0) {
            a.records[index] = a.moved[index] = *record;
            const RoomSpace::Field& space = ReadSpace(room_file_stage(), g_roomId, Variant());
            if (space.Loaded()) {
                std::vector<RDT_Boundary> moved = a.records;
                RoomSpace::MoveBoundaries(space, moved.data(), moved.data() + moved.size());
                a.moved[index] = moved[index];
            }
        }
        *record = a.moved[index];
        return;
    }
}

void ModernLayout_SpaceAt(float x, float z, float* dx, float* dz)
{
    ReadSpace(room_file_stage(), g_roomId, Variant()).At(x, z, dx, dz);
}

void ModernLayout_Authored(int* x, int* z)
{
    float ox, oz;
    ReadSpace(room_file_stage(), g_roomId, Variant()).Back((float)*x, (float)*z, &ox, &oz);
    *x = (int)floorf(ox + 0.5f); *z = (int)floorf(oz + 0.5f);
}

void RoomObject_SpaceShift(const unsigned char* obj, bool omodel, float* dx, float* dz)
{
    *dx = *dz = 0;
    if (*(const int*)(obj + 100) != 0) return;              // parented
    if (omodel && (obj[0] & 0x22) == 0) return;             // solid and pushable
    ModernLayout_SpaceAt((float)*(const int*)(obj + 0x34), (float)*(const int*)(obj + 0x3c), dx, dz);
}

bool ModernLayout_Shot(int camera, float from[3], float to[3], int which)
{
    if (!ModernCamera_Enabled()) return false;
    Read(&s_current, room_file_stage(), g_roomId, Variant());
    for (int i = 0; i < s_current.shots; ++i) {
        if (s_current.shotCamera[i] != camera || which-- > 0) continue;
        for (int k = 0; k < 3; ++k) {
            from[k] = (float)s_current.shot[i][k];
            to[k] = (float)s_current.shot[i][k + 3];
        }
        return true;
    }
    return false;
}

int ModernLayout_CutCamera(int x, int z)
{
    if (!ModernCamera_Enabled()) return -1;
    Read(&s_current, room_file_stage(), g_roomId, Variant());
    for (int i = 0; i < s_current.cuts; ++i) {
        const int* r = s_current.cut[i];
        if (x >= r[0] && x < r[0] + r[2] && z >= r[1] && z < r[1] + r[3] &&
                g_RdtPointer != NULL && s_current.cutCamera[i] < (int)g_RdtPointer->cameras_count)
            return s_current.cutCamera[i];
    }
    return -1;
}

void ModernLayout_PatchAction(unsigned char* entry, int recordSize, bool door)
{
    if (entry == NULL || recordSize < 8 || recordSize > (int)sizeof(s_records[0][0])) return;
    const uintptr_t address=(uintptr_t)entry,base=(uintptr_t)g_RoomActionTable;
    if(address<base || address-base>=sizeof(g_RoomActionTable) || (address-base)%12u)return;
    const unsigned int slot = (unsigned int)(address-base) / 12u;
    if (slot >= sizeof(s_records[0]) / sizeof(s_records[0][0])) return;
    unsigned char* stored = s_records[g_scdEnemyBase != 0 ? 1 : 0][slot];
    const unsigned char* record = *(unsigned char**)(entry + 8);
    if (record == NULL) return;
    unsigned char copy[sizeof(s_records[0][0])];
    memcpy(copy, record, (size_t)recordSize);
    bool changed = false;
    Read(&s_current, room_file_stage(), g_roomId, Variant());
    // A zone the reading redraws (a door whose art is wider than its
    // original zone), in the original room's coordinates; the record's other
    // fields (lock, destination, type) stay as the RDT has them.
    for (int i = 0; i < s_current.zones; ++i) {
        if ((unsigned int)s_current.slot[i] != slot) continue;
        for (int k = 0; k < 4; ++k) *(unsigned short*)(copy + 2 * k) = (unsigned short)s_current.zone[i][k];
        changed = true;
    }
    // Stable configured mode is available during room loading/door rendering;
    // transient ModernCamera_Active would drop a rule while the view is paused.
    // Parse/cache both scopes regardless mode, and select only at patch time.
    if (s_current.modernZones && ModernCamera_Enabled()) {
        for(int i=0;i<s_current.modernZones;++i){
            if((unsigned)s_current.modernSlot[i]!=slot)continue;
            for(int k=0;k<4;++k)*(unsigned short*)(copy+2*k)=(unsigned short)s_current.modernZone[i][k];
            changed=true;
        }
    }
    // The zone (u16 x, z, width, depth): both X ends stretched, so a zone at a
    // moved wall reaches from where it was to where the wall is now.
    if (s_current.count || s_current.bands) {
        const int x0 = *(unsigned short*)(copy + 0);
        const int x1 = x0 + *(unsigned short*)(copy + 4);
        const int nx0 = Stretch(s_current, x0), nx1 = Stretch(s_current, x1);
        if (nx0 != x0 || nx1 != x1) {
            *(unsigned short*)(copy + 0) = ClampPosition(nx0);
            *(unsigned short*)(copy + 4) = (unsigned short)(ClampPosition(nx1) - ClampPosition(nx0));
            changed = true;
        }
    }
    // Real proportions: the zone reaches as far as the wall it belongs to moved.
    {
        const RoomSpace::Field& space = ReadSpace(room_file_stage(), g_roomId, Variant());
        unsigned short* zone = (unsigned short*)copy;
        if (space.Loaded() && zone[2] != 0 && zone[3] != 0) {
            const RoomSpace::Box g = RoomSpace::GrowZone(space, { (float)zone[0], (float)zone[1],
                (float)zone[0] + zone[2], (float)zone[1] + zone[3] });
            const unsigned short x0 = ClampPosition((int)g.x0), z0 = ClampPosition((int)g.z0);
            const unsigned short w = (unsigned short)(ClampPosition((int)g.x1) - x0), h = (unsigned short)(ClampPosition((int)g.z1) - z0);
            if (w >= zone[2] && h >= zone[3] && (x0 != zone[0] || z0 != zone[1] || w != zone[2] || h != zone[3])) {
                zone[0] = x0; zone[1] = z0; zone[2] = w; zone[3] = h;
                changed = true;
            }
        }
    }
    // A door into a widened room arrives where that room's layout moved it
    // (record+0x0D destination, +0x0E arrival X; see room_transition_load).
    if (door && recordSize >= 0x14) {
        const unsigned char dest = copy[0x0D];
        unsigned int stage = room_file_stage();
        if (dest >= 0x20) {
            stage = (unsigned int)((dest >> 5) - 1);
            if (Flg_ck((int)&g_ScenarioFlags, SCENARIO_FLAG_STAGE_VARIANT) != 0 && stage < 2) stage += 5;
        }
        const int x = *(unsigned short*)(copy + 0x0E);
        const int nx = ModernLayout_StretchX(stage, dest & 0x1f, Variant(), x);
        if (nx != x) {
            *(unsigned short*)(copy + 0x0E) = ClampPosition(nx);
            changed = true;
        }
    }
    if (!changed) return;
    memcpy(stored, copy, (size_t)recordSize);
    *(unsigned int*)(entry + 8) = (unsigned int)(size_t)stored;
    dbg_printf("[layout] action slot %u moved\n", slot);
}
