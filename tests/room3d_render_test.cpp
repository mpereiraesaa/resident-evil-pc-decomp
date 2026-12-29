// Headless 32-bit integration test for the opt-in ROOM1180 mesh path.
// Run from the repository root with the command in docs/3D_ROOM_PORT_PLAN.md.
#include "../src/game/Room3D.cpp"
#include "../src/system/PngImage.cpp"
#include "../src/system/TextureCache.cpp"
#include "../src/third_party/lz4/lz4.c"
#include <cassert>

BioCardLayout g_BioCard = {};
int g_GameMode = GAME_MODE_OG;
RDT* g_RdtPointer = NULL;
int g_sceneRenderParam = 0;
int g_SubpixelOffsetX = 160;
int g_SubpixelOffsetY = 120;
DWORD g_MainStateFlagBank[2] = { 0, 0 };

namespace {

MarniDX s_fakeDx;
int s_drawnTriangles = 0;
int s_floorTriangles = 0;
int s_createdTextures = 0;
bool s_deferredFixture=false,s_modernEnabled=false;
int s_destroyedTextures = 0;
bool s_invalidVertex = false;
char s_requestedAssetPath[512] = {};
int s_assetResolveCalls = 0;
bool s_captureDraws = false, s_fakeGpu = false;
bool s_glassFixture = false;
struct ObservedDraw { MarniHandle texture; MarniBlend blend; bool depthWrite; float alpha; };
std::vector<ObservedDraw> s_observedDraws;
std::vector<MarniMeshVertex> s_observedMeshVertices;

} // namespace

MarniDX::MarniDX() : m_pImpl(NULL) {}
MarniDX::~MarniDX() {}

MarniDX* Marni_DX()
{
    return &s_fakeDx;
}

MarniHandle MarniDX::CreateTexture(int width, int height, int bpp,
                                   const void* pixels, int*, int*)
{
    // 1x1: the white placeholder a material keeps until its pixels stream in.
    if (!((width == 1 && height == 1) || (width == 256 && height == 128) ||
          (width == 1254 && height == 1254)) ||
        bpp != 32 || pixels == NULL)
        s_invalidVertex = true;
    ++s_createdTextures;
    const unsigned char* rgba = (const unsigned char*)pixels;
    if (rgba != NULL && rgba[3] != 255) s_invalidVertex = true;
    return s_createdTextures;
}

void MarniDX::DestroyTexture(MarniHandle texture)
{
    if (texture != MARNI_NULL_HANDLE) ++s_destroyedTextures;
}

void MarniDX::DrawTriangles3D(const float* vertices, int triCount, MarniHandle texture,
                              MarniSampler, MarniBlend blend, bool depthWrite, bool)
{
    if (s_captureDraws) s_observedDraws.push_back({texture, blend, depthWrite, vertices[9]});
    if (vertices == NULL || triCount <= 0) {
        s_invalidVertex = true;
        return;
    }
    s_drawnTriangles += triCount;
    for (int i = 0; i < triCount * 30; ++i) {
        if (!std::isfinite(vertices[i])) s_invalidVertex = true;
    }
    for (int triangle = 0; triangle < triCount; ++triangle) {
        bool isFloor = texture == 1;
        float minV = 1.0f;
        for (int vertex = 0; vertex < 3; ++vertex) {
            const float* v = vertices + triangle * 30 + vertex * 10;
            if (v[2] < 0.0f || v[2] > 1.0f ||
                v[3] < 2.0f * g_sceneRenderParam)
                s_invalidVertex = true;
            // The floor occupies the atlas's upper-left 64x64 cell. The wood
            // prop tile shares U but starts at V=0.5, so require an interior
            // floor V coordinate as well as the cell bounds.
            if (v[4] < -0.001f || v[4] > 0.251f ||
                v[5] < -0.001f || v[5] > 0.501f)
                isFloor = false;
            if (v[5] < minV) minV = v[5];
        }
        if (isFloor && minV < 0.49f) ++s_floorTriangles;
    }
}

void MarniGetRenderScale(float* scaleX, float* scaleY)
{
    *scaleX = 1.0f;
    *scaleY = 1.0f;
}

float TmdViewZToNdc(float viewZ)
{
    float depth = (viewZ - 1.0f) / (131072.0f - 1.0f);
    if (depth < 0.0f) depth = 0.0f;
    if (depth > 1.0f) depth = 1.0f;
    return depth;
}

extern "C" const char* ResolveAssetRoot(const char* requested, char* out, size_t size)
{
    ++s_assetResolveCalls;
    // Keep the path passed by the room loader so tests can verify stage/room/
    // character naming without requiring a configured asset root.
    strncpy(s_requestedAssetPath, requested, sizeof(s_requestedAssetPath) - 1);
    s_requestedAssetPath[sizeof(s_requestedAssetPath) - 1] = '\0';
    const char* path = s_deferredFixture ? "tests/fixtures/room3d-deferred-art/room.obj" : s_glassFixture ? "tests/fixtures/room3d-glass/objects.obj" : strstr(requested, "room1181.obj")
        ? "tests/fixtures/room3d/Stage1/room1181.obj"
        : "tests/fixtures/room3d/Stage1/room1180.obj";
    if (strlen(path) + 1 > size) return "";
    memcpy(out, path, strlen(path) + 1);
    return out;
}

unsigned char room_file_stage(void)
{
    return (unsigned char)g_stageId;
}

const char* plat_normalize_path(const char* path, char* out, size_t size)
{
    const size_t length = strlen(path);
    if (length + 1 > size) return path;
    memcpy(out, path, length + 1);
    return out;
}

BOOL plat_is_debugger_present(void) { return FALSE; }
void plat_debug_output(const char*) {}
DWORD plat_env_get(const char*, char*, DWORD) { return 0; }

// Calls added to the room path since this test was written. The GPU mesh
// upload "fails" (CreateMeshBuffer returns 0), so Room3D_Render falls back
// to the CPU projection and draws through DrawTriangles3D above.
PlayerEntity g_playerEntity = {};
Entity g_EnemiesList[30] = {};
DWORD g_SysFlags[2] = {};
void* g_omodel_table[14] = {};
unsigned int Flg_ck(int, unsigned int) { return 0; }
char g_hexCharTable[17] = "0123456789abcdef";
char g_bgPathTemplate[40] = "";
int unpack_pakfile_(void*, void*) { return 0; }
int MarniDX::CreateMeshBuffer(const void* data, unsigned int bytes, bool indices) {
    if (!s_fakeGpu) return 0;
    if (!indices) s_observedMeshVertices.assign((const MarniMeshVertex*)data,
                                               (const MarniMeshVertex*)data+bytes/sizeof(MarniMeshVertex));
    return indices ? 2 : 1;
}
void MarniDX::DestroyMeshBuffer(int) {}
bool MarniDX::DrawMesh(int, int, const MarniMeshView&, const MarniMeshDraw* draws, int count) {
    if (!s_fakeGpu) return false;
    if (s_captureDraws) for (int i=0; i<count; ++i)
        s_observedDraws.push_back({draws[i].tex, draws[i].blend, draws[i].depthWrite, -1});
    return true;
}
MarniHandle MarniDX::CreateTextureMipmapped(int width, int height, const void* pixels)
{
    return CreateTexture(width, height, 32, pixels, NULL, NULL);
}
MarniHandle MarniDX::BeginTextureUpload(int, int) { return MARNI_NULL_HANDLE; }
MarniHandle MarniDX::CreateTextureCompressed(int, int, int, int, const void*, unsigned int) { return MARNI_NULL_HANDLE; }
bool MarniDX::UploadTextureRows(MarniHandle, int, int, int, const void*) { return false; }
bool MarniDX::ReplaceTexture(MarniHandle, MarniHandle) { return false; }
void MarniDX::SetModernLighting(const ModernLight::Frame&, MarniHandle) {}
bool MarniDX::BeginModernWorld() { return false; }
void MarniDX::EndModernWorld() {}
void MarniDX::GetBackBufferSize(DWORD* width, DWORD* height) const { *width = 640; *height = 480; }
bool ModernCamera_Active(void) { return false; }
bool ModernCamera_Enabled(void) { return s_modernEnabled; }
bool ModernCamera_GetView(float*, float*) { return false; }
float ModernCamera_WallClipDepth(void) { return 0.0f; }
BOOL plat_exe_dir(char*, size_t) { return FALSE; }
BOOL plat_mkdir(const char*) { return FALSE; }
BOOL plat_video_is_active(void) { return FALSE; }
void* plat_file_read_all(const char* path, size_t* outSize)
{
    FILE* f = fopen(path, "rb");
    if (f == NULL) return NULL;
    fseek(f, 0, SEEK_END);
    const long size = ftell(f);
    fseek(f, 0, SEEK_SET);
    void* data = malloc(size > 0 ? (size_t)size : 1);
    if (data != NULL && fread(data, 1, (size_t)size, f) != (size_t)size) { free(data); data = NULL; }
    fclose(f);
    if (data != NULL && outSize != NULL) *outSize = (size_t)size;
    return data;
}
void* plat_webp_decode_rgba(const char*, const void*, size_t, int*, int*) { return NULL; }
void plat_webp_free(void* pixels) { free(pixels); }

int main()
{
    MarniMeshDraw prepass[2] = {};
    prepass[0].count=3;prepass[0].depthWrite=false;prepass[0].blend=MARNI_BLEND_ALPHA;
    assert(!MarniMeshHasOpaqueDepthWrites(prepass,2));
    prepass[1].depthWrite=true;prepass[1].blend=MARNI_BLEND_DISABLE;
    assert(!MarniMeshHasOpaqueDepthWrites(prepass,2)); // Empty opaque range.
    prepass[1].count=3;
    assert(MarniMeshHasOpaqueDepthWrites(prepass,2));
    assert(!MarniMeshHasOpaqueDepthWrites(prepass,0));
    assert(!MarniMeshHasOpaqueDepthWrites(NULL,2));
    // Material dissolve is opt-in. Invalid tokens retain the last valid value,
    // including the opaque default; duplicate newmtl names reuse their entry.
    std::vector<Material> opacityMaterials;
    LoadMaterialLibrary("tests/fixtures/room3d-glass/opacity.mtl", &opacityMaterials);
    assert(opacityMaterials.size() == 7);
    const float expectedOpacity[] = {1.0f, 0.0f, .25f, 1.0f, 1.0f, .4f, .3f};
    for (size_t i = 0; i < opacityMaterials.size(); ++i)
        assert(opacityMaterials[i].opacity == expectedOpacity[i]);
    const char* fallbackName = "undeclared";
    TextToken fallbackToken = {fallbackName, strlen(fallbackName)};
    const int fallback = GetMaterialIndex(fallbackToken, &opacityMaterials);
    assert(fallback == 7 && opacityMaterials[fallback].opacity == 1.0f);

    // Fast OBJ conversion retains the previous CRT parser's accepted values,
    // rounding, signed zero and rejection of partial/nonfinite tokens.
    for (const char* number : {"0", "-0.0", "+1.25", "-.5", "12345.6789",
            "-4300.000", "1.23456789e-12", "0x1.8p2", "1e-100", "nan",
            "inf", "1e100", "+-1", "1.0tail", "+"}) {
        char* end = nullptr;
        const float reference = strtof(number, &end);
        const bool accepted = end != number && *end == 0 && std::isfinite(reference);
        const TextToken token = {number, strlen(number)};
        float converted = 123;
        assert(ParseFloatToken(token, &converted) == accepted);
        if (accepted) assert(memcmp(&converted, &reference, sizeof(float)) == 0);
    }
    const char* colorInputs[] = {"", "1", "0.25 0.5 0.75", "0 1", "nan 0 1",
                                 "0 0 1.1", "0 0 -0.1", "0 0 1 1"};
    for (size_t i = 0; i < sizeof(colorInputs)/sizeof(colorInputs[0]); ++i) {
        Vertex vertex = {};
        const TextToken tail = {colorInputs[i], strlen(colorInputs[i])};
        assert(ParseVertexColor(tail, 0, &vertex) == (i < 3));
        if (i < 2) assert(vertex.r == 1 && vertex.g == 1 && vertex.b == 1);
        if (i == 2) assert(vertex.r == .25f && vertex.g == .5f && vertex.b == .75f);
    }
    Vertex dark = {}, bright = {};
    bright.r = 1; bright.g = .5f; bright.b = .25f;
    const Vertex midpoint = InterpolateVertex(dark, bright, .5f);
    assert(midpoint.r == .5f && midpoint.g == .25f && midpoint.b == .125f);

    struct RoomAndCamera {
        RDT room;
        RDT_Camera cameras[2];
    } data = {};
    data.room.cameras_count = 2;
    data.cameras[0].cam_from_x = 2682;
    data.cameras[0].cam_from_y = -1836;
    data.cameras[0].cam_from_z = 1872;
    data.cameras[0].cam_to_x = 4950;
    data.cameras[0].cam_to_y = -2628;
    data.cameras[0].cam_to_z = 9018;
    data.cameras[0].fov = 207;
    data.cameras[1].cam_from_x = 2502;
    data.cameras[1].cam_from_y = -1800;
    data.cameras[1].cam_from_z = 9900;
    data.cameras[1].cam_to_x = 4950;
    data.cameras[1].cam_to_y = -2610;
    data.cameras[1].cam_to_z = 2088;
    data.cameras[1].fov = 207;

    g_RdtPointer = &data.room;
    g_stageId = STAGE_MANSION_1F;
    g_roomId = ROOM_MANSION_STOREROOM;
    g_roomCameraId = 0;
    g_sceneRenderParam = data.cameras[0].fov;

    assert(Room3D_IsActive());
    // Texture pixels stream in after the load, so count live handles: each
    // loaded room holds one per material (two here) and releases the last.
    assert(s_createdTextures == 2 && s_destroyedTextures == 0);
    int sourceFloorTriangles = 0;
    for (size_t triangle = 0; triangle < s_triangles.size(); ++triangle) {
        bool usesFloorAtlasCell =
            strcmp(s_materials[s_triangles[triangle].material].name, "room") == 0;
        for (int vertex = 0; vertex < 3; ++vertex) {
            const Vertex& v = s_triangles[triangle].v[vertex];
            if (v.u < -0.001f || v.u > 0.251f || v.v < 0.499f)
                usesFloorAtlasCell = false;
        }
        if (usesFloorAtlasCell) {
            ++sourceFloorTriangles;
            for (int vertex = 0; vertex < 3; ++vertex)
                assert(s_triangles[triangle].v[vertex].y == 0.0f);
        }
    }
    assert(sourceFloorTriangles > 0);
    Room3D_Render();
    assert(s_drawnTriangles > 0);
    assert(s_floorTriangles > 0);
    const int camera0Triangles = s_drawnTriangles;
    const int camera0FloorTriangles = s_floorTriangles;

    g_roomCameraId = 1;
    g_sceneRenderParam = data.cameras[1].fov;
    assert(Room3D_IsActive());
    Room3D_Render();
    assert(s_drawnTriangles > camera0Triangles);
    assert(s_floorTriangles > camera0FloorTriangles);
    // Foreground cutaways affect only the authored fixed view.
    const std::vector<Triangle> completeMesh = s_triangles;
    s_triangles.clear();
    for (size_t i = 0; i < completeMesh.size(); ++i)
        if ((completeMesh[i].hiddenCameras & 2u) != 0)
            s_triangles.push_back(completeMesh[i]);
    assert(!s_triangles.empty());
    const int beforeCutaway = s_drawnTriangles;
    Room3D_Render();
    assert(s_drawnTriangles == beforeCutaway);
    g_roomCameraId = 0;
    Room3D_Render();
    assert(s_drawnTriangles > beforeCutaway);
    s_triangles = completeMesh;
    assert(!s_invalidVertex);

    // Jill's explicit asset must load too; no implicit cross-variant fallback.
    // A stair load may reuse the complete textures, but still selects and
    // parses the destination mesh. These fixtures share their PNG content.
    const MarniHandle firstAtlas=s_materials[0].texture;
    Room3D_PreserveStairTextures(true);
    g_main_state_flags |= MSF_CHAR_VARIANT;
    assert(Room3D_IsActive());
    assert(strstr(s_requestedAssetPath, "Stage1/room1181.obj") != NULL);
    const int beforeJill = s_drawnTriangles;
    Room3D_Render();
    assert(s_drawnTriangles > beforeJill);
    assert(s_materials[0].texture==firstAtlas);
    // The complete small atlas stays; the still-streaming plaster preview
    // must be recreated and streamed rather than mistaken for full quality.
    assert(s_createdTextures==3 && s_destroyedTextures==1 && s_stairTextures.empty());
    Room3D_PreserveStairTextures(false);
    // A differing source-content key must never reuse the old GPU pixels.
    assert(s_materialTextureKeys[0].bytes);
    s_materialTextureKeys[0].a^=1;
    Room3D_PreserveStairTextures(true);
    g_main_state_flags &= ~MSF_CHAR_VARIANT;
    assert(Room3D_IsActive());
    assert(s_createdTextures==5 && s_destroyedTextures==3 && s_stairTextures.empty());
    assert(s_materials[0].texture!=firstAtlas);
    Room3D_PreserveStairTextures(false);
    const int createdBeforeDoor = s_createdTextures;

    // A door transition must select a separate mesh for the new room, and
    // switching character variants must select that room's variant asset.
    g_stageId = STAGE_MANSION_2F;
    g_roomId = ROOM_ARMOR_ROOM;
    g_main_state_flags |= MSF_CHAR_VARIANT;
    assert(Room3D_IsActive());
    assert(strstr(s_requestedAssetPath, "Stage2/room2051.obj") != NULL);
    assert(s_createdTextures > createdBeforeDoor &&
           s_createdTextures - s_destroyedTextures == 2);
    const int resolvesAfterDoor = s_assetResolveCalls;
    const int beforeDoor = s_drawnTriangles;
    g_main_state_flags |= MSF_ROOM_TRANSITION;
    assert(!Room3D_IsActive());
    Room3D_Render();
    assert(s_drawnTriangles == beforeDoor);
    g_main_state_flags &= ~MSF_ROOM_TRANSITION;
    assert(Room3D_IsActive());
    for (unsigned int screen : {MSF_MENU_ACTIVE, MSF_SCREEN_STANDALONE}) {
        const int beforeMenu = s_drawnTriangles;
        g_main_state_flags |= screen;
        assert(!Room3D_IsActive());
        Room3D_Render();
        assert(s_drawnTriangles == beforeMenu);
        g_main_state_flags &= ~screen;
        assert(Room3D_IsActive());
        Room3D_Render();
        assert(s_drawnTriangles > beforeMenu);
    }
    // UI transitions keep the cached room. Background texture publication may
    // legitimately replace preview handles while these frames render, so count
    // actual room asset resolutions rather than asynchronous texture changes.
    assert(s_assetResolveCalls == resolvesAfterDoor);
    assert(!s_hasTransparency);

    // Exercise opaque/late separation through both production draw paths.
    // The near pane crosses the near plane; two materials share the far object.
    CancelTextureStreaming(&s_fakeDx);
    s_materials.clear(); s_triangles.clear();
    for (int i=0; i<5; ++i) {
        Material m = {}; m.opacity = i==0 ? 1.f : i==4 ? 0.f : .25f;
        m.texture = (i+1)*11; m.r=m.g=m.b=1;
        s_materials.push_back(m);
    }
    const auto triangle = [](float z, int material, unsigned int object) {
        Triangle t = {}; t.material=material; t.object=object; t.projection=t.patch=t.detail=-1;
        t.v[0].x=-100; t.v[0].y=-100;
        t.v[1].x=100; t.v[1].y=-100;
        t.v[2].x=0; t.v[2].y=100;
        for (Vertex& v:t.v) {v.z=z;v.r=v.g=v.b=1;v.a=.5f;}
        return t;
    };
    s_triangles.push_back(triangle(1500,0,1));
    s_triangles.push_back(triangle(1000,1,10)); s_triangles.back().v[0].z=100;
    s_triangles.push_back(triangle(2000,2,20));
    s_triangles.push_back(triangle(2000,3,20)); s_triangles.back().hiddenCameras=2;
    s_triangles.push_back(triangle(2500,4,30));
    for (int i=0;i<2;++i) {
        data.cameras[i].cam_from_x=data.cameras[i].cam_from_y=data.cameras[i].cam_from_z=0;
        data.cameras[i].cam_to_x=data.cameras[i].cam_to_y=0;data.cameras[i].cam_to_z=1000;
    }
    g_roomCameraId=0; s_hasProjection=false; s_lighting.valid=false; s_meshFailed=false;
    s_meshVertices=0; s_captureDraws=s_fakeGpu=s_hasTransparency=true;
    for (auto& view:s_meshViews) {view.built=false;view.indices=0;view.draws.clear();view.transparent.clear();}
    Room3D_Render();
    assert(s_observedDraws.size()==1 && s_observedDraws[0].texture==11);
    assert(s_observedDraws[0].blend==MARNI_BLEND_DISABLE && s_observedDraws[0].depthWrite);
    // Near material opacity multiplies its existing per-vertex alpha.
    assert(s_observedMeshVertices[3].a==.125f);
    Room3D_RenderTransparent();
    assert(s_observedDraws.size()==4);
    assert(s_observedDraws[1].texture==33 && s_observedDraws[2].texture==44 && s_observedDraws[3].texture==22);
    for (size_t i=1;i<4;++i) assert(s_observedDraws[i].blend==MARNI_BLEND_ALPHA && !s_observedDraws[i].depthWrite);
    s_observedDraws.clear(); g_roomCameraId=1;
    Room3D_Render(); Room3D_RenderTransparent();
    assert(s_observedDraws.size()==3 && s_observedDraws[1].texture==33 && s_observedDraws[2].texture==22);
    s_fakeGpu=false; s_meshFailed=true; g_roomCameraId=0; s_observedDraws.clear();
    Room3D_Render();
    assert(s_observedDraws.size()==1 && s_observedDraws[0].texture==11);
    Room3D_RenderTransparent();
    assert(s_observedDraws.size()==5); // Far pair, then the near pane's two clipped fans.
    assert(s_observedDraws[1].texture==33 && s_observedDraws[2].texture==44);
    for (size_t i=1;i<5;++i) {
        assert(s_observedDraws[i].blend==MARNI_BLEND_ALPHA && !s_observedDraws[i].depthWrite);
        assert(s_observedDraws[i].alpha==.125f);
    }
    const size_t beforeMenu=s_observedDraws.size();
    g_main_state_flags|=MSF_MENU_ACTIVE; Room3D_RenderTransparent();
    assert(s_observedDraws.size()==beforeMenu);
    g_main_state_flags&=~MSF_MENU_ACTIVE;
    assert(!s_invalidVertex);
    // Zero projected faces in a modern room must not decode all the old
    // camera backgrounds. Returning to a classic view requests only its art.
    s_deferredFixture=true;s_modernEnabled=true;++g_roomId;g_roomCameraId=0;
    const int beforeDeferred=s_assetResolveCalls;
    assert(Room3D_IsActive());
    // Two requests per load: the packed roomXXXX.r1m probe, then the OBJ.
    assert(s_assetResolveCalls==beforeDeferred+2 && s_deferredProjectionCameras==3);
    s_modernEnabled=false;Room3D_Render();
    assert(s_assetResolveCalls>beforeDeferred+2);
    assert(s_deferredProjectionCameras==2);
    s_deferredFixture=false;
    s_glassFixture=true; s_captureDraws=false; ++g_roomId;
    assert(Room3D_IsActive());
    assert(s_triangles.size()==11);
    assert(s_triangles[0].object==s_triangles[1].object);
    assert(s_triangles[2].object==s_triangles[3].object);
    assert(s_triangles[0].object!=s_triangles[2].object);
    assert(s_triangles[3].object!=s_triangles[4].object);
    assert(s_materials[s_triangles[0].material].opacity==.25f);
    assert(s_materials[s_triangles[4].material].opacity==1.f);
    assert(s_hasTransparency);
    return 0;
}
