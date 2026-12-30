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

// Enemies on the stairs (RoomCluster.cpp), all in the player's room's frame.
// The stair floor nearest `oldY` under (x,z); false off the corridors.
bool ModernStairs_FloorAt(int x, int z, int oldY, int reach, int* y);
// The walk from one point to another over the stairs: the point `ahead` units
// along it and its whole length. False when the stairs do not join the two.
bool ModernStairs_Route(const int from[3], const int to[3], int ahead, int out[3], int* length);
