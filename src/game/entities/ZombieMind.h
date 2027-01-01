// Port addition; no original executable addresses.
//
// ZombieMind: how a zombie on its feet hunts with the modern camera, in place of
// zombie_walk1 / zombie_walk2 and the walking actions. Original motions, sounds
// and bite. docs/ENEMY_AI.md.
#pragma once

// From zombie_chase_player and zombie_random_chase: true when it moved the zombie
// this tick, false when the original does (classic view, stairs, scripts, falls).
bool ZombieMind_Update(void);
