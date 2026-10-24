// Actual production aggregator with a deterministic private wall-clock substitute.
#include "../src/game/Profile.cpp"
#include <cassert>
#include <cstring>
#include <initializer_list>
#include <limits>
#include <new>
static double times[16];static unsigned timeCount=0,timeIndex=0,allocations=0;
static char text[65536]={};
void* operator new(std::size_t n){++allocations;void* p=std::malloc(n);if(!p)throw std::bad_alloc();return p;}
void operator delete(void* p)noexcept{std::free(p);}
void operator delete(void* p,std::size_t)noexcept{std::free(p);}
// Aggregator cases replace s_tickClock; native clock is tested separately.
static double nativeTime=0.0;
static unsigned nativeClockReads=0;
double plat_monotonic_ms(){++nativeClockReads;return nativeTime;}
BOOL plat_is_debugger_present(){return TRUE;}
void plat_debug_output(const char* value){assert(std::strlen(text)+std::strlen(value)+1<sizeof(text));std::strcat(text,value);}
DWORD plat_env_get(const char*,char*,DWORD){return 0;}
static double Clock(){assert(timeIndex<timeCount);return times[timeIndex++];}
static void Times(std::initializer_list<double> values){timeCount=timeIndex=0;for(double v:values)times[timeCount++]=v;}
static ProfileTickContext Context(unsigned room=1){ProfileTickContext c;c.stage=5;c.room=room;c.gameActive=true;c.stableRoom=true;c.stateFlags=0x80000000;return c;}
static void Complete(const ProfileTickContext& begin,const ProfileTickContext& before,const ProfileTickContext& after,const ProfileTickContext& end){
    ProfileTickSample s;Profile_TickBegin(s,begin);Profile_TickBeforeGovernor(s,before);Profile_TickAfterGovernor(s,after);Profile_TickEnd(s,end);
    const unsigned read=timeIndex;Profile_TickEnd(s,end);assert(timeIndex==read);
}
int main(int argc,char** argv){
    assert(argc==2);const char mode=argv[1][0];if(mode=='0')unsetenv("RE1_PROFILE");else setenv("RE1_PROFILE","1",1);
    s_tickClock=Clock;ProfileTickContext c=Context();
    if(mode=='0'){
        const unsigned initial=allocations;ProfileTickSample s;
        Profile_TickBegin(s,c);Profile_TickBeforeGovernor(s,c);Profile_TickAfterGovernor(s,c);Profile_TickEnd(s,c);Profile_TickFlushCompleted();
        assert(!timeIndex&&!nativeClockReads&&!s.active&&!s_tickBucketCount&&!text[0]&&allocations==initial);return 0;
    }
    if(mode=='6'){
        nativeTime=std::numeric_limits<double>::quiet_NaN();
        assert(std::isnan(Profile_Now()));Profile_Frame();
        assert(s_frames==0 && s_frameTimeCount==0 && s_previousFrame==-1);
        Profile_Add(PROFILE_CAMERA,nativeTime);
        Profile_Add(PROFILE_CAMERA,std::numeric_limits<double>::infinity());
        Profile_Add(PROFILE_CAMERA,-1);assert(s_total[PROFILE_CAMERA]==0);
        Profile_Add(PROFILE_CAMERA,2.5);assert(s_total[PROFILE_CAMERA]==2.5);
        nativeTime=1000.125;assert(Profile_Now()==1000.125);Profile_Frame();
        assert(s_frames==1 && s_previousFrame==1000.125);
        nativeTime=1000;Profile_Frame();
        assert(s_frames==1 && s_frameTimeCount==0 && s_previousFrame==1000.125);
        nativeTime=1001.125;Profile_Frame();
        assert(s_frames==2 && s_frameTimeCount==1 && s_frameTimes[0]==1);
        return 0;
    }
    if(mode=='1'){
        Times({100,103,110,111});Complete(c,c,c,c);
        assert(timeIndex==4 && s_tickBucketCount==1 && s_tickBuckets[0].count==1);
        assert(s_tickBuckets[0].sum[0]==3 && s_tickBuckets[0].sum[1]==7 && s_tickBuckets[0].sum[2]==1 && s_tickBuckets[0].sum[3]==11);
        Times({200,201,204,205});Complete(c,c,c,c);
        assert(s_tickBuckets[0].count==2 && s_tickBuckets[0].maximum[3]==11);
        auto shot=c;shot.namedCapture=true;Times({300,302,305,306});Complete(c,shot,c,c);
        assert(s_tickBucketCount==2 && s_tickBuckets[1].namedCapture && s_tickBuckets[1].category==TICK_STABLE_ROOM);
        auto other=Context(2);Times({400,401,402,403});Complete(c,other,c,c);
        assert(s_tickBuckets[2].category==TICK_CONTEXT_CHANGE && s_tickBuckets[2].contextChanged);
        auto menu=c;menu.stableRoom=false;Times({500,501,502,503});Complete(menu,menu,menu,menu);
        assert(s_tickBuckets[3].category==TICK_OTHER_CONTEXT);
        TickFlush("test");assert(std::strstr(text,"values=avg/max"));assert(std::strstr(text,"pre_governor_ms=2.000/3.000"));
        assert(std::strstr(text,"named_capture=observed"));assert(s_tickSessionMaximum[TICK_STABLE_ROOM][0][3]==11);
    }else if(mode=='2'){
        ProfileTickSample early;Times({1,6});Profile_TickBegin(early,c);Profile_TickEnd(early,c,false);
        assert(s_tickBuckets[0].category==TICK_EARLY && s_tickBuckets[0].boundaryPhase==1 && s_tickBuckets[0].sum[3]==5);
        ProfileTickSample during;Times({10,13,17});Profile_TickBegin(during,c);Profile_TickBeforeGovernor(during,c);Profile_TickEnd(during,c,false);
        assert(s_tickBuckets[1].boundaryPhase==2 && s_tickBuckets[1].sum[1]==4);
        assert(s_tickSessionCount[TICK_STABLE_ROOM][0]==0 && s_tickSessionCount[TICK_EARLY][0]==2);
        ProfileTickSample bad;Times({20,25});Profile_TickBegin(bad,c);Profile_TickBegin(bad,c);Profile_TickEnd(bad,c,false);
        assert(timeIndex==2 && s_tickSessionInvalid==1 && s_tickSessionCount[TICK_EARLY][0]==2);
        const unsigned reads=timeIndex;Profile_TickEnd(bad,c);assert(reads==timeIndex);
        TickFlush("test");assert(std::strstr(text,"boundary_phase=1"));assert(std::strstr(text,"boundary_phase=2"));
    }else if(mode=='3'){
        Times({10,9,12,13});Complete(c,c,c,c);assert(s_tickSessionInvalid==1 && !s_tickBucketCount);
        Times({std::numeric_limits<double>::quiet_NaN(),1,2,3});Complete(c,c,c,c);assert(s_tickSessionInvalid==2);
        Times({-1e308,-1e308,0,1e308});Complete(c,c,c,c);assert(s_tickSessionInvalid==3);
        // Negative steady epochs are legal; ordering, not epoch sign, matters.
        Times({-10,-8,-6,-5});Complete(c,c,c,c);assert(s_tickBucketCount==1 && s_tickBuckets[0].sum[3]==5);
        ProfileTickSample missing;Times({20,21});Profile_TickBegin(missing,c);Profile_TickEnd(missing,c,true);assert(s_tickSessionInvalid==4);
        assert(std::strstr(text,"profile-tick-invalid"));
    }else if(mode=='4'){
        for(unsigned i=0;i<17;++i){auto room=Context(i);double base=i*10;Times({base,base+1,base+3,base+4});Complete(room,room,room,room);}
        assert(s_tickBucketCount==1 && s_tickSessionCount[TICK_STABLE_ROOM][0]==17);
        assert(std::strstr(text,"reason=context_capacity"));
        unsigned counter=~0u;TickIncrement(counter);assert(counter==~0u);
        Times({3000,3001,3003,3004});Complete(c,c,c,c);assert(!s_tickBucketCount && std::strstr(text,"reason=period"));
        assert(s_tickSessionMaximum[TICK_STABLE_ROOM][0][3]==4);
    }else if(mode=='5'){
        Times({1,2,4,5});Complete(c,c,c,c);assert(s_tickBucketCount==1);
        ProfileTickSample pending;Times({10,12,14,15});Profile_TickBegin(pending,c);
        const unsigned reads=timeIndex;Profile_TickFlushCompleted();
        assert(timeIndex==reads && pending.active && pending.phase==1);
        assert(!s_tickBucketCount && !s_tickWindowActive && s_tickSessionCount[TICK_STABLE_ROOM][0]==1);
        assert(s_tickSessionMaximum[TICK_STABLE_ROOM][0][3]==4);
        assert(std::strstr(text,"reason=explicit_completed"));
        const auto length=std::strlen(text);Profile_TickFlushCompleted();
        assert(timeIndex==reads && std::strlen(text)==length); // no duplicate / fabricated pending report
        Profile_TickBeforeGovernor(pending,c);Profile_TickAfterGovernor(pending,c);Profile_TickEnd(pending,c);
        assert(s_tickBucketCount==1 && s_tickWindowStart==10 && s_tickWindowActive);
        assert(s_tickSessionCount[TICK_STABLE_ROOM][0]==2 && s_tickSessionMaximum[TICK_STABLE_ROOM][0][3]==5);
        Profile_TickFlushCompleted();assert(!s_tickBucketCount && std::strlen(text)>length);
        const auto completedLength=std::strlen(text);Profile_TickFlushCompleted();assert(std::strlen(text)==completedLength);
    }else assert(false);
}
