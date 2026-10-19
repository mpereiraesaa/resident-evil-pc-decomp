// MarniGLFuncs.cpp - runtime loader for the GL entry points MarniDX_GL uses.
#include "MarniGLFuncs.h"

#include <stdio.h>

#define RE1_GL_DEF(type, name) type name = nullptr;
RE1_GL_FUNCS(RE1_GL_DEF)
#undef RE1_GL_DEF
PFNGLTEXSTORAGE2DPROC re1_glTexStorage2D=nullptr;

bool MarniGL_LoadFunctions(void* (*getProc)(const char*))
{
    if (getProc == nullptr) return false;

    int missing = 0;
#define RE1_GL_LOAD(type, name)                                                \
    name = (type)getProc(#name);                                               \
    if (name == nullptr) {                                                     \
        fprintf(stderr, "[GL] missing entry point: %s\n", #name);              \
        ++missing;                                                             \
    }
    RE1_GL_FUNCS(RE1_GL_LOAD)
#undef RE1_GL_LOAD

    re1_glTexStorage2D=nullptr;
    if(!missing){
        int major=0,minor=0;const char* version=(const char*)glGetString(GL_VERSION);
        if(version && sscanf(version,"%d.%d",&major,&minor)==2 && (major>4 || (major==4 && minor>=2)))
            re1_glTexStorage2D=(PFNGLTEXSTORAGE2DPROC)getProc("glTexStorage2D");
    }
    return missing == 0;
}
