// Port addition; no original executable addresses.
#pragma once
#include "Types.h"
// A full-session player for tools/play_session.py: reads a command file and
// answers with a pad word, so everything it does goes through the same input
// path as a controller. Dormant unless RE1_PLAYBOT names the command file.
bool PlayBot_Enabled(void);
bool PlayBot_Knife(void);          // the quick knife button (step `knife`)
// The raw pad word to merge for this tick; called once per pad update.
DWORD PlayBot_PadWord(void);
// Uncapped ticks, on request (long walks and dialogue).
bool PlayBot_Turbo(void);
// A room change the bot asked for, handed over once.
// at: x, z and angle to arrive at, or x < 0 for one of the room's own doors.
bool PlayBot_TakeRoomChange(int* stage, int* room, int at[3]);
// The right stick, while the bot aims; false leaves the real one alone.
bool PlayBot_RightStick(float* x, float* y);
