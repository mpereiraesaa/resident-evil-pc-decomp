// Port-only QA capture consumption regression; actual state machine helpers.
#include "../src/game/QaMode.cpp"
#include <cassert>
void plat_debug_output(const char*) {}
BOOL plat_is_debugger_present(void) { return FALSE; }
DWORD plat_env_get(const char*, char*, DWORD) { return 0; }
DWORD g_MainStateFlagBank[2] = {}; // 0x00be41c0, isolated test storage
PlayerEntity g_playerEntity = {}; // 0x00be62e4, isolated test storage
bool g_bModernCamera = true;
char g_testShotName[64] = {};
int viewChanges = 0;
void ModernCamera_SetQaView(bool,float) { ++viewChanges; }
void ModernCamera_SetQaLook(bool,float,float,float,float,float) {}
int main()
{
    static_assert(sizeof(void*) == 4, "Game is 32-bit");
    Room room = {}; room.stage=5; room.room=1;
    room.points.push_back({0,0,0}); room.points.push_back({0,1500,1});
    room.looks=room.points;
    s_rooms.push_back(room); s_order={0,1}; s_phase=kShooting; s_pass=1;
    // The last orbit shot formerly called NextView immediately, entering
    // kWalking and allowing player input to rotate toward the next stop.
    for (int pass : {0,1,2}) {
        s_pass=pass; s_view=pass==2?0:3; s_step=0; s_phase=kShooting;
        s_shotPending=true; s_shotEndsStop=pass==0;
        std::strcpy(g_testShotName,"pending.ppm"); viewChanges=0;
        for (int deferred=0; deferred<10; ++deferred) {
            assert(FinishPendingShot());
            assert(s_phase==kShooting && s_step==0 && viewChanges==0);
        }
        g_testShotName[0]='\0'; // actual backend acknowledgement
        assert(FinishPendingShot());
        assert(!s_shotPending && s_phase==kWalking && s_step==1);
        assert(!FinishPendingShot()); // never advance twice
    }
    // An intermediate orbit retains the same route stop after consumption.
    s_pass=1; s_view=0; s_step=0; s_phase=kShooting;
    s_shotPending=true; s_shotEndsStop=false; g_testShotName[0]='\0';
    assert(FinishPendingShot()); assert(s_step==0 && s_view==1 && s_phase==kShooting);
}
