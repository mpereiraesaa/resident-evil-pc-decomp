// Port addition; no original executable addresses.
//
// HitReaction: dynamic, location-based hit response layered on the original
// damage code (WeaponDamage.cpp apply_weapon_damage).
//   - Where the shot landed (ModernAim's per-joint ray hit, or a body part
//     derived from the original aim height in classic/auto-aim play) picks a
//     zone: head, torso, arms, legs.
//   - Zone damage multipliers apply to precise (crosshair) hits.
//   - Per-zone stagger meters, built by damage x weapon impact and draining
//     over time, decide whether the hit plays one of the ORIGINAL reactions
//     (head stagger, body stagger, leg drop) or only a flinch, so enemies keep
//     coming through light fire and buckle under concentrated or heavy fire.
//     Lethal hits and hits while the player is grabbed always use the original.
//   - Every hit gets a procedural flinch on the struck bone chain (pushed
//     along the shot), a short hit-stop on the enemy's displayed pose, and
//     ModernFx blood (spray, mist, wound, splats, pools) replacing the
//     original blood billboards.
// The enemy AI and animation data are unchanged; poses are modified only
// while render_entity queues the model, then restored.
#pragma once

struct Entity;

struct HitShot {
    bool valid;
    bool precise;          // crosshair ray hit on a real joint
    int joint;
    float point[3];        // world, Y down
    float dir[3];          // unit, shot direction
    float distance;
};

bool HitReaction_Enabled(void);

// Fill `shot` for a hit without a ray (classic auto-aim, knife): a joint in
// the zone the original aim height selects, the shot from the player.
void HitReaction_ClassicShot(Entity* enemy, unsigned int weaponAdj, HitShot* shot);

// Before damage: adjusts the damage (zone multiplier) and the aim-height
// flags that select the original reaction. Returns false when this hit
// should only flinch (no reaction state).
bool HitReaction_Decide(Entity* enemy, unsigned int weaponAdj, const HitShot& shot,
                        short* damage, unsigned char* aimFlags);

// After damage: flinch, hit-stop, blood. headExploded: the original
// point-blank head explosion fired.
void HitReaction_Impact(Entity* enemy, unsigned int weaponAdj, const HitShot& shot,
                        bool reacted, bool headExploded);

// A precise (crosshair ray) hit on the head joint of its rig. The original
// blows heads off by aim height; with real hit points only a head hit does.
bool HitReaction_IsHeadShot(const Entity* enemy, const HitShot& shot);

// Extra shotgun pellets that struck an enemy (visual only).
void HitReaction_PelletBlood(Entity* enemy, const HitShot& shot);

// render_entity: pose the queued model with the flinch / hit-stop, then
// restore the joint matrices the game owns.
void HitReaction_PushPose(Entity* ent);
void HitReaction_PopPose(Entity* ent);

void HitReaction_Reset(void);
