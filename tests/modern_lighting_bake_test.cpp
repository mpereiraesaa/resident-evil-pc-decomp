// Port-only 32-bit preparation parity, cache integrity and worker lifetime tests.
#include "../src/marni/ModernLightingBake.h"
#include <cassert>
#include <fstream>
#include <iostream>
#include <stdexcept>
#include <unistd.h>
#include <sys/stat.h>
using namespace ModernLight;
int main(){
    static_assert(sizeof(void*)==4,"game bake tests are 32-bit");
    BakeInput input;input.frame.effects[2]=1;input.frame.pos[0][1]=-200;input.frame.pos[0][3]=2000;
    input.triangles.push_back({{{-300,0,-300},{300,0,-300},{300,0,300}},0,true});
    input.triangles.push_back({{{-300,0,-300},{300,0,300},{-300,0,300}},0,true});
    const BakeKey beforePipeline=bakeKey(input);const BakeKey legacyBefore=legacyBakeKey32(input);
    configureFogPipeline(input.frame,true,true,1280,720);
    const BakeKey afterPipeline=bakeKey(input);const BakeKey legacyAfter=legacyBakeKey32(input);
    assert(beforePipeline.a==afterPipeline.a && beforePipeline.b==afterPipeline.b);
    assert(legacyBefore.a==legacyAfter.a && legacyBefore.b==legacyAfter.b);
    std::atomic<unsigned int> generation{1};BakeResult direct;
    assert(bakeLighting(input,generation,1,direct));assert(direct.corners.size()==6 && !direct.cached);
    {   // More workers change the time a bake takes, never its result.
        BakeInput threaded=input;threaded.workers=8;threaded.cacheDirectory.clear();
        BakeResult parallel;assert(bakeLighting(threaded,generation,1,parallel));
        assert(parallel.atlas==direct.atlas && parallel.corners.size()==direct.corners.size());
        assert(!memcmp(parallel.corners.data(),direct.corners.data(),direct.corners.size()*sizeof(BakeCorner)));
        size_t ran=0;assert(!parallelFor(100,1,8,[&](size_t i){++ran;return i<10;}) && ran==11);
        bool thrown=false;try{parallelFor(100,4,8,[](size_t i){if(i==50)throw std::runtime_error("x");return true;});}catch(const std::runtime_error&){thrown=true;}assert(thrown);
    }
    Scene original;original.frame=input.frame;original.geometry({{{-300,0,-300},{300,0,-300},{300,0,300}},{{-300,0,-300},{300,0,300},{-300,0,300}}});
    assert(direct.atlas==original.shadowAtlas());
    for(size_t i=0;i<input.triangles.size();++i)for(int k=0;k<3;++k){auto c=direct.corners[i*3+k];assert(c.normal.y<-.999);assert(c.ao==original.ao(input.triangles[i].p[k],c.normal));}
    const BakeKey key=bakeKey(input);std::string path="/tmp/re1-bake-test-"+std::to_string(getpid())+".bin";
    {   // a lamp's own fittings cast nothing; walls beside it and things beyond do
        BakeInput lamp;lamp.frame.effects[2]=1;lamp.frame.pos[0][0]=1000;
        auto add=[&](float x,float size,bool shell){BakeTriangle t;t.p[0]={x,0,0};t.p[1]={x+size,0,0};t.p[2]={x,0,size};t.shell=shell;lamp.triangles.push_back(t);};
        add(1100,200,false);add(1100,200,true);add(1100,2000,false);add(3000,200,false);
        dropLampBodies(lamp);
        assert(!lamp.triangles[0].caster && lamp.triangles[1].caster && lamp.triangles[2].caster && lamp.triangles[3].caster);
    }
    BakeInput shadowOff=input;shadowOff.frame.shape[0][3]=-1;
    const BakeKey shadowOffKey=bakeKey(shadowOff);
    assert(shadowOffKey.a!=key.a || shadowOffKey.b!=key.b);
    Scene shadowOffScene;shadowOffScene.frame=shadowOff.frame;
    shadowOffScene.geometry({{{-300,0,-300},{300,0,-300},{300,0,300}},{{-300,0,-300},{300,0,300},{-300,0,300}}});
    auto clearAtlas=shadowOffScene.shadowAtlas();
    assert(std::all_of(clearAtlas.begin(),clearAtlas.end(),[](unsigned char x){return x==255;}));
    writeBakeCache(path,key,direct);BakeResult cached;assert(readBakeCache(path,key,6,cached));
    assert(cached.cached && cached.atlas==direct.atlas);
    {std::ifstream small(path,std::ios::binary|std::ios::ate);assert(small.tellg()<1024*1024);}
    {std::fstream f(path,std::ios::in|std::ios::out|std::ios::binary);f.seekp(20);f.put(1);}
    assert(!readBakeCache(path,key,6,cached)); // compact payload must contain whole light rows
    writeBakeCache(path,key,direct);
    assert(!readBakeCache(path,key,3,cached));
    BakeInput changed=input;changed.frame.pos[0][0]=123;auto other=bakeKey(changed);assert(other.a!=key.a || other.b!=key.b);assert(!readBakeCache(path,other,6,cached));
    {std::fstream f(path,std::ios::in|std::ios::out|std::ios::binary);f.seekp(40);f.put('X');}
    assert(!readBakeCache(path,key,6,cached));
    writeBakeCache(path,key,direct);assert(readBakeCache(path,key,6,cached));
    {std::ofstream f(path,std::ios::binary|std::ios::trunc);f<<"truncated";}
    assert(!readBakeCache(path,key,6,cached));std::remove(path.c_str());
    // A valid pre-upgrade 32-light cache must migrate without rebaking AO or
    // changing any existing depth sample, and its original file is preserved.
    const std::string folder="/tmp/re1-bake-migrate-"+std::to_string(getpid());assert(mkdir(folder.c_str(),0700)==0);
    BakeInput migration=input;migration.cacheDirectory=folder;
    BakeResult legacy=direct;legacy.atlas.resize(6u*ShadowSize*32u*ShadowSize*4u);
    const BakeKey legacyKey=legacyBakeKey32(migration);const auto legacyPath=bakeCachePath(migration,legacyKey);
    const auto upgradedPath=bakeCachePath(migration,bakeKey(migration));assert(legacyPath!=upgradedPath);
    // Genuine historical raw-v1 header/payload, not the new compact writer.
    {BakeKey sum;sum.bytes(legacy.corners.data(),legacy.corners.size()*sizeof(BakeCorner));sum.bytes(legacy.atlas.data(),legacy.atlas.size());
     unsigned int h[8]={0x424c3152u,1,legacyKey.a,legacyKey.b,(unsigned int)legacy.corners.size(),(unsigned int)legacy.atlas.size(),sum.a,sum.b};
     std::ofstream old(legacyPath,std::ios::binary);old.write((const char*)h,sizeof(h));old.write((const char*)legacy.corners.data(),legacy.corners.size()*sizeof(BakeCorner));old.write((const char*)legacy.atlas.data(),legacy.atlas.size());assert(old.good());}
    {std::ifstream large(legacyPath,std::ios::binary|std::ios::ate);assert(large.tellg()>12*1024*1024);}
    BakeResult migrated;assert(bakeLighting(migration,generation,1,migrated));
    assert(migrated.cached && migrated.atlas==direct.atlas);
    for(size_t i=0;i<direct.corners.size();++i){assert(migrated.corners[i].ao==direct.corners[i].ao);assert(migrated.corners[i].normal.dot(direct.corners[i].normal)>.9999f);}
    BakeResult retained;assert(readBakeCache(legacyPath,legacyKey,6,retained,32));assert(retained.atlas==legacy.atlas);
    BakeResult upgraded;assert(readBakeCache(upgradedPath,bakeKey(migration),6,upgraded));assert(upgraded.atlas==direct.atlas);
    {std::ifstream small(upgradedPath,std::ios::binary|std::ios::ate);assert(small.tellg()<1024*1024);}
    std::remove(upgradedPath.c_str());
    {std::fstream f(legacyPath,std::ios::in|std::ios::out|std::ios::binary);f.seekp(40);f.put('X');}
    BakeResult badLegacy;assert(bakeLighting(migration,generation,1,badLegacy));assert(!badLegacy.cached);
    std::remove(legacyPath.c_str());std::remove(upgradedPath.c_str());assert(rmdir(folder.c_str())==0);
    generation=2;BakeResult cancelled;assert(!bakeLighting(input,generation,1,cancelled));
    {
        BakeWorker worker;
        BakeInput big=input;big.frame.effects[2]=32;
        for(int i=0;i<32;++i){big.frame.pos[i][1]=-200;big.frame.pos[i][3]=2000;}
        unsigned int old=worker.submit(std::move(big));worker.cancel();
        unsigned int current=worker.submit(input);assert(current!=old);
        std::unique_ptr<BakeResult> ready;
        auto limit=std::chrono::steady_clock::now()+std::chrono::seconds(5);
        while(!ready && std::chrono::steady_clock::now()<limit){ready=worker.poll(current);std::this_thread::sleep_for(std::chrono::milliseconds(2));}
        assert(ready && ready->ticket==current && ready->atlas==direct.atlas);
        assert(!worker.poll(old));
        worker.submit(input); // destructor must cancel/join without game state.
    }
    {   // Leaf cards: shaded as one crown, half of them cast, solid keys unmoved.
        assert(foliageKind("foliage.tree")==FoliageCrown && foliageKind("foliage.grass")==FoliageGround && foliageKind("foliage.still-vine")==FoliageTrail && foliageKind("foliage.still-hanging-vine")==FoliageHanging && foliageKind("foliage.shrub")==FoliageGround && foliageKind("leaves.tree")==NotFoliage);
        // the wind: nothing at the root, most at the tip, none indoors
        assert(foliageSway("foliage.tree",1.0f,.75f)==0 && foliageSway("foliage.tree",.5f,.75f)>100);
        assert(foliageSway("foliage.grass",0,.25f)==0 && foliageSway("foliage.grass",.5f,.25f)>50);
        assert(foliageSway("foliage.still-strap",.5f,.25f)==0 && foliageSway("foliage.litter",.5f,.25f)==0 && foliageSway("leaves",.5f,.25f)==0);
        BakeInput crown=input;crown.cacheDirectory.clear();const size_t solid=crown.triangles.size();
        for(int i=0;i<400;++i){
            const float a=i*2.399963f,h=(i+.5f)/200-1,r=std::sqrt(1-h*h);
            V c(20000+1000*r*std::cos(a),1000*h,20000+1000*r*std::sin(a));
            BakeTriangle leaf;leaf.foliage=FoliageCrown;leaf.p[0]=c;leaf.p[1]=c+V(100,0,0);leaf.p[2]=c+V(0,100,0);crown.triangles.push_back(leaf);
        }
        BakeTriangle heart=crown.triangles.back();heart.p[0]=V(20000,0,20000);heart.p[1]=V(20050,0,20000);heart.p[2]=V(20000,50,20000);crown.triangles.push_back(heart);
        BakeTriangle blade=heart;blade.foliage=FoliageGround;crown.triangles.push_back(blade);
        dropLampBodies(crown);
        size_t casters=0;for(size_t i=solid;i<crown.triangles.size();++i)casters+=crown.triangles[i].caster;
        assert(casters==201 && !crown.triangles.back().caster);
        assert(bakeKey(crown).a!=bakeKey(input).a);
        generation=1;BakeResult shaded;assert(bakeLighting(crown,generation,1,shaded));
        const V middle(20000,0,20000);float outside=0;
        for(size_t i=solid;i<solid+400;++i){
            const BakeCorner& c=shaded.corners[i*3];
            assert(c.normal.dot((crown.triangles[i].p[0]-middle).unit())>.8f);outside+=c.ao/400;
        }
        assert(shaded.corners[(solid+400)*3].ao<outside*.5f);
        assert(shaded.corners[(solid+401)*3].normal.y==-1);
    }
    std::cout<<"32-bit bake parity/cache/cancellation/lifetime checks passed\n";
}
