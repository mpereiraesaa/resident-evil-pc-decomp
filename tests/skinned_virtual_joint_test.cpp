// SkinnedEntity: R1SKIN02 files with virtual joints (jaw, lip corners on the
// head and riding on the jaw) load (R1SKIN01 still does), bad virtual joints are
// rejected, virtual joints are left out of the joints that must be queued,
// the jaw's matrix turns about its hinge and the lips' stretches.
// g++ -m32 -std=c++17 -O2 -ffunction-sections -fdata-sections -Isrc \
//   tests/skinned_virtual_joint_test.cpp -Wl,--gc-sections -o build/test-skinned-virtual-joint
#include "../src/game/SkinnedEntity.cpp"
#include <cassert>
#include <cstdio>
#include <unistd.h>

MarniDX* Marni_DX() { return nullptr; }
int MarniDX::CreateSkinnedMesh(const MarniSkinVertex*, unsigned int, const WORD*, unsigned int) { return 0; }
bool MarniDX::HasSkinnedMesh(int) const { return false; }

bool g_bRebornModels = false;

static const unsigned kTable = 0x100;

// Two real joints (identity binds) and, for version 2, one jaw on joint 1;
// `subs` submeshes of one triangle weighted to `vertexJoint`.
static void Write(const char* dir, const char* stem, int version, unsigned parent, unsigned kind,
                  float axisLen, unsigned vertexJoint, unsigned subs = 1)
{
    char path[512];
    snprintf(path, sizeof(path), "%s/%s.r1skin", dir, stem);
    FILE* f = fopen(path, "wb");
    fwrite(version == 2 ? "R1SKIN02" : "R1SKIN01", 1, 8, f);
    const unsigned joints = 2, virt = version == 2 ? 1 : 0;
    fwrite(&joints, 4, 1, f); fwrite(&kTable, 4, 1, f); fwrite(&subs, 4, 1, f);
    if (version == 2) fwrite(&virt, 4, 1, f);
    const float I[12] = {1, 0, 0, 0, 0, 1, 0, 0, 0, 0, 1, 0};
    for (unsigned j = 0; j < joints + virt; ++j) fwrite(I, 4, 12, f);
    if (version == 2) {
        const float pivot[3] = {0, 10, 0}, axis[3] = {axisLen, 0, 0};
        fwrite(&parent, 4, 1, f); fwrite(&kind, 4, 1, f); fwrite(pivot, 4, 3, f); fwrite(axis, 4, 3, f);
    }
    for (unsigned s = 0; s < subs; ++s) {
        const unsigned part = 1, element = 0, vcount = 3, tcount = 1;
        fwrite(&part, 4, 1, f); fwrite(&element, 4, 1, f); fwrite(&vcount, 4, 1, f); fwrite(&tcount, 4, 1, f);
        for (int v = 0; v < 3; ++v) {
            const float pnu[8] = {(float)v, 0, 0, 0, 0, 1, 0, 0};
            const unsigned char js[4] = {(unsigned char)vertexJoint, 0, 0, 0};
            const float ws[4] = {1, 0, 0, 0};
            fwrite(pnu, 4, 8, f); fwrite(js, 1, 4, f); fwrite(ws, 4, 4, f);
        }
        const unsigned short idx[3] = {0, 1, 2};
        fwrite(idx, 2, 3, f);
    }
    fclose(f);
}

// Two real joints; a jaw on joint 1, lip corners on the jaw (palette index
// 2, or `lipsParent`) and on joint 1; a triangle on the lips.
static void WriteFace(const char* dir, const char* stem, unsigned lipsParent)
{
    char path[512];
    snprintf(path, sizeof(path), "%s/%s.r1skin", dir, stem);
    FILE* f = fopen(path, "wb");
    fwrite("R1SKIN02", 1, 8, f);
    const unsigned joints = 2, subs = 1, virt = 3;
    fwrite(&joints, 4, 1, f); fwrite(&kTable, 4, 1, f); fwrite(&subs, 4, 1, f); fwrite(&virt, 4, 1, f);
    const float I[12] = {1, 0, 0, 0, 0, 1, 0, 0, 0, 0, 1, 0};
    for (unsigned j = 0; j < joints + virt; ++j) fwrite(I, 4, 12, f);
    const unsigned parents[3] = {1, lipsParent, 1}, kinds[3] = {kSkinVirtualJaw, kSkinVirtualLips, kSkinVirtualLips};
    const float pivot[3] = {0, 10, 0}, axis[3] = {1, 0, 0};
    for (int k = 0; k < 3; ++k) {
        fwrite(&parents[k], 4, 1, f); fwrite(&kinds[k], 4, 1, f); fwrite(pivot, 4, 3, f); fwrite(axis, 4, 3, f);
    }
    const unsigned part = 1, element = 0, vcount = 3, tcount = 1;
    fwrite(&part, 4, 1, f); fwrite(&element, 4, 1, f); fwrite(&vcount, 4, 1, f); fwrite(&tcount, 4, 1, f);
    for (int v = 0; v < 3; ++v) {
        const float pnu[8] = {(float)v, 0, 0, 0, 0, 1, 0, 0};
        const unsigned char js[4] = {3, 2, 4, 0};
        const float ws[4] = {0.5f, 0.3f, 0.2f, 0};
        fwrite(pnu, 4, 8, f); fwrite(js, 1, 4, f); fwrite(ws, 4, 4, f);
    }
    const unsigned short idx[3] = {0, 1, 2};
    fwrite(idx, 2, 3, f);
    fclose(f);
}

static int Load(const char* stem)
{
    static char slots[64];
    static int next = 0;
    char path[64];
    snprintf(path, sizeof(path), "x/%s.EMD", stem);
    void* slot = &slots[next++];
    SkinnedEntity_RegisterSlot(slot, path, kTable + 28);      // joint 1
    SkinnedMember m;
    return SkinnedEntity_Lookup(slot, &m) ? m.asset : -1;
}

static void TestFiles()
{
    char dir[] = "/tmp/skin-virtual-XXXXXX";
    assert(mkdtemp(dir));
    setenv("RE1_HD_MODELS_DIR", dir, 1);
    Write(dir, "jaw", 2, 1, kSkinVirtualJaw, 1.2f, 2);
    Write(dir, "old", 1, 0, 0, 1.0f, 1);
    Write(dir, "badparent", 2, 5, kSkinVirtualJaw, 1.0f, 2);
    Write(dir, "badkind", 2, 1, 7, 1.0f, 2);
    Write(dir, "badaxis", 2, 1, kSkinVirtualJaw, 0.0f, 2);
    Write(dir, "badweight", 1, 0, 0, 1.0f, 2);          // joint 2 without a virtual joint
    WriteFace(dir, "face", 2);
    WriteFace(dir, "selfparent", 3);                      // the lips on themselves
    Write(dir, "lidsv2", 2, 1, kSkinVirtualLids, 1.0f, 2);   // a v2 lid has no closing angle
    Write(dir, "curtain", 2, 1, kSkinVirtualCurtain, 1.0f, 2);   // a curtain needs none
    Write(dir, "parts", 1, 0, 0, 1.0f, 1, 19);          // a smooth body: one submesh per part + face pieces
    Write(dir, "toomany", 1, 0, 0, 1.0f, 1, 65);
    const int face = Load("face");
    assert(face >= 0 && SkinnedEntity_VirtualCount(face) == 3 && SkinnedEntity_BoneCount(face) == 5);
    assert(SkinnedEntity_Virtual(face, 1)->parent == 2 && SkinnedEntity_Virtual(face, 1)->root == 1);
    assert(SkinnedEntity_Virtual(face, 2)->kind == kSkinVirtualLips && SkinnedEntity_Virtual(face, 2)->root == 1);
    assert(SkinnedEntity_FindVirtual(face, kSkinVirtualJaw) == 0 && SkinnedEntity_FindVirtual(face, kSkinVirtualLips) == 1);
    assert(SkinnedEntity_RequiredJoints(face) == 0u);
    assert(Load("selfparent") < 0 && Load("lidsv2") < 0);
    const int curtain = Load("curtain");
    assert(curtain >= 0 && SkinnedEntity_Virtual(curtain, 0)->kind == kSkinVirtualCurtain);
    const int jaw = Load("jaw");
    assert(jaw >= 0);
    assert(SkinnedEntity_JointCount(jaw) == 2 && SkinnedEntity_BoneCount(jaw) == 3);
    assert(SkinnedEntity_VirtualCount(jaw) == 1);
    const SkinnedVirtualJoint* v = SkinnedEntity_Virtual(jaw, 0);
    assert(v->parent == 1 && v->root == 1 && v->kind == kSkinVirtualJaw);
    assert(SkinnedEntity_FindVirtual(jaw, kSkinVirtualLips) == -1);
    assert(std::fabs(v->axis[0] - 1.0f) < 1e-6f && v->pivot[1] == 10.0f);   // the axis is normalised
    assert(SkinnedEntity_RequiredJoints(jaw) == 0u);    // only the jaw is weighted: nothing to queue
    assert(strcmp(SkinnedEntity_Stem(jaw), "jaw") == 0);
    const int old = Load("old");
    assert(old >= 0 && SkinnedEntity_VirtualCount(old) == 0 && SkinnedEntity_BoneCount(old) == 2);
    assert(SkinnedEntity_RequiredJoints(old) == 2u);
    assert(Load("badparent") < 0 && Load("badkind") < 0 && Load("badaxis") < 0 && Load("badweight") < 0);
    const int parts = Load("parts");
    assert(parts >= 0 && SkinnedEntity_SubmeshCount(parts) == 19);
    assert(Load("toomany") < 0);
    for (const char* s : {"jaw", "old", "badparent", "badkind", "badaxis", "badweight", "face", "selfparent", "lidsv2",
                          "curtain", "parts", "toomany"}) {
        char p[512];
        snprintf(p, sizeof(p), "%s/%s.r1skin", dir, s);
        unlink(p);
    }
    rmdir(dir);
}

static void Apply(const float* m, const float p[3], float out[3])
{
    for (int r = 0; r < 3; ++r) out[r] = m[r] * p[0] + m[4 + r] * p[1] + m[8 + r] * p[2] + m[12 + r];
}

static void TestHinge()
{
    SkinnedVirtualJoint v = {1, 1, kSkinVirtualJaw, {0, 10, 0}, {1, 0, 0}};
    float parent[16] = {1, 0, 0, 0, 0, 1, 0, 0, 0, 0, 1, 0, 5, 6, 7, 1};    // a translation
    float m[16], q[3];
    const float chin[3] = {0, 10, 10};
    SkinnedEntity_VirtualView(v, parent, 0.0f, m);
    Apply(m, chin, q);
    assert(std::fabs(q[0] - 5) < 1e-5f && std::fabs(q[1] - 16) < 1e-5f && std::fabs(q[2] - 17) < 1e-5f);
    // a quarter turn about +x through the pivot: the chin, 10 ahead of it, ends 10 above (-y)
    SkinnedEntity_VirtualView(v, parent, 1.5707963f, m);
    Apply(m, chin, q);
    assert(std::fabs(q[0] - 5) < 1e-4f && std::fabs(q[1] - 6) < 1e-4f && std::fabs(q[2] - 7) < 1e-4f);
    const float pivot[3] = {0, 10, 0};
    Apply(m, pivot, q);                                    // the hinge itself stays
    assert(std::fabs(q[1] - 16) < 1e-4f && std::fabs(q[2] - 7) < 1e-4f);
    // the parent's rotation applies after the hinge: parent turns x -> y
    float turned[16] = {0, 1, 0, 0, -1, 0, 0, 0, 0, 0, 1, 0, 0, 0, 0, 1};
    SkinnedEntity_VirtualView(v, turned, 0.0f, m);
    const float x[3] = {1, 0, 0};
    Apply(m, x, q);
    assert(std::fabs(q[0]) < 1e-5f && std::fabs(q[1] - 1) < 1e-5f);
}

static void TestStretch()
{
    // the lip corners: 10 % wider along x about the pivot, nothing else moves
    SkinnedVirtualJoint v = {2, 1, kSkinVirtualLips, {4, 10, 0}, {1, 0, 0}};
    float parent[16] = {1, 0, 0, 0, 0, 1, 0, 0, 0, 0, 1, 0, 5, 6, 7, 1};
    float m[16], q[3];
    const float corner[3] = {14, 12, 3};
    SkinnedEntity_VirtualView(v, parent, 0.1f, m);
    Apply(m, corner, q);
    assert(std::fabs(q[0] - (5 + 4 + 11)) < 1e-4f && std::fabs(q[1] - 18) < 1e-4f && std::fabs(q[2] - 10) < 1e-4f);
    SkinnedEntity_VirtualView(v, parent, -0.2f, m);          // rounded: narrower
    Apply(m, corner, q);
    assert(std::fabs(q[0] - (5 + 4 + 8)) < 1e-4f);
}

static void TestCurtain()
{
    // a lid built shut hangs from the pivot's height: stretched by the closure
    SkinnedVirtualJoint v = {};
    v.kind = kSkinVirtualCurtain;
    v.pivot[1] = 10; v.pivot[2] = 5;
    v.axis[1] = 1;
    const float parent[16] = {1, 0, 0, 0, 0, 1, 0, 0, 0, 0, 1, 0, 0, 0, 0, 1}, lid[3] = {3, 4, 6};
    float m[16], q[3];
    SkinnedEntity_VirtualView(v, parent, 1.0f, m);              // shut: as built
    Apply(m, lid, q);
    assert(std::fabs(q[0] - 3) < 1e-4f && std::fabs(q[1] - 4) < 1e-4f && std::fabs(q[2] - 6) < 1e-4f);
    SkinnedEntity_VirtualView(v, parent, 0.5f, m);              // half way: half as far down
    Apply(m, lid, q);
    assert(std::fabs(q[0] - 3) < 1e-4f && std::fabs(q[1] - 7) < 1e-4f && std::fabs(q[2] - 6) < 1e-4f);
    SkinnedEntity_VirtualView(v, parent, 0.0f, m);              // open: folded onto the pivot
    Apply(m, lid, q);
    assert(std::fabs(q[0]) < 1e-4f && std::fabs(q[1] - 10) < 1e-4f && std::fabs(q[2] - 5) < 1e-4f);
}

static void TestFaceRigV3()
{
    // R1SKIN03: lips with a forward slide, lids with their closing angle
    char dir[] = "/tmp/skin-v3-XXXXXX";
    assert(mkdtemp(dir));
    setenv("RE1_HD_MODELS_DIR", dir, 1);
    for (int variant = 0; variant < 2; ++variant) {
        char path[512];
        snprintf(path, sizeof(path), "%s/%s.r1skin", dir, variant ? "nolidangle" : "rig");
        FILE* f = fopen(path, "wb");
        fwrite("R1SKIN03", 1, 8, f);
        const unsigned joints = 2, subs = 1, virt = 2;
        fwrite(&joints, 4, 1, f); fwrite(&kTable, 4, 1, f); fwrite(&subs, 4, 1, f); fwrite(&virt, 4, 1, f);
        const float I[12] = {1, 0, 0, 0, 0, 1, 0, 0, 0, 0, 1, 0};
        for (unsigned j = 0; j < joints + virt; ++j) fwrite(I, 4, 12, f);
        const unsigned parents[2] = {1, 1}, kinds[2] = {kSkinVirtualLips, kSkinVirtualLids};
        const float pivot[3] = {0, 10, 0}, axis[3] = {1, 0, 0};
        const float aux[2][3] = {{0, 0, 3}, {variant ? 0.0f : 0.8f, 0, 0}};
        for (int k = 0; k < 2; ++k) {
            fwrite(&parents[k], 4, 1, f); fwrite(&kinds[k], 4, 1, f);
            fwrite(pivot, 4, 3, f); fwrite(axis, 4, 3, f); fwrite(aux[k], 4, 3, f);
        }
        const unsigned part = 1, element = 0, vcount = 3, tcount = 1;
        fwrite(&part, 4, 1, f); fwrite(&element, 4, 1, f); fwrite(&vcount, 4, 1, f); fwrite(&tcount, 4, 1, f);
        for (int v = 0; v < 3; ++v) {
            const float pnu[8] = {(float)v, 0, 0, 0, 0, 1, 0, 0};
            const unsigned char js[4] = {2, 3, 1, 0};
            const float ws[4] = {0.5f, 0.3f, 0.2f, 0};
            fwrite(pnu, 4, 8, f); fwrite(js, 1, 4, f); fwrite(ws, 4, 4, f);
        }
        const unsigned short idx[3] = {0, 1, 2};
        fwrite(idx, 2, 3, f);
        fclose(f);
    }
    const int rig = Load("rig");
    assert(rig >= 0 && SkinnedEntity_VirtualCount(rig) == 2);
    const SkinnedVirtualJoint* lips = SkinnedEntity_Virtual(rig, 0);
    const SkinnedVirtualJoint* lids = SkinnedEntity_Virtual(rig, 1);
    assert(std::fabs(lips->aux[2] - 3.0f) < 1e-6f && std::fabs(lids->aux[0] - 0.8f) < 1e-6f);
    assert(Load("nolidangle") < 0);                    // a lid needs its closing angle
    float parent[16] = {1, 0, 0, 0, 0, 1, 0, 0, 0, 0, 1, 0, 0, 0, 0, 1}, m[16], q[3];
    const float p0[3] = {4, 10, 1};
    // the lips: 10 % wider and fully puckered: the slide is added
    SkinnedEntity_VirtualView(*lips, parent, 0.1f, m, 1.0f);
    Apply(m, p0, q);
    assert(std::fabs(q[0] - 4.4f) < 1e-4f && std::fabs(q[2] - 4.0f) < 1e-4f);
    // the lids: closure 1 turns by the closing angle about the hinge
    SkinnedEntity_VirtualView(*lids, parent, 1.0f, m);
    const float lid[3] = {0, 10, 10};
    Apply(m, lid, q);
    assert(std::fabs(q[1] - (10 - 10 * sinf(0.8f))) < 1e-3f && std::fabs(q[2] - 10 * cosf(0.8f)) < 1e-3f);   // right-handed about +x
    for (const char* stem : {"rig", "nolidangle"}) {
        char path[512];
        snprintf(path, sizeof(path), "%s/%s.r1skin", dir, stem);
        unlink(path);
    }
    rmdir(dir);
}

static void TestPackedVertices()
{
    // R1SKIN05: the vertex packed into 38 bytes; a file with a material out of range is refused
    char dir[] = "/tmp/skin-v5-XXXXXX";
    assert(mkdtemp(dir));
    setenv("RE1_HD_MODELS_DIR", dir, 1);
    char path[512];
    for (int bad = 0; bad < 2; ++bad) {
        snprintf(path, sizeof(path), "%s/%s.r1skin", dir, bad ? "badmade" : "packed");
        FILE* f = fopen(path, "wb");
        fwrite("R1SKIN05", 1, 8, f);
        const unsigned head[4] = {2, kTable, 1, 0}, sub[4] = {0, 0, 3, 1};
        fwrite(head, 4, 4, f);
        const float I[12] = {1, 0, 0, 0, 0, 1, 0, 0, 0, 0, 1, 0};
        fwrite(I, 4, 12, f);
        fwrite(I, 4, 12, f);
        fwrite(sub, 4, 4, f);
        for (int v = 0; v < 3; ++v) {
            const float p[3] = {(float)v, 2, 3};
            const short nuv[5] = {0, 0, 32767, 8192, 16384};
            const unsigned char jw[8] = {0, 0, 0, 0, 255, 0, 0, 0};
            const unsigned short tone[3] = {16384, 8192, 32768};
            const unsigned char made[2] = {(unsigned char)(bad ? 99 : 3), 0};
            fwrite(p, 4, 3, f); fwrite(nuv, 2, 5, f); fwrite(jw, 1, 8, f); fwrite(tone, 2, 3, f); fwrite(made, 1, 2, f);
        }
        const unsigned short idx[3] = {0, 1, 2};
        fwrite(idx, 2, 3, f);
        fclose(f);
    }
    assert(Load("packed") >= 0);
    assert(Load("badmade") < 0);
    for (const char* stem : {"packed", "badmade"}) {
        snprintf(path, sizeof(path), "%s/%s.r1skin", dir, stem);
        unlink(path);
    }
    rmdir(dir);
}

int main()
{
    TestFiles();
    TestHinge();
    TestStretch();
    TestFaceRigV3();
    TestPackedVertices();
    TestCurtain();
    printf("skinned_virtual_joint_test: PASS\n");
    return 0;
}
