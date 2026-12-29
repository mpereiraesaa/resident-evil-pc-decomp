// Port addition: a Room3D room widened beyond its original walls.
//
// A room's `roomSRRV.layout` sidecar (written by tools/room3d_reading.py from
// the reading's `stretch_x`) moves everything beyond a threshold outward along
// X - the walls the mesh moved - so the collision, the door zones and the
// arrivals through doors into the room agree with what the player sees, in
// either camera mode. Explicit `zone_modern` rules are the separate opt-in:
// only configured ModernCamera_Enabled world mode selects those action zones.
#pragma once

// After the room's collision block is set up: stretch its boundary records.
void ModernLayout_OnRoomLoaded(void);

// After cmd_door_set / cmd_room_action_set filled an action entry: point it
// at a stretched copy of its record when the zone (or, for a door, the
// arrival in a widened destination room) moves. `recordSize` is the record's
// length in bytes (24 for a door).
void ModernLayout_PatchAction(unsigned char* entry, int recordSize, bool door);

// The X of a point in a room after its layout's stretch (identity if none).
int ModernLayout_StretchX(unsigned int fileStage, unsigned int room, unsigned int variant, int x);

// How far the current room's proportions moved this floor point (RoomSpace.h);
// zero in rooms without a .space file. For things drawn against its walls.
void ModernLayout_SpaceAt(float x, float z, float* dx, float* dz);

// The same for a room object or item model record: zero for one that is
// carried by another, and for a crate the player can push, which has to stay
// where the hands meet it.
void RoomObject_SpaceShift(const unsigned char* obj, bool omodel, float* dx, float* dz);

// The camera a `cut` rule selects at this floor point, or -1. The free camera
// sees round corners before the fixed one cuts, and room scripts start scenes
// on that cut: a rule moves it to where the scene first comes into view.
int ModernLayout_CutCamera(int x, int z);
// The framing a `shot` rule gives this fixed camera in a scripted scene, for a
// close-up whose art was not drawn to the room's scale. False without a rule.
bool ModernLayout_Shot(int camera, float from[3], float to[3]);
