// Profile.cpp - port addition: RE1_PROFILE=1 logs, every two seconds, the
// average milliseconds per presented frame spent in each ProfileSlot.
#include "Profile.h"
#include "../DebugPrint.h"
#include "../platform/platform.h"
#include <cstdlib>
#include <algorithm>
#include <cmath>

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
    return plat_monotonic_ms();
}

void Profile_Add(ProfileSlot slot, double ms)
{
    if (std::isfinite(ms) && ms >= 0) s_total[slot] += ms;
}

void Profile_Frame(void)
{
    if (!Profile_Enabled()) return;
    const double now = Profile_Now();
    if (!std::isfinite(now) || (s_previousFrame >= 0 && now < s_previousFrame)) return;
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

// main_loop is synchronous on the platform stack. A scheduled task can yield
// back to TaskScheduler_Update; no timer is stored on that task's yielding stack.
// These port-only process-lifetime counters have no original wipe/save address.
namespace {
enum TickClass { TICK_STABLE_ROOM, TICK_OTHER_CONTEXT, TICK_CONTEXT_CHANGE, TICK_EARLY, TICK_CLASSES };
enum TickMetric { TICK_PRE_GOVERNOR, TICK_GOVERNOR, TICK_TAIL, TICK_WHOLE, TICK_METRICS };
const char* const kTickClasses[] = {"stable_room", "other_context", "context_change", "early_completion"};
struct TickBucket {
    ProfileTickContext begin, end;
    unsigned category = 0, count = 0, boundaryPhase = 0;
    bool namedCapture = false, governorComplete = false, contextChanged = false;
    double sum[TICK_METRICS] = {}, maximum[TICK_METRICS] = {};
};
TickBucket s_tickBuckets[16];
unsigned s_tickBucketCount = 0, s_tickInvalid = 0, s_tickSessionInvalid = 0;
unsigned s_tickSessionCount[TICK_CLASSES][2] = {};
double s_tickSessionMaximum[TICK_CLASSES][2][TICK_METRICS] = {};
double s_tickWindowStart = 0;
bool s_tickWindowActive = false;
// Kept private. Standalone tests include this TU and replace only this clock;
// normal builds always use the existing portable steady wall clock.
double (*s_tickClock)() = Profile_Now;
void TickIncrement(unsigned& value) { if (value != ~0u) ++value; }
bool TickContextEqual(const ProfileTickContext& a, const ProfileTickContext& b) {
    return a.stage==b.stage && a.room==b.room && a.stateFlags==b.stateFlags &&
           a.gameActive==b.gameActive && a.stableRoom==b.stableRoom;
}
void TickObserveContext(ProfileTickSample& sample, const ProfileTickContext& context) {
    if (!TickContextEqual(sample.begin,context)) sample.contextChanged=true;
    sample.namedCapture=sample.namedCapture || context.namedCapture;
}
void TickFlush(const char* reason) {
    for (unsigned i=0;i<s_tickBucketCount;++i) {
        const TickBucket& b=s_tickBuckets[i];
        const double* session=s_tickSessionMaximum[b.category][b.namedCapture?1:0];
        dbg_printf("[profile-tick-wall] reason=%s class=%s values=avg/max named_capture=%s count=%u boundary_phase=%u governor_complete=%d context_changed=%d start=(stage:%u room:%02X game:%d eligible:%d flags:%08X) end=(stage:%u room:%02X game:%d eligible:%d flags:%08X) pre_governor_ms=%.3f/%.3f governor_render_present_pacing_ms=%.3f/%.3f post_governor_tail_ms=%.3f/%.3f whole_tick_ms=%.3f/%.3f session_class_count=%u session_count_saturated=%d session_class_max_ms=(%.3f,%.3f,%.3f,%.3f)\n",
            reason,kTickClasses[b.category],b.namedCapture?"observed":"not_observed",b.count,b.boundaryPhase,b.governorComplete?1:0,b.contextChanged?1:0,
            b.begin.stage,b.begin.room,b.begin.gameActive?1:0,b.begin.stableRoom?1:0,b.begin.stateFlags,
            b.end.stage,b.end.room,b.end.gameActive?1:0,b.end.stableRoom?1:0,b.end.stateFlags,
            b.sum[0]/b.count,b.maximum[0],b.sum[1]/b.count,b.maximum[1],b.sum[2]/b.count,b.maximum[2],b.sum[3]/b.count,b.maximum[3],
            s_tickSessionCount[b.category][b.namedCapture?1:0],s_tickSessionCount[b.category][b.namedCapture?1:0]==~0u?1:0,session[0],session[1],session[2],session[3]);
    }
    if (s_tickInvalid) dbg_printf("[profile-tick-invalid] window=%u session=%u reason=%s\n",s_tickInvalid,s_tickSessionInvalid,reason);
    for (unsigned i=0;i<s_tickBucketCount;++i) s_tickBuckets[i]=TickBucket();
    s_tickBucketCount=0;s_tickInvalid=0;
}
void TickInvalid() {
    TickIncrement(s_tickInvalid);TickIncrement(s_tickSessionInvalid);
    if ((s_tickSessionInvalid & (s_tickSessionInvalid-1))==0)
        dbg_printf("[profile-tick-invalid] session=%u reason=invalid_clock_or_phase\n",s_tickSessionInvalid);
}
}

void Profile_TickBegin(ProfileTickSample& sample, const ProfileTickContext& context)
{
    if (!Profile_Enabled()) return;
    if (sample.active) { sample.invalidSequence=true;return; }
    sample=ProfileTickSample();sample.active=true;sample.phase=1;
    sample.begin=context;sample.namedCapture=context.namedCapture;sample.start=s_tickClock();
}
void Profile_TickBeforeGovernor(ProfileTickSample& sample, const ProfileTickContext& context)
{
    if (!sample.active) return;
    if (sample.phase!=1) {sample.invalidSequence=true;return;}
    TickObserveContext(sample,context);sample.beforeGovernor=s_tickClock();sample.phase=2;
}
void Profile_TickAfterGovernor(ProfileTickSample& sample, const ProfileTickContext& context)
{
    if (!sample.active) return;
    if (sample.phase!=2) {sample.invalidSequence=true;return;}
    TickObserveContext(sample,context);sample.afterGovernor=s_tickClock();sample.phase=3;
}
void Profile_TickEnd(ProfileTickSample& sample, const ProfileTickContext& context, bool completed)
{
    if (!sample.active) return;
    const double end=s_tickClock();sample.active=false;TickObserveContext(sample,context);
    if (sample.invalidSequence || sample.phase<1 || sample.phase>3 || !std::isfinite(sample.start) || !std::isfinite(end) || end<sample.start ||
        (completed && sample.phase!=3) ||
        (sample.phase>=2 && (!std::isfinite(sample.beforeGovernor) || sample.beforeGovernor<sample.start || sample.beforeGovernor>end)) ||
        (sample.phase>=3 && (!std::isfinite(sample.afterGovernor) || sample.afterGovernor<sample.beforeGovernor || sample.afterGovernor>end))) {
        TickInvalid();return;
    }
    const double pre=sample.phase>=2?sample.beforeGovernor-sample.start:end-sample.start;
    const double governor=sample.phase>=2?(sample.phase>=3?sample.afterGovernor:end)-sample.beforeGovernor:0;
    const double tail=sample.phase>=3?end-sample.afterGovernor:0;
    const double metrics[]={pre,governor,tail,end-sample.start};
    for (double value:metrics) if (!std::isfinite(value)) {TickInvalid();return;}
    const unsigned category=!completed?TICK_EARLY:(sample.contextChanged?TICK_CONTEXT_CHANGE:
        (sample.begin.stableRoom && context.stableRoom?TICK_STABLE_ROOM:TICK_OTHER_CONTEXT));
    if (!s_tickWindowActive) {s_tickWindowStart=sample.start;s_tickWindowActive=true;}
    unsigned index=0;
    for (;index<s_tickBucketCount;++index) {
        const TickBucket& b=s_tickBuckets[index];
        if (b.category==category && b.namedCapture==sample.namedCapture && b.boundaryPhase==sample.phase && b.contextChanged==sample.contextChanged &&
            TickContextEqual(b.begin,sample.begin) && TickContextEqual(b.end,context)) break;
    }
    if (index==16) {TickFlush("context_capacity");s_tickWindowStart=sample.start;index=0;}
    if (index==s_tickBucketCount) {
        ++s_tickBucketCount;TickBucket& b=s_tickBuckets[index];b.begin=sample.begin;b.end=context;
        b.category=category;b.namedCapture=sample.namedCapture;b.governorComplete=sample.phase==3;b.boundaryPhase=sample.phase;b.contextChanged=sample.contextChanged;
    }
    TickBucket& bucket=s_tickBuckets[index];
    // The periodic window keeps this far below saturation in practice. Never
    // wrap a 32-bit counter or silently compute an average with a wrapped count.
    if (bucket.count==~0u) {TickInvalid();return;}
    for (unsigned i=0;i<TICK_METRICS;++i) if (!std::isfinite(bucket.sum[i]+metrics[i])) {TickInvalid();return;}
    ++bucket.count;
    TickIncrement(s_tickSessionCount[category][sample.namedCapture?1:0]);
    for (unsigned i=0;i<TICK_METRICS;++i) {
        bucket.sum[i]+=metrics[i];bucket.maximum[i]=std::max(bucket.maximum[i],metrics[i]);
        double& maximum=s_tickSessionMaximum[category][sample.namedCapture?1:0][i];maximum=std::max(maximum,metrics[i]);
    }
    if (end-s_tickWindowStart>=2000) {TickFlush("period");s_tickWindowStart=end;}
}

void Profile_TickFlushCompleted(void)
{
    if (!Profile_Enabled()) return;
    TickFlush("explicit_completed");
    s_tickWindowActive=false;
    s_tickWindowStart=0;
}
