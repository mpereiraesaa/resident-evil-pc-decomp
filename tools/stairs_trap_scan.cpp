// Stair trap scanner: drives the engine's stair movement (ModernStairs_ResolveMove,
// with the real room mesh raycasts) from every point of a room's authored ramps
// and reports the points a player cannot leave in any direction.
//
// g++ -m32 -std=c++17 -O2 -ffunction-sections -fdata-sections -Isrc \
//   tools/stairs_trap_scan.cpp tools/stairs_trap_nav.cpp -Wl,--gc-sections \
//   -o build/stairs-trap-scan -lpthread
//
// stairs-trap-scan <mod root> <stage 1-7> <room hex> <variant> [--step N] [--move N]
//                  [--probe X Z Y] [--list]
#include "../src/game/Room3D.cpp"
#include "../src/system/PngImage.cpp"
#include "../src/system/TextureCache.cpp"
#include "../src/third_party/lz4/lz4.c"
#include "../src/game/ModernStairs.h"
#include <cstdio>
#include <cstring>
#include <map>

BioCardLayout g_BioCard = {};
int g_GameMode = GAME_MODE_OG;
RDT* g_RdtPointer = NULL;
int g_sceneRenderParam = 0;
int g_SubpixelOffsetX = 160;
int g_SubpixelOffsetY = 120;
DWORD g_MainStateFlagBank[2] = { 0, 0 };
PlayerEntity g_playerEntity = {};
Entity g_EnemiesList[30] = {};
Entity* ENTITY = NULL;
void* g_tempVar = NULL;
DWORD g_SysFlags[2] = {};
void* g_omodel_table[14] = {};
unsigned int Flg_ck(int, unsigned int) { return 0; }
bool RoomCluster_EntityInstalled(void) { return false; }
bool RoomCluster_ResolveMove(void) { return false; }
bool RoomCluster_PlayerToOwnFrame(void) { return false; }
void RoomCluster_PlayerFromOwnFrame(void) {}
unsigned char g_RoomActionTable[288] = {};
void* g_RoomActionTail = NULL;
int g_openMenuFlag = 0, g_debugMenuOpen = 0, g_pendingDoorRecord = 0;
int g_ScreenAccessReady = 1, g_ScreenAccessCountdown = 0;
char g_hexCharTable[17] = "0123456789abcdef";
char g_bgPathTemplate[40] = "";
char g_maskPathTemplate[40] = "";
static std::string s_root;

MarniDX::MarniDX() : m_pImpl(NULL) {}
MarniDX::~MarniDX() {}
static MarniDX s_dx;
MarniDX* Marni_DX() { return &s_dx; }
MarniHandle MarniDX::CreateTexture(int, int, int, const void*, int*, int*) { return 0; }
MarniHandle MarniDX::CreateTextureMipmapped(int, int, const void*) { return 0; }
MarniHandle MarniDX::CreateTextureCompressed(int, int, int, int, const void*, unsigned int) { return 0; }
MarniHandle MarniDX::BeginTextureUpload(int, int) { return 0; }
bool MarniDX::UploadTextureRows(MarniHandle, int, int, int, const void*) { return false; }
bool MarniDX::ReplaceTexture(MarniHandle, MarniHandle) { return false; }
void MarniDX::DestroyTexture(MarniHandle) {}
int MarniDX::CreateMeshBuffer(const void*, unsigned int, bool) { return 0; }
void MarniDX::DestroyMeshBuffer(int) {}
bool MarniDX::DrawMesh(int, int, const MarniMeshView&, const MarniMeshDraw*, int) { return false; }
void MarniDX::DrawTriangles3D(const float*, int, MarniHandle, MarniSampler, MarniBlend, bool, bool) {}
void MarniDX::SetModernLighting(const ModernLight::Frame&, MarniHandle) {}
bool MarniDX::BeginModernWorld() { return false; }
void MarniDX::EndModernWorld() {}
void MarniDX::GetBackBufferSize(DWORD* width, DWORD* height) const { *width = 640; *height = 480; }
void MarniGetRenderScale(float* x, float* y) { *x = 1; *y = 1; }
float TmdViewZToNdc(float z) { return z; }
unsigned char room_file_stage(void) { return (unsigned char)g_stageId; }
const char* plat_normalize_path(const char* path, char* out, size_t size)
{
    const size_t n = strlen(path); if (n + 1 > size) return path; memcpy(out, path, n + 1); return out;
}
BOOL plat_is_debugger_present(void) { return FALSE; }
void plat_debug_output(const char*) {}
DWORD plat_env_get(const char* name, char* out, DWORD size) { const char* v = getenv(name); if (!v) return 0; strncpy(out, v, size - 1); out[size - 1] = 0; return 1; }
int unpack_pakfile_(void*, void*) { return 0; }
bool ModernCamera_Active(void) { return true; }
bool ModernCamera_Cutscene(void) { return false; }
bool ModernCamera_Enabled(void) { return true; }
void ModernCamera_Update(void) {}
void ModernCamera_ContinueSharedModel(void) {}
bool ModernCamera_GetView(float*, float*) { return false; }
float ModernCamera_WallClipDepth(void) { return 0.0f; }
int door_try_enter(unsigned char*) { return 0; }
void room_transition_load(void) {}
BOOL plat_exe_dir(char*, size_t) { return FALSE; }
BOOL plat_mkdir(const char*) { return FALSE; }
BOOL plat_video_is_active(void) { return FALSE; }
void* plat_file_read_all(const char*, size_t*) { return NULL; }
void* plat_webp_decode_rgba(const char*, const void*, size_t, int*, int*) { return NULL; }
void plat_webp_free(void* p) { free(p); }
bool DisplayImage_PrefetchWebP(const char*) { return false; }

extern "C" const char* ResolveAssetRoot(const char* requested, char* out, size_t size)
{
    std::string rel = requested;
    const std::string root = GAME_DATA_ROOT;
    if (rel.compare(0, root.size(), root) == 0) rel = rel.substr(root.size());
    for (char& c : rel) if (c == '\\') c = '/';
    std::string full = s_root + "/" + rel;
    struct stat st;
    if (stat(full.c_str(), &st) != 0) {
        const size_t slash = full.find_last_of('/');
        for (size_t i = slash == std::string::npos ? 0 : slash + 1; i < full.size(); ++i) full[i] = (char)tolower((unsigned char)full[i]);
    }
    if (full.size() + 1 > size) return "";
    memcpy(out, full.c_str(), full.size() + 1);
    return out;
}

extern "C" void ScanStairsLoad(void);
extern "C" int ScanRampCount(void);
extern "C" void ScanRamp(int i, float out[7]);
extern "C" int ScanRampHeight(float x, float z, float oldY, float* y);
extern "C" int ScanPortalCount(void);
extern "C" void ScanPortal(int i, float out[8]);

// One engine movement tick from `from` towards `to`; returns where the player ended.
static bool Step(const float from[3], const float to[3], float out[3])
{
    int* t = g_playerEntity.scaMatrixData.localMatrix.t;
    g_playerEntity.position.x = (short)(int)from[0]; g_playerEntity.position.y = (short)(int)from[1]; g_playerEntity.position.z = (short)(int)from[2];
    g_playerEntity.posY = (unsigned short)(short)(int)from[1];
    t[0] = (int)to[0]; t[1] = (int)to[1]; t[2] = (int)to[2];
    const bool handled = ModernStairs_ResolveMove();
    out[0] = (float)t[0]; out[1] = (float)t[1]; out[2] = (float)t[2];
    return handled;
}

int main(int argc, char** argv)
{
    if (argc < 5) { fprintf(stderr, "usage: stairs-trap-scan <mod root> <stage> <room hex> <variant> [--step N] [--move N] [--probe X Z Y] [--list]\n"); return 2; }
    s_root = argv[1];
    const int stage = atoi(argv[2]), room = (int)strtol(argv[3], NULL, 16), variant = atoi(argv[4]);
    float step = 100.0f, move = 80.0f;
    bool list = false, probe = false;
    float probeX = 0, probeZ = 0, probeY = 0;
    for (int i = 5; i < argc; ++i) {
        if (!strcmp(argv[i], "--step") && i + 1 < argc) step = (float)atof(argv[++i]);
        else if (!strcmp(argv[i], "--move") && i + 1 < argc) move = (float)atof(argv[++i]);
        else if (!strcmp(argv[i], "--list")) list = true;
        else if (!strcmp(argv[i], "--probe") && i + 3 < argc) { probe = true; probeX = (float)atof(argv[++i]); probeZ = (float)atof(argv[++i]); probeY = (float)atof(argv[++i]); }
    }
    g_stageId = (unsigned char)(stage - 1); g_roomId = (unsigned char)room;
    if (variant) g_main_state_flags |= MSF_CHAR_VARIANT;
    setenv("RE1_TEXTURE_CACHE", "0", 1);
    s_parseTexturesOff = true;
    RoomParse parse;
    if (!ParseRoomFiles(stage - 1, room, variant, &parse, NULL)) { fprintf(stderr, "stage %d room %02X: no room mesh\n", stage, room); return 1; }
    s_triangles = parse.triangles;
    s_materials = parse.materials;
    s_rayGrid.built = false;
    s_loaded = true; s_loadAttempted = true;
    s_loadedFileStage = stage - 1; s_loadedRoomId = room; s_loadedVariant = variant;
    ENTITY = (Entity*)&g_playerEntity;
    g_playerEntity.animationId = 0;
    ScanStairsLoad();
    const int ramps = ScanRampCount();
    if (!ramps) { printf("stage %d room %02X: no accepted stair profile\n", stage, room); return 0; }
    printf("stage %d room %02X: %u triangles, %d ramps, step %.0f, move %.0f\n", stage, room, (unsigned)s_triangles.size(), ramps, step, move);
    for (int i = 0; i < ScanPortalCount(); ++i) {
        float q[8]; ScanPortal(i, q);
        printf("  portal (%.0f,%.0f,%.0f) r %.0f: %s exit (%+.2f,%+.2f) lateral %.0f\n", q[0], q[1], q[2], q[3], q[7] > 0 ? "directional" : "spherical", q[4], q[5], q[6]);
    }

    // Directions: 8 compass headings in the XZ plane.
    const float dirs[8][2] = { {1,0},{0.7071f,0.7071f},{0,1},{-0.7071f,0.7071f},{-1,0},{-0.7071f,-0.7071f},{0,-1},{0.7071f,-0.7071f} };
    struct Sample { float x, y, z; float best; int ramp; int freeDirs; };
    std::vector<Sample> trapped;
    int sampled = 0, offRamp = 0;
    auto evaluate = [&](float x, float z, float nearY, int rampIndex, bool verbose) {
        float y;
        if (!ScanRampHeight(x, z, nearY, &y)) {
            // A multi-storey room: pick the ramp height nearest this ramp's own line.
            float r[7]; ScanRamp(rampIndex, r);
            if (!ScanRampHeight(x, z, (r[1] + r[4]) * 0.5f, &y)) return false;
        }
        const float from[3] = { x, y, z };
        float best = 0; int freeDirs = 0;
        for (int d = 0; d < 8; ++d) {
            const float to[3] = { x + dirs[d][0] * move, y, z + dirs[d][1] * move };
            float out[3];
            Step(from, to, out);
            const float progress = (out[0] - x) * dirs[d][0] + (out[2] - z) * dirs[d][1];
            if (verbose) printf("  dir %d (%+.2f,%+.2f): moved to (%.0f,%.0f,%.0f) progress %.1f\n", d, dirs[d][0], dirs[d][1], out[0], out[1], out[2], progress);
            if (progress > best) best = progress;
            if (progress >= move * 0.5f) ++freeDirs;
        }
        ++sampled;
        if (best < move * 0.25f) trapped.push_back({ x, y, z, best, rampIndex, freeDirs });
        return true;
    };
    if (probe) {
        float y;
        if (!ScanRampHeight(probeX, probeZ, probeY, &y)) printf("probe (%.0f,%.0f): off every ramp near y=%.0f\n", probeX, probeZ, probeY);
        else printf("probe (%.0f,%.0f): ramp height %.0f\n", probeX, probeZ, y);
        evaluate(probeX, probeZ, probeY, 0, true);
        return 0;
    }
    for (int i = 0; i < ramps; ++i) {
        float r[7]; ScanRamp(i, r);
        const float ax = r[3] - r[0], az = r[5] - r[2];
        const float length = sqrtf(ax * ax + az * az);
        const float ux = ax / length, uz = az / length, sx = -uz, sz = ux;
        for (float t = 0; t <= length + 0.5f; t += step) {
            const float along = t > length ? length : t;
            for (float s = -r[6]; s <= r[6] + 0.5f; s += step) {
                const float side = s > r[6] ? r[6] : s;
                if (!evaluate(r[0] + ux * along + sx * side, r[2] + uz * along + sz * side, r[1] + (r[4] - r[1]) * (along / length), i, false)) ++offRamp;
            }
        }
    }
    // Cluster the trapped points so the report reads as places, not pixels.
    struct Cluster { float minX, maxX, minZ, maxZ, y; int count; };
    std::vector<Cluster> clusters;
    for (const Sample& s : trapped) {
        bool merged = false;
        for (Cluster& c : clusters) {
            if (fabsf(c.y - s.y) <= 400 && s.x >= c.minX - 300 && s.x <= c.maxX + 300 && s.z >= c.minZ - 300 && s.z <= c.maxZ + 300) {
                c.minX = std::fmin(c.minX, s.x); c.maxX = std::fmax(c.maxX, s.x);
                c.minZ = std::fmin(c.minZ, s.z); c.maxZ = std::fmax(c.maxZ, s.z);
                ++c.count; merged = true; break;
            }
        }
        if (!merged) clusters.push_back({ s.x, s.x, s.z, s.z, s.y, 1 });
    }
    printf("sampled %d points (%d off-ramp), trapped %u (%.1f%%), %u places\n", sampled, offRamp, (unsigned)trapped.size(),
           sampled ? 100.0 * trapped.size() / sampled : 0.0, (unsigned)clusters.size());
    for (const Cluster& c : clusters)
        printf("  trap x %.0f..%.0f z %.0f..%.0f y %.0f (%d points)\n", c.minX, c.maxX, c.minZ, c.maxZ, c.y, c.count);
    if (list) for (const Sample& s : trapped) printf("  point (%.0f,%.0f,%.0f) best %.1f free %d ramp %d\n", s.x, s.y, s.z, s.best, s.freeDirs, s.ramp);
    return trapped.empty() ? 0 : 3;
}
