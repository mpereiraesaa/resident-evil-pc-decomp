// Room spacer: moves the walls of a packed room outward by a field solved in
// tools/room_space.py and bakes its lighting again. Uses the engine's own
// packed-room reader, writer and baker (through tools/room3d_pack.cpp).
//
// g++ -m32 -std=c++17 -O2 -ffunction-sections -fdata-sections -Isrc \
//   tools/room3d_space.cpp -Wl,--gc-sections -o build/room3d-space -lpthread
//
// room3d-space dump  <in.r1m> <out.bin>
// room3d-space check <room.rdt> <field.space>
// room3d-space apply <in.r1m> <field.space> <out.r1m> [--workers N] [--straight <x0,z0,x1,z1,X0,Z0,X1,Z1>]...
//   --straight: a flat carpet, box to box, in place of the field that bends its edges
//   a field of "-" moves nothing: the room only gets its lighting baked again
#define main room3d_pack_main
#include "room3d_pack.cpp"
#undef main
#include "../src/game/RoomSpace.h"
#include <sstream>

namespace {
using RoomSpace::Field;

int Dump(const char* in, const char* out)
{
    RoomParse room;
    if (!ReadPackedRoom(in, &room)) { fprintf(stderr, "cannot read %s\n", in); return 1; }
    FILE* f = fopen(out, "wb");
    if (!f) return 1;
    const unsigned int count = (unsigned int)room.triangles.size(), materials = (unsigned int)room.materials.size(),
                       doors = (unsigned int)room.doorBoxes.size(), rig = (unsigned int)room.lightsRig.size();
    fwrite(&count, 4, 1, f); fwrite(&materials, 4, 1, f); fwrite(&doors, 4, 1, f); fwrite(&rig, 4, 1, f);
    for (const Triangle& t : room.triangles) {
        float p[9];
        for (int k = 0; k < 3; ++k) { p[k * 3] = t.v[k].x; p[k * 3 + 1] = t.v[k].y; p[k * 3 + 2] = t.v[k].z; }
        const int tail[3] = { (t.shell ? 1 : 0) | (t.walkSurface ? 2 : 0) | (t.projection >= 0 ? 4 : 0), (int)t.object, t.material };
        fwrite(p, 4, 9, f); fwrite(tail, 4, 3, f);
    }
    for (const Material& m : room.materials) fwrite(m.name, 1, sizeof(m.name), f);
    for (const DoorBox& b : room.doorBoxes) { fwrite(b.min, 4, 3, f); fwrite(b.max, 4, 3, f); }
    fwrite(room.lightsRig.data(), 1, rig, f);
    return fclose(f) == 0 ? 0 : 1;
}

// "light X Y Z ..." lines move with the walls and ceilings they hang on.
std::string MoveLights(const std::string& rig, const Field& field)
{
    std::istringstream in(rig);
    std::string line, out;
    while (std::getline(in, line)) {
        float x, y, z; int used = 0;
        if (sscanf(line.c_str(), "light %f %f %f%n", &x, &y, &z, &used) == 3) {
            float d[2];
            field.At(x, z, &d[0], &d[1]);
            char head[96];
            snprintf(head, sizeof(head), "light %.3f %.3f %.3f", x + d[0], y, z + d[1]);
            line = head + line.substr((size_t)used);
        }
        out += line + "\n";
    }
    return out;
}

struct Carpet { float from[4], to[4]; };   // x0 z0 x1 z1

// A carpet lies within 20 units of the floor at y 0 (rugs are drawn 12 above it).
bool Straighten(const std::vector<Carpet>& carpets, const Triangle& t, Vertex* moved)
{
    for (const Carpet& c : carpets) {
        bool inside = true;
        for (const Vertex& v : t.v)
            inside = inside && v.y <= -4 && v.y >= -20 && v.x >= c.from[0] - 1 && v.x <= c.from[2] + 1 && v.z >= c.from[1] - 1 && v.z <= c.from[3] + 1;
        if (!inside) continue;
        for (int k = 0; k < 3; ++k) {
            moved[k].x = c.to[0] + (t.v[k].x - c.from[0]) * (c.to[2] - c.to[0]) / (c.from[2] - c.from[0]);
            moved[k].z = c.to[1] + (t.v[k].z - c.from[1]) * (c.to[3] - c.to[1]) / (c.from[3] - c.from[1]);
        }
        return true;
    }
    return false;
}

int Apply(const char* in, const char* fieldPath, const char* out, unsigned int workers, const std::vector<Carpet>& carpets)
{
    RoomParse room;
    Field field;
    if (!ReadPackedRoom(in, &room)) { fprintf(stderr, "cannot read %s\n", in); return 1; }
    if (strcmp(fieldPath, "-") != 0 && !field.Read(fieldPath)) { fprintf(stderr, "cannot read %s\n", fieldPath); return 1; }
    for (Triangle& t : room.triangles) {
        Vertex flat[3] = { t.v[0], t.v[1], t.v[2] };
        const bool carpet = Straighten(carpets, t, flat);
        for (int k = 0; k < 3; ++k) {
            float d[2];
            field.At(t.v[k].x, t.v[k].z, &d[0], &d[1]);
            if (carpet) { t.v[k].x = flat[k].x; t.v[k].z = flat[k].z; }
            else { t.v[k].x += d[0]; t.v[k].z += d[1]; }
        }
    }
    for (DoorBox& b : room.doorBoxes) {
        float d[2];
        field.At(0.5f * (b.min[0] + b.max[0]), 0.5f * (b.min[2] + b.max[2]), &d[0], &d[1]);
        b.min[0] += d[0]; b.max[0] += d[0]; b.min[2] += d[1]; b.max[2] += d[1];
    }
    if (field.Loaded()) room.lightsRig = MoveLights(room.lightsRig, field);   // unmoved: keep the text as authored
    ModernLight::BakeResult result;
    bool baked = false;
    const bool wanted = room.bake != nullptr;
    room.bake.reset();
    ModernLight::Scene scene;
    if (wanted && room.lightsPresent && scene.parse(room.lightsRig)) {
        ModernLight::BakeInput input;
        input.frame = scene.frame;
        input.workers = workers;
        for (const Triangle& t : room.triangles) {
            const Material& m = room.materials[t.material];
            ModernLight::BakeTriangle item;
            item.material = (unsigned int)t.material;
            item.foliage = ModernLight::foliageKind(m.name);
            // the same casters as tools/room3d_pack.cpp
            item.caster = m.opacity >= 1 && !(strstr(m.name, "glass") || strstr(m.name, "glow") || strstr(m.name, ".lamp") || strncmp(m.name, "forest", 6) == 0 || strcmp(m.name, "soot.open") == 0 || strncmp(m.name, "water", 5) == 0 || m.surface[3] > 0);
            for (int k = 0; k < 3; ++k) item.p[k] = { t.v[k].x, t.v[k].y, t.v[k].z };
            item.shell = t.shell;
            input.triangles.push_back(item);
        }
        ModernLight::dropLampBodies(input);
        std::atomic<unsigned int> generation(1);
        baked = ModernLight::bakeLighting(input, generation, 1, result) && !result.failed;
    }
    if (wanted && !baked) { fprintf(stderr, "%s: lighting did not bake\n", in); return 1; }
    if (!WritePackedRoom(out, room, baked ? &result : NULL)) { fprintf(stderr, "cannot write %s\n", out); return 1; }
    RoomParse check;
    if (!ReadPackedRoom(out, &check) || check.triangles.size() != room.triangles.size()) { fprintf(stderr, "%s does not read back\n", out); return 1; }
    return 0;
}
// The room's collision before and after, and its walk zones, for room_space.py:
// "box x0 z0 x1 z1 X0 Z0 X1 Z1 type flags", "zone ...", then "cell x z".
int Check(const char* rdtPath, const char* fieldPath)
{
    std::ifstream in(rdtPath, std::ios::binary);
    std::vector<unsigned char> rdt((std::istreambuf_iterator<char>(in)), std::istreambuf_iterator<char>());
    Field field;
    if (rdt.size() < 0x94) { fprintf(stderr, "cannot read %s\n", rdtPath); return 1; }
    field.Read(fieldPath);   // no field: the room as it is
    unsigned int at = 0, zonesAt = 0;
    memcpy(&at, &rdt[0x4c], 4); memcpy(&zonesAt, &rdt[0x58], 4);
    if (at + 0x18 > rdt.size()) return 1;
    int counts[5], total = 0;
    memcpy(counts, &rdt[at + 4], 20);
    for (int i = 0; i < 4; ++i) total += counts[i];
    if (total < 0 || at + 0x18 + (size_t)total * sizeof(RDT_Boundary) > rdt.size()) return 1;
    std::vector<RDT_Boundary> old((size_t)total);
    if (total) memcpy(old.data(), &rdt[at + 0x18], (size_t)total * sizeof(RDT_Boundary));
    std::vector<RDT_Boundary> now = old;
    if (total) RoomSpace::MoveBoundaries(field, now.data(), now.data() + total);
    for (int i = 0; i < total; ++i)
        printf("box %u %u %u %u %u %u %u %u %u %u\n", old[i].xMin, old[i].zMin, old[i].xMax, old[i].zMax,
               now[i].xMin, now[i].zMin, now[i].xMax, now[i].zMax, old[i].type, old[i].flags);
    if (zonesAt && zonesAt + 2 + rdt[zonesAt] * 12u <= rdt.size()) {
        std::vector<unsigned char> table(rdt.begin() + zonesAt, rdt.begin() + zonesAt + 2 + rdt[zonesAt] * 12), was = table;
        RoomSpace::GrowWalkZones(field, table.data());
        for (int i = 0; i < table[0]; ++i) {
            const short *a = (const short*)&was[2 + i * 12], *b = (const short*)&table[2 + i * 12];
            printf("zone %d %d %d %d %d %d %d %d\n", a[0], a[1], a[2], a[3], b[0], b[1], b[2], b[3]);
        }
    }
    short cell[2];
    memcpy(cell, &rdt[at], 4);
    printf("cell %d %d\n", cell[0], cell[1]);
    return 0;
}
}  // namespace

int main(int argc, char** argv)
{
    s_packCompress = CompressTight;
    if (argc == 4 && !strcmp(argv[1], "dump")) return Dump(argv[2], argv[3]);
    if (argc == 4 && !strcmp(argv[1], "check")) return Check(argv[2], argv[3]);
    unsigned int workers = 1;
    std::vector<Carpet> carpets;
    bool understood = argc >= 5 && argc % 2 == 1 && !strcmp(argv[1], "apply");
    for (int i = 5; understood && i + 1 < argc; i += 2) {
        Carpet c;
        if (!strcmp(argv[i], "--workers")) workers = (unsigned int)std::max(1, atoi(argv[i + 1]));
        else if (!strcmp(argv[i], "--straight") && sscanf(argv[i + 1], "%f,%f,%f,%f,%f,%f,%f,%f", &c.from[0], &c.from[1], &c.from[2], &c.from[3],
                                                         &c.to[0], &c.to[1], &c.to[2], &c.to[3]) == 8 && c.from[0] < c.from[2] && c.from[1] < c.from[3]) carpets.push_back(c);
        else understood = false;
    }
    if (understood) return Apply(argv[2], argv[3], argv[4], workers, carpets);
    fprintf(stderr, "usage: room3d-space dump <in.r1m> <out.bin> | check <room.rdt> <field.space> | apply <in.r1m> <field.space> <out.r1m> [--workers N] [--straight BOXES]\n");
    return 2;
}
