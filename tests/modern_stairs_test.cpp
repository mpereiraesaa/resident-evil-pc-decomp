// Port-only 32-bit regressions for ordinary door landings and seamless seams.
#include "../src/game/ModernStairs.cpp"
#include <cassert>
BioCardLayout g_BioCard={};
DWORD g_MainStateFlagBank[2]={};
PlayerEntity g_playerEntity={};
Entity* ENTITY=nullptr;
Entity g_EnemiesList[30]={};
WORD g_message_flags=0;
void* g_tempVar=nullptr;
unsigned char g_RoomActionTable[288]={};
void* g_RoomActionTail=nullptr;
int g_openMenuFlag=0,g_debugMenuOpen=0,g_pendingDoorRecord=0;
int g_ScreenAccessReady=1,g_ScreenAccessCountdown=0;
static bool configured=true,active=true,hasFloor=true,acceptDoor=true;
static int floorCalls=0,loads=0,cameraUpdates=0;
static float floorHeight=0;
static int cameraContinuations=0;
static bool preserveTextures=false;
void Room3D_PreserveStairTextures(bool on){preserveTextures=on;}
static const char* profilePath=nullptr;
static bool destinationAvailable=false;
static float wallX=1000000,wallZ=1000000,wallTop=-1000000,wallBottom=1000000;
bool ModernCamera_Active(){return active;}
bool ModernCamera_Cutscene(){return false;}
bool ModernCamera_Enabled(){return configured;}
void ModernCamera_Update(){++cameraUpdates;assert(g_roomId==3);assert(ModernStairs_TransitionActive());}
void ModernCamera_ContinueSharedModel(){++cameraContinuations;assert(ModernStairs_TransitionActive());}
unsigned char room_file_stage(){return g_stageId;}
unsigned int Room3D_MeshFingerprint(){assert(false && "Navigation must not instantiate room graphics");return 1;}
bool Room3D_AssetMeshFingerprint(unsigned int stage,unsigned int room,unsigned int variant,unsigned int* hash){
    if(stage==(unsigned int)room_file_stage()+1 && room==g_roomId && variant==((g_main_state_flags&MSF_CHAR_VARIANT)?1u:0u)){*hash=1;return true;}
    *hash=2;return destinationAvailable;
}
bool Room3D_FindWalkFloor(float,float,float,float* y){++floorCalls;*y=floorHeight;return hasFloor;}
bool Room3D_PrefetchRoom(unsigned int,unsigned int,unsigned int,int,const int*,int){return false;}
void Room3D_StagePrepareGpu(void){}
void EntityMesh_WarmRoom(unsigned int,unsigned int,unsigned int){}
bool RoomCluster_SwitchPlayer(unsigned int,unsigned int,unsigned int){return false;}
bool RoomCluster_ResolveMove(void){return false;}
bool RoomCluster_EntityInstalled(void){return false;}
bool RoomCluster_PlayerToOwnFrame(void){return false;}
void RoomCluster_PlayerFromOwnFrame(void){}
int cameraTurns=0;
void ModernCamera_MoveFrame(const StairFrame& f){if(f.Turned())++cameraTurns;}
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
extern "C" const char* ResolveAssetRoot(const char* p,char*,size_t){return profilePath?profilePath:p;}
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
    assert(preserveTextures);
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
static void LoadProfile(int version,const char* arrivals,bool destination=true){
    FILE* file=tmpfile();assert(file);
    fprintf(file,"RE1STAIRS %d\nmesh_fnv1a32 00000001\nramp 0 0 0 0 0 1000 600\nportal 4 0 0 200 450\ndestination 4 2 03 0 00000002\n%s",version,arrivals);
    fflush(file);
    char path[128];snprintf(path,sizeof(path),"/proc/self/fd/%d",fileno(file));
    profilePath=path;destinationAvailable=destination;s_roomKey=-1;g_stageId=0;g_roomId=6;
    Load();profilePath=nullptr;destinationAvailable=false;fclose(file);
}
int main(){
    static_assert(sizeof(void*)==4,"game regressions run as 32-bit");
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
    // Shoved into the wall by a grab: eased clear of it, never through it.
    g_PlayerDpadHeld=0;Player(9955,-3000,18846);
    for (int i=0;i<40;++i) {
        const int before=g_playerEntity.position.x;
        assert(ModernStairs_ResolveMove());
        assert(g_playerEntity.position.x<=before && before-g_playerEntity.position.x<=31);
    }
    assert(g_playerEntity.position.x<=10000-425 && g_playerEntity.position.x>=10000-450);
    // Steering along a rail the body merely brushes is left alone.
    g_PlayerDpadHeld=1;Player(9750,-3000,18846);
    assert(ModernStairs_ResolveMove());
    assert(g_playerEntity.position.x==9750);
    // The route is a smooth guide the actor follows continuously: a tread a
    // riser above or below it must not lift or drop the whole body (that
    // step read as the walk animation shaking against the guided camera).
    // A drawn surface within a few units of the guide still supports the
    // boots exactly; another floor or a missing mesh support never changes
    // the safe corridor.
    wallX=1000000;
    for (float tread: {-3150.0f,-2850.0f}) {
        floorHeight=tread;Player(9500,-3000,18846);
        g_playerEntity.scaMatrixData.localMatrix.t[0]=9600;
        assert(ModernStairs_ResolveMove());
        assert(g_playerEntity.position.y==-3000);
        assert(g_playerEntity.scaMatrixData.localMatrix.t[1]==-3000);
        assert((short)g_playerEntity.posY==-3000);
    }
    floorHeight=-3012;Player(9500,-3000,18846);
    g_playerEntity.scaMatrixData.localMatrix.t[0]=9600;
    assert(ModernStairs_ResolveMove());
    assert(g_playerEntity.position.y==-3012 && g_playerEntity.scaMatrixData.localMatrix.t[1]==-3012);
    assert((short)g_playerEntity.posY==-3012);
    for (bool available: {true,false}) {
        hasFloor=available;floorHeight=0;Player(9500,-3000,18846);
        g_playerEntity.scaMatrixData.localMatrix.t[0]=9600;
        assert(ModernStairs_ResolveMove() && g_playerEntity.position.y==-3000);
    }
    hasFloor=true;floorHeight=0;
    float cameraGuide=0;
    Player(9500,-2850,18846);
    assert(ModernStairs_CameraGuideHeight(&cameraGuide) && cameraGuide==-3000);
    Player(9500,0,18846);
    assert(!ModernStairs_CameraGuideHeight(&cameraGuide));
    assert(!ModernStairs_CameraGuideHeight(nullptr));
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
    Prepare();active=false;Player(3400,-2885,17000);floorCalls=0;
    ModernStairs_ApplyRoomArrival();assert(floorCalls==1);
    assert(g_playerEntity.scaMatrixData.localMatrix.t[1]==0 && g_playerEntity.position.y==0 && g_playerEntity.posY==0);
    assert(g_playerEntity.position.x==3400 && g_playerEntity.position.z==17000);
    Player(3400,-2885,17000);configured=false;ModernStairs_ApplyRoomArrival();assert(floorCalls==1);
    configured=true;hasFloor=false;ModernStairs_ApplyRoomArrival();assert(g_playerEntity.position.y==-2885);
    s_ramps.clear();hasFloor=true;ModernStairs_ApplyRoomArrival();assert(floorCalls==2);
    // The hall's perpendicular upper landing overlaps the wide central
    // stair band. It must not trigger the room load before the flight ends.
    s_ramps={{{17046,-4300,23130},{17046,-4300,24900},2800},
             {{17046,-4300,24900},{14850,-4300,24900},1650}};
    const Portal hallExit={4,{17046,-4300,23900},450};
    assert(PortalDistance(hallExit,{17046,-3870,22339})>450);
    assert(PortalDistance(hallExit,{17046,-4300,23200})>450);
    assert(std::fabs(PortalDistance(hallExit,{17046,-4300,23500})-400)<.01f);
    // A player walking beside the rail still crosses the same exit plane.
    assert(std::fabs(PortalDistance(hallExit,{18000,-4300,23500})-400)<.01f);
    active=true;Prepare();ModernStairs_Update();assert(loads==1 && cameraUpdates==1 && cameraContinuations==0);
    assert(!preserveTextures);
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
    // Version 4 requires a single unambiguous arrival per portal and both
    // mesh revisions. Old profile formats cannot silently accept a seam.
    LoadProfile(4,"seam 4 6800\n");assert(s_ramps.size()==1 && s_arrivals.size()==1 && s_arrivals[0].relative);
    for(int version:{1,2,3}){LoadProfile(version,"seam 4 6800\n");assert(s_ramps.empty());}
    // A destination turned half round: its coordinates are (x, z) minus ours.
    LoadProfile(4,"seam 4 6800 turned 19886 15188\n");
    assert(s_arrivals.size()==1 && s_arrivals[0].relative && s_arrivals[0].frame.Turned());
    assert(s_arrivals[0].frame.X(4700)==15186 && s_arrivals[0].frame.Z(3000)==12188 && s_arrivals[0].frame.y==6800);
    LoadProfile(4,"seam 4 6000 shifted 1650 7032\n");
    assert(!s_arrivals[0].frame.Turned() && s_arrivals[0].frame.X(4700)==6350 && s_arrivals[0].frame.Z(2448)==9480);
    for(const char* bad:{"seam 4 6800 turned\n","seam 4 6800 turned 1\n","seam 4 6800 mirrored 1 2\n","seam 4 6800 turned 1 2 3\n","seam 4 6800 turned 70000 2\n"}){
        LoadProfile(4,bad);assert(s_ramps.empty());
    }
    for(const char* bad:{"seam 4 nan\n","seam 4 65536\n","seam -1 1\n","seam 4 1 2\n","seam 4 1\nseam 4 2\n","seam 3 6800\n","seam 4 6800\narrival 4 10 0 10 0\n"}){
        LoadProfile(4,bad);assert(s_ramps.empty());
    }
    LoadProfile(4,"seam 4 6800\n",false);assert(s_ramps.empty());
    LoadProfile(3,"arrival 4 100 2500 300 3072\n");
    assert(s_ramps.size()==1 && !s_arrivals[0].relative && s_arrivals[0].position.y==2500);
    // Preserve the actual crossing lane, step height and settled tank heading
    // in both vertical directions, including mansion return stages.
    acceptDoor=true;
    for(int dy:{6800,-6800})for(int stage:{0,5}){
        Prepare();g_stageId=stage;s_roomKey=(stage<<16)|(6<<8);
        const int y=dy>0?-6484:316;
        s_ramps={{{0,(float)y,0},{0,(float)y,1000},600}};
        s_portals={{4,{0,(float)y,200},450}};
        s_arrivals={{4,{0,(float)dy,0},0,true}};
        s_previousPosition={150,(float)y,-100};Player(150,y,100);g_playerEntity.directionAngle=1056;
        const int before=loads,views=cameraContinuations;ModernStairs_Update();assert(loads==before+1 && cameraContinuations==views+1);
        assert(g_playerEntity.position.x==150 && g_playerEntity.position.z==100);
        assert(g_playerEntity.position.y==y+dy && (short)g_playerEntity.posY==y+dy);
        assert(g_playerEntity.scaMatrixData.localMatrix.t[1]==y+dy && g_playerEntity.directionAngle==1056);
    }
    // Directional portals: the destination owns the flight. A portal on a
    // sloped ramp with a relative seam is a plane crossed only towards the
    // destination (uphill for a higher one); approaching from the far side,
    // standing in it, or passing beside the flight never changes rooms.
    {
        Prepare();s_ramps={{{0,0,0},{0,-1000,1000},600}};
        s_portals={{4,{0,-100,100},450}};s_arrivals={{4,{0,6800,0},0,true}};
        OrientPortals();assert(s_portals[0].directional && s_portals[0].exit.z>0.99f && s_portals[0].lateral==600);
        int before=loads;
        s_previousPosition={0,-200,200};Player(0,-150,150);ModernStairs_Update();assert(loads==before); // walking down
        s_previousPosition={0,-600,600};Player(0,-650,650);ModernStairs_Update();assert(loads==before); // far beyond it
        s_previousPosition={0,0,50};Player(0,0,50);ModernStairs_Update();assert(loads==before);          // standing short of it
        s_previousPosition={700,-80,80};Player(700,-120,120);ModernStairs_Update();assert(loads==before); // beside the flight
        s_previousPosition={0,-90,90};Player(0,-120,120);ModernStairs_Update();assert(loads==before+1);   // stepping through
        assert(g_playerEntity.position.y==-120+6800 && s_cooldown==2 && s_afterSeam);
        // A lower destination exits downhill.
        Prepare();s_ramps={{{0,0,0},{0,-1000,1000},600}};
        s_portals={{4,{0,-100,100},450}};s_arrivals={{4,{0,-6800,0},0,true}};
        OrientPortals();assert(s_portals[0].directional && s_portals[0].exit.z<-0.99f);
        before=loads;
        s_previousPosition={0,-90,90};Player(0,-120,120);ModernStairs_Update();assert(loads==before);
        s_previousPosition={0,-120,120};Player(0,-90,90);ModernStairs_Update();assert(loads==before+1);
        // A flat landing or an absolute arrival without slope keeps the old trigger.
        Prepare();OrientPortals();assert(!s_portals[0].directional);
    }
    // An impossible translated Y never wraps a 16-bit entity or enters a door.
    Prepare();s_ramps={{{0,32000,0},{0,32000,1000},600}};s_portals={{4,{0,32000,200},450}};
    s_arrivals={{4,{0,6800,0},0,true}};s_previousPosition={0,32000,-100};Player(0,32000,100);
    const int before=loads;ModernStairs_Update();assert(loads==before && !s_hasPendingArrival);
    Prepare();active=false;ModernStairs_Update();assert(loads==before); // fixed camera: no stairs
    return 0;
}
