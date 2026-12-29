// Port-only 32-bit runtime/offline caster and cache-key consistency regression.
// Reuse the renderer test's real loader and isolated fake platform/backend.
#define main legacy_room_test_main
#include "room3d_render_test.cpp"
#undef main
#include <fstream>
#include <sstream>
#include <iostream>
#include <stdexcept>
#define Material OfflineBakeMaterial
#define main offline_baker_main
#include "../tools/bake_room_lighting.cpp"
#undef main
#undef Material

int main()
{
    legacy_room_test_main(); // Leaves the actual production-loaded glass fixture.
    const auto offline = load("tests/fixtures/room3d-glass/objects.obj",
                              "tests/fixtures/room3d-glass/objects.lights", "");
    ModernLight::BakeInput runtime; runtime.frame=offline.frame;
    assert(offline.triangles.size()==s_triangles.size());
    unsigned int opaque=0,transparent=0;
    for (const Triangle& tri:s_triangles) {
        const Material& material=s_materials[tri.material];
        ModernLight::BakeTriangle item;
        item.material=(unsigned int)tri.material;
        item.caster=material.opacity>=1 && !(strstr(material.name,"glass") ||
                    strstr(material.name,"glow") || material.surface[3]>0);
        for (int k=0;k<3;++k) item.p[k]={tri.v[k].x,tri.v[k].y,tri.v[k].z};
        runtime.triangles.push_back(item);
        item.caster ? ++opaque : ++transparent;
    }
    assert(opaque>0 && transparent>0);
    for (size_t i=0;i<runtime.triangles.size();++i) {
        assert(runtime.triangles[i].caster==offline.triangles[i].caster);
        assert(runtime.triangles[i].material==offline.triangles[i].material);
    }
    const auto a=ModernLight::bakeKey(runtime), b=ModernLight::bakeKey(offline);
    assert(a.a==b.a && a.b==b.b);
    auto changed=runtime; changed.triangles[0].caster=!changed.triangles[0].caster;
    const auto c=ModernLight::bakeKey(changed);
    assert(a.a!=c.a || a.b!=c.b);
    std::cout<<"Runtime/offline dissolve caster classification and bake keys agree\n";
}
