// Port addition; no original executable addresses.
//
// ModernMelee: the quick knife. A button of its own (F, LB / L1) slashes with
// the knife whatever weapon is in hand; the gun is back in the hand after it.
//   - The original knife motions and sounds are used; the weapon file is
//     swapped live, as the inventory does.
//   - The slash turns to the nearest enemy in front, steps in a little and
//     hits every body the blade reaches, on the body part nearest to it.
//   - In a zombie's grip it stabs the zombie, which lets go at once.
// Only with the modern camera; [Input] QuickKnife=0 turns it off.
#pragma once
typedef unsigned char ModernMeleeByte;

bool ModernMelee_Enabled(void);
void ModernMelee_SetButton(bool held);      // InputSystem, every pad read
bool ModernMelee_TryStart(void);            // player control: true when a slash began
bool ModernMelee_Control(void);             // knife state machine: true when handled here
bool ModernMelee_Active(void);              // the quick knife is out
void ModernMelee_Swing(void);               // the slash's hit frames
bool ModernMelee_PlaySound(int id);         // knife sounds while the gun's bank stays loaded
void ModernMelee_Update(void);              // every player update: puts the gun back after an interruption
bool ModernMelee_BreakGrip(void);           // zombie grip: true on the frame it is stabbed
void ModernMelee_SetWeapon(ModernMeleeByte id);  // weapon model and motions, live
