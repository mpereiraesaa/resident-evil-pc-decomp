// Port addition. Stair navigation is a separate sidecar to the visual OBJ;
// it does not alter RDT collision, room scripts, saves or enemy navigation.
#include "../Globals.h"
#include "../DebugPrint.h"
#include "../platform/platform.h"
#include "../system/AssetPath.h"
#include "ModernStairs.h"
#include "dc/ArrangeStages.h"
#include "ModernGameplayMath.h"
#include "StairRoute.h"
#include "StairFrame.h"
#include "RoomCluster.h"
#include <cstdio>
#include <cstdlib>
#include <cstring>
#include <cstdint>
#include <chrono>
#include <vector>
extern bool ModernCamera_Active(void);
extern bool ModernCamera_Cutscene(void);
extern bool ModernCamera_Enabled(void);
extern void ModernCamera_Update(void);
extern void ModernCamera_MoveFrame(const StairFrame&);
extern void ModernCamera_ContinueSharedModel(void);
extern bool Room3D_AssetMeshFingerprint(unsigned int, unsigned int, unsigned int, unsigned int*);
extern bool Room3D_PrefetchRoom(unsigned int, unsigned int, unsigned int, int, const int*, int);
extern void EntityMesh_WarmRoom(unsigned int, unsigned int, unsigned int); // Port-only: refine the room's enemy models off the seam.
extern bool RoomCluster_SwitchPlayer(unsigned int, unsigned int, unsigned int); // Port-only: the room runs beside this one.
extern void Room3D_StagePrepareGpu(void);
extern bool Room3D_FindWalkFloor(float, float, float, float*); // Port-only mesh support.
extern void Room3D_PreserveStairTextures(bool);
extern float Room3D_Raycast(const float[3], const float[3], float, int);
extern int door_try_enter(unsigned char* entry);
namespace {
using namespace ModernGeometry;
using StairRoute::Ramp;
// A portal with an exit direction is a plane across its flight: the room is
// left when the player steps through it that way, never when approaching
// from the other side. Without one (no arrival, or no sloped ramp near it)
// the old spherical trigger applies.
struct Portal { int slot; Vec3 position; float radius; Vec3 exit={0,0,0}; float lateral=0; bool directional=false; };
struct Destination { int slot; unsigned int stage,room,variant,fingerprint; int camera; int arrivals[32]; int arrivalCount; bool warmed; };
struct Arrival { int slot; Vec3 position; int heading; bool relative; StairFrame frame; };
// Port-only runtime state; reset on room/character changes, never serialized.
std::vector<Ramp> s_ramps;
StairRoute::Graph s_graph;   // how the ramps join: the way enemies take
std::vector<Portal> s_portals;
std::vector<Arrival> s_arrivals;
std::vector<Destination> s_destinations; // linked rooms to prefetch while the player climbs
int s_prefetchTick=0;
Arrival s_pendingArrival={};
bool s_hasPendingArrival=false;
int s_roomKey=-1;
int s_cooldown=0;
bool s_entering=false;
const unsigned char* s_transitionRecord=NULL;
bool s_transitionAccepted=false;
bool s_afterSeam=false; // the next room profile loads right after a walked seam
Vec3 s_previousPosition={0,0,0};
bool s_previousValid=false;
int s_scriptFloorShift=0; // the room's floor against the height its script was written for
bool Enabled() { return ModernCamera_Active() && !ModernCamera_Cutscene(); }
bool ReadSeam(const char* line,Arrival* a) {
    int x=0,z=0;char word[9]="",extra;
    const int fields=sscanf(line,"seam %d %f %8s %d %d %c",&a->slot,&a->position.y,word,&x,&z,&extra);
    if (fields==5 && (!strcmp(word,"turned") || !strcmp(word,"shifted")) && std::abs(x)<=65535 && std::abs(z)<=65535) {
        a->frame.sign=word[0]=='t'?-1:1;a->frame.x=x;a->frame.z=z;
    } else if (fields!=2) return false;
    if (!std::isfinite(a->position.y) || std::fabs(a->position.y)>65535) return false;
    a->frame.y=(int)std::lround(a->position.y);
    return true;
}
// Port-only. The destination owns the flight: a room's portals sit at both
// ends of its stairs and fire only when crossed towards the destination,
// which the arrival's vertical offset names (a higher destination exits
// uphill). The nearest sloped ramp gives the flight's direction there.
void OrientPortals() {
    for (Portal& p:s_portals) {
        p.directional=false;
        bool hasOffset=false;float offset=0;
        for (const Arrival& a:s_arrivals) if (a.slot==p.slot) {
            offset=a.relative?a.position.y:a.position.y-p.position.y;hasOffset=true;break;
        }
        if (!hasOffset || std::fabs(offset)<1) continue;
        const Ramp* nearest=NULL;float best=1e9f;
        for (const Ramp& r:s_ramps) {
            if (std::fabs(r.b.y-r.a.y)<1) continue;
            Vec3 along={r.b.x-r.a.x,0,r.b.z-r.a.z};const float length=Length(along);
            Vec3 axis=along*(1/length);
            Vec3 d={p.position.x-r.a.x,0,p.position.z-r.a.z};
            const float t=std::fmax(0.0f,std::fmin(length,Dot(d,axis)));
            const float y=r.a.y+(r.b.y-r.a.y)*(t/length);
            Vec3 q={r.a.x+axis.x*t,0,r.a.z+axis.z*t};
            const float distance=Length(Vec3{p.position.x-q.x,0,p.position.z-q.z})+std::fabs(p.position.y-y);
            if (distance<best) {best=distance;nearest=&r;}
        }
        if (!nearest || best>2000) continue;
        Vec3 along={nearest->b.x-nearest->a.x,0,nearest->b.z-nearest->a.z};
        Vec3 uphill=along*(1/Length(along));
        if (nearest->b.y>nearest->a.y) uphill=uphill*-1.0f; // -Y is up
        p.exit=offset>0?uphill:uphill*-1.0f;
        p.lateral=std::fmax(nearest->width,p.radius);
        p.directional=true;
    }
}
void Load() {
    // While an enemy of the other room updates, that room's ids are installed;
    // the profile stays the player's.
    if (RoomCluster_EntityInstalled()) return;
    int stage=(int)room_file_stage();
    int variant=(g_main_state_flags&MSF_CHAR_VARIANT)?1:0;
    int key=(g_stageId<<16)|(g_roomId<<8)|variant;
    if (key==s_roomKey) return;
    s_graph=StairRoute::Graph();
    s_roomKey=key;s_scriptFloorShift=0;s_ramps.clear();s_portals.clear();s_arrivals.clear();s_destinations.clear();s_prefetchTick=0;s_previousValid=false;
    // A door entry settles for a second before a crossing can trigger. After
    // a walked seam the player stands on the home side of the destination's
    // matching portal and may turn straight back; that must cross again.
    s_cooldown=s_afterSeam?2:30;s_afterSeam=false;
    char relative[128],resolved[520],normalized[520];
    snprintf(relative,sizeof(relative),GAME_DATA_ROOT "Stage%X/room%X%02X%d.stairs",stage+1,stage+1,g_roomId,variant);
    const char* path=ResolveAssetRoot(relative,resolved,sizeof(resolved));
    path=plat_normalize_path(path,normalized,sizeof(normalized));
    FILE* f=fopen(path,"r");if (!f) return;
    char line[512];
    std::vector<Destination> destinations;
    unsigned int version=0,fingerprint=0;bool hasFingerprint=false,overflow=false,invalidSeam=false;
    if (!fgets(line,sizeof(line),f) || sscanf(line,"RE1STAIRS %u",&version)!=1 ||
        (version!=1 && version!=2 && version!=3 && version!=4)) {fclose(f);return;}
    while (fgets(line,sizeof(line),f)) {
        Ramp r;Portal p;Arrival a;Destination d;
        if (sscanf(line,"mesh_fnv1a32 %x",&fingerprint)==1) {
            hasFingerprint=true;
        } else if (sscanf(line,"destination %d %u %x %u %x",&d.slot,&d.stage,&d.room,&d.variant,&d.fingerprint)==5) {
            if (destinations.size()<16) destinations.push_back(d);
        } else if (sscanf(line,"ramp %f %f %f %f %f %f %f",&r.a.x,&r.a.y,&r.a.z,&r.b.x,&r.b.y,&r.b.z,&r.width)==7) {
            if (s_ramps.size()>=256) overflow=true;
            float length=Length(Vec3{r.b.x-r.a.x,0,r.b.z-r.a.z});
            if (s_ramps.size()<256 && std::isfinite(length) && length>=100 && length<60000 &&
                std::isfinite(r.a.y) && std::isfinite(r.b.y) && r.width>=100 && r.width<12000)
                s_ramps.push_back(r);
        } else if (sscanf(line,"portal %d %f %f %f %f",&p.slot,&p.position.x,&p.position.y,&p.position.z,&p.radius)==5) {
            if (s_portals.size()<16 && p.slot>=0 && p.slot<(int)(sizeof(g_RoomActionTable)/12) && p.radius>=100 && p.radius<2000 &&
                std::isfinite(p.position.x) && std::isfinite(p.position.y) && std::isfinite(p.position.z))
                s_portals.push_back(p);
        } else if (sscanf(line,"arrival %d %f %f %f %d",&a.slot,&a.position.x,&a.position.y,&a.position.z,&a.heading)==5) {
            a.relative=false;
            if (s_arrivals.size()<16 && a.slot>=0 && a.slot<(int)(sizeof(g_RoomActionTable)/12) && a.heading>=0 && a.heading<4096 &&
                std::isfinite(a.position.x) && a.position.x>=0 && a.position.x<=65535 &&
                std::isfinite(a.position.y) && a.position.y>=-32768 && a.position.y<=32767 &&
                std::isfinite(a.position.z) && a.position.z>=0 && a.position.z<=65535)
                s_arrivals.push_back(a);
        } else if (!strncmp(line,"seam ",5)) {
            // Port-only opt-in for one physical model in two vertical frames.
            // Version 4 also binds the destination; older executables reject it.
            // `seam slot dy shifted x z`: its (X, Z) = this room's (X, Z) + (x, z).
            // `seam slot dy turned x z`: half a turn round, (x, z) - (X, Z).
            a={};a.relative=true;
            if (version==4 && ReadSeam(line,&a) &&
                a.slot>=0 && a.slot<(int)(sizeof(g_RoomActionTable)/12) &&
                std::isfinite(a.position.y) && std::fabs(a.position.y)<=65535 &&
                s_arrivals.size()<16) s_arrivals.push_back(a);
            else invalidSeam=true;
        }
    }
    fclose(f);
    if (overflow || invalidSeam) {
        s_ramps.clear();s_portals.clear();s_arrivals.clear();
        dbg_printf("[modern-stairs] invalid or oversized profile; original stairs retained\n");
        return;
    }
    // Revision validation needs only OBJ bytes, not its decoded textures or
    // GPU resources. In particular, prologue room setup must not load the
    // complete modern room merely to validate a small navigation sidecar.
    unsigned int currentFingerprint=0;
    if (version>=2 && (!hasFingerprint ||
        !Room3D_AssetMeshFingerprint((unsigned int)stage+1,g_roomId,variant,&currentFingerprint) ||
        fingerprint!=currentFingerprint)) {
        s_ramps.clear();s_portals.clear();s_arrivals.clear();
        dbg_printf("[modern-stairs] mesh revision mismatch stage=%d room=%02X; original stairs retained\n",stage+1,g_roomId);
        return;
    }
    if (version>=3) {
        // One flight can carry a portal at each end (the room owns neither
        // end when the destination owns the flight); both share one slot.
        unsigned int slots=0;
        for (size_t i=0;i<s_portals.size();++i) {
            bool seen=false;
            for (size_t j=0;j<i && !seen;++j) seen=s_portals[j].slot==s_portals[i].slot;
            if (!seen) ++slots;
        }
        bool valid=destinations.size()==slots;
        for (const Portal& portal:s_portals) {
            unsigned int matches=0;
            for (const Destination& d:destinations) if (d.slot==portal.slot) {
                unsigned int hash=0;
                if (d.variant!=(unsigned int)variant ||
                    !Room3D_AssetMeshFingerprint(d.stage,d.room,d.variant,&hash) ||
                    hash!=d.fingerprint) valid=false;
                ++matches;
            }
            if (matches!=1) valid=false;
            if (version==4) {
                unsigned int arrivals=0;
                for (const Arrival& a:s_arrivals) if (a.slot==portal.slot) ++arrivals;
                if (arrivals!=1) valid=false;
            }
        }
        if (version==4 && s_arrivals.size()!=slots) valid=false;
        if (!valid) {
            s_ramps.clear();s_portals.clear();s_arrivals.clear();
            dbg_printf("[modern-stairs] destination revision mismatch stage=%d room=%02X; original stairs retained\n",stage+1,g_roomId);
            return;
        }
    }
    OrientPortals();
    dbg_printf("[modern-stairs] loaded stage=%d room=%02X ramps=%u portals=%u\n",stage+1,g_roomId,(unsigned)s_ramps.size(),(unsigned)s_portals.size());
    // Port-only: the rooms behind the stairs are parsed ahead of time, so the
    // walked seam installs a prepared room instead of reading 25 MB mid-step.
    if (version>=3) {
        s_destinations=destinations;
        for (Destination& d:s_destinations) {
            // The arrival cameras, for their HD backgrounds: the door record's
            // camera, an authored absolute arrival, or (a relative seam) the
            // spot in front of each of this slot's portals.
            d.camera=-1;d.arrivalCount=0;d.warmed=false;
            const unsigned char* entry=g_RoomActionTable+d.slot*12;
            if (d.slot>=0 && d.slot<(int)(sizeof(g_RoomActionTable)/12) && entry<=(const unsigned char*)g_RoomActionTail && entry[0]==1) {
                const unsigned char* record=*(const unsigned char* const*)(entry+8);
                if (record) d.camera=record[0x0B]&0x3f;
            }
            bool relative=false;
            for (const Arrival& a:s_arrivals) if (a.slot==d.slot) {
                relative=a.relative;
                if (!a.relative) {d.arrivals[0]=(int)a.position.x;d.arrivals[1]=(int)a.position.z;d.arrivalCount=1;}
            }
            if (relative) {
                d.camera=-1; // the record's camera frames its own arrival, not the seam's
                // The original cuts are pairwise (from one camera to another),
                // so the arrival camera is a guess: sample the plane and the
                // first steps beyond it, and let the worker decode each camera.
                for (const Portal& p:s_portals) if (p.slot==d.slot) {
                    for (float ahead:{0.0f,250.0f,700.0f}) {
                        if (d.arrivalCount>=16) break;
                        Vec3 spot=p.position+p.exit*ahead;
                        for (const Arrival& a:s_arrivals) if (a.slot==d.slot) {spot.x=a.frame.sign*spot.x+a.frame.x;spot.z=a.frame.sign*spot.z+a.frame.z;}
                        d.arrivals[d.arrivalCount*2]=(int)spot.x;d.arrivals[d.arrivalCount*2+1]=(int)spot.z;++d.arrivalCount;
                    }
                }
            }
        }
    }
}
void PrefetchDestinations() {
    if (s_destinations.empty()) return;
    Room3D_StagePrepareGpu();
    // The rooms' enemy models: refined on a worker as soon as the door
    // delivers the player here, so the seam finds them cached.
    for (Destination& d:s_destinations) if (!d.warmed) {d.warmed=true;EntityMesh_WarmRoom(d.stage,d.room,d.variant);}
    // Retry every second: a worker still busy with another room refuses once.
    if (s_prefetchTick++%30!=0) return;
    for (const Destination& d:s_destinations) Room3D_PrefetchRoom(d.stage,d.room,d.variant,d.camera,d.arrivals,d.arrivalCount);
}
// The exit spans its whole authored corridor. A spherical trigger misses
// players walking along a wide stair's rail, even after reaching the landing.
float PortalDistance(const Portal& p,Vec3 position) {
    bool anchored=false;float best=1000000,nearestAxis=1000000;
    for (const Ramp& r:s_ramps) {
        Vec3 along={r.b.x-r.a.x,0,r.b.z-r.a.z};float length=Length(along);
        Vec3 axis=along*(1/length),side={-axis.z,0,axis.x};
        Vec3 anchor=p.position-r.a;float t=Dot(anchor,axis);
        if (t<-1 || t>length+1 || std::fabs(Dot(anchor,side))>r.width+1 ||
            std::fabs(p.position.y-r.a.y-(r.b.y-r.a.y)*(t/length))>650) continue;
        // Anchor to the corridor nearest the portal's centre line. A nearby
        // perpendicular landing can overlap its wide band, but treating that
        // landing as an exit plane triggers a crossing halfway up the flight.
        const float lateral=std::fabs(Dot(anchor,side));
        if (lateral>nearestAxis+1) continue;
        if (lateral<nearestAxis-1) {nearestAxis=lateral;best=1000000;}
        anchored=true;
        Vec3 delta=position-p.position;
        if (std::fabs(Dot(delta,side))>r.width+1) continue;
        float a=Dot(delta,axis),y=delta.y;
        float distance=std::sqrt(a*a+y*y);
        if (distance<best) best=distance;
    }
    return anchored?best:Length(position-p.position);
}
bool Height(float x,float z,float oldY,float* y) {
    bool found=false;float best=100000;
    for (const Ramp& r:s_ramps) {
        Vec3 along={r.b.x-r.a.x,0,r.b.z-r.a.z};
        float length=Length(along);Vec3 axis=along*(1/length);
        Vec3 delta={x-r.a.x,0,z-r.a.z};
        float t=Dot(delta,axis),side=std::fabs(delta.x*axis.z-delta.z*axis.x);
        if (t<0 || t>length || side>r.width) continue;
        float h=r.a.y+(r.b.y-r.a.y)*(t/length);
        float difference=std::fabs(h-oldY);
        if (difference<best) {best=difference;*y=h;found=true;}
    }
    return found && best<650;
}
// Port-only. A ramp replaces the original 2D stair blocker, but its floor
// footprint is not the player's body. Sweep the body's perimeter against
// the drawn shell so a wide landing cannot carry Chris into its outer wall.
float ShellRay(const float start[3],const float direction[3],float length,float referenceY) {
    float travelled=0;
    for (int face=0;face<8 && travelled<length;++face) {
        const float origin[3]={start[0]+direction[0]*travelled,
            start[1]+direction[1]*travelled,start[2]+direction[2]*travelled};
        const float hit=Room3D_Raycast(origin,direction,length-travelled,1);
        if (hit>=length-travelled) return length;
        const float distance=travelled+hit;
        const float x=start[0]+direction[0]*distance,z=start[2]+direction[2]*distance;
        const float y=start[1]+direction[1]*distance;
        float floor;
        // A perimeter point can meet the next riser before the player's
        // centre climbs it. Only clear a face under that supported ramp's
        // floor (including the exporter's 200-unit tread interpolation).
        if (!Height(x,z,referenceY,&floor) || y<floor-200.0f) return distance;
        travelled=distance+4.0f;
    }
    return std::fmin(travelled,length);
}
Vec3 ShellStep(Vec3 from,Vec3 to,float radius) {
    Vec3 delta=to-from;float length=Length(delta);
    if (length<0.001f) return to;
    Vec3 direction=delta*(1.0f/length);float allowed=length;
    const float diagonal=0.70710678f;
    const float offsets[][2]={{0,0},{1,0},{-1,0},{0,1},{0,-1},
        {diagonal,diagonal},{diagonal,-diagonal},{-diagonal,diagonal},{-diagonal,-diagonal}};
    // Above the treads, through the torso and at the camera's eye level.
    const float heights[]={900.0f,1700.0f,2700.0f};
    const float ray[3]={direction.x,direction.y,direction.z};
    for (float height:heights) for (const auto& offset:offsets) {
        const float origin[3]={from.x+offset[0]*radius,from.y-height,from.z+offset[1]*radius};
        // A perimeter point already behind a surface cannot block: the ramp
        // clip can leave the body overlapping a rail or newel post, and from
        // inside that post every ray hits its back face within a few units,
        // pinning the player there. The centre's own rays still keep the
        // centre itself out of the shell; a penetrating point only slides out.
        if (offset[0]!=0 || offset[1]!=0) {
            const float centre[3]={from.x,from.y-height,from.z};
            const float outward[3]={offset[0],0,offset[1]};
            if (ShellRay(centre,outward,radius,from.y)<radius) continue;
        }
        const float hit=ShellRay(origin,ray,length,from.y);
        if (offset[0]==0 && offset[1]==0 && hit<8.0f) {
            // The centre itself inside a solid (a newel post's cap at the
            // top of a landing): faces a few units away in both directions
            // along the move. Let the player walk out rather than pin them.
            const float back[3]={-ray[0],-ray[1],-ray[2]};
            if (ShellRay(origin,back,8.0f,from.y)<8.0f) continue;
        }
        // Raycast ignores hits <=1 unit; leave a skin beyond that tolerance
        // so the next frame cannot start on the other side of the wall.
        if (hit<length) allowed=std::fmin(allowed,std::fmax(0.0f,hit-4.0f));
    }
    return from+direction*allowed;
}
float ShellRadius() {
    return g_playerEntity.Sca_info ? (float)*(unsigned short*)(g_playerEntity.Sca_info+10)+18.0f : 440.0f;
}
// A grab or a shove can leave the body part-way into a wall, and ShellStep
// then ignores the buried side. Ease it out: away from what it overlaps,
// half-way between two sides, never through the wall behind. While the player
// steers only a deep overlap counts, so brushing a rail does not tug at them.
Vec3 ShellClear(Vec3 at,bool steering) {
    const float radius=ShellRadius(),kept=steering?radius*0.5f:radius;
    const float diagonal=0.70710678f;
    const float around[8][2]={{1,0},{-1,0},{0,1},{0,-1},{diagonal,diagonal},{diagonal,-diagonal},{-diagonal,diagonal},{-diagonal,-diagonal}};
    float low[2]={0,0},high[2]={0,0};
    for (float height:{900.0f,1700.0f,2700.0f}) {
        const float centre[3]={at.x,at.y-height,at.z};
        for (const auto& side:around) {
            const float outward[3]={side[0],0,side[1]};
            const float past=kept-ShellRay(centre,outward,kept,at.y);
            if (past<=0) continue;
            for (int k=0;k<2;++k) {low[k]=std::fmin(low[k],-side[k]*past);high[k]=std::fmax(high[k],-side[k]*past);}
        }
    }
    Vec3 away={low[0]+high[0],0,low[1]+high[1]};
    const float size=Length(away);
    if (size<6.0f) return at;
    if (size>30.0f) away=away*(30.0f/size);
    const Vec3 moved=ShellStep(at,at+away,radius);
    float y;
    return Height(moved.x,moved.z,at.y,&y) ? Vec3{moved.x,y,moved.z} : at;
}
Vec3 ShellMove(Vec3 from,Vec3 to) {
    const float radius=ShellRadius();
    Vec3 moved=ShellStep(from,to,radius);
    if (Length(to-moved)<0.01f) return moved;
    // Keep tangent movement when the diagonal meets a wall. Every remainder
    // is swept too; this does not turn the stair edge into a full rollback.
    Vec3 x=ShellStep(moved,{to.x,moved.y,moved.z},radius);
    x=ShellStep(x,{x.x,to.y,to.z},radius);
    Vec3 z=ShellStep(moved,{moved.x,moved.y,to.z},radius);
    z=ShellStep(z,{to.x,to.y,z.z},radius);
    return Length(to-x)<Length(to-z)?x:z;
}
}

bool ModernStairs_CameraGuideHeight(float* height) {
    if (!height || !Enabled() || g_playerEntity.animationId==8) return false;
    Load();
    float guide;
    const float actual=(float)g_playerEntity.position.y;
    if (!Height((float)(unsigned short)g_playerEntity.position.x,
                (float)(unsigned short)g_playerEntity.position.z,actual,&guide) ||
        std::fabs(guide-actual)>400.0f) return false;
    *height=guide;
    return true;
}

static bool ResolvePlayerMove(void) {
    if (ENTITY!=(Entity*)&g_playerEntity || !Enabled() || g_playerEntity.animationId==8) return false;
    Load();
    int* t=g_playerEntity.scaMatrixData.localMatrix.t;
    // Only accept ordinary movement, never a script warp or collision push
    // into a different floor. The finite-width authored corridor replaces
    // the original stair blocker; the drawn shell retains body clearance.
    float dx=t[0]-(int)(unsigned short)g_playerEntity.position.x;
    float dz=t[2]-(int)(unsigned short)g_playerEntity.position.z;
    if (dx*dx+dz*dz>500*500) return false;
    float y;
    if (!Height((float)t[0],(float)t[2],(float)t[1],&y)) {
        float previousY;
        float previousX=(float)(unsigned short)g_playerEntity.position.x;
        float previousZ=(float)(unsigned short)g_playerEntity.position.z;
        // Elevated corridors have rails/edges. Never fall back to the flat
        // RDT floor merely because a sideways step left the authored ramp.
        // Connected ramps/landings were already accepted by Height above.
        if (!Height(previousX,previousZ,(float)t[1],&previousY)) return false;
        if (std::fabs(previousY)<300) {
            // Off the side of the first or last step: onto the room's floor,
            // not beside it at the step's height.
            if (std::abs(t[1])<400) {
                t[1]=0;g_playerEntity.posY=0;g_playerEntity.position.y=0;
            }
            return false;
        }
        // Clip to the corridor edge while preserving motion along it. A
        // full rollback also cancels forward travel for a tiny sideways drift
        // and can trap normal tank turns beside a stair rail.
        float best=dx*dx+dz*dz+1;Vec3 clipped={previousX,previousY,previousZ};
        for (const Ramp& r:s_ramps) {
            Vec3 along={r.b.x-r.a.x,0,r.b.z-r.a.z};float length=Length(along);
            Vec3 axis=along*(1/length),side={-axis.z,0,axis.x};
            Vec3 prev={previousX-r.a.x,0,previousZ-r.a.z};
            float oldAlong=Dot(prev,axis),oldSide=Dot(prev,side);
            if (oldAlong<0 || oldAlong>length || std::fabs(oldSide)>r.width) continue;
            Vec3 desired={(float)t[0]-r.a.x,0,(float)t[2]-r.a.z};
            float a=std::fmax(0.0f,std::fmin(length,Dot(desired,axis)));
            float b=std::fmax(-r.width,std::fmin(r.width,Dot(desired,side)));
            Vec3 q=r.a+axis*a+side*b;q.y=r.a.y+(r.b.y-r.a.y)*(a/length);
            float x=q.x-t[0],z=q.z-t[2],distance=x*x+z*z;
            if (distance<best && std::fabs(q.y-t[1])<650) {best=distance;clipped=q;}
        }
        t[0]=(int)clipped.x;t[2]=(int)clipped.z;y=clipped.y;
        dx=t[0]-previousX;dz=t[2]-previousZ;
    }
    const Vec3 previous={(float)(unsigned short)g_playerEntity.position.x,
        (float)(short)g_playerEntity.position.y,(float)(unsigned short)g_playerEntity.position.z};
    const Vec3 moved=ShellClear(ShellMove(previous,{(float)t[0],y,(float)t[2]}),(g_PlayerDpadHeld&0xf)!=0);
    float clippedY;
    if (Height(moved.x,moved.z,previous.y,&clippedY)) {
        t[0]=(int)moved.x;t[2]=(int)moved.z;y=clippedY;
    } else {
        t[0]=(int)previous.x;t[2]=(int)previous.z;y=previous.y;
    }
    dx=t[0]-previous.x;dz=t[2]-previous.z;
    // Port-only: route ramps select the storey and safe walking corridor.
    // Snapping the actor onto each drawn tread raised the whole body by a
    // riser every two or three ticks; against the smoothly guided camera
    // that read as the walk animation shaking on every flight. The actor
    // now follows the fitted ramp line (the treads' nosing line), so the
    // climb is continuous; the drawn tread still wins on flat landings and
    // wherever it lies within a few units of that line. Never snap to a
    // different storey or a missing/far-away surface.
    float treadY;
    if (Room3D_FindWalkFloor((float)t[0],(float)t[2],y-400.0f,&treadY) &&
        std::fabs(treadY-y)<=24.0f) y=treadY;
    t[1]=(int)y;
    g_playerEntity.posY=(unsigned short)(short)t[1];
    g_playerEntity.position.x=(short)t[0];g_playerEntity.position.y=(short)t[1];g_playerEntity.position.z=(short)t[2];
    g_tempVar=(void*)(size_t)(unsigned int)std::sqrt(dx*dx+dz*dz);
    return true;
}
bool ModernStairs_ResolveMove(void) {
    if (ENTITY!=(Entity*)&g_playerEntity) return RoomCluster_ResolveMove();
    // An enemy's update pushes the player in the enemy's frame; the ramps are
    // in the player's own.
    if (!RoomCluster_PlayerToOwnFrame()) return ResolvePlayerMove();
    const bool resolved=ResolvePlayerMove();
    RoomCluster_PlayerFromOwnFrame();
    return resolved;
}
bool ModernStairs_FloorAt(int x,int z,int oldY,int reach,int* y) {
    Load();
    float found;
    if (!StairRoute::Floor(s_ramps,(float)x,(float)z,(float)oldY,(float)reach,&found)) return false;
    *y=(int)std::lround(found);
    return true;
}
bool ModernStairs_Route(const int from[3],const int to[3],int ahead,int out[3],int* length) {
    Load();
    if (s_ramps.empty()) return false;
    if (s_graph.nodes.empty()) s_graph.Build(s_ramps);
    const auto path=s_graph.Route(s_ramps,{(float)from[0],(float)from[1],(float)from[2]},{(float)to[0],(float)to[1],(float)to[2]});
    if (path.size()<2) return false;
    float total=0;
    for (size_t i=1;i<path.size();++i) total+=StairRoute::Plan(path[i-1],path[i]);
    const Vec3 p=StairRoute::Ahead(s_ramps,path,(float)ahead);
    out[0]=(int)p.x;out[1]=(int)p.y;out[2]=(int)p.z;*length=(int)total;
    return true;
}
bool ModernStairs_SuppressDoor(unsigned char* entry) {
    if (!Enabled() || s_entering) return false;
    // The debug room picker uses a separate synthetic entry. Pointer
    // subtraction is only defined within one array; range-check addresses
    // before deriving a slot from the real 24-entry action table.
    std::uintptr_t address=(std::uintptr_t)entry,base=(std::uintptr_t)g_RoomActionTable;
    if (address<base || address-base>sizeof(g_RoomActionTable)-12 ||
        (address-base)%12 || address>(std::uintptr_t)g_RoomActionTail) return false;
    Load();
    unsigned char* record=*(unsigned char**)(entry+8);
    if (!record || record[10]<22 || record[10]>25) return false;
    int slot=(int)((address-base)/12);
    for (const Portal& p:s_portals) if (p.slot==slot) return true;
    return false;
}
// Port-only accessors for RoomCluster: the rooms behind this room's flights
// and the seam into each (from this room's coordinates to the destination's).
void ModernStairs_EnsureLoaded(void) { if (ModernCamera_Enabled()) Load(); }
int ModernStairs_DestinationCount(void) { return (int)s_destinations.size(); }
bool ModernStairs_Destination(int index,unsigned int* stage,unsigned int* room,unsigned int* variant,StairFrame* frame) {
    if (index<0 || index>=(int)s_destinations.size()) return false;
    const Destination& d=s_destinations[(size_t)index];
    for (const Arrival& a:s_arrivals) if (a.slot==d.slot && a.relative) {
        *stage=d.stage;*room=d.room;*variant=d.variant;*frame=a.frame;
        return true;
    }
    return false;   // an absolute arrival is not one physical model
}
bool ModernStairs_SkipTransitionAnimation(const unsigned char* record) {
    bool skip=record==s_transitionRecord;
    s_transitionRecord=NULL;
    return skip;
}
// Port-only: nested async resource callbacks yield while the loader runs.
// The renderer must keep the previous complete frame until its caller clears
// this marker after installing the destination's follow camera.
bool ModernStairs_TransitionActive(void) { return s_transitionAccepted; }
// Port-only: mark an accepted, unlocked door without consuming the record
// before the room loader. A lock message/menu is not an accepted transition.
bool ModernStairs_BeginTransition(const unsigned char* record) {
    if (!record || record!=s_transitionRecord) return false;
    s_transitionAccepted=true;
    return true;
}
int ModernStairs_ScriptFloorShift(void) { return s_scriptFloorShift; }
void ModernStairs_ApplyArrival(void) {
    if (!s_hasPendingArrival) return;
    s_hasPendingArrival=false;
    const Vec3& p=s_pendingArrival.position;
    int* t=g_playerEntity.scaMatrixData.localMatrix.t;
    t[0]=(int)p.x;t[1]=(int)p.y;t[2]=(int)p.z;
    g_playerEntity.position.x=(short)t[0];g_playerEntity.position.y=(short)t[1];g_playerEntity.position.z=(short)t[2];
    g_playerEntity.posY=(unsigned short)(short)t[1];
    g_playerEntity.directionAngle=(short)s_pendingArrival.heading;
    dbg_printf("[modern-stairs] arrival override position=(%d,%d,%d) heading=%d\n",t[0],t[1],t[2],s_pendingArrival.heading);
}
// Port-only. Original door records retain their original room-space heights;
// regenerated upper galleries can instead have their walk floor at Y=0.
// Resolve against support faces, never a ceiling, prop or distant lower floor.
void ModernStairs_ApplyRoomArrival(void) {
    if (!ModernCamera_Enabled()) return;
    Load();
    if (s_ramps.empty()) return; // Only rooms with an accepted stair profile.
    int* t=g_playerEntity.scaMatrixData.localMatrix.t;
    float y;
    if (!Room3D_FindWalkFloor((float)t[0],(float)t[2],(float)t[1],&y)) return;
    int oldY=t[1];
    t[1]=(int)std::lround(y);
    g_playerEntity.position.y=(short)t[1];
    g_playerEntity.posY=(unsigned short)(short)t[1];
    // The room's script speaks of the original storey too: whoever it stood on
    // the arrival's level (Barry on the gallery of 2:03) moves with it, and so
    // do its look-at points (ModernStairs_ScriptFloorShift).
    if (std::abs(t[1]-oldY)>1000) {
        s_scriptFloorShift=t[1]-oldY;
        for (int i=0;i<16;++i) {
            Entity& e=g_EnemiesList[i];
            int& level=e.scaMatrixData.localMatrix.t[1];
            if (!(e.status_flags&1) || std::abs(level-oldY)>50) continue;
            level+=s_scriptFloorShift;
            e.position.y=(short)level;
        }
    }
    if (oldY!=t[1]) dbg_printf("[modern-stairs] door arrival floor y=%d -> %d x=%d z=%d\n",oldY,t[1],t[0],t[2]);
}
void ModernStairs_Update(void) {
    if (!Enabled() || g_debugMenuOpen || g_openMenuFlag || g_playerEntity.animationId==8) return;
    Load();
    PrefetchDestinations();
    Vec3 pos={(float)g_playerEntity.scaMatrixData.localMatrix.t[0],(float)g_playerEntity.scaMatrixData.localMatrix.t[1],(float)g_playerEntity.scaMatrixData.localMatrix.t[2]};
    Vec3 previous=s_previousPosition;bool hadPrevious=s_previousValid;
    s_previousPosition=pos;s_previousValid=true;
    if (s_cooldown>0) {
        // A plane stepped through meanwhile still counts once the wait is over.
        if (hadPrevious) s_previousPosition=previous;
        --s_cooldown;return;
    }
    const bool steering=(g_PlayerDpadHeld&0xf)!=0;
    for (const Portal& p:s_portals) {
        if (p.directional) {
            // Stepping through the plane towards the destination, within the
            // flight's width and storey. Arriving from the other room places
            // the player just short of this plane; turning back crosses it.
            const Vec3 side={-p.exit.z,0,p.exit.x};
            const Vec3 d=pos-p.position;
            if (!hadPrevious || std::fabs(Dot(d,side))>p.lateral || std::fabs(d.y)>650) continue;
            const float now=Dot(d,p.exit),before=Dot(previous-p.position,p.exit);
            // A running step is longer than the trigger is deep, and the stride
            // carries on after the stick is let go: going through the plane is
            // what counts. Missing it strands the player on a storey whose
            // doors belong to the other room.
            const bool through=before<0 && now>=0 && now<=1200;
            if (!through && (!steering || now<0 || now>p.radius || now<=before+0.1f)) continue;
        } else {
            // Do not transition merely by standing at an arrival; require movement.
            if (!steering) continue;
            float distance=PortalDistance(p,pos);
            if (distance>p.radius) continue;
            // Turning or walking away inside the trigger must not change rooms.
            if (!hadPrevious || distance>=PortalDistance(p,previous)-0.1f) continue;
        }
        unsigned char* entry=g_RoomActionTable+p.slot*12;
        if (entry>(unsigned char*)g_RoomActionTail || entry[0]!=1 || !(entry[1]&1)) continue;
        unsigned char* record=*(unsigned char**)(entry+8);
        if (!record || record[10]<22 || record[10]>25) continue;
        s_hasPendingArrival=false;
        s_pendingArrival={};
        for (const Arrival& a:s_arrivals) if (a.slot==p.slot) {
            s_pendingArrival=a;
            if (a.relative) {
                const Vec3 to={a.frame.sign*pos.x+a.frame.x,pos.y+a.position.y,a.frame.sign*pos.z+a.frame.z};
                s_pendingArrival.position=to;
                s_pendingArrival.heading=a.frame.Heading(g_playerEntity.directionAngle)&4095;
                if (to.x<0 || to.x>65535 || to.z<0 || to.z>65535 ||
                    s_pendingArrival.position.y<-32768 || s_pendingArrival.position.y>32767) {
                    dbg_printf("[modern-stairs] seam outside entity range slot=%d\n",p.slot);
                    return;
                }
            }
            s_hasPendingArrival=true;break;
        }
        s_entering=true;s_transitionRecord=record;s_transitionAccepted=false;s_cooldown=30;
        dbg_printf("[modern-stairs] crossing stage=%u room=%02X slot=%d position=(%.0f,%.0f,%.0f)\n",g_stageId+1,g_roomId,p.slot,pos.x,pos.y,pos.z);
        // Port-only: the room behind this flight already runs beside this
        // one (docs/STAIR_CLUSTERS.md): step into it in place.
        if (s_hasPendingArrival && s_pendingArrival.relative) {
            const Destination* destination=NULL;
            for (const Destination& d:s_destinations) if (d.slot==p.slot) destination=&d;
            if (destination) {
                // Hold presentation like the door seam below: the room's
                // camera setup installs its fixed camera and masks the
                // screen while it replaces textures; no frame of that may
                // show, and the incoming screen gate is restored after.
                s_transitionAccepted=true;
                const int screenReady=g_ScreenAccessReady;
                const int screenCountdown=g_ScreenAccessCountdown;
                const bool crossed=RoomCluster_SwitchPlayer(destination->stage,destination->room,destination->variant);
                if (crossed) {
                    s_entering=false;s_hasPendingArrival=false;
                    s_afterSeam=true;s_roomKey=-1;
                    Load();
                    ModernCamera_MoveFrame(s_pendingArrival.frame);
                    ModernCamera_ContinueSharedModel();
                    ModernCamera_Update(); // No intervening frame from the authored fixed camera.
                    g_ScreenAccessReady=screenReady;
                    g_ScreenAccessCountdown=screenCountdown;
                    s_transitionRecord=NULL;s_transitionAccepted=false;
                    dbg_printf("[modern-stairs] seamless arrival (cluster) stage=%u room=%02X position=(%d,%d,%d)\n",g_stageId+1,g_roomId,
                        g_playerEntity.scaMatrixData.localMatrix.t[0],g_playerEntity.scaMatrixData.localMatrix.t[1],g_playerEntity.scaMatrixData.localMatrix.t[2]);
                    return;
                }
                s_transitionAccepted=false;
            }
        }
        door_try_enter(entry); // original lock checks and room lifecycle
        s_entering=false;
        if (s_transitionAccepted && g_openMenuFlag==1 && (unsigned char*)g_pendingDoorRecord==record) {
            // Port-only seamless seam: load within this gameplay tick. The
            // accepted marker holds presentation across nested ExecAsync
            // scheduler yields until the room and follow camera are ready.
            const int screenReady=g_ScreenAccessReady;
            const int screenCountdown=g_ScreenAccessCountdown;
            g_openMenuFlag=0;
            const auto loadStart=std::chrono::steady_clock::now();
            Room3D_PreserveStairTextures(true);
            // room_set leaves the event scripts paused (bit 0x80); an ordinary
            // door gets the flags back when game_loop closes its menu state.
            const WORD messageFlags=g_message_flags;
            room_transition_load();
            g_message_flags=(WORD)(messageFlags|0x200);
            const auto roomReady=std::chrono::steady_clock::now();
            ENTITY=(Entity*)&g_playerEntity;
            if (s_pendingArrival.relative) {ModernCamera_MoveFrame(s_pendingArrival.frame);ModernCamera_ContinueSharedModel();}
            ModernCamera_Update(); // No intervening frame from the authored fixed camera.
            Room3D_PreserveStairTextures(false);
            dbg_printf("[modern-stairs] seam load=%.1f camera=%.1f total=%.1f ms\n",
                std::chrono::duration<double,std::milli>(roomReady-loadStart).count(),
                std::chrono::duration<double,std::milli>(std::chrono::steady_clock::now()-roomReady).count(),
                std::chrono::duration<double,std::milli>(std::chrono::steady_clock::now()-loadStart).count());
            // Fixed-camera setup masks presentation while replacing textures.
            // That setup is complete now; restore the incoming screen gate.
            g_ScreenAccessReady=screenReady;
            g_ScreenAccessCountdown=screenCountdown;
            s_transitionRecord=NULL;s_transitionAccepted=false;s_hasPendingArrival=false;
            s_previousValid=false;s_cooldown=2;s_afterSeam=true;
            dbg_printf("[modern-stairs] seamless arrival stage=%u room=%02X position=(%d,%d,%d)\n",g_stageId+1,g_roomId,
                g_playerEntity.scaMatrixData.localMatrix.t[0],g_playerEntity.scaMatrixData.localMatrix.t[1],g_playerEntity.scaMatrixData.localMatrix.t[2]);
        } else {s_transitionRecord=NULL;s_transitionAccepted=false;s_hasPendingArrival=false;}
        return;
    }
}
