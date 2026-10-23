// Port addition: scoped RDT visual identities; original USA data stays intact.
#include "RoomObjectMeshSource.h"
#include <cstdio>
#include <cstring>
#include <limits>
#include <new>

namespace RoomObjectMesh {
namespace {
const size_t MaxRdt = 32u * 1024u * 1024u;
uint32_t rotate(uint32_t v, unsigned n) { return (v >> n) | (v << (32 - n)); }
void shaBlock(uint32_t* h, const unsigned char* block)
{
    static const uint32_t k[64] = {
        0x428a2f98,0x71374491,0xb5c0fbcf,0xe9b5dba5,0x3956c25b,0x59f111f1,0x923f82a4,0xab1c5ed5,
        0xd807aa98,0x12835b01,0x243185be,0x550c7dc3,0x72be5d74,0x80deb1fe,0x9bdc06a7,0xc19bf174,
        0xe49b69c1,0xefbe4786,0x0fc19dc6,0x240ca1cc,0x2de92c6f,0x4a7484aa,0x5cb0a9dc,0x76f988da,
        0x983e5152,0xa831c66d,0xb00327c8,0xbf597fc7,0xc6e00bf3,0xd5a79147,0x06ca6351,0x14292967,
        0x27b70a85,0x2e1b2138,0x4d2c6dfc,0x53380d13,0x650a7354,0x766a0abb,0x81c2c92e,0x92722c85,
        0xa2bfe8a1,0xa81a664b,0xc24b8b70,0xc76c51a3,0xd192e819,0xd6990624,0xf40e3585,0x106aa070,
        0x19a4c116,0x1e376c08,0x2748774c,0x34b0bcb5,0x391c0cb3,0x4ed8aa4a,0x5b9cca4f,0x682e6ff3,
        0x748f82ee,0x78a5636f,0x84c87814,0x8cc70208,0x90befffa,0xa4506ceb,0xbef9a3f7,0xc67178f2};
    uint32_t w[64];
    for (unsigned i = 0; i < 16; ++i)
        w[i] = uint32_t(block[i*4]) << 24 | uint32_t(block[i*4+1]) << 16 |
               uint32_t(block[i*4+2]) << 8 | block[i*4+3];
    for (unsigned i = 16; i < 64; ++i) {
        const uint32_t a = w[i-15], b = w[i-2];
        w[i] = w[i-16] + (rotate(a,7)^rotate(a,18)^(a>>3)) + w[i-7] +
               (rotate(b,17)^rotate(b,19)^(b>>10));
    }
    uint32_t a=h[0],b=h[1],c=h[2],d=h[3],e=h[4],f=h[5],g=h[6],z=h[7];
    for (unsigned i = 0; i < 64; ++i) {
        const uint32_t t = z + (rotate(e,6)^rotate(e,11)^rotate(e,25)) +
                           ((e&f)^(~e&g)) + k[i] + w[i];
        const uint32_t u = (rotate(a,2)^rotate(a,13)^rotate(a,22)) + ((a&b)^(a&c)^(b&c));
        z=g; g=f; f=e; e=d+t; d=c; c=b; b=a; a=t+u;
    }
    h[0]+=a; h[1]+=b; h[2]+=c; h[3]+=d; h[4]+=e; h[5]+=f; h[6]+=g; h[7]+=z;
}
struct Raw {
    const unsigned char* p; size_t size;
    bool range(size_t at, size_t count) const { return at <= size && count <= size-at; }
    uint32_t word(size_t at) const {
        return uint32_t(p[at]) | uint32_t(p[at+1])<<8 | uint32_t(p[at+2])<<16 | uint32_t(p[at+3])<<24;
    }
    bool tim(uint32_t at) const {
        if (!range(at,8) || word(at)!=0x10 || (word(at+4)&~0xbu)) return false;
        const unsigned blocks = (word(at+4)&8) ? 2 : 1;
        size_t cursor = size_t(at)+8;
        for (unsigned i=0;i<blocks;++i) {
            if (!range(cursor,12)) return false;
            uint32_t length=word(cursor);
            if (length<12 || !range(cursor,length)) return false;
            const uint32_t dimensions=word(cursor+8);
            const uint32_t width=dimensions&0xffffu, height=dimensions>>16;
            // TIM widths are 16-bit words, for both CLUT and image blocks.
            // Divide before multiplying so malformed 65535-square fields
            // cannot wrap their byte count on a 32-bit host.
            if (!width || !height || width>(length-12)/(height*2u) ||
                length-12!=width*height*2u) return false;
            cursor+=length;
        }
        return true;
    }
};
}

std::string SourceDigest(const void* bytes, size_t size)
{
    if ((!bytes && size) || size > MaxRdt) return std::string();
    uint32_t h[8]={0x6a09e667,0xbb67ae85,0x3c6ef372,0xa54ff53a,0x510e527f,0x9b05688c,0x1f83d9ab,0x5be0cd19};
    const unsigned char* p=static_cast<const unsigned char*>(bytes);
    size_t cursor=0;
    while (size-cursor>=64) { shaBlock(h,p+cursor); cursor+=64; }
    unsigned char tail[128]={};
    const size_t left=size-cursor;
    if (left) memcpy(tail,p+cursor,left);
    tail[left]=0x80;
    const size_t padded=left<56?64:128;
    const uint32_t bits=uint32_t(size)*8u; // MaxRdt keeps the high length word zero.
    for (unsigned i=0;i<4;++i) tail[padded-1-i]=static_cast<unsigned char>(bits>>(8*i));
    shaBlock(h,tail); if (padded==128) shaBlock(h,tail+64);
    char text[65];
    for (unsigned i=0;i<8;++i) snprintf(text+i*8,9,"%08x",unsigned(h[i]));
    return std::string(text,64);
}

void Sources::Invalidate()
{
    parts.clear(); bindings.clear(); nextSerial=0;
    if (generation == std::numeric_limits<uint32_t>::max()) exhausted=true;
    else ++generation;
}

bool Sources::RegisterRaw(const void* bytes, size_t size, uint32_t base,
                          unsigned stage, unsigned fileStage, unsigned room, unsigned variant) try
{
    Invalidate();
    if (exhausted || !bytes || size<0x94 || size>MaxRdt || !base ||
        size>std::numeric_limits<uint32_t>::max()-base ||
        stage>15 || fileStage>15 || room>255 || variant>15) return false;
    Raw raw={static_cast<const unsigned char*>(bytes),size};
    unsigned count=raw.p[2]; uint32_t table=raw.word(0x50);
    if (!count || count>64 || !table || !raw.range(table,size_t(count)*8)) return false;
    std::vector<Part> candidate;
    const std::string digest=SourceDigest(bytes,size);
    for (unsigned slot=0;slot<count;++slot) {
        uint32_t tmd=raw.word(table+slot*8), tim=raw.word(table+slot*8+4);
        if (!tmd) continue;
        if (!tim || !raw.tim(tim) || !raw.range(tmd,12) || raw.word(tmd)!=0x41 || raw.word(tmd+4)!=0)
            return false;
        uint32_t n=raw.word(tmd+8);
        if (!n || n>16 || !raw.range(size_t(tmd)+12,size_t(n)*28)) return false;
        for (unsigned part=0;part<n;++part) {
            size_t descriptor=size_t(tmd)+12+part*28;
            for (unsigned field=0;field<3;++field) {
                uint32_t offset=raw.word(descriptor+field*8), entries=raw.word(descriptor+field*8+4);
                if (offset>size) return false; // prevent 32-bit offset+12 wrapping
                size_t at=size_t(tmd)+((size_t(offset)+12)&~size_t(3));
                if (!raw.range(at,0) || !entries || entries>262144u) return false;
                if (field<2) { if (!raw.range(at,size_t(entries)*8)) return false; }
                else for (uint32_t i=0;i<entries;++i) {
                    if (!raw.range(at,4) || !raw.p[at+1]) return false;
                    size_t length=4+size_t(raw.p[at+1])*4;
                    if (!raw.range(at,length)) return false;
                    at+=length;
                }
            }
            char identity[192];
            snprintf(identity,sizeof(identity),"s%02x_f%02x_r%02x_v%01x_o%02x_p%02x_t%08x_i%08x_%s",
                     stage,fileStage,room,variant,slot,part,tmd,tim,digest.c_str());
            candidate.push_back(Part{slot,base+uint32_t(descriptor),0,identity});
        }
    }
    parts.swap(candidate);
    return !parts.empty();
}
catch (const std::bad_alloc&) { Invalidate(); return false; }

void Sources::BindRecord(unsigned slot, uint32_t record)
{
    // Rebinding an arena record invalidates every earlier animation ticket.
    for (size_t i=0;i<bindings.size();) {
        if (parts[bindings[i].partIndex].slot==slot || parts[bindings[i].partIndex].record==record)
            bindings.erase(bindings.begin()+i);
        else ++i;
    }
    for (size_t i=0;i<parts.size();++i)
        if (parts[i].slot==slot) parts[i].record=record;
        else if (parts[i].record==record) parts[i].record=0;
}

void Sources::BindAnimation(uint32_t ownerSlot, uint32_t part, uint32_t animation) try
{
    for (size_t i=0;i<bindings.size();) {
        if (bindings[i].ticket.animation==animation) bindings.erase(bindings.begin()+i);
        else ++i;
    }
    if (!animation || ownerSlot<12 || nextSerial==std::numeric_limits<uint32_t>::max()) return;
    for (size_t i=0;i<parts.size();++i) if (parts[i].record && parts[i].record==ownerSlot-12 && parts[i].address==part) {
        if (bindings.size()>=1024) return;
        bindings.push_back(Binding{Ticket{generation,++nextSerial,animation,part},i}); return;
    }
}
catch (const std::bad_alloc&) { Invalidate(); }

Ticket Sources::Capture(uint32_t animation, uint32_t part) const
{
    for (size_t i=0;i<bindings.size();++i)
        if (bindings[i].ticket.animation==animation && bindings[i].ticket.part==part) return bindings[i].ticket;
    return Ticket();
}

bool Sources::Resolve(const Ticket& ticket, uint32_t animation, uint32_t part, std::string& key) const try
{
    key.clear();
    if (!IsCurrent(ticket,animation,part)) return false;
    for (size_t i=0;i<bindings.size();++i) {
        const Binding& binding=bindings[i];
        if (binding.ticket.serial==ticket.serial && binding.ticket.generation==ticket.generation &&
            binding.ticket.animation==animation && binding.ticket.part==part) {
            key=parts[binding.partIndex].key; return true;
        }
    }
    return false;
}
catch (const std::bad_alloc&) { key.clear(); return false; }

bool Sources::IsCurrent(const Ticket& ticket, uint32_t animation, uint32_t part) const
{
    if (!ticket.serial || ticket.generation!=generation || ticket.animation!=animation || ticket.part!=part) return false;
    for (size_t i=0;i<bindings.size();++i) {
        const Ticket& bound=bindings[i].ticket;
        if (bound.serial==ticket.serial && bound.generation==ticket.generation &&
            bound.animation==animation && bound.part==part) return true;
    }
    return false;
}
}
