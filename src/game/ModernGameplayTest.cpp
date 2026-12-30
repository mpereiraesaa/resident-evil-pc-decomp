// Port addition: file commands for reproducible gameplay tests without focus.
// Dormant unless RE1_GAMEPLAY_TEST_FILE is supplied. Commands set fixtures or
// inspect state; firing/movement remains driven by the normal input hook.
#include "../Globals.h"
#include "../DebugPrint.h"
#include "ModernGameplayTest.h"
#include "TmdRenderer.h"
#include "Profile.h"
#include "ModernFx.h"
#include "HitReaction.h"
#include "Entities.h"
#include <cstdio>
#include <cstdlib>
#include <cstring>
#include <cmath>
extern void ModernCamera_TestAim(float yaw,float pitch);
extern void ModernCamera_TestAimFraming(float distance,float shoulder,float eyeHeight,int focal);
extern void ModernCamera_SetQaLook(bool on,float x,float y,float z,float distance,float pitch);
extern bool Room3D_FindWalkFloor(float x,float z,float referenceY,float* y);
extern void Room3D_SetSourceView(bool on);
extern char g_testShotName[64];
extern DWORD g_animObjectBuffer[0x680];
extern bool ModernCamera_GetView(float from[3],float to[3]);
extern float Room3D_Raycast(const float origin[3],const float dir[3],float limit,int which);
extern int door_try_enter(unsigned char* entry); // 0x0041b400
extern void Flg_on(int baseAddr,unsigned int bitIndex); // 0x00473ef0
namespace { bool s_freezeEnemies=false; bool s_turnOnLaunch=false;
bool s_releaseAim=false;float s_launchYaw=0,s_launchPitch=0;
int s_turnSequence=0,s_turnHeading=0;
int s_impactTick=-1;unsigned int s_impactWeapon=0;bool s_capturedImpact=false;
// Port-only fixture: camera numbers and switch-zone headers are one state.
// Unlike the original script walk, a QA request may name a camera that has
// no switch group (for example an item UI view). Reject it at the sentinel.
CAM_SWITCH_ZONE* FindFixtureCameraZone(CAM_SWITCH_ZONE* zone, unsigned int camera) {
    if (!zone) return nullptr;
    while ((unsigned short)zone->camFrom != 0xffff) {
        if ((unsigned short)zone->camFrom == camera) return zone;
        ++zone;
    }
    return nullptr;
}
}
void ModernGameplayTest_OnProjectileImpact(unsigned int weaponId) {
    if (!std::getenv("RE1_GAMEPLAY_TEST_FILE") || s_capturedImpact) return;
    s_capturedImpact=true;s_impactTick=0;s_impactWeapon=weaponId;
}
void ModernGameplayTest_OnShotLaunch(void) {
    if (!std::getenv("RE1_GAMEPLAY_TEST_FILE") || !s_turnOnLaunch) return;
    s_turnOnLaunch=false;s_releaseAim=true;
    ModernCamera_TestAim(s_launchYaw,s_launchPitch);
    dbg_printf("[gameplay-test] camera turned and aim released after shot launch\n");
}
bool ModernGameplayTest_FreezeEnemies(void) {
    return std::getenv("RE1_GAMEPLAY_TEST_FILE") && s_freezeEnemies;
}
void ModernGameplayTest_Update(void) {
    static const char* path=std::getenv("RE1_GAMEPLAY_TEST_FILE");
    static int last=-1;
    if (path && s_impactTick>=0) {
        ++s_impactTick;
        if (s_impactTick==1 || s_impactTick==3 || s_impactTick==9 || s_impactTick==21)
            snprintf(g_testShotName,sizeof(g_testShotName),"impact-w%02u-t%03d.ppm",s_impactWeapon,s_impactTick);
        if (s_impactTick>=21) s_impactTick=-1;
    }
    if (path && s_releaseAim) {g_PlayerDpadHeld&=~0x100;g_PlayerDpadPressed&=~0x100;}
    if (!path || g_debugMenuOpen || g_roomTransitionBusy) return;
    if (s_turnSequence) {
        // Drive normal tank-turn input until the requested fixture heading.
        // Never assign directionAngle: the production control/animation path
        // must perform the turn, independent of Wine's variable frame rate.
        int heading=g_playerEntity.directionAngle&4095;
        int delta=((s_turnHeading-heading+2048)&4095)-2048;
        g_PlayerDpadHeld&=~0xf;g_PlayerDpadPressed&=~0xf;
        // Turning behaviors 4/5 rotate before checking released input in
        // player_ctrl_frame2. Predict that final 0x60 step, then wait for
        // the behavior to release before acknowledging a stable heading.
        int behavior=g_playerEntity.action_behavior;
        int finalStep=behavior==4?0x60:behavior==5?-0x60:0;
        int settledDelta=((s_turnHeading-heading-finalStep+2048)&4095)-2048;
        if (finalStep && std::abs(settledDelta)<=32) {
            // Neutral input lets the original controller finish the turn.
        } else if (std::abs(delta)>32) {
            g_PlayerDpadHeld|=delta>0?2:8;
        } else if (!finalStep) {
            dbg_printf("[gameplay-test] seq=%d op=turn stage=%u room=%02X yaw=%d\n",s_turnSequence,g_stageId+1,g_roomId,heading);
            s_turnSequence=0;
        }
        return;
    }
    FILE* f=fopen(path,"r");if (!f) return;
    int sequence,stage,room;char op[32];float a=0,b=0,c=0,d=0,e=0;
    int fields=fscanf(f,"%d %d %x %31s %f %f %f %f %f",&sequence,&stage,&room,op,&a,&b,&c,&d,&e);fclose(f);
    if (fields<4 || sequence<=last || (stage!=-1 && (stage!=g_stageId+1 || room!=g_roomId))) return;
    if (g_playerEntity.animationId==8 && strcmp(op,"control") && strcmp(op,"inspect") && strcmp(op,"capture")) return;
    last=sequence;
    if (!strcmp(op,"turn") && fields>=5) {
        s_turnHeading=((int)a)&4095;s_turnSequence=sequence;
        return; // acknowledge after normal input has completed the turn
    }
    if (!strcmp(op,"stage-variant")) {
        // Debug jumps do not play the scenario that normally sets this bit.
        // Explicit return-mansion fixtures must reproduce that game state.
        Flg_on((int)g_ScenarioFlags,SCENARIO_FLAG_STAGE_VARIANT);
    } else if (!strcmp(op,"scenario-bit") && fields>=7 &&
               (a==0 || a==1) && b>=0 && b<(a==0?128:256) &&
               (c==0 || c==1)) {
        // Port-only fixture state. Bank 0/1 and MSB-numbered bits use the
        // same accessors as the original room scripts, never raw LSB masks.
        int* bank=a==0?(int*)g_ScenarioFlags:(int*)g_ScenarioFlags2;
        if (c!=0) Flg_on((int)bank,(unsigned int)b);
        else FUN_00473f10(bank,(unsigned int)b);
    } else if (!strcmp(op,"control")) {
        // Explicit fixture teardown: remove the opening cinematic before
        // testing free movement. Normal room transitions still run scripts.
        for (int i=0;i<8;++i) g_ScdEventTable[i].active=0;
        g_main_state_flags&=~(MSF_CAMERA_LOCK|MSF_INTENSITY_RAMP);
        g_spriteAnimIntensity=0;g_message_flags=0xffff;
        g_playerEntity.animationId=1;g_playerEntity.animFrameId=0;
        g_playerEntity.action_behavior=0;g_playerEntity.action_state=0;
        g_playerEntity.lookAtFlags=0;
    } else if (!strcmp(op,"door") && fields>=5) {
        int slot=(int)a;
        if (slot>=0 && slot<(int)(sizeof(g_RoomActionTable)/12)) {
            unsigned char* entry=g_RoomActionTable+slot*12;
            if (entry<=(unsigned char*)g_RoomActionTail && entry[0]==1) door_try_enter(entry);
        }
    } else if (!strcmp(op,"launch-turn") && fields>=6) {
        s_turnOnLaunch=true;s_releaseAim=false;s_launchYaw=a;s_launchPitch=b;
    } else if (!strcmp(op,"gpu-models") && fields>=5) {
        TmdSetGpuModelsForTest(a!=0);
    } else if (!strcmp(op,"freeze") && fields>=5) {
        s_freezeEnemies=a!=0;
    } else if (!strcmp(op,"health") && fields>=5 && a>=1 && a<=140) {
        // Repeatable combat QA without changing production damage handling.
        g_playerEntity.health=(short)a;
    } else if (!strcmp(op,"target") && fields>=7) {
        // Put an existing posed actor on the real camera ray. c is the
        // requested hit height above the actor's origin (Y-down world).
        int index=(int)a;float from[3],to[3];
        if (index>=0 && index<30 && ModernCamera_GetView(from,to)) {
            float dx=to[0]-from[0],dy=to[1]-from[1],dz=to[2]-from[2];
            float length=std::sqrt(dx*dx+dy*dy+dz*dz);
            if (length>1) {
                Entity& e=g_EnemiesList[index];
                int* t=e.scaMatrixData.localMatrix.t;
                t[0]=(int)(from[0]+dx*b/length);t[1]=(int)(from[1]+dy*b/length+c);t[2]=(int)(from[2]+dz*b/length);
                e.position.x=(short)t[0];e.position.y=(short)t[1];e.position.z=(short)t[2];
            }
        }
    } else if (!strcmp(op,"player") && fields>=8) {
        int* t=g_playerEntity.scaMatrixData.localMatrix.t;t[0]=(int)a;t[1]=(int)b;t[2]=(int)c;
        g_playerEntity.position.x=(short)a;g_playerEntity.position.y=(short)b;g_playerEntity.position.z=(short)c;
        g_playerEntity.posY=(unsigned short)(short)b;g_playerEntity.directionAngle=(short)d;
        g_playerEntity.animationId=1;g_playerEntity.animFrameId=0;g_playerEntity.action_behavior=0;g_playerEntity.action_state=0;
        g_playerEntity.zoneFlags=0;g_playerEntity.isBeingAttackedFlag=0;
    } else if (!strcmp(op,"enemy") && fields>=8) {
        int index=(int)a;
        if (index>=0 && index<30 && g_EnemiesList[index].status_flags) {
            Entity& e=g_EnemiesList[index];
            e.scaMatrixData.localMatrix.t[0]=(int)b;e.scaMatrixData.localMatrix.t[1]=(int)c;e.scaMatrixData.localMatrix.t[2]=(int)d;
            e.position.x=(short)b;e.position.y=(short)c;e.position.z=(short)d;
        }
    } else if (!strcmp(op,"aim") && fields>=6) {
        ModernCamera_TestAim(a,b);
    } else if (!strcmp(op,"aim-frame") && fields>=8) {
        ModernCamera_TestAimFraming(a,b,c,(int)d);
    } else if (!strcmp(op,"contact-view") && fields>=8 &&
               std::isfinite(a) && std::isfinite(b) && std::isfinite(c) &&
               std::isfinite(d) && d>=100 && d<=4000) {
        // Port-only observation: frame the whole body after normal movement.
        // Offsets are relative to the current actor; never move or re-pose it.
        const int* t=g_playerEntity.scaMatrixData.localMatrix.t;
        // An optional fifth field is the pitch (radians, positive looks
        // down), to replay a bug report's modern camera exactly.
        const float pitch=(fields>=9 && std::isfinite(e) && e>=-1.2f && e<=1.2f)?e:.35f;
        ModernCamera_SetQaLook(true,t[0]+a,t[1]+b,t[2]+c,d,pitch);
    } else if (!strcmp(op,"contact-end")) {
        ModernCamera_SetQaLook(false,0,0,0,0,0);
    } else if (!strcmp(op,"fixed-view") && fields>=5 && g_RdtPointer &&
               a>=0 && a<g_RdtPointer->cameras_count && a==(int)a) {
        // Port-only camera fixture: exercise the normal scripted-camera
        // rendering path and authored cutaways without replacing the room.
        CAM_SWITCH_ZONE* zone=FindFixtureCameraZone(
            (CAM_SWITCH_ZONE*)g_RdtPointer->cam_switch_zones,(unsigned int)a);
        if (!zone) {
            dbg_printf("[gameplay-test] rejected seq=%d op=%s no camera switch group\n",sequence,op);
            return;
        }
        ModernCamera_SetQaLook(false,0,0,0,0,0);
        g_main_state_flags|=MSF_CAMERA_LOCK;
        g_roomCameraId=(unsigned char)a;
        g_CurrentRdtDataTypePtr=zone;
        Room_SetupCamera();
    } else if (!strcmp(op,"equip") && fields>=5) {
        int id=(int)a;
        if ((id>=1 && id<=10) || id==0x6f || id==0x70) {
            g_EquippedItemId=1;
            unsigned char* slots=(unsigned char*)g_ItemSlotsPointer;
            slots[0]=(unsigned char)id;slots[1]=50;
            g_playerEntity.equippedWeaponId=(unsigned char)id;
            Entity* saved=ENTITY;ENTITY=(Entity*)&g_playerEntity;
            LoadEquippedWeaponAnimation((unsigned char)id,14,(unsigned int)g_animationBuffer,(unsigned int)g_animObjectBuffer);
            ENTITY=saved;
        }
    } else if (!strcmp(op,"hit") && fields>=7) {
        // Port-only visual fixture: the hit response (flinch, hit-stop,
        // blood, wound) for enemy a at joint b with weapon slot c, shot from
        // the player's chest. No damage, no AI change.
        int index=(int)a,joint=(int)b;
        if (index>=0 && index<30 && g_EnemiesList[index].status_flags && g_EnemiesList[index].jointsStructs &&
            joint>=0 && joint<g_EnemiesList[index].jointCount) {
            Entity& e=g_EnemiesList[index];
            Entity* saved=ENTITY;ENTITY=&e;EntityComputeJointWorldMatrices(*(unsigned short*)&e.pad_ca);ENTITY=saved;
            const int* jt=e.jointsStructs[joint].world.t;
            const int* pt=g_playerEntity.scaMatrixData.localMatrix.t;
            float from[3]={(float)pt[0],(float)pt[1]-1350.0f,(float)pt[2]};
            const bool lethal=(fields>=8 && d==1);   // before the direction below shadows the operand
            HitShot shot={};
            shot.valid=true;shot.precise=true;shot.joint=joint;
            float d[3]={jt[0]-from[0],jt[1]-from[1],jt[2]-from[2]};
            float len=std::sqrt(d[0]*d[0]+d[1]*d[1]+d[2]*d[2]);
            for (int k=0;k<3;++k) {shot.dir[k]=d[k]/(len>1?len:1);shot.point[k]=jt[k]-shot.dir[k]*60.0f;}
            shot.distance=len;
            // A fourth field of 1 makes it lethal: the death branch (pool,
            // fall) runs as after a killing shot. Fixture only.
            if (lethal) e.health=-1;
            HitReaction_Impact(&e,(unsigned int)c,shot,false,false);
            dbg_printf("[gameplay-test] hit enemy=%d joint=%d weapon=%d at=(%d,%d,%d) lethal=%d\n",index,joint,(int)c,jt[0],jt[1],jt[2],lethal?1:0);
        }
    } else if (!strcmp(op,"fx") && fields>=8) {
        // Port-only effect fixture: kind a at (forward b, height c, right d)
        // from the player, along the player's facing.
        const int* t=g_playerEntity.scaMatrixData.localMatrix.t;
        float yaw=(g_playerEntity.directionAngle&4095)*(6.2831853f/4096.0f);
        float fwd[3]={std::cos(yaw),0,-std::sin(yaw)}, right[3]={std::sin(yaw),0,std::cos(yaw)};
        float p[3]={t[0]+fwd[0]*b+right[0]*d,t[1]-c,t[2]+fwd[2]*b+right[2]*d};
        float back[3]={-fwd[0],0,-fwd[2]},up[3]={0,-1,0};
        float floorY=(float)t[1];
        switch ((int)a) {
        case 1: ModernFx::BloodHit(p,back,1.0f,ModernFx::kBloodRed,floorY); break;
        case 2: ModernFx::BloodBurst(p,3.0f,ModernFx::kBloodRed,floorY); break;
        case 3: ModernFx::Sparks(p,back,2.0f,floorY); break;
        case 4: ModernFx::Smoke(p,300.0f,1.0f,3.0f); break;
        case 5: ModernFx::Fire(p,220.0f,6.0f,floorY); break;
        case 6: ModernFx::Explosion(p,1.0f,floorY); break;
        case 7: ModernFx::BloodHit(p,back,3.0f,ModernFx::kBloodGreen,floorY); break;
        case 8: {   // projection check: a glow marker on the player's head joint
            if (g_playerEntity.jointsStructs && g_playerEntity.jointCount>1) {
                const int* h=g_playerEntity.jointsStructs[1].world.t;
                float hp[3]={(float)h[0],(float)h[1],(float)h[2]};
                ModernFx::MuzzleFlash(hp,back,3.0f);
                p[0]=hp[0];p[1]=hp[1];p[2]=hp[2];
            }
            break;
        }
        }
        dbg_printf("[gameplay-test] fx kind=%d at=(%.0f,%.0f,%.0f)\n",(int)a,p[0],p[1],p[2]);
    } else if (!strcmp(op,"room-source") && fields>=5) {
        Room3D_SetSourceView(a!=0);
    } else if (!strcmp(op,"capture")) {
        snprintf(g_testShotName,sizeof(g_testShotName),"gameplay-%04d.ppm",sequence);
    } else if (strcmp(op,"inspect")) {
        dbg_printf("[gameplay-test] rejected seq=%d op=%s fields=%d\n",sequence,op,fields);
        return;
    }
    // Inspect closes only completed timing buckets; the current main_loop
    // token remains active and finishes normally after the governor.
    if (!strcmp(op,"inspect")) Profile_TickFlushCompleted();
    // The player died and the title's demo plays: whatever follows tests nothing.
    if (g_main_state_flags2 & MSF2_ATTRACT_DEMO) dbg_printf("[gameplay-test] seq=%d in the attract demo\n",sequence);
    dbg_printf("[gameplay-test] seq=%d op=%s stage=%u room=%02X player=(%d,%d,%d) yaw=%d weapon=%d behavior=%d ammo=%d\n",
        sequence,op,g_stageId+1,g_roomId,g_playerEntity.scaMatrixData.localMatrix.t[0],
        g_playerEntity.scaMatrixData.localMatrix.t[1],g_playerEntity.scaMatrixData.localMatrix.t[2],
        g_playerEntity.directionAngle,g_playerEntity.equippedWeaponId,g_playerEntity.action_behavior,
        g_EquippedItemId?((unsigned char*)g_ItemSlotsPointer)[g_EquippedItemId*2-1]:0);
    if (!strcmp(op,"inspect") || !strcmp(op,"capture")) {
        float floor=0;
        const int* t=g_playerEntity.scaMatrixData.localMatrix.t;
        const bool supported=Room3D_FindWalkFloor((float)t[0],(float)t[2],(float)t[1],&floor);
        dbg_printf("[gameplay-test] support=%d floor=%.1f root_delta=%.1f held=%u picked=%u selected=%u message_state=%u msgflags=%04X\n",
            supported?1:0,floor,t[1]-floor,(unsigned)g_TotalHeldItems,
            (unsigned)g_pickedItemId,(unsigned)g_selectedItemId,(unsigned)g_MessageStateCounter,(unsigned)g_message_flags);
        // Port-only: the enemies present, with their slot (a cluster room's
        // sit at 16..) and position in the player's frame.
        for (int i=0;i<30;++i) {
            const Entity& e=g_EnemiesList[i];
            if (!(e.status_flags&1) && e.health>=0) continue;
            dbg_printf("[gameplay-test] enemy slot=%d id=%u status=%02X health=%d pos=(%d,%d,%d) state=%u\n",i,(unsigned)e.id,(unsigned)e.status_flags,
                (int)e.health,e.scaMatrixData.localMatrix.t[0],e.scaMatrixData.localMatrix.t[1],e.scaMatrixData.localMatrix.t[2],(unsigned)e.state);
        }
        const unsigned char* slots=(const unsigned char*)g_ItemSlotsPointer;
        if (slots) for (unsigned i=0;i<(unsigned)g_TotalHeldItems && i<8;++i)
            dbg_printf("[gameplay-test] inventory slot=%u id=%02X quantity=%u\n",i,slots[i*2],slots[i*2+1]);
        dbg_printf("[gameplay-test] player animation=%u frame=%u behavior=%u state=%u grabbed=%u yaw=%d\n",
            g_playerEntity.animationId,g_playerEntity.animFrameId,
            g_playerEntity.action_behavior,g_playerEntity.action_state,
            g_playerEntity.isBeingAttackedFlag,g_playerEntity.directionAngle);
        float from[3],to[3];bool view=ModernCamera_GetView(from,to);
        float pitch=0;
        if (view) pitch=std::atan2(to[1]-from[1],std::sqrt((to[0]-from[0])*(to[0]-from[0])+(to[2]-from[2])*(to[2]-from[2])));
        dbg_printf("[gameplay-test] view=%d pitch=%.3f freeze=%d flags=%02X aimflags=%02X menu=%d lock=%d\n",
                   view?1:0,pitch,s_freezeEnemies?1:0,g_playerEntity.flags,g_playerEntity.weaponAimFlags,
                   g_openMenuFlag?1:0,(g_main_state_flags&MSF_CAMERA_LOCK)?1:0);
        if (view) {
            dbg_printf("[gameplay-test] camera from=(%.1f,%.1f,%.1f) to=(%.1f,%.1f,%.1f)\n",
                from[0],from[1],from[2],to[0],to[1],to[2]);
            for (int target=0;target<2;++target) {
                float head[3]={(float)g_playerEntity.position.x,
                    (float)g_playerEntity.position.y-(target==0?2700.0f:1500.0f),
                    (float)g_playerEntity.position.z};
                float dir[3]={from[0]-head[0],from[1]-head[1],from[2]-head[2]};
                float length=std::sqrt(dir[0]*dir[0]+dir[1]*dir[1]+dir[2]*dir[2]);
                if (length>1) {
                    for (int k=0;k<3;++k) dir[k]/=length;
                    dbg_printf("[gameplay-test] camera-sight target=%d length=%.1f shell=%.1f all=%.1f\n",
                        target,length,Room3D_Raycast(head,dir,length,1),Room3D_Raycast(head,dir,length,0));
                }
            }
        }
        int effects=0,projectiles=0;
        for (int i=0;i<64;++i) {
            Effect& effect=g_effectPool[i];if (!effect.animId) continue;
            ++effects;
            if (effect.animId==37 || effect.updateId==37 || effect.animId==43 ||
                effect.updateId==43 || effect.animId==45 || effect.updateId==45) ++projectiles;
        }
        dbg_printf("[gameplay-test] effects active=%d projectile_phases=%d\n",effects,projectiles);
    }
    for (int i=0;i<30;++i) {
        Entity& e=g_EnemiesList[i];if (!(e.status_flags&1)) continue;
        dbg_printf("[gameplay-test] enemy=%d type=%u health=%d state=%u hit=%u position=(%d,%d,%d) joints=%u\n",
            i,e.id,e.health,e.state,e.hit_state,e.scaMatrixData.localMatrix.t[0],
            e.scaMatrixData.localMatrix.t[1],e.scaMatrixData.localMatrix.t[2],e.jointCount);
    }
}
