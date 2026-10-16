// Port addition: geometry used by modern aiming and stair movement.
#pragma once
#include <cmath>
namespace ModernGeometry {
// Match the shipped 14-entry firing/flash tables, including bonus weapons.
inline int WeaponFireIndex(unsigned int weapon) {
    if (weapon>=2 && weapon<=10) return (int)weapon-2;
    if (weapon==0x6f || weapon==0x70) return (int)weapon-99;
    return -1;
}
struct Vec3 { float x, y, z; };
inline Vec3 operator+(Vec3 a, Vec3 b) { return {a.x+b.x,a.y+b.y,a.z+b.z}; }
inline Vec3 operator-(Vec3 a, Vec3 b) { return {a.x-b.x,a.y-b.y,a.z-b.z}; }
inline Vec3 operator*(Vec3 a, float s) { return {a.x*s,a.y*s,a.z*s}; }
inline float Dot(Vec3 a, Vec3 b) { return a.x*b.x+a.y*b.y+a.z*b.z; }
inline Vec3 Cross(Vec3 a, Vec3 b) { return {a.y*b.z-a.z*b.y,a.z*b.x-a.x*b.z,a.x*b.y-a.y*b.x}; }
inline float Length(Vec3 a) { return std::sqrt(Dot(a,a)); }
inline Vec3 Unit(Vec3 a) { float n=Length(a); return n>0.00001f ? a*(1.0f/n) : Vec3{0,0,0}; }
// Two-sided intersection. Direction need not be unit length: t remains in
// the original ray's parameterization when transformed into model space.
inline float Triangle(Vec3 origin, Vec3 direction, Vec3 a, Vec3 b, Vec3 c, float limit) {
    Vec3 e1=b-a, e2=c-a, h=Cross(direction,e2);
    float det=Dot(e1,h);
    if (std::fabs(det)<0.000001f) return limit;
    float inv=1.0f/det;
    Vec3 s=origin-a;
    float u=Dot(s,h)*inv;
    if (u<0.0f || u>1.0f) return limit;
    Vec3 q=Cross(s,e1);
    float v=Dot(direction,q)*inv;
    if (v<0.0f || u+v>1.0f) return limit;
    float t=Dot(e2,q)*inv;
    return t>=0.0f && t<limit ? t : limit;
}
}
