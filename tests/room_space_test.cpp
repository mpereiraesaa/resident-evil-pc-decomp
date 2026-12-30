// Port-only 32-bit regression for RoomSpace.h: a room's collision, action
// zones and walk zones follow the walls that tools/room_space.py moved.
// g++ -m32 -std=c++17 -Isrc tests/room_space_test.cpp -o build/room-space-test
#include "../src/game/RoomSpace.h"
#include <cassert>
#include <cstdio>

using namespace RoomSpace;

// A corridor along z, free from x 2000 to 4200. Its walls moved 600 outward;
// the field is linear in between. Floor only inside it.
static const char* kPath = "build/room-space-test.space";
static void WriteCorridor(const char* tail) {
    FILE* f = fopen(kPath, "w");
    assert(f);
    fprintf(f, "RE1SPACE 1 0 0 200 32 21\n");
    for (int j = 0; j < 21; ++j) {
        for (int i = 0; i < 32; ++i) {
            const int x = i * 200;
            fprintf(f, "%d 0 ", x <= 2000 ? -600 : x >= 4200 ? 600 : (x - 3100) * 600 / 1100);
        }
        fprintf(f, "\n");
    }
    for (int j = 0; j < 21; ++j) {
        for (int i = 0; i < 32; ++i) fputc(i * 200 >= 2000 && i * 200 <= 4200 ? '1' : '0', f);
        fputc('\n', f);
    }
    fputs(tail, f);
    fclose(f);
}

static RDT_Boundary Wall(int x0, int z0, int x1, int z1, int shape = 1, int flags = 0x300) {
    RDT_Boundary b = {};
    b.xMin = (unsigned short)x0; b.zMin = (unsigned short)z0; b.xMax = (unsigned short)x1; b.zMax = (unsigned short)z1;
    b.type = (unsigned short)shape; b.flags = (unsigned short)flags;
    return b;
}

int main() {
    static_assert(sizeof(void*) == 4, "game regressions run as 32-bit");
    WriteCorridor("");
    Field field;
    assert(!field.Read("build/no-such-file.space") && !field.Loaded());
    float dx, dz;
    field.At(100, 100, &dx, &dz);
    assert(dx == 0 && dz == 0);                                  // no file: nothing moves
    assert(field.Read(kPath));
    field.At(2000, 1000, &dx, &dz); assert(dx == -600 && dz == 0);
    field.At(3100, 1000, &dx, &dz); assert(std::fabs(dx) < 1);
    field.At(-9000, 90000, &dx, &dz); assert(dx == -600);         // held at the rim

    // Both walls back away, less the room left for arms; their far sides and a
    // soft zone stay where they were.
    RDT_Boundary b[] = { Wall(200, 0, 2000, 4000), Wall(4200, 0, 6000, 4000), Wall(2000, 1000, 4200, 1400, 4) };
    assert(MoveBoundaries(field, b, b + 3) == 2);
    assert(b[0].xMax == 2000 - 440 && b[0].xMin == 200 && b[0].zMin == 0 && b[0].zMax == 4000);
    assert(b[1].xMin == 4200 + 440 && b[1].xMax == 6000);
    assert(b[2].xMin == 2000 && b[2].xMax == 4200);

    // A pillar against the wall moves whole.
    RDT_Boundary pillar = Wall(1800, 1800, 2200, 2200, 3);
    assert(MoveBoundaries(field, &pillar, &pillar + 1) == 1);
    assert(pillar.xMin == 1200 && pillar.xMax == 1600 && pillar.zMin == 1800 && pillar.zMax == 2200);

    // Boxes the tool placed win over the field, matched by the original's coordinates.
    WriteCorridor("box 200 0 2000 4000 200 0 1300 4000\n");
    assert(field.Read(kPath) && field.placed.size() == 1);
    b[0] = Wall(200, 0, 2000, 4000);
    b[1] = Wall(4200, 0, 6000, 4000);
    assert(MoveBoundaries(field, b, b + 2) == 2 && b[0].xMax == 1300 && b[1].xMin == 4640);

    // Triggers reach the moved wall and never shrink.
    const Box door = GrowZone(field, { 1900, 1000, 2300, 2000 });
    assert(door.x0 == 1300 && door.x1 == 2300 && door.z0 == 1000 && door.z1 == 2000);

    // Walk zones: outer edges grow, the edge two neighbours share stays equal.
    unsigned char table[2 + 24] = { 2, 0 };
    short* z = (short*)(table + 2);
    z[0] = 2000; z[1] = 0; z[2] = 3100; z[3] = 4000;
    z[6] = 3100; z[7] = 0; z[8] = 4200; z[9] = 4000;
    assert(GrowWalkZones(field, table) == 2);
    assert(z[0] == 1400 && z[2] == 3100 && z[6] == 3100 && z[8] == 4800);

    // Damaged files are refused whole.
    FILE* f = fopen(kPath, "w"); fputs("RE1SPACE 1 0 0 200 4 4\n1 2 3\n", f); fclose(f);
    assert(!field.Read(kPath) && !field.Loaded());
    remove(kPath);
    puts("room_space_test: PASS");
    return 0;
}
