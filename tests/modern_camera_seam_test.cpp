// Port-only 32-bit camera integration: a shared model changes its Y frame.
#include "../src/game/ModernCamera.cpp"
#include <cassert>
#include <initializer_list>
BioCardLayout g_BioCard={};
DWORD g_MainStateFlagBank[2]={};
PlayerEntity g_playerEntity={};
bool g_bAlternateControls=false;
WORD g_message_flags=0xffff; // Fixture for 0x00bebcc0.
static int fixedRestores=0;
bool ModernAim_Active(){return false;}
bool Room3D_MeshAvailable(){return true;}
float Room3D_Raycast(const float[3],const float[3],float limit,int){return limit;}
void Room_SetupCamera(){++fixedRestores;}
void set_scene_render_param(int){}
int MatrixToCamera(MATRIX*){return 0;}
void plat_debug_output(const char*){}
BOOL plat_is_debugger_present(){return FALSE;}
DWORD plat_env_get(const char*,char*,DWORD){return 0;}
int main(){
    static_assert(sizeof(void*)==4,"game regressions run as 32-bit");
    unsetenv("RE1_MODERN_CAMERA");g_bModernCamera=true;
    g_stageId=0;g_roomId=11;g_playerEntity.animationId=1;
    g_playerEntity.position.x=9801;g_playerEntity.position.y=-6494;g_playerEntity.position.z=13715;
    g_playerEntity.directionAngle=1056;
    s_wasActive=true;s_valid=true;s_lastStage=0;s_lastRoom=11;
    s_justEntered=false;s_bodyFit=false;s_yaw=2.8f;s_pitch=.5f;s_distance=kDistance;
    ModernCamera_Update();float from[3],to[3];assert(ModernCamera_GetView(from,to));
    for(int dy:{6800,-6800}){
        const float yaw=s_yaw,pitch=s_pitch;
        g_stageId+=1;g_roomId+=1;g_playerEntity.position.y+=dy;
        ModernCamera_ContinueSharedModel();ModernCamera_Update();
        float next[3],target[3];assert(ModernCamera_GetView(next,target));
        assert(fabsf(s_yaw-yaw)<.00001f && fabsf(s_pitch-pitch)<.00001f);
        for(int i=0;i<3;++i){
            assert(fabsf(next[i]-from[i]-(i==1?dy:0))<.01f);
            assert(fabsf(target[i]-to[i]-(i==1?dy:0))<.01f);
            from[i]=next[i];to[i]=target[i];
        }
    }
    // Ordinary entries retain their existing behind-player initialization.
    g_roomId+=1;ModernCamera_Update();
    assert(fabsf(s_pitch-kDefaultPitch)<.00001f);
    assert(fabsf(WrapAngle(s_yaw-PlayerHeading()))<.00001f);
    // The seam helper cannot activate the modern camera in classic mode.
    g_bModernCamera=false;s_wasActive=false;const int last=s_lastRoom;
    g_roomId+=1;ModernCamera_ContinueSharedModel();assert(!s_wasActive && s_lastRoom==last);
    assert(fixedRestores==0);
    // A destination story lock still owns its authored camera.
    g_bModernCamera=true;g_main_state_flags=MSF_CAMERA_LOCK;
    ModernCamera_ContinueSharedModel();ModernCamera_Update();
    assert(!ModernCamera_Active() && fixedRestores==1);
}
