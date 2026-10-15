// Geometric contracts used by real mesh aiming (host build, no game assets).
#include "../src/game/ModernGameplayMath.h"
#include <cassert>
#include <cmath>
using namespace ModernGeometry;
int main() {
    assert(WeaponFireIndex(2)==0 && WeaponFireIndex(10)==8);
    assert(WeaponFireIndex(0x6f)==12 && WeaponFireIndex(0x70)==13);
    assert(WeaponFireIndex(0)==-1 && WeaponFireIndex(1)==-1);
    assert(WeaponFireIndex(11)==-1 && WeaponFireIndex(0xff)==-1);
    Vec3 a={10,-2,-2},b={10,2,-2},c={10,0,2};
    assert(std::fabs(Triangle({0,0,0},{1,0,0},a,b,c,100)-10)<0.001f);
    // Back side is hittable too; triangle winding must not grant invulnerability.
    assert(std::fabs(Triangle({20,0,0},{-1,0,0},a,b,c,100)-10)<0.001f);
    // Aiming beside a narrow limb is a miss, not the old broad cone hit.
    assert(Triangle({0,3,0},{1,0,0},a,b,c,100)==100);
    assert(Triangle({0,0,0},{0,1,0},a,b,c,100)==100);
    assert(Triangle({0,0,0},{1,0,0},a,b,c,5)==5);
    assert(Triangle({0,0,0},{-1,0,0},a,b,c,100)==100);
    // Transforming into a scaled body part must preserve world ray distance.
    assert(std::fabs(Triangle({0,0,0},{0.5f,0,0},a,b,c,100)-20)<0.001f);
    assert(Triangle({0,0,0},{1,0,0},a,a,a,100)==100);
    Vec3 n=Unit({3,4,0});assert(std::fabs(Length(n)-1)<0.00001f);
    assert(Length(Unit({0,0,0}))==0);
}
