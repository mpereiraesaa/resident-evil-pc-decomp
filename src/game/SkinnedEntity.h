// SkinnedEntity.h - port-only smooth skinned replacements for rigid entity models.
//
// The original draws a character as one rigid TMD object per joint. A skinned
// replacement (<emd stem>.r1skin in RE1_HD_MODELS_DIR, built offline by
// tools/proto_skinned_entity.py) is ONE continuous mesh whose vertices are
// weighted to those same joints. Nothing about the animation changes: each
// frame the game still computes every joint's model->view matrix exactly as
// before; the renderer only draws the skinned mesh with those matrices instead
// of the rigid parts. The rigid geometry stays loaded (modern aiming traces
// it), and any group that is not complete, opaque and GPU-drawable falls back
// to the original parts.
#pragma once

struct SkinnedMember {
    int asset;   // index into the loaded skin assets
    int joint;   // joint (= TMD object) index within the EMD
    int group;   // one entity instance: its joints share a group id
};

// CreateTmdObjectInternal hook: `slot` was just (re)built from the TMD object
// at `sourceOffset` of `emdPath` (NULL path = not an entity EMD object).
void SkinnedEntity_RegisterSlot(void* slot, const char* emdPath, unsigned int sourceOffset);
bool SkinnedEntity_Lookup(const void* slot, SkinnedMember* out);

int   SkinnedEntity_JointCount(int asset);
// Joints plus the file's virtual joints (R1SKIN02: a jaw hinged on the head):
// the bone palette's size. Virtual joint k is palette index JointCount + k.
int   SkinnedEntity_BoneCount(int asset);
int   SkinnedEntity_VirtualCount(int asset);
enum { kSkinVirtualJaw = 1 };
struct SkinnedVirtualJoint {
    int parent;        // real joint it hinges on
    int kind;          // kSkinVirtualJaw
    float pivot[3];    // hinge point, parent-local engine coordinates
    float axis[3];     // unit hinge axis there; a positive angle opens
};
const SkinnedVirtualJoint* SkinnedEntity_Virtual(int asset, int k);
// The model's file stem (e.g. "char11"), lower case.
const char* SkinnedEntity_Stem(int asset);
// Bitmask of the joints any vertex is weighted to: all must be drawn this frame.
unsigned int SkinnedEntity_RequiredJoints(int asset);
// 3x4 row-major: bind-pose PSX coordinates -> joint-local engine coordinates.
const float* SkinnedEntity_BindToLocal(int asset, int joint);
// Largest distance of any vertex from its dominant joint (view-Z bounds).
float SkinnedEntity_Radius(int asset);
int   SkinnedEntity_SubmeshCount(int asset);
// GPU handle (created on first use; 0 = unavailable) and the original
// (part, element) whose texture the submesh samples.
int   SkinnedEntity_SubmeshHandle(int asset, int submesh, int* part, int* element);
// Builds the skin's bone palette: bones[j] = view[j] * BindToLocal[j], both
// column-major 4x4 like the TMD object matrices.
void  SkinnedEntity_Bone(const float* view, const float* bindToLocal, float* out);
// A virtual joint's model->view matrix: the parent's, turned by `angle`
// radians about the joint's hinge (column-major 4x4).
void  SkinnedEntity_VirtualView(const SkinnedVirtualJoint& v, const float* parentView, float angle, float* out);
