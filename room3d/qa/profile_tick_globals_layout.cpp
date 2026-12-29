// Exact header order of MainLoop.cpp before ProfileTickSample is declared.
#include "../../src/Globals.h"
#include "../../src/system/AssetPath.h"
#include "../../src/game/Profile.h"
#include <cstddef>
void ProfileGlobalsLayout(unsigned* out){
    const unsigned values[]={sizeof(ProfileTickSample),alignof(ProfileTickSample),sizeof(ProfileTickContext),alignof(ProfileTickContext),
        offsetof(ProfileTickSample,phase),offsetof(ProfileTickSample,start),offsetof(ProfileTickSample,beforeGovernor),offsetof(ProfileTickSample,afterGovernor),offsetof(ProfileTickSample,begin),
        offsetof(ProfileTickContext,stateFlags),offsetof(ProfileTickContext,gameActive),offsetof(ProfileTickContext,namedCapture)};
    for(unsigned i=0;i<12;++i)out[i]=values[i];
}
