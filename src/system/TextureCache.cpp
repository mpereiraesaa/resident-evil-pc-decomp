// Port addition: bounded LZ4 RGBA cache; source PNG remains authoritative.
#include "TextureCache.h"
#include "PngImage.h"
#include "RoomCacheBudget.h"
#include "../third_party/lz4/lz4.h"
#define XXH_INLINE_ALL
#define XXH_NO_STREAM
#define XXH_NO_XXH3
#include "../third_party/xxhash/xxhash.h"
#include <cstdio>
#include <chrono>
#include <atomic>
#include <memory>
#include <climits>

static_assert(sizeof(unsigned int)==4,"texture cache uses 32-bit fields");
TextureCacheKey TextureCacheIdentify(const unsigned char* encoded,size_t size){
    return {XXH32(encoded,size,0),XXH32(encoded,size,0x9e3779b9u),(unsigned int)size};
}
std::string TextureCachePath(const std::string& directory,TextureCacheKey key){
    if(directory.empty())return {};
    char name[80];snprintf(name,sizeof(name),"/rgba-v3-%08x-%08x-%08x.bin",key.a,key.b,key.bytes);
    return directory+name;
}
namespace {
using File=std::unique_ptr<FILE,int(*)(FILE*)>;
const unsigned int Magic=0x58543152,Version=3,MaxPixels=16u*1024u*1024u;
bool dimensions(unsigned int w,unsigned int h,unsigned int bytes){
    if(!w || !h || w>16384 || h>16384 || w>MaxPixels/h)return false;
    unsigned int total=0;for(;;){total+=w*h*4;if(w==1 && h==1)break;w=w>1?w/2:1;h=h>1?h/2:1;}
    return bytes==total;
}
std::vector<unsigned char> packedMips(const std::vector<unsigned char>& rgba,int w,int h){
    const auto layout=TextureCacheMipLayout(w,h);
    if(layout.empty() || rgba.size()!=layout.front().bytes)return {};
    // Write directly into the eventual upload/cache payload. Keeping an
    // additional vector-of-levels used to duplicate the entire mip chain
    // while the decoded PNG and packed payload were also alive.
    std::vector<unsigned char> packed;
    packed.reserve(layout.back().offset+layout.back().bytes);
    packed.insert(packed.end(),rgba.begin(),rgba.end());
    packed.resize(layout.back().offset+layout.back().bytes);
    for(size_t level=1;level<layout.size();++level){
        const auto& up=layout[level-1];const auto& down=layout[level];
        const unsigned char* source=packed.data()+up.offset;
        unsigned char* target=packed.data()+down.offset;
        // Preserve the reference box filter exactly, including odd sizes,
        // single-pixel axes and its integer rounding. Levels do not overlap.
        for(int y=0;y<down.height;++y){
            const int y0=up.height>1?2*y:0;
            const int y1=up.height>1 && y0+1<up.height?y0+1:y0;
            for(int x=0;x<down.width;++x){
                const int x0=up.width>1?2*x:0;
                const int x1=up.width>1 && x0+1<up.width?x0+1:x0;
                for(int c=0;c<4;++c){
                    const unsigned sum=source[((size_t)y0*up.width+x0)*4+c]+
                        source[((size_t)y0*up.width+x1)*4+c]+
                        source[((size_t)y1*up.width+x0)*4+c]+
                        source[((size_t)y1*up.width+x1)*4+c];
                    target[((size_t)y*down.width+x)*4+c]=(unsigned char)((sum+2)/4);
                }
            }
        }
    }
    return packed;
}

// A cold install has no disk thumbnail yet. Decode the source once for an
// immediate bounded preview, without building/compressing the full mip chain
// on the room-load thread. The background worker still prepares the complete
// texture and publishes the usual cache for subsequent visits.
void reducePreview(std::vector<unsigned char>& rgba,int& width,int& height){
    while(width>512 || height>512){
        const int nextWidth=width>1?width/2:1,nextHeight=height>1?height/2:1;
        std::vector<unsigned char> smaller((size_t)nextWidth*nextHeight*4);
        for(int y=0;y<nextHeight;++y){
            const int y0=height>1?2*y:0;
            const int y1=height>1 && y0+1<height?y0+1:y0;
            for(int x=0;x<nextWidth;++x){
                const int x0=width>1?2*x:0;
                const int x1=width>1 && x0+1<width?x0+1:x0;
                for(int c=0;c<4;++c){
                    const unsigned sum=rgba[((size_t)y0*width+x0)*4+c]+
                        rgba[((size_t)y0*width+x1)*4+c]+
                        rgba[((size_t)y1*width+x0)*4+c]+
                        rgba[((size_t)y1*width+x1)*4+c];
                    smaller[((size_t)y*nextWidth+x)*4+c]=(unsigned char)((sum+2)/4);
                }
            }
        }
        rgba.swap(smaller);width=nextWidth;height=nextHeight;
    }
}
bool smallPng(const std::vector<unsigned char>& encoded){
    // An unprepared large mod texture should keep the old asynchronous path.
    // Decoding several 4K PNGs here would stall room entry for seconds.
    static const unsigned char signature[8]={137,80,78,71,13,10,26,10};
    if(encoded.size()<24)return false;
    for(size_t i=0;i<8;++i)if(encoded[i]!=signature[i])return false;
    if(encoded[8] || encoded[9] || encoded[10] || encoded[11]!=13 ||
       encoded[12]!='I' || encoded[13]!='H' || encoded[14]!='D' || encoded[15]!='R')return false;
    auto be32=[&](size_t offset){return ((unsigned int)encoded[offset]<<24)|
        ((unsigned int)encoded[offset+1]<<16)|((unsigned int)encoded[offset+2]<<8)|encoded[offset+3];};
    const unsigned int width=be32(16),height=be32(20);
    return width && height && width<=512 && height<=512;
}
}
std::vector<TextureMipSlice> TextureCacheMipLayout(int width,int height){
    std::vector<TextureMipSlice> result;if(width<=0 || height<=0 || width>16384 || height>16384 || (unsigned int)width>16u*1024u*1024u/(unsigned int)height)return result;
    size_t offset=0;for(;;){size_t bytes=(size_t)width*height*4;result.push_back({width,height,offset,bytes});offset+=bytes;
        if(width==1 && height==1)break;width=width>1?width/2:1;height=height>1?height/2:1;}
    return result;
}
static bool ReadCache(const std::string& directory,TextureCacheKey key,
                      std::vector<unsigned char>& rgba,int& width,int& height,bool preview,bool* reduced,bool allMips=false){
    const auto path=TextureCachePath(directory,key);if(path.empty())return false;
    File f(fopen(path.c_str(),"rb"),fclose);if(!f)return false;
    unsigned int h[15]={};if(fread(h,sizeof(h),1,f.get())!=1)return false;
    unsigned int pw=h[5],ph=h[6];while(pw>512 || ph>512){pw=pw>1?pw/2:1;ph=ph>1?ph/2:1;}
    if(h[0]!=Magic || h[1]!=Version || h[2]!=key.a || h[3]!=key.b || h[4]!=key.bytes ||
       !dimensions(h[5],h[6],h[7]) || !h[8] || h[8]>(unsigned int)LZ4_compressBound(h[7]) || h[10]!=0 ||
       h[11]!=pw || h[12]!=ph || h[13]!=pw*ph*4)return false;
    std::vector<unsigned char> thumbnail(h[13]);
    if(fread(thumbnail.data(),1,thumbnail.size(),f.get())!=thumbnail.size() || XXH32(thumbnail.data(),thumbnail.size(),0)!=h[14])return false;
    if(preview){rgba.swap(thumbnail);width=pw;height=ph;if(reduced)*reduced=pw!=h[5] || ph!=h[6];RoomCacheBudget::touch(path);return true;}
    std::vector<char> compressed(h[8]);
    if(fread(compressed.data(),1,h[8],f.get())!=h[8] || fgetc(f.get())!=EOF || ferror(f.get()))return false;
    std::vector<unsigned char> decoded(h[7]);
    if(LZ4_decompress_safe(compressed.data(),(char*)decoded.data(),h[8],h[7])!=(int)h[7] ||
       XXH32(decoded.data(),decoded.size(),0)!=h[9])return false;
    if(!allMips)decoded.resize((size_t)h[5]*h[6]*4);
    rgba.swap(decoded);width=h[5];height=h[6];RoomCacheBudget::touch(path);return true;
}
static bool ReadPreviewCompanion(const std::string& source,TextureCacheKey key,
                                 std::vector<unsigned char>& rgba,int& width,int& height){
    // Small, source-keyed build artifact. The full PNG is still authoritative;
    // a stale or partial companion is ignored and decoded from that PNG.
    File file(fopen((source+".r1p").c_str(),"rb"),fclose);if(!file)return false;
    unsigned int h[9]={};if(fread(h,sizeof(h),1,file.get())!=1)return false;
    if(h[0]!=0x50523152u || h[1]!=1 || h[2]!=key.a || h[3]!=key.b || h[4]!=key.bytes ||
       !h[5] || !h[6] || h[5]>512 || h[6]>512 || h[7]!=h[5]*h[6]*4)return false;
    std::vector<unsigned char> pixels(h[7]);
    if(fread(pixels.data(),1,pixels.size(),file.get())!=pixels.size() || fgetc(file.get())!=EOF ||
       ferror(file.get()) || XXH32(pixels.data(),pixels.size(),0)!=h[8])return false;
    rgba.swap(pixels);width=(int)h[5];height=(int)h[6];return true;
}
static bool WriteCachePacked(const std::string& directory,TextureCacheKey key,
                             const std::vector<unsigned char>& payload,int width,int height){
    const auto path=TextureCachePath(directory,key);const auto layout=TextureCacheMipLayout(width,height);
    const auto budget=RoomCacheBudget::limit(RoomCacheBudget::Kind::Texture);
    if(path.empty() || !budget || layout.empty() || payload.size()!=layout.back().offset+layout.back().bytes)return false;
    std::vector<char> compressed(LZ4_compressBound((int)payload.size()));
    const int count=LZ4_compress_default((const char*)payload.data(),compressed.data(),(int)payload.size(),(int)compressed.size());
    if(count<=0)return false;
    const TextureMipSlice* thumbnail=&layout.front();for(const auto& level:layout)if(level.width<=512 && level.height<=512){thumbnail=&level;break;}
    if(std::uint64_t(count)+thumbnail->bytes+60>budget)return false;
    const unsigned char* preview=payload.data()+thumbnail->offset;
    unsigned int h[15]={Magic,Version,key.a,key.b,key.bytes,(unsigned int)width,(unsigned int)height,
        (unsigned int)payload.size(),(unsigned int)count,XXH32(payload.data(),payload.size(),0),0,
        (unsigned int)thumbnail->width,(unsigned int)thumbnail->height,(unsigned int)thumbnail->bytes,XXH32(preview,thumbnail->bytes,0)};
    // Independent writes never share a temporary name. Final rename publishes
    // a complete file; readers can always fall back to the original PNG.
    static std::atomic<unsigned int> serial{0};
    const auto stamp=std::chrono::steady_clock::now().time_since_epoch().count();
    char suffix[96];snprintf(suffix,sizeof(suffix),".tmp-%08x-%08x-%p",(unsigned int)stamp,++serial,(const void*)&payload);
    const std::string temporary=path+suffix;File f(fopen(temporary.c_str(),"wb"),fclose);if(!f)return false;
    bool ok=fwrite(h,sizeof(h),1,f.get())==1 && fwrite(preview,1,thumbnail->bytes,f.get())==thumbnail->bytes && fwrite(compressed.data(),1,count,f.get())==(size_t)count;
    FILE* raw=f.release();if(fclose(raw)!=0)ok=false;
    if(ok && std::rename(temporary.c_str(),path.c_str())!=0){
        // MSVCRT rename cannot replace an existing file. A competing writer
        // can have published the same source; retain its valid result.
        std::vector<unsigned char> existing;int w=0,y=0;
        if(TextureCacheRead(directory,key,existing,w,y))ok=true;
        else {std::remove(path.c_str());ok=std::rename(temporary.c_str(),path.c_str())==0;}
    }
    std::remove(temporary.c_str());if(!ok)return false;
    // The file system's own stamp runs a few ms behind the clock touch() uses:
    // without this the new entry could look older than one just read.
    RoomCacheBudget::touch(path);RoomCacheBudget::trim(directory,RoomCacheBudget::Kind::Texture);return true;
}

// Caches are optional: allocation/I/O failure must retain the authored PNG path.
bool TextureCacheRead(const std::string& directory,TextureCacheKey key,std::vector<unsigned char>& rgba,int& width,int& height){
    try{return ReadCache(directory,key,rgba,width,height,false,nullptr);}catch(...){return false;}
}
bool TextureCacheWrite(const std::string& directory,TextureCacheKey key,const std::vector<unsigned char>& rgba,int width,int height){
    try{
        const auto layout=TextureCacheMipLayout(width,height);
        if(directory.empty() || layout.empty() || rgba.size()!=layout.front().bytes)return false;
        return WriteCachePacked(directory,key,packedMips(rgba,width,height),width,height);
    }catch(...){return false;}
}

bool TextureCacheReadPreview(const std::string& directory,TextureCacheKey key,std::vector<unsigned char>& rgba,int& width,int& height,bool& reduced){
    try{return ReadCache(directory,key,rgba,width,height,true,&reduced);}catch(...){return false;}
}
PreparedRoomTexture PrepareRoomTexture(const std::string& path,const std::string& cacheDirectory,bool preview){
    PreparedRoomTexture result;const auto start=std::chrono::steady_clock::now();
    File file(fopen(path.c_str(),"rb"),fclose);if(!file)return result;
    if(fseek(file.get(),0,SEEK_END)!=0)return result;
    const long length=ftell(file.get());
    if(length<=0 || (size_t)length>64u*1024u*1024u || fseek(file.get(),0,SEEK_SET)!=0)return result;
    std::vector<unsigned char> encoded((size_t)length);
    const size_t read=fread(encoded.data(),1,encoded.size(),file.get());file.reset();
    if(read!=encoded.size())return result;
    const auto key=TextureCacheIdentify(encoded.data(),encoded.size());result.key=key;const auto readEnd=std::chrono::steady_clock::now();
    result.readMs=std::chrono::duration<double,std::milli>(readEnd-start).count();
    if(!preview){
        RoomCacheBudget::touch(TextureCachePath(cacheDirectory,key));
        RoomCacheBudget::initialize(cacheDirectory,RoomCacheBudget::Kind::Texture);
    }
    if(preview){
        result.cached=TextureCacheReadPreview(cacheDirectory,key,result.rgba,result.width,result.height,result.reduced);
        if(!result.cached && ReadPreviewCompanion(path,key,result.rgba,result.width,result.height)){
            result.reduced=true;
        }else if(!result.cached && smallPng(encoded) &&
                 PngDecodeRGBA(encoded.data(),encoded.size(),&result.rgba,&result.width,&result.height)){
            const bool large=result.width>512 || result.height>512;
            reducePreview(result.rgba,result.width,result.height);
            result.reduced=large;
        }
    }
    else if(ReadCache(cacheDirectory,key,result.rgba,result.width,result.height,false,nullptr,true))result.cached=true;
    else if(PngDecodeRGBA(encoded.data(),encoded.size(),&result.rgba,&result.width,&result.height)){
        // Build once for both upload and disk publication. A failed optional
        // cache write must still return the complete decoded mip chain.
        result.rgba=packedMips(result.rgba,result.width,result.height);
        try{WriteCachePacked(cacheDirectory,key,result.rgba,result.width,result.height);}catch(...){/* use decoded pixels */}
    }
    if(!preview && !result.rgba.empty())result.mips=TextureCacheMipLayout(result.width,result.height);
    result.decodeMs=std::chrono::duration<double,std::milli>(std::chrono::steady_clock::now()-readEnd).count();return result;
}
