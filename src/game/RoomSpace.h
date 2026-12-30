// Port addition: rooms given real-world proportions around a 1.75 m person.
//
// tools/room_space.py solves, per room, a smooth plan-view displacement that
// moves the walls of narrow rooms outward, and writes the moved mesh together
// with that field as `roomSRRV.space`. The functions here move everything the
// RDT places against those walls by the same field when the room loads: the
// collision faces, the action zones and the enemies' walk zones. What the RDT
// places inside the room (enemies, arrivals, scripted walks) stays put - the
// floor only grows. Without a .space file nothing changes.
//
// Header only and free of game state, so tools/room3d_space.cpp checks the
// shipped rooms with the code the game runs.
#pragma once
#include <algorithm>
#include <cmath>
#include <cstdio>
#include <cstdlib>
#include <cstring>
#include <string>
#include <vector>
#include "Types.h"

namespace RoomSpace {

// The drawn walls move this much farther than the faces the player stops at,
// so that elbows and hands stay on this side of them.
const float kArmRoom = 160.0f;

// A collision box the tool placed itself: from the original's coordinates.
struct Placed { unsigned short from[4], to[4]; };   // xMin, zMin, xMax, zMax

struct Field {
    float x = 0, z = 0, cell = 0;
    int nx = 0, nz = 0;
    std::vector<float> d;   // dx, dz per node, x first
    std::string floor;      // per node: '1' where the room has floor to stand on

    std::vector<Placed> placed;

    bool Loaded() const { return !d.empty(); }
    void Clear() { d.clear(); floor.clear(); placed.clear(); nx = nz = 0; }

    bool Read(const char* path) {
        Clear();
        FILE* f = fopen(path, "rb");
        if (!f) return false;
        std::string text;
        char block[4096];
        for (size_t n; (n = fread(block, 1, sizeof(block), f)) > 0 && text.size() < 16u * 1024u * 1024u; ) text.append(block, n);
        fclose(f);
        int version = 0, used = 0, columns = 0, rows = 0;
        float x0 = 0, z0 = 0, step = 0;
        if (sscanf(text.c_str(), "RE1SPACE %d %f %f %f %d %d%n", &version, &x0, &z0, &step, &columns, &rows, &used) != 6 ||
            version != 1 || !(step > 0) || columns < 2 || rows < 2 || columns > 1024 || rows > 1024) return false;
        std::vector<float> values;
        values.reserve((size_t)columns * rows * 2);
        const char* p = text.c_str() + used;
        for (size_t i = 0; i < (size_t)columns * rows * 2; ++i) {
            char* end = NULL;
            const long v = strtol(p, &end, 10);
            if (end == p || v < -4000 || v > 4000) return false;
            values.push_back((float)v);
            p = end;
        }
        std::string cells;
        for (; *p && cells.size() < (size_t)columns * rows; ++p) if (*p == '0' || *p == '1') cells += *p;
        if (cells.size() != (size_t)columns * rows) return false;
        floor.swap(cells);
        for (; (p = strstr(p, "box ")) != NULL; p += 4) {
            unsigned int v[8];
            if (sscanf(p, "box %u %u %u %u %u %u %u %u", v, v + 1, v + 2, v + 3, v + 4, v + 5, v + 6, v + 7) != 8) break;
            Placed b;
            for (int i = 0; i < 4; ++i) { b.from[i] = (unsigned short)v[i]; b.to[i] = (unsigned short)v[i + 4]; }
            placed.push_back(b);
        }
        x = x0; z = z0; cell = step; nx = columns; nz = rows;
        d.swap(values);
        return true;
    }

    bool Floor(float px, float pz) const {
        const int i = (int)std::floor((px - x) / cell + 0.5f), j = (int)std::floor((pz - z) / cell + 0.5f);
        return Loaded() && i >= 0 && j >= 0 && i < nx && j < nz && floor[(size_t)j * nx + i] == '1';
    }

    void At(float px, float pz, float* dx, float* dz) const {
        *dx = *dz = 0;
        if (!Loaded()) return;
        const float u = std::fmin(std::fmax((px - x) / cell, 0.0f), (float)(nx - 1) - 1e-3f);
        const float v = std::fmin(std::fmax((pz - z) / cell, 0.0f), (float)(nz - 1) - 1e-3f);
        const int i = (int)u, j = (int)v;
        const float a = u - i, b = v - j;
        const float* n = &d[((size_t)j * nx + i) * 2];
        const float* m = n + (size_t)nx * 2;
        *dx = (n[0] * (1 - a) + n[2] * a) * (1 - b) + (m[0] * (1 - a) + m[2] * a) * b;
        *dz = (n[1] * (1 - a) + n[3] * a) * (1 - b) + (m[1] * (1 - a) + m[3] * a) * b;
    }

    // The point of the original room that the field moved here. The field is
    // smooth and moves less than it spans, so a few steps settle.
    void Back(float px, float pz, float* ox, float* oz) const {
        *ox = px; *oz = pz;
        for (int i = 0; Loaded() && i < 8; ++i) {
            float dx, dz;
            At(*ox, *oz, &dx, &dz);
            *ox = px - dx; *oz = pz - dz;
        }
    }
};

inline float LeaveArmRoom(float moved) {
    const float size = std::fabs(moved) - kArmRoom;
    return size <= 0 ? 0 : (moved < 0 ? -size : size);
}

struct Box { float x0, z0, x1, z1; };
inline Box BoxOf(const RDT_Boundary& b) { return { (float)b.xMin, (float)b.zMin, (float)b.xMax, (float)b.zMax }; }

// A record that stops people: not a soft zone, not a floor/step zone.
inline bool Solid(const RDT_Boundary& b) {
    const int shape = b.type & 0xff;
    return (b.flags & 0x300) != 0 && (shape == 1 || shape == 3 || shape == 5);
}

// The faces of a box: 0 low x, 1 high x, 2 low z, 3 high z.
struct Face {
    bool walked = false;      // someone can stand in front of it
    float move = 0;           // along the face's axis
};

// How far a box's face moves: only the stretches people can reach count, and
// of those one of the least generous, so a face shared by a corridor and a
// hall does not open a hole behind the hall's wall.
inline Face FaceMove(const Field& field, const Box& box, int side, const std::vector<Box>& solids, const Box* self) {
    Face out;
    const bool alongZ = side < 2;
    const float at = side == 0 ? box.x0 : side == 1 ? box.x1 : side == 2 ? box.z0 : box.z1;
    const float lo = alongZ ? box.z0 : box.x0, hi = alongZ ? box.z1 : box.x1;
    const float away = (side & 1) ? 1.0f : -1.0f;          // the walked side of this face
    std::vector<float> moves;
    const int count = (int)std::fmin(256.0f, std::fmax(1.0f, std::ceil((hi - lo) / 200.0f)));
    for (int i = 0; i < count; ++i) {
        const float s = lo + (hi - lo) * (i + 0.5f) / count;
        const float front = at + away * 390.0f;            // the player's circle against the face
        const float px = alongZ ? front : s, pz = alongZ ? s : front;
        bool blocked = false;
        for (const Box& other : solids) {
            if (&other == self) continue;
            if (px > other.x0 - 200 && px < other.x1 + 200 && pz > other.z0 - 200 && pz < other.z1 + 200) { blocked = true; break; }
        }
        if (blocked || !field.Floor(px, pz)) continue;
        float dx, dz;
        field.At(alongZ ? at : s, alongZ ? s : at, &dx, &dz);
        float move = alongZ ? dx : dz;
        if (move * away < 0) move = LeaveArmRoom(move);    // the face backs away from the player
        moves.push_back(move);
    }
    if (!moves.empty()) {
        std::sort(moves.begin(), moves.end());
        if (away > 0) std::reverse(moves.begin(), moves.end());   // least floor first
        out.walked = true;
        out.move = moves[moves.size() / 4];
    }
    return out;
}

inline unsigned short Edge(float v) {
    return (unsigned short)(v < 0 ? 0 : v > 65535 ? 65535 : v + 0.5f);
}

// Collision: every solid record's reachable faces follow the walls.
inline int MoveBoundaries(const Field& field, RDT_Boundary* first, RDT_Boundary* last) {
    if (!field.Loaded() || first >= last) return 0;
    std::vector<Box> solids;
    std::vector<int> index((size_t)(last - first), -1);
    for (RDT_Boundary* b = first; b < last; ++b)
        if (Solid(*b)) { index[(size_t)(b - first)] = (int)solids.size(); solids.push_back(BoxOf(*b)); }
    int moved = 0;
    for (RDT_Boundary* b = first; b < last; ++b) {
        const int own = index[(size_t)(b - first)];
        if (own < 0) continue;
        const Box box = solids[(size_t)own];
        const Placed* placed = NULL;
        for (const Placed& p : field.placed)
            if (p.from[0] == b->xMin && p.from[1] == b->zMin && p.from[2] == b->xMax && p.from[3] == b->zMax) { placed = &p; break; }
        if (placed) {
            b->xMin = placed->to[0]; b->zMin = placed->to[1]; b->xMax = placed->to[2]; b->zMax = placed->to[3];
            ++moved;
            continue;
        }
        if ((b->type & 0xff) == 3) {                       // a pillar moves whole
            float dx, dz;
            field.At((box.x0 + box.x1) / 2, (box.z0 + box.z1) / 2, &dx, &dz);
            b->xMin = Edge(box.x0 + dx); b->xMax = Edge(box.x1 + dx);
            b->zMin = Edge(box.z0 + dz); b->zMax = Edge(box.z1 + dz);
            moved += dx != 0 || dz != 0;
            continue;
        }
        Face face[4];
        for (int side = 0; side < 4; ++side) face[side] = FaceMove(field, box, side, solids, &solids[(size_t)own]);
        // Positions are signed 16-bit: nobody may get past 32767.
        const float limit = 32767.0f - 420.0f;
        float edge[4] = { box.x0, box.x1, box.z0, box.z1 };
        for (int side = 0; side < 4; ++side) {
            if (!face[side].walked) continue;
            const float to = edge[side] + face[side].move;
            edge[side] = ((side == 0 || side == 2) && edge[side] <= limit) ? std::fmin(to, limit) : to;
        }
        if (edge[1] - edge[0] < 40) edge[0] = (edge[0] + edge[1]) / 2 - 20, edge[1] = edge[0] + 40;
        if (edge[3] - edge[2] < 40) edge[2] = (edge[2] + edge[3]) / 2 - 20, edge[3] = edge[2] + 40;
        const RDT_Boundary old = *b;
        b->xMin = Edge(edge[0]); b->xMax = Edge(edge[1]); b->zMin = Edge(edge[2]); b->zMax = Edge(edge[3]);
        moved += b->xMin != old.xMin || b->xMax != old.xMax || b->zMin != old.zMin || b->zMax != old.zMax;
    }
    return moved;
}

// A trigger grows to reach what moved away from it; it never shrinks.
inline Box GrowZone(const Field& field, const Box& box) {
    Box out = box;
    if (!field.Loaded()) return out;
    for (int i = 0; i <= 4; ++i) {
        const float x = box.x0 + (box.x1 - box.x0) * i / 4, z = box.z0 + (box.z1 - box.z0) * i / 4;
        float dx, dz;
        field.At(box.x0, z, &dx, &dz); out.x0 = std::fmin(out.x0, box.x0 + dx);
        field.At(box.x1, z, &dx, &dz); out.x1 = std::fmax(out.x1, box.x1 + dx);
        field.At(x, box.z0, &dx, &dz); out.z0 = std::fmin(out.z0, box.z0 + dz);
        field.At(x, box.z1, &dx, &dz); out.z1 = std::fmax(out.z1, box.z1 + dz);
    }
    out.x0 = std::fmax(out.x0, 0.0f); out.z0 = std::fmax(out.z0, 0.0f);
    return out;
}

// The enemies' walk zones {x0, z0, x1, z1, ...}, 12 bytes each: edges on the
// room's outside grow with it. An edge two zones share is how the original
// knows they are neighbours (equal coordinates), so those stay.
inline int GrowWalkZones(const Field& field, unsigned char* table) {
    if (!field.Loaded() || !table) return 0;
    const int count = table[0];
    std::vector<Box> zones;
    for (int i = 0; i < count; ++i) {
        const short* s = (const short*)(table + 2 + i * 12);
        zones.push_back({ (float)s[0], (float)s[1], (float)s[2], (float)s[3] });
    }
    int grown = 0;
    for (int i = 0; i < count; ++i) {
        const Box a = zones[(size_t)i];
        bool shared[4] = {};
        for (int k = 0; k < count; ++k) {
            if (k == i) continue;
            const Box& b = zones[(size_t)k];
            const bool inZ = a.z0 <= b.z1 && b.z0 <= a.z1, inX = a.x0 <= b.x1 && b.x0 <= a.x1;
            if (inZ && b.x1 == a.x0) shared[0] = true;
            if (inZ && b.x0 == a.x1) shared[1] = true;
            if (inX && b.z1 == a.z0) shared[2] = true;
            if (inX && b.z0 == a.z1) shared[3] = true;
        }
        const Box g = GrowZone(field, a);
        short* s = (short*)(table + 2 + i * 12);
        const float limit = 32767.0f;
        if (!shared[0]) s[0] = (short)std::ceil(g.x0);
        if (!shared[1]) s[2] = (short)std::fmin(g.x1, limit);
        if (!shared[2]) s[1] = (short)std::ceil(g.z0);
        if (!shared[3]) s[3] = (short)std::fmin(g.z1, limit);
        grown += s[0] != (short)a.x0 || s[1] != (short)a.z0 || s[2] != (short)a.x1 || s[3] != (short)a.z1;
    }
    return grown;
}

}  // namespace RoomSpace
