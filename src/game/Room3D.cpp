// Room3D.cpp - opt-in static room blockout renderer.
//
// The first slice deliberately accepts a small OBJ/MTL subset: room-space
// positions, UVs, diffuse PNGs, and polygon faces. Geometry is supplied by an
// asset mod at Stage1/room1180.obj; the original RDT, scripts, camera cuts,
// collision, and PAKs remain authoritative.
#include "ModernLayout.h"
#include "../Globals.h"
#include "../DebugPrint.h"
#include "../platform/platform.h"
#include "../system/AssetPath.h"
#include "../system/PngImage.h"
#include "../system/TextureCache.h"
#include "../system/TextureStreamWorker.h"
#include "../marni/MarniDX.h"
#include "../marni/ModernLightingBake.h"
#include "../marni/MarniSystem.h"
#include "../third_party/lz4/lz4.h"
#include <sys/stat.h>
#include "SpriteRenderer.h"
#include "TmdRenderer.h"
#include "dc/ArrangeStages.h"
#include <chrono>
#include <charconv>
#include <algorithm>
#include <array>
#include <cstddef>
#include <cmath>
#include <cstdio>
#include <cstdlib>
#include <cstring>
#include <map>
#include <string>
#include <vector>
#include <atomic>
#include <memory>
#include <mutex>
#include <thread>

#include "ModernCameraView.h"
bool ModernCamera_Active(void);                         // ModernCamera.cpp
bool RoomCluster_EntityInstalled(void);                 // RoomCluster.cpp
bool ModernCamera_Enabled(void);                        // ModernCamera.cpp: world presentation, including scripted shots
float ModernCamera_WallClipDepth(void);                 // ModernCamera.cpp

namespace {

const size_t kMaxObjBytes = 64 * 1024 * 1024;   // split, projected meshes of the big halls run past 16 MiB
const size_t kMaxMtlBytes = 1024 * 1024;
const size_t kMaxPngBytes = 64 * 1024 * 1024;   // 4096 x 4096 generated material textures (build/texgen)
const size_t kMaxTexturePixels = 4096 * 4096;
const size_t kMaxVertices = 600000;    // three to a triangle: the greenhouse ivy alone has 81,000
const size_t kMaxTexcoords = 600000;
const size_t kMaxTriangles = 200000;
const size_t kMaxMaterials = 128;
const size_t kMaxMaterialName = 64;
const size_t kMaxMaterialPath = 256;
const int kTrianglesPerBatch = 1024;
const float kNearFloor = 1.0f;

struct Vertex {
    float x, y, z;
    float u, v;
    float r, g, b;
    float a;        // opacity (projected faces fading into their tile)
    float tu, tv;   // tile UVs under a fading projected face
    float density;  // texels of art per room unit (detail grain strength)
    float du, dv;   // detail grain UVs
};

struct Triangle {
    Vertex v[3];
    int material;
    unsigned int object; // Port-only authored OBJ object/group identity for alpha sorting.
    unsigned int hiddenCameras;
    bool shell;   // wall/floor/ceiling/door/gallery/stair geometry (camera collision)
    bool walkSurface; // Port-only support category; upward normal checked at query time.
    signed char projection;   // original camera whose background paints it, or -1
    signed char patch;        // else the tile of the room's art it repeats, or -1
    signed char detail;       // detail grain class over magnified art, or -1
};

struct CameraVisibility {
    std::string group;
    unsigned int hiddenCameras;
};

struct Material {
    char name[kMaxMaterialName];
    char diffuseMap[kMaxMaterialPath];
    float r, g, b;
    float opacity; // Port-only MTL dissolve; absent d preserves opaque rendering.
    MarniHandle texture;
    MarniSampler sampler;   // "re1_sampler linear|linear_wrap" (default point)
    float surface[4]; // roughness, metallic, height-bump, emission (modern only)
    bool hasDiffuseColor;
    bool used;
};

struct TextToken {
    const char* data;
    size_t size;
};

struct MaterialTint {
    std::string material;
    float r, g, b;
};

// "patch <index> <material> <camera> <side> <origin xyz> <a xyz> <b xyz>
// <r g b>": a square of the room's art (origin, origin->a, origin->b in room
// space, `side` units across) that unprojected faces repeat, and the colour
// scale of their vertex colours. "tiles" gives each face's patch.
struct MaterialPatch {
    int index;
    std::string material;
    int camera;
    float side;
    float origin[3], a[3], b[3];
    float tint[3];
};

struct RoomCameraBasis {
    float from[3];
    float right[3];
    float down[3];
    float forward[3];
};

std::vector<Triangle> s_triangles;
std::vector<Material> s_materials;
// Port-only: the footprint of every drawn door leaf (builder group door_N),
// so a door's trigger can cover the whole leaf the player sees.
struct DoorBox { int index; float min[3], max[3]; };
std::vector<DoorBox> s_doorBoxes;
bool s_loadAttempted = false;
bool s_loaded = false;
unsigned int s_meshFingerprint = 0; // Port-only navigation/geometry revision binding.
int s_loadedFileStage = -1;
int s_loadedRoomId = -1;
int s_loadedVariant = -1;
// Cameras whose original pre-rendered background is kept (cutscene and
// aerial views placed outside the room); set by "backdrop N" lines.
unsigned int s_backdropCameras = 0;
// Per-camera brightness for rooms whose originals have a lights-off camera
// set over the same geometry ("shade N F" lines); 1 leaves the bake alone.
float s_cameraShade[32];
unsigned int s_shadedCameras = 0;
// Room object models (RDT omodels) the mesh models itself ("hideomodel N"):
// the save room's item box lid, drawn by the game as a low-poly tray that
// pokes through the mesh's own lidded box.
unsigned int s_hiddenObjectModels = 0;
// A surface with two heights ("level MATERIAL DY BIT" in the .cameras
// sidecar): it sinks by DY from its built place, gliding, once scenario flag
// BIT is set, and rises again when the flag clears (the reservoir's water, which the
// original draws as a different flat model for every fixed camera).
struct SurfaceLevel { char material[64]; float drop; int bit; };
struct LiveLevel { int material; float drop, offset; int bit; };
// BIT also names the other flag bank (+128, g_ScenarioFlags2) and the other
// sense (+256: down until the flag is set, the floor of ROOM3070's turning tunnel).
// With +512 it goes at once, and a moving thing of the room decides where the
// script's own flag comes too late for a free camera: 1 down, 0 up, -1 ask the
// flag.
int RoomLevelCue()
{
    if (g_stageId == STAGE_LABORATORY && g_roomId == 0x0A) {
        // ROOM50A0's picture: its runes read as words under the blue light
        // (the script shows close-up 7 instead of 3 on this same bit).
        return Flg_ck((int)g_SysFlags, 25) != 0;
    }
    if (g_stageId != STAGE_COURTYARD || g_RdtPointer == NULL) return -1;
    const auto object = [](int i) {
        return i < g_RdtPointer->omodel_slot_count ? (const unsigned char*)g_omodel_table[i] : NULL;
    };
    if (g_roomId == 0x0B) {
        // ROOM30B0's end wall: gone once the stone has rolled through it (the
        // flag waits for the stone to stop, far behind the wall).
        const unsigned char* stone = object(0);
        return stone != NULL && (stone[0] & 1) && *(const int*)(stone + 0x34) >= 23000 ? 1 : -1;
    }
    if (g_roomId == 0x0F) {
        // ROOM30F0's walk through the turning drum: there while the drum
        // stands still and its blocking object 6 is intangible.
        const unsigned char* drum = object(1);
        const unsigned char* block = object(6);
        if (drum == NULL || block == NULL) return -1;
        const int turn = *(const short*)(drum + 0x72) & 1023;
        return (block[0] & 2) != 0 && turn == 0 ? 0 : 1;
    }
    return -1;
}
bool LevelDown(int bit)
{
    if ((bit & 512) != 0) {
        const int cue = RoomLevelCue();
        if (cue >= 0) return cue != 0;
    }
    const bool set = Flg_ck((int)((bit & 128) ? g_ScenarioFlags2 : g_ScenarioFlags), (unsigned int)(bit & 127)) != 0;
    return set != ((bit & 256) != 0);
}
std::vector<LiveLevel> s_levels;
std::chrono::steady_clock::time_point s_levelClock;
// Per-camera offset of the camera its background was rendered from ("artcam
// C dx dy dz" in the .cameras sidecar): a few rooms' art was drawn from a
// camera that is not quite the RDT's (ROOM2030's from 3000 units lower), so
// the projection paints through the moved camera. The fixed view itself is
// untouched.
float s_artOffset[32][3];
float s_activeShade = 1.0f;
// Original backgrounds projected onto the mesh (roomSRRV.proj sidecar, see
// tools/room3d_projection.py). Loaded through the normal asset resolution, so
// an HD pack's Stage1/RCxxxx.webp replaces the 320x240 PAK automatically.
MarniHandle s_projectionTextures[32];
unsigned int s_deferredProjectionCameras=0;
bool s_hasProjection = false;
// Seamless tiles of the room's own art for the faces no camera saw ("patch"
// lines), box-mapped at 2 x side per mirrored repeat.
const int kMaxPatches = 62;
MarniHandle s_patchTextures[kMaxPatches];
float s_patchSide[kMaxPatches];
float s_patchDensity[kMaxPatches];   // tile texels per room unit
float s_backgroundScale[32];         // loaded background width / 320
// Per-camera colour gains ("gain C r g b" in the .proj): even out the
// originals' exposures where a surface is painted by several cameras.
float s_cameraGain[32][3];
// Detail grain multiplied over art that the camera magnifies (fine
// wood grain, fabric weave, plaster speckle, brushed metal), box-mapped at
// kDetailRepeat units per repeat; its strength follows the magnification.
enum { kDetailGeneric, kDetailWood, kDetailFabric, kDetailMetal, kDetailClasses };
MarniHandle s_detailTextures[kDetailClasses];
const float kDetailRepeat = 1200.0f;
float s_featherCenterX = 0.0f, s_featherScaleX = 1.0f;   // frame-edge blend (Room3D_Render)
// QA source view: every face in a flat colour naming what paints it -
// projected faces by camera (kSourceColours), tiles light grey, procedural
// materials dark grey.
bool s_sourceView = false;
const float kSourceColours[8][3] = {
    { 1.0f, 0.2f, 0.2f }, { 0.2f, 1.0f, 0.2f }, { 0.2f, 0.4f, 1.0f }, { 1.0f, 1.0f, 0.2f },
    { 1.0f, 0.2f, 1.0f }, { 0.2f, 1.0f, 1.0f }, { 1.0f, 0.6f, 0.1f }, { 0.6f, 0.3f, 1.0f },
};
// GPU copy of the room (MarniDX::DrawMesh): the triangles uploaded once per
// visit, and per view - fixed camera 0..31, kModernView for the free camera,
// kFixedNoSlot for a fixed camera past the 32 hide bits. Scripted shots in
// modern mode keep their camera's hides but use the same room materials as
// exploration, so they need separate cached draws from classic fixed views.
// Each view has an index buffer
// holding the passes Room3D_Render draws, built on first use.
const int kModernView = 32, kFixedNoSlot = 33;
const int kScriptedViewBase = 34, kScriptedNoSlot = 66, kMeshViews = 67;

// Port addition: camera ownership and room appearance are independent.
int MeshViewKey(bool roomMaterials, bool followCamera, unsigned int camera)
{
    if (roomMaterials && followCamera) return kModernView;
    if (roomMaterials) return camera < 32 ? kScriptedViewBase + (int)camera : kScriptedNoSlot;
    return camera < 32 ? (int)camera : kFixedNoSlot;
}
struct MeshView {
    struct TransparentDraw {
        MarniMeshDraw draw;
        unsigned int object;
        float center[3];
    };
    bool built;
    int indices;
    std::vector<MarniMeshDraw> draws;
    std::vector<TransparentDraw> transparent;
    std::vector<std::pair<int, MarniMeshDraw>> levels;   // s_levels index and its draws
};
int s_meshVertices = 0;
// Port-only modern scene data; ordinary owned state, outside original wipe block.
int s_modernVertices=0;
ModernLight::Scene s_lighting;
MarniHandle s_shadowAtlas=0,s_dustTexture=0;
bool s_lightingBuilt=false, s_modernLit=false;
unsigned int s_bakeRenderCalls=0; // Port-only responsiveness telemetry.
unsigned int s_bakeTicket=0; // Port-only background preparation generation.
ModernLight::BakeWorker& LightingWorker(){static ModernLight::BakeWorker worker;return worker;}
RoomCameraBasis s_lightingCamera;
float s_lightingTime=0;
bool s_meshFailed = false;
MeshView s_meshViews[kMeshViews];
// Port-only state for the second room pass, consumed in the same scene replay.
bool s_roomPassReady = false, s_roomPassGpu = false;
bool s_hasTransparency = false; // Opaque-only rooms bypass all late-pass setup.
RoomCameraBasis s_roomPassCamera;
MarniMeshView s_roomPassView;
int s_roomPassKey = 0;
// Room3D_Raycast's grid over the floor plan: per cell, the triangles whose
// XZ bounds touch it (start[c]..start[c + 1] in items); stamp marks the
// triangles one ray has already tested.
struct RayGrid {
    bool built;
    float minX, minZ, cell;
    int nx, nz;
    std::vector<unsigned int> start, items, stamp;
    unsigned int ray;
};
RayGrid s_rayGrid;
void BuildRayGrid(const std::vector<Triangle>& triangles, RayGrid* gridOut);
} // namespace
float g_roomHeightScale = 1.0f;   // [Game] RoomHeightScale / 100 (ConfigFile.cpp)
namespace {

void MaterialColor(const char* name, float* r, float* g, float* b)
{
    // Flat, restrained fallback colors keep malformed/missing PNG materials
    // useful as blockout geometry instead of disabling the room mesh.
    if (strcmp(name, "floor") == 0)      { *r = 0.18f; *g = 0.20f; *b = 0.24f; }
    else if (strcmp(name, "wall") == 0)  { *r = 0.20f; *g = 0.23f; *b = 0.28f; }
    else if (strcmp(name, "ceiling") == 0) { *r = 0.12f; *g = 0.13f; *b = 0.16f; }
    else if (strcmp(name, "door") == 0)  { *r = 0.13f; *g = 0.18f; *b = 0.25f; }
    else if (strcmp(name, "wood") == 0)  { *r = 0.34f; *g = 0.27f; *b = 0.19f; }
    else if (strcmp(name, "metal") == 0) { *r = 0.30f; *g = 0.34f; *b = 0.36f; }
    else                       { *r = 0.28f; *g = 0.30f; *b = 0.33f; }
}

// How polished a material is when its room does not say: nearly every room was
// authored before materials could, and is read as plaster. The night sky round
// an open court is roughness 2, which the shader draws (mlNightSky).
void DefaultSurface(Material* m)
{
    if (strcmp(m->name, "soot.open") == 0 || strcmp(m->name, "sky") == 0) {
        m->surface[0] = 2.0f; m->surface[1] = m->surface[2] = m->surface[3] = 0.0f;
        return;
    }
    if (strncmp(m->name, "iron.root", 9) == 0) {   // Plant 42's roots: wet, and no iron
        m->surface[0] = .30f; m->surface[1] = 0.0f; m->surface[2] = .12f;
        return;
    }
    if (m->surface[0] != .85f || m->surface[1] != 0.0f || m->surface[3] > 0.0f) return;   // it says
    static const struct { const char* family; float roughness, metallic, bump; } kFamilies[] = {
        { "rock.flag", .34f, 0, .12f }, { "rock.paving", .36f, 0, .12f }, { "concrete.walk", .32f, 0, .07f },   // wet ground
        { "marble", .26f, 0, .03f }, { "tiles", .32f, 0, .05f }, { "checker", .30f, 0, .04f },
        { "planks", .52f, 0, .07f }, { "panel", .50f, 0, .06f }, { "porcelain", .22f, 0, 0 },
        { "enamel", .28f, 0, 0 },    { "lacquer", .30f, 0, 0 },  { "plastic", .45f, 0, 0 },
        { "armor", .32f, .35f, .03f }, { "copper", .34f, .6f, .04f }, { "tank", .35f, .2f, 0 },
        { "drum", .45f, .3f, .03f }, { "rust", .70f, .3f, .10f }, { "statue", .38f, 0, .02f },
        { "rock", .55f, 0, .14f },   { "stone", .62f, 0, .09f }, { "brick", .74f, 0, .12f },
        { "concrete", .66f, 0, .06f } };
    for (const auto& f : kFamilies)
        if (strncmp(m->name, f.family, strlen(f.family)) == 0) {
            m->surface[0] = f.roughness; m->surface[1] = f.metallic;
            m->surface[2] = std::max(m->surface[2], f.bump);
            return;
        }
}

// Things repeated in a room share one model and one picture. The room builder
// (tools/room3d_reading.py, `tone`) ends a material's name in ".toneN" to draw
// it in one of these tints, and as much worn as that says.
struct Tone { float r, g, b, wear; };
const Tone kTones[] = {
    { 1.0f, 1.0f, 1.0f, 1.0f },    { 1.24f, 1.18f, 1.08f, .55f }, { .78f, .81f, .87f, 1.0f }, { 1.12f, .96f, .76f, 1.1f },
    { .90f, .94f, 1.00f, .75f },   { .60f, .61f, .64f, 1.1f },    { 1.10f, 1.00f, .87f, .8f }, { .86f, .78f, .67f, 1.1f },
    { 1.42f, 1.37f, 1.28f, .45f } };

const Tone& MaterialTone(const char* name)
{
    static const bool on = []() { const char* v = std::getenv("RE1_TONES"); return !v || v[0] != '0'; }();
    const char* at = on ? strstr(name, ".tone") : NULL;
    const int index = at ? at[5] - '0' : 0;
    return kTones[index > 0 && index < (int)(sizeof(kTones) / sizeof(kTones[0])) ? index : 0];
}

// How unevenly a material shines: the kind and amount mlWear reads, by family
// name. Things that glow, glass and the sky (roughness 2) stay as they are.
float SurfaceWear(const Material& m)
{
    static const bool on = []() { const char* v = std::getenv("RE1_WEAR"); return !v || v[0] != '0'; }();
    if (!on || m.surface[0] > 1.5f || m.surface[1] < 0.0f || m.surface[3] > 0.0f || m.opacity < 1.0f) return 0.0f;
    static const struct { const char* family; float wear; } kFamilies[] = {
        { "rock.shaft", 0 }, { "rock", 1.95f }, { "stone.floor", 1.45f }, { "stone.medallion", 0 },
        { "stone.sculpture", 5 }, { "stone.bust", 5 }, { "statue", 5 },   // no wear: the soft fill of statues (mlSoftFill)
        { "stone", 1.50f }, { "brick", 1.45f }, { "concrete", 1.50f }, { "plaster.stain", 1.60f },
        { "wood", 2.85f }, { "planks", 2.90f }, { "panel", 2.75f }, { "parquet", 2.95f }, { "door.lab", 3.70f },
        { "door.metal", 3.80f }, { "door.cell", 3.80f }, { "door", 2.70f }, { "double_door.lab", 3.70f }, { "double_door", 2.70f },
        { "chest", 2.80f }, { "crate", 2.60f }, { "coffer", 2.60f }, { "books", 0 },
        { "steel", 3.85f }, { "iron", 3.70f }, { "brass", 3.60f }, { "copper", 3.80f }, { "armor", 3.90f }, { "tank", 3.80f },
        { "drum", 3.90f }, { "rust", 3.60f }, { "grating", 3.80f }, { "enamel", 3.45f },
        { "marble", 4.80f }, { "tiles", 4.90f }, { "checker", 4.90f }, { "porcelain", 4.60f }, { "lacquer", 2.50f } };
    for (const auto& f : kFamilies)
        if (strncmp(m.name, f.family, strlen(f.family)) == 0) {
            const float kind = floorf(f.wear), amount = f.wear - kind;
            return f.wear >= 5.0f || f.wear <= 0.0f ? f.wear : kind + std::min(amount * MaterialTone(m.name).wear, .97f);
        }
    return 0.0f;
}

bool IsTextSpace(char c)
{
    return c == ' ' || c == '\t' || c == '\r' || c == '\n';
}

bool NextLine(const std::string& source, size_t* offset, TextToken* line)
{
    if (offset == NULL || line == NULL || *offset > source.size()) return false;
    const size_t start = *offset;
    size_t end = source.find('\n', start);
    if (end == std::string::npos) end = source.size();
    *offset = end == source.size() ? source.size() + 1 : end + 1;
    if (end > start && source[end - 1] == '\r') --end;
    line->data = source.c_str() + start;
    line->size = end - start;
    return true;
}

bool NextToken(const TextToken& line, size_t* offset, TextToken* token)
{
    if (offset == NULL || token == NULL || *offset > line.size) return false;
    while (*offset < line.size && IsTextSpace(line.data[*offset])) ++*offset;
    if (*offset >= line.size || line.data[*offset] == '#') return false;
    const size_t start = *offset;
    while (*offset < line.size && !IsTextSpace(line.data[*offset]) &&
           line.data[*offset] != '#') ++*offset;
    token->data = line.data + start;
    token->size = *offset - start;
    return token->size != 0;
}

bool TokenEquals(const TextToken& token, const char* value)
{
    const size_t length = strlen(value);
    return token.size == length && memcmp(token.data, value, length) == 0;
}

std::string TokenString(const TextToken& token)
{
    return std::string(token.data, token.size);
}

bool ParseFloatToken(const TextToken& token, float* out)
{
    if (out == NULL || token.size == 0 || token.size >= 64) return false;
    // OBJ numbers use a decimal point regardless of the desktop locale.
    // Avoid a CRT locale conversion and token copy for every coordinate/UV
    // in a large room. Retain strtof's accepted extensions and underflow
    // behavior below when the locale-free fast path cannot consume it.
    const char* begin = token.data;
    const char* limit = begin + token.size;
    float parsed;
    const auto result = std::from_chars(begin, limit, parsed);
    if (result.ec == std::errc() && result.ptr == limit && std::isfinite(parsed)) {
        *out = parsed;
        return true;
    }
    char buffer[64];
    memcpy(buffer, token.data, token.size);
    buffer[token.size] = '\0';
    char* end = NULL;
    const float value = strtof(buffer, &end);
    if (end != buffer + token.size || !std::isfinite(value)) return false;
    *out = value;
    return true;
}

// OBJ's common RGB extension follows XYZ. A lone homogeneous weight remains
// accepted for ordinary OBJ files, without changing the room-space positions.
bool ParseVertexColor(const TextToken& line, size_t offset, Vertex* vertex)
{
    float values[3] = {};
    size_t count = 0;
    TextToken token;
    vertex->r = vertex->g = vertex->b = 1.0f;
    while (NextToken(line, &offset, &token)) {
        if (count == 3 || !ParseFloatToken(token, &values[count])) return false;
        ++count;
    }
    if (count == 0 || count == 1) return true;
    if (count != 3) return false;
    for (size_t i = 0; i < 3; ++i)
        if (values[i] < 0.0f || values[i] > 1.0f) return false;
    vertex->r = values[0];
    vertex->g = values[1];
    vertex->b = values[2];
    return true;
}

bool ResolveObjIndex(const char* value, size_t length, size_t begin, size_t spanEnd,
                     size_t count, size_t* out)
{
    if (value == NULL || begin >= spanEnd || spanEnd > length || out == NULL)
        return false;
    const char* start = value + begin;
    long index = 0;
    const auto parsed = std::from_chars(start, value + spanEnd, index);
    if (parsed.ec != std::errc() || parsed.ptr != value + spanEnd) {
        char* parsedEnd = NULL;
        index = strtol(start, &parsedEnd, 10);
        if (parsedEnd == start || parsedEnd != value + spanEnd) return false;
    }
    if (index == 0) return false;

    const long resolved = index > 0 ? index - 1 : (long)count + index;
    if (resolved < 0 || (size_t)resolved >= count) return false;
    *out = (size_t)resolved;
    return true;
}

bool ParseFaceIndex(const TextToken& token, size_t vertexCount,
                    size_t texcoordCount, size_t* vertex, size_t* texcoord)
{
    size_t slash = token.size;
    for (size_t i = 0; i < token.size; ++i) {
        if (token.data[i] == '/') { slash = i; break; }
    }
    if (texcoord != NULL) *texcoord = static_cast<size_t>(-1);
    if (slash == token.size)
        return ResolveObjIndex(token.data, token.size, 0, token.size,
                               vertexCount, vertex);
    if (!ResolveObjIndex(token.data, token.size, 0, slash, vertexCount, vertex))
        return false;

    size_t secondSlash = token.size;
    for (size_t i = slash + 1; i < token.size; ++i) {
        if (token.data[i] == '/') { secondSlash = i; break; }
    }
    const size_t uvBegin = slash + 1;
    const size_t uvEnd = secondSlash;
    if (uvBegin == uvEnd) return true; // v//vn is valid and has no UV.
    return ResolveObjIndex(token.data, token.size, uvBegin, uvEnd,
                           texcoordCount, texcoord);
}

bool IsSafeRelativeAssetPath(const std::string& path)
{
    if (path.empty() || path.size() >= 512 || path[0] == '/' || path[0] == '\\' ||
        path.find(':') != std::string::npos) return false;
    size_t start = 0;
    while (start <= path.size()) {
        const size_t end = path.find_first_of("/\\", start);
        const size_t componentEnd = end == std::string::npos ? path.size() : end;
        if (componentEnd - start == 2 && path[start] == '.' && path[start + 1] == '.')
            return false;
        if (end == std::string::npos) break;
        start = end + 1;
    }
    return true;
}

bool ReadTextFile(const std::string& path, size_t maxBytes, std::string* out)
{
    if (path.size() >= 512) return false;
    char normalized[520];
    const char* filePath = plat_normalize_path(path.c_str(), normalized, sizeof(normalized));
    FILE* file = fopen(filePath, "rb");
    if (file == NULL) return false;
    if (fseek(file, 0, SEEK_END) != 0) { fclose(file); return false; }
    const long length = ftell(file);
    if (length <= 0 || (size_t)length > maxBytes || fseek(file, 0, SEEK_SET) != 0) {
        fclose(file);
        return false;
    }
    out->assign((size_t)length, '\0');
    const size_t read = fread(&(*out)[0], 1, out->size(), file);
    fclose(file);
    return read == out->size();
}

// Per-room art settings read from the .cameras/.proj sidecars. Parsed into
// this struct (possibly on a prefetch thread) and copied into the statics
// when the room is installed.
struct RoomArt {
    float cameraShade[32];
    unsigned int shadedCameras;
    float artOffset[32][3];
    unsigned int hiddenObjectModels;
    float cameraGain[32][3];
    unsigned int backdropCameras;
    RoomArt() : shadedCameras(0), hiddenObjectModels(0), backdropCameras(0) {
        memset(cameraShade, 0, sizeof(cameraShade));
        memset(artOffset, 0, sizeof(artOffset));
        for (int c = 0; c < 32; ++c) cameraGain[c][0] = cameraGain[c][1] = cameraGain[c][2] = 1.0f;
    }
};

void LoadCameraVisibility(const std::string& objPath,
                          std::vector<CameraVisibility>* groups,
                          RoomArt* art, std::vector<SurfaceLevel>* levels)
{
    unsigned int* const backdropCameras = &art->backdropCameras;
    const std::string path = objPath.substr(0, objPath.size() - 4) + ".cameras";
    std::string source;
    // Static-paint rooms list a nopaint/notile pair per material: 64 KiB.
    if (!ReadTextFile(path, 65536, &source)) return;
    size_t offset = 0;
    TextToken line;
    while (NextLine(source, &offset, &line)) {
        size_t tokenOffset = 0;
        TextToken command, indexToken, groupToken, extra;
        if (!NextToken(line, &tokenOffset, &command)) continue;
        float index = 0.0f;
        TextToken factorToken;
        float factor = 1.0f;
        if (TokenEquals(command, "shade") &&
            NextToken(line, &tokenOffset, &indexToken) &&
            NextToken(line, &tokenOffset, &factorToken) &&
            !NextToken(line, &tokenOffset, &extra) &&
            ParseFloatToken(indexToken, &index) &&
            ParseFloatToken(factorToken, &factor) &&
            index >= 0.0f && index < 32.0f && index == floorf(index) &&
            factor >= 0.0f && factor <= 4.0f) {
            art->cameraShade[(unsigned int)index] = factor;
            art->shadedCameras |= 1u << (unsigned int)index;
            continue;
        }
        TextToken dxToken, dyToken, dzToken;
        float offset[3];
        if (TokenEquals(command, "artcam") &&
            NextToken(line, &tokenOffset, &indexToken) &&
            NextToken(line, &tokenOffset, &dxToken) &&
            NextToken(line, &tokenOffset, &dyToken) &&
            NextToken(line, &tokenOffset, &dzToken) &&
            !NextToken(line, &tokenOffset, &extra) &&
            ParseFloatToken(indexToken, &index) &&
            ParseFloatToken(dxToken, &offset[0]) &&
            ParseFloatToken(dyToken, &offset[1]) &&
            ParseFloatToken(dzToken, &offset[2]) &&
            index >= 0.0f && index < 32.0f && index == floorf(index)) {
            for (int k = 0; k < 3; ++k) art->artOffset[(unsigned int)index][k] = offset[k];
            continue;
        }
        if (TokenEquals(command, "hideomodel") &&
            NextToken(line, &tokenOffset, &indexToken) &&
            !NextToken(line, &tokenOffset, &extra) &&
            ParseFloatToken(indexToken, &index) &&
            index >= 0.0f && index < 32.0f && index == floorf(index)) {
            art->hiddenObjectModels |= 1u << (unsigned int)index;
            continue;
        }
        if (TokenEquals(command, "level")) {
            TextToken bitToken;
            float bit;
            SurfaceLevel level = {};
            if (NextToken(line, &tokenOffset, &indexToken) && NextToken(line, &tokenOffset, &dyToken) &&
                NextToken(line, &tokenOffset, &bitToken) && indexToken.size < sizeof(level.material) &&
                ParseFloatToken(dyToken, &level.drop) && ParseFloatToken(bitToken, &bit) &&
                bit >= 0.0f && bit < 1024.0f && bit == floorf(bit) && levels->size() < 8) {
                memcpy(level.material, indexToken.data, indexToken.size);
                level.bit = (int)bit;
                levels->push_back(level);
            }
            continue;
        }
        if (TokenEquals(command, "backdrop") &&
            NextToken(line, &tokenOffset, &indexToken) &&
            !NextToken(line, &tokenOffset, &extra) &&
            ParseFloatToken(indexToken, &index) &&
            index >= 0.0f && index < 32.0f && index == floorf(index)) {
            *backdropCameras |= 1u << (unsigned int)index;
            continue;
        }
        if (TokenEquals(command, "notile") || TokenEquals(command, "projset") ||
            TokenEquals(command, "nopaint") || TokenEquals(command, "exemplar") ||
            TokenEquals(command, "tilelike"))
            continue;   // projection-tool rules
        if (!TokenEquals(command, "hide") ||
            !NextToken(line, &tokenOffset, &indexToken) ||
            !NextToken(line, &tokenOffset, &groupToken) ||
            NextToken(line, &tokenOffset, &extra) ||
            !ParseFloatToken(indexToken, &index) ||
            index < 0.0f || index >= 32.0f || index != floorf(index) ||
            groupToken.size >= 64) {
            dbg_printf("[room3d] ignoring invalid camera visibility in %s\n", path.c_str());
            continue;
        }
        CameraVisibility entry;
        entry.group = TokenString(groupToken);
        entry.hiddenCameras = 1u << (unsigned int)index;
        groups->push_back(entry);
    }
}

void LoadMaterialLibrary(const std::string& mtlPath, std::vector<Material>* materials)
{
    std::string source;
    if (!ReadTextFile(mtlPath, kMaxMtlBytes, &source)) {
        dbg_printf("[room3d] cannot read material library %s\n", mtlPath.c_str());
        return;
    }

    int current = -1;
    size_t lineOffset = 0;
    TextToken line;
    while (NextLine(source, &lineOffset, &line)) {
        size_t tokenOffset = 0;
        TextToken kind;
        if (!NextToken(line, &tokenOffset, &kind)) continue;
        if (TokenEquals(kind, "newmtl")) {
            TextToken nameToken;
            if (!NextToken(line, &tokenOffset, &nameToken)) {
                current = -1;
                continue;
            }
            if (nameToken.size >= kMaxMaterialName) {
                current = -1;
                continue;
            }
            size_t found = 0;
            while (found < materials->size() &&
                   (strlen((*materials)[found].name) != nameToken.size ||
                    memcmp((*materials)[found].name, nameToken.data, nameToken.size) != 0))
                ++found;
            if (found < materials->size()) {
                current = (int)found;
                continue;
            }
            if (materials->size() >= kMaxMaterials) { current = -1; continue; }
            Material material = {};
            memcpy(material.name, nameToken.data, nameToken.size);
            material.name[nameToken.size] = '\0';
            material.r = material.g = material.b = 1.0f;
            material.opacity = 1.0f;
            material.texture = MARNI_NULL_HANDLE;
            material.sampler = MARNI_SAMPLER_POINT;
            material.surface[0]=.85f;
            const char* n=material.name;
            if(strstr(n,"wood")||strstr(n,"door")||strstr(n,"parquet")){material.surface[0]=.38f;material.surface[2]=.08f;}
            if(strstr(n,"brass")||strstr(n,"iron")||strstr(n,"steel")){material.surface[0]=.3f;material.surface[1]=.8f;material.surface[2]=.04f;}
            if(strstr(n,"door"))material.surface[0]=std::max(material.surface[0],.7f);   // as older packs are read (ReadPackedRoom)
            if(ModernLight::foliageKind(n)!=ModernLight::NotFoliage){material.surface[0]=.65f;material.surface[1]=-1;material.surface[2]=0;}   // leaf cards: the shader's cut-out mode
            if(strstr(n,"glow")||strstr(n,"emissive")||strcmp(n,"shade")==0||strncmp(n,"shade.",6)==0)material.surface[3]=2.5f;
            current = (int)materials->size();
            materials->push_back(material);
        } else if (current >= 0 && TokenEquals(kind, "Kd")) {
            Material& material = (*materials)[current];
            float r, g, b;
            TextToken rToken, gToken, bToken;
            if (NextToken(line, &tokenOffset, &rToken) &&
                NextToken(line, &tokenOffset, &gToken) &&
                NextToken(line, &tokenOffset, &bToken) &&
                ParseFloatToken(rToken, &r) && ParseFloatToken(gToken, &g) &&
                ParseFloatToken(bToken, &b)) {
                material.r = r < 0.0f ? 0.0f : (r > 1.0f ? 1.0f : r);
                material.g = g < 0.0f ? 0.0f : (g > 1.0f ? 1.0f : g);
                material.b = b < 0.0f ? 0.0f : (b > 1.0f ? 1.0f : b);
                material.hasDiffuseColor = true;
            }
        } else if (current >= 0 && TokenEquals(kind, "d")) {
            TextToken valueToken, extra;
            float value;
            if (NextToken(line, &tokenOffset, &valueToken) &&
                !NextToken(line, &tokenOffset, &extra) &&
                ParseFloatToken(valueToken, &value) && std::isfinite(value) &&
                value >= 0.0f && value <= 1.0f)
                (*materials)[current].opacity = value;
        } else if (current >= 0 && TokenEquals(kind,"re1_surface")) {
            float values[4];bool valid=true;for(int i=0;i<4;++i){TextToken t;if(!NextToken(line,&tokenOffset,&t)||!ParseFloatToken(t,&values[i])||!std::isfinite(values[i]))valid=false;}
            if(valid && values[0]>=.08f && values[0]<=1 && values[1]>=0 && values[1]<=1 && values[2]>=0 && values[2]<=1 && values[3]>=0 && values[3]<=20)memcpy((*materials)[current].surface,values,sizeof(values));
        } else if (current >= 0 && TokenEquals(kind, "re1_sampler")) {
            // Room3D extension: a texture cut from the art (a door, a rug) is
            // filtered; a square of art tiled by world-mapped UVs also repeats.
            TextToken mode;
            if (NextToken(line, &tokenOffset, &mode)) {
                if (TokenEquals(mode, "linear")) (*materials)[current].sampler = MARNI_SAMPLER_LINEAR_ANISO;
                else if (TokenEquals(mode, "linear_wrap")) (*materials)[current].sampler = MARNI_SAMPLER_LINEAR_WRAP;
            }
        } else if (current >= 0 && TokenEquals(kind, "map_Kd")) {
            // This minimal loader accepts the last token as a relative PNG
            // filename; map_Kd options and filenames containing spaces are
            // outside the initial asset interchange subset.
            TextToken filenameToken = {};
            TextToken token;
            while (NextToken(line, &tokenOffset, &token)) {
                filenameToken = token;
            }
            if (filenameToken.data != NULL && filenameToken.size < kMaxMaterialPath) {
                const std::string filename = TokenString(filenameToken);
                if (IsSafeRelativeAssetPath(filename)) {
                    memcpy((*materials)[current].diffuseMap,
                           filenameToken.data, filenameToken.size);
                    (*materials)[current].diffuseMap[filenameToken.size] = '\0';
                }
            }
        }
    }
}

int GetMaterialIndex(const TextToken& nameToken, std::vector<Material>* materials)
{
    if (nameToken.size >= kMaxMaterialName) return -1;
    for (size_t i = 0; i < materials->size(); ++i) {
        const char* name = (*materials)[i].name;
        if (strlen(name) == nameToken.size &&
            memcmp(name, nameToken.data, nameToken.size) == 0)
            return (int)i;
    }
    if (materials->size() >= kMaxMaterials) return -1;
    Material material = {};
    memcpy(material.name, nameToken.data, nameToken.size);
    material.name[nameToken.size] = '\0';
    MaterialColor(material.name, &material.r, &material.g, &material.b);
    material.texture = MARNI_NULL_HANDLE;
    material.sampler = MARNI_SAMPLER_POINT;
    material.opacity = 1.0f;
    material.surface[0]=.85f;
    const int index = (int)materials->size();
    materials->push_back(material);
    return index;
}

using DecodedMaterialTexture=PreparedRoomTexture;
// A walked seam may transfer identical, fully streamed material textures into
// its destination. This pool exists only during that load; unused handles are
// released before it returns, with no disk cache or retained room copies.
struct StairTexture { TextureCacheKey key;MarniHandle handle;bool used; };
std::vector<TextureCacheKey> s_materialTextureKeys;
std::vector<bool> s_materialTextureComplete;
std::vector<StairTexture> s_stairTextures;
bool s_preserveStairTextures=false;
bool SameTextureKey(TextureCacheKey a,TextureCacheKey b) {
    return a.bytes && a.a==b.a && a.b==b.b && a.bytes==b.bytes;
}
void ReleaseStairTextures(MarniDX* dx) {
    for(const auto& item:s_stairTextures)if(!item.used && dx)dx->DestroyTexture(item.handle);
    s_stairTextures.clear();
}
TextureStreamWorker& TextureWorker(){static TextureStreamWorker worker;return worker;}
unsigned int s_textureTicket=0,s_textureFrames=0,s_textureFailures=0,s_textureFinished=0;
MarniHandle s_textureUpload=0;int s_textureRow=0,s_textureLevel=0;
std::unique_ptr<TextureStreamResult> s_texturePending;
std::chrono::steady_clock::time_point s_textureStart;
double s_textureMaxTick=0,s_textureMaxAllocate=0,s_textureMaxRows=0,s_textureMaxPublish=0;
void CancelTextureStreaming(MarniDX* dx){
    if(s_textureTicket)TextureWorker().cancel();s_textureTicket=0;if(s_texturePending)TextureWorker().retire(std::move(s_texturePending));
    if(dx && s_textureUpload)dx->DestroyTexture(s_textureUpload);s_textureUpload=0;s_textureRow=0;
    s_textureFailures=0;
}
void TickTextureStreaming(){
    if(!s_textureTicket || !Marni_DX())return;
    MarniDX* dx=Marni_DX();const auto start=std::chrono::steady_clock::now();++s_textureFrames;
    size_t bytes=0;
    // A 4 ms time budget plus 1 MiB chunks limits each upload call. Drivers
    // may exceed a requested budget (allocation/command submission is not a
    // real-time API); telemetry records the actual maximum rather than hiding it.
    while(bytes<8u*1024u*1024u && std::chrono::duration<double,std::milli>(std::chrono::steady_clock::now()-start).count()<4){
        if(!s_texturePending){s_texturePending=TextureWorker().poll(s_textureTicket);s_textureRow=s_textureLevel=0;if(!s_texturePending)break;}
        auto& t=s_texturePending->texture;const unsigned int material=s_texturePending->material;
        if(material>=s_materials.size() || t.rgba.empty() || t.mips.empty()){
            ++s_textureFailures;dbg_printf("[room3d] full texture unavailable: material %u; retaining preview\n",material);TextureWorker().retire(std::move(s_texturePending));continue;
        }
        if(!s_textureUpload){
            const auto allocateStart=std::chrono::steady_clock::now();
            s_textureUpload=dx->BeginTextureUpload(t.width,t.height);
            s_textureMaxAllocate=std::max(s_textureMaxAllocate,std::chrono::duration<double,std::milli>(std::chrono::steady_clock::now()-allocateStart).count());
            if(!s_textureUpload){
                // Older hardware / explicit CPU comparison keeps the complete
                // reference upload; ordinary modern backends use chunked uploads.
                const MarniHandle complete=dx->CreateTextureMipmapped(t.width,t.height,t.rgba.data());
                if(complete && dx->ReplaceTexture(s_materials[material].texture,complete)){
                    ++s_textureFinished;s_materialTextureComplete[material]=true;
                }
                else {if(complete)dx->DestroyTexture(complete);++s_textureFailures;}
                TextureWorker().retire(std::move(s_texturePending));continue;
            }
        }
        const auto& mip=t.mips[s_textureLevel];
        if(s_textureRow<mip.height){
            const int rows=std::min(mip.height-s_textureRow,std::max(1,1024*1024/(mip.width*4)));
            const auto rowsStart=std::chrono::steady_clock::now();
            if(!dx->UploadTextureRows(s_textureUpload,s_textureLevel,s_textureRow,rows,t.rgba.data()+mip.offset+(size_t)s_textureRow*mip.width*4)){
                dx->DestroyTexture(s_textureUpload);s_textureUpload=0;++s_textureFailures;TextureWorker().retire(std::move(s_texturePending));continue;
            }
            s_textureMaxRows=std::max(s_textureMaxRows,std::chrono::duration<double,std::milli>(std::chrono::steady_clock::now()-rowsStart).count());
            s_textureRow+=rows;bytes+=(size_t)rows*mip.width*4;
        }
        if(s_textureRow==mip.height){++s_textureLevel;s_textureRow=0;}
        if(s_textureLevel==(int)t.mips.size()){
            const auto publishStart=std::chrono::steady_clock::now();
            if(!dx->ReplaceTexture(s_materials[material].texture,s_textureUpload)){
                dx->DestroyTexture(s_textureUpload);++s_textureFailures;
            }else {++s_textureFinished;s_materialTextureComplete[material]=true;}
            s_textureMaxPublish=std::max(s_textureMaxPublish,std::chrono::duration<double,std::milli>(std::chrono::steady_clock::now()-publishStart).count());
            s_textureUpload=0;TextureWorker().retire(std::move(s_texturePending));
        }
    }
    const double ms=std::chrono::duration<double,std::milli>(std::chrono::steady_clock::now()-start).count();
    s_textureMaxTick=std::max(s_textureMaxTick,ms);
    if(!s_texturePending && TextureWorker().finished(s_textureTicket)){
        dbg_printf("[room3d] texture stream ready: %u full textures, failures=%u render_calls=%u elapsed=%.1f max_tick=%.2f allocate=%.2f rows=%.2f publish=%.2f ms\n",s_textureFinished,s_textureFailures,s_textureFrames,std::chrono::duration<double,std::milli>(std::chrono::steady_clock::now()-s_textureStart).count(),s_textureMaxTick,s_textureMaxAllocate,s_textureMaxRows,s_textureMaxPublish);
        s_textureTicket=0;
    }
}

// A slot owns exactly one decoder thread. join() publishes its result before
// reuse/destruction; no futures/TLS ABI dependency is needed by the Win32 port.
struct PendingMaterialTexture {
    std::thread worker;DecodedMaterialTexture result;
    ~PendingMaterialTexture(){if(worker.joinable())worker.join();}
    void start(std::string path,std::string cacheDirectory){
        auto decode=[this,path,cacheDirectory](){try{result=PrepareRoomTexture(path,cacheDirectory,true);}catch(...){result=DecodedMaterialTexture();}};
        try{worker=std::thread(decode);}catch(...){decode();}
    }
    DecodedMaterialTexture get(){if(worker.joinable())worker.join();return std::move(result);}
};

// A parsed room before installation: everything derived from the room's
// files alone (no RDT, no graphics API), so a stair destination can be
// prepared on a prefetch thread while the player is still climbing.
// A block-compressed library texture (DDS with DXT1/DXT5 and its mips) is
// read as bytes and uploaded as is: no decode, no preview, no cache.
struct DecodedTextureJob {
    size_t material; std::string path; DecodedMaterialTexture decoded; MarniHandle handle=MARNI_NULL_HANDLE;
    std::vector<unsigned char> blocks; int blockFormat=0, blockMips=0, blockWidth=0, blockHeight=0;
};
struct RoomParse {
    int fileStage=-1, roomId=-1, variant=-1;
    std::string path, objDirectory, cacheDirectory, lightsRig;
    bool lightsPresent=false;
    unsigned int fingerprint=0;
    std::vector<Triangle> triangles;
    std::vector<Material> materials;
    std::vector<DoorBox> doorBoxes;
    RoomArt art;
    std::vector<SurfaceLevel> levels;
    bool hasProjection=false;
    size_t projectionFaces=0, faceIndex=0;
    std::vector<MaterialTint> tints;
    std::vector<MaterialPatch> patches;
    std::vector<DecodedTextureJob> textures;
    std::vector<int> textureSource;
    size_t textureWorkers=0, textureHits=0;
    double textureReadMs=0, textureDecodeMs=0, textureWallMs=0;
    RayGrid grid;
    // Modern lit rooms without projected art: the flat-normal GPU vertex
    // array, built here so the first frame only uploads it.
    std::vector<MarniMeshVertex> litVertices;
    int litBuffer=0;            // pre-made GPU vertex buffer (Room3D_StagePrepareGpu)
    MarniHandle atlasHandle=0;  // the shipped bake's shadow atlas, uploaded ahead too
    int gpuStep=0;
    bool litVerticesBaked=false; // litVertices carry the packed bake's normals and occlusion
    std::unique_ptr<ModernLight::BakeResult> bake;   // packed room: no runtime bake, no cache
    bool packed=false;
    bool ok=false;
};

// A library texture is a DDS file, stored as "R1LZ", its size and one LZ4 block
// (half the bytes; the blocks reach the GPU unchanged). A plain DDS also loads.
bool InflateTextureFile(std::vector<unsigned char>* bytes)
{
    if (bytes->size() < 8 || memcmp(bytes->data(), "R1LZ", 4) != 0) return true;
    unsigned int size = 0;
    memcpy(&size, bytes->data() + 4, 4);
    if (size <= 128 || size > 64u * 1024u * 1024u) return false;
    std::vector<unsigned char> raw(size);
    if (LZ4_decompress_safe((const char*)bytes->data() + 8, (char*)raw.data(), (int)(bytes->size() - 8), (int)size) != (int)size) return false;
    bytes->swap(raw);
    return true;
}

// A DDS file with DXT1 (BC1) or DXT5 (BC3) blocks and a complete mip chain.
void ReadCompressedTexture(DecodedTextureJob& job)
{
    FILE* f=fopen(job.path.c_str(),"rb");if(!f)return;
    std::vector<unsigned char> bytes;
    if(fseek(f,0,SEEK_END)==0){const long n=ftell(f);if(n>8 && n<64*1024*1024 && fseek(f,0,SEEK_SET)==0){bytes.resize((size_t)n);if(fread(bytes.data(),1,bytes.size(),f)!=bytes.size())bytes.clear();}}
    fclose(f);
    if(!InflateTextureFile(&bytes))return;
    if(bytes.size()<=128 || memcmp(bytes.data(),"DDS ",4)!=0)return;
    unsigned int height,width,mips,fourcc;
    memcpy(&height,bytes.data()+12,4);memcpy(&width,bytes.data()+16,4);memcpy(&mips,bytes.data()+28,4);memcpy(&fourcc,bytes.data()+84,4);
    const int format=fourcc==0x31545844u?1:fourcc==0x35545844u?3:0;   // "DXT1" / "DXT5"
    if(!format || width==0 || height==0 || width>8192 || height>8192)return;
    if(mips==0)mips=1;if(mips>16)return;
    const unsigned int blockBytes=format==1?8:16;size_t need=0;
    for(unsigned int level=0;level<mips;++level){const unsigned int w=std::max(1u,width>>level),h=std::max(1u,height>>level);need+=(size_t)((w+3)/4)*((h+3)/4)*blockBytes;}
    if(bytes.size()<128+need)return;
    job.blocks.assign(bytes.begin()+128,bytes.begin()+128+need);
    job.blockFormat=format;job.blockMips=(int)mips;job.blockWidth=(int)width;job.blockHeight=(int)height;
    job.decoded.rgba.clear();job.decoded.reduced=false;
}

// CPU half of the material textures: find the jobs and decode (cached
// previews or small complete images). Safe on a prefetch thread.
bool s_parseTexturesOff=false;   // the packer only needs the geometry and material names
bool s_ignorePacked=false;       // the packer always parses the OBJ source
void DecodeMaterialTextures(RoomParse* parsed, std::atomic<bool>* cancel)
{
    if(s_parseTexturesOff)return;
    const std::string& objDirectory=parsed->objDirectory;
    std::vector<Material>* materials=&parsed->materials;
    struct Job{size_t material;std::string path;};std::vector<Job> jobs;
    std::vector<int> source(materials->size(),-1);
    for(size_t i=0;i<materials->size();++i){
        Material& m=(*materials)[i];if(!m.used || !m.diffuseMap[0])continue;
        for(size_t j=0;j<i;++j)if(source[j]>=0 && !strcmp((*materials)[j].diffuseMap,m.diffuseMap)){source[i]=source[j];break;}
        if(source[i]>=0)continue;
        const std::string name(m.diffuseMap);
        if(!IsSafeRelativeAssetPath(name))continue;
        // The shared texture library lives beside the stages: lib/<hash>.dds
        // resolves through the mod roots, not the room's folder.
        const bool library=name.compare(0,4,"lib/")==0;
        std::string relative=library?std::string(GAME_DATA_ROOT)+name:objDirectory+name;
        if(relative.size()>=512)continue;
        char resolved[520],normalized[520];
        const char* path=library?ResolveAssetRoot(relative.c_str(),resolved,sizeof(resolved)):relative.c_str();
        path=plat_normalize_path(path,normalized,sizeof(normalized));
        source[i]=(int)i;jobs.push_back({i,path});
    }
    // Bound peak decoder memory on the 32-bit process; leave CPU capacity for
    // the original game loop, audio and static-light worker.
    const unsigned int cores=std::thread::hardware_concurrency();
    // Cold previews can decode 4K PNGs before their disk thumbnails exist.
    // Two concurrent decoders keep that temporary memory bounded in 32 bits.
    const size_t workers=std::max(1u,std::min(2u,cores?cores/2:2u));
    std::string cacheDirectory;char directory[1024];
    const char* enabled=std::getenv("RE1_TEXTURE_CACHE");
    if(!(enabled && enabled[0]=='0')){
        const char* overrideDirectory=std::getenv("RE1_TEXTURE_CACHE_DIR");
        if(overrideDirectory && overrideDirectory[0])cacheDirectory=overrideDirectory;
        else if(plat_exe_dir(directory,sizeof(directory)))cacheDirectory=std::string(directory)+"/texture-cache";
        if(!cacheDirectory.empty())plat_mkdir(cacheDirectory.c_str());
    }
    PendingMaterialTexture pending[4];size_t scheduled=0,hits=0;
    double readMs=0,decodeMs=0;
    const auto begin=std::chrono::steady_clock::now();
    auto launch=[&](size_t slot){
        const auto path=jobs[scheduled++].path;
        pending[slot].start(path,cacheDirectory);
    };
    for(size_t slot=0;slot<workers && scheduled<jobs.size();++slot)launch(slot);
    for(size_t i=0;i<jobs.size();++i){
        DecodedMaterialTexture decoded;
        try{decoded=pending[i%workers].get();}catch(...){/* invalid/allocation-failed image retains its fallback */}
        if(cancel && cancel->load()){parsed->textures.clear();return;}
        if(scheduled<jobs.size())launch(i%workers);
        hits+=decoded.cached?1:0;readMs+=decoded.readMs;decodeMs+=decoded.decodeMs;
        parsed->textures.push_back({jobs[i].material,jobs[i].path,std::move(decoded)});
        DecodedTextureJob& job=parsed->textures.back();
        if(job.path.size()>4 && job.path.compare(job.path.size()-4,4,".dds")==0)ReadCompressedTexture(job);
    }
    parsed->textureSource=source;parsed->cacheDirectory=cacheDirectory;
    parsed->textureWorkers=workers;parsed->textureHits=hits;
    parsed->textureReadMs=readMs;parsed->textureDecodeMs=decodeMs;
    parsed->textureWallMs=std::chrono::duration<double,std::milli>(std::chrono::steady_clock::now()-begin).count();
}

// Graphics half: upload the decoded images, reuse identical complete
// textures across a walked seam, and stream the full-size images.
void UploadMaterialTextures(RoomParse& parsed)
{
    MarniDX* dx=Marni_DX();if(!dx)return;
    std::vector<Material>* materials=&parsed.materials;
    const std::vector<int>& source=parsed.textureSource;
    const std::string& cacheDirectory=parsed.cacheDirectory;
    s_materialTextureKeys.assign(materials->size(),TextureCacheKey());
    s_materialTextureComplete.assign(materials->size(),false);
    std::vector<TextureStreamJob> streams;
    double uploadMs=0;
    const auto begin=std::chrono::steady_clock::now();
    for(size_t i=0;i<parsed.textures.size();++i){
        DecodedTextureJob& job=parsed.textures[i];
        DecodedMaterialTexture& decoded=job.decoded;
        Material& m=(*materials)[job.material];
        s_materialTextureKeys[job.material]=decoded.key;
        bool retained=false;
        for(auto& item:s_stairTextures)if(SameTextureKey(item.key,decoded.key)){
            item.used=true;m.texture=item.handle;retained=true;break;
        }
        if(retained){if(job.handle)dx->DestroyTexture(job.handle);job.handle=MARNI_NULL_HANDLE;s_materialTextureComplete[job.material]=true;continue;}
        if(job.blockFormat){
            s_materialTextureComplete[job.material]=true;
            if(job.handle){m.texture=job.handle;job.handle=MARNI_NULL_HANDLE;continue;}
            const auto uploadStart=std::chrono::steady_clock::now();
            m.texture=dx->CreateTextureCompressed(job.blockWidth,job.blockHeight,job.blockFormat,job.blockMips,job.blocks.data(),(unsigned int)job.blocks.size());
            uploadMs+=std::chrono::duration<double,std::milli>(std::chrono::steady_clock::now()-uploadStart).count();
            if(m.texture==MARNI_NULL_HANDLE)dbg_printf("[room3d] could not upload compressed texture: %s\n",job.path.c_str());
            continue;
        }
        s_materialTextureComplete[job.material]=!decoded.rgba.empty() && !decoded.reduced;
        if(job.handle){m.texture=job.handle;job.handle=MARNI_NULL_HANDLE;continue;}   // uploaded during the climb
        if(decoded.rgba.empty() || decoded.reduced)streams.push_back({(unsigned int)job.material,job.path,cacheDirectory});
        if(decoded.rgba.empty()){
            // Invalid/missing PNGs still retain material/vertex color semantics.
            decoded.rgba.assign(4,255);decoded.width=decoded.height=1;
        }
        const auto uploadStart=std::chrono::steady_clock::now();
        // Only the render thread calls the graphics API. POT mip generation
        // uses the GPU for arbitrary dimensions; explicit comparisons retain the CPU reference.
        m.texture=dx->CreateTextureMipmapped(decoded.width,decoded.height,decoded.rgba.data());
        const double uploaded=std::chrono::duration<double,std::milli>(std::chrono::steady_clock::now()-uploadStart).count();
        uploadMs+=uploaded;
        if(dbg_verbose())dbg_printf("[room3d-profile] texture %s %dx%d cached=%d read=%.1f decode=%.1f upload=%.1f ms\n",job.path.c_str(),decoded.width,decoded.height,decoded.cached?1:0,decoded.readMs,decoded.decodeMs,uploaded);
        if(m.texture==MARNI_NULL_HANDLE)dbg_printf("[room3d] could not upload material texture: %s\n",job.path.c_str());
    }
    dbg_printf("[room3d] texture previews: %u files cached=%u workers=%u read=%.1f decode=%.1f upload=%.1f decode_wall=%.1f upload_wall=%.1f ms\n",(unsigned int)parsed.textures.size(),(unsigned int)parsed.textureHits,(unsigned int)parsed.textureWorkers,parsed.textureReadMs,parsed.textureDecodeMs,uploadMs,parsed.textureWallMs,std::chrono::duration<double,std::milli>(std::chrono::steady_clock::now()-begin).count());
    parsed.textures.clear();
    for(size_t i=0;i<source.size();++i)if(source[i]>=0 && (size_t)source[i]!=i){
        (*materials)[i].texture=(*materials)[source[i]].texture;
        s_materialTextureKeys[i]=s_materialTextureKeys[source[i]];
        s_materialTextureComplete[i]=s_materialTextureComplete[source[i]];
    }
    if(!s_stairTextures.empty()){
        size_t retained=0;for(const auto& item:s_stairTextures)retained+=item.used;
        dbg_printf("[room3d] stair texture handoff: %u complete textures retained\n",(unsigned)retained);
        ReleaseStairTextures(dx);
    }
    s_textureStart=std::chrono::steady_clock::now();s_textureFrames=s_textureFinished=s_textureFailures=0;s_textureMaxTick=s_textureMaxAllocate=s_textureMaxRows=s_textureMaxPublish=0;
    if(!streams.empty()){
        try{s_textureTicket=TextureWorker().begin(streams);}
        catch(...){
            dbg_printf("[room3d] texture workers unavailable; using complete reference uploads\n");
            for(const auto& stream:streams){
                try{const auto full=PrepareRoomTexture(stream.path,stream.directory,false);
                    const auto handle=full.rgba.empty()?0:dx->CreateTextureMipmapped(full.width,full.height,full.rgba.data());
                    if(!handle || !dx->ReplaceTexture((*materials)[stream.material].texture,handle)){
                        if(handle)dx->DestroyTexture(handle);++s_textureFailures;
                    }else s_materialTextureComplete[stream.material]=true;
                }catch(...){++s_textureFailures;}
            }
        }
    }
}

bool BasisFromPoints(RoomCameraBasis* basis, const float from[3], const float to[3]);

// The basis of original RDT camera `index` (the fixed view its background
// was rendered from) and its focal length.
bool RdtCameraBasis(int index, RoomCameraBasis* basis, float* focal)
{
    if (g_RdtPointer == NULL || index < 0 ||
        (unsigned int)index >= (unsigned int)g_RdtPointer->cameras_count)
        return false;
    const RDT_Camera& camera = ((RDT_Camera*)((char*)g_RdtPointer + sizeof(RDT)))[index];
    if (camera.roll != 0 || camera.fov <= 0) return false;
    const float* art = s_artOffset[index < 32 ? index : 0];
    const float from[3] = { (float)camera.cam_from_x + art[0], (float)camera.cam_from_y + art[1],
                            (float)camera.cam_from_z + art[2] };
    const float to[3] = { (float)camera.cam_to_x + art[0], (float)camera.cam_to_y + art[1],
                          (float)camera.cam_to_z + art[2] };
    *focal = (float)camera.fov;
    return BasisFromPoints(basis, from, to);
}



// "proj1 <faces>" then one character per OBJ face: '0'-'9', 'a'-'v' name the
// camera, '-' keeps the procedural material. "tint <material> r g b" lines
// shift a procedural material toward the art its projected faces show, so
// the faces no camera saw match their neighbours.
bool LoadProjection(const std::string& objPath, std::string* faces, size_t* faceCount,
                    std::vector<MaterialTint>* tints, std::vector<MaterialPatch>* patches,
                    std::string* tiles, std::string* fades, RoomArt* art)
{
    for (int c = 0; c < 32; ++c)
        art->cameraGain[c][0] = art->cameraGain[c][1] = art->cameraGain[c][2] = 1.0f;
    std::string source;
    if (!ReadTextFile(objPath.substr(0, objPath.size() - 4) + ".proj",
                      16 * 1024 * 1024, &source))
        return false;
    size_t offset = 0, tokenOffset = 0;
    TextToken header, magic, countToken, body;
    float count = 0.0f;
    if (!NextLine(source, &offset, &header) ||
        !NextToken(header, &tokenOffset, &magic) || !TokenEquals(magic, "proj1") ||
        !NextToken(header, &tokenOffset, &countToken) ||
        !ParseFloatToken(countToken, &count) || count < 1.0f ||
        !NextLine(source, &offset, &body))
        return false;
    tokenOffset = 0;
    TextToken text;
    if (!NextToken(body, &tokenOffset, &text) || (float)text.size != count) return false;
    faces->assign(text.data, text.size);
    *faceCount = text.size;
    TextToken line;
    while (NextLine(source, &offset, &line)) {
        tokenOffset = 0;
        TextToken command, name, r, g, b;
        MaterialTint tint;
        if (NextToken(line, &tokenOffset, &command) && TokenEquals(command, "tint") &&
            NextToken(line, &tokenOffset, &name) && name.size < kMaxMaterialName &&
            NextToken(line, &tokenOffset, &r) && ParseFloatToken(r, &tint.r) &&
            NextToken(line, &tokenOffset, &g) && ParseFloatToken(g, &tint.g) &&
            NextToken(line, &tokenOffset, &b) && ParseFloatToken(b, &tint.b) &&
            tint.r >= 0.0f && tint.r <= 4.0f && tint.g >= 0.0f && tint.g <= 4.0f &&
            tint.b >= 0.0f && tint.b <= 4.0f) {
            tint.material = TokenString(name);
            tints->push_back(tint);
            continue;
        }
        tokenOffset = 0;
        TextToken cameraToken;
        float camera = -1.0f, gain[3];
        if (NextToken(line, &tokenOffset, &command) && TokenEquals(command, "gain") &&
            NextToken(line, &tokenOffset, &cameraToken) && ParseFloatToken(cameraToken, &camera) &&
            camera >= 0.0f && camera < 32.0f &&
            NextToken(line, &tokenOffset, &r) && ParseFloatToken(r, &gain[0]) &&
            NextToken(line, &tokenOffset, &g) && ParseFloatToken(g, &gain[1]) &&
            NextToken(line, &tokenOffset, &b) && ParseFloatToken(b, &gain[2])) {
            for (int k = 0; k < 3; ++k)
                art->cameraGain[(int)camera][k] = gain[k] < 0.25f ? 0.25f : gain[k] > 4.0f ? 4.0f : gain[k];
            continue;
        }
        tokenOffset = 0;
        TextToken text;
        if (NextToken(line, &tokenOffset, &command) && TokenEquals(command, "tiles") &&
            NextToken(line, &tokenOffset, &text)) {
            tiles->assign(text.data, text.size);
            continue;
        }
        // "fade <digits>": per face corner, in face order, the opacity 0-9
        // of projected faces that cross-fade into their tile.
        if (TokenEquals(command, "fade") && NextToken(line, &tokenOffset, &text)) {
            fades->assign(text.data, text.size);
            continue;
        }
        tokenOffset = 0;
        MaterialPatch patch;
        float values[14], index = -1.0f;
        TextToken indexToken;
        bool ok = NextToken(line, &tokenOffset, &command) && TokenEquals(command, "patch") &&
                  NextToken(line, &tokenOffset, &indexToken) &&
                  ParseFloatToken(indexToken, &index) && index >= 0.0f &&
                  index < (float)kMaxPatches &&
                  NextToken(line, &tokenOffset, &name) && name.size < kMaxMaterialName;
        for (int v = 0; ok && v < 14; ++v) {
            TextToken value;
            ok = NextToken(line, &tokenOffset, &value) && ParseFloatToken(value, &values[v]);
        }
        if (!ok || values[0] < 0.0f || values[0] >= 32.0f || values[1] < 10.0f) continue;
        patch.index = (int)index;
        patch.material = TokenString(name);
        patch.camera = (int)values[0];
        patch.side = values[1];
        for (int axis = 0; axis < 3; ++axis) {
            patch.origin[axis] = values[2 + axis];
            patch.a[axis] = values[5 + axis];
            patch.b[axis] = values[8 + axis];
            patch.tint[axis] = values[11 + axis] < 0.0f ? 0.0f
                : values[11 + axis] > 16.0f ? 16.0f : values[11 + axis];
        }
        patches->push_back(patch);
    }
    return true;
}

int TileIndex(char c)
{
    if (c >= '0' && c <= '9') return c - '0';
    if (c >= 'a' && c <= 'z') return c - 'a' + 10;
    if (c >= 'A' && c <= 'Z') return c - 'A' + 36;
    return -1;
}

int ProjectionCamera(char c)
{
    if (c >= '0' && c <= '9') return c - '0';
    if (c >= 'a' && c <= 'v') return c - 'a' + 10;
    return -1;
}

// One camera's background as RGBA: the pack's .webp when one resolves,
// otherwise the original PAK's 16-bit TIM.
bool DecodeBackground(int index, std::vector<unsigned int>* rgba, int* width, int* height)
{
    char path[sizeof(g_bgPathTemplate)];
    memcpy(path, g_bgPathTemplate, sizeof(path));
    // As load_room_bg: the revisit stages (and arrange STAGED/E) reuse the
    // backgrounds of the stage they revisit.
    const int fileStage = room_file_stage();
    const int stageDigit = STAGE_DATA_ROW_OF(fileStage) > 4 ? fileStage - 5 + 1 : fileStage + 1;
    path[GAME_DATA_PATH_IDX(0x0f)] = g_hexCharTable[stageDigit & 0xf];
    path[GAME_DATA_PATH_IDX(0x0b)] = path[GAME_DATA_PATH_IDX(0x0f)];
    path[GAME_DATA_PATH_IDX(0x10)] = g_hexCharTable[(g_roomId >> 4) & 0xf];
    path[GAME_DATA_PATH_IDX(0x11)] = g_hexCharTable[g_roomId & 0xf];
    path[GAME_DATA_PATH_IDX(0x12)] = g_hexCharTable[index & 0xf];

    char webp[sizeof(path) + 8];
    strcpy(webp, path);
    char* extension = strrchr(webp, '.');
    if (extension != NULL) {
        strcpy(extension, ".webp");
        char resolved[520];
        const char* imagePath = ResolveAssetRoot(webp, resolved, sizeof(resolved));
        size_t encodedSize = 0;
        void* encoded = plat_file_read_all(imagePath, &encodedSize);
        if (encoded != NULL) {
            char libraryResolved[520];
            const char* libraryPath = ResolveAssetRoot(
                GAME_DATA_ROOT "libwebp.dll", libraryResolved, sizeof(libraryResolved));
            int w = 0, h = 0;
            void* pixels = plat_webp_decode_rgba(libraryPath, encoded, encodedSize, &w, &h);
            free(encoded);
            if (pixels != NULL && w > 0 && h > 0 && (size_t)w * h <= kMaxTexturePixels) {
                rgba->assign((const unsigned int*)pixels, (const unsigned int*)pixels + (size_t)w * h);
                plat_webp_free(pixels);
                *width = w;
                *height = h;
                dbg_printf("[room3d] camera %d background %s (%dx%d)\n", index, imagePath, w, h);
                return true;
            }
            plat_webp_free(pixels);
        }
    }

    char resolved[520];
    const char* pakPath = ResolveAssetRoot(path, resolved, sizeof(resolved));
    size_t pakSize = 0;
    void* pak = plat_file_read_all(pakPath, &pakSize);
    if (pak == NULL) return false;
    std::vector<unsigned char> tim(sizeof(g_TimImageBuffer));
    unpack_pakfile_(pak, tim.data());
    free(pak);
    const int w = tim[16] | (tim[17] << 8);
    const int h = tim[18] | (tim[19] << 8);
    if (w <= 0 || h <= 0 || 20 + (size_t)w * h * 2 > tim.size()) return false;
    rgba->resize((size_t)w * h);
    for (size_t i = 0; i < rgba->size(); ++i) {
        const unsigned int px = tim[20 + i * 2] | (tim[21 + i * 2] << 8);
        const unsigned int r = (px & 0x1F) * 255 / 31;
        const unsigned int g = ((px >> 5) & 0x1F) * 255 / 31;
        const unsigned int b = ((px >> 10) & 0x1F) * 255 / 31;
        (*rgba)[i] = 0xFF000000u | (b << 16) | (g << 8) | r;
    }
    *width = w;
    *height = h;
    return true;
}

// The axes a tiled (unprojected) face's texture runs along; the projection
// tool's box_axes() picks the same: x/z on floors and ceilings, the wall's
// horizontal axis and up on walls.
void BoxAxes(const float normal[3], float a[3], float b[3])
{
    const float ax = fabsf(normal[0]), ay = fabsf(normal[1]), az = fabsf(normal[2]);
    a[0] = a[1] = a[2] = b[0] = b[1] = b[2] = 0.0f;
    if (ay >= 0.7071f * sqrtf(ax * ax + ay * ay + az * az)) {
        a[0] = 1.0f; b[2] = 1.0f;
    } else if (ax > az) {
        a[2] = 1.0f; b[1] = -1.0f;
    } else {
        a[0] = 1.0f; b[1] = -1.0f;
    }
}

// Box-mapped tile coordinates of a triangle's corners (2 x side per
// mirrored repeat), written to u/v or, under a fading projected face, tu/tv.
void TileUVs(Vertex t[3], float side, bool underlay)
{
    const float e1[3] = { t[1].x - t[0].x, t[1].y - t[0].y, t[1].z - t[0].z };
    const float e2[3] = { t[2].x - t[0].x, t[2].y - t[0].y, t[2].z - t[0].z };
    const float n[3] = { e1[1] * e2[2] - e1[2] * e2[1], e1[2] * e2[0] - e1[0] * e2[2],
                         e1[0] * e2[1] - e1[1] * e2[0] };
    float a[3], b[3];
    BoxAxes(n, a, b);
    const float scale = 1.0f / (2.0f * side);
    for (int v = 0; v < 3; ++v) {
        const float u = (t[v].x * a[0] + t[v].y * a[1] + t[v].z * a[2]) * scale;
        const float w = 1.0f - (t[v].x * b[0] + t[v].y * b[1] + t[v].z * b[2]) * scale;
        if (underlay) { t[v].tu = u; t[v].tv = w; } else { t[v].u = u; t[v].v = w; }
    }
}

// Tileable value noise on a `cells` x `cells` lattice over a 256 texture
// (smoothstep-interpolated, wrapping), in [0, 1].
float DetailNoise(const std::vector<float>& lattice, int cells, float x, float y)
{
    const float fx = x * cells / 256.0f, fy = y * cells / 256.0f;
    const int x0 = (int)fx, y0 = (int)fy;
    const float tx = fx - x0, ty = fy - y0;
    const float sx = tx * tx * (3.0f - 2.0f * tx), sy = ty * ty * (3.0f - 2.0f * ty);
    const auto at = [&](int i, int j) {
        return lattice[(size_t)((j % cells + cells) % cells) * cells + ((i % cells + cells) % cells)];
    };
    const float a = at(x0, y0) + (at(x0 + 1, y0) - at(x0, y0)) * sx;
    const float b = at(x0, y0 + 1) + (at(x0 + 1, y0 + 1) - at(x0, y0 + 1)) * sx;
    return a + (b - a) * sy;
}

// A 256x256 seamless grey detail texture, mean 0.5: fine plaster/stone
// speckle, wood grain (streaks along u), fabric weave, brushed metal.
MarniHandle MakeDetailTexture(int kind)
{
    const int n = 256;
    unsigned int seed = 0x9E3779B9u * (unsigned int)(kind + 1);
    const auto random = [&]() {
        seed ^= seed << 13; seed ^= seed >> 17; seed ^= seed << 5;
        return (seed & 0xFFFFFF) / 16777216.0f;
    };
    std::vector<float> lattices[4];
    static const int kCells[4] = { 8, 16, 32, 64 };
    for (int o = 0; o < 4; ++o) {
        lattices[o].resize((size_t)kCells[o] * kCells[o]);
        for (size_t k = 0; k < lattices[o].size(); ++k) lattices[o][k] = random();
    }
    std::vector<float> value((size_t)n * n);
    double sum = 0.0, sum2 = 0.0;
    for (int y = 0; y < n; ++y) {
        for (int x = 0; x < n; ++x) {
            float v = 0.0f;
            if (kind == kDetailWood) {
                // Long streaks along u: sample the lattice squashed along x.
                v = 0.6f * DetailNoise(lattices[3], 64, x * 0.125f, (float)y) +
                    0.4f * DetailNoise(lattices[2], 32, x * 0.25f, (float)y);
            } else if (kind == kDetailFabric) {
                const float weave = sinf(x * 6.2831853f / 4.0f) * sinf(y * 6.2831853f / 4.0f);
                v = 0.5f + 0.35f * weave * 0.5f + 0.5f * (DetailNoise(lattices[3], 64, (float)x, (float)y) - 0.5f);
            } else if (kind == kDetailMetal) {
                v = 0.7f * DetailNoise(lattices[3], 64, (float)x, y * 0.0625f) +
                    0.3f * DetailNoise(lattices[3], 64, (float)x, (float)y);
            } else {
                v = 0.15f * DetailNoise(lattices[0], 8, (float)x, (float)y) +
                    0.25f * DetailNoise(lattices[1], 16, (float)x, (float)y) +
                    0.3f * DetailNoise(lattices[2], 32, (float)x, (float)y) +
                    0.3f * DetailNoise(lattices[3], 64, (float)x, (float)y);
            }
            value[(size_t)y * n + x] = v;
            sum += v;
            sum2 += (double)v * v;
        }
    }
    // Normalise to mean 0.5, standard deviation 0.15.
    const float mean = (float)(sum / value.size());
    const float deviation = sqrtf((float)(sum2 / value.size()) - mean * mean);
    std::vector<unsigned int> rgba((size_t)n * n);
    for (size_t k = 0; k < rgba.size(); ++k) {
        float v = 0.5f + (value[k] - mean) / (deviation > 1e-4f ? deviation : 1e-4f) * 0.15f;
        if (v < 0.0f) v = 0.0f;
        if (v > 1.0f) v = 1.0f;
        const unsigned int g = (unsigned int)(v * 255.0f + 0.5f);
        rgba[k] = 0xFF000000u | (g << 16) | (g << 8) | g;
    }
    return Marni_DX()->CreateTextureMipmapped(n, n, rgba.data());
}

int DetailClass(const char* material)
{
    static const char* const kWood[] = { "wood", "plank", "door", "stair", "table", "book", "shelf", "frame" };
    // Wallpaper reads as paper (the fine speckle), not woven cloth.
    static const char* const kFabric[] = { "carpet", "rug", "velvet", "cloth", "curtain", "bed", "sofa" };
    static const char* const kMetal[] = { "iron", "steel", "brass", "metal", "lift" };
    for (size_t i = 0; i < sizeof(kWood) / sizeof(kWood[0]); ++i)
        if (strstr(material, kWood[i]) != NULL) return kDetailWood;
    for (size_t i = 0; i < sizeof(kFabric) / sizeof(kFabric[0]); ++i)
        if (strstr(material, kFabric[i]) != NULL) return kDetailFabric;
    for (size_t i = 0; i < sizeof(kMetal) / sizeof(kMetal[0]); ++i)
        if (strstr(material, kMetal[i]) != NULL) return kDetailMetal;
    return kDetailGeneric;
}

const MaterialPatch* FindPatch(const std::vector<MaterialPatch>& patches, int index)
{
    for (size_t k = 0; index >= 0 && k < patches.size(); ++k)
        if (patches[k].index == index) return &patches[k];
    return NULL;
}

// A seamless tile of the room's own art for one material: the square the
// projection tool chose (where a camera sees the material squarely) is
// resampled from that camera's background - HD when a pack provides it -
// its large-scale lighting is flattened (the faces' vertex colours light it
// again), and it is mirrored into a 2x2 block so it repeats without seams.
MarniHandle BuildPatchTexture(const MaterialPatch& patch, const std::vector<unsigned int>& image,
                              int width, int height, float* density)
{
    RoomCameraBasis basis;
    float focal = 0.0f;
    if (!RdtCameraBasis(patch.camera, &basis, &focal)) return MARNI_NULL_HANDLE;
    const float scaleX = width / 320.0f, scaleY = height / 240.0f;
    float corners[3][2];
    const float* points[3] = { patch.origin, patch.a, patch.b };
    for (int c = 0; c < 3; ++c) {
        float view[3] = { 0, 0, 0 };
        for (int axis = 0; axis < 3; ++axis) {
            const float d = points[c][axis] - basis.from[axis];
            view[0] += basis.right[axis] * d;
            view[1] += basis.down[axis] * d;
            view[2] += basis.forward[axis] * d;
        }
        if (view[2] < 1.0f) return MARNI_NULL_HANDLE;
        corners[c][0] = (view[0] / view[2] * focal + 160.0f) * scaleX;
        corners[c][1] = (view[1] / view[2] * focal + 120.0f) * scaleY;
    }
    const float sideA = hypotf(corners[1][0] - corners[0][0], corners[1][1] - corners[0][1]);
    const float sideB = hypotf(corners[2][0] - corners[0][0], corners[2][1] - corners[0][1]);
    int n = 32;
    while (n < 512 && n < (int)(sideA > sideB ? sideA : sideB)) n *= 2;

    // Resample through the camera's projection (bilinear).
    std::vector<float> tile((size_t)n * n * 3);
    for (int j = 0; j < n; ++j) {
        for (int i = 0; i < n; ++i) {
            const float s = (i + 0.5f) / n, t = (j + 0.5f) / n;
            float p[3], view[3] = { 0, 0, 0 };
            for (int axis = 0; axis < 3; ++axis) {
                p[axis] = patch.origin[axis] + s * (patch.a[axis] - patch.origin[axis]) +
                          t * (patch.b[axis] - patch.origin[axis]);
            }
            for (int axis = 0; axis < 3; ++axis) {
                const float d = p[axis] - basis.from[axis];
                view[0] += basis.right[axis] * d;
                view[1] += basis.down[axis] * d;
                view[2] += basis.forward[axis] * d;
            }
            float x = (view[0] / view[2] * focal + 160.0f) * scaleX - 0.5f;
            float y = (view[1] / view[2] * focal + 120.0f) * scaleY - 0.5f;
            if (x < 0.0f) x = 0.0f;
            if (y < 0.0f) y = 0.0f;
            if (x > width - 1.001f) x = width - 1.001f;
            if (y > height - 1.001f) y = height - 1.001f;
            const int x0 = (int)x, y0 = (int)y;
            const float fx = x - x0, fy = y - y0;
            for (int ch = 0; ch < 3; ++ch) {
                const int shift = ch * 8;
                const float c00 = (float)((image[(size_t)y0 * width + x0] >> shift) & 0xFF);
                const float c10 = (float)((image[(size_t)y0 * width + x0 + 1] >> shift) & 0xFF);
                const float c01 = (float)((image[(size_t)(y0 + 1) * width + x0] >> shift) & 0xFF);
                const float c11 = (float)((image[(size_t)(y0 + 1) * width + x0 + 1] >> shift) & 0xFF);
                tile[((size_t)j * n + i) * 3 + ch] =
                    (c00 * (1 - fx) + c10 * fx) * (1 - fy) + (c01 * (1 - fx) + c11 * fx) * fy;
            }
        }
    }

    // Flatten lighting: divide by a wide box blur of the luminance (mirrored
    // at the borders, as the tile will be) and restore the mean.
    std::vector<float> lum((size_t)n * n), blur((size_t)n * n), row((size_t)n * n);
    double total = 0.0;
    for (size_t k = 0; k < lum.size(); ++k) {
        lum[k] = 0.299f * tile[k * 3] + 0.587f * tile[k * 3 + 1] + 0.114f * tile[k * 3 + 2];
        total += lum[k];
    }
    const float mean = (float)(total / lum.size());
    const int radius = n / 4;
    for (int pass = 0; pass < 2; ++pass) {
        const std::vector<float>& src = pass == 0 ? lum : row;
        std::vector<float>& dst = pass == 0 ? row : blur;
        for (int j = 0; j < n; ++j) {
            for (int i = 0; i < n; ++i) {
                float sum = 0.0f;
                for (int k = -radius; k <= radius; ++k) {
                    int q = (pass == 0 ? i : j) + k;
                    if (q < 0) q = -q - 1;
                    if (q >= n) q = 2 * n - q - 1;
                    sum += pass == 0 ? src[(size_t)j * n + q] : src[(size_t)q * n + i];
                }
                dst[(size_t)j * n + i] = sum / (2 * radius + 1);
            }
        }
    }
    std::vector<unsigned int> rgba((size_t)4 * n * n);
    for (int j = 0; j < 2 * n; ++j) {
        const int sj = j < n ? j : 2 * n - 1 - j;
        for (int i = 0; i < 2 * n; ++i) {
            const int si = i < n ? i : 2 * n - 1 - i;
            const size_t k = (size_t)sj * n + si;
            float factor = mean / (blur[k] > 1.0f ? blur[k] : 1.0f);
            if (factor < 0.5f) factor = 0.5f;
            if (factor > 2.0f) factor = 2.0f;
            unsigned int out = 0xFF000000u;
            for (int ch = 0; ch < 3; ++ch) {
                float v = tile[k * 3 + ch] * factor;
                if (v > 255.0f) v = 255.0f;
                out |= (unsigned int)v << (ch * 8);
            }
            rgba[(size_t)j * 2 * n + i] = out;
        }
    }
    // Texels per unit: n across the patch's side, but never more than the
    // background itself had there.
    *density = (sideA < sideB ? sideA : sideB) / patch.side;
    return Marni_DX()->CreateTextureMipmapped(2 * n, 2 * n, rgba.data());
}

void LoadDeferredProjectionTexture(int camera)
{
    if(camera<0 || camera>=32 || !(s_deferredProjectionCameras&(1u<<camera)))return;
    s_deferredProjectionCameras&=~(1u<<camera);
    std::vector<unsigned int> image;int width=0,height=0;
    if(DecodeBackground(camera,&image,&width,&height)){
        s_backgroundScale[camera]=width/320.0f;
        s_projectionTextures[camera]=Marni_DX()->CreateTexture(width,height,32,image.data(),NULL,NULL);
    }
}

// Port-only: how much of any light a corner's surroundings let in, as a factor
// on the vertex colour. The shader's own occlusion only weighs the ambient
// term, a tenth of the light in a lit hall: its corners, the feet of its walls
// and the joints of its stairs came out as bright as open floor.
float ContactShade(float ao, float emission)
{
    if (emission > 0.0f || ao >= 1.0f) return 1.0f;
    static const float amount = getenv("RE1_CONTACT_SHADE") ? (float)atof(getenv("RE1_CONTACT_SHADE")) : 0.6f;
    return powf(1.0f - amount * (1.0f - ao), 1.0f / 2.2f);
}

// The wind's reach at a corner travels in the tile coordinates, which leaf cards
// do not use (the mesh vertex shader reads it for cut-out draws only).
float CardSway(const Triangle& t, const Material& m, int k)
{
    return ModernLight::foliageSway(m.name, t.v[k].v, (t.v[0].v + t.v[1].v + t.v[2].v) / 3.0f);
}

// The modern lit path's vertex array (flat normals; the static bake adds its
// normals and occlusion later), as UploadMeshVertices builds it. Pure.
void BuildLitVertices(const std::vector<Triangle>& triangles, const std::vector<Material>& materials,
                      std::vector<MarniMeshVertex>* out, const ModernLight::BakeResult* bake = NULL)
{
    if (bake && bake->corners.size() != triangles.size() * 3) bake = NULL;
    out->assign(triangles.size() * 3, MarniMeshVertex());
    for (size_t i = 0; i < triangles.size(); ++i) {
        const Triangle& t = triangles[i];
        const Material& m = materials[t.material];
        const Tone& tone = MaterialTone(m.name);
        const float e1[3] = { t.v[1].x - t.v[0].x, t.v[1].y - t.v[0].y, t.v[1].z - t.v[0].z };
        const float e2[3] = { t.v[2].x - t.v[0].x, t.v[2].y - t.v[0].y, t.v[2].z - t.v[0].z };
        float n[3] = { e1[1] * e2[2] - e1[2] * e2[1], e1[2] * e2[0] - e1[0] * e2[2], e1[0] * e2[1] - e1[1] * e2[0] };
        const float len = sqrtf(n[0] * n[0] + n[1] * n[1] + n[2] * n[2]);
        if (len > 1e-12f) { n[0] /= len; n[1] /= len; n[2] /= len; }
        for (int k = 0; k < 3; ++k) {
            const Vertex& v = t.v[k];
            const float nx = bake ? bake->corners[i * 3 + k].normal.x : n[0];
            const float ny = bake ? bake->corners[i * 3 + k].normal.y : n[1];
            const float nz = bake ? bake->corners[i * 3 + k].normal.z : n[2];
            const float ao = bake ? bake->corners[i * 3 + k].ao : 1.0f;
            const float shade = ContactShade(ao, m.surface[3]);
            (*out)[i * 3 + k] = { v.x, v.y, v.z, v.u, v.v, m.surface[1] < 0.0f ? CardSway(t, m, k) : v.tu, v.tv, v.du, v.dv,
                                  (m.diffuseMap[0] ? 1.0f : m.r) * shade * tone.r, (m.diffuseMap[0] ? 1.0f : m.g) * shade * tone.g,
                                  (m.diffuseMap[0] ? 1.0f : m.b) * shade * tone.b,
                                  v.a * m.opacity, nx, ny, nz, ao, m.surface[3], v.density };
        }
    }
}
std::vector<MarniMeshVertex> s_stagedLitVertices;
int s_stagedLitBuffer=0;
MarniHandle s_stagedAtlas=0;      // shadow atlas uploaded by Room3D_StagePrepareGpu
bool s_stagedLitBaked=false;
std::unique_ptr<ModernLight::BakeResult> s_stagedBake;   // from a packed room

// The fixed camera a room shows on arrival at (x, z): camera 0's switch
// zones from the RDT file, as check_camera_switch walks them after room_set
// resets to camera 0. For the prefetch thread; the RDT is read, never kept.
// How many fixed cameras a room has (RDT header byte 1), for the prefetch.
int RdtCameraCount(int fileStage, int roomId, int variant)
{
    char relative[128], resolved[520], normalized[520];
    snprintf(relative, sizeof(relative), GAME_DATA_ROOT "stage%x/room%x%02x%d.rdt", fileStage + 1, fileStage + 1, roomId, variant);
    const char* path = ResolveAssetRoot(relative, resolved, sizeof(resolved));
    path = plat_normalize_path(path, normalized, sizeof(normalized));
    FILE* file = fopen(path, "rb");
    if (!file) return 0;
    unsigned char header[2] = {0, 0};
    const size_t got = fread(header, 1, 2, file);
    fclose(file);
    return got == 2 ? (int)header[1] : 0;
}
int ArrivalCameraFromRdt(int fileStage, int roomId, int variant, int x, int z)
{
    char relative[128], resolved[520], normalized[520];
    snprintf(relative, sizeof(relative), GAME_DATA_ROOT "stage%x/room%x%02x%d.rdt", fileStage + 1, fileStage + 1, roomId, variant);
    const char* path = ResolveAssetRoot(relative, resolved, sizeof(resolved));
    path = plat_normalize_path(path, normalized, sizeof(normalized));
    FILE* file = fopen(path, "rb");
    if (!file) return 0;
    std::vector<unsigned char> rdt;
    if (fseek(file, 0, SEEK_END) == 0) {
        const long length = ftell(file);
        if (length > 0x100 && length < 8 * 1024 * 1024 && fseek(file, 0, SEEK_SET) == 0) {
            rdt.resize((size_t)length);
            if (fread(rdt.data(), 1, rdt.size(), file) != rdt.size()) rdt.clear();
        }
    }
    fclose(file);
    if (rdt.empty()) return 0;
    unsigned int zones = 0;
    memcpy(&zones, rdt.data() + 0x48, 4);
    const size_t size = 0x14;
    for (size_t index = 1; (size_t)zones + (index + 1) * size <= rdt.size(); ++index) {
        const unsigned char* zone = rdt.data() + zones + index * size;
        short camTo, camFrom;
        memcpy(&camTo, zone, 2); memcpy(&camFrom, zone + 2, 2);
        if (camFrom != 0) break;
        unsigned short c[8];
        memcpy(c, zone + 4, sizeof(c));
        const int x0 = c[0], y0 = c[1];
        const int dx = x - x0, dz = z - y0;
        const int x1r = c[2] - x0, y1r = c[3] - y0, x3r = c[6] - x0, y3r = c[7] - y0;
        if (x1r * dz > y1r * dx) continue;
        if (x3r * dz < y3r * dx) continue;
        const int x2 = c[4], y2 = c[5];
        const int dx2 = x - x2, dz2 = z - y2;
        const int x1p = c[2] - x2, y1p = c[3] - y2, x3p = c[6] - x2, y3p = c[7] - y2;
        if (x1p * dz2 < y1p * dx2) continue;
        if (x3p * dz2 > y3p * dx2) continue;
        return camTo >= 0 && camTo < 16 ? camTo : 0;
    }
    return 0;
}

// ----------------------------------------------------------- packed rooms --
// roomXXXX.r1m: the parsed room as the loader needs it (triangles, materials
// with library texture names, door leaves, art settings, patches, tints, the
// lighting rig and the baked static lighting), written once by
// tools/room3d_pack.py through the engine's own parser. Loading it is a read
// and an LZ4 inflate: no OBJ text, no PNG decode, no bake, no caches.
//
// Revision 2 stores the same bytes in a quarter of the space (revision 1 still
// loads). Triangle corners repeat, so each distinct one (vertex, normal and
// occlusion) is kept once, in byte planes of the difference to the one before;
// the shadow atlas holds 16-bit distances, kept as differences to their
// neighbours. The LZ4 decoder is the only one needed.
const char kPackedMagic[8] = {'R','1','R','O','O','M','0','1'};
const unsigned int kPackedRevision = 2;
const size_t kVertexWords = sizeof(Vertex) / 4;
const size_t kFaceBytes = sizeof(Triangle) - 3 * sizeof(Vertex);   // material, object, flags
const size_t kAtlasWidth = 6u * ModernLight::ShadowSize;
const size_t kAtlasLight = kAtlasWidth * ModernLight::ShadowSize;  // pixels of one light
static_assert(sizeof(Vertex) == 56 && offsetof(Triangle, material) == 168, "packed room layout");
// The packer puts LZ4's slow, tighter compressor here; the format is the same.
int (*s_packCompress)(const char*, char*, int, int) = LZ4_compress_default;

// Triangles, and the bake's corners when there are any, as described above:
// one code per corner (0 = the next new one, else how far back), the distinct
// corners, then what each face carries.
std::vector<unsigned char> EncodeMesh(const std::vector<Triangle>& triangles, const std::vector<ModernLight::BakeCorner>* corners,
                                      unsigned int* distinct)
{
    const size_t words = kVertexWords + (corners ? 4 : 0), count = triangles.size() * 3;
    std::vector<unsigned int> values, codes(count);
    std::map<std::array<unsigned int, kVertexWords + 4>, unsigned int> seen;
    for (size_t i = 0; i < count; ++i) {
        std::array<unsigned int, kVertexWords + 4> key = {};
        memcpy(key.data(), &triangles[i / 3].v[i % 3], sizeof(Vertex));
        if (corners) memcpy(key.data() + kVertexWords, &(*corners)[i], 16);
        const unsigned int next = (unsigned int)seen.size();
        const auto found = seen.emplace(key, next);
        codes[i] = next - found.first->second;
        if (found.second) values.insert(values.end(), key.begin(), key.begin() + words);
    }
    const size_t n = seen.size();
    *distinct = (unsigned int)n;
    std::vector<unsigned char> out;
    out.reserve(count * 4 + n * words * 4 + triangles.size() * kFaceBytes);
    for (int b = 0; b < 32; b += 8) for (unsigned int code : codes) out.push_back((unsigned char)(code >> b));
    for (size_t w = 0; w < words; ++w) for (int b = 0; b < 32; b += 8) for (size_t i = 0; i < n; ++i)
        out.push_back((unsigned char)((values[i * words + w] ^ (i ? values[(i - 1) * words + w] : 0u)) >> b));
    for (size_t b = 0; b < kFaceBytes; ++b) for (const Triangle& t : triangles) out.push_back(((const unsigned char*)&t.material)[b]);
    return out;
}
bool DecodeMesh(const std::vector<unsigned char>& in, size_t faces, size_t distinct, std::vector<Triangle>* triangles,
                std::vector<ModernLight::BakeCorner>* corners)
{
    const size_t words = kVertexWords + (corners ? 4 : 0), count = faces * 3;
    if (distinct == 0 || distinct > count || in.size() != count * 4 + distinct * words * 4 + faces * kFaceBytes) return false;
    std::vector<unsigned int> values(distinct * words);
    const unsigned char* p = in.data() + count * 4;
    unsigned int last[kVertexWords + 4] = {};
    for (size_t start = 0; start < distinct; start += 256) {   // a few corners at a time: they stay in the CPU's cache
        const size_t end = std::min(distinct, start + 256);
        for (size_t w = 0; w < words; ++w) {
            const unsigned char *b0 = p + w * 4 * distinct, *b1 = b0 + distinct, *b2 = b1 + distinct, *b3 = b2 + distinct;
            unsigned int value = last[w];
            for (size_t i = start; i < end; ++i) {
                value ^= b0[i] | (unsigned int)b1[i] << 8 | (unsigned int)b2[i] << 16 | (unsigned int)b3[i] << 24;
                values[i * words + w] = value;
            }
            last[w] = value;
        }
    }
    p += words * 4 * distinct;
    triangles->resize(faces);
    if (corners) corners->resize(count);
    const unsigned char* c = in.data();
    unsigned int next = 0;
    for (size_t i = 0; i < count; ++i) {
        const unsigned int code = c[i] | (unsigned int)c[count + i] << 8 | (unsigned int)c[2 * count + i] << 16 | (unsigned int)c[3 * count + i] << 24;
        if (code > next || (code == 0 && next >= distinct)) return false;
        const unsigned int* from = &values[(next - code) * words];
        if (code == 0) ++next;
        memcpy(&(*triangles)[i / 3].v[i % 3], from, sizeof(Vertex));
        if (corners) memcpy(&(*corners)[i], from + kVertexWords, 16);
    }
    for (size_t b = 0; b < kFaceBytes; ++b, p += faces) for (size_t i = 0; i < faces; ++i) ((unsigned char*)&(*triangles)[i].material)[b] = p[i];
    return true;
}

// The atlas's lights, one byte each (1 = casts no shadow, all white), then the
// distances of the others: high bytes, low bytes. False when a pixel is
// neither, which the baker never writes; the atlas is then stored as it is.
bool EncodeAtlas(const unsigned char* rgba, size_t lights, std::vector<unsigned char>* out)
{
    std::vector<unsigned char> kind(lights);
    std::vector<unsigned short> steps;
    for (size_t l = 0; l < lights; ++l) {
        const unsigned char* p = rgba + l * kAtlasLight * 4;
        kind[l] = std::all_of(p, p + kAtlasLight * 4, [](unsigned char v) { return v == 255; }) ? 1 : 0;
        if (kind[l]) continue;
        for (size_t i = 0; i < kAtlasLight; ++i) if (p[i * 4 + 2] != 0 || p[i * 4 + 3] != 255) return false;
        auto at = [&](size_t x, size_t y) { const unsigned char* q = p + (y * kAtlasWidth + x) * 4; return (int)(q[0] << 8 | q[1]); };
        for (size_t y = 0; y < (size_t)ModernLight::ShadowSize; ++y) for (size_t x = 0; x < kAtlasWidth; ++x) {
            const int guess = (x ? at(x - 1, y) : 0) + (y ? at(x, y - 1) : 0) - (x && y ? at(x - 1, y - 1) : 0);
            const unsigned int step = (unsigned int)(at(x, y) - guess) & 0xffffu;
            steps.push_back((unsigned short)((step << 1 ^ (step & 0x8000u ? 0xffffu : 0u)) & 0xffffu));   // small either way
        }
    }
    *out = kind;
    for (unsigned short v : steps) out->push_back((unsigned char)(v >> 8));
    for (unsigned short v : steps) out->push_back((unsigned char)v);
    return true;
}
bool DecodeAtlas(const std::vector<unsigned char>& in, size_t lights, unsigned char* rgba)   // rgba: all white
{
    if (in.size() < lights) return false;
    const size_t pixels = (size_t)std::count(in.begin(), in.begin() + lights, (unsigned char)0) * kAtlasLight;
    if (in.size() != lights + pixels * 2) return false;
    const unsigned char* high = in.data() + lights;
    const unsigned char* low = high + pixels;
    std::vector<unsigned short> above(kAtlasWidth);
    for (size_t l = 0; l < lights; ++l) {
        if (in[l]) continue;
        unsigned char* p = rgba + l * kAtlasLight * 4;
        std::fill(above.begin(), above.end(), (unsigned short)0);
        for (int y = 0; y < ModernLight::ShadowSize; ++y) {
            unsigned int row = 0;   // the sum of this row's steps: the left pixel minus the one above it
            for (size_t x = 0; x < kAtlasWidth; ++x, p += 4) {
                const unsigned int v = (unsigned int)*high++ << 8 | *low++;
                row += v >> 1 ^ (0u - (v & 1u));
                const unsigned int z = (above[x] + row) & 0xffffu;
                above[x] = (unsigned short)z;
                p[0] = (unsigned char)(z >> 8); p[1] = (unsigned char)z; p[2] = 0;
            }
        }
    }
    return true;
}
struct PackedWriter {
    std::vector<unsigned char> bytes;
    void raw(const void* data, size_t size) { const unsigned char* p = (const unsigned char*)data; bytes.insert(bytes.end(), p, p + size); }
    void u32(unsigned int v) { raw(&v, 4); }
    void f32(float v) { raw(&v, 4); }
    void str(const std::string& v) { u32((unsigned int)v.size()); raw(v.data(), v.size()); }
    void block(const void* data, size_t size) {   // LZ4 framed: raw size, packed size, payload
        const int bound = LZ4_compressBound((int)size);
        std::vector<char> packed((size_t)std::max(bound, 1));
        const int n = size ? s_packCompress((const char*)data, packed.data(), (int)size, bound) : 0;
        u32((unsigned int)size); u32((unsigned int)n); raw(packed.data(), (size_t)n);
    }
};
struct PackedReader {
    const unsigned char* p; size_t left; bool ok = true;
    bool take(void* out, size_t size) { if (size > left) { ok = false; return false; } memcpy(out, p, size); p += size; left -= size; return true; }
    unsigned int u32() { unsigned int v = 0; take(&v, 4); return v; }
    float f32() { float v = 0; take(&v, 4); return v; }
    std::string str() { const unsigned int n = u32(); if (n > left) { ok = false; return std::string(); } std::string v((const char*)p, n); p += n; left -= n; return v; }
    bool block(std::vector<unsigned char>* out, size_t expectedSize, size_t limit = 256u * 1024u * 1024u) {
        const unsigned int size = u32(), packed = u32();
        if (!ok || packed > left || size > limit || (expectedSize && size != expectedSize)) { ok = false; return false; }
        out->resize(size);
        const int n = size ? LZ4_decompress_safe((const char*)p, (char*)out->data(), (int)packed, (int)size) : 0;
        p += packed; left -= packed;
        if (n != (int)size) { ok = false; return false; }
        return true;
    }
};
bool WritePackedRoom(const char* path, const RoomParse& room, const ModernLight::BakeResult* bake)
{
    PackedWriter w;
    w.raw(kPackedMagic, 8);
    w.u32(kPackedRevision);
    w.u32(room.fingerprint);                   // the source OBJ's FNV-1a (stair profiles bind to it)
    w.u32((unsigned int)sizeof(Triangle));
    w.raw(&room.art, sizeof(RoomArt));
    w.u32(room.hasProjection ? 1u : 0u); w.u32((unsigned int)room.projectionFaces); w.u32((unsigned int)room.faceIndex);
    w.u32((unsigned int)room.materials.size());
    for (const Material& m : room.materials) {
        w.raw(m.name, sizeof(m.name)); w.raw(m.diffuseMap, sizeof(m.diffuseMap));
        w.f32(m.r); w.f32(m.g); w.f32(m.b); w.f32(m.opacity); w.u32((unsigned int)m.sampler);
        for (int k = 0; k < 4; ++k) w.f32(m.surface[k]);
        w.u32(m.hasDiffuseColor ? 1u : 0u); w.u32(m.used ? 1u : 0u);
    }
    w.u32((unsigned int)room.triangles.size());
    const bool withBake = bake && !bake->failed && bake->corners.size() == room.triangles.size() * 3;
    unsigned int distinct = 0;
    const std::vector<unsigned char> mesh = EncodeMesh(room.triangles, withBake ? &bake->corners : nullptr, &distinct);
    w.u32(withBake ? 1u : 0u); w.u32(distinct);
    w.block(mesh.data(), mesh.size());
    w.u32((unsigned int)room.doorBoxes.size());
    for (const DoorBox& b : room.doorBoxes) { w.u32((unsigned int)b.index); for (int k = 0; k < 3; ++k) w.f32(b.min[k]); for (int k = 0; k < 3; ++k) w.f32(b.max[k]); }
    w.u32((unsigned int)room.tints.size());
    for (const MaterialTint& t : room.tints) { w.str(t.material); w.f32(t.r); w.f32(t.g); w.f32(t.b); }
    w.u32((unsigned int)room.patches.size());
    for (const MaterialPatch& m : room.patches) {
        w.u32((unsigned int)m.index); w.str(m.material); w.u32((unsigned int)m.camera); w.f32(m.side);
        for (int k = 0; k < 3; ++k) w.f32(m.origin[k]); for (int k = 0; k < 3; ++k) w.f32(m.a[k]);
        for (int k = 0; k < 3; ++k) w.f32(m.b[k]); for (int k = 0; k < 3; ++k) w.f32(m.tint[k]);
    }
    w.u32(room.lightsPresent ? 1u : 0u); w.str(room.lightsRig);
    if (withBake) {
        // Trailing unused light rows of the shadow atlas are white: store only up to the last used row.
        const size_t lightBytes = kAtlasLight * 4;
        size_t stored = bake->atlas.size();
        while (stored >= lightBytes && std::all_of(bake->atlas.begin() + stored - lightBytes, bake->atlas.begin() + stored, [](unsigned char v) { return v == 255; })) stored -= lightBytes;
        std::vector<unsigned char> steps;
        const bool distances = EncodeAtlas(bake->atlas.data(), stored / lightBytes, &steps);
        w.u32((unsigned int)bake->atlas.size()); w.u32((unsigned int)stored); w.u32(distances ? 1u : 0u);
        if (distances) w.block(steps.data(), steps.size());
        else w.block(bake->atlas.data(), stored);
    }
    if (!room.levels.empty()) {   // optional tail: most rooms have none
        w.u32((unsigned int)room.levels.size());
        w.raw(room.levels.data(), room.levels.size() * sizeof(SurfaceLevel));
    }
    FILE* f = fopen(path, "wb");
    if (!f) return false;
    const bool ok = fwrite(w.bytes.data(), 1, w.bytes.size(), f) == w.bytes.size();
    return fclose(f) == 0 && ok;
}
bool ReadPackedHeader(const char* path, unsigned int* fingerprint)
{
    FILE* f = fopen(path, "rb"); if (!f) return false;
    unsigned char head[16]; const bool ok = fread(head, 1, 16, f) == 16 && memcmp(head, kPackedMagic, 8) == 0; fclose(f);
    if (ok) memcpy(fingerprint, head + 12, 4);
    return ok;
}
bool ReadPackedRoom(const char* path, RoomParse* out)
{
    std::vector<unsigned char> file;
    FILE* f = fopen(path, "rb"); if (!f) return false;
    if (fseek(f, 0, SEEK_END) == 0) { const long n = ftell(f); if (n > 16 && n < 512 * 1024 * 1024 && fseek(f, 0, SEEK_SET) == 0) { file.resize((size_t)n); if (fread(file.data(), 1, file.size(), f) != file.size()) file.clear(); } }
    fclose(f);
    if (file.empty()) return false;
    PackedReader r = { file.data(), file.size() };
    char magic[8]; r.take(magic, 8);
    if (!r.ok || memcmp(magic, kPackedMagic, 8) != 0) return false;
    const unsigned int revision = r.u32();
    if (revision != 1 && revision != kPackedRevision) return false;
    out->fingerprint = r.u32();
    if (r.u32() != (unsigned int)sizeof(Triangle)) return false;
    r.take(&out->art, sizeof(RoomArt));
    out->hasProjection = r.u32() != 0; out->projectionFaces = r.u32(); out->faceIndex = r.u32();
    const unsigned int materials = r.u32();
    if (!r.ok || materials > kMaxMaterials) return false;
    out->materials.resize(materials);
    for (Material& m : out->materials) {
        m = Material();
        r.take(m.name, sizeof(m.name)); r.take(m.diffuseMap, sizeof(m.diffuseMap));
        m.name[sizeof(m.name) - 1] = 0; m.diffuseMap[sizeof(m.diffuseMap) - 1] = 0;
        m.r = r.f32(); m.g = r.f32(); m.b = r.f32(); m.opacity = r.f32(); m.sampler = (MarniSampler)r.u32();
        for (int k = 0; k < 4; ++k) m.surface[k] = r.f32();
        m.hasDiffuseColor = r.u32() != 0; m.used = r.u32() != 0; m.texture = MARNI_NULL_HANDLE;
    }
    const unsigned int triangles = r.u32();
    if (!r.ok || triangles == 0 || triangles > kMaxTriangles) return false;
    std::unique_ptr<ModernLight::BakeResult> bake;
    std::vector<unsigned char> raw;
    if (revision == 1) {
        if (!r.block(&raw, (size_t)triangles * sizeof(Triangle))) return false;
        out->triangles.resize(triangles);
        memcpy(out->triangles.data(), raw.data(), raw.size());
    } else {
        if (r.u32() != 0) bake.reset(new ModernLight::BakeResult());
        const unsigned int distinct = r.u32();
        if (!r.block(&raw, 0) || !DecodeMesh(raw, triangles, distinct, &out->triangles, bake ? &bake->corners : nullptr)) return false;
    }
    for (const Triangle& t : out->triangles) if (t.material < 0 || (size_t)t.material >= out->materials.size()) return false;
    const unsigned int doors = r.u32(); if (!r.ok || doors > 64) return false;
    out->doorBoxes.resize(doors);
    for (DoorBox& b : out->doorBoxes) { b.index = (int)r.u32(); for (int k = 0; k < 3; ++k) b.min[k] = r.f32(); for (int k = 0; k < 3; ++k) b.max[k] = r.f32(); }
    const unsigned int tints = r.u32(); if (!r.ok || tints > 1024) return false;
    out->tints.resize(tints);
    for (MaterialTint& t : out->tints) { t.material = r.str(); t.r = r.f32(); t.g = r.f32(); t.b = r.f32(); }
    const unsigned int patches = r.u32(); if (!r.ok || patches > 1024) return false;
    out->patches.resize(patches);
    for (MaterialPatch& m : out->patches) {
        m.index = (int)r.u32(); m.material = r.str(); m.camera = (int)r.u32(); m.side = r.f32();
        for (int k = 0; k < 3; ++k) m.origin[k] = r.f32(); for (int k = 0; k < 3; ++k) m.a[k] = r.f32();
        for (int k = 0; k < 3; ++k) m.b[k] = r.f32(); for (int k = 0; k < 3; ++k) m.tint[k] = r.f32();
    }
    out->lightsPresent = r.u32() != 0; out->lightsRig = r.str();
    if (revision == 1 && r.u32() != 0 && r.ok) {
        bake.reset(new ModernLight::BakeResult());
        if (!r.block(&raw, (size_t)triangles * 3 * sizeof(ModernLight::BakeCorner))) return false;
        bake->corners.resize((size_t)triangles * 3);
        memcpy(bake->corners.data(), raw.data(), raw.size());
    }
    if (bake) {
        const size_t lightBytes = kAtlasLight * 4;
        const unsigned int atlasSize = r.u32();
        const unsigned int stored = revision == 1 ? 0u : r.u32();
        const bool distances = revision != 1 && r.u32() == 1;
        if (!r.block(&raw, 0) || atlasSize != lightBytes * ModernLight::MaxLights || stored > atlasSize || stored % lightBytes) return false;
        bake->atlas.assign(atlasSize, 255);
        if (distances) {
            if (!DecodeAtlas(raw, stored / lightBytes, bake->atlas.data())) return false;
        } else {
            if (raw.size() > atlasSize) return false;
            memcpy(bake->atlas.data(), raw.data(), raw.size());
        }
        bake->cached = true;
        out->bake = std::move(bake);
    }
    if (r.ok && r.left > 0) {
        const unsigned int levels = r.u32();
        if (!r.ok || levels > 8) return false;
        out->levels.resize(levels);
        r.take(out->levels.data(), levels * sizeof(SurfaceLevel));
        for (SurfaceLevel& level : out->levels) level.material[sizeof(level.material) - 1] = 0;
    }
    if (!r.ok) return false;
    out->packed = true;
    return true;
}

// Port-only experiment ([Game] RoomHeightScale): the rooms' plans cannot
// change (collision, enemies, door and camera zones are RDT data), but
// everything above the walk floors can rise. A vertex of the shell (walls,
// ceilings, doors, galleries, stairs) keeps its first 600 units above the
// floor under it (risers, skirting) and the rest is multiplied; under an
// upper floor it stops below that floor so a lower storey never pokes
// through a gallery. Props keep their shape: one standing on the floor
// (a table, a clock) stays as authored, one hanging or mounted higher (a
// chandelier, a painting, a sconce) moves rigidly by the shell's rise at
// its top, so it stays where it was on the wall or the ceiling.
void StretchRoomHeight(RoomParse* out, float scale)
{
    if (scale <= 1.001f || out->triangles.empty()) return;
    std::vector<Triangle> floors;
    for (const Triangle& t : out->triangles) if (t.walkSurface) floors.push_back(t);
    if (floors.empty()) return;
    RayGrid grid;
    BuildRayGrid(floors, &grid);
    float lowest = -1e9f;   // the room's lowest floor (largest y; -Y is up)
    for (const Triangle& t : floors) for (int k = 0; k < 3; ++k) lowest = std::fmax(lowest, t.v[k].y);
    // The room's storey levels: distinct walk-surface heights (300 apart).
    // A point with no walk surface near it in plan (a door or a painting in
    // a perimeter wall, a rail beside a flight) measures from the storey
    // level nearest below it, never from the lowest floor: that put the
    // gallery's doors, pictures and balustrade a storey too high.
    std::vector<float> levels;
    {
        std::vector<float> heights;
        for (const Triangle& t : floors) for (int k = 0; k < 3; ++k) heights.push_back(t.v[k].y);
        std::sort(heights.begin(), heights.end());
        for (size_t i = 0; i < heights.size(); ++i)
            if (levels.empty() || heights[i] - levels.back() > 300.0f) levels.push_back(heights[i]);
    }
    const float kReach = 350.0f;   // a wall-mounted point sits this far outside the floor it belongs to
    auto nearTriangle = [](const Triangle& t, float x, float z, float reach, float* fy) {
        const Vertex& a = t.v[0]; const Vertex& b = t.v[1]; const Vertex& d = t.v[2];
        const float den = (b.z - d.z) * (a.x - d.x) + (d.x - b.x) * (a.z - d.z);
        if (fabsf(den) < 1e-6f) return false;
        float wa = ((b.z - d.z) * (x - d.x) + (d.x - b.x) * (z - d.z)) / den;
        float wb = ((d.z - a.z) * (x - d.x) + (a.x - d.x) * (z - d.z)) / den;
        float wc = 1.0f - wa - wb;
        if (wa < 0.0f || wb < 0.0f || wc < 0.0f) {
            // outside: the closest point on the triangle's edges, within reach
            float best = 1e30f; float bx = x, bz = z;
            const Vertex* e[3][2] = { { &a, &b }, { &b, &d }, { &d, &a } };
            for (int i = 0; i < 3; ++i) {
                const float ex = e[i][1]->x - e[i][0]->x, ez = e[i][1]->z - e[i][0]->z;
                const float l2 = ex * ex + ez * ez;
                float s = l2 > 1e-6f ? ((x - e[i][0]->x) * ex + (z - e[i][0]->z) * ez) / l2 : 0.0f;
                s = s < 0.0f ? 0.0f : (s > 1.0f ? 1.0f : s);
                const float px = e[i][0]->x + ex * s, pz = e[i][0]->z + ez * s;
                const float d2 = (px - x) * (px - x) + (pz - z) * (pz - z);
                if (d2 < best) { best = d2; bx = px; bz = pz; }
            }
            if (best > reach * reach) return false;
            wa = ((b.z - d.z) * (bx - d.x) + (d.x - b.x) * (bz - d.z)) / den;
            wb = ((d.z - a.z) * (bx - d.x) + (a.x - d.x) * (bz - d.z)) / den;
            wc = 1.0f - wa - wb;
        }
        *fy = wa * a.y + wb * b.y + wc * d.y;
        return true;
    };
    auto floorsAt = [&](float x, float z, float y, float* below, float* above) {
        *below = lowest; *above = -1e9f;
        bool found = false;
        if (!grid.items.empty()) {
            const int cx = (int)floorf((x - grid.minX) / grid.cell), cz = (int)floorf((z - grid.minZ) / grid.cell);
            for (int dz = -1; dz <= 1; ++dz) for (int dx = -1; dx <= 1; ++dx) {
                const int ix = cx + dx, iz = cz + dz;
                if (ix < 0 || iz < 0 || ix >= grid.nx || iz >= grid.nz) continue;
                const int c = iz * grid.nx + ix;
                for (unsigned int k = grid.start[c]; k < grid.start[c + 1]; ++k) {
                    const Triangle& t = floors[grid.items[k]];
                    float fy;
                    if (!nearTriangle(t, x, z, kReach, &fy)) continue;
                    if (fy >= y - 60.0f) { if (!found || fy < *below) { *below = fy; found = true; } }
                    else if (fy > *above) *above = fy;
                }
            }
        }
        if (found) return;
        // no floor near in plan: the storey level nearest below
        for (size_t i = 0; i < levels.size(); ++i)
            if (levels[i] >= y - 60.0f) { *below = levels[i]; break; }   // levels ascend in y (top storey first)
    };
    const float keep = 600.0f;
    auto stretchAt = [&](float h, float below, float above) {   // the shell rule
        if (h <= keep) return h;
        float stretched = keep + (h - keep) * scale;
        if (above > -1e8f) stretched = std::fmin(stretched, (below - above) - 40.0f);
        return stretched < h ? h : stretched;
    };
    struct Extent { float top = 1e9f, bottom = -1e9f, x = 0.0f, z = 0.0f; int count = 0; };
    std::map<unsigned int, Extent> props;
    for (const Triangle& t : out->triangles) {
        if (t.shell || t.walkSurface) continue;
        Extent& e = props[t.object];
        for (int k = 0; k < 3; ++k) {
            e.top = std::fmin(e.top, t.v[k].y); e.bottom = std::fmax(e.bottom, t.v[k].y);
            e.x += t.v[k].x; e.z += t.v[k].z; ++e.count;
        }
    }
    std::map<unsigned int, float> shift;   // a prop's rigid rise (-Y up: negative)
    for (std::map<unsigned int, Extent>::const_iterator it = props.begin(); it != props.end(); ++it) {
        const Extent& e = it->second;
        float below, above;
        floorsAt(e.x / (float)e.count, e.z / (float)e.count, e.bottom, &below, &above);
        const float bottom = below - e.bottom, top = below - e.top;
        shift[it->first] = bottom <= 700.0f ? 0.0f : -(stretchAt(top, below, above) - top);
    }
    for (Triangle& t : out->triangles) {
        if (t.walkSurface) continue;
        if (!t.shell) {
            const float rise = shift[t.object];
            for (int k = 0; k < 3; ++k) t.v[k].y += rise;
            continue;
        }
        for (int k = 0; k < 3; ++k) {
            Vertex& v = t.v[k];
            float below, above;
            floorsAt(v.x, v.z, v.y, &below, &above);
            const float h = below - v.y;           // height above the floor under it
            if (h <= keep) continue;
            v.y = below - stretchAt(h, below, above);
        }
    }
}

// The parse steps shared by the OBJ and packed paths: textures, the ray
// grid and the staged modern vertex array.
bool FinishParse(RoomParse* out, std::atomic<bool>* cancel)
{
    DecodeMaterialTextures(out, cancel);
    if (cancel && cancel->load()) return false;
    StretchRoomHeight(out, g_roomHeightScale);
    if (cancel && cancel->load()) return false;
    BuildRayGrid(out->triangles, &out->grid);
    if (cancel && cancel->load()) return false;
    // Only when no face takes projected or tiled art (those get their UVs,
    // colours and detail grain at install, after the backgrounds decode).
    bool artFree = out->lightsPresent;
    for (size_t i = 0; artFree && i < out->triangles.size(); ++i)
        artFree = out->triangles[i].projection < 0 && out->triangles[i].patch < 0;
    if (artFree) {
        ModernLight::Scene scene;
        if (scene.parse(out->lightsRig)) {
            BuildLitVertices(out->triangles, out->materials, &out->litVertices, out->bake.get());
            out->litVerticesBaked = out->bake != nullptr && out->bake->corners.size() == out->triangles.size() * 3;
        }
    }
    out->ok = true;
    return true;
}

// Everything a room needs from its files, with no RDT or graphics API use:
// runs synchronously on the game thread, or ahead of time on the prefetch
// thread for the room behind a walked stair. `cancel` aborts a prefetch.
bool ParseRoomFiles(int fileStage, int roomId, int variant, RoomParse* out, std::atomic<bool>* cancel)
{
    out->fileStage = fileStage; out->roomId = roomId; out->variant = variant;
    char relativePath[96];
    sprintf_s(relativePath, sizeof(relativePath), "Stage%X/room%X%02X%d.obj",
              fileStage + 1, fileStage + 1, ModernLayout_FileRoom((unsigned int)fileStage, (unsigned int)roomId), variant);
    std::string requestedPath = GAME_DATA_ROOT;
    requestedPath += relativePath;
    char resolved[520];
    char normalized[520];
    // A packed room (roomXXXX.r1m) replaces the OBJ unless the OBJ is newer
    // (a room re-exported but not yet re-packed keeps loading from text).
    std::string packedRequest = requestedPath.substr(0, requestedPath.size() - 4) + ".r1m";
    char packedResolved[520], packedNormalized[520];
    const char* packedPath = ResolveAssetRoot(packedRequest.c_str(), packedResolved, sizeof(packedResolved));
    packedPath = plat_normalize_path(packedPath, packedNormalized, sizeof(packedNormalized));
    const char* path = ResolveAssetRoot(
        requestedPath.c_str(), resolved, sizeof(resolved));
    path = plat_normalize_path(path, normalized, sizeof(normalized));
    {
        struct stat packedStat, objStat;
        if (!s_ignorePacked && stat(packedPath, &packedStat) == 0 && (stat(path, &objStat) != 0 || objStat.st_mtime <= packedStat.st_mtime)) {
            if (ReadPackedRoom(packedPath, out)) {
                // Old painted doors are flat leaves: at polished wood's gloss one lamp
                // reads as a grey smear across the whole leaf.
                for (Material& m : out->materials) {
                    if (strstr(m.name, "door") && m.surface[0] < 0.7f) m.surface[0] = 0.7f;
                    DefaultSurface(&m);
                }
                size_t sep = std::string(packedPath).find_last_of("/\\");
                out->path = packedPath;
                out->objDirectory = sep == std::string::npos ? std::string() : std::string(packedPath, sep + 1);
                return FinishParse(out, cancel);
            }
            dbg_printf("[room3d] packed room rejected: %s\n", packedPath);
        }
    }

    FILE* file = fopen(path, "rb");
    if (file == NULL) {
        dbg_printf("[room3d] no mesh at %s; keeping original background\n", path);
        return false;
    }
    if (fseek(file, 0, SEEK_END) != 0) { fclose(file); return false; }
    const long length = ftell(file);
    if (length <= 0 || (size_t)length > kMaxObjBytes ||
        fseek(file, 0, SEEK_SET) != 0) {
        fclose(file);
        dbg_printf("[room3d] invalid OBJ size: %s\n", path);
        return false;
    }

    std::string source((size_t)length, '\0');
    const size_t read = fread(&source[0], 1, source.size(), file);
    fclose(file);
    if (read != source.size()) {
        dbg_printf("[room3d] short OBJ read: %s\n", path);
        return false;
    }
    // FNV-1a over the exact OBJ bytes, shared with the navigation exporter.
    // Computed once at room load; the draw/raycast hot paths remain unchanged.
    out->fingerprint = 2166136261u;
    for (size_t i=0;i<source.size();++i)
        out->fingerprint=(out->fingerprint^(unsigned char)source[i])*16777619u;
    if (cancel && cancel->load()) return false;

    std::vector<Vertex> vertices;
    std::vector<Vertex> texcoords;
    std::vector<Triangle>& triangles = out->triangles;
    std::vector<Material>& materials = out->materials;
    std::vector<CameraVisibility> visibility;
    LoadCameraVisibility(path, &visibility, &out->art, &out->levels);
    std::string projection;
    size_t projectionFaces = 0;
    std::vector<MaterialTint>& tints = out->tints;
    std::vector<MaterialPatch>& patches = out->patches;
    std::string tiles, fades;
    const bool hasProjection = LoadProjection(path, &projection, &projectionFaces, &tints,
                                              &patches, &tiles, &fades, &out->art);
    out->hasProjection = hasProjection;
    size_t cornerBase = 0;
    size_t faceIndex = 0;
    unsigned int hiddenCameras = 0;
    unsigned int currentObject = 0;
    bool currentShell = true;   // geometry before any group line is the shell
    bool currentWalkSurface = true;
    int currentDoor = -1;
    std::vector<DoorBox>& doorBoxes = out->doorBoxes;
    static const char kDefaultMaterial[] = "default";
    TextToken currentMaterial = { kDefaultMaterial, sizeof(kDefaultMaterial) - 1 };
    int currentMaterialIndex = -1;
    struct FaceIndex { size_t vertex; size_t texcoord; };
    std::vector<FaceIndex> face;
    face.reserve(8);
    size_t pathSep = std::string(path).find_last_of("/\\");
    const std::string objDirectory = pathSep == std::string::npos
        ? std::string() : std::string(path, pathSep + 1);
    out->path = path;
    out->objDirectory = objDirectory;
    size_t lineNumber = 0;
    size_t lineOffset = 0;
    TextToken line;
    while (NextLine(source, &lineOffset, &line)) {
        ++lineNumber;
        if (cancel && (lineNumber & 4095) == 0 && cancel->load()) return false;
        size_t tokenOffset = 0;
        TextToken kind;
        // Builder object labels are comments, so inspect them before the
        // ordinary token reader (which deliberately stops at '#'). Standard
        // OBJ o/g boundaries below provide an equivalent fallback identity.
        while (tokenOffset < line.size && (line.data[tokenOffset] == ' ' ||
               line.data[tokenOffset] == '\t')) ++tokenOffset;
        if (tokenOffset < line.size && line.data[tokenOffset] == '#') {
            ++tokenOffset;
            if (NextToken(line, &tokenOffset, &kind) && TokenEquals(kind, "obj"))
                ++currentObject;
            continue;
        }
        if (!NextToken(line, &tokenOffset, &kind)) continue;

        if (TokenEquals(kind, "o")) { ++currentObject; continue; }
        if (TokenEquals(kind, "g")) {
            ++currentObject;
            hiddenCameras = 0;
            currentShell = false;
            currentWalkSurface = false;
            currentDoor = -1;
            TextToken group;
            while (NextToken(line, &tokenOffset, &group)) {
                if (group.size > 5 && strncmp(group.data, "door_", 5) == 0) {
                    int index = 0;
                    const auto parsed = std::from_chars(group.data + 5, group.data + group.size, index);
                    if (parsed.ec == std::errc() && parsed.ptr == group.data + group.size && index >= 0 && index < 64)
                        currentDoor = index;
                }
                // Builder group names: walls, wall_N, floor_N, ceiling_N,
                // door_N, gallery, stairs, shaft... are the room's shell;
                // furniture is ungrouped or carries its own names.
                static const char* const kShell[] = {
                    "wall", "floor", "ceiling", "door", "gallery", "stair", "shaft", "solid" };
                for (size_t k = 0; k < sizeof(kShell) / sizeof(kShell[0]); ++k) {
                    const size_t n = strlen(kShell[k]);
                    if (group.size >= n && strncmp(group.data, kShell[k], n) == 0)
                        currentShell = true;
                }
                for (const char* prefix : {"floor", "gallery", "stair"}) {
                    const size_t n = strlen(prefix);
                    if (group.size >= n && strncmp(group.data,prefix,n)==0)
                        currentWalkSurface = true;
                }
                for (size_t i = 0; i < visibility.size(); ++i) {
                    if (TokenEquals(group, visibility[i].group.c_str()))
                        hiddenCameras |= visibility[i].hiddenCameras;
                }
            }
        } else if (TokenEquals(kind, "v")) {
            Vertex v = {};
            v.a = 1.0f;
            TextToken x, y, z;
            if (!NextToken(line, &tokenOffset, &x) ||
                !NextToken(line, &tokenOffset, &y) ||
                !NextToken(line, &tokenOffset, &z) ||
                !ParseFloatToken(x, &v.x) || !ParseFloatToken(y, &v.y) ||
                !ParseFloatToken(z, &v.z) ||
                !ParseVertexColor(line, tokenOffset, &v) || vertices.size() >= kMaxVertices) {
                dbg_printf("[room3d] invalid OBJ vertex at line %u\n",
                           (unsigned int)lineNumber);
                return false;
            }
            vertices.push_back(v);
        } else if (TokenEquals(kind, "vt")) {
            Vertex uv = {};
            TextToken u, v;
            if (!NextToken(line, &tokenOffset, &u) ||
                !NextToken(line, &tokenOffset, &v) ||
                !ParseFloatToken(u, &uv.u) || !ParseFloatToken(v, &uv.v) ||
                texcoords.size() >= kMaxTexcoords) {
                dbg_printf("[room3d] invalid OBJ UV at line %u\n",
                           (unsigned int)lineNumber);
                return false;
            }
            texcoords.push_back(uv);
        } else if (TokenEquals(kind, "mtllib")) {
            TextToken libraryToken;
            if (!NextToken(line, &tokenOffset, &libraryToken)) continue;
            const std::string library = TokenString(libraryToken);
            if (!IsSafeRelativeAssetPath(library)) {
                dbg_printf("[room3d] unsafe material library path at line %u\n",
                           (unsigned int)lineNumber);
                continue;
            }
            LoadMaterialLibrary(objDirectory + library, &materials);
        } else if (TokenEquals(kind, "usemtl")) {
            TextToken materialToken;
            if (NextToken(line, &tokenOffset, &materialToken)) {
                currentMaterial = materialToken;
                currentMaterialIndex = -1;
            }
        } else if (TokenEquals(kind, "f")) {
            face.clear();
            TextToken token;
            while (NextToken(line, &tokenOffset, &token)) {
                FaceIndex index = { 0, static_cast<size_t>(-1) };
                if (!ParseFaceIndex(token, vertices.size(), texcoords.size(),
                                    &index.vertex, &index.texcoord)) {
                    dbg_printf("[room3d] invalid OBJ face at line %u\n",
                               (unsigned int)lineNumber);
                    return false;
                }
                face.push_back(index);
            }
            if (face.size() < 3) {
                dbg_printf("[room3d] face has fewer than 3 vertices at line %u\n",
                           (unsigned int)lineNumber);
                return false;
            }

            const int projectionCamera = hasProjection && faceIndex < projection.size()
                ? ProjectionCamera(projection[faceIndex]) : -1;
            const int tile = hasProjection && faceIndex < tiles.size()
                ? TileIndex(tiles[faceIndex]) : -1;
            ++faceIndex;
            if (currentMaterialIndex < 0)
                currentMaterialIndex = GetMaterialIndex(currentMaterial, &materials);
            const int materialIndex = currentMaterialIndex;
            if (materialIndex < 0 || (size_t)materialIndex >= materials.size()) return false;
            materials[materialIndex].used = true;
            for (size_t i = 1; i + 1 < face.size(); ++i) {
                if (triangles.size() >= kMaxTriangles) {
                    dbg_printf("[room3d] OBJ triangle limit exceeded\n");
                    return false;
                }
                Triangle tri = {};
                const FaceIndex indices[3] = { face[0], face[i], face[i + 1] };
                for (int v = 0; v < 3; ++v) {
                    tri.v[v] = vertices[indices[v].vertex];
                    if (indices[v].texcoord < texcoords.size()) {
                        tri.v[v].u = texcoords[indices[v].texcoord].u;
                        tri.v[v].v = texcoords[indices[v].texcoord].v;
                    }
                }
                tri.material = materialIndex;
                tri.object = currentObject;
                tri.hiddenCameras = hiddenCameras;
                tri.shell = currentShell;
                tri.walkSurface = currentWalkSurface;
                if (currentDoor >= 0) {
                    DoorBox* box = NULL;
                    for (DoorBox& b : doorBoxes) if (b.index == currentDoor) { box = &b; break; }
                    if (box == NULL) {
                        DoorBox fresh = { currentDoor, { 1e30f, 1e30f, 1e30f }, { -1e30f, -1e30f, -1e30f } };
                        doorBoxes.push_back(fresh);
                        box = &doorBoxes.back();
                    }
                    for (int v = 0; v < 3; ++v) {
                        const float c[3] = { tri.v[v].x, tri.v[v].y, tri.v[v].z };
                        for (int k = 0; k < 3; ++k) {
                            if (c[k] < box->min[k]) box->min[k] = c[k];
                            if (c[k] > box->max[k]) box->max[k] = c[k];
                        }
                    }
                }
                tri.projection = (signed char)projectionCamera;
                tri.patch = (signed char)tile;
                tri.detail = -1;
                const size_t corners[3] = { 0, i, i + 1 };
                for (int v = 0; v < 3; ++v) {
                    const size_t k = cornerBase + corners[v];
                    if (k < fades.size() && fades[k] >= '0' && fades[k] <= '9')
                        tri.v[v].a = (fades[k] - '0') / 9.0f;
                }
                triangles.push_back(tri);
            }
            cornerBase += face.size();
        }
    }

    if (triangles.empty()) {
        dbg_printf("[room3d] OBJ has no triangles: %s\n", path);
        return false;
    }

    out->projectionFaces = projectionFaces;
    out->faceIndex = faceIndex;
    out->lightsPresent = ReadTextFile(std::string(path).substr(0,strlen(path)-4)+".lights",32768,&out->lightsRig);
    return FinishParse(out, cancel);
}

// Installs a parsed room: graphics uploads, the fixed cameras' art (needs
// the loaded RDT) and the statics the renderer reads.
bool InstallRoomParse(RoomParse& parsed)
{
    const auto installStart = std::chrono::steady_clock::now();
    auto phaseStart = installStart;
    double phaseMs[4] = {0, 0, 0, 0};
    auto phase = [&](int k) { const auto now = std::chrono::steady_clock::now(); phaseMs[k] += std::chrono::duration<double, std::milli>(now - phaseStart).count(); phaseStart = now; };
    const char* path = parsed.path.c_str();
    std::vector<Triangle>& triangles = parsed.triangles;
    std::vector<Material>& materials = parsed.materials;
    const std::vector<MaterialTint>& tints = parsed.tints;
    const std::vector<MaterialPatch>& patches = parsed.patches;
    const bool hasProjection = parsed.hasProjection;
    const size_t projectionFaces = parsed.projectionFaces;
    const size_t faceIndex = parsed.faceIndex;
    s_meshFingerprint = parsed.fingerprint;
    s_backdropCameras = parsed.art.backdropCameras;
    s_shadedCameras = parsed.art.shadedCameras;
    s_hiddenObjectModels = parsed.art.hiddenObjectModels;
    s_levels.clear();
    for (const SurfaceLevel& level : parsed.levels)
        for (size_t m = 0; m < materials.size(); ++m)
            if (strcmp(materials[m].name, level.material) == 0) {
                const bool settled = LevelDown(level.bit);
                s_levels.push_back({ (int)m, level.drop, settled ? level.drop : 0.0f, level.bit });
            }
    memcpy(s_cameraShade, parsed.art.cameraShade, sizeof(s_cameraShade));
    memcpy(s_artOffset, parsed.art.artOffset, sizeof(s_artOffset));
    memcpy(s_cameraGain, parsed.art.cameraGain, sizeof(s_cameraGain));
    UploadMaterialTextures(parsed);
    phase(0);

    // Projected faces: UVs are where each corner lands in its camera's
    // 320x240 frame (v flipped as Project flips it back); the lighting is in
    // the image, so the vertex color stays white.
    const bool projectionValid = hasProjection && faceIndex == projectionFaces;
    if (hasProjection && !projectionValid)
        dbg_printf("[room3d] %s.proj has %u faces, mesh has %u; ignoring it\n",
                   path, (unsigned int)projectionFaces, (unsigned int)faceIndex);
    if (projectionValid) {
        unsigned int assignedCameras=0;
        for(const auto& tri:triangles)if(tri.projection>=0 && tri.projection<32)
            assignedCameras|=1u<<tri.projection;
        // Every in-room camera is loaded: the fixed cameras draw their own
        // background through the mesh, the free camera the assigned ones.
        const int count = g_RdtPointer != NULL ? (int)g_RdtPointer->cameras_count : 0;
        for (int k = 0; k < count && k < 32; ++k) {
            // A backdrop camera keeps its original picture and paints no
            // face, but its art can still give tiles (exemplar squares).
            const bool backdrop = (s_backdropCameras & (1u << k)) != 0;
            bool tilesFromHere = false;
            for (size_t i = 0; i < patches.size() && !tilesFromHere; ++i)
                tilesFromHere = patches[i].camera == k;
            if (backdrop && !tilesFromHere) continue;
            // Fully textured modern rooms do not use the fixed-camera art.
            // Decoding every HD background here stalled a walked hall seam
            // despite zero faces being projected from those images. A later
            // classic-camera request loads just its own image on demand.
            if(ModernCamera_Enabled() && !(assignedCameras&(1u<<k)) && !tilesFromHere){
                s_deferredProjectionCameras|=1u<<k;
                continue;
            }
            std::vector<unsigned int> image;
            int width = 0, height = 0;
            if (!DecodeBackground(k, &image, &width, &height)) {
                dbg_printf("[room3d] no background for camera %d\n", k);
                continue;
            }
            s_backgroundScale[k] = width / 320.0f;
            if (!backdrop)
                s_projectionTextures[k] = Marni_DX()->CreateTexture(width, height, 32, image.data(),
                                                                    NULL, NULL);
            // Tiles of this camera's art for the faces no camera saw.
            for (size_t i = 0; i < patches.size(); ++i) {
                const int index = patches[i].index;
                if (patches[i].camera != k || s_patchTextures[index] != MARNI_NULL_HANDLE)
                    continue;
                s_patchTextures[index] = BuildPatchTexture(patches[i], image, width, height,
                                                           &s_patchDensity[index]);
                s_patchSide[index] = patches[i].side;
            }
        }
        s_hasProjection = true;
    }

    unsigned int projectedCameras = 0;
    size_t projectedTriangles = 0;
    for (size_t i = 0; i < triangles.size(); ++i) {
        Triangle& tri = triangles[i];
        RoomCameraBasis basis;
        float focal = 0.0f;
        if (!projectionValid || tri.projection < 0 ||
            s_projectionTextures[tri.projection] == MARNI_NULL_HANDLE ||
            !RdtCameraBasis(tri.projection, &basis, &focal)) {
            tri.projection = -1;
            continue;
        }
        for (int v = 0; v < 3; ++v) {
            const float d[3] = { tri.v[v].x - basis.from[0], tri.v[v].y - basis.from[1],
                                 tri.v[v].z - basis.from[2] };
            const float x = basis.right[0] * d[0] + basis.right[1] * d[1] + basis.right[2] * d[2];
            const float y = basis.down[0] * d[0] + basis.down[1] * d[1] + basis.down[2] * d[2];
            float z = basis.forward[0] * d[0] + basis.forward[1] * d[1] + basis.forward[2] * d[2];
            if (z < 1.0f) z = 1.0f;
            tri.v[v].u = (x / z * focal + 160.0f) / 320.0f;
            tri.v[v].v = 1.0f - (y / z * focal + 120.0f) / 240.0f;
        }
        // Near the edge with tiled faces of its wall, a projected face fades
        // out over its tile (drawn underneath, lit by its vertex colours);
        // elsewhere it is opaque and white (the lighting is in the image).
        const MaterialPatch* patch = FindPatch(patches, tri.patch);
        const bool fading = patch != NULL && s_patchTextures[tri.patch] != MARNI_NULL_HANDLE &&
            (tri.v[0].a < 0.999f || tri.v[1].a < 0.999f || tri.v[2].a < 0.999f);
        if (fading) {
            TileUVs(tri.v, s_patchSide[tri.patch], true);
            for (int v = 0; v < 3; ++v) {
                tri.v[v].r *= patch->tint[0];
                tri.v[v].g *= patch->tint[1];
                tri.v[v].b *= patch->tint[2];
            }
        } else {
            tri.patch = -1;
            const float* gain = s_cameraGain[tri.projection];
            for (int v = 0; v < 3; ++v) {
                tri.v[v].r = gain[0];
                tri.v[v].g = gain[1];
                tri.v[v].b = gain[2];
                tri.v[v].a = 1.0f;
            }
        }
        projectedCameras |= 1u << tri.projection;
        ++projectedTriangles;
    }
    if (projectionValid)
        dbg_printf("[room3d] projection: %u of %u triangles from cameras 0x%x\n",
                   (unsigned int)projectedTriangles, (unsigned int)triangles.size(),
                   projectedCameras);
    phase(1);
    // The untextured colour and the camera tint are per material; resolving
    // them per triangle (a name parse and a tint name search each) cost a
    // 190k-triangle room 25 ms inside a walked stair seam's frame.
    struct MaterialShade { float r, g, b; };
    std::vector<MaterialShade> shades(materials.size());
    for (size_t m = 0; m < materials.size(); ++m) {
        Material& mat = materials[m];
        MaterialShade& shade = shades[m];
        shade.r = mat.r; shade.g = mat.g; shade.b = mat.b;
        if (!mat.hasDiffuseColor && mat.texture == MARNI_NULL_HANDLE)
            MaterialColor(mat.name, &shade.r, &shade.g, &shade.b);
        if (projectionValid)
            for (size_t t = 0; t < tints.size(); ++t) {
                if (tints[t].material == mat.name) {
                    shade.r *= tints[t].r; shade.g *= tints[t].g; shade.b *= tints[t].b;
                    break;
                }
            }
    }
    for (size_t i = 0; i < triangles.size(); ++i) {
        if (triangles[i].projection >= 0) continue;
        const MaterialShade& shade = shades[triangles[i].material];
        float r = shade.r, g = shade.g, b = shade.b;
        const int tile = triangles[i].patch;
        const MaterialPatch* patch = tile >= 0 ? FindPatch(patches, tile) : NULL;
        for (int v = 0; v < 3; ++v) triangles[i].v[v].a = 1.0f;
        if (!projectionValid || patch == NULL || s_patchTextures[tile] == MARNI_NULL_HANDLE) {
            triangles[i].patch = -1;
            patch = NULL;
        }
        if (patch != NULL) {
            // Tiled art; the vertex colours carry the art's lighting, scaled
            // by the patch's factor.
            TileUVs(triangles[i].v, s_patchSide[tile], false);
            r = patch->tint[0];
            g = patch->tint[1];
            b = patch->tint[2];
        }
        for (int v = 0; v < 3; ++v) {
            triangles[i].v[v].r *= r;
            triangles[i].v[v].g *= g;
            triangles[i].v[v].b *= b;
        }
    }

    // Detail grain over the art: how many texels of art cover a room unit
    // at each corner (from its camera's distance, or the tile's), which
    // grain suits the material, and box-mapped grain coordinates.
    if (projectionValid) {
        for (int k = 0; k < kDetailClasses; ++k)
            if (s_detailTextures[k] == MARNI_NULL_HANDLE) s_detailTextures[k] = MakeDetailTexture(k);
        for (size_t i = 0; i < triangles.size(); ++i) {
            Triangle& tri = triangles[i];
            tri.detail = -1;
            RoomCameraBasis basis;
            float focal = 0.0f;
            if (tri.projection >= 0 && RdtCameraBasis(tri.projection, &basis, &focal)) {
                for (int v = 0; v < 3; ++v) {
                    float z = basis.forward[0] * (tri.v[v].x - basis.from[0]) +
                              basis.forward[1] * (tri.v[v].y - basis.from[1]) +
                              basis.forward[2] * (tri.v[v].z - basis.from[2]);
                    if (z < 1.0f) z = 1.0f;
                    tri.v[v].density = focal / z * s_backgroundScale[tri.projection];
                }
            } else if (tri.patch >= 0) {
                for (int v = 0; v < 3; ++v) tri.v[v].density = s_patchDensity[tri.patch];
            } else {
                continue;
            }
            tri.detail = (signed char)DetailClass(materials[tri.material].name);
            Vertex* t = tri.v;
            const float e1[3] = { t[1].x - t[0].x, t[1].y - t[0].y, t[1].z - t[0].z };
            const float e2[3] = { t[2].x - t[0].x, t[2].y - t[0].y, t[2].z - t[0].z };
            const float n[3] = { e1[1] * e2[2] - e1[2] * e2[1], e1[2] * e2[0] - e1[0] * e2[2],
                                 e1[0] * e2[1] - e1[1] * e2[0] };
            float a[3], b[3];
            BoxAxes(n, a, b);
            for (int v = 0; v < 3; ++v) {
                t[v].du = (t[v].x * a[0] + t[v].y * a[1] + t[v].z * a[2]) / kDetailRepeat;
                t[v].dv = (t[v].x * b[0] + t[v].y * b[1] + t[v].z * b[2]) / kDetailRepeat;
            }
        }
    }

    phase(2);
    s_triangles.swap(triangles);
    s_doorBoxes.swap(parsed.doorBoxes);
    s_rayGrid = std::move(parsed.grid);
    s_rayGrid.built = true;
    s_stagedLitVertices.swap(parsed.litVertices);
    s_stagedLitBuffer=parsed.litBuffer;parsed.litBuffer=0;
    s_stagedAtlas=parsed.atlasHandle;parsed.atlasHandle=0;
    s_stagedLitBaked=parsed.litVerticesBaked;
    s_stagedBake=std::move(parsed.bake);
    s_materials.swap(materials);
    for (const Material& material : s_materials)
        if (material.used && material.opacity > 0 && material.opacity < 1)
            s_hasTransparency = true;
    if(parsed.lightsPresent) {
        if(!s_lighting.parse(parsed.lightsRig)) dbg_printf("[modern-light] rejected rig: %s\n",s_lighting.error.c_str());
        else dbg_printf("[modern-light] rig loaded: %d lights\n",(int)s_lighting.frame.effects[2]);
    }
    if (dbg_verbose())
        for (size_t i = 0; i < s_materials.size(); ++i)
            dbg_printf("[room3d] material %u %s\n", (unsigned int)i, s_materials[i].name);
    phase(3);
    dbg_printf("[room3d] install phases: textures=%.1f projection=%.1f colours=%.1f tail=%.1f ms\n", phaseMs[0], phaseMs[1], phaseMs[2], phaseMs[3]);
    return true;
}


// Port-only prefetch of the room behind a walked stair (ModernStairs asks
// for every linked destination). One worker at a time; its result is taken
// by LoadRoomMesh when that room is entered, or dropped on another room.
int StageKey(int fileStage, int roomId, int variant) { return (fileStage << 16) | (roomId << 8) | variant; }
struct StagedRoom {
    std::thread worker;
    std::atomic<bool> cancel{false}, done{false};
    int key = -1;
    std::unique_ptr<RoomParse> result;
    ~StagedRoom() { cancel = true; if (worker.joinable()) worker.join(); }
};
StagedRoom s_staging;
void ReleaseStagedGpu(RoomParse* parsed)
{
    MarniDX* dx = Marni_DX();
    if (!parsed || !dx) return;
    for (DecodedTextureJob& job : parsed->textures) { if (job.handle) dx->DestroyTexture(job.handle); job.handle = MARNI_NULL_HANDLE; }
    if (parsed->litBuffer) dx->DestroyMeshBuffer(parsed->litBuffer);
    parsed->litBuffer = 0;
    if (parsed->atlasHandle) dx->DestroyTexture(parsed->atlasHandle);
    parsed->atlasHandle = 0;
}
std::unique_ptr<RoomParse> TakeStagedRoom(int key)
{
    if (s_staging.key != key) return nullptr;
    if (s_staging.worker.joinable()) {
        const bool waited = !s_staging.done.load();
        const auto start = std::chrono::steady_clock::now();
        s_staging.worker.join();
        if (waited) dbg_printf("[room3d] waited %.1f ms for the prefetched room\n",
                               std::chrono::duration<double, std::milli>(std::chrono::steady_clock::now() - start).count());
    }
    std::unique_ptr<RoomParse> result = std::move(s_staging.result);
    s_staging.key = -1; s_staging.done = false; s_staging.cancel = false;
    if (result && !result->ok) result.reset();
    return result;
}
void DropStagedRoom(int keepKey)
{
    if (s_staging.key < 0 || s_staging.key == keepKey) return;
    if (s_staging.worker.joinable()) {
        if (!s_staging.done.load()) { s_staging.cancel = true; return; } // collected later
        s_staging.worker.join();
    }
    ReleaseStagedGpu(s_staging.result.get());
    s_staging.result.reset(); s_staging.key = -1; s_staging.done = false; s_staging.cancel = false;
}

bool LoadRoomMesh()
{
    // While an enemy of the joined floor updates, that floor's ids are installed
    // (RoomCluster); the model stays the player's. Loading by those ids swapped
    // the two rooms twice per enemy and tick once the follow camera was off
    // (a death in a joined room ran at 8 fps).
    if (RoomCluster_EntityInstalled()) return s_loaded;
    // Mesh assets follow the same file-stage and character-variant selectors
    // as RDTs. Reset the previous room when a door transition changes any key.
    const int fileStage = room_file_stage();
    const int roomId = g_roomId;
    const int variant = (g_main_state_flags & MSF_CHAR_VARIANT) != 0 ? 1 : 0;
    if (fileStage != s_loadedFileStage || roomId != s_loadedRoomId ||
        variant != s_loadedVariant) {
        MarniDX* previousDx = Marni_DX();
        const bool retain=s_preserveStairTextures && s_loaded;
        s_preserveStairTextures=false;
        ReleaseStairTextures(previousDx);
        CancelTextureStreaming(previousDx);
        if (previousDx != NULL) {
            for (size_t i = 0; i < s_materials.size(); ++i) {
                if (s_materials[i].texture == MARNI_NULL_HANDLE) continue;
                bool earlier = false;   // a texture shared with an earlier material is freed once
                for (size_t j = 0; j < i && !earlier; ++j)
                    earlier = s_materials[j].texture == s_materials[i].texture;
                if (!earlier) {
                    if(retain && i<s_materialTextureKeys.size() && s_materialTextureKeys[i].bytes &&
                            i<s_materialTextureComplete.size() && s_materialTextureComplete[i])
                        s_stairTextures.push_back({s_materialTextureKeys[i],s_materials[i].texture,false});
                    else previousDx->DestroyTexture(s_materials[i].texture);
                }
            }
        }
        for (int k = 0; k < 32; ++k) {
            if (previousDx != NULL && s_projectionTextures[k] != MARNI_NULL_HANDLE)
                previousDx->DestroyTexture(s_projectionTextures[k]);
            s_projectionTextures[k] = MARNI_NULL_HANDLE;
        }
        for (int k = 0; k < kMaxPatches; ++k) {
            if (previousDx != NULL && s_patchTextures[k] != MARNI_NULL_HANDLE)
                previousDx->DestroyTexture(s_patchTextures[k]);
            s_patchTextures[k] = MARNI_NULL_HANDLE;
        }
        // The procedural detail grain textures are room-independent; making
        // them again cost every room load (and a walked seam's frame) ~20 ms.
        if (previousDx != NULL) {
            previousDx->DestroyMeshBuffer(s_meshVertices);
            previousDx->DestroyMeshBuffer(s_modernVertices);
            previousDx->DestroyTexture(s_shadowAtlas);
            previousDx->DestroyTexture(s_dustTexture);
            for (int k = 0; k < kMeshViews; ++k) previousDx->DestroyMeshBuffer(s_meshViews[k].indices);
        }
        s_meshVertices = 0;
        if(s_bakeTicket){LightingWorker().cancel();s_bakeTicket=0;s_bakeRenderCalls=0;}
        s_modernVertices=0; s_shadowAtlas=0; s_dustTexture=0; s_lighting=ModernLight::Scene(); s_lightingBuilt=false; s_modernLit=false;
        s_meshFailed = false;
        s_hasTransparency = false;
        s_rayGrid.built = false;
        for (int k = 0; k < kMeshViews; ++k) {
            s_meshViews[k].built = false;
            s_meshViews[k].indices = 0;
            s_meshViews[k].draws.clear();
            s_meshViews[k].transparent.clear();
            s_meshViews[k].levels.clear();
        }
        s_hasProjection = false;
        s_deferredProjectionCameras=0;
        s_triangles.clear();
        s_materials.clear();
        s_doorBoxes.clear();
        s_stagedLitVertices.clear();
        if(s_stagedLitBuffer && previousDx)previousDx->DestroyMeshBuffer(s_stagedLitBuffer);
        s_stagedLitBuffer=0;
        if(s_stagedAtlas && previousDx)previousDx->DestroyTexture(s_stagedAtlas);
        s_stagedAtlas=0;s_stagedLitBaked=false;s_stagedBake.reset();
        s_loaded = false;
        s_meshFingerprint = 0;
        s_loadAttempted = false;
        s_backdropCameras = 0;
        s_shadedCameras = 0;
        s_hiddenObjectModels = 0;
        s_levels.clear();
        memset(s_artOffset, 0, sizeof(s_artOffset));
        s_loadedFileStage = fileStage;
        s_loadedRoomId = roomId;
        s_loadedVariant = variant;
    }
    struct StairTextureCleanup {
        ~StairTextureCleanup(){ReleaseStairTextures(Marni_DX());}
    } stairTextureCleanup;
    if (Marni_DX() == NULL) return false;
    if (s_loadAttempted) return s_loaded;
    s_loadAttempted = true;
    const auto meshLoadStart=std::chrono::steady_clock::now();
    const int key = StageKey(fileStage, roomId, variant);
    DropStagedRoom(key);
    std::unique_ptr<RoomParse> parsed = TakeStagedRoom(key);
    const bool prefetched = parsed != nullptr;
    if (!parsed) {
        parsed.reset(new RoomParse());
        if (!ParseRoomFiles(fileStage, roomId, variant, parsed.get(), NULL)) return false;
    }
    const auto installStart=std::chrono::steady_clock::now();
    if (!InstallRoomParse(*parsed)) return false;
    s_loaded = true;
    dbg_printf("[room3d] mesh/material preparation: %.1f ms (%s; install %.1f ms)\n",
               std::chrono::duration<double,std::milli>(std::chrono::steady_clock::now()-meshLoadStart).count(),
               prefetched ? "prefetched" : "parsed now",
               std::chrono::duration<double,std::milli>(std::chrono::steady_clock::now()-installStart).count());
    dbg_printf("[room3d] loaded %s (%u triangles)\n", parsed->path.c_str(),
               (unsigned int)s_triangles.size());
    return true;
}

float DepthNdc(float z)
{
    return TmdViewZToNdc(z);
}

bool BasisFromPoints(RoomCameraBasis* basis, const float from[3], const float to[3])
{
    const float dx = to[0] - from[0], dy = to[1] - from[1], dz = to[2] - from[2];
    const float length = sqrtf(dx * dx + dy * dy + dz * dz);
    const float horizontal = sqrtf(dx * dx + dz * dz);
    if (length < 1.0f || horizontal < 1.0f) return false;
    for (int i = 0; i < 3; ++i) basis->from[i] = from[i];
    basis->forward[0] = dx / length;
    basis->forward[1] = dy / length;
    basis->forward[2] = dz / length;
    basis->right[0] = dz / horizontal;
    basis->right[1] = 0.0f;
    basis->right[2] = -dx / horizontal;
    basis->down[0] = basis->forward[1] * basis->right[2];
    basis->down[1] = basis->forward[2] * basis->right[0] -
                     basis->forward[0] * basis->right[2];
    basis->down[2] = -basis->forward[1] * basis->right[0];
    return true;
}

bool BuildRoomCameraBasis(RoomCameraBasis* basis)
{
    // The modern follow camera, when it owns this tick, replaces the room's
    // fixed camera for the mesh exactly as it does for the actors.
    float modernFrom[3], modernTo[3];
    if (basis != NULL && ModernCamera_RenderView(modernFrom, modernTo))
        return BasisFromPoints(basis, modernFrom, modernTo);
    if (basis == NULL || g_RdtPointer == NULL ||
        (unsigned int)g_roomCameraId >= (unsigned int)g_RdtPointer->cameras_count)
        return false;

    RDT_Camera* cameras =
        (RDT_Camera*)((char*)g_RdtPointer + sizeof(RDT));
    const RDT_Camera& camera = cameras[g_roomCameraId];
    // Match CollisionDebug.cpp's independent RDT projection basis. That path
    // is the engine's existing reference for putting raw room X/Y/Z onto the
    // same fixed-camera background and collision floor.
    const float dx = (float)(camera.cam_to_x - camera.cam_from_x);
    const float dy = (float)(camera.cam_to_y - camera.cam_from_y);
    const float dz = (float)(camera.cam_to_z - camera.cam_from_z);
    const float length = sqrtf(dx * dx + dy * dy + dz * dz);
    const float horizontal = sqrtf(dx * dx + dz * dz);
    if (length < 1.0f || horizontal < 1.0f || camera.roll != 0)
        return false;

    basis->from[0] = (float)camera.cam_from_x;
    basis->from[1] = (float)camera.cam_from_y;
    basis->from[2] = (float)camera.cam_from_z;
    basis->forward[0] = dx / length;
    basis->forward[1] = dy / length;
    basis->forward[2] = dz / length;
    basis->right[0] = dz / horizontal;
    basis->right[1] = 0.0f;
    basis->right[2] = -dx / horizontal;
    basis->down[0] = basis->forward[1] * basis->right[2];
    basis->down[1] = basis->forward[2] * basis->right[0] -
                     basis->forward[0] * basis->right[2];
    basis->down[2] = -basis->forward[1] * basis->right[0];
    return true;
}

bool Project(const Vertex& v, const RoomCameraBasis& camera,
             float scaleX, float scaleY, float centerX, float centerY,
             float focal, float nearZ, float* out)
{
    const float delta[3] = {
        v.x - camera.from[0], v.y - camera.from[1], v.z - camera.from[2]
    };
    float viewX = 0.0f, viewY = 0.0f, viewZ = 0.0f;
    for (int axis = 0; axis < 3; ++axis) {
        viewX += camera.right[axis] * delta[axis];
        viewY += camera.down[axis] * delta[axis];
        viewZ += camera.forward[axis] * delta[axis];
    }
    // Clipped intersections are reconstructed in room coordinates, then this
    // dot product recomputes view Z. Floating-point roundoff can put an exact
    // near-plane point a few thousandths behind the plane; clamp that tiny
    // error instead of dropping the whole fan triangle.
    const float nearTolerance = 0.01f;
    if (viewZ < nearZ - nearTolerance) return false;
    if (viewZ < nearZ) viewZ = nearZ;

    const float inverseZ = focal / viewZ;
    out[0] = centerX + viewX * inverseZ * scaleX;
    out[1] = centerY + viewY * inverseZ * scaleY;
    out[2] = DepthNdc(viewZ);
    out[3] = viewZ;
    out[4] = v.u;
    out[5] = 1.0f - v.v;
    out[6] = v.r * s_activeShade;
    out[7] = v.g * s_activeShade;
    out[8] = v.b * s_activeShade;
    out[9] = v.a;
    return true;
}

float CameraDepth(const Vertex& vertex, const RoomCameraBasis& camera)
{
    return camera.forward[0] * (vertex.x - camera.from[0]) +
           camera.forward[1] * (vertex.y - camera.from[1]) +
           camera.forward[2] * (vertex.z - camera.from[2]);
}

Vertex InterpolateVertex(const Vertex& a, const Vertex& b, float t)
{
    Vertex result = {};
    result.x = a.x + (b.x - a.x) * t;
    result.y = a.y + (b.y - a.y) * t;
    result.z = a.z + (b.z - a.z) * t;
    result.u = a.u + (b.u - a.u) * t;
    result.v = a.v + (b.v - a.v) * t;
    result.r = a.r + (b.r - a.r) * t;
    result.g = a.g + (b.g - a.g) * t;
    result.b = a.b + (b.b - a.b) * t;
    result.a = a.a + (b.a - a.a) * t;
    result.tu = a.tu + (b.tu - a.tu) * t;
    result.tv = a.tv + (b.tv - a.tv) * t;
    result.density = a.density + (b.density - a.density) * t;
    result.du = a.du + (b.du - a.du) * t;
    result.dv = a.dv + (b.dv - a.dv) * t;
    return result;
}

// Clip a convex polygon (room space) to n . p + d >= 0; returns the count.
int ClipPolygonToPlane(const Vertex* input, int count, const float n[3], float d, Vertex* output)
{
    int written = 0;
    for (int i = 0; i < count; ++i) {
        const Vertex& a = input[i];
        const Vertex& b = input[(i + 1) % count];
        const float da = n[0] * a.x + n[1] * a.y + n[2] * a.z + d;
        const float db = n[0] * b.x + n[1] * b.y + n[2] * b.z + d;
        if (da >= 0.0f) output[written++] = a;
        if ((da >= 0.0f) != (db >= 0.0f)) output[written++] = InterpolateVertex(a, b, da / (da - db));
    }
    return written;
}

int ClipTriangleToNearPlane(const Vertex input[3], const RoomCameraBasis& camera,
                            float nearZ, Vertex output[4])
{
    int outputCount = 0;
    for (int edge = 0; edge < 3; ++edge) {
        const Vertex& a = input[edge];
        const Vertex& b = input[(edge + 1) % 3];
        const float depthA = CameraDepth(a, camera);
        const float depthB = CameraDepth(b, camera);
        const bool insideA = depthA >= nearZ;
        const bool insideB = depthB >= nearZ;

        if (insideA && insideB) {
            output[outputCount++] = b;
        } else if (insideA != insideB) {
            const float t = (nearZ - depthA) / (depthB - depthA);
            output[outputCount++] = InterpolateVertex(a, b, t);
            if (insideB) output[outputCount++] = b;
        }
    }
    return outputCount;
}

// Two-sided Moller-Trumbore: distance along `dir` to triangle `v`, or -1.
float RayTriangle(const float origin[3], const float dir[3], const Vertex* v)
{
    const float e1[3] = { v[1].x - v[0].x, v[1].y - v[0].y, v[1].z - v[0].z };
    const float e2[3] = { v[2].x - v[0].x, v[2].y - v[0].y, v[2].z - v[0].z };
    const float p[3] = { dir[1] * e2[2] - dir[2] * e2[1],
                         dir[2] * e2[0] - dir[0] * e2[2],
                         dir[0] * e2[1] - dir[1] * e2[0] };
    const float det = e1[0] * p[0] + e1[1] * p[1] + e1[2] * p[2];
    if (fabsf(det) < 1e-6f) return -1.0f;
    const float inv = 1.0f / det;
    const float t0[3] = { origin[0] - v[0].x, origin[1] - v[0].y, origin[2] - v[0].z };
    const float u = (t0[0] * p[0] + t0[1] * p[1] + t0[2] * p[2]) * inv;
    if (u < 0.0f || u > 1.0f) return -1.0f;
    const float q[3] = { t0[1] * e1[2] - t0[2] * e1[1],
                         t0[2] * e1[0] - t0[0] * e1[2],
                         t0[0] * e1[1] - t0[1] * e1[0] };
    const float w = (dir[0] * q[0] + dir[1] * q[1] + dir[2] * q[2]) * inv;
    if (w < 0.0f || u + w > 1.0f) return -1.0f;
    return (e2[0] * q[0] + e2[1] * q[1] + e2[2] * q[2]) * inv;
}

void BuildRayGrid(const std::vector<Triangle>& triangles, RayGrid* gridOut)
{
    RayGrid& grid = *gridOut;
    grid.built = true;
    grid.start.clear();
    grid.items.clear();
    grid.stamp.assign(triangles.size(), 0u);
    grid.ray = 0;
    if (triangles.empty()) return;
    float lo[2] = { 1e30f, 1e30f }, hi[2] = { -1e30f, -1e30f };
    for (const Triangle& tri : triangles) {
        for (int k = 0; k < 3; ++k) {
            const float xz[2] = { tri.v[k].x, tri.v[k].z };
            for (int axis = 0; axis < 2; ++axis) {
                if (xz[axis] < lo[axis]) lo[axis] = xz[axis];
                if (xz[axis] > hi[axis]) hi[axis] = xz[axis];
            }
        }
    }
    grid.cell = 512.0f;
    const float extent = (hi[0] - lo[0] > hi[1] - lo[1]) ? hi[0] - lo[0] : hi[1] - lo[1];
    if (extent / grid.cell > 256.0f) grid.cell = extent / 256.0f;
    grid.minX = lo[0] - 1.0f;
    grid.minZ = lo[1] - 1.0f;
    grid.nx = (int)((hi[0] - grid.minX) / grid.cell) + 1;
    grid.nz = (int)((hi[1] - grid.minZ) / grid.cell) + 1;
    // Counting sort of triangle indices into the cells their bounds touch.
    std::vector<int> range(triangles.size() * 4);
    std::vector<unsigned int> counts((size_t)grid.nx * grid.nz + 1, 0u);
    for (int pass = 0; pass < 2; ++pass) {
        for (size_t i = 0; i < triangles.size(); ++i) {
            int* r = &range[i * 4];
            if (pass == 0) {
                const Vertex* v = triangles[i].v;
                const float x0 = fminf(v[0].x, fminf(v[1].x, v[2].x));
                const float x1 = fmaxf(v[0].x, fmaxf(v[1].x, v[2].x));
                const float z0 = fminf(v[0].z, fminf(v[1].z, v[2].z));
                const float z1 = fmaxf(v[0].z, fmaxf(v[1].z, v[2].z));
                r[0] = (int)((x0 - grid.minX) / grid.cell);
                r[1] = (int)((x1 - grid.minX) / grid.cell);
                r[2] = (int)((z0 - grid.minZ) / grid.cell);
                r[3] = (int)((z1 - grid.minZ) / grid.cell);
            }
            for (int z = r[2]; z <= r[3]; ++z) {
                for (int x = r[0]; x <= r[1]; ++x) {
                    const size_t c = (size_t)z * grid.nx + x;
                    if (pass == 0) ++counts[c + 1];
                    else grid.items[grid.start[c] + counts[c]++] = (unsigned int)i;
                }
            }
        }
        if (pass == 0) {
            for (size_t c = 1; c < counts.size(); ++c) counts[c] += counts[c - 1];
            grid.start = counts;
            grid.items.resize(counts.back());
            counts.assign(counts.size(), 0u);
        }
    }
}

// Water is seen, never touched: the camera and every other ray pass through
// its surface, which may also have been drained away. So are leaves.
bool IsWater(const Triangle& t) { return strncmp(s_materials[t.material].name, "water", 5) == 0; }
bool IsFoliage(const Triangle& t) { return ModernLight::foliageKind(s_materials[t.material].name) != ModernLight::NotFoliage; }

void BuildRayGrid()
{
    BuildRayGrid(s_triangles, &s_rayGrid);
    RayGrid& grid = s_rayGrid;
    unsigned int kept = 0, from = 0;
    for (size_t c = 0; c + 1 < grid.start.size(); ++c) {
        const unsigned int to = grid.start[c + 1];
        for (unsigned int k = from; k < to; ++k)
            if (!IsWater(s_triangles[grid.items[k]]) && !IsFoliage(s_triangles[grid.items[k]])) grid.items[kept++] = grid.items[k];
        from = to;
        grid.start[c + 1] = kept;
    }
    grid.items.resize(kept);
}

bool UploadMeshVertices(bool lit)
{
    const auto start=std::chrono::steady_clock::now();
    std::unique_ptr<ModernLight::BakeResult> prepared;
    if(lit && s_stagedBake){
        // A packed room ships its bake: no worker, no cache, no second upload.
        prepared=std::move(s_stagedBake);s_bakeTicket=0xFFFFFFFFu;
        dbg_printf("[modern-light] packed bake applied: %u corners\n",(unsigned)prepared->corners.size());
    } else if(lit && s_bakeTicket==0xFFFFFFFFu){
        if(s_modernVertices)return true;
    } else if(lit){
        if(!s_bakeTicket){
            ModernLight::BakeInput input;input.frame=s_lighting.frame;
            input.triangles.reserve(s_triangles.size());
            for(const auto& t:s_triangles){
                const Material& m=s_materials[t.material];ModernLight::BakeTriangle item;
                item.material=(unsigned int)t.material;
                item.foliage = ModernLight::foliageKind(m.name);
                item.caster=m.opacity >= 1 && !(strstr(m.name,"glass") || strstr(m.name,"glow") || strstr(m.name,".lamp") || strncmp(m.name,"forest",6)==0 || strcmp(m.name,"soot.open")==0 || strncmp(m.name,"water",5)==0 || m.surface[3]>0);
                for(int k=0;k<3;++k)item.p[k]={t.v[k].x,t.v[k].y,t.v[k].z};
                item.shell=t.shell;input.triangles.push_back(item);
            }
            ModernLight::dropLampBodies(input);
            const char* cache=std::getenv("RE1_LIGHTING_CACHE_DIR");
            char executableDirectory[520]={};
            if(cache && cache[0])input.cacheDirectory=cache;
            else if(plat_exe_dir(executableDirectory,sizeof(executableDirectory)))
                input.cacheDirectory=std::string(executableDirectory)+"/lighting-cache";
            // Read-only installations still render; caching is optional.
            if(!input.cacheDirectory.empty())plat_mkdir(input.cacheDirectory.c_str());
            s_bakeTicket=LightingWorker().submit(std::move(input));
            dbg_printf("[modern-light] background preparation queued: %u triangles\n",(unsigned int)s_triangles.size());
        }
        ++s_bakeRenderCalls;
        prepared=LightingWorker().poll(s_bakeTicket);
        if(prepared && prepared->failed){
            dbg_printf("[modern-light] background preparation failed; direct-light fallback retained\n");
            prepared.reset();
        }
        // Keep presenting the same room, with per-pixel direct lighting and
        // flat normals, while static shadows/contact detail prepare. No task
        // or graphics API call is made by the worker, and no frame waits for it.
        if(s_modernVertices && !prepared)return true;
    }
    std::vector<MarniMeshVertex> vertices;
    const bool premade=lit && (!prepared || s_stagedLitBaked) && s_stagedLitBuffer!=0;
    const bool staged=!premade && lit && (!prepared || s_stagedLitBaked) && s_stagedLitVertices.size()==s_triangles.size()*3;
    if(staged)vertices.swap(s_stagedLitVertices);else if(!premade)vertices.resize(s_triangles.size()*3);
    s_stagedLitVertices.clear();
    for(size_t i=0;!staged && !premade && i<s_triangles.size();++i){
        const Triangle& t=s_triangles[i];
        ModernLight::V a(t.v[0].x,t.v[0].y,t.v[0].z),b(t.v[1].x,t.v[1].y,t.v[1].z),c(t.v[2].x,t.v[2].y,t.v[2].z);
        const auto flat=(b-a).cross(c-a).unit();
        for(int k=0;k<3;++k){
            const Vertex& v=t.v[k];const Material& m=s_materials[t.material];
            const auto n=prepared?prepared->corners[i*3+k].normal:flat;
            const float ao=prepared?prepared->corners[i*3+k].ao:1;
            const float shade=ContactShade(ao,m.surface[3]);
            const Tone& tone=MaterialTone(m.name);
            const float r=lit?(m.diffuseMap[0]?1:m.r)*shade*tone.r:v.r;
            const float g=lit?(m.diffuseMap[0]?1:m.g)*shade*tone.g:v.g;
            const float blue=lit?(m.diffuseMap[0]?1:m.b)*shade*tone.b:v.b;
            vertices[i*3+k]={v.x,v.y,v.z,v.u,v.v,m.surface[1]<0?CardSway(t,m,k):v.tu,v.tv,v.du,v.dv,r,g,blue,v.a*m.opacity,n.x,n.y,n.z,ao,lit?m.surface[3]:0,v.density};
        }
    }
    MarniHandle atlas=0;
    if(lit && prepared && s_stagedAtlas){atlas=s_stagedAtlas;s_stagedAtlas=0;}
    else if(lit && (!s_shadowAtlas || prepared)){
        std::vector<unsigned char> white;
        if(!prepared)white.assign(6*ModernLight::ShadowSize*ModernLight::MaxLights*ModernLight::ShadowSize*4,255);
        const auto& pixels=prepared?prepared->atlas:white;
        atlas=Marni_DX()->CreateTexture(6*ModernLight::ShadowSize,ModernLight::MaxLights*ModernLight::ShadowSize,32,pixels.data(),NULL,NULL);
        if(!atlas)return false;
    }
    const auto uploadStart=std::chrono::steady_clock::now();
    const int buffer=premade?s_stagedLitBuffer:vertices.empty()?0:Marni_DX()->CreateMeshBuffer(vertices.data(),(unsigned int)(vertices.size()*sizeof(MarniMeshVertex)),false);
    if(premade)s_stagedLitBuffer=0;
    const double uploadMs=std::chrono::duration<double,std::milli>(std::chrono::steady_clock::now()-uploadStart).count();
    if(!buffer){if(atlas)Marni_DX()->DestroyTexture(atlas);return false;}
    int& destination=lit?s_modernVertices:s_meshVertices;
    if(destination)Marni_DX()->DestroyMeshBuffer(destination);destination=buffer;
    if(atlas){if(s_shadowAtlas)Marni_DX()->DestroyTexture(s_shadowAtlas);s_shadowAtlas=atlas;}
    if(prepared){
        s_lightingBuilt=true;
        dbg_printf("[modern-light] background preparation ready: cached=%d BVH=%.1f shadow=%.1f normals_AO=%.1f total=%.1f ms render_calls=%u\n",prepared->cached?1:0,prepared->milliseconds[0],prepared->milliseconds[1],prepared->milliseconds[2],prepared->milliseconds[3],s_bakeRenderCalls);
    }
    dbg_printf("[modern-light] render-thread mesh upload: %.1f ms (%u triangles, %s, buffer %.1f ms)\n",std::chrono::duration<double,std::milli>(std::chrono::steady_clock::now()-start).count(),(unsigned int)s_triangles.size(),premade?"pre-made buffer":staged?"staged vertices":"built now",uploadMs);
    return true;
}

// The draws Room3D_Render's CPU passes make for one view, as index ranges
// grouped by state: the opaque reconstruction, the art fading over its tiles,
// the fixed camera's own background inside its frame, the detail grain.
bool BuildMeshView(int key, MeshView* view)
{
    const auto buildStart = std::chrono::steady_clock::now();
    const bool modern = key == kModernView || key >= kScriptedViewBase;
    const int camera = key < 32 ? key
        : key >= kScriptedViewBase && key < kScriptedNoSlot ? key - kScriptedViewBase : -1;
    const MarniHandle fixedBackground = (!modern && camera >= 0 && s_hasProjection)
        ? s_projectionTextures[camera] : MARNI_NULL_HANDLE;
    const bool reconstructed = modern || fixedBackground != MARNI_NULL_HANDLE;

    struct Group { MarniMeshDraw draw; std::vector<unsigned int> indices; };
    std::map<unsigned long long, Group> groups;   // ordered by pass, then state
    std::map<std::pair<unsigned int, unsigned int>, Group> transparent;
    struct Center { double sum[3] = {}; size_t corners = 0; };
    std::map<unsigned int, Center> centers;
    const auto add = [&](unsigned int pass, size_t tri, MarniHandle tex, MarniSampler sampler,
                         MarniBlend blend, MarniMeshShading shading, int uvSet, bool cull) {
        const unsigned long long id = ((unsigned long long)pass << 40) |
            ((unsigned long long)s_triangles[tri].material << 48) | ((unsigned long long)tex << 8) | ((unsigned long long)sampler << 6) |
            ((unsigned long long)shading << 3) | ((unsigned long long)uvSet << 1) | (cull ? 1u : 0u);
        Group& group = groups[id];
        if (group.indices.empty()) {
            const MarniMeshDraw draw = { 0, 0, tex, sampler, blend, shading, uvSet,
                                         blend == MARNI_BLEND_DISABLE || s_materials[s_triangles[tri].material].surface[1] < 0.0f, cull };
            group.draw = draw;
            memcpy(group.draw.surface,s_materials[s_triangles[tri].material].surface,sizeof(group.draw.surface));
            group.draw.surface[3] = SurfaceWear(s_materials[s_triangles[tri].material]);   // glow is in the vertices
        }
        for (unsigned int k = 0; k < 3; ++k) group.indices.push_back((unsigned int)tri * 3 + k);
    };
    for (size_t i = 0; i < s_triangles.size(); ++i) {
        const Triangle& tri = s_triangles[i];
        if (camera >= 0 && (tri.hiddenCameras & (1u << camera)) != 0) continue;
        // The free camera drops shell faces turned away from it (rasterizer
        // culling); props stay two-sided.
        const bool cull = modern && tri.shell;
        const Material& material = s_materials[tri.material];
        if (material.opacity < 1.0f) {
            if (material.opacity <= 0.0f) continue;
            const auto key = std::make_pair(tri.object, (unsigned int)tri.material * 2 + (cull ? 1u : 0u));
            Group& group = transparent[key];
            if (group.indices.empty()) {
                group.draw = {0, 0, material.texture, material.sampler,
                              MARNI_BLEND_ALPHA, MARNI_MESH_TINTED, 0, false, cull};
                memcpy(group.draw.surface, material.surface, sizeof(group.draw.surface));
                group.draw.surface[3] = 0.0f;
            }
            Center& center = centers[tri.object];
            for (unsigned int k = 0; k < 3; ++k) {
                group.indices.push_back((unsigned int)i * 3 + k);
                center.sum[0] += tri.v[k].x;
                center.sum[1] += tri.v[k].y;
                center.sum[2] += tri.v[k].z;
                ++center.corners;
            }
            continue; // No opaque, projected-background or detail overlay for glass.
        }
        if (material.surface[1] < 0.0f) {
            // Leaf cards write their own cut-out depth (MarniMeshIsCutout). The
            // original pictures already show their plants.
            if (fixedBackground != MARNI_NULL_HANDLE) continue;
            add(7, i, material.texture, material.sampler, MARNI_BLEND_ALPHA, MARNI_MESH_TINTED, 0, false);
            continue;
        }
        const int projection = tri.projection;
        if (reconstructed && projection >= 0 &&
                s_projectionTextures[projection] != MARNI_NULL_HANDLE) {
            const MarniHandle art = s_projectionTextures[projection];
            const MarniMeshShading artShading =
                art == fixedBackground ? MARNI_MESH_SCREEN : MARNI_MESH_TINTED;
            if (tri.patch >= 0) {
                add(0, i, s_patchTextures[tri.patch], MARNI_SAMPLER_LINEAR_WRAP,
                    MARNI_BLEND_DISABLE, MARNI_MESH_TINTED, 1, cull);
                add(1, i, art, MARNI_SAMPLER_LINEAR, MARNI_BLEND_ALPHA,
                    art == fixedBackground ? MARNI_MESH_SCREEN : MARNI_MESH_SHADED, 0, cull);
            } else {
                add(0, i, art, MARNI_SAMPLER_LINEAR, MARNI_BLEND_DISABLE, artShading, 0, cull);
            }
        } else if (tri.patch >= 0) {
            add(0, i, s_patchTextures[tri.patch], MARNI_SAMPLER_LINEAR_WRAP,
                MARNI_BLEND_DISABLE, MARNI_MESH_TINTED, 0, cull);
        } else {
            add(0, i, s_materials[tri.material].texture, s_materials[tri.material].sampler,
                MARNI_BLEND_DISABLE, MARNI_MESH_TINTED, 0, cull);
        }
        if (fixedBackground != MARNI_NULL_HANDLE)
            add(2, i, fixedBackground, MARNI_SAMPLER_POINT, MARNI_BLEND_ALPHA,
                MARNI_MESH_SCREEN_FEATHER, 0, false);
        if (modern && tri.detail >= 0 &&
                s_detailTextures[tri.detail] != MARNI_NULL_HANDLE)
            add(3, i, s_detailTextures[tri.detail], MARNI_SAMPLER_LINEAR_WRAP,
                MARNI_BLEND_DETAIL, MARNI_MESH_DETAIL, 2, cull);
    }

    std::vector<unsigned int> indices;
    view->draws.clear();
    view->transparent.clear();
    view->levels.clear();
    for (auto& entry : groups) {
        MarniMeshDraw draw = entry.second.draw;
        draw.first = (unsigned int)indices.size();
        draw.count = (unsigned int)entry.second.indices.size();
        indices.insert(indices.end(), entry.second.indices.begin(), entry.second.indices.end());
        const int material = (int)((entry.first >> 48) & 0xffff);
        size_t level = 0;
        while (level < s_levels.size() && s_levels[level].material != material) ++level;
        if (level < s_levels.size()) view->levels.push_back(std::make_pair((int)level, draw));
        else view->draws.push_back(draw);
    }
    // Leaf cards after everything solid, for their softened edges to blend over.
    std::stable_partition(view->draws.begin(), view->draws.end(),
                          [](const MarniMeshDraw& d) { return !MarniMeshIsCutout(d); });
    for (auto& entry : transparent) {
        MeshView::TransparentDraw item = {};
        item.object = entry.first.first;
        item.draw = entry.second.draw;
        item.draw.first = (unsigned int)indices.size();
        item.draw.count = (unsigned int)entry.second.indices.size();
        indices.insert(indices.end(), entry.second.indices.begin(), entry.second.indices.end());
        const Center& center = centers[item.object];
        for (int k = 0; k < 3; ++k) item.center[k] = (float)(center.sum[k] / center.corners);
        view->transparent.push_back(item);
    }
    view->built = true;
    view->indices = indices.empty() ? 0 : Marni_DX()->CreateMeshBuffer(
        indices.data(), (unsigned int)(indices.size() * sizeof(unsigned int)), true);
    dbg_printf("[room3d] gpu view %d: %u triangles in %u draws (%.1f ms)\n", key,
               (unsigned int)(indices.size() / 3), (unsigned int)view->draws.size(),
               std::chrono::duration<double, std::milli>(std::chrono::steady_clock::now() - buildStart).count());
    return indices.empty() || view->indices != 0;
}

// Glides every two-height surface towards the height its flag asks for.
void UpdateLevels()
{
    const auto now = std::chrono::steady_clock::now();
    const float seconds = std::min(0.1f, std::chrono::duration<float>(now - s_levelClock).count());
    s_levelClock = now;
    for (LiveLevel& level : s_levels) {
        const float want = LevelDown(level.bit) ? level.drop : 0.0f;
        const float step = (level.bit & 512) ? std::fabs(level.drop) : std::fabs(level.drop) * seconds / 2.5f;
        level.offset = std::fabs(want - level.offset) <= step ? want : level.offset + (want > level.offset ? step : -step);
    }
}

// Draws the room from the GPU copy; false leaves the frame to the CPU path.
bool RenderMesh(const RoomCameraBasis& camera, bool modern, float scaleX, float scaleY,
                float centerX, float centerY, float focal, float nearZ)
{
    if (s_sourceView || s_meshFailed) {s_modernLit=false;Marni_DX()->SetModernLighting(ModernLight::Frame(),0);return false;}
    int& vertices=s_modernLit?s_modernVertices:s_meshVertices;
    if ((vertices == 0 || (s_modernLit && !s_lightingBuilt)) && !UploadMeshVertices(s_modernLit)) {
        s_meshFailed = true;s_modernLit=false;Marni_DX()->SetModernLighting(ModernLight::Frame(),0);
        dbg_printf("[room3d] gpu mesh unavailable, projecting on the CPU\n");
        return false;
    }
    const int key = MeshViewKey(modern, ModernCamera_Active(), (unsigned int)g_roomCameraId);
    MeshView& view = s_meshViews[key];
    if (!view.built && !BuildMeshView(key, &view)) {
        s_meshFailed = true;s_modernLit=false;Marni_DX()->SetModernLighting(ModernLight::Frame(),0);
        return false;
    }
    MarniMeshView params;
    for (int i = 0; i < 3; ++i) {
        params.from[i] = camera.from[i];
        params.right[i] = camera.right[i];
        params.down[i] = camera.down[i];
        params.forward[i] = camera.forward[i];
    }
    params.focal = focal;
    params.scaleX = scaleX;
    params.scaleY = scaleY;
    params.centerX = centerX;
    params.centerY = centerY;
    params.nearZ = nearZ;
    // The depth ramp is linear in view Z (TmdViewZToNdc); sample its slope.
    params.depthScale = (DepthNdc(2000.0f) - DepthNdc(1000.0f)) / 1000.0f;
    params.depthOffset = DepthNdc(1000.0f) - 1000.0f * params.depthScale;
    params.shade = s_activeShade;
    s_roomPassView = params;
    s_roomPassKey = key;
    s_lighting.frame.screen[0]=focal*scaleX;s_lighting.frame.screen[1]=focal*scaleY;s_lighting.frame.screen[2]=centerX;s_lighting.frame.screen[3]=centerY;
    DWORD width=0,height=0;Marni_DX()->GetBackBufferSize(&width,&height);s_lighting.frame.camera[0][3]=(float)height;
    if(s_modernLit){Marni_DX()->SetModernLighting(s_lighting.frame,s_shadowAtlas);if(!Marni_DX()->BeginModernWorld()){s_modernLit=false;Marni_DX()->SetModernLighting(ModernLight::Frame(),0);return false;}}
    if (view.draws.empty()) return true; // Glass-only views still establish the lit world target.
    const bool drawn=Marni_DX()->DrawMesh(vertices, view.indices, params,
                                view.draws.data(), (int)view.draws.size());
    if(!drawn && s_modernLit){Marni_DX()->EndModernWorld();s_modernLit=false;Marni_DX()->SetModernLighting(ModernLight::Frame(),0);}
    if (drawn && !view.levels.empty()) {
        UpdateLevels();
        for (const auto& item : view.levels) {     // moving the eye up sinks the surface
            MarniMeshView moved = params;
            moved.from[1] -= s_levels[item.first].offset;
            Marni_DX()->DrawMesh(vertices, view.indices, moved, &item.second, 1);
        }
    }
    return drawn;
}

// Port-only world-space dust motes. Depth-tested with the room and later actors;
// positions use simulation time, so camera changes cannot restart the effect.
void RenderModernDust(const RoomCameraBasis& camera,float scaleX,float scaleY,float cx,float cy,float focal,float nearZ){
 if(!s_modernLit || !s_lightingBuilt || s_lighting.frame.effects[1]<=0)return;
 if(!s_dustTexture){unsigned char pixels[16*16*4];for(int y=0;y<16;++y)for(int x=0;x<16;++x){float dx=(x-7.5f)/7.5f,dy=(y-7.5f)/7.5f;float a=std::max(0.f,1-dx*dx-dy*dy);int i=(y*16+x)*4;pixels[i]=pixels[i+1]=pixels[i+2]=(unsigned char)(a*a*255);pixels[i+3]=255;}s_dustTexture=Marni_DX()->CreateTexture(16,16,32,pixels,NULL,NULL);}
 std::vector<float> batch;const auto&f=s_lighting.frame;
 for(int l=0;l<(int)f.effects[2];++l)for(int k=0;k<12;++k){float seed=(float)(l*19+k*7+1);float t=f.env[3];
  ModernLight::V lamp(f.pos[l][0],f.pos[l][1],f.pos[l][2]);
  ModernLight::V p=lamp+ModernLight::V(std::sin(seed*2.3f+t*.07f)*1800,500+std::sin(seed*1.7f+t*.05f)*1200,std::cos(seed*3.7f+t*.06f)*1800);
  ModernLight::V d=p-lamp;float distance=d.length();if(s_lighting.trace(lamp,d.unit(),distance)<distance-50)continue;
  const int corners[6]={0,1,2,0,2,3};float quad[4][10];bool good=true;
  for(int j=0;j<4;++j){float x=(j==0||j==3)?-9.f:9.f,y=j<2?-9.f:9.f;Vertex v={};v.x=p.x+camera.right[0]*x+camera.down[0]*y;v.y=p.y+camera.right[1]*x+camera.down[1]*y;v.z=p.z+camera.right[2]*x+camera.down[2]*y;v.u=j==0||j==3?0:1;v.v=j<2?0:1;
   float brightness=std::min(.14f,f.effects[1]*15.f);v.r=f.color[l][0]*brightness;v.g=f.color[l][1]*brightness;v.b=f.color[l][2]*brightness;v.a=1;good=Project(v,camera,scaleX,scaleY,cx,cy,focal,nearZ,quad[j])&&good;}
  if(good)for(int j:corners)batch.insert(batch.end(),quad[j],quad[j]+10);
 }
 if(!batch.empty())Marni_DX()->DrawTriangles3D(batch.data(),(int)batch.size()/30,s_dustTexture,MARNI_SAMPLER_LINEAR,MARNI_BLEND_ADD,false);
}

// Port-only arrival support query. The original RDT height is a floor hint,
// not a ray origin: a regenerated gallery may be below that old entry height.
// Keep separate floors distinct and reject ceilings, walls and furniture.
bool FindWalkFloor(float x, float z, float referenceY, float* height)
{
    if (!height || !std::isfinite(x) || !std::isfinite(z) || !std::isfinite(referenceY)) return false;
    float best = 4096.0f;
    bool found = false;
    for (const Triangle& tri : s_triangles) {
        if (!tri.walkSurface || IsWater(tri)) continue;
        const Vertex& a=tri.v[0];const Vertex& b=tri.v[1];const Vertex& c=tri.v[2];
        const float ux=b.x-a.x, uy=b.y-a.y, uz=b.z-a.z;
        const float vx=c.x-a.x, vy=c.y-a.y, vz=c.z-a.z;
        const float nx=uy*vz-uz*vy, ny=uz*vx-ux*vz, nz=ux*vy-uy*vx;
        if (ny>=-0.0001f || ny*ny<0.49f*(nx*nx+ny*ny+nz*nz)) continue;
        const float den=(b.z-c.z)*(a.x-c.x)+(c.x-b.x)*(a.z-c.z);
        const float wa=((b.z-c.z)*(x-c.x)+(c.x-b.x)*(z-c.z))/den;
        const float wb=((c.z-a.z)*(x-c.x)+(a.x-c.x)*(z-c.z))/den;
        if (wa<-0.0001f || wb<-0.0001f || wa+wb>1.0001f) continue;
        const float y=wa*a.y+wb*b.y+(1-wa-wb)*c.y;
        const float delta=fabsf(y-referenceY);
        if (delta<best) {best=delta;*height=y;found=true;}
    }
    return found;
}

} // namespace

bool Room3D_IsActive(void);

bool Room3D_HidesObjectModel(int index)
{
    return index >= 0 && index < 32 && (s_hiddenObjectModels & (1u << index)) != 0 &&
        Room3D_IsActive();
}

bool Room3D_ScreenCloseUp(void);

bool Room3D_IsActive(void)
{
    // Opt-in transition telemetry (RE1_DEBUGLOG=2) for scripted runtime tests.
    // This reports observations, not pass/fail; the runner asserts their order.
    static const bool trace = dbg_verbose();
    if (trace) {
        const unsigned int screen = (unsigned int)g_main_state_flags &
            (MSF_ROOM_TRANSITION | MSF_MENU_ACTIVE | MSF_SCREEN_STANDALONE);
        static unsigned int lastScreen = ~0u;
        static int lastStage = -1, lastRoom = -1, lastCamera = -1;
        if (screen != lastScreen || lastStage != (int)g_stageId ||
            lastRoom != (int)g_roomId || lastCamera != (int)g_roomCameraId) {
            dbg_printf("[room3d-test] stage=%u room=%02X camera=%u menu=%u door=%u standalone=%u\n",
                (unsigned int)g_stageId + 1, (unsigned int)g_roomId,
                (unsigned int)g_roomCameraId,
                (screen & MSF_MENU_ACTIVE) ? 1u : 0u,
                (screen & MSF_ROOM_TRANSITION) ? 1u : 0u,
                (screen & MSF_SCREEN_STANDALONE) ? 1u : 0u);
            lastScreen = screen; lastStage = g_stageId;
            lastRoom = g_roomId; lastCamera = g_roomCameraId;
        }
        static int lastX = -100000, lastZ = -100000;
        const int x = (int)g_playerEntity.position.x;
        const int z = (int)g_playerEntity.position.z;
        if (std::abs(x - lastX) + std::abs(z - lastZ) >= 250) {
            dbg_printf("[room3d-position] room=%02X x=%d y=%d z=%d angle=%u\n",
                (unsigned int)g_roomId, x, (int)g_playerEntity.position.y, z,
                (unsigned int)(g_playerEntity.directionAngle & 0xfff));
            lastX = x; lastZ = z;
        }
    }

    // Door animations use their own camera and model scene while the next
    // RDT may already be loaded. Its room must not appear behind the door.
    // Inventory/item-box and standalone screens own their background as well;
    // drawing the room here would overwrite menu fills queued before 3D.
    if ((g_main_state_flags & (MSF_ROOM_TRANSITION | MSF_MENU_ACTIVE |
                               MSF_SCREEN_STANDALONE)) != 0) return false;
    // Validate the frame before touching room assets. At startup the global
    // room index is zero, but no RDT camera exists yet; loading that unrelated
    // room's 4K textures delayed the logos/title despite drawing no room.
    RoomCameraBasis camera;
    if (plat_video_is_active() || g_sceneRenderParam <= 0 || Marni_DX() == NULL ||
        !BuildRoomCameraBasis(&camera) || !LoadRoomMesh())return false;
    // A computer screen or a keypad is the picture itself, with its windows and
    // the player's hands drawn over it.
    if (Room3D_ScreenCloseUp()) return false;
    // A script may take the camera, but never replace a modern room with its
    // old picture. Classic fixed-camera mode retains authored backdrop slots.
    if (!ModernCamera_Enabled() && g_roomCameraId < 32 &&
        (s_backdropCameras & (1u << g_roomCameraId)) != 0)
        return false;
    return true;
}

// Port addition: an interactive screen (check_and_display_interactive_screen)
// is up on a camera whose picture is a close-up of that screen.
bool Room3D_ScreenCloseUp(void)
{
    return Flg_ck((int)g_ScenarioFlags, 0x20) != 0 && g_roomCameraId < 32 &&
           (s_backdropCameras & (1u << g_roomCameraId)) != 0;
}

// The RDT's per-camera mask sprites exist so the player can pass behind
// objects painted into a flat backdrop. A room mesh occludes the player
// through the depth buffer instead, so drawing those sprites over it paints
// the original stairs and columns on top of the replacement geometry.
// RE1_ROOM3D_KEEP_MASKS=1 restores them for comparison.
bool Room3D_SuppressRoomMasks(void)
{
    static const bool keep = std::getenv("RE1_ROOM3D_KEEP_MASKS") != NULL;
    if (keep || !Room3D_IsActive()) return false;
    static int lastStage = -1, lastRoom = -1;
    if (lastStage != (int)g_stageId || lastRoom != (int)g_roomId) {
        dbg_printf("[room3d] room mask sprites suppressed for stage %u room %02X\n",
                   (unsigned int)g_stageId + 1, (unsigned int)g_roomId);
        lastStage = g_stageId; lastRoom = g_roomId;
    }
    return true;
}

void Room3D_Render(void)
{
    s_roomPassReady = s_roomPassGpu = false;
    s_modernLit=false;
    if(Marni_DX()) Marni_DX()->SetModernLighting(ModernLight::Frame(),0);
    if (!Room3D_IsActive()) return;
    TickTextureStreaming();

    RoomCameraBasis camera;
    if (!BuildRoomCameraBasis(&camera)) return;
    // Room appearance follows the selected mode, not who controls the camera.
    // During a cutscene the original shot still supplies the camera basis.
    const bool modern = ModernCamera_Enabled();
    if(!modern)LoadDeferredProjectionTexture(g_roomCameraId);
    const char* lightingEnv=std::getenv("RE1_MODERN_LIGHTING");
    s_modernLit=modern && s_lighting.valid && (!lightingEnv || lightingEnv[0]!='0');
    s_lightingCamera=camera;
    s_activeShade = ((unsigned int)g_roomCameraId < 32 &&
                     (s_shadedCameras & (1u << g_roomCameraId)) != 0)
        ? s_cameraShade[g_roomCameraId] : 1.0f;
    if(s_modernLit)
        s_activeShade=s_lighting.applyCamera(g_roomCameraId,s_activeShade);
    if(s_modernLit){
        auto& f=s_lighting.frame;
        // Game simulation time: effects freeze while menus pause the game.
        f.env[3]=s_lightingTime;
        for(int j=0;j<3;++j){f.camera[0][j]=camera.from[j];f.camera[1][j]=camera.right[j];f.camera[2][j]=camera.down[j];f.camera[3][j]=camera.forward[j];}
        f.effects[3]=0;
        // A person is an upright capsule: centre 900 over the feet, 600 half height.
        const auto actor=[&](float x,float y,float z,float radius,float half){int i=(int)f.effects[3];if(i>=ModernLight::MaxActors)return;f.actors[i][0]=x;f.actors[i][1]=y;f.actors[i][2]=z;f.actors[i][3]=radius;f.height[i][0]=half;f.effects[3]+=1;};
        const auto person=[&](const auto& entity){const auto* t=entity.scaMatrixData.localMatrix.t;actor((float)t[0],(float)t[1]-900,(float)t[2],240,600);};
        person(g_playerEntity);
        // Plant 42 (id 8) is six parts hung from the ceiling at y -7000. Human
        // capsules up there shaded nothing: its first part, the body, stands
        // for the root bundle that reaches down to the rug.
        bool plant=false;
        for(int i=0;i<30;++i) if((g_EnemiesList[i].status_flags&1)!=0){
            const auto* t=g_EnemiesList[i].scaMatrixData.localMatrix.t;
            if(g_EnemiesList[i].id==8 && t[1]<-5000){
                if(!plant)actor((float)t[0],-2700,(float)t[2],620,1900);
                plant=true;
            } else person(g_EnemiesList[i]);
        }
        // Statues and crates that can be pushed are object models: the baked
        // shadows know nothing of them, so they stood on the floor with none.
        for(int i=0;i<14 && i<g_RdtPointer->omodel_slot_count;++i){
            unsigned char* o=(unsigned char*)g_omodel_table[i];
            if(!o || (o[0]&1)==0 || *(int*)(o+0x14)==0 || Room3D_HidesObjectModel(i))continue;
            const float hx=*(short*)(o+0x8a),hz=*(short*)(o+0x8e),half=hx<hz?hx:hz;
            if(half<300 || hx>900 || hz>900)continue;          // switches; cupboards and lifts
            float dx=0,dz=0;RoomObject_SpaceShift(o,true,&dx,&dz);
            const float tall=2.0f**(short*)(o+0x8c),rise=tall>600 && tall<3600?tall*.5f:1000.0f;
            actor((float)*(int*)(o+0x34)+dx,(float)*(int*)(o+0x38)-rise,(float)*(int*)(o+0x3c)+dz,half*.85f,rise);
        }
        Marni_DX()->SetModernLighting(f,s_shadowAtlas);
    }
    const bool followCamera = ModernCamera_Active();
    float scaleX, scaleY;
    MarniGetRenderScale(&scaleX, &scaleY);
    const float centerX = (float)g_SubpixelOffsetX * scaleX;
    const float centerY = (float)g_SubpixelOffsetY * scaleY;
    const float focal = (float)g_sceneRenderParam;
    const float nearPlane = focal * 2.0f;
    float nearZ = nearPlane > kNearFloor ? nearPlane : kNearFloor;
    // When the follow camera's boom passes through a wall, everything nearer
    // than that wall is cut away so the shot always reaches the player.
    const float wallClip = ModernCamera_WallClipDepth();
    if (wallClip > nearZ) nearZ = wallClip;
    s_roomPassCamera = camera;
    s_roomPassReady = true;
    s_roomPassView.focal = focal;
    s_roomPassView.scaleX = scaleX; s_roomPassView.scaleY = scaleY;
    s_roomPassView.centerX = centerX; s_roomPassView.centerY = centerY;
    s_roomPassView.nearZ = nearZ;
    if (RenderMesh(camera, modern, scaleX, scaleY, centerX, centerY, focal, nearZ)) {
        s_roomPassGpu = true;
        RenderModernDust(camera,scaleX,scaleY,centerX,centerY,focal,nearZ);return;
    }

    // A fixed camera with its background loaded draws every face with that
    // background, mapped by the face's own screen position: the original
    // art (or its HD replacement) with the mesh's depth behind it. The free
    // camera draws each assigned face from its own camera's background.
    const MarniHandle fixedBackground =
        (!modern && s_hasProjection && (unsigned int)g_roomCameraId < 32)
        ? s_projectionTextures[g_roomCameraId] : MARNI_NULL_HANDLE;

    float batch[kTrianglesPerBatch * 30];
    int batchCount = 0;
    MarniHandle batchTexture = MARNI_NULL_HANDLE;
    MarniSampler batchSampler = MARNI_SAMPLER_POINT;
    MarniBlend batchBlend = MARNI_BLEND_DISABLE;
    const auto flush = [&]() {
        if (batchCount > 0) {
            // Blended layers test depth but do not write it.
            Marni_DX()->DrawTriangles3D(batch, batchCount, batchTexture, batchSampler,
                                        batchBlend, batchBlend == MARNI_BLEND_DISABLE);
            batchCount = 0;
        }
    };
    // `adjust` (optional) rewrites a projected triangle's colours from its
    // clipped corners; returning false drops it.
    const auto emit = [&](const Vertex source[3], MarniHandle texture, MarniSampler sampler,
                          MarniBlend blend,
                          bool (*adjust)(float*, const Vertex* const*, float) = NULL) {
        // The camera sits inside the room, so large floor/wall triangles
        // often cross its near plane. Clip them in room space before
        // perspective projection; dropping a triangle with one behind-camera
        // corner erased the entire floor and left only distant wall fragments.
        Vertex clipped[4];
        const int clippedCount = ClipTriangleToNearPlane(source, camera, nearZ, clipped);
        for (int fan = 1; fan + 1 < clippedCount; ++fan) {
            const Vertex* triangle[3] = { &clipped[0], &clipped[fan], &clipped[fan + 1] };
            float vertices[30];
            bool visible = true;
            for (int v = 0; v < 3; ++v) {
                if (!Project(*triangle[v], camera, scaleX, scaleY, centerX, centerY, focal,
                             nearZ, vertices + v * 10)) {
                    visible = false;
                    break;
                }
            }
            if (!visible) continue;
            if (adjust != NULL && !adjust(vertices, triangle, focal * scaleY)) continue;
            if (fixedBackground != MARNI_NULL_HANDLE && texture == fixedBackground) {
                for (int v = 0; v < 3; ++v) {
                    float* out = vertices + v * 10;
                    out[4] = ((out[0] - centerX) / scaleX + 160.0f) / 320.0f;
                    out[5] = ((out[1] - centerY) / scaleY + 120.0f) / 240.0f;
                    out[6] = out[7] = out[8] = 1.0f;
                }
            }
            if (batchCount > 0 && (texture != batchTexture || sampler != batchSampler ||
                                   blend != batchBlend))
                flush();
            batchTexture = texture;
            batchSampler = sampler;
            batchBlend = blend;
            memcpy(batch + batchCount * 30, vertices, sizeof(vertices));
            if (++batchCount == kTrianglesPerBatch) flush();
        }
    };

    std::vector<size_t> fading, detailed, framed;
    for (size_t i = 0; i < s_triangles.size(); ++i) {
        if (!s_sourceView && s_materials[s_triangles[i].material].opacity < 1.0f) continue;
        // Per-camera hides were authored for the fixed cameras; a free
        // camera sees the whole room.
        if (!followCamera && (unsigned int)g_roomCameraId < 32 &&
            (s_triangles[i].hiddenCameras & (1u << g_roomCameraId)) != 0)
            continue;
        if (modern && s_triangles[i].shell) {
            // A free camera can end up behind a wall; the shell faces into the
            // room, so drop the faces turned away from the viewer rather than
            // let a wall's back fill the screen.
            const Vertex* t = s_triangles[i].v;
            const float e1[3] = { t[1].x - t[0].x, t[1].y - t[0].y, t[1].z - t[0].z };
            const float e2[3] = { t[2].x - t[0].x, t[2].y - t[0].y, t[2].z - t[0].z };
            const float n[3] = { e1[1] * e2[2] - e1[2] * e2[1],
                                 e1[2] * e2[0] - e1[0] * e2[2],
                                 e1[0] * e2[1] - e1[1] * e2[0] };
            const float toEye[3] = { camera.from[0] - t[0].x, camera.from[1] - t[0].y,
                                     camera.from[2] - t[0].z };
            if (n[0] * toEye[0] + n[1] * toEye[1] + n[2] * toEye[2] < 0.0f) continue;
        }
        const Triangle& tri = s_triangles[i];
        const int projection = tri.projection;
        if (s_sourceView) {
            Vertex flat[3];
            float c[3] = { 0.25f, 0.25f, 0.25f };
            // RE1_QA_SOURCE=2: colour by material instead (index logged at
            // load): red holds index % 32 as (i * 8 + 4) / 255, green which
            // 32 (0.25, 0.75), so a QA frame names the object under a pixel.
            static const char* sourceMode = std::getenv("RE1_QA_SOURCE");
            if (sourceMode != NULL && sourceMode[0] == '2') {
                c[0] = ((tri.material % 32) * 8 + 4) / 255.0f;   // index mod 32 in red
                c[1] = (tri.material / 32) * 0.5f + 0.25f;        // which 32
                c[2] = 0.5f;
            } else if (projection >= 0) {
                for (int k = 0; k < 3; ++k) c[k] = kSourceColours[projection % 8][k] * (projection >= 8 ? 0.6f : 1.0f);
            } else if (tri.patch >= 0) {
                c[0] = c[1] = c[2] = 0.65f;
            }
            for (int v = 0; v < 3; ++v) {
                flat[v] = tri.v[v];
                flat[v].r = c[0]; flat[v].g = c[1]; flat[v].b = c[2];
            }
            emit(flat, MARNI_NULL_HANDLE, MARNI_SAMPLER_POINT, MARNI_BLEND_DISABLE);
            continue;
        }
        if (modern && tri.detail >= 0) detailed.push_back(i);
        // A fixed camera's own background covers its original frame (pass
        // below); the sides of a wide display show the room as the free
        // camera textures it.
        if (fixedBackground != MARNI_NULL_HANDLE) framed.push_back(i);
        const bool reconstructed = modern || fixedBackground != MARNI_NULL_HANDLE;
        if (reconstructed && projection >= 0 &&
                   s_projectionTextures[projection] != MARNI_NULL_HANDLE) {
            if (tri.patch >= 0) {
                // Fading into the wall's tile: the tile first, the art over
                // it in the second pass.
                Vertex under[3];
                for (int v = 0; v < 3; ++v) {
                    under[v] = tri.v[v];
                    under[v].u = tri.v[v].tu;
                    under[v].v = tri.v[v].tv;
                }
                emit(under, s_patchTextures[tri.patch], MARNI_SAMPLER_LINEAR_WRAP,
                     MARNI_BLEND_DISABLE);
                fading.push_back(i);
            } else {
                // Seen from a new angle the 320x240 art is magnified; filter it.
                emit(tri.v, s_projectionTextures[projection], MARNI_SAMPLER_LINEAR,
                     MARNI_BLEND_DISABLE);
            }
        } else if (tri.patch >= 0) {
            emit(tri.v, s_patchTextures[tri.patch], MARNI_SAMPLER_LINEAR_WRAP,
                 MARNI_BLEND_DISABLE);
        } else {
            emit(tri.v, s_materials[tri.material].texture, s_materials[tri.material].sampler,
                 MARNI_BLEND_DISABLE);
        }
    }
    flush();
    for (size_t k = 0; k < fading.size(); ++k) {
        const Triangle& tri = s_triangles[fading[k]];
        Vertex over[3];
        for (int v = 0; v < 3; ++v) {
            over[v] = tri.v[v];
            over[v].r = over[v].g = over[v].b = 1.0f;
        }
        emit(over, s_projectionTextures[tri.projection], MARNI_SAMPLER_LINEAR,
             MARNI_BLEND_ALPHA);
    }
    flush();

    // The fixed camera's background, exactly as authored inside its 4:3 frame
    // (UVs from screen position), over the reconstruction: clipped to the
    // frame's left and right edges in room space, the outer kFeather pixels
    // blended so the original art fades into the wide sides.
    if (!framed.empty()) {
        static const float kFeather = 12.0f;
        struct Region { float lowEdge, highEdge; bool blend; };
        // x in frame pixels from the centre: inner, left band, right band.
        const Region regions[3] = {
            { -(160.0f - kFeather), 160.0f - kFeather, false },
            { -160.0f, -(160.0f - kFeather), true },
            { 160.0f - kFeather, 160.0f, true },
        };
        s_featherCenterX = centerX;
        s_featherScaleX = scaleX;
        for (size_t k = 0; k < framed.size(); ++k) {
            const Triangle& tri = s_triangles[framed[k]];
            for (int r = 0; r < 3; ++r) {
                Vertex polygon[9], scratch[9];
                for (int v = 0; v < 3; ++v) { polygon[v] = tri.v[v]; polygon[v].a = 1.0f; }
                int count = 3;
                // sx >= low  <=>  focal * x - low * z >= 0;  sx <= high  <=>  -focal * x + high * z >= 0
                const float planes[2][2] = { { focal, -regions[r].lowEdge },
                                             { -focal, regions[r].highEdge } };
                for (int q = 0; q < 2 && count >= 3; ++q) {
                    float n[3];
                    for (int axis = 0; axis < 3; ++axis)
                        n[axis] = camera.right[axis] * planes[q][0] + camera.forward[axis] * planes[q][1];
                    const float d = -(n[0] * camera.from[0] + n[1] * camera.from[1] + n[2] * camera.from[2]);
                    count = ClipPolygonToPlane(polygon, count, n, d, scratch);
                    for (int v = 0; v < count; ++v) polygon[v] = scratch[v];
                }
                for (int fan = 1; fan + 1 < count; ++fan) {
                    const Vertex piece[3] = { polygon[0], polygon[fan], polygon[fan + 1] };
                    if (regions[r].blend) {
                        emit(piece, fixedBackground, MARNI_SAMPLER_POINT, MARNI_BLEND_ALPHA,
                             [](float* vertices, const Vertex* const*, float) {
                                 for (int v = 0; v < 3; ++v) {
                                     float* out = vertices + v * 10;
                                     const float x = fabsf((out[0] - s_featherCenterX) / s_featherScaleX);
                                     float alpha = (160.0f - x) / 12.0f;
                                     out[9] = alpha < 0.0f ? 0.0f : (alpha > 1.0f ? 1.0f : alpha);
                                 }
                                 return true;
                             });
                    } else {
                        emit(piece, fixedBackground, MARNI_SAMPLER_POINT, MARNI_BLEND_DISABLE);
                    }
                }
            }
        }
        flush();
    }

    // Detail grain over magnified art: where the screen shows more pixels
    // per room unit than the art has texels, multiply in the material's
    // grain, from nothing at 1.5x magnification to full strength at 4.5x.
    // Colour 2s and alpha s blend as dst * (1 - s + 2s * grain), so the
    // grain's mean (0.5) leaves the art unchanged.
    for (size_t k = 0; k < detailed.size(); ++k) {
        const Triangle& tri = s_triangles[detailed[k]];
        if (s_detailTextures[tri.detail] == MARNI_NULL_HANDLE) continue;
        Vertex grain[3];
        for (int v = 0; v < 3; ++v) {
            grain[v] = tri.v[v];
            grain[v].u = tri.v[v].du;
            grain[v].v = tri.v[v].dv;
        }
        emit(grain, s_detailTextures[tri.detail], MARNI_SAMPLER_LINEAR_WRAP, MARNI_BLEND_DETAIL,
             [](float* vertices, const Vertex* const* corners, float pixelsPerUnitAtOne) {
                 static const float kStrength = 0.3f;
                 bool any = false;
                 for (int v = 0; v < 3; ++v) {
                     float* out = vertices + v * 10;
                     const float screen = pixelsPerUnitAtOne / (out[3] > 1.0f ? out[3] : 1.0f);
                     const float art = corners[v]->density > 1e-4f ? corners[v]->density : 1e-4f;
                     float s = (screen / art - 1.5f) / 3.0f;
                     s = (s < 0.0f ? 0.0f : (s > 1.0f ? 1.0f : s)) * kStrength;
                     out[6] = out[7] = out[8] = 2.0f * s;
                     out[9] = s;
                     if (s > 0.005f) any = true;
                 }
                 return any;
             });
    }
    flush();
}

// Port-only late material pass: actors have already populated the shared depth
// buffer, and HDR composition has not yet consumed the physical room target.
// Explicit dissolve applies to static material UVs, never to an art overlay.
void Room3D_RenderTransparent(void)
{
    if (!s_hasTransparency || !s_roomPassReady || s_sourceView || !Room3D_IsActive()) return;
    const RoomCameraBasis& camera = s_roomPassCamera;
    const auto depth = [&](const float* center) {
        return (center[0]-camera.from[0])*camera.forward[0] +
               (center[1]-camera.from[1])*camera.forward[1] +
               (center[2]-camera.from[2])*camera.forward[2];
    };
    if (s_roomPassGpu) {
        const MeshView& view = s_meshViews[s_roomPassKey];
        if (view.transparent.empty()) return;
        std::vector<MeshView::TransparentDraw> ordered = view.transparent;
        std::stable_sort(ordered.begin(), ordered.end(), [&](const MeshView::TransparentDraw& a,
                                                           const MeshView::TransparentDraw& b) {
            const float da = depth(a.center), db = depth(b.center);
            return da != db ? da > db : a.object < b.object;
        });
        std::vector<MarniMeshDraw> draws;
        draws.reserve(ordered.size());
        for (const auto& item : ordered) draws.push_back(item.draw);
        if (s_modernLit) Marni_DX()->SetModernLighting(s_lighting.frame, s_shadowAtlas);
        const int vertices = s_modernLit ? s_modernVertices : s_meshVertices;
        if (Marni_DX()->DrawMesh(vertices, view.indices, s_roomPassView,
                               draws.data(), (int)draws.size())) return;
        // A backend allocation/draw failure still leaves the complete clipped
        // alpha geometry available through the same CPU reference as the room.
    }

    struct Object {
        unsigned int id;
        float center[3] = {};
        double sum[3] = {};
        std::vector<size_t> triangles;
    };
    std::map<unsigned int, Object> objects;
    for (size_t i = 0; i < s_triangles.size(); ++i) {
        const Triangle& tri = s_triangles[i];
        const float opacity = s_materials[tri.material].opacity;
        if (opacity <= 0 || opacity >= 1) continue;
        if (!ModernCamera_Active() && (unsigned int)g_roomCameraId < 32 &&
            (tri.hiddenCameras & (1u << g_roomCameraId))) continue;
        if (ModernCamera_Enabled() && tri.shell) {
            const Vertex* t = tri.v;
            const float a[3] = {t[1].x-t[0].x,t[1].y-t[0].y,t[1].z-t[0].z};
            const float b[3] = {t[2].x-t[0].x,t[2].y-t[0].y,t[2].z-t[0].z};
            const float facing = (a[1]*b[2]-a[2]*b[1])*(camera.from[0]-t[0].x) +
                                 (a[2]*b[0]-a[0]*b[2])*(camera.from[1]-t[0].y) +
                                 (a[0]*b[1]-a[1]*b[0])*(camera.from[2]-t[0].z);
            if (facing < 0) continue;
        }
        Object& object = objects[tri.object]; object.id = tri.object;
        object.triangles.push_back(i);
        for (const Vertex& v : tri.v) {
            object.sum[0] += v.x; object.sum[1] += v.y; object.sum[2] += v.z;
        }
    }
    std::vector<Object*> ordered;
    for (auto& entry : objects) {
        Object& object = entry.second;
        for (int k=0;k<3;++k) object.center[k] = (float)(object.sum[k]/(object.triangles.size()*3));
        ordered.push_back(&object);
    }
    std::stable_sort(ordered.begin(), ordered.end(), [&](const Object* a, const Object* b) {
        const float da = depth(a->center), db = depth(b->center);
        return da != db ? da > db : a->id < b->id;
    });
    const MarniMeshView& params = s_roomPassView;
    for (const Object* object : ordered) for (size_t i : object->triangles) {
        const Triangle& tri = s_triangles[i];
        const Material& material = s_materials[tri.material];
        Vertex source[3];
        for (int k = 0; k < 3; ++k) { source[k] = tri.v[k]; source[k].a *= material.opacity; }
        Vertex clipped[4];
        const int count = ClipTriangleToNearPlane(source, camera, params.nearZ, clipped);
        for (int fan = 1; fan+1 < count; ++fan) {
            const Vertex* corners[3] = {&clipped[0], &clipped[fan], &clipped[fan+1]};
            float vertices[30]; bool valid = true;
            for (int k = 0; k < 3; ++k)
                valid = Project(*corners[k], camera, params.scaleX, params.scaleY,
                                params.centerX, params.centerY, params.focal,
                                params.nearZ, vertices+k*10) && valid;
            if (valid) Marni_DX()->DrawTriangles3D(vertices, 1, material.texture, material.sampler,
                                                 MARNI_BLEND_ALPHA, false, s_modernLit);
        }
    }
}

// ---------------------------------------------------------------------------
// Queries for the modern follow camera (ModernCamera.cpp).

// True when this room has a usable mesh and the frame is not owned by a door,
// menu or standalone screen.
void Room3D_SetSourceView(bool on) { s_sourceView = on; }

void Room3D_PreserveStairTextures(bool on) {
    s_preserveStairTextures=on;
    if(!on)ReleaseStairTextures(Marni_DX());
}

bool Room3D_MeshAvailable(void)
{
    if ((g_main_state_flags & (MSF_ROOM_TRANSITION | MSF_MENU_ACTIVE |
                               MSF_SCREEN_STANDALONE)) != 0) return false;
    if(plat_video_is_active() || !g_RdtPointer ||
       (unsigned int)g_roomCameraId >= (unsigned int)g_RdtPointer->cameras_count)return false;
    return LoadRoomMesh() && Marni_DX() != NULL;
}

unsigned int Room3D_MeshFingerprint(void)
{
    return LoadRoomMesh() ? s_meshFingerprint : 0;
}

// Port-only: available during a door load, before the first gameplay frame.
bool Room3D_FindWalkFloor(float x, float z, float referenceY, float* height)
{
    return LoadRoomMesh() && FindWalkFloor(x,z,referenceY,height);
}

// Port-only: prepare the room behind a walked stair on a worker thread.
// `stage` is the 1-based file stage, as in the stair profiles. True when the
// room is staged or being staged; false when it could not start yet.
extern bool DisplayImage_PrefetchWebP(const char* sourcePath);
bool Room3D_PrefetchRoom(unsigned int stage, unsigned int room, unsigned int variant, int entryCamera, const int* arrivalXZ, int arrivals)
{
    if (stage < 1 || stage > 7 || room >= 32 || variant > 1) return false;
    const int fileStage = (int)stage - 1;
    const int key = StageKey(fileStage, (int)room, (int)variant);
    if (s_loaded && key == StageKey(s_loadedFileStage, s_loadedRoomId, s_loadedVariant)) return false;
    if (s_staging.key == key) return true;
    if (s_staging.worker.joinable()) {
        if (!s_staging.done.load()) { s_staging.cancel = true; return false; }
        s_staging.worker.join();
    }
    s_staging.result.reset();
    s_staging.key = key; s_staging.done = false; s_staging.cancel = false;
    try {
        std::vector<int> points;
        for (int i = 0; arrivalXZ && i < arrivals && i < 16; ++i) { points.push_back(arrivalXZ[i * 2]); points.push_back(arrivalXZ[i * 2 + 1]); }
        s_staging.worker = std::thread([fileStage, room, variant, entryCamera, points]() {
            // An exception leaving a thread ends the game (out of memory, a file being
            // replaced): drop the prefetch instead, the room then loads on entry.
            try {
            std::unique_ptr<RoomParse> parse(new RoomParse());
            const auto start = std::chrono::steady_clock::now();
            // The arrival cameras' HD backgrounds are decoded twice on arrival
            // (camera setup, room image); decode them here so both are free.
            // A stair with a portal at each end can arrive under either camera.
            unsigned int cameras = 0;
            if (entryCamera >= 0 && entryCamera < 16) cameras |= 1u << entryCamera;
            for (size_t i = 0; i + 1 < points.size(); i += 2) {
                if (points[i] < 0 || points[i + 1] < 0 || s_staging.cancel.load()) continue;
                const int camera = ArrivalCameraFromRdt(fileStage, (int)room, (int)variant, points[i], points[i + 1]);
                if (camera >= 0 && camera < 16) cameras |= 1u << camera;
            }
            // The original cuts are pairwise, so the guess above can miss
            // (the hall's gallery top lands under a 1F camera). A walked
            // stair gives several arrival points; for those decode every
            // camera of the room: one WebP each, kept in the remembered set.
            if (points.size() >= 4) {
                const int count = RdtCameraCount(fileStage, (int)room, (int)variant);
                for (int camera = 0; camera < count && camera < 16; ++camera) cameras |= 1u << camera;
            }
            for (int camera = 0; camera < 16; ++camera) {
                if (!(cameras & (1u << camera))) continue;
                char background[sizeof(g_bgPathTemplate)];
                memcpy(background, g_bgPathTemplate, sizeof(background));
                background[sizeof(background) - 1] = '\0';
                background[GAME_DATA_PATH_IDX(0x0b)] = g_hexCharTable[fileStage + 1];
                background[GAME_DATA_PATH_IDX(0x0f)] = g_hexCharTable[fileStage + 1];
                background[GAME_DATA_PATH_IDX(0x10)] = g_hexCharTable[room >> 4];
                background[GAME_DATA_PATH_IDX(0x11)] = g_hexCharTable[room & 15];
                background[GAME_DATA_PATH_IDX(0x12)] = g_hexCharTable[camera];
                if (!s_staging.cancel.load()) DisplayImage_PrefetchWebP(background);
                // ... and that camera's HD mask page (objspr/osp0SRRC.pak, with
                // the 0-based stage digit load_room_bg_masks writes).
                char mask[sizeof(g_maskPathTemplate)];
                memcpy(mask, g_maskPathTemplate, sizeof(mask));
                mask[sizeof(mask) - 1] = '\0';
                mask[GAME_DATA_PATH_IDX(0x11)] = (char)(fileStage + (fileStage > 4 ? 0x2b : 0x30));
                mask[GAME_DATA_PATH_IDX(0x12)] = (char)(room / 10 + 0x30);
                mask[GAME_DATA_PATH_IDX(0x13)] = (char)(room % 10 + 0x30);
                mask[GAME_DATA_PATH_IDX(0x14)] = (char)(camera + '0');
                if (!s_staging.cancel.load()) DisplayImage_PrefetchWebP(mask);
            }
            const bool ok = ParseRoomFiles(fileStage, (int)room, (int)variant, parse.get(), &s_staging.cancel);
            if (ok && !s_staging.cancel.load()) {
                dbg_printf("[room3d] prefetched stage=%d room=%02X variant=%d in %.1f ms (%u triangles, %u textures)\n",
                           fileStage + 1, (unsigned)room, (int)variant,
                           std::chrono::duration<double, std::milli>(std::chrono::steady_clock::now() - start).count(),
                           (unsigned)parse->triangles.size(), (unsigned)parse->textures.size());
                s_staging.result = std::move(parse);
            }
            } catch (...) {
                s_staging.result.reset();
                dbg_printf("[room3d] prefetch failed\n");
            }
            s_staging.done = true;
        });
    } catch (...) {
        s_staging.key = -1;
        dbg_printf("[room3d] prefetch thread unavailable\n");
        return false;
    }
    dbg_printf("[room3d] prefetching stage=%d room=%02X variant=%d\n", fileStage + 1, (unsigned)room, (int)variant);
    return true;
}

// Port-only: while the player climbs, upload the staged room's texture
// previews and its vertex buffer on the render thread, one piece per call,
// so the seam itself creates almost nothing on the GPU.
void Room3D_StagePrepareGpu(void)
{
    MarniDX* dx = Marni_DX();
    if (!dx || s_staging.key < 0 || !s_staging.done.load() || !s_staging.result) {
        if (s_staging.worker.joinable() && s_staging.done.load() && !s_staging.result) return;
        return;
    }
    if (s_staging.worker.joinable()) s_staging.worker.join();
    RoomParse& parsed = *s_staging.result;
    if (!parsed.ok) return;
    if (parsed.gpuStep == 0) {
        for (DecodedTextureJob& job : parsed.textures) {
            if (job.handle) continue;
            if (job.blockFormat) job.handle = dx->CreateTextureCompressed(job.blockWidth, job.blockHeight, job.blockFormat, job.blockMips, job.blocks.data(), (unsigned int)job.blocks.size());
            else if (!job.decoded.rgba.empty()) job.handle = dx->CreateTextureMipmapped(job.decoded.width, job.decoded.height, job.decoded.rgba.data());
        }
        parsed.gpuStep = 1;
        return;
    }
    if (parsed.gpuStep == 1) {
        if (!parsed.litVertices.empty() && !parsed.litBuffer) {
            parsed.litBuffer = dx->CreateMeshBuffer(parsed.litVertices.data(), (unsigned int)(parsed.litVertices.size() * sizeof(MarniMeshVertex)), false);
            if (parsed.litBuffer) std::vector<MarniMeshVertex>().swap(parsed.litVertices);
        }
        // The bake's shadow atlas (25 MB) is the other upload the seam frame
        // paid for; the room renderer takes this one instead.
        if (parsed.bake && !parsed.bake->atlas.empty() && !parsed.atlasHandle)
            parsed.atlasHandle = dx->CreateTexture(6 * ModernLight::ShadowSize, ModernLight::MaxLights * ModernLight::ShadowSize, 32, parsed.bake->atlas.data(), NULL, NULL);
        parsed.gpuStep = 2;
        dbg_printf("[room3d] staged room GPU resources ready\n");
    }
}

// Port-only: the drawn door leaves' bounds (min x,y,z then max x,y,z), for
// door triggers that cover the whole leaf. Index order is the builder's.
int Room3D_DoorFootprintCount(void)
{
    return LoadRoomMesh() ? (int)s_doorBoxes.size() : 0;
}
bool Room3D_DoorFootprint(int index, float box[6])
{
    if (!box || index < 0 || !LoadRoomMesh() || (size_t)index >= s_doorBoxes.size()) return false;
    for (int k = 0; k < 3; ++k) { box[k] = s_doorBoxes[index].min[k]; box[3 + k] = s_doorBoxes[index].max[k]; }
    return true;
}

// Port-only validation of a linked stair landing's asset revision. Called
// once on source-room entry, never in the camera or raycast hot path.
bool Room3D_AssetMeshFingerprint(unsigned int stage, unsigned int room,
                                unsigned int variant, unsigned int* result)
{
    if (!result || stage<1 || stage>7 || room>=32 || variant>1) return false;
    char relative[128],resolved[520],normalized[520];
    snprintf(relative,sizeof(relative),GAME_DATA_ROOT "Stage%X/room%X%02X%u.obj",
             stage,stage,room,variant);
    const char* path=ResolveAssetRoot(relative,resolved,sizeof(resolved));
    path=plat_normalize_path(path,normalized,sizeof(normalized));
    FILE* file=fopen(path,"rb");
    if (!file) {
        // No OBJ: a packed room carries its source's fingerprint.
        std::string packedRequest=std::string(relative).substr(0,strlen(relative)-4)+".r1m";
        char packedResolved[520],packedNormalized[520];
        const char* packedPath=ResolveAssetRoot(packedRequest.c_str(),packedResolved,sizeof(packedResolved));
        packedPath=plat_normalize_path(packedPath,packedNormalized,sizeof(packedNormalized));
        return ReadPackedHeader(packedPath,result);
    }
    // Hashing a 25 MB hall mesh takes tens of milliseconds, and a stair
    // profile asks for the current and every linked room on each room load.
    // Remember each file's hash for the process by path and size.
    struct Remembered { std::string path; long size; unsigned int hash; };
    static std::vector<Remembered> remembered;
    long size=-1;
    if (fseek(file,0,SEEK_END)==0) { size=ftell(file); fseek(file,0,SEEK_SET); }
    if (size>0) for (const Remembered& r:remembered) if (r.size==size && r.path==path) { fclose(file); *result=r.hash; return true; }
    unsigned char bytes[4096];size_t count,total=0;unsigned int hash=2166136261u;
    while ((count=fread(bytes,1,sizeof(bytes),file))!=0) {
        total+=count;
        for (size_t i=0;i<count;++i) hash=(hash^bytes[i])*16777619u;
    }
    bool valid=total!=0 && !ferror(file);fclose(file);
    if (valid) { *result=hash; if (remembered.size()<64) remembered.push_back({path,(long)total,hash}); }
    return valid;
}

// Distance along `dir` (unit) from `origin` to the nearest mesh triangle, or
// `maxDistance` when nothing is hit first (two-sided Moller-Trumbore).
// `which`: 0 = every triangle, 1 = the room shell only, 2 = props only.
// The follow camera casts a few dozen rays a tick; a uniform grid over the
// floor plan (s_rayGrid) walks only the cells the ray crosses, nearest first.
float Room3D_Raycast(const float origin[3], const float dir[3], float maxDistance,
                     int which)
{
    RayGrid& grid = s_rayGrid;
    if (!grid.built) BuildRayGrid();
    float best = maxDistance;
    if (grid.items.empty()) return best;

    // The part of the ray inside the grid's XZ bounds.
    const float bounds[2][2] = {
        { grid.minX, grid.minX + grid.cell * grid.nx },
        { grid.minZ, grid.minZ + grid.cell * grid.nz },
    };
    const float o[2] = { origin[0], origin[2] }, d[2] = { dir[0], dir[2] };
    float enter = 0.0f, leave = maxDistance;
    for (int axis = 0; axis < 2; ++axis) {
        if (fabsf(d[axis]) < 1e-9f) {
            if (o[axis] < bounds[axis][0] || o[axis] > bounds[axis][1]) return best;
            continue;
        }
        float a = (bounds[axis][0] - o[axis]) / d[axis];
        float b = (bounds[axis][1] - o[axis]) / d[axis];
        if (a > b) { const float t = a; a = b; b = t; }
        if (a > enter) enter = a;
        if (b < leave) leave = b;
    }
    if (enter > leave) return best;

    int cell[2], step[2];
    float next[2], delta[2];
    const int counts[2] = { grid.nx, grid.nz };
    for (int axis = 0; axis < 2; ++axis) {
        const float at = o[axis] + d[axis] * enter - bounds[axis][0];
        cell[axis] = (int)floorf(at / grid.cell);
        if (cell[axis] < 0) cell[axis] = 0;
        if (cell[axis] >= counts[axis]) cell[axis] = counts[axis] - 1;
        if (fabsf(d[axis]) < 1e-9f) {
            step[axis] = 0;
            next[axis] = delta[axis] = 1e30f;
        } else {
            step[axis] = d[axis] > 0.0f ? 1 : -1;
            const float edge = bounds[axis][0] + (cell[axis] + (step[axis] > 0 ? 1 : 0)) * grid.cell;
            next[axis] = (edge - o[axis]) / d[axis];
            delta[axis] = grid.cell / fabsf(d[axis]);
        }
    }

    ++grid.ray;
    for (;;) {
        const int c = cell[1] * grid.nx + cell[0];
        for (unsigned int k = grid.start[c]; k < grid.start[c + 1]; ++k) {
            const unsigned int i = grid.items[k];
            if (grid.stamp[i] == grid.ray) continue;
            grid.stamp[i] = grid.ray;
            if (which == 1 && !s_triangles[i].shell) continue;
            if (which == 2 && s_triangles[i].shell) continue;
            if (which == 3 || which == 4) {
                // Shell as drawn from the ray's far end: its faces look into
                // the room and are culled from behind.
                if (!s_triangles[i].shell) continue;
                const auto* v = s_triangles[i].v;
                const float ux = v[1].x - v[0].x, uy = v[1].y - v[0].y, uz = v[1].z - v[0].z;
                const float wx = v[2].x - v[0].x, wy = v[2].y - v[0].y, wz = v[2].z - v[0].z;
                const float nx = uy * wz - uz * wy, ny = uz * wx - ux * wz, nz = ux * wy - uy * wx;
                if (nx * dir[0] + ny * dir[1] + nz * dir[2] <= 0.0f) continue;
                // 4: only those lying flat (landings, ledges).
                if (which == 4 && ny * ny < 0.25f * (nx * nx + ny * ny + nz * nz)) continue;
            }
            float from[3] = { origin[0], origin[1], origin[2] };      // a surface with two heights: where it is now
            for (const LiveLevel& level : s_levels) if (level.material == s_triangles[i].material) from[1] -= level.offset;
            const float t = RayTriangle(from, dir, s_triangles[i].v);
            if (t > 1.0f && t < best) best = t;
        }
        // Every hit nearer than this cell's far edge lies in a cell already
        // walked: a triangle is listed in each cell its bounds touch.
        const int axis = next[0] < next[1] ? 0 : 1;
        if (best <= next[axis] || next[axis] > leave) break;
        cell[axis] += step[axis];
        if (cell[axis] < 0 || cell[axis] >= counts[axis]) break;
        next[axis] += delta[axis];
    }
    return best;
}

// Port addition: tick once with gameplay, never with interpolated redraws or menus.
void Room3D_LightingTick(){s_lightingTime+=1.0f/30.0f;if(s_lightingTime>3600)s_lightingTime-=3600;}

// Port-only: models share the currently active physical room light rig.
bool Room3D_ModernLightingActive(){return s_modernLit && s_lightingBuilt;}

// Port-only readiness for visual QA; ordinary gameplay never waits on this.
bool Room3D_TexturesReady(){return !s_textureTicket && !s_textureFailures;}
