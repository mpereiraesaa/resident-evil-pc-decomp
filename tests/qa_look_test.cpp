// g++ -m32 -std=c++17 -O2 -ffunction-sections -fdata-sections -Isrc \
// tests/qa_look_test.cpp -Wl,--gc-sections -o build/qa_look_test
#include "../src/game/QaMode.cpp"
#include <cassert>
void plat_debug_output(const char*) {}
BOOL plat_is_debugger_present(void) { return FALSE; }
DWORD plat_env_get(const char*, char*, DWORD) { return 0; }
DWORD g_MainStateFlagBank[2] = {}; // 0x00be41c0, isolated test storage
int main()
{
    static_assert(sizeof(void*) == 4, "QA parser regression is 32-bit");
    // Manual fixed-view commands must survive the next QA update; an active
    // autopilot must still release an event's lock even with boot commands.
    unsetenv("RE1_GAMEPLAY_TEST_FILE");
    g_MainStateFlagBank[1] = 0xa55a55aau;
    g_main_state_flags = MSF_CAMERA_LOCK | MSF_INTENSITY_RAMP;
    ReleaseInitCameraLock(false);
    assert(g_main_state_flags == MSF_INTENSITY_RAMP);
    setenv("RE1_GAMEPLAY_TEST_FILE", "", 1);
    g_main_state_flags |= MSF_CAMERA_LOCK;
    ReleaseInitCameraLock(false);
    assert(g_main_state_flags == MSF_INTENSITY_RAMP);
    setenv("RE1_GAMEPLAY_TEST_FILE", "observation-commands.txt", 1);
    g_main_state_flags |= MSF_CAMERA_LOCK;
    ReleaseInitCameraLock(false);
    ReleaseInitCameraLock(false);
    assert(g_main_state_flags == (MSF_CAMERA_LOCK | MSF_INTENSITY_RAMP));
    ReleaseInitCameraLock(true);
    assert(g_main_state_flags == MSF_INTENSITY_RAMP);
    assert(g_MainStateFlagBank[1] == 0xa55a55aau);
    unsetenv("RE1_GAMEPLAY_TEST_FILE");
    Waypoint w = {};
    assert(ParseLook("look 100 200 300 -400 500 1500 -0.25 # below\n", w));
    assert(w.x == 100 && w.z == 200 && w.tx == 300 && w.ty == -400 &&
           w.tz == 500 && w.distance == 1500 && w.pitch == -0.25f);
    assert(ParseLook("  look -32768 32767 0 0 1 1 0\n", w));
    for (const char* line : {"wp 1 2", "look 1 2 3 4 5 6", "look 1 2 3 4 5 6 0 junk",
        "look 1 2 3 nan 5 6 0", "look 1 2 3 4 5 inf 0", "look 1 2 3 4 5 -1 0",
        "look 1 2 3 4 5 6 1.6", "look 32768 2 3 4 5 6 0"}) assert(!ParseLook(line, w));
    const char* path = "build/qa-look-plan.txt";
    FILE* file = std::fopen(path, "w"); assert(file);
    std::fputs("room 1 06\nwp 100 200\nvia 150 250\nlook 200 300 400 -500 600 2400 -0.2\n"
               "via 250 350\nlook 300 400 500 -600 700 1800 0\n"
               "room 1 05\nlook 400 500 600 -700 800 2400 0.1\n", file);
    std::fclose(file);
    setenv("RE1_QA_PLAN", path, 1);
    LoadPlan();
    assert(s_rooms.size() == 2);
    assert(s_rooms[0].points.size() == 2 && s_rooms[0].looks.size() == 3);
    assert(s_rooms[0].points[0].stop == 0 && s_rooms[0].points[1].stop == -1);
    assert(s_rooms[0].looks[0].stop == 0 && s_rooms[0].looks[1].stop == -1 &&
           s_rooms[0].looks[2].stop == 1);
    assert(s_rooms[1].points.empty() && s_rooms[1].looks[0].stop == 0);
    std::remove(path);
}
