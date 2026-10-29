// ModernDoors: in a modern room a door's trigger covers its drawn leaf.
// g++ -m32 -std=c++17 -O2 -ffunction-sections -fdata-sections -Isrc \
//   tests/modern_doors_test.cpp -Wl,--gc-sections -o build/test-modern-doors
#include "../src/game/ModernDoors.cpp"
#include <cassert>
#include <cstdio>

BOOL plat_is_debugger_present() { return TRUE; }
void plat_debug_output(const char*) {}
DWORD plat_env_get(const char*, char*, DWORD) { return 0; }

static bool s_modern = true;
bool ModernCamera_Active(void) { return s_modern; }

// Two drawn leaves: a west-wall door (x 1600..1700, z 16000..17800, floor
// storey) and a gallery door one storey up.
static float s_leaves[2][6] = {
    { 1600, -3300, 16000, 1700, 0, 17800 },
    { 1600, -10100, 16000, 1700, -6800, 17800 },
};
int Room3D_DoorFootprintCount(void) { return 2; }
bool Room3D_DoorFootprint(int index, float box[6]) {
    if (index < 0 || index >= 2) return false;
    for (int k = 0; k < 6; ++k) box[k] = s_leaves[index][k];
    return true;
}

// A 12-byte action entry pointing at a 25-byte door record whose zone is
// the original thin strip (x 1000..2950, z 16200..17600) and type 3.
static unsigned char s_record[32];
static unsigned char s_entry[12];
static void MakeDoor(unsigned short x, unsigned short z, unsigned short w, unsigned short d, unsigned char type) {
    std::memset(s_record, 0, sizeof s_record);
    std::memset(s_entry, 0, sizeof s_entry);
    unsigned short* zone = (unsigned short*)s_record;
    zone[0] = x; zone[1] = z; zone[2] = w; zone[3] = d;
    s_record[10] = type;
    s_entry[0] = 1;                       // door_try_enter
    s_entry[1] = 0x81;
    *(unsigned char**)(s_entry + 8) = s_record;
}
static bool Hit(int bodyX, int bodyY, int bodyZ, int probeDx, int probeDz) {
    const int body[3] = { bodyX, bodyY, bodyZ };
    VECTOR probe = {};
    probe.x = bodyX + probeDx; probe.z = bodyZ + probeDz;
    return ModernDoors_ZoneHit(s_entry, &probe, body);
}

int main() {
    MakeDoor(1000, 16200, 1950, 1400, 3);
    // Facing west into the leaf's upper edge: the original strip (z <= 17600,
    // 17900 with the margin) misses the probe at z 18050; the leaf (17800 + 300) takes it.
    assert(Hit(2300, 0, 18050, -600, 0));
    // Below the leaf, beyond zone and margin: no door.
    assert(!Hit(2300, 0, 15500, -600, 0));
    // Pressed against the leaf at an angle (probe lands outside the trigger's
    // x range along the wall), still facing the wall: enters.
    assert(Hit(2100, 0, 17700, -200, 566));
    // Walking along the wall (probe parallel to it) does not.
    assert(!Hit(2100, 0, 17700, 0, 600));
    // Against the wall (body radius 440 beyond the leaf) facing away: no door.
    assert(!Hit(2700, 0, 17000, 600, 0));
    // The upstairs leaf never widens a ground-floor zone: a probe at the
    // gallery's z range but outside the strip stays a miss when the body is
    // on the floor and the ground leaf is removed.
    s_leaves[0][0] = 90000; s_leaves[0][3] = 90001;   // ground leaf out of the way
    assert(!Hit(2300, 0, 18050, -600, 0));
    s_leaves[0][0] = 1600; s_leaves[0][3] = 1700;
    // Original stair records keep the original test.
    MakeDoor(1000, 16200, 1950, 1400, 22);
    assert(!Hit(2300, 0, 17900, -600, 0));
    MakeDoor(1000, 16200, 1950, 1400, 3);
    // Classic mode keeps the original test.
    s_modern = false;
    assert(!Hit(2300, 0, 17900, -600, 0));
    s_modern = true;
    // Not a door handler: untouched.
    s_entry[0] = 2;
    assert(!Hit(2300, 0, 17900, -600, 0));
    std::printf("modern_doors_test: ok\n");
    return 0;
}
