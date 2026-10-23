// Port-only CPU texture-preparation profiler; no graphics context required.
// Build with -m32 -O2 -pthread and src/system/{PngImage,TextureCache,TextureLz4}.cpp.
// Cache misses use the normal PNG fallback and may populate CACHE_DIR.
#include "../src/system/TextureCache.h"
#include <algorithm>
#include <atomic>
#include <chrono>
#include <fstream>
#include <iomanip>
#include <iostream>
#include <sstream>
#include <thread>

struct Measurement {
    std::string path;
    int width=0,height=0;
    size_t bytes=0;
    bool cached=false,valid=false;
    double readMs=0,decodeMs=0;
};

int main(int argc,char** argv) {
    static_assert(sizeof(void*)==4,"profile the runtime's 32-bit preparation path");
    if(argc!=4) {
        std::cerr<<"Usage: profile_room_texture_prepare ROOM.mtl CACHE_DIR WORKERS(1-4)\n";
        return 2;
    }
    const std::string workersText=argv[3];
    if(workersText.size()!=1 || workersText[0]<'1' || workersText[0]>'4')return 2;
    const unsigned workers=workersText[0]-'0';
    const std::string mtl=argv[1];
    const auto slash=mtl.find_last_of("/\\");
    const std::string directory=slash==std::string::npos?"":mtl.substr(0,slash+1);
    std::ifstream input(mtl);
    if(!input)return 2;
    std::vector<Measurement> measurements;
    std::string line;
    while(std::getline(input,line)) {
        std::istringstream fields(line);
        std::string key,name,extra;
        if(!(fields>>key) || key!="map_Kd")continue;
        if(!(fields>>name) || (fields>>extra) || name=="." || name==".." ||
           name.find_first_of("/\\:")!=std::string::npos) {
            std::cerr<<"Expected a single local texture filename in map_Kd\n";
            return 2;
        }
        const std::string path=directory+name;
        if(std::none_of(measurements.begin(),measurements.end(),[&](const Measurement& m){return m.path==path;})) {
            Measurement m;m.path=path;measurements.push_back(std::move(m));
        }
    }
    if(measurements.empty())return 2;
    std::atomic<size_t> next{0};
    const auto start=std::chrono::steady_clock::now();
    auto prepare=[&](){
        for(;;) {
            const size_t index=next.fetch_add(1);
            if(index>=measurements.size())break;
            auto& m=measurements[index];
            try {
                const auto texture=PrepareRoomTexture(m.path,argv[2],false);
                m.width=texture.width;m.height=texture.height;m.bytes=texture.rgba.size();
                m.cached=texture.cached;m.readMs=texture.readMs;m.decodeMs=texture.decodeMs;
                m.valid=!texture.mips.empty() && m.bytes==texture.mips.back().offset+texture.mips.back().bytes;
            } catch(...) { /* report a failed preparation without losing other measurements */ }
        }
    };
    std::vector<std::thread> threads;
    try {for(unsigned i=0;i<workers;++i)threads.emplace_back(prepare);}
    catch(...) {for(auto& t:threads)t.join();return 3;}
    for(auto& t:threads)t.join();
    const double elapsed=std::chrono::duration<double,std::milli>(std::chrono::steady_clock::now()-start).count();
    unsigned failed=0;
    std::cout<<std::fixed<<std::setprecision(3)<<"{\"workers\":"<<workers<<",\"wall_ms\":"<<elapsed<<",\"textures\":[";
    for(size_t i=0;i<measurements.size();++i) {
        const auto& m=measurements[i];if(!m.valid)++failed;
        if(i)std::cout<<',';
        std::cout<<"{\"path\":"<<std::quoted(m.path)<<",\"width\":"<<m.width<<",\"height\":"<<m.height
                 <<",\"mip_bytes\":"<<m.bytes<<",\"cached\":"<<(m.cached?"true":"false")
                 <<",\"valid\":"<<(m.valid?"true":"false")<<",\"read_ms\":"<<m.readMs<<",\"decode_ms\":"<<m.decodeMs<<'}';
    }
    std::cout<<"],\"failed\":"<<failed<<"}\n";
    return failed?1:0;
}
