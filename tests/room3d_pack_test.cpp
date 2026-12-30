// Packed room format: WritePackedRoom / ReadPackedRoom round trip, the
// shipped bake, library texture reads and the loader's preference rules.
// g++ -m32 -std=c++17 -O2 -ffunction-sections -fdata-sections -Isrc \
//   tests/room3d_pack_test.cpp -Wl,--gc-sections -o build/linux-tests/room3d_pack_test -lpthread
#include "../src/game/Room3D.cpp"
#include "../src/system/PngImage.cpp"
#include "../src/system/TextureCache.cpp"
#include "../src/third_party/lz4/lz4.c"
#include <cassert>
#include <cstdio>
#include <unistd.h>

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
static int s_compressedUploads = 0, s_compressedFormat = 0, s_compressedMips = 0;

MarniDX::MarniDX() : m_pImpl(NULL) {}
MarniDX::~MarniDX() {}
static MarniDX s_dx;
MarniDX* Marni_DX() { return &s_dx; }
MarniHandle MarniDX::CreateTexture(int, int, int, const void*, int*, int*) { return 1; }
MarniHandle MarniDX::CreateTextureMipmapped(int, int, const void*) { return 2; }
MarniHandle MarniDX::CreateTextureCompressed(int w, int h, int format, int mips, const void*, unsigned int bytes) {
    ++s_compressedUploads; s_compressedFormat = format; s_compressedMips = mips;
    assert(w == 8 && h == 4 && bytes == 8 * 2 + 8 + 8 + 8);   // 8x4 DXT1: 2 blocks, then 1, 1, 1
    return 3;
}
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
const char* plat_normalize_path(const char* path, char* out, size_t size) { const size_t n = strlen(path); if (n + 1 > size) return path; memcpy(out, path, n + 1); return out; }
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
extern "C" const char* ResolveAssetRoot(const char* requested, char* out, size_t size)
{
    std::string rel = requested;
    const std::string root = GAME_DATA_ROOT;
    if (rel.compare(0, root.size(), root) == 0) rel = rel.substr(root.size());
    const std::string full = s_root + "/" + rel;
    if (full.size() + 1 > size) return "";
    memcpy(out, full.c_str(), full.size() + 1);
    return out;
}

static void WriteFile(const std::string& path, const std::string& text) {
    FILE* f = fopen(path.c_str(), "wb"); assert(f); fwrite(text.data(), 1, text.size(), f); fclose(f);
}

int main() {
    static_assert(sizeof(void*) == 4, "game regressions run as 32-bit");
    char dir[] = "/tmp/r1packXXXXXX";
    assert(mkdtemp(dir));
    s_root = dir;
    const std::string stage = s_root + "/Stage1";
    mkdir(stage.c_str(), 0755);
    mkdir((s_root + "/lib").c_str(), 0755);
    // A tiny room: a floor quad, a door leaf, a lights rig and a library texture.
    WriteFile(stage + "/room1010.mtl", "newmtl floor\nKd 0.5 0.5 0.5\nmap_Kd lib/abc.dds\nnewmtl door\nKd 0.3 0.2 0.1\n");
    WriteFile(stage + "/room1010.obj",
        "mtllib room1010.mtl\n"
        "v 0 0 0\nv 1000 0 0\nv 1000 0 1000\nv 0 0 1000\n"
        "v 100 0 0\nv 200 0 0\nv 200 -300 0\nv 100 -300 0\n"
        "vt 0 0\nvt 1 0\nvt 1 1\nvt 0 1\n"
        "g floor\nusemtl floor\nf 1/1 2/2 3/3 4/4\n"
        "g door_2\nusemtl door\nf 5 6 7 8\n");
    WriteFile(stage + "/room1010.lights", "re1lights 1\n");
    // 8x4 DXT1 with four mips: 2+1+1+1 blocks of 8 bytes.
    std::string dds(128, '\0');
    memcpy(&dds[0], "DDS ", 4);
    unsigned int v = 124; memcpy(&dds[4], &v, 4);
    v = 4; memcpy(&dds[12], &v, 4); v = 8; memcpy(&dds[16], &v, 4); v = 4; memcpy(&dds[28], &v, 4);
    memcpy(&dds[84], "DXT1", 4);
    dds += std::string(8 * 5, 'x');
    WriteFile(s_root + "/lib/abc.dds", dds);

    RoomParse parsed;
    assert(ParseRoomFiles(0, 0x01, 0, &parsed, NULL));
    assert(!parsed.packed && parsed.triangles.size() == 4 && parsed.doorBoxes.size() == 1 && parsed.doorBoxes[0].index == 2);
    assert(parsed.textures.size() == 1 && parsed.textures[0].blockFormat == 1 && parsed.textures[0].blockMips == 4);
    assert(parsed.textures[0].blocks.size() == 40);
    // A shipped bake: unit normals and occlusion per corner, white atlas.
    ModernLight::BakeResult bake;
    bake.corners.resize(12);
    for (auto& c : bake.corners) { c.normal = {0, -1, 0}; c.ao = 0.5f; }
    bake.atlas.assign(6u * ModernLight::ShadowSize * ModernLight::MaxLights * ModernLight::ShadowSize * 4u, 255);
    bake.atlas[0] = 7;
    const std::string packedPath = stage + "/room1010.r1m";
    assert(WritePackedRoom(packedPath.c_str(), parsed, &bake));

    RoomParse read;
    assert(ReadPackedRoom(packedPath.c_str(), &read));
    assert(read.packed && read.fingerprint == parsed.fingerprint && read.triangles.size() == 4);
    assert(memcmp(read.triangles.data(), parsed.triangles.data(), 4 * sizeof(Triangle)) == 0);
    assert(read.materials.size() == 2 && !strcmp(read.materials[0].diffuseMap, "lib/abc.dds") && !strcmp(read.materials[1].name, "door"));
    assert(read.doorBoxes.size() == 1 && read.doorBoxes[0].index == 2 && read.doorBoxes[0].min[1] == -300);
    assert(read.lightsPresent && read.lightsRig == "re1lights 1\n");
    assert(read.bake && read.bake->corners.size() == 12 && read.bake->corners[5].ao == 0.5f && read.bake->atlas.size() == bake.atlas.size());
    assert(read.bake->atlas[0] == 7 && read.bake->atlas[1] == 255 && read.bake->cached);

    assert(read.bake->atlas == bake.atlas);
    // What the baker writes: 16-bit distances, and white for a lamp without shadows.
    const size_t light = 6u * ModernLight::ShadowSize * ModernLight::ShadowSize;
    unsigned int noise = 1;
    for (size_t i = 0; i < 3 * light; ++i) {
        if (i / light == 1) { memset(&bake.atlas[i * 4], 255, 4); continue; }
        noise = noise * 1664525u + 1013904223u;
        const unsigned int z = i % 7 ? (unsigned int)(i * 3) & 0xffffu : i % 14 ? noise >> 16 : 0xffffu;
        bake.atlas[i * 4] = (unsigned char)(z >> 8); bake.atlas[i * 4 + 1] = (unsigned char)z; bake.atlas[i * 4 + 2] = 0; bake.atlas[i * 4 + 3] = 255;
    }
    std::vector<unsigned char> steps;
    assert(EncodeAtlas(bake.atlas.data(), 3, &steps) && steps.size() == 3 + 2 * light * 2);
    std::vector<unsigned char> undone(3 * light * 4, 255);
    assert(DecodeAtlas(steps, 3, undone.data()) && memcmp(undone.data(), bake.atlas.data(), undone.size()) == 0);
    steps.pop_back();
    assert(!DecodeAtlas(steps, 3, undone.data()));
    // Corners that differ only in their bake stay apart; equal ones are stored once.
    unsigned int plain = 0, baked = 0;
    EncodeMesh(parsed.triangles, nullptr, &plain);
    bake.corners[0].ao = 0.25f;
    std::vector<unsigned char> mesh = EncodeMesh(parsed.triangles, &bake.corners, &baked);
    assert(plain == 8 && baked == 9);
    assert(WritePackedRoom(packedPath.c_str(), parsed, &bake));
    RoomParse shadows;
    assert(ReadPackedRoom(packedPath.c_str(), &shadows) && shadows.bake->atlas == bake.atlas);
    assert(memcmp(shadows.triangles.data(), parsed.triangles.data(), 4 * sizeof(Triangle)) == 0);
    assert(memcmp(shadows.bake->corners.data(), bake.corners.data(), 12 * sizeof(ModernLight::BakeCorner)) == 0);
    std::vector<Triangle> faces;
    std::vector<ModernLight::BakeCorner> corners;
    mesh[0] = 1;                            // the first corner cannot point back
    assert(!DecodeMesh(mesh, 4, baked, &faces, &corners) && !DecodeMesh(mesh, 4, baked + 1, &faces, &corners));
    // A compressed library texture gives the loader the same DDS; a damaged one is refused.
    std::vector<unsigned char> texture(8 + LZ4_compressBound((int)dds.size()));
    const unsigned int ddsSize = (unsigned int)dds.size();
    memcpy(texture.data(), "R1LZ", 4); memcpy(&texture[4], &ddsSize, 4);
    texture.resize(8 + LZ4_compress_default(dds.data(), (char*)&texture[8], (int)ddsSize, (int)texture.size() - 8));
    WriteFile(s_root + "/lib/abc.dds", std::string(texture.begin(), texture.end()));
    std::vector<unsigned char> cut(texture.begin(), texture.end() - 3);
    assert(!InflateTextureFile(&cut));

    // The loader takes the packed file over the OBJ (same age or newer) and
    // the fingerprint survives without the OBJ.
    RoomParse viaLoader;
    assert(ParseRoomFiles(0, 0x01, 0, &viaLoader, NULL) && viaLoader.packed && viaLoader.textures.size() == 1);
    unsigned int fingerprint = 0;
    assert(Room3D_AssetMeshFingerprint(1, 0x01, 0, &fingerprint) && fingerprint == parsed.fingerprint);
    std::remove((stage + "/room1010.obj").c_str());
    fingerprint = 0;
    assert(Room3D_AssetMeshFingerprint(1, 0x01, 0, &fingerprint) && fingerprint == parsed.fingerprint);
    RoomParse noObj;
    assert(ParseRoomFiles(0, 0x01, 0, &noObj, NULL) && noObj.packed);
    // Uploading the packed room's textures goes through the compressed path once.
    UploadMaterialTextures(noObj);
    assert(s_compressedUploads == 1 && s_compressedFormat == 1 && s_compressedMips == 4);
    assert(noObj.materials[0].texture == 3 && s_materialTextureComplete[0]);
    // A corrupt packed file is rejected, never half-loaded.
    std::string junk = dds; junk[0] = 'X';
    WriteFile(packedPath, junk);
    RoomParse bad;
    assert(!ReadPackedRoom(packedPath.c_str(), &bad));
    std::printf("room3d_pack_test: ok\n");
    return 0;
}
