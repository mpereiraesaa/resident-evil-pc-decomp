// MarniDX.cpp - D3D11 backend implementation for the Marni System shim.
//
// This file is the ONLY translation unit in the project that owns D3D11,
// DXGI, and the HLSL/D3DCompiler pipeline. Everything exposed to the game
// layer goes through the MarniDX class declared in MarniDX.h, using opaque
// MarniHandle texture handles. No <d3d11.h>-derived type is visible outside
// this file (verified: none of the game-layer headers include d3d11.h).
//
// The body is a faithful re-home of the pipeline that used to live mixed into
// MarniSystem.cpp / MarniBits.cpp / CharacterSelectionScreen.cpp, with the
// raw COM pointers moved into a single private Impl. Behaviour is unchanged
// from the previous working build — just re-encapsulated.
#include "MarniDX.h"
#include "ModernLightingShader.h"
#include "ModernCharacterShader.h"
#include "ModernLightingBytecode.h"
#include "ModernPostShader.h"
#include "ModernFogShader.h"
#include "ModernProjectedShader.h"
#include "MarniMips.h"
#include "../DebugPrint.h"

#include <new>
#include <d3d11.h>
#include <dxgi.h>
#include <d3dcompiler.h>
#include <cstdio>
#include <cstring>
#include <cstdlib>
#include "../game/Profile.h"
#include <cmath>
#include <string>
#include <vector>
#include <climits>
#include "../game/Types.h"
#include "../third_party/smaa/AreaTex.h"
#include "../third_party/smaa/SearchTex.h"

// config.ini [Display] VSync (Globals.cpp). Declared locally rather than
// pulling all of Globals.h into the Marni layer.
extern BOOL g_bVSync;
bool QaMode_Turbo(void);   // QaMode.cpp
extern bool g_bSmaa;
extern bool g_bFrameInterpolation;

#pragma comment(lib, "d3d11.lib")
#pragma comment(lib, "dxgi.lib")
#pragma comment(lib, "d3dcompiler.lib")
#pragma comment(lib, "dxguid.lib")

// Forward-declare the game-layer structs we only pass by opaque pointer.
struct DisplayModeInfo;
struct D3DRendererInfo;

// ============================================================================
// Shader sources (compiled at runtime via D3DCompile).
// ============================================================================
// UV and linear depth share one float3 varying. Runtime Wine and cached
// native shaders otherwise assign a separate scalar depth to different slots.
static const char* g_QuadVS_Source = R"(
cbuffer SpriteCB : register(b0) { row_major float4x4 g_MVP; };
struct VS_INPUT  { float2 pos:POSITION; float2 tex:TEXCOORD0; float4 col:COLOR0; };
struct VS_OUTPUT { float4 pos:SV_Position; float3 texDepth:TEXCOORD0; float4 col:COLOR0; };
VS_OUTPUT main(VS_INPUT input)
{
    VS_OUTPUT o;
    o.pos = mul(float4(input.pos.x, input.pos.y, 0.0f, 1.0f), g_MVP);
    o.texDepth = float3(input.tex, 0.0f);
    o.col = input.col;
    return o;
}
)";

// 3D model VS: same screen-space ortho for x/y, but the vertex carries a
// pre-normalised [0,1] linear depth. NDC z provides clip coordinates; the
// pixel shader writes the perspective-correct depth used by the depth buffer. The original leaned on a real Z-buffer for this
// ("MarniSystem Direct3D::MD3DCreateZBuffer"); a per-triangle painter sort
// cannot, and made faces pop in and out as a model turned.
//
// pos.w carries the vertex's VIEW-SPACE Z. The caller already did the divide
// when it projected to screen space, so emitting SV_Position with w = 1 made
// the rasteriser interpolate UV and colour LINEARLY IN SCREEN SPACE - affine
// mapping, i.e. the PS1 texture swim. Pre-multiplying x/y/z by w and handing
// the rasteriser that w restores the same screen position after the perspective
// divide while making every interpolator perspective-correct. It shows up
// worst on big polygons close to the camera at an oblique angle - the door
// panel in the room-transition animation.
static const char* g_Model3DVS_Source = R"(
cbuffer SpriteCB : register(b0) { row_major float4x4 g_MVP; };
struct VS_INPUT  { float4 pos:POSITION; float2 tex:TEXCOORD0; float4 col:COLOR0; };
struct VS_OUTPUT { float4 pos:SV_Position; float3 texDepth:TEXCOORD0; float4 col:COLOR0; };
VS_OUTPUT main(VS_INPUT input)
{
    VS_OUTPUT o;
    float4 p = mul(float4(input.pos.x, input.pos.y, 0.0f, 1.0f), g_MVP);
    float w = max(input.pos.w, 1e-4f);
    o.pos = float4(p.x * w, p.y * w, input.pos.z * w, w);
    o.texDepth = float3(input.tex, input.pos.z);
    o.col = input.col;
    return o;
}
)";

// Callers supply LINEAR view-depth. Hardware SV_Position.z interpolation is
// affine in screen space, so it cannot interpolate that depth across an oblique
// polygon. Carry it as a perspective-correct varying and write pixel depth.
// This keeps models, room meshes and shadows on their shared linear ramp.
static const char* g_QuadPS_Source = R"(
Texture2D    g_Texture : register(t0);
SamplerState g_Sampler  : register(s0);
struct PS_INPUT { float4 pos:SV_Position; float3 texDepth:TEXCOORD0; float4 col:COLOR0; };
struct PS_OUTPUT { float4 color:SV_Target; float depth:SV_Depth; };
PS_OUTPUT main(PS_INPUT i)
{
    PS_OUTPUT o;
    o.color = g_Texture.Sample(g_Sampler, i.texDepth.xy) * i.col;
    o.depth = i.texDepth.z;
    return o;
}
)";

// Static room mesh (DrawMesh). The VS reproduces Room3D's pinhole projection
// in clip space: x/y are the presentation-mapped screen position times view
// Z, w is view Z, and z = viewZ - nearZ so the hardware clipper cuts the
// near plane (z >= 0) exactly where the CPU path clipped in room space.
// Depth stays the shared linear ramp, written per pixel. Wine's compiler
// rejects discard and flow-control attributes, so the modes select with
// step()/lerp() and the framed background fades with alpha.
static const char* g_MeshCB_Source = R"(
cbuffer MeshView : register(b0) {
    row_major float4x4 g_MVP;
    float4 g_From; float4 g_Right; float4 g_Down; float4 g_Forward;
    float4 g_Proj;     // focal, scaleX, scaleY, nearZ
    float4 g_Center;   // centerX, centerY, depthScale, depthOffset
};
cbuffer MeshDraw : register(b1) { float4 g_Draw; float4 g_Surface; };   // shading, uvSet, shade, -
struct MESH_OUT { float4 pos:SV_Position; float2 tex:TEXCOORD0; float4 col:COLOR0; float3 view:TEXCOORD1; float density:TEXCOORD2; float3 world:TEXCOORD4; float4 normalAO:TEXCOORD5; float emission:TEXCOORD6; };
)";

static const char* g_MeshVS_Source = R"(
struct VS_INPUT { float3 pos:POSITION; float2 uv:TEXCOORD0; float2 tile:TEXCOORD1; float2 grain:TEXCOORD2; float4 col:COLOR0; float3 normal:NORMAL; float ao:TEXCOORD4; float emission:TEXCOORD5; float density:TEXCOORD3; };
MESH_OUT main(VS_INPUT i)
{
    MESH_OUT o;
    // Wind: gusts travel over the room, a slow sway and a quick flutter in them.
    // Only leaf cards (metallic < 0) carry a reach in their tile coordinates.
    float3 at = i.pos;
    float t = g_Surface.w, reach = i.tile.x * step(g_Surface.y, -.5f);
    float phase = dot(at, float3(.0011f, .0007f, .0013f));
    float gust = .5f + .3f * sin(t * .43f - at.x * .00016f - at.z * .00011f) + .2f * sin(t * .97f - at.x * .00031f);
    float sway = sin(t * 1.35f + phase) + .35f * sin(t * 3.1f + phase * 2.7f);
    float flutter = .16f * sin(t * 7.3f + dot(at, float3(.011f, .017f, .009f)));
    at += reach * gust * float3(.8f * sway + flutter + .5f, .22f * sin(t * 1.9f + phase * 1.6f) + flutter, .5f * sway - flutter);
    float3 d = at - g_From.xyz;
    float vx = dot(d, g_Right.xyz);
    float vy = dot(d, g_Down.xyz);
    float vz = dot(d, g_Forward.xyz);
    float sx = g_Center.x * vz + vx * g_Proj.x * g_Proj.y;
    float sy = g_Center.y * vz + vy * g_Proj.x * g_Proj.z;
    float4 p = mul(float4(sx, sy, 0.0f, vz), g_MVP);
    o.pos = float4(p.x, p.y, vz - g_Proj.w, vz);
    float w0 = saturate(1.0f - g_Draw.y);
    float w2 = saturate(g_Draw.y - 1.0f);
    float2 uv = i.uv * w0 + i.tile * (1.0f - w0 - w2) + i.grain * w2;
    o.tex = float2(uv.x, 1.0f - uv.y);
    o.col = i.col;
    o.view = float3(vx * g_Proj.x, vy * g_Proj.x, vz);
    o.density = i.density;
    o.world = at; o.normalAO=float4(i.normal,i.ao); o.emission=i.emission;
    return o;
}
)";

static const char* g_MeshPS_Source = R"(
Texture2D<float> g_RoomOcclusion : register(t2);
F3 mlBump(F3 p,F3 n,float height){
 F3 dx=ddx(p),dy=ddy(p);F3 r1=cross(dy,n),r2=cross(n,dx);float det=dot(dx,r1);
 F3 grad=(ddx(height)*r1+ddy(height)*r2)*(det<0.0?-1.0:1.0)/max(abs(det),.001);
 return normalize(n-grad);
}
Texture2D    g_Texture : register(t0);
SamplerState g_Sampler : register(s0);
struct PS_OUTPUT { float4 color:SV_Target; float depth:SV_Depth; };
PS_OUTPUT main(MESH_OUT i)
{
    PS_OUTPUT o;
    o.depth = saturate(i.view.z * g_Center.z + g_Center.w);
    float leaf = step(g_Surface.y, -.5f);              // a cut-out leaf card
    float cover = g_Texture.Sample(g_Sampler, i.tex).a * saturate((i.view.z - 250.0f) / 500.0f);   // none against the lens
    float edge = saturate((cover - .5f) / max(fwidth(cover), .001f) + .5f);
    o.depth = lerp(o.depth, 1.0f, leaf * step(cover, .5f));
    if(g_Draw.w>.5){o.color=float4(o.depth,0,0,1);return o;}
    float mode = g_Draw.x;
    float vz = max(i.view.z, 1.0f);
    float2 frame = i.view.xy / vz;                     // 320x240 frame px from its centre
    float screen = step(1.5f, mode) * step(mode, 3.5f);
    float2 uv = lerp(i.tex, float2((frame.x + 160.0f) / 320.0f, (frame.y + 120.0f) / 240.0f), screen);
    float4 texel = g_Texture.Sample(g_Sampler, uv);
    float3 rgb = lerp(i.col.rgb, float3(1.0f, 1.0f, 1.0f), step(0.5f, mode));
    rgb *= lerp(g_Draw.z, 1.0f, step(1.5f, mode));
    float feather = saturate((160.0f - abs(frame.x)) / 12.0f);
    float alpha = lerp(i.col.a, feather, step(2.5f, mode));
    float s = saturate((g_Proj.x * g_Proj.z / vz / max(i.density, 1e-4f) - 1.5f) / 3.0f) * 0.3f;
    float4 tint = lerp(float4(rgb, alpha), float4(2.0f * s, 2.0f * s, 2.0f * s, s), step(3.5f, mode));
    o.color = texel * tint;
    o.color.a = lerp(o.color.a, edge * step(.5f, cover), leaf);
    bool lit=mlEnv.x>.5 && mode<1.5;
    float3 normal=float3(0,1,0),receiver=normal;
    if(lit){
        float height=dot(texel.rgb,float3(.2126,.7152,.0722))*g_Surface.z*25.0;
        normal=normalize(mlBump(i.world,normalize(i.normalAO.xyz),height));
        receiver=mlReceiverNormal(i.world,normal);
    }
    // Derivatives above run across the whole quad, including helper lanes.
    // Keep the original depth output/test even for hidden fragments. The
    // tolerance exceeds D24 rounding; only their expensive lighting is skipped.
    if(g_Draw.w<-.5 && o.depth>g_RoomOcclusion.Load(int3(i.pos.xy,0))+.0000004){o.color=0;return o;}
    // Authored camera dimming also applies after modern lighting replaces tint.
    if(lit){
        float3 albedo=texel.rgb*i.col.rgb;float rough=g_Surface.x,metal=g_Surface.y,gloss=0;
        [branch] if(leaf<.5 && g_Surface.w>=1.0 && g_Surface.w<5.0)mlWear(albedo,normal,rough,metal,gloss,i.world,receiver,i.normalAO.w,g_Surface.w);
        o.color.rgb=mlShadeSurfacePrepared(albedo,i.world,normal,i.normalAO.w,i.emission,g_From.xyz,0,rough,metal,gloss,receiver)*g_Draw.z;
        [branch] if(g_Surface.w>=5.0)o.color.rgb+=mlSoftFill(albedo,i.world,normal,g_From.xyz)*g_Draw.z;   // statues
    }
    if(lit && g_Surface.x>1.5)o.color.a=.985;   // see mfOcclusion's caller
    return o;
}
)";

// ============================================================================
// Internal types (file-local, never exported)
// ============================================================================
struct QuadVertex {
    float x, y;         // screen position
    float u, v;         // texture coords
    float r, g, b, a;   // tint color 0..1
};

// Depth-buffered variant used by the TMD model path.
struct Model3DVertex {
    float x, y, z;      // screen position + normalised [0,1] depth
    float w;            // view-space Z; the VS uses it to restore perspective-
                        // correct interpolation of u/v and the vertex colour
    float u, v;
    float r, g, b, a;
};

struct SpriteConstantBuffer {
    float mvp[4][4];
};

// Handle-table slot: maps a public MarniHandle (1-based index) to its D3D11
// objects. Slot 0 is reserved for MARNI_NULL_HANDLE.
struct TexSlot {
    ID3D11Texture2D*        tex;
    ID3D11ShaderResourceView* srv;
    int                     width;
    int                     height;
    bool                    smooth;   // MarkSmooth
};

#define MARNI_MAX_TEXTURES 2048

// ============================================================================
// MarniDX::Impl - all D3D11 ownership lives here.
// ============================================================================
// Port-only diagnostic. Timestamp queries are polled without flushing or waiting;
// a busy ring drops a measurement rather than stalling the game. Disabled by default.
struct ModernGpuProfile {
    enum { Count = 10, Ring = 8 };
    struct Slot {
        ID3D11Query* disjoint = nullptr;
        ID3D11Query* stamp[Count] = {};
        unsigned mask = 0;
        bool pending = false;
    } slots[Ring];
    int active = -1, samples = 0;
    bool tried = false, ready = false;
    double sums[Count] = {}, peaks[Count] = {};

    void release() {
        for (auto& slot : slots) {
            if (slot.disjoint) slot.disjoint->Release();
            for (auto* query : slot.stamp) if (query) query->Release();
            slot = Slot();
        }
        active = -1; tried = ready = false; samples = 0;
        for (int i = 0; i < Count; ++i) sums[i] = peaks[i] = 0;
    }
    void poll(ID3D11DeviceContext* context) {
        for (auto& slot : slots) {
            if (!slot.pending) continue;
            D3D11_QUERY_DATA_TIMESTAMP_DISJOINT clock = {};
            HRESULT result = context->GetData(slot.disjoint, &clock, sizeof(clock), D3D11_ASYNC_GETDATA_DONOTFLUSH);
            if (result == S_FALSE) continue;
            if (FAILED(result) || clock.Disjoint || !clock.Frequency) { slot.pending = false; continue; }
            UINT64 ticks[Count] = {};
            bool available = true;
            for (int i = 0; i < Count; ++i) {
                if (!(slot.mask & (1u << i))) continue;
                result = context->GetData(slot.stamp[i], &ticks[i], sizeof(ticks[i]), D3D11_ASYNC_GETDATA_DONOTFLUSH);
                if (result != S_OK) { available = false; break; }
            }
            if (!available) continue;
            slot.pending = false;
            for (int i = 1; i < Count; ++i) if (!(slot.mask & (1u << i))) ticks[i] = ticks[i - 1];
            bool ordered = true;
            for (int i = 1; i < Count; ++i) if (ticks[i] < ticks[i - 1]) ordered = false;
            if (!ordered) continue;
            for (int i = 0; i < Count; ++i) {
                double ms = (double)(ticks[i ? i : Count - 1] - ticks[i ? i - 1 : 0]) * 1000.0 / (double)clock.Frequency;
                sums[i] += ms; if (ms > peaks[i]) peaks[i] = ms;
            }
            if (++samples == 60) {
                dbg_printf("[gpu-profile] samples=%d total %.3f max %.3f ms; setup %.3f prepass %.3f room %.3f models %.3f fog-low %.3f fog-composite %.3f tone %.3f ui %.3f smaa %.3f\n",
                    samples, sums[0]/samples, peaks[0], sums[1]/samples, sums[2]/samples,
                    sums[3]/samples, sums[4]/samples, sums[5]/samples, sums[6]/samples,
                    sums[7]/samples, sums[8]/samples, sums[9]/samples);
                samples = 0;
                for (int i = 0; i < Count; ++i) sums[i] = peaks[i] = 0;
            }
        }
    }
    void begin(ID3D11Device* device, ID3D11DeviceContext* context) {
        static const bool enabled = [](){ const char* v = std::getenv("RE1_GPU_PROFILE"); return v && v[0] == '1'; }();
        if (!enabled || active >= 0) return;
        if (!tried) {
            tried = true; ready = true;
            for (auto& slot : slots) {
                D3D11_QUERY_DESC desc = {D3D11_QUERY_TIMESTAMP_DISJOINT, 0};
                if (FAILED(device->CreateQuery(&desc, &slot.disjoint))) { ready = false; break; }
                desc.Query = D3D11_QUERY_TIMESTAMP;
                for (auto& query : slot.stamp) if (FAILED(device->CreateQuery(&desc, &query))) { ready = false; break; }
                if (!ready) break;
            }
            dbg_printf("[gpu-profile] asynchronous D3D11 timestamp ring %s\n", ready ? "ready" : "unavailable");
        }
        if (!ready) return;
        poll(context);
        for (int i = 0; i < Ring; ++i) if (!slots[i].pending) {
            active = i; slots[i].mask = 0;
            context->Begin(slots[i].disjoint); mark(context, 0); break;
        }
    }
    void mark(ID3D11DeviceContext* context, int index, bool first = false) {
        if (active < 0) return;
        auto& slot = slots[active];
        if (first && (slot.mask & (1u << index))) return;
        context->End(slot.stamp[index]); slot.mask |= 1u << index;
    }
    void end(ID3D11DeviceContext* context) {
        if (active < 0) return;
        context->End(slots[active].disjoint); slots[active].pending = true; active = -1;
    }
};

struct MarniDX::Impl {
    ModernGpuProfile gpuProfile;
    // core device
    ID3D11Device*           device    = nullptr;
    ID3D11DeviceContext*    context   = nullptr;
    IDXGISwapChain*          swapChain = nullptr;
    HWND                     hWnd      = nullptr;

    // render target
    ID3D11RenderTargetView*  rtv       = nullptr;
    ID3D11Texture2D*         depthStencil    = nullptr;
    ID3D11DepthStencilView*   depthStencilView = nullptr;

    // Optional SMAA 1x post-process chain. Scene color is rendered offscreen;
    // edge and blend weights are intermediate single-channel render targets.
    ID3D11Texture2D*         smaaScene = nullptr;
    ID3D11RenderTargetView*  smaaSceneRTV = nullptr;
    ID3D11ShaderResourceView* smaaSceneSRV = nullptr;
    ID3D11Texture2D*         smaaEdges = nullptr;
    ID3D11RenderTargetView*  smaaEdgesRTV = nullptr;
    ID3D11ShaderResourceView* smaaEdgesSRV = nullptr;
    ID3D11Texture2D*         smaaWeights = nullptr;
    ID3D11RenderTargetView*  smaaWeightsRTV = nullptr;
    ID3D11ShaderResourceView* smaaWeightsSRV = nullptr;
    ID3D11ShaderResourceView* smaaAreaSRV = nullptr;
    ID3D11ShaderResourceView* smaaSearchSRV = nullptr;
    ID3D11VertexShader*       smaaVS = nullptr;
    ID3D11PixelShader*        smaaEdgePS = nullptr;
    ID3D11PixelShader*        smaaWeightPS = nullptr;
    ID3D11PixelShader*        smaaBlendPS = nullptr;
    ID3D11Buffer*             smaaCB = nullptr;
    bool                      smaaEnabled = false;

    ID3D11Texture2D*          frameCurrent = nullptr;
    ID3D11ShaderResourceView* frameCurrentSRV = nullptr;
    bool                       frameInterpolation = false;

    // pipeline state
    ID3D11RasterizerState*   rasterScissor = nullptr;
    ID3D11BlendState*        blendAlpha    = nullptr;
    ID3D11BlendState*        blendGhost    = nullptr;   // by the constant factor
    ID3D11BlendState*        blendNone     = nullptr;   // depth only
    ID3D11BlendState*        blendAdd      = nullptr;
    ID3D11BlendState*        blendDetail   = nullptr;
    ID3D11BlendState*        blendDisabled = nullptr;
    ID3D11SamplerState*      sampLinear    = nullptr;
    ID3D11SamplerState*      sampPoint     = nullptr;
    ID3D11SamplerState*      sampPointBase = nullptr;   // level zero only
    ID3D11SamplerState*      sampLinearWrap = nullptr;   // tiled Room3D surfaces (anisotropic)
    ID3D11SamplerState*      sampLinearAniso = nullptr;  // Room3D pictures (anisotropic, clamped)
    ID3D11DepthStencilState* depthDisabled = nullptr;
    ID3D11DepthStencilState* depthEnabled  = nullptr;
    // Test-only depth (write off) for the translucent ground-shadow / blood
    // pool quads: the original rendered them as world-space viewport quads
    // against the same Z-buffer as the TMD objects, so a character in front
    // clipped them no matter where the ordering table put the primitive.
    ID3D11DepthStencilState* depthTestNoWrite = nullptr;

    // shaders / buffers
    ID3D11VertexShader*      quadVS        = nullptr;
    ID3D11PixelShader*       quadPS        = nullptr;
    ID3D11InputLayout*       quadLayout    = nullptr;
    ID3D11Buffer*            quadVB        = nullptr;
    ID3D11Buffer*            spriteCB      = nullptr;

    // depth-buffered 3D model pipeline (shares quadPS and spriteCB)
    ID3D11VertexShader*      model3DVS     = nullptr;
    ID3D11InputLayout*       model3DLayout = nullptr;
    ID3D11Buffer*            model3DVB     = nullptr;

    // Dense rigid-joint models: immutable raw vertices/indices, GPU lighting.
    struct ModelMesh {
        int handle;
        ID3D11Buffer* vertices;
        ID3D11Buffer* indices;
        unsigned int count;
    };
    std::vector<ModelMesh> models;
    std::vector<ModelMesh> skinMeshes;
    ID3D11VertexShader* skinVS = nullptr;
    ID3D11PixelShader* skinPS = nullptr;
    ID3D11InputLayout* skinLayout = nullptr;
    ID3D11Buffer* skinCB = nullptr;
    bool skinTried = false;
    ID3D11VertexShader* denseVS = nullptr;
    ID3D11PixelShader* modernModelPS = nullptr;
    ID3D11PixelShader* modernProjectedPS = nullptr;
    ID3D11InputLayout* denseLayout = nullptr;
    ID3D11Buffer* denseCB = nullptr;
    bool denseTried = false;

    // static room meshes (DrawMesh)
    ID3D11VertexShader*      meshVS        = nullptr;
    ID3D11PixelShader*       meshPS        = nullptr;
    ID3D11InputLayout*       meshLayout    = nullptr;
    ID3D11Buffer*            meshViewCB    = nullptr;
    ID3D11Buffer*            meshDrawCB    = nullptr;
    ID3D11Buffer* modernCB = nullptr;
    ModernLight::Frame modernFrame;
    MarniHandle modernShadows = 0;
    ID3D11Texture2D* modernScene=nullptr;
    ID3D11RenderTargetView* modernRT=nullptr;
    ID3D11ShaderResourceView* modernSRV=nullptr;
    ID3D11VertexShader* modernPostVS=nullptr;
    ID3D11PixelShader* modernPostPS=nullptr;
    ID3D11Buffer* modernPostCB=nullptr;
    DWORD modernW=0,modernH=0;
    bool modernWorld=false;
    // Optional opaque-room visibility snapshot; original world depth is untouched.
    ID3D11Texture2D *roomOcclusion=nullptr,*roomOcclusionDepth=nullptr;
    ID3D11RenderTargetView* roomOcclusionRT=nullptr;
    ID3D11ShaderResourceView* roomOcclusionSRV=nullptr;
    ID3D11DepthStencilView* roomOcclusionDSV=nullptr;
    int roomOcclusionW=0,roomOcclusionH=0;
    bool roomOcclusionReported=false;
    ID3D11Texture2D *fogDepth=nullptr,*fogColor=nullptr,*fogCompositeColor=nullptr;
    ID3D11DepthStencilView* fogDepthDSV=nullptr;
    ID3D11ShaderResourceView *fogDepthSRV=nullptr,*fogSRV=nullptr,*fogCompositeSRV=nullptr;
    ID3D11RenderTargetView *fogRT=nullptr,*fogCompositeRT=nullptr;
    ID3D11PixelShader *fogPS=nullptr,*fogCompositePS=nullptr;
    DWORD fogW=0,fogH=0;
    bool fogTried=false,fogReady=false,fogReported=false;
    ID3D11RasterizerState*   rasterCullBack = nullptr;
    ID3D11Buffer*            meshBuffers[64] = {};   // id - 1

    // fallback white 1x1 texture + SRV (handle index 1 reserved)
    ID3D11Texture2D*         whiteTex      = nullptr;
    ID3D11ShaderResourceView* whiteSRV    = nullptr;

    // back buffer dimensions (clamped to >= 320x240)
    DWORD                    width         = 0;
    DWORD                    height        = 0;
    BOOL                     ready         = FALSE;
    MarniPresentationMode    presentation  = MARNI_PRESENT_STRETCH;
    float                    verticalPan   = 0.0f;

    // texture handle table (index 0 reserved = NULL)
    TexSlot                  slots[MARNI_MAX_TEXTURES];

    // font cache (handle/dims only — D3D11 pointer stays in slots[])
    MarniHandle              fontHandle    = MARNI_NULL_HANDLE;
    int                      fontW         = 0;
    int                      fontH         = 0;

    //--- helpers ---------------------------------------------------------
    void ReleaseSlot(int idx);
    int  AllocSlot(ID3D11Texture2D* t, ID3D11ShaderResourceView* s,
                   int w, int h);
    void ReleaseAllState();
    void ReleaseAllTextures();
    void ReleaseSmaa();
    BOOL CreateSmaa();
    BOOL ResizeSmaa();
    void RenderSmaa();
    void ReleaseFrameInterpolation();
    BOOL CreateFrameInterpolation();
    BOOL ResizeFrameInterpolation();
};

// ----------------------------------------------------------------------------
// Global singleton
// ----------------------------------------------------------------------------
static MarniDX* g_pDX = nullptr;

MarniDX* Marni_DX() { return g_pDX; }

MarniDX* MarniDX_Create()
{
    if (g_pDX) return g_pDX;
    g_pDX = new (std::nothrow) MarniDX();
    return g_pDX;
}

void MarniDX_DestroyGlobal()
{
    if (g_pDX) {
        g_pDX->Destroy();
        delete g_pDX;
        g_pDX = nullptr;
    }
}

MarniDX::MarniDX()  : m_pImpl(new MarniDX::Impl()) {}
MarniDX::~MarniDX() { delete m_pImpl; m_pImpl = nullptr; }

// ============================================================================
// Local helpers (file-local, all D3D11 stays in this TU)
// ============================================================================
static void BuildOrthoMatrix(float* m, float left, float right,
                             float bottom, float top)
{
    for (int i = 0; i < 16; i++) m[i] = 0.0f;
    m[0]  = 2.0f / (right - left);
    m[5]  = 2.0f / (top - bottom);
    m[10] = 1.0f;
    m[12] = (left + right) / (left - right);
    m[13] = (top + bottom) / (bottom - top);
    m[15] = 1.0f;
}

static D3D11_RECT BuildPresentationScissor(MarniDX::Impl* p)
{
    D3D11_RECT rect = { 0, 0,
        (LONG)(p && p->width ? p->width : 640),
        (LONG)(p && p->height ? p->height : 480) };
    if (!p || !p->width || !p->height ||
        p->presentation == MARNI_PRESENT_STRETCH ||
        p->presentation == MARNI_PRESENT_WIDE_4_3)
        return rect;

    const float outputW = (float)p->width;
    const float outputH = (float)p->height;
    float aspect = outputW / outputH;
    if (aspect < (4.0f / 3.0f)) aspect = 4.0f / 3.0f;
    if (aspect > (16.0f / 9.0f)) aspect = 16.0f / 9.0f;

    float viewportW = outputW;
    float viewportH = viewportW / aspect;
    if (viewportH > outputH) {
        viewportH = outputH;
        viewportW = viewportH * aspect;
    }
    const float viewportX = (outputW - viewportW) * 0.5f;
    const float viewportY = (outputH - viewportH) * 0.5f;
    float x = viewportX, y = viewportY, w = viewportW, h = viewportH;

    if (p->presentation == MARNI_PRESENT_FIT_4_3) {
        w = viewportW;
        h = w * (3.0f / 4.0f);
        if (h > viewportH) {
            h = viewportH;
            w = h * (4.0f / 3.0f);
        }
        x = viewportX + (viewportW - w) * 0.5f;
        y = viewportY + (viewportH - h) * 0.5f;
    }

    rect.left   = (LONG)floorf(x);
    rect.top    = (LONG)floorf(y);
    rect.right  = (LONG)ceilf(x + w);
    rect.bottom = (LONG)ceilf(y + h);
    return rect;
}

static void BuildPresentationMatrix(float* m, MarniDX::Impl* p)
{
    if (!p || p->width == 0 || p->height == 0 ||
        p->presentation == MARNI_PRESENT_STRETCH) {
        const float width = p && p->width ? (float)p->width : 640.0f;
        const float height = p && p->height ? (float)p->height : 480.0f;
        BuildOrthoMatrix(m, 0.0f, width, height, 0.0f);
        return;
    }

    const float outputW = (float)p->width;
    const float outputH = (float)p->height;
    float aspect = outputW / outputH;
    if (aspect < (4.0f / 3.0f)) aspect = 4.0f / 3.0f;
    if (aspect > (16.0f / 9.0f)) aspect = 16.0f / 9.0f;

    float viewportW = outputW;
    float viewportH = viewportW / aspect;
    if (viewportH > outputH) {
        viewportH = outputH;
        viewportW = viewportH * aspect;
    }
    const float viewportX = (outputW - viewportW) * 0.5f;
    const float viewportY = (outputH - viewportH) * 0.5f;

    float scaleX, scaleY, offsetX, offsetY;
    if (p->presentation == MARNI_PRESENT_CROP_16_9) {
        const float uniformScale = viewportW / 320.0f;
        const float visibleHeight = fminf(240.0f, 320.0f * viewportH / viewportW);
        const float maxPan = 240.0f - visibleHeight;
        float pan = p->verticalPan;
        if (pan < 0.0f) pan = 0.0f;
        if (pan > maxPan) pan = maxPan;
        scaleX = viewportW / outputW;
        scaleY = uniformScale * 240.0f / outputH;
        offsetX = viewportX;
        offsetY = viewportY - pan * uniformScale;
    } else {
        float imageW = viewportW;
        float imageH = imageW * (3.0f / 4.0f);
        if (imageH > viewportH) {
            imageH = viewportH;
            imageW = imageH * (4.0f / 3.0f);
        }
        scaleX = imageW / outputW;
        scaleY = imageH / outputH;
        offsetX = viewportX + (viewportW - imageW) * 0.5f;
        offsetY = viewportY + (viewportH - imageH) * 0.5f;
    }

    for (int i = 0; i < 16; ++i) m[i] = 0.0f;
    m[0] = 2.0f * scaleX / outputW;
    m[5] = -2.0f * scaleY / outputH;
    m[10] = 1.0f;
    m[12] = 2.0f * offsetX / outputW - 1.0f;
    m[13] = 1.0f - 2.0f * offsetY / outputH;
    m[15] = 1.0f;
}

static bool CompileShaders(ID3D11Device* dev,
                           ID3D11VertexShader** outVS,
                           ID3D11PixelShader**  outPS,
                           ID3D11InputLayout**  outLayout)
{
    ID3DBlob* vsBlob = nullptr;
    ID3DBlob* psBlob = nullptr;
    ID3DBlob* errBlob = nullptr;

    HRESULT hr = D3DCompile(g_QuadVS_Source, strlen(g_QuadVS_Source),
        "QuadVS", nullptr, nullptr, "main", "vs_4_0",
        D3DCOMPILE_ENABLE_STRICTNESS, 0, &vsBlob, &errBlob);
    if (FAILED(hr)) {
        if (errBlob) { OutputDebugStringA("[MarniDX] VS compile: ");
            OutputDebugStringA((char*)errBlob->GetBufferPointer());
            OutputDebugStringA("\n"); errBlob->Release(); }
        return false;
    }

    hr = D3DCompile(g_QuadPS_Source, strlen(g_QuadPS_Source),
        "QuadPS", nullptr, nullptr, "main", "ps_4_0",
        D3DCOMPILE_ENABLE_STRICTNESS, 0, &psBlob, &errBlob);
    if (FAILED(hr)) {
        if (errBlob) { OutputDebugStringA("[MarniDX] PS compile: ");
            OutputDebugStringA((char*)errBlob->GetBufferPointer());
            OutputDebugStringA("\n"); errBlob->Release(); }
        vsBlob->Release();
        return false;
    }

    hr = dev->CreateVertexShader(vsBlob->GetBufferPointer(),
        vsBlob->GetBufferSize(), nullptr, outVS);
    if (FAILED(hr)) { vsBlob->Release(); psBlob->Release(); return false; }

    hr = dev->CreatePixelShader(psBlob->GetBufferPointer(),
        psBlob->GetBufferSize(), nullptr, outPS);
    if (FAILED(hr)) { vsBlob->Release(); psBlob->Release(); return false; }

    D3D11_INPUT_ELEMENT_DESC layout[] = {
        { "POSITION", 0, DXGI_FORMAT_R32G32_FLOAT,       0, 0,  D3D11_INPUT_PER_VERTEX_DATA, 0 },
        { "TEXCOORD", 0, DXGI_FORMAT_R32G32_FLOAT,       0, 8,  D3D11_INPUT_PER_VERTEX_DATA, 0 },
        { "COLOR",    0, DXGI_FORMAT_R32G32B32A32_FLOAT, 0, 16, D3D11_INPUT_PER_VERTEX_DATA, 0 },
    };
    hr = dev->CreateInputLayout(layout, 3, vsBlob->GetBufferPointer(),
        vsBlob->GetBufferSize(), outLayout);
    vsBlob->Release(); psBlob->Release();
    return SUCCEEDED(hr);
}

// Compile the depth-buffered model VS + its input layout. Reuses the quad PS,
// whose PS_INPUT signature is identical.
static bool CompileModel3DShader(ID3D11Device* dev,
                                 ID3D11VertexShader** outVS,
                                 ID3D11InputLayout**  outLayout)
{
    ID3DBlob* vsBlob = nullptr;
    ID3DBlob* errBlob = nullptr;

    HRESULT hr = D3DCompile(g_Model3DVS_Source, strlen(g_Model3DVS_Source),
        "Model3DVS", nullptr, nullptr, "main", "vs_4_0",
        D3DCOMPILE_ENABLE_STRICTNESS, 0, &vsBlob, &errBlob);
    if (FAILED(hr)) {
        if (errBlob) { OutputDebugStringA("[MarniDX] model VS compile: ");
            OutputDebugStringA((char*)errBlob->GetBufferPointer());
            OutputDebugStringA("\n"); errBlob->Release(); }
        return false;
    }

    hr = dev->CreateVertexShader(vsBlob->GetBufferPointer(),
        vsBlob->GetBufferSize(), nullptr, outVS);
    if (FAILED(hr)) { vsBlob->Release(); return false; }

    D3D11_INPUT_ELEMENT_DESC layout[] = {
        { "POSITION", 0, DXGI_FORMAT_R32G32B32A32_FLOAT, 0, 0,  D3D11_INPUT_PER_VERTEX_DATA, 0 },
        { "TEXCOORD", 0, DXGI_FORMAT_R32G32_FLOAT,       0, 16, D3D11_INPUT_PER_VERTEX_DATA, 0 },
        { "COLOR",    0, DXGI_FORMAT_R32G32B32A32_FLOAT, 0, 24, D3D11_INPUT_PER_VERTEX_DATA, 0 },
    };
    hr = dev->CreateInputLayout(layout, 3, vsBlob->GetBufferPointer(),
        vsBlob->GetBufferSize(), outLayout);
    vsBlob->Release();
    return SUCCEEDED(hr);
}

// The static-mesh pipeline is optional: when it fails to build, DrawMesh
// reports false and Room3D keeps projecting on the CPU.
// Wine's bundled compiler lacks modern HLSL flow control. The checked-in DXBC
// is compiled from these same sources, so this fallback preserves the new renderer.
static HRESULT CachedModernShader(const unsigned char* data,size_t size,ID3DBlob** blob) {
    HRESULT hr=D3DCreateBlob(size,blob);if(SUCCEEDED(hr))memcpy((*blob)->GetBufferPointer(),data,size);return hr;
}
static bool CompileMeshShaders(MarniDX::Impl* p)
{
    const std::string vsSource = std::string(g_MeshCB_Source) + g_MeshVS_Source;
    const std::string psSource = std::string(g_MeshCB_Source) + ModernLightingShader(false) + g_MeshPS_Source;
    ID3DBlob* vsBlob = nullptr;
    ID3DBlob* psBlob = nullptr;
    ID3DBlob* errBlob = nullptr;
    HRESULT hr = D3DCompile(vsSource.data(), vsSource.size(), "MeshVS", nullptr, nullptr,
                            "main", "vs_4_0", D3DCOMPILE_ENABLE_STRICTNESS, 0, &vsBlob, &errBlob);
    if (SUCCEEDED(hr))
        hr = D3DCompile(psSource.data(), psSource.size(), "MeshPS", nullptr, nullptr,
                        "main", "ps_4_0", D3DCOMPILE_ENABLE_STRICTNESS, 0, &psBlob, &errBlob);
    if(FAILED(hr)){
        if(vsBlob){vsBlob->Release();vsBlob=nullptr;}if(psBlob){psBlob->Release();psBlob=nullptr;}
        hr=CachedModernShader(kModernRoomVS,sizeof(kModernRoomVS),&vsBlob);
        if(SUCCEEDED(hr))hr=CachedModernShader(kModernRoomPS,sizeof(kModernRoomPS),&psBlob);
        dbg_printf("[modern-light] using bundled matching room DXBC\n");
    }
    if (FAILED(hr)) {
        dbg_printf("[MarniDX] mesh shader compile failed: %s\n",
                   errBlob ? (const char*)errBlob->GetBufferPointer() : "?");
        if (errBlob) errBlob->Release();
        if (vsBlob) vsBlob->Release();
        return false;
    }
    if(errBlob)errBlob->Release();
    D3D11_INPUT_ELEMENT_DESC layout[] = {
        { "POSITION", 0, DXGI_FORMAT_R32G32B32_FLOAT,    0, 0,  D3D11_INPUT_PER_VERTEX_DATA, 0 },
        { "TEXCOORD", 0, DXGI_FORMAT_R32G32_FLOAT,       0, 12, D3D11_INPUT_PER_VERTEX_DATA, 0 },
        { "TEXCOORD", 1, DXGI_FORMAT_R32G32_FLOAT,       0, 20, D3D11_INPUT_PER_VERTEX_DATA, 0 },
        { "TEXCOORD", 2, DXGI_FORMAT_R32G32_FLOAT,       0, 28, D3D11_INPUT_PER_VERTEX_DATA, 0 },
        { "COLOR",    0, DXGI_FORMAT_R32G32B32A32_FLOAT, 0, 36, D3D11_INPUT_PER_VERTEX_DATA, 0 },
        { "TEXCOORD", 3, DXGI_FORMAT_R32_FLOAT,          0, 72, D3D11_INPUT_PER_VERTEX_DATA, 0 },
        { "NORMAL", 0, DXGI_FORMAT_R32G32B32_FLOAT, 0, 52, D3D11_INPUT_PER_VERTEX_DATA, 0 },
        { "TEXCOORD", 4, DXGI_FORMAT_R32_FLOAT, 0, 64, D3D11_INPUT_PER_VERTEX_DATA, 0 },
        { "TEXCOORD", 5, DXGI_FORMAT_R32_FLOAT, 0, 68, D3D11_INPUT_PER_VERTEX_DATA, 0 },
    };
    static_assert(sizeof(MarniMeshVertex) == 76, "mesh input layout");
    bool ok = SUCCEEDED(p->device->CreateVertexShader(vsBlob->GetBufferPointer(),
                  vsBlob->GetBufferSize(), nullptr, &p->meshVS)) &&
              SUCCEEDED(p->device->CreatePixelShader(psBlob->GetBufferPointer(),
                  psBlob->GetBufferSize(), nullptr, &p->meshPS)) &&
              SUCCEEDED(p->device->CreateInputLayout(layout, 9, vsBlob->GetBufferPointer(),
                  vsBlob->GetBufferSize(), &p->meshLayout));
    vsBlob->Release();
    psBlob->Release();

    D3D11_BUFFER_DESC cb = {};
    cb.Usage          = D3D11_USAGE_DYNAMIC;
    cb.BindFlags      = D3D11_BIND_CONSTANT_BUFFER;
    cb.CPUAccessFlags = D3D11_CPU_ACCESS_WRITE;
    cb.ByteWidth      = 16 * sizeof(float) + 6 * 4 * sizeof(float);
    ok = ok && SUCCEEDED(p->device->CreateBuffer(&cb, nullptr, &p->meshViewCB));
    cb.ByteWidth      = 8 * sizeof(float);
    ok = ok && SUCCEEDED(p->device->CreateBuffer(&cb, nullptr, &p->meshDrawCB));

    cb.ByteWidth=sizeof(ModernLight::Frame);
    ok=ok && SUCCEEDED(p->device->CreateBuffer(&cb,nullptr,&p->modernCB));

    // Shell faces face into the room. Seen from inside, their corners run
    // counter-clockwise on screen (see Room3D's view basis).
    D3D11_RASTERIZER_DESC rs = {};
    rs.FillMode              = D3D11_FILL_SOLID;
    rs.CullMode              = D3D11_CULL_BACK;
    rs.FrontCounterClockwise = TRUE;
    rs.ScissorEnable         = TRUE;
    rs.DepthClipEnable       = TRUE;
    ok = ok && SUCCEEDED(p->device->CreateRasterizerState(&rs, &p->rasterCullBack));
    if (!ok) dbg_printf("[MarniDX] mesh pipeline unavailable\n");
    return ok;
}

// SMAA 1x uses the official three-pass HLSL implementation. The shader stays
// as a shipped source file so upstream license/provenance remain auditable.
static const char* g_SmaaWrappers = R"(
Texture2D ColorTex : register(t0);
Texture2D EdgesTex : register(t1);
Texture2D AreaTex : register(t2);
Texture2D SearchTex : register(t3);
Texture2D WeightsTex : register(t4);
struct SmaaIn { float4 pos:SV_Position; float2 uv:TEXCOORD0; float4 o0:TEXCOORD1; float4 o1:TEXCOORD2; float4 o2:TEXCOORD3; float2 pix:TEXCOORD4; };
SmaaIn SmaaVS(uint id:SV_VertexID) {
    SmaaIn o; float2 uv=float2((id<<1)&2, id&2);
    o.pos=float4(uv.x*2.0-1.0, 1.0-uv.y*2.0, 0.0, 1.0); o.uv=uv;
    float4 e[3]; SMAAEdgeDetectionVS(uv,e); o.o0=e[0]; o.o1=e[1]; o.o2=e[2];
    float2 p; float4 b[3]; SMAABlendingWeightCalculationVS(uv,p,b); o.pix=p;
    return o;
}
float4 SmaaEdgePS(SmaaIn i):SV_Target { float4 o[3]={i.o0,i.o1,i.o2}; return float4(SMAALumaEdgeDetectionPS(i.uv,o,ColorTex),0,1); }
float4 SmaaWeightPS(SmaaIn i):SV_Target { float4 o[3]={i.o0,i.o1,i.o2}; return SMAABlendingWeightCalculationPS(i.uv,i.pix,o,EdgesTex,AreaTex,SearchTex,float4(0,0,0,0)); }
float4 SmaaBlendPS(SmaaIn i):SV_Target { float4 o; SMAANeighborhoodBlendingVS(i.uv,o); return SMAANeighborhoodBlendingPS(i.uv,o,ColorTex,WeightsTex); }
)";

static bool MakeFrameHistoryTexture(ID3D11Device* device, DWORD width,
                                    DWORD height, ID3D11Texture2D** tex,
                                    ID3D11ShaderResourceView** srv)
{
    D3D11_TEXTURE2D_DESC td = {};
    td.Width = width; td.Height = height; td.MipLevels = 1; td.ArraySize = 1;
    td.Format = DXGI_FORMAT_R8G8B8A8_UNORM; td.SampleDesc.Count = 1;
    td.Usage = D3D11_USAGE_DEFAULT; td.BindFlags = D3D11_BIND_SHADER_RESOURCE;
    if (FAILED(device->CreateTexture2D(&td, nullptr, tex))) return false;
    if (FAILED(device->CreateShaderResourceView(*tex, nullptr, srv))) return false;
    return true;
}

static bool CompileSmaaShader(const std::string& source, const char* entry,
                              const char* profile, ID3DBlob** out)
{
    ID3DBlob* errors = nullptr;
    HRESULT hr = D3DCompile(source.data(), source.size(), "SMAA.hlsl", nullptr,
        nullptr, entry, profile, D3DCOMPILE_ENABLE_STRICTNESS, 0, out, &errors);
    if (FAILED(hr)) {
        OutputDebugStringA("[SMAA] shader compile failed: ");
        if (errors) OutputDebugStringA((const char*)errors->GetBufferPointer());
        OutputDebugStringA("\n");
    }
    if (errors) errors->Release();
    return SUCCEEDED(hr);
}

static bool MakeSmaaTarget(ID3D11Device* device, DWORD width, DWORD height,
                           DXGI_FORMAT format, ID3D11Texture2D** tex,
                           ID3D11RenderTargetView** rtv,
                           ID3D11ShaderResourceView** srv)
{
    D3D11_TEXTURE2D_DESC td = {};
    td.Width = width; td.Height = height; td.MipLevels = 1; td.ArraySize = 1;
    td.Format = format; td.SampleDesc.Count = 1; td.Usage = D3D11_USAGE_DEFAULT;
    td.BindFlags = D3D11_BIND_RENDER_TARGET | D3D11_BIND_SHADER_RESOURCE;
    if (FAILED(device->CreateTexture2D(&td, nullptr, tex))) return false;
    if (FAILED(device->CreateRenderTargetView(*tex, nullptr, rtv)) ||
        FAILED(device->CreateShaderResourceView(*tex, nullptr, srv))) return false;
    return true;
}

void MarniDX::Impl::ReleaseFrameInterpolation()
{
    frameInterpolation = false;
    if (frameCurrentSRV) { frameCurrentSRV->Release(); frameCurrentSRV = nullptr; }
    if (frameCurrent) { frameCurrent->Release(); frameCurrent = nullptr; }
}

BOOL MarniDX::Impl::ResizeFrameInterpolation()
{
    if (frameCurrentSRV) { frameCurrentSRV->Release(); frameCurrentSRV = nullptr; }
    if (frameCurrent) { frameCurrent->Release(); frameCurrent = nullptr; }
    return MakeFrameHistoryTexture(device, width, height, &frameCurrent,
                                   &frameCurrentSRV);
}

BOOL MarniDX::Impl::CreateFrameInterpolation()
{
    if (!g_bFrameInterpolation) return TRUE;
    if (!ResizeFrameInterpolation()) { ReleaseFrameInterpolation(); return FALSE; }
    frameInterpolation = true;
    OutputDebugStringA("[FrameInterpolation] 30 Hz simulation / 60 Hz pose rendering enabled\n");
    return TRUE;
}

void MarniDX::Impl::ReleaseSmaa()
{
    if (smaaSceneSRV) { smaaSceneSRV->Release(); smaaSceneSRV = nullptr; }
    if (smaaSceneRTV) { smaaSceneRTV->Release(); smaaSceneRTV = nullptr; }
    if (smaaScene) { smaaScene->Release(); smaaScene = nullptr; }
    if (smaaEdgesSRV) { smaaEdgesSRV->Release(); smaaEdgesSRV = nullptr; }
    if (smaaEdgesRTV) { smaaEdgesRTV->Release(); smaaEdgesRTV = nullptr; }
    if (smaaEdges) { smaaEdges->Release(); smaaEdges = nullptr; }
    if (smaaWeightsSRV) { smaaWeightsSRV->Release(); smaaWeightsSRV = nullptr; }
    if (smaaWeightsRTV) { smaaWeightsRTV->Release(); smaaWeightsRTV = nullptr; }
    if (smaaWeights) { smaaWeights->Release(); smaaWeights = nullptr; }
    if (smaaAreaSRV) { smaaAreaSRV->Release(); smaaAreaSRV = nullptr; }
    if (smaaSearchSRV) { smaaSearchSRV->Release(); smaaSearchSRV = nullptr; }
    if (smaaVS) { smaaVS->Release(); smaaVS = nullptr; }
    if (smaaEdgePS) { smaaEdgePS->Release(); smaaEdgePS = nullptr; }
    if (smaaWeightPS) { smaaWeightPS->Release(); smaaWeightPS = nullptr; }
    if (smaaBlendPS) { smaaBlendPS->Release(); smaaBlendPS = nullptr; }
    if (smaaCB) { smaaCB->Release(); smaaCB = nullptr; }
    smaaEnabled = false;
}

BOOL MarniDX::Impl::ResizeSmaa()
{
    if (!smaaEnabled) return TRUE;
    if (smaaSceneSRV) { smaaSceneSRV->Release(); smaaSceneSRV = nullptr; }
    if (smaaSceneRTV) { smaaSceneRTV->Release(); smaaSceneRTV = nullptr; }
    if (smaaScene) { smaaScene->Release(); smaaScene = nullptr; }
    if (smaaEdgesSRV) { smaaEdgesSRV->Release(); smaaEdgesSRV = nullptr; }
    if (smaaEdgesRTV) { smaaEdgesRTV->Release(); smaaEdgesRTV = nullptr; }
    if (smaaEdges) { smaaEdges->Release(); smaaEdges = nullptr; }
    if (smaaWeightsSRV) { smaaWeightsSRV->Release(); smaaWeightsSRV = nullptr; }
    if (smaaWeightsRTV) { smaaWeightsRTV->Release(); smaaWeightsRTV = nullptr; }
    if (smaaWeights) { smaaWeights->Release(); smaaWeights = nullptr; }
    return MakeSmaaTarget(device, width, height, DXGI_FORMAT_R8G8B8A8_UNORM,
                          &smaaScene, &smaaSceneRTV, &smaaSceneSRV) &&
           MakeSmaaTarget(device, width, height, DXGI_FORMAT_R8G8_UNORM,
                          &smaaEdges, &smaaEdgesRTV, &smaaEdgesSRV) &&
           MakeSmaaTarget(device, width, height, DXGI_FORMAT_R8G8B8A8_UNORM,
                          &smaaWeights, &smaaWeightsRTV, &smaaWeightsSRV);
}

BOOL MarniDX::Impl::CreateSmaa()
{
    if (!g_bSmaa) return TRUE;
    char module[MAX_PATH + 32] = {};
    if (!GetModuleFileNameA(nullptr, module, MAX_PATH)) return FALSE;
    char* slash = strrchr(module, '\\');
    if (!slash) slash = strrchr(module, '/');
    if (!slash) return FALSE;
    slash[1] = '\0';
    strcat_s(module, sizeof(module), "smaa\\SMAA.hlsl");
    FILE* file = fopen(module, "rb");
    if (!file) {
        OutputDebugStringA("[SMAA] missing smaa/SMAA.hlsl; disabling SMAA\n");
        return FALSE;
    }
    fseek(file, 0, SEEK_END);
    long length = ftell(file);
    rewind(file);
    if (length <= 0) { fclose(file); return FALSE; }
    std::string source;
    source.resize((size_t)length);
    if (fread(&source[0], 1, source.size(), file) != source.size()) {
        fclose(file); return FALSE;
    }
    fclose(file);
    const char* sampleLevel = "SampleLevel(LinearSampler, coord, 0)";
    size_t sampleAt = source.find(sampleLevel);
    if (sampleAt != std::string::npos)
        source.replace(sampleAt, strlen(sampleLevel), "Sample(LinearSampler, coord)");
    sampleAt = source.find("SampleLevel(PointSampler, coord, 0)");
    if (sampleAt != std::string::npos)
        source.replace(sampleAt, strlen("SampleLevel(PointSampler, coord, 0)"), "Sample(PointSampler, coord)");
    sampleAt = source.find("SampleLevel(LinearSampler, coord, 0, offset)");
    if (sampleAt != std::string::npos)
        source.replace(sampleAt, strlen("SampleLevel(LinearSampler, coord, 0, offset)"), "Sample(LinearSampler, coord, offset)");
    // Wine's current D3DCompile implementation rejects HLSL flow-control
    // attributes even though they are optimization hints only.
    for (const char* attribute : { "[flatten]", "[branch]" }) {
        size_t at = 0;
        while ((at = source.find(attribute, at)) != std::string::npos)
            source.erase(at, strlen(attribute));
    }
    // The portable Wine compiler lacks discard/clip; edge pixels with zero
    // edges already produce the correct transparent intermediate value.
    size_t discardAt = 0;
    while ((discardAt = source.find("discard;", discardAt)) != std::string::npos) {
        source.replace(discardAt, 8, ";");
        discardAt += 1;
    }
    size_t loadBlock = source.find("#ifdef SMAALoad");
    if (loadBlock != std::string::npos)
        source.replace(loadBlock, strlen("#ifdef SMAALoad"), "#if 0");
    source.insert(0, "#define SMAA_HLSL_4\n#define SMAA_PRESET_HIGH\n"
        "#define mad(a,b,c) ((a)*(b)+(c))\n"
        "#define SMAA_RT_METRICS g_SmaaMetrics\n"
        "cbuffer SmaaCB : register(b0) { float4 g_SmaaMetrics; };\n");
    source += "\n#undef SMAALoad\n"; // this port uses 1x SMAA, never the optional MSAA pass
    source += g_SmaaWrappers;

    ID3DBlob *vs = nullptr, *edge = nullptr, *weight = nullptr, *blend = nullptr;
    if (!CompileSmaaShader(source, "SmaaVS", "vs_4_0", &vs) ||
        !CompileSmaaShader(source, "SmaaEdgePS", "ps_4_0", &edge) ||
        !CompileSmaaShader(source, "SmaaWeightPS", "ps_4_0", &weight) ||
        !CompileSmaaShader(source, "SmaaBlendPS", "ps_4_0", &blend)) {
        if (vs) vs->Release(); if (edge) edge->Release();
        if (weight) weight->Release(); if (blend) blend->Release();
        return FALSE;
    }
    HRESULT hr = device->CreateVertexShader(vs->GetBufferPointer(), vs->GetBufferSize(), nullptr, &smaaVS);
    if (SUCCEEDED(hr)) hr = device->CreatePixelShader(edge->GetBufferPointer(), edge->GetBufferSize(), nullptr, &smaaEdgePS);
    if (SUCCEEDED(hr)) hr = device->CreatePixelShader(weight->GetBufferPointer(), weight->GetBufferSize(), nullptr, &smaaWeightPS);
    if (SUCCEEDED(hr)) hr = device->CreatePixelShader(blend->GetBufferPointer(), blend->GetBufferSize(), nullptr, &smaaBlendPS);
    vs->Release(); edge->Release(); weight->Release(); blend->Release();
    if (FAILED(hr)) { ReleaseSmaa(); return FALSE; }

    D3D11_BUFFER_DESC cb = {};
    cb.ByteWidth = 16; cb.Usage = D3D11_USAGE_DYNAMIC;
    cb.BindFlags = D3D11_BIND_CONSTANT_BUFFER; cb.CPUAccessFlags = D3D11_CPU_ACCESS_WRITE;
    if (FAILED(device->CreateBuffer(&cb, nullptr, &smaaCB))) { ReleaseSmaa(); return FALSE; }

    ID3D11Texture2D *area = nullptr, *search = nullptr;
    D3D11_TEXTURE2D_DESC td = {};
    td.Width = AREATEX_WIDTH; td.Height = AREATEX_HEIGHT; td.MipLevels = 1;
    td.ArraySize = 1; td.Format = DXGI_FORMAT_R8G8_UNORM; td.SampleDesc.Count = 1;
    td.Usage = D3D11_USAGE_IMMUTABLE; td.BindFlags = D3D11_BIND_SHADER_RESOURCE;
    D3D11_SUBRESOURCE_DATA init = {}; init.pSysMem = areaTexBytes; init.SysMemPitch = AREATEX_PITCH;
    hr = device->CreateTexture2D(&td, &init, &area);
    if (SUCCEEDED(hr)) hr = device->CreateShaderResourceView(area, nullptr, &smaaAreaSRV);
    if (area) area->Release();
    td.Width = SEARCHTEX_WIDTH; td.Height = SEARCHTEX_HEIGHT; td.Format = DXGI_FORMAT_R8_UNORM;
    init.pSysMem = searchTexBytes; init.SysMemPitch = SEARCHTEX_PITCH;
    if (SUCCEEDED(hr)) hr = device->CreateTexture2D(&td, &init, &search);
    if (SUCCEEDED(hr)) hr = device->CreateShaderResourceView(search, nullptr, &smaaSearchSRV);
    if (search) search->Release();
    if (FAILED(hr)) { ReleaseSmaa(); return FALSE; }
    smaaEnabled = true;
    if (!ResizeSmaa()) { ReleaseSmaa(); return FALSE; }
    OutputDebugStringA("[SMAA] SMAA 1x enabled\n");
    return TRUE;
}

void MarniDX::Impl::RenderSmaa()
{
    if (!smaaEnabled || !context || !rtv) return;
    D3D11_MAPPED_SUBRESOURCE mapped = {};
    if (SUCCEEDED(context->Map(smaaCB, 0, D3D11_MAP_WRITE_DISCARD, 0, &mapped))) {
        float* metrics = (float*)mapped.pData;
        metrics[0] = 1.0f / width; metrics[1] = 1.0f / height;
        metrics[2] = (float)width; metrics[3] = (float)height;
        context->Unmap(smaaCB, 0);
    }
    context->OMSetRenderTargets(0, nullptr, nullptr);
    D3D11_VIEWPORT vp = {};
    vp.Width = (float)width; vp.Height = (float)height; vp.MaxDepth = 1.0f;
    context->RSSetViewports(1, &vp);
    D3D11_RECT rect = {0, 0, (LONG)width, (LONG)height};
    context->RSSetScissorRects(1, &rect);
    context->RSSetState(rasterScissor);
    context->OMSetBlendState(blendDisabled, nullptr, 0xffffffff);
    context->OMSetDepthStencilState(depthDisabled, 0);
    context->IASetInputLayout(nullptr);
    context->IASetPrimitiveTopology(D3D11_PRIMITIVE_TOPOLOGY_TRIANGLELIST);
    context->VSSetShader(smaaVS, nullptr, 0);
    context->VSSetConstantBuffers(0, 1, &smaaCB);
    context->PSSetConstantBuffers(0, 1, &smaaCB);
    ID3D11ShaderResourceView* srvs[5] = {};

    context->OMSetRenderTargets(1, &smaaEdgesRTV, nullptr);
    srvs[0] = smaaSceneSRV; context->PSSetShaderResources(0, 1, srvs);
    context->PSSetShader(smaaEdgePS, nullptr, 0); context->Draw(3, 0);
    srvs[0] = nullptr; context->PSSetShaderResources(0, 1, srvs);

    context->OMSetRenderTargets(1, &smaaWeightsRTV, nullptr);
    srvs[1] = smaaEdgesSRV; srvs[2] = smaaAreaSRV; srvs[3] = smaaSearchSRV;
    context->PSSetShaderResources(1, 3, &srvs[1]);
    context->PSSetShader(smaaWeightPS, nullptr, 0); context->Draw(3, 0);
    srvs[1] = srvs[2] = srvs[3] = nullptr; context->PSSetShaderResources(1, 3, &srvs[1]);

    context->OMSetRenderTargets(1, &rtv, nullptr);
    srvs[0] = smaaSceneSRV; srvs[4] = smaaWeightsSRV;
    context->PSSetShaderResources(0, 1, srvs); context->PSSetShaderResources(4, 1, &srvs[4]);
    context->PSSetShader(smaaBlendPS, nullptr, 0); context->Draw(3, 0);
    srvs[0] = srvs[4] = nullptr; context->PSSetShaderResources(0, 1, srvs); context->PSSetShaderResources(4, 1, &srvs[4]);
    context->OMSetRenderTargets(1, &smaaSceneRTV, depthStencilView);
}

// Convert host bpp (4/8/16/24/32) to a contiguous RGBA8 (one DWORD/pixel)
// buffer suitable for DXGI_FORMAT_R8G8B8A8_UNORM upload.
// Returns a heap-allocated array (caller frees via free) or nullptr.
static DWORD* ConvertToRGBA8(int width, int height, int bpp,
                             const void* pixelData)
{
    if (!pixelData || width <= 0 || height <= 0) return nullptr;
    DWORD total = (DWORD)width * (DWORD)height;
    DWORD* rgba = (DWORD*)malloc(sizeof(DWORD) * total);
    if (!rgba) return nullptr;

    if (bpp == 32) {
        memcpy(rgba, pixelData, sizeof(DWORD) * total);
    } else if (bpp == 24) {
        BYTE* s = (BYTE*)pixelData;
        for (DWORD i = 0; i < total; i++) {
            rgba[i] = 0xFF000000u | (s[0]) | (s[1] << 8) | (s[2] << 16);
            s += 3;
        }
    } else if (bpp == 16) {
        WORD* s = (WORD*)pixelData;
        for (DWORD i = 0; i < total; i++) {
            WORD p = s[i];
            DWORD a = (p & 0x8000) ? 0xFF : 0x00;
            DWORD r = ((p >> 10) & 0x1F) * 255 / 31;
            DWORD g = ((p >> 5)  & 0x1F) * 255 / 31;
            DWORD b = ( p        & 0x1F) * 255 / 31;
            rgba[i] = (a << 24) | (r << 16) | (g << 8) | b;
        }
    } else if (bpp == 8) {
        BYTE* s = (BYTE*)pixelData;
        for (DWORD i = 0; i < total; i++) {
            DWORD c = s[i];
            rgba[i] = 0xFF000000u | (c << 16) | (c << 8) | c;
        }
    } else if (bpp == 4) {
        WORD* s = (WORD*)pixelData;
        int words = total / 4;
        for (int i = 0; i < words; i++) {
            WORD w = s[i];
            DWORD p0 = ((w >> 0)  & 0xF) * 17;
            DWORD p1 = ((w >> 4)  & 0xF) * 17;
            DWORD p2 = ((w >> 8)  & 0xF) * 17;
            DWORD p3 = ((w >> 12) & 0xF) * 17;
            int b = i * 4;
            rgba[b]     = 0xFF000000u | (p0 << 16) | (p0 << 8) | p0;
            rgba[b + 1] = 0xFF000000u | (p1 << 16) | (p1 << 8) | p1;
            rgba[b + 2] = 0xFF000000u | (p2 << 16) | (p2 << 8) | p2;
            rgba[b + 3] = 0xFF000000u | (p3 << 16) | (p3 << 8) | p3;
        }
    } else {
        free(rgba);
        return nullptr;
    }
    return rgba;
}

// ----------------------------------------------------------------------------
// Impl helpers
// ----------------------------------------------------------------------------
void MarniDX::Impl::ReleaseSlot(int idx)
{
    if (idx <= 0 || idx >= MARNI_MAX_TEXTURES) return;
    TexSlot& t = slots[idx];
    if (t.srv) { t.srv->Release();   t.srv = nullptr; }
    if (t.tex) { t.tex->Release();   t.tex = nullptr; }
    t.width = 0; t.height = 0; t.smooth = false;
}

int MarniDX::Impl::AllocSlot(ID3D11Texture2D* t, ID3D11ShaderResourceView* s,
                             int w, int h)
{
    if (!t || !s) {
        if (t) t->Release();
        if (s) s->Release();
        return 0;
    }
    for (int i = 1; i < MARNI_MAX_TEXTURES; i++) {
        if (slots[i].tex == nullptr) {
            slots[i].tex   = t;
            slots[i].srv   = s;
            slots[i].width = w;
            slots[i].height = h;
            return i;
        }
    }
    // table full — reject.
    t->Release(); s->Release();
    return 0;
}

void MarniDX::Impl::ReleaseAllTextures()
{
    for (int i = 1; i < MARNI_MAX_TEXTURES; i++) ReleaseSlot(i);
    // white texture lives in slot? It's tracked by whiteTex/whiteSRV not slot.
    if (whiteSRV) { whiteSRV->Release(); whiteSRV = nullptr; }
    if (whiteTex) { whiteTex->Release(); whiteTex = nullptr; }
}

void MarniDX::Impl::ReleaseAllState()
{
    gpuProfile.release();
    if (context) context->ClearState();
    ReleaseFrameInterpolation();
    ReleaseSmaa();
    if (quadLayout)    { quadLayout->Release();    quadLayout    = nullptr; }
    if (quadVS)        { quadVS->Release();        quadVS        = nullptr; }
    if (quadPS)        { quadPS->Release();        quadPS        = nullptr; }
    if (quadVB)        { quadVB->Release();        quadVB        = nullptr; }
    if (spriteCB)      { spriteCB->Release();      spriteCB      = nullptr; }
    if (rasterScissor) { rasterScissor->Release(); rasterScissor = nullptr; }
    if (blendAlpha)    { blendAlpha->Release();    blendAlpha    = nullptr; }
    if (blendGhost)    { blendGhost->Release();    blendGhost    = nullptr; }
    if (blendNone)     { blendNone->Release();     blendNone     = nullptr; }
    if (blendAdd)      { blendAdd->Release();      blendAdd      = nullptr; }
    if (blendDetail)   { blendDetail->Release();   blendDetail   = nullptr; }
    if (blendDisabled) { blendDisabled->Release(); blendDisabled = nullptr; }
    if (sampLinear)    { sampLinear->Release();    sampLinear    = nullptr; }
    if (sampPoint)     { sampPoint->Release();     sampPoint     = nullptr; }
    if (sampPointBase) { sampPointBase->Release(); sampPointBase = nullptr; }
    if (sampLinearWrap) { sampLinearWrap->Release(); sampLinearWrap = nullptr; }
    if (sampLinearAniso) { sampLinearAniso->Release(); sampLinearAniso = nullptr; }
    for (ModelMesh& model : models) {
        model.vertices->Release();
        model.indices->Release();
    }
    models.clear();
    for (ModelMesh& model : skinMeshes) {
        model.vertices->Release();
        model.indices->Release();
    }
    skinMeshes.clear();
    if (skinVS) { skinVS->Release(); skinVS = nullptr; }
        if (skinPS) { skinPS->Release(); skinPS = nullptr; }
    if (skinLayout) { skinLayout->Release(); skinLayout = nullptr; }
    if (skinCB) { skinCB->Release(); skinCB = nullptr; }
    skinTried = false;
    if(modernProjectedPS){modernProjectedPS->Release();modernProjectedPS=nullptr;}
    if (modernModelPS) { modernModelPS->Release(); modernModelPS=nullptr; }
    if (denseVS) { denseVS->Release(); denseVS = nullptr; }
    if (denseLayout) { denseLayout->Release(); denseLayout = nullptr; }
    if (denseCB) { denseCB->Release(); denseCB = nullptr; }
    denseTried = false;
    if (model3DLayout) { model3DLayout->Release(); model3DLayout = nullptr; }
    if (model3DVS)     { model3DVS->Release();     model3DVS     = nullptr; }
    if (model3DVB)     { model3DVB->Release();     model3DVB     = nullptr; }
    for (ID3D11Buffer*& buffer : meshBuffers)
        if (buffer) { buffer->Release(); buffer = nullptr; }
    if (meshVS)        { meshVS->Release();        meshVS        = nullptr; }
    if (meshPS)        { meshPS->Release();        meshPS        = nullptr; }
    if (meshLayout)    { meshLayout->Release();    meshLayout    = nullptr; }
    if (meshViewCB)    { meshViewCB->Release();    meshViewCB    = nullptr; }
    if(roomOcclusionRT){roomOcclusionRT->Release();roomOcclusionRT=nullptr;}
    if(roomOcclusionSRV){roomOcclusionSRV->Release();roomOcclusionSRV=nullptr;}
    if(roomOcclusionDSV){roomOcclusionDSV->Release();roomOcclusionDSV=nullptr;}
    if(roomOcclusion){roomOcclusion->Release();roomOcclusion=nullptr;}
    if(roomOcclusionDepth){roomOcclusionDepth->Release();roomOcclusionDepth=nullptr;}
    roomOcclusionW=roomOcclusionH=0;roomOcclusionReported=false;
    if(modernScene){modernScene->Release();modernScene=nullptr;}
    if(modernRT){modernRT->Release();modernRT=nullptr;}
    if(modernSRV){modernSRV->Release();modernSRV=nullptr;}
    if(modernPostVS){modernPostVS->Release();modernPostVS=nullptr;}
    if(modernPostPS){modernPostPS->Release();modernPostPS=nullptr;}
    if(modernPostCB){modernPostCB->Release();modernPostCB=nullptr;}
    if(fogPS){fogPS->Release();fogPS=nullptr;}if(fogCompositePS){fogCompositePS->Release();fogCompositePS=nullptr;}
    if(fogDepthDSV){fogDepthDSV->Release();fogDepthDSV=nullptr;}
    for(auto* texture:{fogDepth,fogColor,fogCompositeColor})if(texture)texture->Release();fogDepth=fogColor=fogCompositeColor=nullptr;
    for(auto* view:{fogDepthSRV,fogSRV,fogCompositeSRV})if(view)view->Release();fogDepthSRV=fogSRV=fogCompositeSRV=nullptr;
    if(fogRT){fogRT->Release();fogRT=nullptr;}if(fogCompositeRT){fogCompositeRT->Release();fogCompositeRT=nullptr;}
    fogW=fogH=0;fogTried=fogReady=fogReported=false;
    modernWorld=false;modernW=modernH=0;
    if (modernCB) { modernCB->Release(); modernCB=nullptr; }
    if (meshDrawCB)    { meshDrawCB->Release();    meshDrawCB    = nullptr; }
    if (rasterCullBack) { rasterCullBack->Release(); rasterCullBack = nullptr; }
    if (depthEnabled) { depthEnabled->Release();  depthEnabled  = nullptr; }
    if (depthDisabled) { depthDisabled->Release(); depthDisabled = nullptr; }
    if (depthTestNoWrite) { depthTestNoWrite->Release(); depthTestNoWrite = nullptr; }
    if (depthStencilView){ depthStencilView->Release(); depthStencilView = nullptr; }
    if (depthStencil)    { depthStencil->Release();     depthStencil     = nullptr; }
    if (rtv)            { rtv->Release();              rtv              = nullptr; }
    if (context)        { context->Release();          context          = nullptr; }
    if (swapChain)      { swapChain->Release();        swapChain        = nullptr; }
    if (device)         { device->Release();           device           = nullptr; }
}

// ============================================================================
// Lifecycle
// ============================================================================
BOOL MarniDX::Create(HWND hWnd, int width, int height, BOOL fullScreen,
                     int* outWidth, int* outHeight)
{
    Impl* p = m_pImpl;
    if (!p) return FALSE;

    if (width  < 320) width  = 640;
    if (height < 240) height = 480;

    // Borderless-fullscreen presentation: NEVER create a DXGI exclusive
    // swap chain. Exclusive scanout bypasses DWM composition, which made
    // the GDI-drawn MCI FMV frames invisible (audio-only playback), its
    // asynchronous mode switches exposed the desktop behind resizing
    // windows after each FMV, and releasing an exclusive swap chain could
    // hang the process at exit leaving the panel black. A windowed
    // blt-model swap chain presented into a screen-sized WS_POPUP window
    // gives the same full-screen result without any of those problems;
    // DWM stretches the game-resolution back buffer over the monitor.
    if (fullScreen) {
        MONITORINFO mi = { sizeof(mi) };
        if (GetMonitorInfoA(MonitorFromWindow(hWnd, MONITOR_DEFAULTTONEAREST), &mi)) {
            // Done BEFORE the device exists so the resulting WM_SIZE lands
            // while ready==FALSE and cannot trigger a swap-chain resize.
            SetWindowPos(hWnd, HWND_TOPMOST,
                         mi.rcMonitor.left, mi.rcMonitor.top,
                         mi.rcMonitor.right - mi.rcMonitor.left,
                         mi.rcMonitor.bottom - mi.rcMonitor.top,
                         SWP_NOACTIVATE | SWP_FRAMECHANGED);
        }
    }

    DXGI_SWAP_CHAIN_DESC sc = {};
    sc.BufferCount        = 2;
    sc.BufferDesc.Width   = width;
    sc.BufferDesc.Height  = height;
    sc.BufferDesc.Format  = DXGI_FORMAT_R8G8B8A8_UNORM;
    sc.BufferDesc.RefreshRate.Numerator   = 60;
    sc.BufferDesc.RefreshRate.Denominator = 1;
    sc.BufferUsage        = DXGI_USAGE_RENDER_TARGET_OUTPUT;
    sc.OutputWindow       = hWnd;
    sc.SampleDesc.Count   = 1;
    sc.Windowed           = TRUE;
    sc.Flags              = 0;

    D3D_FEATURE_LEVEL fls[] = {
        D3D_FEATURE_LEVEL_11_0, D3D_FEATURE_LEVEL_10_1, D3D_FEATURE_LEVEL_10_0,
    };
    D3D_FEATURE_LEVEL got;

    HRESULT hr = D3D11CreateDeviceAndSwapChain(nullptr,
        D3D_DRIVER_TYPE_HARDWARE, nullptr, 0, fls, 3, D3D11_SDK_VERSION,
        &sc, &p->swapChain, &p->device, &got, &p->context);
    if (FAILED(hr)) {
        OutputDebugStringA("[MarniDX] Hardware D3D11 failed, trying WARP\n");
        // Drop any partially-created device before retrying.
        if (p->device)    { p->device->Release();    p->device    = nullptr; }
        if (p->context)   { p->context->Release();   p->context   = nullptr; }
        if (p->swapChain) { p->swapChain->Release(); p->swapChain = nullptr; }
        hr = D3D11CreateDeviceAndSwapChain(nullptr,
            D3D_DRIVER_TYPE_WARP, nullptr, 0, fls, 3, D3D11_SDK_VERSION,
            &sc, &p->swapChain, &p->device, &got, &p->context);
    }
    if (FAILED(hr)) {
        OutputDebugStringA("[MarniDX] D3D11 device creation FAILED\n");
        return FALSE;
    }
    OutputDebugStringA("[MarniDX] D3D11 device created OK\n");
    // Port diagnostic: record the adapter actually selected, rather than
    // assuming PRIME/DXGI environment settings took effect.
    IDXGIDevice* selectedDevice = nullptr;
    if (SUCCEEDED(p->device->QueryInterface(__uuidof(IDXGIDevice), (void**)&selectedDevice))) {
        IDXGIAdapter* selectedAdapter = nullptr;
        if (SUCCEEDED(selectedDevice->GetAdapter(&selectedAdapter))) {
            DXGI_ADAPTER_DESC desc = {};
            if (SUCCEEDED(selectedAdapter->GetDesc(&desc))) {
                char name[256] = {};
                WideCharToMultiByte(CP_ACP, 0, desc.Description, -1, name, sizeof(name), nullptr, nullptr);
                dbg_printf("[MarniDX] selected adapter=%s vendor=%04X device=%04X feature=%X\n",name,desc.VendorId,desc.DeviceId,(unsigned int)got);
            }
            selectedAdapter->Release();
        }
        selectedDevice->Release();
    }
    p->hWnd   = hWnd;
    p->width  = (DWORD)width;
    p->height = (DWORD)height;

    // back buffer -> RTV
    ID3D11Texture2D* bb = nullptr;
    hr = p->swapChain->GetBuffer(0, __uuidof(ID3D11Texture2D), (void**)&bb);
    if (SUCCEEDED(hr)) {
        hr = p->device->CreateRenderTargetView(bb, nullptr, &p->rtv);
        bb->Release();
    }
    if (FAILED(hr)) { p->ReleaseAllState(); return FALSE; }

    // depth/stencil
    D3D11_TEXTURE2D_DESC ds = {};
    ds.Width            = width;  ds.Height = height;
    ds.MipLevels        = 1;      ds.ArraySize = 1;
    ds.Format           = DXGI_FORMAT_D24_UNORM_S8_UINT;
    ds.SampleDesc.Count = 1;
    ds.Usage            = D3D11_USAGE_DEFAULT;
    ds.BindFlags        = D3D11_BIND_DEPTH_STENCIL;
    if (SUCCEEDED(p->device->CreateTexture2D(&ds, nullptr, &p->depthStencil)))
        p->device->CreateDepthStencilView(p->depthStencil, nullptr,
                                          &p->depthStencilView);

    // rasterizer (scissor on)
    D3D11_RASTERIZER_DESC rs = {};
    rs.FillMode         = D3D11_FILL_SOLID;
    rs.CullMode         = D3D11_CULL_NONE;
    rs.ScissorEnable    = TRUE;
    rs.DepthClipEnable  = TRUE;
    if (FAILED(p->device->CreateRasterizerState(&rs, &p->rasterScissor))) {
        p->ReleaseAllState(); return FALSE;
    }

    // alpha blend
    D3D11_BLEND_DESC bd = {};
    bd.RenderTarget[0].BlendEnable        = TRUE;
    bd.RenderTarget[0].SrcBlend           = D3D11_BLEND_SRC_ALPHA;
    bd.RenderTarget[0].DestBlend          = D3D11_BLEND_INV_SRC_ALPHA;
    bd.RenderTarget[0].BlendOp            = D3D11_BLEND_OP_ADD;
    bd.RenderTarget[0].SrcBlendAlpha      = D3D11_BLEND_ONE;
    bd.RenderTarget[0].DestBlendAlpha     = D3D11_BLEND_INV_SRC_ALPHA;
    bd.RenderTarget[0].BlendOpAlpha       = D3D11_BLEND_OP_ADD;
    bd.RenderTarget[0].RenderTargetWriteMask = D3D11_COLOR_WRITE_ENABLE_ALL;
    if (FAILED(p->device->CreateBlendState(&bd, &p->blendAlpha))) {
        p->ReleaseAllState(); return FALSE;
    }

    // see-through bodies (MarniModelView::ghost)
    D3D11_BLEND_DESC gd = bd;
    gd.RenderTarget[0].SrcBlend  = gd.RenderTarget[0].SrcBlendAlpha  = D3D11_BLEND_BLEND_FACTOR;
    gd.RenderTarget[0].DestBlend = gd.RenderTarget[0].DestBlendAlpha = D3D11_BLEND_INV_BLEND_FACTOR;
    p->device->CreateBlendState(&gd, &p->blendGhost);
    gd.RenderTarget[0].RenderTargetWriteMask = 0;
    p->device->CreateBlendState(&gd, &p->blendNone);

    // additive blend (used by MARNI_BLEND_ADD)
    bd.RenderTarget[0].SrcBlend  = D3D11_BLEND_ONE;
    bd.RenderTarget[0].DestBlend = D3D11_BLEND_ONE;
    p->device->CreateBlendState(&bd, &p->blendAdd);

    // detail multiply (MARNI_BLEND_DETAIL): colour = dst * (src + 1 - srcA),
    // destination alpha kept
    bd.RenderTarget[0].SrcBlend       = D3D11_BLEND_DEST_COLOR;
    bd.RenderTarget[0].DestBlend      = D3D11_BLEND_INV_SRC_ALPHA;
    bd.RenderTarget[0].SrcBlendAlpha  = D3D11_BLEND_ZERO;
    bd.RenderTarget[0].DestBlendAlpha = D3D11_BLEND_ONE;
    p->device->CreateBlendState(&bd, &p->blendDetail);

    // disabled blend (straight overwrite)
    D3D11_BLEND_DESC bdOff = {};
    bdOff.RenderTarget[0].RenderTargetWriteMask = D3D11_COLOR_WRITE_ENABLE_ALL;
    p->device->CreateBlendState(&bdOff, &p->blendDisabled);

    // samplers
    D3D11_SAMPLER_DESC ss = {};
    ss.Filter       = D3D11_FILTER_MIN_MAG_MIP_LINEAR;
    ss.AddressU = ss.AddressV = ss.AddressW = D3D11_TEXTURE_ADDRESS_CLAMP;
    ss.ComparisonFunc = D3D11_COMPARISON_NEVER;
    ss.MaxLOD        = D3D11_FLOAT32_MAX;
    if (FAILED(p->device->CreateSamplerState(&ss, &p->sampLinear))) {
        p->ReleaseAllState(); return FALSE;
    }
    ss.Filter = D3D11_FILTER_MIN_MAG_MIP_POINT;
    if (FAILED(p->device->CreateSamplerState(&ss, &p->sampPoint))) {
        p->ReleaseAllState(); return FALSE;
    }
    ss.MaxLOD = 0.0f;
    if (FAILED(p->device->CreateSamplerState(&ss, &p->sampPointBase))) {
        p->ReleaseAllState(); return FALSE;
    }
    ss.MaxLOD = D3D11_FLOAT32_MAX;
    // Room3D's surfaces: anisotropic over their mip chains, so floors and
    // walls stay sharp at grazing angles instead of smearing or shimmering.
    ss.Filter = D3D11_FILTER_ANISOTROPIC;
    ss.MaxAnisotropy = 8;
    if (FAILED(p->device->CreateSamplerState(&ss, &p->sampLinearAniso))) {
        p->ReleaseAllState(); return FALSE;
    }
    ss.AddressU = ss.AddressV = ss.AddressW = D3D11_TEXTURE_ADDRESS_WRAP;
    if (FAILED(p->device->CreateSamplerState(&ss, &p->sampLinearWrap))) {
        p->ReleaseAllState(); return FALSE;
    }

    // depth disabled (2D)
    D3D11_DEPTH_STENCIL_DESC dd = {};
    dd.DepthEnable    = FALSE;
    dd.DepthWriteMask = D3D11_DEPTH_WRITE_MASK_ZERO;
    dd.DepthFunc      = D3D11_COMPARISON_ALWAYS;
    if (FAILED(p->device->CreateDepthStencilState(&dd, &p->depthDisabled))) {
        p->ReleaseAllState(); return FALSE;
    }

    // depth enabled (3D models) - the 2D layers neither test nor write, so
    // enabling it here only affects the TMD path.
    D3D11_DEPTH_STENCIL_DESC de = {};
    de.DepthEnable    = TRUE;
    de.DepthWriteMask = D3D11_DEPTH_WRITE_MASK_ALL;
    de.DepthFunc      = D3D11_COMPARISON_LESS_EQUAL;
    if (FAILED(p->device->CreateDepthStencilState(&de, &p->depthEnabled))) {
        p->ReleaseAllState(); return FALSE;
    }

    // depth test WITHOUT write - translucent world quads (the ground shadow /
    // blood pool fade polys). They must clip against the model geometry the
    // way the original's Z-buffered viewport quads did, but as alpha-blended
    // primitives they must not poison the buffer for the painter-ordered
    // draws around them.
    D3D11_DEPTH_STENCIL_DESC dt = {};
    dt.DepthEnable    = TRUE;
    dt.DepthWriteMask = D3D11_DEPTH_WRITE_MASK_ZERO;
    dt.DepthFunc      = D3D11_COMPARISON_LESS_EQUAL;
    if (FAILED(p->device->CreateDepthStencilState(&dt, &p->depthTestNoWrite))) {
        p->ReleaseAllState(); return FALSE;
    }

    // shaders
    if (!CompileShaders(p->device, &p->quadVS, &p->quadPS, &p->quadLayout)) {
        OutputDebugStringA("[MarniDX] shader compile failed\n");
        p->ReleaseAllState(); return FALSE;
    }
    if (!CompileModel3DShader(p->device, &p->model3DVS, &p->model3DLayout)) {
        OutputDebugStringA("[MarniDX] model shader compile failed\n");
        p->ReleaseAllState(); return FALSE;
    }
    CompileMeshShaders(p);

    // vertex buffer (6 verts/sprite * 512 sprites)
    D3D11_BUFFER_DESC vb = {};
    vb.Usage          = D3D11_USAGE_DYNAMIC;
    vb.ByteWidth      = sizeof(QuadVertex) * 6 * 512;
    vb.BindFlags      = D3D11_BIND_VERTEX_BUFFER;
    vb.CPUAccessFlags = D3D11_CPU_ACCESS_WRITE;
    if (FAILED(p->device->CreateBuffer(&vb, nullptr, &p->quadVB))) {
        p->ReleaseAllState(); return FALSE;
    }

    // 3D model vertex buffer (3 verts/tri * 1024 triangles per call)
    D3D11_BUFFER_DESC mvb = {};
    mvb.Usage          = D3D11_USAGE_DYNAMIC;
    mvb.ByteWidth      = sizeof(Model3DVertex) * 3 * 1024;
    mvb.BindFlags      = D3D11_BIND_VERTEX_BUFFER;
    mvb.CPUAccessFlags = D3D11_CPU_ACCESS_WRITE;
    if (FAILED(p->device->CreateBuffer(&mvb, nullptr, &p->model3DVB))) {
        p->ReleaseAllState(); return FALSE;
    }

    // sprite constant buffer
    D3D11_BUFFER_DESC cb = {};
    cb.Usage          = D3D11_USAGE_DYNAMIC;
    cb.ByteWidth      = sizeof(SpriteConstantBuffer);
    cb.BindFlags      = D3D11_BIND_CONSTANT_BUFFER;
    cb.CPUAccessFlags = D3D11_CPU_ACCESS_WRITE;
    if (FAILED(p->device->CreateBuffer(&cb, nullptr, &p->spriteCB))) {
        p->ReleaseAllState(); return FALSE;
    }

    // white 1x1 texture
    D3D11_TEXTURE2D_DESC wt = {};
    wt.Width    = 1; wt.Height = 1; wt.MipLevels = 1; wt.ArraySize = 1;
    wt.Format   = DXGI_FORMAT_R8G8B8A8_UNORM;
    wt.SampleDesc.Count = 1;
    wt.Usage    = D3D11_USAGE_IMMUTABLE;
    wt.BindFlags = D3D11_BIND_SHADER_RESOURCE;
    DWORD whitePixel = 0xFFFFFFFFu;
    D3D11_SUBRESOURCE_DATA wi = {};
    wi.pSysMem     = &whitePixel;
    wi.SysMemPitch = 4;
    if (SUCCEEDED(p->device->CreateTexture2D(&wt, &wi, &p->whiteTex))) {
        D3D11_SHADER_RESOURCE_VIEW_DESC wsd = {};
        wsd.Format        = DXGI_FORMAT_R8G8B8A8_UNORM;
        wsd.ViewDimension = D3D11_SRV_DIMENSION_TEXTURE2D;
        wsd.Texture2D.MipLevels = 1;
        p->device->CreateShaderResourceView(p->whiteTex, &wsd, &p->whiteSRV);
    }

    // SMAA is an optional final pass; a missing shader asset falls back to the
    // original direct-to-backbuffer path instead of preventing the game boot.
    if (!p->CreateSmaa())
        OutputDebugStringA("[SMAA] initialization failed; using normal D3D11 output\n");
    if (!p->CreateFrameInterpolation())
        OutputDebugStringA("[FrameInterpolation] initialization failed; keeping 30 Hz presentation\n");

    // bind game target + set viewport/scissor
    ID3D11RenderTargetView* gameTarget = p->smaaEnabled ? p->smaaSceneRTV : p->rtv;
    p->context->OMSetRenderTargets(1, &gameTarget, p->depthStencilView);
    D3D11_VIEWPORT vp = {};
    vp.Width = (float)p->width; vp.Height = (float)p->height; vp.MaxDepth = 1.0f;
    p->context->RSSetViewports(1, &vp);
    D3D11_RECT sr = { 0, 0, (LONG)p->width, (LONG)p->height };
    p->context->RSSetScissorRects(1, &sr);
    p->context->RSSetState(p->rasterScissor);

    p->ready = TRUE;

    // In borderless fullscreen, render at the monitor's native resolution.
    // The game-space -> backbuffer scale (MarniGetRenderScale = physical/
    // logical) is applied at draw time with POINT sampling, so a native-
    // resolution backbuffer keeps the 2D art crisp. Leaving the backbuffer
    // at the game resolution would make DWM stretch it over the screen-
    // sized window with bilinear filtering, blurring every glyph.
    if (fullScreen) {
        MONITORINFO mi = { sizeof(mi) };
        if (GetMonitorInfoA(MonitorFromWindow(hWnd, MONITOR_DEFAULTTONEAREST), &mi)) {
            int monW = mi.rcMonitor.right - mi.rcMonitor.left;
            int monH = mi.rcMonitor.bottom - mi.rcMonitor.top;
            if (monW >= 320 && monH >= 240 &&
                (monW != (int)p->width || monH != (int)p->height)) {
                ChangeDisplayMode((DWORD)monW, (DWORD)monH, FALSE);
            }
        }
    }

    if (outWidth)  *outWidth  = (int)p->width;
    if (outHeight) *outHeight = (int)p->height;
    return TRUE;
}

// ----------------------------------------------------------------------------
// Local helpers (file-local, all D3D11 stays in this TU)
// =============================================================================

void MarniDX::Destroy()
{
    if (!m_pImpl) return;
    m_pImpl->ReleaseAllTextures();
    m_pImpl->ReleaseAllState();
    m_pImpl->ready = FALSE;
    m_pImpl->fontHandle = MARNI_NULL_HANDLE;
    m_pImpl->fontW = 0;
    m_pImpl->fontH = 0;
}


BOOL MarniDX::IsReady() const { return m_pImpl && m_pImpl->ready; }

void MarniDX::GetBackBufferSize(DWORD* w, DWORD* h) const
{
    if (w) *w = m_pImpl ? m_pImpl->width  : 0;
    if (h) *h = m_pImpl ? m_pImpl->height : 0;
}

int MarniDX::ChangeDisplayMode(DWORD newW, DWORD newH, BOOL fullScreen)
{
    Impl* p = m_pImpl;
    if (!p || !p->ready || !p->swapChain || !p->context) return 0;
    if (newW == 0 || newH == 0) return 0;
    if (newW < 320) newW = 320;
    if (newH < 240) newH = 240;

    p->context->OMSetRenderTargets(0, nullptr, nullptr);
    ID3D11ShaderResourceView* nullSrvs[5] = {};
    p->context->PSSetShaderResources(0, 5, nullSrvs);
    if (p->rtv) { p->rtv->Release(); p->rtv = nullptr; }
    // The depth surface has to be resized with the render target: D3D11 rejects
    // a depth view whose dimensions differ from the colour view, which would
    // silently leave the 3D models with no depth buffer after a resize.
    if (p->depthStencilView) { p->depthStencilView->Release(); p->depthStencilView = nullptr; }
    if (p->depthStencil)     { p->depthStencil->Release();     p->depthStencil     = nullptr; }

    HRESULT hr = p->swapChain->ResizeBuffers(2, newW, newH,
        DXGI_FORMAT_R8G8B8A8_UNORM, 0);
    if (FAILED(hr)) return 0;

    p->width = newW; p->height = newH;
    if (p->frameInterpolation && !p->ResizeFrameInterpolation())
        p->ReleaseFrameInterpolation();
    if (p->smaaEnabled && !p->ResizeSmaa()) p->ReleaseSmaa();
    ID3D11Texture2D* bb = nullptr;
    hr = p->swapChain->GetBuffer(0, __uuidof(ID3D11Texture2D), (void**)&bb);
    if (SUCCEEDED(hr)) {
        p->device->CreateRenderTargetView(bb, nullptr, &p->rtv);
        bb->Release();
    }

    D3D11_TEXTURE2D_DESC ds = {};
    ds.Width            = newW;  ds.Height = newH;
    ds.MipLevels        = 1;     ds.ArraySize = 1;
    ds.Format           = DXGI_FORMAT_D24_UNORM_S8_UINT;
    ds.SampleDesc.Count = 1;
    ds.Usage            = D3D11_USAGE_DEFAULT;
    ds.BindFlags        = D3D11_BIND_DEPTH_STENCIL;
    if (SUCCEEDED(p->device->CreateTexture2D(&ds, nullptr, &p->depthStencil)))
        p->device->CreateDepthStencilView(p->depthStencil, nullptr,
                                          &p->depthStencilView);

    D3D11_VIEWPORT vp = {};
    vp.Width = (float)newW; vp.Height = (float)newH; vp.MaxDepth = 1.0f;
    p->context->RSSetViewports(1, &vp);
    D3D11_RECT sr = { 0, 0, (LONG)newW, (LONG)newH };
    p->context->RSSetScissorRects(1, &sr);
    ID3D11RenderTargetView* gameTarget = p->smaaEnabled ? p->smaaSceneRTV : p->rtv;
    p->context->OMSetRenderTargets(1, &gameTarget, p->depthStencilView);
    return 1;
}

int MarniDX::HandleWindowMessage(HWND hwnd, UINT msg, WPARAM wParam, LPARAM lParam)
{
    Impl* p = m_pImpl;
    if (!p || !p->ready) return 1;
    switch (msg) {
    case WM_SIZE:
        if (!p->swapChain || LOWORD(lParam) == 0) return 1;
        ChangeDisplayMode(LOWORD(lParam), HIWORD(lParam), FALSE);
        return 1;
    default:
        return 1;
    }
    (void)hwnd; (void)wParam;
}

unsigned int MarniDX::QueryVideoMemory(BOOL softwareRenderer) const
{
    if (softwareRenderer) return 0x75bcd15u;
    Impl* p = m_pImpl;
    if (!p || !p->device) return 128u * 1024u * 1024u;

    IDXGIDevice* dxDev = nullptr;
    if (SUCCEEDED(p->device->QueryInterface(__uuidof(IDXGIDevice), (void**)&dxDev))) {
        IDXGIAdapter* ad = nullptr;
        if (SUCCEEDED(dxDev->GetAdapter(&ad))) {
            DXGI_ADAPTER_DESC d;
            HRESULT hr = ad->GetDesc(&d);
            ad->Release();
            dxDev->Release();
            if (SUCCEEDED(hr)) return (unsigned int)(d.DedicatedVideoMemory & 0x7FFFFFFFu);
        } else { dxDev->Release(); }
    }
    return 128u * 1024u * 1024u;
}

// ============================================================================
// Display mode / adapter enumeration (DXGI remains inside this TU)
// ============================================================================
void MarniDX::EnumerateDisplayModes(DisplayModeInfo* outModes, int maxModes,
                                    int* outCount)
{
    Impl* p = m_pImpl;
    int count = 0;
    if (p && p->device && outModes && maxModes > 0) {
        IDXGIDevice* dxDev = nullptr;
        if (SUCCEEDED(p->device->QueryInterface(__uuidof(IDXGIDevice), (void**)&dxDev))) {
            IDXGIAdapter* ad = nullptr;
            if (SUCCEEDED(dxDev->GetAdapter(&ad))) {
                IDXGIOutput* out = nullptr;
                if (SUCCEEDED(ad->EnumOutputs(0, &out))) {
                    UINT num = 0;
                    out->GetDisplayModeList(DXGI_FORMAT_R8G8B8A8_UNORM, 0, &num, nullptr);
                    if (num > 0) {
                        DXGI_MODE_DESC* modes = new DXGI_MODE_DESC[num];
                        out->GetDisplayModeList(DXGI_FORMAT_R8G8B8A8_UNORM, 0, &num, modes);
                        for (UINT i = 0; i < num && count < maxModes; i++) {
                            bool dup = false;
                            for (int j = 0; j < count; j++)
                                if (outModes[j].dwWidth  == modes[i].Width &&
                                    outModes[j].dwHeight == modes[i].Height)
                                { dup = true; break; }
                            if (dup) continue;
                            outModes[count].dwWidth  = modes[i].Width;
                            outModes[count].dwHeight = modes[i].Height;
                            outModes[count].dwBPP    = 32;
                            outModes[count].dwRefreshRate =
                                modes[i].RefreshRate.Numerator /
                                (modes[i].RefreshRate.Denominator ? modes[i].RefreshRate.Denominator : 1);
                            outModes[count].dwFlags = 1; // fullscreen
                            count++;
                        }
                        delete[] modes;
                    }
                    out->Release();
                }
                ad->Release();
            }
            dxDev->Release();
        }
    }
    if (count == 0) {
        // fallback defaults
        const DWORD defs[5][3] = {
            { 640, 480, 0 },  { 800, 600, 1 },  { 1024, 768, 1 },
            { 1280, 720, 1 }, { 1920, 1080, 1 },
        };
        for (int i = 0; i < 5 && i < maxModes; i++) {
            outModes[i].dwWidth = defs[i][0];
            outModes[i].dwHeight = defs[i][1];
            outModes[i].dwBPP    = 32;
            outModes[i].dwRefreshRate = 60;
            outModes[i].dwFlags  = defs[i][2];
            count++;
        }
    }
    if (outCount) *outCount = count;
}

void MarniDX::EnumerateAdapters(D3DRendererInfo* out, int max, int* outCount)
{
    int count = 0;
    IDXGIFactory* fac = nullptr;
    if (SUCCEEDED(CreateDXGIFactory(__uuidof(IDXGIFactory), (void**)&fac))) {
        IDXGIAdapter* ad = nullptr;
        for (UINT i = 0; fac->EnumAdapters(i, &ad) != DXGI_ERROR_NOT_FOUND
                          && count < max; i++) {
            DXGI_ADAPTER_DESC d;
            if (SUCCEEDED(ad->GetDesc(&d)) && out) {
                WideCharToMultiByte(CP_ACP, 0, d.Description, -1,
                    out[count].name, 256, nullptr, nullptr);
                out[count].flags = 1;
                count++;
            }
            ad->Release();
        }
        fac->Release();
    }
    if (count == 0 && out && max > 0) {
        strcpy_s(out[0].name, 256, "Primary Display Adapter");
        out[0].flags = 1;
        count = 1;
    }
    if (outCount) *outCount = count;
}

// ============================================================================
// Per-frame
// ============================================================================
void MarniDX::Clear(float r, float g, float b, float a)
{
    Impl* p = m_pImpl;
    if (!p || !p->context || !p->rtv) return;
    // Presentation modes can leave bars outside the configured viewport. Keep
    // those deterministic during fades: the authored frame paints its own
    // opaque background, while a coloured ClearRenderTargetView would make the
    // side bars flash red/white with title and transition clear colours.
    if (p->presentation != MARNI_PRESENT_STRETCH) {
        r = g = b = 0.0f;
        a = 1.0f;
    }
    // RE1_QA play-test sessions clear to magenta: wherever it shows in a
    // room, the mesh failed to cover the view (a hole, or a camera outside
    // the room) - unambiguous where black is also the art's shadows.
    static const char* qa = std::getenv("RE1_QA");
    if (qa != NULL && qa[0] == '1') {
        r = 1.0f; g = 0.0f; b = 1.0f;
    }
    float c[4] = { r, g, b, a };
    p->context->ClearRenderTargetView(p->smaaEnabled ? p->smaaSceneRTV : p->rtv, c);
    if (p->depthStencilView)
        p->context->ClearDepthStencilView(p->depthStencilView,
            D3D11_CLEAR_DEPTH | D3D11_CLEAR_STENCIL, 1.0f, 0);
}

void MarniDX::SetPresentation(MarniPresentationMode mode, float verticalPan)
{
    if (!m_pImpl) return;
    m_pImpl->presentation = mode;
    m_pImpl->verticalPan = verticalPan;
    if (m_pImpl->context) {
        const D3D11_RECT rect = BuildPresentationScissor(m_pImpl);
        m_pImpl->context->RSSetScissorRects(1, &rect);
    }
}

// Opt-in scripted-test hook (not in the original): RE1_TEST_SHOT_EVERY=N saves
// every Nth presented frame as shotNNNN.ppm in the working directory, up to
// RE1_TEST_SHOT_MAX (default 40). Scripted runs cannot press PrintScreen
// because test keys bypass the window's message loop.
extern char g_testShotName[64];   // ModernCamera.cpp: one named frame on request

static void WriteTestShotPpm(MarniDX* dx, const char* name)
{
    void* pixels = nullptr;
    DWORD w = 0, h = 0;
    if (!dx->CaptureBackbufferToRGBA(&pixels, &w, &h) || !pixels) return;
    if (FILE* f = fopen(name, "wb")) {
        fprintf(f, "P6\n%lu %lu\n255\n", (unsigned long)w, (unsigned long)h);
        const BYTE* px = (const BYTE*)pixels;
        for (DWORD i = 0; i < w * h; ++i) fwrite(px + i * 4, 1, 3, f);
        fclose(f);
    }
    free(pixels);
}

static void SaveTestShot(MarniDX* dx)
{
    if (g_testShotName[0] != 0) {
        WriteTestShotPpm(dx, g_testShotName);
        g_testShotName[0] = 0;
    }
    static const int every = std::getenv("RE1_TEST_SHOT_EVERY")
        ? std::atoi(std::getenv("RE1_TEST_SHOT_EVERY")) : 0;
    static const int maxShots = std::getenv("RE1_TEST_SHOT_MAX")
        ? std::atoi(std::getenv("RE1_TEST_SHOT_MAX")) : 40;
    static int frame = 0, saved = 0;
    if (every <= 0 || saved >= maxShots || (++frame % every) != 0) return;
    void* pixels = nullptr;
    DWORD w = 0, h = 0;
    if (!dx->CaptureBackbufferToRGBA(&pixels, &w, &h) || !pixels) return;
    char name[32];
    snprintf(name, sizeof(name), "shot%04d.ppm", saved++);
    if (FILE* f = fopen(name, "wb")) {
        fprintf(f, "P6\n%lu %lu\n255\n", (unsigned long)w, (unsigned long)h);
        const BYTE* px = (const BYTE*)pixels;
        for (DWORD i = 0; i < w * h; ++i) fwrite(px + i * 4, 1, 3, f);
        fclose(f);
    }
    free(pixels);
}

void MarniDX::Present()
{
    ProfileScope profile(PROFILE_PRESENT);
    Profile_Frame();
    Impl* p = m_pImpl;
    if (!p || !p->swapChain) return;

    p->gpuProfile.mark(p->context, 8);
    if (p->smaaEnabled) p->RenderSmaa();
    p->gpuProfile.mark(p->context, 9);
    p->gpuProfile.end(p->context);
    SaveTestShot(this);
    // Opt-in (RE1_TEST_FPS=1): log presented frames per second every 2 s.
    static const bool fpsLog = std::getenv("RE1_TEST_FPS") != nullptr;
    if (fpsLog) {
        static DWORD start = 0;
        static int frames = 0;
        const DWORD now = GetTickCount();
        if (start == 0) start = now;
        ++frames;
        if (now - start >= 2000) {
            dbg_printf("[fps] %.1f presented/s\n", frames * 1000.0 / (double)(now - start));
            start = now;
            frames = 0;
        }
    }

    if (p->frameInterpolation) {
        // Pose interpolation renders two complete scene passes per 30 Hz
        // simulation tick. Each one consumes one refresh; do not blend the
        // completed images here, because that ghosts moving actors and gives
        // the same pixels to both presentation slots.
        p->swapChain->Present(QaMode_Turbo() ? 0 : 1, 0);
        ID3D11RenderTargetView* gameTarget = p->smaaEnabled ? p->smaaSceneRTV : p->rtv;
        p->context->OMSetRenderTargets(1, &gameTarget, p->depthStencilView);
        return;
    }

    // Do NOT wait on a vblank by default. This engine paces itself in software:
    // the pump limits main_loop to one call per 33 ms (g_dwFrameIntervalMs) and
    // FrameRateGovernor decides which of those frames get presented. A blocking
    // Present puts the display in charge of both instead, and the two fight:
    // with SyncInterval 1 on a 60 Hz panel the real frame period becomes 33.33
    // ms, which the governor measures as 34 often enough to push its target to
    // 101 - inside the 101..103 notch the 104/132 scaling does not cover - which
    // sets g_bFrameSkipDetected, which DISABLES the 33 ms limiter, which lets a
    // burst of frames run at the full 16.7 ms refresh before the average settles
    // and pacing resumes. Measured: 31.6 ms per tick instead of 33, i.e. ~4%
    // fast, oscillating. The original blitted to the window without waiting for
    // a vblank, so its limiter always won.
    p->swapChain->Present(g_bVSync && !QaMode_Turbo() ? 1 : 0, 0);
    ID3D11RenderTargetView* gameTarget = p->smaaEnabled ? p->smaaSceneRTV : p->rtv;
    if (gameTarget) p->context->OMSetRenderTargets(1, &gameTarget, p->depthStencilView);
}

BOOL MarniDX::CapturePoseInterpolationBase()
{
    Impl* p = m_pImpl;
    if (!p || !p->frameInterpolation || !p->frameCurrent || !p->context)
        return FALSE;

    ID3D11Texture2D* source = p->smaaEnabled ? p->smaaScene : nullptr;
    ID3D11Texture2D* backBuffer = nullptr;
    if (source == nullptr) {
        if (FAILED(p->swapChain->GetBuffer(0, __uuidof(ID3D11Texture2D),
                                           (void**)&backBuffer))) return FALSE;
        source = backBuffer;
    }
    p->context->OMSetRenderTargets(0, nullptr, nullptr);
    p->context->CopyResource(p->frameCurrent, source);
    if (backBuffer) backBuffer->Release();
    ID3D11RenderTargetView* gameTarget = p->smaaEnabled ? p->smaaSceneRTV : p->rtv;
    p->context->OMSetRenderTargets(1, &gameTarget, p->depthStencilView);
    return TRUE;
}

BOOL MarniDX::RestorePoseInterpolationBase()
{
    Impl* p = m_pImpl;
    if (!p || !p->frameInterpolation || !p->frameCurrent || !p->context)
        return FALSE;

    ID3D11Texture2D* destination = p->smaaEnabled ? p->smaaScene : nullptr;
    ID3D11Texture2D* backBuffer = nullptr;
    if (destination == nullptr) {
        if (FAILED(p->swapChain->GetBuffer(0, __uuidof(ID3D11Texture2D),
                                           (void**)&backBuffer))) return FALSE;
        destination = backBuffer;
    }
    p->context->OMSetRenderTargets(0, nullptr, nullptr);
    p->context->CopyResource(destination, p->frameCurrent);
    if (backBuffer) backBuffer->Release();
    if (p->depthStencilView)
        p->context->ClearDepthStencilView(p->depthStencilView,
            D3D11_CLEAR_DEPTH, 1.0f, 0);
    ID3D11RenderTargetView* gameTarget = p->smaaEnabled ? p->smaaSceneRTV : p->rtv;
    p->context->OMSetRenderTargets(1, &gameTarget, p->depthStencilView);
    return TRUE;
}

// ============================================================================
// Texture handles
// ============================================================================
MarniHandle MarniDX::CreateTexture(int width, int height, int bpp,
                                   const void* pixelData,
                                   int* outWidth, int* outHeight)
{
    Impl* p = m_pImpl;
    if (!p || !p->device || width <= 0 || height <= 0 || !pixelData)
        return MARNI_NULL_HANDLE;

    DWORD* rgba = ConvertToRGBA8(width, height, bpp, pixelData);
    if (!rgba) return MARNI_NULL_HANDLE;

    D3D11_TEXTURE2D_DESC td = {};
    td.Width           = (UINT)width;
    td.Height          = (UINT)height;
    td.MipLevels       = 1;
    td.ArraySize       = 1;
    td.Format          = DXGI_FORMAT_R8G8B8A8_UNORM;
    td.SampleDesc.Count = 1;
    td.Usage           = D3D11_USAGE_DEFAULT;
    td.BindFlags       = D3D11_BIND_SHADER_RESOURCE;
    D3D11_SUBRESOURCE_DATA sd = {};
    sd.pSysMem     = rgba;
    sd.SysMemPitch = (UINT)width * 4;

    ID3D11Texture2D* tex = nullptr;
    HRESULT hr = p->device->CreateTexture2D(&td, &sd, &tex);
    free(rgba);
    if (FAILED(hr) || !tex) return MARNI_NULL_HANDLE;

    D3D11_SHADER_RESOURCE_VIEW_DESC sdv = {};
    sdv.Format        = DXGI_FORMAT_R8G8B8A8_UNORM;
    sdv.ViewDimension = D3D11_SRV_DIMENSION_TEXTURE2D;
    sdv.Texture2D.MipLevels = 1;
    ID3D11ShaderResourceView* srv = nullptr;
    hr = p->device->CreateShaderResourceView(tex, &sdv, &srv);
    if (FAILED(hr) || !srv) { tex->Release(); return MARNI_NULL_HANDLE; }

    int idx = p->AllocSlot(tex, srv, width, height);
    if (idx == 0) return MARNI_NULL_HANDLE;
    if (outWidth)  *outWidth  = width;
    if (outHeight) *outHeight = height;
    return (MarniHandle)idx;
}

MarniHandle MarniDX::CreateTextureMipmapped(int width, int height, const void* rgbaPixels)
{
    Impl* p = m_pImpl;
    if (!p || !p->device || width <= 0 || height <= 0 || !rgbaPixels)
        return MARNI_NULL_HANDLE;
    UINT support=0;
    if(SUCCEEDED(p->device->CheckFormatSupport(DXGI_FORMAT_R8G8B8A8_UNORM,&support)) &&
       (support&D3D11_FORMAT_SUPPORT_MIP_AUTOGEN)){
        D3D11_TEXTURE2D_DESC td={};td.Width=width;td.Height=height;td.ArraySize=1;
        td.Format=DXGI_FORMAT_R8G8B8A8_UNORM;td.SampleDesc.Count=1;
        td.Usage=D3D11_USAGE_DEFAULT;td.BindFlags=D3D11_BIND_SHADER_RESOURCE|D3D11_BIND_RENDER_TARGET;
        td.MiscFlags=D3D11_RESOURCE_MISC_GENERATE_MIPS;
        ID3D11Texture2D* texture=nullptr;ID3D11ShaderResourceView* view=nullptr;
        if(SUCCEEDED(p->device->CreateTexture2D(&td,nullptr,&texture))){
            if(SUCCEEDED(p->device->CreateShaderResourceView(texture,nullptr,&view))){
                p->context->UpdateSubresource(texture,0,nullptr,rgbaPixels,(UINT)width*4,0);
                p->context->GenerateMips(view);
                return (MarniHandle)p->AllocSlot(texture,view,width,height);
            }
            texture->Release();
        }
    }
    const std::vector<MarniMipLevel> levels =
        MarniBuildMipChain(width, height, (const unsigned char*)rgbaPixels);
    std::vector<D3D11_SUBRESOURCE_DATA> data(levels.size());
    for (size_t i = 0; i < levels.size(); ++i) {
        data[i].pSysMem = levels[i].rgba.data();
        data[i].SysMemPitch = (UINT)levels[i].width * 4;
    }
    D3D11_TEXTURE2D_DESC td = {};
    td.Width            = (UINT)width;
    td.Height           = (UINT)height;
    td.MipLevels        = (UINT)levels.size();
    td.ArraySize        = 1;
    td.Format           = DXGI_FORMAT_R8G8B8A8_UNORM;
    td.SampleDesc.Count = 1;
    td.Usage            = D3D11_USAGE_IMMUTABLE;
    td.BindFlags        = D3D11_BIND_SHADER_RESOURCE;
    ID3D11Texture2D* tex = nullptr;
    HRESULT hr = p->device->CreateTexture2D(&td, data.data(), &tex);
    if (FAILED(hr) || !tex) return MARNI_NULL_HANDLE;

    D3D11_SHADER_RESOURCE_VIEW_DESC sdv = {};
    sdv.Format        = DXGI_FORMAT_R8G8B8A8_UNORM;
    sdv.ViewDimension = D3D11_SRV_DIMENSION_TEXTURE2D;
    sdv.Texture2D.MipLevels = (UINT)levels.size();
    ID3D11ShaderResourceView* srv = nullptr;
    hr = p->device->CreateShaderResourceView(tex, &sdv, &srv);
    if (FAILED(hr) || !srv) { tex->Release(); return MARNI_NULL_HANDLE; }

    int idx = p->AllocSlot(tex, srv, width, height);
    if (idx == 0) return MARNI_NULL_HANDLE;
    return (MarniHandle)idx;
}

void MarniDX::MarkSmooth(MarniHandle tex)
{
    if (m_pImpl && (int)tex > 0 && (int)tex < MARNI_MAX_TEXTURES) m_pImpl->slots[(int)tex].smooth = true;
}

MarniHandle MarniDX::CreateTextureCompressed(int width, int height, int format, int mipCount,
                                             const void* blocks, unsigned int bytes)
{
    Impl* p = m_pImpl;
    if (!p || !p->device || width <= 0 || height <= 0 || mipCount <= 0 || mipCount > 16 || !blocks) return MARNI_NULL_HANDLE;
    if (format != 1 && format != 3) return MARNI_NULL_HANDLE;
    const unsigned int blockBytes = format == 1 ? 8 : 16;
    std::vector<D3D11_SUBRESOURCE_DATA> data((size_t)mipCount);
    const unsigned char* cursor = (const unsigned char*)blocks;
    unsigned int used = 0;
    for (int level = 0; level < mipCount; ++level) {
        const int w = std::max(1, width >> level), h = std::max(1, height >> level);
        const unsigned int pitch = (unsigned int)((w + 3) / 4) * blockBytes;
        const unsigned int size = pitch * (unsigned int)((h + 3) / 4);
        if (used + size > bytes) return MARNI_NULL_HANDLE;
        data[level].pSysMem = cursor + used;
        data[level].SysMemPitch = pitch;
        data[level].SysMemSlicePitch = size;
        used += size;
    }
    D3D11_TEXTURE2D_DESC td = {};
    td.Width = (UINT)width; td.Height = (UINT)height; td.MipLevels = (UINT)mipCount; td.ArraySize = 1;
    td.Format = format == 1 ? DXGI_FORMAT_BC1_UNORM : DXGI_FORMAT_BC3_UNORM;
    td.SampleDesc.Count = 1; td.Usage = D3D11_USAGE_IMMUTABLE; td.BindFlags = D3D11_BIND_SHADER_RESOURCE;
    ID3D11Texture2D* tex = nullptr;
    if (FAILED(p->device->CreateTexture2D(&td, data.data(), &tex)) || !tex) return MARNI_NULL_HANDLE;
    D3D11_SHADER_RESOURCE_VIEW_DESC sdv = {};
    sdv.Format = td.Format; sdv.ViewDimension = D3D11_SRV_DIMENSION_TEXTURE2D; sdv.Texture2D.MipLevels = (UINT)mipCount;
    ID3D11ShaderResourceView* srv = nullptr;
    if (FAILED(p->device->CreateShaderResourceView(tex, &sdv, &srv)) || !srv) { tex->Release(); return MARNI_NULL_HANDLE; }
    const int idx = p->AllocSlot(tex, srv, width, height);
    return idx == 0 ? MARNI_NULL_HANDLE : (MarniHandle)idx;
}

// Port addition: bounded uploads into an unpublished texture; publish by
// replacing the stable preview slot only after all rows/mips are ready.
MarniHandle MarniDX::BeginTextureUpload(int width,int height){
    Impl* p=m_pImpl;if(!p || !p->device || width<=0 || height<=0)return 0;
    int levels=1;for(int n=std::max(width,height);n>1;n/=2)++levels;
    D3D11_TEXTURE2D_DESC td={};td.Width=width;td.Height=height;td.MipLevels=levels;td.ArraySize=1;td.Format=DXGI_FORMAT_R8G8B8A8_UNORM;
    td.SampleDesc.Count=1;td.Usage=D3D11_USAGE_DEFAULT;td.BindFlags=D3D11_BIND_SHADER_RESOURCE;
    ID3D11Texture2D* texture=nullptr;ID3D11ShaderResourceView* view=nullptr;
    if(FAILED(p->device->CreateTexture2D(&td,nullptr,&texture)))return 0;
    if(FAILED(p->device->CreateShaderResourceView(texture,nullptr,&view))){texture->Release();return 0;}
    return (MarniHandle)p->AllocSlot(texture,view,width,height);
}
bool MarniDX::UploadTextureRows(MarniHandle handle,int level,int y,int rows,const void* pixels){
    Impl* p=m_pImpl;if(!p || handle<=0 || handle>=MARNI_MAX_TEXTURES || !p->slots[handle].tex || !pixels)return false;
    auto& s=p->slots[handle];int levels=1;for(int n=std::max(s.width,s.height);n>1;n/=2)++levels;
    if(level<0 || level>=levels)return false;const int w=std::max(1,s.width>>level),h=std::max(1,s.height>>level);
    if(y<0 || rows<=0 || y>h || rows>h-y)return false;
    D3D11_BOX box={0,(UINT)y,0,(UINT)w,(UINT)(y+rows),1};
    p->context->UpdateSubresource(s.tex,level,&box,pixels,(UINT)w*4,0);return true;
}
bool MarniDX::ReplaceTexture(MarniHandle destination,MarniHandle prepared){
    Impl* p=m_pImpl;if(!p || destination<=0 || prepared<=0 || destination>=MARNI_MAX_TEXTURES || prepared>=MARNI_MAX_TEXTURES || destination==prepared || !p->slots[prepared].tex)return false;
    p->ReleaseSlot(destination);p->slots[destination]=p->slots[prepared];p->slots[prepared]=TexSlot();return true;
}

MarniHandle MarniDX::CreateTextureFromBits(CMarniBits* bits)
{
    if (!bits) return MARNI_NULL_HANDLE;
    // The bits surface is RGBA host memory laid out in m_pitch rows. We
    // re-interleave via the existing ConvertToRGBA8 path by treating the
    // surface as 32-bit RGBA.
    int w = (int)bits->m_width;
    int h = (int)bits->m_height;
    if (w <= 0 || h <= 0 || bits->m_bitDepth != 32) return MARNI_NULL_HANDLE;
    return CreateTexture(w, h, 32, bits->m_pPixelData, nullptr, nullptr);
}

BOOL MarniDX::UpdateTexturePixels(MarniHandle tex, const void* pixelData,
                                  int width, int height, int bpp)
{
    Impl* p = m_pImpl;
    if (!p || !p->context || !pixelData) return FALSE;
    if (tex <= 0 || tex >= MARNI_MAX_TEXTURES) return FALSE;
    TexSlot& t = p->slots[tex];
    if (!t.tex) return FALSE;
    if (width != t.width || height != t.height) return FALSE;

    // Convert the source to RGBA8 and upload via an staging update subrect.
    DWORD* rgba = ConvertToRGBA8(width, height, bpp, pixelData);
    if (!rgba) return FALSE;

    // UpdateSubresource expects contiguous rows of the source format. Since
    // our texture is already R8G8B8A8, write the converted buffer directly.
    D3D11_BOX dstBox = { 0, 0, 0, (UINT)width, (UINT)height, 1 };
    p->context->UpdateSubresource(t.tex, 0, &dstBox, rgba, (UINT)width * 4, 0);
    free(rgba);
    return TRUE;
}

void MarniDX::GetTextureSize(MarniHandle tex, int* w, int* h) const
{
    Impl* p = m_pImpl;
    if (!p || tex <= 0 || tex >= MARNI_MAX_TEXTURES) { if (w)*w=0; if(h)*h=0; return; }
    const TexSlot& t = p->slots[tex];
    if (w) *w = t.width;
    if (h) *h = t.height;
}

void MarniDX::DestroyTexture(MarniHandle tex)
{
    Impl* p = m_pImpl;
    if (!p) return;
    if ((int)tex <= 0 || (int)tex >= MARNI_MAX_TEXTURES) return;
    p->ReleaseSlot((int)tex);
    // Clear font cache if it pointed here.
    if (p->fontHandle == tex) {
        p->fontHandle = MARNI_NULL_HANDLE; p->fontW = 0; p->fontH = 0;
    }
}

MarniHandle MarniDX::WhiteTexture() const
{
    // DrawQuadInternal already maps MARNI_NULL_HANDLE to the internal white
    // SRV, so callers that need an explicit "white" handle can pass zero and
    // get the same result. This accessor returns the sentinel directly.
    return MARNI_NULL_HANDLE;
}

// ============================================================================
// Drawing
// ============================================================================
static ID3D11SamplerState* PickSampler(MarniDX::Impl* p, MarniSampler sampler)
{
    switch (sampler) {
    case MARNI_SAMPLER_POINT:        return p->sampPoint;
    case MARNI_SAMPLER_POINT_BASE:   return p->sampPointBase;
    case MARNI_SAMPLER_LINEAR_WRAP:  return p->sampLinearWrap;
    case MARNI_SAMPLER_LINEAR_ANISO: return p->sampLinearAniso;
    default:                         return p->sampLinear;
    }
}

static void DrawQuadInternal(MarniDX::Impl* p, const QuadVertex verts[6],
                             MarniHandle tex, MarniSampler sampler, MarniBlend blend)
{
    if (!p || !p->context || !p->quadVB || !p->spriteCB || !p->quadVS
        || !p->quadPS || !p->quadLayout) return;

    D3D11_MAPPED_SUBRESOURCE m = {};
    if (FAILED(p->context->Map(p->quadVB, 0, D3D11_MAP_WRITE_DISCARD, 0, &m)))
        return;
    memcpy(m.pData, verts, sizeof(QuadVertex) * 6);
    p->context->Unmap(p->quadVB, 0);

    SpriteConstantBuffer cb;
    // Y-down ortho (screen-space): origin top-left, +Y goes down.
    // bottom=height, top=0 so that pos.y=0 -> NDC +1 (top) and
    // pos.y=height -> NDC -1 (bottom). Without this swap the image
    // is rendered vertically flipped.
    BuildPresentationMatrix(&cb.mvp[0][0], p);
    D3D11_MAPPED_SUBRESOURCE cm = {};
    if (SUCCEEDED(p->context->Map(p->spriteCB, 0, D3D11_MAP_WRITE_DISCARD, 0, &cm))) {
        memcpy(cm.pData, &cb, sizeof(cb));
        p->context->Unmap(p->spriteCB, 0);
    }

    UINT stride = sizeof(QuadVertex), offset = 0;
    p->context->IASetVertexBuffers(0, 1, &p->quadVB, &stride, &offset);
    p->context->IASetInputLayout(p->quadLayout);
    p->context->IASetPrimitiveTopology(D3D11_PRIMITIVE_TOPOLOGY_TRIANGLELIST);
    p->context->VSSetShader(p->quadVS, nullptr, 0);
    p->context->VSSetConstantBuffers(0, 1, &p->spriteCB);
    p->context->PSSetShader(p->quadPS, nullptr, 0);

    ID3D11ShaderResourceView* srv = nullptr;
    if ((int)tex > 0 && (int)tex < MARNI_MAX_TEXTURES)
        srv = p->slots[tex].srv;
    if (!srv) srv = p->whiteSRV;
    if (!srv) return; // no fallback at all -- skip
    p->context->PSSetShaderResources(0, 1, &srv);

    ID3D11SamplerState* s = PickSampler(p, sampler);
    if (!s) s = p->sampLinear;
    p->context->PSSetSamplers(0, 1, &s);

    ID3D11BlendState* bs = p->blendAlpha;
    if (blend == MARNI_BLEND_ADD)       bs = p->blendAdd;
    else if (blend == MARNI_BLEND_DETAIL) bs = p->blendDetail;
    else if (blend == MARNI_BLEND_DISABLE) bs = p->blendDisabled;
    if (!bs) bs = p->blendAlpha;
    float bf[4] = { 1.0f, 1.0f, 1.0f, 1.0f };
    p->context->OMSetBlendState(bs, bf, 0xFFFFFFFFu);

    if (p->depthDisabled)
        p->context->OMSetDepthStencilState(p->depthDisabled, 0);

    p->context->Draw(6, 0);
}

void MarniDX::DrawSprite(float x, float y, float w, float h,
                         float u0, float v0, float u1, float v1,
                         DWORD color, MarniHandle tex,
                         MarniSampler sampler, MarniBlend blend)
{
    Impl* p = m_pImpl;
    if (!p || !p->ready) return;
    float r = ((color >> 16) & 0xFF) / 255.0f;
    float g = ((color >> 8)  & 0xFF) / 255.0f;
    float b = ( color        & 0xFF) / 255.0f;
    float a = ((color >> 24) & 0xFF) / 255.0f;

    float x1 = x + w, y1 = y + h;
    QuadVertex verts[6] = {
        { x,  y,  u0, v0, r, g, b, a },
        { x1, y,  u1, v0, r, g, b, a },
        { x,  y1, u0, v1, r, g, b, a },
        { x,  y1, u0, v1, r, g, b, a },
        { x1, y,  u1, v0, r, g, b, a },
        { x1, y1, u1, v1, r, g, b, a },
    };
    if (sampler == MARNI_SAMPLER_POINT && (int)tex > 0 && (int)tex < MARNI_MAX_TEXTURES &&
        p->slots[(int)tex].smooth) sampler = MARNI_SAMPLER_LINEAR_ANISO;
    DrawQuadInternal(p, verts, tex, sampler, blend);
}

void MarniDX::DrawTriangles(const float* verts, int triCount, MarniHandle tex,
                            MarniSampler sampler, MarniBlend blend)
{
    Impl* p = m_pImpl;
    if (!p || !p->ready || !verts || triCount <= 0) return;
    // quadVB capacity: 6 verts * 512 sprites = 3072 verts = 1024 triangles
    if (triCount > 1024) triCount = 1024;
    // DrawTriangles shares the quad pipeline: same vertex layout, same ortho
    // MVP, but an arbitrary triangle count instead of the fixed 2-tri quad.
    if (!p->context || !p->quadVB || !p->spriteCB || !p->quadVS
        || !p->quadPS || !p->quadLayout) return;

    D3D11_MAPPED_SUBRESOURCE m = {};
    if (FAILED(p->context->Map(p->quadVB, 0, D3D11_MAP_WRITE_DISCARD, 0, &m)))
        return;
    memcpy(m.pData, verts, sizeof(QuadVertex) * 3 * (size_t)triCount);
    p->context->Unmap(p->quadVB, 0);

    SpriteConstantBuffer cb;
    BuildPresentationMatrix(&cb.mvp[0][0], p);
    D3D11_MAPPED_SUBRESOURCE cm = {};
    if (SUCCEEDED(p->context->Map(p->spriteCB, 0, D3D11_MAP_WRITE_DISCARD, 0, &cm))) {
        memcpy(cm.pData, &cb, sizeof(cb));
        p->context->Unmap(p->spriteCB, 0);
    }

    UINT stride = sizeof(QuadVertex), offset = 0;
    p->context->IASetVertexBuffers(0, 1, &p->quadVB, &stride, &offset);
    p->context->IASetInputLayout(p->quadLayout);
    p->context->IASetPrimitiveTopology(D3D11_PRIMITIVE_TOPOLOGY_TRIANGLELIST);
    p->context->VSSetShader(p->quadVS, nullptr, 0);
    p->context->VSSetConstantBuffers(0, 1, &p->spriteCB);
    p->context->PSSetShader(p->quadPS, nullptr, 0);

    ID3D11ShaderResourceView* srv = nullptr;
    if ((int)tex > 0 && (int)tex < MARNI_MAX_TEXTURES)
        srv = p->slots[tex].srv;
    if (!srv) srv = p->whiteSRV;
    if (!srv) return;
    p->context->PSSetShaderResources(0, 1, &srv);

    ID3D11SamplerState* s = PickSampler(p, sampler);
    if (!s) s = p->sampLinear;
    p->context->PSSetSamplers(0, 1, &s);

    ID3D11BlendState* bs = p->blendAlpha;
    if (blend == MARNI_BLEND_ADD)       bs = p->blendAdd;
    else if (blend == MARNI_BLEND_DETAIL) bs = p->blendDetail;
    else if (blend == MARNI_BLEND_DISABLE) bs = p->blendDisabled;
    if (!bs) bs = p->blendAlpha;
    float bf[4] = { 1.0f, 1.0f, 1.0f, 1.0f };
    p->context->OMSetBlendState(bs, bf, 0xFFFFFFFFu);

    if (p->depthDisabled)
        p->context->OMSetDepthStencilState(p->depthDisabled, 0);

    p->context->Draw((UINT)(triCount * 3), 0);
}

void MarniDX::DrawTriangles3D(const float* verts, int triCount, MarniHandle tex,
                              MarniSampler sampler, MarniBlend blend,
                              bool depthWrite, bool modernLit)
{
    Impl* p = m_pImpl;
    if (!p || !p->ready || !verts || triCount <= 0) return;
    if (triCount > 1024) triCount = 1024;
    if (!p->context || !p->model3DVB || !p->spriteCB || !p->model3DVS
        || !p->quadPS || !p->model3DLayout) return;

    D3D11_MAPPED_SUBRESOURCE m = {};
    if (FAILED(p->context->Map(p->model3DVB, 0, D3D11_MAP_WRITE_DISCARD, 0, &m)))
        return;
    memcpy(m.pData, verts, sizeof(Model3DVertex) * 3 * (size_t)triCount);
    p->context->Unmap(p->model3DVB, 0);

    SpriteConstantBuffer cb;
    BuildPresentationMatrix(&cb.mvp[0][0], p);
    D3D11_MAPPED_SUBRESOURCE cm = {};
    if (SUCCEEDED(p->context->Map(p->spriteCB, 0, D3D11_MAP_WRITE_DISCARD, 0, &cm))) {
        memcpy(cm.pData, &cb, sizeof(cb));
        p->context->Unmap(p->spriteCB, 0);
    }

    UINT stride = sizeof(Model3DVertex), offset = 0;
    p->context->IASetVertexBuffers(0, 1, &p->model3DVB, &stride, &offset);
    p->context->IASetInputLayout(p->model3DLayout);
    p->context->IASetPrimitiveTopology(D3D11_PRIMITIVE_TOPOLOGY_TRIANGLELIST);
    p->context->VSSetShader(p->model3DVS, nullptr, 0);
    p->context->VSSetConstantBuffers(0, 1, &p->spriteCB);
    if(modernLit && p->modernWorld && !p->modernProjectedPS){
        std::string source=ModernProjectedPS(false);ID3DBlob* b=nullptr,*e=nullptr;
        HRESULT hr=D3DCompile(source.data(),source.size(),"ModernProjectedPS",nullptr,nullptr,"main","ps_4_0",0,0,&b,&e);
        if(FAILED(hr))hr=CachedModernShader(kModernProjectedPS,sizeof(kModernProjectedPS),&b);
        if(e)e->Release();if(SUCCEEDED(hr))p->device->CreatePixelShader(b->GetBufferPointer(),b->GetBufferSize(),nullptr,&p->modernProjectedPS);if(b)b->Release();
    }
    p->context->PSSetShader(modernLit && p->modernWorld && p->modernProjectedPS?p->modernProjectedPS:p->quadPS, nullptr, 0);

    ID3D11ShaderResourceView* srv = nullptr;
    if ((int)tex > 0 && (int)tex < MARNI_MAX_TEXTURES)
        srv = p->slots[tex].srv;
    if (!srv) srv = p->whiteSRV;
    if (!srv) return;
    p->context->PSSetShaderResources(0, 1, &srv);

    ID3D11SamplerState* s = PickSampler(p, sampler);
    if (!s) s = p->sampLinear;
    p->context->PSSetSamplers(0, 1, &s);

    ID3D11BlendState* bs = p->blendAlpha;
    if (blend == MARNI_BLEND_ADD)       bs = p->blendAdd;
    else if (blend == MARNI_BLEND_DETAIL) bs = p->blendDetail;
    else if (blend == MARNI_BLEND_DISABLE) bs = p->blendDisabled;
    if (!bs) bs = p->blendAlpha;
    float bf[4] = { 1.0f, 1.0f, 1.0f, 1.0f };
    p->context->OMSetBlendState(bs, bf, 0xFFFFFFFFu);

    // depthWrite=false: translucent geometry (water, glass - record +0x68
    // alpha < 1). Test against what is already in the buffer but never write:
    // the original's alpha-blended D3D7 primitives ran with ZWRITEOFF too.
    // Writing would hide the fade polys (ground shadows / blood pools) that
    // sit BEHIND such surfaces - e.g. every shadow under room40E0's water -
    // and would poison the buffer for the far-to-near painter walk around it.
    ID3D11DepthStencilState* ds = depthWrite ? p->depthEnabled : p->depthTestNoWrite;
    if (ds)
        p->context->OMSetDepthStencilState(ds, 0);

    p->context->Draw((UINT)(triCount * 3), 0);

    // Leave the pipeline in the 2D state the rest of the renderer expects.
    if (p->depthDisabled)
        p->context->OMSetDepthStencilState(p->depthDisabled, 0);
}


// Port addition: immutable dense TMD meshes. Handles never repeat across a
// Destroy/Create cycle, so a stale viewport cannot select a recycled buffer.
static int s_nextDenseModelHandle = 1;
struct DenseModelConstants {
    float presentation[16], matrix[16];
    float direction[3][4], color[3][4], ambient[4], tint[4], flatNormal[4];
    float projection[4], clip[4], mode[4];
};
static_assert(sizeof(DenseModelConstants) == 320, "Dense model shader constant layout");
// Wine8's bundled HLSL compiler cannot parse geometry shaders or control
// flow. Each immutable triangle supplies its three positions to every corner;
// this VS rejects all three corners together, matching the CPU packet rule.
static const char* kDenseModelShader = R"(
cbuffer DenseCB : register(b0) {
 row_major float4x4 presentation;
 column_major float4x4 model;
 float4 direction[3]; float4 lightColor[3];
 float4 ambient; float4 tint; float4 flatNormal;
 float4 projection; float4 clipping; float4 mode;
};
struct VIn { float3 pos:POSITION; float3 normal:NORMAL; float3 color:COLOR0; float2 uv:TEXCOORD0; float3 a:POSITION1; float3 b:POSITION2; float3 c:POSITION3; };
struct VOut { float4 pos:SV_Position; float2 tex:TEXCOORD0; float4 col:COLOR0; float depth:TEXCOORD1; float3 world:TEXCOORD4; float3 worldNormal:TEXCOORD5; float3 albedo:COLOR1; };
VOut vsMain(VIn i) {
 VOut o;
 float3 v=mul(model,float4(i.pos,1)).xyz;
 float3 ta=mul(model,float4(i.a,1)).xyz;
 float3 tb=mul(model,float4(i.b,1)).xyz;
 float3 tc=mul(model,float4(i.c,1)).xyz;
 float meanZ=(ta.z+tb.z+tc.z)*(1.0/3.0);
 float iza=projection.x/max(ta.z,1e-4),izb=projection.x/max(tb.z,1e-4),izc=projection.x/max(tc.z,1e-4);
 float2 a=float2(projection.w+ta.x*iza*projection.y,clipping.x-ta.y*iza*projection.z);
 float2 b=float2(projection.w+tb.x*izb*projection.y,clipping.x-tb.y*izb*projection.z);
 float2 c=float2(projection.w+tc.x*izc*projection.y,clipping.x-tc.y*izc*projection.z);
 float area=(b.x-a.x)*(c.y-a.y)-(c.x-a.x)*(b.y-a.y);
 float valid=step(clipping.y,min(ta.z,min(tb.z,tc.z)))*step(clipping.z,meanZ)*(1-step(clipping.w,meanZ))*(1-step(area,0));
 float z=max(v.z,1e-4);
 float iz=projection.x/z;
 float sx=projection.w+v.x*iz*projection.y;
 float sy=clipping.x-v.y*iz*projection.z;
 float4 p=mul(float4(sx,sy,0,1),presentation);
 float depth=saturate((v.z-1.0)*(1.0/131071.0));
 o.pos=lerp(float4(0,0,-1,1),float4(p.xy*z,depth*z,z),valid);o.depth=depth;o.tex=i.uv;
 float hasNormal=float(i.normal.x!=0 || i.normal.y!=0 || i.normal.z!=0);
 float3 n=mul((float3x3)model,lerp(flatNormal.xyz,i.normal,hasNormal));
 float3 rgb=ambient.xyz;
 rgb+=max(-dot(n,direction[0].xyz),0)*lightColor[0].xyz;
 rgb+=max(-dot(n,direction[1].xyz),0)*lightColor[1].xyz;
 rgb+=max(-dot(n,direction[2].xyz),0)*lightColor[2].xyz;
 rgb=min(rgb,float3(1,1,1))*i.color*tint.xyz;
 float hasTint=float(tint.x!=0 || tint.y!=0 || tint.z!=0);
 float3 unlitColor=lerp(i.color,tint.xyz,hasTint);
 o.world=mlCamera[0].xyz+mlCamera[1].xyz*v.x-mlCamera[2].xyz*v.y+mlCamera[3].xyz*v.z;
 o.worldNormal=mlCamera[1].xyz*n.x-mlCamera[2].xyz*n.y+mlCamera[3].xyz*n.z;
 o.albedo=i.color*tint.xyz;
 o.col=float4(lerp(rgb,unlitColor,step(.5,mode.x)),1);return o;
}
)";
static bool EnsureDenseModelPipeline(MarniDX::Impl* p)
{
    if (p->denseTried)
    {
        return p->denseVS && p->denseLayout && p->denseCB;
    }
    p->denseTried = true;
    ID3DBlob *vs = nullptr, *error = nullptr;
    const std::string source=ModernLightingShader(false)+kDenseModelShader;
    HRESULT hr = D3DCompile(source.data(), source.size(), "DenseModel", nullptr,
                            nullptr, "vsMain", "vs_4_0", D3DCOMPILE_ENABLE_STRICTNESS, 0, &vs, &error);
    if(FAILED(hr))hr=CachedModernShader(kModernModelVS,sizeof(kModernModelVS),&vs);
    if (error && FAILED(hr))
    {
        fprintf(stderr, "[gpu-models] VS compiler: %s\n", (char*)error->GetBufferPointer());
        OutputDebugStringA((char*)error->GetBufferPointer());
        error->Release();error=nullptr;
    }
    if(error){error->Release();error=nullptr;}
    if (FAILED(hr))
    {
        fprintf(stderr, "[gpu-models] VS compile failed HRESULT=0x%08lx\n", (unsigned long)hr);
        return false;
    }
    const std::string pixel=ModernLightingShader(false)+R"(
Texture2D image:register(t0);SamplerState imageSampler:register(s0);
struct In {float4 pos:SV_Position;float2 tex:TEXCOORD0;float4 col:COLOR0;float depth:TEXCOORD1;float3 world:TEXCOORD4;float3 worldNormal:TEXCOORD5;float3 albedo:COLOR1;};
struct Out {float4 color:SV_Target;float depth:SV_Depth;};
Out main(In i){Out o;float4 t=image.Sample(imageSampler,i.tex);o.color=t*i.col;
if(mlEnv.x>.5)o.color.rgb=mlShade(t.rgb*i.albedo,i.world,i.worldNormal,1,0,mlCamera[0].xyz,1);
o.depth=i.depth;return o;}
)";
    ID3DBlob* ps=nullptr;error=nullptr;
    HRESULT phr=D3DCompile(pixel.data(),pixel.size(),"ModernModelPS",nullptr,nullptr,"main","ps_4_0",D3DCOMPILE_ENABLE_STRICTNESS,0,&ps,&error);
    if(FAILED(phr))phr=CachedModernShader(kModernModelPS,sizeof(kModernModelPS),&ps);
    if(FAILED(phr)){fprintf(stderr,"[modern-light] model PS: %s\n",error?(char*)error->GetBufferPointer():"?");if(error)error->Release();vs->Release();return false;}
    p->device->CreatePixelShader(ps->GetBufferPointer(),ps->GetBufferSize(),nullptr,&p->modernModelPS);ps->Release();if(error)error->Release();
    D3D11_INPUT_ELEMENT_DESC layout[] =
    {
        {"POSITION", 0, DXGI_FORMAT_R32G32B32_FLOAT, 0, 0, D3D11_INPUT_PER_VERTEX_DATA, 0},
        {"NORMAL", 0, DXGI_FORMAT_R32G32B32_FLOAT, 0, 12, D3D11_INPUT_PER_VERTEX_DATA, 0},
        {"COLOR", 0, DXGI_FORMAT_R32G32B32_FLOAT, 0, 24, D3D11_INPUT_PER_VERTEX_DATA, 0},
        {"TEXCOORD", 0, DXGI_FORMAT_R32G32_FLOAT, 0, 36, D3D11_INPUT_PER_VERTEX_DATA, 0},
        {"POSITION", 1, DXGI_FORMAT_R32G32B32_FLOAT, 0, 44, D3D11_INPUT_PER_VERTEX_DATA, 0},
        {"POSITION", 2, DXGI_FORMAT_R32G32B32_FLOAT, 0, 56, D3D11_INPUT_PER_VERTEX_DATA, 0},
        {"POSITION", 3, DXGI_FORMAT_R32G32B32_FLOAT, 0, 68, D3D11_INPUT_PER_VERTEX_DATA, 0}
    };
    bool ok = true;
    hr = p->device->CreateVertexShader(vs->GetBufferPointer(), vs->GetBufferSize(), nullptr,
                                       &p->denseVS);
    if (FAILED(hr))
    {
        fprintf(stderr, "[gpu-models] CreateVertexShader failed HRESULT=0x%08lx\n", (unsigned long)hr);
        ok = false;
    }
    if (ok)
    {
        hr = p->device->CreateInputLayout(layout, 7, vs->GetBufferPointer(), vs->GetBufferSize(),
                                          &p->denseLayout);
        if (FAILED(hr))
        {
            fprintf(stderr, "[gpu-models] CreateInputLayout failed HRESULT=0x%08lx\n", (unsigned long)hr);
            ok = false;
        }
    }
    vs->Release();
    D3D11_BUFFER_DESC cb = {};
    cb.ByteWidth = sizeof(DenseModelConstants);
    cb.Usage = D3D11_USAGE_DYNAMIC;
    cb.BindFlags = D3D11_BIND_CONSTANT_BUFFER;
    cb.CPUAccessFlags = D3D11_CPU_ACCESS_WRITE;
    if (ok)
    {
        hr = p->device->CreateBuffer(&cb, nullptr, &p->denseCB);
        if (FAILED(hr))
        {
            fprintf(stderr, "[gpu-models] CreateBuffer(constants) failed HRESULT=0x%08lx\n", (unsigned long)hr);
            ok = false;
        }
    }
    return ok;
}

int MarniDX::CreateModelMesh(const float* vertices, unsigned int vertexCount, const WORD* indices,
                             unsigned int indexCount)
{
    Impl* p = m_pImpl;
    if (!p || !p->ready || !vertices || !indices || vertexCount < 3 || vertexCount > 65535 ||
            indexCount < 3 || indexCount % 3 || indexCount > 1572864 || s_nextDenseModelHandle == INT_MAX ||
            !EnsureDenseModelPipeline(p))
    {
        return 0;
    }
    for (unsigned int i = 0; i < indexCount; ++i)
        if (indices[i] >= vertexCount)
        {
            return 0;
        }
// Expand once, preserving the indexed primitive order. All corners receive
// the same triangle positions for bit-identical whole-triangle rejection.
    std::vector<float> expanded;
    std::vector<unsigned int> expandedIndices;
    try
    {
        expanded.resize((size_t)indexCount * 20);
        expandedIndices.resize(indexCount);
    }
    catch (const std::bad_alloc&)
    {
        fprintf(stderr, "[gpu-models] Immutable mesh staging allocation failed\n");
        return 0;
    }
    for (unsigned int triangle = 0; triangle < indexCount; triangle += 3)
    {
        for (unsigned int corner = 0; corner < 3; ++corner)
        {
            float* out = &expanded[(size_t)(triangle + corner) * 20];
            memcpy(out, vertices + (size_t)indices[triangle + corner] * 11, 44);
            for (unsigned int k = 0; k < 3; ++k)
            {
                memcpy(out + 11 + k * 3, vertices + (size_t)indices[triangle + k] * 11, 12);
            }
            expandedIndices[triangle + corner] = triangle + corner;
        }
    }
    Impl::ModelMesh mesh = {s_nextDenseModelHandle++, nullptr, nullptr, indexCount};
    D3D11_BUFFER_DESC bd = {};
    bd.Usage = D3D11_USAGE_IMMUTABLE;
    bd.BindFlags = D3D11_BIND_VERTEX_BUFFER;
    bd.ByteWidth = indexCount * 80;
    D3D11_SUBRESOURCE_DATA data = {};
    data.pSysMem = expanded.data();
    HRESULT hr = p->device->CreateBuffer(&bd, &data, &mesh.vertices);
    if (FAILED(hr))
    {
        fprintf(stderr, "[gpu-models] CreateBuffer(vertices) failed HRESULT=0x%08lx\n", (unsigned long)hr);
        return 0;
    }
    bd.BindFlags = D3D11_BIND_INDEX_BUFFER;
    bd.ByteWidth = indexCount * sizeof(unsigned int);
    data.pSysMem = expandedIndices.data();
    hr = p->device->CreateBuffer(&bd, &data, &mesh.indices);
    if (FAILED(hr))
    {
        fprintf(stderr, "[gpu-models] CreateBuffer(indices) failed HRESULT=0x%08lx\n", (unsigned long)hr);
        mesh.vertices->Release();
        return 0;
    }
    try
    {
        p->models.push_back(mesh);
    }
    catch (const std::bad_alloc&)
    {
        mesh.vertices->Release();
        mesh.indices->Release();
        fprintf(stderr, "[gpu-models] Mesh handle allocation failed\n");
        return 0;
    }
    return mesh.handle;
}

void MarniDX::ReleaseModelMesh(int handle)
{
    Impl* p = m_pImpl;
    if (!p)
    {
        return;
    }
    for (auto i = p->models.begin(); i != p->models.end(); ++i)
        if (i->handle == handle)
        {
            i->vertices->Release();
            i->indices->Release();
            p->models.erase(i);
            return;
        }
}

bool MarniDX::HasModelMesh(int handle) const
{
    if (!m_pImpl || !m_pImpl->ready)
    {
        return false;
    }
    for (const Impl::ModelMesh& mesh : m_pImpl->models)
        if (mesh.handle == handle)
        {
            return true;
        }
    return false;
}

bool MarniDX::DrawModelMesh(int handle, const MarniModelView& view, MarniHandle tex,
                            MarniSampler sampler, float bandMin, float bandMax)
{
    Impl* p = m_pImpl;
    if (!p || !p->ready || !p->context || !p->denseVS || !p->denseLayout || !p->denseCB || !p->quadPS)
    {
        fprintf(stderr, "[gpu-models] Draw failed: backend/pipeline unavailable\n");
        return false;
    }
    const Impl::ModelMesh* mesh = nullptr;
    for (const Impl::ModelMesh& m : p->models)
        if (m.handle == handle)
        {
            mesh = &m;
            break;
        }
    if (!mesh)
    {
        fprintf(stderr, "[gpu-models] Draw failed: stale mesh handle %d\n", handle);
        return false;
    }
    DenseModelConstants cb = {};
    BuildPresentationMatrix(cb.presentation, p);
    memcpy(cb.matrix, view.matrix, sizeof(cb.matrix));
    memcpy(cb.direction, view.lightDirection, sizeof(cb.direction));
    memcpy(cb.color, view.lightColor, sizeof(cb.color));
    memcpy(cb.ambient, view.ambient, sizeof(cb.ambient));
    memcpy(cb.tint, view.tint, sizeof(cb.tint));
    memcpy(cb.flatNormal, view.flatNormal, sizeof(cb.flatNormal));
    cb.projection[0] = view.focal;
    cb.projection[1] = view.scaleX;
    cb.projection[2] = view.scaleY;
    cb.projection[3] = view.centerX;
    cb.clip[0] = view.centerY;
    cb.clip[1] = view.nearZ;
    cb.clip[2] = bandMin;
    cb.clip[3] = bandMax;
    cb.mode[0] = (float)view.unlit;
    D3D11_MAPPED_SUBRESOURCE mapped = {};
    HRESULT mapResult = p->context->Map(p->denseCB, 0, D3D11_MAP_WRITE_DISCARD, 0, &mapped);
    if (FAILED(mapResult))
    {
        fprintf(stderr, "[gpu-models] Map(constants) failed HRESULT=0x%08lx\n", (unsigned long)mapResult);
        return false;
    }
    memcpy(mapped.pData, &cb, sizeof(cb));
    p->context->Unmap(p->denseCB, 0);
    UINT stride = 80, offset = 0;
    p->context->IASetVertexBuffers(0, 1, &mesh->vertices, &stride, &offset);
    p->context->IASetIndexBuffer(mesh->indices, DXGI_FORMAT_R32_UINT, 0);
    p->context->IASetInputLayout(p->denseLayout);
    p->context->IASetPrimitiveTopology(D3D11_PRIMITIVE_TOPOLOGY_TRIANGLELIST);
    p->context->VSSetShader(p->denseVS, nullptr, 0);
    p->context->GSSetShader(nullptr, nullptr, 0);
    p->context->VSSetConstantBuffers(0, 1, &p->denseCB);
    p->context->PSSetShader(p->modernModelPS, nullptr, 0);
    if(p->modernCB){
        D3D11_MAPPED_SUBRESOURCE m={};if(SUCCEEDED(p->context->Map(p->modernCB,0,D3D11_MAP_WRITE_DISCARD,0,&m))){memcpy(m.pData,&p->modernFrame,sizeof(p->modernFrame));p->context->Unmap(p->modernCB,0);}
        p->context->VSSetConstantBuffers(2,1,&p->modernCB);p->context->PSSetConstantBuffers(2,1,&p->modernCB);
        ID3D11ShaderResourceView* shadow=(p->modernShadows>0&&p->modernShadows<MARNI_MAX_TEXTURES)?p->slots[p->modernShadows].srv:p->whiteSRV;
        p->context->PSSetShaderResources(1,1,&shadow);p->context->PSSetSamplers(1,1,&p->sampPoint);
    }
    ID3D11ShaderResourceView* srv = (tex > 0 &&
                                     tex < MARNI_MAX_TEXTURES) ? p->slots[tex].srv : nullptr;
    if (!srv)
    {
        srv = p->whiteSRV;
    }
    p->context->PSSetShaderResources(0, 1, &srv);
    ID3D11SamplerState* sampling = PickSampler(p, sampler);
    p->context->PSSetSamplers(0, 1, &sampling);
    const float solid = 1.0f - view.ghost, factors[4] = {solid, solid, solid, solid};
    ID3D11BlendState* blend = view.depthOnly ? p->blendNone : view.ghost > 0.0f ? p->blendGhost : p->blendAlpha;
    p->context->OMSetBlendState(blend ? blend : p->blendAlpha, factors, 0xffffffffu);
    p->context->OMSetDepthStencilState(p->depthEnabled, 0);
    p->context->RSSetState(p->rasterScissor);
    p->context->DrawIndexed(mesh->count, 0, 0);
    p->context->GSSetShader(nullptr, nullptr, 0);
    p->context->OMSetDepthStencilState(p->depthDisabled, 0);
    return true;
}


// Port addition: smooth skinned character meshes (src/game/SkinnedEntity.cpp).
// The dense model shader with linear blend skinning: every expanded corner
// carries all three corners' bind positions and bone weights, so the whole-
// triangle near/band/back-face rejection is evaluated on the SKINNED triangle,
// exactly like the rigid parts. Lighting is the dense shader's, with the
// blended bone matrix in place of the joint matrix. No control flow; the bone
// array needs relative constant addressing, which Wine 8's compiler cannot
// parse, so a DXBC cache (SkinnedModelBytecode.h) backs the runtime compile.
static const char* kSkinnedModelShader = R"(
cbuffer DenseCB : register(b0) {
 row_major float4x4 presentation;
 column_major float4x4 unusedModel;
 float4 direction[3]; float4 lightColor[3];
 float4 ambient; float4 tint; float4 flatNormal;
 float4 projection; float4 clipping; float4 mode;
};
cbuffer SkinCB : register(b1) { column_major float4x4 bones[32]; };
struct SIn { float4 material:TEXCOORD2; float3 normal:NORMAL; float2 uv:TEXCOORD0; float3 sel:TEXCOORD1;
 float3 p0:POSITION0; float4 j0:BLENDINDICES0; float4 w0:BLENDWEIGHT0;
 float3 p1:POSITION1; float4 j1:BLENDINDICES1; float4 w1:BLENDWEIGHT1;
 float3 p2:POSITION2; float4 j2:BLENDINDICES2; float4 w2:BLENDWEIGHT2; };
struct VOut { float4 pos:SV_Position; float2 tex:TEXCOORD0; float4 col:COLOR0; float depth:TEXCOORD1; float3 world:TEXCOORD4; float3 worldNormal:TEXCOORD5; float3 albedo:COLOR1; float material:TEXCOORD6; };
float4x4 skinOf(float4 j, float4 w) {
 return bones[(uint)j.x]*w.x+bones[(uint)j.y]*w.y+bones[(uint)j.z]*w.z+bones[(uint)j.w]*w.w;
}
VOut vsMain(SIn i) {
 VOut o;
 float4x4 m0=skinOf(i.j0,i.w0);
 float4x4 m1=skinOf(i.j1,i.w1);
 float4x4 m2=skinOf(i.j2,i.w2);
 float3 ta=mul(m0,float4(i.p0,1)).xyz;
 float3 tb=mul(m1,float4(i.p1,1)).xyz;
 float3 tc=mul(m2,float4(i.p2,1)).xyz;
 float3 v=ta*i.sel.x+tb*i.sel.y+tc*i.sel.z;
 float4x4 m=m0*i.sel.x+m1*i.sel.y+m2*i.sel.z;
 float meanZ=(ta.z+tb.z+tc.z)*(1.0/3.0);
 float iza=projection.x/max(ta.z,1e-4),izb=projection.x/max(tb.z,1e-4),izc=projection.x/max(tc.z,1e-4);
 float2 a=float2(projection.w+ta.x*iza*projection.y,clipping.x-ta.y*iza*projection.z);
 float2 b=float2(projection.w+tb.x*izb*projection.y,clipping.x-tb.y*izb*projection.z);
 float2 c=float2(projection.w+tc.x*izc*projection.y,clipping.x-tc.y*izc*projection.z);
 float area=(b.x-a.x)*(c.y-a.y)-(c.x-a.x)*(b.y-a.y);
 float valid=step(clipping.y,min(ta.z,min(tb.z,tc.z)))*step(clipping.z,meanZ)*(1-step(clipping.w,meanZ))*(1-step(area,0));
 float z=max(v.z,1e-4);
 float iz=projection.x/z;
 float sx=projection.w+v.x*iz*projection.y;
 float sy=clipping.x-v.y*iz*projection.z;
 float4 p=mul(float4(sx,sy,0,1),presentation);
 float depth=saturate((v.z-1.0)*(1.0/131071.0));
 o.pos=lerp(float4(0,0,-1,1),float4(p.xy*z,depth*z,z),valid);o.depth=depth;o.tex=i.uv;
 float3 n=mul((float3x3)m,i.normal);   // unnormalized, exactly like the dense shader
 float3 rgb=ambient.xyz;
 rgb+=max(-dot(n,direction[0].xyz),0)*lightColor[0].xyz;
 rgb+=max(-dot(n,direction[1].xyz),0)*lightColor[1].xyz;
 rgb+=max(-dot(n,direction[2].xyz),0)*lightColor[2].xyz;
 rgb=min(rgb,float3(1,1,1))*tint.xyz*i.material.yzw;
 float hasTint=float(tint.x!=0 || tint.y!=0 || tint.z!=0);
 float3 unlitColor=lerp(float3(1,1,1),tint.xyz,hasTint)*i.material.yzw;
 o.world=mlCamera[0].xyz+mlCamera[1].xyz*v.x-mlCamera[2].xyz*v.y+mlCamera[3].xyz*v.z;
 o.worldNormal=mlCamera[1].xyz*n.x-mlCamera[2].xyz*n.y+mlCamera[3].xyz*n.z;
 o.albedo=tint.xyz*i.material.yzw;o.material=i.material.x;
 o.col=float4(lerp(rgb,unlitColor,step(.5,mode.x)),1);return o;
}
)";
static const char* kSkinnedPixelShader = R"(
Texture2D image:register(t0);SamplerState imageSampler:register(s0);
#define CH_TEX(uv) image.Sample(imageSampler,uv)
)";
static const char* kSkinnedPixelMain = R"(
struct In {float4 pos:SV_Position;float2 tex:TEXCOORD0;float4 col:COLOR0;float depth:TEXCOORD1;float3 world:TEXCOORD4;float3 worldNormal:TEXCOORD5;float3 albedo:COLOR1;float material:TEXCOORD6;};
struct Out {float4 color:SV_Target;float depth:SV_Depth;};
Out main(In i){Out o;float4 t=image.Sample(imageSampler,i.tex);o.color=t*i.col;
if(mlEnv.x>.5)o.color.rgb=chShade(i.albedo,i.tex,i.world,i.worldNormal,i.material,mlCamera[0].xyz);
o.depth=i.depth;return o;}
)";
#include "SkinnedModelBytecode.h"
static int s_nextSkinnedHandle = 1;
static const unsigned int kSkinFloats = 45;
static bool EnsureSkinnedModelPipeline(MarniDX::Impl* p)
{
    if (p->skinTried) return p->skinVS && p->skinPS && p->skinLayout && p->skinCB;
    p->skinTried = true;
    if (!EnsureDenseModelPipeline(p) || !p->modernModelPS) return false;
    ID3DBlob *vs = nullptr, *error = nullptr;
    const std::string source = ModernLightingShader(false) + kSkinnedModelShader;
    HRESULT hr = D3DCompile(source.data(), source.size(), "SkinnedModel", nullptr, nullptr, "vsMain", "vs_4_0",
                            D3DCOMPILE_ENABLE_STRICTNESS, 0, &vs, &error);
    if (error) { error->Release(); error = nullptr; }
    if (FAILED(hr)) hr = CachedModernShader(kSkinnedModelVS, sizeof(kSkinnedModelVS), &vs);
    if (FAILED(hr)) {
        fprintf(stderr, "[skinned-models] VS unavailable HRESULT=0x%08lx\n", (unsigned long)hr);
        return false;
    }
    ID3DBlob* ps = nullptr;
    const std::string pixel = ModernLightingShader(false) + kSkinnedPixelShader + ModernCharacterShader() + kSkinnedPixelMain;
    hr = D3DCompile(pixel.data(), pixel.size(), "SkinnedModelPS", nullptr, nullptr, "main", "ps_4_0",
                    D3DCOMPILE_ENABLE_STRICTNESS, 0, &ps, &error);
    if (error) { error->Release(); error = nullptr; }
    if (FAILED(hr)) hr = CachedModernShader(kSkinnedModelPS, sizeof(kSkinnedModelPS), &ps);
    if (SUCCEEDED(hr)) hr = p->device->CreatePixelShader(ps->GetBufferPointer(), ps->GetBufferSize(), nullptr, &p->skinPS);
    if (ps) ps->Release();
    if (FAILED(hr)) {
        fprintf(stderr, "[skinned-models] PS unavailable HRESULT=0x%08lx\n", (unsigned long)hr);
        vs->Release();
        return false;
    }
    D3D11_INPUT_ELEMENT_DESC layout[] = {
        {"NORMAL", 0, DXGI_FORMAT_R32G32B32_FLOAT, 0, 0, D3D11_INPUT_PER_VERTEX_DATA, 0},
        {"TEXCOORD", 0, DXGI_FORMAT_R32G32_FLOAT, 0, 12, D3D11_INPUT_PER_VERTEX_DATA, 0},
        {"TEXCOORD", 1, DXGI_FORMAT_R32G32B32_FLOAT, 0, 20, D3D11_INPUT_PER_VERTEX_DATA, 0},
        {"POSITION", 0, DXGI_FORMAT_R32G32B32_FLOAT, 0, 32, D3D11_INPUT_PER_VERTEX_DATA, 0},
        {"BLENDINDICES", 0, DXGI_FORMAT_R32G32B32A32_FLOAT, 0, 44, D3D11_INPUT_PER_VERTEX_DATA, 0},
        {"BLENDWEIGHT", 0, DXGI_FORMAT_R32G32B32A32_FLOAT, 0, 60, D3D11_INPUT_PER_VERTEX_DATA, 0},
        {"POSITION", 1, DXGI_FORMAT_R32G32B32_FLOAT, 0, 76, D3D11_INPUT_PER_VERTEX_DATA, 0},
        {"BLENDINDICES", 1, DXGI_FORMAT_R32G32B32A32_FLOAT, 0, 88, D3D11_INPUT_PER_VERTEX_DATA, 0},
        {"BLENDWEIGHT", 1, DXGI_FORMAT_R32G32B32A32_FLOAT, 0, 104, D3D11_INPUT_PER_VERTEX_DATA, 0},
        {"POSITION", 2, DXGI_FORMAT_R32G32B32_FLOAT, 0, 120, D3D11_INPUT_PER_VERTEX_DATA, 0},
        {"BLENDINDICES", 2, DXGI_FORMAT_R32G32B32A32_FLOAT, 0, 132, D3D11_INPUT_PER_VERTEX_DATA, 0},
        {"BLENDWEIGHT", 2, DXGI_FORMAT_R32G32B32A32_FLOAT, 0, 148, D3D11_INPUT_PER_VERTEX_DATA, 0},
        {"TEXCOORD", 2, DXGI_FORMAT_R32G32B32A32_FLOAT, 0, 164, D3D11_INPUT_PER_VERTEX_DATA, 0},
    };
    bool ok = SUCCEEDED(p->device->CreateVertexShader(vs->GetBufferPointer(), vs->GetBufferSize(), nullptr, &p->skinVS)) &&
              SUCCEEDED(p->device->CreateInputLayout(layout, 13, vs->GetBufferPointer(), vs->GetBufferSize(), &p->skinLayout));
    vs->Release();
    D3D11_BUFFER_DESC cb = {};
    cb.ByteWidth = 64 * MARNI_MAX_SKIN_BONES;
    cb.Usage = D3D11_USAGE_DYNAMIC;
    cb.BindFlags = D3D11_BIND_CONSTANT_BUFFER;
    cb.CPUAccessFlags = D3D11_CPU_ACCESS_WRITE;
    ok = ok && SUCCEEDED(p->device->CreateBuffer(&cb, nullptr, &p->skinCB));
    if (!ok) fprintf(stderr, "[skinned-models] pipeline creation failed\n");
    return ok;
}

// Expanded per corner: normal, uv, corner one-hot, then each corner's
// position, joints and weights, the triangle's material and the corner's tone (45 floats, 180 bytes).
static bool ExpandSkinned(const MarniSkinVertex* vertices, unsigned int vertexCount, const WORD* indices,
                          unsigned int indexCount, std::vector<float>& out)
{
    if (!vertices || !indices || vertexCount < 3 || indexCount < 3 || indexCount % 3) return false;
    for (unsigned int i = 0; i < indexCount; ++i)
        if (indices[i] >= vertexCount) return false;
    try { out.resize((size_t)indexCount * kSkinFloats); }
    catch (const std::bad_alloc&) { return false; }
    for (unsigned int t = 0; t < indexCount; t += 3)
        for (unsigned int c = 0; c < 3; ++c) {
            float* o = &out[(size_t)(t + c) * kSkinFloats];
            const MarniSkinVertex& own = vertices[indices[t + c]];
            memcpy(o, own.normal, 12);
            memcpy(o + 3, own.uv, 8);
            o[5] = c == 0; o[6] = c == 1; o[7] = c == 2;
            for (unsigned int k = 0; k < 3; ++k) {
                const MarniSkinVertex& v = vertices[indices[t + k]];
                memcpy(o + 8 + k * 11, v.pos, 12);
                memcpy(o + 11 + k * 11, v.joints, 16);
                memcpy(o + 15 + k * 11, v.weights, 16);
            }
            o[41] = vertices[indices[t]].material;
            memcpy(o + 42, own.tone, 12);
        }
    return true;
}

int MarniDX::CreateSkinnedMesh(const MarniSkinVertex* vertices, unsigned int vertexCount,
                               const WORD* indices, unsigned int indexCount)
{
    Impl* p = m_pImpl;
    if (!p || !p->ready || indexCount > 1572864 || !EnsureSkinnedModelPipeline(p)) return 0;
    std::vector<float> expanded;
    if (!ExpandSkinned(vertices, vertexCount, indices, indexCount, expanded)) return 0;
    std::vector<unsigned int> order(indexCount);
    for (unsigned int i = 0; i < indexCount; ++i) order[i] = i;
    Impl::ModelMesh mesh = {s_nextSkinnedHandle++, nullptr, nullptr, indexCount};
    D3D11_BUFFER_DESC bd = {};
    bd.Usage = D3D11_USAGE_IMMUTABLE;
    bd.BindFlags = D3D11_BIND_VERTEX_BUFFER;
    bd.ByteWidth = indexCount * kSkinFloats * 4;
    D3D11_SUBRESOURCE_DATA data = {};
    data.pSysMem = expanded.data();
    if (FAILED(p->device->CreateBuffer(&bd, &data, &mesh.vertices))) return 0;
    bd.BindFlags = D3D11_BIND_INDEX_BUFFER;
    bd.ByteWidth = indexCount * sizeof(unsigned int);
    data.pSysMem = order.data();
    if (FAILED(p->device->CreateBuffer(&bd, &data, &mesh.indices))) { mesh.vertices->Release(); return 0; }
    p->skinMeshes.push_back(mesh);
    return mesh.handle;
}

void MarniDX::ReleaseSkinnedMesh(int handle)
{
    Impl* p = m_pImpl;
    if (!p) return;
    for (auto i = p->skinMeshes.begin(); i != p->skinMeshes.end(); ++i)
        if (i->handle == handle) {
            i->vertices->Release();
            i->indices->Release();
            p->skinMeshes.erase(i);
            return;
        }
}

bool MarniDX::HasSkinnedMesh(int handle) const
{
    if (!m_pImpl || !m_pImpl->ready) return false;
    for (const Impl::ModelMesh& mesh : m_pImpl->skinMeshes)
        if (mesh.handle == handle) return true;
    return false;
}

bool MarniDX::DrawSkinnedMesh(int handle, const MarniModelView& view, const float* bones, int boneCount,
                              MarniHandle tex, MarniSampler sampler, float bandMin, float bandMax)
{
    Impl* p = m_pImpl;
    if (!p || !p->ready || !p->context || !p->skinVS || !p->skinLayout || !p->skinCB || !p->denseCB ||
        !bones || boneCount <= 0 || boneCount > MARNI_MAX_SKIN_BONES) return false;
    const Impl::ModelMesh* mesh = nullptr;
    for (const Impl::ModelMesh& m : p->skinMeshes)
        if (m.handle == handle) { mesh = &m; break; }
    if (!mesh) return false;
    DenseModelConstants cb = {};
    BuildPresentationMatrix(cb.presentation, p);
    memcpy(cb.direction, view.lightDirection, sizeof(cb.direction));
    memcpy(cb.color, view.lightColor, sizeof(cb.color));
    memcpy(cb.ambient, view.ambient, sizeof(cb.ambient));
    memcpy(cb.tint, view.tint, sizeof(cb.tint));
    memcpy(cb.flatNormal, view.flatNormal, sizeof(cb.flatNormal));
    cb.projection[0] = view.focal; cb.projection[1] = view.scaleX;
    cb.projection[2] = view.scaleY; cb.projection[3] = view.centerX;
    cb.clip[0] = view.centerY; cb.clip[1] = view.nearZ; cb.clip[2] = bandMin; cb.clip[3] = bandMax;
    cb.mode[0] = (float)view.unlit;
    D3D11_MAPPED_SUBRESOURCE mapped = {};
    if (FAILED(p->context->Map(p->denseCB, 0, D3D11_MAP_WRITE_DISCARD, 0, &mapped))) return false;
    memcpy(mapped.pData, &cb, sizeof(cb));
    p->context->Unmap(p->denseCB, 0);
    if (FAILED(p->context->Map(p->skinCB, 0, D3D11_MAP_WRITE_DISCARD, 0, &mapped))) return false;
    memset(mapped.pData, 0, 64 * MARNI_MAX_SKIN_BONES);
    memcpy(mapped.pData, bones, (size_t)boneCount * 64);
    p->context->Unmap(p->skinCB, 0);
    UINT stride = kSkinFloats * 4, offset = 0;
    p->context->IASetVertexBuffers(0, 1, &mesh->vertices, &stride, &offset);
    p->context->IASetIndexBuffer(mesh->indices, DXGI_FORMAT_R32_UINT, 0);
    p->context->IASetInputLayout(p->skinLayout);
    p->context->IASetPrimitiveTopology(D3D11_PRIMITIVE_TOPOLOGY_TRIANGLELIST);
    p->context->VSSetShader(p->skinVS, nullptr, 0);
    p->context->GSSetShader(nullptr, nullptr, 0);
    ID3D11Buffer* vsBuffers[2] = {p->denseCB, p->skinCB};
    p->context->VSSetConstantBuffers(0, 2, vsBuffers);
    p->context->PSSetShader(p->skinPS, nullptr, 0);
    if (p->modernCB) {
        D3D11_MAPPED_SUBRESOURCE m = {};
        if (SUCCEEDED(p->context->Map(p->modernCB, 0, D3D11_MAP_WRITE_DISCARD, 0, &m))) {
            memcpy(m.pData, &p->modernFrame, sizeof(p->modernFrame));
            p->context->Unmap(p->modernCB, 0);
        }
        p->context->VSSetConstantBuffers(2, 1, &p->modernCB);
        p->context->PSSetConstantBuffers(2, 1, &p->modernCB);
        ID3D11ShaderResourceView* shadow = (p->modernShadows > 0 && p->modernShadows < MARNI_MAX_TEXTURES) ?
                                           p->slots[p->modernShadows].srv : p->whiteSRV;
        p->context->PSSetShaderResources(1, 1, &shadow);
        p->context->PSSetSamplers(1, 1, &p->sampPoint);
    }
    ID3D11ShaderResourceView* srv = (tex > 0 && tex < MARNI_MAX_TEXTURES) ? p->slots[tex].srv : nullptr;
    if (!srv) srv = p->whiteSRV;
    p->context->PSSetShaderResources(0, 1, &srv);
    ID3D11SamplerState* sampling = PickSampler(p, sampler);
    p->context->PSSetSamplers(0, 1, &sampling);
    const float solid = 1.0f - view.ghost, factors[4] = {solid, solid, solid, solid};
    ID3D11BlendState* blend = view.depthOnly ? p->blendNone : view.ghost > 0.0f ? p->blendGhost : p->blendAlpha;
    p->context->OMSetBlendState(blend ? blend : p->blendAlpha, factors, 0xffffffffu);
    p->context->OMSetDepthStencilState(p->depthEnabled, 0);
    p->context->RSSetState(p->rasterScissor);
    p->context->DrawIndexed(mesh->count, 0, 0);
    p->context->GSSetShader(nullptr, nullptr, 0);
    p->context->OMSetDepthStencilState(p->depthDisabled, 0);
    return true;
}


int MarniDX::CreateMeshBuffer(const void* data, unsigned int bytes, bool indices)
{
    Impl* p = m_pImpl;
    if (!p || !p->ready || !p->device || !p->meshVS || !p->meshPS || !p->meshLayout ||
        !p->meshViewCB || !p->meshDrawCB || !p->rasterCullBack || !data || bytes == 0)
        return 0;
    int slot = 0;
    while (slot < 64 && p->meshBuffers[slot]) ++slot;
    if (slot == 64) return 0;
    D3D11_BUFFER_DESC bd = {};
    bd.Usage     = D3D11_USAGE_IMMUTABLE;
    bd.ByteWidth = bytes;
    bd.BindFlags = indices ? D3D11_BIND_INDEX_BUFFER : D3D11_BIND_VERTEX_BUFFER;
    D3D11_SUBRESOURCE_DATA init = {};
    init.pSysMem = data;
    if (FAILED(p->device->CreateBuffer(&bd, &init, &p->meshBuffers[slot]))) return 0;
    return slot + 1;
}

void MarniDX::DestroyMeshBuffer(int buffer)
{
    Impl* p = m_pImpl;
    if (!p || buffer <= 0 || buffer > 64 || !p->meshBuffers[buffer - 1]) return;
    p->meshBuffers[buffer - 1]->Release();
    p->meshBuffers[buffer - 1] = nullptr;
}

// Port-only: renderable linear depth for rejecting hidden room shading.
// Failure leaves the complete original forward draw path active.
static bool PrepareRoomOcclusion(MarniDX::Impl* p){
    if(p->roomOcclusionW!=p->width || p->roomOcclusionH!=p->height){
        auto release=[](auto*& r){if(r)r->Release();r=nullptr;};
        release(p->roomOcclusionRT);release(p->roomOcclusionSRV);release(p->roomOcclusionDSV);
        release(p->roomOcclusion);release(p->roomOcclusionDepth);
        p->roomOcclusionW=p->width;p->roomOcclusionH=p->height;p->roomOcclusionReported=false;
        D3D11_TEXTURE2D_DESC td={};td.Width=p->width;td.Height=p->height;
        td.MipLevels=td.ArraySize=td.SampleDesc.Count=1;td.Format=DXGI_FORMAT_R32_FLOAT;
        td.BindFlags=D3D11_BIND_RENDER_TARGET|D3D11_BIND_SHADER_RESOURCE;
        if(FAILED(p->device->CreateTexture2D(&td,nullptr,&p->roomOcclusion)) ||
           FAILED(p->device->CreateRenderTargetView(p->roomOcclusion,nullptr,&p->roomOcclusionRT)) ||
           FAILED(p->device->CreateShaderResourceView(p->roomOcclusion,nullptr,&p->roomOcclusionSRV)))return false;
        td.Format=DXGI_FORMAT_D24_UNORM_S8_UINT;td.BindFlags=D3D11_BIND_DEPTH_STENCIL;
        if(FAILED(p->device->CreateTexture2D(&td,nullptr,&p->roomOcclusionDepth)) ||
           FAILED(p->device->CreateDepthStencilView(p->roomOcclusionDepth,nullptr,&p->roomOcclusionDSV)))return false;
    }
    return p->roomOcclusionRT && p->roomOcclusionSRV && p->roomOcclusionDSV;
}

bool MarniDX::DrawMesh(int vertices, int indices, const MarniMeshView& view,
                       const MarniMeshDraw* draws, int drawCount)
{
    Impl* p = m_pImpl;
    if (!p || !p->ready || !p->context || !draws || drawCount <= 0 ||
        vertices <= 0 || vertices > 64 || indices <= 0 || indices > 64)
        return false;
    ID3D11Buffer* vb = p->meshBuffers[vertices - 1];
    ID3D11Buffer* ib = p->meshBuffers[indices - 1];
    if (!vb || !ib || !p->meshVS || !p->meshPS || !p->meshViewCB || !p->meshDrawCB)
        return false;

    const bool opaqueDepth = MarniMeshHasOpaqueDepthWrites(draws, drawCount);
    if (opaqueDepth) p->gpuProfile.mark(p->context, 1, true);

    float cb[16 + 24] = {};
    BuildPresentationMatrix(cb, p);
    for (int i = 0; i < 3; ++i) {
        cb[16 + i] = view.from[i];
        cb[20 + i] = view.right[i];
        cb[24 + i] = view.down[i];
        cb[28 + i] = view.forward[i];
    }
    cb[32] = view.focal;   cb[33] = view.scaleX;  cb[34] = view.scaleY;     cb[35] = view.nearZ;
    cb[36] = view.centerX; cb[37] = view.centerY; cb[38] = view.depthScale; cb[39] = view.depthOffset;
    D3D11_MAPPED_SUBRESOURCE m = {};
    if (FAILED(p->context->Map(p->meshViewCB, 0, D3D11_MAP_WRITE_DISCARD, 0, &m))) return false;
    memcpy(m.pData, cb, sizeof(cb));
    p->context->Unmap(p->meshViewCB, 0);

    UINT stride = sizeof(MarniMeshVertex), offset = 0;
    p->context->IASetVertexBuffers(0, 1, &vb, &stride, &offset);
    p->context->IASetIndexBuffer(ib, DXGI_FORMAT_R32_UINT, 0);
    p->context->IASetInputLayout(p->meshLayout);
    p->context->IASetPrimitiveTopology(D3D11_PRIMITIVE_TOPOLOGY_TRIANGLELIST);
    p->context->VSSetShader(p->meshVS, nullptr, 0);
    p->context->PSSetShader(p->meshPS, nullptr, 0);
    ID3D11Buffer* cbs[2] = { p->meshViewCB, p->meshDrawCB };
    p->context->VSSetConstantBuffers(0, 2, cbs);
    p->context->PSSetConstantBuffers(0, 2, cbs);
    if (p->modernCB) {
        if (SUCCEEDED(p->context->Map(p->modernCB,0,D3D11_MAP_WRITE_DISCARD,0,&m))) { memcpy(m.pData,&p->modernFrame,sizeof(p->modernFrame)); p->context->Unmap(p->modernCB,0); }
        p->context->PSSetConstantBuffers(2,1,&p->modernCB);
        ID3D11ShaderResourceView* shadow=(p->modernShadows>0 && p->modernShadows<MARNI_MAX_TEXTURES)?p->slots[p->modernShadows].srv:p->whiteSRV;
        p->context->PSSetShaderResources(1,1,&shadow);p->context->PSSetSamplers(1,1,&p->sampPoint);
    }

    const float bf[4] = { 1.0f, 1.0f, 1.0f, 1.0f };
    static const bool forward=[](){const char* v=std::getenv("RE1_TEST_FORWARD_ROOM");return v&&v[0]=='1';}();
    bool occlusion=opaqueDepth && p->modernWorld && p->modernFrame.effects[2]>=3 && !forward && PrepareRoomOcclusion(p);
    if(occlusion){
        ID3D11RenderTargetView* target=nullptr;ID3D11DepthStencilView* depth=nullptr;
        p->context->OMGetRenderTargets(1,&target,&depth);
        const float prepass[8]={0,0,view.shade,1,0,0,0,0};
        occlusion=target && depth && SUCCEEDED(p->context->Map(p->meshDrawCB,0,D3D11_MAP_WRITE_DISCARD,0,&m));
        if(occlusion){
            memcpy(m.pData,prepass,sizeof(prepass));p->context->Unmap(p->meshDrawCB,0);
            ID3D11ShaderResourceView* none=nullptr;p->context->PSSetShaderResources(2,1,&none);
            p->context->OMSetRenderTargets(1,&p->roomOcclusionRT,p->roomOcclusionDSV);
            const float clear[4]={1,0,0,1};p->context->ClearRenderTargetView(p->roomOcclusionRT,clear);
            p->context->ClearDepthStencilView(p->roomOcclusionDSV,D3D11_CLEAR_DEPTH,1,0);
            p->context->OMSetBlendState(p->blendDisabled,bf,0xffffffff);
            p->context->OMSetDepthStencilState(p->depthEnabled,0);
            bool leaves=false;
            for(int d=0;d<drawCount;++d){const auto& draw=draws[d];if(!draw.depthWrite || (draw.blend!=MARNI_BLEND_DISABLE && !MarniMeshIsCutout(draw)))continue;
                const float leafCb[8]={0,0,view.shade,1,0,MarniMeshIsCutout(draw)?-1.0f:0.0f,0,p->modernFrame.env[3]};
                if(MarniMeshIsCutout(draw)!=leaves && SUCCEEDED(p->context->Map(p->meshDrawCB,0,D3D11_MAP_WRITE_DISCARD,0,&m))){
                    memcpy(m.pData,leafCb,sizeof(leafCb));p->context->Unmap(p->meshDrawCB,0);leaves=!leaves;}
                if(leaves){
                    ID3D11ShaderResourceView* picture=(int)draw.tex>0 && (int)draw.tex<MARNI_MAX_TEXTURES?p->slots[draw.tex].srv:nullptr;
                    if(!picture)picture=p->whiteSRV;
                    ID3D11SamplerState* filter=PickSampler(p,draw.sampler);
                    p->context->PSSetShaderResources(0,1,&picture);p->context->PSSetSamplers(0,1,&filter);
                }
                p->context->RSSetState(draw.cullBack?p->rasterCullBack:p->rasterScissor);
                p->context->DrawIndexed(draw.count,draw.first,0);
            }
            p->context->OMSetRenderTargets(1,&target,depth);
            p->context->PSSetShaderResources(2,1,&p->roomOcclusionSRV);
            if(!p->roomOcclusionReported){dbg_printf("[modern-room] opaque depth prepass %dx%d\n",p->width,p->height);p->roomOcclusionReported=true;}
        }
        if(target)target->Release();if(depth)depth->Release();
    }
    if (opaqueDepth) p->gpuProfile.mark(p->context, 2);
    for (int d = 0; d < drawCount; ++d) {
        const MarniMeshDraw& draw = draws[d];
        if (draw.count == 0) continue;
        const float drawCb[8] = { (float)draw.shading, (float)draw.uvSet, view.shade, occlusion?-1.0f:0.0f,draw.surface[0],draw.surface[1],draw.surface[2],MarniMeshIsCutout(draw)?p->modernFrame.env[3]:draw.surface[3] };   // leaves: the time, for the wind
        if (FAILED(p->context->Map(p->meshDrawCB, 0, D3D11_MAP_WRITE_DISCARD, 0, &m))) continue;
        memcpy(m.pData, drawCb, sizeof(drawCb));
        p->context->Unmap(p->meshDrawCB, 0);

        ID3D11ShaderResourceView* srv = nullptr;
        if ((int)draw.tex > 0 && (int)draw.tex < MARNI_MAX_TEXTURES)
            srv = p->slots[draw.tex].srv;
        if (!srv) srv = p->whiteSRV;
        p->context->PSSetShaderResources(0, 1, &srv);
        ID3D11SamplerState* s = PickSampler(p, draw.sampler);
        p->context->PSSetSamplers(0, 1, &s);
        ID3D11BlendState* bs = p->blendAlpha;
        if (draw.blend == MARNI_BLEND_ADD)          bs = p->blendAdd;
        else if (draw.blend == MARNI_BLEND_DETAIL)  bs = p->blendDetail;
        else if (draw.blend == MARNI_BLEND_DISABLE) bs = p->blendDisabled;
        p->context->OMSetBlendState(bs, bf, 0xFFFFFFFFu);
        p->context->OMSetDepthStencilState(draw.depthWrite ? p->depthEnabled
                                                           : p->depthTestNoWrite, 0);
        p->context->RSSetState(draw.cullBack ? p->rasterCullBack : p->rasterScissor);
        p->context->DrawIndexed(draw.count, draw.first, 0);
    }

    // Late alpha is part of the post-opaque world interval. Keep the original
    // opaque prepass/room timestamps instead of relabelling actor work.
    if (opaqueDepth) p->gpuProfile.mark(p->context, 3);
    ID3D11ShaderResourceView* noOcclusion=nullptr;p->context->PSSetShaderResources(2,1,&noOcclusion);
    // Leave the pipeline in the 2D state the rest of the renderer expects.
    ID3D11Buffer* none[2] = { nullptr, nullptr };
    p->context->VSSetConstantBuffers(0, 2, none);
    p->context->PSSetConstantBuffers(0, 2, none);
    p->context->IASetIndexBuffer(nullptr, DXGI_FORMAT_R32_UINT, 0);
    p->context->RSSetState(p->rasterScissor);
    if (p->depthDisabled)
        p->context->OMSetDepthStencilState(p->depthDisabled, 0);
    return true;
}

void MarniDX::DrawTrianglesPersp(const float* verts, int triCount, MarniHandle tex,
                                 MarniSampler sampler, MarniBlend blend,
                                 bool depthTest)
{
    Impl* p = m_pImpl;
    if (!p || !p->ready || !verts || triCount <= 0) return;
    if (triCount > 1024) triCount = 1024;
    if (!p->context || !p->model3DVB || !p->spriteCB || !p->model3DVS
        || !p->quadPS || !p->model3DLayout) return;

    D3D11_MAPPED_SUBRESOURCE m = {};
    if (FAILED(p->context->Map(p->model3DVB, 0, D3D11_MAP_WRITE_DISCARD, 0, &m)))
        return;
    memcpy(m.pData, verts, sizeof(Model3DVertex) * 3 * (size_t)triCount);
    p->context->Unmap(p->model3DVB, 0);

    SpriteConstantBuffer cb;
    BuildPresentationMatrix(&cb.mvp[0][0], p);
    D3D11_MAPPED_SUBRESOURCE cm = {};
    if (SUCCEEDED(p->context->Map(p->spriteCB, 0, D3D11_MAP_WRITE_DISCARD, 0, &cm))) {
        memcpy(cm.pData, &cb, sizeof(cb));
        p->context->Unmap(p->spriteCB, 0);
    }

    UINT stride = sizeof(Model3DVertex), offset = 0;
    p->context->IASetVertexBuffers(0, 1, &p->model3DVB, &stride, &offset);
    p->context->IASetInputLayout(p->model3DLayout);
    p->context->IASetPrimitiveTopology(D3D11_PRIMITIVE_TOPOLOGY_TRIANGLELIST);
    p->context->VSSetShader(p->model3DVS, nullptr, 0);
    p->context->VSSetConstantBuffers(0, 1, &p->spriteCB);
    p->context->PSSetShader(p->quadPS, nullptr, 0);

    ID3D11ShaderResourceView* srv = nullptr;
    if ((int)tex > 0 && (int)tex < MARNI_MAX_TEXTURES)
        srv = p->slots[tex].srv;
    if (!srv) srv = p->whiteSRV;
    if (!srv) return;
    p->context->PSSetShaderResources(0, 1, &srv);

    ID3D11SamplerState* s = PickSampler(p, sampler);
    if (!s) s = p->sampLinear;
    p->context->PSSetSamplers(0, 1, &s);

    ID3D11BlendState* bs = p->blendAlpha;
    if (blend == MARNI_BLEND_ADD)       bs = p->blendAdd;
    else if (blend == MARNI_BLEND_DETAIL) bs = p->blendDetail;
    else if (blend == MARNI_BLEND_DISABLE) bs = p->blendDisabled;
    if (!bs) bs = p->blendAlpha;
    float bf[4] = { 1.0f, 1.0f, 1.0f, 1.0f };
    p->context->OMSetBlendState(bs, bf, 0xFFFFFFFFu);

    // No depth by default: the shadow draws over the room like a sprite. This
    // used to inherit whatever the caller had set, which held only while the
    // whole 2D pass ran after the 3D one. FlushTmdObjects now interleaves
    // scene sprites between DrawTriangles3D batches, so state it outright
    // rather than depend on that call having restored it.
    //
    // depthTest=true instead clips against the model geometry like the
    // original's Z-buffered viewport quads (test only - never write). The
    // caller supplies real per-corner NDC z in that case.
    if (depthTest) {
        if (p->depthTestNoWrite)
            p->context->OMSetDepthStencilState(p->depthTestNoWrite, 0);
        p->context->Draw((UINT)(triCount * 3), 0);
        if (p->depthDisabled)
            p->context->OMSetDepthStencilState(p->depthDisabled, 0);
        return;
    }
    if (p->depthDisabled)
        p->context->OMSetDepthStencilState(p->depthDisabled, 0);

    p->context->Draw((UINT)(triCount * 3), 0);
}

void MarniDX::DrawRect(int x, int y, int w, int h, DWORD color)
{
    Impl* p = m_pImpl;
    if (!p || !p->ready) return;
    float r = ((color >> 16) & 0xFF) / 255.0f;
    float g = ((color >> 8)  & 0xFF) / 255.0f;
    float b = ( color        & 0xFF) / 255.0f;
    float a = ((color >> 24) & 0xFF) / 255.0f;
    float x0 = (float)x, x1 = (float)(x + w);
    float y0 = (float)y, y1 = (float)(y + h);
    QuadVertex verts[6] = {
        { x0, y0, 0.0f, 0.0f, r, g, b, a },
        { x1, y0, 1.0f, 0.0f, r, g, b, a },
        { x0, y1, 0.0f, 1.0f, r, g, b, a },
        { x0, y1, 0.0f, 1.0f, r, g, b, a },
        { x1, y0, 1.0f, 0.0f, r, g, b, a },
        { x1, y1, 1.0f, 1.0f, r, g, b, a },
    };
    // rects use the white texture; encode via NULL handle -> white fallback.
    DrawQuadInternal(p, verts, MARNI_NULL_HANDLE,
                     MARNI_SAMPLER_POINT, MARNI_BLEND_ALPHA);
}

void MarniDX::DrawLine(float x0, float y0, float x1, float y1,
                       float thickness, DWORD color)
{
    Impl* p = m_pImpl;
    if (!p || !p->ready) return;

    float r = ((color >> 16) & 0xFF) / 255.0f;
    float g = ((color >> 8)  & 0xFF) / 255.0f;
    float b = ( color        & 0xFF) / 255.0f;
    float a = ((color >> 24) & 0xFF) / 255.0f;

    // Thicken the segment with a quad perpendicular to its direction.
    float dx = x1 - x0;
    float dy = y1 - y0;
    float len = sqrtf(dx * dx + dy * dy);
    float nx, ny;
    if (len < 0.001f) {
        nx = 1.0f;
        ny = 0.0f;
    } else {
        nx = -dy / len;
        ny =  dx / len;
    }
    float hw = thickness * 0.5f;
    float ox = nx * hw;
    float oy = ny * hw;

    QuadVertex verts[6] = {
        { x0 - ox, y0 - oy, 0.0f, 0.0f, r, g, b, a },
        { x1 - ox, y1 - oy, 1.0f, 0.0f, r, g, b, a },
        { x0 + ox, y0 + oy, 0.0f, 1.0f, r, g, b, a },
        { x0 + ox, y0 + oy, 0.0f, 1.0f, r, g, b, a },
        { x1 - ox, y1 - oy, 1.0f, 0.0f, r, g, b, a },
        { x1 + ox, y1 + oy, 1.0f, 1.0f, r, g, b, a },
    };
    DrawQuadInternal(p, verts, MARNI_NULL_HANDLE,
                     MARNI_SAMPLER_POINT, MARNI_BLEND_ALPHA);
}

// ============================================================================
// Readback
// ============================================================================
BOOL MarniDX::CaptureBackbufferToRGBA(void** outPixels, DWORD* outW, DWORD* outH)
{
    Impl* p = m_pImpl;
    if (!outPixels || !outW || !outH) return FALSE;
    *outPixels = nullptr; *outW = 0; *outH = 0;
    if (!p || !p->ready || !p->swapChain || !p->device || !p->context)
        return FALSE;

    ID3D11Texture2D* bb = nullptr;
    if (FAILED(p->swapChain->GetBuffer(0, __uuidof(ID3D11Texture2D), (void**)&bb)))
        return FALSE;

    D3D11_TEXTURE2D_DESC bd;
    bb->GetDesc(&bd);
    DWORD w = bd.Width, h = bd.Height;

    D3D11_TEXTURE2D_DESC sd = bd;
    sd.Usage          = D3D11_USAGE_STAGING;
    sd.BindFlags      = 0;
    sd.CPUAccessFlags = D3D11_CPU_ACCESS_READ;
    sd.MiscFlags      = 0;
    ID3D11Texture2D* st = nullptr;
    if (FAILED(p->device->CreateTexture2D(&sd, nullptr, &st))) {
        bb->Release(); return FALSE;
    }
    p->context->CopyResource(st, bb);
    bb->Release();

    D3D11_MAPPED_SUBRESOURCE m = {};
    if (FAILED(p->context->Map(st, 0, D3D11_MAP_READ, 0, &m))) {
        st->Release(); return FALSE;
    }
    DWORD bufSize = w * h * 4;
    BYTE* rgba = (BYTE*)malloc(bufSize);
    if (!rgba) { p->context->Unmap(st, 0); st->Release(); return FALSE; }
    BYTE* dst = rgba; BYTE* src = (BYTE*)m.pData;
    for (DWORD y = 0; y < h; y++) {
        memcpy(dst, src, w * 4);
        dst += w * 4;
        src += m.RowPitch;
    }
    p->context->Unmap(st, 0);
    st->Release();
    *outPixels = rgba; *outW = w; *outH = h;
    return TRUE;
}

BOOL MarniDX::ReadTextureRGBA(MarniHandle tex, void** outPixels,
                              int* outWidth, int* outHeight)
{
    Impl* p = m_pImpl;
    if (!outPixels || !outWidth || !outHeight || !p || !p->ready)
        return FALSE;
    *outPixels = nullptr; *outWidth = 0; *outHeight = 0;
    if ((int)tex <= 0 || (int)tex >= MARNI_MAX_TEXTURES) return FALSE;
    ID3D11Texture2D* ttex = p->slots[tex].tex;
    if (!ttex) return FALSE;

    D3D11_TEXTURE2D_DESC d;
    ttex->GetDesc(&d);

    D3D11_TEXTURE2D_DESC sd = d;
    sd.Usage          = D3D11_USAGE_STAGING;
    sd.BindFlags      = 0;
    sd.CPUAccessFlags = D3D11_CPU_ACCESS_READ;
    sd.MiscFlags      = 0;
    ID3D11Texture2D* st = nullptr;
    if (FAILED(p->device->CreateTexture2D(&sd, nullptr, &st))) return FALSE;
    p->context->CopyResource(st, ttex);
    D3D11_MAPPED_SUBRESOURCE m = {};
    if (FAILED(p->context->Map(st, 0, D3D11_MAP_READ, 0, &m))) {
        st->Release(); return FALSE;
    }
    int w = (int)d.Width, h = (int)d.Height;
    BYTE* rgba = (BYTE*)malloc((size_t)w * h * 4);
    if (!rgba) { p->context->Unmap(st, 0); st->Release(); return FALSE; }
    BYTE* dst = rgba; BYTE* src = (BYTE*)m.pData;
    for (int y = 0; y < h; y++) {
        memcpy(dst, src, (size_t)w * 4);
        dst += w * 4;
        src += m.RowPitch;
    }
    p->context->Unmap(st, 0);
    st->Release();
    *outPixels = rgba; *outWidth = w; *outHeight = h;
    return TRUE;
}

// ============================================================================
// Font texture accessor pair
// ============================================================================
void MarniDX::SetFontTexture(MarniHandle tex, int w, int h)
{
    Impl* p = m_pImpl;
    if (!p) return;
    p->fontHandle = tex;
    p->fontW = w;
    p->fontH = h;
}

MarniHandle MarniDX::FontTexture()    const { return m_pImpl ? m_pImpl->fontHandle : MARNI_NULL_HANDLE; }
int  MarniDX::FontTextureWidth()  const { return m_pImpl ? m_pImpl->fontW : 0; }
int  MarniDX::FontTextureHeight() const { return m_pImpl ? m_pImpl->fontH : 0; }

// Port addition: room-scoped state, reset explicitly on every scene draw.
void MarniDX::SetModernLighting(const ModernLight::Frame& frame, MarniHandle shadows) { if(m_pImpl){m_pImpl->modernFrame=ModernLight::animatedFrame(frame);m_pImpl->modernShadows=shadows;
float m[16];BuildPresentationMatrix(m,m_pImpl);auto& f=m_pImpl->modernFrame;float sx=m[0]*m_pImpl->width*.5f,sy=-m[5]*m_pImpl->height*.5f;
f.screen[0]*=sx;f.screen[1]*=sy;f.screen[2]=f.screen[2]*sx+(m[12]+1)*m_pImpl->width*.5f;f.screen[3]=f.screen[3]*sy+(1-m[13])*m_pImpl->height*.5f;ModernLight::configureFogPipeline(f,m_pImpl->fogReady&&m_pImpl->modernCB,m_pImpl->modernWorld,m_pImpl->width,m_pImpl->height);} }

// Port-only optional fog resources. Classic depth is untouched; allocation or
// compilation failure keeps the existing forward fog for the complete frame.
static void PrepareModernFog(MarniDX::Impl* p){
 static const bool forward=[](){const char* v=std::getenv("RE1_TEST_FORWARD_FOG");return v&&v[0]=='1';}();
 if(forward){p->fogReady=false;return;}
 if(!p->fogTried){
  p->fogTried=true;
  auto compile=[&](const std::string& source,const unsigned char* cached,size_t bytes,ID3D11PixelShader** shader){
   ID3DBlob *blob=nullptr,*error=nullptr;HRESULT hr=D3DCompile(source.data(),source.size(),"ModernFog",nullptr,nullptr,"main","ps_4_0",0,0,&blob,&error);if(error)error->Release();
   if(FAILED(hr))hr=CachedModernShader(cached,bytes,&blob);
   if(SUCCEEDED(hr))hr=p->device->CreatePixelShader(blob->GetBufferPointer(),blob->GetBufferSize(),nullptr,shader);
   if(blob)blob->Release();return SUCCEEDED(hr);
  };
  compile(ModernFogPS(false),kModernFogPS,sizeof(kModernFogPS),&p->fogPS);
  compile(ModernFogCompositePS(false),kModernFogCompositePS,sizeof(kModernFogCompositePS),&p->fogCompositePS);
 }
 if(!p->fogPS||!p->fogCompositePS)return;
 if(p->fogW==(DWORD)p->width&&p->fogH==(DWORD)p->height)return;
 p->fogW=p->width;p->fogH=p->height;p->fogReady=false;
 auto release=[](auto*& resource){if(resource)resource->Release();resource=nullptr;};
 release(p->fogDepthDSV);release(p->fogDepthSRV);release(p->fogDepth);
 release(p->fogRT);release(p->fogSRV);release(p->fogColor);release(p->fogCompositeRT);release(p->fogCompositeSRV);release(p->fogCompositeColor);
 D3D11_TEXTURE2D_DESC td={};td.Width=p->width;td.Height=p->height;td.MipLevels=td.ArraySize=1;td.SampleDesc.Count=1;
 td.Format=DXGI_FORMAT_R24G8_TYPELESS;td.BindFlags=D3D11_BIND_DEPTH_STENCIL|D3D11_BIND_SHADER_RESOURCE;
 if(FAILED(p->device->CreateTexture2D(&td,nullptr,&p->fogDepth)))return;
 D3D11_DEPTH_STENCIL_VIEW_DESC dd={};dd.Format=DXGI_FORMAT_D24_UNORM_S8_UINT;dd.ViewDimension=D3D11_DSV_DIMENSION_TEXTURE2D;
 if(FAILED(p->device->CreateDepthStencilView(p->fogDepth,&dd,&p->fogDepthDSV)))return;
 D3D11_SHADER_RESOURCE_VIEW_DESC sd={};sd.Format=DXGI_FORMAT_R24_UNORM_X8_TYPELESS;sd.ViewDimension=D3D11_SRV_DIMENSION_TEXTURE2D;sd.Texture2D.MipLevels=1;
 if(FAILED(p->device->CreateShaderResourceView(p->fogDepth,&sd,&p->fogDepthSRV)))return;
 auto color=[&](int width,int height,ID3D11Texture2D** texture,ID3D11RenderTargetView** rt,ID3D11ShaderResourceView** srv){
  td.Width=width;td.Height=height;td.Format=DXGI_FORMAT_R16G16B16A16_FLOAT;td.BindFlags=D3D11_BIND_RENDER_TARGET|D3D11_BIND_SHADER_RESOURCE;
  const bool glow=width==p->width;td.MipLevels=glow?0:1;td.MiscFlags=glow?D3D11_RESOURCE_MISC_GENERATE_MIPS:0;   // the final pass reads the small levels
  return SUCCEEDED(p->device->CreateTexture2D(&td,nullptr,texture))&&SUCCEEDED(p->device->CreateRenderTargetView(*texture,nullptr,rt))&&SUCCEEDED(p->device->CreateShaderResourceView(*texture,nullptr,srv));
 };
 p->fogReady=color((p->width+3)/4,(p->height+3)/4,&p->fogColor,&p->fogRT,&p->fogSRV)&&color(p->width,p->height,&p->fogCompositeColor,&p->fogCompositeRT,&p->fogCompositeSRV);
}
// Port addition: HDR world pass. UI, inventory, movies and fades stay outside it.
bool MarniDX::BeginModernWorld(){
 Impl*p=m_pImpl;if(!p||!p->ready||p->modernFrame.env[0]<.5f)return false;
 if(p->modernWorld)return true;
 if(!p->modernPostVS || !p->modernPostPS || !p->modernPostCB){
  if(p->modernPostVS){p->modernPostVS->Release();p->modernPostVS=nullptr;}if(p->modernPostPS){p->modernPostPS->Release();p->modernPostPS=nullptr;}if(p->modernPostCB){p->modernPostCB->Release();p->modernPostCB=nullptr;}
  std::string vs=ModernPostVS(false),ps=ModernPostPS(false);ID3DBlob*a=nullptr,*b=nullptr,*error=nullptr;
  HRESULT hr=D3DCompile(vs.data(),vs.size(),"ModernPostVS",nullptr,nullptr,"main","vs_4_0",0,0,&a,&error);if(error){error->Release();error=nullptr;}
  if(FAILED(hr))hr=CachedModernShader(kModernPostVS,sizeof(kModernPostVS),&a);
  HRESULT phr=D3DCompile(ps.data(),ps.size(),"ModernPostPS",nullptr,nullptr,"main","ps_4_0",0,0,&b,&error);if(error)error->Release();
  if(FAILED(phr))phr=CachedModernShader(kModernPostPS,sizeof(kModernPostPS),&b);
  bool ok=SUCCEEDED(hr)&&SUCCEEDED(phr);
  if(ok)ok=SUCCEEDED(p->device->CreateVertexShader(a->GetBufferPointer(),a->GetBufferSize(),nullptr,&p->modernPostVS))&&SUCCEEDED(p->device->CreatePixelShader(b->GetBufferPointer(),b->GetBufferSize(),nullptr,&p->modernPostPS));
  if(a)a->Release();if(b)b->Release();if(!ok)return false;
  D3D11_BUFFER_DESC cb={};cb.ByteWidth=32;cb.Usage=D3D11_USAGE_DYNAMIC;cb.BindFlags=D3D11_BIND_CONSTANT_BUFFER;cb.CPUAccessFlags=D3D11_CPU_ACCESS_WRITE;
  if(FAILED(p->device->CreateBuffer(&cb,nullptr,&p->modernPostCB)))return false;
 }
 if(p->modernW!=p->width||p->modernH!=p->height){
  if(p->modernSRV){p->modernSRV->Release();p->modernSRV=nullptr;}if(p->modernRT){p->modernRT->Release();p->modernRT=nullptr;}if(p->modernScene){p->modernScene->Release();p->modernScene=nullptr;}
  D3D11_TEXTURE2D_DESC td={};td.Width=p->width;td.Height=p->height;td.MipLevels=0;td.ArraySize=1;td.MiscFlags=D3D11_RESOURCE_MISC_GENERATE_MIPS;td.Format=DXGI_FORMAT_R16G16B16A16_FLOAT;td.SampleDesc.Count=1;td.BindFlags=D3D11_BIND_RENDER_TARGET|D3D11_BIND_SHADER_RESOURCE;
  if(FAILED(p->device->CreateTexture2D(&td,nullptr,&p->modernScene))||FAILED(p->device->CreateRenderTargetView(p->modernScene,nullptr,&p->modernRT))||FAILED(p->device->CreateShaderResourceView(p->modernScene,nullptr,&p->modernSRV)))return false;
  p->modernW=p->width;p->modernH=p->height;
 }
 p->gpuProfile.begin(p->device,p->context);
 ID3D11ShaderResourceView* none=nullptr;p->context->PSSetShaderResources(0,1,&none);
 PrepareModernFog(p);
 ModernLight::configureFogPipeline(p->modernFrame,p->fogReady&&p->modernCB,true,p->width,p->height);
 ID3D11DepthStencilView* depth=p->modernFrame.pipeline[0]>.5f?p->fogDepthDSV:p->depthStencilView;
 p->context->OMSetRenderTargets(1,&p->modernRT,depth);float clear[4]={0,0,0,1};if(std::getenv("RE1_QA") && std::getenv("RE1_QA")[0]=='1'){clear[0]=clear[2]=64;}p->context->ClearRenderTargetView(p->modernRT,clear);
 if(depth)p->context->ClearDepthStencilView(depth,D3D11_CLEAR_DEPTH,1,0);
 p->modernWorld=true;return true;
}
void MarniDX::EndModernWorld(){
 Impl*p=m_pImpl;if(!p||!p->modernWorld)return;p->modernWorld=false;
 p->gpuProfile.mark(p->context,4);
 ID3D11RenderTargetView* target=p->smaaEnabled?p->smaaSceneRTV:p->rtv;ID3D11ShaderResourceView* scene=p->modernSRV;
 p->context->OMSetRenderTargets(0,nullptr,nullptr);
 p->context->VSSetShader(p->modernPostVS,nullptr,0);p->context->IASetInputLayout(nullptr);p->context->IASetPrimitiveTopology(D3D11_PRIMITIVE_TOPOLOGY_TRIANGLELIST);
 float blend[4]={1,1,1,1};p->context->OMSetBlendState(p->blendDisabled,blend,0xffffffff);p->context->OMSetDepthStencilState(p->depthDisabled,0);p->context->RSSetState(p->rasterScissor);
 if(p->modernFrame.pipeline[0]>.5f){
  if(!p->fogReported){dbg_printf("[modern-fog] composite active backend=d3d11 full=%dx%d low=%dx%d\n",p->width,p->height,(p->width+3)/4,(p->height+3)/4);p->fogReported=true;}
  D3D11_MAPPED_SUBRESOURCE data={};
  if(SUCCEEDED(p->context->Map(p->modernCB,0,D3D11_MAP_WRITE_DISCARD,0,&data))){memcpy(data.pData,&p->modernFrame,sizeof(p->modernFrame));p->context->Unmap(p->modernCB,0);}
  p->context->PSSetConstantBuffers(2,1,&p->modernCB);
  UINT viewportCount=1,scissorCount=1;D3D11_VIEWPORT savedViewport={};D3D11_RECT savedScissor={};p->context->RSGetViewports(&viewportCount,&savedViewport);p->context->RSGetScissorRects(&scissorCount,&savedScissor);
  D3D11_VIEWPORT viewport={0,0,(float)((p->width+3)/4),(float)((p->height+3)/4),0,1};D3D11_RECT scissor={0,0,(LONG)((p->width+3)/4),(LONG)((p->height+3)/4)};
  p->context->RSSetViewports(1,&viewport);p->context->RSSetScissorRects(1,&scissor);
  p->context->OMSetRenderTargets(1,&p->fogRT,nullptr);p->context->PSSetShader(p->fogPS,nullptr,0);
  ID3D11ShaderResourceView* shadow=p->modernShadows>0&&p->modernShadows<MARNI_MAX_TEXTURES?p->slots[p->modernShadows].srv:p->whiteSRV;
  ID3D11ShaderResourceView* inputs[]={p->fogDepthSRV,shadow};p->context->PSSetShaderResources(0,2,inputs);p->context->PSSetSamplers(0,1,&p->sampPoint);p->context->PSSetSamplers(1,1,&p->sampPoint);p->context->Draw(3,0);
  p->gpuProfile.mark(p->context,5);
  p->context->OMSetRenderTargets(1,&p->fogCompositeRT,nullptr);viewport.Width=(float)p->width;viewport.Height=(float)p->height;scissor.right=p->width;scissor.bottom=p->height;p->context->RSSetViewports(1,&viewport);p->context->RSSetScissorRects(1,&scissor);
  p->context->PSSetShader(p->fogCompositePS,nullptr,0);ID3D11ShaderResourceView* composite[]={p->modernSRV,shadow,p->fogDepthSRV,p->fogSRV};p->context->PSSetShaderResources(0,4,composite);p->context->Draw(3,0);
  ID3D11ShaderResourceView* none[4]={};p->context->PSSetShaderResources(0,4,none);p->context->OMSetRenderTargets(0,nullptr,nullptr);
  p->context->RSSetViewports(viewportCount,&savedViewport);p->context->RSSetScissorRects(scissorCount,&savedScissor);scene=p->fogCompositeSRV;
 }
 p->gpuProfile.mark(p->context,6);
 p->context->OMSetRenderTargets(1,&target,nullptr);
 float values[8];ModernPostValues(values,p->width,p->height,p->modernFrame.env[1],p->modernFrame.effects[0]);D3D11_MAPPED_SUBRESOURCE m={};
 if(values[4]>0)p->context->GenerateMips(scene);
 if(SUCCEEDED(p->context->Map(p->modernPostCB,0,D3D11_MAP_WRITE_DISCARD,0,&m))){memcpy(m.pData,values,sizeof(values));p->context->Unmap(p->modernPostCB,0);}
 p->context->PSSetShader(p->modernPostPS,nullptr,0);p->context->PSSetConstantBuffers(0,1,&p->modernPostCB);p->context->PSSetShaderResources(0,1,&scene);p->context->PSSetSamplers(0,1,&p->sampLinear);p->context->Draw(3,0);
 ID3D11ShaderResourceView* none=nullptr;p->context->PSSetShaderResources(0,1,&none);p->context->OMSetRenderTargets(1,&target,p->depthStencilView);
 ModernLight::configureFogPipeline(p->modernFrame,p->fogReady,false,p->width,p->height);
 p->gpuProfile.mark(p->context,7);
}
