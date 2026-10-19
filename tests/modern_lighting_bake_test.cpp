// Port-only 32-bit preparation parity, cache integrity and worker lifetime tests.
#include "../src/marni/ModernLightingBake.h"
#include <cassert>
#include <fstream>
#include <iostream>
#include <unistd.h>
using namespace ModernLight;
int main(){
    static_assert(sizeof(void*)==4,"game bake tests are 32-bit");
    BakeInput input;input.frame.effects[2]=1;input.frame.pos[0][1]=-200;input.frame.pos[0][3]=2000;
    input.triangles.push_back({{{-300,0,-300},{300,0,-300},{300,0,300}},0,true});
    input.triangles.push_back({{{-300,0,-300},{300,0,300},{-300,0,300}},0,true});
    std::atomic<unsigned int> generation{1};BakeResult direct;
    assert(bakeLighting(input,generation,1,direct));assert(direct.corners.size()==6 && !direct.cached);
    Scene original;original.frame=input.frame;original.geometry({{{-300,0,-300},{300,0,-300},{300,0,300}},{{-300,0,-300},{300,0,300},{-300,0,300}}});
    assert(direct.atlas==original.shadowAtlas());
    for(size_t i=0;i<input.triangles.size();++i)for(int k=0;k<3;++k){auto c=direct.corners[i*3+k];assert(c.normal.y<-.999);assert(c.ao==original.ao(input.triangles[i].p[k],c.normal));}
    const BakeKey key=bakeKey(input);std::string path="/tmp/re1-bake-test-"+std::to_string(getpid())+".bin";
    writeBakeCache(path,key,direct);BakeResult cached;assert(readBakeCache(path,key,6,cached));
    assert(cached.cached && cached.atlas==direct.atlas);
    assert(!readBakeCache(path,key,3,cached));
    BakeInput changed=input;changed.frame.pos[0][0]=123;auto other=bakeKey(changed);assert(other.a!=key.a || other.b!=key.b);assert(!readBakeCache(path,other,6,cached));
    {std::fstream f(path,std::ios::in|std::ios::out|std::ios::binary);f.seekp(40);f.put('X');}
    assert(!readBakeCache(path,key,6,cached));
    writeBakeCache(path,key,direct);assert(readBakeCache(path,key,6,cached));
    {std::ofstream f(path,std::ios::binary|std::ios::trunc);f<<"truncated";}
    assert(!readBakeCache(path,key,6,cached));std::remove(path.c_str());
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
    std::cout<<"32-bit bake parity/cache/cancellation/lifetime checks passed\n";
}
