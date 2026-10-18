// Port-only 32-bit regressions for ordinary door landings and seamless seams.
#include "../src/game/ModernStairs.cpp"
#include <cassert>
BioCardLayout g_BioCard={};
DWORD g_MainStateFlagBank[2]={};
PlayerEntity g_playerEntity={};
Entity* ENTITY=nullptr;
void* g_tempVar=nullptr;
unsigned char g_RoomActionTable[288]={};
void* g_RoomActionTail=nullptr;
int g_openMenuFlag=0,g_debugMenuOpen=0,g_pendingDoorRecord=0;
int g_ScreenAccessReady=1,g_ScreenAccessCountdown=0;
static bool configured=true,active=true,hasFloor=true,acceptDoor=true;
static int floorCalls=0,loads=0,cameraUpdates=0;
static float wallX=1000000,wallZ=1000000,wallTop=-1000000,wallBottom=1000000;
bool ModernCamera_Active(){return active;}
bool ModernCamera_Enabled(){return configured;}
void ModernCamera_Update(){++cameraUpdates;assert(g_roomId==3);assert(ModernStairs_TransitionActive());}
unsigned char room_file_stage(){return g_stageId;}
unsigned int Room3D_MeshFingerprint(){return 1;}
bool Room3D_AssetMeshFingerprint(unsigned int,unsigned int,unsigned int,unsigned int*){return false;}
bool Room3D_FindWalkFloor(float,float,float,float* y){++floorCalls;*y=0;return hasFloor;}
float Room3D_Raycast(const float o[3],const float d[3],float limit,int which){
    assert(which==1);
    float best=limit;
    for(int axis: {0,2}) {
        if(std::fabs(d[axis])<0.00001f) continue;
        float t=((axis==0?wallX:wallZ)-o[axis])/d[axis];
        float y=o[1]+d[1]*t;
        if(t>1 && t<best && y>=wallTop && y<=wallBottom) best=t;
    }
    return best;
}
extern "C" const char* ResolveAssetRoot(const char* p,char*,size_t){return p;}
const char* plat_normalize_path(const char* p,char*,size_t){return p;}
void plat_debug_output(const char*){}
BOOL plat_is_debugger_present(){return FALSE;}
DWORD plat_env_get(const char*,char*,DWORD){return 0;}
int door_try_enter(unsigned char* entry){
    const unsigned char* record=*(unsigned char**)(entry+8);
    assert(record==s_transitionRecord);
    if(acceptDoor) assert(ModernStairs_BeginTransition(record));
    // Simulate a lock prompt with an old same-address pending record.
    g_pendingDoorRecord=(int)record;g_openMenuFlag=1;
    return 0;
}
void room_transition_load(){
    ++loads;assert(g_openMenuFlag==0);
    assert(ModernStairs_TransitionActive()); // nested async yields must hold presentation
    g_ScreenAccessReady=0;g_ScreenAccessCountdown=4; // fixed-camera cut_set
    assert(ModernStairs_SkipTransitionAnimation((unsigned char*)g_pendingDoorRecord));
    ModernStairs_ApplyArrival();g_stageId=1;g_roomId=3;
}
static void Player(int x,int y,int z){
    g_playerEntity.scaMatrixData.localMatrix.t[0]=x;
    g_playerEntity.scaMatrixData.localMatrix.t[1]=y;
    g_playerEntity.scaMatrixData.localMatrix.t[2]=z;
    g_playerEntity.position.x=(short)x;g_playerEntity.position.y=(short)y;g_playerEntity.position.z=(short)z;
    g_playerEntity.posY=(unsigned short)(short)y;
}
static void Prepare(){
    g_stageId=0;g_roomId=6;s_roomKey=6<<8;
    s_ramps={{{0,0,0},{0,0,1000},600}};
    s_portals={{4,{0,0,200},450}};
    s_arrivals={{4,{100,2500,300},3072}};
    s_previousValid=true;s_previousPosition={0,0,-100};s_cooldown=0;
    g_openMenuFlag=0;g_PlayerDpadHeld=1;Player(0,0,100);
    assert(!ModernStairs_TransitionActive());
    static unsigned char record[24]={};record[10]=22;
    unsigned char* entry=g_RoomActionTable+4*12;entry[0]=1;entry[1]=1;
    *(unsigned char**)(entry+8)=record;g_RoomActionTail=entry;
}
int main(){
    static_assert(sizeof(void*)==4,"game regressions run as 32-bit");
    unsetenv("RE1_WALKABLE_STAIRS");
    // A full-width route retains the original body's wall clearance. A
    // diagonal approach still slides along the wall, rather than sticking.
    wallX=10000;
    Vec3 stopped=ShellMove({9500,-3000,18846},{9600,-3000,18846});
    assert(stopped.x>9550 && stopped.x<=9560);
    Vec3 slide=ShellMove({9500,-3000,18846},{9600,-3000,18946});
    assert(slide.x<=9560 && std::fabs(slide.z-18946)<0.01f);
    Vec3 parallel=ShellMove(slide,{slide.x,-3000,19046});
    assert(std::fabs(parallel.z-19046)<0.01f);
    wallZ=20000;
    Vec3 corner=ShellMove({9500,-3000,19500},{9600,-3000,19600});
    assert(corner.x<=9560 && corner.z<=19560);
    // The body probes clear low stair risers, while an obstruction at head
    // height still blocks movement even when the lower probes pass under it.
    wallZ=1000000;wallTop=-3400;
    assert(std::fabs(ShellMove({9500,-3000,18846},{9600,-3000,18846}).x-9600)<0.01f);
    wallTop=-5750;wallBottom=-5650;
    assert(ShellMove({9500,-3000,18846},{9600,-3000,18846}).x<=9560);
    wallX=1000000;wallTop=-1000000;wallBottom=1000000;
    // The integration path applies the clipped position to all player fields.
    Prepare();ENTITY=(Entity*)&g_playerEntity;
    s_ramps={{{2800,-3000,18846},{10850,-3000,18846},1386}};
    Player(9500,-3000,18846);g_playerEntity.scaMatrixData.localMatrix.t[0]=9600;
    wallX=10000;
    assert(ModernStairs_ResolveMove());
    assert(g_playerEntity.position.x<=9560 && g_playerEntity.position.y==-3000);
    assert(g_playerEntity.scaMatrixData.localMatrix.t[0]==g_playerEntity.position.x);
    assert((short)g_playerEntity.posY==-3000);
    // A face at tread height is not a body wall. A face farther above the
    // supported floor remains an obstruction, even on the same ramp.
    s_ramps={{{0,-600,18846},{1000,-600,18846},1386}};
    wallX=500;wallTop=-750;wallBottom=0;
    const float along[3]={1,0,0},low[3]={0,-700,18846},high[3]={0,-1200,18846};
    assert(ShellRay(low,along,1000,-600)==1000);
    wallTop=-2000;
    assert(ShellRay(high,along,1000,-600)==500);
    wallTop=-1000000;wallBottom=1000000;
    wallX=1000000;
    active=false;Player(9500,-3000,18846);g_playerEntity.scaMatrixData.localMatrix.t[0]=9600;
    assert(!ModernStairs_ResolveMove() && g_playerEntity.position.x==9500);
    active=true;setenv("RE1_WALKABLE_STAIRS","0",1);
    assert(!ModernStairs_ResolveMove() && g_playerEntity.position.x==9500);
    unsetenv("RE1_WALKABLE_STAIRS");
    Prepare();active=false;Player(3400,-2885,17000);
    ModernStairs_ApplyRoomArrival();assert(floorCalls==1);
    assert(g_playerEntity.scaMatrixData.localMatrix.t[1]==0 && g_playerEntity.position.y==0 && g_playerEntity.posY==0);
    assert(g_playerEntity.position.x==3400 && g_playerEntity.position.z==17000);
    Player(3400,-2885,17000);configured=false;ModernStairs_ApplyRoomArrival();assert(floorCalls==1);
    configured=true;setenv("RE1_WALKABLE_STAIRS","0",1);ModernStairs_ApplyRoomArrival();assert(floorCalls==1);
    unsetenv("RE1_WALKABLE_STAIRS");hasFloor=false;ModernStairs_ApplyRoomArrival();assert(g_playerEntity.position.y==-2885);
    s_ramps.clear();hasFloor=true;ModernStairs_ApplyRoomArrival();assert(floorCalls==2);
    active=true;Prepare();ModernStairs_Update();assert(loads==1 && cameraUpdates==1);
    assert(g_openMenuFlag==0 && !s_hasPendingArrival && s_transitionRecord==nullptr);
    assert(!ModernStairs_TransitionActive());
    assert(g_ScreenAccessReady==1 && g_ScreenAccessCountdown==0);
    // An already-masked incoming frame keeps its own gate, rather than
    // forcing presentation on and discarding a separate effect.
    Prepare();g_ScreenAccessReady=0;g_ScreenAccessCountdown=2;
    ModernStairs_Update();assert(loads==2 && !ModernStairs_TransitionActive());
    assert(g_ScreenAccessReady==0 && g_ScreenAccessCountdown==2);
    assert(g_playerEntity.position.y==2500 && g_playerEntity.posY==2500 && g_playerEntity.directionAngle==3072);
    assert(ENTITY==(Entity*)&g_playerEntity && g_main_state_flags==0);
    Prepare();acceptDoor=false;ModernStairs_Update();assert(loads==2);
    assert(!s_hasPendingArrival && s_transitionRecord==nullptr); // rejected/locked door
    Prepare();setenv("RE1_WALKABLE_STAIRS","0",1);ModernStairs_Update();assert(loads==2);
    return 0;
}
