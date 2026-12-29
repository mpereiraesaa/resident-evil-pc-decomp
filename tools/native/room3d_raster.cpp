// Native core of tools/room3d_preview.py: OBJ reader and offline rasteriser.
//
// The arithmetic follows the Python reference (_render_python) step by step,
// in double precision and in face order, so both produce the same pictures
// and depth maps; tests/test_room3d_native.py holds them together. Built on
// demand by tools/room3d_native.py.
#include <algorithm>
#include <cmath>
#include <cstdlib>
#include <cstring>
#include <fstream>
#include <limits>
#include <map>
#include <sstream>
#include <string>
#include <unordered_map>
#include <vector>

namespace {
struct Corner { double x, y, z, u, v, r, g, b; };
struct Face { Corner c[3]; int groups; int material; };
struct Material { double kd[3] = {1, 1, 1}; const unsigned char* rgb = nullptr; int w = 0, h = 0; bool wrap = false; };
struct Scene {
    std::vector<Face> faces;
    std::vector<std::vector<std::string>> groupSets;
    std::vector<std::string> materialNames;
    std::vector<Material> materials;
};

std::vector<std::string> splitWords(const std::string& line)
{
    std::istringstream in(line.substr(0, line.find('#')));
    std::vector<std::string> words; std::string word;
    while (in >> word) words.push_back(word);
    return words;
}

std::vector<std::string> splitLines(const char* text)
{
    std::vector<std::string> out; std::istringstream in(text ? text : ""); std::string line;
    while (std::getline(in, line)) out.push_back(line);
    return out;
}

bool numbers(const char* p, std::vector<double>& out)
{
    out.clear();
    for (;;) {
        while (*p == ' ' || *p == '\t' || *p == '\r') ++p;
        if (!*p || *p == '#') return true;
        char* end; const double value = strtod(p, &end);
        if (end == p) return false;
        out.push_back(value); p = end;
    }
}

bool intersects(const std::vector<std::string>& a, const std::vector<std::string>& b)
{
    for (const auto& x : a) if (std::find(b.begin(), b.end(), x) != b.end()) return true;
    return false;
}

int texel(double value, int size, bool wrap)
{
    double t = wrap ? value - std::floor(value) : std::min(std::max(value, 0.0), 1.0);
    return std::min(size - 1, std::max(0, (int)std::nearbyint(t * (size - 1))));
}
}

extern "C" {
// NULL when the file has something this reader does not take: the caller
// then uses the Python reader, which reports it.
Scene* r3_open(const char* path)
{
    std::ifstream file(path);
    if (!file) return nullptr;
    Scene* scene = new Scene;
    std::vector<double> positions, uvs, values;      // 6 and 2 per entry
    std::map<std::vector<std::string>, int> groupIds; std::unordered_map<std::string, int> materialIds;
    auto groupId = [&](std::vector<std::string> names) {
        std::sort(names.begin(), names.end());
        auto it = groupIds.find(names);
        if (it != groupIds.end()) return it->second;
        scene->groupSets.push_back(names);
        return groupIds[names] = (int)scene->groupSets.size() - 1;
    };
    auto materialId = [&](const std::string& name) {
        auto it = materialIds.find(name);
        if (it != materialIds.end()) return it->second;
        scene->materialNames.push_back(name); scene->materials.emplace_back();
        return materialIds[name] = (int)scene->materials.size() - 1;
    };
    int groups = groupId({}), material = materialId("");
    std::string line; std::vector<Corner> corners;
    auto fail = [&]() -> Scene* { delete scene; return nullptr; };
    while (std::getline(file, line)) {
        const char* p = line.c_str();
        if (p[0] == 'v' && p[1] == ' ') {
            if (!numbers(p + 2, values) || values.size() < 3) return fail();
            for (int k = 0; k < 6; ++k) positions.push_back(k < 3 || values.size() >= 6 ? values[k] : 1.0);
        } else if (p[0] == 'v' && p[1] == 't' && p[2] == ' ') {
            if (!numbers(p + 3, values) || values.size() < 2) return fail();
            uvs.push_back(values[0]); uvs.push_back(values[1]);
        } else if (p[0] == 'f' && p[1] == ' ') {
            corners.clear(); ++p;
            for (;;) {
                while (*p == ' ' || *p == '\t' || *p == '\r') ++p;
                if (!*p || *p == '#') break;
                char* end; long vi = strtol(p, &end, 10), ti = 0;
                if (end == p) return fail();
                p = end;
                if (*p == '/') { ++p; if (*p != '/' && *p != ' ') { ti = strtol(p, &end, 10); p = end; } }
                while (*p && *p != ' ' && *p != '\t' && *p != '\r') ++p;
                const long nv = (long)positions.size() / 6, nt = (long)uvs.size() / 2;
                vi = vi > 0 ? vi - 1 : nv + vi;
                if (vi < 0 || vi >= nv) return fail();
                const double* v = &positions[vi * 6];
                Corner c = { v[0], v[1], v[2], 0, 0, v[3], v[4], v[5] };
                if (ti) {
                    ti = ti > 0 ? ti - 1 : nt + ti;
                    if (ti < 0 || ti >= nt) return fail();
                    c.u = uvs[ti * 2]; c.v = uvs[ti * 2 + 1];
                }
                corners.push_back(c);
            }
            for (size_t i = 1; i + 1 < corners.size(); ++i)
                scene->faces.push_back({ { corners[0], corners[i], corners[i + 1] }, groups, material });
        } else {
            std::vector<std::string> words = splitWords(line);
            if (words.empty()) continue;
            const std::string kind = words[0]; words.erase(words.begin());
            if (kind == "g") groups = groupId(words);
            else if (kind == "usemtl") {
                std::string name;
                for (const auto& w : words) name += (name.empty() ? "" : " ") + w;
                material = materialId(name);
            } else if (kind == "v" || kind == "vt" || kind == "f") return fail();   // unusual spacing
        }
    }
    return scene;
}

void r3_close(Scene* scene) { delete scene; }

// The texture's memory stays the caller's and must outlive the scene.
void r3_material(Scene* scene, const char* name, const double* kd, const unsigned char* rgb, int w, int h, int wrap)
{
    for (size_t i = 0; i < scene->materials.size(); ++i) {
        if (scene->materialNames[i] != name) continue;
        Material& m = scene->materials[i];
        for (int k = 0; k < 3; ++k) m.kd[k] = kd[k];
        m.rgb = rgb; m.w = w; m.h = h; m.wrap = wrap != 0;
    }
}

// basis: three rows. hidden / only*: newline separated names, only* NULL for
// all. pixels may be NULL (depth alone). Reentrant: one thread per camera.
void r3_render(const Scene* scene, const double* origin, const double* basis, double focal, int width, int height,
               const char* hidden, const char* onlyGroups, const char* onlyMaterials, unsigned char* pixels, double* depth)
{
    const std::vector<std::string> hide = splitLines(hidden), wantGroups = splitLines(onlyGroups), wantMaterials = splitLines(onlyMaterials);
    std::vector<char> groupOn, materialOn;
    for (const auto& set : scene->groupSets) groupOn.push_back(!intersects(set, hide) && (!onlyGroups || intersects(set, wantGroups)));
    for (const auto& name : scene->materialNames)
        materialOn.push_back(!onlyMaterials || std::find(wantMaterials.begin(), wantMaterials.end(), name) != wantMaterials.end());
    std::fill(depth, depth + (size_t)width * height, std::numeric_limits<double>::infinity());
    if (pixels) memset(pixels, 0, (size_t)width * height * 3);
    const double nearZ = std::max(1.0, focal * 2);
    for (const Face& face : scene->faces) {
        if (!groupOn[face.groups] || !materialOn[face.material]) continue;
        Corner in[3], poly[6]; int count = 0;
        for (int k = 0; k < 3; ++k) {
            in[k] = face.c[k];
            const double d[3] = { in[k].x - origin[0], in[k].y - origin[1], in[k].z - origin[2] };
            in[k].x = d[0] * basis[0] + d[1] * basis[1] + d[2] * basis[2];
            in[k].y = d[0] * basis[3] + d[1] * basis[4] + d[2] * basis[5];
            in[k].z = d[0] * basis[6] + d[1] * basis[7] + d[2] * basis[8];
        }
        for (int k = 0; k < 3; ++k) {
            const Corner& a = in[k]; const Corner& b = in[(k + 1) % 3];
            const bool ia = a.z >= nearZ, ib = b.z >= nearZ;
            if (ia) poly[count++] = a;
            if (ia != ib) {
                const double t = (nearZ - a.z) / (b.z - a.z);
                Corner& o = poly[count++];
                for (int j = 0; j < 8; ++j) ((double*)&o)[j] = ((const double*)&a)[j] + (((const double*)&b)[j] - ((const double*)&a)[j]) * t;
            }
        }
        const Material& material = scene->materials[face.material];
        for (int i = 1; i + 1 < count; ++i) {
            const Corner* t[3] = { &poly[0], &poly[i], &poly[i + 1] };
            double sx[3], sy[3];
            for (int k = 0; k < 3; ++k) {
                sx[k] = (t[k]->x / t[k]->z * focal + 160) * (width / 320.0);
                sy[k] = (t[k]->y / t[k]->z * focal + 120) * (height / 240.0);
            }
            const double loX = std::max(std::floor(std::min({ sx[0], sx[1], sx[2] })), 0.0), loY = std::max(std::floor(std::min({ sy[0], sy[1], sy[2] })), 0.0);
            const double hiX = std::min(std::ceil(std::max({ sx[0], sx[1], sx[2] })), width - 1.0), hiY = std::min(std::ceil(std::max({ sy[0], sy[1], sy[2] })), height - 1.0);
            if (!(loX <= hiX) || !(loY <= hiY)) continue;
            const double den = (sy[1] - sy[2]) * (sx[0] - sx[2]) + (sx[2] - sx[1]) * (sy[0] - sy[2]);
            if (std::fabs(den) < 1e-8) continue;
            for (int py = (int)loY; py <= (int)hiY; ++py) {
                for (int px = (int)loX; px <= (int)hiX; ++px) {
                    const double x = px + 0.5, y = py + 0.5;
                    const double w0 = ((sy[1] - sy[2]) * (x - sx[2]) + (sx[2] - sx[1]) * (y - sy[2])) / den;
                    const double w1 = ((sy[2] - sy[0]) * (x - sx[2]) + (sx[0] - sx[2]) * (y - sy[2])) / den;
                    const double w2 = 1 - w0 - w1;
                    if (w0 < -1e-7 || w1 < -1e-7 || w2 < -1e-7) continue;
                    const double q[3] = { w0 / t[0]->z, w1 / t[1]->z, w2 / t[2]->z };
                    const double inv = q[0] + q[1] + q[2];
                    const size_t at = (size_t)py * width + px;
                    if (!(inv > 0)) continue;
                    const double z = 1 / inv;
                    if (!(z < depth[at])) continue;
                    depth[at] = z;
                    if (!pixels) continue;
                    auto mix = [&](double Corner::*m) { return (q[0] * (t[0]->*m) + q[1] * (t[1]->*m) + q[2] * (t[2]->*m)) / inv; };
                    double colour[3] = { mix(&Corner::r) * material.kd[0], mix(&Corner::g) * material.kd[1], mix(&Corner::b) * material.kd[2] };
                    if (material.rgb) {
                        const int tx = texel(mix(&Corner::u), material.w, material.wrap);
                        const double v = mix(&Corner::v);
                        const double tv = material.wrap ? v - std::floor(v) : std::min(std::max(v, 0.0), 1.0);
                        const int ty = std::min(material.h - 1, std::max(0, (int)std::nearbyint((1 - tv) * (material.h - 1))));
                        const unsigned char* s = material.rgb + ((size_t)ty * material.w + tx) * 3;
                        for (int k = 0; k < 3; ++k) colour[k] *= s[k] / 255.0;
                    }
                    for (int k = 0; k < 3; ++k) pixels[at * 3 + k] = (unsigned char)(std::min(std::max(colour[k], 0.0), 1.0) * 255);
                }
            }
        }
    }
}
}
