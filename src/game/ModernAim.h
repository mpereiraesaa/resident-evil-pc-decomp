// Port addition; no original executable addresses.
#pragma once
struct Entity;
bool ModernAim_Active(void);
void ModernAim_PrepareInput(void);
void ModernAim_ApplyPose(void);
// Select once per shot; uses camera sight ray followed by muzzle obstruction.
Entity* ModernAim_SelectTarget(unsigned int weaponId);
void ModernAim_DrawReticle(void);
