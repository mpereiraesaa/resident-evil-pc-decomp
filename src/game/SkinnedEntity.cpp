// SkinnedEntity.cpp - port-only smooth skinned replacements (see SkinnedEntity.h).
#include "SkinnedEntity.h"
#include "../marni/MarniDX.h"
#include "../Globals.h"
#include <cmath>
#include <cstdio>
#include <cstdlib>
#include <cstring>
#include <map>
#include <string>
#include <vector>

namespace {

const int kMaxJoints = 32;

struct Submesh {
    unsigned int part = 0, element = 0;
    std::vector<MarniSkinVertex> vertices;
    std::vector<WORD> indices;
    int handle = 0;
    bool failed = false;
};

struct Asset {
    std::string stem;
    unsigned int joints = 0, tableOffset = 0;
    float bindToLocal[kMaxJoints][12] = {};
    std::vector<SkinnedVirtualJoint> virtuals;
    std::vector<Submesh> submeshes;
    bool reborn = false;            // from the 2003-level set
    unsigned int required = 0;
    float shared[kMaxJoints][kMaxJoints] = {};   // how much skin two joints bend together
    float radius = 0.0f;
    int Root(unsigned int bone) const { return bone < joints ? (int)bone : virtuals[bone - joints].root; }
    // registration state: consecutive joints of one entity share a group
    unsigned int seen = 0;
    int group = 0;
};

std::vector<Asset> g_assets;
std::map<std::string, int> g_assetByStem;     // -1 = looked up, absent/invalid
std::map<const void*, SkinnedMember> g_slots;
int g_nextGroup = 1;

bool Enabled()
{
    const char* hd = getenv("RE1_HD_MODELS");
    if (hd && strcmp(hd, "0") == 0) return false;
    const char* skin = getenv("RE1_SKINNED_MODELS");
    if (skin && strcmp(skin, "0") == 0) return false;
    const char* dir = getenv("RE1_HD_MODELS_DIR");
    return dir && dir[0];
}

// [Display] RebornModels; RE1_REBORN_MODELS=0/1 overrides it for a comparison.
bool Reborn()
{
    const char* set = getenv("RE1_REBORN_MODELS");
    return set ? strcmp(set, "0") != 0 : g_bRebornModels;
}

std::string StemOf(const char* emdPath)
{
    const char* base = strrchr(emdPath, '/');
    base = base ? base + 1 : emdPath;
    std::string stem(base);
    if (stem.size() > 4 && (stem.compare(stem.size() - 4, 4, ".emd") == 0 ||
                            stem.compare(stem.size() - 4, 4, ".EMD") == 0 ||
                            stem.compare(stem.size() - 4, 4, ".emw") == 0))
        stem.resize(stem.size() - 4);
    for (char& c : stem) c = (char)((c >= 'A' && c <= 'Z') ? c - 'A' + 'a' : c);
    return stem;
}

template <typename T> bool Read(FILE* f, T* out, size_t n = 1)
{
    return fread(out, sizeof(T), n, f) == n;
}

// An R1SKIN05 vertex, 38 bytes: place 3 floats, normal 3 i16 / 32767, picture place
// 2 i16 / 16384, joints 4 u8, weights 4 u8 / 255, tone 3 u16 / 16384, material u8, 0.
bool ReadPacked(FILE* f, float* pnu, unsigned char* joints, float* weights, float* material, float* tone)
{
    unsigned char b[38];
    if (!Read(f, b, sizeof(b))) return false;
    short s[5];
    unsigned short t[3];
    memcpy(pnu, b, 12);
    memcpy(s, b + 12, sizeof(s));
    memcpy(joints, b + 22, 4);
    memcpy(t, b + 30, sizeof(t));
    for (int k = 0; k < 3; ++k) pnu[3 + k] = s[k] / 32767.0f;
    for (int k = 0; k < 2; ++k) pnu[6 + k] = s[3 + k] / 16384.0f;
    for (int k = 0; k < 4; ++k) weights[k] = b[26 + k] / 255.0f;
    for (int k = 0; k < 3; ++k) tone[k] = t[k] / 16384.0f;
    *material = b[36];
    return true;
}

// The cutscene models of Barry, Rebecca and Wesker: the regular model byte for
// byte (mesh, skeleton, texture) with other animations, so its joints only
// start elsewhere in the file. The dying Barry (em102a) has a body of its own.
struct Double { const char* stem; const char* model; unsigned int tableOffset; };
const Double kDoubles[] = {
    { "em102b", "em1022", 0x12558 }, { "em102d", "em1022", 0x11acc },
    { "em102c", "em1023", 0x14170 }, { "em102e", "em1024", 0x12914 },
};

// The 2003-level set holds one file for these: the cutscene bodies of the
// players, the enemies of Chris's game whose joints start elsewhere, and the
// pistol that is in two weapon files of each player.
const Double kRebornDoubles[] = {
    { "em1020", "char10", 0x125bc }, { "em1021", "char11", 0x1254c },
    { "em1022", "char12", 0x1b2cc }, { "em1023", "char13", 0x18cb8 },
    { "em1105", "em1005", 0x079d4 }, { "em1107", "em1007", 0x0476c },
    { "w00", "w02", 0x02ea0 }, { "w10", "w12", 0x03298 }, { "w30", "w32", 0x03298 },
};

// Another entry for a loaded model whose joints start at `tableOffset`.
int AddTwin(const std::string& stem, int model, unsigned int tableOffset)
{
    Asset twin = g_assets[model];
    twin.tableOffset = tableOffset;
    twin.seen = 0;
    twin.group = 0;
    for (Submesh& sm : twin.submeshes) { sm.handle = 0; sm.failed = false; }
    g_assets.push_back(std::move(twin));
    return g_assetByStem[stem] = (int)g_assets.size() - 1;
}

int LoadAsset(const std::string& stem);

// The body of another model of the set that `stem` shares, or -1. The enemies of
// Chris's game (em11xx) have the bodies of Jill's (em10xx).
int RebornTwin(const std::string& stem)
{
    std::string model;
    unsigned int table = 0;
    for (const Double& d : kRebornDoubles)
        if (stem == d.stem) { model = d.model; table = d.tableOffset; }
    if (model.empty() && stem.compare(0, 4, "em11") == 0) model = "em10" + stem.substr(4);
    if (model.empty()) return -1;
    const int asset = LoadAsset(model);
    if (asset < 0 || !g_assets[asset].reborn) return -1;
    const int twin = AddTwin(stem, asset, table ? table : g_assets[asset].tableOffset);
    g_assets[twin].stem = stem;
    return twin;
}

// Validate the whole file before keeping anything (a corrupt or mismatched
// file leaves the original rigid model in place).
int LoadAsset(const std::string& stem)
{
    auto known = g_assetByStem.find(stem);
    if (known != g_assetByStem.end()) return known->second;
    g_assetByStem[stem] = -1;
    for (const Double& d : kDoubles) {
        if (stem != d.stem) continue;
        const int model = LoadAsset(d.model);
        if (model < 0) return -1;
        return AddTwin(stem, model, d.tableOffset);
    }
    // The reborn set lies beside the faithful one and is tried first.
    char path[1024];
    FILE* f = NULL;
    bool reborn = false;
    for (int set = Reborn() ? 0 : 1; set < 2 && !f; ++set) {
        if (snprintf(path, sizeof(path), "%s/%s%s.r1skin", getenv("RE1_HD_MODELS_DIR"), set ? "" : "reborn/",
                     stem.c_str()) >= (int)sizeof(path))
            return -1;
        f = fopen(path, "rb");
        if (!f && !set) {
            const int twin = RebornTwin(stem);
            if (twin >= 0) return twin;
        }
        reborn = !set;
    }
    if (!f) return -1;
    Asset a;
    a.stem = stem;
    a.reborn = reborn;
    char magic[8];
    unsigned int subCount = 0, virtualCount = 0;
    bool ok = Read(f, magic, 8) && memcmp(magic, "R1SKIN0", 7) == 0 && magic[7] >= '1' && magic[7] <= '5';
    const int version = ok ? magic[7] - '0' : 0;
    ok = ok && Read(f, &a.joints) && Read(f, &a.tableOffset) && Read(f, &subCount) &&
         (version < 2 || Read(f, &virtualCount)) &&
         a.joints > 0 && virtualCount <= 8 && a.joints + virtualCount <= (unsigned)kMaxJoints &&
         subCount > 0 && subCount <= 64;   // smooth bodies: a submesh per part and face piece
    const unsigned int bones = a.joints + virtualCount;
    for (unsigned int j = 0; ok && j < bones; ++j) {
        ok = Read(f, a.bindToLocal[j], 12);
        for (int k = 0; ok && k < 12; ++k) ok = std::isfinite(a.bindToLocal[j][k]);
    }
    // R1SKIN02: per virtual joint u32 parent, u32 kind, pivot[3], axis[3];
    // R1SKIN03 adds aux[3]; R1SKIN04 a material (EntityMaterial, float) and
    // a tone (3 floats) after each vertex's weights; R1SKIN05 packs the vertex (ReadPacked)
    for (unsigned int k = 0; ok && k < virtualCount; ++k) {
        unsigned int parent = 0, kind = 0;
        SkinnedVirtualJoint v = {};
        ok = Read(f, &parent) && Read(f, &kind) && Read(f, v.pivot, 3) && Read(f, v.axis, 3) &&
             (version < 3 || Read(f, v.aux, 3)) &&
             parent < a.joints + k && kind >= kSkinVirtualJaw && kind <= kSkinVirtualCurtain;
        for (int c = 0; ok && c < 3; ++c)
            ok = std::isfinite(v.pivot[c]) && std::isfinite(v.axis[c]) && std::isfinite(v.aux[c]);
        // a blink needs its closing angle (R1SKIN03)
        ok = ok && (kind != kSkinVirtualLids || (v.aux[0] > 0.0f && v.aux[0] < 3.2f));
        if (!ok) break;
        const float n = sqrtf(v.axis[0] * v.axis[0] + v.axis[1] * v.axis[1] + v.axis[2] * v.axis[2]);
        ok = n > 0.5f && n < 1.5f;
        for (int c = 0; c < 3; ++c) v.axis[c] /= n;
        v.parent = (int)parent;
        v.root = parent < a.joints ? (int)parent : a.virtuals[parent - a.joints].root;
        v.kind = (int)kind;
        a.virtuals.push_back(v);
    }
    for (unsigned int s = 0; ok && s < subCount; ++s) {
        Submesh sm;
        unsigned int vcount = 0, tcount = 0;
        ok = Read(f, &sm.part) && Read(f, &sm.element) && Read(f, &vcount) && Read(f, &tcount) &&
             sm.part < a.joints && sm.element < 16 && vcount >= 3 && vcount <= 65535 && tcount >= 1 && tcount <= 131072;
        if (!ok) break;
        sm.vertices.resize(vcount);
        for (unsigned int v = 0; ok && v < vcount; ++v) {
            MarniSkinVertex& out = sm.vertices[v];
            float pnu[8];
            unsigned char joints[4];
            float weights[4];
            out.material = 0.0f;
            out.tone[0] = out.tone[1] = out.tone[2] = 1.0f;
            ok = (version == 5 ? ReadPacked(f, pnu, joints, weights, &out.material, out.tone)
                               : Read(f, pnu, 8) && Read(f, joints, 4) && Read(f, weights, 4) &&
                                 (version < 4 || (Read(f, &out.material) && Read(f, out.tone, 3)))) &&
                 out.material >= 0.0f && out.material < (float)kMaterialCount;
            for (int k = 0; ok && k < 3; ++k) ok = out.tone[k] >= 0.0f && out.tone[k] <= 4.0f;
            float total = 0.0f;
            for (int k = 0; ok && k < 8; ++k) ok = std::isfinite(pnu[k]);
            for (int k = 0; ok && k < 4; ++k) {
                ok = joints[k] < bones && std::isfinite(weights[k]) && weights[k] >= 0.0f;
                total += weights[k];
            }
            if (!ok || total < 0.5f || total > 1.5f) { ok = false; break; }
            memcpy(out.pos, pnu, 12);
            memcpy(out.normal, pnu + 3, 12);
            memcpy(out.uv, pnu + 6, 8);
            int dominant = 0;
            for (int k = 0; k < 4; ++k) {
                out.joints[k] = (float)joints[k];
                out.weights[k] = weights[k] / total;
                // a virtual joint is built from its parent, never queued itself
                if (weights[k] > 0.0f && joints[k] < a.joints) a.required |= 1u << joints[k];
                if (weights[k] > weights[dominant]) dominant = k;
            }
            for (int k = 0; k < 4; ++k)
                for (int l = 0; l < 4; ++l)
                    if (k != l) a.shared[a.Root(joints[k])][a.Root(joints[l])] += weights[k] * weights[l];
            // distance from the dominant joint's origin (bind pose): the
            // origin solves A*p + b = 0, A orthonormal, so p = -A^T b.
            const float* L = a.bindToLocal[joints[dominant]];
            float origin[3];
            for (int r = 0; r < 3; ++r)
                origin[r] = -(L[0 * 4 + r] * L[3] + L[1 * 4 + r] * L[7] + L[2 * 4 + r] * L[11]);
            float dx = out.pos[0] - origin[0], dy = out.pos[1] - origin[1], dz = out.pos[2] - origin[2];
            float dist = sqrtf(dx * dx + dy * dy + dz * dz);
            if (dist > a.radius) a.radius = dist;
        }
        if (!ok) break;
        sm.indices.resize((size_t)tcount * 3);
        ok = Read(f, sm.indices.data(), sm.indices.size());
        for (size_t i = 0; ok && i < sm.indices.size(); ++i) ok = sm.indices[i] < vcount;
        if (ok) a.submeshes.push_back(std::move(sm));
    }
    if (ok) ok = fgetc(f) == EOF;
    fclose(f);
    if (!ok) {
        fprintf(stderr, "RE1_SKINNED_MODEL: rejected %s (format mismatch)\n", path);
        return -1;
    }
    size_t vertices = 0, triangles = 0;
    for (const Submesh& sm : a.submeshes) { vertices += sm.vertices.size(); triangles += sm.indices.size() / 3; }
    fprintf(stderr, "RE1_SKINNED_MODEL: loaded %s (%u joints + %u virtual, %u submeshes, %u vertices, %u triangles)\n",
            path, a.joints, (unsigned)a.virtuals.size(), (unsigned)a.submeshes.size(), (unsigned)vertices,
            (unsigned)triangles);
    g_assets.push_back(std::move(a));
    g_assetByStem[stem] = (int)g_assets.size() - 1;
    return (int)g_assets.size() - 1;
}

} // namespace

void SkinnedEntity_RegisterSlot(void* slot, const char* emdPath, unsigned int sourceOffset)
{
    g_slots.erase(slot);
    if (!slot || !emdPath || !Enabled()) return;
    int asset = LoadAsset(StemOf(emdPath));
    if (asset < 0) return;
    if (g_assets[asset].reborn && sourceOffset >= g_assets[asset].tableOffset + 28 * g_assets[asset].joints) {
        // a piece beside the body (Plant 42's bulb, the Tyrant's heart): a model of its own
        char piece[16];
        snprintf(piece, sizeof(piece), "_%08x", sourceOffset);
        asset = LoadAsset(StemOf(emdPath) + piece);
        if (asset < 0) return;
    }
    Asset& a = g_assets[asset];
    if (sourceOffset < a.tableOffset || (sourceOffset - a.tableOffset) % 28 != 0) return;
    const unsigned int joint = (sourceOffset - a.tableOffset) / 28;
    if (joint >= a.joints) return;
    // An entity builds its joints in order; seeing a joint again starts the
    // next entity instance of this model.
    if (a.group == 0 || (a.seen & (1u << joint))) {
        a.group = g_nextGroup++;
        a.seen = 0;
    }
    a.seen |= 1u << joint;
    g_slots[slot] = SkinnedMember{asset, (int)joint, a.group};
}

bool SkinnedEntity_Lookup(const void* slot, SkinnedMember* out)
{
    if (g_slots.empty()) return false;
    auto it = g_slots.find(slot);
    if (it == g_slots.end()) return false;
    if (out) *out = it->second;
    return true;
}

int SkinnedEntity_JointCount(int asset) { return (int)g_assets[asset].joints; }
int SkinnedEntity_BoneCount(int asset) { return (int)(g_assets[asset].joints + g_assets[asset].virtuals.size()); }
int SkinnedEntity_VirtualCount(int asset) { return (int)g_assets[asset].virtuals.size(); }
const SkinnedVirtualJoint* SkinnedEntity_Virtual(int asset, int k) { return &g_assets[asset].virtuals[k]; }
const char* SkinnedEntity_Stem(int asset) { return g_assets[asset].stem.c_str(); }
unsigned int SkinnedEntity_RequiredJoints(int asset) { return g_assets[asset].required; }
const float* SkinnedEntity_BindToLocal(int asset, int joint) { return g_assets[asset].bindToLocal[joint]; }
float SkinnedEntity_Radius(int asset) { return g_assets[asset].radius; }
int SkinnedEntity_SubmeshCount(int asset) { return (int)g_assets[asset].submeshes.size(); }

int SkinnedEntity_SubmeshHandle(int asset, int submesh, int* part, int* element)
{
    Submesh& sm = g_assets[asset].submeshes[submesh];
    if (part) *part = (int)sm.part;
    if (element) *element = (int)sm.element;
    MarniDX* dx = Marni_DX();
    if (!dx || sm.failed) return 0;
    if (sm.handle && dx->HasSkinnedMesh(sm.handle)) return sm.handle;
    sm.handle = dx->CreateSkinnedMesh(sm.vertices.data(), (unsigned)sm.vertices.size(),
                                      sm.indices.data(), (unsigned)sm.indices.size());
    if (!sm.handle) {
        sm.failed = true;
        fprintf(stderr, "RE1_SKINNED_MODEL: GPU mesh creation failed for %s; using the rigid model\n",
                g_assets[asset].stem.c_str());
    }
    return sm.handle;
}

void SkinnedEntity_Bone(const float* view, const float* L, float* out)
{
    // L is 3x4 row-major; as a column-major 4x4: Lc[c*4+r] = L[r*4+c].
    float Lc[16] = {L[0], L[4], L[8], 0, L[1], L[5], L[9], 0, L[2], L[6], L[10], 0, L[3], L[7], L[11], 1};
    for (int c = 0; c < 4; ++c)
        for (int r = 0; r < 4; ++r) {
            float s = 0.0f;
            for (int k = 0; k < 4; ++k) s += view[k * 4 + r] * Lc[c * 4 + k];
            out[c * 4 + r] = s;
        }
}

bool SkinnedEntity_Stump(int asset, int joint, unsigned int have, int* onto, float* out)
{
    const Asset& a = g_assets[asset];
    have &= a.required;
    int present = 0, needed = 0;
    for (unsigned int j = 0; j < a.joints; ++j) {
        present += (have >> j) & 1;
        needed += (a.required >> j) & 1;
    }
    // a part that flies off alone is not a body that lost the others
    if (!a.reborn || !(have & 1) || present * 2 < needed) return false;
    for (unsigned int step = 0; step < a.joints; ++step) {
        int body = -1, next = -1;
        for (unsigned int j = 0; j < a.joints; ++j) {
            if ((int)j == joint || a.shared[joint][j] <= 0.0f) continue;
            int& best = (have >> j) & 1 ? body : next;
            if (best < 0 || a.shared[joint][j] > a.shared[joint][best]) best = (int)j;
        }
        if (body >= 0) {
            // everything beyond the wound gathers where the lost joint sat
            const float* L = a.bindToLocal[joint];
            for (int r = 0; r < 3; ++r) {
                for (int c = 0; c < 3; ++c) out[r * 4 + c] = 0.0f;
                out[r * 4 + 3] = -(L[0 * 4 + r] * L[3] + L[1 * 4 + r] * L[7] + L[2 * 4 + r] * L[11]);
            }
            *onto = body;
            return true;
        }
        if (next < 0) return false;
        joint = next;      // the forearm went with the arm
    }
    return false;
}

int SkinnedEntity_FindVirtual(int asset, int kind)
{
    const std::vector<SkinnedVirtualJoint>& v = g_assets[asset].virtuals;
    for (size_t k = 0; k < v.size(); ++k)
        if (v[k].kind == kind) return (int)k;
    return -1;
}

void SkinnedEntity_VirtualView(const SkinnedVirtualJoint& v, const float* parentView, float amount, float* out,
                               float amount2)
{
    // M = T(pivot) * R * T(-pivot) in the parent's local space, R a turn
    // about the axis or (the lips, the curtains) a stretch along it, then
    // the lips' slide
    const float x = v.axis[0], y = v.axis[1], z = v.axis[2];
    float slide[3] = {0.0f, 0.0f, 0.0f};
    if (v.kind == kSkinVirtualLids) amount *= v.aux[0];
    if (v.kind == kSkinVirtualLips)
        for (int c = 0; c < 3; ++c) slide[c] = v.aux[c] * amount2;
    float R[3][3];
    if (v.kind == kSkinVirtualLips || v.kind == kSkinVirtualCurtain) {
        // the lips by 1 + amount; a curtain by its closure, and folded onto
        // the pivot itself while open (a sliver along the lash line showed)
        const bool open = v.kind == kSkinVirtualCurtain && amount < 0.02f;
        const float by = v.kind == kSkinVirtualCurtain ? amount - 1.0f : amount;
        const float a[3] = {x, y, z};
        for (int r = 0; r < 3; ++r)
            for (int k = 0; k < 3; ++k) R[r][k] = open ? 0.0f : (r == k ? 1.0f : 0.0f) + by * a[r] * a[k];
    } else {
        const float c = cosf(amount), s = sinf(amount), t = 1.0f - c;
        const float T[3][3] = {{t * x * x + c, t * x * y - s * z, t * x * z + s * y},
                               {t * x * y + s * z, t * y * y + c, t * y * z - s * x},
                               {t * x * z - s * y, t * y * z + s * x, t * z * z + c}};
        memcpy(R, T, sizeof(R));
    }
    float M[16] = {};              // column-major
    for (int r = 0; r < 3; ++r) {
        float rp = 0.0f;
        for (int k = 0; k < 3; ++k) {
            M[k * 4 + r] = R[r][k];
            rp += R[r][k] * v.pivot[k];
        }
        M[12 + r] = v.pivot[r] - rp + slide[r];
    }
    M[15] = 1.0f;
    for (int col = 0; col < 4; ++col)
        for (int r = 0; r < 4; ++r) {
            float sum = 0.0f;
            for (int k = 0; k < 4; ++k) sum += parentView[k * 4 + r] * M[col * 4 + k];
            out[col * 4 + r] = sum;
        }
}
