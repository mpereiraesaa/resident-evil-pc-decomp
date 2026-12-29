// Stair trap scanner, navigation half: the engine's own ModernStairs code
// with small accessors for its parsed profile. Linked with stairs_trap_scan.cpp.
#include "../src/game/ModernStairs.cpp"

extern "C" void ScanStairsLoad(void) { Load(); }
extern "C" int ScanRampCount(void) { return (int)s_ramps.size(); }
extern "C" void ScanRamp(int i, float out[7])
{
    const Ramp& r = s_ramps[(size_t)i];
    out[0] = r.a.x; out[1] = r.a.y; out[2] = r.a.z;
    out[3] = r.b.x; out[4] = r.b.y; out[5] = r.b.z; out[6] = r.width;
}
extern "C" int ScanRampHeight(float x, float z, float oldY, float* y) { return Height(x, z, oldY, y) ? 1 : 0; }
extern "C" int ScanPortalCount(void) { return (int)s_portals.size(); }
extern "C" void ScanPortal(int i, float out[8])
{
    const Portal& p = s_portals[(size_t)i];
    out[0] = p.position.x; out[1] = p.position.y; out[2] = p.position.z; out[3] = p.radius;
    out[4] = p.exit.x; out[5] = p.exit.z; out[6] = p.lateral; out[7] = p.directional ? 1.0f : 0.0f;
}
