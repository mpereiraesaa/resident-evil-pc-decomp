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
// Virtual joint kinds (the face rig):
//  jaw   turns about its hinge by the amount (radians; positive opens);
//  lips  stretch along their axis about the pivot by 1 + amount (the
//        mouth's width), then slide by aux * amount2 (pucker: forward);
//  lids  turn about their hinge by amount * aux[0] (0 open, 1 shut; aux[0]
//        is the closing angle, positive closes);
//  curtain  lids built shut over painted eyes: stretched along the axis
//        about the pivot by the amount (1 shut); open (amount near 0) folded
//        onto the pivot itself, nothing left to draw.
enum { kSkinVirtualJaw = 1, kSkinVirtualLips = 2, kSkinVirtualLids = 3, kSkinVirtualCurtain = 4 };
struct SkinnedVirtualJoint {
    int parent;        // palette index it rides on: a real joint, or an earlier virtual one
    int root;          // the real joint at the bottom of that chain
    int kind;          // kSkinVirtual*
    float pivot[3];    // hinge / stretch centre, parent-local engine coordinates
    float axis[3];     // unit hinge or stretch axis there
    float aux[3];      // R1SKIN03: lips' full pucker slide; lids' closing angle in [0]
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
// A virtual joint's model->view matrix: the parent's, posed by `amount`
// (and the lips' `amount2`) as its kind says (column-major 4x4).
void  SkinnedEntity_VirtualView(const SkinnedVirtualJoint& v, const float* parentView, float amount, float* out,
                                float amount2 = 0.0f);
// A body of the 2003-level set that lost `joint` (not among the drawn `have`):
// its skin closes over the wound. `onto` is the drawn joint the lost one hung
// on, `out` a 3x4 that takes every bind-pose point to where it was attached,
// to be put before that joint's bone. False: draw the original parts.
bool  SkinnedEntity_Stump(int asset, int joint, unsigned int have, int* onto, float* out);
// The first virtual joint of `kind`, or -1.
int   SkinnedEntity_FindVirtual(int asset, int kind);
