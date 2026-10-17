// Port addition: authored walk surfaces over original stair transitions.
#pragma once
bool ModernStairs_ResolveMove(void);
bool ModernStairs_SuppressDoor(unsigned char* entry);
bool ModernStairs_BeginTransition(const unsigned char* record);
bool ModernStairs_SkipTransitionAnimation(const unsigned char* record);
void ModernStairs_Update(void);

// Optional authored destination placement, consumed only by a stair transition.
void ModernStairs_ApplyArrival(void);
// Align ordinary door arrivals with a mesh-bound room's visible walk floor.
void ModernStairs_ApplyRoomArrival(void);
