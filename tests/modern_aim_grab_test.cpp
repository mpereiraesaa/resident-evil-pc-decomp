// Regression: held aim must not rotate a paired grab or damage animation.
// g++ -m32 -std=c++17 -O2 -ffunction-sections -fdata-sections -Isrc \
// tests/modern_aim_grab_test.cpp -Wl,--gc-sections -o build/test-modern-aim-grab
#include "../src/game/ModernAim.cpp"
#include <cassert>
PlayerEntity g_playerEntity = {};
BioCardLayout g_BioCard = {};
bool ModernCamera_Active(void) { return true; }
bool ModernCamera_Cutscene(void) { return false; }
bool ModernCamera_GetView(float from[3], float to[3]) {
    from[0]=from[1]=from[2]=0;
    to[0]=-1000;to[1]=0;to[2]=0;
    return true;
}
int main() {
    g_playerEntity.equippedWeaponId=3;
    g_playerEntity.animationId=1;
    g_PlayerDpadHeld=0x100;
    assert(ModernAim_Active());
    ModernAim_PrepareInput();
    assert(g_playerEntity.directionAngle==2048);
    // Enemy/script states own the actor heading, even with aim held.
    for (int state=2;state<=8;++state) {
        g_playerEntity.animationId=state;
        g_playerEntity.directionAngle=384;
        g_PlayerDpadHeld=0x13f;g_PlayerDpadPressed=0x3f;
        s_shotgun.active=true;
        s_shotgun.stage=g_stageId;s_shotgun.room=g_roomId;
        g_playerEntity.action_behavior=0x14;
        g_playerEntity.animation_frame_id=7;
        assert(!ModernAim_Active());
        assert(!ModernAim_HasShotgunBlast(3));
        ModernAim_PrepareInput();
        assert(g_playerEntity.directionAngle==384);
        assert(g_PlayerDpadHeld==0x13f && g_PlayerDpadPressed==0x3f);
        assert(!s_shotgun.active);
    }
    // The grab flag also protects the transition into/out of the normal state.
    g_playerEntity.animationId=1;g_playerEntity.isBeingAttackedFlag=1;
    assert(!ModernAim_Active());
    ModernAim_PrepareInput();
    assert(g_playerEntity.directionAngle==384);
    g_playerEntity.isBeingAttackedFlag=0;
    assert(ModernAim_Active());
    ModernAim_PrepareInput();
    assert(g_playerEntity.directionAngle==2048);
    assert(g_PlayerDpadHeld==0x100 && g_PlayerDpadPressed==0);
    g_playerEntity.health=-1;
    assert(!ModernAim_Active());
    g_playerEntity.health=140;g_playerEntity.action_behavior=200;
    assert(!ModernAim_Active());
}
