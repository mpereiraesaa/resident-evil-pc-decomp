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
