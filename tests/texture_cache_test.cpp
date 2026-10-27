// Port-only 32-bit format, integrity, bounds and independent worker regression.
#include "../src/system/TextureCache.h"
#include <cassert>
#include <fstream>
#include <iostream>
#include <thread>
#include <vector>
#include <cstdio>
#include <cstring>
static std::vector<char> read(const std::string& path){std::ifstream f(path,std::ios::binary);return std::vector<char>((std::istreambuf_iterator<char>(f)),{});}
static void write(const std::string& path,const std::vector<char>& bytes){std::ofstream f(path,std::ios::binary);f.write(bytes.data(),bytes.size());}
int main(int argc,char** argv){
    static_assert(sizeof(void*)==4,"test runtime ABI");assert(argc==2 || argc==3);const std::string directory=argv[1];
    if(argc==3){
        // Exercise the real publisher, not just the housekeeping helper.
        std::string previous;unsigned int random=1234567;
        for(int i=0;i<3;++i){
            std::vector<unsigned char> pixels(255*255*4);
            for(auto& v:pixels){random^=random<<13;random^=random>>17;random^=random<<5;v=(unsigned char)random;}
            auto key=TextureCacheIdentify(pixels.data(),pixels.size());const auto path=TextureCachePath(directory,key);
            assert(TextureCacheWrite(directory,key,pixels,255,255));
            std::vector<unsigned char> out;int w=0,h=0;assert(TextureCacheRead(directory,key,out,w,h) && out==pixels);
            if(!previous.empty())assert(read(previous).empty());
            previous=path;
        }
        std::remove(previous.c_str());std::cout<<"32-bit texture publisher stays within disk budget\n";return 0;
    }
    std::vector<unsigned char> pixels(67*39*4);for(size_t i=0;i<pixels.size();++i)pixels[i]=(unsigned char)(i*i+i/17);
    auto key=TextureCacheIdentify(pixels.data(),pixels.size());auto changed=key;changed.a++;
    const auto path=TextureCachePath(directory,key);assert(TextureCacheWrite(directory,key,pixels,67,39));
    const auto valid=read(path);assert(!valid.empty());
    auto verify=[&](){std::vector<unsigned char> out;int w=0,h=0;assert(TextureCacheRead(directory,key,out,w,h));assert(w==67 && h==39 && out==pixels);};
    verify();
    std::vector<unsigned char> preview;int pw=0,ph=0;bool reduced=true;
    assert(TextureCacheReadPreview(directory,key,preview,pw,ph,reduced));assert(!reduced && pw==67 && ph==39 && preview==pixels);
    std::vector<unsigned char> large(1031*769*4);for(size_t i=0;i<large.size();i+=4){large[i]=71;large[i+1]=128;large[i+2]=240;large[i+3]=196;}
    auto largeKey=TextureCacheIdentify(large.data(),large.size());assert(TextureCacheWrite(directory,largeKey,large,1031,769));
    assert(TextureCacheReadPreview(directory,largeKey,preview,pw,ph,reduced));assert(reduced && pw==257 && ph==192);
    for(size_t i=0;i<preview.size();i+=4)assert(preview[i]==71 && preview[i+1]==128 && preview[i+2]==240 && preview[i+3]==196);
    std::remove(TextureCachePath(directory,largeKey).c_str());
    std::vector<unsigned char> out={7};int w=3,h=4;assert(!TextureCacheRead(directory,changed,out,w,h));assert(out==std::vector<unsigned char>{7} && w==3 && h==4);
    for(int mode=0;mode<7;++mode){auto bad=valid;unsigned int header[11];memcpy(header,bad.data(),44);
        if(mode==0)bad.back()^=123;
        if(mode==1)bad.resize(bad.size()-1);
        if(mode==2)bad.push_back(0);
        if(mode==3)header[5]=0x40000000u;
        if(mode==4)header[8]=0xffffffffu;
        if(mode==5)header[2]^=1;
        if(mode==6)header[9]^=1;
        if(mode>=3)memcpy(bad.data(),header,44);
        write(path,bad);assert(!TextureCacheRead(directory,key,out,w,h));
    }
    write(path,valid);assert(!TextureCacheWrite(directory,key,pixels,0,39));
    std::thread a([&](){for(int i=0;i<20;++i){assert(TextureCacheWrite(directory,key,pixels,67,39));}});
    std::thread b([&](){for(int i=0;i<20;++i){assert(TextureCacheWrite(directory,key,pixels,67,39));}});
    std::thread c([&](){for(int i=0;i<100;++i)verify();});a.join();b.join();c.join();verify();
    std::remove(path.c_str());std::cout<<"32-bit lossless cache, corruption/bounds and concurrent publication pass\n";
}
