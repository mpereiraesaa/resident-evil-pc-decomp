// Port addition: door triggers that cover the drawn door in a Room3D room.
#pragma once
#include "Types.h"
// The per-frame door probe (update_player_position) tests one point 600 units
// ahead of the player against the RDT's door zone, a thin strip authored for
// the original background. In a modern room the zone is widened to the drawn
// leaf's footprint plus a margin, and a player pressed against any part of
// that leaf while facing it also enters. Original stair records (the walked
// stair profiles own them) and classic mode keep the original test.
bool ModernDoors_ZoneHit(const unsigned char* entry, const VECTOR* probe, const int body[3]);
