// Port addition: scripted shots must render the gameplay room, including after
// a classic view of the same camera has populated the GPU cache.
// g++ -m32 -std=c++17 -O2 -ffunction-sections -fdata-sections -Isrc \
// tests/room3d_cutscene_test.cpp -Wl,--gc-sections -o /tmp/room3d_cutscene_test
#include "../src/game/Room3D.cpp"
#include <cassert>
#include <algorithm>

BioCardLayout g_BioCard = {};
static MarniDX s_fakeDx;
static bool s_follow = false;
static std::map<int, std::vector<unsigned int> > s_indexData;
static std::vector<MarniMeshDraw> s_lastDraws;
static int s_nextBuffer = 1;
static int s_lastIndices = 0;

MarniDX::MarniDX() : m_pImpl(NULL) {}
MarniDX::~MarniDX() {}
MarniDX* Marni_DX() { return &s_fakeDx; }
bool ModernCamera_Active() { return s_follow; }
BOOL plat_is_debugger_present() { return FALSE; }
void plat_debug_output(const char*) {}
DWORD plat_env_get(const char*, char*, DWORD) { return 0; }
int MarniDX::CreateMeshBuffer(const void* data, unsigned int bytes, bool indices)
{
    const int id = s_nextBuffer++;
    if (indices) {
        assert(bytes % sizeof(unsigned int) == 0);
        const unsigned int* p = (const unsigned int*)data;
        s_indexData[id] = std::vector<unsigned int>(p, p + bytes / sizeof(unsigned int));
    }
    return id;
}
bool MarniDX::DrawMesh(int vertices, int indices, const MarniMeshView&,
                        const MarniMeshDraw* draws, int count)
{
    assert(vertices > 0 && indices > 0 && count > 0);
    s_lastIndices = indices;
    s_lastDraws.assign(draws, draws + count);
    return true;
}
float TmdViewZToNdc(float z) { return z / 131072.0f; }
// Renderer and platform calls the draw path reaches; this test only checks
// which views and materials are drawn, so they do nothing.
MarniHandle MarniDX::CreateTexture(int, int, int, const void*, int*, int*) { return 0; }
MarniHandle MarniDX::CreateTextureCompressed(int, int, int, int, const void*, unsigned int) { return 0; }
void MarniDX::DestroyTexture(MarniHandle) {}
void MarniDX::DestroyMeshBuffer(int) {}
void MarniDX::SetModernLighting(const ModernLight::Frame&, MarniHandle) {}
bool MarniDX::BeginModernWorld() { return false; }
void MarniDX::GetBackBufferSize(DWORD* width, DWORD* height) const { *width = 640; *height = 480; }
BOOL plat_exe_dir(char*, size_t) { return FALSE; }
BOOL plat_mkdir(const char*) { return FALSE; }

static void CheckScriptedDraws()
{
    assert(!s_lastDraws.empty());
    for (const MarniMeshDraw& d : s_lastDraws) {
        assert(d.tex != 901); // the old whole-frame background
        assert(d.shading != MARNI_MESH_SCREEN && d.shading != MARNI_MESH_SCREEN_FEATHER);
    }
    std::vector<unsigned int> indices = s_indexData[s_lastIndices];
    std::sort(indices.begin(), indices.end());
    assert(indices == std::vector<unsigned int>({0, 1, 2, 6, 7, 8})); // camera2 hides triangle1
    bool assigned = false, authored = false;
    for (const MarniMeshDraw& d : s_lastDraws) { assigned |= d.tex == 902; authored |= d.tex == 101; }
    assert(assigned && authored); // projected faces and static materials both keep the gameplay appearance
}

int main()
{
    s_hasProjection = true;
    s_projectionTextures[2] = 901;
    s_projectionTextures[0] = 902;
    Material material = {};
    material.opacity = 1; // Match the loader's ordinary opaque material default.
    material.texture = 101;
    material.sampler = MARNI_SAMPLER_LINEAR_WRAP;
    s_materials.push_back(material);
    Triangle visible = {};
    visible.material = 0;
    visible.shell = true;
    visible.projection = 0;
    visible.patch = visible.detail = -1;
    s_triangles.push_back(visible);
    Triangle hidden = visible;
    hidden.hiddenCameras = 1u << 2;
    s_triangles.push_back(hidden);
    Triangle authored = visible;
    authored.projection = -1;
    s_triangles.push_back(authored);
    g_roomCameraId = 2;
    RoomCameraBasis camera = {};

    // First populate classic camera2, which really does contain a frame overlay.
    assert(RenderMesh(camera, false, 1, 1, 160, 120, 200, 400));
    bool originalFrame = false;
    for (const MarniMeshDraw& d : s_lastDraws)
        originalFrame |= d.tex == 901 && d.shading == MARNI_MESH_SCREEN_FEATHER;
    assert(originalFrame);
    const int classicIndices = s_lastIndices;

    // Same shot and mesh, modern world: no classic overlay and its hide remains.
    assert(RenderMesh(camera, true, 1, 1, 160, 120, 200, 400));
    CheckScriptedDraws();
    assert(s_lastIndices != classicIndices);
    const int scriptedIndices = s_lastIndices;

    // Exploration sees the entire room. It must not reuse a cutscene's hides.
    s_follow = true;
    assert(RenderMesh(camera, true, 1, 1, 160, 120, 200, 400));
    assert(s_indexData[s_lastIndices].size() == 9);
    assert(s_lastIndices != scriptedIndices && s_lastIndices != classicIndices);
    s_follow = false;
    assert(RenderMesh(camera, true, 1, 1, 160, 120, 200, 400));
    CheckScriptedDraws();
    assert(s_lastIndices == scriptedIndices);

    // Every legal hide slot, and cameras beyond the mask, has a safe cache key.
    for (unsigned int c = 0; c < 256; ++c) {
        assert(MeshViewKey(true, true, c) == kModernView);
        const int key = MeshViewKey(true, false, c);
        assert(key >= kScriptedViewBase && key < kMeshViews);
        assert(key != MeshViewKey(false, false, c));
    }
    g_roomCameraId = 32;
    assert(RenderMesh(camera, true, 1, 1, 160, 120, 200, 400));
    assert(s_indexData[s_lastIndices].size() == 9);
    for (const MarniMeshDraw& d : s_lastDraws) assert(d.tex == 902 || d.tex == 101);
}
