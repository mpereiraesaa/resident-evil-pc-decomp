// Port addition; no original executable addresses. See ModernDoors.h.
#include "ModernDoors.h"
#include "../Globals.h"
#include "../DebugPrint.h"
#include <cmath>
#include <cstdint>
#include <cstdlib>
extern bool ModernCamera_Active(void);
extern int Room3D_DoorFootprintCount(void);
extern bool Room3D_DoorFootprint(int index, float box[6]);
namespace {
const float kMargin = 300.0f;       // beyond the leaf/zone, along the wall and into the room
const float kBodyRadius = 440.0f;   // the player's collision circle
const float kLeafHeight = 1500.0f;  // a leaf on another storey is not this zone's door
struct Rect { float x0, z0, x1, z1; };
bool Overlaps(const Rect& a, const Rect& b, float grow) {
    return a.x0 - grow <= b.x1 && b.x0 - grow <= a.x1 && a.z0 - grow <= b.z1 && b.z0 - grow <= a.z1;
}
bool Inside(const Rect& r, float x, float z) { return x >= r.x0 && x <= r.x1 && z >= r.z0 && z <= r.z1; }
}

bool ModernDoors_ZoneHit(const unsigned char* entry, const VECTOR* probe, const int body[3]) {
    if (!entry || !probe || !body || entry[0] != 1 || !ModernCamera_Active()) return false;
    const unsigned char* record = *(const unsigned char* const*)(entry + 8);
    if (!record) return false;
    const unsigned char type = record[10];
    if (type >= 22 && type <= 25) return false;   // original/walked stairs keep their own trigger
    const unsigned short* zone = (const unsigned short*)record;
    Rect trigger = { (float)zone[0], (float)zone[1], (float)zone[0] + zone[2], (float)zone[1] + zone[3] };
    const Rect original = trigger;
    // Widen to the drawn leaf: the builder's door whose footprint meets this
    // zone (same storey as the player). Side doors in a big hall each have
    // their own zone, so take the nearest overlap only.
    const int count = Room3D_DoorFootprintCount();
    float bestGap = 1e30f;
    Rect leaf = {};
    bool haveLeaf = false;
    for (int i = 0; i < count; ++i) {
        float box[6];
        if (!Room3D_DoorFootprint(i, box)) continue;
        if (std::fabs(box[4] - (float)body[1]) > kLeafHeight) continue;   // leaf bottom (Y down) on this storey
        const Rect r = { box[0], box[2], box[3], box[5] };
        // A leaf is a thin slab in its wall. A door group that also carries
        // other geometry (an alias shared with a wall) is not a trigger shape.
        const float thin = std::fmin(r.x1 - r.x0, r.z1 - r.z0), wide = std::fmax(r.x1 - r.x0, r.z1 - r.z0);
        if (thin > 900.0f || wide > 7000.0f) continue;
        if (!Overlaps(r, original, kBodyRadius)) continue;
        const float cx = (r.x0 + r.x1) * 0.5f - (original.x0 + original.x1) * 0.5f;
        const float cz = (r.z0 + r.z1) * 0.5f - (original.z0 + original.z1) * 0.5f;
        const float gap = cx * cx + cz * cz;
        if (gap < bestGap) { bestGap = gap; leaf = r; haveLeaf = true; }
    }
    if (haveLeaf) {
        trigger.x0 = std::fmin(trigger.x0, leaf.x0); trigger.z0 = std::fmin(trigger.z0, leaf.z0);
        trigger.x1 = std::fmax(trigger.x1, leaf.x1); trigger.z1 = std::fmax(trigger.z1, leaf.z1);
    }
    trigger.x0 -= kMargin; trigger.z0 -= kMargin; trigger.x1 += kMargin; trigger.z1 += kMargin;
    const float px = (float)probe->x, pz = (float)probe->z;
    const float bx = (float)body[0], bz = (float)body[2];
    bool hit = Inside(trigger, px, pz);
    if (!hit && Inside(trigger, bx, bz)) {
        // Pressed against the leaf, facing its wall: the wall runs along the
        // leaf's long axis (a leaf is thin across its wall; a zone can be
        // deeper than it is wide), the room is on the player's side of it.
        const bool alongZ = haveLeaf ? (leaf.z1 - leaf.z0) > (leaf.x1 - leaf.x0)
                                     : (original.z1 - original.z0) > (original.x1 - original.x0);
        const float centre = alongZ ? (trigger.x0 + trigger.x1) * 0.5f : (trigger.z0 + trigger.z1) * 0.5f;
        const float side = (alongZ ? bx : bz) - centre;       // which side of the wall the body is on
        const float facing = alongZ ? px - bx : pz - bz;      // the 600-unit probe's component across the wall
        hit = side * facing < 0 && std::fabs(facing) >= 150.0f;   // toward the wall, within ~75 degrees of its normal
    }
    static const bool trace = std::getenv("RE1_GAMEPLAY_TEST_FILE") != nullptr;
    if (hit && trace)
        dbg_printf("[modern-doors] widened zone slot entry=%p leaf=%d trigger=(%.0f,%.0f)-(%.0f,%.0f) probe=(%.0f,%.0f) body=(%.0f,%.0f)\n",
                   (const void*)entry, haveLeaf ? 1 : 0, trigger.x0, trigger.z0, trigger.x1, trigger.z1, px, pz, bx, bz);
    return hit;
}
