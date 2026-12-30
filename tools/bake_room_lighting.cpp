// Port-only offline cache builder. Uses the exact runtime bake and cache key;
// no window, graphics context, RDT/script state, or original executable needed.
// g++ -m32 -std=c++17 -O2 -pthread tools/bake_room_lighting.cpp -o bake_room_lighting
#include "../src/marni/ModernLightingBake.h"
#include <fstream>
#include <sstream>
#include <stdexcept>
#include <iostream>
#include <cstdlib>
using namespace ModernLight;
struct Material {std::string name;bool emissive=false;float opacity=1;};
static std::string parent(const std::string& p){auto i=p.find_last_of("/\\");return i==std::string::npos?"":p.substr(0,i+1);}
static size_t materialIndex(std::vector<Material>& materials,const std::string& name,bool defined=false){
    for(size_t i=0;i<materials.size();++i)if(materials[i].name==name)return i;
    if(materials.size()>=128 || name.size()>=64)throw std::runtime_error("material limit");
    const bool emission=defined && (name.find("glow")!=std::string::npos || name.find("emissive")!=std::string::npos || name=="shade" || name.compare(0,6,"shade.")==0);
    materials.push_back({name,emission});return materials.size()-1;
}
static BakeInput load(const std::string& path,const std::string& rig,const std::string& cache){
    BakeInput input;input.cacheDirectory=cache;std::vector<V> positions;std::vector<Material> materials;
    std::ifstream obj(path);if(!obj)throw std::runtime_error("missing OBJ");std::string line,current="default";
    while(std::getline(obj,line)){
        std::istringstream row(line);std::string command;row>>command;
        if(command=="mtllib"){
            std::string name;row>>name;if(name.find_first_of("/\\")!=std::string::npos)throw std::runtime_error("unsafe MTL");
            std::ifstream mtl(parent(path)+name);if(!mtl)throw std::runtime_error("missing MTL");
            int active=-1;
            std::string entry;
            while(std::getline(mtl,entry)){
                entry=entry.substr(0,entry.find('#'));
                std::istringstream r(entry);std::string cmd,n,extra;r>>cmd>>n;
                if(cmd=="newmtl")active=(int)materialIndex(materials,n,true);
                else if(cmd=="d" && active>=0 && !n.empty() && !(r>>extra)){
                    char* end=nullptr;const float value=std::strtof(n.c_str(),&end);
                    if(end!=n.c_str() && *end=='\0' && std::isfinite(value) && value>=0 && value<=1)
                        materials[active].opacity=value;
                }
            }
        }else if(command=="v"){
            V p;if(!(row>>p.x>>p.y>>p.z)||!std::isfinite(p.x)||!std::isfinite(p.y)||!std::isfinite(p.z))throw std::runtime_error("invalid position");
            if(positions.size()>=400000)throw std::runtime_error("vertex limit");positions.push_back(p);
        }else if(command=="usemtl")row>>current;
        else if(command=="f"){
            std::vector<size_t> face;std::string token;
            while(row>>token){long v=std::stol(token.substr(0,token.find('/')));long index=v>0?v-1:(long)positions.size()+v;if(!v||index<0||(size_t)index>=positions.size())throw std::runtime_error("invalid face index");face.push_back((size_t)index);}
            if(face.size()<3)throw std::runtime_error("short face");unsigned int index=(unsigned int)materialIndex(materials,current);
            const bool caster=materials[index].opacity>=1 && current.find("glass")==std::string::npos && current.find("glow")==std::string::npos && current.find(".lamp")==std::string::npos && !materials[index].emissive;
            for(size_t i=1;i+1<face.size();++i){if(input.triangles.size()>=200000)throw std::runtime_error("triangle limit");input.triangles.push_back({{positions[face[0]],positions[face[i]],positions[face[i+1]]},index,caster});}
        }
    }
    std::ifstream file(rig);std::stringstream text;text<<file.rdbuf();Scene scene;if(!file || !scene.parse(text.str()))throw std::runtime_error("invalid rig: "+scene.error);
    input.frame=scene.frame;return input;
}
int main(int argc,char** argv){
    static_assert(sizeof(void*)==4,"bakes use the game's 32-bit floating-point ABI");
    if(argc!=4){std::cerr<<"usage: bake_room_lighting mesh.obj mesh.lights existing-cache-directory\n";return 2;}
    try{
        auto input=load(argv[1],argv[2],argv[3]);std::atomic<unsigned int> generation{1};BakeResult result;
        if(!bakeLighting(input,generation,1,result))throw std::runtime_error("cancelled");
        BakeResult check;const auto key=bakeKey(input);const auto path=bakeCachePath(input,key);
        if(!readBakeCache(path,key,input.triangles.size()*3,check))throw std::runtime_error("cache write/read verification failed");
        std::cout<<"{\"triangles\":"<<input.triangles.size()<<",\"cache_hit\":"<<(result.cached?"true":"false")<<",\"milliseconds\":"<<result.milliseconds[3]<<",\"cache\":\""<<path<<"\"}\n";
    }catch(const std::exception& e){std::cerr<<e.what()<<"\n";return 1;}
    return 0;
}
