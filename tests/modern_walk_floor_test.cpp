// Port-only 32-bit arrival-floor regression. Build with -ffunction-sections
// -fdata-sections -Wl,--gc-sections to isolate the mesh support query.
#include "../src/game/Room3D.cpp"
#include <cassert>
static Triangle Floor(float y, bool support=true) {
    Triangle t={};t.walkSurface=support;
    t.v[0].x=0;t.v[0].z=0;t.v[0].y=y;
    t.v[1].x=10000;t.v[1].z=0;t.v[1].y=y;
    t.v[2].x=10000;t.v[2].z=10000;t.v[2].y=y;
    return t;
}
int main() {
    static_assert(sizeof(void*)==4,"game regressions run as 32-bit");
    s_materials.resize(1);
    s_triangles={Floor(0),Floor(6800),Floor(-2800,false)};
    // Upper hall entry records are 2885 above its new gallery. Furniture
    // and the floor of the lower room are not landing candidates.
    float y=123;assert(FindWalkFloor(3400,2000,-2885,&y));assert(y==0);
    assert(FindWalkFloor(3400,2000,6700,&y));assert(y==6800);
    assert(!FindWalkFloor(-100,2000,-2885,&y));
    assert(!FindWalkFloor(3400,2000,-9000,&y));
    Triangle ceiling=Floor(-2885);std::swap(ceiling.v[1],ceiling.v[2]);
    s_triangles.push_back(ceiling);
    assert(FindWalkFloor(3400,2000,-2885,&y));assert(y==0);
    Triangle ramp=Floor(0);ramp.v[1].y=-1000;ramp.v[2].y=-1000;
    s_triangles={ramp};assert(FindWalkFloor(5000,2000,-400,&y));assert(fabsf(y+500)<.01f);
    return 0;
}
