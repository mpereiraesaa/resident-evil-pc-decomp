// Port-only headless lossless texture preparation; uses runtime cache format.
// Build: g++ -m32 -O2 -std=c++17 tools/bake_room_textures.cpp src/system/{PngImage,TextureCache,TextureLz4}.cpp -o build/bake_room_textures
#include "../src/system/PngImage.h"
#include "../src/system/TextureCache.h"
#include "../src/marni/MarniMips.h"
#include <algorithm>
#include <cstdio>
#include <fstream>
#include <iterator>
#include <iostream>
int main(int argc,char** argv){
    static_assert(sizeof(void*)==4,"prepare textures with the runtime's 32-bit bounds");
    if(argc!=3){std::cerr<<"Usage: bake_room_textures PNG CACHE_DIR\n";return 2;}
    std::ifstream stream(argv[1],std::ios::binary);
    std::vector<unsigned char> encoded((std::istreambuf_iterator<char>(stream)),{}),pixels,restored;
    if(!stream || encoded.empty() || encoded.size()>64u*1024u*1024u)return 3;
    const auto key=TextureCacheIdentify(encoded.data(),encoded.size());int w=0,h=0,x=0,y=0;
    if(!PngDecodeRGBA(encoded.data(),encoded.size(),&pixels,&w,&h) ||
       !TextureCacheWrite(argv[2],key,pixels,w,h) ||
       !TextureCacheRead(argv[2],key,restored,x,y) || x!=w || y!=h || restored!=pixels)return 4;
    const auto prepared=PrepareRoomTexture(argv[1],argv[2],false);
    const auto expected=MarniBuildMipChain(w,h,pixels.data());
    if(prepared.mips.size()!=expected.size())return 5;
    for(size_t level=0;level<expected.size();++level){
        const auto& slice=prepared.mips[level];const auto& image=expected[level];
        if(slice.width!=image.width || slice.height!=image.height || slice.bytes!=image.rgba.size() ||
           slice.offset+slice.bytes>prepared.rgba.size() || !std::equal(image.rgba.begin(),image.rgba.end(),prepared.rgba.begin()+slice.offset))return 6;
    }
    std::cout<<"{\"cache\":\""<<TextureCachePath(".",key).substr(2)<<"\",\"width\":"<<w<<",\"height\":"<<h<<",\"key\":["<<key.a<<","<<key.b<<","<<key.bytes<<"]}\n";
}
