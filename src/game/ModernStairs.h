// Port addition: authored walk surfaces over original stair transitions.
#pragma once
bool ModernStairs_ResolveMove(void);
// Smooth route height for the follow camera; actor support stays on treads.
bool ModernStairs_CameraGuideHeight(float* height);
bool ModernStairs_SuppressDoor(unsigned char* entry);
// Hold presentation while the scheduler services a walked seam load.
bool ModernStairs_TransitionActive(void);
bool ModernStairs_BeginTransition(const unsigned char* record);
bool ModernStairs_SkipTransitionAnimation(const unsigned char* record);
void ModernStairs_Update(void);

// Optional authored destination placement, consumed only by a stair transition.
void ModernStairs_ApplyArrival(void);
// Align ordinary door arrivals with a mesh-bound room's visible walk floor.
void ModernStairs_ApplyRoomArrival(void);
// The visible floor's height minus the one the room's script was written for.
int ModernStairs_ScriptFloorShift(void);
