// Headless 32-bit console probe linked to unmodified production Profile.cpp.
#include "../../src/game/Profile.h"
#include "../../src/platform/platform.h"
#include <cstdio>
#include <cstdlib>
#include <cstring>
#include <cstddef>
#include <cfloat>
#include <chrono>
#ifdef _WIN32
#include <windows.h>
#endif
#ifdef PROFILE_PROBE_REAL_PLATFORM
DWORD g_CachedWaveOutVolume=0;
#endif
static unsigned retained=0, invalid=0, reports=0;
static unsigned observed=0,sequenceBad=0,nonfiniteBad=0,startAfterEnd=0,beforeAfterEnd=0,afterAfterEnd=0,storedOrderBad=0;
static double mostNegativeGap=0;
void ProfileProbeRejected(const ProfileTickSample& s,long double end){
    ++observed;
    if(s.invalidSequence || s.phase!=3)++sequenceBad;
    if(!__builtin_isfinite(s.start)||!__builtin_isfinite(s.beforeGovernor)||!__builtin_isfinite(s.afterGovernor)||!__builtin_isfinite(end))++nonfiniteBad;
    if((long double)s.start>end)++startAfterEnd;
    if((long double)s.beforeGovernor>end)++beforeAfterEnd;
    if((long double)s.afterGovernor>end)++afterAfterEnd;
    if(s.beforeGovernor<s.start || s.afterGovernor<s.beforeGovernor)++storedOrderBad;
    double gap=(double)(end-(long double)s.afterGovernor);if(gap<mostNegativeGap)mostNegativeGap=gap;
}
void ParseProfileLine(const char* value){
    if(std::strstr(value,"[profile-tick-wall]")){
        const char* count=std::strstr(value," count=");if(count)retained+=(unsigned)std::strtoul(count+7,nullptr,10);++reports;
    }
    if(std::strstr(value,"[profile-tick-invalid]")){
        const char* count=std::strstr(value,"window=");if(count)invalid+=(unsigned)std::strtoul(count+7,nullptr,10);
    }
}
#ifndef PROFILE_PROBE_REAL_PLATFORM
BOOL plat_is_debugger_present(){return TRUE;}
void plat_debug_output(const char* value){ParseProfileLine(value);}
DWORD plat_env_get(const char*,char*,DWORD){return 0;}
#endif
static void PauseTail(){const double start=Profile_Now();while(Profile_Now()-start<.02){}}
void ProfileGlobalsLayout(unsigned* out);
int main(int argc,char** argv){
    const bool delay=argc>1 && std::strcmp(argv[1],"delay")==0;
    const bool off=argc>1 && std::strcmp(argv[1],"off")==0;
#ifdef _WIN32
    _putenv_s("RE1_PROFILE",off?"0":"1");
#ifdef PROFILE_PROBE_REAL_PLATFORM
    _putenv_s("RE1_DEBUGLOG","1");
#endif
#else
    setenv("RE1_PROFILE",off?"0":"1",1);
#ifdef PROFILE_PROBE_REAL_PLATFORM
    setenv("RE1_DEBUGLOG","1",1);
#endif
#endif
    const unsigned direct[]={sizeof(ProfileTickSample),alignof(ProfileTickSample),sizeof(ProfileTickContext),alignof(ProfileTickContext),
        offsetof(ProfileTickSample,phase),offsetof(ProfileTickSample,start),offsetof(ProfileTickSample,beforeGovernor),offsetof(ProfileTickSample,afterGovernor),offsetof(ProfileTickSample,begin),
        offsetof(ProfileTickContext,stateFlags),offsetof(ProfileTickContext,gameActive),offsetof(ProfileTickContext,namedCapture)};
    unsigned globals[12];ProfileGlobalsLayout(globals);bool layoutMatch=true;
    std::printf("layout direct=");for(unsigned i=0;i<12;++i){std::printf("%s%u",i?",":"",direct[i]);if(direct[i]!=globals[i])layoutMatch=false;}
    std::printf(" globals=");for(unsigned i=0;i<12;++i)std::printf("%s%u",i?",":"",globals[i]);std::printf(" match=%d\n",layoutMatch?1:0);
    unsigned short savedCW=0;__asm__ __volatile__("fnstcw %0":"=m"(savedCW));
    if(argc>1 && std::strcmp(argv[1],"precision53")==0){unsigned short cw=(savedCW&~0x300u)|0x200u;__asm__ __volatile__("fldcw %0"::"m"(cw));}
    std::printf("chrono advertised_steady=%d period_num=%u period_den=%u\n",std::chrono::steady_clock::is_steady?1:0,(unsigned)std::chrono::steady_clock::period::num,(unsigned)std::chrono::steady_clock::period::den);
    const double firstTime=Profile_Now();
    const unsigned n=100000;ProfileTickContext c;c.stage=1;c.room=0x11;c.gameActive=true;c.stableRoom=true;
    for(unsigned i=0;i<n;++i){ProfileTickSample s;Profile_TickBegin(s,c);Profile_TickBeforeGovernor(s,c);if(argc>1 && std::strcmp(argv[1],"gov-delay")==0)PauseTail();Profile_TickAfterGovernor(s,c);if(delay)PauseTail();Profile_TickEnd(s,c);}
    Profile_TickFlushCompleted();
#ifdef PROFILE_PROBE_REAL_PLATFORM
    if(FILE* f=std::fopen("re1_debug.log","r")){char line[2048];while(std::fgets(line,sizeof(line),f))ParseProfileLine(line);std::fclose(f);}
#endif
    std::printf("fail_observer total=%u sequence=%u nonfinite=%u start_gt_end=%u before_gt_end=%u after_gt_end=%u stored_order=%u min_end_minus_after_ms=%.17g\n",observed,sequenceBad,nonfiniteBad,startAfterEnd,beforeAfterEnd,afterAfterEnd,storedOrderBad,mostNegativeGap);
    unsigned reverse=0,equal=0,roundedReverse=0,reverseRoundsEqual=0;double exampleBefore=0,exampleAfter=0,exampleGap=0,minGap=0,maxGap=-DBL_MAX,minRoundedPositive=DBL_MAX;
    for(unsigned i=0;i<n;++i){volatile double before=Profile_Now();const double after=Profile_Now();if(after<before){++reverse;volatile double rounded=after;if(rounded==before)++reverseRoundsEqual;
            const double gap=(double)((long double)after-(long double)before);if(gap<minGap)minGap=gap;if(gap>maxGap)maxGap=gap;
            if(!exampleBefore){exampleBefore=before;exampleAfter=rounded;exampleGap=gap;}}
        if(after==before)++equal;}
    for(unsigned i=0;i<n;++i){volatile double before=Profile_Now();volatile double after=Profile_Now();if(after<before)++roundedReverse;else if(after>before && after-before<minRoundedPositive)minRoundedPositive=after-before;}
    std::printf("clock_extent first_ms=%.17g last_ms=%.17g\n",firstTime,Profile_Now());
    unsigned short cw=0;__asm__ __volatile__("fnstcw %0":"=m"(cw));
    std::printf("mode=%s attempts=%u retained=%u rejected=%u reports=%u raw_reverse=%u raw_equal=%u rounded_reverse=%u reverse_rounds_equal=%u example_before=%.17g example_rounded_after=%.17g example_gap_ms=%.17g reverse_gap_min_ms=%.17g reverse_gap_max_ms=%.17g rounded_positive_min_ms=%.17g pointer_bits=%u x87_cw=0x%04x\n",argc>1?argv[1]:"tight",n,retained,invalid,reports,reverse,equal,roundedReverse,reverseRoundsEqual,exampleBefore,exampleAfter,exampleGap,minGap,maxGap==-DBL_MAX?0:maxGap,minRoundedPositive==DBL_MAX?0:minRoundedPositive,(unsigned)(sizeof(void*)*8),(unsigned)cw);
#ifdef _WIN32
    LARGE_INTEGER frequency,beforeCounter,afterCounter;QueryPerformanceFrequency(&frequency);
    unsigned counterReverse=0,counterEqual=0,minCounterPositive=~0u;
    for(unsigned i=0;i<n;++i){QueryPerformanceCounter(&beforeCounter);QueryPerformanceCounter(&afterCounter);
        if(afterCounter.HighPart<beforeCounter.HighPart || (afterCounter.HighPart==beforeCounter.HighPart && afterCounter.LowPart<beforeCounter.LowPart))++counterReverse;
        else if(afterCounter.HighPart==beforeCounter.HighPart){unsigned delta=afterCounter.LowPart-beforeCounter.LowPart;if(!delta)++counterEqual;else if(delta<minCounterPositive)minCounterPositive=delta;}}
    std::printf("qpc frequency_hi=%ld frequency_lo=%lu pairs=%u reverse=%u equal=%u minimum_positive_lowword_delta=%u\n",(long)frequency.HighPart,(unsigned long)frequency.LowPart,n,counterReverse,counterEqual,minCounterPositive==~0u?0:minCounterPositive);
#endif
    __asm__ __volatile__("fldcw %0"::"m"(savedCW));
    return !layoutMatch?3:!off && retained+invalid!=n ? 2:0;
}
