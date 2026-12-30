// Port-only 32-bit camera integration: a shared model changes its Y frame.
#include "../src/game/ModernCamera.cpp"
#include <cassert>
#include <initializer_list>
BioCardLayout g_BioCard={};
DWORD g_MainStateFlagBank[2]={};
PlayerEntity g_playerEntity={};
bool g_bAlternateControls=false;
bool g_bInvertCameraX=false;
WORD g_message_flags=0xffff; // Fixture for 0x00bebcc0.
static int fixedRestores=0;
static bool guideAvailable=false;
static float guideY=0;
static bool behindWall=false;
static bool floorAvailable=false;
static bool bodyWall=false;
bool ModernStairs_CameraGuideHeight(float* y){if(!guideAvailable)return false;*y=guideY;return true;}
bool ModernAim_Active(){return false;}
void ModernFxEffects_CloseUp(){}
bool ModernLayout_Shot(int,float*,float*,int){return false;}
bool PlayBot_RightStick(float*,float*){return false;}
bool Room3D_ScreenCloseUp(){return false;}
RDT* g_RdtPointer=nullptr;     // no authored shots: the cutscene camera stays out
Entity g_EnemiesList[30]={}; void* g_omodel_table[14]={};
namespace LipSync{const void* Speaker(){return nullptr;} bool LineRunning(){return false;}}
bool Room3D_MeshAvailable(){return true;}
float Room3D_Raycast(const float o[3],const float d[3],float limit,int){
    if(bodyWall && o[1]>-3500 && d[1]<-.05f && d[0]<-.7f)return limit*.5f;
    if(floorAvailable && d[1]>.99f && limit>2000)return 2000;
    if(behindWall && fabsf(d[0])>.00001f){
        float t=((float)g_playerEntity.position.x-1000-o[0])/d[0];
        if(t>1 && t<limit)return t;
    }
    return limit;
}
void Room_SetupCamera(){++fixedRestores;}
void set_scene_render_param(int){}
int MatrixToCamera(MATRIX*){return 0;}
void plat_debug_output(const char*){}
BOOL plat_is_debugger_present(){return FALSE;}
DWORD plat_env_get(const char*,char*,DWORD){return 0;}
int main(){
    static_assert(sizeof(void*)==4,"game regressions run as 32-bit");
    g_bModernCamera=true;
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
    // A character steps onto discrete treads while the camera follows the
    // continuous route height. Same XZ/guide means no vertical tread bob.
    g_main_state_flags=0;guideAvailable=true;guideY=-1500;
    g_playerEntity.position.y=-1400;ModernCamera_Update();
    assert(ModernCamera_GetView(from,to));
    for(int tread:{-1750,-1400,-1750}) {
        g_playerEntity.position.y=tread;ModernCamera_Update();
        float next[3],target[3];assert(ModernCamera_GetView(next,target));
        assert(fabsf(next[1]-from[1])<.01f && fabsf(target[1]-to[1])<.01f);
    }
    // Retain a clear side view while the desired behind-player boom crosses
    // a wall. Once that obstruction clears, return gradually after a stable
    // clear interval instead of oscillating between orbit search and follow.
    guideAvailable=false;behindWall=true;floorAvailable=true;g_playerEntity.directionAngle=0;
    g_PlayerDpadHeld=1;s_yaw=s_bodyYaw=kPi/2;s_bodyDistance=kDistance;s_bodyFit=true;
    for(int tick=0;tick<20;++tick){
        ModernCamera_Update();assert(s_bodyFit && fabsf(s_yaw-kPi/2)<.0001f);
    }
    behindWall=false;
    for(int tick=0;tick<16;++tick)ModernCamera_Update();
    assert(!s_bodyFit && s_yaw<kPi/2);
    // A stair tread can hide the torso from a roomy boom. While walking a
    // route, retain direction and shorten the view instead of reapplying a
    // cached side orbit. This also covers entry from a prior inspection fit.
    guideAvailable=true;guideY=-1500;bodyWall=true;
    s_yaw=0;s_bodyYaw=kPi/2;s_bodyFit=true;s_bodyDistance=kDistance;
    ModernCamera_Update();assert(fabsf(s_yaw)<.0001f);
}
