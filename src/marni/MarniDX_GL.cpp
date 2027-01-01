// MarniDX_GL.cpp - OpenGL implementation of the MarniDX backend interface.
//
// This is the Linux counterpart of MarniDX.cpp (Direct3D 11). It defines the
// same class, the same globals and the same opaque MarniHandle table, so every
// caller in src/game/ works unchanged. See docs/LINUX_PORT.md sections 3 and 6.
//
// Written against the GLES-3-compatible subset: core-profile VAOs/VBOs, no
// fixed-function state, no desktop-only entry points, so the body can be
// repointed at GLES for Android/Switch later.
//
// Phase 2 scope: context lifecycle, Clear/Present, texture management and the
// 2D quad/triangle path. DrawTrianglesPersp/DrawTriangles3D currently route to
// the affine 2D path; real depth and perspective-correct interpolation land in
// Phase 4 with the TMD renderer.
#include "MarniDX.h"
#include "MarniGLFuncs.h"
#include "MarniMips.h"
#include "ModernLightingShader.h"
#include "ModernCharacterShader.h"
#include "ModernPostShader.h"
#include "ModernFogShader.h"
#include "../DebugPrint.h"
#include "ModernProjectedShader.h"

#include <SDL2/SDL.h>

#include <stdio.h>
#include <cstdlib>
#include <stdlib.h>
#include <string.h>
#include <vector>
#include <climits>
#include <cstdint>
#include <new>

// DisplayModeInfo / D3DRendererInfo live with the rest of the shared types.
#include "../game/Types.h"

#define MARNI_MAX_TEXTURES 2048

// ---------------------------------------------------------------------------
// Backend state
// ---------------------------------------------------------------------------

struct MarniDX::Impl {
    SDL_Window*   window = nullptr;
    SDL_GLContext ctx    = nullptr;
    int  width  = 0;
    int  height = 0;
    bool ready  = false;

    struct ModelMesh {
        int handle;
        GLuint vao, vertices, indices;
        unsigned int count;
    };
    std::vector<ModelMesh> models;
    std::vector<ModelMesh> skinMeshes;
    GLuint skinProgram = 0;
    bool skinTried = false;
    GLuint modernProjected=0;
    GLuint roomProgram=0,roomVao=0,roomBuffers[64]={};
    ModernLight::Frame modernFrame;
    GLuint modernUniformBuffer=0;
    bool modernUniformDirty=true;
    std::vector<GLuint> modernUniformPrograms;
    MarniHandle modernShadows=0;
    GLuint modernFbo=0,modernColor=0,modernDepth=0,modernPost=0;
    GLuint roomOcclusionFbo=0,roomOcclusion=0,roomOcclusionDepth=0;
    int roomOcclusionW=0,roomOcclusionH=0;
    bool roomOcclusionReady=false,roomOcclusionReported=false;
    int modernW=0,modernH=0;
    bool modernWorld=false;
    GLuint fogFbo=0,fogColor=0,fogCompositeFbo=0,fogCompositeColor=0;
    GLuint fogProgram=0,fogCompositeProgram=0;
    int fogW=0,fogH=0;
    bool fogTried=false,fogReady=false,fogReported=false;
    MarniPresentationMode presentation=MARNI_PRESENT_STRETCH;float verticalPan=0;
    MarniHandle poseTexture=0;
    GLuint denseProgram = 0;
    GLint denseUniforms[11] = {};
    bool denseTried = false;
    GLuint program = 0;
    GLuint vao     = 0;
    GLuint vbo     = 0;
    GLint  uMVP    = -1;
    GLint  uTex    = -1;
    GLint  uPersp  = -1;

    MarniHandle whiteHandle = MARNI_NULL_HANDLE;
    MarniHandle fontHandle  = MARNI_NULL_HANDLE;
    int fontW = 0, fontH = 0;

    struct TexSlot {
        GLuint tex = 0;
        int w = 0, h = 0;
        bool mipmapped = false;   // CreateTextureMipmapped: sampled trilinear and anisotropic
        bool smooth = false;      // MarkSmooth
    } slots[MARNI_MAX_TEXTURES];

    // Retire preview resources after the GPU has finished all prior reads.
    // Polling never waits and at most one deletion is submitted per present.
    struct RetiredTexture {GLuint texture;GLsync fence;};
    std::vector<RetiredTexture> retiredTextures;
    void CollectRetiredTextures(){
        for(auto it=retiredTextures.begin();it!=retiredTextures.end();++it){
            const GLenum state=glClientWaitSync(it->fence,0,0);
            if(state==GL_ALREADY_SIGNALED || state==GL_CONDITION_SATISFIED){
                glDeleteSync(it->fence);glDeleteTextures(1,&it->texture);retiredTextures.erase(it);break;
            }
        }
    }
    void ReleaseSlot(MarniHandle h) {
        if (h == MARNI_NULL_HANDLE || h >= MARNI_MAX_TEXTURES) return;
        if (slots[h].tex != 0) glDeleteTextures(1, &slots[h].tex);
        slots[h].tex = 0;
        slots[h].w = slots[h].h = 0;
        slots[h].mipmapped = false;
        slots[h].smooth = false;
    }

    void ReleaseAll() {
        for(auto& retired:retiredTextures){glDeleteSync(retired.fence);glDeleteTextures(1,&retired.texture);}
        retiredTextures.clear();
        for (ModelMesh& mesh : models) {
            glDeleteBuffers(1,&mesh.vertices); glDeleteBuffers(1,&mesh.indices); glDeleteVertexArrays(1,&mesh.vao);
        }
        models.clear();
        for (ModelMesh& mesh : skinMeshes) {
            glDeleteBuffers(1,&mesh.vertices); glDeleteBuffers(1,&mesh.indices); glDeleteVertexArrays(1,&mesh.vao);
        }
        skinMeshes.clear();
        if(modernUniformBuffer)glDeleteBuffers(1,&modernUniformBuffer);modernUniformBuffer=0;
        modernUniformDirty=true;modernUniformPrograms.clear();
        if(modernFbo)glDeleteFramebuffers(1,&modernFbo);modernFbo=0;
        if(modernColor)glDeleteTextures(1,&modernColor);modernColor=0;
        if(modernDepth)glDeleteTextures(1,&modernDepth);modernDepth=0;
        if(roomOcclusionFbo)glDeleteFramebuffers(1,&roomOcclusionFbo);roomOcclusionFbo=0;
        if(roomOcclusion)glDeleteTextures(1,&roomOcclusion);roomOcclusion=0;
        if(roomOcclusionDepth)glDeleteTextures(1,&roomOcclusionDepth);roomOcclusionDepth=0;
        roomOcclusionW=roomOcclusionH=0;roomOcclusionReady=roomOcclusionReported=false;
        if(modernPost)glDeleteProgram(modernPost);modernPost=0;
        for(GLuint* f:{&fogFbo,&fogCompositeFbo}){if(*f)glDeleteFramebuffers(1,f);*f=0;}
        for(GLuint* t:{&fogColor,&fogCompositeColor}){if(*t)glDeleteTextures(1,t);*t=0;}
        for(GLuint* program:{&fogProgram,&fogCompositeProgram}){if(*program)glDeleteProgram(*program);*program=0;}
        fogW=fogH=0;fogTried=fogReady=fogReported=false;
        modernW=modernH=0;modernWorld=false;poseTexture=0;
        for(GLuint& b:roomBuffers){if(b)glDeleteBuffers(1,&b);b=0;}
        if(modernProjected)glDeleteProgram(modernProjected);modernProjected=0;
        if(roomProgram)glDeleteProgram(roomProgram);roomProgram=0;
        if(roomVao)glDeleteVertexArrays(1,&roomVao);roomVao=0;
        if (denseProgram) { glDeleteProgram(denseProgram); denseProgram=0; }
        denseTried=false;
        if (skinProgram) { glDeleteProgram(skinProgram); skinProgram=0; }
        skinTried=false;
        for (MarniHandle h = 1; h < MARNI_MAX_TEXTURES; ++h) ReleaseSlot(h);
        if (vbo) { glDeleteBuffers(1, &vbo); vbo = 0; }
        if (vao) { glDeleteVertexArrays(1, &vao); vao = 0; }
        if (program) { glDeleteProgram(program); program = 0; }
        whiteHandle = MARNI_NULL_HANDLE;
        fontHandle  = MARNI_NULL_HANDLE;
    }
};

static MarniDX* g_pDX = nullptr;

MarniDX* Marni_DX() { return g_pDX; }

// ---------------------------------------------------------------------------
// Shader / pipeline setup
// ---------------------------------------------------------------------------

struct GLPresentationRect {long left,top,right,bottom;};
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

static GLPresentationRect BuildPresentationScissor(MarniDX::Impl* p)
{
    GLPresentationRect rect = { 0, 0,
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

static const char* kVertexSrc =
    "#version 330 core\n"
    "layout(location = 0) in vec2 aPos;\n"
    "layout(location = 1) in vec2 aUV;\n"
    "layout(location = 2) in vec4 aCol;\n"
    "layout(location = 3) in vec2 aZW;\n"      // x = depth [0,1], y = view-space w
    "uniform mat4 uMVP;\n"
    "uniform int  uPersp;\n"
    "out vec2 vUV;\n"
    "out vec4 vCol;\n"
    "out float vDepth;\n"
    "void main() {\n"
    // GL's NDC z is [-1,1]; the callers pass normalised [0,1] depth.
    "    float z = aZW.x * 2.0 - 1.0;\n"
    "    vec4 p = uMVP * vec4(aPos, z, 1.0);\n"
    // Perspective-correct path: premultiply by w so the rasteriser's divide
    // restores the same screen position while interpolating UV/colour with 1/w.
    // Clamped like the Windows VS (max(input.pos.w, 1e-4)) so a degenerate
    // vertex cannot produce a NaN.
    "    if (uPersp != 0) {\n"
    "        float w = max(aZW.y, 1e-4);\n"
    "        p = vec4(p.xy * w, p.z * w, w);\n"
    "    }\n"
    "    gl_Position = p;\n"
    "    vUV = aUV;\n"
    "    vCol = aCol;\n"
    "    vDepth = aZW.x;\n"
    "}\n";

static const char* kFragmentSrc =
    "#version 330 core\n"
    "in vec2 vUV;\n"
    "in vec4 vCol;\n"
    "in float vDepth;\n"
    "uniform sampler2D uTex;\n"
    "out vec4 oCol;\n"
    "void main() {\n"
    // Same linear view-depth varying as the D3D11 pixel shader: gl_FragCoord.z
    // alone is affine in screen space and gives incorrect planar occlusion.
    "    oCol = texture(uTex, vUV) * vCol;\n"
    "    gl_FragDepth = vDepth;\n"
    "}\n";

static GLuint CompileShader(GLenum type, const char* src)
{
    GLuint sh = glCreateShader(type);
    glShaderSource(sh, 1, &src, nullptr);
    glCompileShader(sh);

    GLint ok = 0;
    glGetShaderiv(sh, GL_COMPILE_STATUS, &ok);
    if (!ok) {
        char log[1024];
        GLsizei n = 0;
        glGetShaderInfoLog(sh, sizeof(log) - 1, &n, log);
        log[n] = '\0';
        fprintf(stderr, "[GL] shader compile failed: %s\n", log);
        glDeleteShader(sh);
        return 0;
    }
    return sh;
}

static bool BuildPipeline(MarniDX::Impl* p)
{
    GLuint vs = CompileShader(GL_VERTEX_SHADER, kVertexSrc);
    GLuint fs = CompileShader(GL_FRAGMENT_SHADER, kFragmentSrc);
    if (!vs || !fs) return false;

    p->program = glCreateProgram();
    glAttachShader(p->program, vs);
    glAttachShader(p->program, fs);
    glLinkProgram(p->program);
    glDeleteShader(vs);
    glDeleteShader(fs);

    GLint ok = 0;
    glGetProgramiv(p->program, GL_LINK_STATUS, &ok);
    if (!ok) {
        char log[1024];
        GLsizei n = 0;
        glGetProgramInfoLog(p->program, sizeof(log) - 1, &n, log);
        log[n] = '\0';
        fprintf(stderr, "[GL] program link failed: %s\n", log);
        glDeleteProgram(p->program);
        p->program = 0;
        return false;
    }

    p->uMVP = glGetUniformLocation(p->program, "uMVP");
    p->uTex = glGetUniformLocation(p->program, "uTex");
    p->uPersp = glGetUniformLocation(p->program, "uPersp");

    glGenVertexArrays(1, &p->vao);
    glBindVertexArray(p->vao);
    glGenBuffers(1, &p->vbo);
    glBindBuffer(GL_ARRAY_BUFFER, p->vbo);

    // Internal vertex layout: x, y, z, w, u, v, r, g, b, a (10 floats).
    const GLsizei stride = 10 * sizeof(float);
    glEnableVertexAttribArray(0);
    glVertexAttribPointer(0, 2, GL_FLOAT, GL_FALSE, stride, (void*)(0));
    glEnableVertexAttribArray(1);
    glVertexAttribPointer(1, 2, GL_FLOAT, GL_FALSE, stride, (void*)(4 * sizeof(float)));
    glEnableVertexAttribArray(2);
    glVertexAttribPointer(2, 4, GL_FLOAT, GL_FALSE, stride, (void*)(6 * sizeof(float)));
    glEnableVertexAttribArray(3);
    glVertexAttribPointer(3, 2, GL_FLOAT, GL_FALSE, stride, (void*)(2 * sizeof(float)));

    glBindVertexArray(0);
    return true;
}

// ---------------------------------------------------------------------------
// Internal draw
// ---------------------------------------------------------------------------

static void ApplyBlend(MarniBlend blend)
{
    switch (blend) {
    case MARNI_BLEND_ADD:
        glEnable(GL_BLEND);
        glBlendFunc(GL_ONE, GL_ONE);
        break;
    case MARNI_BLEND_DISABLE:
        glDisable(GL_BLEND);
        break;
    case MARNI_BLEND_DETAIL:
        glEnable(GL_BLEND);
        glBlendFuncSeparate(GL_DST_COLOR, GL_ONE_MINUS_SRC_ALPHA, GL_ZERO, GL_ONE);
        break;
    case MARNI_BLEND_ALPHA:
    default:
        glEnable(GL_BLEND);
        glBlendFuncSeparate(GL_SRC_ALPHA, GL_ONE_MINUS_SRC_ALPHA, GL_ONE, GL_ONE_MINUS_SRC_ALPHA);
        break;
    }
}

static void ApplySampler(MarniSampler sampler, bool mipmapped)
{
    GLint filter = (sampler == MARNI_SAMPLER_POINT || sampler == MARNI_SAMPLER_POINT_BASE) ? GL_NEAREST : GL_LINEAR;
    const bool smooth = mipmapped && (sampler == MARNI_SAMPLER_LINEAR_WRAP || sampler == MARNI_SAMPLER_LINEAR_ANISO);
    // Match D3D11's MIN_MAG_MIP_POINT sampler: point-filtered material textures
    // still choose a mip level. Sampling only level zero aliases thin seams
    // into black speckles on distant/grazing ceilings.
    const GLint minFilter = !mipmapped || sampler == MARNI_SAMPLER_POINT_BASE ? filter : sampler == MARNI_SAMPLER_POINT
        ? GL_NEAREST_MIPMAP_NEAREST : GL_LINEAR_MIPMAP_LINEAR;
    glTexParameteri(GL_TEXTURE_2D, GL_TEXTURE_MIN_FILTER, minFilter);
    glTexParameteri(GL_TEXTURE_2D, GL_TEXTURE_MAG_FILTER, filter);
    if (mipmapped) {
        // GL_TEXTURE_MAX_ANISOTROPY (core 4.6, an extension before): an
        // error where absent, cleared so it does not leak into later checks.
        glTexParameteri(GL_TEXTURE_2D, 0x84FE, smooth ? 8 : 1);
        glGetError();
    }
    const GLint wrap = (sampler == MARNI_SAMPLER_LINEAR_WRAP) ? GL_REPEAT : GL_CLAMP_TO_EDGE;
    glTexParameteri(GL_TEXTURE_2D, GL_TEXTURE_WRAP_S, wrap);
    glTexParameteri(GL_TEXTURE_2D, GL_TEXTURE_WRAP_T, wrap);
}

static void UploadModernUniforms(MarniDX::Impl*,GLuint);
static void DrawBatch(MarniDX::Impl* p, const float* verts, int vertexCount,
                      MarniHandle tex, MarniSampler sampler, MarniBlend blend,
                      bool depthTest, bool depthWrite, bool persp, bool modernLit=false)
{
    if (p == nullptr || !p->ready || p->program == 0 || vertexCount <= 0) return;

    // Y-down ortho: (0,0) top-left -> NDC (-1,+1).
    float mvp[16];BuildPresentationMatrix(mvp,p);

    GLuint texture = p->whiteHandle != MARNI_NULL_HANDLE
                   ? p->slots[p->whiteHandle].tex : 0;
    if (tex != MARNI_NULL_HANDLE && tex < MARNI_MAX_TEXTURES && p->slots[tex].tex != 0) {
        texture = p->slots[tex].tex;
    }

    GLuint program=p->program;
    if(modernLit && p->modernWorld){
        if(!p->modernProjected){std::string pixel=ModernProjectedPS(true,true);GLuint a=CompileShader(GL_VERTEX_SHADER,kVertexSrc),b=CompileShader(GL_FRAGMENT_SHADER,pixel.c_str());
            if(a&&b){GLuint pr=glCreateProgram();glAttachShader(pr,a);glAttachShader(pr,b);glLinkProgram(pr);GLint ok;glGetProgramiv(pr,GL_LINK_STATUS,&ok);if(ok)p->modernProjected=pr;else glDeleteProgram(pr);}if(a)glDeleteShader(a);if(b)glDeleteShader(b);}
        if(p->modernProjected)program=p->modernProjected;
    }
    glUseProgram(program);
    if(program==p->modernProjected)UploadModernUniforms(p,program);
    glUniformMatrix4fv(glGetUniformLocation(program,"uMVP"), 1, GL_FALSE, mvp);
    glUniform1i(glGetUniformLocation(program,"uTex"), 0);
    glUniform1i(glGetUniformLocation(program,"uPersp"), persp ? 1 : 0);

    glActiveTexture(GL_TEXTURE0);
    glBindTexture(GL_TEXTURE_2D, texture);
    ApplySampler(sampler, tex != MARNI_NULL_HANDLE && tex < MARNI_MAX_TEXTURES && p->slots[tex].tex != 0 &&
                          p->slots[tex].mipmapped);

    ApplyBlend(blend);

    if (depthTest) {
        glEnable(GL_DEPTH_TEST);
        glDepthFunc(GL_LEQUAL);
        glDepthMask(depthWrite ? GL_TRUE : GL_FALSE);
    } else {
        glDisable(GL_DEPTH_TEST);
        glDepthMask(GL_FALSE);
    }

    glBindVertexArray(p->vao);
    glBindBuffer(GL_ARRAY_BUFFER, p->vbo);
    glBufferData(GL_ARRAY_BUFFER, (GLsizeiptr)(vertexCount * 10 * sizeof(float)),
                 verts, GL_STREAM_DRAW);
    glDrawArrays(GL_TRIANGLES, 0, vertexCount);
    glBindVertexArray(0);
}

// Expand a caller vertex into the internal 10-float layout
// (x, y, z, w, u, v, r, g, b, a). `src` points at one vertex in the caller's
// layout; `hasZ`/`hasW` say which of z/w the caller already provides.
static inline void ExpandVertex(float* dst, const float* src, bool hasZ, bool hasW)
{
    if (hasZ && hasW) {
        // Already { x, y, z, w, u, v, r, g, b, a } - DrawTrianglesPersp.
        for (int i = 0; i < 11; ++i) dst[i] = src[i];
        return;
    }

    dst[0] = src[0];   // x
    dst[1] = src[1];   // y
    dst[2] = hasZ ? src[2] : 0.0f;   // z
    dst[3] = 1.0f;                   // w

    const float* rest = src + (hasZ ? 3 : 2);   // u, v, r, g, b, a
    for (int i = 0; i < 6; ++i) dst[4 + i] = rest[i];
}

// Scratch buffer for the expansion, reused across calls (single-threaded).
static float* ExpandBatch(const float* src, int vertexCount, bool hasZ, bool hasW)
{
    static float* s_buf = nullptr;
    static int s_cap = 0;
    int need = vertexCount * 10;
    if (need > s_cap) {
        float* grown = (float*)realloc(s_buf, (size_t)need * sizeof(float));
        if (grown == nullptr) return nullptr;
        s_buf = grown;
        s_cap = need;
    }
    int inStride = hasZ && hasW ? 10 : (hasZ ? 9 : 8);
    for (int v = 0; v < vertexCount; ++v) {
        ExpandVertex(s_buf + v * 10, src + v * inStride, hasZ, hasW);
    }
    return s_buf;
}

// ---------------------------------------------------------------------------
// MarniDX lifecycle
// ---------------------------------------------------------------------------

MarniDX::MarniDX() : m_pImpl(new Impl()) {}
MarniDX::~MarniDX() { Destroy(); delete m_pImpl; m_pImpl = nullptr; }

BOOL MarniDX::Create(HWND hWnd, int width, int height, BOOL fullScreen,
                     int* outWidth, int* outHeight)
{
    Impl* p = m_pImpl;
    if (p == nullptr) return FALSE;

    // The window and its GL context are created by the platform entry point
    // (main.cpp); this binds the backend to them.
    p->window = (SDL_Window*)hWnd;
    p->ctx = SDL_GL_GetCurrentContext();
    if (p->window == nullptr || p->ctx == nullptr) {
        fprintf(stderr, "[GL] Create: no window or GL context\n");
        return FALSE;
    }

    int dw = 0, dh = 0;
    SDL_GL_GetDrawableSize(p->window, &dw, &dh);
    p->width  = (dw > 0) ? dw : width;
    p->height = (dh > 0) ? dh : height;

    if (!BuildPipeline(p)) return FALSE;

    // 1x1 opaque white, the fallback for solid-colour quads.
    const DWORD white = 0xFFFFFFFFu;
    p->whiteHandle = CreateTexture(1, 1, 32, &white, nullptr, nullptr);
    if (p->whiteHandle == MARNI_NULL_HANDLE) return FALSE;

    glDisable(GL_CULL_FACE);
    glDisable(GL_SCISSOR_TEST);
    glPixelStorei(GL_UNPACK_ALIGNMENT, 1);

    p->ready = true;
    if (outWidth)  *outWidth  = p->width;
    if (outHeight) *outHeight = p->height;
    return TRUE;
}

void MarniDX::Destroy()
{
    Impl* p = m_pImpl;
    if (p == nullptr) return;
    p->ReleaseAll();
    p->ready = false;
    p->window = nullptr;
    p->ctx = nullptr;
}

BOOL MarniDX::IsReady() const
{
    return (m_pImpl != nullptr && m_pImpl->ready) ? TRUE : FALSE;
}

void MarniDX::GetBackBufferSize(DWORD* outWidth, DWORD* outHeight) const
{
    Impl* p = m_pImpl;
    if (outWidth)  *outWidth  = (p != nullptr) ? (DWORD)p->width : 0;
    if (outHeight) *outHeight = (p != nullptr) ? (DWORD)p->height : 0;
}

int MarniDX::ChangeDisplayMode(DWORD newWidth, DWORD newHeight, BOOL fullScreen)
{
    Impl* p = m_pImpl;
    if (p == nullptr || p->window == nullptr) return 0;

    SDL_SetWindowSize(p->window, (int)newWidth, (int)newHeight);
    if (fullScreen) {
        SDL_SetWindowFullscreen(p->window, SDL_WINDOW_FULLSCREEN_DESKTOP);
    } else {
        SDL_SetWindowFullscreen(p->window, 0);
    }

    int dw = 0, dh = 0;
    SDL_GL_GetDrawableSize(p->window, &dw, &dh);
    if (dw > 0) p->width = dw;
    if (dh > 0) p->height = dh;
    return 1;
}

int MarniDX::HandleWindowMessage(HWND, UINT msg, WPARAM, LPARAM)
{
    // SDL owns the event loop on this platform; the only message that matters
    // to the backend is a resize.
    if (msg == WM_SIZE && m_pImpl != nullptr && m_pImpl->window != nullptr) {
        int dw = 0, dh = 0;
        SDL_GL_GetDrawableSize(m_pImpl->window, &dw, &dh);
        if (dw > 0) m_pImpl->width = dw;
        if (dh > 0) m_pImpl->height = dh;
    }
    return 1;
}

unsigned int MarniDX::QueryVideoMemory(BOOL) const
{
    return 128u * 1024u * 1024u;
}

void MarniDX::EnumerateDisplayModes(DisplayModeInfo* outModes, int maxModes,
                                    int* outCount)
{
    int count = 0;
    int display = 0;
    int numModes = SDL_GetNumDisplayModes(display);

    for (int i = 0; i < numModes && count < maxModes; ++i) {
        SDL_DisplayMode mode;
        if (SDL_GetDisplayMode(display, i, &mode) != 0) continue;
        if (outModes != nullptr) {
            outModes[count].dwWidth       = (DWORD)mode.w;
            outModes[count].dwHeight      = (DWORD)mode.h;
            outModes[count].dwBPP         = 32;
            outModes[count].dwRefreshRate = (DWORD)mode.refresh_rate;
            outModes[count].dwFlags       = 0;
        }
        ++count;
    }
    if (outCount) *outCount = count;
}

void MarniDX::EnumerateAdapters(D3DRendererInfo* outRenderers, int max,
                                int* outCount)
{
    int count = 0;
    if (outRenderers != nullptr && max > 0) {
        const char* name = (const char*)glGetString(GL_RENDERER);
        strncpy(outRenderers[0].name, name ? name : "OpenGL", sizeof(outRenderers[0].name) - 1);
        outRenderers[0].name[sizeof(outRenderers[0].name) - 1] = '\0';
        outRenderers[0].flags = 0;
        count = 1;
    }
    if (outCount) *outCount = count;
}

void MarniDX::Clear(float r, float g, float b, float a)
{
    Impl* p = m_pImpl;
    if (p == nullptr || !p->ready) return;
    glViewport(0, 0, p->width, p->height);
    glClearColor(r, g, b, a);
    // glClear is masked by the depth write mask. The 2D path leaves it GL_FALSE
    // (DrawBatch disables it for every non-depth draw), so without forcing it
    // back on the depth buffer was never cleared at all - each frame's 3D pass
    // tested against the PREVIOUS frame's depths. Static geometry survived
    // (same depths every frame), which is why it went unnoticed; the item
    // examine screen, whose model rotates, lost everything except the few
    // fragments that happened to be no farther than last frame's surface.
    glDepthMask(GL_TRUE);
    glDisable(GL_SCISSOR_TEST);glClear(GL_COLOR_BUFFER_BIT | GL_DEPTH_BUFFER_BIT);
    SetPresentation(p->presentation,p->verticalPan);
}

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
    Impl* p = m_pImpl;
    if(p && p->ready)p->CollectRetiredTextures();
    if (p == nullptr || !p->ready || p->window == nullptr) return;
    SaveTestShot(this);
    SDL_GL_SwapWindow(p->window);
}

// ---------------------------------------------------------------------------
// Textures
// ---------------------------------------------------------------------------

MarniHandle MarniDX::CreateTexture(int width, int height, int bpp,
                                   const void* pixelData,
                                   int* outWidth, int* outHeight)
{
    Impl* p = m_pImpl;
    if (p == nullptr || width <= 0 || height <= 0 || pixelData == nullptr) {
        return MARNI_NULL_HANDLE;
    }

    // Only the layouts the game actually uploads are supported here: 32-bit
    // RGBA (r in the lowest byte) and 24-bit BGR. Everything else is converted
    // by the caller before reaching this point.
    const unsigned char* src = (const unsigned char*)pixelData;
    const unsigned char* upload = src;
    unsigned char* converted = nullptr;

    if (bpp == 24) {
        converted = (unsigned char*)malloc((size_t)width * height * 4);
        if (converted == nullptr) return MARNI_NULL_HANDLE;
        for (int i = 0; i < width * height; ++i) {
            converted[i * 4 + 0] = src[i * 3 + 2];  // R
            converted[i * 4 + 1] = src[i * 3 + 1];  // G
            converted[i * 4 + 2] = src[i * 3 + 0];  // B
            converted[i * 4 + 3] = 0xFF;
        }
        upload = converted;
    } else if (bpp != 32) {
        return MARNI_NULL_HANDLE;
    }

    MarniHandle handle = MARNI_NULL_HANDLE;
    for (MarniHandle h = 1; h < MARNI_MAX_TEXTURES; ++h) {
        if (p->slots[h].tex == 0) { handle = h; break; }
    }
    if (handle == MARNI_NULL_HANDLE) {
        free(converted);
        return MARNI_NULL_HANDLE;
    }

    GLuint tex = 0;
    glGenTextures(1, &tex);
    glBindTexture(GL_TEXTURE_2D, tex);
    glTexParameteri(GL_TEXTURE_2D, GL_TEXTURE_WRAP_S, GL_CLAMP_TO_EDGE);
    glTexParameteri(GL_TEXTURE_2D, GL_TEXTURE_WRAP_T, GL_CLAMP_TO_EDGE);
    glTexImage2D(GL_TEXTURE_2D, 0, GL_RGBA8, width, height, 0,
                 GL_RGBA, GL_UNSIGNED_BYTE, upload);
    glBindTexture(GL_TEXTURE_2D, 0);

    free(converted);

    p->slots[handle].tex = tex;
    p->slots[handle].w = width;
    p->slots[handle].h = height;

    if (outWidth)  *outWidth  = width;
    if (outHeight) *outHeight = height;
    return handle;
}

MarniHandle MarniDX::CreateTextureMipmapped(int width, int height, const void* rgbaPixels)
{
    Impl* p = m_pImpl;
    if (p == nullptr || width <= 0 || height <= 0 || rgbaPixels == nullptr) return MARNI_NULL_HANDLE;
    MarniHandle handle = MARNI_NULL_HANDLE;
    for (MarniHandle h = 1; h < MARNI_MAX_TEXTURES; ++h) {
        if (p->slots[h].tex == 0) { handle = h; break; }
    }
    if (handle == MARNI_NULL_HANDLE) return MARNI_NULL_HANDLE;
    // GL 3.3 supports mip generation for rectangular and odd-sized images.
    GLuint tex = 0;
    glGenTextures(1, &tex);
    glBindTexture(GL_TEXTURE_2D, tex);
    glTexParameteri(GL_TEXTURE_2D, GL_TEXTURE_WRAP_S, GL_CLAMP_TO_EDGE);
    glTexParameteri(GL_TEXTURE_2D, GL_TEXTURE_WRAP_T, GL_CLAMP_TO_EDGE);
    int count=1;for(int size=std::max(width,height);size>1;size/=2)++count;
    if(re1_glTexStorage2D){re1_glTexStorage2D(GL_TEXTURE_2D,count,GL_RGBA8,width,height);glTexSubImage2D(GL_TEXTURE_2D,0,0,0,width,height,GL_RGBA,GL_UNSIGNED_BYTE,rgbaPixels);}
    else glTexImage2D(GL_TEXTURE_2D,0,GL_RGBA8,width,height,0,GL_RGBA,GL_UNSIGNED_BYTE,rgbaPixels);
    glTexParameteri(GL_TEXTURE_2D,GL_TEXTURE_MAX_LEVEL,count-1);
    glGenerateMipmap(GL_TEXTURE_2D);
    glBindTexture(GL_TEXTURE_2D, 0);
    p->slots[handle].tex = tex;
    p->slots[handle].w = width;
    p->slots[handle].h = height;
    p->slots[handle].mipmapped = true;
    return handle;
}

void MarniDX::MarkSmooth(MarniHandle tex)
{
    if (m_pImpl != nullptr && tex > 0 && tex < MARNI_MAX_TEXTURES) m_pImpl->slots[tex].smooth = true;
}

MarniHandle MarniDX::CreateTextureCompressed(int width, int height, int format, int mipCount,
                                             const void* blocks, unsigned int bytes)
{
    Impl* p = m_pImpl;
    if (p == nullptr || width <= 0 || height <= 0 || mipCount <= 0 || mipCount > 16 || blocks == nullptr) return MARNI_NULL_HANDLE;
    if (format != 1 && format != 3) return MARNI_NULL_HANDLE;
    MarniHandle handle = MARNI_NULL_HANDLE;
    for (MarniHandle h = 1; h < MARNI_MAX_TEXTURES; ++h) if (p->slots[h].tex == 0) { handle = h; break; }
    if (handle == MARNI_NULL_HANDLE) return MARNI_NULL_HANDLE;
    const GLenum internalFormat = format == 1 ? 0x83F1 /* COMPRESSED_RGBA_S3TC_DXT1_EXT */ : 0x83F3 /* DXT5 */;
    const unsigned int blockBytes = format == 1 ? 8 : 16;
    GLuint tex = 0;
    glGenTextures(1, &tex);
    glBindTexture(GL_TEXTURE_2D, tex);
    glTexParameteri(GL_TEXTURE_2D, GL_TEXTURE_WRAP_S, GL_CLAMP_TO_EDGE);
    glTexParameteri(GL_TEXTURE_2D, GL_TEXTURE_WRAP_T, GL_CLAMP_TO_EDGE);
    const unsigned char* cursor = (const unsigned char*)blocks;
    unsigned int used = 0;
    for (int level = 0; level < mipCount; ++level) {
        const int w = std::max(1, width >> level), h = std::max(1, height >> level);
        const unsigned int size = (unsigned int)((w + 3) / 4) * (unsigned int)((h + 3) / 4) * blockBytes;
        if (used + size > bytes) { glBindTexture(GL_TEXTURE_2D, 0); glDeleteTextures(1, &tex); return MARNI_NULL_HANDLE; }
        glCompressedTexImage2D(GL_TEXTURE_2D, level, internalFormat, w, h, 0, (GLsizei)size, cursor + used);
        used += size;
    }
    glTexParameteri(GL_TEXTURE_2D, GL_TEXTURE_MAX_LEVEL, mipCount - 1);
    glBindTexture(GL_TEXTURE_2D, 0);
    p->slots[handle].tex = tex;
    p->slots[handle].w = width;
    p->slots[handle].h = height;
    p->slots[handle].mipmapped = true;
    return handle;
}

// Port addition: never sample partial data. The preview's handle remains
// stable in room draw lists while the completed resource replaces its slot.
MarniHandle MarniDX::BeginTextureUpload(int width,int height){
    Impl* p=m_pImpl;if(!p || width<=0 || height<=0)return 0;
    MarniHandle handle=0;for(MarniHandle h=1;h<MARNI_MAX_TEXTURES;++h)if(!p->slots[h].tex){handle=h;break;}if(!handle)return 0;
    GLuint texture=0;glGenTextures(1,&texture);glBindTexture(GL_TEXTURE_2D,texture);
    glTexParameteri(GL_TEXTURE_2D,GL_TEXTURE_WRAP_S,GL_CLAMP_TO_EDGE);glTexParameteri(GL_TEXTURE_2D,GL_TEXTURE_WRAP_T,GL_CLAMP_TO_EDGE);
    int count=1;for(int size=std::max(width,height);size>1;size/=2)++count;
    if(re1_glTexStorage2D)re1_glTexStorage2D(GL_TEXTURE_2D,count,GL_RGBA8,width,height);
    else for(int level=0;level<count;++level)glTexImage2D(GL_TEXTURE_2D,level,GL_RGBA8,std::max(1,width>>level),std::max(1,height>>level),0,GL_RGBA,GL_UNSIGNED_BYTE,nullptr);
    glTexParameteri(GL_TEXTURE_2D,GL_TEXTURE_MAX_LEVEL,count-1);glBindTexture(GL_TEXTURE_2D,0);
    p->slots[handle].tex=texture;p->slots[handle].w=width;p->slots[handle].h=height;p->slots[handle].mipmapped=true;return handle;
}
bool MarniDX::UploadTextureRows(MarniHandle handle,int level,int y,int rows,const void* pixels){
    Impl* p=m_pImpl;if(!p || handle<=0 || handle>=MARNI_MAX_TEXTURES || !p->slots[handle].tex || !pixels)return false;
    auto& s=p->slots[handle];int levels=1;for(int n=std::max(s.w,s.h);n>1;n/=2)++levels;
    if(level<0 || level>=levels)return false;const int w=std::max(1,s.w>>level),h=std::max(1,s.h>>level);
    if(y<0 || rows<=0 || y>h || rows>h-y)return false;
    glBindTexture(GL_TEXTURE_2D,s.tex);glTexSubImage2D(GL_TEXTURE_2D,level,0,y,w,rows,GL_RGBA,GL_UNSIGNED_BYTE,pixels);glBindTexture(GL_TEXTURE_2D,0);return true;
}
bool MarniDX::ReplaceTexture(MarniHandle destination,MarniHandle prepared){
    Impl* p=m_pImpl;if(!p || destination<=0 || prepared<=0 || destination>=MARNI_MAX_TEXTURES || prepared>=MARNI_MAX_TEXTURES || destination==prepared || !p->slots[prepared].tex)return false;
    if(p->slots[destination].tex){
        GLsync fence=glFenceSync(GL_SYNC_GPU_COMMANDS_COMPLETE,0);
        if(fence)p->retiredTextures.push_back({p->slots[destination].tex,fence});
        else glDeleteTextures(1,&p->slots[destination].tex);
    }
    p->slots[destination]=p->slots[prepared];p->slots[prepared]=Impl::TexSlot();return true;
}

MarniHandle MarniDX::CreateTextureFromBits(CMarniBits* bits)
{
    if (bits == nullptr || bits->m_pPixelData == nullptr) return MARNI_NULL_HANDLE;
    return CreateTexture((int)bits->m_width, (int)bits->m_height,
                         (int)bits->m_bitDepth, bits->m_pPixelData, nullptr, nullptr);
}

BOOL MarniDX::UpdateTexturePixels(MarniHandle tex, const void* pixelData,
                                  int width, int height, int bpp)
{
    Impl* p = m_pImpl;
    if (p == nullptr || tex == MARNI_NULL_HANDLE || tex >= MARNI_MAX_TEXTURES) return FALSE;
    if (p->slots[tex].tex == 0 || pixelData == nullptr) return FALSE;
    if (width != p->slots[tex].w || height != p->slots[tex].h) return FALSE;
    if (bpp != 32) return FALSE;

    glBindTexture(GL_TEXTURE_2D, p->slots[tex].tex);
    glTexSubImage2D(GL_TEXTURE_2D, 0, 0, 0, width, height,
                    GL_RGBA, GL_UNSIGNED_BYTE, pixelData);
    glBindTexture(GL_TEXTURE_2D, 0);
    return TRUE;
}

void MarniDX::GetTextureSize(MarniHandle tex, int* outWidth, int* outHeight) const
{
    Impl* p = m_pImpl;
    if (outWidth)  *outWidth  = 0;
    if (outHeight) *outHeight = 0;
    if (p == nullptr || tex == MARNI_NULL_HANDLE || tex >= MARNI_MAX_TEXTURES) return;
    if (outWidth)  *outWidth  = p->slots[tex].w;
    if (outHeight) *outHeight = p->slots[tex].h;
}

void MarniDX::DestroyTexture(MarniHandle tex)
{
    if (m_pImpl != nullptr) m_pImpl->ReleaseSlot(tex);
}

MarniHandle MarniDX::WhiteTexture() const
{
    return (m_pImpl != nullptr) ? m_pImpl->whiteHandle : MARNI_NULL_HANDLE;
}

// ---------------------------------------------------------------------------
// Drawing
// ---------------------------------------------------------------------------

void MarniDX::DrawSprite(float x, float y, float w, float h,
                         float u0, float v0, float u1, float v1,
                         DWORD color, MarniHandle tex,
                         MarniSampler sampler, MarniBlend blend)
{
    float r = ((color >> 16) & 0xFF) / 255.0f;
    float g = ((color >> 8)  & 0xFF) / 255.0f;
    float b = ( color        & 0xFF) / 255.0f;
    float a = ((color >> 24) & 0xFF) / 255.0f;

    float x1 = x + w, y1 = y + h;
    const float verts[6 * 8] = {
        x,  y,  u0, v0, r, g, b, a,
        x1, y,  u1, v0, r, g, b, a,
        x,  y1, u0, v1, r, g, b, a,
        x,  y1, u0, v1, r, g, b, a,
        x1, y,  u1, v0, r, g, b, a,
        x1, y1, u1, v1, r, g, b, a,
    };
    if (sampler == MARNI_SAMPLER_POINT && m_pImpl != nullptr && tex > 0 && tex < MARNI_MAX_TEXTURES &&
        m_pImpl->slots[tex].smooth) sampler = MARNI_SAMPLER_LINEAR_ANISO;
    const float* expanded = ExpandBatch(verts, 6, false, false);
    if (expanded != nullptr) {
        DrawBatch(m_pImpl, expanded, 6, tex, sampler, blend, false, false, false);
    }
}

void MarniDX::DrawRect(int x, int y, int w, int h, DWORD color)
{
    DrawSprite((float)x, (float)y, (float)w, (float)h,
               0.0f, 0.0f, 1.0f, 1.0f, color,
               (m_pImpl != nullptr) ? m_pImpl->whiteHandle : MARNI_NULL_HANDLE,
               MARNI_SAMPLER_POINT, MARNI_BLEND_ALPHA);
}

void MarniDX::DrawLine(float x0, float y0, float x1, float y1,
                       float thickness, DWORD color)
{
    float dx = x1 - x0;
    float dy = y1 - y0;
    float len = sqrtf(dx * dx + dy * dy);
    if (len <= 0.0f) return;

    // Perpendicular offset of half the thickness.
    float nx = -dy / len * (thickness * 0.5f);
    float ny =  dx / len * (thickness * 0.5f);

    float r = ((color >> 16) & 0xFF) / 255.0f;
    float g = ((color >> 8)  & 0xFF) / 255.0f;
    float b = ( color        & 0xFF) / 255.0f;
    float a = ((color >> 24) & 0xFF) / 255.0f;

    float ax = x0 + nx, ay = y0 + ny;
    float bx = x1 + nx, by = y1 + ny;
    float cx = x1 - nx, cy = y1 - ny;
    float ex = x0 - nx, ey = y0 - ny;

    const float verts[6 * 8] = {
        ax, ay, 0.0f, 0.0f, r, g, b, a,
        bx, by, 1.0f, 0.0f, r, g, b, a,
        ex, ey, 0.0f, 1.0f, r, g, b, a,
        ex, ey, 0.0f, 1.0f, r, g, b, a,
        bx, by, 1.0f, 0.0f, r, g, b, a,
        cx, cy, 1.0f, 1.0f, r, g, b, a,
    };
    const float* expanded = ExpandBatch(verts, 6, false, false);
    if (expanded != nullptr) {
        DrawBatch(m_pImpl, expanded, 6,
                  (m_pImpl != nullptr) ? m_pImpl->whiteHandle : MARNI_NULL_HANDLE,
                  MARNI_SAMPLER_POINT, MARNI_BLEND_ALPHA,
                  false, false, false);
    }
}

void MarniDX::DrawTriangles(const float* verts, int triCount, MarniHandle tex,
                            MarniSampler sampler, MarniBlend blend)
{
    if (verts == nullptr || triCount <= 0) return;
    const float* expanded = ExpandBatch(verts, triCount * 3, false, false);
    if (expanded != nullptr) {
        DrawBatch(m_pImpl, expanded, triCount * 3, tex, sampler, blend,
                  false, false, false);
    }
}

void MarniDX::DrawTrianglesPersp(const float* verts, int triCount, MarniHandle tex,
                                 MarniSampler sampler, MarniBlend blend,
                                 bool depthTest)
{
    // Input is already { x, y, z, w, u, v, r, g, b, a }.
    if (verts == nullptr || triCount <= 0) return;
    const float* expanded = ExpandBatch(verts, triCount * 3, true, true);
    if (expanded != nullptr) {
        // Test only, never write: translucent geometry must not hide the
        // depth-tested fade polys behind it.
        DrawBatch(m_pImpl, expanded, triCount * 3, tex, sampler, blend,
                  depthTest, false, true);
    }
}


// Port addition: raw immutable dense TMD meshes. Resolve the two GL3.3 calls
// locally; old contexts without them retain the CPU model path.
static PFNGLUNIFORM4FVPROC s_denseUniform4fv = nullptr;
static PFNGLDRAWELEMENTSPROC s_denseDrawElements = nullptr;
static int s_nextDenseModelHandle = 1;
static void UploadModernUniforms(MarniDX::Impl*,GLuint);
static const char* kDenseVertexSrc=R"(#version 330 core
layout(location=0) in vec3 position;
layout(location=1) in vec3 normal;
layout(location=2) in vec3 color;
layout(location=3) in vec2 uv;
layout(location=4) in vec3 triA;
layout(location=5) in vec3 triB;
layout(location=6) in vec3 triC;
uniform mat4 presentation, model;
uniform vec4 direction[3],lightColor[3],ambient,tint,flatNormal,projection,clipping,mode;
out vec2 vUV;out vec4 vCol;out float vDepth;out vec3 vWorld,vNormal,vAlbedo;
uniform vec4 modelCamera[4];
void main() {
 vec3 v=(model*vec4(position,1)).xyz;
 vec3 ta=(model*vec4(triA,1)).xyz,tb=(model*vec4(triB,1)).xyz,tc=(model*vec4(triC,1)).xyz;
 float meanZ=(ta.z+tb.z+tc.z)*(1.0/3.0);
 float iza=projection.x/max(ta.z,1e-4),izb=projection.x/max(tb.z,1e-4),izc=projection.x/max(tc.z,1e-4);
 vec2 a=vec2(projection.w+ta.x*iza*projection.y,clipping.x-ta.y*iza*projection.z);
 vec2 b=vec2(projection.w+tb.x*izb*projection.y,clipping.x-tb.y*izb*projection.z);
 vec2 c=vec2(projection.w+tc.x*izc*projection.y,clipping.x-tc.y*izc*projection.z);
 float area=(b.x-a.x)*(c.y-a.y)-(c.x-a.x)*(b.y-a.y);
 float valid=step(clipping.y,min(ta.z,min(tb.z,tc.z)))*step(clipping.z,meanZ)*(1-step(clipping.w,meanZ))*(1-step(area,0));
 float z=max(v.z,1e-4);
 float iz=projection.x/z;
 float sx=projection.w+v.x*iz*projection.y;
 float sy=clipping.x-v.y*iz*projection.z;
 float depth=clamp((v.z-1.0)*(1.0/131071.0),0,1);
 vec4 p=presentation*vec4(sx,sy,0,1);
 gl_Position=mix(vec4(0,0,-2,1),vec4(p.xy*z,(depth*2-1)*z,z),valid);
 vDepth=depth;vUV=uv;
 vec3 rgb;
 if(mode.x!=0) rgb=any(notEqual(tint.xyz,vec3(0)))?tint.xyz:color;
 else {
  vec3 n=all(equal(normal,vec3(0)))?flatNormal.xyz:normal;
  n=mat3(model)*n;rgb=ambient.xyz;
  for(int j=0;j<3;++j) rgb+=max(-dot(n,direction[j].xyz),0)*lightColor[j].xyz;
  rgb=min(rgb,vec3(1))*color*tint.xyz;
 }
 vCol=vec4(rgb,1);
 vec3 n=mat3(model)*(all(equal(normal,vec3(0)))?flatNormal.xyz:normal);
 vWorld=modelCamera[0].xyz+modelCamera[1].xyz*v.x-modelCamera[2].xyz*v.y+modelCamera[3].xyz*v.z;
 vNormal=modelCamera[1].xyz*n.x-modelCamera[2].xyz*n.y+modelCamera[3].xyz*n.z;vAlbedo=color*tint.xyz;
}
)";
static bool EnsureDenseModelPipeline(MarniDX::Impl* p)
{
    if (p->denseTried)
    {
        return p->denseProgram != 0;
    }
    p->denseTried = true;
    s_denseUniform4fv = (PFNGLUNIFORM4FVPROC)SDL_GL_GetProcAddress("glUniform4fv");
    s_denseDrawElements = (PFNGLDRAWELEMENTSPROC)SDL_GL_GetProcAddress("glDrawElements");
    if (!s_denseUniform4fv || !s_denseDrawElements)
    {
        return false;
    }
    std::string pixel=std::string("#version 330 core\n")+ModernLightingShader(true,true)+R"(
uniform sampler2D uTex;in vec2 vUV;in vec4 vCol;in float vDepth;in vec3 vWorld,vNormal,vAlbedo;out vec4 oCol;
void main(){vec4 t=texture(uTex,vUV);oCol=t*vCol;if(mlEnv.x>.5)oCol.rgb=mlShade(t.rgb*vAlbedo,vWorld,vNormal,1.0,0.0,mlCamera[0].xyz,1.0);gl_FragDepth=vDepth;})";
    GLuint vs=CompileShader(GL_VERTEX_SHADER,kDenseVertexSrc),fs=CompileShader(GL_FRAGMENT_SHADER,pixel.c_str());
    if (!vs || !fs)
    {
        if (vs)
        {
            glDeleteShader(vs);
        }
        if (fs)
        {
            glDeleteShader(fs);
        }
        return false;
    }
    GLuint program = glCreateProgram();
    glAttachShader(program, vs);
    glAttachShader(program, fs);
    glLinkProgram(program);
    glDeleteShader(vs);
    glDeleteShader(fs);
    GLint ok = 0;
    glGetProgramiv(program, GL_LINK_STATUS, &ok);
    if (!ok)
    {
        char log[1024];
        GLsizei n = 0;
        glGetProgramInfoLog(program, sizeof(log) - 1, &n, log);
        log[n] = 0;
        fprintf(stderr, "[GL] dense model link failed: %s\n", log);
        glDeleteProgram(program);
        return false;
    }
    p->denseProgram = program;
    const char* names[] = {"presentation", "model", "direction", "lightColor", "ambient", "tint", "flatNormal", "projection", "clipping", "mode", "modelCamera"};
    for (int i = 0; i < 11; ++i)
    {
        p->denseUniforms[i] = glGetUniformLocation(program, names[i]);
    }
    return true;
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
    Impl::ModelMesh mesh = {s_nextDenseModelHandle++, 0, 0, 0, indexCount};
// Ignore pre-existing errors; only this allocation decides CPU fallback.
    for (int i = 0; i < 16 && glGetError() != GL_NO_ERROR; ++i) {}
    glGenVertexArrays(1, &mesh.vao);
    glBindVertexArray(mesh.vao);
    glGenBuffers(1, &mesh.vertices);
    glBindBuffer(GL_ARRAY_BUFFER, mesh.vertices);
    glBufferData(GL_ARRAY_BUFFER, (GLsizeiptr)indexCount * 80, expanded.data(), GL_STATIC_DRAW);
    glGenBuffers(1, &mesh.indices);
    glBindBuffer(GL_ELEMENT_ARRAY_BUFFER, mesh.indices);
    glBufferData(GL_ELEMENT_ARRAY_BUFFER, (GLsizeiptr)indexCount * sizeof(unsigned int),
                 expandedIndices.data(), GL_STATIC_DRAW);
    const int counts[] = {3, 3, 3, 2, 3, 3, 3}, offsets[] = {0, 12, 24, 36, 44, 56, 68};
    for (int i = 0; i < 7; ++i)
    {
        glVertexAttribPointer(i, counts[i], GL_FLOAT, GL_FALSE, 80, (const void*)(uintptr_t)offsets[i]);
        glEnableVertexAttribArray(i);
    }
    bool ok = mesh.vao && mesh.vertices && mesh.indices && glGetError() == GL_NO_ERROR;
    glBindVertexArray(0);
    if (!ok)
    {
        fprintf(stderr, "[gpu-models] GL immutable buffer allocation failed\n");
        if (mesh.vertices)
        {
            glDeleteBuffers(1, &mesh.vertices);
        }
        if (mesh.indices)
        {
            glDeleteBuffers(1, &mesh.indices);
        }
        if (mesh.vao)
        {
            glDeleteVertexArrays(1, &mesh.vao);
        }
        return 0;
    }
    try
    {
        p->models.push_back(mesh);
    }
    catch (const std::bad_alloc&)
    {
        glDeleteBuffers(1, &mesh.vertices);
        glDeleteBuffers(1, &mesh.indices);
        glDeleteVertexArrays(1, &mesh.vao);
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
            glDeleteBuffers(1, &i->vertices);
            glDeleteBuffers(1, &i->indices);
            glDeleteVertexArrays(1, &i->vao);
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

// See-through bodies (MarniModelView::ghost): by a constant factor, after a
// pass that only writes depth.
static void BeginGhost(const MarniModelView& view)
{
    ApplyBlend(MARNI_BLEND_ALPHA);
    if (view.depthOnly) glColorMask(GL_FALSE, GL_FALSE, GL_FALSE, GL_FALSE);
    else if (view.ghost > 0.0f) {
        glBlendColor(0.0f, 0.0f, 0.0f, 1.0f - view.ghost);
        glBlendFunc(GL_CONSTANT_ALPHA, GL_ONE_MINUS_CONSTANT_ALPHA);
    }
}
static void EndGhost(const MarniModelView& view)
{
    if (view.depthOnly) glColorMask(GL_TRUE, GL_TRUE, GL_TRUE, GL_TRUE);
}

bool MarniDX::DrawModelMesh(int handle, const MarniModelView& view, MarniHandle tex,
                            MarniSampler sampler, float bandMin, float bandMax)
{
    Impl* p = m_pImpl;
    if (!p || !p->ready || !p->denseProgram || !s_denseUniform4fv || !s_denseDrawElements)
    {
        fprintf(stderr, "[gpu-models] GL Draw failed: backend/pipeline unavailable\n");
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
        fprintf(stderr, "[gpu-models] GL Draw failed: stale mesh handle %d\n", handle);
        return false;
    }
    float present[16] = {};
    present[0] = 2.0f / p->width;
    present[5] = -2.0f / p->height;
    present[10] = 1;
    present[12] = -1;
    present[13] = 1;
    present[15] = 1;
    float projection[] = {view.focal, view.scaleX, view.scaleY, view.centerX}, clip[] = {view.centerY, view.nearZ, bandMin, bandMax},
                         mode[]
                         = {(float)view.unlit, 0, 0, 0};
    glUseProgram(p->denseProgram);
    UploadModernUniforms(p,p->denseProgram);
    glUniform4fv(p->denseUniforms[10],4,&p->modernFrame.camera[0][0]);
    glUniform1i(glGetUniformLocation(p->denseProgram,"uTex"),0);
    BuildPresentationMatrix(present,p);
    glUniformMatrix4fv(p->denseUniforms[0], 1, GL_FALSE, present);
    glUniformMatrix4fv(p->denseUniforms[1], 1, GL_FALSE, view.matrix);
    s_denseUniform4fv(p->denseUniforms[2], 3, &view.lightDirection[0][0]);
    s_denseUniform4fv(p->denseUniforms[3], 3, &view.lightColor[0][0]);
    s_denseUniform4fv(p->denseUniforms[4], 1, view.ambient);
    s_denseUniform4fv(p->denseUniforms[5], 1, view.tint);
    s_denseUniform4fv(p->denseUniforms[6], 1, view.flatNormal);
    s_denseUniform4fv(p->denseUniforms[7], 1, projection);
    s_denseUniform4fv(p->denseUniforms[8], 1, clip);
    s_denseUniform4fv(p->denseUniforms[9], 1, mode);
    GLuint texture = p->whiteHandle != MARNI_NULL_HANDLE ? p->slots[p->whiteHandle].tex : 0;
    if (tex != MARNI_NULL_HANDLE && tex < MARNI_MAX_TEXTURES && p->slots[tex].tex)
    {
        texture = p->slots[tex].tex;
    }
    glActiveTexture(GL_TEXTURE0);
    glBindTexture(GL_TEXTURE_2D, texture);
    ApplySampler(sampler, tex != MARNI_NULL_HANDLE && tex < MARNI_MAX_TEXTURES && p->slots[tex].tex != 0 &&
                          p->slots[tex].mipmapped);
    BeginGhost(view);
    glDisable(GL_CULL_FACE);
    glEnable(GL_DEPTH_TEST);
    glDepthFunc(GL_LEQUAL);
    glDepthMask(GL_TRUE);
    glBindVertexArray(mesh->vao);
    s_denseDrawElements(GL_TRIANGLES, (GLsizei)mesh->count, GL_UNSIGNED_INT, nullptr);
    glBindVertexArray(0);
    glDisable(GL_DEPTH_TEST);
    EndGhost(view);
    glDepthMask(GL_FALSE);
    return true;
}


// Port addition: smooth skinned character meshes - GL3.3 twin of the D3D11
// kSkinnedModelShader (see MarniDX.cpp): per-corner skinning so the whole-
// triangle rejection runs on the skinned triangle, dense-model lighting.
static const char* kSkinnedVertexSrc=R"(#version 330 core
layout(location=0) in vec3 normal;
layout(location=1) in vec2 uv;
layout(location=2) in vec3 sel;
layout(location=3) in vec3 p0; layout(location=4) in vec4 j0; layout(location=5) in vec4 w0;
layout(location=6) in vec3 p1; layout(location=7) in vec4 j1; layout(location=8) in vec4 w1;
layout(location=9) in vec3 p2; layout(location=10) in vec4 j2; layout(location=11) in vec4 w2;
layout(location=12) in vec4 material;
uniform mat4 presentation;
uniform mat4 bones[32];
uniform vec4 direction[3],lightColor[3],ambient,tint,flatNormal,projection,clipping,mode;
uniform vec4 modelCamera[4];
out vec2 vUV;out vec4 vCol;out float vDepth,vMaterial;out vec3 vWorld,vNormal,vAlbedo;
mat4 skinOf(vec4 j, vec4 w){return bones[int(j.x)]*w.x+bones[int(j.y)]*w.y+bones[int(j.z)]*w.z+bones[int(j.w)]*w.w;}
void main() {
 mat4 m0=skinOf(j0,w0), m1=skinOf(j1,w1), m2=skinOf(j2,w2);
 vec3 ta=(m0*vec4(p0,1)).xyz, tb=(m1*vec4(p1,1)).xyz, tc=(m2*vec4(p2,1)).xyz;
 vec3 v=ta*sel.x+tb*sel.y+tc*sel.z;
 mat4 model=m0*sel.x+m1*sel.y+m2*sel.z;
 float meanZ=(ta.z+tb.z+tc.z)*(1.0/3.0);
 float iza=projection.x/max(ta.z,1e-4),izb=projection.x/max(tb.z,1e-4),izc=projection.x/max(tc.z,1e-4);
 vec2 a=vec2(projection.w+ta.x*iza*projection.y,clipping.x-ta.y*iza*projection.z);
 vec2 b=vec2(projection.w+tb.x*izb*projection.y,clipping.x-tb.y*izb*projection.z);
 vec2 c=vec2(projection.w+tc.x*izc*projection.y,clipping.x-tc.y*izc*projection.z);
 float area=(b.x-a.x)*(c.y-a.y)-(c.x-a.x)*(b.y-a.y);
 float valid=step(clipping.y,min(ta.z,min(tb.z,tc.z)))*step(clipping.z,meanZ)*(1-step(clipping.w,meanZ))*(1-step(area,0));
 float z=max(v.z,1e-4);
 float iz=projection.x/z;
 float sx=projection.w+v.x*iz*projection.y;
 float sy=clipping.x-v.y*iz*projection.z;
 float depth=clamp((v.z-1.0)*(1.0/131071.0),0,1);
 vec4 p=presentation*vec4(sx,sy,0,1);
 gl_Position=mix(vec4(0,0,-2,1),vec4(p.xy*z,(depth*2-1)*z,z),valid);
 vDepth=depth;vUV=uv;
 vec3 n=mat3(model)*normal;   // unnormalized, exactly like the dense shader
 vec3 rgb;
 if(mode.x!=0) rgb=any(notEqual(tint.xyz,vec3(0)))?tint.xyz:vec3(1);
 else {
  rgb=ambient.xyz;
  for(int k=0;k<3;++k) rgb+=max(-dot(n,direction[k].xyz),0)*lightColor[k].xyz;
  rgb=min(rgb,vec3(1))*tint.xyz;
 }
 vCol=vec4(rgb*material.yzw,1);
 vWorld=modelCamera[0].xyz+modelCamera[1].xyz*v.x-modelCamera[2].xyz*v.y+modelCamera[3].xyz*v.z;
 vNormal=modelCamera[1].xyz*n.x-modelCamera[2].xyz*n.y+modelCamera[3].xyz*n.z;vAlbedo=tint.xyz*material.yzw;vMaterial=material.x;
}
)";
static int s_nextSkinnedHandle = 1;
static const unsigned int kSkinFloats = 45;
static bool EnsureSkinnedModelPipeline(MarniDX::Impl* p)
{
    if (p->skinTried) return p->skinProgram != 0;
    p->skinTried = true;
    if (!EnsureDenseModelPipeline(p)) return false;
    std::string pixel=std::string("#version 330 core\n")+ModernLightingShader(true,true)+"uniform sampler2D uTex;\n#define CH_TEX(uv) texture(uTex,uv)\n"+ModernCharacterShader()+R"(
in vec2 vUV;in vec4 vCol;in float vDepth,vMaterial;in vec3 vWorld,vNormal,vAlbedo;out vec4 oCol;
void main(){vec4 t=texture(uTex,vUV);oCol=t*vCol;if(mlEnv.x>.5)oCol.rgb=chShade(vAlbedo,vUV,vWorld,vNormal,vMaterial,mlCamera[0].xyz);gl_FragDepth=vDepth;})";
    GLuint vs=CompileShader(GL_VERTEX_SHADER,kSkinnedVertexSrc),fs=CompileShader(GL_FRAGMENT_SHADER,pixel.c_str());
    if (!vs || !fs) { if (vs) glDeleteShader(vs); if (fs) glDeleteShader(fs); return false; }
    GLuint program = glCreateProgram();
    glAttachShader(program, vs); glAttachShader(program, fs);
    glLinkProgram(program);
    glDeleteShader(vs); glDeleteShader(fs);
    GLint ok = 0;
    glGetProgramiv(program, GL_LINK_STATUS, &ok);
    if (!ok) {
        char log[1024]; GLsizei n = 0;
        glGetProgramInfoLog(program, sizeof(log) - 1, &n, log); log[n] = 0;
        fprintf(stderr, "[GL] skinned model link failed: %s\n", log);
        glDeleteProgram(program);
        return false;
    }
    p->skinProgram = program;
    return true;
}

int MarniDX::CreateSkinnedMesh(const MarniSkinVertex* vertices, unsigned int vertexCount,
                               const WORD* indices, unsigned int indexCount)
{
    Impl* p = m_pImpl;
    if (!p || !p->ready || !vertices || !indices || vertexCount < 3 || indexCount < 3 || indexCount % 3 ||
        indexCount > 1572864 || !EnsureSkinnedModelPipeline(p)) return 0;
    for (unsigned int i = 0; i < indexCount; ++i) if (indices[i] >= vertexCount) return 0;
    std::vector<float> expanded((size_t)indexCount * kSkinFloats);
    std::vector<unsigned int> order(indexCount);
    for (unsigned int t = 0; t < indexCount; t += 3)
        for (unsigned int c = 0; c < 3; ++c) {
            float* o = &expanded[(size_t)(t + c) * kSkinFloats];
            const MarniSkinVertex& own = vertices[indices[t + c]];
            memcpy(o, own.normal, 12); memcpy(o + 3, own.uv, 8);
            o[5] = c == 0; o[6] = c == 1; o[7] = c == 2;
            for (unsigned int k = 0; k < 3; ++k) {
                const MarniSkinVertex& v = vertices[indices[t + k]];
                memcpy(o + 8 + k * 11, v.pos, 12);
                memcpy(o + 11 + k * 11, v.joints, 16);
                memcpy(o + 15 + k * 11, v.weights, 16);
            }
            o[41] = vertices[indices[t]].material;
            memcpy(o + 42, own.tone, 12);
            order[t + c] = t + c;
        }
    Impl::ModelMesh mesh = {s_nextSkinnedHandle++, 0, 0, 0, indexCount};
    for (int i = 0; i < 16 && glGetError() != GL_NO_ERROR; ++i) {}
    glGenVertexArrays(1, &mesh.vao);
    glBindVertexArray(mesh.vao);
    glGenBuffers(1, &mesh.vertices);
    glBindBuffer(GL_ARRAY_BUFFER, mesh.vertices);
    glBufferData(GL_ARRAY_BUFFER, (GLsizeiptr)expanded.size() * 4, expanded.data(), GL_STATIC_DRAW);
    glGenBuffers(1, &mesh.indices);
    glBindBuffer(GL_ELEMENT_ARRAY_BUFFER, mesh.indices);
    glBufferData(GL_ELEMENT_ARRAY_BUFFER, (GLsizeiptr)indexCount * sizeof(unsigned int), order.data(), GL_STATIC_DRAW);
    const int counts[] = {3, 2, 3, 3, 4, 4, 3, 4, 4, 3, 4, 4, 4};
    const int offsets[] = {0, 12, 20, 32, 44, 60, 76, 88, 104, 120, 132, 148, 164};
    for (int i = 0; i < 13; ++i) {
        glVertexAttribPointer(i, counts[i], GL_FLOAT, GL_FALSE, kSkinFloats * 4, (const void*)(uintptr_t)offsets[i]);
        glEnableVertexAttribArray(i);
    }
    bool ok = mesh.vao && mesh.vertices && mesh.indices && glGetError() == GL_NO_ERROR;
    glBindVertexArray(0);
    if (!ok) {
        if (mesh.vertices) glDeleteBuffers(1, &mesh.vertices);
        if (mesh.indices) glDeleteBuffers(1, &mesh.indices);
        if (mesh.vao) glDeleteVertexArrays(1, &mesh.vao);
        return 0;
    }
    p->skinMeshes.push_back(mesh);
    return mesh.handle;
}

void MarniDX::ReleaseSkinnedMesh(int handle)
{
    Impl* p = m_pImpl;
    if (!p) return;
    for (auto i = p->skinMeshes.begin(); i != p->skinMeshes.end(); ++i)
        if (i->handle == handle) {
            glDeleteBuffers(1, &i->vertices); glDeleteBuffers(1, &i->indices); glDeleteVertexArrays(1, &i->vao);
            p->skinMeshes.erase(i);
            return;
        }
}

bool MarniDX::HasSkinnedMesh(int handle) const
{
    if (!m_pImpl || !m_pImpl->ready) return false;
    for (const Impl::ModelMesh& mesh : m_pImpl->skinMeshes) if (mesh.handle == handle) return true;
    return false;
}

bool MarniDX::DrawSkinnedMesh(int handle, const MarniModelView& view, const float* bones, int boneCount,
                              MarniHandle tex, MarniSampler sampler, float bandMin, float bandMax)
{
    Impl* p = m_pImpl;
    if (!p || !p->ready || !p->skinProgram || !s_denseUniform4fv || !s_denseDrawElements ||
        !bones || boneCount <= 0 || boneCount > MARNI_MAX_SKIN_BONES) return false;
    const Impl::ModelMesh* mesh = nullptr;
    for (const Impl::ModelMesh& m : p->skinMeshes) if (m.handle == handle) { mesh = &m; break; }
    if (!mesh) return false;
    float present[16] = {};
    float projection[] = {view.focal, view.scaleX, view.scaleY, view.centerX};
    float clip[] = {view.centerY, view.nearZ, bandMin, bandMax};
    float mode[] = {(float)view.unlit, 0, 0, 0};
    GLuint prog = p->skinProgram;
    glUseProgram(prog);
    UploadModernUniforms(p, prog);
    glUniform4fv(glGetUniformLocation(prog, "modelCamera"), 4, &p->modernFrame.camera[0][0]);
    glUniform1i(glGetUniformLocation(prog, "uTex"), 0);
    BuildPresentationMatrix(present, p);
    glUniformMatrix4fv(glGetUniformLocation(prog, "presentation"), 1, GL_FALSE, present);
    glUniformMatrix4fv(glGetUniformLocation(prog, "bones"), boneCount, GL_FALSE, bones);
    s_denseUniform4fv(glGetUniformLocation(prog, "direction"), 3, &view.lightDirection[0][0]);
    s_denseUniform4fv(glGetUniformLocation(prog, "lightColor"), 3, &view.lightColor[0][0]);
    s_denseUniform4fv(glGetUniformLocation(prog, "ambient"), 1, view.ambient);
    s_denseUniform4fv(glGetUniformLocation(prog, "tint"), 1, view.tint);
    s_denseUniform4fv(glGetUniformLocation(prog, "flatNormal"), 1, view.flatNormal);
    s_denseUniform4fv(glGetUniformLocation(prog, "projection"), 1, projection);
    s_denseUniform4fv(glGetUniformLocation(prog, "clipping"), 1, clip);
    s_denseUniform4fv(glGetUniformLocation(prog, "mode"), 1, mode);
    GLuint texture = p->whiteHandle != MARNI_NULL_HANDLE ? p->slots[p->whiteHandle].tex : 0;
    if (tex != MARNI_NULL_HANDLE && tex < MARNI_MAX_TEXTURES && p->slots[tex].tex) texture = p->slots[tex].tex;
    glActiveTexture(GL_TEXTURE0);
    glBindTexture(GL_TEXTURE_2D, texture);
    ApplySampler(sampler, tex != MARNI_NULL_HANDLE && tex < MARNI_MAX_TEXTURES && p->slots[tex].tex != 0 &&
                          p->slots[tex].mipmapped);
    BeginGhost(view);
    glDisable(GL_CULL_FACE);
    glEnable(GL_DEPTH_TEST);
    glDepthFunc(GL_LEQUAL);
    glDepthMask(GL_TRUE);
    glBindVertexArray(mesh->vao);
    s_denseDrawElements(GL_TRIANGLES, (GLsizei)mesh->count, GL_UNSIGNED_INT, nullptr);
    glBindVertexArray(0);
    glDisable(GL_DEPTH_TEST);
    EndGhost(view);
    glDepthMask(GL_FALSE);
    return true;
}



// Port addition: native GL room mesh path, matching D3D11 projection/lighting.
static void UploadModernUniforms(MarniDX::Impl* p,GLuint program) {
 // A UBO avoids the GL3.3 minimum default-uniform limit for full rigs.
 if(!p->modernUniformBuffer){glGenBuffers(1,&p->modernUniformBuffer);p->modernUniformDirty=true;}
 glBindBuffer(GL_UNIFORM_BUFFER,p->modernUniformBuffer);
 if(p->modernUniformDirty){
  glBufferData(GL_UNIFORM_BUFFER,sizeof(ModernLight::Frame),&p->modernFrame,GL_STREAM_DRAW);
  p->modernUniformDirty=false;
 }
 if(std::find(p->modernUniformPrograms.begin(),p->modernUniformPrograms.end(),program)==p->modernUniformPrograms.end()){
  GLuint block=glGetUniformBlockIndex(program,"ModernLighting");
  if(block!=GL_INVALID_INDEX)glUniformBlockBinding(program,block,2);
  p->modernUniformPrograms.push_back(program);
 }
 glBindBufferBase(GL_UNIFORM_BUFFER,2,p->modernUniformBuffer);
 glBindBuffer(GL_UNIFORM_BUFFER,0);
 glUniform1i(glGetUniformLocation(program,"mlShadow"),1);
 glActiveTexture(GL_TEXTURE1);MarniHandle h=p->modernShadows;
 glBindTexture(GL_TEXTURE_2D,h>0&&h<MARNI_MAX_TEXTURES?p->slots[h].tex:p->slots[p->whiteHandle].tex);
 glTexParameteri(GL_TEXTURE_2D,GL_TEXTURE_MIN_FILTER,GL_NEAREST);glTexParameteri(GL_TEXTURE_2D,GL_TEXTURE_MAG_FILTER,GL_NEAREST);
 glActiveTexture(GL_TEXTURE0);
}
static bool EnsureRoomPipeline(MarniDX::Impl* p) {
 if(p->roomProgram)return true;
 const char* vs=R"(#version 330 core
 layout(location=0)in vec3 position;layout(location=1)in vec2 uv;layout(location=2)in vec2 tile;
 layout(location=3)in vec2 grain;layout(location=4)in vec4 color;layout(location=5)in vec3 normal;
 layout(location=6)in float ao;layout(location=7)in float emission;layout(location=8)in float density;
 uniform mat4 presentation;uniform vec4 eye,right,down,forward,projection,center,draw,surface;
 out vec2 vUV;out vec4 vColor;out vec3 vView,vWorld,vNormal;out float vAO,vEmission,vDensity;
 void main(){
 // Wind: gusts travel over the room, a slow sway and a quick flutter in them.
 // Only leaf cards (metallic < 0) carry a reach in their tile coordinates.
 vec3 at = position;
 float now = surface.w, reach = tile.x * step(surface.y, -.5);
 float phase = dot(at, vec3(.0011, .0007, .0013));
 float gust = .5 + .3 * sin(now * .43 - at.x * .00016 - at.z * .00011) + .2 * sin(now * .97 - at.x * .00031);
 float sway = sin(now * 1.35 + phase) + .35 * sin(now * 3.1 + phase * 2.7);
 float flutter = .16 * sin(now * 7.3 + dot(at, vec3(.011, .017, .009)));
 at += reach * gust * vec3(.8 * sway + flutter + .5, .22 * sin(now * 1.9 + phase * 1.6) + flutter, .5 * sway - flutter);
 vec3 d=at-eye.xyz;vec3 v=vec3(dot(d,right.xyz),dot(d,down.xyz),dot(d,forward.xyz));
 vec2 screen=center.xy*v.z+v.xy*projection.x*projection.yz;
 vec4 p=presentation*vec4(screen,0,v.z);gl_Position=vec4(p.xy,(v.z-projection.w)*2.0-v.z,v.z);
 float w0=clamp(1.0-draw.y,0,1),w2=clamp(draw.y-1.0,0,1);vec2 t=uv*w0+tile*(1.0-w0-w2)+grain*w2;
 vUV=vec2(t.x,1.0-t.y);vColor=color;vView=vec3(v.xy*projection.x,v.z);vWorld=at;vNormal=normal;vAO=ao;vEmission=emission;vDensity=density;
 })";
 std::string fs=std::string("#version 330 core\n")+ModernLightingShader(true,true)+R"(
F3 mlBump(F3 p,F3 n,float height){
 F3 dx=dFdx(p),dy=dFdy(p);F3 r1=cross(dy,n),r2=cross(n,dx);float det=dot(dx,r1);
 F3 grad=(dFdx(height)*r1+dFdy(height)*r2)*(det<0.0?-1.0:1.0)/max(abs(det),.001);
 return normalize(n-grad);
}

 uniform sampler2D image,roomOcclusion;uniform vec4 eye,projection,center,draw,surface;
 in vec2 vUV;in vec4 vColor;in vec3 vView,vWorld,vNormal;in float vAO,vEmission,vDensity;out vec4 outputColor;
 void main(){gl_FragDepth=clamp(vView.z*center.z+center.w,0,1);
 float leaf=step(surface.y,-.5);float cover=texture(image,vUV).a*clamp((vView.z-250.0)/500.0,0,1);   // none against the lens
 float edge=clamp((cover-.5)/max(fwidth(cover),.001)+.5,0,1);
 gl_FragDepth=mix(gl_FragDepth,1.0,leaf*step(cover,.5));
 if(draw.w>.5){outputColor=vec4(gl_FragDepth,0,0,1);return;}
 float mode=draw.x;float z=max(vView.z,1.0);vec2 frame=vView.xy/z;
 float screen=step(1.5,mode)*step(mode,3.5);vec2 uv=mix(vUV,(frame+vec2(160,120))/vec2(320,240),screen);
 vec4 texel=texture(image,uv);vec3 rgb=mix(vColor.rgb,vec3(1),step(.5,mode));rgb*=mix(draw.z,1.0,step(1.5,mode));
 float feather=clamp((160.0-abs(frame.x))/12.0,0,1);float alpha=mix(vColor.a,feather,step(2.5,mode));
 float s=clamp((projection.x*projection.z/z/max(vDensity,.0001)-1.5)/3.0,0,1)*.3;
 outputColor=texel*mix(vec4(rgb,alpha),vec4(vec3(2.0*s),s),step(3.5,mode));
 outputColor.a=mix(outputColor.a,edge*step(.5,cover),leaf);
 bool lit=mlEnv.x>.5 && mode<1.5;vec3 normal=vec3(0,1,0),receiver=normal;
 if(lit){float height=dot(texel.rgb,vec3(.2126,.7152,.0722))*surface.z*25.0;normal=normalize(mlBump(vWorld,normalize(vNormal),height));receiver=mlReceiverNormal(vWorld,normal);}
 // All derivatives precede this per-fragment branch. Preserve the original
 // depth output and test, including D24 ties; skip only hidden lighting work.
 if(draw.w<-.5 && gl_FragDepth>texelFetch(roomOcclusion,ivec2(gl_FragCoord.xy),0).r+.0000004){outputColor=vec4(0);return;}
 // Keep authored camera dimming when modern lighting replaces vertex tint.
 if(lit){vec3 albedo=texel.rgb*vColor.rgb;float rough=surface.x,metal=surface.y,gloss=0.0;
  if(leaf<.5 && surface.w>=1.0 && surface.w<5.0)mlWear(albedo,normal,rough,metal,gloss,vWorld,receiver,vAO,surface.w);
  outputColor.rgb=mlShadeSurfacePrepared(albedo,vWorld,normal,vAO,vEmission,eye.xyz,0.0,rough,metal,gloss,receiver)*draw.z;
  if(surface.w>=5.0)outputColor.rgb+=mlSoftFill(albedo,vWorld,normal,eye.xyz)*draw.z;}
 if(lit && surface.x>1.5)outputColor.a=.985;
 })";
 GLuint a=CompileShader(GL_VERTEX_SHADER,vs),b=CompileShader(GL_FRAGMENT_SHADER,fs.c_str());
 if(!a||!b){if(a)glDeleteShader(a);if(b)glDeleteShader(b);return false;}
 GLuint program=glCreateProgram();glAttachShader(program,a);glAttachShader(program,b);glLinkProgram(program);glDeleteShader(a);glDeleteShader(b);
 GLint ok;glGetProgramiv(program,GL_LINK_STATUS,&ok);if(!ok){char log[2048];glGetProgramInfoLog(program,sizeof(log),nullptr,log);fprintf(stderr,"[modern-light] GL link: %s\n",log);glDeleteProgram(program);return false;}
 p->roomProgram=program;glGenVertexArrays(1,&p->roomVao);return true;
}
int MarniDX::CreateMeshBuffer(const void* data,unsigned int bytes,bool indices) {
 Impl* p=m_pImpl;if(!p||!p->ready||!data||!bytes||!EnsureRoomPipeline(p))return 0;
 int i=0;while(i<64&&p->roomBuffers[i])++i;if(i==64)return 0;GLuint buffer;glGenBuffers(1,&buffer);
 // Buffer storage is untyped; bind ARRAY_BUFFER to avoid changing the VAO's EBO.
 glBindBuffer(GL_ARRAY_BUFFER,buffer);glBufferData(GL_ARRAY_BUFFER,bytes,data,GL_STATIC_DRAW);glBindBuffer(GL_ARRAY_BUFFER,0);p->roomBuffers[i]=buffer;return i+1;
}
void MarniDX::DestroyMeshBuffer(int handle){if(m_pImpl&&handle>0&&handle<=64){GLuint& b=m_pImpl->roomBuffers[handle-1];if(b)glDeleteBuffers(1,&b);b=0;}}
// Optional room visibility snapshot, with independent depth so original
// frame depth/draw-order behavior is untouched. Failed allocation falls back.
static bool PrepareRoomOcclusion(MarniDX::Impl* p){
 if(p->roomOcclusionW!=p->width || p->roomOcclusionH!=p->height){
  p->roomOcclusionW=p->width;p->roomOcclusionH=p->height;p->roomOcclusionReady=p->roomOcclusionReported=false;
  GLint previous=0;glGetIntegerv(GL_FRAMEBUFFER_BINDING,&previous);
  if(!p->roomOcclusionFbo)glGenFramebuffers(1,&p->roomOcclusionFbo);
  if(!p->roomOcclusion)glGenTextures(1,&p->roomOcclusion);
  if(!p->roomOcclusionDepth)glGenTextures(1,&p->roomOcclusionDepth);
  glActiveTexture(GL_TEXTURE2);
  glBindTexture(GL_TEXTURE_2D,p->roomOcclusion);glTexImage2D(GL_TEXTURE_2D,0,GL_R32F,p->width,p->height,0,GL_RED,GL_FLOAT,nullptr);
  glTexParameteri(GL_TEXTURE_2D,GL_TEXTURE_MIN_FILTER,GL_NEAREST);glTexParameteri(GL_TEXTURE_2D,GL_TEXTURE_MAG_FILTER,GL_NEAREST);
  glTexParameteri(GL_TEXTURE_2D,GL_TEXTURE_WRAP_S,GL_CLAMP_TO_EDGE);glTexParameteri(GL_TEXTURE_2D,GL_TEXTURE_WRAP_T,GL_CLAMP_TO_EDGE);
  glBindTexture(GL_TEXTURE_2D,p->roomOcclusionDepth);glTexImage2D(GL_TEXTURE_2D,0,GL_DEPTH_COMPONENT24,p->width,p->height,0,GL_DEPTH_COMPONENT,GL_UNSIGNED_INT,nullptr);
  glTexParameteri(GL_TEXTURE_2D,GL_TEXTURE_MIN_FILTER,GL_NEAREST);glTexParameteri(GL_TEXTURE_2D,GL_TEXTURE_MAG_FILTER,GL_NEAREST);
  glBindTexture(GL_TEXTURE_2D,0);glActiveTexture(GL_TEXTURE0);
  glBindFramebuffer(GL_FRAMEBUFFER,p->roomOcclusionFbo);
  glFramebufferTexture2D(GL_FRAMEBUFFER,GL_COLOR_ATTACHMENT0,GL_TEXTURE_2D,p->roomOcclusion,0);
  glFramebufferTexture2D(GL_FRAMEBUFFER,GL_DEPTH_ATTACHMENT,GL_TEXTURE_2D,p->roomOcclusionDepth,0);
  p->roomOcclusionReady=glCheckFramebufferStatus(GL_FRAMEBUFFER)==GL_FRAMEBUFFER_COMPLETE;
  glBindFramebuffer(GL_FRAMEBUFFER,(GLuint)previous);
 }return p->roomOcclusionReady;
}
bool MarniDX::DrawMesh(int vertices,int indices,const MarniMeshView& v,const MarniMeshDraw* draws,int count){
 Impl*p=m_pImpl;if(!p||!p->ready||vertices<1||vertices>64||indices<1||indices>64||!p->roomProgram||!p->roomBuffers[vertices-1]||!p->roomBuffers[indices-1])return false;
 GLuint program=p->roomProgram;glUseProgram(program);float present[16]={};present[0]=2.f/p->width;present[5]=-2.f/p->height;present[10]=1;present[12]=-1;present[13]=1;present[15]=1;
 BuildPresentationMatrix(present,p);glUniformMatrix4fv(glGetUniformLocation(program,"presentation"),1,GL_FALSE,present);
 const auto vec=[&](const char*name,float a,float b,float c,float d){float x[]={a,b,c,d};glUniform4fv(glGetUniformLocation(program,name),1,x);};
 vec("eye",v.from[0],v.from[1],v.from[2],0);vec("right",v.right[0],v.right[1],v.right[2],0);vec("down",v.down[0],v.down[1],v.down[2],0);vec("forward",v.forward[0],v.forward[1],v.forward[2],0);
 vec("projection",v.focal,v.scaleX,v.scaleY,v.nearZ);vec("center",v.centerX,v.centerY,v.depthScale,v.depthOffset);
 UploadModernUniforms(p,program);glUniform1i(glGetUniformLocation(program,"image"),0);
 glBindVertexArray(p->roomVao);glBindBuffer(GL_ARRAY_BUFFER,p->roomBuffers[vertices-1]);glBindBuffer(GL_ELEMENT_ARRAY_BUFFER,p->roomBuffers[indices-1]);
 const int sizes[]={3,2,2,2,4,3,1,1,1};const int offsets[]={0,12,20,28,36,52,64,68,72};
 for(int i=0;i<9;++i){glEnableVertexAttribArray(i);glVertexAttribPointer(i,sizes[i],GL_FLOAT,GL_FALSE,sizeof(MarniMeshVertex),(void*)(uintptr_t)offsets[i]);}
 glEnable(GL_DEPTH_TEST);glDepthFunc(GL_LEQUAL);
 static const bool forward=[](){const char* e=std::getenv("RE1_TEST_FORWARD_ROOM");return e&&e[0]=='1';}();
 bool occlusion=MarniMeshHasOpaqueDepthWrites(draws,count) && p->modernWorld && p->modernFrame.effects[2]>=3 && !forward && PrepareRoomOcclusion(p);
 glUniform1i(glGetUniformLocation(program,"roomOcclusion"),2);
 if(occlusion){
  GLint previous=0,scissor=0;glGetIntegerv(GL_FRAMEBUFFER_BINDING,&previous);glGetIntegerv(GL_SCISSOR_TEST,&scissor);
  glActiveTexture(GL_TEXTURE2);glBindTexture(GL_TEXTURE_2D,0);
  glBindFramebuffer(GL_FRAMEBUFFER,p->roomOcclusionFbo);glDepthMask(GL_TRUE);
  glDisable(GL_SCISSOR_TEST);const float clear[4]={1,0,0,1};glClearBufferfv(GL_COLOR,0,clear);glClear(GL_DEPTH_BUFFER_BIT);if(scissor)glEnable(GL_SCISSOR_TEST);
  ApplyBlend(MARNI_BLEND_DISABLE);vec("draw",0,0,v.shade,1);
  for(int i=0;i<count;++i){const auto&d=draws[i];if(!d.depthWrite || (d.blend!=MARNI_BLEND_DISABLE && !MarniMeshIsCutout(d)))continue;
   const bool leaves=MarniMeshIsCutout(d);vec("surface",0,leaves?-1.0f:0.0f,0,p->modernFrame.env[3]);
   if(leaves){MarniHandle h=d.tex>0&&d.tex<MARNI_MAX_TEXTURES?d.tex:p->whiteHandle;
    glActiveTexture(GL_TEXTURE0);glBindTexture(GL_TEXTURE_2D,p->slots[h].tex);ApplySampler(d.sampler,p->slots[h].mipmapped);}
   if(d.cullBack){glEnable(GL_CULL_FACE);glFrontFace(GL_CCW);glCullFace(GL_BACK);}else glDisable(GL_CULL_FACE);
   glDrawElements(GL_TRIANGLES,(GLsizei)d.count,GL_UNSIGNED_INT,(void*)(uintptr_t)(d.first*sizeof(unsigned int)));
  }
  glBindFramebuffer(GL_FRAMEBUFFER,(GLuint)previous);glActiveTexture(GL_TEXTURE2);glBindTexture(GL_TEXTURE_2D,p->roomOcclusion);glActiveTexture(GL_TEXTURE0);
  if(!p->roomOcclusionReported){dbg_printf("[modern-room] opaque depth prepass %dx%d\n",p->width,p->height);p->roomOcclusionReported=true;}
 }
 for(int i=0;i<count;++i){const auto&d=draws[i];vec("draw",(float)d.shading,(float)d.uvSet,v.shade,occlusion?-1.0f:0.0f);vec("surface",d.surface[0],d.surface[1],d.surface[2],MarniMeshIsCutout(d)?p->modernFrame.env[3]:d.surface[3]);MarniHandle h=d.tex>0&&d.tex<MARNI_MAX_TEXTURES?d.tex:p->whiteHandle;
 glActiveTexture(GL_TEXTURE0);glBindTexture(GL_TEXTURE_2D,p->slots[h].tex);ApplySampler(d.sampler,p->slots[h].mipmapped);ApplyBlend(d.blend);
 glDepthMask(d.depthWrite?GL_TRUE:GL_FALSE);if(d.cullBack){glEnable(GL_CULL_FACE);glFrontFace(GL_CCW);glCullFace(GL_BACK);}else glDisable(GL_CULL_FACE);
 glDrawElements(GL_TRIANGLES,(GLsizei)d.count,GL_UNSIGNED_INT,(void*)(uintptr_t)(d.first*sizeof(unsigned int)));
 }
 glActiveTexture(GL_TEXTURE2);glBindTexture(GL_TEXTURE_2D,0);glActiveTexture(GL_TEXTURE0);
 glBindVertexArray(0);glDisable(GL_CULL_FACE);glDisable(GL_DEPTH_TEST);glDepthMask(GL_FALSE);return true;
}
void MarniDX::SetModernLighting(const ModernLight::Frame& frame,MarniHandle shadows){if(m_pImpl){m_pImpl->modernFrame=ModernLight::animatedFrame(frame);m_pImpl->modernShadows=shadows;m_pImpl->modernUniformDirty=true;
float m[16];BuildPresentationMatrix(m,m_pImpl);auto& f=m_pImpl->modernFrame;float sx=m[0]*m_pImpl->width*.5f,sy=-m[5]*m_pImpl->height*.5f;
f.screen[0]*=sx;f.screen[1]*=sy;f.screen[2]=f.screen[2]*sx+(m[12]+1)*m_pImpl->width*.5f;f.screen[3]=f.screen[3]*sy+(1-m[13])*m_pImpl->height*.5f;ModernLight::configureFogPipeline(f,m_pImpl->fogReady,m_pImpl->modernWorld,m_pImpl->width,m_pImpl->height);}}

void MarniDX::DrawTriangles3D(const float* verts, int triCount, MarniHandle tex,
                              MarniSampler sampler, MarniBlend blend,
                              bool depthWrite, bool modernLit)
{
    // Input is { x, y, z (NDC [0,1]), w (view-space Z), u, v, r, g, b, a } -
    // same layout as DrawTrianglesPersp. The header's "9 floats" comment is
    // stale: TmdRenderer's TMD_VERT_FLOATS is 10 and the Windows backend
    // memcpy's sizeof(Model3DVertex) (10 floats) per vertex. Both 3D paths
    // run the perspective vertex shader; only the depth state differs.
    if (verts == nullptr || triCount <= 0) return;
    const float* expanded = ExpandBatch(verts, triCount * 3, true, true);
    if (expanded != nullptr) {
        DrawBatch(m_pImpl, expanded, triCount * 3, tex, sampler, blend,
                  true, depthWrite, true,modernLit);
    }
}

// ---------------------------------------------------------------------------
// Readback
// ---------------------------------------------------------------------------

BOOL MarniDX::CaptureBackbufferToRGBA(void** outPixels, DWORD* outWidth, DWORD* outHeight)
{
    Impl* p = m_pImpl;
    if (p == nullptr || !p->ready || outPixels == nullptr) return FALSE;

    size_t size = (size_t)p->width * p->height * 4;
    unsigned char* buf = (unsigned char*)malloc(size);
    if (buf == nullptr) return FALSE;

    glPixelStorei(GL_PACK_ALIGNMENT, 1);
    glReadPixels(0, 0, p->width, p->height, GL_RGBA, GL_UNSIGNED_BYTE, buf);

    // GL reads bottom-up; the callers expect top-down.
    unsigned char* row = (unsigned char*)malloc((size_t)p->width * 4);
    if (row != nullptr) {
        for (int y = 0; y < p->height / 2; ++y) {
            unsigned char* a = buf + (size_t)y * p->width * 4;
            unsigned char* b = buf + (size_t)(p->height - 1 - y) * p->width * 4;
            memcpy(row, a, (size_t)p->width * 4);
            memcpy(a, b, (size_t)p->width * 4);
            memcpy(b, row, (size_t)p->width * 4);
        }
        free(row);
    }

    *outPixels = buf;
    if (outWidth)  *outWidth  = (DWORD)p->width;
    if (outHeight) *outHeight = (DWORD)p->height;
    return TRUE;
}

BOOL MarniDX::ReadTextureRGBA(MarniHandle, void**, int*, int*)
{
    // Phase 8: needs a framebuffer-object round trip (glGetTexImage is not in
    // the GLES subset). Only the character-select card mask uses this.
    return FALSE;
}

// ---------------------------------------------------------------------------
// Font texture
// ---------------------------------------------------------------------------

void MarniDX::SetFontTexture(MarniHandle tex, int width, int height)
{
    if (m_pImpl == nullptr) return;
    m_pImpl->fontHandle = tex;
    m_pImpl->fontW = width;
    m_pImpl->fontH = height;
}

MarniHandle MarniDX::FontTexture() const
{
    return (m_pImpl != nullptr) ? m_pImpl->fontHandle : MARNI_NULL_HANDLE;
}

int MarniDX::FontTextureWidth() const
{
    return (m_pImpl != nullptr) ? m_pImpl->fontW : 0;
}

int MarniDX::FontTextureHeight() const
{
    return (m_pImpl != nullptr) ? m_pImpl->fontH : 0;
}

// ---------------------------------------------------------------------------
// Globals
// ---------------------------------------------------------------------------

MarniDX* MarniDX_Create()
{
    if (g_pDX != nullptr) return g_pDX;
    g_pDX = new MarniDX();
    return g_pDX;
}

void MarniDX_DestroyGlobal()
{
    if (g_pDX != nullptr) {
        g_pDX->Destroy();
        delete g_pDX;
        g_pDX = nullptr;
    }
}

// Fog resources are optional: failure retains the original forward shader path.
static GLuint CompileFogProgram(const std::string& pixel){
 auto vertex=ModernPostVS(true);GLuint a=CompileShader(GL_VERTEX_SHADER,vertex.c_str()),b=CompileShader(GL_FRAGMENT_SHADER,pixel.c_str());
 if(!a||!b){if(a)glDeleteShader(a);if(b)glDeleteShader(b);return 0;}
 GLuint program=glCreateProgram();glAttachShader(program,a);glAttachShader(program,b);glLinkProgram(program);glDeleteShader(a);glDeleteShader(b);
 GLint ok=0;glGetProgramiv(program,GL_LINK_STATUS,&ok);if(!ok){glDeleteProgram(program);return 0;}return program;
}
static void PrepareFogTargets(MarniDX::Impl* p){
 static const bool forward=[](){const char* v=std::getenv("RE1_TEST_FORWARD_FOG");return v&&v[0]=='1';}();
 if(forward){p->fogReady=false;return;}
 if(!p->fogTried){p->fogTried=true;p->fogProgram=CompileFogProgram(ModernFogPS(true,true));p->fogCompositeProgram=CompileFogProgram(ModernFogCompositePS(true,true));}
 if(!p->fogProgram||!p->fogCompositeProgram)return;
 if(p->fogW==p->width&&p->fogH==p->height)return;
 p->fogW=p->width;p->fogH=p->height;p->fogReady=false;
 const int sizes[2][2]={{(p->width+3)/4,(p->height+3)/4},{p->width,p->height}};
 GLuint* textures[]={&p->fogColor,&p->fogCompositeColor};GLuint* fbos[]={&p->fogFbo,&p->fogCompositeFbo};
 bool complete=true;
 for(int i=0;i<2;++i){
  if(!*textures[i])glGenTextures(1,textures[i]);glBindTexture(GL_TEXTURE_2D,*textures[i]);
  glTexImage2D(GL_TEXTURE_2D,0,GL_RGBA16F,sizes[i][0],sizes[i][1],0,GL_RGBA,GL_FLOAT,nullptr);
  glTexParameteri(GL_TEXTURE_2D,GL_TEXTURE_MIN_FILTER,i==1?GL_LINEAR:GL_NEAREST);glTexParameteri(GL_TEXTURE_2D,GL_TEXTURE_MAG_FILTER,i==1?GL_LINEAR:GL_NEAREST);
  glTexParameteri(GL_TEXTURE_2D,GL_TEXTURE_WRAP_S,GL_CLAMP_TO_EDGE);glTexParameteri(GL_TEXTURE_2D,GL_TEXTURE_WRAP_T,GL_CLAMP_TO_EDGE);
  if(!*fbos[i])glGenFramebuffers(1,fbos[i]);glBindFramebuffer(GL_FRAMEBUFFER,*fbos[i]);glFramebufferTexture2D(GL_FRAMEBUFFER,GL_COLOR_ATTACHMENT0,GL_TEXTURE_2D,*textures[i],0);
  complete=glCheckFramebufferStatus(GL_FRAMEBUFFER)==GL_FRAMEBUFFER_COMPLETE&&complete;
 }
 glBindFramebuffer(GL_FRAMEBUFFER,0);p->fogReady=complete;
}
bool MarniDX::BeginModernWorld(){
 Impl*p=m_pImpl;if(!p||!p->ready||p->modernFrame.env[0]<.5f)return false;if(p->modernWorld)return true;
 if(!p->modernPost){auto vs=ModernPostVS(true),fs=ModernPostPS(true);GLuint a=CompileShader(GL_VERTEX_SHADER,vs.c_str()),b=CompileShader(GL_FRAGMENT_SHADER,fs.c_str());if(!a||!b){if(a)glDeleteShader(a);if(b)glDeleteShader(b);return false;}
  GLuint program=glCreateProgram();glAttachShader(program,a);glAttachShader(program,b);glLinkProgram(program);glDeleteShader(a);glDeleteShader(b);GLint ok;glGetProgramiv(program,GL_LINK_STATUS,&ok);if(!ok){glDeleteProgram(program);return false;}p->modernPost=program;
 }
 if(p->modernW!=p->width||p->modernH!=p->height){
  if(!p->modernFbo)glGenFramebuffers(1,&p->modernFbo);if(!p->modernColor)glGenTextures(1,&p->modernColor);if(!p->modernDepth)glGenTextures(1,&p->modernDepth);
  glBindTexture(GL_TEXTURE_2D,p->modernColor);glTexImage2D(GL_TEXTURE_2D,0,GL_RGBA16F,p->width,p->height,0,GL_RGBA,GL_FLOAT,nullptr);glTexParameteri(GL_TEXTURE_2D,GL_TEXTURE_MIN_FILTER,GL_LINEAR);glTexParameteri(GL_TEXTURE_2D,GL_TEXTURE_MAG_FILTER,GL_LINEAR);glTexParameteri(GL_TEXTURE_2D,GL_TEXTURE_WRAP_S,GL_CLAMP_TO_EDGE);glTexParameteri(GL_TEXTURE_2D,GL_TEXTURE_WRAP_T,GL_CLAMP_TO_EDGE);
  glBindTexture(GL_TEXTURE_2D,p->modernDepth);glTexImage2D(GL_TEXTURE_2D,0,GL_DEPTH_COMPONENT24,p->width,p->height,0,GL_DEPTH_COMPONENT,GL_UNSIGNED_INT,nullptr);
  glTexParameteri(GL_TEXTURE_2D,GL_TEXTURE_MIN_FILTER,GL_NEAREST);glTexParameteri(GL_TEXTURE_2D,GL_TEXTURE_MAG_FILTER,GL_NEAREST);
  glTexParameteri(GL_TEXTURE_2D,GL_TEXTURE_WRAP_S,GL_CLAMP_TO_EDGE);glTexParameteri(GL_TEXTURE_2D,GL_TEXTURE_WRAP_T,GL_CLAMP_TO_EDGE);glTexParameteri(GL_TEXTURE_2D,GL_TEXTURE_COMPARE_MODE,GL_NONE);
  glBindFramebuffer(GL_FRAMEBUFFER,p->modernFbo);glFramebufferTexture2D(GL_FRAMEBUFFER,GL_COLOR_ATTACHMENT0,GL_TEXTURE_2D,p->modernColor,0);glFramebufferTexture2D(GL_FRAMEBUFFER,GL_DEPTH_ATTACHMENT,GL_TEXTURE_2D,p->modernDepth,0);
  if(glCheckFramebufferStatus(GL_FRAMEBUFFER)!=GL_FRAMEBUFFER_COMPLETE){glBindFramebuffer(GL_FRAMEBUFFER,0);return false;}p->modernW=p->width;p->modernH=p->height;
 }
 PrepareFogTargets(p);
 ModernLight::configureFogPipeline(p->modernFrame,p->fogReady,true,p->width,p->height);p->modernUniformDirty=true;
 glBindFramebuffer(GL_FRAMEBUFFER,p->modernFbo);glDepthMask(GL_TRUE);if(std::getenv("RE1_QA") && std::getenv("RE1_QA")[0]=='1')glClearColor(64,0,64,1);else glClearColor(0,0,0,1);glDisable(GL_SCISSOR_TEST);glClear(GL_COLOR_BUFFER_BIT|GL_DEPTH_BUFFER_BIT);SetPresentation(p->presentation,p->verticalPan);p->modernWorld=true;return true;
}
void MarniDX::EndModernWorld(){
 Impl*p=m_pImpl;if(!p||!p->modernWorld)return;p->modernWorld=false;
 GLuint scene=p->modernColor;
 if(p->modernFrame.pipeline[0]>.5f){
  if(!p->fogReported){dbg_printf("[modern-fog] composite active backend=gl full=%dx%d low=%dx%d\n",p->width,p->height,(p->width+3)/4,(p->height+3)/4);p->fogReported=true;}
  glDisable(GL_SCISSOR_TEST);glDisable(GL_DEPTH_TEST);glDepthMask(GL_FALSE);glDisable(GL_BLEND);glDisable(GL_CULL_FACE);glBindVertexArray(p->roomVao);
  glBindFramebuffer(GL_FRAMEBUFFER,p->fogFbo);glViewport(0,0,(p->width+3)/4,(p->height+3)/4);glUseProgram(p->fogProgram);UploadModernUniforms(p,p->fogProgram);
  glUniform1i(glGetUniformLocation(p->fogProgram,"fogDepth"),0);glActiveTexture(GL_TEXTURE0);glBindTexture(GL_TEXTURE_2D,p->modernDepth);glDrawArrays(GL_TRIANGLES,0,3);
  glBindFramebuffer(GL_FRAMEBUFFER,p->fogCompositeFbo);glViewport(0,0,p->width,p->height);glUseProgram(p->fogCompositeProgram);UploadModernUniforms(p,p->fogCompositeProgram);
  glUniform1i(glGetUniformLocation(p->fogCompositeProgram,"fogScene"),0);glUniform1i(glGetUniformLocation(p->fogCompositeProgram,"fogDepth"),2);glUniform1i(glGetUniformLocation(p->fogCompositeProgram,"fogImage"),3);
  glActiveTexture(GL_TEXTURE0);glBindTexture(GL_TEXTURE_2D,p->modernColor);glActiveTexture(GL_TEXTURE2);glBindTexture(GL_TEXTURE_2D,p->modernDepth);glActiveTexture(GL_TEXTURE3);glBindTexture(GL_TEXTURE_2D,p->fogColor);glDrawArrays(GL_TRIANGLES,0,3);
  scene=p->fogCompositeColor;
 }
 glBindFramebuffer(GL_FRAMEBUFFER,0);glViewport(0,0,p->width,p->height);SetPresentation(p->presentation,p->verticalPan);glUseProgram(p->modernPost);
 float values[8];ModernPostValues(values,p->width,p->height,p->modernFrame.env[1],p->modernFrame.effects[0]);glUniform4fv(glGetUniformLocation(p->modernPost,"post"),1,values);glUniform4fv(glGetUniformLocation(p->modernPost,"look"),1,values+4);glUniform1i(glGetUniformLocation(p->modernPost,"scene"),0);
 glActiveTexture(GL_TEXTURE0);glBindTexture(GL_TEXTURE_2D,scene);if(values[4]>0){glGenerateMipmap(GL_TEXTURE_2D);glTexParameteri(GL_TEXTURE_2D,GL_TEXTURE_MIN_FILTER,GL_LINEAR_MIPMAP_LINEAR);}
 glDisable(GL_DEPTH_TEST);glDepthMask(GL_FALSE);glDisable(GL_BLEND);glDisable(GL_CULL_FACE);glBindVertexArray(p->roomVao);glDrawArrays(GL_TRIANGLES,0,3);glBindVertexArray(0);
 glTexParameteri(GL_TEXTURE_2D,GL_TEXTURE_MIN_FILTER,GL_LINEAR);
 ModernLight::configureFogPipeline(p->modernFrame,p->fogReady,false,p->width,p->height);p->modernUniformDirty=true;
}

// Port addition: the modern room pass needs the same presentation transform as
// Windows. Implement the previously missing GL presentation/interpolation hooks.
void MarniDX::SetPresentation(MarniPresentationMode mode,float pan){Impl*p=m_pImpl;if(!p)return;p->presentation=mode;p->verticalPan=pan;auto r=BuildPresentationScissor(p);glEnable(GL_SCISSOR_TEST);glScissor((GLint)r.left,(GLint)(p->height-r.bottom),(GLsizei)(r.right-r.left),(GLsizei)(r.bottom-r.top));}
BOOL MarniDX::CapturePoseInterpolationBase(){Impl*p=m_pImpl;if(!p||!p->ready)return FALSE;
 int w=0,h=0;GetTextureSize(p->poseTexture,&w,&h);if(w!=p->width||h!=p->height){DestroyTexture(p->poseTexture);std::vector<unsigned char> empty((size_t)p->width*p->height*4);p->poseTexture=CreateTexture(p->width,p->height,32,empty.data(),nullptr,nullptr);}
 if(!p->poseTexture)return FALSE;glActiveTexture(GL_TEXTURE0);glBindTexture(GL_TEXTURE_2D,p->slots[p->poseTexture].tex);glCopyTexSubImage2D(GL_TEXTURE_2D,0,0,0,0,0,p->width,p->height);return TRUE;
}
BOOL MarniDX::RestorePoseInterpolationBase(){Impl*p=m_pImpl;if(!p||!p->ready||!p->poseTexture)return FALSE;auto mode=p->presentation;float pan=p->verticalPan;SetPresentation(MARNI_PRESENT_STRETCH,0);DrawSprite(0,0,(float)p->width,(float)p->height,0,1,1,0,0xffffffff,p->poseTexture,MARNI_SAMPLER_POINT,MARNI_BLEND_DISABLE);SetPresentation(mode,pan);return TRUE;}
