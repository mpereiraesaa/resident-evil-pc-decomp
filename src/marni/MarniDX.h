// MarniDX.h - Direct3D shim layer above the original DX5/DX5-era Marni surface.
//
// This is the Windows/D3D11 implementation of the graphics backend that the
// original game spoke to through the CMarniDirect3D 12-entry vtable. Per the
// project's porting rules (AGENTS.md), DirectX 5.0 (DirectDraw/Direct3D) does
// not operate on current Windows, so the entire D3D11 pipeline is hidden
// behind this single owner class. Callers see only opaque 32-bit texture
// handles (MarniHandle) and a small set of high-level drawing entry points;
// <d3d11.h> / ID3D11* / DXGI types NEVER leak out of the marni/ layer.
//
// Public header — MUST NOT include d3d11.h, dxgi.h, d3dcompiler.h, xaudio2.h,
// or xinput.h. Only <windows.h> + MarniBits.h are permitted.
#pragma once

#include "../platform/types.h"
#include "MarniBits.h"
#include "ModernLighting.h"

enum MarniPresentationMode {
    MARNI_PRESENT_STRETCH = 0,
    MARNI_PRESENT_FIT_4_3,
    MARNI_PRESENT_CROP_16_9,
    // The authored 4:3 frame at its real scale in the middle, as FIT_4_3, but
    // not clipped to it: a 3D room (Room3D) fills the sides of a wide display.
    MARNI_PRESENT_WIDE_4_3,
};

// ============================================================================
// MarniHandle - Opaque texture handle.
//
// Replaces raw ID3D11ShaderResourceView* / ID3D11Texture2D* pointers that
// previously leaked into the game layer (g_TexturePageSRV[], g_displayImageSRV,
// print/draw sprite sinks). Handles are 1-based: 0 == MARNI_NULL_HANDLE (no
// texture / sentinel). Mapping to the underlying D3D11 objects lives entirely
// inside MarniDX.cpp; callers must only ever use the accessors below.
// ============================================================================
typedef DWORD32 MarniHandle;
#define MARNI_NULL_HANDLE  ((MarniHandle)0)

// Texture filtering applied at sprite draw time.
typedef enum MarniSampler : DWORD32 {
    MARNI_SAMPLER_LINEAR = 0,   // smooth bilinear (legacy default for fonts/UI)
    MARNI_SAMPLER_POINT  = 1,   // nearest-neighbour, matches original PSX pixel art
    MARNI_SAMPLER_LINEAR_WRAP = 2,   // anisotropic, mipmapped, repeating (tiled Room3D surfaces)
    MARNI_SAMPLER_LINEAR_ANISO = 3,  // anisotropic, mipmapped, clamped (Room3D pictures: doors, paintings)
    MARNI_SAMPLER_POINT_BASE = 4,    // nearest-neighbour from level zero only (classic view of a mipmapped model page)
} MarniSampler;

// Per-sprite blend mode requested by callers (AddTintSprite/AddFadePoly/etc.).
typedef enum MarniBlend : DWORD32 {
    MARNI_BLEND_ALPHA    = 0,   // src*srcA + dst*(1-srcA) — standard alpha blend
    MARNI_BLEND_ADD      = 1,   // src + dst (light/flash effects)
    MARNI_BLEND_DISABLE = 2,   // no blending — straight overwrite
    MARNI_BLEND_DETAIL  = 3,   // dst*(src + 1 - srcA): multiplies in a detail texture
                               // centred on 0.5 (src = 2*s*d, srcA = s -> dst*(1-s+2sd))
} MarniBlend;

// ============================================================================
// Static world-space meshes (Room3D). The room's triangles live on the GPU
// for the whole visit; each frame only the camera changes, and the vertex
// shader projects with the same pinhole model (screen = center + view.xy *
// focal / view.z * scale) the CPU path used, clipping at nearZ in hardware.
// ============================================================================
struct MarniMeshVertex {
    float x, y, z;      // room space
    float u, v;         // art UVs (set 0)
    float tu, tv;       // tile UVs under a fading projected face (set 1)
    float du, dv;       // detail grain UVs (set 2)
    float r, g, b, a;
    float nx, ny, nz, ao; // modern world normal, baked contact occlusion
    float emission;       // opt-in emissive surface
    float density;      // art texels per room unit (detail strength)
};

struct MarniMeshView {
    float from[3], right[3], down[3], forward[3];   // camera basis
    float focal, scaleX, scaleY, centerX, centerY;  // projection to screen px
    float nearZ;                                    // view-Z clip plane
    float depthScale, depthOffset;                  // depth = view Z * scale + offset
    float shade;                                    // per-camera brightness
};

typedef enum MarniMeshShading : DWORD32 {
    MARNI_MESH_TINTED = 0,         // texture * vertex colour * shade, vertex alpha
    MARNI_MESH_SHADED,             // texture * shade, vertex alpha
    MARNI_MESH_SCREEN,             // texture at the 320x240 frame position, vertex alpha
    MARNI_MESH_SCREEN_FEATHER,     // the same, alpha fading over the frame's outer 12 px
    MARNI_MESH_DETAIL,             // detail grain, strength from magnification
} MarniMeshShading;

struct MarniMeshDraw {
    unsigned int first, count;     // index range
    MarniHandle tex;
    MarniSampler sampler;
    MarniBlend blend;
    MarniMeshShading shading;
    int uvSet;                     // 0 art, 1 tile, 2 detail
    bool depthWrite;
    bool cullBack;                 // drop faces turned away from the camera
    float surface[4];              // modern roughness, metallic, bump, wear (mlWear; 5: mlSoftFill)
};

// Port-only: leaf cards. A negative metallic value marks a picture cut out by
// its alpha: a clear texel gets the far depth and no opacity, which leaves what
// is behind it alone (the portable shader compiler has no discard).
inline bool MarniMeshIsCutout(const MarniMeshDraw& draw) { return draw.surface[1] < 0.0f; }

// Port-only: the late alpha pass shares DrawMesh but has no opaque work for
// the optional depth prepass. Empty ranges do not establish an opaque stage.
inline bool MarniMeshHasOpaqueDepthWrites(const MarniMeshDraw* draws, int count)
{
    if (!draws) return false;
    for (int i=0; i<count; ++i)
        if (draws[i].count && draws[i].depthWrite && draws[i].blend==MARNI_BLEND_DISABLE)
            return true;
    return false;
}

// Port addition: rigid animated model parts keep their original local geometry
// on the GPU. Only the interpolated joint matrix and latched lights change.
struct MarniModelView {
    float matrix[16];
    float lightDirection[3][4], lightColor[3][4];
    float ambient[4], tint[4], flatNormal[4];
    float focal, scaleX, scaleY, centerX, centerY, nearZ;
    int unlit;
    float ghost;        // 0 solid .. 1 invisible: a body in front of the lens
    bool depthOnly;     // first pass of a ghost, so its far side does not show through
};

// Port addition: one vertex of a smooth skinned character mesh (SkinnedEntity).
// Position/normal are in the skin's bind pose; joints index the bone palette.
struct MarniSkinVertex {
    float pos[3], normal[3], uv[2];
    float joints[4], weights[4];
    float material;     // EntityMaterial; the first corner decides for a triangle
    float tone[3];      // evens out the picture where two of its pieces meet; 1 = as painted
};
enum EntityMaterial { kMaterialPlain, kMaterialCloth, kMaterialSkin, kMaterialLeather, kMaterialMetal, kMaterialHair, kMaterialFlesh, kMaterialCount };
#define MARNI_MAX_SKIN_BONES 32

// ============================================================================
// MarniDX - Singleton D3D11 backend owner.
//
// Lifetime: created by InitializeMarniSystem (the CMarniDirect3D constructor
// delegates here) and destroyed alongside CMarniDirect3D. A global accessor
// Marni_DX() returns the active instance (or NULL before init / after cleanup).
// All methods are safe to call when the device is NULL (they no-op), which
// preserves the original DX5 behavior of silently failing when uninitialised.
//
// Ownership of every D3D11 resource (device, context, swap chain, render
// target view, depth/stencil, shaders, vertex/constant buffers, sampler/
// blend/rasterizer/depth-stencil states, and the texture-handle table) lives
// exclusively in this class. Game code never sees a single COM pointer.
// ============================================================================
class MarniDX {
public:
    // Port-only room lighting state; never applied to UI/legacy rooms.
    void SetModernLighting(const ModernLight::Frame& frame, MarniHandle shadows);
    bool BeginModernWorld();
    void EndModernWorld();
    int CreateModelMesh(const float* vertices, unsigned int vertexCount,
                        const WORD* indices, unsigned int indexCount);
    void ReleaseModelMesh(int handle);
    bool HasModelMesh(int handle) const;
    bool DrawModelMesh(int handle, const MarniModelView& view, MarniHandle tex,
                       MarniSampler sampler, float bandMin, float bandMax);
    // Port addition: smooth skinned meshes. `bones` holds `boneCount`
    // column-major 4x4 matrices (bind pose -> view), like MarniModelView::matrix;
    // view.matrix is unused. Same lighting, clipping and depth bands as
    // DrawModelMesh, evaluated per skinned triangle.
    int CreateSkinnedMesh(const MarniSkinVertex* vertices, unsigned int vertexCount,
                          const WORD* indices, unsigned int indexCount);
    void ReleaseSkinnedMesh(int handle);
    bool HasSkinnedMesh(int handle) const;
    bool DrawSkinnedMesh(int handle, const MarniModelView& view, const float* bones, int boneCount,
                         MarniHandle tex, MarniSampler sampler, float bandMin, float bandMax);
    MarniDX();
    ~MarniDX();

    // ----------------------------------------------------------------------
    // Initialization / lifecycle
    // ----------------------------------------------------------------------

    // Create the D3D11 device + swap chain and all pipeline state.
    // Returns TRUE on success and fills outWidth/outHeight with the actual
    // back-buffer dimensions (clamped to >= 320x240).
    BOOL Create(HWND hWnd, int width, int height, BOOL fullScreen,
                int* outWidth, int* outHeight);

    // Release every owned D3D11 resource. Idempotent.
    void Destroy();

    // TRUE once Create() succeeded and the device is still valid.
    BOOL IsReady() const;

    // Returns the current back-buffer dimensions (0,0 if not ready).
    void GetBackBufferSize(DWORD* outWidth, DWORD* outHeight) const;

    // Apply a new display mode (resize the swap chain). 0 on failure.
    int  ChangeDisplayMode(DWORD newWidth, DWORD newHeight, BOOL fullScreen);

    // Handle a window message that the original vtable[5] forwarded here.
    // Returns 1 to continue default processing, 0 to suppress it.
    int  HandleWindowMessage(HWND hwnd, UINT msg, WPARAM wParam, LPARAM lParam);

    // Report available dedicated video memory (bytes), or sentinel 0x75bcd15
    // for the software-render path. Returns 128MiB if queryable unavailable.
    unsigned int QueryVideoMemory(BOOL softwareRenderer) const;

    // Enumerate DXGI outputs into the global g_DisplayModeBuffer / count.
    // Implemented in MarniDX.cpp so DXGI stays out of the game layer.
    void EnumerateDisplayModes(struct DisplayModeInfo* outModes, int maxModes,
                              int* outCount);

    // Enumerate DXGI adapters into g_D3DRenderers (names + flags).
    void EnumerateAdapters(struct D3DRendererInfo* outRenderers, int max,
                          int* outCount);

    // ----------------------------------------------------------------------
    // Per-frame operations (forwarded from the CMarniDirect3D vtable)
    // ----------------------------------------------------------------------

    // Clear the render target (and depth/stencil if present) with the given
    // RGBA float color. (was vtable[3] Clear / 0x0044b320)
    void Clear(float r, float g, float b, float a);

    // Select how the authored 320x240 frame maps to the backbuffer. Crop mode
    // fills up to 16:9 uniformly and takes a logical-pixel vertical pan value;
    // fit mode preserves 4:3 for menus and standalone screens.
    void SetPresentation(MarniPresentationMode mode, float verticalPan = 0.0f);

    // Flip the back buffer to the front (was vtable[4] Present / 0x00448ff0).
    void Present();

    // Save/restore the scene color just before/after TMD rendering. The pose
    // interpolation path replays the queued draw commands at two render poses
    // while the simulation advances only once.
    BOOL CapturePoseInterpolationBase();
    BOOL RestorePoseInterpolationBase();

    // ----------------------------------------------------------------------
    // Texture handle management
    // ----------------------------------------------------------------------

    // Create a 2D texture + SRV from raw host pixels. Same input semantics as
    // the original MarniCreateTexture: bpp may be 4/8/16/24/32. Returns an
    // opaque MarniHandle (>0) or MARNI_NULL_HANDLE on failure.
    MarniHandle CreateTexture(int width, int height, int bpp, const void* pixelData,
                              int* outWidth /*=NULL*/, int* outHeight /*=NULL*/);

    // The same for a 32-bit RGBA image drawn at a distance and at grazing
    // angles (Room3D's surfaces): with its full mip chain (MarniMips.h), for
    // the mipmapped samplers above. Without mips a tiled marble floor or
    // panelled wall shimmers and aliases a few metres away.
    MarniHandle CreateTextureMipmapped(int width, int height, const void* rgbaPixels);
    // Port addition: a page of redrawn text. DrawSprite filters it even where
    // its caller asks for the original art's point sampling.
    void MarkSmooth(MarniHandle tex);
    // Port addition: a block-compressed texture with its complete mip chain
    // (format 1 = BC1/DXT1, 3 = BC3/DXT5; `blocks` holds the levels in order).
    MarniHandle CreateTextureCompressed(int width, int height, int format, int mipCount,
                                        const void* blocks, unsigned int bytes);
    // Port-only staged texture upload. All calls stay on the render thread.
    MarniHandle BeginTextureUpload(int width,int height);
    bool UploadTextureRows(MarniHandle texture,int level,int y,int rows,const void* rgbaPixels);
    bool ReplaceTexture(MarniHandle destination,MarniHandle prepared);

    // Create/refresh a texture from an existing CMarniBits software surface
    // (used by the original "software framebuffer" -> present path). The bits'
    // host pixel data is uploaded each call.
    MarniHandle CreateTextureFromBits(CMarniBits* bits);

    // Replace the pixels of an existing handle (same width/height). Used by
    // the CharacterSelectionScreen card-mask compositing path which previously
    // did its own staging texture + Map/CopyResource on ID3D11 contexts.
    // Returns TRUE on success.
    BOOL UpdateTexturePixels(MarniHandle tex, const void* pixelData,
                             int width, int height, int bpp);

    // Return the dimensions of a live handle (fills *w/*h). No-op if invalid.
    void GetTextureSize(MarniHandle tex, int* outWidth, int* outHeight) const;

    // Release a texture handle and its D3D11 objects. Safe to pass
    // MARNI_NULL_HANDLE. Mirrors vtable[8] DeleteTextureHandle / 0x0044b220.
    void DestroyTexture(MarniHandle tex);

    // The single White 1x1 opaque fallback, created once at init. Used when a
    // caller wants a solid-color quad (rect) without supplying a texture.
    MarniHandle WhiteTexture() const;

    // ----------------------------------------------------------------------
    // Drawing
    // ----------------------------------------------------------------------

    // Draw a textured, tinted quad at screen coordinates (top-left origin,
    // pixels, Y-down). Was MarniDrawSprite. tex==MARNI_NULL_HANDLE -> white.
    void DrawSprite(float x, float y, float w, float h,
                    float u0, float v0, float u1, float v1,
                    DWORD color, MarniHandle tex,
                    MarniSampler sampler = MARNI_SAMPLER_POINT,
                    MarniBlend  blend   = MARNI_BLEND_ALPHA);

    // Draw a solid-color rectangle. Was MarniDrawRect.
    void DrawRect(int x, int y, int w, int h, DWORD color);

    // Draw a solid-color line segment between two points (thickness in
    // pixels). Used by the in-game menu EKG health bar (FUN_00470c60).
    void DrawLine(float x0, float y0, float x1, float y1,
                  float thickness, DWORD color);

    // Draw a batch of textured triangles with per-vertex tint.
    // verts: triCount*3 vertices, each 8 floats in QuadVertex layout:
    //   { x, y (screen px, Y-down), u, v, r, g, b, a (0..1) }.
    // Used by the TMD 3D path (FlushTmdObjects) after CPU-side transform.
    // tex==MARNI_NULL_HANDLE -> white. Max 1024 triangles per call.
    void DrawTriangles(const float* verts, int triCount, MarniHandle tex,
                       MarniSampler sampler = MARNI_SAMPLER_POINT,
                       MarniBlend  blend   = MARNI_BLEND_ALPHA);

    // Perspective-correct textured triangles. verts use the Model3DVertex
    // layout { x, y (screen px), z (normalised [0,1] depth), w (view-space
    // Z), u, v, r, g, b, a }: the perspective VS multiplies the ortho-mapped
    // screen position by w and hands the rasteriser that w, so after the
    // divide the position is unchanged but UV/colour interpolate
    // perspective-correctly. Used by the ground-shadow quads, where
    // screen-space (affine) interpolation sheared the two halves oppositely.
    //
    // depthTest=false (default) disables the depth test outright. true clips
    // against the model geometry like the original's Z-buffered viewport
    // quads - test only, no write - and requires real NDC z in each vertex.
    void DrawTrianglesPersp(const float* verts, int triCount, MarniHandle tex,
                            MarniSampler sampler = MARNI_SAMPLER_POINT,
                            MarniBlend  blend   = MARNI_BLEND_ALPHA,
                            bool depthTest = false);

    // Depth-buffered variant of DrawTriangles for 3D models: 10 floats per
    // vertex, { x, y (screen px, Y-down), z (normalised [0,1] depth), w
    // (view-space Z), u, v, r, g, b, a } - same layout as DrawTrianglesPersp.
    // Tests and writes the depth buffer (LESS_EQUAL) when
    // depthWrite is set (default) so faces of the same model resolve correctly
    // whatever order they arrive in; with depthWrite=false it only TESTS, for
    // translucent geometry (water, glass) that must not hide the depth-tested
    // fade polys (ground shadows / blood pools) behind it. Either way the
    // depth-disabled state the 2D path assumes is restored afterwards. The
    // depth buffer is cleared once per frame by Clear(). Max 1024 triangles
    // per call.
    void DrawTriangles3D(const float* verts, int triCount, MarniHandle tex,
                         MarniSampler sampler = MARNI_SAMPLER_POINT,
                         MarniBlend  blend   = MARNI_BLEND_ALPHA,
                         bool depthWrite = true, bool modernLit = false);

    // Static mesh buffers (immutable): MarniMeshVertex data, or 32-bit
    // triangle-list indices. Return an id > 0, or 0 when unsupported (the
    // caller keeps its CPU path).
    int  CreateMeshBuffer(const void* data, unsigned int bytes, bool indices);
    void DestroyMeshBuffer(int buffer);

    // Draw index ranges of a static mesh through one camera. Depth-tested
    // (LESS_EQUAL) against the shared buffer; leaves the 2D state behind.
    // Returns false when nothing could be drawn.
    bool DrawMesh(int vertices, int indices, const MarniMeshView& view,
                  const MarniMeshDraw* draws, int drawCount);

    // ----------------------------------------------------------------------
    // Backbuffer readback (used by CMarniBits::SaveBitmapToFile, the original
    // +0x2064 framebuffer-proxy path). Allocates a contiguous RGBA8 buffer via
    // operator_new and returns it in *outPixels + dimensions. Caller owns the
    // memory (free with operator_delete). Returns FALSE if unavailable.
    // ----------------------------------------------------------------------
    BOOL CaptureBackbufferToRGBA(void** outPixels, DWORD* outWidth, DWORD* outHeight);

    // ----------------------------------------------------------------------
    // CPU readback of a texture handle into a contiguous RGBA8 buffer
    // allocated with operator_new. Mirrors the old card/mask staging logic in
    // CharacterSelectionScreen.cpp. Returns FALSE if tex is invalid.
    // ----------------------------------------------------------------------
    BOOL ReadTextureRGBA(MarniHandle tex, void** outPixels,
                         int* outWidth, int* outHeight);

    // ----------------------------------------------------------------------
    // Font-texture API (was pD3D->m_pFontTexture / m_pFontSRV on CMarniDirect3D)
    // The font is special-cased: its handle/dims are cached here so callers
    // can fetch them without holding any D3D11 pointer.
    // ----------------------------------------------------------------------
    void SetFontTexture(MarniHandle tex, int width, int height);
    MarniHandle FontTexture() const;
    int  FontTextureWidth()  const;
    int  FontTextureHeight() const;

    // PImpl-style internals live in the .cpp; this class only exposes the
    // stable handle-based surface. All D3D11 state pointers are hidden inside
    // the impl to guarantee the public header stays D3D11-free.
    struct Impl;
    Impl* m_pImpl;
};

// Global accessor for the active backend. Returns NULL when uninitialised.
MarniDX* Marni_DX();

// Allocates and assigns the global MarniDX singleton (called by the
// CMarniDirect3D constructor). Returns the new instance or NULL on failure.
MarniDX* MarniDX_Create();

// Destroys and clears the global MarniDX singleton (called by CMarniDirect3D
// destructor / CleanupVideoConfigAndSaveAllSettings).
void MarniDX_DestroyGlobal();
