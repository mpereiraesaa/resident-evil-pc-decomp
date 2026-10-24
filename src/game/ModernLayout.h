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
