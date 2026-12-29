// Profile.h - port addition: RE1_PROFILE=1 logs where frame time goes.
#pragma once

enum ProfileSlot {
    PROFILE_CAMERA,       // ModernCamera_Update (+ QA autopilot)
    PROFILE_ROOM3D,       // Room3D_Render
    PROFILE_TMD,          // FlushTmdObjects (characters, objects)
    PROFILE_PRESENT,      // MarniDX::Present
    PROFILE_SLOTS
};

bool   Profile_Enabled(void);
double Profile_Now(void);                       // milliseconds
void   Profile_Add(ProfileSlot slot, double ms);
void   Profile_Frame(void);                     // once per presented frame

// Times the enclosing scope into `slot` when RE1_PROFILE=1.
struct ProfileScope {
    ProfileSlot slot;
    double start;
    explicit ProfileScope(ProfileSlot s) : slot(s), start(Profile_Enabled() ? Profile_Now() : 0.0) {}
    ~ProfileScope() { if (Profile_Enabled()) Profile_Add(slot, Profile_Now() - start); }
};

// Port-only per-main_loop WALL durations, separate from presentation intervals.
// Boundaries are called on the platform caller stack, never on a task stack.
struct ProfileTickContext {
    unsigned stage = 0, room = 0, stateFlags = 0;
    bool gameActive = false, stableRoom = false, namedCapture = false;
};
struct ProfileTickSample {
    bool active = false, invalidSequence = false, contextChanged = false;
    bool namedCapture = false;
    unsigned phase = 0;
    double start = 0, beforeGovernor = 0, afterGovernor = 0;
    ProfileTickContext begin;
};
void Profile_TickBegin(ProfileTickSample& sample, const ProfileTickContext& context);
void Profile_TickBeforeGovernor(ProfileTickSample& sample, const ProfileTickContext& context);
void Profile_TickAfterGovernor(ProfileTickSample& sample, const ProfileTickContext& context);
void Profile_TickEnd(ProfileTickSample& sample, const ProfileTickContext& context,
                     bool completed = true);
// Reports only completed samples; never completes an in-flight token. Does not
// read a clock. Session class maxima survive; duplicate empty flushes are silent.
void Profile_TickFlushCompleted(void);
