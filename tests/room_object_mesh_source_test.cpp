// CPU-only registry test. No game, renderer, source assets or GPU required.
#include "../src/game/RoomObjectMeshSource.h"
#include <cassert>
#include <cstring>
#include <iostream>
#include <vector>
#include <fstream>
#include <iterator>
#include <cstdlib>
#include <new>
static bool failNextNew=false;
void* operator new(std::size_t size) {
    if (failNextNew) { failNextNew=false;throw std::bad_alloc(); }
    if (void* p=std::malloc(size)) return p;
    throw std::bad_alloc();
}
void operator delete(void* p) noexcept { std::free(p); }
void operator delete(void* p,std::size_t) noexcept { std::free(p); }
using RoomObjectMesh::Sources;
using RoomObjectMesh::Ticket;
static void word(std::vector<unsigned char>& raw, unsigned at, unsigned value)
{
    for (unsigned i=0;i<4;++i) raw[at+i]=static_cast<unsigned char>(value>>(8*i));
}
static std::vector<unsigned char> fixture()
{
    std::vector<unsigned char> raw(2048);
    raw[2]=2; word(raw,0x50,0x98);
    for (unsigned slot=0;slot<2;++slot) {
        unsigned tmd=0x100+slot*0x200, tim=0x600+slot*0x40;
        word(raw,0x98+slot*8,tmd);word(raw,0x9c+slot*8,tim);
        word(raw,tmd,0x41);word(raw,tmd+8,1);
        word(raw,tmd+12,0x40);word(raw,tmd+16,3);
        word(raw,tmd+20,0x60);word(raw,tmd+24,1);
        word(raw,tmd+28,0x70);word(raw,tmd+32,1);
        raw[tmd+0x7c+1]=6;raw[tmd+0x7c+3]=0x34;
        word(raw,tim,0x10);word(raw,tim+4,2);word(raw,tim+8,16);word(raw,tim+16,0x10002);
    }
    return raw;
}
int main(int argc,char** argv)
{
    static_assert(sizeof(void*)==4,"native 32-bit ABI required");
    assert(RoomObjectMesh::SourceDigest(nullptr,0)=="e3b0c44298fc1c149afbf4c8996fb92427ae41e4649b934ca495991b7852b855");
    assert(RoomObjectMesh::SourceDigest("abc",3)=="ba7816bf8f01cfea414140de5dae2223b00361a396177a9cb410ff61f20015ad");
    std::vector<unsigned char> million(1000000,'a');
    assert(RoomObjectMesh::SourceDigest(million.data(),million.size())=="cdc76e5c9914fb9281a1c7e284d73e67f1809a48a497200e046d39ccc7112cd0");
    auto raw=fixture();Sources sources;std::string key="unchanged";
    Ticket none=sources.Capture(0x210000,0x10010c);
    assert(!sources.Resolve(none,0x210000,0x10010c,key)&&key.empty());
    auto load=[&](const std::vector<unsigned char>& data,unsigned stage=0,unsigned variant=0) {
        return sources.RegisterRaw(data.data(),data.size(),0x100000,stage,stage,13,variant);
    };
    auto bind=[&]() {
        sources.BindRecord(0,0x200000);
        sources.BindAnimation(0x20000c,0x10010c,0x210000);
        return sources.Capture(0x210000,0x10010c);
    };
    assert(load(raw));
    sources.BindAnimation(0x20000c,0x10010c,0x210000);
    assert(!sources.Capture(0x210000,0x10010c).serial); // owner record not bound
    Ticket first=bind();assert(first.serial);
    assert(sources.Resolve(first,0x210000,0x10010c,key));
    const std::string original=key;
    assert(key.find("s00_f00_r0d_v0_o00_p00_t00000100_i00000600_")==0);
    assert(key.substr(key.size()-64)==RoomObjectMesh::SourceDigest(raw.data(),raw.size()));
    assert(!sources.Resolve(first,0x210004,0x10010c,key));
    assert(!sources.Resolve(first,0x210000,0x100110,key));
    sources.BindRecord(0,0x200000);
    assert(!sources.Resolve(first,0x210000,0x10010c,key)); // record lifetime changed
    first=bind();sources.Invalidate();
    assert(!sources.Resolve(first,0x210000,0x10010c,key)); // failed-load barrier
    assert(load(raw));Ticket second=bind();
    assert(second.generation!=first.generation);
    assert(!sources.Resolve(first,0x210000,0x10010c,key)); // exact arena/address reuse
    assert(sources.Resolve(second,0x210000,0x10010c,key)&&key==original);
    sources.BindRecord(1,0x200100);
    sources.BindAnimation(0x20010c,0x10030c,0x210000);
    assert(!sources.Resolve(second,0x210000,0x10010c,key)); // animation arena rebound
    Ticket other=sources.Capture(0x210000,0x10030c);
    assert(sources.Resolve(other,0x210000,0x10030c,key)&&key.find("_o01_")!=std::string::npos);
    for(unsigned stage: {0u,5u})for(unsigned variant: {0u,1u}) {
        assert(load(raw,stage,variant));Ticket t=bind();
        assert(sources.Resolve(t,0x210000,0x10010c,key));
        assert((key==original)==(stage==0&&variant==0));
    }
    auto changed=raw;changed.back()^=1;
    assert(load(changed));Ticket t=bind();assert(sources.Resolve(t,0x210000,0x10010c,key)&&key!=original);
    for(unsigned fault=0;fault<14;++fault) {
        auto bad=raw;
        switch(fault) {
        case 0: bad.resize(0x93);break;
        case 1: word(bad,0x50,0xfffffff0);break;
        case 2: word(bad,0x308,17);break;
        case 3: word(bad,0x10c,0xffffffff);break;
        case 4: word(bad,0x120,0xffffffff);break;
        case 5: bad[0x17d]=0;break;
        case 6: word(bad,0x608,0xffffffff);break;
        case 7: word(bad,0x9c,2040);break;
        case 8: word(bad,0x104,1);break;
        case 9: word(bad,0x11c,2048);break;
        case 10: word(bad,0x640,0);break;
        case 11: bad[2]=255;break;
        case 12: word(bad,0x610,0xffffffff);break;
        case 13: word(bad,0x608,15);break;
        }
        assert(load(raw));Ticket before=bind();assert(!load(bad));
        assert(!sources.Resolve(before,0x210000,0x10010c,key));
        assert(!bind().serial); // registration is all-or-nothing
    }
    assert(!sources.RegisterRaw(raw.data(),raw.size(),0xfffffff0u,0,0,13,0));
    assert(!sources.RegisterRaw(raw.data(),raw.size(),0x100000,16,0,13,0));
    assert(!sources.RegisterRaw(raw.data(),raw.size(),0x100000,0,0,13,16));
    assert(!sources.RegisterRaw(nullptr,raw.size(),0x100000,0,0,13,0));
    assert(load(raw));Ticket memoryTicket=bind();
    std::string freshKey;failNextNew=true;
    assert(!sources.Resolve(memoryTicket,0x210000,0x10010c,freshKey)&&freshKey.empty());
    assert(sources.IsCurrent(memoryTicket,0x210000,0x10010c)); // EMD suppression survives key allocation failure
    failNextNew=true;assert(!load(raw));
    assert(!sources.IsCurrent(memoryTicket,0x210000,0x10010c));
    Sources fresh;assert(fresh.RegisterRaw(raw.data(),raw.size(),0x100000,0,0,13,0));
    fresh.BindRecord(0,0x200000);failNextNew=true;
    fresh.BindAnimation(0x20000c,0x10010c,0x210000);
    assert(!fresh.Capture(0x210000,0x10010c).serial);
    if (argc==4) {
        std::ifstream input(argv[1],std::ios::binary);
        std::vector<unsigned char> originalBytes((std::istreambuf_iterator<char>(input)),{});
        assert(!originalBytes.empty());
        unsigned stage=unsigned(std::strtoul(argv[2],nullptr,10)),variant=unsigned(std::strtoul(argv[3],nullptr,10));
        assert(load(originalBytes,stage,variant));
        // Shipped tiger/return object 0 uses TMD offset 0x4444; part descriptor +12.
        sources.BindRecord(0,0x200000);sources.BindAnimation(0x20000c,0x104450,0x210000);
        Ticket real=sources.Capture(0x210000,0x104450);
        assert(sources.Resolve(real,0x210000,0x104450,key));
        std::cout<<"source-key "<<key<<"\n";
    }
    std::cout<<"32-bit room source SHA-256, identity, owner/animation lifetime and malformed bounds pass\n";
}
