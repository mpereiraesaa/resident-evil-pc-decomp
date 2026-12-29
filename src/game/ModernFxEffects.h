// Port addition; no original executable addresses.
//
// ModernFxEffects: draws the original effect pool's billboards (blood, muzzle
// flashes, gun smoke, flames, embers, explosions) with ModernFx particles.
// Only the drawing changes. Every slot keeps running its original behaviour
// (projectiles still fly and deal damage, timers and child spawns run as
// before); effect_submit_sprite is skipped for the slots ModernFx draws.
// Round impacts and rocket blasts are replaced as whole events at their
// source, and the billboards they spawn are hidden.
// Projectile bodies (type 8) and room-specific sprites keep their original art.
#pragma once

// Effect_CreateBillboard, for every slot it fills.
void ModernFxEffects_OnSpawn(int slot, unsigned char type, unsigned char group);

// effect_behavior_clone: the copy is drawn like its source.
void ModernFxEffects_OnClone(int dstSlot, int srcSlot);

// EffectActor_UpdateAndRender, in place of effect_submit_sprite: true when
// ModernFx draws this slot. (x, y, z) is the world position the sprite would
// draw at; positioned: it was computed this frame; running: game logic ran.
bool ModernFxEffects_Draw(int slot, int x, int y, int z, bool positioned, bool running);

// update_2d_effects, around each slot's update. Projectile billboards (type 8)
// a running effect spawns are a trail, drawn as smoke puffs; billboards a
// hidden event billboard spawns stay hidden.
void ModernFxEffects_SetUpdating(int slot);   // -1 when the loop is done

// An effect the room script put at a fixed place (a flame, a lamp, an item's
// glint): it is drawn as far over as the wall there moved (RoomSpace.h).
void ModernFxEffects_AttachToRoom(int slot);
void ModernFxEffects_RoomShift(int slot, int x, int z, int* dx, int* dz);

// The mirror pass: true when the slot's sprite is replaced.
bool ModernFxEffects_Owns(int slot);

// Whole-event replacements; billboards spawned until EndEvent are hidden.
enum { kFxEventExplosiveRound = 0, kFxEventFlameRound = 1, kFxEventRocket = 2 };
void ModernFxEffects_BeginEvent(int event, int x, int y, int z);
void ModernFxEffects_EndEvent(void);

// Around the billboard zombie_vomiting creates (type 0x20, a number other rooms
// give to sprites of their own): it is drawn as acid thrown along ENTITY's facing.
void ModernFxEffects_BeginSpit(void);

// The shotgun's shell-rack frame (the original plays the pump sound there):
// the spent hull leaves the ejection port now, not with the shot.
void ModernFxEffects_ShotgunPump(void);
// The player's fire frame (the original plays the shot there): a pistol's
// spent case leaves the port, once per shot.
void ModernFxEffects_PlayerFired(void);
// Every tick of a close-up framed by the room's `shot` rule: what the authored
// picture showed and the room cannot.
void ModernFxEffects_CloseUp(void);
