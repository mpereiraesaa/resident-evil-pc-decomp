// Port addition: isolated, cancellable CPU preparation of static room lighting.
// No original address. No game globals, task scheduler or graphics API calls.
#pragma once
#include "ModernLighting.h"
#include "../system/RoomCacheBudget.h"
#include <atomic>
#include <chrono>
#include <condition_variable>
#include <cstring>
#include <map>
#include <memory>
#include <mutex>
#include <thread>
#include <utility>

namespace ModernLight {
// Leaf cards, by material name: pictures of branches cut out by their alpha.
// A crown is shaded as one mass, what grows in beds and pots from above, and a
// trail as the wall it hangs on.
enum Foliage { NotFoliage=0, FoliageCrown=1, FoliageGround=2, FoliageTrail=3, FoliageHanging=4 };
inline Foliage foliageKind(const char* material){
    if(strncmp(material,"foliage",7)!=0)return NotFoliage;
    if(strstr(material,"hanging-vine"))return FoliageHanging;   // a trail clear of its wall: it casts
    if(strstr(material,"vine"))return FoliageTrail;
    for(const char* low:{"grass","litter","shrub","strap"})if(strstr(material,low))return FoliageGround;
    return FoliageCrown;
}
// How far, in room units, the wind moves a corner of a card: nothing at the root
// of the plant, most at its tip. `v` is the corner's place in the 2 x 2 sheet
// and `middle` that of its triangle. "still" in the name: a plant indoors.
inline float foliageSway(const char* material,float v,float middle){
    if(foliageKind(material)==NotFoliage || strstr(material,"still") || strstr(material,"litter"))return 0;
    if(strstr(material,"vine"))return 12;                       // held by its wall
    if(strstr(material,"hedge"))return 16;
    if(strstr(material,"crown"))return 45;
    float up=v*2-std::floor(middle*2);up=up<0?0.0f:up>1?1.0f:up;  // 1 at the picture's top
    if(strstr(material,"grass"))return 75*up*std::sqrt(up);
    if(strstr(material,"shrub") || strstr(material,"strap"))return 40*up*std::sqrt(up);
    const float down=1-up;                                      // it hangs from its top
    return (strstr(material,"ivy")?45:110)*down*std::sqrt(down);
}
struct BakeTriangle { V p[3]; unsigned int material=0; bool caster=true; bool shell=false; Foliage foliage=NotFoliage; };
struct BakeCorner { V normal; float ao=1; };
static_assert(sizeof(unsigned int)==4 && sizeof(V)==12 && sizeof(BakeCorner)==16,"32-bit bake cache layout");
// workers: threads for one bake. The game keeps 1 (a background job beside
// the frame); the offline packer uses every core. The result does not change.
struct BakeInput { std::vector<BakeTriangle> triangles; Frame frame; std::string cacheDirectory; unsigned int workers=1; };
// A light source sits inside or just off its own globe, bracket and back plate,
// so those pieces fill its view and throw hard bars up the wall. What lies
// wholly within this reach of a source and is not wall, floor or ceiling
// (a shell triangle could let light through) casts no shadow.
constexpr float LampBody=450.0f;
inline void thinFoliageCasters(BakeInput& input);
inline void dropLampBodies(BakeInput& input){
    thinFoliageCasters(input);
    const int lights=std::min((int)input.frame.effects[2],(int)MaxLights);
    for(auto& t:input.triangles){
        if(!t.caster || t.shell)continue;
        for(int i=0;i<lights && t.caster;++i){
            bool near_=true;
            for(const V& p:t.p){const float x=p.x-input.frame.pos[i][0],y=p.y-input.frame.pos[i][1],z=p.z-input.frame.pos[i][2];
                if(x*x+y*y+z*z>LampBody*LampBody)near_=false;}
            if(near_)t.caster=false;
        }
    }
}
// A card is mostly holes, so only one of its two triangles casts, and only in
// crowns and hanging trails: low plants and other trails lie too close to what
// they would darken.
inline void thinFoliageCasters(BakeInput& input){
    size_t card=0;
    for(auto& t:input.triangles)if(t.foliage!=NotFoliage && t.caster)t.caster=(t.foliage==FoliageCrown || t.foliage==FoliageHanging) && (card++&1)==0;
}
// Shading of leaves. A card's own plane says nothing about the crown it is part
// of, so its corners take their normal and occlusion from the foliage around
// them: away from where the leaves are, and darker the deeper inside.
class FoliageField {
    static constexpr float Reach=2200.0f;
    std::map<std::pair<int,int>,std::vector<V>> cells;
    static int cell(float v){return (int)std::floor(v/Reach);}
  public:
    explicit FoliageField(const std::vector<BakeTriangle>& triangles){
        for(const auto& t:triangles)if(t.foliage==FoliageCrown){
            V c=(t.p[0]+t.p[1]+t.p[2])*(1.0f/3);cells[{cell(c.x),cell(c.z)}].push_back(c);
        }
    }
    BakeCorner at(V p,Foliage kind) const {
        if(kind==FoliageGround)return {V(0,-1,0),.8f};
        V sum(0,0,0);float weight=0;
        for(int x=cell(p.x)-1;x<=cell(p.x)+1;++x)for(int z=cell(p.z)-1;z<=cell(p.z)+1;++z){
            auto found=cells.find({x,z});if(found==cells.end())continue;
            for(const V& c:found->second){V d=p-c;const float r=d.length()/Reach;if(r>=1)continue;
                const float w=(1-r)*(1-r);sum=sum+d*w;weight+=w;}
        }
        V out=weight>0?sum*(1/(weight*Reach)):V(0,0,0);
        const float edge=std::min(out.length()/.26f,1.0f);          // 0 inside, about 1 on the outside
        V n=out+V(0,-.04f,0);n=n.length()>1e-5f?n.unit():V(0,-1,0);
        const float sky=.8f-.2f*n.y;                                // -Y is up
        return {n,std::min(1.0f,(.12f+.88f*edge*edge)*sky)};
    }
};
struct BakeResult {
    unsigned int ticket=0;
    std::vector<BakeCorner> corners;
    std::vector<unsigned char> atlas;
    bool cached=false,failed=false;
    double milliseconds[4]={}; // BVH, atlas, normals/AO, entire job
};
struct BakeKey { unsigned int a=2166136261u,b=0x9e3779b9u;
    void bytes(const void* data,size_t size){const auto* p=(const unsigned char*)data;for(size_t i=0;i<size;++i){a=(a^p[i])*16777619u;b=(b+p[i])*0x85ebca6bu;b^=b>>13;}}
};
inline bool hasDisabledStaticShadows(const Frame& frame){
    for(int i=0;i<(int)frame.effects[2];++i)if(frame.shape[i][3]<-.5f)return true;
    return false;
}
inline BakeKey bakeKey(const BakeInput& input){
    BakeKey key;const unsigned int version=2;key.bytes(&version,sizeof(version));
    // Rooms without leaf cards keep their keys.
    for(size_t i=0;i<input.triangles.size();++i)if(input.triangles[i].foliage!=NotFoliage){const unsigned int leaf[3]={1,(unsigned int)i,(unsigned int)input.triangles[i].foliage};key.bytes(leaf,sizeof(leaf));}
    // Capacity changes the atlas layout even when the authored lights do not.
    const unsigned int capacity=MaxLights;key.bytes(&capacity,sizeof(capacity));
    for(const auto& t:input.triangles){for(V p:t.p)key.bytes(&p,sizeof(p));key.bytes(&t.material,sizeof(t.material));unsigned int caster=t.caster?1:0;key.bytes(&caster,sizeof(caster));}
    key.bytes(input.frame.pos,sizeof(input.frame.pos));key.bytes(&input.frame.effects[2],sizeof(float));
    // Existing fully shadowed rigs keep their cache keys byte-identical.
    // Only opted-out lights add a mask, so they cannot reuse shadowed atlases.
    if(hasDisabledStaticShadows(input.frame)){
        const unsigned int marker=0x53484457u;unsigned int mask[2]={};
        for(int i=0;i<(int)input.frame.effects[2];++i)
            if(input.frame.shape[i][3]<-.5f)mask[i/32]|=1u<<(i%32);
        key.bytes(&marker,sizeof(marker));key.bytes(mask,sizeof(mask));
    }
    return key;
}
// Read-only compatibility with the previous 32-source atlas. Geometry, every
// active source position/range and light count must still match its old key.
inline BakeKey legacyBakeKey32(const BakeInput& input){
    BakeKey key;const unsigned int version=1;key.bytes(&version,sizeof(version));
    for(const auto& t:input.triangles){for(V p:t.p)key.bytes(&p,sizeof(p));key.bytes(&t.material,sizeof(t.material));unsigned int caster=t.caster?1:0;key.bytes(&caster,sizeof(caster));}
    key.bytes(input.frame.pos,32u*4u*sizeof(float));key.bytes(&input.frame.effects[2],sizeof(float));return key;
}
inline std::string bakeCachePath(const BakeInput& input,BakeKey key){
    if(input.cacheDirectory.empty())return {};
    char name[64];snprintf(name,sizeof(name),"/room-v1-%08x-%08x.bin",key.a,key.b);return input.cacheDirectory+name;
}
inline bool readBakeCache(const std::string& path,BakeKey key,size_t corners,BakeResult& result,unsigned int capacity=MaxLights){
    if(path.empty() || (capacity!=32 && capacity!=MaxLights))return false;
    FILE* f=fopen(path.c_str(),"rb");if(!f)return false;
    unsigned int h[8]={};bool ok=fread(h,sizeof(h),1,f)==1;
    const size_t pixels=6u*ShadowSize*capacity*ShadowSize*4u;
    const size_t lightBytes=6u*ShadowSize*ShadowSize*4u;
    const bool raw=h[1]==1 && h[5]==pixels;
    const bool compact=h[1]==2 && h[5]<=pixels && h[5]%lightBytes==0;
    ok=ok && h[0]==0x424c3152u && (raw || compact) && h[2]==key.a && h[3]==key.b && h[4]==corners;
    if(ok){
        result.corners.resize(corners);result.atlas.assign(pixels,255);
        ok=fread(result.corners.data(),sizeof(BakeCorner),corners,f)==corners && fread(result.atlas.data(),1,h[5],f)==h[5] && fgetc(f)==EOF && !ferror(f);
        BakeKey payload;payload.bytes(result.corners.data(),corners*sizeof(BakeCorner));payload.bytes(result.atlas.data(),pixels);
        ok=ok && payload.a==h[6] && payload.b==h[7];
        for(const auto& c:result.corners)if(!std::isfinite(c.ao)||c.ao<0||c.ao>1||!std::isfinite(c.normal.x)||!std::isfinite(c.normal.y)||!std::isfinite(c.normal.z)||std::fabs(c.normal.length()-1)>0.01f)ok=false;
    }
    fclose(f);if(!ok){result.corners.clear();result.atlas.clear();}else RoomCacheBudget::touch(path);result.cached=ok;return ok;
}
inline void writeBakeCache(const std::string& path,BakeKey key,const BakeResult& result){
    if(path.empty())return;
    BakeKey payload;payload.bytes(result.corners.data(),result.corners.size()*sizeof(BakeCorner));payload.bytes(result.atlas.data(),result.atlas.size());
    // Storage v2 omits trailing unused light rows. They are reconstructed as
    // white before the full logical payload checksum is checked on read.
    const size_t lightBytes=6u*ShadowSize*ShadowSize*4u;
    size_t stored=result.atlas.size();
    while(stored>=lightBytes && std::all_of(result.atlas.begin()+stored-lightBytes,result.atlas.begin()+stored,[](unsigned char v){return v==255;}))stored-=lightBytes;
    if(std::uint64_t(stored)+result.corners.size()*sizeof(BakeCorner)+32>RoomCacheBudget::limit(RoomCacheBudget::Kind::Lighting))return;
    unsigned int h[8]={0x424c3152u,2,key.a,key.b,(unsigned int)result.corners.size(),(unsigned int)stored,payload.a,payload.b};
    const std::string temporary=path+".tmp";FILE* f=fopen(temporary.c_str(),"wb");if(!f)return;
    bool ok=fwrite(h,sizeof(h),1,f)==1 && fwrite(result.corners.data(),sizeof(BakeCorner),result.corners.size(),f)==result.corners.size() && fwrite(result.atlas.data(),1,stored,f)==stored;
    if(fclose(f)!=0)ok=false;
    if(ok && std::rename(temporary.c_str(),path.c_str())!=0){std::remove(path.c_str());std::rename(temporary.c_str(),path.c_str());}
    std::remove(temporary.c_str());
    RoomCacheBudget::touch(path);   // as in TextureCacheWrite
    RoomCacheBudget::trim(std::filesystem::path(path).parent_path().string(),RoomCacheBudget::Kind::Lighting);
}
inline std::string bakePosition(V v,unsigned int material){char key[96];snprintf(key,sizeof(key),"%.1f,%.1f,%.1f,%u",v.x,v.y,v.z,material);return key;}
inline bool bakeLighting(const BakeInput& input,const std::atomic<unsigned int>& generation,unsigned int ticket,BakeResult& result){
    const auto start=std::chrono::steady_clock::now();auto phase=start;
    auto elapsed=[&](){auto now=std::chrono::steady_clock::now();double ms=std::chrono::duration<double,std::milli>(now-phase).count();phase=now;return ms;};
    auto cancelled=[&](){return generation.load(std::memory_order_relaxed)!=ticket;};
    result.ticket=ticket;const BakeKey key=bakeKey(input);const auto path=bakeCachePath(input,key);
    if(cancelled())return false;
    if(readBakeCache(path,key,input.triangles.size()*3,result)){
        RoomCacheBudget::initialize(input.cacheDirectory,RoomCacheBudget::Kind::Lighting);
        result.milliseconds[3]=elapsed();return !cancelled();
    }
    // Avoid a full cold bake after upgrading otherwise unchanged rooms.
    // readBakeCache checks the old payload checksum, dimensions and corners;
    // only unused atlas rows are added, and the old file remains untouched.
    if(input.frame.effects[2]<=32 && !input.cacheDirectory.empty() && !hasDisabledStaticShadows(input.frame)){
        const BakeKey legacy=legacyBakeKey32(input);
        if(readBakeCache(bakeCachePath(input,legacy),legacy,input.triangles.size()*3,result,32)){
            if(cancelled())return false;
            result.atlas.resize(6u*ShadowSize*MaxLights*ShadowSize*4u,255);
            writeBakeCache(path,key,result);result.milliseconds[3]=elapsed();return !cancelled();
        }
    }
    RoomCacheBudget::initialize(input.cacheDirectory,RoomCacheBudget::Kind::Lighting);
    Scene scene;scene.frame=input.frame;std::vector<Tri> geometry;geometry.reserve(input.triangles.size());
    for(const auto& t:input.triangles)if(t.caster)geometry.push_back({t.p[0],t.p[1],t.p[2]});
    scene.geometry(std::move(geometry));result.milliseconds[0]=elapsed();if(cancelled())return false;
    result.atlas=scene.shadowAtlas(&generation,ticket,input.workers);result.milliseconds[1]=elapsed();if(cancelled())return false;
    struct Adjacent{V normal;float area;};std::map<std::string,std::vector<Adjacent>> adjacent;
    size_t index=0;
    for(const auto& t:input.triangles){
        if((index++%1024)==0 && cancelled())return false;
        V cross=(t.p[1]-t.p[0]).cross(t.p[2]-t.p[0]);float area=cross.length();
        if(area>1e-4f)for(V p:t.p)adjacent[bakePosition(p,t.material)].push_back({cross.unit(),area});
    }
    // The first corner with a key decides its occlusion; the rays are traced
    // afterwards, once per key, on however many workers the caller allows.
    std::map<std::string,size_t> aoIndex;std::vector<std::pair<V,V>> samples;std::vector<size_t> cornerSample;
    const size_t NoSample=~(size_t)0;
    const FoliageField foliage(input.triangles);
    result.corners.reserve(input.triangles.size()*3);cornerSample.reserve(input.triangles.size()*3);index=0;
    for(const auto& t:input.triangles){
        if((index++%256)==0 && cancelled())return false;
        if(t.foliage!=NotFoliage){
            const V plane=(t.p[1]-t.p[0]).cross(t.p[2]-t.p[0]).unit();
            for(V p:t.p){
                cornerSample.push_back(NoSample);
                result.corners.push_back((t.foliage==FoliageTrail || t.foliage==FoliageHanging) && plane.length()>.5f?BakeCorner{plane,.9f}:foliage.at(p,t.foliage));
            }
            continue;
        }
        const V face=(t.p[1]-t.p[0]).cross(t.p[2]-t.p[0]).unit();
        for(V p:t.p){V n=face,smooth;for(const auto& a:adjacent[bakePosition(p,t.material)])if(a.normal.dot(face)>.707107f)smooth=smooth+a.normal*a.area;if(smooth.length()>1e-5f)n=smooth.unit();
            char k[160];snprintf(k,sizeof(k),"%.1f,%.1f,%.1f,%.2f,%.2f,%.2f",p.x,p.y,p.z,n.x,n.y,n.z);
            auto found=aoIndex.emplace(k,samples.size());
            if(found.second)samples.push_back({p,n});
            cornerSample.push_back(found.first->second);result.corners.push_back({n,1});
        }
    }
    std::vector<float> ao(samples.size());
    parallelFor(samples.size(),input.workers,256,[&](size_t i){if(i%256==0 && cancelled())return false;ao[i]=scene.ao(samples[i].first,samples[i].second);return true;});
    if(cancelled())return false;
    for(size_t i=0;i<cornerSample.size();++i)if(cornerSample[i]!=NoSample)result.corners[i].ao=ao[cornerSample[i]];
    result.milliseconds[2]=elapsed();if(cancelled())return false;
    writeBakeCache(path,key,result);
    result.milliseconds[3]=std::chrono::duration<double,std::milli>(std::chrono::steady_clock::now()-start).count();return !cancelled();
}
// One bounded worker. Submitting a new room cancels stale work without joining
// on the game thread. Graphics uploads are performed only by the caller.
class BakeWorker {
    std::atomic<unsigned int> generation{0};std::mutex mutex;std::condition_variable wake;
    bool stopping=false;std::unique_ptr<BakeInput> pending;std::unique_ptr<BakeResult> ready;std::thread thread;
    void loop(){
        for(;;){std::unique_ptr<BakeInput> input;unsigned int ticket;
            {std::unique_lock<std::mutex> lock(mutex);wake.wait(lock,[&](){return stopping || pending;});if(stopping)return;input=std::move(pending);ticket=generation.load();}
            auto result=std::unique_ptr<BakeResult>(new BakeResult);
            try{if(!bakeLighting(*input,generation,ticket,*result))continue;}catch(...){result->ticket=ticket;result->failed=true;}
            std::lock_guard<std::mutex> lock(mutex);if(!stopping && ticket==generation.load())ready=std::move(result);
        }
    }
public:
    BakeWorker():thread([this](){loop();}){}
    ~BakeWorker(){ {std::lock_guard<std::mutex> lock(mutex);stopping=true;++generation;pending.reset();}wake.notify_one();thread.join();}
    unsigned int submit(BakeInput input){std::lock_guard<std::mutex> lock(mutex);unsigned int ticket=++generation;pending.reset(new BakeInput(std::move(input)));ready.reset();wake.notify_one();return ticket;}
    void cancel(){std::lock_guard<std::mutex> lock(mutex);++generation;pending.reset();ready.reset();}
    std::unique_ptr<BakeResult> poll(unsigned int ticket){std::lock_guard<std::mutex> lock(mutex);if(ready && ready->ticket==ticket)return std::move(ready);return {};}
};
} // namespace ModernLight
