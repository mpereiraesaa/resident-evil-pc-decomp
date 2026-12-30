// Port addition; no original executable addresses.
//
// ModernPose: how actors are DISPLAYED between the game's animation and the
// renderer. The game's joint matrices are never changed for longer than one
// render_entity call (ModernPose_Push ... ModernPose_Pop), so logic, hit
// tests and the original animation machine are untouched.
//   - Crossfade: when an actor's animation snaps to a new motion (a joint
//     turns further in one update than any motion moves it), the displayed
//     pose blends from where it was over ~0.18 s, in the actor's own frame,
//     so the blend follows it as it moves.
//   - Wall fit: a body whose arms or trunk would go through a wall is drawn
//     that much clear of it (RE1_WALL_FIT=0 turns it off).
//   - Ragdoll: a killed zombie goes limp. Its joints become a particle
//     skeleton (rigid torso, swinging limbs, floor and wall contact) that
//     starts from the dying pose with the motion it had plus the killing
//     round's push, falls, and settles where it lands. Body and limb impacts
//     play ModernSfx thuds.
#pragma once

struct Entity;

void ModernPose_Push(Entity* e);   // render_entity, before HitReaction_PushPose
void ModernPose_Pop(Entity* e);    // render_entity, after HitReaction_PopPose

// The killing hit: where, which way and how hard (ModernFx blood power scale).
void ModernPose_Kill(Entity* e, int joint, const float point[3], const float dir[3], float power);

// True while the ragdoll owns this actor's displayed pose.
bool ModernPose_Ragdolled(const Entity* e);

// Where a ragdolled body's pelvis lies (for the blood pool). False otherwise.
bool ModernPose_BodyCentre(const Entity* e, float out[3]);

// How far this actor is drawn from its place to keep arms out of the walls.
void ModernPose_WallShift(const Entity* e, float out[2]);
// The joints and body centre of the last picture, once per picture; the count,
// 0 when nothing new was drawn.
int ModernPose_DrawnJoints(const Entity* e, float body[3], float joints[20][3]);

void ModernPose_Reset(void);       // room change
