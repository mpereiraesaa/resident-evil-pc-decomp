// Headless 32-bit regression: the landing clears the head ray but hides the body.
// g++ -m32 -std=c++17 -O2 -ffunction-sections -fdata-sections -Isrc \
// tests/modern_camera_body_test.cpp -Wl,--gc-sections -o /tmp/camera_test
#include "../src/game/ModernCamera.cpp"
bool ModernAim_Active() { return false; }
#include <cassert>
PlayerEntity g_playerEntity = {};
bool g_bInvertCameraX = false;
static bool corridor = false;
bool ModernStairs_CameraGuideHeight(float*) { return false; }
float Room3D_Raycast(const float o[3], const float d[3], float limit, int which)
{
    assert(which == 1 || which == 0 || which == 3 || which == 4);   // no loose props in this fixture
    float hit = limit;
    const auto plane = [&](int axis, float coordinate, int boundedAxis, float lower, float upper) {
        if (fabsf(d[axis]) < 0.000001f) return;
        const float t = (coordinate-o[axis])/d[axis];
        const float p = o[boundedAxis]+d[boundedAxis]*t;
        if (t > 0.01f && t < hit && p >= lower && p <= upper) hit = t;
    };
    if (corridor) {
        plane(0, -1800, 1, -10000, 0);
        plane(0, 1800, 1, -10000, 0);
        plane(1, 0, 2, -100000, 100000);
    } else {
        plane(1, 0, 2, -100000, 0); // upper landing
        plane(2, 0, 1, 0, 3600); // retaining wall
        plane(1, 2700, 2, 0, 100000); // lower walkway
    }
    return hit;
}
int main()
{
    s_yaw = 0; s_pitch = kDefaultPitch;
    ApplyOrbitStick(.75f, .25f);
    const float ordinaryYaw = s_yaw, ordinaryPitch = s_pitch;
    g_bInvertCameraX = true;
    s_yaw = 0; s_pitch = kDefaultPitch;
    ApplyOrbitStick(.75f, .25f);
    assert(fabsf(s_yaw + ordinaryYaw) < .000001f);
    assert(fabsf(s_pitch - ordinaryPitch) < .000001f);
    g_bInvertCameraX = false;
    g_playerEntity.position.y = 2700;
    g_playerEntity.position.z = 534;
    const float behind[3] = {620, -287, -1849};
    const float head[3] = {0, 0, 534};
    float ray[3] = {behind[0]-head[0], behind[1], behind[2]-head[2]};
    const float length = sqrtf(ray[0]*ray[0]+ray[1]*ray[1]+ray[2]*ray[2]);
    for (int i=0;i<3;++i) ray[i]/=length;
    assert(Room3D_Raycast(head, ray, length, 1) == length);
    assert(!ShellBodyVisible(behind));
    float camera[3];
    assert(!BodyView(-kPi/2, kDefaultPitch, kDistance, camera));
    assert(BodyView(0, kDefaultPitch, kMinDistance, camera));
    assert(ShellBodyVisible(camera));
    // Aim blends remain continuous through a quick press/release/repress.
    s_aimBlend = 0;
    assert(ViewDistance() == kDistance && ViewFocal() == kFocal);
    UpdateAimFraming(true);
    const float entering = s_aimBlend;
    assert(entering > 0 && entering < 1);
    assert(ViewDistance() < kDistance && ViewDistance() > kAimDistance);
    UpdateAimFraming(false);
    assert(s_aimBlend > 0 && s_aimBlend < entering);
    UpdateAimFraming(true);
    assert(s_aimBlend > 0 && s_aimBlend < 1);
    for (int i=0;i<30;++i) UpdateAimFraming(true);
    assert(ViewDistance() == kAimDistance && ViewFocal() == kAimFocal);
    assert(ViewShoulder() == kAimShoulder && ViewEyeHeight() == kAimEyeHeight);
    assert(!BodyViewAtHeight(0,kDefaultPitch,ViewDistance(),ViewEyeHeight(),camera));
    assert(BodyView(0, kDefaultPitch, ViewDistance(), camera));
    assert(ShellBodyVisible(camera));
    for (int i=0;i<60;++i) UpdateAimFraming(false);
    assert(s_aimBlend == 0 && ViewDistance() == kDistance && ViewFocal() == kFocal);
    corridor = true;
    g_playerEntity.position.y = 0;
    g_playerEntity.position.z = 0;
    assert(BodyView(-kPi/2, kDefaultPitch, kDistance, camera));
    assert(ShellBodyVisible(camera));
    // The wider aim shoulder must still fit inside a narrow corridor.
    s_aimBlend = 1;
    assert(BodyView(-kPi/2, kDefaultPitch, ViewDistance(), camera));
    assert(fabsf(camera[0]) <= 1800-kWallMargin);
    assert(ShellBodyVisible(camera));
}
