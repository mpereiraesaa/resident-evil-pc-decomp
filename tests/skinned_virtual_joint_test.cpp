// SkinnedEntity: R1SKIN02 files with a virtual jaw joint load (R1SKIN01 still
// does), bad virtual joints are rejected, the jaw is left out of the joints
// that must be queued, and the jaw's matrix turns about its hinge.
// g++ -m32 -std=c++17 -O2 -ffunction-sections -fdata-sections -Isrc \
//   tests/skinned_virtual_joint_test.cpp -Wl,--gc-sections -o build/test-skinned-virtual-joint
#include "../src/game/SkinnedEntity.cpp"
#include <cassert>
#include <cstdio>
#include <unistd.h>

MarniDX* Marni_DX() { return nullptr; }
int MarniDX::CreateSkinnedMesh(const MarniSkinVertex*, unsigned int, const WORD*, unsigned int) { return 0; }
bool MarniDX::HasSkinnedMesh(int) const { return false; }

static const unsigned kTable = 0x100;

// Two real joints (identity binds) and, for version 2, one jaw on joint 1;
// one triangle weighted to `vertexJoint`.
static void Write(const char* dir, const char* stem, int version, unsigned parent, unsigned kind,
                  float axisLen, unsigned vertexJoint)
{
    char path[512];
    snprintf(path, sizeof(path), "%s/%s.r1skin", dir, stem);
    FILE* f = fopen(path, "wb");
    fwrite(version == 2 ? "R1SKIN02" : "R1SKIN01", 1, 8, f);
    const unsigned joints = 2, subs = 1, virt = version == 2 ? 1 : 0;
    fwrite(&joints, 4, 1, f); fwrite(&kTable, 4, 1, f); fwrite(&subs, 4, 1, f);
    if (version == 2) fwrite(&virt, 4, 1, f);
    const float I[12] = {1, 0, 0, 0, 0, 1, 0, 0, 0, 0, 1, 0};
    for (unsigned j = 0; j < joints + virt; ++j) fwrite(I, 4, 12, f);
    if (version == 2) {
        const float pivot[3] = {0, 10, 0}, axis[3] = {axisLen, 0, 0};
        fwrite(&parent, 4, 1, f); fwrite(&kind, 4, 1, f); fwrite(pivot, 4, 3, f); fwrite(axis, 4, 3, f);
    }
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
    const int jaw = Load("jaw");
    assert(jaw >= 0);
    assert(SkinnedEntity_JointCount(jaw) == 2 && SkinnedEntity_BoneCount(jaw) == 3);
    assert(SkinnedEntity_VirtualCount(jaw) == 1);
    const SkinnedVirtualJoint* v = SkinnedEntity_Virtual(jaw, 0);
    assert(v->parent == 1 && v->kind == kSkinVirtualJaw);
    assert(std::fabs(v->axis[0] - 1.0f) < 1e-6f && v->pivot[1] == 10.0f);   // the axis is normalised
    assert(SkinnedEntity_RequiredJoints(jaw) == 0u);    // only the jaw is weighted: nothing to queue
    assert(strcmp(SkinnedEntity_Stem(jaw), "jaw") == 0);
    const int old = Load("old");
    assert(old >= 0 && SkinnedEntity_VirtualCount(old) == 0 && SkinnedEntity_BoneCount(old) == 2);
    assert(SkinnedEntity_RequiredJoints(old) == 2u);
    assert(Load("badparent") < 0 && Load("badkind") < 0 && Load("badaxis") < 0 && Load("badweight") < 0);
    for (const char* s : {"jaw", "old", "badparent", "badkind", "badaxis", "badweight"}) {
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
    SkinnedVirtualJoint v = {1, kSkinVirtualJaw, {0, 10, 0}, {1, 0, 0}};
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

int main()
{
    TestFiles();
    TestHinge();
    printf("skinned_virtual_joint_test: PASS\n");
    return 0;
}
