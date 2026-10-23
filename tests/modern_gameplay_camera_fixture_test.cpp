// 32-bit headless regression for the ROOM4070 fixed-view release crash.
// g++ -m32 -std=c++17 -O2 -ffunction-sections -fdata-sections -Isrc \
// tests/modern_gameplay_camera_fixture_test.cpp -Wl,--gc-sections -o /tmp/re1-camera-fixture
#include "../src/game/ModernGameplayTest.cpp"
#include <cassert>
int main() {
    // Actual ROOM4070 switch records have no transitions: two headers whose
    // camTo=9 is metadata, followed by the originalffff table terminator.
    CAM_SWITCH_ZONE zones[3] = {};
    zones[0].camTo=9; zones[0].camFrom=0;
    zones[1].camTo=9; zones[1].camFrom=1;
    zones[2].camFrom=-1; zones[2].camTo=-1;
    assert(FindFixtureCameraZone(zones,0)==zones);
    CAM_SWITCH_ZONE* group=FindFixtureCameraZone(zones,1);
    assert(group==zones+1);
    // check_camera_switch starts at group+1. It must see the sentinel, not
    // interpret the camera1 header (camTo9) as a movement transition.
    assert((group+1)->camFrom==-1);
    assert(FindFixtureCameraZone(zones,9)==nullptr);
    assert(FindFixtureCameraZone(nullptr,0)==nullptr);
    zones[1].camFrom=0; // a transition within group0, not a camera1 header
    assert(FindFixtureCameraZone(zones,1)==nullptr);
}
