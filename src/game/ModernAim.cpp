// Port addition: crosshair-directed aiming against the current animated meshes.
#include "../Globals.h"
#include "../DebugPrint.h"
#include "ModernAim.h"
#include "HitReaction.h"
#include "ModernFx.h"
#include "ModernSfx.h"
#include "ModernReticle.h"
#include "ModernGameplayTest.h"
#include "entities/EntityCommon.h"
#include "ModernGameplayMath.h"
#include "TmdRenderer.h"
#include "../marni/Marni3DObject.h"
#include "../marni/MarniXInput.h"
#include <cstdlib>
#include <cstdint>

extern bool ModernCamera_Active(void);
extern bool ModernCamera_Cutscene(void);
extern bool ModernCamera_GetView(float from[3], float to[3]);
extern void ModernCamera_Kick(float up, float side);
extern float Room3D_Raycast(const float origin[3], const float dir[3], float limit, int which);
extern unsigned char apply_weapon_damage(unsigned int weaponId); // 0x0043c020
namespace {
using namespace ModernGeometry;
const float kPi=3.14159265358979f;
// Port-only state, not part of the original save/game-init block.
float s_pitch=0;
bool PlayerControlsAim() {
    return g_playerEntity.animationId==1 && g_playerEntity.isBeingAttackedFlag==0 &&
        g_playerEntity.health>=0 && g_playerEntity.action_behavior<200;
}
Vec3 From(const int t[3]) { return {(float)t[0],(float)t[1],(float)t[2]}; }
float WorldHit(Vec3 o, Vec3 d, float limit) {
    float origin[3]={o.x,o.y,o.z}, direction[3]={d.x,d.y,d.z};
    return Room3D_Raycast(origin,direction,limit,0);
}
// Raycast loaded renderer geometry in each joint's animated local space.
// Uses the same vertex buffers as HD/refined meshes; detached/hidden parts
// are excluded by the same flags as render_entity.
MATRIX s_keptPose[64];
float EntityHit(Entity* ent, Vec3 origin, Vec3 direction, float limit, int* part, bool keepPose=false) {
    if (!ent->jointsStructs || !ent->animHeader) return limit;
    // The per-frame sight test runs after the frame's poses were built (look-at,
    // hit flinch); it must hand them back untouched.
    const int kept=keepPose ? (ent->jointCount<64 ? ent->jointCount : 64) : 0;
    for (int j=0;j<kept;++j) s_keptPose[j]=ent->jointsStructs[j].world;
    Entity* saved=ENTITY;
    ENTITY=ent;
    EntityComputeJointWorldMatrices(*(unsigned short*)&ent->pad_ca);
    ENTITY=saved;
    for (int j=0;j<ent->jointCount;++j) {
        JointStruct& joint=ent->jointsStructs[j];
        if (!joint.anim_object || (joint.flags&1)==0) continue;
        unsigned int* object=(unsigned int*)joint.anim_object;
        if (object[4]!=0) continue; // complex room objects are not character parts
        BYTE* slot=(BYTE*)(uintptr_t)object[8];
        uintptr_t base=(uintptr_t)g_tmdObjectBuffer, p=(uintptr_t)slot;
        if (p<base || p>=base+TMD_CLEANUP_SLOT_COUNT*TMD_SLOT_STRIDE || (p-base)%TMD_SLOT_STRIDE) continue;
        int count=*(int*)(slot+0x4c0);
        if (count<0 || count>16) continue;
        MATRIX& m=joint.world;
        // Loaded viewport vertices already negate local Y. The GTE
        // stores world translations in Y-down and its rotation output in
        // Y-up (ApplyMatrix negates output Y). Match that convention here.
        Vec3 columns[3]={{m.m[0][0]/4096.0f,-m.m[1][0]/4096.0f,m.m[2][0]/4096.0f},
                         {m.m[0][1]/4096.0f,-m.m[1][1]/4096.0f,m.m[2][1]/4096.0f},
                         {m.m[0][2]/4096.0f,-m.m[1][2]/4096.0f,m.m[2][2]/4096.0f}};
        float determinant=Dot(columns[0],Cross(columns[1],columns[2]));
        if (std::fabs(determinant)<0.00001f) continue;
        Vec3 rows[3]={Cross(columns[1],columns[2])*(1/determinant),
                       Cross(columns[2],columns[0])*(1/determinant),
                       Cross(columns[0],columns[1])*(1/determinant)};
        Vec3 delta=origin-From(m.t);
        Vec3 o={Dot(rows[0],delta),Dot(rows[1],delta),Dot(rows[2],delta)};
        Vec3 d={Dot(rows[0],direction),Dot(rows[1],direction),Dot(rows[2],direction)};
        for (int k=0;k<count;++k) {
            CMarniViewport2* elem=(CMarniViewport2*)(slot+k*0x4c);
            const float* vb=(const float*)elem->m_pVertexBuffer;
            const WORD* ib=(const WORD*)elem->m_pIndexBuffer;
            int n=elem->m_primitiveType;
            if (!vb || !ib || (n!=3 && n!=4)) continue;
            // Match the renderer: packed three/four-index primitive lists.
            int stride=n;
            for (unsigned int f=0;f<elem->m_listCount;++f) {
                const WORD* ids=ib+f*stride;
                if (ids[0]>=elem->m_vertexCount || ids[1]>=elem->m_vertexCount || ids[2]>=elem->m_vertexCount || (n==4 && ids[3]>=elem->m_vertexCount)) continue;
                Vec3 v[4];
                for (int i=0;i<n;++i) { const float* a=vb+ids[i]*11; v[i]={a[0],a[1],a[2]}; }
                float hit=Triangle(o,d,v[0],v[1],v[2],limit);
                if (n==4) hit=Triangle(o,d,v[0],v[2],v[3],hit);
                if (hit<limit) {limit=hit; *part=j;}
            }
        }
    }
    for (int j=0;j<kept;++j) ent->jointsStructs[j].world=s_keptPose[j];
    return limit;
}
struct Hit { Entity* enemy; float distance; int part; };
struct Flight { bool active; int stage,room; MATRIX launch; Vec3 previous; int traceSteps; };
Flight s_flights[64]={};
struct ShotgunBlast {bool active;int stage,room;Vec3 muzzle,direction;float range,pitch;};
ShotgunBlast s_shotgun={};
unsigned int s_blastHit=0;   // enemies this shotgun blast has wounded
bool s_damageOverride=false;
Hit s_damageHit={NULL,0,-1};
// The ray that selected the current damage target (HitReaction reads it).
HitShot s_lastShot={};
void RememberShot(const Hit& hit,Vec3 origin,Vec3 dir) {
    s_lastShot={};
    if (!hit.enemy) return;
    Vec3 p=origin+dir*hit.distance;
    s_lastShot.valid=true;s_lastShot.precise=hit.part>=0;s_lastShot.joint=hit.part<0?0:hit.part;
    s_lastShot.point[0]=p.x;s_lastShot.point[1]=p.y;s_lastShot.point[2]=p.z;
    s_lastShot.dir[0]=dir.x;s_lastShot.dir[1]=dir.y;s_lastShot.dir[2]=dir.z;
    s_lastShot.distance=hit.distance;
}
Entity* s_lastShotEnemy=NULL;
Hit Trace(Vec3 origin, Vec3 dir, float limit, bool keepPose=false) {
    Hit result={NULL,WorldHit(origin,dir,limit),-1};
    for (int i=0;i<30;++i) {
        Entity* e=&g_EnemiesList[i];
        if (!(e->status_flags&1) || e->id>=NPC_ENTITIES_IDS || e->health<0) continue;
        // A Yawn still parked for its scene (0x80 on the head, slot 0) never raises
        // the range bits the original detectors ask for: it cannot be hit yet.
        if ((e->id==ENEMY_YAWN_1 || e->id==ENEMY_YAWN_2) && (g_EnemiesList[0].behavior_flags&0x80)) continue;
        int part=-1;
        float t=EntityHit(e,origin,dir,result.distance,&part,keepPose);
        if (t<result.distance) result={e,t,part};
    }
    return result;
}
}

bool ModernAim_Active(void) {
    return ModernCamera_Active() && !ModernCamera_Cutscene() &&
        // Only the normal player controller owns aim. Grab/hit animations
        // own their paired heading and must receive the original escape input.
        (g_PlayerDpadHeld&0x100) && PlayerControlsAim() &&
        WeaponFireIndex(g_playerEntity.equippedWeaponId)>=0;
}
void ModernAim_PrepareInput(void) {
    if (s_shotgun.active && (!ModernCamera_Active() || s_shotgun.stage!=g_stageId ||
        s_shotgun.room!=g_roomId || g_playerEntity.equippedWeaponId!=3 ||
        !PlayerControlsAim() ||
        g_playerEntity.action_behavior!=0x14)) s_shotgun.active=false;
    if (!ModernAim_Active()) {s_pitch=0;return;}
    float from[3],to[3];
    if (!ModernCamera_GetView(from,to)) return;
    Vec3 dir=Unit(Vec3{to[0]-from[0],to[1]-from[1],to[2]-from[2]});
    float yaw=std::atan2(-dir.z,dir.x);
    g_playerEntity.directionAngle=(short)((int)(yaw*4096/(2*kPi))&4095);
    s_pitch=std::atan2(dir.y,std::sqrt(dir.x*dir.x+dir.z*dir.z));
    g_playerEntity.weaponAimState=2; // preserve raise state, disable target lock
    g_playerEntity.unk_b8=0;
    g_playerEntity.weaponAimFlags=(g_playerEntity.weaponAimFlags&0x1f)|0x40;
    g_playerEntity.flags=(g_playerEntity.flags&0x1f)|0x40;
    // Camera handles directions while aiming; the original animation machine
    // sees neutral aim, keeping recoil/reload/weapon timings intact.
    g_PlayerDpadHeld&=~0x3f;
    g_PlayerDpadPressed&=~0x3f;
}
void ModernAim_ApplyPose(void) {
    if (!PlayerControlsAim()) return;
    bool capturedPose=!ModernAim_Active() && s_shotgun.active && g_playerEntity.equippedWeaponId==3 && g_playerEntity.action_behavior==0x14;
    if ((!ModernAim_Active() && !capturedPose) || !g_playerEntity.jointsStructs || g_playerEntity.jointCount<15 ||
        g_playerEntity.action_behavior<0x12 || g_playerEntity.action_behavior>0x1a) return;
    // Apply pitch in world space to torso/head/arms. Legs remain planted.
    // Base matrices are rebuilt every frame; never accumulate into animation data.
    JointStruct* joints=g_playerEntity.jointsStructs;
    Vec3 pivot=From(joints[0].world.t);
    float yaw=(g_playerEntity.directionAngle&4095)*(2*kPi/4096);
    Vec3 axis={std::sin(yaw),0,std::cos(yaw)};
    float pitch=capturedPose?s_shotgun.pitch:s_pitch;
    float c=std::cos(pitch),sn=std::sin(pitch);
    const int parts[]={0,1,9,10,11,12,13,14,15};
    for (int idx:parts) {
        if (idx>=g_playerEntity.jointCount) continue;
        MATRIX& m=joints[idx].world;
        auto rotate=[&](Vec3 v) {return v*c+Cross(axis,v)*sn+axis*(Dot(axis,v)*(1-c));};
        Vec3 t=pivot+rotate(From(m.t)-pivot);
        m.t[0]=(int)t.x; m.t[1]=(int)t.y; m.t[2]=(int)t.z;
        for (int col=0;col<3;++col) {
            Vec3 v=rotate({(float)m.m[0][col],-(float)m.m[1][col],(float)m.m[2][col]});
            m.m[0][col]=(short)v.x;m.m[1][col]=(short)-v.y;m.m[2][col]=(short)v.z;
        }
    }
}
namespace {
bool FireRay(unsigned int weaponId,Vec3* origin,Vec3* direction,float* limit=NULL,Hit* sightHit=NULL) {
    float from[3],to[3];
    if (!ModernCamera_GetView(from,to)) return false;
    const float range=weaponId==6 ? 6000.0f : 60000.0f;
    Vec3 camera={from[0],from[1],from[2]};
    Vec3 sight=Unit(Vec3{to[0]-from[0],to[1]-from[1],to[2]-from[2]});
    // Refresh the current weapon pose, including the continuous aim pitch.
    Entity* saved=ENTITY;ENTITY=(Entity*)&g_playerEntity;
    EntityComputeJointWorldMatrices(g_playerEntity.unk_ca);
    ModernAim_ApplyPose();ENTITY=saved;
    Vec3 muzzle=From(g_playerEntity.scaMatrixData.localMatrix.t)+Vec3{0,-2000,0};
    if (g_playerEntity.jointsStructs && g_playerEntity.jointCount>14) {
        MATRIX& hand=g_playerEntity.jointsStructs[14].world;
        muzzle=From(hand.t);
        int index=WeaponFireIndex(g_playerEntity.equippedWeaponId);
        if (index>=0 && index<14) {
            SVECTOR local={(short)g_weaponFireBillboard[index].x,(short)g_weaponFireBillboard[index].y,(short)g_weaponFireBillboard[index].z,0};
            VECTOR offset;ApplyMatrix(&hand,&local,&offset);
            muzzle=muzzle+Vec3{(float)offset.x,(float)offset.y,(float)offset.z};
        }
    }
    // Turning beside a wall can push the gun hand through it. The round still
    // leaves from the player's side, or it would strike that wall from behind.
    const Vec3 chest=From(g_playerEntity.scaMatrixData.localMatrix.t)+Vec3{0,-2000,0};
    const float arm=Length(muzzle-chest);
    if (arm>1.0f) {
        const Vec3 along=Unit(muzzle-chest);
        const float wall=WorldHit(chest,along,arm);
        if (wall<arm) muzzle=chest+along*(wall>40.0f?wall-40.0f:0.0f);
    }
    // The camera boom may sit outside a wall deliberately culled by the
    // renderer after entry. Begin sight testing at the muzzle depth plane,
    // keeping the same screen ray without treating walls behind the actor
    // as targets. The second ray still checks every muzzle obstruction.
    float sightStart=Dot(muzzle-camera,sight);
    if (sightStart<0) sightStart=0;
    Vec3 sightOrigin=camera+sight*sightStart;
    Hit target=Trace(sightOrigin,sight,range,sightHit!=NULL);
    if (sightHit) *sightHit=target;
    Vec3 point=sightOrigin+sight*target.distance;
    Vec3 delta=point-muzzle;
    *origin=muzzle;*direction=Unit(delta);
    if (limit) *limit=Length(delta)+20.0f;
    return true;
}
// A round that struck the room: plaster dust and the impact (sometimes a
// ricochet). Visual and sound only.
unsigned int s_ricochetSeed = 0x6d2b79f5u;
bool BulletWeapon(unsigned int w) { return (w>=2 && w<=5) || w==0x6f || w==0x70; }
void WallImpact(Vec3 origin, Vec3 dir, float distance, bool sound) {
    Vec3 p = origin + dir * distance;
    dbg_printf("[modern-aim] wall impact at=(%.0f,%.0f,%.0f)\n", p.x, p.y, p.z);
    float at[3] = {p.x, p.y, p.z}, n[3] = {-dir.x, -dir.y, -dir.z}, d[3] = {dir.x, dir.y, dir.z};
    const unsigned int w = g_playerEntity.equippedWeaponId;
    ModernFx::BulletHole(at, d, w==3 ? 0.6f : (w==4 || w==5) ? 1.4f : 1.0f);
    ModernFx::Dust(at, n, w==3 ? 0.5f : 1.0f);
    if (!sound) return;
    ModernSfx::Play(ModernSfx::kWallHit, at, 1.0f, 0);
    s_ricochetSeed ^= s_ricochetSeed << 13; s_ricochetSeed ^= s_ricochetSeed >> 17; s_ricochetSeed ^= s_ricochetSeed << 5;
    if (s_ricochetSeed % 4 == 0) ModernSfx::Play(ModernSfx::kRicochet, at, 1.0f, 0.02f);
}
// The shot actually fired: the sight ray, strayed inside the reticle's
// current spread (ModernReticle focus), then the reticle kicks open. A
// focused reticle (spread 0) puts the round exactly on the laser dot.
unsigned int s_spreadSeed = 0x9e3779b9u;
float SpreadRandom() {
    s_spreadSeed ^= s_spreadSeed << 13; s_spreadSeed ^= s_spreadSeed >> 17; s_spreadSeed ^= s_spreadSeed << 5;
    return (s_spreadSeed >> 8) * (1.0f / 16777216.0f);
}
bool ShotRay(unsigned int weaponId, Vec3* origin, Vec3* direction, float* limit) {
    if (!FireRay(weaponId,origin,direction,limit)) return false;
    const float spread=ModernReticle::SpreadRadians(weaponId);
    if (limit) {
        // the laser dot: where an unstrayed round lands
        Vec3 dot=*origin+*direction*(*limit-20.0f);
        dbg_printf("[modern-aim] fire weapon=%u dot=(%.0f,%.0f,%.0f) spread=%.4f\n",weaponId,dot.x,dot.y,dot.z,spread);
    }
    if (spread>0.0001f) {
        Vec3 d=*direction;
        Vec3 u=Unit(Cross(d,std::fabs(d.y)<0.9f ? Vec3{0,1,0} : Vec3{1,0,0})), v=Cross(d,u);
        const float r=std::tan(spread)*std::sqrt(SpreadRandom()), a=SpreadRandom()*2*kPi;
        *direction=Unit(d+u*(r*std::cos(a))+v*(r*std::sin(a)));
        // a strayed round is no longer bound to the sight point's distance
        if (limit) *limit=weaponId==6 ? 6000.0f : 60000.0f;
        dbg_printf("[modern-aim] spread weapon=%u angle=%.4f offset=%.4f\n",weaponId,spread,r);
    }
    ModernReticle::Fired(weaponId);
    // recoil: the view kicks up (ModernCamera), the pad thumps
    struct Recoil { float up, side, low, high; int ms; };
    const Recoil r = weaponId==3 ? Recoil{0.075f,0.012f,0.85f,0.5f,190} :
                     (weaponId==4 || weaponId==5) ? Recoil{0.095f,0.015f,0.7f,0.65f,170} :
                     weaponId==10 ? Recoil{0.06f,0.01f,1.0f,0.9f,320} :
                     (weaponId>=7 && weaponId<=9) ? Recoil{0.05f,0.008f,0.55f,0.35f,140} :
                     weaponId==6 ? Recoil{0,0,0.2f,0.1f,60} :
                     weaponId==0x70 ? Recoil{0.012f,0.006f,0.25f,0.3f,50} :
                     Recoil{0.03f,0.008f,0.18f,0.4f,80};
    ModernCamera_Kick(r.up*(0.85f+0.3f*SpreadRandom()),r.side*(SpreadRandom()*2-1));
    MarniXInput::Rumble(r.low,r.high,r.ms);
    return true;
}
void HitFlags(const Hit& hit) {
    bool zombie=hit.enemy && (hit.enemy->id==ENEMY_ZOMBIE || hit.enemy->id==ENEMY_ZOMBIE_NAKED || hit.enemy->id==ENEMY_ZOMBIE_VARIANT);
    // Match the actual original height test, not its old up/down comments:
    // auto_aim_pitch_update (0x0045a370) assigns 0x80 to smaller world Y
    // (above the muzzle), 0x20 to larger Y (below it), and 0x40 to level.
    // The zombie rig has head 2, arms 3..8, legs 9..14. Its leg-explosion
    // handler (0x00437050) also addresses joints 10/11 at +0x4d8/+0x554.
    unsigned char direction=0x40;
    if (zombie && hit.part==2) direction=0x80;
    else if (zombie && hit.part>=9 && hit.part<=14) direction=0x20;
    g_playerEntity.flags=(g_playerEntity.flags&0x1f)|direction;
    g_playerDisplacement=(int)hit.distance;
}
}
bool ModernAim_HasDamageOverride(void) {return s_damageOverride;}
void ModernAim_MeleeHit(Entity* enemy, int joint, const float point[3], const float dir[3], float distance) {
    s_lastShot={};
    s_lastShot.valid=s_lastShot.precise=true;s_lastShot.joint=joint;s_lastShot.distance=distance;
    for (int k=0;k<3;++k) {s_lastShot.point[k]=point[k];s_lastShot.dir[k]=dir[k];}
    const unsigned char flags=g_playerEntity.flags;
    s_damageOverride=true;s_damageHit={enemy,distance,joint};
    apply_weapon_damage(1);
    s_damageOverride=false;g_playerEntity.flags=flags;
}
bool ModernAim_LastShot(Entity* enemy,HitShot* out) {
    if (!enemy || enemy!=s_lastShotEnemy || !s_lastShot.valid) return false;
    *out=s_lastShot;
    return true;
}
bool ModernAim_HasShotgunBlast(unsigned int weaponId) {
    unsigned int frame=g_playerEntity.animation_frame_id;
    return PlayerControlsAim() && weaponId==3 && s_shotgun.active && s_shotgun.stage==g_stageId && s_shotgun.room==g_roomId &&
        g_playerEntity.equippedWeaponId==3 && g_playerEntity.action_behavior==0x14 && (frame==7 || frame==9);
}
Entity* ModernAim_SelectTarget(unsigned int weaponId) {
    if (s_damageOverride) {HitFlags(s_damageHit);s_lastShotEnemy=s_damageHit.enemy;return s_damageHit.enemy;}
    Vec3 muzzle,direction;
    float range;
    if (ModernAim_HasShotgunBlast(weaponId)) {
        muzzle=s_shotgun.muzzle;direction=s_shotgun.direction;range=s_shotgun.range;
    } else {
        // shotgun passes 7 and 9 reuse the blast captured on pass 5
        if (weaponId!=3 || g_playerEntity.animation_frame_id==5) {
            if (!ShotRay(weaponId,&muzzle,&direction,&range)) return NULL;
        } else if (!FireRay(weaponId,&muzzle,&direction,&range)) return NULL;
        if (weaponId==3 && g_playerEntity.animation_frame_id==5) {
            s_blastHit=0;
            HitReaction_Noise();
            s_shotgun={true,g_stageId,g_roomId,muzzle,direction,range,s_pitch};
            ModernGameplayTest_OnShotLaunch();
        }
    }
    Hit hit={NULL,range,-1};
    Vec3 hitDir=direction;
    if (weaponId!=3) {
        if (BulletWeapon(weaponId)) HitReaction_Noise();
        hit=Trace(muzzle,direction,range);
        if (!hit.enemy && hit.distance<range && BulletWeapon(weaponId)) WallImpact(muzzle,direction,hit.distance,true);
    }
    if (weaponId==3) {
        // The original blast has three damage passes (frames 5, 7, 9).
        // Give each pass a different strip of the shot cone: centre, left,
        // right. Three vertical rays per strip provide nine pellet samples
        // without adding damage callbacks or changing ammo/recoil timings.
        float spread=g_playerEntity.animation_frame_id==7?-0.07f:
                     g_playerEntity.animation_frame_id==9?0.07f:0.0f;
        Vec3 side=Unit(Cross(direction,{0,1,0})),vertical=Unit(Cross(side,direction));
        Hit selected={NULL,range,-1};bool selectedDamageable=false;
        Vec3 selectedDir=direction;
        int landed[30]={};
        for (int pellet=-1;pellet<=1;++pellet) {
            Vec3 pelletDir=Unit(direction+side*spread+vertical*(pellet*0.026f));
            Hit sample=Trace(muzzle,pelletDir,range);
            // every strip pocks the wall; the first pass carries the sound
            if (!sample.enemy && sample.distance<range)
                WallImpact(muzzle,pelletDir,sample.distance,pellet==0 && g_playerEntity.animation_frame_id==5);
            const int slot=sample.enemy ? (int)(sample.enemy-g_EnemiesList) : 0;
            // one blast wounds each enemy once, by the strip that reaches it first
            bool damageable=sample.enemy && HitReaction_CanHit(sample.enemy,weaponId) && !(s_blastHit>>slot&1);
            if (sample.enemy) {
                ++landed[slot];
                // every pellet that lands bleeds, whichever one deals the damage
                RememberShot(sample,muzzle,pelletDir);
                HitReaction_PelletBlood(sample.enemy,s_lastShot);
            }
            // Every pellet stops at its nearest obstruction. Another pellet
            // can pass beside a reacting actor and strike a different target.
            if (sample.enemy && ((!selected.enemy) || (damageable && !selectedDamageable) ||
                (damageable==selectedDamageable && sample.enemy==selected.enemy && HitReaction_IsHeadJoint(sample.enemy,sample.part) &&
                 !HitReaction_IsHeadJoint(selected.enemy,selected.part)) ||
                (damageable==selectedDamageable && !(sample.enemy==selected.enemy && HitReaction_IsHeadJoint(selected.enemy,selected.part)) &&
                 sample.distance<selected.distance))) {
                selected=sample;selectedDamageable=damageable;selectedDir=pelletDir;
            }
        }
        if (selected.enemy && !selectedDamageable) selected={NULL,selected.distance,-1};
        if (selected.enemy) {
            const int slot=(int)(selected.enemy-g_EnemiesList);
            s_blastHit|=1u<<slot;
            HitReaction_SetPellets(landed[slot]);
        }
        hit=selected;hitDir=selectedDir;
        dbg_printf("[modern-aim] shotgun frame=%u strip=%.2f rays=3\n",g_playerEntity.animation_frame_id,spread);
    }
    HitFlags(hit);
    RememberShot(hit,muzzle,hitDir);s_lastShotEnemy=hit.enemy;
    dbg_printf("[modern-aim] shot weapon=%u enemy=%d joint=%d distance=%.0f flags=%02X\n",
        weaponId,hit.enemy?(int)(hit.enemy-g_EnemiesList):-1,hit.part,hit.distance,g_playerEntity.flags);
    return hit.enemy;
}
void ModernAim_EmptyRoomShot(unsigned int weaponId) {
    // apply_weapon_damage returns before target selection when the room has
    // no enemies; the round still strikes the room.
    if (!ModernAim_Active() || !BulletWeapon(weaponId)) return;
    if (weaponId==3 && g_playerEntity.animation_frame_id!=5) return;
    Vec3 muzzle,direction;float range;
    if (!ShotRay(weaponId,&muzzle,&direction,&range)) return;
    if (weaponId!=3) {
        Hit hit=Trace(muzzle,direction,range);
        if (hit.distance<range) WallImpact(muzzle,direction,hit.distance,true);
        return;
    }
    // the whole blast at once: the same nine pellets as the three damage strips
    Vec3 side=Unit(Cross(direction,{0,1,0})),vertical=Unit(Cross(side,direction));
    for (int strip=-1;strip<=1;++strip)
        for (int pellet=-1;pellet<=1;++pellet) {
            Vec3 pelletDir=Unit(direction+side*(strip*0.07f)+vertical*(pellet*0.026f));
            Hit hit=Trace(muzzle,pelletDir,range);
            if (hit.distance<range) WallImpact(muzzle,pelletDir,hit.distance,strip==0 && pellet==0);
        }
}
void ModernAim_RegisterEffect(int slot,const unsigned char* phases,unsigned int count) {
    if (slot<0 || slot>=64) return;
    Flight& flight=s_flights[slot];flight.active=false;
    Effect& effect=g_effectPool[slot];
    // Trails/impact children must not borrow a launch matrix from a pool
    // slot that can be recycled for the next shot before they expire.
    for (int i=0;i<64;++i) {
        if (effect.spriteInfo==(int)&s_flights[i].launch) {
            flight.launch=s_flights[i].launch;effect.spriteInfo=(int)&flight.launch;
            return;
        }
    }
    if (!ModernAim_Active() || !phases || count>256) return;
    if (!g_playerEntity.jointsStructs ||
        (effect.spriteInfo!=(int)&g_playerEntity.jointsStructs[14].world &&
         effect.spriteInfo!=(int)&g_playerEntity.scaMatrixData.localMatrix)) return;
    bool projectile=false;SVECTOR velocity={0,0,0,0};
    for (unsigned int i=0;i<count;++i) {
        const unsigned char* p=phases+i*24;
        bool damagePhase=p[0]==37 || p[1]==37 || p[0]==43 || p[1]==43 || p[0]==45 || p[1]==45;
        if (damagePhase) projectile=true;
        if (damagePhase && !velocity.x && !velocity.y && !velocity.z) {
            velocity.x=*(const short*)(p+16);velocity.y=*(const short*)(p+18);velocity.z=*(const short*)(p+20);
        }
    }
    if (!projectile) return;
    Vec3 muzzle,direction;
    float launchRange;
    if (!ShotRay(g_playerEntity.equippedWeaponId,&muzzle,&direction,&launchRange)) return;
    flight.launch=*(MATRIX*)(uintptr_t)effect.spriteInfo;
    // The original phase velocities remain intact. Rotate their launch
    // frame toward the camera-selected point and retain that frame in flight.
    MATRIX yaw=g_identityMatrixData;RotMatrixY(effect.yaw,&yaw);
    SVECTOR local;ApplyMatrixSV(&yaw,&velocity,&local);
    VECTOR world;ApplyMatrix(&flight.launch,&local,&world);
    Vec3 forward=Unit({(float)world.x,(float)world.y,(float)world.z});
    float cosine=Dot(forward,direction);
    Vec3 axis=Cross(forward,direction);float sine=Length(axis);
    if (sine>0.00001f) {
        axis=axis*(1/sine);
        for (int col=0;col<3;++col) {
            Vec3 v={(float)flight.launch.m[0][col],-(float)flight.launch.m[1][col],(float)flight.launch.m[2][col]};
            v=v*cosine+Cross(axis,v)*sine+axis*(Dot(axis,v)*(1-cosine));
            flight.launch.m[0][col]=(short)v.x;flight.launch.m[1][col]=(short)-v.y;flight.launch.m[2][col]=(short)v.z;
        }
    }
    SVECTOR offset={effect.localOffsetX,effect.localOffsetY,effect.localOffsetZ,0};
    VECTOR rotated;ApplyMatrix(&flight.launch,&offset,&rotated);
    flight.launch.t[0]=(int)muzzle.x-rotated.x;flight.launch.t[1]=(int)muzzle.y-rotated.y;flight.launch.t[2]=(int)muzzle.z-rotated.z;
    effect.spriteInfo=(int)&flight.launch;
    effect.posX=(short)muzzle.x;effect.posY=(short)muzzle.y;effect.posZ=(short)muzzle.z;
    flight.traceSteps=0;flight.previous=muzzle;flight.stage=g_stageId;flight.room=g_roomId;flight.active=true;
    dbg_printf("[modern-aim] launch slot=%d weapon=%u origin=(%.0f,%.0f,%.0f) direction=(%.3f,%.3f,%.3f)\n",slot,g_playerEntity.equippedWeaponId,muzzle.x,muzzle.y,muzzle.z,direction.x,direction.y,direction.z);
    ModernGameplayTest_OnShotLaunch();
}
int ModernAim_StepEffect(int slot,unsigned int weaponId) {
    if (slot<0 || slot>=64) return -1;
    Flight& flight=s_flights[slot];
    if (!flight.active || flight.stage!=g_stageId || flight.room!=g_roomId) return -1;
    Effect& effect=g_effectPool[slot];
    Vec3 position={(float)effect.posX,(float)effect.posY,(float)effect.posZ};
    Vec3 delta=position-flight.previous;float distance=Length(delta);
    if (std::getenv("RE1_GAMEPLAY_TEST_FILE") && flight.traceSteps++<4)
        dbg_printf("[gameplay-test] projectile step slot=%d weapon=%u from=(%.0f,%.0f,%.0f) to=(%.0f,%.0f,%.0f) distance=%.0f\n",slot,weaponId,flight.previous.x,flight.previous.y,flight.previous.z,position.x,position.y,position.z,distance);
    if (distance<0.01f) return 0;
    Vec3 direction=delta*(1/distance);
    Hit hit=Trace(flight.previous,direction,distance+0.01f);
    if (hit.distance>=distance+0.01f) {flight.previous=position;return 0;}
    position=flight.previous+direction*hit.distance;
    effect.posX=(short)position.x;effect.posY=(short)position.y;effect.posZ=(short)position.z;
    flight.active=false;
    if (hit.enemy) {
        unsigned char flags=g_playerEntity.flags;
        RememberShot(hit,flight.previous,direction);
        s_damageOverride=true;s_damageHit=hit;
        apply_weapon_damage(weaponId);
        s_damageOverride=false;g_playerEntity.flags=flags;
    }
    dbg_printf("[modern-aim] projectile impact slot=%d weapon=%u enemy=%d joint=%d position=(%.0f,%.0f,%.0f)\n",slot,weaponId,hit.enemy?(int)(hit.enemy-g_EnemiesList):-1,hit.part,position.x,position.y,position.z);
    ModernGameplayTest_OnProjectileImpact(weaponId);
    return hit.enemy?2:1;
}
void ModernAim_DrawReticle(void) {
    if (!ModernAim_Active()) return;
    if (ModernReticle::Enabled()) {
        // The renderer draws the reticle where this point projects (the
        // camera's centre ray).
        unsigned int weapon=g_playerEntity.equippedWeaponId;
        Vec3 muzzle,direction;float limit;Hit sight={NULL,0,-1};
        if (!FireRay(weapon,&muzzle,&direction,&limit,&sight)) return;
        Vec3 point=muzzle+direction*(limit-20.0f);
        float p[3]={point.x,point.y,point.z};
        ModernReticle::Aim(weapon,p,sight.enemy!=NULL,(g_playerEntity.directionAngle&4095)*(2*kPi/4096),s_pitch);
        return;
    }
    // Game-space centre agrees with the modern camera's centre ray in both
    // 4:3 and native-wide presentation. Queue above the scene through draw_rect.
    auto bar=[](int x,int y,int w,int h) {
        auto r=g_rect;r.textureId=0;r.x=x+160-g_ScreenOffsetX;r.y=y+120-g_ScreenOffsetY;r.w=w;r.h=h;
        r.r=240;r.g=240;r.b=240;draw_rect(&r,0,0);
    };
    bar(-7,-1,4,2);bar(3,-1,4,2);bar(-1,-7,2,4);bar(-1,3,2,4);
}
