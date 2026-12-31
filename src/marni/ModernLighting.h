// Port addition: modern room lighting. No original executable address.
// Shared, deterministic scene/shadow math; no OS or graphics API dependencies.
#pragma once
#include <cstdlib>
#include <algorithm>
#include <atomic>
#include <cmath>
#include <cstdio>
#include <cstring>
#include <exception>
#include <sstream>
#include <string>
#include <thread>
#include <vector>

namespace ModernLight
{
// Runs body(0..count-1) in blocks on `workers` threads (1: on the caller's,
// starting none). A body returning false stops the loop; so does an exception,
// which is rethrown here. True when every index ran.
template <class Body> bool parallelFor(size_t count, unsigned int workers, size_t block, const Body& body)
{
    std::atomic<size_t> next(0);
    std::atomic<bool> stop(false);
    auto run = [&]() {
        for (;;)
        {
            const size_t first = next.fetch_add(block);
            if (first >= count) return;
            for (size_t i = first; i < std::min(count, first + block); ++i)
            {
                if (stop.load(std::memory_order_relaxed)) return;
                if (!body(i)) { stop = true; return; }
            }
        }
    };
    if (workers <= 1) { run(); return !stop; }
    std::exception_ptr error;
    std::atomic<bool> failed(false);
    std::vector<std::thread> threads;
    for (unsigned int w = 0; w < workers; ++w)
        threads.emplace_back([&]() {
            try { run(); }
            catch (...) { stop = true; if (!failed.exchange(true)) error = std::current_exception(); }
        });
    for (std::thread& t : threads) t.join();
    if (error) std::rethrow_exception(error);
    return !stop;
}
constexpr int MaxLights = 64, MaxActors = 8, ShadowSize = 128;
struct V
{
    float x = 0, y = 0, z = 0;
    V() = default;
    V(float a, float b, float c) : x(a), y(b), z(c) {};
    V operator+(V b) const
    {
        return {x + b.x, y + b.y, z + b.z};
    }
    V operator-(V b) const
    {
        return {x - b.x, y - b.y, z - b.z};
    }
    V operator*(float a) const
    {
        return {x * a, y * a, z * a};
    }
    float dot(V b) const
    {
        return x * b.x + y * b.y + z * b.z;
    }
    V cross(V b) const
    {
        return {y * b.z - z * b.y, z * b.x - x * b.z, x * b.y - y * b.x};
    }
    float length() const
    {
        return std::sqrt(dot(*this));
    }
    V unit() const
    {
        float d = length();
        return d > 1e-6f ? *this * (1 / d) : V(0, -1, 0);
    }
    float at(int i) const
    {
        return i == 0 ? x : i == 1 ? y : z;
    }
};
struct Tri
{
    V a, b, c;
};
// All fields are vec4 arrays to give HLSL constant buffers and GLSL uniforms
// identical 16-byte packing on the strictly 32-bit game builds.
struct Frame
{
    float env[4] = {0, 1.5f, 0.000012f,
                    0}; // enabled, fixed exposure, fog extinction, animation time
    float ambient[4] = {.015f, .020f, .030f, 1}; // linear ambient RGB, AO strength
    float fog[4] = {.045f, .060f, .090f, .025f}; // linear fog RGB, scattering strength
    float effects[4] = {.12f, .004f, 0, 0};      // glow, dust, light count, actor count
    float pos[MaxLights][4] = {};                // world position, range
    float color[MaxLights][4] = {};              // linear RGB, intensity
    float direction[MaxLights][4] = {};          // outgoing direction, spot cosine (-1 = point)
    float shape[MaxLights][4] = {};              // flicker amplitude, phase, source radius, static shadow opt-out
    float actors[MaxActors][4] = {};             // capsule centre x,y,z,radius
    float camera[4][4] = {};                     // from, right, down, forward (room basis)
    float screen[4] = {};                        // focal*scaleX, focal*scaleY, centerX, centerY
    float height[MaxActors][4] = {};             // vertical capsule half-height
    float pipeline[4] = {};                     // deferred fog, framebuffer width/height, screen occlusion
};
static_assert(sizeof(Frame) == (10 + MaxLights * 4 + MaxActors * 2) * 16, "shader lighting layout");
static_assert(sizeof(Frame)<=16384,"GL3.3 minimum uniform block capacity");
// Backend-only state: scene profiles and bake fingerprints never own it.
inline void configureFogPipeline(Frame& frame,bool resources,bool world,int width,int height){
    frame.pipeline[0]=resources && world && frame.env[0]>.5f ? 1.f : 0.f;   // with no haze too: the pass carries the occlusion
    frame.pipeline[1]=(float)width;frame.pipeline[2]=(float)height;
    static const bool plain=std::getenv("RE1_TEST_NO_OCCLUSION")!=nullptr;frame.pipeline[3]=plain?0.f:1.f;
}
// Precompute fixture flicker once per frame rather than per pixel. The shared
// shader retains its standalone animation path for offline validation tools.
inline Frame animatedFrame(const Frame &source)
{
    Frame frame = source;
    for (int i = 0; i < std::min(MaxLights, (int)frame.effects[2]); ++i)
    {
        const float a = frame.shape[i][0], phase = frame.shape[i][1], t = frame.env[3];
        frame.color[i][3] *= 1.0f + a * (.55f * std::sin(t * 6.7f + phase) +
            .3f * std::sin(t * 11.3f + phase * 2.1f) + .15f * std::sin(t * 17.9f + phase * .7f));
        frame.shape[i][0] = 0;
    }
    return frame;
}

struct Node
{
    V lo, hi;
    int start = 0, count = 0, left = -1, right = -1;
};
class Scene
{
    struct CameraMode
    {
        bool ambientSet = false, exposureSet = false, shadeSet = false;
        float ambient[3] = {}, exposure = 1, shade = 1;
        float lightScale[MaxLights] = {};
    };
    CameraMode cameraModes[32] = {};
    float baseAmbient[3] = {}, baseExposure = 1, baseIntensity[MaxLights] = {};
    std::vector<Tri> tris;
    std::vector<Node> nodes;
    int build(int start, int count)
    {
        Node n;
        n.start = start;
        n.count = count;
        n.lo = V(1e30f, 1e30f, 1e30f);
        n.hi = V(-1e30f, -1e30f, -1e30f);
        for (int i = start; i < start + count; ++i)
            for (V p : {tris[i].a, tris[i].b, tris[i].c})
            {
                n.lo.x = std::min(n.lo.x, p.x);
                n.lo.y = std::min(n.lo.y, p.y);
                n.lo.z = std::min(n.lo.z, p.z);
                n.hi.x = std::max(n.hi.x, p.x);
                n.hi.y = std::max(n.hi.y, p.y);
                n.hi.z = std::max(n.hi.z, p.z);
            }
        int id = (int)nodes.size();
        nodes.push_back(n);
        if (count > 8)
        {
            V d = n.hi - n.lo;
            int axis = d.y > d.x ? 1 : 0;
            if (d.z > d.at(axis))
                axis = 2;
            int mid = start + count / 2;
            std::nth_element(tris.begin() + start, tris.begin() + mid, tris.begin() + start + count,
                             [axis](const Tri &a, const Tri &b) {
                                 return (a.a + a.b + a.c).at(axis) < (b.a + b.b + b.c).at(axis);
                             });
            int l = build(start, mid - start), r = build(mid, start + count - mid);
            nodes[id].left = l;
            nodes[id].right = r;
            nodes[id].count = 0;
        }
        return id;
    }
    bool box(const Node &n, V o, V d, float limit) const
    {
        float lo = 0, hi = limit;
        for (int a = 0; a < 3; ++a)
        {
            float v = d.at(a);
            if (std::fabs(v) < 1e-8f)
            {
                if (o.at(a) < n.lo.at(a) || o.at(a) > n.hi.at(a))
                    return false;
                continue;
            }
            float t0 = (n.lo.at(a) - o.at(a)) / v, t1 = (n.hi.at(a) - o.at(a)) / v;
            if (t0 > t1)
                std::swap(t0, t1);
            lo = std::max(lo, t0);
            hi = std::min(hi, t1);
            if (lo > hi)
                return false;
        }
        return true;
    }
    float traceNode(int id, V o, V d, float best) const
    {
        const Node &n = nodes[id];
        if (!box(n, o, d, best))
            return best;
        if (!n.count)
        {
            best = traceNode(n.left, o, d, best);
            return traceNode(n.right, o, d, best);
        }
        for (int i = n.start; i < n.start + n.count; ++i)
        {
            const Tri &t = tris[i];
            V e1 = t.b - t.a, e2 = t.c - t.a, p = d.cross(e2);
            float det = e1.dot(p);
            if (std::fabs(det) < 1e-7f)
                continue;
            float inv = 1 / det;
            V s = o - t.a;
            float u = s.dot(p) * inv;
            if (u < 0 || u > 1)
                continue;
            V q = s.cross(e1);
            float v = d.dot(q) * inv;
            if (v < 0 || u + v > 1)
                continue;
            float hit = e2.dot(q) * inv;
            if (hit > 2 && hit < best)
                best = hit;
        }
        return best;
    }

  public:
    Frame frame;
    bool valid = false;
    std::string error;
    void geometry(std::vector<Tri> input)
    {
        tris = std::move(input);
        nodes.clear();
        if (!tris.empty())
            build(0, (int)tris.size());
    }
    float trace(V o, V d, float limit) const
    {
        return nodes.empty() ? limit : traceNode(0, o, d, limit);
    }
    // Strict sidecar: reject malformed, non-finite or out-of-range input as a whole.
    bool parse(const std::string &text)
    {
        frame = Frame();
        for (CameraMode& mode : cameraModes)
        {
            mode = CameraMode();
            for (float& scale : mode.lightScale) scale = 1;
        }
        valid = false;
        error.clear();
        std::istringstream lines(text);
        std::string line;
        int count = 0;
        bool version = false;
        float lampGain = 1, foreignGain = 1;
        int foreignLamps = MaxLights;
        while (std::getline(lines, line))
        {
            line = line.substr(0, line.find('#'));
            std::istringstream in(line);
            std::string key;
            if (!(in >> key))
                continue;
            float a[12] = {};
            int n = 0;
            while (n < 12 && in >> a[n])
            {
                if (!std::isfinite(a[n]))
                {
                    error = "non-finite value";
                    return false;
                }
                ++n;
            }
            in.clear();
            std::string extra;
            if (in >> extra)
            {
                error = "invalid/trailing value";
                return false;
            }
            if (key == "modern_lighting" && n == 1 && a[0] == 1)
                version = true;
            else if (key == "ambient" && n == 3)
            {
                for (int j = 0; j < 3; ++j)
                {
                    if (a[j] < 0 || a[j] > 1)
                    {
                        error = "ambient range";
                        return false;
                    }
                    frame.ambient[j] = a[j];
                }
            }
            else if (key == "lamp_gain" && n == 1 && a[0] >= 1 && a[0] <= 8)
                lampGain = a[0];
            else if (key == "lamp_gain_from" && n == 2 && a[0] >= 0 && a[0] < count &&
                     a[0] == std::floor(a[0]) && a[1] >= 1 && a[1] <= 8)
            {
                foreignLamps = (int)a[0];   // lamps of the room joined by a stair
                foreignGain = a[1];
            }
            else if (key == "exposure" && n == 1 && a[0] >= .1f && a[0] <= 8)
                frame.env[1] = a[0];
            else if (key == "fog" && n == 5 && a[0] >= 0 && a[0] <= .001f)
            {
                frame.env[2] = a[0];
                for (int j = 0; j < 4; ++j)
                    frame.fog[j] = std::max(j == 3 ? -1.f : 0.f, std::min(a[j + 1], 1.f));   // below 0: ground mist
            }
            else if (key == "effects" && n == 2)
            {
                frame.effects[0] = std::max(0.f, std::min(a[0], .5f));
                frame.effects[1] = std::max(0.f, std::min(a[1], .05f));
            }
            else if (key == "light" && n == 12 && count < MaxLights && a[3] >= 100 &&
                     a[3] <= 100000 && a[7] >= 0 && a[7] <= 20 && a[8] >= 0 && a[8] <= .15f &&
                     a[10] >= 1 && a[10] <= 500)
            {
                for (int j = 0; j < 4; ++j)
                    frame.pos[count][j] = a[j];
                for (int j = 0; j < 3; ++j)
                    frame.color[count][j] = std::max(0.f, std::min(a[j + 4], 4.f));
                frame.color[count][3] = a[7];
                frame.shape[count][0] = a[8];
                frame.shape[count][1] = a[9];
                frame.shape[count][2] = a[10];
                frame.direction[count][3] = -1;
                frame.height[0][3] = 0;
                ++count;
            }
            else if (key == "static_shadow" && n == 2 && a[0] >= 0 && a[0] < count &&
                     a[0] == std::floor(a[0]) && (a[1] == 0 || a[1] == 1))
            {
                frame.shape[(int)a[0]][3] = a[1] == 0 ? -1.f : 0.f;
            }
            else if (key == "spot" && n == 5 && a[0] >= 0 && a[0] < count && a[4] >= -1 &&
                     a[4] <= 1)
            {
                int i = (int)a[0];
                V d = V(a[1], a[2], a[3]).unit();
                frame.direction[i][0] = d.x;
                frame.direction[i][1] = d.y;
                frame.direction[i][2] = d.z;
                frame.direction[i][3] = a[4];
            }
            else if (key == "camera_ambient" && n == 4 && a[0] >= 0 && a[0] < 32 &&
                     a[0] == std::floor(a[0]) && a[1] >= 0 && a[1] <= 1 &&
                     a[2] >= 0 && a[2] <= 1 && a[3] >= 0 && a[3] <= 1)
            {
                CameraMode& mode = cameraModes[(int)a[0]];
                mode.ambientSet = true;
                for (int j = 0; j < 3; ++j) mode.ambient[j] = a[j + 1];
            }
            else if (key == "camera_exposure" && n == 2 && a[0] >= 0 && a[0] < 32 &&
                     a[0] == std::floor(a[0]) && a[1] >= .1f && a[1] <= 8)
            {
                CameraMode& mode = cameraModes[(int)a[0]];
                mode.exposureSet = true;
                mode.exposure = a[1];
            }
            else if (key == "camera_shade" && n == 2 && a[0] >= 0 && a[0] < 32 &&
                     a[0] == std::floor(a[0]) && a[1] >= 0 && a[1] <= 1)
            {
                CameraMode& mode = cameraModes[(int)a[0]];
                mode.shadeSet = true;
                mode.shade = a[1];
            }
            else if (key == "camera_light" && n == 3 && a[0] >= 0 && a[0] < 32 &&
                     a[0] == std::floor(a[0]) && a[1] >= 0 && a[1] < count &&
                     a[1] == std::floor(a[1]) && a[2] >= 0 && a[2] <= 4)
                cameraModes[(int)a[0]].lightScale[(int)a[1]] = a[2];
            else
            {
                error = "invalid " + key;
                return false;
            }
        }
        if (!version || !count)
        {
            error = "missing version or lights";
            return false;
        }
        // Lamps stronger than authored also light the walls they stand
        // between: one bounce in the ambient, from the mean lamp so a long
        // corridor gets what a small room with the same lamps does.
        if (lampGain != 1 || foreignGain != 1)
        {
            for (int i = 0; i < count; ++i) frame.color[i][3] = std::min(20.f, frame.color[i][3] * (i < foreignLamps ? lampGain : foreignGain));
            for (int j = 0; j < 3; ++j)
            {
                float mean = 0;
                for (int i = 0; i < count; ++i) mean += frame.color[i][j] * frame.color[i][3];
                const float bounce = std::min(.06f, .01f * mean / (float)count);
                frame.ambient[j] = std::min(1.f, frame.ambient[j] + bounce);
                for (CameraMode& mode : cameraModes) mode.ambient[j] = std::min(1.f, mode.ambient[j] + bounce);
            }
        }
        frame.effects[2] = (float)count;
        frame.env[0] = 1;
        for (int j = 0; j < 3; ++j) baseAmbient[j] = frame.ambient[j];
        baseExposure = frame.env[1];
        for (int i = 0; i < count; ++i) baseIntensity[i] = frame.color[i][3];
        valid = true;
        return true;
    }
    // Restore the authored rig before applying a camera's physical light state.
    // The caller retains its normal camera shade when this rig has no override.
    float applyCamera(int cameraId, float fallbackShade)
    {
        if (!valid) return fallbackShade;
        for (int j = 0; j < 3; ++j) frame.ambient[j] = baseAmbient[j];
        frame.env[1] = baseExposure;
        int count = std::min(MaxLights, (int)frame.effects[2]);
        for (int i = 0; i < count; ++i) frame.color[i][3] = baseIntensity[i];
        if (cameraId < 0 || cameraId >= 32) return fallbackShade;
        const CameraMode& mode = cameraModes[cameraId];
        if (mode.ambientSet)
            for (int j = 0; j < 3; ++j) frame.ambient[j] = mode.ambient[j];
        if (mode.exposureSet) frame.env[1] = mode.exposure;
        for (int i = 0; i < count; ++i) frame.color[i][3] *= mode.lightScale[i];
        return mode.shadeSet ? mode.shade : fallbackShade;
    }
    static V cubeDirection(int face, float u, float v)
    {
        switch (face)
        {
        case 0:
            return V(1, v, -u).unit();
        case 1:
            return V(-1, v, u).unit();
        case 2:
            return V(u, 1, -v).unit();
        case 3:
            return V(u, -1, v).unit();
        case 4:
            return V(u, v, 1).unit();
        default:
            return V(-u, v, -1).unit();
        }
    }
    std::vector<unsigned char> shadowAtlas(const std::atomic<unsigned int>* generation=nullptr,unsigned int ticket=0,unsigned int workers=1) const
    {
        int w = 6 * ShadowSize, h = MaxLights * ShadowSize;
        std::vector<unsigned char> pixels(w * h * 4, 255);
        // One job per row of a cube face: each writes only its own pixels.
        const bool complete = parallelFor((size_t)frame.effects[2] * 6 * ShadowSize, workers, 8, [&](size_t row)
        {
            const int l = (int)(row / (6 * ShadowSize)), f = (int)(row / ShadowSize) % 6, y = (int)(row % ShadowSize);
            if (frame.shape[l][3] < -.5f) return true;
                    for (int x = 0; x < ShadowSize; ++x)
                    {
                        if(x==0 && generation && generation->load(std::memory_order_relaxed)!=ticket)return false;
                        V dir = cubeDirection(f, 2 * (x + .5f) / ShadowSize - 1,
                                              2 * (y + .5f) / ShadowSize - 1);
                        float r = frame.pos[l][3];
                        float d =
                            trace(V(frame.pos[l][0], frame.pos[l][1], frame.pos[l][2]), dir, r);
                        unsigned int z =
                            (unsigned int)(std::max(0.f, std::min(d / r, 1.f)) * 65535 + .5f);
                        size_t i = ((l * ShadowSize + y) * w + f * ShadowSize + x) * 4;
                        pixels[i] = (unsigned char)(z >> 8);
                        pixels[i + 1] = (unsigned char)(z & 255);
                        pixels[i + 2] = 0;
                        pixels[i + 3] = 255;
                    }
            return true;
        });
        if (!complete) return {};
        return pixels;
    }
    float ao(V p, V n) const
    {
        V t = (std::fabs(n.y) < .9f ? V(0, 1, 0) : V(1, 0, 0)).cross(n).unit(), b = n.cross(t);
        float sum = 0;
        for (int k = 0; k < 6; ++k)
        {
            float a = k * 2.399963f;
            V d = (n * .65f + t * (.76f * std::cos(a)) + b * (.76f * std::sin(a))).unit();
            float dist = trace(p + n * 25, d, 650);
            sum += std::min(dist / 650, 1.f);
        }
        return .25f + .75f * sum / 6;
    }
};
} // namespace ModernLight
