// Port-only: rooms joined by a walked stair run as one simulation. The room
// the player stands in keeps the engine's globals; the room across the
// stair keeps its own copy and has it installed around its enemies'
// updates. docs/STAIR_CLUSTERS.md.
#pragma once

bool RoomCluster_Active(void);
// End of room_set: form the cluster for the room just loaded (its stair
// profile names the rooms behind its flights).
void RoomCluster_OnRoomSet(void);
// A door transition is starting: remember every room's enemies in its own
// frame and dissolve the cluster (the door code then loads normally).
void RoomCluster_BeforeDoor(void);
// The player stepped across a stair seam into `stage`:`room` (stage
// 1-based, as the profile writes it). True when that room
// runs in the cluster and was entered in place, with nothing reloaded.
bool RoomCluster_SwitchPlayer(unsigned int stage, unsigned int room, unsigned int variant);
// Around one enemy's update: a foreign room's enemy sees its own room and
// the player in its own frame.
void RoomCluster_BeginEntity(int index);
void RoomCluster_EndEntity(int index);
// Is `targetY` a floor away from an entity standing at `entityY`? Only in a
// room joined by a walked stair, where two floors share one plan.
// The default limit leaves room for a leap; starting an attack uses 800.
bool RoomCluster_OtherFloor(int entityY, int targetY, int limit = 2000);

// The enemy now updating walks the stairs: check_room_collision keeps it on
// their corridors instead of its room's boundaries.
bool RoomCluster_OnStairs(void);
// It is following the player to another floor (its target is the way there).
bool RoomCluster_OnTheWay(void);
// It is on another floor and has no way to the player: what it sees of the
// player is a stand-in far away.
bool RoomCluster_PlayerAway(void);
bool RoomCluster_ResolveMove(void);
// An enemy updates now with its floor's room installed over the player's.
bool RoomCluster_EntityInstalled(void);
// While that enemy updates the player is in its coordinates: put them in
// their own (false when they already are), and back.
bool RoomCluster_PlayerToOwnFrame(void);
void RoomCluster_PlayerFromOwnFrame(void);

// CmdFunctions: the entity slot operands of the room whose script runs.
extern int g_scdEnemyBase;
// RoomEvents: a foreign room's init script only builds state (no cuts,
// sounds, events, warps or player tests).
extern bool g_scdQuiet;
// RoomEvents: true when a room's init script, run now, would start a scene or
// change saved flags. Such a room is entered by a real load, never in place.
bool ScdStoryPending(unsigned short* initScd);
