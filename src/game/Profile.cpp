// Profile.cpp - port addition: RE1_PROFILE=1 logs, every two seconds, the
// average milliseconds per presented frame spent in each ProfileSlot.
#include "Profile.h"
#include "../DebugPrint.h"
#include <chrono>
#include <cstdlib>

namespace {
const char* const kNames[PROFILE_SLOTS] = { "camera", "room3d", "tmd", "present" };
double s_total[PROFILE_SLOTS];
int s_frames = 0;
double s_windowStart = -1.0;
}

bool Profile_Enabled(void)
{
    static const char* value = std::getenv("RE1_PROFILE");
    static const bool enabled = value != nullptr && value[0] == '1';
    return enabled;
}

double Profile_Now(void)
{
    using namespace std::chrono;
    return duration<double, std::milli>(steady_clock::now().time_since_epoch()).count();
}

void Profile_Add(ProfileSlot slot, double ms) { s_total[slot] += ms; }

void Profile_Frame(void)
{
    if (!Profile_Enabled()) return;
    const double now = Profile_Now();
    if (s_windowStart < 0.0) s_windowStart = now;
    ++s_frames;
    const double elapsed = now - s_windowStart;
    if (elapsed < 2000.0) return;
    dbg_printf("[profile] %.1f fps, ms/frame: camera %.2f room3d %.2f tmd %.2f present %.2f, other %.2f\n",
               s_frames * 1000.0 / elapsed, s_total[0] / s_frames, s_total[1] / s_frames,
               s_total[2] / s_frames, s_total[3] / s_frames,
               (elapsed - s_total[0] - s_total[1] - s_total[2] - s_total[3]) / s_frames);
    for (int i = 0; i < PROFILE_SLOTS; ++i) s_total[i] = 0.0;
    s_frames = 0;
    s_windowStart = now;
}
