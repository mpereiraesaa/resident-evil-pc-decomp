// Room packer: parses one room with the engine's own OBJ/MTL/.proj/.cameras
// reader, bakes its static lighting with the engine's baker, maps textures
// to the shared library and writes roomXXXX.r1m (see WritePackedRoom in
// src/game/Room3D.cpp). Driven by tools/room3d_pack.py.
//
// g++ -m32 -std=c++17 -O2 -ffunction-sections -fdata-sections -Isrc \
//   tools/room3d_pack.cpp -Wl,--gc-sections -o build/room3d-pack -lpthread
//
// room3d-pack <mod root> <stage 1-7> <room hex> <variant> <out.r1m> [texmap] [--no-bake] [--workers N]
// room3d-pack repack <in.r1m> <out.r1m>    the same room in the current format
// room3d-pack squeeze <in.dds> <out.dds>   a library texture, compressed
// Both check that what they wrote reads back to the same bytes.
// texmap: lines "<texture file name> <library name>" (names as the MTL has them).
#include "../src/game/Room3D.cpp"
#include "../src/system/PngImage.cpp"
#include "../src/system/TextureCache.cpp"
#include "../src/third_party/lz4/lz4.c"
#include "../src/third_party/lz4/lz4hc.c"
#include <cstdio>
#include <cstring>
#include <fstream>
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
char g_hexCharTable[17] = "0123456789abcdef";
char g_bgPathTemplate[40] = "";
char g_maskPathTemplate[40] = "";
static std::string s_root;

MarniDX::MarniDX() : m_pImpl(NULL) {}
MarniDX::~MarniDX() {}
MarniDX* Marni_DX() { return NULL; }   // the packer never touches graphics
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
bool ModernCamera_Active(void) { return false; }
bool ModernCamera_Enabled(void) { return true; }
bool ModernCamera_GetView(float*, float*) { return false; }
float ModernCamera_WallClipDepth(void) { return 0.0f; }
BOOL plat_exe_dir(char*, size_t) { return FALSE; }
BOOL plat_mkdir(const char*) { return FALSE; }
BOOL plat_video_is_active(void) { return FALSE; }
void* plat_file_read_all(const char*, size_t*) { return NULL; }
void* plat_webp_decode_rgba(const char*, const void*, size_t, int*, int*) { return NULL; }
void plat_webp_free(void* p) { free(p); }
bool DisplayImage_PrefetchWebP(const char*) { return false; }

// GAME_DATA_ROOT-relative requests resolve inside the mod root.
extern "C" const char* ResolveAssetRoot(const char* requested, char* out, size_t size)
{
    std::string rel = requested;
    const std::string root = GAME_DATA_ROOT;
    if (rel.compare(0, root.size(), root) == 0) rel = rel.substr(root.size());
    for (char& c : rel) if (c == '\\') c = '/';
    std::string full = s_root + "/" + rel;
    // The engine spells room files in upper-case hex; this tree is lower-case.
    struct stat st;
    if (stat(full.c_str(), &st) != 0) {
        const size_t slash = full.find_last_of('/');
        for (size_t i = slash == std::string::npos ? 0 : slash + 1; i < full.size(); ++i) full[i] = (char)tolower((unsigned char)full[i]);
    }
    if (full.size() + 1 > size) return "";
    memcpy(out, full.c_str(), full.size() + 1);
    return out;
}

static int CompressTight(const char* in, char* out, int size, int limit) { return LZ4_compress_HC(in, out, size, limit, LZ4HC_CLEVEL_MAX); }

static bool ReadAll(const char* path, std::vector<unsigned char>* out)
{
    std::ifstream in(path, std::ios::binary);
    if (!in) return false;
    out->assign(std::istreambuf_iterator<char>(in), std::istreambuf_iterator<char>());
    return !in.bad();
}

static bool SameMaterial(const Material& a, const Material& b)
{
    return !memcmp(a.name, b.name, sizeof(a.name)) && !memcmp(a.diffuseMap, b.diffuseMap, sizeof(a.diffuseMap)) &&
        a.r == b.r && a.g == b.g && a.b == b.b && a.opacity == b.opacity && a.sampler == b.sampler &&
        !memcmp(a.surface, b.surface, sizeof(a.surface)) && a.hasDiffuseColor == b.hasDiffuseColor && a.used == b.used;
}

static int Repack(const char* in, const char* out)
{
    RoomParse room, check;
    if (!ReadPackedRoom(in, &room)) { fprintf(stderr, "room3d-pack: cannot read %s\n", in); return 1; }
    if (!WritePackedRoom(out, room, room.bake.get()) || !ReadPackedRoom(out, &check)) { fprintf(stderr, "room3d-pack: cannot write %s\n", out); return 1; }
    bool same = room.fingerprint == check.fingerprint && !memcmp(&room.art, &check.art, sizeof(RoomArt)) &&
        room.hasProjection == check.hasProjection && room.projectionFaces == check.projectionFaces && room.faceIndex == check.faceIndex &&
        room.materials.size() == check.materials.size() && room.triangles.size() == check.triangles.size() &&
        !memcmp(room.triangles.data(), check.triangles.data(), room.triangles.size() * sizeof(Triangle)) &&
        room.doorBoxes.size() == check.doorBoxes.size() && room.tints.size() == check.tints.size() && room.patches.size() == check.patches.size() &&
        room.lightsPresent == check.lightsPresent && room.lightsRig == check.lightsRig &&
        room.levels.size() == check.levels.size() && (room.levels.empty() || !memcmp(room.levels.data(), check.levels.data(), room.levels.size() * sizeof(SurfaceLevel))) &&
        !room.bake == !check.bake;
    for (size_t i = 0; same && i < room.materials.size(); ++i) same = SameMaterial(room.materials[i], check.materials[i]);
    if (same && room.bake) same = room.bake->atlas == check.bake->atlas && room.bake->corners.size() == check.bake->corners.size() &&
        !memcmp(room.bake->corners.data(), check.bake->corners.data(), room.bake->corners.size() * sizeof(ModernLight::BakeCorner));
    if (!same) { fprintf(stderr, "room3d-pack: %s does not read back the same\n", in); return 1; }
    return 0;
}

static int Squeeze(const char* in, const char* out)
{
    std::vector<unsigned char> raw;
    if (!ReadAll(in, &raw) || !InflateTextureFile(&raw) || raw.size() <= 128 || memcmp(raw.data(), "DDS ", 4)) { fprintf(stderr, "room3d-pack: cannot read %s\n", in); return 1; }
    std::vector<unsigned char> packed(8 + (size_t)LZ4_compressBound((int)raw.size()));
    const unsigned int size = (unsigned int)raw.size();
    memcpy(packed.data(), "R1LZ", 4); memcpy(packed.data() + 4, &size, 4);
    const int n = CompressTight((const char*)raw.data(), (char*)packed.data() + 8, (int)size, (int)packed.size() - 8);
    if (n <= 0) return 1;
    packed.resize(8 + (size_t)n);
    std::ofstream(out, std::ios::binary).write((const char*)packed.data(), (std::streamsize)packed.size());
    std::vector<unsigned char> check;
    if (!ReadAll(out, &check) || !InflateTextureFile(&check) || check != raw) { fprintf(stderr, "room3d-pack: %s does not read back the same\n", out); return 1; }
    return 0;
}

int main(int argc, char** argv)
{
    s_packCompress = CompressTight;
    if (argc == 4 && !strcmp(argv[1], "repack")) return Repack(argv[2], argv[3]);
    if (argc == 4 && !strcmp(argv[1], "squeeze")) return Squeeze(argv[2], argv[3]);
    if (argc < 6) { fprintf(stderr, "usage: room3d-pack <mod root> <stage> <room hex> <variant> <out.r1m> [texmap] [--no-bake]\n"); return 2; }
    s_root = argv[1];
    const int stage = atoi(argv[2]), room = (int)strtol(argv[3], NULL, 16), variant = atoi(argv[4]);
    const char* outPath = argv[5];
    std::map<std::string, std::string> texmap;
    bool bake = true;
    unsigned int workers = 1;
    for (int i = 6; i < argc; ++i) {
        if (!strcmp(argv[i], "--no-bake")) { bake = false; continue; }
        if (!strcmp(argv[i], "--workers") && i + 1 < argc) { workers = (unsigned int)std::max(1, atoi(argv[++i])); continue; }
        std::ifstream map(argv[i]);
        std::string from, to;
        while (map >> from >> to) texmap[from] = to;
    }
    g_stageId = (unsigned char)(stage - 1); g_roomId = (unsigned char)room;
    const char* textureCache = "0";
    setenv("RE1_TEXTURE_CACHE", textureCache, 1);   // the packer never writes previews
    s_parseTexturesOff = true;
    s_ignorePacked = true;
    RoomParse parse;
    const auto t0 = std::chrono::steady_clock::now();
    if (!ParseRoomFiles(stage - 1, room, variant, &parse, NULL) || parse.packed) {
        fprintf(stderr, "room3d-pack: %s stage %d room %02X variant %d: no OBJ source to pack\n", s_root.c_str(), stage, room, variant);
        return 1;
    }
    parse.textures.clear();   // decoded previews are not stored
    size_t mapped = 0, unmapped = 0;
    for (Material& m : parse.materials) {
        if (!m.diffuseMap[0]) continue;
        auto it = texmap.find(m.diffuseMap);
        if (it == texmap.end()) { ++unmapped; continue; }
        strncpy(m.diffuseMap, it->second.c_str(), sizeof(m.diffuseMap) - 1);
        m.diffuseMap[sizeof(m.diffuseMap) - 1] = 0;
        ++mapped;
    }
    const double parseMs = std::chrono::duration<double, std::milli>(std::chrono::steady_clock::now() - t0).count();
    ModernLight::BakeResult result;
    bool baked = false;
    double bakeMs = 0;
    if (bake && parse.lightsPresent) {
        ModernLight::Scene scene;
        if (scene.parse(parse.lightsRig)) {
            ModernLight::BakeInput input;
            input.frame = scene.frame;
            input.workers = workers;
            input.triangles.reserve(parse.triangles.size());
            for (const Triangle& t : parse.triangles) {
                const Material& m = parse.materials[t.material];
                ModernLight::BakeTriangle item;
                item.material = (unsigned int)t.material;
                item.foliage = ModernLight::foliageKind(m.name);
                item.caster = m.opacity >= 1 && !(strstr(m.name, "glass") || strstr(m.name, "glow") || strstr(m.name, ".lamp") || strncmp(m.name, "forest", 6) == 0 || strcmp(m.name, "soot.open") == 0 || strncmp(m.name, "water", 5) == 0 || m.surface[3] > 0);
                for (int k = 0; k < 3; ++k) item.p[k] = { t.v[k].x, t.v[k].y, t.v[k].z };
                item.shell = t.shell;
                input.triangles.push_back(item);
            }
            ModernLight::dropLampBodies(input);
            std::atomic<unsigned int> generation(1);
            const auto b0 = std::chrono::steady_clock::now();
            baked = ModernLight::bakeLighting(input, generation, 1, result) && !result.failed;
            bakeMs = std::chrono::duration<double, std::milli>(std::chrono::steady_clock::now() - b0).count();
        }
    }
    if (!WritePackedRoom(outPath, parse, baked ? &result : NULL)) { fprintf(stderr, "room3d-pack: cannot write %s\n", outPath); return 1; }
    // Read back: the loader must accept exactly what was written.
    RoomParse check;
    if (!ReadPackedRoom(outPath, &check) || check.triangles.size() != parse.triangles.size() || check.fingerprint != parse.fingerprint ||
        (baked && (!check.bake || check.bake->corners.size() != result.corners.size()))) {
        fprintf(stderr, "room3d-pack: %s does not read back\n", outPath); return 1;
    }
    printf("packed stage %d room %02X variant %d: %u triangles, %u materials (%u library, %u unmapped), %u doors, bake %s, parse %.0f ms, bake %.0f ms\n",
           stage, room, variant, (unsigned)parse.triangles.size(), (unsigned)parse.materials.size(), (unsigned)mapped, (unsigned)unmapped,
           (unsigned)parse.doorBoxes.size(), baked ? "yes" : "no", parseMs, bakeMs);
    return 0;
}
