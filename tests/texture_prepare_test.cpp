// Port-only: cold/warm/fallback preparation retains every authored mip pixel.
#include "../src/system/TextureCache.h"
#include "../src/system/PngImage.h"
#include "../src/marni/MarniMips.h"
#include <algorithm>
#include <cassert>
#include <fstream>
#include <iterator>
#include <cstdio>
#include <iostream>

static std::vector<unsigned char> read(const std::string& path) {
    std::ifstream file(path,std::ios::binary);
    return std::vector<unsigned char>((std::istreambuf_iterator<char>(file)),{});
}
int main(int argc,char** argv) {
    static_assert(sizeof(void*)==4,"test the runtime's address-space bounds");
    assert(argc==3 || argc==4);const std::string source=argv[1],cache=argv[2];
    const auto encoded=read(source);std::vector<unsigned char> pixels;int width=0,height=0;
    assert(PngDecodeRGBA(encoded.data(),encoded.size(),&pixels,&width,&height));
    const auto levels=MarniBuildMipChain(width,height,pixels.data());
    auto verify=[&](const PreparedRoomTexture& result) {
        assert(result.width==width && result.height==height && result.mips.size()==levels.size());
        size_t offset=0;
        for(size_t i=0;i<levels.size();++i) {
            const auto& expected=levels[i];const auto& mip=result.mips[i];
            assert(mip.width==expected.width && mip.height==expected.height);
            assert(mip.offset==offset && mip.bytes==expected.rgba.size());
            assert(offset+mip.bytes<=result.rgba.size());
            assert(std::equal(expected.rgba.begin(),expected.rgba.end(),result.rgba.begin()+offset));
            offset+=mip.bytes;
        }
        assert(offset==result.rgba.size());
    };
    const auto key=TextureCacheIdentify(encoded.data(),encoded.size());
    const auto path=TextureCachePath(cache,key);std::remove(path.c_str());
    if(argc==4){
        const auto disabled=PrepareRoomTexture(source,cache,false);assert(!disabled.cached);verify(disabled);
        assert(read(path).empty());return 0;
    }
    const auto cold=PrepareRoomTexture(source,cache,false);assert(!cold.cached);verify(cold);
    const auto published=read(path);assert(!published.empty());
    assert(TextureCacheWrite(cache,key,pixels,width,height));assert(read(path)==published);
    const auto warm=PrepareRoomTexture(source,cache,false);assert(warm.cached);verify(warm);
    const auto preview=PrepareRoomTexture(source,cache,true);assert(preview.cached);
    size_t thumbnail=0;
    while(levels[thumbnail].width>512 || levels[thumbnail].height>512)++thumbnail;
    assert(preview.width==levels[thumbnail].width && preview.height==levels[thumbnail].height);
    assert(preview.rgba==levels[thumbnail].rgba);
    {std::ofstream corrupt(path,std::ios::binary);corrupt<<"truncated";}
    const auto repaired=PrepareRoomTexture(source,cache,false);assert(!repaired.cached);verify(repaired);
    assert(read(path)==published);
    const std::string blocked=cache+"/blocked";
    {std::ofstream file(blocked);file<<"not a directory";}
    const auto unwritable=PrepareRoomTexture(source,blocked,false);assert(!unwritable.cached);verify(unwritable);
    const auto uncached=PrepareRoomTexture(source,"",false);assert(!uncached.cached);verify(uncached);
    std::remove(blocked.c_str());std::remove(path.c_str());
    std::cout<<"32-bit cold/warm/repaired/unwritable/disabled cache mip parity passes\n";
}
