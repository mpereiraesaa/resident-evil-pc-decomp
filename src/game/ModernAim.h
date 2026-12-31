// Port addition; no original executable addresses.
#pragma once
struct Entity;
struct HitShot;
bool ModernAim_Active(void);
void ModernAim_PrepareInput(void);
void ModernAim_ApplyPose(void);
// Select once per shot; uses camera sight ray followed by muzzle obstruction.
Entity* ModernAim_SelectTarget(unsigned int weaponId);
// A shot fired in a room with no enemies: wall impact only (visual, sound).
void ModernAim_EmptyRoomShot(unsigned int weaponId);
void ModernAim_DrawReticle(void);
// Effect slots capture their launch transform; later damage uses a swept
// world segment, independently of aim input or the current camera.
void ModernAim_RegisterEffect(int slot, const unsigned char* phases, unsigned int count);
bool ModernAim_HasDamageOverride(void);
// The quick knife: weapon damage to one enemy at a known body part.
void ModernAim_MeleeHit(Entity* enemy, int joint, const float point[3], const float dir[3], float distance);
// Delayed shotgun damage passes use the original captured blast.
bool ModernAim_HasShotgunBlast(unsigned int weaponId);
// -1 classic effect, 0 flying, 1 world impact, 2 actor impact.
int ModernAim_StepEffect(int slot, unsigned int weaponId);
// The ray hit that selected `enemy` for the damage call in progress (point,
// direction, joint). False when the last selection was another enemy.
bool ModernAim_LastShot(Entity* enemy, HitShot* out);
