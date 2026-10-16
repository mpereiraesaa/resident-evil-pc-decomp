// Profile.cpp - port addition: RE1_PROFILE=1 logs, every two seconds, the
// average milliseconds per presented frame spent in each ProfileSlot.
#include "Profile.h"
#include "../DebugPrint.h"
#include <chrono>
#include <cstdlib>
#include <algorithm>

namespace {
const char* const kNames[PROFILE_SLOTS] = { "camera", "room3d", "tmd", "present" };
double s_total[PROFILE_SLOTS];
int s_frames = 0;
double s_windowStart = -1.0;
double s_previousFrame = -1.0;
double s_frameTimes[512];
int s_frameTimeCount = 0;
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
    if (s_previousFrame >= 0.0 && s_frameTimeCount < 512)
        s_frameTimes[s_frameTimeCount++] = now - s_previousFrame;
    s_previousFrame = now;
    if (s_windowStart < 0.0) s_windowStart = now;
    ++s_frames;
    const double elapsed = now - s_windowStart;
    if (elapsed < 2000.0) return;
    dbg_printf("[profile] %.1f fps, ms/frame: camera %.2f room3d %.2f tmd %.2f present %.2f, other %.2f\n",
               s_frames * 1000.0 / elapsed, s_total[0] / s_frames, s_total[1] / s_frames,
               s_total[2] / s_frames, s_total[3] / s_frames,
               (elapsed - s_total[0] - s_total[1] - s_total[2] - s_total[3]) / s_frames);
    if (s_frameTimeCount) {
        std::sort(s_frameTimes, s_frameTimes + s_frameTimeCount);
        int slow = 0;
        for (int i = 0; i < s_frameTimeCount; ++i) if (s_frameTimes[i] > 25.0) ++slow;
        dbg_printf("[profile-frames] ms: p50 %.2f p95 %.2f p99 %.2f max %.2f, over25ms %d/%d\n",
                   s_frameTimes[(s_frameTimeCount - 1) * 50 / 100],
                   s_frameTimes[(s_frameTimeCount - 1) * 95 / 100],
                   s_frameTimes[(s_frameTimeCount - 1) * 99 / 100],
                   s_frameTimes[s_frameTimeCount - 1], slow, s_frameTimeCount);
        s_frameTimeCount = 0;
    }
    for (int i = 0; i < PROFILE_SLOTS; ++i) s_total[i] = 0.0;
    s_frames = 0;
    s_windowStart = now;
}
