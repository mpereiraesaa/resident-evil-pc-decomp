// Port addition; no original executable addresses.
//
// HunterMind: how a hunter hunts with the modern camera. It prowls, comes round
// the flank, sidesteps out of a gun's aim, and crouches with a snarl before it
// leaps. The swipe, the leap, the sidestep and the death blow are the
// original's. docs/ENEMY_AI.md.
#pragma once

// From hunter_state_run, before the original decides: true when it moved the
// hunter this tick; false when the original goes on, maybe with an attack
// chosen here.
bool HunterMind_Update(void);
// The side of the sidestep chosen here (1 or 3 as at Entity+0x185), else `rolled`.
unsigned char HunterMind_Side(unsigned char rolled);
// The leap's speed and rise: the original's, or those that land it on the player.
int HunterMind_LeapSpeed(int original);
int HunterMind_LeapRise(int original);
