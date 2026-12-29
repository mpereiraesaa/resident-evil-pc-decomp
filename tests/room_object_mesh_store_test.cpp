// Actual 32-bit PSXObject_Store -> R1MESH01 -> shared replacement round trip.
// No renderer or game process. Source assets are optional/private test inputs.
#include "../src/game/TmdAnimation.cpp"
#include <cassert>
#include <fstream>
#include <iterator>
#include <iostream>
// This isolated Store round trip never creates a skinned rig.
void SkinnedEntity_RegisterSlot(void*,const char*,unsigned int) {}
void* operator_new(size_t n) { return malloc(n); }
void operator_delete(void* p) { free(p); }
void TmdForgetModelGeometry(const void*) {}
int plat_is_debugger_present() { return 0; }
void plat_debug_output(const char*) {}
unsigned int plat_env_get(const char*,char*,unsigned int) { return 0; }
static void append(std::vector<char>& data,const void* p,size_t n) {
    const char* bytes=static_cast<const char*>(p);data.insert(data.end(),bytes,bytes+n);
}
int main(int argc,char** argv) {
    static_assert(sizeof(void*)==4,"runtime ABI");assert(argc==5);
    std::ifstream input(argv[1],std::ios::binary);
    std::vector<char> rdt((std::istreambuf_iterator<char>(input)),{});assert(rdt.size()>0x291f4);
    unsetenv("RE1_HD_MODELS_DIR");unsetenv("RE1_ENTITY_OBJ_EXPORT_DIR");
    setenv("RE1_ROOM_OBJECT_MESH_DIR",argv[2],1);
    const unsigned stage=unsigned(std::strtoul(argv[3],nullptr,10)),variant=unsigned(std::strtoul(argv[4],nullptr,10));
    RoomObjectMesh_BeginLoad();RoomObjectMesh_RegisterRaw(rdt.data(),rdt.size(),stage,stage,13,variant);
    RoomObjectMesh_BindRecord(0,reinterpret_cast<void*>(0x200000));
    const unsigned part=unsigned(rdt.data())+0x4450;
    g_roomObjectMeshSources.BindAnimation(0x20000c,part,0x210000);
    const auto ticket=g_roomObjectMeshSources.Capture(0x210000,part);
    assert(g_roomObjectMeshSources.IsCurrent(ticket,0x210000,part));
    std::string identity;assert(g_roomObjectMeshSources.Resolve(ticket,0x210000,part,identity));
    alignas(CMarniDirect3DTMD) unsigned char storage[0x1594]={};
    auto* object=reinterpret_cast<CMarniDirect3DTMD*>(storage);
    assert(PSXObject_Store(object,reinterpret_cast<int*>(rdt.data()+0x4444),0,-1,256));
    assert(object->m_objectCount==4);
    std::vector<char> file={'R','1','M','E','S','H','0','1'};unsigned hash=0,count=object->m_objectCount;
    append(file,&hash,4);append(file,&count,4);
    std::vector<std::vector<char>> vertexBytes,indexBytes;
    std::vector<std::array<DWORD,5>> materials;
    unsigned triangles=0;
    for(unsigned e=0;e<count;++e) {
        auto* element=reinterpret_cast<CMarniViewport2*>(storage+e*0x4c);
        assert(element->m_primitiveType==3&&element->m_vertexCount<1024);
        triangles+=element->m_listCount;
        std::cout<<"element "<<e<<": "<<element->m_vertexCount<<" vertices / "<<element->m_listCount<<" triangles\n";
        vertexBytes.emplace_back();indexBytes.emplace_back();
        append(vertexBytes.back(),element->m_pVertexBuffer,element->m_vertexCount*44);
        append(indexBytes.back(),element->m_pIndexBuffer,element->m_listCount*6);
        std::array<DWORD,5> keys;memcpy(keys.data(),storage+e*0x4c+0x38,20);materials.push_back(keys);
        append(file,&element->m_vertexCount,4);append(file,&element->m_listCount,4);
        append(file,vertexBytes.back().data(),vertexBytes.back().size());
        append(file,indexBytes.back().data(),indexBytes.back().size());
    }
    assert(triangles==934);
    // An old EMD source range can overlap this RDT arena. A captured current
    // room ticket must suppress its refinement even when no room file exists.
    g_entityMeshSources.push_back(EntityMeshSource{unsigned(rdt.data()),unsigned(rdt.data()+rdt.size()),true,false,"enemy/test.emd"});
    ApplyTmdVisualOverrides(object,part,0x210000,ticket);
    assert(object->m_objectCount==count);
    for(unsigned e=0;e<count;++e) {
        auto* element=reinterpret_cast<CMarniViewport2*>(storage+e*0x4c);
        assert(element->m_vertexCount*44==vertexBytes[e].size());
        assert(!memcmp(element->m_pVertexBuffer,vertexBytes[e].data(),vertexBytes[e].size()));
    }
    const std::string path=std::string(argv[2])+"/"+identity+".r1mesh";
    { std::ofstream out(path,std::ios::binary);out.write(file.data(),file.size());assert(out.good()); }
    ApplyTmdVisualOverrides(object,part,0x210000,ticket);
    for(unsigned e=0;e<count;++e) {
        auto* element=reinterpret_cast<CMarniViewport2*>(storage+e*0x4c);
        assert(!memcmp(element->m_pVertexBuffer,vertexBytes[e].data(),vertexBytes[e].size()));
        assert(!memcmp(element->m_pIndexBuffer,indexBytes[e].data(),indexBytes[e].size()));
        assert(!memcmp(storage+e*0x4c+0x38,materials[e].data(),20));
        element->Release();
    }
    std::remove(path.c_str());
    std::cout<<"Actual source Store/split/UV/normal/material bytes retained by R1MESH01 round trip\n";
}
