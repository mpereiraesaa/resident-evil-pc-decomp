// Include the actual transactional loader; gc-sections discards unrelated game
// functions. Fake viewport storage exercises allocation failure without a GPU.
#include "../src/game/TmdAnimation.cpp"
#include <cassert>
#include <fstream>
#include <iostream>
#include <limits>
static int failNewAfter=-1;
void* operator new(std::size_t size) {
    if (failNewAfter==0) { failNewAfter=-1;throw std::bad_alloc(); }
    if (failNewAfter>0) --failNewAfter;
    if (void* p=std::malloc(size)) return p;
    throw std::bad_alloc();
}
void operator delete(void* p) noexcept { std::free(p); }
void operator delete(void* p,std::size_t) noexcept { std::free(p); }

static int failAllocation = -1, allocations = 0;
CDirect3DObject::CDirect3DObject() { memset(this,0,sizeof(*this)); }
CDirect3DObject::~CDirect3DObject() {}
CMarniViewport2::CMarniViewport2() { m_renderStyle=0; m_converted=0; m_padding40=0; }
CMarniViewport2::~CMarniViewport2() { Release(); }
int CMarniViewport2::Release() {
    free(m_pVertexBuffer);free(m_pIndexBuffer);m_pVertexBuffer=m_pIndexBuffer=NULL;
    m_bHasBuffers=0;return 1;
}
int CMarniViewport2::CreateWork(int vertices,int triangles,int primitive) {
    if (allocations++==failAllocation) return 0;
    m_pVertexBuffer=calloc(vertices,11*sizeof(float));m_pIndexBuffer=calloc(triangles,primitive*sizeof(WORD));
    if (!m_pVertexBuffer || !m_pIndexBuffer) { Release();return 0; }
    m_vertexCount=m_vertexCapacity=vertices;m_listCount=m_listCapacity=triangles;
    m_primitiveType=primitive;m_bHasBuffers=m_flag10=m_flag18=1;return 1;
}
static void u32(std::vector<char>& out,unsigned value) {
    for (unsigned i=0;i<4;++i) out.push_back(static_cast<char>(value>>(8*i)));
}
static std::vector<char> meshFile(unsigned elements=2) {
    std::vector<char> out={'R','1','M','E','S','H','0','1'};u32(out,0);u32(out,elements);
    for (unsigned e=0;e<elements;++e) {
        u32(out,3);u32(out,1);
        float vertices[33]={};vertices[0]=float(e+7);vertices[11]=2;vertices[23]=3;
        const char* p=reinterpret_cast<const char*>(vertices);out.insert(out.end(),p,p+sizeof(vertices));
        WORD indices[]={0,1,2};p=reinterpret_cast<const char*>(indices);out.insert(out.end(),p,p+sizeof(indices));
    }
    return out;
}
static void write(const std::string& path,const std::vector<char>& bytes) {
    std::ofstream f(path,std::ios::binary);f.write(bytes.data(),bytes.size());assert(f.good());
}
int main(int argc,char** argv) {
    static_assert(sizeof(void*)==4,"runtime ABI");assert(argc==2);std::string path=std::string(argv[1])+"/case.r1mesh";
    alignas(CMarniDirect3DTMD) unsigned char storage[0x1594]={};
    auto* object=reinterpret_cast<CMarniDirect3DTMD*>(storage);
    object->m_objectCount=2;
    auto element=[&](unsigned i){return reinterpret_cast<CMarniViewport2*>(storage+i*0x4c);};
    for (unsigned i=0;i<2;++i) {
        new(element(i)) CMarniViewport2();assert(element(i)->CreateWork(3,1,3));
        static_cast<float*>(element(i)->m_pVertexBuffer)[0]=float(i+100);
        element(i)->m_renderStyle=0x12345678+i;element(i)->m_converted=0x87654321+i;
    }
    void* original[2]={element(0)->m_pVertexBuffer,element(1)->m_pVertexBuffer};
    auto unchanged=[&](){for(unsigned i=0;i<2;++i) {
        assert(element(i)->m_pVertexBuffer==original[i]);assert(static_cast<float*>(original[i])[0]==float(i+100));
    }};
    unsetenv("RE1_ROOM_OBJECT_MESH_DIR");unsetenv("RE1_HD_MODELS_DIR");
    RoomObjectMesh_BeginLoad(); // no registration or mesh file keeps originals
    EntityMeshSource entity={1,2,false,false,"enemy/test.emd"};
    assert(!ApplyEntityTmdReplacement(object,entity,12));unchanged();
    assert(!ApplyTmdReplacementFile(object,(path+".missing").c_str()));unchanged();
    const auto valid=meshFile();
    for (unsigned fault=0;fault<9;++fault) {
        auto bad=valid;
        if (fault==0) bad[0]='X';
        if (fault==1) bad[12]=3; // element mismatch
        if (fault==2) bad.pop_back();
        if (fault==3) bad.push_back(0);
        if (fault==4) { bad[16]=0;bad[17]=0;bad[18]=1; } // 65536 vertices
        if (fault==5) { float nan=std::numeric_limits<float>::quiet_NaN();memcpy(bad.data()+24,&nan,4); }
        if (fault==6) bad[156]=3; // first element invalid index
        if (fault==7) { bad[20]=0;bad[21]=0;bad[22]=4; } // triangle cap
        if (fault==8) { bad[16]=0;bad[17]=0; } // remove nonempty original
        // a file is read once and remembered, so every case has its own name
        const std::string name=path+std::to_string(fault);
        write(name,bad);assert(!ApplyTmdReplacementFile(object,name.c_str()));unchanged();
    }
    write(path,valid);
    for (int after: {0,2}) {
        failNewAfter=after;assert(!ApplyTmdReplacementFile(object,path.c_str()));unchanged();
    }
    allocations=0;failAllocation=1;
    assert(!ApplyTmdReplacementFile(object,path.c_str()));unchanged(); // second allocation fails, first must unwind
    failAllocation=-1;allocations=0;
    assert(ApplyTmdReplacementFile(object,path.c_str()));
    for(unsigned i=0;i<2;++i) {
        assert(element(i)->m_pVertexBuffer!=original[i]);
        assert(static_cast<float*>(element(i)->m_pVertexBuffer)[0]==float(i+7));
        assert(element(i)->m_vertexCount==3&&element(i)->m_listCount==1&&element(i)->m_primitiveType==3);
        assert(element(i)->m_renderStyle==0x12345678+i&&element(i)->m_converted==0x87654321+i);
        element(i)->~CMarniViewport2();
    }
    std::remove(path.c_str());
    std::cout<<"32-bit actual R1MESH01 loader: no opt-in/default, malformed file, atomic allocation failure and material retention pass\n";
}
